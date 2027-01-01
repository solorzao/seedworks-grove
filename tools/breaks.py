"""Which wrong game would the tests of a game still let pass? Breaks one place of its rules at a time, and plays its own tests.

Controls: C5 (who writes the tests learns what they miss). Principles: P2 (whoever checks is independent), P5 (evidence).

  python tools/breaks.py <the game in the ticket's copy>
  python tools/breaks.py <the game in the ticket's copy> --from 46      goes on where its time was over

A test of something that the game does already passes at once, and nobody has seen it fail. This is how one sees it. What matters most comes first:
  1. the numbers that decide how the game feels (Assets/Sim/Numbers.cs), each a quarter larger, or smaller where the rules go no further
  2. each `if` turned round, and each `bool x = ...;`
  3. each step that changes what the rules remember left out: `Y += Vy;`, `Found++;`, `Best = ...;`
  4. each other number in them, but 0, a quarter larger
A place that is broken and that no test of the game's own sees (SimTests/Tests.cs, SimTests/ForestTests.cs) is named with its line. The tests of every game (EveryGame.cs) are left out: they
see that something has changed, and not that it is wrong. What only the picture shows, a number for the eye or a guard against what never
happens, needs no test. `const` and `static` (all that is filled there), `=>` and `case` are not broken, for no switch can stand there.

Of the rules only the game's own files count, those in Assets/Sim that the template has not. Nothing in the game is changed: all of it happens in a
folder of its own, in one build, for each place has a switch (tools/breaks.cs). It ends by itself after LIMIT seconds, before the command of an
agent is cut off, and says how far it came.

Exit 1 when the rules do not build, the tests are red as they are, or nothing was broken in that time. Python stdlib only.
"""
import argparse
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import godot_run  # noqa: E402
import grow  # noqa: E402

LIMIT = 500  # seconds for all of it: an agent's command ends after 600
LEFT_OUT = re.compile(r"\b(?:const|static|case|enum|readonly|default|is|out)\b|=>|^\s*\[|\bw\.\w+\(|\bWrite\b")  # a call cannot stand there, or it is no rule
NUMBER = re.compile(r'(?<![\w."])([1-9]\d*)(?![\w."]|\.\d)')
FEEL = re.compile(r'\b(?:new Number|new KeyValuePair<string, int>|tuning\.Get)\(\s*"(\w+)"')  # the second in a game that began before there was Numbers.cs
IF, BOOL = re.compile(r"\bif \("), re.compile(r"\bbool \w+ = ([^;{}]+);")
MINE = r"(?:\w+\.)*[A-Z_]\w*(?:\[[^\];]*\])*"  # a field, and no local name: one that got no value does not build
STEP = re.compile(r"(?:(?<=[;{})])|(?<=\belse)|^)\s*((?:%s\s*(?:[-+*/%%|&^]|<<|>>)?=(?![=>])[^;{}]*|%s(?:\+\+|--)|(?:\+\+|--)%s);)" % (MINE, MINE, MINE))
ONCE = re.compile(r"\b(?:static|const)\b[^;{}]*?(?<![=!<>])=(?![=>])")  # it is filled when the program begins, so a switch in its later lines turns nothing
READS = "_values.TryGetValue(name, out v) ? v : fallback"  # in Tuning.cs: each number of the rules comes through here
ERROR = re.compile(r"(\w+\.cs)\((\d+),\d+\): error ")


def _end(code, start):
    """Where the bracket closes that opens at `start`, or -1."""
    deep = 0
    for at in range(start, len(code)):
        deep += {"(": 1, ")": -1}.get(code[at], 0)
        if not deep:
            return at
    return -1


def _once(code):
    """The lines of what is filled once, such as `static readonly Land Isle = new Land(...` down to its `;`."""
    lines = set()
    for one in ONCE.finditer(code):
        deep, at = 0, one.end()
        while at < len(code) and deep >= 0 and (deep or code[at] != ";"):
            deep += 1 if code[at] in "([{" else -1 if code[at] in ")]}" else 0
            at += 1
        lines |= set(range(code.count("\n", 0, one.start()) + 1, code.count("\n", 0, at) + 2))
    return lines


def broken(texts, leave=()):
    """({name: its text with a switch at each place}, [(name, line, what is done there, the number of the feel or None)], what matters most first).
    leave: {(name, line)} where a switch does not build. Place 1 is the first of the list."""
    found, lines, feel = [], {}, set()  # found: (how much it matters, name, line, what, number, [(where in the line, what comes in there)])
    for name, text in texts.items():
        lines[name] = text.split("\n")
        once = _once(grow.bare(text))
        for number, (line, code) in enumerate(zip(lines[name], grow.bare(text).split("\n")), 1):
            its = [m for m in FEEL.finditer(line) if code[m.start():m.start() + 3].strip()]
            for m in its:
                if m[1] not in feel:
                    feel.add(m[1])
                    found.append((0, name, number, "%s larger" % m[1], m[1], []))
            if its or not code.strip() or LEFT_OUT.search(code) or number in once or (name, number) in leave:
                continue
            for m in IF.finditer(code):
                end = _end(code, m.end() - 1)
                if end > 0:
                    found.append((1, name, number, "the `if` turned round", None, [(m.end(), "Break.Turn(%d, "), (end, ")")]))
            for m in BOOL.finditer(code):
                found.append((1, name, number, "`%s` turned round" % m[0].split(" ")[1], None, [(m.start(1), "Break.Turn(%d, "), (m.end(1), ")")]))
            for m in STEP.finditer(code):
                if m[1].count("(") == m[1].count(")"):  # else it stands in the head of a `for`
                    found.append((2, name, number, "`%s` left out" % line[m.start(1):m.end(1)], None, [(m.start(1), "{ if (Break.Goes(%d)) "), (m.end(1), " }")]))
            for m in NUMBER.finditer(code):
                found.append((3, name, number, "%s larger" % m[1], None, [(m.start(), "Break.Number(%d, "), (m.end(), ")")]))
    found.sort(key=lambda one: one[0])
    put = {}
    for place, (_, name, number, _, _, switches) in enumerate(found, 1):
        for where, what in switches:
            put.setdefault((name, number), []).append((where, what != ")" and what != " }", what.replace("%d", str(place))))
    for (name, number), some in put.items():
        line, at, out = lines[name][number - 1], 0, []
        for where, _, what in sorted(some, key=lambda one: one[:2]):  # what ends somewhere comes before what begins there
            out += [line[at:where], what]
            at = where
        lines[name][number - 1] = "".join(out) + line[at:]
    return {name: "\n".join(its) for name, its in lines.items()}, [one[1:5] for one in found]


def _lay(work, its, leave):
    """Put the switches into the copy. Returns the places."""
    texts, places = broken({path.as_posix(): text for path, text in its.items()}, leave)
    for path, text in texts.items():
        (work / path).write_text(text, encoding="utf-8")
    tuning = work / "Assets/Sim/Tuning.cs"
    read = tuning.read_text(encoding="utf-8") if tuning.is_file() else ""
    if READS in read:
        tuning.write_text(read.replace(READS, "_values.TryGetValue(name, out v) ? v : Break.Feel(name, fallback)"), encoding="utf-8")
    names = "".join('{ %d, "%s" }, ' % (at, one[3]) for at, one in enumerate(places, 1) if one[3])
    switches = Path(__file__).with_suffix(".cs").read_text(encoding="utf-8")
    (work / "SimTests" / "Break.cs").write_text(switches.replace("/* each place of a number, and its name */", names), encoding="utf-8")
    return places


def main(argv=None):
    ap = argparse.ArgumentParser(description="Which wrong game would the tests of a game still let pass?")
    ap.add_argument("game_dir", metavar="copy", help="the game in the ticket's copy")
    ap.add_argument("--from", dest="first", type=int, default=1, metavar="N", help="go on with this place, as it said when its time was over")
    a, began = ap.parse_args(argv), time.monotonic()
    game = Path(a.game_dir).resolve()
    if not (game / "SimTests" / "Tests.cs").is_file():
        sys.stderr.write("STOP %s has no SimTests/Tests.cs\n" % game)
        return 1
    its = {path.relative_to(game): path.read_text(encoding="utf-8") for path in sorted((game / "Assets/Sim").rglob("*.cs"))
           if path.name != "StandIn.cs" and not (fc.studio_root() / "templates/godot-game" / path.relative_to(game)).exists()}
    dotnet = shutil.which("dotnet")
    if dotnet is None or not its:
        sys.stderr.write("STOP %s\n" % ("dotnet was not found" if its else "the game has no rules of its own yet"))
        return 1

    def left():
        return max(1, LIMIT - (time.monotonic() - began))

    def busy(what):
        sys.stderr.write("STOP %s within %d minutes, for the computer is busy, so nothing is known yet. Try it again later.\n" % (what, LIMIT // 60))
        return 1
    with tempfile.TemporaryDirectory(prefix="breaks-", ignore_cleanup_errors=True) as folder:
        work, leave = Path(folder) / "game", set()
        godot_run.copy(game, work)  # all of it: a test may read a file of the view, or what the player is told
        while True:
            places = _lay(work, its, leave)
            ran = godot_run.run([dotnet, "build", work / "SimTests/SimTests.csproj", "-nologo", "-v:q", "-nodeReuse:false", "-p:UseSharedCompilation=false",
                                 "-p:StartupObject=Break", "-p:TreatWarningsAsErrors=false", "-p:LangVersion=11.0",  # an older one wants each field of a struct filled
                                 "--artifacts-path", Path(folder) / "out", *fc.DOTNET_BUILD_ALONE], work, left())
            named = {path.name: path.as_posix() for path in its}
            not_there = {(named[name], int(line)) for name, line in ERROR.findall(ran.out + ran.err) if name in named} - leave
            if not ran.code or not not_there:
                break
            leave |= not_there  # a switch cannot stand in these lines
        if ran.code is None:
            return busy("the rules were not built")
        program = next((Path(folder) / "out").glob("bin/**/SimTests.dll"), None)
        if ran.code or not program:
            sys.stderr.write("STOP it does not build with the switches in it, so nothing is known: %s\n" % godot_run.build_errors(ran.out + ran.err, work, "error"))
            return 1
        said, usual, first = {}, "0", max(1, a.first)
        todo = list(range(first, len(places) + 1))
        while todo or not said:
            ran = godot_run.run([dotnet, program, usual, int(left()), *todo], work, left() + 15)
            said.update((int(number), what) for number, what in re.findall(r"(?m)^(\d+) (.*?)\r?$", ran.out))
            if 0 not in said:
                if left() <= 15:
                    return busy("the tests were not played to their end")
                sys.stderr.write("STOP the tests were not played to their end\n")
                return 1
            usual, _, red = said[0].partition(" ")
            if red:
                sys.stderr.write("STOP as the game is now, this test is red: %s\n" % red)
                return 1
            todo = [place for place in todo if place not in said]
            if ran.code and ran.code != 2 and todo:  # with this one it did not even end as a program does
                said[todo.pop(0)] = "endless"
            if not ran.code:  # all are played, or its time is over
                break
    del said[0]
    if places and not said and todo:
        return busy("no place was broken")
    missed = [places[number - 1] for number in sorted(said) if said[number] == "passed"]
    unknown = ["%s line %d" % (Path(places[number - 1][0]).name, places[number - 1][1]) for number in sorted(said) if said[number] == "endless"]
    print("%d of %d places of the rules were broken, one at a time. The tests of this game saw %d of them." % (len(said), len(places), list(said.values()).count("seen")))
    if unknown:
        print("  With these the tests did not come to their end, or the rules take no other number, and nobody knows more: %s" % ", ".join(unknown))
    lines = {}
    for name, line, what, _ in missed:
        lines.setdefault((Path(name).name, line), []).append(what)
    for (name, line), whats in lines.items():
        print("  %s line %d: %s" % (name, line, ", ".join(whats)))
    if todo:
        print("Its time was over before the others, which matter less. To go on, while the rules are the same:  python tools/breaks.py %s --from %d" % (fc.typed(game), todo[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
