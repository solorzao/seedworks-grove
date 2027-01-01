"""What a game can have, in pictures: the shelf on the page, from which somebody takes a wish.

Controls: none of its own. It only reads, and what becomes of a picture is a wish like every other (tools/wish.py).
Principles: P6 (the person decides: nothing is wished before they have sent it), P5 (evidence: "In your game" is said of what stands in the game's own files).

catalog/shelf.json holds it: the groups in their order, the things, and `left_out`, the files of the kit that have no place on it, each with the reason. Of a thing:
  id                     also the name of its picture, dashboard/static/shelf/<id>.webp
  group                  the row in which it stands
  name, says, more       what the person reads: below the picture, and in the large view one or two sentences more
  wish                   what stands in the box there, in their words
  picture                where it is cut from: "rails 6" is the sixth picture on the sheet docs/kit/rails.webp, "people 4 9 14" are three of them beside each other. "": it was
                         taken in a game that was played
  for                    "deep" (three dimensions), "flat" (two) or "both". Snow is one thing in three dimensions and another one in two: both have the same name, and
                         whoever has no game yet sees the first
  kit                    the files of the kit that it stands for. A game that lacks one of them cannot have it, and does not show it
  seen                   calls by which one sees in the game's own code that it has the thing: ".Rails", "new Band", "Land.River". ">" is an answer in Assets/Talk.txt

  of(game) -> (what fits this game, and what it has of that); of() -> all of it, for somebody who has no game yet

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


def read():
    """What catalog/shelf.json says."""
    return json.loads(CATALOG.read_text(encoding="utf-8"))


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
    """Finds a call in code: ".Rails", "Land.River", or "new Band", which may stand there as `Band Song = new(...)` too."""
    its = word.removeprefix("new ")
    return re.compile(r"(?<!\w)%s\s*\(" % re.escape(word) + (r"|(?<!\w)%s\??\s+\w+\s*(?:\{[^}]*\}\s*)?=\s*new\s*\(" % re.escape(its) if its != word else ""))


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
    there = {rel for rel, _ in kit.files(Path(game))} if game else None
    deep = is_deep(Path(game)) if game else None
    code, talk = _written(Path(game)) if game and not is_sample(game) else ("", "")
    found, names = [], set()
    for thing in read()["things"]:
        fits = deep is None or thing["for"] in ("both", "deep" if deep else "flat")
        if fits and thing["name"] not in names and (there is None or there.issuperset(thing["kit"])):
            names.add(thing["name"])
            found.append((thing, has(thing, code, talk)))
    return found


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
