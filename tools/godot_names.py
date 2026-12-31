#!/usr/bin/env python3
"""Find the places where a game makes one of Godot's names while it runs.

Controls: C8 (boot smoke: with --godot, tools/checks.py refuses a game in which this finds one).
Principles: P3 (enforce, don't ask), P5 (evidence).

  python tools/godot_names.py <game_dir>     Build a copy of the game and list them. Needs dotnet, not Godot.

A name is an object of Godot's type StringName or NodePath. Each one that is not kept is freed some time later by a thread
of .NET's own, and in Godot 4.8.0 that can meet the game and crash or freeze it, rarely and at random (docs/engine-seams.md,
"Faults of Godot 4.8.0"). One in a `static readonly` field is never freed, so it is safe.

C# does not show where one is made. GetNode("Score"), node.Name = "x", Input.IsActionPressed("jump") and
node.Name == "Player" all make at least one. So this does not read the text of the game but the built Game.dll, with
tools/godot_names.cs. What counts:

  text       a text is turned into a name
  later      the same in a function that stands in a static field, such as Select(i => (StringName)$"slot_{i}")
  gives      a member of Godot's gives one, such as Node.Name, or makes one inside
  container  an Array or Dictionary of Godot's for names: it makes a new one each time one is read
  event      a signal with a name in it gets a method with +=
  called     Godot calls a method of the game that takes a name: the game gives it that method, or never calls it itself
  override   the game has a method that Godot calls with a name, such as _Get
  export     a field with [Export] for a name: Godot makes one for each node
  loose      a static field that is not readonly: the name in it can be replaced, and is then freed

Where a name changes, such as "Enemy" + number: keep the node itself and not the way to it, and name it with SetName(text).

It rather says too much than too little. A method that makes a name for a static field is found too, although it runs only
once: make the name in the line of the field. What it cannot see:

  code that an #if keeps out of the build it reads, which is the Debug build of this computer
  a method that takes a name, when the game calls it itself and a scene file connects it to a signal as well
  names that are made through reflection or `dynamic`
  a method or a class of the game's own with a T in it, when a name takes the place of T
  a name that a static constructor makes and does not keep
  what a function in a static field makes each time, when that function is one of Godot's or comes from a method with a T

And it leaves out what a game cannot help: when a class of the game is loaded, Godot's generated code makes a name for each
parameter of its methods and for each field that holds a node. In the template that is a dozen, at the start. A class is
loaded again at `new Enemy()` when no other Enemy is left. Where they come and go all the time, keep one of them, or the
scene they come from.

Python stdlib only.
"""
import argparse
import atexit
import contextlib
import json
import shutil
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import godot_run  # noqa: E402
from godot_run import Problem  # noqa: E402

BUILT = Path(".godot", "mono", "temp", "bin", "Debug", "Game.dll")  # where godot_run.build leaves the game
READER = Path(__file__).resolve().with_suffix(".cs")
LIMIT = 300  # seconds to build the reader, or to read a game. They take about 6 and 1
WORDS = {
    "text": 'makes a name each time it runs ({where}). Keep it in a "static readonly {what}" field.',
    "later": "makes a name in a function that stands in a static field ({where}) and may run again. Make the names in a loop in the "
             "static constructor instead.",
    "gives": "{what} can give a new name each time ({where}). Go by the node itself, or by a number or text of your own.",
    "container": "{what}: Godot's own containers give a new name each time one is read ({where}). Take a List or Dictionary of .NET's.",
    "event": "{what} hands in a new name at each call ({where}). Take it as a text: Connect(..., Callable.From<string>(...)).",
    "called": "Godot hands {what} a new name at each call ({where}). Let it take a text (string) instead.",
    "override": "Godot hands {what} a new name at each call. Do without this method.",
    "export": "Godot makes a new name for {what} in each node. Export the other node itself, a number or a text instead.",
    "loose": '{what} can be given another name, and then the one made here is freed. Make it a "static readonly" field.',
}
# Only these two files lie in the folder in which the reader is built.
PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net$(BundledNETCoreAppTargetFrameworkVersion)</TargetFramework>
  </PropertyGroup>
</Project>
"""
_reader = None  # the built reader, once there is one
_building = threading.Lock()  # held while somebody builds it


def _build_reader(dotnet):
    """Build tools/godot_names.cs. Returns the path of the program.

    In a new folder, once for each run of Python, and gone when that ends. `dotnet run <file>` would keep its build in the
    person's own folder: it then takes an old build for the new program when the file has an older time stamp, two first
    starts at the same moment fail, and it leaves a compiler running. `dotnet build <file>` leaves a folder there each time
    as well. So a project is made of a copy of the file, and nothing lies beside it that could change it.
    """
    global _reader
    if _reader is None or not _reader.is_file():
        folder = Path(tempfile.mkdtemp(prefix="studio-names-"))
        atexit.register(shutil.rmtree, folder, True)
        shutil.copyfile(READER, folder / READER.name)
        project = folder / (READER.stem + ".csproj")
        project.write_text(PROJECT, encoding="utf-8")
        ran = godot_run.run([dotnet, "build", project.name, "-c", "Debug", "-v:q", "-p:UseSharedCompilation=false", "-p:UseAppHost=false",
                             "-p:RunAnalyzers=false", *factory_common.DOTNET_RUN_ALONE, "--artifacts-path", folder / "out"], folder, LIMIT)
        built = folder / "out" / "bin" / READER.stem / "debug" / (READER.stem + ".dll")
        if ran.code != 0 or not built.is_file():
            why = f"it did not end within {LIMIT} seconds" if ran.code is None else (ran.out + ran.err).strip()[-300:] or (
                f"dotnet said nothing, ended with exit code {ran.code}, and there is no {built.relative_to(folder).as_posix()}")
            raise Problem(f"tools/{READER.name} does not build: {why}")
        _reader = built
    return _reader


def build_ahead(dotnet):
    """Build the reader while something else is at work, such as Godot's import. `found` waits for it."""
    def build():
        with _building, contextlib.suppress(Problem, OSError):  # `found` tries again, and says what is wrong
            _build_reader(dotnet)
    threading.Thread(target=build).start()


def _line(place):
    """One finding in words, with the file and the line in front."""
    where = place["file"] or "Game.dll"
    if place["line"]:
        where += f":{place['line']}"
    return f"{where}: " + WORDS[place["sort"]].format(what=place["what"], where=place["where"])


def found(dll):
    """Every place in a built game that makes a name while the game runs: one line of text for each.

    An empty list means that every method of the game was read and none makes one. When that cannot be known it raises a
    Problem. The files of the build that belong to the dll must lie beside it, as godot_run.build leaves them.
    """
    dll = Path(dll).resolve()
    dotnet = shutil.which("dotnet")
    if dotnet is None:
        raise Problem("dotnet not found")
    if not dll.is_file():
        raise Problem(f"the game is not built: there is no {dll}")
    with _building:
        reader = _build_reader(dotnet)
    ran = godot_run.run([dotnet, reader, dll], reader.parent, LIMIT)
    if ran.code is None:
        raise Problem(f"reading {dll.name} did not end within {LIMIT} seconds")
    if ran.code != 0 or ran.err.strip():
        raise Problem(f"{dll.name} cannot be read: {ran.err.strip()[:300] or f'the reader ended with exit code {ran.code}'}")
    try:
        said = json.loads(ran.out)
        methods, lines = int(said["methods"]), [_line(place) for place in said["places"]]
    except (ValueError, KeyError, TypeError, RecursionError) as e:
        raise Problem(f"the answer of tools/{READER.name} cannot be read: {type(e).__name__}: {e}")
    if methods < 1:
        raise Problem(f"no method of the game was found in {dll.name}, so nothing is proven")
    return lines


def verdict(project_dir):
    """What C8 says about a built copy of the game: None when no place makes a name, else how many do and the first three."""
    try:
        lines = found(Path(project_dir) / BUILT)
    except Problem as e:
        return f"whether the game makes Godot's names while it runs cannot be known: {e}"
    if not lines:
        return None
    count = "1 place makes" if len(lines) == 1 else f"{len(lines)} places make"
    shown = lines[:3] + ["all of them: python tools/godot_names.py <game_dir>"] * (len(lines) > 3)
    return f"{count} one of Godot's names while the game runs, which can crash it: " + " | ".join(shown)


def look(game_dir):
    """Build a copy of the game, and look through that. Nothing that an earlier build left in the game counts."""
    game = Path(game_dir).resolve()
    if not (game / godot_run.PROJECT).is_file():
        raise Problem(f"{game} is not a Godot game of this studio (no {godot_run.PROJECT})")
    work = Path(tempfile.mkdtemp(prefix="studio-godot-"))
    try:
        godot_run.copy(game, work / "game")
        wrong = godot_run.build(work / "game")
        if wrong:
            raise Problem(wrong)
        return found(work / "game" / BUILT)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Find the places where a game makes one of Godot's names while it runs.")
    ap.add_argument("game_dir")
    args = ap.parse_args(argv)
    try:
        lines = look(args.game_dir)
    except Problem as e:
        print(f"PROBLEM: {e}", file=sys.stderr)
        return 1
    for line in lines:
        print(line)
    print(f"{len(lines)} found." if lines else "None found: after the start, no code that this can see makes a name of Godot's.")
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
