#!/usr/bin/env python3
"""The style of a game: what styles there are, how a game would look in each, and the one that the person has taken, its north star.

Controls: C3 (the choice is the person's), C7 (what an agent has drawn is looked at). Principles: P6 (the person decides), P5 (what is shown is made by the game's own code).

  python tools/styles.py list [--deep | --flat]   every style with its name, what one sees, and the rules to draw by in it. --deep: three dimensions
  python tools/styles.py show <game> [a b c | scene] [--in pixel,water] [--views whole,evening,near]
        draws the pictures of docs/drafts in these styles and views, all with one start of Godot, and says what is wrong with one. Without names it takes
        the newest set, and without --in every style that fits. They lie in the game's .studio/styles/<picture>-<style>-<view>.webp, and the whole views
        beside each other in .studio/styles.png, for whoever has drawn them. `scene` is docs/drafts/scene.cs, built with the kit in three dimensions.
  python tools/styles.py take <game> <style> [<picture>] --answer Q-1a2b3c
        the person's choice, and only theirs: Assets/STYLE.txt, docs/star/ and the line in docs/direction.md, all in one go. On the page their click does it.
        Without a picture it is the game itself as they saw it in this style.
  python tools/styles.py samples [--in pixel]     makes the studio's own examples anew, dashboard/static/styles/. For whoever works on the studio.

A drawing says in its first line what its views need: <svg ... data-lamps="300,120 640,80" data-near="420,200,320">: where lamps shine in the evening, in
units of the picture, and the left edge, the top and the width of the close view. A third number says how far a lamp shines: 640,80,60. Without it that is %d.

catalog/styles.json holds the styles. What draws them is the template's own Assets/Game/Kit/Style.cs and the classes beside it: tools/godot_styles.cs puts
a drawing under them in a project that lies ready in .studio/styles/ of the studio, so the second time needs no build. Words lie in front of a style and
stay sharp, as in a game, in the letters of the style, or in those of the drawing when it has none.

Python stdlib only.
"""
import argparse
import contextlib
import hashlib
import json
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ElementTree
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import drafts  # noqa: E402
import letters  # noqa: E402
import records  # noqa: E402

STUDIO = Path(__file__).resolve().parent.parent
CATALOG = STUDIO / "catalog/styles.json"
VIEWS = ("whole", "evening", "near")
MADE, SHEET = ".studio/styles", ".studio/styles.png"  # in a game: what the person chooses from, and the sheet for whoever has drawn it
READY = ".studio/styles"  # in the studio: the project that draws them
SAMPLES = STUDIO / "dashboard/static/styles"
SCENE, SAMPLE = "scene", STUDIO / "templates/scene/sample"
STYLE, STAR = "Assets/STYLE.txt", "docs/star"
BESIDE = ".studio/beside.png"
WIDE, MOST = 960, 120 * 1024  # of a picture that the person chooses from: points, and bytes
SAMPLE_WIDE, SAMPLE_MOST = 800, 70 * 1024
STAR_WIDE, STAR_MOST = 1280, 250 * 1024
SHINES, MOST_LAMPS = 130, 16  # units, when a drawing does not say how far a lamp does, and so many lamps at most
NEAR = (320, 180, 320)  # the middle, when a drawing does not say where to look
LIMIT, TURN = 540, 600  # seconds for Godot, which takes about one for each picture without a graphics card, and to wait for another one
__doc__ %= SHINES


# ---------------------------------------------------------------- the styles

def styles():
    """{short name: what catalog/styles.json says of it}, in the order in which they are shown."""
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def _drawn_by_kit():
    """The names that the kit can draw: those in Kit/Style.cs, and what it is without any."""
    import godot_run
    text = records.read_text(godot_run.TEMPLATE / "Assets/Game/Kit/Style.cs")
    return {"book", "toy", *re.findall(r'\["(\w+)"\] = \(\) => new', text)}


def fits(deep):
    """The names of the styles for a game in three dimensions, or in two, that the kit can draw."""
    there = _drawn_by_kit()
    return [name for name, one in styles().items() if one["for"] in ("both", "deep" if deep else "flat") and name in there]


def chosen(game_dir):
    """The short name of the style that a game has, or ""."""
    try:
        name = (records.read_text(Path(game_dir) / STYLE).splitlines() or [""])[0].strip()
    except (OSError, ValueError):
        return ""
    return name if name in styles() else ""


def star(game_dir):
    """The three files of the star: the whole, the evening, near. [] when the person has taken none."""
    found = [Path(game_dir) / STAR / (view + ".webp") for view in VIEWS]
    return found if chosen(game_dir) and all(path.is_file() for path in found) else []


def says(style, data=None):
    """What Assets/STYLE.txt says for a game in this style. data: the drawing that it is taken with."""
    return style + "\n"


# ---------------------------------------------------------------- what a drawing says of its views

def _numbers(text):
    """[[1.0, 2.0], [3.0, 4.0]] of "1,2 3,4", or None when something else stands there."""
    try:
        return [[float(n) for n in one.split(",")] for one in re.sub(r"\s*,\s*", ",", text.strip()).split()]
    except ValueError:
        return None


def views_of(data):
    """(its lamps as [x, y, how far], the box of the near view, what is wrong, in sentences) of a drawing."""
    root, wrong = ElementTree.fromstring(data.decode("utf-8-sig").strip()), []
    lamps, near = _numbers(root.get("data-lamps", "")), _numbers(root.get("data-near", ""))
    if lamps is None or any(len(one) not in (2, 3) or not (0 <= one[0] <= 960 and 0 <= one[1] <= 540) or one[2:] and not 5 <= one[2] <= 600 for one in lamps):
        lamps = []
        wrong.append('data-lamps does not say where lamps are. It is x,y of each, such as data-lamps="300,120 640,80"')
    if len(lamps) > MOST_LAMPS:
        wrong.append("data-lamps has %d lamps, and only the first %d shine" % (len(lamps), MOST_LAMPS))
    if near == []:
        near = [list(NEAR)]
    elif not near or len(near) != 1 or len(near[0]) != 3 or not (near[0][0] >= 0 <= near[0][1] and 120 <= near[0][2] <= 800
                                                                 and near[0][0] + near[0][2] <= 960 and near[0][1] + near[0][2] * 9 / 16 <= 540.5):
        near = [list(NEAR)]
        wrong.append('data-near does not say what is seen from close by. It is the left edge, the top and the width, all of it in the picture, such as data-near="420,200,320"')
    return [(one + [float(SHINES)])[:3] for one in lamps[:MOST_LAMPS]], near[0], wrong


def _apart(data):
    """(the drawing without its words, its words alone or "", the lines that Godot has to write into them)"""
    shapes, lines = letters.drawn(data)
    if not lines:
        return shapes.decode("utf-8"), "", []
    alone, without = (ElementTree.fromstring(shapes) for _ in range(2))

    def word(part):
        return re.fullmatch(r"@\d+@", part.get("d", "")) is not None

    def keep(part, words):
        """Does anything stay of this part? What is defined stays in both."""
        if part.tag in (letters.SVG + "defs", letters.SVG + "style"):
            return True
        for inside in list(part):
            if not keep(inside, words):
                part.remove(inside)
        return len(part) > 0 or word(part) == words
    keep(alone, True)
    keep(without, False)
    return tuple(ElementTree.tostring(one, encoding="unicode") for one in (without, alone)) + (lines,)


def _seen(svg, box):
    """The same drawing with only this part of it in view."""
    if not svg:
        return ""
    root = ElementTree.fromstring(svg)
    for key, value in (("viewBox", "%g %g %g %g" % (box[0], box[1], box[2], box[2] * 9 / 16)), ("width", "960"), ("height", "540")):
        root.set(key, value)
    return ElementTree.tostring(root, encoding="unicode")


def jobs(data, style, views, to, wide=WIDE, most=MOST):
    """What godot_styles.cs has to make of one drawing in one style. to: the file of a view."""
    lamps, near, _ = views_of(data)
    shapes, words, lines = _apart(data)
    font = styles()[style]["letters"] or letters.named(data)
    made = []
    for view in views:
        box = near if view == "near" else [0, 0, 960]
        made.append({"style": says(style), "svg": _seen(shapes, box), "said": _seen(words, box), "box": box, "evening": view == "evening", "lamps": lamps if view == "evening" else [],
                     "words": {"font": str(letters.SHELF / (font + ".ttf")) if font else "", "lines": lines}, "wide": wide, "most": most, "to": str(to(view))})
    return made


# ---------------------------------------------------------------- Godot

def _lay(to, scene=None):
    """The project that draws: the template as a sketch has it, and the file that makes the pictures. scene: a class Scene in code, for three dimensions."""
    import godot_run
    sketch = godot_run.TEMPLATE.parent / "sketch"
    away = {godot_run.TEMPLATE / line for line in records.read_text(sketch / "AWAY.txt").splitlines() if line}
    shutil.copytree(godot_run.TEMPLATE, to, ignore=lambda folder, names: {name for name in names if Path(folder) / name in away} | set(godot_run.LEFT_OUT(folder, names)))
    shutil.copytree(sketch / "Assets", to / "Assets", dirs_exist_ok=True)
    for name, into in (("godot_styles.cs", "StudioStyles.cs"), ("godot_words.gd", "StudioWords.gd")):
        shutil.copyfile(Path(__file__).resolve().parent / name, to / "Assets/Game" / into)
    if scene is not None:
        (to / "Assets/Game/StudioScene.cs").write_bytes(scene)


@contextlib.contextmanager
def _project(godot, scene=None):
    """The folder with a project that is built and ready, for as long as nobody else draws in it. It is made anew when anything in it has changed."""
    import godot_run
    home = factory_common.studio_root() / READY
    home.mkdir(parents=True, exist_ok=True)
    place = home / ("scene" if scene is not None else "ready")
    with records.locked(place, TURN):
        of = godot_run.sum_of(godot_run._program(godot), godot_run._prints(godot_run.TEMPLATE, godot_run._names(godot_run.TEMPLATE)),
                              godot_run._prints(godot_run.TEMPLATE.parent / "sketch", godot_run._names(godot_run.TEMPLATE.parent / "sketch")),
                              godot_run._prints(Path(__file__).parent, ["godot_styles.cs", "godot_words.gd"]), hashlib.sha256(scene or b"").hexdigest())
        made = place / "made.txt"
        if not made.is_file() or made.read_text(encoding="utf-8") != of:
            shutil.rmtree(place, ignore_errors=True)
            place.mkdir(exist_ok=True)
            _lay(place / "game", scene)
            godot_run._must(godot_run.import_assets(godot, place / "game") or godot_run.build(place / "game"))
            made.write_text(of, encoding="utf-8")
        yield place


def draw(wanted, scene=None, report=print):
    """Let Godot make these pictures, all of them with one start. Returns the files that it could not make."""
    import godot_run
    godot = godot_run.binary()
    if godot is None:
        raise godot_run.Problem(godot_run.NO_GODOT)
    for one in wanted:
        Path(one["to"]).parent.mkdir(parents=True, exist_ok=True)
    with _project(godot, scene) as place, tempfile.TemporaryDirectory(prefix="studio-styles-", ignore_cleanup_errors=True) as work:
        (Path(work) / "jobs.json").write_text(json.dumps(wanted), encoding="utf-8")
        ran = godot_run.run([*godot_run._screen(), godot, "--path", place / "game", "--log-file", Path(work) / "godot.log", "--audio-driver", "Dummy", "--disable-vsync",
                             "--resolution", "320x180", "--fixed-fps", "60", "--script", "res://Assets/Game/StudioStyles.cs", "--", "--jobs=%s" % (Path(work) / "jobs.json")],
                            place / "game", LIMIT, also=godot_run._apart(place / "home"))
    made = {line[7:] for line in ran.out.splitlines() if line.startswith("@ made ")}
    left = [one["to"] for one in wanted if one["to"] not in made]
    ran.out = "".join(line + "\n" for line in ran.out.splitlines() if not line.startswith("@ "))
    problem = godot_run.verdict(ran, "Godot")
    if problem:
        report("Godot has said: " + problem)
    return left


def show(game_dir, names=(), only=(), views=VIEWS, report=print):
    """Draw the pictures of a game in several styles. Returns ([the files], what is wrong, in sentences)."""
    game = Path(game_dir).resolve()
    names, wrong, wanted = list(names) or drafts.newest(game)[1], [], []
    if not names:
        return [], ["there is no picture in %s yet: a.svg, b.svg and c.svg are the first set" % drafts.FOLDER]
    for name in names:
        file = drafts.file_of(game, name)
        data, said = drafts.sound(file) if file else (b"", ["it is not there"])
        wrong += ["%s.svg: %s" % (name, one) for one in said or ["Godot leaves out " + one for one in drafts.left_out(data)] + views_of(data)[2]]
        for style in [] if said else only or fits(False):
            wanted += jobs(data, style, views, lambda view: game / MADE / ("%s-%s-%s.webp" % (name, style, view)))
    if not wanted:
        return [], wrong
    left = draw(wanted, report=lambda line: wrong.append(line))
    wrong += ["%s: Godot cannot draw it" % Path(one).name for one in left]
    return [Path(one["to"]) for one in wanted if one["to"] not in left], wrong


def take(game_dir, style, picture=None, answer=None):
    """The person takes this style for their game, as they have seen it (tools/star.py). Raises star.Refused."""
    import star as its
    return its.take(game_dir, style, picture, answer)


# ---------------------------------------------------------------- the command

def _listed(deep):
    """The styles in lines, for whoever draws in them. deep: True, False, or None for all."""
    names = list(styles()) if deep is None else fits(deep)
    where = {"both": "two and three dimensions", "flat": "two dimensions", "deep": "three dimensions"}
    lines = []
    for name, one in styles().items():
        if name in names:
            lines += ["%s: %s. %s (%s%s)" % (name, one["name"], one["says"], where[one["for"]], "; its letters: " + one["letters"] if one["letters"] else "")]
            lines += ["    " + rule for rule in one["draw"]]
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description="The styles that a game can be drawn in")
    sub = ap.add_subparsers(dest="command", required=True)

    def words(text):
        return [one for one in re.split(r"[\s,]+", text) if one]
    p = sub.add_parser("list", help="every style, and the rules to draw by in it")
    p.add_argument("--deep", dest="deep", action="store_const", const=True, default=None)
    p.add_argument("--flat", dest="deep", action="store_const", const=False)
    p = sub.add_parser("show", help="draw the pictures of a game in several styles and views")
    p.add_argument("game_dir")
    p.add_argument("names", nargs="*", help="such as a b c, or scene (without: the newest set)")
    p.add_argument("--in", dest="only", type=words, nargs="+", default=[], metavar="STYLE", help="such as pixel,water (without: all that fit)")
    p.add_argument("--views", type=words, nargs="+", default=[], help="such as whole,near (without: all three)")
    p = sub.add_parser("take", help="the person's choice: the style of the whole game, as they saw it")
    p.add_argument("game_dir")
    p.add_argument("style")
    p.add_argument("picture", nargs="?", help="such as b, or scene (without: the game itself, as `again` drew it)")
    p.add_argument("--answer", metavar="Q-1a2b3c", help="the question on the page in which they chose it")
    args = ap.parse_args(argv)
    if args.command == "list":
        print("\n".join(_listed(args.deep)))
        return 0
    if args.command == "take":
        import star as its
        game = _game(args.game_dir)
        try:
            if game is None:
                raise its.Refused("%s is not a game of this studio (no game.json)" % args.game_dir)
            taken = take(game, args.style, args.picture, args.answer)
        except (its.Refused, OSError) as e:
            print("%s %s" % ("BLOCKED [C3]" if isinstance(e, its.NotThePerson) else "STOP", e), file=sys.stderr)
            return 1
        print("The game looks like this from now on: %s" % styles()[args.style]["name"] if taken else "It is the star of this game already.")
        return 0
    import godot_run
    only, views = ([one for part in parts for one in part] for parts in (args.only, args.views))  # PowerShell makes several words of pixel,water
    for one in [*(one for one in only if one not in styles()), *(one for one in views if one not in VIEWS)]:
        ap.error("there is no %r. Styles: %s. Views: %s" % (one, ", ".join(styles()), ", ".join(VIEWS)))
    game = _game(args.game_dir)
    if game is None:
        print("PROBLEM: %s is not a game of this studio (no game.json)" % args.game_dir, file=sys.stderr)
        return 1
    try:
        made, wrong = show(game, args.names, only, views or VIEWS)
    except (godot_run.Problem, OSError) as e:
        made, wrong = [], [str(e)]
    for file in made:
        print("Made: %s" % factory_common.typed(file))
    for one in wrong:
        print("PROBLEM: %s" % one, file=sys.stderr)
    return 1 if wrong else 0


def _game(given):
    """The folder of a game, also by its bare name. None when there is none."""
    if (Path(given) / "game.json").is_file():
        return Path(given)
    listed = factory_common.load_studio_json().get("projects")
    return next((factory_common.studio_root() / one["path"] for one in (listed if isinstance(listed, list) else ())
                 if isinstance(one, dict) and one.get("slug") == given and isinstance(one.get("path"), str)), None)


if __name__ == "__main__":
    sys.exit(main())
