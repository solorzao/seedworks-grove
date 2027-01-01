#!/usr/bin/env python3
"""Studio checks runner for a game directory.

Controls: C7 (static gate), C8 (boot smoke), C9 (determinism),
C25 (request contract), C27 (experiment contract), C28 (map contract). Also feeds
C16 (event log) by emitting `check.run` events when tools/studio_events.py exists.
Principles: machine-checked gates instead of trust; same checks for humans and agents.

Usage:
    python tools/checks.py <game_dir> [--controls C7,C8,C9,C25,C27,C28] [--godot] [--from-nothing] [--allow-skips]

C7  `dotnet build SimTests -warnaserror`, forbidden-API lint over Assets/Sim,
    no type there outside a namespace and no #if (the tests are built without
    Godot, so they would check other code than the game runs), a lint for C# 10+
    syntax anywhere in Assets/, nothing of the boot test outside Assets/Tests
    (it is built into the game), no file name that Windows cannot hold (a pull
    there would fail from then on), and game.json validated against
    tools/game_schema.py and, for the title, the version of Godot and the
    renderer, against the Godot project itself (tools/project_facts.py). The style of
    the game, its star and the line in docs/direction.md agree, and are what the
    person has taken (tools/star.py).
C8  SimTests unit tests, `--smoke --ticks=600` (with `--tuning=<file>` when the
    game has Assets/tuning.json, so the smoke run plays the
    game's own values; the detail then says "(game tuning)"). The exit code alone
    is never enough: a SimTests run that reports zero tests is a fail, or one
    that does not say exactly once how many passed, and so is a smoke run that
    does not say exactly once that it ran its 600 ticks.
    With --godot the game is also started in Godot, without a window
    (tools/godot_run.py): a copy of it is imported and built, and
    Assets/Tests/BootTest.cs (with EveryGame.cs) starts it, watches it tick, holds keys and replays
    its tape. That passes only if Godot is the version game.json names, ends by
    itself within its time limit with exit code 0, prints no error, and leaves a
    results file that carries this run's own id and says that at least one test
    ran and every test passed: "godot 4.8.0: 4/4 boot tests". Several Godots share
    the tests, and each of them has to end so. One that crashed by itself (a signal, no red
    test and no error before it) is started once more, and the line says so, also of a pass,
    and where its trace lies (.studio/crashes/ of the game). Nothing else is tried twice. Before it is
    started, its built code is read (tools/godot_names.py): it fails when a
    place in it makes one of Godot's names while the game runs, which in Godot
    4.8.0 can crash the game at random. Without --godot a pass ends in "not started in Godot".
    Godot is started also when a test of the rules or the smoke run is red: that stays a
    fail, and the line says both. Without a window nobody sees a colour, so when tests of the
    boot test ask whether there is one, the line says how many.
    For C7, C8 and C9 SimTests is built and run from SimTests.csproj alone. The
    files MSBuild and the compiler would take from the folders above it
    (Directory.Build.props, .targets and .rsp, Directory.Packages.props,
    .editorconfig, .globalconfig) are not read: they lie outside SimTests/ and
    could swap the tests for others. It is built in a new folder, so a build
    that lies in SimTests/ is never taken for the code as it is.
    In the copy of a ticket, where an agent works, a build or an import is taken from the last run when nothing that it goes by has changed
    (`prepare` in tools/godot_run.py). With --from-nothing everything is made anew, as `worktree.py verify` and `land` do, and as it is
    everywhere else.
C9  every tests/tapes/*.json replayed twice in separate processes; both hashes
    must match each other and tests/expected.json. A tape carries the tuning it
    was recorded with, so a replay is never given the game's tuning file.
C25 the studio catalog validated against tools/catalog_schema.py; every
    requests/*.json validated against tools/request_schema.py and the catalog;
    every ticket request_ref and every ticket id a request lists resolved, and
    the two agreeing. Needs neither dotnet nor Godot, so it is never skipped.
    The detail counts what was checked, for example "3 catalog topics valid;
    2 requests valid (1 approved, 1 draft); 4 tickets checked". A game with no
    request files passes and says "no requests". A catalog with no topics is
    a fail.
C27 every experiments/E-*.json validated against tools/experiment_schema.py and
    the limits in studio.json (budgets.experiment_variants and
    budgets.experiment_shortlist; the defaults when there is no studio.json);
    an approved plan and a results table still the ones tools/experiment.py
    pinned (a hand edit of either is a fail; the pins catch a careless edit
    and are not a signature); a record's request_ref naming a request that
    exists; every decided experiment's ticket and every ticket experiment_ref
    resolved, the two agreeing, the ticket's acceptance criteria still saying
    what the decided variant changes, and no such ticket done while its
    experiment was never applied; Assets/tuning.json, when
    there is one, exactly the values the experiment applied last wrote, and
    there when one is applied; tests/tapes/sample.json carrying those values
    as its "tuning" (none on the default values; the tape is read, not
    replayed). Needs neither dotnet nor Godot, so it is never skipped. The detail
    says what was found, for example "2 experiments valid (1 decided, 1 draft);
    tuning matches E-0001". A game with no experiments and no tuning file passes
    and says "no experiments; default values".
C28 the studio's game map (catalog/game-map.json) validated against
    tools/map_schema.py, and every guide a part names found in the catalog for
    the game's engine; the game's game-map.json, when it has one, validated and
    held to that map: no part the map does not have, a reason with every "not
    needed", and no part marked done while a request or ticket labelled with it
    is still open; every `part` label on a request or ticket naming a part of
    the map. A part the map has and the game's file lacks is read as "decide
    later" and is not a problem. Needs neither dotnet nor Godot, so it is never
    skipped. It never fails because parts are unfinished or undecided. The
    detail counts the parts, for example "23 parts (4 needed, 1 not needed, 18
    to decide); 2 marked done". A game with no game-map.json passes and says
    "no game map".

A check that could not run in full is SKIPPED, never PASS: dotnet missing (C7,
C8, C9), or --godot asked for while there is no Godot here. The last line is one of

    RESULT: PASS                        every requested check ran and passed
    RESULT: INCOMPLETE (skipped: C8)    nothing failed, but something did not run
    RESULT: FAIL (C7)                   at least one check failed (wins over skips)

Exit code 0 only for PASS. INCOMPLETE and FAIL exit 1; `--allow-skips` makes
INCOMPLETE exit 0 (the line still says INCOMPLETE). Exit 2 is a usage error:
an empty or unknown --controls list, or --godot without C8 in --controls.
Skipped checks are logged with event status "skipped".
Python stdlib only, Windows-safe (no shell=True).
"""
from __future__ import annotations

import argparse
import codecs
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import experiment_schema  # noqa: E402
import factory_common  # noqa: E402
import game_schema  # noqa: E402
import godot_names  # noqa: E402
import goes_on  # noqa: E402
import godot_run  # noqa: E402
import map_schema  # noqa: E402
import project_facts  # noqa: E402
import request_schema  # noqa: E402
import star  # noqa: E402
import story  # noqa: E402

# Every control this tool can run, in order.
NAMES = {"C7": "static gate", "C8": "boot smoke", "C9": "determinism", "C25": "request contract",
         "C27": "experiment contract", "C28": "map contract"}

# What a run without --controls does.
DEFAULT = tuple(NAMES)

# A type that using gives a short name, or whose members it lets one name without it.
_SHORT = r"\busing\s+(?:static\b|\w+\s*=)[^;{}()]*\b%s\s*;"
# A word that stands for a type, in front of the name of what is declared. A game may have a use of its own for the word:
# a method Random(), the Single and the Double of an enum.
_TYPE = r"(?<!\.)\b%s\s+(?!(?:is|as|and|or|in|when|switch|with)\b)\w+\s*[=;,(){]"

# After "namespace System": the helper an older compiler wants for record and init, and nothing else.
_FOR_RECORDS = (r"\s*\.\s*Runtime\s*\.\s*CompilerServices\s*\{\s*(?:using\s+System\s*\.\s*ComponentModel\s*;\s*)?(?:\[[^\[\]{}]*\]\s*)*"
                r"(?:(?:public|internal|static|sealed|abstract)\s+)*class\s+IsExternalInit\s*\{\s*\}\s*\}")

# Forbidden in Assets/Sim (checked on code with comments and strings blanked out). It goes by names, so it stops what is
# written by mistake or as a shortcut. Code that is out to deceive still finds a way, for one by a text (reflection).
FORBIDDEN = [
    (r"\bGodot(?:Sharp|Tools|Plugins)?\b", "Godot"),
    # The types below are found by their name or as System.<name>, so System itself must not go by another one. In a
    # namespace of that name it need not be named at all. The one type that records need in an older C# must stand in there.
    (r"\bnamespace\s+System\b(?!" + _FOR_RECORDS + r")|\busing\s+\w+\s*=\s*(?:global\s*::\s*)?System\s*;", "System under another name"),
    (r"\bSystem\s*\.\s*Random\b|\bnew\s+Random\b|\bRandom\s*\.\s*Shared\b|" + _SHORT % "Random" + "|" + _TYPE % "Random", "System.Random"),
    (r"\bRandomNumberGenerator\b", "RandomNumberGenerator"),
    (r"\bDateTime(?:Offset)?\b", "DateTime"),
    (r"\bfloat\b|\bSystem\s*\.\s*Single\b|" + _TYPE % "Single", "float"),
    (r"\bdouble\b|\bSystem\s*\.\s*Double\b|" + _TYPE % "Double", "double"),
    # 0.5 is a double and 1f a float without a word about it. (1.5m is a decimal, which is worked out the same everywhere.)
    (r"(?<![\w.])(?:\d[\d_]*)?\.\d[\d_]*(?:[eE][+-]?\d[\d_]*)?(?![\d_eEmM])|(?<![\w.])\d[\d_]*(?:[eE][+-]?\d[\d_]*[fFdD]?|[fFdD])\b",
     "floating point number"),
    (r"\bMathF\b|\bMath\s*\.\s*(?:Sqrt|Cbrt|Pow|Exp|Log(?:2|10)?|(?:Sin|Cos|Tan|Asin|Acos|Atan)h?|Atan2|PI|E)\b", "Math in floating point"),
    (r"\bSystem\s*\.\s*Numerics\b(?!\s*\.\s*BigInteger\b)", "System.Numerics"),  # its vectors are made of floats
    (r"\bThread\b", "Thread"),
    (r"\bTask\b", "Task"),
    (r"\bSystem\s*\.\s*Threading\b", "System.Threading"),
    (r"\bSystem\s*\.\s*Timers\b", "System.Timers"),
    (r"\bSystem\s*\.\s*Environment\b|\bEnvironment\s*\.|" + _SHORT % "Environment", "Environment"),  # Exit(0) ends a test run unseen
    # The checks go by the lines the test program prints: a line of the simulation's own could pass for one. What is named
    # here prints or reads. A ship in a game may have a Console with an OpenDoor.
    (r"\bSystem\s*\.\s*Console\b|\bConsole\s*\.\s*(?:Write(?:Line)?|Read(?:Line|Key)?|(?:Set)?(?:Out|Error|In)|OpenStandard\w+)\b|"
     + _SHORT % "Console", "Console"),
    (r"\bAppDomain\b|\bAssemblyLoadContext\b", "AppDomain"),  # code that runs when the test program ends
    # Stopwatch and Process, and what one build runs and another leaves out: Debug.Assert, [Conditional].
    (r"\bSystem\s*\.\s*Diagnostics\b(?!\s*\.\s*CodeAnalysis\b)", "System.Diagnostics"),
    (r"\bDllImport\b", "DllImport"),
    (r"\b(?:LibraryImport|NativeLibrary|GetDelegateForFunctionPointer)\b", "native code"),
    (r"\bMicrosoft\b", "a Microsoft namespace"),  # VisualBasic has a random number, a clock and an end of the program of its own
    (r"\bSimTests\b", "SimTests"),  # names put in there win over the ones the tests mean, and the tests can be changed from there
    (r"\bGuid\s*\.\s*NewGuid\b|" + _SHORT % "Guid", "Guid.NewGuid"),
]

# The boot test is built into the game, and its classes are `partial`, for Godot asks for that: a part of one that stood in the
# game's own code could put a Check of its own before the one that the tests mean.
BOOT_TEST = [(r"\b(?:BootTest|EveryGame)\b|\bnamespace\s+(?:Game\s*\.\s*)?Tests\b", "the boot test, which only Assets/Tests may name")]

# C# 10+ syntax. Godot could compile it. SimTests holds to C# 9, and the lints above were written and tested for that.
CSHARP10 = [
    (r"\bnamespace\s+[\w.]+\s*;", "file-scoped namespace"),
    (r"\bglobal\s+using\b", "global using"),
    (r"\brecord\s+struct\b", "record struct"),
    (r"\bRAW_STRING\b", "raw string literal"),  # marker injected by strip_cs
]

# Code the compiler leaves out or takes in by a symbol. What it leaves out is no code, so a /* there opens no comment.
_CONDITIONAL = re.compile(r"^[^\S\n]*#[^\S\n]*(if|elif|else|endif|define|undef)\b", re.M)


# --------------------------------------------------------------------------- C# lexing
_DIRECTIVE = re.compile(r"(?:\A|\n)[^\S\n]*#[^\n]*")  # #region, #if and the like: no code to the end of the line
_SECTION = re.compile(r"^[^\S\n]*#[^\S\n]*(?:if|elif|else|endif)\b[^\n]*", re.M)  # a symbol decides whether what follows is code
_RAW = re.compile(r'\$*("{3,})')
_INTERPOLATED = re.compile(r'\$@?"|@\$"')


def _blank(text: str) -> str:
    return "".join("\n" if ch == "\n" else " " for ch in text)


def strip_cs(text: str) -> str:
    """Blank out comments, string and char literals (keeping the line ends).

    Raw string literals (three or more quotes) are replaced with the marker
    RAW_STRING so the C# 10 lint can find them. The code between the {} of an
    interpolated string is code like any other, so it stays.
    """
    return _strip(text, 0, False)[0]


def _strip(text: str, i: int, hole: bool, section: bool = False) -> tuple[str, int]:
    """strip_cs from i on: what is left, and where it ended. A hole of an interpolated string ends at its }, or at the :
    that starts its format, a section with its first #if, #elif, #else or #endif, and anything else at the end of the
    text. Of such a line a # is left, so that nobody takes the names on both sides of it for neighbours."""
    out: list[str] = []
    depth, n = 0, len(text)
    while i < n:
        c = text[i]
        start = i
        if hole:
            if text.startswith("::", i):
                out.append("::")
                i += 2
                continue
            if depth == 0 and c in ":}":
                break
            depth = max(0, depth + (c in "([{") - (c in ")]}"))
        directive = _DIRECTIVE.match(text, i) if c == "\n" or i == 0 else None
        raw = _RAW.match(text, i) if c in '$"' else None
        if directive:
            i = directive.end()
            out.append(_blank(directive.group()))
            if _SECTION.search(directive.group()):
                out[-1] = out[-1][:-1] + "#"
                if section:
                    break
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end == -1 else end
            out.append(_blank(text[start:i]))
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            out.append(_blank(text[start:i]))
        elif raw:
            end = text.find(raw.group(1), raw.end())
            i = n if end == -1 else end + len(raw.group(1))
            out.append(" RAW_STRING " + "\n" * text.count("\n", start, i))
        elif c in "$@" and _INTERPOLATED.match(text, i):
            kept, i = _interpolated(text, i)
            out.append(kept)
        elif text.startswith('@"', i):  # verbatim: only "" escapes; may span lines
            i += 2
            while i < n:
                if text.startswith('""', i):
                    i += 2
                elif text[i] == '"':
                    i += 1
                    break
                else:
                    i += 1
            out.append(_blank(text[start:i]))
        elif c in "\"'":
            i += 1
            while i < n and text[i] != c and text[i] != "\n":
                i += 2 if text[i] == "\\" else 1
            i = min(i + (text[i:i + 1] == c), n)
            out.append(_blank(text[start:i]))
        else:
            out.append(c)
            i += 1
    return "".join(out), i


def _interpolated(text: str, i: int) -> tuple[str, int]:
    """The interpolated string that starts at i with only the code between its {} left, and where it ended."""
    j, n = text.index('"', i) + 1, len(text)
    verbatim = "@" in text[i:j]
    out = [" " * (j - i)]

    def step() -> str:  # one character of the string itself, or two that stand for one
        two = text[j:j + 2]
        return two if two in ("{{", "}}") or (two == '""' if verbatim else two[:1] == "\\") else text[j]

    while j < n:
        said = step()
        if said == "\n" and not verbatim:  # cut off: a plain one ends with its line
            break
        out.append(_blank(said))
        j += len(said)
        if said == '"':
            break
        if said != "{":
            continue
        code, j = _strip(text, j, True)
        out.append(code)
        while j < n and text[j] != "}":  # the format, from its colon on
            said = step()
            if said == '"' or (said == "\n" and not verbatim):
                break
            out.append(_blank(said))
            j += len(said)
    return "".join(out), j


RULES_LIMIT = 180  # seconds for one start of the rules' own program, which takes about two, and of its tests for each of them
RULES_MOST = 3600  # seconds for all of its tests, whatever they say
_CODE_PAGE = "mbcs" if os.name == "nt" else "cp1252"  # of this computer; the compiler takes the western one where there is none


def _encoding(raw: bytes) -> str:
    """What the compiler takes a file to be written in: UTF-16 by its byte order mark, else UTF-8, and where it is not
    that, the code page of the computer."""
    if raw[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        return "utf-16"
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return _CODE_PAGE
    return "utf-8-sig"


def _text(path: Path) -> str:
    """A C# file as the compiler reads it: ^Z is a blank, and an invisible sign, such as a zero width space, is passed
    over. A byte order mark further on is one of these after a name, and a blank anywhere else."""
    raw = path.read_bytes()
    text = raw.decode(_encoding(raw), errors="replace").replace("\r\n", "\n").replace("\r", "\n").replace("\x1a", " ")
    if text.isascii():
        return text
    text = re.sub("[\x85\u2028\u2029]", "\n", text)  # C# ends a line, and a // comment, at these too
    text = "".join(ch for ch in text if ch == "\ufeff" or unicodedata.category(ch) != "Cf")
    return re.sub(r"(?<=\w)\ufeff+", "", text).replace("\ufeff", " ")


def _code(path: Path) -> str:
    """strip_cs of a file, with each name as the compiler takes it. (What stood in strings is gone by then.)"""
    return _names(strip_cs(_text(path)))


def _names(code: str) -> str:
    """Each name as the compiler takes it: without an @ in front and \\u escapes, also not one of an invisible sign."""
    code = re.sub(r"\\(?:u([0-9a-fA-F]{4})|U000([0-9a-fA-F]{5}))", lambda m: chr(int(m[1] or m[2], 16)), code)
    if not code.isascii():
        code = "".join(ch for ch in code if unicodedata.category(ch) != "Cf")
    return re.sub(r"@(?=\w)", " ", code)


def _sections(text: str) -> list[str]:
    """What the compiler may take for code, whatever the symbols are, in pieces that end with an #if, #elif, #else or
    #endif. It passes over what a symbol switches off, so a /* in there opens no comment for it. After the first of these
    lines code may therefore begin anew behind each later one, also behind one that would be part of a comment or a text
    if all before it was code. A piece begins with the line ends that stand before it, so each line keeps its number."""
    first, end = _strip(text, 0, False, True)
    return [first] + ["\n" * text.count("\n", 0, m.end()) + _strip(text, m.end(), False, True)[0]
                      for m in _SECTION.finditer(text) if m.end() >= end]


def lint_file(path: Path, patterns: list[tuple[str, str]]) -> list[str]:
    """What the patterns find in the code of a C# file, one line for each name and line, in the order of the file."""
    found: dict[tuple[int, str], int] = {}
    for code in map(_names, _sections(_text(path))):
        for order, (regex, label) in enumerate(patterns):
            for m in re.finditer(regex, code):  # the whole piece: a name may be split over two lines
                found.setdefault((code.count("\n", 0, m.start()) + 1, label), order)
    return [f"{path.name}:{line}: {label}" for (line, label), _ in sorted(found.items(), key=lambda f: (f[0][0], f[1]))]


def outside_namespace(path: Path) -> list[str]:
    """The types of a C# file that stand outside any namespace: they win over types of the same name that the tests import."""
    code, depth, found = _code(path), 0, []
    for m in re.finditer(r"[{}]|\b(?:class|struct|interface|enum|delegate|record)\b", code):
        if m.group() in "{}":
            depth = depth + 1 if m.group() == "{" else max(0, depth - 1)
        elif depth == 0:
            line = code.count("\n", 0, m.start()) + 1
            found.append(f"{path.name}:{line}: {m.group()}")
    return found


def conditional(path: Path) -> list[str]:
    """The lines of a C# file that let a symbol decide what is code. Looked for in the file as it stands, before
    anything is taken for a comment, so one inside a comment counts too."""
    text = _text(path)
    return [f"{path.name}:{text.count(chr(10), 0, m.start()) + 1}: #{m[1]}" for m in _CONDITIONAL.finditer(text)]


_NOT_ON_WINDOWS = re.compile(r"""(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?|.*[<>:"|?*\\\0-\x1f].*|.*[. ]""", re.I | re.S)


def names_not_for_windows(game: Path) -> list[str]:
    """Files and folders that a computer with Windows cannot hold beside the others. Git brings in nothing there any more once
    such a name is committed, and the person at that computer cannot rename what never arrives."""
    seen: dict[str, str] = {}
    problems = []
    for folder, folders, files in os.walk(game):
        folders[:] = sorted(name for name in folders if name not in (".git", ".godot", ".studio", ".worktrees", "bin", "obj"))
        for name in folders + sorted(files):
            path = Path(folder, name).relative_to(game).as_posix()
            twin = seen.setdefault(path.lower(), path)
            if _NOT_ON_WINDOWS.fullmatch(name):
                problems.append(f"Windows cannot hold a file or folder of this name, so give it another one: {ascii(path)}")
            elif twin != path:
                problems.append(f"to Windows these two names are one, so give one of them another: {ascii(twin)} and {ascii(path)}")
    return problems


# --------------------------------------------------------------------------- helpers
class Runner:
    def __init__(self, game: Path) -> None:
        self.game = game
        self.dotnet = shutil.which("dotnet")
        self._built: tuple[bool, str] | None = None
        self._folder = ""  # where build() put it
        self.shelf: Path | None = None  # where builds are kept for the next run (godot_run.SHELF), while an agent works

    @property
    def csproj(self) -> Path:
        return self.game / "SimTests" / "SimTests.csproj"

    def run(self, cmd: list[str], timeout: int = godot_run.BUILD_LIMIT, **how) -> subprocess.CompletedProcess:
        return godot_run.completed(cmd, self.game, timeout, **how)

    def build(self) -> tuple[bool, str]:
        """Build SimTests once per invocation, warnings as errors, in a new folder."""
        if self._built is None:
            self._folder = factory_common.build_folder()
            of = self._goes_by() if self.shelf else None
            if of and self._kept_before(of):
                self._built = (True, "")
                return self._built
            p = self.run([self.dotnet, "build", str(self.csproj), "-warnaserror", "-nologo", "-nodeReuse:false", "-v:q",
                          "--artifacts-path", self._folder, "-p:AssemblyName=SimTests",  # simtests() starts it by this name, whatever the game calls it
                          *factory_common.DOTNET_BUILD_ALONE])
            text = (p.stdout + p.stderr).strip()
            self._built = (p.returncode == 0, godot_run.build_errors(text, self.game, "error|warning") or text[-300:])
            if of and self._built[0]:
                its = [name for name in godot_run.everything(self._folder) if name.startswith("bin/")]
                godot_run.put(self.shelf, "rules", of, self._folder, its)
        return self._built

    def _goes_by(self) -> str | None:
        """All that the build of SimTests goes by, with warnings as errors: when in doubt every file of the game. None when that cannot be known."""
        def names(folder: str, out: tuple = ()) -> list[str]:  # a .user file counts, too, and so does what lies in Assets/Sim/obj: it is compiled
            return [f"{folder}/{name}" for name in godot_run.everything(self.game / folder) if not name.startswith(out)]
        try:
            its = godot_run.is_the_templates(self.game, "SimTests/SimTests.csproj")
            files = [*names("SimTests", ("bin/", "obj/")), *names("Assets/Sim")] if its else names(
                ".", (".studio/", ".git/", ".godot/", "bin/", "obj/", "SimTests/bin/", "SimTests/obj/"))
            return godot_run.sum_of(godot_run.dotnet_here(self.game), str(self.game), godot_run._prints(self.game, files),
                                    godot_run._prints(Path(__file__).parent, ["checks.py", "factory_common.py"]))
        except OSError:
            return None

    def _kept_before(self, of: str) -> bool:
        try:
            return godot_run.take(self.shelf, "rules", of, self._folder)
        except OSError:
            self._folder = factory_common.build_folder()
            return False

    def simtests(self, *args: str) -> subprocess.CompletedProcess:
        """Start what build() has made. Not with `dotnet run`: that reads the whole project again each time, for up to a second."""
        cmd = [self.dotnet, str(Path(self._folder, "bin", "SimTests", "debug", "SimTests.dll")), *args]
        if args:
            return self.run(cmd, RULES_LIMIT)
        # The tests say which of them has ended. As long as one does now and then, they go on
        ended, last = [], [time.monotonic()]

        def watch(line):
            test = re.match(r"  (?:PASS|FAIL)  (.*)", line)
            if test:
                ended.append(test[1].strip())
                last[0] = time.monotonic()
                goes_on.at(f"{len(ended)} tests of the rules have ended")
        try:
            return self.run(cmd, RULES_MOST, watch=watch, quiet=lambda: time.monotonic() - last[0] >= RULES_LIMIT)
        except subprocess.TimeoutExpired as e:
            e.stood = f"the test after \"{ended[-1]}\"" if ended else "the first test"
            raise


# --------------------------------------------------------------------------- controls
def check_c7(r: Runner) -> tuple[str, str]:
    problems: list[str] = []
    sim_files = sorted((r.game / "Assets" / "Sim").rglob("*.cs"))
    if not sim_files:
        return "fail", "no .cs files under Assets/Sim"
    for f in sim_files:
        if _encoding(f.read_bytes()) == _CODE_PAGE:
            problems.append(f"not saved as UTF-8, so what it says is up to the computer it is built on: {f.name}")
        problems += [f"forbidden API {p}" for p in lint_file(f, FORBIDDEN)]
        problems += [f"type outside any namespace {p}" for p in outside_namespace(f)]
        problems += [f"code that depends on a symbol {p}" for p in conditional(f)]
    for f in sorted((r.game / "Assets").rglob("*.cs")):
        problems += [f"C# 10+ {p}" for p in lint_file(f, CSHARP10)]
        if f.relative_to(r.game).parts[:2] != ("Assets", "Tests"):
            problems += [f"forbidden in the game {p}" for p in lint_file(f, BOOT_TEST)]
    problems += names_not_for_windows(r.game)
    problems += game_schema.validate_file(r.game / "game.json")
    problems += project_facts.drift(r.game)
    problems += [f"{story.FILE}, which the tech-lead mends: {fault}" for fault in story.faults(r.game)]
    problems += star.faults(r.game)
    around, look = star.around(r.game)
    problems += around

    if r.dotnet is not None:
        ok, detail = r.build()
        if not ok:
            problems.append("dotnet build failed: " + detail)
    if problems:
        return "fail", " | ".join(problems[:6]) + (f" (+{len(problems) - 6} more)" if len(problems) > 6 else "")
    linted = f"lint clean ({len(sim_files)} Sim files); game.json valid" + (f"; to look at in the pictures: {'; '.join(look[:4])}" if look else "")
    if r.dotnet is None:  # half a gate is not a pass
        return "skipped", f"{linted}; dotnet build skipped: dotnet not found"
    return "pass", f"build clean; {linted}"


def without_a_window(game: Path) -> str:
    """How many tests of the boot test ask whether there is a window, themselves or in a method that they call, in words for
    the line of C8: they leave out what only a window shows, and still count as passed. The test of a bug report, which every
    game has from the template, asks for its picture alone and is not counted."""
    files = [_code(f) for f in sorted((game / "Assets" / "Tests").rglob("*.cs"))]
    bodies = []
    for code in files:  # each for itself: else the last method of one would reach into the list of tests of the next
        _, *methods = re.split(r"(?m)^[ \t]*(?:public|private|protected|internal)\b[^\n;=]*?(\w+)\(", code)
        bodies += zip(methods[::2], methods[1::2])
    asks, more = set(), {name for name, body in bodies if re.search(r"\bDisplayServer\s*\.\s*GetName\b", body)}
    while more - asks:
        asks |= more
        more = {name for name, body in bodies if asks & set(re.findall(r"\b(\w+)\(", body))}
    count = sum(name in asks for name in re.findall(r"\bTest\(\s*,\s*\w+\s*=>\s*\w+\s*\.\s*(\w+)", "\n".join(files)) if name != "F9WritesABugReport")
    return f", {count} of them {'leaves' if count == 1 else 'leave'} out what only a window shows" if count else ""


def _reader_kept(shelf: Path) -> str | None:
    """Take the program that reads the built game from the last run. None when it was there, else what the next one has to be made of."""
    folder = Path(factory_common.build_folder())
    try:
        of = godot_run.sum_of(godot_run.dotnet_here(folder), godot_run._prints(godot_names.READER.parent, ["godot_names.cs", "godot_names.py"]))
        if not godot_run.take(shelf, "reader", of, folder):
            return of
        godot_names._reader = folder / (godot_names.READER.stem + ".dll")
    except OSError:
        pass
    return None


def godot_tier(r: Runner, godot: str) -> tuple[bool, str]:
    """Start a copy of the game in Godot, without a window. Returns (ok, detail)."""
    wanted = json.loads((r.game / "game.json").read_text(encoding="utf-8-sig"))["godot_version"]
    try:
        found = godot_run.version(godot)
    except godot_run.Problem as e:
        return False, str(e)
    if found != wanted:
        return False, f"Godot {found} is here, and the game is made with {wanted}. {godot_run.HELP}"
    of = _reader_kept(r.shelf) if r.shelf else None
    godot_names.build_ahead(r.dotnet)  # it takes about as long as the import, and needs nothing of it
    work = Path(tempfile.mkdtemp(prefix="studio-godot-"))
    try:
        problem = godot_run.prepare(godot, r.game, work / "game", keep=r.shelf is not None)
        if problem:
            return False, "godot: " + problem
        amiss = godot_run.amiss(godot, r.game, work / "game")
        names = godot_names.verdict(work / "game")
        if of and godot_names._reader:
            its = godot_names._reader.parent
            godot_run.put(r.shelf, "reader", of, its, godot_run.everything(its))
        # It is red already with one of these, and whoever mends it wants to know at once what else is: one line of QA's has cost hours
        ok, text = godot_run.boot_test(godot, work / "game", work, game=r.game)
        already = [each for each in (amiss, names) if each]
        if already:
            return False, "godot: " + "; ".join([*already, "and nothing else: all of the boot test passed, " + text if ok else text])
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if not ok:
        return False, "godot: " + text
    count, crashed, note = text.partition("; ")  # a pass never hides that Godot crashed once
    quick = "; what had not changed was not built again, and `verify` builds all of it" if r.shelf else ""
    return True, f"godot {found}: {count} boot tests{without_a_window(r.game)}{crashed}{note}{quick}"


def _not_once(times: int, line: str) -> str:
    """Why a run whose closing line is not there exactly once proves nothing. Exit code 0 alone is no proof: a simulation
    that ends the program early gives it too. The runner prints the line once, so a second one is not all its own."""
    if not times:
        return f"the run ended without its line {line}, nothing proven"
    return f"the run printed its line {line} {times} times and not once, nothing proven"


def _rules(r: Runner) -> tuple[bool, str]:
    """The tests of the rules, and 600 steps of play. Returns (ok, detail)."""
    p = r.simtests()
    if p.returncode != 0:
        # The runner prints the reason on the line below the name of the test.
        said = re.sub(r"(?m)^(  FAIL  .*?)\s*\n {8}(?=\S)", r"\1: ", p.stdout)
        fails = [ln.strip() for ln in said.splitlines() if "FAIL" in ln or "Error" in ln]
        return False, "unit tests failed: " + " | ".join(fails[:12] or [(p.stdout + p.stderr)[-200:]])
    counted = re.findall(r"^ALL (\d+) TESTS PASSED\s*$", p.stdout, re.M)
    if len(counted) != 1:
        return False, "unit tests: " + _not_once(len(counted), "ALL n TESTS PASSED")
    if int(counted[0]) == 0:
        return False, "unit tests: 0 tests ran, nothing proven"
    lost = godot_run.not_run([path for path in sorted((r.game / "SimTests").glob("*.cs")) if path.name not in ("Tests.cs", "EveryGame.cs")], "T",
                             set(re.findall(r"(?m)^  PASS  (.*?)\r?$", p.stdout)))
    if lost:
        return False, "unit tests: " + lost
    # The smoke run plays the values the game ships with: its tuning file when it has one.
    tuning = r.game / experiment_schema.TUNING_FILE
    tuned = tuning.is_file()
    p = r.simtests("--smoke", "--ticks=600", *([f"--tuning={tuning}"] if tuned else []))
    if p.returncode != 0:
        return False, "smoke failed: " + (p.stdout + p.stderr).strip()[-250:]
    ended = re.findall(r"^SMOKE OK ticks=600\b", p.stdout, re.M)
    if len(ended) != 1:
        return False, "smoke: " + _not_once(len(ended), "SMOKE OK ticks=600")
    return True, f"all {counted[0]} tests passed; smoke 600 ticks ok" + (" (game tuning)" if tuned else "")


def check_c8(r: Runner, godot: bool) -> tuple[str, str]:
    if r.dotnet is None:
        return "skipped", "dotnet not found"
    ok, detail = r.build()
    if not ok and godot:  # whoever has to write what is missing wants to know at once what the boot test lacks, too
        with godot_run._Work() as work:
            godot_run.copy(r.game, work / "game")
            detail += "; " + (godot_run.build(work / "game") or "the game itself builds")
    if not ok:
        return "fail", "build failed: " + detail
    sound, rules = _rules(r)
    if not godot:
        return ("pass", rules + "; not started in Godot") if sound else ("fail", rules)
    # Also after a red test of the rules: whoever mends it wants to know at once how the boot test ends.
    try:
        godot_bin = godot_run.binary()
    except godot_run.Problem as e:
        return "fail", str(e) if sound else f"{rules}; {e}"
    if godot_bin is None:
        return ("skipped", f"ran and passed: {rules}. Godot tier skipped: {godot_run.NO_GODOT}") if sound else ("fail", rules)
    ok, detail = godot_tier(r, godot_bin)
    if sound and not ok:
        return "fail", detail
    return "pass" if sound else "fail", f"{rules}; {detail}"


def check_c9(r: Runner) -> tuple[str, str]:
    if r.dotnet is None:
        return "skipped", "dotnet not found"
    tapes = sorted((r.game / "tests" / "tapes").glob("*.json"))
    if not tapes:
        return "fail", "no tapes in tests/tapes"
    exp_path = r.game / "tests" / "expected.json"
    try:
        expected = json.loads(exp_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        return "fail", f"cannot read tests/expected.json: {e}"
    ok, detail = r.build()
    if not ok:
        return "fail", "build failed: " + detail

    problems = []
    for tape in tapes:  # never with --tuning: a tape carries the tuning it was recorded with
        hashes = []
        for _ in range(2):  # two separate processes: no shared in-memory state can help
            p = r.simtests(f"--replay={tape}")
            said = re.findall(r"^STATE_HASH=([0-9a-f]+)$", p.stdout, re.M)
            if p.returncode != 0 or not said:
                problems.append(f"{tape.name}: replay failed: {(p.stdout + p.stderr).strip()[-150:]}")
                break
            times = p.stdout.count("STATE_HASH=")  # also in the middle of a line, behind what was printed without a line end
            if times != 1:
                problems.append(f"{tape.name}: {_not_once(times, 'STATE_HASH')}")
                break
            hashes.append(said[0])
        else:
            if hashes[0] != hashes[1]:
                problems.append(f"{tape.name}: NON-DETERMINISTIC {hashes[0][:12]} vs {hashes[1][:12]}")
            elif tape.name not in expected:
                problems.append(f"{tape.name}: no entry in expected.json (actual {hashes[0][:12]})")
            elif expected[tape.name] != hashes[0]:
                problems.append(f"{tape.name}: hash {hashes[0][:12]} != expected {str(expected[tape.name])[:12]}")
    if problems:
        return "fail", " | ".join(problems)
    return "pass", f"{len(tapes)} tape(s) x2 processes identical and match expected.json"


def _counted(n: int, noun: str) -> str:
    return f"{n} {noun}" + ("" if n == 1 else "s")


def _joined(problems: list[str]) -> str:
    return " | ".join(problems[:6]) + (f" (+{len(problems) - 6} more)" if len(problems) > 6 else "")


def check_c25(r: Runner, catalog_root: Path | None = None) -> tuple[str, str]:
    """The catalog is valid; every request is valid, fits it, and agrees with its tickets.

    The problems are request_schema.contract_problems, the same list `request.py check`
    prints. The passing detail says what was counted, says "no requests" when there were
    none, and says how many approved requests are uncatalogued (they skip the catalog rules).
    """
    topics, problems = request_schema.contract_problems(r.game, catalog_root)
    if problems:
        return "fail", _joined(problems)
    requests, _ = request_schema.load_all(r.game)
    if requests:
        statuses = [req.get("status") for req in requests.values()]
        by_status = ", ".join(f"{statuses.count(s)} {s}" for s in request_schema.STATUSES if s in statuses)
        requests_part = f"{_counted(len(requests), 'request')} valid ({by_status})"
        # An approved request whose topic is 'uncatalogued' skips the catalog rules: say how many did.
        skipped = sum(1 for req in requests.values() if req.get("status") == "approved"
                      and req.get("topic") == request_schema.UNCATALOGUED)
        if skipped:
            requests_part += f"; {_counted(skipped, 'uncatalogued request')} not checked against the catalog"
    else:
        requests_part = "no requests"
    tickets = len(list((r.game / "tickets").glob("T-*.md")))
    tickets_part = f"{_counted(tickets, 'ticket')} checked" if tickets else "no tickets"
    return "pass", f"{_counted(topics, 'catalog topic')} valid; {requests_part}; {tickets_part}"


def check_c27(r: Runner) -> tuple[str, str]:
    """Every experiment record is valid, is still what was approved and run, names a request that
    exists, and agrees with its ticket and what the ticket says; the game's tuning file is what the
    experiment applied last wrote, and the sample tape was recorded with it.

    The problems and the passing detail are experiment_schema.contract_problems. The limits
    are the studio's (studio.json, found as every tool finds it: STUDIO_ROOT, else above the
    working directory, else this repo); a studio.json that is missing or unreadable gives
    the default limits, never none.
    """
    limits = experiment_schema.limits_from(factory_common.load_studio_json())
    problems, detail = experiment_schema.contract_problems(r.game, limits)
    if problems:
        return "fail", _joined(problems)
    return "pass", detail


def check_c28(r: Runner, catalog_root: Path | None = None) -> tuple[str, str]:
    """The studio's game map is valid; the game's own map file, when it has one, fits it; no part is
    marked done while labelled work is open; every part label names a part of the map.

    The problems and the passing detail are map_schema.contract_problems, the same list
    `game_map.py check` prints. The studio map is read from the catalog beside this tool
    (catalog_schema.CATALOG_ROOT), not from STUDIO_ROOT, unless catalog_root says otherwise.
    """
    problems, detail = map_schema.contract_problems(r.game, catalog_root)
    if problems:
        return "fail", _joined(problems)
    return "pass", detail


# --------------------------------------------------------------------------- events
def make_emitter(slug: str):
    """Return emit(control, status, summary, data) using tools/studio_events.py if importable."""
    tools_dir = str(Path(__file__).resolve().parent)
    try:
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        import studio_events  # type: ignore  # written by another module; optional here
    except Exception:
        return lambda *a, **k: None

    def emit(control: str, status: str, summary: str, data: dict) -> None:
        try:
            if status == "skipped":
                studio_events.emit("check.run", f"{control} skipped: {summary}", project=slug,
                                   actor="system", control=control, status="skipped", data=data)
            else:
                studio_events.emit("check.run", f"{control} {NAMES[control]} {status}: {summary}",
                                   project=slug, actor="system", control=control, status=status, data=data)
        except Exception:
            pass  # the event log must never break a check run

    return emit


def project_slug(game: Path) -> str:
    """The slug for this run's events: game.json's, else the folder name. Never raises.

    A game.json that is not an object, or whose slug is not a non-empty string, is C7's to
    report (game_schema.validate_file); it must not stop the run before C7 gets there.
    """
    try:
        data = json.loads((game / "game.json").read_text(encoding="utf-8-sig"))  # as C7 reads it
    except (OSError, ValueError, RecursionError):
        return game.name
    slug = data.get("slug") if isinstance(data, dict) else None
    return slug if isinstance(slug, str) and slug else game.name


# --------------------------------------------------------------------------- main
def summarize(rows: list[tuple[str, str, str, str]], allow_skips: bool = False) -> tuple[str, int]:
    """Return (RESULT line, exit code) for rows of (id, name, status, detail).

    A failure wins. Otherwise any skipped check makes the run INCOMPLETE, which
    exits 1 unless allow_skips; the line says INCOMPLETE either way.
    """
    failed = [row[0] for row in rows if row[2] == "fail"]
    if failed:
        return "RESULT: FAIL (" + ", ".join(failed) + ")", 1
    skipped = [row[0] for row in rows if row[2] != "pass"]
    if skipped:
        return "RESULT: INCOMPLETE (skipped: " + ", ".join(skipped) + ")", 0 if allow_skips else 1
    return "RESULT: PASS", 0


def printable(text: str) -> str:
    """text as it can be printed and logged: a character UTF-8 cannot hold (a lone surrogate, from a
    JSON \\ud800 escape in a name) is written as its escape. Everything else is untouched."""
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def main(argv: list[str] | None = None) -> int:
    every = ",".join(DEFAULT)
    ap = argparse.ArgumentParser(description=f"Run studio checks {', '.join(NAMES)} on a game directory.")
    ap.add_argument("game_dir")
    ap.add_argument("--controls", default=every, help=f"comma-separated subset of {','.join(NAMES)}; default {every}")
    ap.add_argument("--godot", action="store_true", help="also start the game in Godot, without a window")
    ap.add_argument("--from-nothing", action="store_true",
                    help="build everything anew, also in a ticket's copy, where else only that is built which has changed since the last run")
    ap.add_argument("--allow-skips", action="store_true",
                    help="exit 0 when checks were skipped but none failed (the result still says INCOMPLETE)")
    args = ap.parse_args(argv)

    game = Path(args.game_dir).resolve()
    if not (game / "Assets" / "Sim").is_dir():
        print(f"error: {game} does not look like a game dir (no Assets/Sim)", file=sys.stderr)
        return 2
    wanted = [c.strip().upper() for c in args.controls.split(",") if c.strip()]
    unknown = [c for c in wanted if c not in NAMES]
    if unknown:
        print(f"error: unknown control(s): {', '.join(unknown)}", file=sys.stderr)
        return 2
    if not wanted:  # zero checks run must never print RESULT: PASS
        print(f"error: no controls given; choose from {', '.join(NAMES)}", file=sys.stderr)
        return 2
    if args.godot and "C8" not in wanted:
        print("error: --godot only affects C8, which is not in --controls", file=sys.stderr)
        return 2

    r = Runner(game)
    if not args.from_nothing and factory_common.copy_of(str(game))[1]:
        r.shelf = game / godot_run.SHELF
    emit = make_emitter(project_slug(game))
    run = uuid.uuid4().hex  # the same on every check.run event of this run, so the dashboard can tell runs apart
    rows = []
    for cid in wanted:
        goes_on.at(f"at {cid}, {NAMES[cid]}")
        try:
            if cid == "C7":
                status, detail = check_c7(r)
            elif cid == "C8":
                status, detail = check_c8(r, args.godot)
            elif cid == "C9":
                status, detail = check_c9(r)
            elif cid == "C25":
                status, detail = check_c25(r)
            elif cid == "C27":
                status, detail = check_c27(r)
            elif cid == "C28":
                status, detail = check_c28(r)
            else:  # an id in NAMES with no branch here must not run some other check under its name
                raise ValueError(f"no check is wired for {cid}")
        except subprocess.TimeoutExpired as e:
            status, detail = "fail", f"timed out after {e.timeout:.0f} seconds" + ": a step of the rules may never end" * ("build" not in e.cmd) + (
                f". It stood at {e.stood}" if getattr(e, "stood", "") else "")
        except Exception as e:  # a crashing check is a failing check
            status, detail = "fail", f"checker error: {type(e).__name__}: {e}"
        detail = printable(detail)  # the one place a detail passes on its way to the table and the log
        rows.append((cid, NAMES[cid], status, detail))
        emit(cid, status, detail, {"game_dir": str(game), "run": run, "controls": wanted})

    width = max(len(name) for name in NAMES.values())  # the longest name sets the column
    print(f"{'ID':<4} {'CHECK':<{width}} {'STATUS':<8} DETAIL")
    for cid, name, status, detail in rows:
        print(f"{cid:<4} {name:<{width}} {status.upper():<8} {detail}")
    line, code = summarize(rows, args.allow_skips)
    print(line)
    return code


if __name__ == "__main__":
    sys.exit(goes_on.run(main, "checks.py", lambda: goes_on.files(*goes_on.named(), *map(
        factory_common.TOOLS_DIR.parent.joinpath, ("tools", "catalog")))))
