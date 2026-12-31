"""Pictures of a game that does not exist yet: what may stand in such a file, and which one the person has chosen.

Controls: C3 (the choice is the person's, and stands on their own page), C7 (an agent's file is looked at before anybody opens it).
Principles: P6 (the person decides), P3 (enforce, don't ask).

The designer draws them as SVG into the game's folder: docs/drafts/a.svg, b.svg, c.svg. A second set is d.svg, e.svg, f.svg. A
question on the dashboard shows them (`picture` of a choice in tools/question.py), and `question.py write` puts the one that the
person has clicked under "Look" of docs/direction.md, in a line of its own:

  The picture: docs/drafts/b.svg

`problems(path)` says what is wrong with such a file, in sentences, [] when it is sound. It needs no Godot. The file is shown in the
person's browser, so everything in it is drawn by itself: no program, nothing from elsewhere, no page inside the picture.
`chosen(game_dir)` is the picture that the game is to look like, or None.

Python stdlib only.
"""
import re
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

FOLDER = "docs/drafts"
NAME = re.compile(r"[a-z]{1,2}")
LINE = re.compile(r"The picture: (docs/drafts/([a-z]{1,2})\.svg)")  # what `question.py write` puts under "Look"
MOST_BYTES = 200 * 1024
MOST_DRAWN = 20000  # shapes, each <use> counted as what it draws again: a few lines of them can hold up the browser for minutes
VIEW = "0 0 960 540"
SVG = "{http://www.w3.org/2000/svg}"
LINK = "{http://www.w3.org/1999/xlink}href"
NOT_DRAWN = ("script", "foreignobject", "image", "feimage", "iframe", "audio", "video")


def file_of(game_dir, name):
    """The file of the picture with this name ("a"), or None: only one that lies in the game's own folder for them."""
    if not isinstance(name, str) or not NAME.fullmatch(name):
        return None
    try:
        home, file = Path(game_dir).resolve() / FOLDER, (Path(game_dir) / FOLDER / (name + ".svg")).resolve()
        return file if file.is_file() and file == home / (name + ".svg") else None  # not one that leads elsewhere
    except (OSError, ValueError, RuntimeError):
        return None


def problems(path):
    """What is wrong with a picture, in sentences; [] when it can be shown."""
    return sound(path)[1]


def sound(path):
    """(its bytes, what is wrong with them). Whoever gives the file out gives out these bytes, and not what stands there a moment later."""
    try:
        with open(path, "rb") as f:
            data = f.read(MOST_BYTES + 1)
    except OSError as e:
        return b"", ["it cannot be read: %s" % (e.strerror or type(e).__name__)]
    if len(data) > MOST_BYTES:
        return data, ["it is larger than %d KB" % (MOST_BYTES // 1024)]
    return data, _wrong(data)


def _wrong(data):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return ["it is not saved as UTF-8"]
    head = re.match(r"\s*<\?xml\s[^>]*?\?>", text)
    said = re.search(r"encoding\s*=\s*[\"']([^\"']*)", head.group()) if head else None
    if said and said[1].lower() != "utf-8":
        return ["it says that it is not UTF-8"]
    body = text[head.end():] if head else text
    if re.search(r"<!(?:DOCTYPE|ENTITY)", body, re.I):  # not read at all: a few lines of it can fill the memory
        return ["it has a DOCTYPE. Leave it out"]
    if "<?" in body:
        return ["it has an instruction for another program (<?...?>). Leave it out"]
    try:
        root = ElementTree.fromstring(body.strip())
    except (ElementTree.ParseError, ValueError) as e:
        return ["it cannot be read as XML: %s" % e]
    out = []
    if root.tag != SVG + "svg":
        out.append('it must begin with <svg xmlns="http://www.w3.org/2000/svg">')
    if root.get("viewBox") != VIEW:
        out.append('it must have viewBox="%s"' % VIEW)
    for part in root.iter():
        name = part.tag.rpartition("}")[2]
        if name.lower() in NOT_DRAWN:
            out.append("<%s> may not stand in it" % name)
        elif not part.tag.startswith(SVG):
            out.append("<%s> is no part of a drawing" % name)
        if name.lower() == "style":
            out += _wrong_style("<style>", "".join(part.itertext()))
        for key, value in part.attrib.items():
            key = key.rpartition("}")[2]
            if key.lower().startswith("on"):
                out.append("%s=... on <%s> would run a program" % (key, name))
            elif key.lower() in ("href", "src", "base") and not value.strip().startswith("#"):
                out.append("%s on <%s> leads out of the file" % (key, name))
            elif key == "attributeName" and value.rpartition(":")[2].strip().lower() == "href":
                out.append("<%s> changes where a link leads" % name)
            else:
                out += _wrong_style("%s on <%s>" % (key, name), value)
    if not out and _drawn(root) > MOST_DRAWN:
        out.append("it draws more than %d shapes, with all that a <use> draws again" % MOST_DRAWN)
    return list(dict.fromkeys(out))


def _drawn(root):
    """How many shapes the browser draws, more than MOST_DRAWN when a <use> leads to itself or through too many others."""
    parts, many = list(root.iter())[::-1], {}  # what stands inside a part comes before it
    ids = {part.get("id"): part for part in parts}
    for _ in range(12):
        before, many = many, {}
        for part in parts:
            again = ids.get((part.get("href") or part.get(LINK) or "").strip()[1:]) if part.tag == SVG + "use" else None
            many[part] = 1 + sum(many[inside] for inside in part) + before.get(again, 0)
        if many == before or many[root] > MOST_DRAWN:
            return many[root]
    return MOST_DRAWN + 1


def _wrong_style(where, text):
    """What a style, or an attribute that can hold one, brings in from elsewhere."""
    if "\\" in text:  # another way to write a letter, so that nobody sees which word it is
        return ["%s has a \\ in it" % where]
    if re.search(r"@import", text, re.I):
        return ["%s brings in another file (@import)" % where]
    if re.search(r"://|\b(?:image-set|src)\(", text, re.I) or any(not m.startswith("#") for m in re.findall(r"url\(\s*[\"']?\s*(.?)", text, re.I | re.S)):
        return ["%s leads out of the file" % where]
    return []


def chosen(game_dir):
    """The picture that the person has chosen for their game, or None: the last line of that kind under "Look" of docs/direction.md."""
    import question  # it needs this file itself
    try:
        text = question._without_comments(question._page(game_dir, "docs/direction.md")[1])
        begins, ends = question._under(text, "Look")
    except (question.Refused, OSError):
        return None
    lines = [m for m in map(LINE.fullmatch, map(str.strip, text[begins:ends].splitlines())) if m]
    return file_of(game_dir, lines[-1][2]) if lines else None
