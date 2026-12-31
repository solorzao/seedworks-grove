"""tools/program.py: a game becomes a program that somebody can be given (C8, C24).

No Godot is started here. What Godot and the finished program did stands in docs/engine-seams.md, and these tests put their words into
the mouth of stand-ins: a program is kept only when it was seen to run, and it holds what belongs into it and nothing else.
"""
import contextlib
import io
import json
import os
import sys
import zipfile
from pathlib import Path
from unittest import mock

from studio_case import Base
import godot_run
import program
import setup_computer

RUN = godot_run.run
HEADER = "Godot Engine v4.8.stable.mono.official.6b1d9928d - https://godotengine.org\n\n"
PLAYS = "tuning:  (defaults)\n"
RUN = godot_run.run
DEPS = '{"libraries": {"runtimepack.Microsoft.NETCore.App.Runtime.any-x64/10.0.16": {}}}'


class Program(Base):
    """A game, and a Godot that makes what it is told to."""

    def setUp(self):
        super().setUp()
        for name, text in {"game.json": '{"slug": "demo", "title": "Frog: the \\"Hop\\"?", "godot_version": "4.8.0"}', "game-map.json": "{}", "README.md": "",
                           "Game.csproj": "<Project/>", "project.godot": 'config/name="Frog"\n', "Assets/Game/Boot.cs": "", "Assets/Tests/BootTest.cs": "",
                           "Assets/Editor/add.gd": "", "Assets/levels.txt": "", "tests/.gdignore": "", "tests/tape.json": "", "docs/.gdignore": "",
                           "docs/design.md": "", "SimTests/.gdignore": "", "SimTests/Tests.cs": "", "tickets/.gdignore": "", "Game.slnx": "", "Frog.sln": ""}.items():
            (self.game / name).parent.mkdir(parents=True, exist_ok=True)
            (self.game / name).write_text(text, encoding="utf-8")
        self.parts = self.tmp / "parts"
        self.parts.mkdir()
        for name, *_ in setup_computer.PARTS.values():
            (self.parts / name).write_text("", encoding="utf-8")
        runtime = self.tmp / "packages" / "microsoft.netcore.app.runtime.any-x64" / "10.0.16"
        runtime.mkdir(parents=True)
        (runtime / "LICENSE.TXT").write_text("DOTNET'S OWN", encoding="utf-8")
        (runtime / "THIRD-PARTY-NOTICES.TXT").write_text("OF OTHERS", encoding="utf-8")
        self.seen, self.exported, self.said, self.deps, self.ran = {}, HEADER, HEADER + PLAYS, DEPS, 5.0
        for patch in (mock.patch.multiple(godot_run, windowless=self.windowless, run=self.run_, import_assets=lambda *_: None, build=lambda *_: None,
                                          _its_godot=lambda game: "godot", _commit=lambda game: "0a1b2c3"),
                      mock.patch.object(setup_computer, "part", lambda kind: self.parts / setup_computer.PARTS[kind][0]),
                      mock.patch.object(program.shutil, "which", return_value="dotnet"),
                      mock.patch.object(program.platform, "machine", return_value="x86_64"), mock.patch.object(program, "HERE", "linux")):
            patch.start()
            self.addCleanup(patch.stop)

    def windowless(self, godot, made, *args, timeout, log=None, **_):
        made = Path(made)
        if args[0] == "--script":
            self.seen["given"] = json.loads(Path(args[-1]).read_text(encoding="utf-8"))
            Path(self.seen["given"]["licences"]).write_text("GODOT'S OWN", encoding="utf-8")
            return godot_run.Ran(0, HEADER, "")
        self.seen["files"] = sorted(path.relative_to(made).as_posix() for path in made.rglob("*") if path.is_file())
        out = Path(args[-1])
        if self.exported == HEADER and out.suffix == ".zip":
            with zipfile.ZipFile(out, "w") as z:
                entry = zipfile.ZipInfo("Frog.app/Contents/MacOS/Frog")
                entry.external_attr = 0o100755 << 16
                z.writestr(entry, "x")
                z.writestr("Frog.app/Contents/Resources/data_Game/Game.deps.json", self.deps)
        elif self.exported == HEADER:
            out.write_text("x", encoding="utf-8")
            (out.parent / "data_Game").mkdir()
            (out.parent / "data_Game" / "Game.deps.json").write_text(self.deps, encoding="utf-8")
        return godot_run.Ran(0, self.exported, "")

    def run_(self, cmd, cwd, timeout, also=None, **_):
        if cmd[0] == "dotnet":
            return godot_run.Ran(0, "global-packages: %s\n" % (self.tmp / "packages"), "")
        self.seen["started"] = cmd
        self.seen["env"] = dict(os.environ, **also)
        self.seen["beside"] = sorted(path.name for path in Path(cwd).iterdir())
        return godot_run.Ran(0, self.said, "", self.ran)

    def test_a_setting_of_dotnet_that_this_computer_has_already_does_not_stop_the_start(self):
        """GitHub's Mac and Linux have DOTNET_NOLOGO, and there the finished program was never started."""
        with mock.patch.dict(os.environ, DOTNET_NOLOGO="1"):
            self.assertEqual(RUN([sys.executable, "-c", "pass"], self.tmp, 60, also={"DOTNET_NOLOGO": "", "dotnet_nologo": ""}).code, 0)

    def make(self, *more):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = program.main(["make", str(self.game), *more])
        return code, out.getvalue(), err.getvalue()

    def made(self):
        return sorted(path.name[len("demo-2026-12-31"):] for path in (self.root / "programs").glob("*"))

    def test_the_program_holds_the_game_and_every_licence_and_nothing_of_the_studio(self):
        before = {path: path.read_bytes() for path in self.game.rglob("*") if path.is_file()}
        code, out, err = self.make()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual({path: path.read_bytes() for path in self.game.rglob("*") if path.is_file()}, before)
        self.assertEqual(self.seen["files"], ["Assets/Game/Boot.cs", "Assets/levels.txt", "Game.csproj", "Game.sln", "project.godot"])
        self.assertEqual(self.made(), ["-linux.txt", "-linux.zip"])
        path = next((self.root / "programs").glob("*.zip"))
        self.assertTrue(out.endswith("The program: %s\n" % path), out)
        with zipfile.ZipFile(path) as z:
            modes = {entry.filename: entry.external_attr >> 16 & 0o777 for entry in z.infolist()}
            self.assertEqual(modes, {"Frog the Hop/Frog the Hop.x86_64": 0o755, "Frog the Hop/data_Game/Game.deps.json": 0o644, "Frog the Hop/LICENSES.txt": 0o644})
            texts = z.read("Frog the Hop/LICENSES.txt").decode("utf-8")
        for words in ("GODOT'S OWN", "DOTNET'S OWN", "OF OTHERS", program.LICENCE.read_text(encoding="utf-8")):
            self.assertIn(words, texts)

    def test_what_godots_own_list_leaves_out_is_named_too(self):
        """Godot's part for a Mac holds MoltenVK and the one for Windows a piece of Mesa. Both were found in it, and in no list of Godot's."""
        for kind, there, not_there in (("mac", "MoltenVK", "Mesa"), ("windows", "Mesa", "MoltenVK")):
            with self.subTest(kind):
                self.assertEqual(self.make("--for", kind)[0], 0)
                with zipfile.ZipFile(next((self.root / "programs").glob("*-%s.zip" % kind))) as z:
                    texts = z.read("Frog the Hop/LICENSES.txt").decode("utf-8")
                self.assertRegex(texts, there + r"[^\n]*\n(  \(c\) [^\n]+\n)+  Licence: (Apache-2\.0|Expat)\n")
                self.assertNotIn(not_there, texts)

    def test_it_names_no_folder_of_this_computer(self):
        """With .NET's names for a debugger in it the program held the whole path of the folder that it was built in: on Windows the
        person's own name stands in that."""
        self.make()
        self.assertIs(self.seen["given"]["options"]["dotnet/include_debug_symbols"], False)

    def test_it_is_started_as_somebody_would_who_has_nothing_of_all_this(self):
        with mock.patch.dict(os.environ, DOTNET_ROOT="/usr/share/dotnet", GODOT_BIN="/opt/godot"):
            out = self.make()[1]
        self.assertEqual(self.seen["beside"], ["Frog the Hop.x86_64", "LICENSES.txt", "data_Game"])
        self.assertIn("--headless", self.seen["started"])
        self.assertEqual({self.seen["env"][name] for name in ("PATH", "DOTNET_ROOT", "GODOT_BIN", "STUDIO_ROOT")}, {""})
        self.assertNotIn(self.seen["env"]["HOME"], ("", os.environ.get("HOME")))
        self.assertIn("It was started on this computer and ran for 5 seconds ", out)

    def test_a_computer_with_settings_of_its_own_for_dotnet_can_start_it(self):
        """GitHub's machines have DOTNET_NOLOGO set, and there every program that had been made ended in a traceback before its start."""
        with mock.patch.dict(os.environ, DOTNET_NOLOGO="1"):
            self.make()
            self.assertEqual(self.seen["env"]["DOTNET_NOLOGO"], "")
            ran = RUN([sys.executable, "-c", "import os; print(os.environ.get('DOTNET_NOLOGO'))"], self.tmp, 30, also={"DOTNET_NOLOGO": ""})
        self.assertEqual((ran.code, ran.out.strip() in ("", "None")), (0, True), ran)  # Windows knows no empty variable

    def test_one_that_does_not_run_is_not_kept(self):
        for said, words in ((HEADER + "ERROR: System.Exception: x\n" + PLAYS, "the finished program printed errors: ERROR: System.Exception: x"),
                            (HEADER, "nothing shows that the game's own code ran"), ("", "nothing is proven"),
                            (HEADER + "tuning: this game's tuning file cannot be used (not playing): x\n", "nothing shows that the game's own code ran")):
            with self.subTest(said):
                self.said = said
                code, _, err = self.make()
                self.assertEqual((code, self.made()), (1, []))
                self.assertIn(words, err)

    def test_one_that_closes_itself_at_once_is_not_kept(self):
        """It prints no error and says with which values it plays, and nobody could ever play it."""
        self.ran = 1.2
        code, _, err = self.make()
        self.assertEqual((code, self.made()), (1, []))
        self.assertIn("the finished program closed itself after 1.2 seconds", err)

    def test_what_godot_says_is_read_for_its_exit_code_is_0_all_the_same(self):
        for said, words in ((HEADER + "ERROR: Failed to export project\n", "making the program printed errors: ERROR: Failed to export"),
                            (HEADER + "\n", "made no program")):
            with self.subTest(said):
                self.exported = said
                code, _, err = self.make()
                self.assertEqual((code, self.made(), "started" in self.seen), (1, [], False))
                self.assertIn(words, err)

    def test_why_dotnet_could_not_build_it_is_said_and_the_internet_only_when_it_is_that(self):
        """Godot says "Failed to build project" and nothing more, also without the internet. Every failure was put down to the internet."""
        self.exported = HEADER + "ERROR: Export .NET Project: Failed to build project. Check MSBuild panel for details.\n"
        why = "the game does not build: Assets/Game/Boot.cs(1,1): error CS0103: x"
        with mock.patch.object(godot_run, "build", lambda made, more=(): why if more else None):
            self.assertIn("PROBLEM: %s\n" % why, self.make()[2])
        for said in (self.exported, HEADER + "ERROR: Failed to export project\n"):
            self.exported = said
            with mock.patch.object(godot_run, "build", lambda made, more=(): None):
                self.assertNotIn("internet", self.make()[2])

    def test_when_the_one_of_today_is_open_it_says_so_and_leaves_nothing_behind(self):
        self.make()
        with mock.patch.object(program.os, "replace", side_effect=PermissionError(13, "Access is denied")):
            code, _, err = self.make()
        self.assertEqual((code, self.made()), (1, ["-linux.txt", "-linux.zip"]))
        self.assertRegex(err, r"^PROBLEM: the program that was made today is open in another .* Close it there, and make the program once more\n$")

    def test_a_picture_whose_origin_nobody_knows_is_named_and_the_others_go_along(self):
        self.assertNotIn("Nobody has written down", self.make()[1])
        for name in ("Art/frog.png", "Art/log.PNG", "Sounds/water/splash.ogg", "theme.ttf"):
            (self.game / "Assets" / name).parent.mkdir(parents=True, exist_ok=True)
            (self.game / "Assets" / name).write_text("", encoding="utf-8")
        self.assertIn("\nNobody has written down where these come from: Assets/Art/frog.png, Assets/Art/log.PNG, "
                      "Assets/Sounds/water/splash.ogg, Assets/theme.ttf. ", self.make()[1])
        (self.game / program.ORIGINS).write_text(
            "Assets/Art/frog.png: made for this game\nAssets/theme.ttf: \nAssets/Sounds/: Ann Example, https://example.com, CC0\n", encoding="utf-8")
        self.assertIn("\nNobody has written down where these come from: Assets/Art/log.PNG, Assets/theme.ttf. ", self.make()[1])
        with zipfile.ZipFile(next((self.root / "programs").glob("*.zip"))) as z:
            self.assertIn("Assets/Sounds/: Ann Example, https://example.com, CC0", z.read("Frog the Hop/LICENSES.txt").decode("utf-8"))

    def test_one_without_dotnet_or_its_licence_is_not_given_away(self):
        for deps, words in (("{}", "holds no .NET"), (DEPS.replace("10.0.16", "10.0.17"), "the licence of .NET was not found")):
            with self.subTest(words):
                self.deps = deps
                code, _, err = self.make()
                self.assertEqual((code, self.made()), (1, []))
                self.assertIn(words, err)

    def test_one_for_another_computer_says_that_nobody_has_started_it(self):
        for kind, press in (("windows", "Run anyway"), ("mac", "Open Anyway")):
            with self.subTest(kind):
                code, out, err = self.make("--for", kind)
                self.assertEqual((code, err, "started" in self.seen), (0, "", False))
                self.assertIn("\nNobody has started it. ", out)
                self.assertNotIn("was started", out)
                self.assertIn(press, out)
                self.assertIn(next((self.root / "programs").glob("*-%s.txt" % kind)).read_text(encoding="utf-8"), out)
        with zipfile.ZipFile(next((self.root / "programs").glob("*-mac.zip"))) as z:
            self.assertEqual(z.getinfo("Frog the Hop/Frog.app/Contents/MacOS/Frog").external_attr >> 16, 0o100755)
        with mock.patch.object(program.platform, "machine", return_value="aarch64"):
            self.assertIn("\nNobody has started it. ", self.make()[1])

    def test_without_godots_own_part_it_says_what_to_fetch_and_how_big_it_is(self):
        (self.parts / setup_computer.PARTS["windows"][0]).unlink()
        code, _, err = self.make("--for", "windows")
        self.assertEqual((code, self.seen), (1, {}))
        for words in ("type: python tools/setup_computer.py --program windows\n", "37 MB", "53 MB more from nuget.org", "Say to Claude that it may fetch that"):
            self.assertIn(words, err)
