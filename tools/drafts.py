"""Pictures of a game that does not exist yet: what may stand in such a file, and which one the person has chosen.

Controls: C3 (the choice is the person's, and stands on their own page), C7 (an agent's file is looked at before anybody opens it).
Principles: P6 (the person decides), P3 (enforce, don't ask).

The designer draws them as SVG into the game's folder: docs/drafts/a.svg, b.svg, c.svg. A second set is d.svg, e.svg, f.svg. A
question on the dashboard shows them (`picture` of a choice in tools/question.py), and `question.py write` puts the one that the
person has clicked under "Look" of docs/direction.md, in a line of its own:

  The picture: docs/drafts/b.svg

  python tools/drafts.py show <game> [a b c]

lets Godot draw them beside each other into <game>/.studio/drafts.png, so that whoever has drawn them sees them, and says what is
wrong with them. Without names it takes the newest set. The game is built out of the same shapes: what Godot leaves out is said too. The words
are in the letters that the picture names in its first line, <svg ... font-family="storybook">, as the game writes them (tools/letters.py).

  python tools/drafts.py chosen <game> [--wait <seconds>]

says which picture the person has clicked, puts its letters into the sketch that is being made, or into the ticket's copy that is named, also when nobody has written it on their page yet, and what they have said about the look: their
words count more than any picture. With --wait it waits for that click, at most so long, and then says the one that the studio suggested, and
that it is that. While a sketch is being made from the idea alone, it also says what they have answered since about their game. <game> can
be a ticket's copy.

In a game with several places the designer also draws each further one before it is built: docs/drafts/place-2.svg is the second place in the
list under "The places" of docs/spec.md, place-2b.svg the same drawn again. Such a file says itself what one reads below it: <title> is the name
of the place, <desc> two or three sentences. A question shows them in a row (`picture` of a field), and with the person's yes they stand under
"Places" of docs/design.md, each with "The picture: docs/drafts/place-2.svg" below it. Then a ticket for that place names this file.

A game in three dimensions is not drawn but built: docs/drafts/scene.cs, after templates/scene/Scene.cs. There is one, and `chosen` gives it too.

With the picture the person takes a style (tools/styles.py), and `chosen` dresses the sketch that is being made in both: its Assets/STYLE.txt, and the letters
of the style, or those of the picture when the style has none. Until they have clicked that is the style which the studio suggests, and until somebody has asked
them the one that they have named with their idea, so the first sketch of somebody who wants it as real as it gets is no toy. "suggested: yes" in the second line
says so. It is never the star of the game: that is Assets/STYLE.txt of the game itself, and only their click writes it.

`problems(path)` says what is wrong with such a file, in sentences, [] when it is sound. It needs no Godot. The file is shown in the
person's browser, so everything in it is drawn by itself: no program, nothing from elsewhere, no page inside the picture.
`chosen(game_dir)` is the picture that the game is to look like, or None.

Python stdlib only.
"""
import argparse
import contextlib
import json
import re
import sys
import tempfile
import time
import xml.etree.ElementTree as ElementTree
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import letters  # noqa: E402
import records  # noqa: E402

FOLDER = "docs/drafts"
SCENE = "scene"  # docs/drafts/scene.cs, the one of a game in three dimensions
NAME = re.compile(r"[a-z]{1,2}")
PLACE = re.compile(r"place-([1-9][0-9]?)([a-z]?)")  # the number of the place, and a letter when it was drawn again
PLACED = re.compile(r"The picture: (docs/drafts/(place-([1-9][0-9]?)[a-z]?)\.svg)")  # what `question.py write` puts under "Places"
MOST_SAID = 500  # characters below the picture of a place: somebody reads five of them in a row
LINE = re.compile(r"The picture: (docs/drafts/(?:([a-z]{1,2})\.svg|scene\.cs))")  # what `question.py write` puts under "Look". A scene is built: nobody draws it
MOST_BYTES = 200 * 1024
MOST_DRAWN = 20000  # shapes, each <use> counted as what it draws again: a few lines of them can hold up the browser for minutes
HEAVY = 400  # as many shapes as one step of a filter takes the browser
VIEW = "0 0 960 540"
SVG = "{http://www.w3.org/2000/svg}"
LINK = "{http://www.w3.org/1999/xlink}href"
OF_A_SET = 3
PICTURE = ".studio/drafts.png"
LOOK_AGAIN = 2  # seconds between two looks for the person's click
DRAW_LIMIT = 60  # seconds for Godot, which takes about two
NOT_DRAWN = ("script", "foreignobject", "image", "feimage", "iframe", "audio", "video")
TOO_SLOW = {"femorphology": "draw the shape thicker or thinner yourself", "feturbulence": "draw some spots or lines yourself",
            "fediffuselighting": "draw the light as a shape or a gradient", "fespecularlighting": "draw the light as a shape or a gradient"}  # one alone can hold it up for 20 seconds


def file_of(game_dir, name):
    """The file of the picture with this name ("a", "place-2"), or None: only one that lies in the game's own folder for them."""
    if not isinstance(name, str) or not (NAME.fullmatch(name) or PLACE.fullmatch(name)):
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
        elif name.lower() in TOO_SLOW:
            out.append("<%s> may not stand in it, for it can hold up the browser: %s" % (name, TOO_SLOW[name.lower()]))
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
        out.append("it draws more than %d shapes, with all that a <use> draws again. Each step of a filter counts as %d: draw fewer shapes, and put one "
                   "filter on a group in place of one on each shape" % (MOST_DRAWN, HEAVY))
    return list(dict.fromkeys(out))


def _drawn(root):
    """How many shapes the browser draws, more than MOST_DRAWN when a <use> leads to itself or through too many others."""
    parts, many = list(root.iter())[::-1], {}  # what stands inside a part comes before it
    ids = {part.get("id"): part for part in parts}
    filters = {part.get("id"): len(part) for part in parts if part.tag == SVG + "filter"}  # what stands inside a step, as in feMerge, takes next to nothing
    styles = _with_filters("".join("".join(part.itertext()) for part in parts if part.tag == SVG + "style"))
    for _ in range(12):
        before, many = many, {}
        for part in parts:
            again = ids.get((part.get("href") or part.get(LINK) or "").strip()[1:]) if part.tag == SVG + "use" else None
            many[part] = _own(part, filters, styles) + sum(many[inside] for inside in part) + before.get(again, 0)
        if many == before or many[root] > MOST_DRAWN:
            return many[root]
    return MOST_DRAWN + 1


def _with_filters(sheet):
    """[(the parts that a rule is for, the filters in it)] of a <style>: for each of them the names that such a part has, or None when it can be any."""
    sheet, found = re.sub(r"/\*.*?\*/", " ", sheet, flags=re.S), []
    for front, inside in re.findall(r"([^{}]*)\{([^{}]*)\}", sheet):
        ends = [re.split(r"[\s>+~]+", one.strip())[-1] for one in front.split(",")]  # "g .soft" is for what has the class
        found.append((None if re.search(r"[*&:%\[]|^\s*(from|to)\s*$", front) else [set(re.findall(r"[.#]?[\w-]+", end)) for end in ends], _filters_in(inside)))
    found.append((None, _filters_in(re.sub(r"\{[^{}]*\}", " ", sheet))))  # a rule that has others in it
    return [rule for rule in found if rule[1]]


def _filters_in(style):
    return " ".join(re.findall(r"filter\s*:([^;{}]*)", re.sub(r"/\*.*?\*/", " ", style, flags=re.S), re.I))


def _own(part, filters, styles):
    """A part counts as one shape, and as HEAVY more for each step of a filter that it goes through: the browser draws the whole picture anew for it."""
    names = {part.tag.rpartition("}")[2], "#" + part.get("id", "")} | {"." + one for one in part.get("class", "").split()}
    texts = [part.get("filter", ""), _filters_in(part.get("style", ""))] + [text for which, text in styles if which is None or any(one <= names for one in which)]
    return 1 + HEAVY * sum(_steps(text, filters) for text in texts)


def _steps(text, filters):
    """How many steps these filters have: one for each of CSS, such as blur(4px), and for url(#soft) as many as stand in that one."""
    most = max(filters.values(), default=1)
    return sum(filters.get(name.strip(), most) if kind.lower() in ("url", "var") else 1 for kind, name in re.findall(r"([\w-]+)\(\s*[\"']?#?([^)\"']*)", text))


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
    return _named(game_dir, lines[-1]) if lines else None


def scene_of(game_dir):
    """The scene of a game in three dimensions, or None."""
    file = Path(game_dir).resolve() / FOLDER / (SCENE + ".cs")
    return file if file.is_file() and not file.is_symlink() else None


def _ready(game_dir):
    """The scene as soon as it has been drawn as it stands, or None: until then somebody is still at work on it."""
    import styles
    scene = scene_of(game_dir)
    since = scene and scene.stat().st_mtime
    return scene if scene and any(one.stat().st_mtime >= since for one in (Path(game_dir) / styles.MADE).glob(SCENE + "-*.webp")) else None


def _named(game_dir, line):
    """The file that a line "The picture: ..." names (a match of LINE), or None."""
    return file_of(game_dir, line[2]) if line[2] else scene_of(game_dir)


def _asked(game_dir):
    """[(question, its field with the pictures)] of this game, the oldest first."""
    import question
    slug = factory_common.game_slug(game_dir) or Path(game_dir).name
    return sorted(((q, f) for q in question.everything().values() if q["project"] == slug for f in q["fields"] if question._has_pictures(f)),
                  key=lambda one: one[0]["asked"])


def said_of_look(game_dir):
    """The person's own words about the look: what stands on their page, and what came with the last click, which perhaps nobody has written
    down yet."""
    import question
    said = []
    with contextlib.suppress(question.Refused, OSError):
        said.append(question._apart(question._look_of(question._page(game_dir, "docs/direction.md")[1]))[0].strip())
    said += [q["answers"].get(f["id"], {}).get("words", "").strip() for q, f in _asked(game_dir)[-1:]]
    return "\n\n".join(one for n, one in enumerate(said) if one and not any(one in other for other in said[:n]))


def clicked(game_dir):
    """(the picture that the person has chosen or None, the one that the studio suggests or None, whether they wanted none of those they saw).
    A click counts from the moment of the answer: on the page it stands only when somebody has acted on it."""
    import question
    on_page, asked = chosen(game_dir), _asked(game_dir)
    if not asked:
        return on_page, _ready(game_dir), False  # there is one scene and no other, so nobody has to wait for the card
    q, field = asked[-1]

    def picture(choice):
        found = LINE.fullmatch("The picture: %s" % question._chosen(field, {"choice": choice}, "picture"))
        return _named(game_dir, found) if found else None
    new = picture(q["answers"].get(field["id"], {}).get("choice")) if q["state"] == question.ANSWERED else None
    return new or on_page, picture(field["suggest"]), bool(q["answered"])


def answered_meanwhile(game_dir):
    """What the person has answered about their game since somebody began its sketch from the idea alone, as lines."""
    import question
    import sketch
    asked, made = question.everything().values(), sketch.making(game_dir)
    if not made or not sketch.made_alone(asked, game_dir, made["ticket"]):
        return []
    return [line for q in sketch._forms(asked, factory_common.game_slug(game_dir) or Path(game_dir).name) if q["answered"] for line in question._said(q, q["answers"])]


def style_of(game_dir):
    """(the style of a game by its short name, whether the person has taken it): theirs, or else the first one of the picture that the studio suggests, and
    the one that they have asked for themselves while nobody has suggested any, or when they want none of these. "" when there is none."""
    import question
    import sketch
    import styles
    taken, asked = styles.chosen(game_dir), _asked(game_dir)
    if taken:
        return taken, True
    if not asked or asked[-1][0]["answered"] and not asked[-1][0]["answers"].get(asked[-1][1]["id"], {}).get("style"):
        return sketch.liked(question.everything().values(), factory_common.game_slug(game_dir) or Path(game_dir).name), False
    q, field = asked[-1]
    clicked_on = q["answers"].get(field["id"], {}).get("style") if q["state"] == question.ANSWERED else ""
    name = clicked_on or next(iter(question._chosen(field, {"choice": field["suggest"]}, "styles") or [""]))
    return (name, bool(clicked_on)) if name and name in styles.styles() else ("", False)  # asked by a studio that had others: then it is drawn in none


def font_of(picture, style=""):
    """The font of the shelf for a game with this picture in this style, or None."""
    import styles
    own = styles.styles().get(style, {}).get("letters", "") if style else ""  # a game without one needs nothing of the catalog
    return own or (letters.named(sound(picture)[0]) if picture and picture.suffix == ".svg" else None)


def dress(game_dir, copy):
    """Put the style of a game, its letters and the photographs of its picture into the copy of its sketch. Returns what is new there, as sentences."""
    import photos
    import styles
    (style, theirs), copy, told = style_of(game_dir), Path(copy), []
    picture, suggested, _ = clicked(game_dir)
    picture = picture or suggested
    if style and (copy / "Assets/Game/Kit/Style.cs").is_file():
        file, its = copy / styles.STYLE, Path(game_dir) / styles.STYLE
        said = styles.says(style, picture.read_bytes() if picture and picture.suffix == ".svg" else None)
        text = records.read_text(its) if styles.chosen(game_dir) else said if theirs else said.rstrip("\n") + "\nsuggested: yes\n"
        if not file.is_file() or records.read_text(file) != text:
            records.write_atomic(file, text.encode("utf-8"))
            told.append("It is drawn in this style now: %s, which %s (%s). `python tools/styles.py list` has the rules for whoever draws in it." % (
                styles.styles()[style]["name"], "the person has taken" if theirs else "the studio suggests" if _asked(game_dir) else "the person has asked for", styles.STYLE))
    name = font_of(picture, style)
    if name and letters.lay(copy, name):
        told.append("Its letters, %s, are in the copy now (%s), and every word of the game is written with them." % (name, letters.FONT))
    new = photos.give(copy, photos.noted(game_dir, picture.stem, style)) if picture and photos.wears(copy, style) else []
    if new:
        told.append("The photographs that the picture wears are in the copy now (%s): %s. The kit puts them on by itself." % (photos.IN_A_GAME, ", ".join(new)))
    return told


def _lay(game_dir, given, picture):
    """Dress the sketch that is being made in the style of the game. A copy that was named gets the letters alone: the style of a piece comes with the game."""
    import worktree
    if Path(given).resolve() == Path(game_dir).resolve():
        print("".join(one + "\n" for one in worktree.dress(game_dir)), end="")
        return
    name = font_of(picture, style_of(game_dir)[0])
    if name and letters.lay(given, name):
        print("Its letters, %s, are in the copy now (%s), and every word of the game is written with them." % (name, letters.FONT))


def tell_chosen(game_dir, wait, given=None):
    """Print which picture it is, for `chosen`, and give the copy its letters. Returns the exit code: 1 when there is none to go by."""
    import question
    until = time.monotonic() + wait
    while True:
        (picture, suggested, none), left = clicked(game_dir), until - time.monotonic()
        if picture or left <= 0 or suggested and suggested.suffix == ".cs" and not none:  # it stays the same scene, whatever style they take
            break
        time.sleep(min(LOOK_AGAIN, left))
    said = said_of_look(game_dir)
    _lay(game_dir, given or game_dir, picture or suggested)
    if picture:
        print("The person has chosen this picture: %s" % factory_common.typed(picture))
    else:
        print("The person %s, and %s" % (
            "wants it as real as it gets and is shown one scene of it in three dimensions. Until they have said yes to that, this goes on as it is"
            if question.wants_real([q for q, _ in _asked(game_dir)]) else "wants none of the pictures that they were shown" if none else "has not chosen a picture yet",
            "%s: %s" % ("this is the one that the studio suggested" if _asked(game_dir) else "this scene is what they are asked about next", factory_common.typed(suggested))
            if suggested else "none was suggested to them."))
    if said:
        print("What they have said about the look counts more than %s:" % ("the picture" if picture or suggested else "anything else"))
        print("\n".join("| " + line for line in said.splitlines()))
    new = answered_meanwhile(game_dir)
    if new:
        print("Since this was begun they have answered what their game is. Go by it in all that is still to be done, and name what goes another way:")
        print("\n".join("| " + line for line in new))
    return 0 if picture or suggested else 1


# ---------------------------------------------------------------- the places of a game that has several

def places(game_dir):
    """The names of a game's places, in the order in which one comes to them: the list under "The places" of docs/spec.md. [] when it has
    none, or one."""
    try:
        lines = records.read_text(Path(game_dir) / "docs/spec.md").splitlines()
    except (OSError, ValueError, TypeError):
        return []
    begins = next((n for n, line in enumerate(lines) if re.fullmatch(r"#+ [\d.]*\s*(?:The )?places\s*", line, re.I)), len(lines))
    found = []
    for line in lines[begins + 1:]:
        if line.startswith("#"):
            break
        one = re.match(r"(?:[-*]|\d+\.) +([^:.]+)", line)
        found += [re.sub(r"[*_`]", "", one[1]).strip()] if one else []
    return found if len(found) > 1 else []


def placed(game_dir):
    """{the number of a place: the name of its picture} of those that the person has said yes to: they stand on their page."""
    try:
        text = records.section_text(records.read_text(Path(game_dir) / "docs/design.md"), "Places")
    except (OSError, ValueError, TypeError):
        return {}
    return {int(m[3]): m[2] for m in map(PLACED.fullmatch, map(str.strip, text.splitlines())) if m}


def drawn_places(game_dir):
    """{the number of a place: the name of its newest picture}"""
    there = sorted((int(m[1]), m[2], m[0]) for m in (PLACE.fullmatch(p.stem) for p in (Path(game_dir) / FOLDER).glob("place-*.svg")) if m)
    return {number: name for number, _, name in there}


def next_place(number, name=""):
    """What the next picture of a place is called: place-2, then place-2b, place-2c."""
    return "place-%d%s" % (number, chr(max(ord(name[-1]), ord("a")) + 1) if name else "")


def said_in(data):
    """(the name of the place, what one reads below it) in the picture of a place, both "" when it does not say them."""
    root = ElementTree.fromstring(data.decode("utf-8-sig").strip())
    return tuple(" ".join("".join(part.itertext()).split()) if part is not None else "" for part in (root.find(SVG + "title"), root.find(SVG + "desc")))


def unsaid(data):
    """What the picture of a place lacks of its words, in sentences."""
    name, words = said_in(data)
    return (["it does not say which place it is: <title> right behind <svg ...>"] if not name else []) + (
        ["<desc> has to hold the two or three sentences that stand below it, at most %d characters, and it has %d" % (MOST_SAID, len(words))]
        if not 0 < len(words) <= MOST_SAID else [])


# ---------------------------------------------------------------- the sets, and how Godot draws them

def _number(name):
    """a: 0, b: 1, ... z: 25, aa: 26, ..."""
    return ord(name) - 97 if len(name) == 1 else 26 * (ord(name[0]) - 96) + ord(name[1]) - 97


def set_of(number):
    """The names of a set, the first one is 0: ["a", "b", "c"], then ["d", "e", "f"]."""
    letters = "abcdefghijklmnopqrstuvwxyz"
    names = [*letters, *(one + two for one in letters for two in letters)]
    return names[OF_A_SET * number:OF_A_SET * (number + 1)]


def newest(game_dir):
    """(the number of the newest set, the names in it that are there); (-1, []) when nothing was drawn yet."""
    there = [p.stem for p in (Path(game_dir) / FOLDER).glob("*.svg") if NAME.fullmatch(p.stem) and file_of(game_dir, p.stem)]
    last = max((_number(name) // OF_A_SET for name in there), default=-1)
    return last, sorted((name for name in there if _number(name) // OF_A_SET == last), key=_number)


def left_out(data):
    """What a browser draws and Godot 4.8 leaves out or paints black without a word, in sentences. Each was tried by itself. The game is
    built out of the same shapes, so the picture would promise what it cannot keep. Words are written as shapes (tools/letters.py)."""
    root, out = ElementTree.fromstring(data.decode("utf-8-sig").strip()), []
    for part in root.iter():
        name = part.tag.rpartition("}")[2]
        if part is not root and name in ("svg", "marker", "textPath"):
            out.append("<%s>" % name)
        elif name.startswith("fe") and name not in ("feGaussianBlur", "feMerge", "feMergeNode"):
            out.append("<%s> (of the filters it knows the blur alone: a shadow is a shape of its own)" % name)
        styles = "".join(part.itertext()) if name == "style" else ""
        for rule in re.findall(r"([^{}]*)\{", styles):
            if any(not re.fullmatch(r"[\w-]+|[\w-]*\.[\w-]+", one.strip()) for one in rule.split(",")):
                out.append('the style "%s" (it knows .name and the name of a shape, and no comment before it)' % " ".join(rule.split())[:60])
        if re.search(r"\btransform\s*:", styles + part.get("style", "")):
            out.append("a transform in a style (it knows the attribute)")
        for value in (styles, *(v for k, v in part.attrib.items() if k in ("fill", "stroke", "stop-color", "color", "style"))):
            out += ["the colour %s (it knows #rrggbb, and how clear it is as opacity)" % one for one in re.findall(
                r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{4})\b|\b(?:var|oklch|oklab|lab|lch|color|color-mix)\([^)]*\)|\brgba?\([^,)]*\)", value)]
    return list(dict.fromkeys(out))


def show(game_dir, names=()):
    """Let Godot draw these pictures beside each other, the newest set when none is named. Returns (the file it made or None, what is wrong)."""
    import godot_run
    game = Path(game_dir).resolve()
    names, wrong, files = list(names) or newest(game)[1], [], []
    if not names:
        return None, ["there is no picture in %s yet: a.svg, b.svg and c.svg are the first set" % FOLDER]
    for name in names:
        file = file_of(game, name)
        data, said = sound(file) if file else (b"", ["it is not there"])
        wrong += ["%s.svg: %s" % (name, one) for one in said or ["Godot leaves out " + one for one in left_out(data)] + (unsaid(data) if PLACE.fullmatch(name) else [])]
        font = letters.asked(data)
        wrong += ['%s.svg: no font of the studio is called "%s". These are:\n%s' % (name, font, "\n".join(letters.listed()))] if not said and font not in (
            "", *letters.ANY, *letters.shelf()) else []
        files += [] if said else [(file, data)]
    godot = godot_run.binary()
    if godot is None:
        return None, wrong + [godot_run.NO_GODOT]
    if not files:
        return None, wrong
    with tempfile.TemporaryDirectory(prefix="studio-drafts-", ignore_cleanup_errors=True) as work:
        made, written = Path(work) / "drafts.png", []
        for n, (file, data) in enumerate(files):
            shapes, words = letters.drawn(data)
            files[n] = Path(work) / file.name
            files[n].write_bytes(shapes)
            written.append({"font": str(letters.SHELF / (letters.named(data) + ".ttf")) if letters.named(data) else "", "lines": words})
        (Path(work) / "words.json").write_text(json.dumps(written), encoding="utf-8")
        ran = godot_run.run([godot, "--headless", "--path", work, "--script", Path(__file__).resolve().parent / "godot_drafts.gd", "--", made, *files],
                            work, DRAW_LIMIT)
        wrong += ["%s: Godot cannot draw it" % Path(line[9:]).name for line in ran.out.splitlines() if line.startswith("@ cannot ")]
        if not made.is_file():
            return None, wrong + ["Godot has drawn nothing: " + ((ran.err or ran.out).strip()[-300:] or "it said nothing")]
        (game / PICTURE).parent.mkdir(exist_ok=True)
        (game / PICTURE).write_bytes(made.read_bytes())
    return game / PICTURE, wrong


def main(argv=None):
    ap = argparse.ArgumentParser(description="The pictures of how a game may look")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("show", help="let Godot draw them beside each other, and say what is wrong with them", formatter_class=argparse.RawDescriptionHelpFormatter,
                       epilog="For example:\n  python tools/drafts.py show games/owl a b c\nLooks at docs/drafts/a.svg and so on and draws them into %s of the game. Each is "
                       "one SVG file of at most %d KB\nwith viewBox=\"%s\" and at most %d shapes, without <%s>.\n`show games/owl place-2` is the second of several places."
                       % (PICTURE, MOST_BYTES // 1024, VIEW, MOST_DRAWN, ">, <".join(NOT_DRAWN)))
    p.add_argument("game_dir")
    p.add_argument("names", nargs="*", help="such as a b c (without: the newest set)")
    p = sub.add_parser("chosen", help="say which picture the person has clicked")
    p.add_argument("game_dir")
    p.add_argument("--wait", type=int, default=0, metavar="SECONDS", help="wait for the click, at most so long")
    args = ap.parse_args(argv)
    if not (Path(args.game_dir) / "game.json").is_file():  # its bare name will do
        listed = factory_common.load_studio_json().get("projects")
        args.game_dir = next((str(factory_common.studio_root() / one["path"]) for one in (listed if isinstance(listed, list) else ())
                              if isinstance(one, dict) and one.get("slug") == args.game_dir and isinstance(one.get("path"), str)), args.game_dir)
    if not (Path(args.game_dir) / "game.json").is_file():
        print("PROBLEM: %s is not a game of this studio (no game.json)" % args.game_dir, file=sys.stderr)
        return 1
    if args.command == "chosen":
        return tell_chosen(factory_common.own_game(args.game_dir) or args.game_dir, args.wait, args.game_dir)
    import godot_run
    try:
        made, wrong = show(args.game_dir, args.names)
    except (godot_run.Problem, OSError) as e:
        made, wrong = None, [str(e)]
    if made:
        print("Saved: %s (from the left)" % made)
        game = Path(args.game_dir)
        bare = [name for name in args.names or newest(game)[1] if file_of(game, name) and not font_of(file_of(game, name))]
        if bare and not chosen(game):
            print('Without letters of their own: %s. The first line of a picture can name some, such as <svg ... font-family="storybook">, and the game gets them:\n%s' % (
                ", ".join(bare), "\n".join(letters.listed())))
        if not (Path(args.game_dir) / "Assets/Game/Art.cs").is_file() and factory_common.current_role() == "human":
            print("This game began before it could draw such pictures. Before the first ticket that uses one gets its copy: python tools/new_game.py art %s"
                  % factory_common.typed(args.game_dir))
    for one in wrong:
        print("PROBLEM: %s" % one, file=sys.stderr)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
