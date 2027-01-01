"""What a game can have, in pictures: the shelf on the page, from which somebody takes a wish.

Controls: none of its own. It only reads, and what becomes of a picture is a wish like every other (tools/wish.py).
Principles: P6 (the person decides: nothing is wished before they have sent it), P5 (evidence: "In your game" is said of what stands in the game's own files).

catalog/shelf.json holds it: the groups in their order, the things, and `left_out`: a reason, and the files of the kit that have no place on it for that reason. Of a thing:
  id                     also the name of its picture, dashboard/static/shelf/<id>.webp
  group                  the row in which it stands
  name, says, more       what the person reads: below the picture, and in the large view one or two sentences more
  wish                   what stands in the box there, in their words
  picture                where it is cut from: "rails 6" is the sixth picture on the sheet docs/kit/rails.webp, "people 4 9 14" are three of them beside each other, and
                         "land 11 town 2" are two from two sheets. "": it was taken in a game
  for                    "deep" (three dimensions), "flat" (two) or "both". Snow is one thing in three dimensions and another one in two: both have the same name, and
                         whoever has no game yet sees the first, as one that is for both
  kit                    the files of the kit that it stands for. A game whose kit lacks one of them, or all the calls of `seen` in them, cannot have it, and does not show it
  seen                   by what one sees in the game's own code that it has the thing: ".Rails" is a call on anything, "Show" and "Land.River" are calls as they stand there,
                         "new Band" is one that is made, and ".Called =" a value that is set. ">" is an answer in Assets/Talk.txt

  of(game) -> (what fits this game, and what it has of that); of() -> all of it, for somebody who has no game yet
  cut(ids) cuts their pictures out of the sheets, all of them without an id: `python tools/kit.py shelf [id ...]`, after `python tools/kit.py show` has made the sheets anew

Python stdlib only.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402,F401  (it takes the `--as <role>` that a hook puts into an agent's command)
import kit  # noqa: E402
import older  # noqa: E402
import records  # noqa: E402
import sketch  # noqa: E402
import styles  # noqa: E402

STUDIO = Path(__file__).resolve().parent.parent
CATALOG, PICTURES = STUDIO / "catalog/shelf.json", "shelf"  # the folder of the pictures, in the one that the page's server gives out
STATIC, SHEETS = STUDIO / "dashboard/static", STUDIO / "docs/kit"
WIDE, HIGH, MOST = 352, 198, 22 * 1024  # a picture that is cut out of a sheet: its size, and the most bytes that it may have
CUTS = """extends SceneTree
# made by tools/shelf.py: lays pieces of the sheets beside each other, and keeps them as small as a page likes them
func _init():
	var sheets = {}
	for one in JSON.parse_string(FileAccess.get_file_as_string("res://asked.json")):
		var whole = Image.create_empty(%d, %d, false, Image.FORMAT_RGB8)
		for piece in one.pieces:
			if not sheets.has(piece.sheet):
				sheets[piece.sheet] = Image.load_from_file(piece.sheet)
				sheets[piece.sheet].convert(Image.FORMAT_RGB8)
			var part = sheets[piece.sheet].get_region(Rect2i(piece.x, piece.y, piece.wide, piece.high))
			part.resize(piece.to_wide, %d, Image.INTERPOLATE_LANCZOS)
			whole.blit_rect(part, Rect2i(Vector2i.ZERO, part.get_size()), Vector2i(piece.to, 0))
		var quality = 0.9
		while quality > 0.2 and whole.save_webp_to_buffer(true, quality).size() > %d:
			quality -= 0.05
		whole.save_webp(one.to, true, quality)
	quit()
""" % (WIDE, HIGH, HIGH, MOST)


def read():
    """What catalog/shelf.json says."""
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def pieces(picture):
    """What is cut for such a picture, from left to right: [{"sheet", "x", "y", "wide", "high", "to", "to_wide"}]. Of each place on a sheet as much as fits beside the
    others, around its middle. How a sheet is laid out says tools/godot_show.cs."""
    laid = {name: tuple(map(int, its)) for name, *its in re.findall(r'\bSheet\("(\w+)",\s*"(?:[^"\\]|\\.)*",\s*(\d+),\s*(\d+),\s*(\d+)', kit.SHOW.read_text(encoding="utf-8"))}
    asked, sheet = [], ""
    for word in picture.split():
        if word.isdigit():
            asked.append((sheet, int(word) - 1))
        else:
            sheet = word
    found = []
    for n, (sheet, at) in enumerate(asked):
        across, wide, high = laid[sheet]
        to, end = WIDE * n // len(asked), WIDE * (n + 1) // len(asked)
        its = min(wide, high * (end - to) // HIGH)
        tall = min(high, its * HIGH // (end - to))
        found.append({"sheet": (SHEETS / (sheet + ".webp")).as_posix(), "x": 12 + at % across * (wide + 12) + (wide - its) // 2, "y": 54 + at // across * (high + 80) + (high - tall) // 2,
                      "wide": its, "high": tall, "to": to, "to_wide": end - to})
    return found


def cut(names=(), folder=None):
    """Lets Godot cut the pictures of these things, or of all, out of the sheets. Those that were taken in a game stay as they are. -> what is wrong, in words, or \"\""""
    import godot_run  # only here: the page does not wait for it
    its = {thing["id"]: thing["picture"] for thing in read()["things"]}
    strange = [name for name in names if not its.get(name)]
    if strange:
        return "Nothing on a sheet is named for %s. There are: %s" % (", ".join(strange), " ".join(name for name, picture in its.items() if picture))
    folder = Path(folder or STATIC / PICTURES)
    asked = [{"to": (folder / (name + ".webp")).as_posix(), "pieces": pieces(picture)} for name, picture in its.items() if picture and (not names or name in names)]
    with godot_run._Work() as work:
        (work / "project.godot").write_text("config_version=5\n", encoding="utf-8", newline="\n")
        (work / "asked.json").write_text(json.dumps(asked), encoding="utf-8", newline="\n")
        (work / "cuts.gd").write_text(CUTS, encoding="utf-8", newline="\n")
        ran = godot_run.run([godot_run._godot(), "--headless", "--path", str(work), "--script", str(work / "cuts.gd")], work, 300, also=godot_run._apart(work / "home"))
        return "\n".join(godot_run.errors(ran)[:12])


def is_sample(game):
    """Is it still the small game that every new one begins with? Then nothing in it is theirs. What git knows of older samples is asked only when it has to be: that
    takes a second."""
    files = [(Path(game) / name, kit.TEMPLATE / name) for name in (older.PONG, "Assets/Game/PongView.cs")]
    return all(its.is_file() for its, _ in files) and (all(records.read_text(its) == records.read_text(new) for its, new in files) or older.is_pong(game))


def is_deep(game):
    """Is this game in three dimensions? None while nothing tells: nothing of it is built, and nobody has chosen how it looks."""
    if not is_sample(game):
        return styles.is_deep(game)
    made, its = sketch.of(game), styles.chosen(game)
    return styles.is_deep(made["copy"]) if made else True if (game / styles.SCENE_FILE).is_file() else False if its else None


def _call(word):
    """Finds in code what `seen` names. What is made may stand there as `Band Song = new(...)`, too, and where a game has a method of that name it is none of these."""
    its = re.escape(word.removeprefix("new ").removesuffix(" ="))
    if word.startswith("new "):
        its += r"(?:<[^<>()]*>)?"
        return re.compile(r"\bnew\s+%s\s*\(|(?<![\w.])%s\??\s+\w+\s*(?:\{[^}]*\}\s*)?=\s*new\s*\(" % (its, its))
    return re.compile(("" if word.startswith(".") else r"(?<![\w.])(?<!\bvoid )") + its + (r"\s*=(?!=)" if word.endswith(" =") else r"\s*\("))


def offers(text, word):
    """Is what `seen` names declared in this text of the kit? An older kit can have the file, and lack what has come into it since."""
    its = re.escape(re.split(r"[ .]", word.removesuffix(" ="))[-1])
    return bool(re.search(r"\bChoices\b" if word == ">" else r"\bpublic\b[^;={(]*\b%s\s*[=;{]" % its if word.endswith(" =")
                          else r"\b(class|public|protected|internal)\b[^;=(]*\b%s\s*[({:<\n]" % its, text))


def _written(game):
    """(the code of the game's own rules and views, without remarks and without what stands in quotes; what is said in it)"""
    code = [kit.bare(path.read_text(encoding="utf-8-sig", errors="replace")) for rel, path in kit.its_own(game) if rel.startswith(("Assets/Game/", "Assets/Sim/"))]
    talk = game / "Assets/Talk.txt"
    return "\n".join(code), records.read_text(talk) if talk.is_file() else ""


def has(thing, code, talk):
    """Does one see this thing in what the game has written itself?"""
    return any(re.search(r"(?m)^\s*>", talk) if word == ">" else _call(word).search(code) for word in thing["seen"])


def of(game=None):
    """[(a thing, whether the game has it)] of all that fits the game: its dimensions, and the kit that it really has. Without a game, all there is."""
    there = {rel: records.read_text(path) for rel, path in kit.files(Path(game))} if game else None
    deep = is_deep(Path(game)) if game else None
    code, talk = _written(Path(game)) if game and not is_sample(game) else ("", "")
    found = {}
    for thing in read()["things"]:
        fits = deep is None or thing["for"] in ("both", "deep" if deep else "flat")
        if not fits or there is not None and not (all(file in there for file in thing["kit"]) and any(offers("\n".join(there[file] for file in thing["kit"]), word) for word in thing["seen"])):
            continue
        if thing["name"] in found:
            found[thing["name"]][0]["for"] = "both"  # it is there in two dimensions, too
        else:
            found[thing["name"]] = (thing, has(thing, code, talk))
    return list(found.values())


def on_page(static, game=None):
    """The same for the page: {"groups": [{"id", "name"}], "things": [...]}, each with the address of its picture. What has no picture is left out, and so is a group
    of which nothing is left."""
    things = []
    for thing, there in of(game):
        file = Path(static) / PICTURES / (thing["id"] + ".webp")
        if file.is_file():
            things.append({**{key: thing[key] for key in ("id", "group", "name", "says", "more", "wish", "for")}, "has": there,
                           "picture": "/%s/%s?at=%d" % (PICTURES, file.name, file.stat().st_mtime)})
    some = {thing["group"] for thing in things}
    return {"groups": [group for group in read()["groups"] if group["id"] in some], "things": things}
