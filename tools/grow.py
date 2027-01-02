"""The real game grows out of its sketch: what the sketch has is laid into the copy of the first ticket that builds something.

Controls: C12 (it comes into a ticket's copy and lands like all work), C5 (what the stand-in and the tests need, the studio lays there and no builder).
Principles: P4 (small steps), P6 (the person has played it, and what they liked stays).

tools/worktree.py create does it, when `comes_from` names a sketch: the game is still the template's own, nothing of it was built, and the
newest sketch can be played. Of Assets/ in the sketch's copy everything comes that its builder has made or changed, and what the sketch began
with and the template has not:
  Assets/Sim/Sketch.cs, class Sketch            Assets/Sim/OwlGame.cs, class OwlGame      `called` makes the word out of the short name
  Assets/Game/SketchView.cs, and Sketch...      Assets/Game/OwlView.cs, and Owl...
  Assets/Sim/StandIn.cs                         SimTests/StandIn.cs: who plays for a person belongs to the tests
  Assets/ASSUMED.txt                            stays there: the page shows it beside the sketch
  Assets/STYLE.txt                              stays there: the game has its own from the person's click, and a style that was only suggested is none
The numbers that decide how it feels come with the rules (Assets/Sim/Numbers.cs), and where the person has found better ones while they played
the sketch and keeps them (sketch.numbers), those stand there in their place. A sketch of an older studio has no such numbers: then
GameFactory.cs names none, and refuses each that is set.
A type of the sketch that the studio has brought for every game meanwhile, such as `Talk` or `Land`, gets the game's name before its own (FoxTalk),
and so does a file (`twins`): two of one name do not build.
They go on playing the sketch while the tests of the first ticket are written. Until its building begins, `later` names the numbers that they have
found since then, and tools/worktree.py update puts them in. What they find in the sketch after that reaches nobody by itself: `since` gives it to the
page, which says so while the first piece is being built, and asks for a yes or a no once it is in the game (tools/experiment.py tried). When a newer sketch is there (`from_another`), create makes the copy anew.
Pong goes. templates/grown/ has what speaks of no game yet: Measure.cs, Tests.cs and BootTest.cs. No sketch has counters, so one test of every
game is red until the first ticket brings them. Then .NET records tests/tapes/sample.json with its hash, and plays the tests once.
What does not build or is red then stands in the ticket (`for_ticket`), and stops nothing. When the computer was too busy for that:
  python tools/grow.py try <the game in the copy>

Python stdlib only.
"""
import argparse
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import records  # noqa: E402

RULES, STAND_IN, FACTORY = "Assets/Sim/Sketch.cs", "Assets/Sim/StandIn.cs", "Assets/Sim/GameFactory.cs"
BOOT = "Assets/Game/Boot.cs"
SAMPLE, EXPECTED = "tests/tapes/sample.json", "tests/expected.json"
LEFT = ("Assets/ASSUMED.txt", "Assets/STYLE.txt")
SMALL = {"a", "an", "the", "and", "or", "of", "in", "on", "at", "to", "for", "with", "my", "your", "our", "his", "her"}
MOVE = re.compile(r'[^\n]*new Command\(1, "move", y\)\);[^\n]*when Pong goes[^\n]*\n')  # the word that Pong has for "y", in InputSource.cs
PLAYS = "return new Sketch();"
REFUSES = """if (tuning != null)
                foreach (KeyValuePair<string, int> one in tuning.Values) throw new System.ArgumentException("tuning: unknown value '" + one.Key + "'");
            return new Sketch();"""
STRINGS = r'''@"(?:""|[^"])*"|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])+\''''
SAID = r"//[^\n]*|/\*.*?\*/|" + STRINGS
TYPE = re.compile(r"[{}]|\b(?:class|struct|enum|interface|record(?: struct| class)?)\s+(\w+)|\bnamespace\s+[\w.]+(\s*;)?")
SHOWN = 8
LIMIT = 60  # seconds for .NET, which needs about ten: whoever makes the copy has a command that ends after 120


def called(slug):
    """The word by which the game's own classes are called: at most two words of its short name, up to the first small one behind them."""
    words = [word for word in re.split(r"[^a-z0-9]+", slug.lower()) if word]
    while len(words) > 1 and words[0] in SMALL:
        words.pop(0)
    some = []
    for word in words[:2]:
        if word in SMALL and some:
            break
        some.append(word.capitalize())
    name = "".join(some) or "My"
    return name if name[0].isalpha() else "The" + name


def comes_from(game, fields):
    """The sketch (sketch.of) out of which the ticket with these fields is to grow, or None."""
    import older
    import sketch
    if not older.is_pong(game) or not older.is_first(game, fields):
        return None
    there = sketch.of(game)
    return there if there and (there["copy"] / RULES).is_file() and (there["copy"] / STAND_IN).is_file() else None


def _value(rules, name):
    """Where the value of this number stands in the rules (bytes), as a match. None when it is not there once, outside of the comments, and plain."""
    found = list(re.finditer(rb'(?m)^(?:(?!//).)*?new Number\(\s*"%s"\s*,\s*([^,]*?)\s*,' % re.escape(name).encode("utf-8"), rules))
    return found[0] if len(found) == 1 and re.fullmatch(rb"-?\d+", found[0][1]) else None


def begun_with(rules, numbers):
    """The rules (bytes) with the numbers that the person has found in place of the first ones, and the names of those that do not stand there
    as one number of its own, for whoever builds."""
    left = []
    for one in numbers:
        at = _value(rules, one["name"])
        if at and int(at[1]) == one["was"]:
            rules = b"%s%d%s" % (rules[:at.start(1)], one["now"], rules[at.end(1):])
        else:
            left.append(one["name"])
    return rules, left


def grown_from(copy, tid):
    """The sketch that the game in the copy of this ticket grew out of, by what its ticket says there, or ""."""
    try:
        said = re.search(r"(?m)^The game grows out of the sketch (T-\d+):", records.read_text(Path(copy) / "tickets" / (tid + ".md")))
    except OSError:
        return ""
    return said[1] if said else ""


def from_another(game, tid, copy):
    """(the sketch that the copy of this ticket grew out of, the newest one) when that is another one by now, else None."""
    import sketch
    was, there = grown_from(copy, tid), sketch.of(game)
    return (was, there["ticket"]) if was and there and there["ticket"] != was else None


def later(game, tid, copy):
    """(the file of the rules, the numbers that the person has found in the sketch and that do not stand in them). "was" is what stands there now."""
    import sketch
    import ticket
    path, there = Path(copy) / ("Assets/Sim/%sGame.cs" % called(ticket.slug_of(game))), sketch.of(game)
    if not there or grown_from(copy, tid) != there["ticket"] or not path.is_file():
        return path, []
    found = [(one, _value(path.read_bytes(), one["name"])) for one in sketch.numbers(there["copy"])]
    return path, [dict(one, was=int(at[1])) for one, at in found if at and int(at[1]) != one["now"]]


def _in_game(folder, names):
    """{name: its value} of those numbers that the rules of the game in this folder have now."""
    import experiment_schema
    rules, given = [path.read_bytes() for path in (Path(folder) / "Assets/Sim").rglob("*.cs")], experiment_schema.read_tuning(folder)[0] or {}
    found = {name: [int(at[1]) for at in (_value(data, name) for data in rules) if at] for name in names}
    return {name: given.get(name, its[0]) for name, its in found.items() if len(its) == 1}


def since(game):
    """What the person has found in the sketch since the building of the real game began, and the game has not: what sketch.numbers gives of it, with
    what the game has now as "was", and whether that is in the game already, so that they can be asked. ([], False) when there is nothing."""
    import sketch
    there = sketch.of(game)
    found = sketch.numbers(there["copy"]) if there else []
    if not found:
        return [], False
    names = [one["name"] for one in found]
    has, landed = _in_game(game, names), True
    if not has:  # still the template's own
        begun = next((copy for tid, meta in sketch._tickets(game) if meta.get("stage", "").strip().lower() in sketch.BEGUN
                      for copy in [sketch.copy_of(game, tid)] if copy and grown_from(copy, tid) == there["ticket"]), None)
        has, landed = _in_game(begun, names) if begun else {}, False
    return [dict(one, was=has[one["name"]]) for one in found if has.get(one["name"], one["now"]) != one["now"]], landed


def landed(game, tid):
    """The ticket is in the game. When that grew out of the sketch, and has all that the person has found in it, they are not asked about it."""
    import experiment
    import sketch
    there = sketch.of(game)
    if there and grown_from(game, tid) == there["ticket"] and not since(game)[0]:
        records._past_a_meeting(lambda: (there["copy"] / experiment.TRIED).unlink(missing_ok=True))


def bare(text):
    """C# with blanks in place of each letter that is no code: what stands in quotation marks, and the comments. Each place stays where it was."""
    return re.sub(r"(?s)" + SAID, lambda m: re.sub(r"[^\n\"]", " ", m[0]), text)


def types(text):
    """The types of a file that stand in no other one."""
    found, deep, top = set(), 0, 1
    for one in TYPE.finditer(bare(text)):
        if one[1]:
            found |= {one[1]} if deep <= top else set()
        elif one[0] in "{}":
            deep += 1 if one[0] == "{" else -1
        elif one[2]:
            top = 0
    return found


def _named(text, names, others):
    """The text with other names for these types, and for all else of the sketch that is called so. others: the types of the studio, whose members stay."""
    def word(m):
        before = re.search(r"(\w+)\s*\.\s*$", m.string[max(0, m.start() - 80):m.start()])
        return m[0] if before and before[1] in others and before[1] not in names else names[m[0]]
    words = re.compile(r"\b(?:%s)\b" % "|".join(map(re.escape, names)))

    def each(m):
        return m[0] if m[0][0] != "$" else re.sub(r"\{[^{}]*\}", lambda hole: words.sub(word, hole[0]), m[0])
    out, at = [], 0
    for m in re.finditer(r'(?s)\$"(?:\\.|[^"\\\n])*"|(?:\$@|@\$)"(?:""|[^"])*"|' + SAID, text):
        out += [words.sub(word, text[at:m.start()]), each(m)]
        at = m.end()
    return "".join([*out, words.sub(word, text[at:])])


def twins(game, name, given, began):
    """{a type of the sketch's own: its new name} for each that the game has too by now, or that Sketch or SketchView is called there. began: {path: the text that the sketch began with}, of those
    files that the game has as well. And the types of the game."""
    theirs, mine = set(), set()
    for path in (Path(game) / "Assets").rglob("*.cs"):
        theirs |= types(path.read_text(encoding="utf-8", errors="replace"))
    for path, data in given.items():
        if path.endswith(".cs") and not path.startswith("Assets/Tests/"):  # file by file: the studio's own `Land` stands in several, each with a part of it
            mine |= types(data.decode("utf-8", "replace")) - types(began.get(path, ""))
    aims = {name + "Game", *(name + one[6:] for one in mine | {"SketchView"} if re.match("Sketch[A-Z]", one))}
    return {one: name + one if name + one not in mine | theirs | aims else name + "Own" + one for one in sorted(mine & (theirs | aims))}, theirs


def lay(game, name, given, changed, base, numbers=()):
    """Put into `game` what the sketch has. given: {path in the game: bytes} of its Assets/. changed: the paths that its builder has changed or
    made. base: reads what the sketch began with at a path. numbers: what the person has found while they played it (sketch.numbers).
    Returns (the files that came, those that stand on a newer one and are not taken, the names of the numbers that could not be put in, what has
    another name now (twins))."""
    import older
    game, came, own, left = Path(game), [], [], []

    def renamed(data):
        text = data.decode("utf-8", "surrogateescape")
        text = re.sub(r"\bSketch(?=[A-Z]\w*\b)", name, re.sub(r"\bSketch\b", name + "Game", text))
        return text.encode("utf-8", "surrogateescape")

    def put(path, data):
        (game / path).parent.mkdir(parents=True, exist_ok=True)
        records.write_atomic(game / path, data)
    for path in [*older.PONGS[:-1], *(one + ".uid" for one in older.PONGS[:2])]:
        (game / path).unlink(missing_ok=True)
    shutil.rmtree(game / "Assets/Sim/Pong", ignore_errors=True)
    if (game / BOOT).is_file():  # the newest one: the sketch may have begun with that of an older studio
        put(BOOT, (game / BOOT).read_bytes().replace(b"PongView", b"SketchView"))
    began = {path: (base(path) or b"" if path in changed else data).decode("utf-8", "replace") for path, data in given.items()
             if path.endswith(".cs") and (game / path).is_file()}
    other, theirs = twins(game, name, given, began)

    def its_path(path):
        """Where a file of the sketch lies in the game."""
        return {RULES: "Assets/Sim/%sGame.cs" % name, STAND_IN: "SimTests/StandIn.cs"}.get(path, re.sub(r"(?<=/)Sketch(?=\w*\.cs$)", name, path))
    aims = {its_path(path) for path in given if its_path(path) != path}

    def told_apart(path, data):
        """A file that the studio has too keeps every line that is not of the sketch."""
        text, its = data.decode("utf-8", "surrogateescape"), set(began.get(path, "").split("\n"))
        new = _named(text, other, theirs) if not its - {""} else "\n".join(line if line in its else _named(line, other, theirs) for line in text.split("\n"))
        return new.encode("utf-8", "surrogateescape")
    for path, data in sorted(given.items()):
        if path in LEFT or path.startswith("Assets/Tests/") or path.endswith((".uid", ".import", ".gdignore")):
            continue
        its, code = game / path, path.endswith(".cs")
        if code and other:
            data = told_apart(path, data)
        own_file = code and (path in began and not began[path] or path in aims)  # the studio has another one of this name by now, or Sketch.cs gets it
        if its.is_file() and path != FACTORY and not own_file:  # a file of every game
            here = its.read_bytes()
            if path not in changed or here == data:  # the picture that they chose has letters of its own: both have them from there
                continue
            was = base(path)
            if here != was and not any(b"\0" in one for one in (here, was or b"", data)):  # letters and pictures cannot be put together: the sketch's own, which they have seen
                try:
                    data, twice = older._merged(here, was or b"", data, False)
                except OSError:  # one file is no reason to go without the others
                    twice = True
                if twice:
                    own.append(path)
                    continue
        if path == FACTORY:
            data = data.replace(PLAYS.encode(), REFUSES.encode())
        where = its_path(path)
        while own_file and (where in aims or where in given):  # never that of another file: Land.cs and SketchLand.cs would both be OwlLand.cs
            where = re.sub(r"(\w+\.cs)$", name + r"\1", where)
        if path == RULES:
            data, left = begun_with(data, numbers)
        put(where, renamed(data) if code else data)
        came.append(where)
    for path in sorted((fc.studio_root() / "templates" / "grown").rglob("*.cs")):
        where = path.relative_to(fc.studio_root() / "templates" / "grown").as_posix()
        put(where, renamed(path.read_bytes()))
        came.append(where)
    if (game / BOOT).is_file():
        put(BOOT, renamed((game / BOOT).read_bytes()))
    keys = game / "Assets/Game/InputSource.cs"
    if keys.is_file():
        put("Assets/Game/InputSource.cs", MOVE.sub("", keys.read_bytes().decode("utf-8", "surrogateescape")).encode("utf-8", "surrogateescape"))
    return came, own, left, other


def record(game, limit=LIMIT):
    """Record the sample tape of the game and its hash, and play its tests. Returns what is not as it should be, as lines."""
    import checks
    import godot_run
    game, late = Path(game), time.monotonic() + limit
    if shutil.which("dotnet") is None:
        return ["dotnet was not found, so nobody knows whether it builds, and %s is still that of Pong" % SAMPLE]
    try:
        of = checks.Runner(game)
        of.run = lambda cmd, _=0, **how: godot_run.completed(cmd, game, max(1, late - time.monotonic()), **how)
        built, wrong = of.build()
        if not built:
            return ["it does not build: %s" % records.one_line(wrong)]
        of.simtests("--record-sample=%s" % (game / SAMPLE))
        tape = re.search(r"(?m)^STATE_HASH=([0-9a-f]+)\s*$", of.simtests("--replay=%s" % (game / SAMPLE)).stdout)
        if not tape:
            return ["the sample tape could not be recorded"]
        records.write_atomic(game / EXPECTED, ('{\n  "sample.json": "%s"\n}\n' % tape[1]).encode("ascii"))
        red = ["red: " + records.one_line(name + ": " + why) for name, why in re.findall(r"(?m)^  FAIL  (.*)\n\s+(.*)$", of.simtests().stdout)]
        return red[:SHOWN] + (["and %d more are red" % (len(red) - SHOWN)] if len(red) > SHOWN else [])
    except subprocess.TimeoutExpired:
        for half in ("bin", "obj"):  # a build that was stopped leaves files behind that are empty, and the next one takes them for whole
            shutil.rmtree(game / "SimTests" / half, ignore_errors=True)
        return ["nobody knew whether it builds, for the computer was busy, and %s may still be that of Pong. First of all:  python tools/grow.py try %s" % (
            SAMPLE, fc.typed(game))]
    except OSError as e:
        return ["it could not be tried: %s" % e]


def each_number(some):
    return ", ".join("%s %s (it was %s)" % (one["name"], one["now"], one["was"]) for one in some)


def for_ticket(name, tid, came, own, wrong, has_numbers=True, found=(), left=(), other=None):
    """The lines for the ticket's Evidence. found: the numbers that the person has found in the sketch. left: the names of those that are not in.
    other: {a type of the sketch: its name in the game} (twins)."""
    kept, open_ = ([one for one in found if (one["name"] in left) is out] for out in (False, True))
    return ["The game grows out of the sketch %s: its rules are `Assets/Sim/%sGame.cs` now, its view `Assets/Game/%sView.cs`, and its pictures, sounds and words are there "
            "(%d files). It plays as the sketch did, and nobody writes anew what is there." % (tid, name, name, len(came)),
            "- qa: `SimTests/StandIn.cs` is the sketch's stand-in, `SimTests/Measure.cs`, `SimTests/Tests.cs` and `Assets/Tests/BootTest.cs` know this game, and the sample tape is its own.",
            "- builder: what this ticket promises and the sketch has not, first %sthe counters, in the rules and in `Assets/Sim/GameFactory.cs`. What the spec has beyond the ticket "
            "other tickets bring, and until then it stays as the sketch has it." % (
                "" if has_numbers else "its numbers, a list as in the head of `Assets/Sim/Numbers.cs`, and "),
            *(["- Its numbers stand in the `Numbers` of its rules%s." % (", and those among them that the person has found while they played the sketch: " + each_number(kept) if kept else "")]
              if has_numbers else []),
            *(["- builder: the person has found these numbers while they played the sketch, and the rules do not have them yet: %s." % each_number(open_)] if open_ else []),
            *("- `%s` of the sketch is called `%s` here, for the game has another `%s`. It does what it did." % (one, new, one) for one, new in (other or {}).items()),
            *("- `%s` of the sketch was not taken: it had changed the same lines as the newer one. Whoever needs its change brings it over." % path for path in own),
            *("- At the beginning %s" % line for line in wrong)]


def not_laid(tid, where, why):
    """The same when nothing of it could be laid in."""
    return ["The sketch %s could not be laid in, and the copy is as if there were none. Why: %s" % (tid, why),
            "- It lies in `%s`. Before anything else its rules (`%s`), its view, its pictures, sounds and words are brought over from there by hand: "
            "the person has played it, and it is what they said yes to. qa: its stand-in (`%s`) belongs into `SimTests/StandIn.cs`." % (where, RULES, STAND_IN)]


def main(argv=None):
    ap = argparse.ArgumentParser(description="The real game grows out of its sketch.")
    ap.add_argument("command", choices=("try",))
    ap.add_argument("game_dir", metavar="copy", help="the game in the ticket's copy")
    game = Path(ap.parse_args(argv).game_dir).resolve()
    if not (game / "SimTests/StandIn.cs").is_file():
        sys.stderr.write("STOP nothing was laid in here from a sketch: %s\n" % game)
        return 1
    wrong = record(game, 500)
    print("\n".join(wrong) or "It builds, its sample tape is recorded, and its tests are green.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
