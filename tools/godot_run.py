#!/usr/bin/env python3
"""Start Godot from the command line, with a time limit, and read what it says.

Controls: C8 (boot smoke: the Godot tier of tools/checks.py is built on this),
C24 (scene safety: `setup` lets Godot write its own files).
Principles: P3 (enforce, don't ask), P5 (evidence).

  python tools/godot_run.py setup <game_dir>     Godot writes project.godot, the boot scene and the
                                                 .uid files. Safe to run again.
  python tools/godot_run.py play <game_dir>      Open the game in a window.
  python tools/godot_run.py crashes <game_dir> [--times 30]
                                                 Start Godot that often in each of the ways the
                                                 studio uses it, and count how often it crashes.

All of them work on a fresh copy of the game in a temporary folder. `setup` puts the files that
Godot wrote back into the game, and only when every step went well.

GODOT_BIN is the path of Godot's .NET build. On Windows take the file whose name ends in
_console.exe: it waits for Godot and passes on what it prints.

Godot's exit code alone proves little: it is 0 when every frame threw an exception, and when a
build did nothing. So `errors` reads what was printed. A healthy run without a window prints
nothing at all on the error stream.
Python stdlib only.
"""
import argparse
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

PROJECT = "Game.csproj"  # the same in every game; project.godot names it as its assembly
SCENE = "Assets/Scenes/Boot.tscn"
BOOT_TEST = "res://Assets/Tests/BootTest.cs"
BOOT_LIMIT = 120  # seconds for the boot test, which takes about 5
WRITTEN = (".uid", ".import")  # what Godot puts beside a script and beside a picture or a sound
SETUP = Path(__file__).resolve().parent / "godot_setup.gd"
LONG_RUN = Path(__file__).resolve().parent / "godot_long_run.cs"
LEFT_OUT = shutil.ignore_patterns(".godot", ".git", "bin", "obj", ".studio", ".worktrees", "__pycache__")
HEADER = re.compile(r"^Godot Engine v(\S+)", re.M)  # the first line of every start
_VERSION = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?\.([a-z]+\d*)\.(.+)")
_COLOUR = re.compile(r"\x1b\[[0-9;]*m")
_ERROR = re.compile(r"(?:[A-Z]+ )?ERROR: ")
_WARNING = re.compile(r"(?:[A-Z]+ )?WARNING: ")


class Problem(Exception):
    """Something the person has to know; the message says it in full."""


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


def run(cmd, cwd, timeout):
    """Run a program with a time limit.

    What it prints goes to files and not to pipes. On Windows the program we start may start another, which would hold
    a pipe open, and waiting for the end of the pipe would then outlast the limit.
    """
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1", DOTNET_CLI_UI_LANGUAGE="en",
               MSBUILDDISABLENODEREUSE="1")
    started = time.monotonic()
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        process = subprocess.Popen([str(part) for part in cmd], cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=err, start_new_session=os.name != "nt")
        try:
            code = process.wait(timeout)
        except subprocess.TimeoutExpired:
            _end(process)
            code = None
        except BaseException:  # Ctrl+C: leave nothing running
            _end(process)
            raise
        said = []
        for stream in (out, err):
            stream.seek(0)
            said.append(_COLOUR.sub("", stream.read().decode("utf-8", "replace")).replace("\r\n", "\n"))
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


def windowless(godot, project_dir, *args, timeout, log=None):
    """Start Godot without a window in a project."""
    keep = ["--log-file", str(log)] if log else []  # else a game leaves its log in a folder of the person's own
    return run([godot, "--headless", "--path", str(project_dir), *keep, *args], project_dir, timeout)


def import_assets(godot, project_dir):
    """Let Godot import what lies in the project. Returns what is wrong, or None.

    The C# project is put aside meanwhile. An import starts Godot's editor mode, and in 4.8.0 that can crash on Windows
    when it finds a C# project (https://github.com/godotengine/godot/issues/126525). An import does without. So this is
    only for a copy: in the game itself an import that is cut off would leave it without its project.
    """
    project, aside = Path(project_dir) / PROJECT, Path(project_dir).parent / (PROJECT + ".aside")
    project.replace(aside)
    try:
        return verdict(windowless(godot, project_dir, "--import", timeout=600), "the import")
    finally:
        aside.replace(project)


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


def boot_test(godot, project_dir, work):
    """Run Assets/Tests/BootTest.cs in a prepared copy. Returns (ok, text).

    ok needs all of it: Godot ended by itself with exit code 0, printed no error, and left results of this run in which
    every test passed. `work` is a folder for the results and the log.
    """
    run_id = uuid.uuid4().hex  # an old file, or one the game wrote, does not carry it
    results = Path(work) / "results.json"
    ran = windowless(godot, project_dir, "--script", BOOT_TEST, "--", f"--results={results}", f"--run={run_id}",
                     timeout=BOOT_LIMIT, log=Path(work) / "godot.log")
    problem = verdict(ran, "the boot test")
    ok, text = read_results(results, run_id)
    if ran.code is None:
        return False, problem
    if not ok:
        return False, f"the boot test: {text}" + (f"; {problem}" if errors(ran) else "")
    if problem:
        return False, f"{problem}, although its results say {text}"
    return True, text


# --------------------------------------------------------------------------- commands
def _must(problem):
    if problem:
        raise Problem(problem)


def _game(game_dir):
    game = Path(game_dir).resolve()
    if not (game / PROJECT).is_file():
        raise Problem(f"{game} is not a Godot game of this studio (no {PROJECT})")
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


def _of_godot(folder):
    """The files of a game that Godot writes, by name."""
    files = [folder / "project.godot", folder / SCENE]
    files += sorted(p for p in (folder / "Assets").rglob("*") if p.suffix in WRITTEN)
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in files if p.is_file()}


def setup(game_dir):
    """Let Godot write its own files of the game. Returns the names of those that are new or changed."""
    game, godot = _game(game_dir), _godot()
    with _Work() as work:
        made, script = work / "game", ("--script", str(SETUP), "--")
        copy(game, made)
        if not (made / "project.godot").exists():
            (made / "project.godot").touch()  # Godot wants a file to be there. It fills it in itself
        _must(verdict(windowless(godot, made, *script, "settings", timeout=120, log=work / "1.log"), "writing the settings"))
        _must(build(made))
        _must(verdict(windowless(godot, made, *script, "scene", timeout=120, log=work / "2.log"), "writing the boot scene"))
        _must(import_assets(godot, made))
        before, after = _of_godot(game), _of_godot(made)
        scripts = [p.relative_to(made).as_posix() for p in (made / "Assets").rglob("*.cs")]
        missing = [name for name in ("project.godot", SCENE, *(s + ".uid" for s in scripts)) if not after.get(name)]
        if missing:
            raise Problem("Godot reported no error but did not write " + ", ".join(missing))
        new = [name for name in after if after[name] != before.get(name)]
        for name in new:
            (game / name).parent.mkdir(parents=True, exist_ok=True)
            (game / name).write_bytes(after[name])
    return new


def play(game_dir):
    """Open a copy of the game in a window. Returns what Godot complained of meanwhile, or None."""
    game, godot = _game(game_dir), _godot()
    with _Work() as work:
        print("Preparing the game. This takes a few seconds.", flush=True)
        _must(prepare(godot, game, work / "game"))
        print("Opening the window. Close it when you are done.", flush=True)
        log = ("--log-file", str(work / "godot.log"))  # as in windowless
        return verdict(run([godot, "--path", str(work / "game"), *log], work / "game", None), "the game")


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
            ("long run while .NET keeps cleaning up its memory", lambda: verdict(windowless(
                godot, made, "--fixed-fps", "60", "--script", "res://Assets/Tests/LongRun.cs", timeout=60, log=work / "long.log"),
                "the long run")),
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


def main(argv=None):
    ap = argparse.ArgumentParser(description="Start Godot for a game of this studio.")
    sub = ap.add_subparsers(dest="command", required=True)
    for name, text in (("setup", "let Godot write its own files of the game"), ("play", "open the game in a window"),
                       ("crashes", "count how often Godot crashes in each of the ways the studio starts it")):
        p = sub.add_parser(name, help=text)
        p.add_argument("game_dir")
        if name == "crashes":
            p.add_argument("--times", type=int, default=30)
    args = ap.parse_args(argv)
    try:
        if args.command == "setup":
            written = setup(args.game_dir)
            print("Godot wrote: " + ", ".join(written) if written else "Nothing to do: Godot's files are as they should be.")
            return 0
        if args.command == "play":
            _must(play(args.game_dir))
            return 0
        if args.times < 1:
            raise Problem("--times must be at least 1")
        return 1 if crashes(args.game_dir, args.times) else 0
    except Problem as e:
        print(f"PROBLEM: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
