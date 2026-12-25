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
  python tools/godot_run.py sync <game_dir>      After scripts, pictures or sounds were added, renamed or taken away: the
                                                 .uid and .import files that belong to them. A renamed file that git knows
                                                 under its old name keeps its uid and the settings of its import.
  python tools/godot_run.py play <game_dir> [--tuning <file> --variant E-0001/a]
                                                 Open the game in a window, also with the values of one variant of an
                                                 experiment. Bug reports made meanwhile lie in the game's bugs/ folder.
  python tools/godot_run.py boot <game_dir>      The boot test alone, test by test. C8 (checks.py --godot) runs it, too,
                                                 and looks at more.
  python tools/godot_run.py picture <game_dir> <file.png> [--ticks 60] [--tuning <file> --variant E-0001/a]
                                                 What the game looks like after so many ticks, 60 to a second, with
                                                 nobody at the keys.

All of them work on a fresh copy of the game in a temporary folder. `setup`, `edit` and `sync` put the files that
Godot wrote back into the game, all of them or none, and only when every step went well. One of them at a time works
on a game; another one waits. They take the Godot that game.json names and no other. The builder can use them only in
the copy of its ticket, and that is where its pictures go as well (C12).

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

To delete or rename a scene it uses DirAccess, as in DirAccess.remove_absolute("res://Assets/Scenes/Old.tscn"), and
changes what names that scene as well: an edit that leaves a scene broken is refused. When a C# file has got another name,
an edit gives the new one to the scenes that name the old one: root.set_script(load("res://Assets/Game/New.cs")).

A MultiMesh keeps nothing without a window that is set for one instance alone. Its `buffer` takes the numbers of all of
them, for each one those of its Transform2D `t`: t.x.x, t.y.x, 0, t.origin.x, t.x.y, t.y.y, 0, t.origin.y. Of a Transform3D
they are t.basis.x.x, t.basis.y.x, t.basis.z.x, t.origin.x, then the same four with .y at the end, and with .z. Behind them
stand four for its colour and four of its own data, when it uses these.

A script may change what Godot owns (`of_godot`) and nothing else. That holds inside the copy: it can write anywhere on the
computer. What it changes in the game itself is found and named, but nothing here can stop it or undo it. An edit may begin
with a game that does not start, to mend it, but afterwards the game has to start.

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
import threading
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import records  # noqa: E402

PROJECT = "Game.csproj"  # the same in every game; project.godot names it as its assembly
SCENE = "Assets/Scenes/Boot.tscn"  # what a new game starts with
BOOT_TEST = "res://Assets/Tests/BootTest.cs"
BOOT_LIMIT = 120  # seconds for the boot test, which takes about 12
IMPORT_LIMIT = 600  # seconds for an import, which takes 5 to 30 for a small game
STANDSTILL = 60  # seconds without a new line, after which an import is thought to hang: it names each file that it takes up
EDITS = "Assets/Editor"  # where the scripts of `edit` lie
EDIT_LIMIT = 60  # seconds for such a script, which takes about 1
ERROR_LIMIT = 5  # seconds it still has after its first error: that ends the function it is in, so quit() may never come
TURN_LIMIT = 60  # seconds to wait for another setup, edit or sync of the same game
PICTURE_LIMIT = 120  # seconds for a picture, which takes about 5
SHORT = 3  # seconds: nobody has played a game whose window was open for less
GODOT_NAMES = ("project.godot", "export_presets.cfg", "override.cfg")  # with GODOT_ENDINGS: what only Godot writes (C24).
GODOT_ENDINGS = (".tscn", ".scn", ".tres", ".res", ".lmbake", ".import", ".uid")  # Keep in step with hooks/protect_tests.py.
WRITTEN = (".uid", ".import")  # what Godot puts beside a script and beside a picture or a sound
# For any file x Godot loads what x.remap names, and for a script x also what x.import names, and does not say so: the boot test
# could be another one. It makes a .remap file only in an exported game, and never an .import file for any of these.
SWAPS = (".remap", *(ending + ".import" for ending in (".cs", ".gd", ".gdshader", ".gdshaderinc", *GODOT_ENDINGS)))
NOT_SET_UP = "the game has no project.godot yet. Run `setup` first"
SETUP = Path(__file__).resolve().parent / "godot_setup.gd"
FILES = Path(__file__).resolve().parent / "godot_files.gd"
LOST = "ERROR: Godot cannot load it"  # what godot_files.gd says of such a file
PICTURE = Path(__file__).resolve().parent / "godot_picture.gd"
# What no copy of a game takes along. A .user file can change what is built, the tests too, and git does not show it to anybody.
LEFT_OUT = shutil.ignore_patterns(".godot", ".git", "bin", "obj", ".studio", ".worktrees", "__pycache__", "*.user")
STOPS = [getattr(signal, name) for name in ("SIGTERM", "SIGHUP", "SIGBREAK") if hasattr(signal, name)]  # and Ctrl+C is SIGINT
HEADER = re.compile(r"^Godot Engine v(\S+)", re.M)  # the first line of every start
_VERSION = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?\.([a-z]+\d*)\.(.+)")
_COLOUR = re.compile(r"\x1b\[[0-9;]*m")
_ERROR = re.compile(r"(?:[A-Z]+ )?ERROR: ")
_WARNING = re.compile(r"(?:[A-Z]+ )?WARNING: ")
_LOOKED_FOR = re.compile(r"\s+at: .*\(drivers[\\/]")  # stands below an error over what this computer lacks: Vulkan, a sound card
_ANOTHER_WAY = re.compile(r"WARNING: (.*(?:switching|falling back) to .*)")
_TUNING = re.compile(r"(?:ERROR: )?(tuning:.*)")  # what a game says about the values it plays with (Assets/Game/TuningSource.cs)
_VARIANT = re.compile(records.EXPERIMENT_ID.pattern + "/[a-z]")
_TESTED = re.compile(r"  (?:PASS|FAIL)  ")  # what the boot test says about one of its tests


class Problem(Exception):
    """Something the person has to know; the message says it in full. `said` is what Godot printed, when that helps."""

    def __init__(self, message, said=""):
        super().__init__(message)
        self.said = said


class Blocked(Problem):
    """What this role may not do (C12)."""


class Touched(Problem):
    """An edit script has changed the game itself, and not only the copy that it works on."""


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
        self.last, self.since = None, time.monotonic()  # the last line, and since when it has been the last one

    def look(self):
        """Give `watch` the lines that are new. Returns the numbers that it answered with."""
        *lines, self.rest = (self.rest + self.file.read()).split(b"\n")
        for line in lines:
            if line != self.last:
                self.last, self.since = line, time.monotonic()
        answers = [self.watch(_text(line).rstrip("\r")) for line in lines if self.watch]
        return [answer for answer in answers if answer is not None]


def _wait(process, ends, watched, quiet):
    """The exit code of a program that ended by itself, or None when the time `ends` came before that, or when it had said
    nothing but the same line for `quiet` seconds."""
    while True:
        try:
            return process.wait(max(0, min(0.1, ends - time.monotonic())))
        except subprocess.TimeoutExpired:
            for each in watched:
                ends = min([ends, *(time.monotonic() + seconds for seconds in each.look())])
            if time.monotonic() >= ends or quiet is not None and time.monotonic() >= max(each.since for each in watched) + quiet:
                return None


@contextlib.contextmanager
def _stoppable():
    """While this lasts, a program that somebody ends from outside stops as it does at Ctrl+C: the Godot that it has started
    is ended too, and the temporary folders go. Where somebody else sees to such a signal, it is left to them."""
    def stop(number, _):
        raise SystemExit(128 + number)
    mine = [number for number in STOPS if threading.current_thread() is threading.main_thread() and signal.getsignal(number) == signal.SIG_DFL]
    for number in mine:
        signal.signal(number, stop)
    try:
        yield
    finally:
        for number in mine:
            signal.signal(number, signal.SIG_DFL)


@contextlib.contextmanager
def _to_the_end():
    """What is done meanwhile is done to its end. Whoever wants to stop the program (Ctrl+C, or from outside) waits for it."""
    came, before = [], {}
    if threading.current_thread() is threading.main_thread():
        for number in (signal.SIGINT, *STOPS):
            if signal.getsignal(number) is not None:
                before[number] = signal.signal(number, lambda number, _: came.append(number))
    try:
        yield
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)
    if came:
        signal.raise_signal(came[0])


def run(cmd, cwd, timeout, watch=None, quiet=None):
    """Run a program with a time limit.

    What it prints goes to files and not to pipes. On Windows the program we start may start another, which would hold
    a pipe open, and waiting for the end of the pipe would then outlast the limit.

    `watch` gets each line that the program prints, as soon as it is there. When it answers with a number, the program has
    that many seconds left and no more. `quiet` is how many seconds it may go on without a new line: one that hangs can print
    the same one again and again.
    """
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1", DOTNET_CLI_UI_LANGUAGE="en",
               MSBUILDDISABLENODEREUSE="1")
    started = time.monotonic()
    with _stoppable(), contextlib.ExitStack() as stack:
        watched = []
        if watch is None and quiet is None:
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
            code = _wait(process, float("inf") if timeout is None else started + timeout, watched, quiet)
            if code is None:
                _end(process)
        except BaseException:  # Ctrl+C, or somebody ends this program: leave nothing running
            _end(process)
            raise
        for each in watched:  # what came at the very end
            each.look()
        said = []
        for stream in (out, err):
            stream.seek(0)
            said.append(_text(stream.read()))
    return Ran(code, said[0], said[1], time.monotonic() - started)


def completed(cmd, cwd, timeout):
    """`run` with the answers of subprocess.run: a CompletedProcess, or TimeoutExpired. `dotnet run` starts the game's rules as
    a program of their own, and rules that never end went on using a processor after the one that was started had been ended."""
    ran = run(cmd, cwd, timeout)
    if ran.code is None:
        raise subprocess.TimeoutExpired(cmd, timeout)
    return subprocess.CompletedProcess(cmd, ran.code, ran.out, ran.err)


def errors(ran):
    """Every complaint in what Godot printed: a line that says ERROR anywhere, and whatever else stands on the error
    stream, except warnings. Lines that belong to the one above them are indented and are left out. What this computer
    lacks is no fault of the game when Godot goes on without it."""
    found = []
    for text, all_of_it in (ran.out, False), (ran.err, True):
        lines, lacks = text.split("\n"), []
        for line, below in zip(lines, [*lines[1:], ""]):
            if _ANOTHER_WAY.match(line):
                lacks = []
            elif _ERROR.match(line) or all_of_it and line.strip() and not line[0].isspace() and not _WARNING.match(line):
                (lacks if _LOOKED_FOR.match(below) else found).append(line.strip())
        found += lacks
    return found


def _said(ran):
    """What a program printed, without the first line of Godot."""
    return "\n".join(line for line in [*ran.out.rstrip("\n").split("\n"), *ran.err.split("\n")] if not HEADER.match(line)).strip()


def _shortened(text, most=60, longest=400):
    """The beginning and the end of what a program printed. It can be endless."""
    lines = [line if len(line) <= longest else line[:longest] + " ..." for line in text.split("\n")]
    if len(lines) <= most:
        return "\n".join(lines)
    return "\n".join([*lines[:most // 2], f"... {len(lines) - most} more lines ...", *lines[-(most // 2):]])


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
    if Path(value).is_dir():
        raise Problem(f"GODOT_BIN names a folder, and it has to name the program in it (on Windows the file that ends in _console.exe): {value}")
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


def _hidden(game):
    """What is wrong with files that Godot looks at and that no copy takes along, because they lie in a folder called bin or obj.
    Or None. What a build has left there does not count: beside a project file, or with what it makes when that one is gone."""
    def built(path, names):
        beside = any(name.lower().endswith(".csproj") for name in names)
        return {name for name in names if name.lower() in ("bin", "obj") and (beside or any(
            Path(path, name, left).exists() for left in ("project.assets.json", "Debug", "Release")))}
    found = [name for name in _names(game, seen=True, leave_out=built) if _is_left_out(name)]
    return _no_part_of_it(found) if found else None


def _is_left_out(name):
    """Does this file lie in a folder that git and the studio's tools take for what a build has left behind? Windows does not
    mind capitals."""
    return bool({"bin", "obj"} & set(name.lower().split("/")[:-1]))


def _no_part_of_it(names):
    return (f"{_few(names)}: what lies in a folder called bin or obj, or in one of the studio's own such as .studio, is not part of the game. "
            "Git leaves it out, and so do the studio's tools. Give the folder another name")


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


def windowless(godot, project_dir, *args, timeout, log=None, watch=None, quiet=None):
    """Start Godot without a window in a project."""
    keep = ["--log-file", str(log)] if log else []  # else a game leaves its log in a folder of the person's own
    return run([godot, "--headless", "--path", str(project_dir), *keep, *args], project_dir, timeout, watch, quiet)


@contextlib.contextmanager
def _aside(project_dir, name):
    """Without this file of a copy for a while. One that comes in its place meanwhile stays."""
    path, away = Path(project_dir) / name, Path(project_dir).parent / (name + ".aside")
    there = path.exists()
    if there:
        records._past_a_meeting(lambda: path.replace(away))  # a virus scanner looks at a file that was just made
    try:
        yield
    finally:
        if there and not path.exists():
            records._past_a_meeting(lambda: away.replace(path))


def _failed(folder, name):
    """Is this an .import file that says that Godot could not import its file?"""
    return name.endswith(".import") and b"\nvalid=false" in (Path(folder) / name).read_bytes()


def import_assets(godot, project_dir):
    """Let Godot import what lies in the project. Returns what is wrong, or None.

    The C# project is put aside meanwhile. An import starts Godot's editor mode, and in 4.8.0 that can crash on Windows
    when it finds a C# project (https://github.com/godotengine/godot/issues/126525). An import does without. So this is
    only for a copy: in the game itself an import that is cut off would leave it without its project.

    What the import says at its first go is not always so. Godot begins with what project.godot names, such as a theme, the
    picture of the mouse cursor and the translations, and complains of every font, picture and table in them that it has not
    imported yet. So after an error it imports everything once more, with what it made at first in its place, and what it
    says then counts. An import can also stand still for good, at random (seen with a 3D texture). Then it begins anew.
    """
    project_dir = Path(project_dir)
    made = project_dir / ".godot"

    def go(quiet=None):
        for name in _names(project_dir, seen=True):
            if _failed(project_dir, name):  # Godot would neither try again nor say a word about it
                (project_dir / name).unlink()
        return windowless(godot, project_dir, "--import", timeout=IMPORT_LIMIT, quiet=quiet)

    with _aside(project_dir, PROJECT):
        ran = go(STANDSTILL)
        if ran.code is None and ran.seconds < IMPORT_LIMIT:
            shutil.rmtree(made, ignore_errors=True)
            ran = go()  # as long as it takes: it may only have been slow
        if ran.code == 0 and errors(ran):
            shutil.rmtree(made / "editor", ignore_errors=True)  # which files it has seen
            for name in made.glob("imported/*.md5"):  # which of them it has imported
                name.unlink()
            ran = go()
    return verdict(ran, "the import")


def prepare(godot, game, to):
    """Make a copy of the game in the folder `to`, imported and built, ready to start. Returns what is wrong, or None.

    A copy, so that nothing an earlier import or build left in the game counts, and nothing in the game is changed.
    """
    if not (Path(game) / PROJECT).is_file():
        return f"{PROJECT} is missing"
    if not (Path(game) / "project.godot").is_file():
        return NOT_SET_UP
    hidden = _hidden(game)
    if hidden:
        return hidden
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
    files are not missing in it. A file that the import has written anew counts as missing: one from a time when its picture
    was broken or lay in another place, or when a table had other languages. But an addon may come with one of another Godot.
    Left over is what belongs to a file that is gone, and what Godot does not make (SWAPS); but an addon may come with some.
    """
    here, there = set(_names(game)), set(_names(made))

    def beside(names, a_file_of_the_game):
        return sorted(name for name in names if name.endswith(WRITTEN) and (name.rpartition(".")[0] in here) == a_file_of_the_game)

    def is_another(name):
        return _odd_line(name, *((Path(folder) / name).read_bytes() for folder in (game, made))) is not None
    anew = {name for name in beside(here & there, True) if not name.startswith("addons/") and is_another(name)}
    swaps = {name for name in here if name.lower().endswith(SWAPS) and not name.startswith("addons/")}
    return beside(there - here | anew, True), sorted({*beside(here, False), *swaps})


_UID = re.compile(r'\A\[gd_(?:scene|resource) [^\n]*?\buid="(uid://\w+)"|^uid="(uid://\w+)"$|\A(uid://\w+)\s*\Z', re.M)  # .tscn, .import, .uid


def _uids(folder):
    """The files of a game that have a uid, by which others can name them: {name: uid}. It stands in the first line of a scene
    or a resource, and for every other file in the .import or .uid file beside it."""
    found = {}
    for name in _names(folder, seen=True):
        if name.lower().endswith((".tscn", ".tres", *WRITTEN)):
            uid = _UID.search((Path(folder) / name).read_bytes().decode("utf-8", "replace").replace("\r\n", "\n"))
            if uid:
                found[name.rpartition(".")[0] if name.endswith(WRITTEN) else name] = uid[1] or uid[2] or uid[3]
    return found


def _named_by_uid(folder):
    """What the scenes and resources of a game name by its uid: pairs, the uid and the file that had it then."""
    return {(uid, name) for scene in _names(folder, seen=True) if scene.lower().endswith((".tscn", ".tres"))
            for uid, name in re.findall(r'^\[ext_resource [^\n]*?\buid="(uid://\w+)" path="res://([^"]+)"',
                                        (Path(folder) / scene).read_text(encoding="utf-8", errors="replace"), re.M)}


def _twins(folder):
    """Files with the same uid, because one was copied together with it: a list of lists of names. Godot takes one for the
    other, and only warns of it at the import. The first of each list is the one that keeps the uid, as far as one can tell:
    one of an addon, one that others name by it, one whose .import file was made for it. Two of the same addon are its own."""
    together = {}
    for name, uid in _uids(folder).items():
        together.setdefault(uid, []).append(name)
    twins = {uid: names for uid, names in together.items() if len(names) > 1 and not all(name.startswith("addons/") for name in names)}
    named = _named_by_uid(folder) if twins else ()

    def is_the_copy(uid, name):
        settings = Path(folder) / (name + ".import")
        elsewhere = settings.is_file() and f'\nsource_file="res://{name}"' not in settings.read_text(encoding="utf-8", errors="replace")
        return not name.startswith("addons/"), (uid, name) not in named, elsewhere, name
    return [sorted(names, key=lambda name: is_the_copy(uid, name)) for uid, names in twins.items()]


def _with_helper(godot, made, what, given, limit=120):
    """Run godot_files.gd in a prepared copy. Returns how it ended; it says `@ done` when it came to its end."""
    work = Path(made).parent
    (work / "files.json").write_text(json.dumps(given), encoding="utf-8")
    return windowless(godot, made, "--script", str(FILES), "--", what, str(work / "files.json"), timeout=limit, log=work / "files.log")


def _load(godot, made, names, save=False):
    """Let Godot load these files of a prepared copy, and with `save` also save each where it lies. Returns {name: what is
    wrong with it, a list} for those that are broken, and all that Godot complained of meanwhile.

    Broken is a file that Godot cannot load, that needs one which is gone, or that holds what godot_files.gd names. What else
    Godot complains of is no proof: it does so also of sound resources of some kinds that its own editor has saved.
    """
    ran = _with_helper(godot, made, "save" if save else "load", names)
    before, *said = re.split(r"^@ (.*)\n", ran.err, flags=re.M)  # then a name, what was said of it, the next name and so on
    if not re.search(r"^@ done$", ran.out, re.M) or not said or said[-2]:  # after the last file comes one without a name
        ran.err = before + "".join(said[1::2])
        raise Problem(f"Godot did not get through the scenes of the game{' (' + said[-2] + ')' if said and said[-2] else ''}: "
                      f"{verdict(ran, 'loading them') or 'it did not say that it was done'}")
    broken, known = {}, errors(Ran(0, "", before))
    for name, complaints in zip(said[:-2:2], said[1:-2:2]):
        faults = re.findall(r"^@! (.*)$", complaints, re.M)
        others = errors(Ran(0, "", re.sub(r"^@! .*\n", "", complaints, flags=re.M)))
        if LOST in others and not faults:
            faults = [f"Godot cannot load it: {others[0].removeprefix('ERROR: ')}"]
        if faults:
            broken[name] = faults
        known += others
    return broken, known


_HEAD = re.compile(r"^\[(?:gd_scene|gd_resource|ext_resource) .*", re.M)
_BY_UID = re.compile(r'^\[ext_resource [^\n]*?\buid="uid://[^\n]* (id="[^"]*")\]', re.M)
_ELSEWHERE = re.compile(r"^(?:path(?:\.\w+)?=.*|dest_files=.*|metadata=\{\n(?:.*\n)*?\})\n", re.M)
_NEVER_THE_SAME = re.compile(r'^\[(?:gd|sub)_resource type="(?:Cubemap|CubemapArray|ImageTexture|ImageTexture3D|Texture2DArray|'
                             r'PortableCompressedTexture2D|GLTFNode)"', re.M)
_WORKED_OUT = re.compile(r'^\[(?:gd|sub)_resource type="(?:AnimationNodeBlendSpace2D|BoneMap|PolygonPathFinder|SkeletonModification2D\w*)"|'
                         r"^(?:stencil_mode = |metadata/_stencil_owned = |add_uv2 = true|use_(?:scale|rotation|rotation_velocity)_3d = true)", re.M)
_OF_CODE = re.compile(r"^(?:script|shader) = ", re.M)
_PART = re.compile(r"\[[a-z_]+[ \]]")  # [node name="..."] or [resource], and not a list
_QUOTE = re.compile(r'(?<!\\)(?:\\\\)*"')
_NUMBER = re.compile(r"(?<![\w.])(-?\d+(?:\.\d+)?(?:e[+-]?\d+)?)(?![\w.])")
_NEEDLESS_ZERO = re.compile(r"-?0\d|-?\d+\.\d+0(?!\d)")


def _own_head(match, by_uid):
    """The first line of a scene or a resource, or its reference to another file, without what is not its own. When a
    reference names the uid of the file, Godot goes by that, and the path is only where the file lay once."""
    not_its_own = "uid|type" if match[0].startswith("[ext_") else "uid|script_class"
    head = re.sub(rf' (?:{not_its_own})="[^"]*"', "", match[0])
    its_id = re.search(r' (id="[^"]*")\]$', head)
    return re.sub(r' path="[^"]*"', "", head) if its_id and its_id[1] in by_uid else head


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


def _to_compare(there, saved):
    """Both texts of a scene or a resource, without the parts that `_odd_line` does not compare."""
    sides = [_parts(there), _parts(saved)]
    of_code = any(_OF_CODE.search(part) and not part.startswith("[node ") for side in sides for part in side)
    out = set()  # the first lines of those parts. The one of a .tres file's own values does not say of what kind they are
    for side in sides:
        for part in side:
            whole = side[0].split("\n")[0] + "\n" + part if part.startswith("[resource]") else part
            if part.startswith(("[sub_", "[resource]")) and (of_code or _WORKED_OUT.search(whole)) or of_code and part.startswith("[ext_"):
                out.add(part.split("\n")[0])
    if not out:
        return there, saved
    return ["\n".join(part.strip("\n") for part in side if part.split("\n")[0] not in out) for side in sides]


def _read_back(one, other):
    """Can the number `other` be what Godot makes of `one` when it reads it? It takes 18 digits and no more, with those zeros
    that a small number begins with, so the last ones of a long number are lost: 0.019999999552965164, which is 0.02f in C#,
    becomes 0.01999999955296516. And now and then it writes a number with more digits than it needs: 4.6746644999999996 for
    4.6746645, which was one of 32 bits when it was written first. But it never writes 1.50 for 1.5, or 3 for 3.0."""
    (digits, _, power), (others, _, its_power) = one.partition("e"), other.partition("e")
    if float(one) == float(other):
        return power == its_power and ("." in digits) == ("." in others) and not _NEEDLESS_ZERO.match(digits)
    one, other = float(one), float(other)
    return abs(one - other) <= max(2e-13 * abs(one), 1e-290)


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
    - the uid= of a scene and of what it refers to, which only the editor writes, what kind of file it refers to, and where
      that one lay when it was named by its uid, too;
    - in an .import file, where the result lies and in which form, which depends on the computer;
    - the values that belong to a script or a shader. One that is the same as in the code is not written, and the code can
      have changed since. In a file with such values only the first line and the nodes are compared;
    - a file with a texture whose picture only the renderer holds, because without a window there is none, or with a
      GLTFNode, whose place in space is worked out anew each time. Nothing of it is compared;
    - the values of a part that Godot works out by itself (_WORKED_OUT): the editor writes some that a Godot without a window
      does not. That part is not compared.
    """
    there, saved = (raw.decode("utf-8", "replace").replace("\r\n", "\n") for raw in (there, saved))
    if name.endswith(".import"):
        there, saved = _ELSEWHERE.sub("", there), _ELSEWHERE.sub("", saved)
    elif name != "project.godot":
        if _NEVER_THE_SAME.search(there):
            return None
        by_uid = set(_BY_UID.findall(there))
        there, saved = _to_compare(*(_HEAD.sub(lambda match: _own_head(match, by_uid), text) for text in (there, saved)))
    for one, other in itertools.zip_longest(there.split("\n"), saved.split("\n")):
        if not _the_same(one, other):
            return one, other
    return None


def _place(one, other, most=80):
    """Two lines that are not the same, as a message shows them: of long ones the part where they begin to differ."""
    same = len(os.path.commonprefix([one or "", other or ""]))
    begins = max(0, same - most // 2) if max(len(one or ""), len(other or "")) > most else 0
    return ["nothing" if line is None else ("..." if begins else "") + repr(line[begins:begins + most]) for line in (one, other)]


def foreign(godot, game, made):
    """The files of a game that something else than Godot has written. Returns two lists: those that are broken, each with
    what is wrong (`_load`), and those that Godot would write differently, each with the place. `made` is a prepared copy of
    the game. It is afterwards as it was before.

    Godot loads each of them and saves it where it lies. Seen with 4.8.0 and scenes and resources of every kind that it can
    make, saved by a script or by the editor: what Godot wrote comes out the same, but for what `_odd_line` leaves out. Not
    looked at: .import files, for which there is `unsynced`; .scn, .res and .lmbake files, which come out differently the first
    time; export_presets.cfg and override.cfg, which Godot does not write when it saves a project; and addons/, which holds
    what somebody else has made, maybe with another Godot.

    Not everything that a hand has written can be told: a value of another size is as good as Godot's own, and so is what the
    comparison leaves out. Of a node's values only the names are looked at, and those only when it has no script.
    """
    made = Path(made)
    if (made / "project.binary").exists():
        return [], ["project.binary (Godot takes the settings out of it and not out of project.godot)"]
    names = [name for name in _names(made, seen=True) if not name.startswith("addons/")
             and (name.lower().endswith((".tscn", ".tres")) or name == "project.godot")]
    there, saved = {name: (made / name).read_bytes() for name in names}, {}
    try:
        with _aside(made, "override.cfg"):  # Godot would mix its settings into project.godot
            broken, _ = _load(godot, made, names, save=True)
    finally:
        for name in names:
            saved[name] = (made / name).read_bytes()
            (made / name).write_bytes(there[name])
    odd = {name: _odd_line(name, there[name], saved[name]) for name in names if name not in broken}
    return ([f"{name} ({_few(broken[name], 3)})" for name in names if name in broken],
            ["{} (there is {} where Godot writes {})".format(name, *_place(*line)) for name, line in odd.items() if line])


def amiss(godot, game, made):
    """What is wrong with the files of a game that only Godot writes (C8, C24), in one line with the command to run, or None.
    `made` is a prepared copy of the game."""
    typed = factory_common.typed(Path(game).resolve())
    sync, edit = f"`python tools/godot_run.py sync {typed}`", f"`python tools/godot_run.py edit {typed} <script.gd>`"
    twins = _twins(game)
    scenes = [names for names in twins if any(name.lower().endswith((".tscn", ".tres")) for name in names)]
    if scenes:
        return (f"{' and '.join(scenes[0])} have the same uid, because one is a copy of the other, and Godot takes one for the other. A script "
                f"that loads the copy and saves it takes the uid away from it: {edit}")
    missing, left_over = unsynced(game, made)
    new = [name for name in missing if not (Path(game) / name).is_file()]
    said = [f"{_few(names)} {'is' if len(names) == 1 else 'are'} {what}" for names, what in
            ((new, "missing"), ([name for name in missing if name not in new], "not what Godot makes of the file beside it now"),
             (left_over, "left over from a file that is gone, or not made by Godot")) if names]
    said += [f"{' and '.join(names)} have the same uid" for names in twins]
    if said:
        return f"{' and '.join(said)}: run {sync}"
    try:
        broken, odd = foreign(godot, game, made)
    except Problem as e:
        return str(e)
    if broken:
        return f"not sound: {_few(broken, 3)}. Put back what is gone, or mend the scene with a script and {edit}"
    if odd:
        return (f"not as Godot writes it: {_few(odd, 3)}. Only Godot writes such a file: put back what was there before, and make the "
                f"change with a script and {edit}")
    return None


# --------------------------------------------------------------------------- commands
def _must(problem):
    if problem:
        raise problem if isinstance(problem, Problem) else Problem(problem)


def _say(text):
    print(text, flush=True)  # at once, also when an agent reads it out of a file


def _game(game_dir, is_set_up=False):
    game = Path(game_dir).resolve()
    if not (game / PROJECT).is_file():
        raise Problem(f"{game} is not a Godot game of this studio (no {PROJECT})")
    if is_set_up and not (game / "project.godot").is_file():
        raise Problem(NOT_SET_UP)
    return game


def _godot():
    godot = binary()
    if godot is None:
        raise Problem("GODOT_BIN is not set. Set it to the path of Godot's .NET build, as README.md says, and open a new window after that")
    return godot


def _to_write(game_dir, is_set_up=False):
    """The game, for a command that writes into it. Refuses one that it must not touch, or of which it would lose something."""
    game = _game(game_dir, is_set_up)
    _its_own_copy(game)
    _must(_hidden(game))
    return game


def _its_godot(game):
    """Godot, for a command that writes into this game: another version than the game's would write its files in its own way."""
    godot = _godot()
    try:
        wanted = json.loads((game / "game.json").read_text(encoding="utf-8-sig"))["godot_version"]
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise Problem(f"game.json does not say which Godot the game is made with ({type(e).__name__}: {e})")
    found = version(godot)
    if found != wanted:
        raise Problem(f"GODOT_BIN is Godot {found}, the game is made with {wanted}")
    return godot


def _its_own_copy(folder):
    """C12: the builder lets these commands write in the copy of its ticket only, as hooks/protect_tests.py lets it write there
    only by hand. A copy of the game that it made somewhere else to try something is nobody's."""
    if factory_common.current_role() != "builder":
        return
    mine, there = os.environ.get("STUDIO_TICKET"), factory_common.copy_of(str(folder))[1]
    mine = mine if records.is_ticket_id(mine) else None
    if there == mine if mine else there:
        return
    listed = factory_common.load_studio_json().get("projects")
    games = [(factory_common.studio_root() / p["path"]).resolve() for p in (listed if isinstance(listed, list) else ())
             if isinstance(p, dict) and isinstance(p.get("path"), str)]
    if not there and not any(above in games or (above / "studio.json").exists() or (above / ".git").exists() for above in (folder, *folder.parents)):
        return
    said = (f"C12 worktree isolation (P4): the builder writes in the copy of its ticket{' ' + mine if mine else ''} only, a folder like "
            f"games/.worktrees/<game>-T-0001/games/<game>, and {folder} is not there")
    factory_common.emit("control.blocked", said, project=factory_common.project_slug(str(folder)), actor="builder", ticket=mine, control="C12",
                        status="blocked", data={"path": str(folder)})
    raise Blocked(said + "." + factory_common.role_note())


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

    def there(name):
        return (game / name).read_bytes() if (game / name).is_file() else None
    old, done = {name: there(name) for name in news}, []
    try:
        with _to_the_end():
            try:
                for name in sorted(news, key=lambda name: (news[name] is not None, name)):  # on Windows menu.tscn and Menu.tscn are one file
                    done.append(name)
                    _write(game / name, news[name])
            except BaseException as e:
                for name in reversed(done):
                    with contextlib.suppress(OSError):
                        _write(game / name, old[name])
                left = [name for name in done if there(name) != old[name]]
                raise Problem(f"{done[-1]} cannot be written ({getattr(e, 'strerror', None) or e}). Is it open in another program? "
                              + (f"Could not be put back: {_few(left)}" if left else "The game is as it was"))
    except (KeyboardInterrupt, SystemExit) as e:
        e.add_note("What Godot wrote is in the game all the same: " + _few(sorted(news)))
        raise


def setup(game_dir):
    """Let Godot write its own files of a new game. Returns the names of those that are new or changed.

    The first scene is made only when project.godot names none yet. From then on it belongs to the game, which may change
    it, rename it or start with another one, and only the title, the .uid and the .import files are brought up to date.
    """
    game = _to_write(game_dir)
    godot, first = _its_godot(game), _first_scene(game)
    if first and not first.startswith("uid://") and not (game / first).is_file():
        raise Problem(f"project.godot starts the game with {first}, which is not there. Put it back, or name another scene with an edit")
    with _alone(game), _Work() as work:
        made, script = work / "game", ("--script", str(SETUP), "--")
        before, held, _ = _to_change(game, made)
        if not (made / "project.godot").exists():
            (made / "project.godot").touch()  # Godot wants a file to be there. It fills it in itself
        with _aside(made, "override.cfg"):  # Godot would mix its settings into project.godot
            _must(verdict(windowless(godot, made, *script, "settings", timeout=120, log=work / "1.log"), "writing the settings"))
        _must(build(made))
        if first is None:
            _must(verdict(windowless(godot, made, *script, "scene", timeout=120, log=work / "2.log"), "writing the boot scene"))
        _must(_import_as_c8(godot, made))
        scripts = [name for name in _names(made, seen=True) if name.endswith(".cs")]
        missing = [name for name in ("project.godot", *([SCENE] if first is None else []), *(name + ".uid" for name in scripts))
                   if not (made / name).is_file() or not (made / name).stat().st_size]
        if missing:
            raise Problem("Godot reported no error but did not write " + _few(missing))
        news = _news(before, made, set(_names(game)))
        _take_over(game, held, news)
    return sorted(news, key=lambda name: name.endswith(WRITTEN))


def _to_change(game, made):
    """Make the copy `made` of a game, for a command that brings something back. In the copy the .uid and .import files already
    follow files with another name. Returns what the game has now, Godot's files as {name: bytes} and the fingerprints for
    `_take_over`, and the names of those that have followed."""
    copy(game, made)
    before, held = _of_godot(made), _prints(made, _names(made, seen=True))
    followed = _along(game, made)
    _own_uids(made)
    return before, held, followed


def _along(game, made):
    """Files that have got another name: let their .uid or .import file go along, and with it their uid and the settings of the
    import. Only git can tell that it is the same file: it knows what the old one held, also when that is committed already.
    Returns the new names of those that went along."""
    names = set(_names(made))
    alone = {name: name.rpartition(".")[0] for name in sorted(names) if name.endswith(WRITTEN) and name.rpartition(".")[0] not in names}
    held = _last_in_git(game, sorted(set(alone.values()))) if alone else {}
    kinds, new = {Path(name).suffix.lower() for name in held}, {}
    for name in sorted(names) if held else ():
        if Path(name).suffix.lower() in kinds and not any(name + ending in names for ending in WRITTEN):
            data = (Path(made) / name).read_bytes()
            for form in {data, data.replace(b"\r\n", b"\n")}:  # git may keep a text with other line ends
                new.setdefault(hashlib.sha1(b"blob %d\0" % len(form) + form).hexdigest(), set()).add(name)
    followed = []
    for name, owner in alone.items():
        same = new.get(held.get(owner), set())
        if same:
            its = min(same, key=lambda name: (Path(name).name != Path(owner).name, name))  # when a whole folder was moved
            same.remove(its)
            followed.append(its + "." + name.rpartition(".")[2])
            (Path(made) / name).replace(Path(made) / followed[-1])
    return followed


def _last_in_git(game, names):
    """What git last held under each of these names of a game: {name: the id of the content}. Empty without git."""
    git, found = shutil.which("git"), {}
    ask = [git, "--no-optional-locks", "--literal-pathspecs", "-C", str(game), "log", "--format=", "--raw", "--no-abbrev", "--no-renames",
           "--relative", "-z", "--"]
    with contextlib.suppress(OSError):
        for some in (names[i:i + 100] for i in range(0, len(names), 100)) if git else ():
            for mode, old, new, name in re.findall(r":\d+ (\d+) (\w+) (\w+) \w\0([^\0]+)", run([*ask, *some], game, 60).out):
                found.setdefault(name, old if mode == "000000" else new)  # the latest comes first, and that may have been its end
    return found


def _own_uids(made):
    """Files that were copied together with their .uid or .import file: take the uid away from all but one of them, and Godot
    gives each its own at the import. The settings in an .import file stay."""
    for _, *others in _twins(made):
        for name in others:
            uid, settings = Path(made) / (name + ".uid"), Path(made) / (name + ".import")
            uid.unlink(missing_ok=True)
            if settings.is_file():
                settings.write_bytes(re.sub(rb'(?m)^uid="uid://.*\n', b"", settings.read_bytes()))


def _import_as_c8(godot, made):
    """Import a copy whose .import files go into the game. When an import writes one of them anew, there is another one from the
    beginning, because C8 starts with what stands in it then: Godot can have put something there of which it complains itself,
    such as the uid of a file that it has not made. Returns what is wrong, or None."""
    there = _of_godot(made)
    problem = import_assets(godot, made)
    if problem or not any(name.endswith(".import") and name in there and _odd_line(name, there[name], data) for name, data in _of_godot(made).items()):
        return problem
    shutil.rmtree(Path(made) / ".godot", ignore_errors=True)
    return import_assets(godot, made)


def _settings(file):
    """What an .import file says about how its file is imported: {name: value}, both as text, and by what."""
    text = file.read_text(encoding="utf-8", errors="replace")
    by = re.search(r'^importer="(.*)"$', text, re.M)
    return dict(re.findall(r"^([\w/]+)=(.*)$", text.partition("[params]")[2], re.M)), by and by[1]


def _lost_settings(game, made, followed):
    """What to say about .import files whose file is gone, when they hold other settings than Godot has just given to new files
    of that kind: one of these may be the same file, changed and with another name. `followed` are those that `_along` knew."""
    here, said, new, old = set(_names(game)), [], {}, []
    for name in _names(made):
        owner = name.removesuffix(".import")
        if owner != name and name not in followed and (name in here) != (owner in here):
            settings, by = _settings(made / name)
            old.append((name, settings, by)) if name in here else new.setdefault(by, []).append((owner, settings))
    for name, settings, by in old:
        own = [f"{key}={value}" for key, value in settings.items() if by in new and new[by][0][1].get(key, value) != value]
        if own:
            said.append(f"{name} belongs to a file that is gone, and holds settings that a new one does not have: {_few(own)}. If that file is "
                        f"{' or '.join(owner for owner, _ in new[by][:6])} now, set them there with an edit (ConfigFile)")
    return said


def sync(game_dir, report=_say):
    """Give every new script and asset the .uid or .import file that Godot makes for it, let the one of a renamed file go along
    with it, bring the one of a moved, copied or changed file up to date, and take away what is left over (`unsynced`). Nothing
    else is changed. Returns (written, taken away), two lists of names. `report` gets what somebody may want to know about it."""
    game = _to_write(game_dir, is_set_up=True)
    godot = _its_godot(game)
    with _alone(game), _Work() as work:
        made = work / "game"
        _, held, followed = _to_change(game, made)
        problem = _import_as_c8(godot, made)
        if problem and "res://" in problem:
            problem += ". When a scene or a setting names a file that is gone or has another name now, mend that first, with an edit"
        _must(problem)
        missing, left_over = unsynced(game, made)
        said = _lost_settings(game, made, followed)
        _take_over(game, held, {**{name: (made / name).read_bytes() for name in missing}, **dict.fromkeys(left_over)})
    for line in said:
        report(line)
    return missing, left_over


def _edit_script(game, script):
    """The name of an edit script in its game, such as Assets/Editor/add_menu.gd."""
    there = [path.resolve() for path in (Path(script), game / script) if path.is_file()]
    if not there:
        raise Problem(f"{script} is not there. An edit is a GDScript file of the game, in {EDITS}/")
    found = next((path for path in there if path.is_relative_to(game / EDITS) and path.suffix == ".gd"), None)
    if found is None:
        raise Problem(f"{there[0]} is not a GDScript file (.gd) in the game's {EDITS}/, and nothing else can be an edit")
    code = found.read_text(encoding="utf-8", errors="replace")
    if not re.search(r"\bquit\b|\bfunc _(?:physics_)?process\b", code):  # the second ends Godot when it returns true
        raise Problem(f"{found.name} has no quit(), so Godot would run it and not end. An edit calls it when it is done, also when a step fails")
    if places := re.search(r"\.(set_instance_(?:transform|transform_2d|color|custom_data))\s*\(", code):
        raise Problem(f"{found.name} calls {places[1]}(), which does nothing without a window: the MultiMesh would be saved empty. Set its `buffer`, "
                      "which holds the places and colours of all instances in one PackedFloat32Array")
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
    said = _said(ran)
    found = [line for line in errors(ran) if _ERROR.match(line)]  # when Godot cannot use a script, something else stands above that
    if found:
        more = f" (+{len(found) - 1} more)" if len(found) > 1 else ""
        cut = ". It did not come to its end: an error ends the function that it happens in, here before quit()" if ran.code is None else ""
        raise Problem(f"{script} printed errors: {found[0][:300].rstrip('.')}{more}{cut}", said)
    problem = verdict(ran, script)
    if problem:
        raise Problem(problem + (". It has to call quit() in every case" if ran.code is None else ""), said)
    return said


def _in_the_copy(game, script, step):
    """Do this with a script of the game, and see that it left the game itself alone: it can write to any place."""
    before, failed, said = _prints(game, _names(game)), None, None
    try:
        said = step()
    except Problem as e:
        failed = e
    touched = _differ(before, _prints(game, _names(game)))
    if touched:
        raise Touched(f"while {script} ran, {_few(touched)} changed in the game itself. When the script did that, it wrote to another place than res://, "
                      "which is the copy it works on: take the change back, and let it write there. Else run this again. Nothing else was written")
    if failed:
        raise failed
    return said


def _keep_uids(godot, made, had):
    """Give the scenes and resources that a script has saved their uid back: only the editor writes it, and project.godot or
    another file may name them by it. `had` is what `_uids` found before. Of two that had the same one, only that gets it back
    which others name by it: to load and save a copy is the way to take from it the uid that is not its own."""
    has, named, each = _uids(made), _named_by_uid(made), list(had.values())
    lost = [(name, uid) for name, uid in had.items() if name.lower().endswith((".tscn", ".tres")) and name not in has
            and (made / name).is_file() and (each.count(uid) == 1 or (uid, name) in named)]
    if lost:
        ran = _with_helper(godot, made, "uids", lost)
        _must(verdict(ran, "giving the scenes their uid back") or (None if "@ done" in ran.out else "Godot did not give the scenes their uid back"))


def _change(godot, game, made, script, arguments, report):
    """Let an edit script change a copy of the game. Raises Problem when it did not go well or left something unsound."""
    def everything():
        return _prints(made, _names(made, leave_out=lambda path, names: {".godot"}))

    def load():
        return _load(godot, made, [name for name in _names(made, seen=True) if name.lower().endswith((".tscn", ".scn", ".tres", ".res"))])

    # The game may be unsound before, because an edit may be what mends it: a setting or a scene that names a file which is
    # gone, say. So what Godot complains of without the script does not count against it. But afterwards all has to be well.
    unsound = import_assets(godot, made)
    _must(build(made))
    (broken, known), there, had, twins = load(), everything(), _uids(made), _twins(made)
    said = _in_the_copy(game, script, lambda: _run_edit(godot, made, script, arguments, known))
    if said:
        report(said)
    _keep_uids(godot, made, had)
    changed = _differ(there, everything())
    others = [name for name in changed if not of_godot(name)]
    if others:
        raise Problem(f"{script} also changed {_few(others)}. An edit is for the files that only Godot writes, such as .tscn and .tres; "
                      "the others you change yourself")
    if not changed:
        raise Problem(f"{script} came to its end and changed nothing. Did it save, with ResourceSaver.save() or ProjectSettings.save()?")
    part_of_it = set(_names(made))
    lost = [name for name in changed if (made / name).is_file() and (name not in part_of_it or _is_left_out(name))]
    if lost:
        raise Problem(f"{script} saved " + _no_part_of_it(lost))
    for names in _twins(made):
        if not any(set(names) <= set(before) for before in twins):
            raise Problem(f"{script} left {' and '.join(names)} with the same uid, so that Godot takes one for the other. It has to load the "
                          "one and save it under the other name, and not to copy the file")
    anew = bool(unsound) or any(name == "project.godot" or name.endswith(".import") for name in changed)
    if anew:  # from the beginning, as C8 does it: such a change can come out otherwise there, and Godot says some things only once
        shutil.rmtree(made / ".godot", ignore_errors=True)
    problem = _import_as_c8(godot, made)
    if problem and problem == unsound:
        problem += ". It did so before, too"
    problem = problem or (build(made) if anew else None)
    if not problem:
        now = {name: [fault for fault in faults if fault not in broken.get(name, ())] for name, faults in load()[0].items()}
        said = [f"{name} is not sound ({_few(faults, 3)})" for name, faults in now.items() if faults]
        problem = _few(said, 3) if said else _start(godot, made)
    _must(problem and f"after {script} {problem}")


def edit(game_dir, script, arguments=(), report=_say):
    """Let Godot run a script of the game that changes its scenes, its resources or its settings. Returns {name: "new",
    "changed" or "gone"}. `report` gets what the script printed.

    It works on a copy. What it wrote comes into the game when it ended without an error and wrote nothing but files of
    Godot's, when no scene is broken that was not broken before (`_load`), and when the game still starts.
    """
    game = _to_write(game_dir, is_set_up=True)
    script, godot = _edit_script(game, script), _its_godot(game)
    with _alone(game), _Work() as work:
        made = work / "game"
        before, held, followed = _to_change(game, made)
        try:
            _change(godot, game, made, script, arguments, report)
            news = _news(before, made, set(_names(game)))
            _must(not news and f"what {script} wrote was gone again after Godot had imported the game, so nothing has changed")
        except Touched:
            raise
        except Problem as e:
            raise Problem(f"{str(e).rstrip('.')}. The game is as it was", e.said)
        said = _lost_settings(game, made, followed)
        _take_over(game, held, news)
    for line in said:
        report(line)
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
        self.variant, self.report, self.played, self.since = variant, report, variant is None, None

    def listen(self, line):
        """Hand on what the game says about its values, at once: it has to be read before anybody judges the game."""
        found = _TUNING.match(line)
        if found:
            self.since = self.since or time.monotonic()  # from now on there is something to see
            self.played |= found[1].startswith(f"tuning: {self.variant} ")
            self.report(found[1])

    def verdict(self, ran):
        """What was wrong with the game, or None. A variant that the game did not confirm is wrong."""
        problem = verdict(ran, "the game")
        if not self.played:
            return f"the game never said that it plays {self.variant}, so nobody has seen that variant" + (f"; {problem}" if problem else "")
        return problem


def _another_way(ran, report):
    """Say what Godot did without on this computer: with another way to draw a game may look a little different."""
    for line in _ANOTHER_WAY.findall(ran.out + "\n" + ran.err):
        report(f"About this computer, Godot says: {line}")


def play(game_dir, tuning=None, variant=None, report=_say):
    """Open a copy of the game in a window, with the values of a variant when `tuning` names the file that holds them.
    Returns a Problem when something was wrong meanwhile, or None."""
    game, godot = _game(game_dir), _godot()
    values, bugs = _Values(tuning, variant, report), game / "bugs"
    given = [f"--bugs={bugs}", f"--commit={_commit(game)}", *values.given]

    def bundles():
        return {path.name for path in bugs.iterdir() if path.is_dir()} if bugs.is_dir() else set()

    with _Work() as work:
        report("Preparing the game. This takes a few seconds.")
        _must(prepare(godot, game, work / "game"))
        report("Opening the window. Close it when you are done.")
        before, opened = bundles(), time.monotonic()
        ran = run([godot, "--path", str(work / "game"), "--log-file", str(work / "godot.log"), "--", *given], work / "game", None, values.listen)
    seconds = ran.seconds - ((values.since or opened) - opened)
    report(f"The game was open for {seconds:.{0 if seconds >= 10 else 1}f} seconds.")
    for name in sorted(bundles() - before):
        report(f"New bug report: {bugs / name}")
    _another_way(ran, report)
    problem = values.verdict(ran)
    if not problem and seconds < SHORT:
        problem = f"the window closed after {seconds:.1f} seconds, so nobody can have played it. Does the game end by itself?"
    return Problem(problem, _said(ran)) if problem else None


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
    """Play a copy of the game for so many ticks with nobody at the keys, and save what its window shows then. On Windows and
    on a Mac the window opens for a moment. Returns a Problem when something was wrong meanwhile, or None. The picture is
    saved all the same: it may show what was wrong."""
    game, godot, file = _game(game_dir), _godot(), Path(file).resolve()
    if file.suffix != ".png":
        raise Problem(f"{file.name} does not end in .png, and nothing else is written")
    its = game if file.is_relative_to(game) else factory_common.find_game_root(file)  # it may be another copy of the game
    inside = [folder for folder in file.parents if its and folder.is_relative_to(its) and folder != its]
    if its and not any(folder.name.startswith(".") or (folder / ".gdignore").is_file() for folder in inside):
        raise Problem(f"Godot would take {file.relative_to(its).as_posix()} for a part of the game. Put the picture into .studio/, or into a "
                      "folder with a .gdignore, such as tickets/")
    _its_own_copy(file.parent)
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
    _another_way(ran, report)
    problem = values.verdict(ran) or (None if there else "the game ended before the picture was taken")
    return Problem(problem, _said(ran)) if problem else None


def _tell(written, gone, nothing=""):
    if written:
        print("Godot wrote: " + ", ".join(written))
    if gone:
        print("Taken away: " + ", ".join(gone))
    if not written and not gone:
        print(f"Nothing to do: {nothing}.")


@_stoppable()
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
                       ("picture", "save what the game looks like, with nobody at the keys")):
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
        else:
            _must(picture(args.game_dir, args.file, args.ticks, args.tuning, args.variant))
        return 0
    except (Problem, OSError) as e:
        if getattr(e, "said", ""):
            print(_shortened(e.said), file=sys.stderr)
        print(f"{'BLOCKED [C12]' if isinstance(e, Blocked) else 'PROBLEM:'} {e}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, SystemExit) as e:  # Ctrl+C, or somebody ended it from outside
        state = getattr(e, "__notes__", ["The game is as it was"] if args.command in ("setup", "edit", "sync") else [])
        print(" ".join(["PROBLEM: stopped before it was done.", *state]), file=sys.stderr)
        return e.code if isinstance(e, SystemExit) else 128 + signal.SIGINT


if __name__ == "__main__":
    sys.exit(main())
