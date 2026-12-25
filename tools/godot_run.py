#!/usr/bin/env python3
"""Start Godot from the command line, with a time limit, and read what it says.

Controls: C8 (boot smoke: the Godot tier of tools/checks.py is built on this),
C24 (scene safety: `setup`, `edit` and `sync` let Godot write its own files; `amiss` finds those it did not write).
Principles: P3 (enforce, don't ask), P5 (evidence).

  python tools/godot_run.py setup <game_dir>     For a new game: Godot writes project.godot, the scene it starts with and
                                                 the .uid files. Safe to run again, also later: it brings the title of
                                                 game.json into project.godot, and leaves the scenes as they are.
  python tools/godot_run.py edit <game_dir> <script.gd> [-- arguments]
                                                 Change a scene, a resource or a setting of the project. Godot runs the
                                                 script, which lies in the game's Assets/Editor/ (an example is below).
  python tools/godot_run.py sync <game_dir>      After scripts, pictures or sounds were added or taken away: the .uid and
                                                 .import files that belong to them.
  python tools/godot_run.py play <game_dir> [--tuning <file> --variant E-0001/a]
                                                 Open the game in a window, also with the values of one variant of an
                                                 experiment. Bug reports made meanwhile lie in the game's bugs/ folder.
  python tools/godot_run.py boot <game_dir>      The boot test alone, test by test. C8 (checks.py --godot) runs it, too,
                                                 and looks at more.
  python tools/godot_run.py picture <game_dir> <file.png> [--ticks 60] [--tuning <file> --variant E-0001/a]
                                                 What the game looks like after so many ticks, 60 to a second, with
                                                 nobody at the keys.
  python tools/godot_run.py crashes <game_dir> [--times 30]
                                                 Start Godot that often in each of the ways the
                                                 studio uses it, and count how often it crashes.

All of them work on a fresh copy of the game in a temporary folder. `setup`, `edit` and `sync` put the files that
Godot wrote back into the game, all of them or none, and only when every step went well. One of them at a time works
on a game; another one waits.

A script for `edit`, here Assets/Editor/add_menu.gd. `res://` is the copy of the game:

  extends SceneTree

  func _initialize() -> void:
      var menu := Control.new()
      menu.name = "Menu"
      var scene := PackedScene.new()
      scene.pack(menu)
      ResourceSaver.save(scene, "res://Assets/Scenes/Menu.tscn")
      menu.free()
      ProjectSettings.set_setting("application/run/main_scene", "res://Assets/Scenes/Menu.tscn")
      ProjectSettings.save()
      quit()

To change a scene that is there, it opens the scene as the editor does (GEN_EDIT_STATE_MAIN). Else the values of every
scene inside it would be copied into it, and it would no longer follow them. A node without an owner is not saved:

      var there: PackedScene = load("res://Assets/Scenes/Boot.tscn")
      var root := there.instantiate(PackedScene.GEN_EDIT_STATE_MAIN)
      var title := Label.new()
      title.name = "Title"
      root.add_child(title)
      title.owner = root
      there.pack(root)
      ResourceSaver.save(there)
      root.free()

To delete or rename a scene it uses DirAccess, as in DirAccess.remove_absolute("res://Assets/Scenes/Old.tscn"). It may
change what Godot owns (`of_godot`) and nothing else. That holds inside the copy: a script can write anywhere on the
computer, and nothing here can stop it or undo it. An edit may begin with a game that does not start, to mend it, but
afterwards the game has to start.

GODOT_BIN is the path of Godot's .NET build. On Windows take the file whose name ends in
_console.exe: it waits for Godot and passes on what it prints.

Godot's exit code alone proves little: it is 0 when every frame threw an exception, and when a
build did nothing. So `errors` reads what was printed. A healthy run without a window prints
nothing at all on the error stream.
Python stdlib only.
"""
import argparse
import contextlib
import hashlib
import itertools
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402,F401  (it takes the `--as <role>` that a hook puts into an agent's command)
import records  # noqa: E402

PROJECT = "Game.csproj"  # the same in every game; project.godot names it as its assembly
SCENE = "Assets/Scenes/Boot.tscn"  # what a new game starts with
BOOT_TEST = "res://Assets/Tests/BootTest.cs"
BOOT_LIMIT = 120  # seconds for the boot test, which takes about 12
EDITS = "Assets/Editor"  # where the scripts of `edit` lie
EDIT_LIMIT = 60  # seconds for such a script, which takes about 1
ERROR_LIMIT = 5  # seconds it still has after its first error: that ends the function it is in, so quit() may never come
TURN_LIMIT = 60  # seconds to wait for another setup, edit or sync of the same game
PICTURE_LIMIT = 120  # seconds for a picture, which takes about 5
GODOT_NAMES = ("project.godot", "export_presets.cfg", "override.cfg")  # with GODOT_ENDINGS: what only Godot writes (C24).
GODOT_ENDINGS = (".tscn", ".scn", ".tres", ".res", ".lmbake", ".import", ".uid")  # Keep in step with hooks/protect_tests.py.
WRITTEN = (".uid", ".import")  # what Godot puts beside a script and beside a picture or a sound
# For any file x Godot loads what x.remap names, and for a script x also what x.import names, and does not say so: the boot test
# could be another one. It makes a .remap file only in an exported game, and never an .import file for any of these.
SWAPS = (".remap", *(ending + ".import" for ending in (".cs", ".gd", ".gdshader", ".gdshaderinc", *GODOT_ENDINGS)))
SETUP = Path(__file__).resolve().parent / "godot_setup.gd"
FILES = Path(__file__).resolve().parent / "godot_files.gd"
LOST = "ERROR: Godot cannot load it"  # what godot_files.gd says of such a file
LONG_RUN = Path(__file__).resolve().parent / "godot_long_run.cs"
PICTURE = Path(__file__).resolve().parent / "godot_picture.gd"
# What no copy of a game takes along. A .user file can change what is built, the tests too, and git does not show it to anybody.
LEFT_OUT = shutil.ignore_patterns(".godot", ".git", "bin", "obj", ".studio", ".worktrees", "__pycache__", "*.user")
HEADER = re.compile(r"^Godot Engine v(\S+)", re.M)  # the first line of every start
_VERSION = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?\.([a-z]+\d*)\.(.+)")
_COLOUR = re.compile(r"\x1b\[[0-9;]*m")
_ERROR = re.compile(r"(?:[A-Z]+ )?ERROR: ")
_WARNING = re.compile(r"(?:[A-Z]+ )?WARNING: ")
_TUNING = re.compile(r"(?:ERROR: )?(tuning:.*)")  # what a game says about the values it plays with (Assets/Game/TuningSource.cs)
_VARIANT = re.compile(records.EXPERIMENT_ID.pattern + "/[a-z]")
_TESTED = re.compile(r"  (?:PASS|FAIL)  ")  # what the boot test says about one of its tests


class Problem(Exception):
    """Something the person has to know; the message says it in full. `said` is what Godot printed, when that helps."""

    def __init__(self, message, said=""):
        super().__init__(message)
        self.said = said


class Ran:
    """How a program ended and what it said. code is None when the time limit ended it."""

    def __init__(self, code, out, err, seconds=0.0):
        self.code, self.out, self.err, self.seconds = code, out, err, seconds


def _end(process):
    """End the program and everything it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(30)


def _text(raw):
    return _COLOUR.sub("", raw.decode("utf-8", "replace")).replace("\r\n", "\n")


class _Watched:
    """A file that a program prints into, read line by line while it does.

    The file is opened a second time for this: the program writes wherever the handle stands that it was given.
    """

    def __init__(self, path, watch):
        self.file, self.watch, self.rest = open(path, "rb"), watch, b""

    def look(self):
        """Give `watch` the lines that are new. Returns the numbers that it answered with."""
        *lines, self.rest = (self.rest + self.file.read()).split(b"\n")
        answers = [self.watch(_text(line).rstrip("\r")) for line in lines]
        return [answer for answer in answers if answer is not None]


def _wait(process, ends, watched):
    """The exit code of a program that ended by itself, or None when the time `ends` came before that."""
    while True:
        try:
            return process.wait(max(0, min(0.1, ends - time.monotonic())))
        except subprocess.TimeoutExpired:
            for each in watched:
                ends = min([ends, *(time.monotonic() + seconds for seconds in each.look())])
            if time.monotonic() >= ends:
                return None


def run(cmd, cwd, timeout, watch=None):
    """Run a program with a time limit.

    What it prints goes to files and not to pipes. On Windows the program we start may start another, which would hold
    a pipe open, and waiting for the end of the pipe would then outlast the limit.

    `watch` gets each line that the program prints, as soon as it is there. When it answers with a number, the program has
    that many seconds left and no more.
    """
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1", DOTNET_CLI_UI_LANGUAGE="en",
               MSBUILDDISABLENODEREUSE="1")
    started = time.monotonic()
    with contextlib.ExitStack() as stack:
        watched = []
        if watch is None:
            out, err = (stack.enter_context(tempfile.TemporaryFile()) for _ in range(2))
        else:  # with a name, so that they can be opened twice
            folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="studio-run-", ignore_cleanup_errors=True)))
            out, err = (stack.enter_context(open(folder / name, "w+b")) for name in ("out", "err"))
            watched = [_Watched(folder / name, watch) for name in ("out", "err")]
            for each in watched:
                stack.enter_context(each.file)
        process = subprocess.Popen([str(part) for part in cmd], cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=err, start_new_session=os.name != "nt")
        try:
            code = _wait(process, float("inf") if timeout is None else started + timeout, watched)
            if code is None:
                _end(process)
        except BaseException:  # Ctrl+C: leave nothing running
            _end(process)
            raise
        for each in watched:  # what came at the very end
            each.look()
        said = []
        for stream in (out, err):
            stream.seek(0)
            said.append(_text(stream.read()))
    return Ran(code, said[0], said[1], time.monotonic() - started)


def errors(ran):
    """Every complaint in what Godot printed: a line that says ERROR anywhere, and whatever else stands on the error
    stream, except warnings. Lines that belong to the one above them are indented and are left out."""
    found = [line.strip() for line in ran.out.split("\n") if _ERROR.match(line)]
    for line in ran.err.split("\n"):
        if line.strip() and not line[0].isspace() and not _WARNING.match(line):
            found.append(line.strip())
    return found


def _ended(code):
    """How it ended, in words. A crash is a signal on Linux and Mac, and a code from 0xC0000000 on Windows."""
    crashed = code < 0 or code in (134, 139) or code >= 0xC0000000
    return f"crashed (exit code {code})" if crashed else f"exited {code}"


def verdict(ran, what):
    """None when the run is sound, else what is wrong with it, in one line.

    A crash can also look like a run that never ends: Godot's own crash handler can block on a lock that the crash left
    taken (docs/engine-seams.md, "Faults of Godot 4.8.0"). The time limit is what catches that.
    """
    if ran.code is None:
        return f"{what} did not end by itself within {ran.seconds:.0f} seconds"
    complaints = errors(ran)
    if complaints:
        more = f" (+{len(complaints) - 1} more)" if len(complaints) > 1 else ""
        crashed = "" if _ended(ran.code).startswith("exited") else f" {_ended(ran.code)} and"
        return f"{what}{crashed} printed errors: {complaints[0][:300]}{more}"
    if ran.code != 0:
        return f"{what} {_ended(ran.code)}"
    if not HEADER.search(ran.out):  # nothing came through, so no error could have either
        return f"{what}: nothing of what Godot prints could be read, so nothing is proven (on Windows GODOT_BIN must be the _console.exe)"
    return None


def binary():
    """The path in GODOT_BIN, or None when it is not set."""
    value = os.environ.get("GODOT_BIN")
    if not value:
        return None
    if not Path(value).is_file():
        raise Problem(f"GODOT_BIN does not exist: {value}")
    return value


def version(godot, timeout=60):
    """The version as game.json writes it, such as 4.8.0, or 4.9.0-dev1. Refuses a Godot that cannot run C#.

    Godot leaves out a last number of 0: 4.8.0 calls itself 4.8.stable.mono.official.<commit>.
    """
    try:
        ran = run([godot, "--version"], Path(godot).resolve().parent, timeout)
    except OSError as e:
        raise Problem(f"GODOT_BIN cannot be started: {e}")
    found = [_VERSION.fullmatch(line.strip()) for line in ran.out.split("\n")]
    found = [m for m in found if m]
    if ran.code != 0 or len(found) != 1:
        raise Problem(f"GODOT_BIN does not answer like Godot when asked for its version: {(ran.out + ran.err).strip()[:200]!r}")
    major, minor, patch, stage, rest = found[0].groups()
    if "mono" not in rest.split("."):
        raise Problem("GODOT_BIN is the Godot without C#; take the .NET build")
    return f"{major}.{minor}.{patch or 0}" + ("" if stage == "stable" else "-" + stage)


def copy(game, to):
    """The game as it lies on disk, without anything Godot or .NET made from it."""
    shutil.copytree(game, to, ignore=LEFT_OUT)


def of_godot(name):
    """Is this the name of a file that only Godot writes (C24)?"""
    last = name.rpartition("/")[2].lower()
    return last in GODOT_NAMES or last.endswith(GODOT_ENDINGS)


def _names(folder, seen=False, leave_out=LEFT_OUT):
    """The names of the files in a game, with / between the parts, without what `copy` leaves out. With `seen` only those
    that Godot looks at: nothing in a folder that has a .gdignore, and nothing whose name begins with a dot."""
    found = []
    for path, folders, files in os.walk(folder, followlinks=True):  # as `copy` does
        if seen and ".gdignore" in files:
            folders.clear()
            continue
        out = leave_out(path, folders + files) | {name for name in folders + files if seen and name.startswith(".")}
        folders[:] = sorted(set(folders) - out)
        found += [Path(path, name).relative_to(folder).as_posix() for name in files if name not in out]
    return sorted(found)


def _of_godot(folder):
    """The files of a game that only Godot writes: {name: bytes}."""
    return {name: (Path(folder) / name).read_bytes() for name in _names(folder) if of_godot(name)}


def _prints(folder, names):
    """A fingerprint of each of these files, to see later whether it is still the same: {name: text}."""
    prints = {}
    for name in names:
        with open(Path(folder) / name, "rb") as file:
            prints[name] = hashlib.file_digest(file, "sha256").hexdigest()
    return prints


def _differ(one, other):
    """The names of what is not the same in both: a file that changed, or that only one of them has."""
    return sorted(name for name in one.keys() | other.keys() if one.get(name) != other.get(name))


def _few(names, most=6):
    return ", ".join(names[:most]) + (f" (+{len(names) - most} more)" if len(names) > most else "")


def build(project_dir, timeout=600):
    """Build the game's C#. Returns None when it is built, else what is wrong.

    dotnet does it and not `godot --build-solutions`: that one says that a build failed but not why, and it exits 0
    when it found nothing to build.
    """
    dotnet = shutil.which("dotnet")
    if dotnet is None:
        return "dotnet not found"
    ran = run([dotnet, "build", PROJECT, "-nologo", "-v:q", "-nodeReuse:false", "-p:UseSharedCompilation=false"],
              project_dir, timeout)
    if ran.code == 0:
        return None
    if ran.code is None:
        return f"the build did not end within {timeout} seconds"
    lines = [line.strip() for line in (ran.out + "\n" + ran.err).split("\n") if re.search(r"\berror\b", line, re.I)]
    # MSBuild repeats each error, with the project's path behind it and its own folder in front of it.
    short = [re.sub(r"\s*\[[^\[\]]*\]$", "", line).replace(str(Path(project_dir).resolve()) + os.sep, "") for line in lines]
    return "the game does not build: " + (" | ".join(list(dict.fromkeys(short))[:3]) or (ran.out + ran.err).strip()[-300:])


def windowless(godot, project_dir, *args, timeout, log=None, watch=None):
    """Start Godot without a window in a project."""
    keep = ["--log-file", str(log)] if log else []  # else a game leaves its log in a folder of the person's own
    return run([godot, "--headless", "--path", str(project_dir), *keep, *args], project_dir, timeout, watch)


@contextlib.contextmanager
def _aside(project_dir, name):
    """Without this file of a copy for a while. One that comes in its place meanwhile stays."""
    path, away = Path(project_dir) / name, Path(project_dir).parent / (name + ".aside")
    there = path.exists()
    if there:
        path.replace(away)
    try:
        yield
    finally:
        if there and not path.exists():
            away.replace(path)


def _failed(folder, name):
    """Is this an .import file that says that Godot could not import its file?"""
    return name.endswith(".import") and b"\nvalid=false" in (Path(folder) / name).read_bytes()


def import_assets(godot, project_dir):
    """Let Godot import what lies in the project. Returns what is wrong, or None.

    The C# project is put aside meanwhile. An import starts Godot's editor mode, and in 4.8.0 that can crash on Windows
    when it finds a C# project (https://github.com/godotengine/godot/issues/126525). An import does without. So this is
    only for a copy: in the game itself an import that is cut off would leave it without its project.
    """
    project_dir = Path(project_dir)
    for name in _names(project_dir, seen=True):
        if _failed(project_dir, name):  # Godot would neither try again nor say a word about it
            (project_dir / name).unlink()
    before = set(_names(project_dir))
    with _aside(project_dir, PROJECT):
        problem = verdict(windowless(godot, project_dir, "--import", timeout=600), "the import")
        made = set(_names(project_dir)) - before
        if problem and any(name.endswith(".translation") for name in made):
            # project.godot names the translations that the game is shown in, and Godot looks for them before it makes them
            # out of a table. Now they are there. From the beginning, because it says only once that a picture is broken.
            shutil.rmtree(project_dir / ".godot", ignore_errors=True)
            for name in made:
                if not name.endswith(".translation"):
                    (project_dir / name).unlink()
            problem = verdict(windowless(godot, project_dir, "--import", timeout=600), "the import")
    return problem


def prepare(godot, game, to):
    """Make a copy of the game in the folder `to`, imported and built, ready to start. Returns what is wrong, or None.

    A copy, so that nothing an earlier import or build left in the game counts, and nothing in the game is changed.
    """
    if not (Path(game) / PROJECT).is_file():
        return f"{PROJECT} is missing"
    copy(game, to)
    return import_assets(godot, to) or build(to)


def read_results(path, run_id):
    """Read what the boot test wrote. Returns (ok, text). ok only when the file is of this very run, at least one test
    ran and every test passed; else the text says why not."""
    try:
        said = json.loads(Path(path).read_text(encoding="utf-8"))
        tests = said["tests"]
        if said["run"] != run_id:
            return False, "the results file is of another run"
        if not isinstance(tests, list) or said["total"] != len(tests):
            return False, f"the results file lists {len(tests)} tests and says {said['total']}"
        if not tests:
            return False, "0 tests ran"
        failed = [str(t["name"]) + (f" ({' '.join(t['message'].split())[:200]})" if t["message"] else "")
                  for t in tests if t["passed"] is not True]
        if failed:
            return False, f"{len(failed)} of {len(tests)} failed: " + " | ".join(failed[:3])
        if said["passed"] != len(tests):
            return False, f"the results file lists {len(tests)} passed tests and says {said['passed']}"
    except FileNotFoundError:
        return False, "it ended without writing its results"
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        return False, f"unreadable results file: {type(e).__name__}: {e}"
    return True, f"{len(tests)}/{len(tests)}"


def boot_test(godot, project_dir, work, watch=None):
    """Run Assets/Tests/BootTest.cs in a prepared copy. Returns (ok, text).

    ok needs all of it: Godot ended by itself with exit code 0, printed no error, and left results of this run in which
    every test passed. `work` is a folder for the results and the log. `watch` gets each line that is printed (see `run`).
    """
    run_id = uuid.uuid4().hex  # an old file, or one the game wrote, does not carry it
    results = Path(work) / "results.json"
    ran = windowless(godot, project_dir, "--script", BOOT_TEST, "--", f"--results={results}", f"--run={run_id}",
                     timeout=BOOT_LIMIT, log=Path(work) / "godot.log", watch=watch)
    problem = verdict(ran, "the boot test")
    ok, text = read_results(results, run_id)
    if ran.code is None:
        return False, problem
    if not ok:
        return False, f"the boot test: {text}" + (f"; {problem}" if errors(ran) else "")
    if problem:
        return False, f"{problem}, although its results say {text}"
    return True, text


# --------------------------------------------------------------------------- the files that Godot writes
def unsynced(game, made):
    """What does not fit between the files of a game and the .uid and .import files that Godot puts beside them.
    Returns (missing, left over), two lists of names. `made` is a copy of the game that Godot has imported.

    An import also unpacks the pictures out of a 3D model, every time anew. They are not in the game, so their .import
    files are not missing in it. An .import file from a time when its file was broken counts as missing.
    Left over is what belongs to a file that is gone, and what Godot does not make (SWAPS); but an addon may come with some.
    """
    here, there = set(_names(game)), set(_names(made))
    mended = {name for name in here & there if _failed(game, name) and not _failed(made, name)}

    def beside(names, a_file_of_the_game):
        return sorted(name for name in names if name.endswith(WRITTEN) and (name.rpartition(".")[0] in here) == a_file_of_the_game)
    swaps = {name for name in here if name.lower().endswith(SWAPS) and not name.startswith("addons/")}
    return beside(there - here | mended, True), sorted({*beside(here, False), *swaps})


def _load(godot, made, names, save=False):
    """Let Godot load these files of a prepared copy, and with `save` also save each where it lies. Returns {name: why} for
    those that it cannot load, and what it had complained of before it came to the first."""
    work = Path(made).parent
    (work / "files.json").write_text(json.dumps(names), encoding="utf-8")
    ran = windowless(godot, made, "--script", str(FILES), "--", "save" if save else "load", str(work / "files.json"),
                     timeout=120, log=work / "files.log")
    before, *said = re.split(r"^@ (.*)\n", ran.err, flags=re.M)  # then a name, what was said of it, the next name and so on
    if not re.search(r"^@ done$", ran.out, re.M) or not said or said[-2]:  # after the last file comes one without a name
        ran.err = before + "".join(said[1::2])
        raise Problem(f"Godot did not get through the scenes of the game{' (' + said[-2] + ')' if said and said[-2] else ''}: "
                      f"{verdict(ran, 'loading them') or 'it did not say that it was done'}")
    lost = {}
    for name, complaints in zip(said[:-2:2], said[1:-2:2]):
        found = errors(Ran(0, "", complaints))
        if LOST in found:
            lost[name] = found[0].removeprefix("ERROR: ")
    return lost, errors(Ran(0, "", before))


_HEAD = re.compile(r"^\[(?:gd_scene|gd_resource|ext_resource) .*", re.M)
_ELSEWHERE = re.compile(r"^(?:path(?:\.\w+)?=.*|dest_files=.*|metadata=\{\n(?:.*\n)*?\})\n", re.M)
_NEVER_THE_SAME = re.compile(
    r'^\[(?:gd|sub)_resource type="(?:Cubemap|CubemapArray|ImageTexture|ImageTexture3D|Texture2DArray|GLTFNode)"', re.M)
_OF_CODE = re.compile(r"^(?:script|shader) = ", re.M)
_PART = re.compile(r"\[[a-z_]+[ \]]")  # [node name="..."] or [resource], and not a list
_QUOTE = re.compile(r'(?<!\\)(?:\\\\)*"')
_NUMBER = re.compile(r"(?<![\w.])(-?\d+(?:\.\d+)?(?:e[+-]?\d+)?)(?![\w.])")


def _own_head(match):
    """The first line of a scene or a resource, or its reference to another file, without what is not its own."""
    not_its_own = "uid|type" if match[0].startswith("[ext_") else "uid|script_class"
    return re.sub(rf' (?:{not_its_own})="[^"]*"', "", match[0])


def _parts(text):
    """A scene or a resource, cut before every line that begins a new part of it. A line inside a text does not."""
    parts, in_text = [], False
    for line in text.split("\n"):
        if parts and (in_text or not _PART.match(line)):
            parts[-1] += "\n" + line
        else:
            parts.append(line)
        in_text ^= len(_QUOTE.findall(line)) % 2 == 1
    return parts


def _read_back(one, other):
    """Can the number `other` be what Godot makes of `one` when it reads it? It takes 18 digits and no more, with those zeros
    that a small number begins with, so the last ones of a long number are lost: 0.019999999552965164, which is 0.02f in C#,
    becomes 0.01999999955296516. But 1.50 for 1.5 is the same number in a way in which Godot does not write it."""
    one, other = float(one), float(other)
    return one != other and abs(one - other) <= max(2e-13 * abs(one), 1e-290)


def _the_same(one, other):
    """Is the line `other` what Godot writes for the line `one`, if it wrote that one, too?"""
    if one == other or one is None or other is None:
        return one == other
    one, other = _NUMBER.split(one), _NUMBER.split(other)
    return one[::2] == other[::2] and all(a == b or _read_back(a, b) for a, b in zip(one[1::2], other[1::2]))


def _odd_line(name, there, saved):
    """The first line that Godot would write differently: (what is there, what it writes), or None when the file is as Godot
    writes it. `there` is what lies in the game, `saved` what Godot made of it in a copy.

    Some things differ although nobody but Godot has touched the file. They do not count:
    - line ends, which git may change;
    - the last digits of a long number (`_read_back`);
    - the uid= of a scene and of what it refers to, which only the editor writes, and what kind of file it refers to;
    - in an .import file, where the result lies and in which form, which depends on the computer;
    - the values that belong to a script or a shader. One that is the same as in the code is not written, and the code can
      have changed since. In a file with such values only the first line and the nodes are compared;
    - a file with a texture whose picture only the renderer holds, because without a window there is none, or with a
      GLTFNode, whose place in space is worked out anew each time. Nothing of it is compared.
    """
    there, saved = (raw.decode("utf-8", "replace").replace("\r\n", "\n") for raw in (there, saved))
    if name.endswith(".import"):
        there, saved = _ELSEWHERE.sub("", there), _ELSEWHERE.sub("", saved)
    elif name != "project.godot":
        if _NEVER_THE_SAME.search(there):
            return None
        there, saved = _HEAD.sub(_own_head, there), _HEAD.sub(_own_head, saved)
        sides = [_parts(there), _parts(saved)]
        if any(_OF_CODE.search(part) and not part.startswith("[node ") for side in sides for part in side):
            there, saved = ("\n".join(part.strip("\n") for part in side if not part.startswith(("[ext_", "[sub_", "[resource]")))
                            for side in sides)
    for one, other in itertools.zip_longest(there.split("\n"), saved.split("\n")):
        if not _the_same(one, other):
            return one, other
    return None


def foreign(godot, game, made):
    """The files of a game that Godot would write differently, so that something else has written them: a list of names, each
    with the place. `made` is a prepared copy of the game. It is afterwards as it was before.

    Godot loads each of them and saves it where it lies. Seen with 4.8.0 and scenes and resources of every kind that it
    can make: what it wrote comes out the same, but for what `_odd_line` leaves out. Not looked at: .scn, .res and .lmbake
    files, which come out differently the first time; export_presets.cfg and override.cfg, which Godot does not write when
    it saves a project; and addons/, which holds what somebody else has made, maybe with another Godot.
    """
    made = Path(made)
    if (made / "project.binary").exists():
        return ["project.binary (Godot takes the settings out of it and not out of project.godot)"]
    names = [name for name in _names(made, seen=True) if not name.startswith("addons/")]
    scenes = [name for name in names if name.lower().endswith((".tscn", ".tres")) or name == "project.godot"]
    there, saved = {name: (made / name).read_bytes() for name in scenes}, {}
    try:
        with _aside(made, "override.cfg"):  # Godot would mix its settings into project.godot
            lost, _ = _load(godot, made, scenes, save=True)
    finally:
        for name in scenes:
            saved[name] = (made / name).read_bytes()
            (made / name).write_bytes(there[name])
    for name in names:  # the import has written these anew, where it had something to change
        if name.endswith(".import") and (Path(game) / name).is_file():
            there[name], saved[name] = (Path(game) / name).read_bytes(), (made / name).read_bytes()
    found = []
    for name in sorted(there):
        if name in lost:
            found.append(f"{name} (Godot cannot load it: {lost[name]})")
        elif odd := _odd_line(name, there[name], saved[name]):
            is_there, writes = (("nothing" if line is None else repr(line[:80])) for line in odd)
            found.append(f"{name} (there is {is_there} where Godot writes {writes})")
    return found


def _shown(game):
    """The folder of a game as a command takes it: from the working folder when it lies below that."""
    game = Path(game).resolve()
    name = game.relative_to(Path.cwd()).as_posix() if game.is_relative_to(Path.cwd()) else str(game)
    return name if re.fullmatch(r"[A-Za-z0-9_./-]+", name) else f'"{name}"'


def amiss(godot, game, made):
    """What is wrong with the files of a game that only Godot writes (C8, C24), in one line with the command to run, or None.
    `made` is a prepared copy of the game."""
    missing, left_over = unsynced(game, made)
    said = [f"{_few(names)} {'is' if len(names) == 1 else 'are'} {what}" for names, what in
            ((missing, "missing"), (left_over, "left over from a file that is gone, or not made by Godot")) if names]
    if said:
        return f"{' and '.join(said)}: run `python tools/godot_run.py sync {_shown(game)}`"
    try:
        found = foreign(godot, game, made)
    except Problem as e:
        return str(e)
    if found:
        return (f"not as Godot writes it: {_few(found, 3)}. Only Godot writes such a file: put back what was there before, and make the "
                f"change with a script and `python tools/godot_run.py edit {_shown(game)} <script.gd>`. A script that only loads and "
                f"saves it keeps what it says now")
    return None


# --------------------------------------------------------------------------- commands
def _must(problem):
    if problem:
        raise Problem(problem)


def _say(text):
    print(text, flush=True)  # at once, also when an agent reads it out of a file


def _game(game_dir, is_set_up=False):
    game = Path(game_dir).resolve()
    if not (game / PROJECT).is_file():
        raise Problem(f"{game} is not a Godot game of this studio (no {PROJECT})")
    if is_set_up and not (game / "project.godot").is_file():
        raise Problem("the game has no project.godot yet. Run `setup` first")
    return game


def _godot():
    godot = binary()
    if godot is None:
        raise Problem("GODOT_BIN is not set. Set it to the path of Godot's .NET build")
    return godot


class _Work:
    """A temporary folder that is gone afterwards."""

    def __enter__(self):
        self.path = Path(tempfile.mkdtemp(prefix="studio-godot-"))
        return self.path

    def __exit__(self, *_):
        shutil.rmtree(self.path, ignore_errors=True)


@contextlib.contextmanager
def _alone(game):
    """Hold off every other setup, edit and sync of this game: each works on a copy and would not see what the other did."""
    try:
        (game / ".studio").mkdir(exist_ok=True)
        with records.locked(game / ".studio" / "godot-files", TURN_LIMIT):
            yield
    except records.Busy as e:
        raise Problem(str(e).replace("godot-files", "Godot's files of this game"))


def _first_scene(folder):
    """The scene that project.godot starts the game with, or None when it names none. The editor may write a uid:// there."""
    try:
        text = (Path(folder) / "project.godot").read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return None
    found = re.search(r'^run/main_scene="([^"]+)"', text, re.M)
    return found[1].removeprefix("res://") if found else None


def _news(before, made, here):
    """What Godot has changed in the copy `made`: {name: bytes, or None for a file that is gone}. `before` is what the copy
    began with and `here` are the names of all files that the game has (see `unsynced` for why)."""
    after = _of_godot(made)
    return {name: after.get(name) for name in _differ(before, after)
            if name not in after or not name.endswith(WRITTEN) or name.rpartition(".")[0] in here}


def _write(path, data):
    if data is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        records.write_atomic(path, data, own_temp=True)
    elif path.exists():
        records._past_a_meeting(path.unlink)


def _take_over(game, held, news):
    """Put what Godot has written into the game: {name: bytes, or None for a file that goes}. All of it or nothing, and nothing
    when the game is no longer as it was when the copy was made: `held` are the fingerprints from then."""
    changed = _differ(held, _prints(game, _names(game, seen=True)))
    if changed:
        raise Problem(f"the game was changed while Godot was working ({_few(changed)}), so nothing was written. Run this again")
    old = {name: (game / name).read_bytes() if (game / name).is_file() else None for name in news}
    done = []
    try:
        for name in sorted(news, key=lambda name: (news[name] is not None, name)):  # on Windows menu.tscn and Menu.tscn are one file
            done.append(name)
            _write(game / name, news[name])
    except OSError as e:
        for name in reversed(done):
            with contextlib.suppress(OSError):
                _write(game / name, old[name])
        left = [name for name in done if ((game / name).read_bytes() if (game / name).is_file() else None) != old[name]]
        raise Problem(f"{done[-1]} cannot be written ({e.strerror or e}). Is it open in another program? "
                      + (f"Could not be put back: {_few(left)}" if left else "The game is as it was"))


def setup(game_dir):
    """Let Godot write its own files of a new game. Returns the names of those that are new or changed.

    The first scene is made only when project.godot names none yet. From then on it belongs to the game, which may change
    it, rename it or start with another one, and only the title, the .uid and the .import files are brought up to date.
    """
    game, godot = _game(game_dir), _godot()
    first = _first_scene(game)
    if first and not first.startswith("uid://") and not (game / first).is_file():
        raise Problem(f"project.godot starts the game with {first}, which is not there. Put it back, or name another scene with an edit")
    with _alone(game), _Work() as work:
        made, script = work / "game", ("--script", str(SETUP), "--")
        copy(game, made)
        before, held = _of_godot(made), _prints(made, _names(made, seen=True))
        if not (made / "project.godot").exists():
            (made / "project.godot").touch()  # Godot wants a file to be there. It fills it in itself
        with _aside(made, "override.cfg"):  # Godot would mix its settings into project.godot
            _must(verdict(windowless(godot, made, *script, "settings", timeout=120, log=work / "1.log"), "writing the settings"))
        _must(build(made))
        if first is None:
            _must(verdict(windowless(godot, made, *script, "scene", timeout=120, log=work / "2.log"), "writing the boot scene"))
        _must(import_assets(godot, made))
        scripts = [name for name in _names(made, seen=True) if name.endswith(".cs")]
        missing = [name for name in ("project.godot", *([SCENE] if first is None else []), *(name + ".uid" for name in scripts))
                   if not (made / name).is_file() or not (made / name).stat().st_size]
        if missing:
            raise Problem("Godot reported no error but did not write " + _few(missing))
        news = _news(before, made, set(_names(game)))
        _take_over(game, held, news)
    return sorted(news, key=lambda name: name.endswith(WRITTEN))


def sync(game_dir):
    """Give every new script and asset the .uid or .import file that Godot makes for it, and take away what is left over
    (`unsynced`). Nothing else is changed. Returns (added, taken away), two lists of names."""
    game, godot = _game(game_dir, is_set_up=True), _godot()
    with _alone(game), _Work() as work:
        made = work / "game"
        copy(game, made)
        held = _prints(made, _names(made, seen=True))
        _must(import_assets(godot, made))
        missing, left_over = unsynced(game, made)
        _take_over(game, held, {**{name: (made / name).read_bytes() for name in missing}, **dict.fromkeys(left_over)})
    return missing, left_over


def _edit_script(game, script):
    """The name of an edit script in its game, such as Assets/Editor/add_menu.gd."""
    there = [path.resolve() for path in (Path(script), game / script) if path.is_file()]
    if not there:
        raise Problem(f"{script} is not there. An edit is a GDScript file of the game, in {EDITS}/")
    found = next((path for path in there if path.is_relative_to(game / EDITS) and path.suffix == ".gd"), None)
    if found is None:
        raise Problem(f"{there[0]} is not a GDScript file (.gd) in the game's {EDITS}/, and nothing else can be an edit")
    if not re.search(r"\bquit\b", found.read_text(encoding="utf-8", errors="replace")):
        raise Problem(f"{found.name} never calls quit(), so Godot would run it and not end")
    return found.relative_to(game).as_posix()


def _start(godot, made):
    """Start the game for a moment, without a window. Returns what is wrong, or None."""
    if _first_scene(made) is None:
        return "project.godot names no scene to start with"
    return verdict(windowless(godot, made, "--quit-after", "10", timeout=60, log=Path(made).parent / "start.log"), "the game")


def _without(known, text):
    """What Godot printed, without these complaints and the lines that belong to them."""
    kept, skipped = [], False
    for line in text.split("\n"):
        skipped = line.strip() in known or skipped and line[:1].isspace()
        if not skipped:
            kept.append(line)
    return "\n".join(kept)


def _run_edit(godot, made, script, arguments, known):
    """Run an edit script. Returns what it printed. `known` is what Godot complains of without it, too."""
    with _aside(made, "override.cfg"):  # Godot would mix its settings into project.godot
        ran = windowless(godot, made, "--script", "res://" + script, "--", *arguments,
                         timeout=EDIT_LIMIT, log=Path(made).parent / "edit.log",
                         watch=lambda line: ERROR_LIMIT if _ERROR.match(line) and line.strip() not in known else None)
    ran.out, ran.err = _without(known, ran.out), _without(known, ran.err)
    said = "\n".join(line for line in [*ran.out.rstrip("\n").split("\n"), *ran.err.split("\n")] if not HEADER.match(line)).strip()
    found = [line for line in errors(ran) if _ERROR.match(line)]  # when Godot cannot use a script, something else stands above that
    if found:
        more = f" (+{len(found) - 1} more)" if len(found) > 1 else ""
        cut = ". It did not come to its end: an error ends the function that it happens in, here before quit()" if ran.code is None else ""
        raise Problem(f"{script} printed errors: {found[0][:300].rstrip('.')}{more}{cut}", said)
    problem = verdict(ran, script)
    if problem:
        raise Problem(problem + (". It has to call quit() in every case" if ran.code is None else ""), said)
    return said


def _change(godot, made, script, arguments, report):
    """Let an edit script change a copy of the game. Raises Problem when it did not go well or left something unsound."""
    def everything():
        return _prints(made, _names(made, leave_out=lambda path, names: {".godot"}))

    def load():
        return _load(godot, made, [name for name in _names(made, seen=True) if name.lower().endswith((".tscn", ".scn", ".tres", ".res"))])

    # The game may be unsound before, because an edit may be what mends it: a setting that names a file which is gone, say.
    # So what Godot complains of without the script does not count against it. But afterwards all has to be well.
    unsound = import_assets(godot, made)
    _must(build(made))
    (lost, known), there = load(), everything()
    said = _run_edit(godot, made, script, arguments, known)
    if said:
        report(said)
    changed = _differ(there, everything())
    others = [name for name in changed if not of_godot(name)]
    if others:
        raise Problem(f"{script} also changed {_few(others)}. An edit is for the files that only Godot writes, such as .tscn and .tres; "
                      "the others you change yourself")
    if not changed:
        raise Problem(f"{script} came to its end and changed nothing. Did it save, with ResourceSaver.save() or ProjectSettings.save()?")
    if unsound:  # from the beginning, because Godot says some things only once
        shutil.rmtree(made / ".godot", ignore_errors=True)
    problem = import_assets(godot, made)
    if problem and problem == unsound:
        problem += ". It did so before, too"
    problem = problem or (build(made) if unsound else None)
    if not problem:
        broken = [f"{name} ({why})" for name, why in load()[0].items() if name not in lost]
        problem = f"Godot cannot load {_few(broken, 3)}" if broken else _start(godot, made)
    _must(problem and f"after {script} {problem}")


def edit(game_dir, script, arguments=(), report=_say):
    """Let Godot run a script of the game that changes its scenes, its resources or its settings. Returns {name: "new",
    "changed" or "gone"}. `report` gets what the script printed.

    It works on a copy. What it wrote comes into the game when it ended without an error and wrote nothing but files of
    Godot's, when no scene is there that Godot cannot load and could load before, and when the game still starts.
    """
    game, godot = _game(game_dir, is_set_up=True), _godot()
    script = _edit_script(game, script)
    with _alone(game), _Work() as work:
        made = work / "game"
        copy(game, made)
        before, held, here = _of_godot(made), _prints(made, _names(made, seen=True)), set(_names(made))
        try:
            _change(godot, made, script, arguments, report)
            news = _news(before, made, here)
            _must(not news and f"what {script} wrote was gone again after Godot had imported the game, so nothing has changed")
        except Problem as e:
            raise Problem(f"{str(e).rstrip('.')}. The game is as it was", e.said)
        _take_over(game, held, news)
    return {name: "gone" if data is None else "changed" if name in before else "new" for name, data in news.items()}


def _commit(game):
    """The commit that a game is at, with "+changes" when it is not as it was committed, or "unknown". Bug reports that are
    not committed yet are no change of the game."""
    git = shutil.which("git")
    ask = [git, "--no-optional-locks", "-C", str(game)]
    try:
        head = run([*ask, "rev-parse", "HEAD", "HEAD:./"], game, 30) if git else None  # the second is there when it holds the game
        if head is None or head.code != 0:
            return "unknown"
        changes = run([*ask, "status", "--porcelain", "--", ".", ":(exclude)bugs"], game, 30)
    except OSError:
        return "unknown"
    return head.out.split("\n")[0] + ("+changes" if changes.code != 0 or changes.out.strip() else "")


class _Values:
    """The values that a game is to play with: those of one variant of an experiment, or its own when both are None."""

    def __init__(self, tuning, variant, report):
        if (tuning is None) != (variant is None):
            raise Problem("--tuning and --variant belong together: the file with the values, and what they are called")
        if variant is not None and not _VARIANT.fullmatch(variant):
            raise Problem(f"--variant is an experiment and one of its variants, such as E-0001/a, and not {variant}")
        if tuning is not None and not Path(tuning).is_file():
            raise Problem(f"{tuning} is not there. `python tools/experiment.py play-file` writes it")
        self.given = [] if tuning is None else [f"--tuning={Path(tuning).resolve()}", f"--variant={variant}"]  # behind the --
        self.variant, self.report, self.played = variant, report, variant is None

    def listen(self, line):
        """Hand on what the game says about its values, at once: it has to be read before anybody judges the game."""
        found = _TUNING.match(line)
        if found:
            self.played |= found[1].startswith(f"tuning: {self.variant} ")
            self.report(found[1])

    def verdict(self, ran):
        """What was wrong with the game, or None. A variant that the game did not confirm is wrong."""
        problem = verdict(ran, "the game")
        if not self.played:
            return f"the game never said that it plays {self.variant}, so nobody has seen that variant" + (f"; {problem}" if problem else "")
        return problem


def play(game_dir, tuning=None, variant=None, report=_say):
    """Open a copy of the game in a window, with the values of a variant when `tuning` names the file that holds them.
    Returns what was wrong meanwhile, or None."""
    game, godot = _game(game_dir), _godot()
    values, bugs = _Values(tuning, variant, report), game / "bugs"
    given = [f"--bugs={bugs}", f"--commit={_commit(game)}", *values.given]

    def bundles():
        return {path.name for path in bugs.iterdir() if path.is_dir()} if bugs.is_dir() else set()

    with _Work() as work:
        report("Preparing the game. This takes a few seconds.")
        _must(prepare(godot, game, work / "game"))
        report("Opening the window. Close it when you are done.")
        before = bundles()
        ran = run([godot, "--path", str(work / "game"), "--log-file", str(work / "godot.log"), "--", *given], work / "game", None, values.listen)
    for name in sorted(bundles() - before):
        report(f"New bug report: {bugs / name}")
    return values.verdict(ran)


def boot(game_dir, report=_say):
    """Run the boot test in a copy of the game. Returns how many of its tests passed, such as 15/15. `report` gets a line for
    each test as soon as it is done. What else was printed only matters when one failed, so it comes with the Problem."""
    game, godot, others = _game(game_dir), _godot(), []

    def listen(line):
        if _TESTED.match(line):
            report(line)
        elif not HEADER.match(line):
            others.append(line)

    with _Work() as work:
        _must(prepare(godot, game, work / "game"))
        ok, text = boot_test(godot, work / "game", work, listen)
    if not ok:
        raise Problem(text, "\n".join(others).strip())
    return text


def _screen():
    """What stands before a command that opens a window which nobody needs to see: on Linux a screen of its own, else nothing."""
    if not sys.platform.startswith("linux"):
        return []
    makes_one = shutil.which("xvfb-run")
    if makes_one:
        return [makes_one, "-a", "-s", "-screen 0 1920x1080x24"]
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        return []
    raise Problem("there is no screen here, and without one Godot draws nothing. xvfb-run makes one (on Debian and Ubuntu in the package xvfb)")


def picture(game_dir, file, ticks=60, tuning=None, variant=None, report=_say):
    """Play a copy of the game for so many ticks with nobody at the keys, and save what its window shows then. Returns what
    was wrong meanwhile, or None. The picture is saved all the same: it may show what was wrong."""
    game, godot, file = _game(game_dir), _godot(), Path(file).resolve()
    if file.suffix != ".png":
        raise Problem(f"{file.name} does not end in .png, and nothing else is written")
    inside = [folder for folder in file.parents if folder.is_relative_to(game) and folder != game]
    if file.is_relative_to(game) and not any(folder.name.startswith(".") or (folder / ".gdignore").is_file() for folder in inside):
        raise Problem(f"Godot would take {file.relative_to(game).as_posix()} for a part of the game. Put the picture into .studio/, or into a "
                      "folder with a .gdignore, such as tickets/")
    if ticks < 1:
        raise Problem("--ticks must be at least 1")
    values, screen = _Values(tuning, variant, report), _screen()
    with _Work() as work:
        _must(prepare(godot, game, work / "game"))
        ran = run([*screen, godot, "--path", str(work / "game"), "--log-file", str(work / "godot.log"), "--audio-driver", "Dummy",
                   "--fixed-fps", "60", "--script", str(PICTURE), "--", f"--picture={work / 'picture.png'}", f"--ticks={ticks}", *values.given],
                  work / "game", PICTURE_LIMIT, values.listen)
        there = (work / "picture.png").is_file()
        if there:
            file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(work / "picture.png", file)
            report(f"Saved: {file}")
    return values.verdict(ran) or (None if there else "the game ended before the picture was taken")


def _long_run(godot, made, work):
    """Play the game of a copy that has LONG_RUN in it, while .NET keeps cleaning up its memory. Returns what is wrong, or None."""
    ran = windowless(godot, made, "--fixed-fps", "60", "--script", "res://Assets/Tests/LongRun.cs", timeout=60, log=work / "long.log")
    return verdict(ran, "the long run")


def crashes(game_dir, times, report=print):
    """Start Godot `times` times in each of four ways. Returns how many starts were not sound."""
    game, godot = _game(game_dir), _godot()
    report(f"Godot {version(godot)}, {times} starts of each kind")
    bad = 0
    with _Work() as work:
        made = work / "game"
        _must(prepare(godot, game, made))
        shutil.copyfile(LONG_RUN, made / "Assets" / "Tests" / "LongRun.cs")
        _must(build(made))

        def fresh(step):
            shutil.rmtree(made / ".godot", ignore_errors=True)
            return step()

        kinds = (
            ("boot test", lambda: (lambda ok, text: None if ok else text)(*boot_test(godot, made, work))),
            ("long run while .NET keeps cleaning up its memory", lambda: _long_run(godot, made, work)),
            # these two throw the build away, so they come last
            ("import, as the checks do it", lambda: fresh(lambda: import_assets(godot, made))),
            ("import with the C# project there, as opening the editor does it",
             lambda: fresh(lambda: verdict(windowless(godot, made, "--import", timeout=600), "the import"))),
        )
        for kind, start in kinds:
            sound, slowest = 0, 0.0
            for n in range(1, times + 1):
                began = time.monotonic()
                problem = start()
                slowest = max(slowest, time.monotonic() - began)
                sound += problem is None
                if problem:
                    report(f"  {n}: {problem}")
            report(f"{sound} of {times} sound, slowest {slowest:.1f} seconds: {kind}")
            bad += times - sound
    return bad


def _tell(written, gone, nothing=""):
    if written:
        print("Godot wrote: " + ", ".join(written))
    if gone:
        print("Taken away: " + ", ".join(gone))
    if not written and not gone:
        print(f"Nothing to do: {nothing}.")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cut = argv.index("--") if "--" in argv else len(argv)  # by hand: argparse does it differently from one Python to the next
    ap = argparse.ArgumentParser(description="Start Godot for a game of this studio.")
    sub = ap.add_subparsers(dest="command", required=True)
    for name, text in (("setup", "let Godot write its own files of a new game, or the title of game.json into project.godot"),
                       ("edit", "let Godot run a script of the game that changes its scenes, its resources or its settings; what "
                                "is behind -- goes to the script"),
                       ("sync", "after files were added or taken away: the .uid and .import files that belong to them"),
                       ("play", "open the game in a window"),
                       ("boot", "run the boot test alone"),
                       ("picture", "save what the game looks like, with nobody at the keys"),
                       ("crashes", "count how often Godot crashes in each of the ways the studio starts it")):
        p = sub.add_parser(name, help=text)
        p.add_argument("game_dir")
        if name == "edit":
            p.add_argument("script", help=f"a .gd file in the game's {EDITS}/")
        if name == "picture":
            p.add_argument("file", help="the .png file to write")
            p.add_argument("--ticks", type=int, default=60, help="how long the game plays before that; 60 are a second (default 60)")
        if name in ("play", "picture"):
            p.add_argument("--tuning", help="a file with the values of one variant of an experiment")
            p.add_argument("--variant", help="what that variant is called, such as E-0001/a")
        if name == "crashes":
            p.add_argument("--times", type=int, default=30)
    args, more = ap.parse_args(argv[:cut]), argv[cut + 1:]
    if more and args.command != "edit":
        ap.error("only `edit` takes something behind --")
    try:
        if args.command == "setup":
            _tell(setup(args.game_dir), [], "Godot's files are as they should be")
        elif args.command == "edit":
            done = edit(args.game_dir, args.script, more)
            _tell([name + (" (new)" if what == "new" else "") for name, what in done.items() if what != "gone"],
                  [name for name, what in done.items() if what == "gone"])
        elif args.command == "sync":
            _tell(*sync(args.game_dir), "every script and every asset has the file that Godot makes for it, and none is left over")
        elif args.command == "play":
            _must(play(args.game_dir, args.tuning, args.variant))
        elif args.command == "boot":
            print(f"The boot test: {boot(args.game_dir)} passed")
        elif args.command == "picture":
            _must(picture(args.game_dir, args.file, args.ticks, args.tuning, args.variant))
        else:
            if args.times < 1:
                raise Problem("--times must be at least 1")
            return 1 if crashes(args.game_dir, args.times) else 0
        return 0
    except (Problem, OSError) as e:
        if getattr(e, "said", ""):
            print(e.said, file=sys.stderr)
        print(f"PROBLEM: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
