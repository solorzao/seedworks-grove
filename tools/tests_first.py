#!/usr/bin/env python3
"""Look through the tests of a game before its builder begins: what no builder can make right is mended by qa, and not found an hour later.

Controls: none of its own. What is wrong here turns C7 and C8 red too, but only once all that the tests name has been built.
Principles: P3 (enforce, don't ask), P5 (evidence).

  python tools/tests_first.py <game_dir>     Look through SimTests/ and Assets/Tests/. Needs dotnet, and not Godot.

Before the builder the tests do not build, for they name what is not there yet. So they cannot be run, and a fault of their own hides behind that.
`tools/tests_first.cs` reads them with the compiler's own library, as text: nothing of the game is built or run, nothing stands in for what is missing, and
nothing is written into the game. That program itself is built once and kept in the game's own `.studio/prepared`, where the copies of all tickets find it.
It says two things:

  what the tests ask of the builder   each name that the game's code does not have yet, with its form as the tests use it, and where
  what is wrong in the tests          compiler  a fault that lies in the tests alone, as far as one can see. Now and then it only follows from a name
                                                that is not there yet, so nothing is refused for it
                                      twofold   the same name is called in one place and read in another: no code can be both
                                      endless   a helper that calls itself for ever, whatever the game does
                                      name      one of Godot's names is made while the test runs (tools/godot_names.py says why that can crash it)

`worktree.py save` looks through the tests of the rules by itself when qa saves, and refuses what is certain. What it cannot see: a wrong number, a test that waits for what never comes,
and whether a test fails for the right reason.

Exit codes: 0 nothing is wrong, 1 something is, 2 it could not look.
Python stdlib only.
"""
import argparse
import contextlib
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import godot_run  # noqa: E402
from godot_run import Problem  # noqa: E402

READER = Path(__file__).resolve().with_suffix(".cs")
LIMIT = 900  # seconds to build the reader, or to read a game. They take about 6 and 4, and much longer while others are at work
WORDS = {
    "compiler": "{what}",
    "twofold": "{0} is read here as a value and called in {1}. No code can be both: take one of the two.",
    "endless": "{0} calls itself here for ever: all that leads to this line holds again in {1}. Say what ends it.",
    "name": "{what} makes one of Godot's names each time the test runs, and C8 refuses that: keep it in a \"static readonly\" field, or go by the node itself.",
}
PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net$(BundledNETCoreAppTargetFrameworkVersion)</TargetFramework>
  </PropertyGroup>
  <ItemGroup>
    <Reference Include="$(RoslynTargetsPath)/bincore/Microsoft.CodeAnalysis.dll" />
    <Reference Include="$(RoslynTargetsPath)/bincore/Microsoft.CodeAnalysis.CSharp.dll" />
  </ItemGroup>
</Project>
"""


def _build_reader(dotnet):
    """Build tools/tests_first.cs in a new folder outside of the studio, which is gone when Python ends (as godot_names.py does). Returns the program."""
    folder = Path(factory_common.build_folder("studio-names-"))
    shutil.copyfile(READER, folder / READER.name)
    project = folder / (READER.stem + ".csproj")
    project.write_text(PROJECT, encoding="utf-8")
    ran = godot_run.run([dotnet, "build", project.name, "-c", "Debug", "-v:q", "-p:UseSharedCompilation=false", "-p:UseAppHost=false", "-p:RunAnalyzers=false",
                         *factory_common.DOTNET_RUN_ALONE, "--artifacts-path", folder / "out"], folder, LIMIT)
    built = folder / "out" / "bin" / READER.stem / "debug" / (READER.stem + ".dll")
    if ran.code != 0 or not built.is_file():
        raise Problem("tools/%s does not build: %s" % (READER.name, "it did not end within %d seconds" % LIMIT if ran.code is None else (ran.out + ran.err).strip()[-600:]))
    return built


def _reader(dotnet, game):
    """The program that reads the tests: the one that an earlier look has left in the game's own folder, as long as neither it nor .NET has changed, else built now."""
    shelf, of = (factory_common.own_game(game) or game) / godot_run.SHELF, None
    with contextlib.suppress(OSError):  # then it is built, and the next look perhaps has to do that again
        folder = Path(factory_common.build_folder("studio-names-"))
        of = godot_run.sum_of(godot_run.dotnet_here(folder), godot_run._prints(READER.parent, [READER.name, Path(__file__).name]))
        if godot_run.take(shelf, "tests", of, folder):
            return folder / (READER.stem + ".dll")
    built = _build_reader(dotnet)
    if of:
        godot_run.put(shelf, "tests", of, built.parent, godot_run.everything(built.parent))
    return built


def _sharp():
    """Where Godot keeps what a game is built against, or None: then only the tests of the rules are read."""
    try:
        there = Path(godot_run._godot()).resolve().parent
    except Problem:
        return None
    there = there.parent / "Resources" if there.name == "MacOS" else there  # in a Mac's Godot_mono.app it does not lie beside the program
    found = there / "GodotSharp" / "Api" / "Debug" / "GodotSharp.dll"
    return found if found.is_file() else None


def has_tests(game_dir):
    return (Path(game_dir) / "SimTests" / "SimTests.csproj").is_file()


def look(game_dir, godot=True, certain=False):
    """({what the tests ask of the builder: where}, [what is wrong in them, a line for each]). Raises Problem when nobody can look. godot: read those in
    Assets/Tests too, which takes as long again. certain: without what the compiler says, for now and then that only follows from a name that is not
    there yet, as in a function that is handed over."""
    game, dotnet = Path(game_dir).resolve(), shutil.which("dotnet")
    if not has_tests(game):
        raise Problem("%s is not a game of this studio (no SimTests/SimTests.csproj)" % game)
    if not dotnet:
        raise Problem("dotnet is not here, so nobody can read the tests")
    sharp = _sharp() if godot else None
    ran = godot_run.run([dotnet, _reader(dotnet, game), game, *([sharp] if sharp else [])], game, LIMIT)
    if ran.code != 0:
        raise Problem("the tests cannot be read: " + ((ran.err or ran.out).strip()[-600:] or "it did not end within %d seconds" % LIMIT))
    said = json.loads(ran.out)
    asks = {}
    for one in said["asks"]:
        name = ".".join(filter(None, [one["of"], one["form"]]))
        asks[name + (", as in " + one["like"] if one["like"] else "") + (" gives " + " or ".join(one["gives"]) if one["gives"] else "")] = one["at"]
    return asks, ["%s:%s  %s" % (one["file"], one["line"], WORDS[one["sort"]].format(*one["what"].split("|"), what=one["what"])) for one in said["wrong"] if not certain or one["sort"] != "compiler"]


def in_words(asks):
    return "\n".join("  %s   (%s)" % (name, ", ".join(at[:3]) + (" and %d more" % (len(at) - 3) if len(at) > 3 else "")) for name, at in asks.items())


def main(argv=None):
    ap = argparse.ArgumentParser(description="Look through the tests of a game before its builder begins.")
    ap.add_argument("game_dir", help="the game, or the copy of a ticket")
    a = ap.parse_args(argv)
    try:
        asks, wrong = look(a.game_dir)
    except (Problem, OSError, ValueError) as e:
        print("PROBLEM: %s" % e, file=sys.stderr)
        return 2
    if asks:
        print("The tests ask this of the builder:\n" + in_words(asks))
    print("\n".join(["WRONG in the tests, and no builder can mend it:", *("  " + one for one in wrong)]) if wrong else "Nothing is wrong in the tests that one can see before the game is built.")
    if not _sharp() and any((Path(a.game_dir) / "Assets" / "Tests").glob("**/*.cs")):
        print("Nobody has looked through Assets/Tests/: that needs Godot for .NET, and what a game is built against (GodotSharp) was not found here.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
