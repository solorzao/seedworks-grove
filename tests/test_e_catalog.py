"""Tests for the catalog topics that the studio ships: catalog/<engine>/<topic>.json.

Controls: C25 (a request may only choose a technique that the catalog lists and that fits the project).
The rules for any topic file are tested in tests/test_e_requests.py, with topics made up for it. Here
the real files are read. Needs no dotnet. The names of the engine are looked up in a file that lies
beside Godot, and Godot is started once to say what its classes are like before anybody sets anything;
those tests are skipped when there is no Godot here.
"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "godot-game"
sys.path.insert(0, str(ROOT / "tools"))
import catalog_schema  # noqa: E402
import godot_run  # noqa: E402
import project_facts  # noqa: E402
from studio_case import GODOT  # noqa: E402

FACTS = {"engine": "godot", "editor_version": "4.8.0", "renderer": "forward_plus", "has_scene_objects": False}
# Every fact that project_facts.gather() gives, and what it can say.
POSSIBLE = {"engine": "godot", "editor_version": r"\d+\.\d+\.\d+", "renderer": "|".join(project_facts.RENDERERS),
            "has_scene_objects": "True|False"}

# What Godot's things are like before anybody sets them, with its own names and as it writes the value, and what a
# technique says because of it. Without these words a builder who does all that is said gets a picture with nothing in it.
AT_FIRST = {
    "realtime-lights": (("SpotLight3D", "rotation_degrees", "Vector3(0, 0, 0)", "shine level, along the ground, until RotationDegrees"),
                        ("OmniLight3D", "shadow_enabled", "false", "ShadowEnabled on, which is off at first")),
    "lights-2d": (("PointLight2D", "texture", "null", "shows nothing without a Texture"),
                  ("GradientTexture2D", "gradient", "null", "give it a Gradient from white to black"),
                  ("Gradient", "colors", "PackedColorArray(0, 0, 0, 1, 1, 1, 1, 1)", "a new one goes from black to white"),
                  ("GradientTexture2D", "fill", "0", "Fill Radial"),
                  ("GradientTexture2D", "fill_from", "Vector2(0, 0)", "FillFrom (0.5, 0.5)"),
                  ("GradientTexture2D", "fill_to", "Vector2(1, 0)", "FillTo (1, 0.5)"),
                  ("GradientTexture2D", "width", "64", "Width and Height are the size of the light in pixels, 64 at first"),
                  ("PointLight2D", "shadow_enabled", "false", "switch ShadowEnabled on")),
    "ambient-and-skybox": (("Environment", "ambient_light_color", "Color(0, 0, 0, 1)", "AmbientLightColor (black at first)"),
                           ("CanvasModulate", "color", "Color(1, 1, 1, 1)", "Color (white at first)")),
    "realtime-gi": (("MeshInstance3D", "gi_mode", "1", "GIMode Static, which they have at first"),
                    ("Environment", "sdfgi_enabled", "false", "switch SdfgiEnabled on")),
    "baked-gi": (("MeshInstance3D", "gi_mode", "1", "GIMode Static, which they have at first"),
                 ("BoxMesh", "add_uv2", "false", "AddUV2 makes them for a BoxMesh"),
                 ("OmniLight3D", "light_bake_mode", "2", "With Dynamic, which they have at first")),
    # Probes are switched on before anything is baked, so that alone says nothing.
    "light-probes": (("LightmapGI", "generate_probes_subdiv", "2", "when GenerateProbesSubdiv is not Disabled"),
                     ("LightmapGI", "light_data", "null", "has no LightData, as before the first bake")),
    "ambient-occlusion": (("Environment", "ssao_radius", "1.0", "at first (1 and 2)"),
                          ("Environment", "ssao_intensity", "2.0", "at first (1 and 2)"),
                          ("Environment", "ambient_light_color", "Color(0, 0, 0, 1)", "AmbientLightColor, which is black at first")),
    "post-processing": (("Environment", "adjustment_contrast", "1.0", "AdjustmentEnabled with a value that is not 1"),
                        ("Environment", "tonemap_mode", "0", "a TonemapMode that is not Linear"),  # 0 is Linear
                        ("StandardMaterial3D", "emission_enabled", "false", "its StandardMaterial3D has EmissionEnabled"),
                        ("StandardMaterial3D", "emission", "Color(0, 0, 0, 1)", "a color as Emission"),
                        ("Environment", "glow_hdr_threshold", "1.0", "an EmissionEnergyMultiplier above 1")),
    "fixed-framing": (("Camera3D", "rotation_degrees", "Vector3(0, 0, 0)", "at first it looks level"),),
    "window-stretch": (("Camera3D", "keep_aspect", "1", "a narrow window cuts off its sides"),  # 1 keeps the height
                       ("Window", "content_scale_mode", "0", "While ContentScaleMode is Disabled, as it is at first")),  # 0 is Disabled
    "particles": (("CPUParticles3D", "mesh", "null", "CpuParticles3D draws nothing without a Mesh"),
                  ("GPUParticles3D", "draw_pass_1", "null", "GpuParticles3D draws nothing without a mesh in DrawPass1"),
                  ("CPUParticles2D", "texture", "null", "a single pixel until it has a Texture"),
                  ("CPUParticles2D", "scale_amount_max", "1.0", "or a larger ScaleAmountMin and ScaleAmountMax"),
                  ("ParticleProcessMaterial", "scale_max", "1.0", "the size is ScaleMin and ScaleMax")),
    "sound-cue": (("AudioStreamPlayer", "max_polyphony", "1", "Set MaxPolyphony above 1"),),
    "squash-and-stretch": (("Button", "offset_transform_enabled", "false", "switch OffsetTransformEnabled on"),
                           ("Button", "offset_transform_pivot_ratio", "Vector2(0.5, 0.5)", "it grows from its middle"),
                           ("Button", "pivot_offset_ratio", "Vector2(0, 0)", "from its top left corner unless PivotOffsetRatio")),
}
# What was seen in pictures out of Godot 4.8.0, or in a level that was baked in its editor. A test has no window to see it again.
SEEN = {
    "realtime-lights": ("ShadowEnabled makes a light much brighter wherever ambient light or another light falls too",),
    "lights-2d": ("CullMode CounterClockwise for a PointLight2D and Clockwise for a DirectionalLight2D",
                  "The score gets darker with it, unless it is drawn on a CanvasLayer",
                  "The bare color of the window stays as it is", "on a nearly black ground",
                  "The shadow of a lamp is a strip that widens up to the edge of its light", "Height changes neither"),
    "baked-gi": ("the .lmbake, the .exr picture and its .exr.import",),
    "ambient-occlusion": ("In Forward+ it only darkens ambient light",),
    "window-stretch": ("There Keep helps, for it keeps the shape of the whole picture",),
    "follow-script": ("a dead zone", "looking ahead", "gliding to another viewpoint"),
    "camera2d-follow": ("The view goes past them when Offset pushes it, and when the window shows more than the whole world",
                        "under another parent it jumps there"),
    "squash-and-stretch": ("sets Scale back to 1 whenever it puts its buttons in order",
                           "in Godot's own spelling, such as offset_transform_scale"),
}
# What a check has to ask for, or it passes although nothing was done or nothing is to be seen.
ASKS = {
    "fixed-framing": "makes the window wide, then narrow, and checks each time that every corner of the play area lies inside it",
    "window-stretch": "smaller than ContentScaleSize, once wide and once narrow, and checks each time that GetVisibleRect() still holds all",
    "projection-choice": "fails if no Camera3D is in use",
    "squash-and-stretch": "checks that Scale of the drawn object changes (OffsetTransformScale of a button, with OffsetTransformEnabled on",
    "ambient-and-skybox": "fails if the Environment of the WorldEnvironment node has neither AmbientLightSource Color with the chosen "
                          "AmbientLightColor (black at first) and AmbientLightEnergy, nor BackgroundMode Sky with a Sky that has a SkyMaterial",
    "realtime-gi": "fails if SdfgiEnabled is off in the Environment of the WorldEnvironment node, or if no visible MeshInstance3D has GIMode Static",
    "ambient-occlusion": "or if that gives no ambient light: neither AmbientLightSource Color with an AmbientLightColor that is not black, "
                         "nor BackgroundMode Sky with a Sky that has a SkyMaterial",
    "post-processing": "In a game drawn in 2D it also fails if BackgroundMode is not Canvas",
    "baked-gi": "if LightmapTextures of that LightmapGIData is empty",
    "light-probes": "fails if the LightmapGI has no LightData",
    "particles": "checks that Mesh (CpuParticles3D) or DrawPass1 (GpuParticles3D) is not empty",
    "screen-shake": "checks that the offset changes",
    "hit-pause": "checks that no tick came during it",
}
# Words with a capital letter that are no names in C#: Godot, its renderers, and what a person reads in its editor.
PLAIN = ("Forward+", "Compatibility", "Mobile", "Godot", "Bake Lightmaps", "Meshes > Light Baking > Static Lightmaps")


def topics():
    """[(file name, topic)] of the real catalog for Godot."""
    return [(path.name, json.loads(path.read_text(encoding="utf-8")))
            for path in sorted((catalog_schema.CATALOG_ROOT / "godot").glob("*.json"))]


def technique(topic, wanted):
    return next(t for t in catalog_schema.load_topic("godot", topic)["techniques"] if t["id"] == wanted)


def techniques():
    """{id: technique} of all topics."""
    return {t["id"]: t for _, topic in topics() for t in topic["techniques"]}


def texts(value):
    """Every text in a topic, however deep."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, dict)):
        for part in value.values() if isinstance(value, dict) else value:
            yield from texts(part)


def capitals(text):
    """[(word with a capital letter, whether it begins a sentence)], such as Camera2D.Offset, but no folders and nothing of PLAIN."""
    text = re.sub(r"[\w:]*/(?:[\w/.]*\w)?", "/", text)
    for plain in PLAIN:
        text = text.replace(plain, "_")
    return [(word[0], bool(re.search(r"(?:^|[.!?] )['\"(]*$", text[:word.start()])))
            for word in re.finditer(r"(?<!\w)[A-Z]\w*(?:\.[A-Z]\w*)*", text)]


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

    def test_what_only_reaches_3d_objects_or_only_2d_says_so(self):
        # No fact of a project says whether it is drawn in 2D, so only these words keep such a technique out of the wrong game.
        for wanted in ("realtime-lights", "realtime-gi", "baked-gi", "light-probes", "ambient-occlusion"):
            self.assertRegex(" ".join(technique("lighting", wanted)["avoid_when"]),
                             "The game is drawn in 2D; th(is|ese lights) only reach(es)? 3D objects", wanted)
        for topic, wanted in (("lighting", "lights-2d"), ("camera", "camera2d-follow")):
            self.assertRegex(" ".join(technique(topic, wanted)["avoid_when"]), "The game is made of 3D objects; .* drawn in 2D", wanted)

    def test_window_stretch_is_not_ruled_out_for_every_game_made_of_3d_objects(self):
        for line in technique("camera", "window-stretch")["avoid_when"]:
            if "3D" in line:
                self.assertIn("must not have black bars", line)

    def test_a_technique_names_all_that_it_takes_to_see_something(self):
        for wanted, found in techniques().items():
            whole = " ".join(texts(found))
            for words in [words for _, _, _, words in AT_FIRST.get(wanted, ())] + list(SEEN.get(wanted, ())):
                with self.subTest(technique=wanted):
                    self.assertIn(words, whole)
        self.assertLessEqual(set(AT_FIRST) | set(SEEN) | set(ASKS), set(techniques()))

    def test_a_check_does_not_pass_on_nothing(self):
        for wanted, words in ASKS.items():
            with self.subTest(technique=wanted):
                evidence, = [check["evidence"] for check in techniques()[wanted]["default_checks"] if check["check"] == "godot-test"]
                self.assertIn(words, evidence)

    def test_a_test_sees_that_it_is_there_and_the_person_judges_it(self):
        for wanted, found in techniques().items():
            checks = [check["check"] for check in found["default_checks"]]
            self.assertTrue("human" in checks and catalog_schema.has_test(found["default_checks"]), (wanted, checks))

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


@unittest.skipUnless(GODOT, "there is no Godot here")
class EngineTests(unittest.TestCase):
    """What the texts say, against Godot itself."""

    @classmethod
    def setUpClass(cls):
        """Godot says which class takes after which, and its first values. The list that it brings for C# says neither."""
        folder = Path(tempfile.mkdtemp(prefix="studio-catalog-"))
        cls.addClassCleanup(shutil.rmtree, folder, True)
        (folder / "project.godot").write_text("config_version=5\n", encoding="utf-8")
        asked = [[of, name] for rows in AT_FIRST.values() for of, name, _, _ in rows]
        (folder / "say.gd").write_text(
            "extends SceneTree\n\n\nfunc _initialize() -> void:\n\tvar parents := {}\n\tfor name in ClassDB.get_class_list():\n"
            "\t\tparents[name] = ClassDB.get_parent_class(name)\n\tvar first := []\n\tfor asked in %s:\n"
            "\t\tvar made: Object = ClassDB.instantiate(asked[0])\n"
            "\t\tfirst.append(var_to_str(made.get(asked[1])) if asked[1] in made else \"no such\")\n"
            "\t\tif made is Node:\n\t\t\tmade.free()\n\tvar out := FileAccess.open(\"res://said\", FileAccess.WRITE)\n"
            "\tout.store_string(JSON.stringify([parents, first]))\n\tout.close()\n\tquit()\n" % json.dumps(asked), encoding="utf-8")
        data = str(folder / "data")  # what Godot keeps for a player goes there and not into the person's own folder
        with mock.patch.dict(os.environ, XDG_DATA_HOME=data, APPDATA=data):
            ran = godot_run.windowless(GODOT, folder, "--script", "res://say.gd", timeout=60, log=folder / "log")
        if not (folder / "said").is_file():
            raise AssertionError(ran.out + ran.err)
        cls.parents, cls.first = json.loads((folder / "said").read_text(encoding="utf-8"))

    def test_things_are_at_first_as_the_texts_have_it(self):
        rows = [row for rows in AT_FIRST.values() for row in rows]
        self.assertEqual(len(self.first), len(rows))
        for (of, name, value, words), found in zip(rows, self.first):
            self.assertEqual(found, value, (of, name, words))

    def test_every_name_exists(self):
        """A name that Godot does not have sends a builder looking for nothing, and so does one that only another class has.

        Each word with a capital letter has to be a class, or a member or a value of a class that the same technique names, or of
        one that this class takes after; or it belongs to a script of the template. At the beginning of a sentence it may be an
        ordinary word. In the texts that a builder goes by, that has to be one that the catalog has in small letters too.
        """
        beside = Path(GODOT).resolve().parent
        if beside.name == "MacOS":  # on a Mac Godot is an app: a folder that keeps the program and everything else apart
            beside = beside.parent / "Resources"
        api = beside / "GodotSharp" / "Api" / "Debug" / "GodotSharp.xml"
        has = {}  # class: its members, and the values of its enums
        for name in re.findall(r'<member name="[TPMEF]:Godot\.([\w.]+)', api.read_text(encoding="utf-8")):
            of, *inner = name.split(".")
            has.setdefault(of, set()).update(inner[-1:] if inner[:1] not in (["MethodName"], ["PropertyName"], ["SignalName"]) else [])
        written = {name.lower(): name for name in has}  # CPUParticles2D is CpuParticles2D in C#
        parents = {written.get(name.lower()): written.get(parent.lower()) for name, parent in self.parents.items()}
        scripts = {path.stem: set(re.findall(r"^\s*public [^(={;\n]*?(\w+)\s*[(={;]", path.read_text(encoding="utf-8"), re.M))
                   for path in (TEMPLATE / "Assets").rglob("*.cs")}

        def members(name):
            found = set()
            while name in has:
                found |= has[name]
                name = parents.get(name)
            return found

        small = {"put"} | {word for _, topic in topics() for text in texts(topic) for word in re.findall(r"(?<!\w)[a-z]\w*", text)}
        unknown = []
        for file, topic in topics():
            for part in [{**topic, "id": "", "techniques": []}] + topic["techniques"]:
                goes_by = [part.get("engine_name"), part.get("where")] + [check["evidence"] for check in part.get("default_checks", ())]
                words = [(word, begins, text) for text in texts(part) for word, begins in capitals(text)]
                named = {word.split(".")[0] for word, _, _ in words}
                named |= {name[3:] for name in named if name.startswith("Get")}  # GetWindow() gives a Window
                known = set(has) | set(scripts) | {name for of in named for name in members(of) | scripts.get(of, set())}
                for word, begins, text in words:
                    of, _, member = word.partition(".")
                    if member:  # Camera2D.Offset
                        fine = member in members(of) | scripts.get(of, set())
                    else:  # CanvasModulate, but not SSAO
                        fine = (word in known or not re.search("[a-z]", word)
                                or begins and (text not in goes_by or word.lower() in small))
                    if not fine:
                        unknown.append("%s %s: %s" % (file, part["id"], word))
        self.assertEqual(unknown, [])


if __name__ == "__main__":
    unittest.main()
