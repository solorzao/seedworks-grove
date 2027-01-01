"""Which wrong game would the tests of a game still let pass? Breaks one place of its rules at a time, and plays its own tests.

Controls: C5 (who writes the tests learns what they miss). Principles: P2 (whoever checks is independent), P5 (evidence).

  python tools/breaks.py <the game in the ticket's copy>

A test of something that the game does already passes at once, and nobody has seen it fail. This is how one sees it: each number in the rules, but 0, is
made a quarter larger, and each `if` is turned round, one after the other. A place that is broken and that no test in SimTests/Tests.cs sees is
named with its line. The tests of every game (EveryGame.cs) are left out: they see that something has changed, and not that it is wrong.
What only the picture shows, a number for the eye or a guard against what never happens, needs no test.

Of the rules only the game's own files count, those in Assets/Sim that the template has not. Nothing in the game is changed: all of it happens in a
folder of its own, in one build, for each place has a switch (tools/breaks.cs).

Exit 1 when the rules do not build or the tests are red as they are. Python stdlib only.
"""
import argparse
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import godot_run  # noqa: E402

LIMIT = 400  # seconds for all of it
LEFT_OUT = re.compile(r"\b(?:const|static|case|enum|readonly|default|is|out)\b|=>|^\s*(?://|\[)|\bw\.\w+\(|\bWrite\b")  # a call cannot stand there, or it is no rule
NUMBER = re.compile(r'(?<![\w."])([1-9]\d*)(?![\w."]|\.\d)')


def broken(text, first):
    """(the text with a switch at each place, [(line, what is done there)])."""
    places, out = [], []

    def place(line, what):
        places.append((line, what))
        return first + len(places) - 1
    for number, line in enumerate(text.split("\n"), 1):
        code, mark, comment = line.partition("//")
        if code.strip() and not LEFT_OUT.search(line) and '"' not in code:
            code = NUMBER.sub(lambda m: "Break.Number(%d, %s)" % (
                place(number, "%s larger" % m[1]), m[1]), code)
            at = re.search(r"\bif \(", code)
            if at:
                deep = 0
                for end in range(at.end() - 1, len(code)):
                    deep += {"(": 1, ")": -1}.get(code[end], 0)
                    if not deep:
                        code = "%sBreak.Turn(%d, %s)%s" % (code[:at.end()], place(number, "the `if` turned round"), code[at.end():end], code[end:])
                        break
        out.append(code + mark + comment)
    return "\n".join(out), places


def main(argv=None):
    ap = argparse.ArgumentParser(description="Which wrong game would the tests of a game still let pass?")
    ap.add_argument("game_dir", metavar="copy", help="the game in the ticket's copy")
    game = Path(ap.parse_args(argv).game_dir).resolve()
    if not (game / "SimTests" / "Tests.cs").is_file():
        sys.stderr.write("STOP %s has no SimTests/Tests.cs\n" % game)
        return 1
    its = [path for path in sorted((game / "Assets/Sim").rglob("*.cs")) if not (fc.studio_root() / "templates/godot-game" / path.relative_to(game)).exists()
           and path.name != "StandIn.cs"]
    dotnet = shutil.which("dotnet")
    if dotnet is None or not its:
        sys.stderr.write("STOP %s\n" % ("dotnet was not found" if its else "the game has no rules of its own yet"))
        return 1
    with tempfile.TemporaryDirectory(prefix="breaks-", ignore_cleanup_errors=True) as folder:
        work, places = Path(folder) / "game", []
        for name in ("SimTests", "Assets/Sim", "tests", "Assets/Talk.txt", "game.json"):
            if (game / name).is_dir():
                shutil.copytree(game / name, work / name, ignore=shutil.ignore_patterns("bin", "obj"))
            elif (game / name).is_file():
                shutil.copy2(game / name, work / name)
        for path in its:
            text, found = broken(path.read_text(encoding="utf-8"), len(places) + 1)
            (work / path.relative_to(game)).write_text(text, encoding="utf-8")
            places += [(path.name, *one) for one in found]
        shutil.copy2(Path(__file__).with_suffix(".cs"), work / "SimTests" / "Break.cs")
        ran = godot_run.run([dotnet, "build", work / "SimTests/SimTests.csproj", "-nologo", "-v:q", "-nodeReuse:false", "-p:UseSharedCompilation=false", "-p:StartupObject=Break",
                             "-p:TreatWarningsAsErrors=false", "--artifacts-path", Path(folder) / "out", *fc.DOTNET_BUILD_ALONE], work, LIMIT)
        program = next((Path(folder) / "out").glob("bin/**/SimTests.dll"), None)
        if ran.code or not program:
            sys.stderr.write("STOP it does not build with the switches in it, so nothing is known: %s\n" % godot_run.build_errors(ran.out + ran.err, work, "error"))
            return 1
        said, at, usual = {}, 0, "60"
        while at <= len(places):
            lines = re.findall(r"(?m)^(\d+) (.*?)\r?$", godot_run.run([dotnet, program, at, 0 if at == 0 else len(places), usual], work, LIMIT).out)
            if not lines:
                sys.stderr.write("STOP the tests were not played to their end\n")
                return 1
            said.update((int(number), what) for number, what in lines)
            at = max(said) + 1
            usual, _, red = said[0].partition(" ")
            if red:
                sys.stderr.write("STOP as the game is now, this test is red: %s\n" % red)
                return 1
    missed = [places[number - 1] for number in sorted(said) if number and said[number] == "passed"]
    endless = ["%s line %d" % places[number - 1][:2] for number in sorted(said) if said[number] == "endless"]
    print("%d places of the rules were broken, one at a time. The tests of this game saw %d of them." % (len(places), len(places) - len(missed) - len(endless)))
    if endless:
        print("  With these the tests did not come to their end, and nobody knows more: %s" % ", ".join(endless))
    lines = {}
    for name, line, what in missed:
        lines.setdefault((name, line), []).append(what)
    for (name, line), whats in lines.items():
        print("  %s line %d: %s" % (name, line, ", ".join(whats)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
