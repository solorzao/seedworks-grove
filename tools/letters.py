"""The letters of a game: a small shelf of fonts, and how one of them gets into a picture, a sketch and a game.

Controls: C3 (the letters come with the picture that the person has chosen), C7 (what a picture names is looked at). Principles: P6, P3.

The shelf: catalog/fonts.json says what each is called and its mood, catalog/fonts/<name>.ttf is the font as its makers gave it out, <name>.txt
its licence with their names, the SIL Open Font License. "middle": it has the letters of Central Europe too. "even": its numbers all have the
same width, so what counts up does not jump. For letters that a font has not, the game takes those of Godot's own. Only "pixels" is changed, which its
licence allows: it was so small that F9 read like F8, so its file says that its letters are measured by 1080 and not by 1350 (unitsPerEm).

A picture of how the game may look names one in its first line: <svg ... font-family="storybook">. All its words are written with it then, in
the browser (`dressed`) and when Godot draws the picture (`drawn`, for tools/godot_drafts.gd).

`lay(game, name)` puts the font into a game: Assets/Art/words.ttf, where Assets/Game/Art.cs finds it, with words.txt, its licence, and a line
in Assets/ORIGINS.txt. `tools/drafts.py chosen` does it for the sketch that is being made, and `tools/worktree.py create` for the copy of a ticket.
tools/program.py puts the licence into the finished program.

Python stdlib only.
"""
import base64
import json
import re
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import records  # noqa: E402

SHELF = Path(__file__).resolve().parent.parent / "catalog" / "fonts"
FONT, LICENCE, ORIGINS = "Assets/Art/words.ttf", "Assets/Art/words.txt", "Assets/ORIGINS.txt"
KNOWN = "Art/words.ttf"  # the font in the program, as Game.csproj calls it and Art.cs reads it
LINE = '    <EmbeddedResource Include="Assets/Art/words.ttf" LogicalName="Art/words.ttf" Condition="Exists(\'Assets/Art/words.ttf\')" />'
ANY = ("system-ui", "sans-serif", "serif", "monospace", "cursive", "fantasy", "arial", "helvetica", "georgia", "inherit")  # of the computer, and not of the shelf
SVG = "{http://www.w3.org/2000/svg}"


def shelf():
    """{name: what fonts.json says of it}"""
    return json.loads(SHELF.with_suffix(".json").read_text(encoding="utf-8"))


def listed():
    """The shelf in lines, for whoever chooses."""
    return ["  %-12s %s%s%s" % (name, one["mood"], "; its numbers do not jump" if one["even"] else "", "" if one["middle"] else "; not for Polish, Czech or Hungarian")
            for name, one in shelf().items()]


def asked(data):
    """What the first line of a picture names as its font, or ""."""
    try:
        root = ElementTree.fromstring(data.decode("utf-8-sig").strip())
    except (UnicodeDecodeError, ValueError, ElementTree.ParseError):
        return ""
    return root.get("font-family", "").partition(",")[0].strip(" '\"").lower()


def named(data):
    """The font of the shelf that a picture names, or None."""
    name = asked(data)
    return name if name in shelf() else None


def dressed(data):
    """The bytes of a picture with its font in them, for the browser: it takes none from elsewhere into a picture."""
    name = named(data)
    if not name:
        return data
    font = base64.b64encode((SHELF / (name + ".ttf")).read_bytes()).decode("ascii")
    style = ('<style>@font-face{font-family:"%s";font-weight:1 1000;src:url("data:font/ttf;base64,%s")}'
             'text,tspan{font-family:"%s",sans-serif!important;font-variant-numeric:tabular-nums}</style>' % (name, font, name))
    return re.sub(r"""<svg\b(?:[^>"']|"[^"]*"|'[^']*')*>""", lambda m: m[0] + style, data.decode("utf-8-sig"), count=1).encode("utf-8")


# ---------------------------------------------------------------- words as shapes, for Godot draws no <text>

def _rules(root):
    """{".name" or the name of a shape: what a <style> says of it}"""
    found = {}
    for front, inside in re.findall(r"([^{}]*)\{([^{}]*)\}", "".join("".join(one.itertext()) for one in root.iter(SVG + "style"))):
        for one in front.split(","):
            found.setdefault(one.strip(), {}).update(_said(inside))
    return found


def _said(style):
    return {key.strip().lower(): value.replace("!important", "").strip() for key, _, value in (one.partition(":") for one in style.split(";")) if value.strip()}


def _units(text, size=0.0, otherwise=0.0):
    m = re.match(r"\s*([-+]?\d*\.?\d+)\s*(em)?", text or "")
    return float(m[1]) * (size if m[2] else 1) if m else otherwise


def drawn(data):
    """(the picture with a <path> in place of its words, what Godot has to write into them). Each path has @number@ where its shape belongs.
    The other is a list of lines: {"x", "y", "anchor", "runs": [{"at": number, "words", "size", "dx", "dy"}]}."""
    root, lines, count = ElementTree.fromstring(data.decode("utf-8-sig").strip()), [], 0
    rules = _rules(root)

    def own(part):
        its = {key: value for key, value in part.attrib.items() if not key.startswith("{")}
        for rule in (part.tag.rpartition("}")[2], *("." + one for one in part.get("class", "").split())):
            its.update(rules.get(rule, {}))
        return {**its, **_said(part.get("style", ""))}

    def write(part, known, into, begins):
        """The words of a <text> and of each <tspan> in it, one path for each piece."""
        nonlocal count
        its = own(part)
        known = {**known, **{key: value for key, value in its.items() if key not in ("x", "y", "dx", "dy", "id", "class", "style", "transform")}}
        size = _units(known.get("font-size"), 16, 16)
        if begins or "x" in its or "y" in its:
            last = lines[-1] if lines and not begins else {"x": 0.0, "y": 0.0}
            lines.append({"x": _units(its.get("x"), size, last["x"]), "y": _units(its.get("y"), size, last["y"]), "anchor": known.get("text-anchor", "start"), "runs": []})
        dx, dy = _units(its.get("dx"), size), _units(its.get("dy"), size)
        if begins and its.get("dominant-baseline", known.get("dominant-baseline")) in ("middle", "central"):
            dy += 0.35 * size

        def piece(words):
            nonlocal count, dx, dy
            words = re.sub(r"\s+", " ", words or "")
            if not lines[-1]["runs"]:
                words = words.lstrip()
            if not words:
                return
            lines[-1]["runs"].append({"at": count, "words": words, "size": size, "dx": dx, "dy": dy})
            look = {key: value for key, value in known.items() if not key.startswith(("font", "text-", "letter", "dominant", "paint-order"))}
            twice = known.get("paint-order", "").startswith("stroke")  # Godot always draws the rim above the letter
            for more in ({}, {"stroke": "none"}) if twice else ({},):
                ElementTree.SubElement(into, SVG + "path", {**look, **more, "d": "@%d@" % count})
            count, dx, dy = count + 1, 0.0, 0.0
        piece(part.text)
        for inside in part:
            if inside.tag == SVG + "tspan":
                write(inside, known, into, False)
            piece(inside.tail)

    def through(part, known):
        known = {**known, **{key: value for key, value in own(part).items() if key in ("font-size", "text-anchor", "paint-order", "dominant-baseline")}}
        for n, inside in enumerate(list(part)):
            if inside.tag == SVG + "text":
                group = ElementTree.Element(SVG + "g", {key: value for key, value in inside.attrib.items() if key in ("id", "transform")})
                group.tail, part[n] = inside.tail, group
                write(inside, known, group, True)
            else:
                through(inside, known)
    through(root, {})
    ElementTree.register_namespace("", SVG[1:-1])
    ElementTree.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    return ElementTree.tostring(root, encoding="unicode").encode("utf-8"), [line for line in lines if line["runs"]]


# ---------------------------------------------------------------- into a game

def lay(game, name):
    """Put a font of the shelf into a game, in place of another one of the shelf. Returns whether anything is new. A game whose Art.cs is older
    and a font that somebody has brought stay as they are."""
    game = Path(game)
    art, project, there = game / "Assets/Game/Art.cs", game / "Game.csproj", game / FONT
    if name not in shelf() or not project.is_file() or not art.is_file() or KNOWN not in art.read_text(encoding="utf-8-sig", errors="replace"):
        return False
    font = (SHELF / (name + ".ttf")).read_bytes()
    if there.exists() and there.read_bytes() not in [(SHELF / (other + ".ttf")).read_bytes() for other in shelf() if other != name]:
        return False
    there.parent.mkdir(parents=True, exist_ok=True)
    records.write_atomic(there, font)
    records.write_atomic(game / LICENCE, (SHELF / (name + ".txt")).read_bytes())
    _first_line(game / ORIGINS, name)
    give_line(game)
    return True


def there(game):
    """Which font of the shelf a game has for its words, or None."""
    file = Path(game) / FONT
    its = file.read_bytes() if file.is_file() else None
    return next((name for name in shelf() if its == (SHELF / (name + ".ttf")).read_bytes()), None)


def family(name):
    """What Godot calls a font of the shelf: as its makers do, without how heavy it is."""
    return re.sub(r" (?:Semi)?Bold$", "", shelf()[name]["font"].partition(",")[0])


def in_tests(game, was, now):
    """A test of the game's own may hold all its words to its letters, and knows these by their name. When the person gives the game other letters with a click, it says
    the name of those: else nothing that is built after that gets into the game. Returns the files that are new."""
    out = []
    for file in sorted((Path(game) / "Assets/Tests").rglob("*.cs")) if was and was != now else ():
        text = file.read_bytes().decode("utf-8", "surrogateescape")
        new = re.sub(r'"%s(?: (?:Semi)?Bold)?"' % re.escape(family(was)), lambda _: '"%s"' % family(now), text)
        if new != text:
            records.write_atomic(file, new.encode("utf-8", "surrogateescape"))
            out.append(file)
    return out


def give_line(game):
    """Give the project of a game that began before games had letters of their own the line that puts them into the program. A sketch has it from
    the beginning (tools/worktree.py), for its builder may not change that file."""
    project = Path(game) / "Game.csproj"
    text = project.read_bytes().decode("utf-8", "surrogateescape")
    if KNOWN not in text:
        before, last, behind = text.rpartition("</Project>")
        new = ("  <ItemGroup>\n%s\n  </ItemGroup>\n\n" % LINE).replace("\n", "\r\n" if "\r\n" in text else "\n")
        records.write_atomic(project, (before + new + last + behind).encode("utf-8", "surrogateescape"))


def _first_line(path, name):
    """Who made the font, in Assets/ORIGINS.txt. First in there: what tickets add stands at the end."""
    its = shelf()[name]
    text = path.read_bytes().decode("utf-8-sig", "surrogateescape") if path.is_file() else ""
    left = [line for line in text.splitlines(keepends=True) if not line.startswith(FONT + ":")]
    line = "%s: the font %s, %s, SIL Open Font License 1.1. Its makers and its licence stand in %s%s" % (
        FONT, its["font"], its["where"], LICENCE, "\r\n" if "\r\n" in text else "\n")
    records.write_atomic(path, (line + "".join(left)).encode("utf-8", "surrogateescape"))
