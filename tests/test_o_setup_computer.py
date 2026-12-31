"""tools/setup_computer.py: what it says of a computer, and how Godot gets there.

Somebody says to their Claude: clone this and get it running. Both of them go by what stands here: READY is said only when nothing is
missing, and behind whatever is missing stands the line that brings it.
"""
import ast
import contextlib
import errno
import hashlib
import http.client
import io
import itertools
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

from studio_case import REPO, Base
import factory_common as fc
import setup_computer as sc

TOOL = REPO / "tools" / "setup_computer.py"
WANTED = "4.8.7"  # no computer has it: these tests mind neither which Godot is here nor whether there is one
MONO = WANTED + ".stable.mono.official.0a1b2c3d4"


def program(path, prints, ends=0):
    """A stand-in for a program: it prints this, whatever it is asked, and ends with this code."""
    path = path.with_suffix(".cmd" if os.name == "nt" else "")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(("@echo %s\n@exit /b %d\n" if os.name == "nt" else "#!/bin/sh\necho %s\nexit %d\n") % (prints, ends), encoding="utf-8")
    path.chmod(0o755)
    return path


class Computer(Base):
    """A computer on which nothing is missing. Each test takes away what it is about."""

    def setUp(self):
        super().setUp()
        for name in ("CLAUDE_CODE_REMOTE", "AI_AGENT", "GODOT_BIN", *fc.OTHER_AGENTS):
            os.environ.pop(name, None)  # Base puts them back
        self.says = {"git --version": "git version 2.43.0.windows.1", "git rev-parse": ".git",
                     "git -c": "Ada Example <ada@example.com> 1766700000 +0100", "python -c": "3.13.1",
                     "dotnet --list-sdks": "8.0.404 [/x]\n10.0.101 [/x]", "claude --version": "2.1.358 (Claude Code)"}
        self.note = self.tmp / "here" / ".studio" / "godot.txt"
        self.note.parent.mkdir(parents=True)
        for patch in (mock.patch.multiple(sc, GODOT=WANTED, said=self.said, USUAL={"git": (), "dotnet": ()}),
                      mock.patch.object(fc, "godot_note", lambda: self.note)):
            patch.start()
            self.addCleanup(patch.stop)

    def said(self, *words):
        text = self.says[" ".join(words[:2])]
        return (text, "") if text else ("", "fatal: no\n\n\tgit config --global this")

    def told(self, *words):
        """(exit code, what is printed, what is printed as a problem)"""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sc.main(list(words))
        return code, out.getvalue(), err.getvalue()


class LookTests(Computer):
    def setUp(self):
        super().setUp()
        self.here = program(self.tmp / "godot", MONO)
        self.note.write_text("%s\n" % self.here, encoding="utf-8")

    def test_ready_when_nothing_is_missing(self):
        """Then it says how to go on, and that is another way for everybody: a window or a picture, and where a game may begin."""
        claude = {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "s1", "AI_AGENT": "claude-code_2-1-358_agent"}
        play, page = "python tools/godot_run.py play templates/godot-game\n", "dashboard/server.py"  # /run-studio opens the page
        itself, one = "/run-studio in the mode Auto", "/new-game with a name"
        picture = "python tools/godot_run.py picture templates/godot-game .studio/pong.png --ticks 200\n"
        stop, brought, typed = "An agent stops here", "   /cd %s\n" % REPO, " cd %s     and then: claude\n" % fc.typed(REPO, fc.TOOLS_DIR)
        for who, env, there, not_there in (
                ("a person in a terminal", {}, [play, stop, typed, itself], [page, picture, brought, one]),
                ("another maker's agent", {"CODEX_CI": "1"}, [play, stop, typed], [page, picture, brought]),
                ("Claude Code that was started elsewhere", claude, [play, stop, brought], [page, picture, typed]),
                ("Claude Code in the cloud", dict(claude, CLAUDE_CODE_REMOTE="true"),
                 [picture, stop, "a new session with this one repository and no other\n", one], [play, page, brought, typed, itself]),
                ("Claude Code with its guards", claude, [play, itself], [page, picture, stop, brought, typed, "a new session", one])):
            with self.subTest(who), mock.patch.dict(os.environ, env):
                if "with its guards" in who:
                    fc.note_guards("s1")
                code, out, err = self.told()
                self.assertEqual((code, err, re.findall(r"(?m)^  (\S+) ", out.partition("\n\n")[0])), (0, "", ["there"] * 7), out)
                ready = out.split("\n\n")[-1]
                self.assertTrue(ready.startswith("READY. "), ready)
                for words in ["  python tools/checks.py templates/godot-game --godot\n", *there]:
                    self.assertIn(words, ready)
                for words in not_there:
                    self.assertNotIn(words, ready)
                self.assertEqual([file for file in re.findall(r"python (\S+\.py)", ready) if not (REPO / file).is_file()], [])
                self.assertIn("a name for what git saves: Ada Example\n", out)
                self.assertNotIn("ada@example.com", out)  # what is printed goes into the conversation

    def test_what_is_missing_is_named_alone_and_with_a_line(self):
        git, python, net, godot, claude = ("git 2.38 or newer", "Python 3.11 or newer that answers to the word python", "the .NET 10 SDK",
                                           "Godot %s with C#" % WANTED, "Claude Code 2.1.358 or newer")
        old, plain = program(self.tmp / "old", "4.7.2.stable.mono.official.1"), program(self.tmp / "plain", WANTED + ".stable.official.1")
        first, older = ("click Start, ", " comes first on PATH. Click Start, ") if os.name == "nt" else ("ln -s ", "ln -s ")
        if os.name != "nt":
            os.environ["PATH"] = str(self.tmp)  # whatever answers to `python` on this computer
        for what, now, lines in (
                (git, {"git --version": ""}, ["https://git-scm.com/downloads"]),
                (git, {"git --version": "git version 2.34.1"}, ["https://git-scm.com/downloads"]),
                # git's own words, all of them: the folder may belong to somebody else, and then they name the line that helps
                ("this folder is one of git's", {"git rev-parse": ""}, ["fatal: no\n", " git config --global this\n", "`git clone`"]),
                ("a name for what git saves", {"git -c": ""},
                 [sc.LINE, "Seedworks Grove"]),
                (python, {"python -c": ""}, [first]), (python, {"python -c": "3.10.12"}, [older]),
                (net, {"dotnet --list-sdks": ""}, ["https://dotnet.microsoft.com/download/dotnet/10.0 (the SDK"]),
                (net, {"dotnet --list-sdks": "8.0.404 [/x]"}, ["(the SDK, not the runtime)"]),
                (net, {"dotnet --list-sdks": "11.0.100 [/x]"}, ["(the SDK, not the runtime)"]),
                (godot, {"note": ""}, [sc.LINE]),
                (godot, {"note": self.tmp / "gone"}, ["Godot is not where it should be: %s.\n" % (self.tmp / "gone"), sc.LINE]),
                (godot, {"note": old}, ["%s is Godot 4.7.2.\n" % old, sc.LINE]),
                (godot, {"note": plain}, ["this is the Godot without C#: %s.\n" % plain, sc.LINE]),
                (claude, {"claude --version": "2.1.300 (Claude Code)"}, [" claude update\n", "https://claude.com/claude-code"])):
            with self.subTest(what, now=now), mock.patch.dict(self.says, now):
                self.note.write_text("%s\n" % now.get("note", self.here), encoding="utf-8")
                code, out, _ = self.told()
                self.assertEqual((code, re.findall(r"(?m)^  MISSING  (.+)$", out)), (1, [what]), out)
                self.assertTrue(out.split("\n\n")[-1].startswith("NOT READY: 1 missing. "), out)
                for line in lines:
                    self.assertIn(line, out)
                self.assertNotIn("ada@example.com", out)

    def test_a_claude_code_that_nobody_can_ask_is_not_missing(self):
        """The desktop app brings its own and puts no `claude` on PATH. In a session AI_AGENT names the version, and older ones name none."""
        inside = {"CLAUDECODE": "1"}
        for env, typed, mark in (({}, "", "?"), (inside, "2.1.358", "?"), (dict(inside, AI_AGENT="claude-code_2-1-358_agent"), "", "there"),
                                 (dict(inside, AI_AGENT="claude-code_2-1-300_agent"), "2.1.358", "MISSING")):
            with self.subTest(env), mock.patch.dict(os.environ, env), mock.patch.dict(self.says, {"claude --version": typed}):
                code, out, _ = self.told()
                self.assertEqual((re.search(r"(?m)^  (\S+) +Claude Code ", out)[1], code), (mark, int(mark == "MISSING")), out)

    @unittest.skipIf(os.name == "nt", "for a Mac and Linux")
    def test_a_python_that_stands_first_and_does_not_answer(self):
        """As that of pyenv, when nobody has chosen a version. A link behind it on PATH is never asked."""
        shim = program(self.tmp / "shims" / "python", "pyenv: python: command not found", 127)
        for says in ("", "3.10.12"):
            with self.subTest(says), mock.patch.dict(self.says, {"python -c": says}), \
                    mock.patch.dict(os.environ, PATH=os.pathsep.join([str(shim.parent), "/usr/local/bin"])):
                out = self.told()[1]
                self.assertIn(" %s comes first on PATH. Let a newer one answer there (pyenv global " % shim, out)
                self.assertNotRegex(out, "ln -s|click Start|installer")

    def test_every_system_gets_lines_of_its_own(self):
        page = "https://git-scm.com/downloads"
        for system, name, machine, finds, there, not_there in (
                ("win32", "nt", "amd64", "",
                 ["winget install --id Git.Git --exact", "winget install --id Microsoft.DotNet.SDK.10 --exact", "start its installer once more", "It fetches 101 MB "],
                 ["apt-get ", "brew ", "ln -s ", "sudo ", "xcode-select "]),
                ("linux", "posix", "x86_64", "apt-get",
                 ["apt-get install -y git", "apt-get install -y dotnet-sdk-10.0", "ln -s ", "It fetches 98 MB "],
                 ["winget ", "brew ", "xcode-select ", "its installer"]),
                ("linux", "posix", "aarch64", "",  # Fedora has no apt-get
                 [page, "It fetches 94 MB "], ["apt-get ", "winget ", "brew ", "xcode-select "]),
                ("darwin", "posix", "arm64", "",
                 ["xcode-select --install", "https://dotnet.microsoft.com/", "ln -s ", "It fetches 97 MB "], ["winget ", "apt-get ", "brew ", "its installer"])):
            with self.subTest(system, finds=finds), contextlib.ExitStack() as stack:
                for patch in (mock.patch.dict(self.says, dict.fromkeys(self.says, "")),
                              mock.patch.object(sys, "platform", system), mock.patch.object(os, "name", name),
                              mock.patch.object(shutil, "which", lambda word: "/usr/bin/" + word if word == finds else None),
                              mock.patch.multiple(sc, HERE=sc.FILES[system, machine],  # the real godot() makes a Path, and that asks os.name
                                                  godot=lambda: (False, "Godot", sc.to_get_godot()))):
                    stack.enter_context(patch)
                lines = "\n".join(line for _, _, more in sc.look() for line in more)
            for words in [page, sc.LINE + "\n", *there]:
                self.assertIn(words, lines)
            for words in not_there:
                self.assertNotIn(words, lines)

    def test_what_is_installed_and_does_not_answer_yet(self):
        """An installer writes the new PATH down for windows that are opened later. To install it once more helps nobody."""
        for name, words in (("nt", "It is installed, but the window or the app that runs this was open before that."), ("posix", "ln -s ")):
            with mock.patch.dict(sc.USUAL, dotnet=("/no/such", str(TOOL))), mock.patch.object(shutil, "which", return_value=None), \
                    mock.patch.object(os, "name", name):
                lines = "\n".join(sc.how("dotnet"))
            self.assertIn(words, lines)
            self.assertNotRegex(lines, "winget |apt-get |brew |https:")

    def test_a_computer_of_a_kind_that_nobody_has_tried(self):
        self.note.unlink()
        with mock.patch.object(sc, "HERE", None):
            for words, said in ((["--godot"], 2), ([], 1)):
                text = " ".join(self.told(*words)[said].split())
                self.assertIn("Nobody has tried the studio on a computer of this kind (%s, " % sys.platform, text)
                self.assertIn("https://github.com/godotengine/godot/releases/tag/4.8-stable , unpack it, and name the program in it: "
                              "%s <the program>" % sc.LINE, text)
            self.assertEqual(self.told("--godot", str(self.here))[0], 0)


class GodotTests(Computer):
    def setUp(self):
        """The page of Godot's makers is a folder here, and what lies there a small .zip."""
        super().setUp()
        made, self.zip = program(self.tmp / "godot", MONO), self.tmp / "page" / "Godot.zip"
        self.zip.parent.mkdir()
        with zipfile.ZipFile(self.zip, "w") as z:
            z.write(made, "Godot_mono/" + made.name)
            z.writestr("Godot_mono/GodotSharp/a.dll", "x")
        digest = hashlib.sha512(self.zip.read_bytes()).hexdigest()
        patch = mock.patch.multiple(sc, PAGE=self.zip.parent.as_uri() + "/", HERE=("Godot.zip", "Godot_mono/" + made.name, 1, digest))
        patch.start()
        self.addCleanup(patch.stop)
        self.unpacked = "godot/%s/%s\n" % (WANTED, sc.HERE[1])

    def test_it_is_fetched_once_and_written_down(self):
        left, half = self.note.parent / "godot" / WANTED / "left.txt", self.note.parent / "new-ab12" / "godot.zip"  # by a run that was cut off
        for path in (left, half):
            path.parent.mkdir(parents=True)
            path.write_text("", encoding="utf-8")
        code, out, err = self.told("--godot")
        self.assertEqual((code, err), (0, ""), out)
        self.assertRegex(out, r"(?m)^  there    Godot %s with C#: " % re.escape(WANTED))
        self.assertEqual(self.note.read_text(encoding="utf-8"), self.unpacked)  # as a path from there on: the folder may be moved
        self.assertFalse(left.exists())
        self.assertEqual(sorted(p.name for p in self.note.parent.iterdir()), ["godot", "godot.txt"], "the download is taken away again")
        with mock.patch.object(sc, "fetch", side_effect=AssertionError("it is here already")):
            self.assertEqual(self.told("--godot")[0], 0)

    def test_one_that_is_on_this_computer_already(self):
        mine = program(self.tmp / "my games" / "godot", MONO)
        with mock.patch.object(sc, "fetch", side_effect=AssertionError("nothing has to be fetched")):
            for given, written in ((self.zip, self.unpacked), (mine, mine.as_posix() + "\n")):
                self.assertEqual(self.told("--godot", str(given))[::2], (0, ""))
                self.assertEqual(self.note.read_text(encoding="utf-8"), written)

    def test_what_is_refused_changes_nothing(self):
        mine, wrong = program(self.tmp / "mine", MONO), self.tmp / "wrong.zip"
        old, plain = program(self.tmp / "old", "4.7.2.stable.mono.official.1"), program(self.tmp / "plain", WANTED + ".stable.official.1")
        shutil.copy(self.zip, wrong)
        with zipfile.ZipFile(wrong, "a") as z:
            z.writestr("more.txt", "")
        self.note.write_text("%s\n" % (self.tmp / "gone"), encoding="utf-8")
        before, nowhere = self.kept(), (self.tmp / "nowhere").as_uri() + "/"
        for given, env, now, says in (
                ((), {}, {"PAGE": nowhere}, "A browser can fetch it too: %sGodot.zip . Then: %s <that file>" % (nowhere, sc.LINE)),
                ((), {}, {"HERE": (*sc.HERE[:3], "0" * 128)}, " is not the whole Godot.zip that Godot's makers published, so it was not unpacked."),
                ((wrong,), {}, {}, "%s is not the whole Godot.zip that Godot's makers published, so it was not unpacked." % wrong),
                ((self.tmp / "no.zip",), {}, {}, "it could not be unpacked ("),
                ((self.tmp / "no",), {}, {}, "there is no such file: %s" % (self.tmp / "no")),
                ((old,), {}, {}, "%s is Godot 4.7.2, and the studio works with %s" % (old, WANTED)),
                ((plain,), {}, {}, "this is the Godot without C#: %s" % plain),
                ((mine,), {"GODOT_BIN": str(old)}, {}, "the variable GODOT_BIN names %s, and goes before " % old),
                ((), {"GODOT_BIN": str(old)}, {}, "the variable GODOT_BIN names %s, and goes before " % old),
                ((mine,), {"STUDIO_ROLE": "builder"}, {}, "is not for an agent of the studio to choose (C8)")):
            with self.subTest(says), mock.patch.dict(os.environ, env), mock.patch.multiple(sc, **dict({"GODOT": WANTED}, **now)):
                code, out, err = self.told("--godot", *map(str, given))
                self.assertEqual((code, err[:9], err.count("\n")), (1, "PROBLEM: ", 1), err)
                self.assertIn(says, err)
                self.assertNotIn("READY", out)
                self.assertEqual(self.kept(), before)

    def kept(self):
        """Everything in .studio/."""
        return {path: path.read_bytes() for path in self.note.parent.rglob("*") if path.is_file()}

    def test_curl_brings_it_where_python_does_not(self):
        """The Python from python.org knows no certificates on a Mac before a script beside it was run, and nobody runs that."""
        def curl(cmd, **_):
            self.assertEqual((cmd[0], cmd[-1]), ("/usr/bin/curl", sc.PAGE + "Godot.zip"))
            if brings:
                shutil.copy(self.zip, cmd[cmd.index("-o") + 1])
            return subprocess.CompletedProcess(cmd, 0 if brings else 60)
        no = "CERTIFICATE_VERIFY_FAILED"
        for wrong in (urllib.error.URLError(no), http.client.BadStatusLine(no)):  # the second is no OSError
            for there, brings in ((None, False), ("/usr/bin/curl", False), ("/usr/bin/curl", True)):
                with self.subTest(there, brings=brings, wrong=wrong), mock.patch.object(sc.urllib.request, "urlopen", side_effect=wrong), \
                        mock.patch.object(shutil, "which", return_value=there), mock.patch.object(subprocess, "run", curl):
                    code, _, err = self.told("--godot")
                    self.assertEqual((code, self.note.exists()), (int(not brings), brings), err)
                    if not brings:
                        self.assertRegex(err, r"^PROBLEM: it did not come \(.*CERTIFICATE_VERIFY_FAILED.*\)\. A browser can fetch it too: ")
            self.note.unlink()

    def test_a_download_that_breaks_off_is_no_forged_file(self):
        half = io.BytesIO(b"PK")
        half.length = 7  # http.client counts what has not come, and raises nothing
        with mock.patch.object(sc.urllib.request, "urlopen", return_value=half), mock.patch.object(shutil, "which", return_value=None):
            self.assertRegex(self.told("--godot")[2], r"^PROBLEM: it did not come \(it broke off half way\)\. A browser can fetch it too: ")

    def test_a_godot_that_is_half_unpacked_is_not_there(self):
        """The disk was full. The program was written already, and the note of an earlier time named it: every tool would have started it."""
        def half(z, to):
            z.extract(sc.HERE[1], to)
            (to / sc.HERE[1]).chmod(0o755)
            raise OSError(errno.ENOSPC, "No space left on device")
        self.assertEqual(self.told("--godot")[0], 0)
        with mock.patch.object(zipfile.ZipFile, "extractall", half):
            code, _, err = self.told("--godot", str(self.zip))
        self.assertEqual(code, 1)
        self.assertRegex(err, r"^PROBLEM: it could not be unpacked \(.*No space left on device\)\n$")
        self.assertFalse(sc.godot()[0])


class PartTests(Computer):
    """Godot's own part of a finished program: one file out of an archive forty times as big."""

    def setUp(self):
        super().setUp()
        self.whole = self.tmp / "templates.tpz"
        with zipfile.ZipFile(self.whole, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("templates/other", "o" * 500)
            z.writestr("templates/linux", "l" * 500)
        with zipfile.ZipFile(self.whole) as z:
            entry = z.getinfo("templates/linux")
        first = entry.header_offset + 30 + len(entry.filename)
        self.piece = self.whole.read_bytes()[first:first + entry.compress_size]
        self.asked = []
        patch = mock.patch.dict(sc.PARTS, linux=("linux", first, entry.compress_size, hashlib.sha512(b"l" * 500).hexdigest(), 53))
        patch.start()
        self.addCleanup(patch.stop)

    def answers(self, data, status=206):
        def urlopen(asked, timeout):
            self.asked.append(asked.get_header("Range"))
            answer = io.BytesIO(data)
            answer.status = status
            return answer
        return mock.patch.object(sc.urllib.request, "urlopen", urlopen)

    def test_only_the_piece_that_is_needed_is_fetched_and_only_once(self):
        with self.answers(self.piece):
            for _ in range(2):
                code, _, err = self.told("--program", "linux")
                self.assertEqual((code, err), (0, ""))
        first = sc.PARTS["linux"][1]
        self.assertEqual(self.asked, ["bytes=%d-%d" % (first, first + len(self.piece) - 1)])
        self.assertEqual(sc.part("linux").read_bytes(), b"l" * 500)
        self.assertEqual([path.name for path in self.note.parent.iterdir()], ["godot"], "the download is taken away again")

    def test_curl_does_not_bring_the_whole_archive_in_place_of_the_piece(self):
        """A server may pass over the wish for a piece. curl then went on to the end of the 1185 MB, which nobody had said yes to."""
        def curl(cmd, **_):
            most = int(cmd[cmd.index("--max-filesize") + 1])
            self.assertEqual((cmd[cmd.index("-r") + 1], most), ("%d-%d" % (first, first + len(self.piece) - 1), len(self.piece)))
            return subprocess.CompletedProcess(cmd, 63)
        first = sc.PARTS["linux"][1]
        with self.answers(b"", 200), mock.patch.object(shutil, "which", return_value="/usr/bin/curl"), mock.patch.object(subprocess, "run", curl):
            code, _, err = self.told("--program", "linux")
        self.assertEqual((code, sc.part("linux").exists()), (1, False))
        self.assertIn("the whole file came", err)

    def test_a_browser_can_have_fetched_the_whole(self):
        with mock.patch.object(sc, "fetch", side_effect=AssertionError("it is here already")):
            self.assertEqual(self.told("--program", "linux", str(self.whole))[::2], (0, ""))
        self.assertEqual(sc.part("linux").read_bytes(), b"l" * 500)

    def test_what_is_not_the_file_of_godots_makers_is_not_kept(self):
        with mock.patch.object(shutil, "which", return_value=None):
            for data, status, env, says in ((self.piece[:-3], 206, {}, "is not the whole linux"), (b"<html>", 206, {}, "is not the whole linux"),
                                            (self.piece, 200, {}, "the whole file came"), (self.piece, 206, {"STUDIO_ROLE": "builder"}, "not for an agent")):
                with self.subTest(says), self.answers(data, status), mock.patch.dict(os.environ, env):
                    code, _, err = self.told("--program", "linux")
                    self.assertEqual((code, sc.part("linux").exists()), (1, False))
                    self.assertIn(says, err)

    def test_the_parts_are_those_of_the_studios_godot(self):
        self.assertEqual(sc.PARTS_FILE, "Godot_v%s_mono_export_templates.tpz" % sc.PAGE.rstrip("/").rpartition("/")[2])
        self.assertEqual(set(sc.PARTS), {"windows", "mac", "linux"})


class ProgramTests(Base):
    """Nothing is replaced here: these are the programs of this computer, or stand-ins that are really started."""

    def ran(self, *words):
        return subprocess.run([sys.executable, str(TOOL), *words], cwd=self.tmp, env=self.env, capture_output=True, encoding="utf-8",
                              timeout=300)

    def test_the_last_part_and_the_exit_code_say_the_same(self):
        ran = self.ran()
        self.assertEqual((ran.stderr, ran.stdout.split("\n")[0]), ("", "What the studio in %s needs of this computer:" % REPO))
        self.assertTrue(ran.stdout.split("\n\n")[-1].startswith(("READY. ", "NOT READY: ")[ran.returncode]), ran.stdout)
        self.assertEqual("  MISSING  " in ran.stdout, ran.returncode == 1)

    def test_an_agent_of_the_studio_does_not_choose_the_godot(self):
        """hooks/shell_guard.py writes `--as builder` into its command."""
        ran = self.ran("--as", "builder", "--godot", sys.executable)
        self.assertEqual((ran.returncode, ran.stdout), (1, ""))
        self.assertRegex(ran.stderr, r"^PROBLEM: which Godot is started is not for an agent of the studio to choose \(C8\)\.[^\n]*\n$")

    def test_a_name_that_git_makes_up_is_no_name(self):
        """On a Mac git takes the account's name and the computer's when nobody has chosen any, and they would stand in every commit."""
        with mock.patch.dict(os.environ, HOME=str(self.tmp), EMAIL="made@up.example", GIT_CONFIG_NOSYSTEM="1", XDG_CONFIG_HOME=str(self.tmp)):
            for name in [name for name in os.environ if name.startswith(("GIT_AUTHOR", "GIT_COMMITTER", "GIT_CONFIG_GLOBAL"))]:
                del os.environ[name]
            for chosen, what in (("", "a name for what git saves"), ("[user]\n\tname = Ada\n\temail = a@example.com\n", "a name for what git saves: Ada")):
                (self.tmp / ".gitconfig").write_text(chosen, encoding="utf-8")
                with mock.patch.object(sc, "ROOT", self.tmp):  # no repository, whose own settings could name somebody
                    self.assertIn((bool(chosen), what), [(there, what) for there, what, _ in itertools.islice(sc.look(), 3)])

    def test_git_gets_a_name_of_the_studios_in_this_folder_when_nobody_has_chosen_one(self):
        """The first run of a stranger could save nothing: git had no name, and the question for one stood unanswered in a window closed since."""
        settings = self.tmp / "settings"
        with mock.patch.dict(os.environ, GIT_CONFIG_GLOBAL=str(settings), GIT_CONFIG_NOSYSTEM="1"), mock.patch.object(sc, "ROOT", self.tmp):
            for name in [name for name in os.environ if name.startswith(("GIT_AUTHOR", "GIT_COMMITTER"))]:
                del os.environ[name]
            subprocess.run(["git", "init", "-q"], cwd=self.tmp, check=True)
            for chosen, name in (("[user]\n\tname = Ada\n\temail = a@example.com\n", "Ada"), ("", "Seedworks Grove")):
                settings.write_text(chosen, encoding="utf-8")
                with mock.patch.object(sc, "get_godot"), mock.patch.object(sc, "tell", return_value=0):
                    sc.main([])
                    self.assertEqual(sc.saves_as(), "Ada" if chosen else "")
                    sc.main(["--godot"])
                self.assertEqual((sc.saves_as(), settings.read_text(encoding="utf-8")), (name, chosen))

    def python(self, *path):
        """What it says of Python with this PATH: (whether it is there, the lines)."""
        with mock.patch.dict(os.environ, PATH=os.pathsep.join(map(str, path)), HOME=str(self.tmp / "my home")):
            return next((there, more) for there, what, more in sc.look() if what.startswith("Python "))

    def test_a_program_that_ends_badly_is_not_there_whatever_it_names(self):
        """pyenv puts a `python` on PATH that starts nothing before somebody has chosen one. It said that there is a Python 3.11."""
        for ends in (0, 127):
            program(self.tmp / "bin" / "python", "it exists in these versions: 3.11.4", ends)
            self.assertEqual(self.python(self.tmp / "bin")[0], ends == 0)

    @unittest.skipIf(os.name == "nt", "on Windows the installer does it, and no line")
    def test_the_line_that_is_printed_lets_python_answer(self):
        """An older one that answers already may come first on PATH. A link behind it was typed, and nothing had changed."""
        ours, older = self.tmp / "my home" / ".local" / "bin", self.tmp / "older"
        ours.mkdir(parents=True)
        program(older / "python", "3.8.10")
        for path in ((ours,), (ours, older)):
            there, lines = self.python(*path)
            self.assertFalse(there)
            subprocess.run(["sh", "-c", lines[0]], check=True, env=self.env)
            self.assertTrue(self.python(*path)[0], lines)
            (ours / "python").unlink()
        self.assertIn("%s comes first on PATH. " % (older / "python"), self.python(older, ours)[1][0])  # no link helps


class FileTests(unittest.TestCase):
    def test_each_file_is_the_godot_of_the_studio(self):
        wanted = json.loads((REPO / "studio.json").read_text(encoding="utf-8"))["godot_version"]
        release = wanted.removesuffix(".0") + "-stable"
        self.assertEqual((sc.GODOT, sc.PAGE), (wanted, "https://github.com/godotengine/godot/releases/download/%s/" % release))
        for (system, machine), (name, inside, _, digest) in sc.FILES.items():
            with self.subTest(system, machine=machine):
                stem = name.removesuffix(".zip")
                self.assertTrue(stem.startswith("Godot_v%s_mono_%s" % (release, {"win32": "win", "darwin": "macos"}.get(system, system))), name)
                self.assertEqual(inside, {"win32": "%s/%s_console.exe" % (stem, stem), "linux": "%s/%s" % (stem, stem.replace("linux_", "linux.")),
                                          "darwin": "Godot_mono.app/Contents/MacOS/Godot"}[system])
                self.assertRegex(digest, r"^[0-9a-f]{128}$")
        self.assertEqual(len({file[3] for file in sc.FILES.values()}), len(sc.FILES))

    def test_the_cloud_and_the_template_say_the_same(self):
        script = (REPO / "tools" / "cloud_setup.sh").read_text(encoding="utf-8")
        cloud = dict(re.findall(r"(?m)^(name|sum|program)=(\S+)$", script))
        self.assertIn('&& echo "$sum  $zip" | sha512sum -c --quiet; then\n    mkdir -p /opt/godot && unzip -q "$zip"', script)
        name, inside, _, digest = sc.FILES["linux", "x86_64"]
        self.assertEqual((cloud["name"] + ".zip", cloud["program"].replace("$name", cloud["name"]), cloud["sum"]), (name, inside, digest))
        game = (REPO / "templates" / "godot-game" / "Game.csproj").read_text(encoding="utf-8")
        self.assertIn("<TargetFramework>net%d.0</TargetFramework>" % sc.NET, game)

    def test_an_old_python_is_sent_away_with_one_plain_line(self):
        """It reads a whole file before it runs its first line: one sign that it does not know, and it speaks of a SyntaxError. Every tool and
        every hook comes by factory_common.py, so the same goes for all of them."""
        for path in sorted([*REPO.glob("tools/*.py"), *REPO.glob("hooks/*.py")]):
            with self.subTest(path.name):
                tree = ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 8))
                if path.name in ("setup_computer.py", "factory_common.py"):
                    first = list(itertools.takewhile(lambda node: not isinstance(node, ast.If), tree.body))
                    used = {getattr(node, "module", None) or node.names[0].name for node in first if hasattr(node, "names")}  # the imports
                    self.assertLessEqual(used, {"collections", "datetime", "errno", "io", "json", "os", "pathlib", "re", "stat", "sys",
                                                "time"})  # Python 3.8 has them
                    with mock.patch.object(sys, "version_info", (3, 8, 10, "final", 0)), self.assertRaises(SystemExit) as end:
                        runpy.run_path(str(path))
                    self.assertRegex(end.exception.code, r"^(NOT READY\. This is|The studio needs) Python 3\.[^\n]+$")


if __name__ == "__main__":
    unittest.main()
