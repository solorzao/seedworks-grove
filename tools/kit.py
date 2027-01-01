#!/usr/bin/env python3
"""What the kit of a game can do, and what stands in the game's own files: each thing in one line, so that nobody reads whole files for one of them.

Controls: none of its own. It only reads.
Principles: P5 (evidence: it reads the files of the game itself, so what it says is what is there).

  python tools/kit.py <game_dir>                    the files of the kit, with a line each
  python tools/kit.py <game_dir> land talk folk     of these: the head of the file, which shows how it is used, and then every call
  python tools/kit.py land talk folk                the same out of the template, when there is no game yet
  python tools/kit.py <game_dir> boottest owlview   of a file of the game's own: every method, field and test in it, with its lines
  python tools/kit.py <game_dir> boottest.KeysMove "boottest.keys move the owl" stage.Night
                                                    one of these alone, whole, by its name or by words out of the name of the test
  python tools/kit.py example                       a whole small town to copy from: its rules, one house as a file of its own, its view, what is said there
  python tools/kit.py show                          makes the pictures of docs/kit anew: every call that is seen, once, with its line below. In some minutes
  python tools/kit.py show houses people            these sheets alone. What is on them stands in tools/godot_show.cs
  python tools/kit.py shelf                         cuts the pictures for "What your game can have" on the page out of these sheets
  python tools/kit.py shelf railway boat            these alone. Which they are, and from where, stands in catalog/shelf.json

<game_dir> is a game, or a ticket's copy of it. The kit is what every new game has and no game writes anew: the template's own files in
Assets/Game/Kit, Assets/Game and Assets/Sim, and the helpers of the tests in Assets/Tests and SimTests. In a game that began earlier it is
those of them that it has, and what a game has added to its Assets/Game/Kit is there, too. Two files of one name come together, as `everygame`
does. Claude Code cuts an answer off behind 30,000 characters: what has no room in it is named at the end, with the command that prints it.

A line is what stands in the file: what one gets, the name, what goes in, and behind // the summary. {get} can be read and not set.
What is `protected` is there for a class that is made of this one, such as the view of the game. Of the game's own files it is all that they
have, private or not, and the numbers before it are its lines.

Exit 1 when there is no such game or no such file, or when a picture could not be made. Python stdlib only.
"""
import argparse
import collections
import re
import shutil
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402,F401  (it takes the `--as <role>` that a hook puts into an agent's command)

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "godot-game"
FOLDERS = ("Assets/Game/Kit", "Assets/Game", "Assets/Sim", "Assets/Tests", "SimTests")
ITS_OWN = ("GameFactory.cs", "PongView.cs", "BootTest.cs", "Tests.cs", "Measure.cs")  # these a game writes itself
BEFORE = re.compile(r"(?:\[[^\]]*\]\s*)*((?:(?:public|protected|internal|private|static|sealed|abstract|virtual|partial|readonly|async|const|"
                    r"override|new|extern|unsafe|event|delegate)\s+)*)")
KEPT = ("static", "const", "event", "delegate", "abstract", "virtual")
OPENS, CLOSES = "([{", ")]}"
REMARK = r"//[^\n]*|/\*.*?\*/"
QUOTED = r'\$?@\$?"(?:[^"]|"")*"|\$?"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])+\''
ROOM = 29000
LONG = 600  # lines: whoever needs one thing of such a file reads ten others
TEST = re.compile(r'^[ \t]*T(?:est)?\(\s*"((?:\\.|[^"\\\n])*)"\s*,\s*(?:\w+\s*=>\s*\w+\.)?(\w+)', re.M)  # one line in a list of tests: its name, its method
SHOW = Path(__file__).resolve().parent / "godot_show.cs"
EXAMPLE = TEMPLATE.parent / "town"  # a game in a few pages, and `sketch.py town` lays it over a sketch
NAMES = r"(?m)^ +(?:public|private) (static (?:readonly (?:Color|Land|Spots|Track|Streets|Chamber) |float Hill\(|Mesh |Model |List<Transform3D> way |class Isle).*(?:(?<=,)\n.*)*)"
SHEETS = Path(__file__).resolve().parent.parent / "docs" / "kit"
LONGEST = 1800  # seconds, without a graphics card and with others at work on the same computer
BEGINS = """extends SceneTree
func _initialize() -> void:
	root.add_child((load(ProjectSettings.get_setting("application/run/main_scene")) as PackedScene).instantiate())
"""
FIR = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="-50 -130 100 134"><path d="M-5 0 V-22 H5 V0 Z" fill="#7a5236"/>
<path d="M0 -126 L24 -84 H14 L34 -50 H22 L44 -14 Q0 -4 -44 -14 L-22 -50 H-34 L-14 -84 H-24 Z" fill="#3f7a5c" stroke="#3f7a5c" stroke-width="6" stroke-linejoin="round"/>
<path d="M0 -122 L20 -86 L10 -84 L28 -52 L18 -50 L38 -16 Q20 -10 4 -10 Z" fill="#6fa872"/></svg>"""
LOG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="-50 -24 100 48"><path d="M-26 -20 H34 a14 20 0 0 1 0 40 H-26 Z" fill="#8a5f3f"/><path d="M-26 -8 H40 M-26 6 H40" stroke="#6f4a31"
 stroke-width="4"/><ellipse cx="-28" cy="0" rx="15" ry="20" fill="#d9b382"/><ellipse cx="-28" cy="0" rx="8" ry="11" fill="none" stroke="#a87c52" stroke-width="3"/></svg>"""
ABOUT = """# The kit in pictures

What every new game has to build with, each call once, in the real game engine, with the line that makes it below. Look here before you draw something of
your own. What else goes into a call says `python tools/kit.py <game> folk`, or the file that the line comes from.

`at`, `place`, `here` and `there` are places. What the other names stand for is below. A sheet is made anew with `python tools/kit.py show <its name>`.

Three dimensions begin with `_space = new Space(); AddChild(_space);` in Begin. What stands there is made in Begin, too, and what somebody does is said in Live.
Where a line belongs otherwise, the title of its sheet says so. The names, as these pictures have them:
"""


def bare(text):
    """The text with blanks in the place of comments and of what stands in quotes, each character where it was."""
    return re.sub(REMARK + "|" + QUOTED, lambda m: re.sub(r"[^\n]", " ", m.group()), text, flags=re.S)


def members(code, start, end):
    """(from, to, where its { stands or None) of all that is declared between these two, and not of what stands inside of it."""
    depth, begun, brace, given = 0, None, None, False
    for i in range(start, end):
        c = code[i]
        if begun is None:
            if c.isspace() or c == ";":
                continue
            begun, brace, given = i, None, False
        if c in OPENS:
            if c == "{" and not depth and brace is None and not given:
                brace = i
            depth += 1
        elif c in CLOSES:
            depth -= 1
        elif c == "=" and not depth and code[i + 1] != "=" and code[i - 1] not in "=!<>":
            given = True
        if depth or not (c == ";" or c == "}" and not given and not re.match(r"\s*=[^>=]", code[i + 1:i + 200])):
            continue
        yield begun, i + 1, brace
        begun = None


def parts(text):
    """A list taken apart at the commas that stand in no bracket and in no quotes."""
    depth, found = 0, [""]
    for i, c in enumerate(bare(text)):
        depth += (c in OPENS + "<") - (c in CLOSES or c == ">" and text[i - 1] != "=")
        if c == "," and not depth:
            found.append("")
        else:
            found[-1] += text[i]
    return [one.strip() for one in found]


def one_line(text):
    return re.sub(r"\s+", " ", re.sub("(%s)|%s" % (QUOTED, REMARK), lambda m: m.group(1) or "", text, flags=re.S)).strip()


def summary(text, at, to):
    """What is said about the declaration that begins here: the comment above it, or the one behind it on its line."""
    above, begins = [], text.rfind("\n", 0, at) + 1
    for line in reversed([] if text[begins:at].strip() else text[:begins].splitlines()):
        line = line.strip()
        if line.startswith("//") and "-----" not in line:
            above.insert(0, line.lstrip("/ "))
        elif not line.startswith("["):
            break
    behind = re.match(r"[^\n]*?// ?([^\n]*)", text[to:]) if not above else None
    said = " ".join(above) or (behind.group(1) if behind and "//" in text[to:].split("\n")[0] else "")
    said = re.sub(r'<(?:see|paramref|typeparamref)\s+\w+="([^"]*)"\s*/>', r"\1", said)
    return re.sub(r"\s+", " ", re.sub(r"</?\w+>", "", said)).strip().replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def calls(text):
    """[(how deep, the line, what is said about it)] of everything in this text that somebody else can use."""
    return [one[:3] for one in declared(text)]


def declared(text, every=False, code=None, start=0, end=None, inside=None, deep=0):
    """The same, and behind each where it begins and ends and the names that it gives. every: also what nobody else can use. inside: (name, its
    words) of the type."""
    code = code or bare(text)
    found = []
    for at, to, brace in members(code, start, len(code) if end is None else end):
        if code.startswith("using ", at):
            continue
        words = BEFORE.match(code, at)
        names, head_at = words.group(1).split(), words.end()
        kind = re.match(r"(namespace|class|struct|interface|enum)\s+([\w.]+)", code[head_at:to])
        if kind and kind.group(1) == "namespace":
            found += declared(text, every, code, brace + 1, to - 1, None, deep)
            continue
        said = summary(text, at, to)
        seen = "public" in names or inside and inside[1] == "interface" or (
            "protected" in names and "private" not in names and "abstract" in inside[2] and not kind)
        if not every and (not seen or "override" in names):
            continue
        kept = [name for name in names if name in KEPT or every and name == "override" or name == "protected" and "internal" not in names]
        if kind:
            head = one_line(text[head_at:brace])
            if kind.group(1) == "enum":
                found.append((deep, "%s { %s }" % (head, one_line(text[brace + 1:to - 1]).rstrip(", ")), said, at, to, [kind.group(2)]))
                continue
            found.append((deep, head, said, at, to, [kind.group(2)]))
            found += declared(text, every, code, brace + 1, to - 1, (kind.group(2), kind.group(1), names), deep + 1)
            continue
        call = re.match(r"[^={;]*?(?:[\w>]|\boperator\s*[^\s\w(]+\s*)\(", code[head_at:to])
        if call:  # a method, or how one is made
            depth, i = 1, head_at + call.end()
            while depth:
                depth += (code[i] in OPENS) - (code[i] in CLOSES)
                i += 1
            head = one_line(text[head_at:i])
            its = re.findall(r"\w+(?=\s*(?:<[^()]*>)?\s*\($)", code[head_at:head_at + call.end()])
            if inside and head.startswith(inside[0] + "("):
                kept.append("new")
        elif brace is not None or re.match(r"[^=]*=>", code[head_at:to]):  # a property
            head = one_line(text[head_at:brace or code.index("=>", head_at)])
            its = re.findall(r"\w+", head.partition("[")[0])[-1:]
            if brace is None or not re.search(r"[{};]\s*(?:set|init)\s*(?:;|\{|=>)", code[brace:to]):
                head += " {get}"
        else:  # fields
            head, its = [], []
            for one in parts(one_line(text[head_at:to - 1])):
                name, _, value = (half.strip() for half in one.partition("="))
                its += re.findall(r"\w+$", name)
                head.append(name + (" = " + value if value and len(value) <= 24 else ""))
            head = ", ".join(head) + (" {get}" if "readonly" in names else "")
        found.append((deep, " ".join(kept + [head]), said, at, to, its))
    return found


def head(text):
    """The comment that a file begins with: what it is for, and how it is used."""
    lines = []
    for line in text.lstrip("\ufeff").splitlines():
        if not line.startswith("//"):
            break
        lines.append(line[2:].removeprefix(" "))
    return [line for i, line in enumerate(lines) if not (i == 0 and line.startswith("Controls:"))]


def files(game):
    """The files of the kit that this game has: [(path from the game on, Path)]."""
    found = []
    for folder in FOLDERS:
        names = {one.name for one in (TEMPLATE / folder).glob("*.cs")} - set(ITS_OWN)
        if folder == FOLDERS[0]:
            names |= {one.name for one in (game / folder).glob("*.cs")}
        found += [("%s/%s" % (folder, name), game / folder / name) for name in sorted(names) if (game / folder / name).is_file()]
    return found


def listed(rel, text):
    """A file of the kit as an agent reads it."""
    lines = ["== " + rel] + head(text) + [""]
    for deep, line, said in calls(text):
        lines.append("  " * deep + line + ("   // " + said if said else ""))
    return "\n".join(lines)


def its_own(game):
    """The files that this game has beside the kit: its rules, its views and its tests, as `files` gives them."""
    kit = {rel for rel, _ in files(game)}
    there = [(path.relative_to(game).as_posix(), path) for folder in ("Assets", "SimTests") for path in sorted((game / folder).rglob("*.cs"))]
    return [(rel, path) for rel, path in there if rel not in kit and not re.match(r"SimTests/(?:bin|obj)/", rel)]


def lines_of(text, at, to):
    """From which line to which that stands, counted from 1."""
    return text.count("\n", 0, at) + 1, text.count("\n", 0, to) + 1


def page(rel, text, game):
    """A file of the game's own as an agent reads it first."""
    lines, named = len(text.splitlines()), collections.defaultdict(list)
    for name, method in TEST.findall(text):
        named[method].append('"%s"' % name)
    found = ["== %s, %d lines.%s One of these alone: python tools/kit.py \"%s\" %s.<its name>" % (
        rel, lines, " What is new belongs into a file of its own beside it." if lines > LONG else "", game, Path(rel).stem.lower())] + head(text) + [""]
    for deep, line, said, at, to, its in declared(text, True):
        said = "; ".join([one for name in its for one in named.get(name, ())] + ([said] if said else []))
        found.append("%9s  %s%s" % ("%d-%d" % lines_of(text, at, to), "  " * deep + textwrap.shorten(line, 200, placeholder=" ..."),
                                    "   // " + textwrap.shorten(said, 200, placeholder=" ...") if said else ""))
    return "\n".join(found)


def alone(rel, text, wanted):
    """What has this name in the file, whole, with the comment above it, and what else of the file it uses. None when nothing has."""
    all_of_it = declared(text, True)
    tests, wanted = TEST.findall(text), wanted.lower()
    some = [one for one in all_of_it if wanted in map(str.lower, one[5])]
    if not some:  # words out of the name of a test
        methods = {method for name, method in tests if wanted in name.lower()}
        some = [one for one in all_of_it if methods.intersection(one[5])]
    found = []
    for deep, _, _, at, to, its in some:
        start = text.rfind("\n", 0, at) + 1
        while start and re.match(r"\s*(?://|\[)", text[text.rfind("\n", 0, start - 1) + 1:start]):
            start = text.rfind("\n", 0, start - 1) + 1
        end = text.find("\n", to)
        whole = text[start:end if end >= 0 else len(text)]
        code = bare(whole)
        used = ["%s %d-%d" % (other[5][0], *lines_of(text, other[3], other[4])) for other in all_of_it if other[5] and other[0] == deep and other[3] != at
                and "{" not in other[1] and re.search(r"(?<![\w.])%s[(<]" % "|".join(other[5][:1]), code)]  # its methods: what else there is has one line
        found.append("== %s, lines %d-%d%s\n%s%s" % (rel, *lines_of(text, start, to), "".join(', the test "%s"' % name for name, method in tests if method in its),
                                                    whole, "\n   It calls in this file: " + ", ".join(used) if used else ""))
    return "\n\n".join(found) or None


def named():
    """What the names in the lines of the sheets stand for: colours, lands, ways and shapes of your own, as godot_show.cs has them."""
    lines = "\n".join(re.findall(NAMES, SHOW.read_text(encoding="utf-8")))
    return "\n```csharp\n%s\n```\n" % re.sub(r"\n {5,}", "\n    ", lines).replace("static class Isle", "// in static class Isle")


def laid(out, known):
    """Takes the sheets that Godot has made in this folder into docs/kit, and their lines into the README.md there. The others stay as they are."""
    made = {path.stem: path.read_text(encoding="utf-8") for path in out.glob("*.txt")}
    SHEETS.mkdir(exist_ok=True)
    for name in made:
        shutil.copyfile(out / (name + ".webp"), SHEETS / (name + ".webp"))
        print("%s: %d pictures, %d KB" % (name, made[name].count("\n") - 1, (out / (name + ".webp")).stat().st_size // 1024))
    readme = SHEETS / "README.md"
    there = dict(re.findall(r"(?ms)^## (\w+)\n(.*?)(?=^## |\Z)", readme.read_text(encoding="utf-8"))) if readme.is_file() else {}
    for name, text in made.items():
        title, _, lines = text.partition("\n")
        there[name] = "\n%s\n\n![%s](%s.webp)\n\n```csharp\n%s```\n\n" % (title, title, name, lines)
    readme.write_text((ABOUT + named() + "\n" + "".join("## %s\n%s" % (name, there[name]) for name in known if name in there)).rstrip() + "\n", encoding="utf-8", newline="\n")
    return made


def show(names):
    """Lets Godot draw the sheets, and lays them into docs/kit, each with its lines in the README.md beside it."""
    import godot_run  # only here: whoever reads a call does not wait for it
    known = re.findall(r'\bSheet\("(\w+)"', SHOW.read_text(encoding="utf-8"))
    if set(names) - set(known):
        print("There is no sheet %s. There are: %s" % (" and no sheet ".join(sorted(set(names) - set(known))), " ".join(known)), file=sys.stderr)
        return 1
    godot, screen = godot_run._godot(), godot_run._screen()
    with godot_run._Work() as work:
        game, out = work / "template", work / "out"
        godot_run.copy(TEMPLATE, game)
        out.mkdir()
        shutil.copyfile(SHOW, game / "Assets/Game/StudioShow.cs")
        boot = game / "Assets/Game/Boot.cs"
        boot.write_text(boot.read_text(encoding="utf-8").replace("PongView view = new PongView();", "StudioShow view = new StudioShow();"), encoding="utf-8")
        for picture in (TEMPLATE.parent / "sketch/Assets/Art").glob("*.svg"):
            shutil.copyfile(picture, game / "Assets/Art" / picture.name)
        shutil.copyfile(game / "Assets/Art/star.svg", game / "Assets/Art/talk-star.svg")  # a face beside what "Star" says
        (game / "Assets/Art/fir.svg").write_text(FIR, encoding="utf-8")
        (game / "Assets/Art/log.svg").write_text(LOG, encoding="utf-8")
        (work / "begins.gd").write_text(BEGINS, encoding="utf-8")
        godot_run._must(godot_run.prepare(godot, game, work / "game"))
        ran = godot_run.run([*screen, godot, "--path", str(work / "game"), "--log-file", str(work / "godot.log"), "--audio-driver", "Dummy", "--disable-vsync",
                             "--resolution", "800x450", "--fixed-fps", "60", "--script", str(work / "begins.gd"), "--", "--show=" + str(out),
                             *(["--only=" + ",".join(names)] if names else [])], work / "game", LONGEST, also=godot_run._apart(work / "home"))
        made = laid(out, known)
        left = [name for name in names or known if name not in made]
        wrong = [line for line in godot_run.errors(ran) if "Exception" in line]
        if wrong:
            print("These stopped a picture, which is black or lacks something:\n" + "\n".join(wrong[:12]), file=sys.stderr)
        if left:
            print("\n".join([] if wrong else godot_run.errors(ran)[:12]), file=sys.stderr)
            print("Not made: %s. Once more: python tools/kit.py show %s" % (", ".join(left), " ".join(left)), file=sys.stderr)
        return 1 if left or wrong else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help="the folder of a game or of a ticket's copy, and then the files: land talk folk. Or: show, or: shelf")
    args = ap.parse_args(argv).names
    game = TEMPLATE
    if args and args[0] in ("show", "shelf"):
        import godot_run
        import shelf
        try:
            if args[0] == "show":
                return show(args[1:])
            wrong = shelf.cut(args[1:])
            print(wrong or "They lie in dashboard/static/%s." % shelf.PICTURES, file=sys.stderr if wrong else sys.stdout)
            return 1 if wrong else 0
        except godot_run.Problem as e:  # no Godot here, or a line in godot_show.cs that does not build
            print(e, file=sys.stderr)
            return 1
    if args[-1:] == ["example"]:
        order = ("Sim/Sketch.cs", "Sim/Bakery.cs", "Game/SketchView.cs", "Game/BakeryView.cs", "Talk.txt", "ABOUT.txt", "Sim/StandIn.cs")
        print("A small town, whole. A sketch begins as this one with `python tools/sketch.py town <copy>`; elsewhere take from it what you need.\n")
        print("\n\n".join("== Assets/%s\n%s" % (name, (EXAMPLE / "Assets" / name).read_text(encoding="utf-8").rstrip()) for name in order))
        return 0
    if args and (Path(args[0]) / "Assets").is_dir():
        game, args = Path(args[0]), args[1:]
    elif args and args[0].lower().removesuffix(".cs") not in {path.stem.lower() for _, path in files(TEMPLATE)}:
        print("There is no game in %s, and no file of a new game's kit has that name." % args[0], file=sys.stderr)
        return 1
    else:
        print("No game was named: this is what a new one has.")
    there, own = files(game), [] if game is TEMPLATE else its_own(game)
    if not args:
        for rel, path in there:
            said = " ".join(head(path.read_text(encoding="utf-8"))).removeprefix("Rule: ")
            print("%-29s %s" % (rel, textwrap.shorten(said.split(". ")[0], 140, placeholder=" ...")))
        for n, (rel, path) in enumerate(own):
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            said = " ".join(line for line in head(text) if not line.startswith("Controls:"))
            print("%s%-29s %4d lines  %s" % ("" if n else "\nThis game's own:\n", rel, len(text.splitlines()), textwrap.shorten(said.split(". ")[0], 130, placeholder=" ...")))
        return 0
    stems = {path.stem.lower() for _, path in there + own}
    texts, later, missing = [], [], []
    for name in args:
        file = next((one for one in sorted(stems, key=len, reverse=True) if (name.lower() + ".").startswith(one + ".")), None)
        rest = name[len(file) + 1:] if file else ""
        said = [] if not file else [
            alone(rel, path.read_text(encoding="utf-8-sig", errors="replace"), rest) if rest and rest.lower() != "cs" else
            listed(rel, path.read_text(encoding="utf-8")) if (rel, path) in there else page(rel, path.read_text(encoding="utf-8-sig", errors="replace"), game)
            for rel, path in there + own if path.stem.lower() == file]
        if rest and not any(said):  # the class of this file goes on in others: VillageView.Bruno.cs, ForestTest.cs
            parts_of_it = [(rel, path.read_text(encoding="utf-8-sig", errors="replace")) for rel, path in own if path.stem.lower() != file]
            said = [alone(rel, text, rest) for rel, text in parts_of_it if re.search(r"(?i)\bpartial class %s\b" % re.escape(file), bare(text))]
        text = "\n\n".join(filter(None, said))
        if not text:
            missing.append(name if not file else "%s (%s alone says what there is)" % (name, file))
        if later or texts and sum(map(len, texts)) + len(text) > ROOM:
            later += [name] if text else []
        elif text:
            texts.append(text)
    print("\n\n".join(texts))
    if later:
        print("\nThere was no room for the rest: python tools/kit.py %s%s" % ("" if game is TEMPLATE else '"%s" ' % game, " ".join('"%s"' % one if " " in one else one for one in later)))
    if missing:
        print("Not in the kit of this game: %s. It has: %s" % (", ".join(missing), ", ".join(dict.fromkeys(path.stem.lower() for _, path in there + own))), file=sys.stderr)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
