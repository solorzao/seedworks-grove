"""The pictures of a game: what the template brings for them, and what `new_game.py art` puts into a game that began before.

Needs neither Godot nor dotnet. What Godot draws of them is looked at by the boot test of the template and by tests/test_godot.py.
"""
import contextlib
import io
import os
import re
import shutil
import xml.etree.ElementTree as ET
from unittest import mock

from studio_case import REPO, Base
import godot_run
import new_game
import program

TEMPLATE = REPO / "templates" / "godot-game"
LINE = '<EmbeddedResource Include="Assets/Art/*.svg" LogicalName="Art/%(Filename)" />'


class TemplateTests(Base):
    def test_every_picture_can_be_placed_and_has_nothing_that_godot_leaves_out(self):
        pictures = sorted((TEMPLATE / "Assets/Art").glob("*.svg"))
        self.assertTrue(pictures)
        for path in pictures:
            with self.subTest(path.name):
                svg = ET.fromstring(path.read_text(encoding="utf-8"))
                x, y, wide, high = map(float, svg.get("viewBox").split())
                self.assertTrue(x < 0 < x + wide and y < 0 < y + high, "its 0,0 lies in the middle of it")
                self.assertEqual({part.tag.rpartition("}")[2] for part in svg.iter()} & {"text", "filter", "image", "style", "script"}, set())

    def test_they_go_into_the_program_and_godot_imports_none(self):
        self.assertIn(LINE, (TEMPLATE / "Game.csproj").read_text(encoding="utf-8"))
        self.assertEqual((TEMPLATE / "Assets/Art/.gdignore").read_bytes(), b"")
        made = self.tmp / "made"
        shutil.copytree(TEMPLATE, made, ignore=godot_run.LEFT_OUT)
        program._strip(made)
        self.assertTrue((made / "Assets/Art/ball.svg").is_file(), ".NET finds nothing to build into the finished program")
        self.assertFalse((made / "docs").exists() or (made / "SimTests").exists())

    def test_whoever_gets_the_program_reads_who_drew_them(self):
        self.assertEqual(program._origins(TEMPLATE)[1], [])

    def test_the_class_fits_every_game(self):
        """The puzzle with the pipes has tests that no file names the game of the template any more, and that no colour comes from outside its own list. White changes nothing."""
        art = (TEMPLATE / "Assets/Game/Art.cs").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"(?i)\b(?:pong|balls?|paddles?)\b|\bColors\.(?!White\b)|new Color\b", art), [])

    def test_the_technical_line_waits_for_f3(self):
        overlay = (TEMPLATE / "Assets/Game/DebugOverlay.cs").read_text(encoding="utf-8")
        self.assertRegex(overlay, r"private bool _visible;")
        self.assertIn('node.set(&"_visible", false)', godot_run.PICTURE.read_text(encoding="utf-8"), "older games show it from the start")


class OlderGameTests(Base):
    """`new_game.py art`, with a game that was made from the template as it was before."""

    def setUp(self):
        super().setUp()
        shutil.copytree(TEMPLATE, self.root / "templates" / "godot-game", ignore=godot_run.LEFT_OUT)
        self.old = self.root / "games" / "frog"
        shutil.copytree(TEMPLATE, self.old, ignore=godot_run.LEFT_OUT)
        shutil.rmtree(self.old / "Assets/Art")
        for name in ("Assets/ORIGINS.txt", "Assets/Game/Art.cs", "Assets/Game/Art.cs.uid"):
            (self.old / name).unlink()
        project = (self.old / "Game.csproj").read_text(encoding="utf-8")
        self.put("Game.csproj", re.sub(r"    <EmbeddedResource .*\n", "", project))

    def put(self, name, text):
        (self.old / name).parent.mkdir(parents=True, exist_ok=True)
        (self.old / name).write_bytes(text.encode("utf-8"))

    def files(self):
        return {path.relative_to(self.old).as_posix(): path.read_bytes() for path in self.old.rglob("*") if path.is_file()}

    def art(self, *words, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(new_game.main(["art", *(words or [str(self.old)])]), code, err.getvalue())
        return out.getvalue() + err.getvalue()

    def test_it_gets_what_it_lacks_and_the_second_time_nothing(self):
        before = self.files()
        said = self.art()
        after = self.files()
        self.assertEqual({name for name in after if after[name] != before.get(name)},
                         {"Game.csproj", "Assets/Game/Art.cs", "Assets/Game/Art.cs.uid", "Assets/Art/.gdignore", "Assets/ORIGINS.txt"})
        self.assertEqual(before.keys() - after.keys(), set())
        project = after["Game.csproj"].decode("utf-8")
        self.assertEqual(project.count(LINE), 1)
        self.assertEqual([item.tag for item in ET.fromstring(project).iter("EmbeddedResource")], ["EmbeddedResource"])
        self.assertEqual(re.sub(r"\s*<ItemGroup>\s*" + re.escape(LINE) + r"\s*</ItemGroup>", "", project), before["Game.csproj"].decode("utf-8"))
        for words in ("Assets/Game/Art.cs", "Game.csproj", "Assets/Art", "Assets/ORIGINS.txt", "git add games/frog/Assets/Game/Art.cs "):
            self.assertIn(words, said)
        self.assertEqual(self.art(), "Nothing to do: the game can draw pictures already.\n")
        self.assertEqual(self.files(), after)

    def test_what_is_there_already_stays(self):
        self.put("Assets/Game/Art.cs", "// its own")
        self.put("Assets/ORIGINS.txt", "Assets/hop.ogg: Ann Example, CC0")
        self.put("Game.csproj", (self.old / "Game.csproj").read_text(encoding="utf-8").replace("\n", "\r\n"))
        self.assertNotIn("Art.cs, which", self.art())
        after = self.files()
        self.assertEqual(after["Assets/Game/Art.cs"], b"// its own")
        self.assertEqual(after["Assets/ORIGINS.txt"].decode("utf-8").splitlines(), ["Assets/hop.ogg: Ann Example, CC0"] + (
            TEMPLATE / "Assets/ORIGINS.txt").read_text(encoding="utf-8").splitlines())
        self.assertEqual(after["Game.csproj"].count(b"\n"), after["Game.csproj"].count(b"\r\n"), "two kinds of line ends in one file")

    def test_pictures_that_godot_has_imported_there_are_not_taken_from_it(self):
        self.put("Assets/Art/frog.png", "x")
        self.put("Assets/Art/frog.png.import", "x")
        self.assertIn("it has imported pictures there", self.art())
        self.assertFalse((self.old / "Assets/Art/.gdignore").exists())
        self.assertIn("Nothing to do", self.art())

    def test_only_the_conversation_may(self):
        before = self.files()
        for role in ("builder", "qa"):
            with mock.patch.dict(os.environ, STUDIO_ROLE=role):
                self.assertTrue(self.art(code=1).startswith("BLOCKED [C5] "))
        self.assertEqual(self.files(), before)
        self.assertEqual([(e["type"], e["actor"], e["project"]) for e in self.log()], [("control.blocked", role, "frog") for role in ("builder", "qa")])

    def test_what_stands_in_a_comment_of_the_project_does_nothing(self):
        project = (self.old / "Game.csproj").read_text(encoding="utf-8")
        self.put("Game.csproj", project.replace("  <PropertyGroup>", "  <!-- %s before </Project> -->\n  <PropertyGroup>" % LINE, 1))
        self.assertIn("the line in Game.csproj", self.art())
        self.assertEqual(len(list(ET.fromstring((self.old / "Game.csproj").read_bytes()).iter("EmbeddedResource"))), 1)
        self.assertIn("Nothing to do", self.art())

    def test_pictures_that_are_in_the_program_by_another_name_are_not_found_there(self):
        own = (self.old / "Game.csproj").read_text(encoding="utf-8")
        for there, lacks in (('<EmbeddedResource Include="Assets/Art/*.svg" />', True),
                             ('<EmbeddedResource Include="Assets/Art/*.svg" LogicalName="Art/%(Filename)%(Extension)" />', True),
                             (r'<EmbeddedResource Include="Assets\Art\*.svg"><LogicalName>Art/%(Filename)</LogicalName></EmbeddedResource>', False)):
            with self.subTest(there):
                self.put("Game.csproj", own.replace("</Project>", "  <ItemGroup>%s</ItemGroup>\n</Project>" % there))
                self.assertEqual("the line in Game.csproj" in self.art(), lacks)
                made = (self.old / "Game.csproj").read_text(encoding="utf-8")
                self.assertEqual(('<EmbeddedResource Remove="Assets/Art/*.svg" />\n    ' + LINE in made), lacks, "the same file twice does not build")
                self.assertIn("Nothing to do", self.art())
        self.put("Assets/Game/Art.cs", "// its own, which knows them by other names")
        self.put("Game.csproj", own.replace("</Project>", '  <ItemGroup><EmbeddedResource Include="Assets/Art/*.svg" /></ItemGroup>\n</Project>'))
        self.assertIn("Nothing to do", self.art())

    def test_what_is_no_game_is_left_alone(self):
        self.assertIn("STOP this is no game", self.art(str(self.tmp), code=1))
        self.put("Game.csproj", "<Project />")
        before = self.files()
        with self.assertRaisesRegex(SystemExit, "^STOP nothing was changed: "):
            self.art()
        self.assertEqual(self.files(), before)

    def test_a_game_may_still_be_called_art(self):
        with mock.patch.object(new_game, "scaffold", side_effect=SystemExit("begun")) as begin, self.assertRaisesRegex(SystemExit, "begun"):
            new_game.main(["art", "--title", "Art"])
        self.assertEqual(begin.call_args[0][0], "art")


if __name__ == "__main__":
    import unittest
    unittest.main()
