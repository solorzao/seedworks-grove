"""Tests for tools/project_facts.py and the places that use it.

Controls: C25 (a technique's required facts are read from the project), C7 (game.json may
not contradict the project).
Every test works on a temp COPY of templates/godot-game or on files of its own in a temp folder,
so the template is not touched. Needs no dotnet. Two tests ask Godot itself: whether it reads a
project.godot the same way, and which place of a setting it goes by. They are skipped when GODOT_BIN
is not set.
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "godot-game"
sys.path.insert(0, str(ROOT / "tools"))
import catalog_schema  # noqa: E402
import checks  # noqa: E402
import game_schema  # noqa: E402
import godot_run  # noqa: E402
import project_facts  # noqa: E402

LEVEL = '[gd_scene format=3]\n\n[node name="Level" type="Node3D"]\n'


class GameCopy(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studio-facts-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game = self.tmp / "game"
        shutil.copytree(TEMPLATE, self.game, ignore=godot_run.LEFT_OUT)

    # Fixture writers. These write files of Godot's inside a temp dir only.
    def write(self, rel, text):
        path = self.game / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        return path

    def sub(self, rel, old, new):
        text = (self.game / rel).read_text(encoding="utf-8")
        self.assertIn(old, text)
        self.write(rel, text.replace(old, new))

    def project(self, lines):
        """The template's project.godot with some lines more."""
        self.write("project.godot", (TEMPLATE / "project.godot").read_text(encoding="utf-8") + "\n" + lines + "\n")

    def rendering(self, lines):
        """What the project says about its renderer: the lines of the section [rendering]."""
        self.project("[rendering]\n\n" + lines)

    def command(self, what):
        """A command of the studio as a message has to give it, with the folder of this game."""
        return "`python tools/godot_run.py %s`" % what.replace("<game>", project_facts.factory_common.typed(self.game.resolve()))

    def set_game_json(self, **fields):
        path = self.game / "game.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data.update(fields)
        path.write_text(json.dumps(data), encoding="utf-8")


class GatherTests(GameCopy):
    def test_template_facts(self):
        facts, problems = project_facts.gather(self.game)
        self.assertEqual(problems, [])
        self.assertEqual(facts["engine"], "godot")
        self.assertEqual(facts["editor_version"], json.loads((TEMPLATE / "game.json").read_text(encoding="utf-8"))["godot_version"])
        self.assertEqual(facts["renderer"], "forward_plus")
        self.assertIs(facts["has_scene_objects"], False)

    def test_facts_are_plain_json(self):
        facts, _ = project_facts.gather(self.game)
        self.assertEqual(json.loads(json.dumps(facts)), facts)
        self.assertEqual(sorted(facts), ["editor_version", "engine", "has_scene_objects", "renderer"])
        for name in ("engine", "editor_version", "renderer"):
            self.assertIsInstance(facts[name], str, name)
        self.assertIsInstance(facts["has_scene_objects"], bool)

    def test_every_fact_says_what_to_do_when_it_cannot_be_read(self):
        self.assertEqual(sorted(project_facts.HINTS), sorted(project_facts.gather(self.game)[0]))

    def test_missing_files_are_named(self):
        (self.game / "project.godot").unlink()
        (self.game / "Game.csproj").unlink()
        shutil.rmtree(self.game / "Assets" / "Scenes")
        facts, problems = project_facts.gather(self.game)
        for fact in ("editor_version", "renderer", "has_scene_objects"):
            self.assertIsNone(facts[fact], fact)
            self.assertEqual(len([p for p in problems if "'%s'" % fact in p]), 1, (fact, problems))
        self.assertEqual(facts["engine"], "godot")
        gone = ["Game.csproj cannot be read: put the last good one back from git",
                "project.godot cannot be read: put it back from git. For a new game %s makes it" % self.command("setup <game>")]
        self.assertEqual(problems, ["cannot determine 'editor_version': " + gone[0], "cannot determine 'renderer': " + project_facts.HINTS["renderer"],
                                    "cannot determine 'has_scene_objects': there is no scene file under Assets/: put it back from git. "
                                    "For a new game %s makes the first one" % self.command("setup <game>"), *gone])

    def test_missing_game_dir_never_raises(self):
        facts, problems = project_facts.gather(self.tmp / "nowhere")
        self.assertEqual(set(facts.values()), {None})
        self.assertEqual(len(problems), len(facts))
        self.assertEqual(project_facts.drift(self.tmp / "nowhere"), [])

    def test_malformed_files_never_raise(self):
        self.write("game.json", "[1, 2")
        self.write("Game.csproj", "nothing useful\n")
        (self.game / "project.godot").write_bytes(b"caf\xe9")
        facts, problems = project_facts.gather(self.game)
        for fact in ("engine", "editor_version", "renderer"):
            self.assertIsNone(facts[fact], fact)
            self.assertTrue(any("'%s'" % fact in p for p in problems), fact)
        self.assertEqual(project_facts.drift(self.game), [])

    def test_wrong_shapes_never_raise(self):
        for project in ("[" * 100000, "{" * 100000, "n=" + "[" * 100000, "n=" + "[" * 100000 + "]" * 100000,
                        '"' + "\\" * 100001, 'n="' + "\\n" * 100000 + '"', ";" * 100000, "=" * 1000, "\ufeff[a]", "n=\ufeff"):
            self.write("project.godot", project)
            project_facts.gather(self.game)
        for game in ('"text"', "[]", "null", "[" * 100000):
            self.write("game.json", game)
            facts, problems = project_facts.gather(self.game)
            self.assertIsNone(facts["engine"], game[:30])
            self.assertEqual(project_facts.drift(self.game), [])

    def test_a_file_that_is_not_utf_8_never_raises(self):
        for rel in ("project.godot", "Game.csproj", "game.json", "Assets/Scenes/Boot.tscn"):
            (self.game / rel).write_bytes(b"caf\xe9\n")
        facts, problems = project_facts.gather(self.game)
        self.assertEqual(facts, {"engine": None, "editor_version": None, "renderer": None, "has_scene_objects": False})
        self.assertEqual(len(problems), 3, problems)

    def test_a_directory_where_a_file_should_be_never_raises(self):
        for rel in ("game.json", "project.godot", "Game.csproj", "Assets/Scenes/Boot.tscn"):
            (self.game / rel).unlink()
            (self.game / rel).mkdir()
        facts, problems = project_facts.gather(self.game)
        self.assertEqual(set(facts.values()), {None})
        self.assertTrue(problems)

    def test_game_json_facts_must_be_text(self):
        for engine in (["godot"], 4, "", "  ", None):
            self.set_game_json(engine=engine)
            facts, problems = project_facts.gather(self.game)
            self.assertIsNone(facts["engine"])
            self.assertTrue(any("'engine'" in p and "game.json" in p for p in problems), problems)

    def test_a_damaged_game_json_is_called_so(self):
        for text, said in (("[1, 2", "game.json is not valid JSON: Expecting"),
                           ('{"engine": "godot"', "game.json is not valid JSON: Expecting"),
                           ("[]", "game.json must be a JSON object"), (None, "game.json is missing")):
            if text is None:
                (self.game / "game.json").unlink()
            else:
                self.write("game.json", text)
            facts, problems = project_facts.gather(self.game)
            self.assertEqual((facts["engine"], len(problems)), (None, 1), problems)
            self.assertTrue(problems[0].startswith("cannot determine 'engine': " + said), problems)

    def test_a_byte_order_mark_does_no_harm(self):
        self.set_game_json(title="T")
        for rel in ("game.json", "Game.csproj"):
            (self.game / rel).write_bytes(b"\xef\xbb\xbf" + (self.game / rel).read_bytes())
        facts, problems = project_facts.gather(self.game)
        self.assertEqual(facts, project_facts.gather(TEMPLATE)[0])
        self.assertEqual([p.split()[:3] for p in problems], [["game.json", "says", "title"]])

    def test_editor_version(self):
        self.assertEqual(project_facts.editor_version(self.game), "4.8.0")
        for first, found in (('<Project Sdk="Godot.NET.Sdk/4.9.1">', "4.9.1"),
                             ('<Project ToolsVersion="17" Sdk="Godot.NET.Sdk/4.8.0" >', "4.8.0"),
                             ("<Project Sdk = 'Godot.NET.Sdk/4.9.1'>", "4.9.1"),
                             ('<!-- before:\n<Project Sdk="Godot.NET.Sdk/4.7.0"> -->\n<Project Sdk="Godot.NET.Sdk/4.8.0"> <!-- -->',
                              "4.8.0"),
                             ('<!-- <Project Sdk="Godot.NET.Sdk/4.7.0"> -->\n<Project Sdk="Microsoft.NET.Sdk">', None),
                             ('<Project Sdk="Godot.NET.Sdk/ ">', None), ('<Project Sdk="Microsoft.NET.Sdk">', None), ("<Project>", None)):
            self.write("Game.csproj", first + "\n</Project>\n")
            self.assertEqual(project_facts.editor_version(self.game), found, first)


# Files beside each other: (project.godot, the others), and the name and the renderer that Godot goes by on a desktop computer.
A = '[application]\n\nconfig/name="A"\n%s\n[rendering]\n\nrenderer/rendering_method="mobile"\n'
B = '[application]\n\nconfig/name="B"\n'
PLACES = {
    "override.cfg wins, and null in it takes a line back": (A % "", {"override.cfg": B + "\n[rendering]\n\nrenderer/rendering_method=null\n"},
                                                            "B", "forward_plus"),
    "a further file wins over that": (A % 'config/project_settings_override="res://more.cfg"',
                                      {"override.cfg": B.replace("B", "no"), "more.cfg": B}, "B", "mobile"),
    "override.cfg names it": (A % "", {"override.cfg": B.replace("B", "no") + 'config/project_settings_override="more.cfg"\n',
                                       "more.cfg": B}, "B", "mobile"),
    "both are switched off": (A % 'config/disable_project_settings_override=true\nconfig/project_settings_override="more.cfg"',
                              {"override.cfg": B, "more.cfg": B}, "A", "mobile"),
    "a further file that is gone, and a line for debug builds":
        (A % 'config/project_settings_override="res://more.cfg"\nconfig/name.debug="B"\nconfig/name.web="no"', {}, "B", "mobile"),
}


class RendererTests(GameCopy):
    def test_without_a_line_it_is_godots_own_choice(self):
        self.assertNotIn("rendering_method", (TEMPLATE / "project.godot").read_text(encoding="utf-8"))
        self.assertEqual(project_facts.renderer(self.game), "forward_plus")

    def test_the_line_says_which(self):
        for name in project_facts.RENDERERS:
            self.rendering('renderer/rendering_method="%s"' % name)
            self.assertEqual(project_facts.renderer(self.game), name)
            self.assertEqual(project_facts.gather(self.game)[0]["renderer"], name)

    def test_a_line_for_phones_or_the_web_does_not_count(self):
        for only in ("mobile", "web", "android", "ios", "visionos", "web_android", "web_ios", "web_linuxbsd", "web_macos", "web_windows",
                     "web.mobile"):
            self.rendering('renderer/rendering_method.%s="gl_compatibility"' % only)
            self.assertEqual(project_facts.renderer(self.game), "forward_plus", only)
            self.assertEqual(project_facts.drift(self.game), [], only)
        self.rendering('renderer/rendering_method="mobile"\nrenderer/rendering_method.mobile="gl_compatibility"')
        self.assertEqual(project_facts.renderer(self.game), "mobile")

    def test_another_name_is_unknown(self):
        for value in ('"vulkan"', '"Forward Plus"', "1", "true", '["mobile"]'):
            self.rendering("renderer/rendering_method=" + value)
            self.assertIsNone(project_facts.renderer(self.game), value)
            problems = project_facts.gather(self.game)[1]
            self.assertTrue(problems[0].startswith("cannot determine 'renderer': project.godot must"), problems)
            self.assertNotIn("in game.json", problems[1])  # game.json cannot say such a thing, so the project has to change

class SceneTests(GameCopy):
    def test_template_scene_has_no_objects(self):
        self.assertIs(project_facts.has_scene_objects(self.game), False)
        self.assertEqual(project_facts.BOOT, godot_run.SCENE)

    def test_scene_with_an_object(self):
        self.write("Assets/Scenes/Level.tscn", LEVEL)
        self.assertIs(project_facts.has_scene_objects(self.game), True)
        self.assertIs(project_facts.gather(self.game)[0]["has_scene_objects"], True)

    def test_an_object_beside_the_boot_node_counts(self):
        text = (TEMPLATE / project_facts.BOOT).read_text(encoding="utf-8")
        self.write(project_facts.BOOT, text + '\n[node name="Floor" type="MeshInstance3D" parent="."]\n')
        self.assertIs(project_facts.has_scene_objects(self.game), True)

    def test_other_entries_do_not_count(self):
        self.write("Assets/Scenes/Level.tscn",
                   '[gd_scene format=3]\n\n[ext_resource type="Script" path="res://a.cs" id="1"]\n\n[sub_resource type="BoxMesh" id="2"]\n'
                   'note = "a [node name=\\"x\\"]"\n\n[connection signal="a" from="." to="." method="b"]\n')
        self.assertIs(project_facts.has_scene_objects(self.game), False)

    def test_a_scene_is_read_only_as_far_as_its_first_object(self):
        def scene():
            yield "[gd_scene format=3]\n"
            yield '[node name="A" type="Node"]\n'
            yield '[node name="B" type="Node" parent="."]\n'  # the boot scene is read up to its second
            self.fail("the rest of the scene was read")
        with mock.patch.object(project_facts, "open", lambda *a, **k: contextlib.closing(scene()), create=True):
            self.assertIs(project_facts.has_scene_objects(self.game), True)

    def test_scenes_in_subfolders_count(self):
        self.write("Assets/Levels/Deep/L1.tscn", LEVEL)
        self.assertIs(project_facts.has_scene_objects(self.game), True)

    def test_a_scene_that_is_no_text_counts(self):
        self.write("Assets/Levels/L1.scn", "RSCC")
        self.assertIs(project_facts.has_scene_objects(self.game), True)

    def test_no_scene_is_unknown(self):
        shutil.rmtree(self.game / "Assets" / "Scenes")
        self.assertIsNone(project_facts.has_scene_objects(self.game))
        (self.game / "Assets" / "Scenes" / "Fake.tscn").mkdir(parents=True)  # a folder is not a scene
        self.assertIsNone(project_facts.has_scene_objects(self.game))


class DriftTests(GameCopy):
    def test_template_game_json_states_the_renderer_and_agrees(self):
        self.assertEqual(json.loads((TEMPLATE / "game.json").read_text(encoding="utf-8"))["renderer"], "forward_plus")
        self.assertEqual(project_facts.drift(self.game), [])

    def test_drift_between_game_json_and_project(self):
        self.set_game_json(renderer="mobile")
        problems = project_facts.drift(self.game)
        self.assertEqual(problems, [
            "game.json says renderer 'mobile' but the project uses 'forward_plus': run %s with a script that calls "
            'ProjectSettings.set_setting("rendering/renderer/rendering_method", "mobile") and ProjectSettings.save(), '
            "or correct renderer in game.json" % self.command("edit <game> <script.gd>")])
        self.assertEqual(project_facts.gather(self.game)[1], problems)

    def test_a_renderer_that_nobody_knows(self):
        self.rendering('renderer/rendering_method="vulkan"')
        problem, = project_facts.drift(self.game)
        self.assertIn("but the project uses 'vulkan': run ", problem)
        self.assertNotIn("in game.json", problem)
        self.set_game_json(renderer="vulkan")
        self.rendering("")
        problem, = project_facts.drift(self.game)
        self.assertTrue(problem.endswith("but the project uses 'forward_plus': correct renderer in game.json"), problem)

    def test_a_renamed_game_must_not_keep_its_old_window_title(self):
        self.set_game_json(title="Star Catcher")
        problems = project_facts.drift(self.game)
        self.assertEqual(problems, ['game.json says title "Star Catcher" but the window is called "Godot Game Template": '
                                    "run %s, or correct title in game.json" % self.command("setup <game>")])
        self.sub("project.godot", 'config/name="Godot Game Template"', 'config/name="Star Catcher"')
        self.assertEqual(project_facts.drift(self.game), [])
        self.sub("project.godot", 'config/name="Star Catcher"\n', "")
        self.assertEqual(project_facts.drift(self.game), ['game.json says title "Star Catcher" but the window is called "": run %s'
                                                          % self.command("setup <game>")])

    def test_commands_name_the_folder_of_the_game(self):
        self.set_game_json(title="T")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.tmp)
        self.assertIn("`python tools/godot_run.py setup game`", project_facts.drift(self.game)[0])
        self.assertIn("`python tools/godot_run.py setup game`", project_facts.drift("game")[0])
        self.game.rename(self.tmp / "my game")
        self.assertIn('`python tools/godot_run.py setup "my game"`', project_facts.drift(self.tmp / "my game")[0])
        os.chdir(self.tmp / "my game" / "Assets")
        self.assertIn('`python tools/godot_run.py setup "%s"`' % (self.tmp / "my game").resolve().as_posix(),
                      project_facts.drift(self.tmp / "my game")[0])

    def test_a_version_that_differs_says_what_to_correct(self):
        first = 'correct the first line of Game.csproj, Sdk="Godot.NET.Sdk/%s", or godot_version in game.json'
        setup = "run %s, or correct godot_version in game.json" % self.command("setup <game>")
        self.set_game_json(godot_version="4.8.1")
        self.assertEqual(project_facts.drift(self.game), ["Game.csproj is for Godot 4.8.0, game.json says 4.8.1: " + first % "4.8.1"])
        self.set_game_json(godot_version="4.8.0")
        self.sub("Game.csproj", "Sdk/4.8.0", "Sdk/4.7.2")
        self.assertEqual(project_facts.drift(self.game), ["Game.csproj is for Godot 4.7.2, game.json says 4.8.0: " + first % "4.8.0"])
        self.write("Game.csproj", '<Project Sdk="Microsoft.NET.Sdk">\n</Project>\n')
        self.sub("project.godot", '"4.8"', '"4.7"')
        self.assertEqual(project_facts.drift(self.game), [
            'Game.csproj does not name a version of Godot.NET.Sdk: the first line of Game.csproj must name it, as in Sdk="Godot.NET.Sdk/4.8.0"',
            "project.godot is from Godot 4.7, game.json says 4.8.0: " + setup])
        self.sub("project.godot", '"4.7", ', "")
        self.assertEqual(project_facts.drift(self.game)[1], "project.godot is from Godot of an unknown version, game.json says 4.8.0: " + setup)

    def test_a_title_with_quotes_and_other_letters(self):
        for title, written in (('The "Best" Game \\o/', r'"The \"Best\" Game \\o/"'), ("Müller's 猫 \U0001f600", "\"Müller's 猫 \U0001f600\""),
                               ("two\nlines; [x]", '"two\nlines; [x]"'), (" blanks ", '" blanks "'), ("5", '"5"')):
            self.write("project.godot", (TEMPLATE / "project.godot").read_text(encoding="utf-8"))
            self.sub("project.godot", '"Godot Game Template"', written)
            self.set_game_json(title=title)
            self.assertEqual(project_facts.drift(self.game), [], title)
            self.set_game_json(title=title + "!")
            problem, = project_facts.drift(self.game)
            self.assertNotIn("\n", problem)

    def test_all_differences_are_named_at_once(self):
        self.set_game_json(title="T", renderer="mobile", godot_version="4.9.0")
        self.assertEqual([p.split()[0] for p in project_facts.drift(self.game)], ["Game.csproj", "project.godot", "game.json", "game.json"])

    def test_no_drift_when_not_stated(self):
        data = json.loads((self.game / "game.json").read_text(encoding="utf-8"))
        (self.game / "game.json").write_text(json.dumps({"slug": data["slug"]}), encoding="utf-8")
        self.rendering('renderer/rendering_method="mobile"')
        self.assertEqual(project_facts.drift(self.game), [])
        (self.game / "project.godot").unlink()
        self.assertEqual(project_facts.drift(self.game), [])

    def test_a_file_that_wins_over_project_godot_is_refused(self):
        for name in ("override.cfg", "project.binary"):
            (self.game / name).write_text("[application]\n", encoding="utf-8")
            problem, = project_facts.drift(self.game)
            self.assertTrue(problem.startswith(name + " is there") and problem.endswith("delete it"), problem)
            (self.game / name).unlink()
        self.assertEqual(project_facts.drift(self.game), [])

    def test_a_project_that_cannot_be_read_agrees_with_nothing(self):
        said = "project.godot cannot be read: put it back from git. For a new game %s makes it" % self.command("setup <game>")
        for gone in (False, True):
            (self.game / "project.godot").write_bytes(b"caf\xe9")
            if gone:
                (self.game / "project.godot").unlink()
            for stated in ({"renderer": "mobile"}, {"title": "T"}, {"title": "T", "renderer": "mobile"}):
                (self.game / "game.json").write_text(json.dumps(stated), encoding="utf-8")
                self.assertEqual(project_facts.drift(self.game), [said])

    def test_wrong_typed_statement_never_raises(self):
        for wrong in (["mobile"], 5, {"a": 1}, True):
            self.set_game_json(renderer=wrong)
            self.assertEqual(len(project_facts.drift(self.game)), 1)
            self.set_game_json(renderer="forward_plus", title=wrong, godot_version=wrong)
            self.assertEqual(project_facts.drift(self.game), [])  # what is wrong with game.json is not for this to say
            self.set_game_json(title="Godot Game Template", godot_version="4.8.0")


class CliTests(GameCopy):
    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = project_facts.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_prints_facts_as_json(self):
        code, out, err = self.run_main(str(self.game))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out), project_facts.gather(self.game)[0])

    def test_problems_exit_1_and_are_printed(self):
        self.set_game_json(renderer="mobile")
        code, out, err = self.run_main(str(self.game))
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["renderer"], "forward_plus")
        self.assertIn("PROBLEM", err)
        self.assertIn("renderer", err)

    def test_usage(self):
        self.assertEqual(self.run_main()[0], 2)
        self.assertEqual(self.run_main("a", "b")[0], 2)

    def test_help_is_not_taken_for_a_game(self):
        for word in ("--help", "-h"):
            self.assertEqual(self.run_main(word), (0, project_facts.__doc__.strip() + "\n", ""))

    def test_started_by_an_agent_on_a_console_that_knows_few_letters(self):
        self.set_game_json(title="猫 \U0001f600")
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "project_facts.py"), "--as", "qa/T-0001", str(self.game)],
                           env=env, capture_output=True, timeout=60)
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertEqual(json.loads(p.stdout)["engine"], "godot")
        self.assertTrue(p.stderr.startswith(b"PROBLEM game.json says title "), p.stderr)
        self.assertEqual(p.stderr.count(b"\n"), 1)


class GameSchemaTests(unittest.TestCase):
    GOOD = {"slug": "g", "title": "G", "studio_version": "0.1.0",
            "engine": "godot", "godot_version": "4.8.0"}

    def test_game_schema_accepts_renderer(self):
        self.assertEqual(game_schema.validate(self.GOOD), [])
        for value in ("forward_plus", "mobile", "gl_compatibility"):
            self.assertEqual(game_schema.validate(dict(self.GOOD, renderer=value)), [], value)
        self.assertEqual(game_schema.RENDERERS, project_facts.RENDERERS)

    def test_game_schema_rejects_other_values(self):
        for value in ("fancy", "Mobile", "", "  ", 3, None, ["mobile"]):
            problems = game_schema.validate(dict(self.GOOD, renderer=value))
            self.assertEqual(len(problems), 1, (value, problems))
            self.assertIn("renderer", problems[0])

    def test_a_short_name_is_letters_digits_and_dashes_to_its_last_character(self):
        for value in ("g1", "block-drop", "3"):
            self.assertEqual(game_schema.validate(dict(self.GOOD, slug=value)), [], value)
        for value in ("g1\n", "G", "-g", "g_1", "g 1", "\ng"):
            problems = game_schema.validate(dict(self.GOOD, slug=value))
            self.assertEqual(len(problems), 1, (value, problems))
            self.assertIn("'slug'", problems[0])

    def test_template_game_json_is_valid(self):
        self.assertEqual(game_schema.validate_file(TEMPLATE / "game.json"), [])


class CheckC7Tests(GameCopy):
    """check_c7 called directly with dotnet switched off: the lint half needs no build."""

    def c7(self):
        runner = checks.Runner(self.game)
        runner.dotnet = None
        return checks.check_c7(runner)

    def test_template_does_not_fail(self):
        status, detail = self.c7()
        self.assertEqual(status, "skipped", detail)

    def test_renderer_drift_fails_c7(self):
        self.set_game_json(renderer="mobile")
        status, detail = self.c7()
        self.assertEqual(status, "fail", detail)
        self.assertIn("renderer", detail)

    def test_an_old_window_title_fails_c7_and_says_what_to_run(self):
        self.set_game_json(title="Star Catcher")
        status, detail = self.c7()
        self.assertEqual(status, "fail", detail)
        self.assertIn("python tools/godot_run.py setup", detail)


class ListRequirementTests(unittest.TestCase):
    """misfits against a fact that is a list: any allowed value in the list will do. No fact is one today."""

    def technique(self, **requires):
        return {"requires": requires}

    def test_met_when_any_allowed_value_is_in_the_list(self):
        t = self.technique(addons=["terrain"])
        self.assertEqual(catalog_schema.misfits(t, {"addons": ["dialogue", "terrain"]}), [])
        either = self.technique(addons=["a", "b"])
        self.assertEqual(catalog_schema.misfits(either, {"addons": ["b"]}), [])

    def test_absent_value_gives_one_reason_naming_it(self):
        t = self.technique(addons=["terrain"])
        for have in (["dialogue"], []):
            reasons = catalog_schema.misfits(t, {"addons": have})
            self.assertEqual(len(reasons), 1, reasons)
            self.assertIn("terrain", reasons[0])
            self.assertIn("addons", reasons[0])

    def test_list_matching_is_type_aware(self):
        self.assertTrue(catalog_schema.misfits(self.technique(flags=[True]), {"flags": [1]}))
        self.assertTrue(catalog_schema.misfits(self.technique(flags=[1]), {"flags": [True]}))
        self.assertTrue(catalog_schema.misfits(self.technique(flags=[0]), {"flags": [False]}))
        self.assertEqual(catalog_schema.misfits(self.technique(flags=[True]), {"flags": [False, True]}), [])
        self.assertTrue(catalog_schema.misfits(self.technique(addons=["a"]), {"addons": [["a"]]}))

    def test_scalar_facts_behave_as_before(self):
        t = self.technique(renderer=["forward_plus", "mobile"])
        self.assertEqual(catalog_schema.misfits(t, {"renderer": "mobile"}), [])
        self.assertEqual(catalog_schema.misfits(t, {"renderer": "gl_compatibility"}),
                         ['needs renderer to be one of ["forward_plus", "mobile"], but it is "gl_compatibility"'])
        self.assertEqual(catalog_schema.misfits(t, {}),
                         ['needs renderer to be one of ["forward_plus", "mobile"], but it is null'])
        self.assertTrue(catalog_schema.misfits(self.technique(has_scene_objects=[True]), {"has_scene_objects": 1}))

    def test_a_text_fact_is_not_searched_like_a_list(self):
        self.assertTrue(catalog_schema.misfits(self.technique(addons=["a"]), {"addons": "a.b"}))

    def test_fits_real_project_facts(self):
        facts, _ = project_facts.gather(TEMPLATE)
        self.assertEqual(catalog_schema.misfits(self.technique(renderer=["forward_plus"], has_scene_objects=[False]), facts), [])
        self.assertEqual(len(catalog_schema.misfits(self.technique(renderer=["mobile"], has_scene_objects=[True]), facts)), 2)


if __name__ == "__main__":
    unittest.main()
