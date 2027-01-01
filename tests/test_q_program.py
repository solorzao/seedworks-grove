"""tools/program.py: a game becomes a program that somebody can be given (C8, C24).

Godot is started here only to draw icons. What Godot and the finished program did stands in docs/engine-seams.md, and these tests put their words into
the mouth of stand-ins: a program is kept only when it was seen to run, and it holds what belongs into it and nothing else.
"""
import contextlib
import io
import json
import os
import struct
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from studio_case import REPO, Base
import godot_run
import letters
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
        self.icon, self.godots_icon, self.commit = "figure", False, "0a1b2c3"
        for patch in (mock.patch.multiple(godot_run, windowless=self.windowless, run=self.run_, import_assets=lambda *_: None, build=lambda *_: None,
                                          _its_godot=lambda game: "godot", _commit=lambda game: self.commit),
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
            Path(self.seen["given"]["told"]).write_text('{"home": "godot/app_userdata/Frog", "icon": "%s"}' % self.icon, encoding="utf-8")
            for size in (16, 32, 48, 64, 128, 256, 512, 1024):
                (Path(self.seen["given"]["icon"]) / ("%d.png" % size)).write_bytes(b"picture of %d" % size)
            return godot_run.Ran(0, HEADER, "")
        self.seen["files"] = sorted(path.relative_to(made).as_posix() for path in made.rglob("*") if path.is_file())
        self.seen["version"] = (made / "Assets/VERSION.txt").read_text(encoding="utf-8")
        out, options = Path(args[-1]), self.seen["given"]["options"]
        shown = b"" if self.godots_icon else Path(options.get("application/icon") or made / program.ICON).read_bytes()
        if self.exported == HEADER and out.suffix == ".zip":
            with zipfile.ZipFile(out, "w") as z:
                entry = zipfile.ZipInfo("Frog.app/Contents/MacOS/Frog")
                entry.external_attr = 0o100755 << 16
                z.writestr(entry, "x")
                z.writestr("Frog.app/Contents/Resources/data_Game/Game.deps.json", self.deps)
                z.writestr("Frog.app/Contents/Resources/icon.icns", shown)
        elif self.exported == HEADER:
            out.write_bytes(b"MZ" + shown)
            out.with_suffix(".pck").write_bytes(b"GDPC" + shown)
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
        self.assertEqual(self.seen["files"], ["Assets/Game/Boot.cs", "Assets/VERSION.txt", "Assets/levels.txt", "Game.csproj", "Game.sln",
                                              program.ICON, "project.godot"])
        self.assertEqual(self.made(), ["-linux.txt", "-linux.zip"])
        path = next((self.root / "programs").glob("*.zip"))
        self.assertTrue(out.endswith("The program: %s\n" % path), out)
        with zipfile.ZipFile(path) as z:
            modes = {entry.filename: entry.external_attr >> 16 & 0o777 for entry in z.infolist()}
            self.assertEqual(modes, {"Frog the Hop/" + name: 0o644 if name != "Frog the Hop.x86_64" else 0o755 for name in (
                "Frog the Hop.x86_64", "Frog the Hop.pck", "data_Game/Game.deps.json", "LICENSES.txt", "READ ME.txt")})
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
        self.assertEqual(self.seen["beside"], ["Frog the Hop.pck", "Frog the Hop.x86_64", "LICENSES.txt", "READ ME.txt", "data_Game"])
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

    def test_the_letters_of_the_game_go_along_with_their_whole_licence(self):
        (self.game / "Assets/Game/Art.cs").write_text(letters.KNOWN, encoding="utf-8")
        self.assertTrue(letters.lay(self.game, "adventure"))
        code, out, err = self.make()
        self.assertEqual((code, err), (0, ""))
        self.assertNotIn("Nobody has written down", out)
        with zipfile.ZipFile(next((self.root / "programs").glob("*.zip"))) as z:
            texts = z.read("Frog the Hop/LICENSES.txt").decode("utf-8")
        self.assertIn("Assets/Art/words.ttf: the font Almendra Bold, ", texts)
        self.assertIn((letters.SHELF / "adventure.txt").read_text(encoding="utf-8").strip(), texts)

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

    def readme(self, kind="linux"):
        with zipfile.ZipFile(next((self.root / "programs").glob("*-%s.zip" % kind))) as z:
            return z.read("Frog the Hop/READ ME.txt")

    def write(self, name, text):
        (self.game / name).write_text(text, encoding="utf-8")

    def test_read_me_says_what_whoever_gets_the_game_has_to_know(self):
        self.write(program.ABOUT, "A frog hops\nover a river.\r\n\r\nKeys\nSpace: hop\n\nMade by\nAnn Ex\u00e4mple\n\nKnown problems\n- It is %s.\n" % ("wet " * 30))
        self.write("Assets/Game/Frame.cs", "")
        for kind, press, folder in (("linux", "Frog the Hop.x86_64", "~/.local/share/godot/app_userdata"), ("windows", "Run anyway", "%APPDATA%\\Godot\\app_userdata"),
                                    ("mac", "Open Anyway", "~/Library/Application Support/Godot/app_userdata")):
            with self.subTest(kind):
                out = self.make("--for", kind)[1]
                data = self.readme(kind)
                self.assertEqual((data.startswith(b"\xef\xbb\xbf"), data.count(b"\r\n") == data.count(b"\n")), (kind == "windows",) * 2)  # the old Notepad
                text = data.decode("utf-8-sig").replace("\r\n", "\n")
                self.assertTrue(text.startswith("Frog the Hop\n============\n\nA frog hops over a river.\n\nHOW TO START IT\n1. "), text)
                self.assertIn("\nKEYS\nSpace: hop\nEscape: pause and settings\nM: sound off and on\nF11: the whole screen\nF9: report a problem\n\nKNOWN PROBLEMS\n- It is wet", text)
                self.assertIn("\n   %s\n3. Delete the folder Frog in there. " % folder, text)
                self.assertIn(press, " ".join(text.split()))
                self.assertRegex(text, r"\nMade by Ann Ex\u00e4mple\nVersion \d{4}-\d\d-\d\d, for ")
                self.assertLess(max(map(len, text.split("\n"))), 79)
                self.assertIn("\nREAD ME.txt in it says how to start it.\n", out)

    def test_what_nobody_has_written_down_is_left_out_and_nobody_is_named(self):
        pongs = self.tmp / "ABOUT.txt"
        pongs.write_text("Two paddles.\n\nKeys\nW: up\n", encoding="utf-8")
        for name, text in (("none", None), ("one that is empty", ""), ("the template's", "Two paddles.\r\n\r\nKeys\r\nW: up")):
            with self.subTest(name), mock.patch.object(program, "PONGS", pongs):
                if text is not None:
                    self.write(program.ABOUT, text)
                out, words = self.make()[1], self.readme().decode("utf-8")
                for left_out in ("KEYS", "KNOWN PROBLEMS", "Made by", "paddles", "F9", "Escape"):
                    self.assertNotIn(left_out, words)
                self.assertIn("but not what the game is about or its keys or who made it. Tell Claude, ", out)
                self.assertIn(" It names no known problem. If you know of one, tell Claude that too.\n", out)
        (self.game / program.ABOUT).unlink()
        self.write("Assets/Game/BugReporter.cs", "")
        self.make()
        self.assertIn("KEYS\nF9: report a problem\n\n", self.readme().decode("utf-8"))  # and no pause that an older game does not have

    def test_read_me_has_no_rubbish_in_whatever_way_about_was_saved(self):
        text = "Ein B\u00e4r fliegt.\r\n\r\nKeys\r\nSpace: fly\r\n\r\nMade by\r\n\u00c4nne\r\n\r\nKnown problems\r\n- \r\n\x00\x01\x1b\r\n"
        for saved in ("utf-8", "utf-8-sig", "utf-16", "cp1252"):  # Notepad offers all of them
            with self.subTest(saved):
                (self.game / program.ABOUT).write_bytes(text.encode(saved))
                self.make()
                words = self.readme().decode("utf-8")
                self.assertIn("\n\nEin B\u00e4r fliegt.\n\nHOW TO START IT\n", words)
                self.assertIn("\nKEYS\nSpace: fly\n\nHOW TO GET RID OF IT\n", words)
                self.assertIn("\nMade by \u00c4nne\n", words)
        (self.game / program.ABOUT).write_bytes("Ein B\u00e4r.\n\nMade by\n".encode("utf-8") + b"\xc4nne\n")  # one line alone is otherwise
        self.make()
        self.assertRegex(self.readme().decode("utf-8"), "\n\nEin B\u00e4r\\.\n\n(?s:.*)\nMade by \u00c4nne\n")

    def test_read_me_names_no_key_that_the_game_has_taken_from_the_frame(self):
        self.write("Assets/Game/Frame.cs", "//   Frame.M = false;   the same for M\n")
        self.write("Assets/Game/View.cs", "void _Ready()\n{\n    Frame.Escape = false;\n}\n")
        self.make()
        self.assertIn("\nKEYS\nM: sound off and on\nF11: the whole screen\nF9: report a problem\n\n", self.readme().decode("utf-8"))

    def test_on_windows_it_says_which_of_two_files_of_the_same_name_is_the_program(self):
        self.make("--for", "windows")  # Explorer hides .exe and .pck
        self.assertIn("the program Frog the Hop, the one with the picture. ", " ".join(self.readme("windows").decode("utf-8-sig").split()))

    def test_a_name_that_is_cut_does_not_end_in_a_blank(self):  # Windows makes no such folder
        self.write("game.json", json.dumps({"slug": "demo", "title": "a" * 59 + " b", "godot_version": "4.8.0"}))
        self.assertIn("a" * 59 + " for Linux, ", self.make()[1])

    def test_a_game_that_has_changed_on_the_same_day_gets_a_letter(self):
        versions = []
        for self.commit, kind in (("0a1b2c3", "linux"), ("0a1b2c3", "windows"), ("0a1b2c3", "linux"), ("4d5e6f7", "linux"), ("4d5e6f7+changes", "linux"),
                                  ("4d5e6f7+changes", "windows")):
            self.make("--for", kind)
            versions.append(self.seen["version"].strip()[10:])
        self.assertEqual(versions, ["", "", "", "b", "c", "d"])
        self.assertEqual(self.made(), ["-linux.txt", "-linux.zip", "-windows.txt", "-windows.zip", "b-linux.txt", "b-linux.zip", "c-linux.txt", "c-linux.zip",
                                       "d-windows.txt", "d-windows.zip"])

    def test_windows_shows_the_version_and_the_maker_that_stands_in_the_game(self):
        self.make("--for", "windows")
        self.assertRegex(self.seen["given"]["options"]["application/file_version"], r"^\d{4}\.[1-9]\d?\.[1-9]\d?\.0$")
        self.assertEqual(self.seen["given"]["options"]["application/company_name"], "")
        self.write(program.ABOUT, "A frog.\n\nMade by\nAnn Example\n")
        self.make("--for", "windows")
        self.assertEqual(self.seen["given"]["options"]["application/company_name"], "Ann Example")

    def test_one_with_godots_icon_or_without_read_me_is_not_kept(self):
        self.godots_icon = True
        for kind in program.KINDS:
            with self.subTest(kind):
                code, _, err = self.make("--for", kind)
                self.assertEqual((code, self.made()), (1, []))
                self.assertIn("the game's icon is not in the program", err)
        self.godots_icon = False
        with mock.patch.object(program, "_pack", lambda folder, kind, to, pack=program._pack: ((folder / program.README).unlink(), pack(folder, kind, to))):
            code, _, err = self.make()
        self.assertEqual((code, self.made()), (1, []))
        self.assertIn("READ ME.txt does not lie in the .zip as it was written", err)

    def test_from_what_the_icon_was_made_is_said(self):
        for self.icon, words in (("figure", "\nIts icon was made from a picture of the game. "), ("star", "\nIts icon was cut out of the picture of your north star. "), ("letter", "\nIts icon is a plain one, "), ("own", "")):
            out = self.make()[1]
            self.assertIn(words, out)
        self.assertNotIn("icon", out)

    def test_without_godots_own_part_it_says_what_to_fetch_and_how_big_it_is(self):
        (self.parts / setup_computer.PARTS["windows"][0]).unlink()
        code, _, err = self.make("--for", "windows")
        self.assertEqual((code, self.seen), (1, {}))
        for words in ("type: python tools/setup_computer.py --program windows\n", "37 MB", "53 MB more from nuget.org", "Say to Claude that it may fetch that"):
            self.assertIn(words, err)


@unittest.skipUnless(godot_run.binary(), "there is no Godot here")
class Icon(Base):
    """What tools/godot_program.gd draws. Whether it looks good was seen with eyes, for a frog, an owl, pancakes, ships and a race at breakfast."""

    def drawn(self, title, settings=None, also="", star="", **pictures):
        """({size: the picture}, from what it was made). What the copy's settings are then stands in self.project."""
        made = self.tmp / ("game-%d" % len(list(self.tmp.iterdir())))
        (made / "icon").mkdir(parents=True)
        (made / "project.godot").write_text('config_version=5\n[application]\nconfig/name="A: b"\n' + also, encoding="utf-8")
        for name, inside in pictures.items():
            (made / "Assets/Art").mkdir(parents=True, exist_ok=True)
            (made / "Assets/Art" / (name + ".svg")).write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-50 -50 100 100">%s</svg>' % inside, encoding="utf-8")
        given = made / "given.json"
        given.write_text(json.dumps({"platform": "Linux", "options": {}, "settings": settings or {}, "licences": str(made / "l.txt"), "title": title, "draft": "", "star": str(star),
                                     "icon": str(made / "icon"), "told": str(made / "told.json")}), encoding="utf-8")
        ran = godot_run.windowless(godot_run.binary(), made, "--script", str(program.SCRIPT), "--", str(given), timeout=60, log=made / "log")
        self.assertIsNone(godot_run.verdict(ran, "drawing the icon"))
        self.project = (made / "project.godot").read_text(encoding="utf-8")
        told = json.loads((made / "told.json").read_text(encoding="utf-8"))
        self.assertRegex(told["home"], r"^[Gg]odot/app_userdata/A- b$")  # Godot itself says under which name a game keeps its things
        found = {int(path.stem): path.read_bytes() for path in (made / "icon").iterdir()}
        self.assertEqual({size: struct.unpack(">2I", data[16:24]) for size, data in found.items()}, {size: (size, size) for size in {*program.ICO, *program.ICNS.values()}})
        return found, told["icon"]

    def test_the_window_begins_with_the_games_icon_and_not_with_godots_sign(self):
        icon, own = {"application/config/icon": "res://" + program.ICON}, (REPO / "docs/pictures/frog-crossing.png").as_posix()
        self.drawn("Frog", icon)
        for line in ('boot_splash/image="res://program-icon.png"', "boot_splash/stretch_mode=0", "boot_splash/bg_color=Color("):
            self.assertIn(line, self.project)
        self.drawn("Frog", icon, also='boot_splash/image="%s"\n' % own)
        self.assertIn('boot_splash/image="%s"' % own, self.project)
        self.assertNotIn("bg_color", self.project)

    def test_it_is_the_games_own_or_the_figure_called_like_the_game_or_its_letter(self):
        owl, mouse = '<circle r="30" fill="#e08020"/>', '<circle r="45" fill="#808890"/><circle r="9" fill="#fff"/><circle r="5" fill="#f00"/>'
        alone = self.drawn("The Owls", owl=owl)
        self.assertEqual(alone[1], "figure")
        self.assertEqual(self.drawn("The Owls", owl=owl, mouse=mouse, glow='<circle r="49" fill="#fff" opacity="0.3"/>'), alone)
        self.assertEqual(self.drawn("Night", owl=owl, mouse=mouse), self.drawn("Night", mouse=mouse))
        self.assertEqual(self.drawn("The Owls", owl=owl, icon=mouse)[1], "own")
        letters = [self.drawn(title) for title in ("Frog", "\u732b")]
        self.assertEqual([of for _, of in letters], ["letter"] * 2)
        self.assertNotEqual(letters[0][0], letters[1][0])

    def test_a_game_without_drawings_has_its_icon_out_of_its_north_star(self):
        star = REPO / "docs/pictures/frog-crossing.png"
        seen = self.drawn("Frog", star=star)
        self.assertEqual(seen[1], "star")
        self.assertNotEqual(seen[0], self.drawn("Frog")[0])
        self.assertEqual(self.drawn("The Owls", star=star, owl='<circle r="30" fill="#e08020"/>')[1], "figure", "its own drawings are in its style already")
