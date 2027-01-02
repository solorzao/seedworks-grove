#!/usr/bin/env python3
"""The style of a game: what styles there are, how a game would look in each, and the one that the person has taken, its north star.

Controls: C3 (the choice is the person's), C7 (what an agent has drawn is looked at). Principles: P6 (the person decides), P5 (what is shown is made by the game's own code).

  python tools/styles.py list [<game>] [--deep | --flat]   every style with its name, what one sees, and the rules to draw by in it. --deep: three dimensions.
        With a game also how quickly each look that was drawn of it runs on this computer.
  python tools/styles.py show <game> [a b c | scene] [--in pixel,water] [--views whole,evening,near]
        draws the pictures of docs/drafts in these styles and views, and says each as soon as it is there, and what is wrong with one. Without names it takes
        the newest set, and without --in every style that fits. They lie in the game's .studio/styles/<picture>-<style>-<view>.webp, and beside each other in
        .studio/styles.png, for whoever has drawn them. `scene` is docs/drafts/scene.cs, built with the kit in three dimensions. In two styles or more and
        all views it is for the person: a scene is then drawn in `real` too, for nobody has to remember that, and nobody can leave it out. The whole views
        come first, and as soon as the person can be asked the command says so and ends. The rest is drawn on by itself and comes onto their card. Called
        again it goes on where it was cut off, and leaves what is there as it is. Where a graphics card draws it also says how quickly each look runs here
        (tools/speed.py): one that is too much for this computer is not the one to suggest.
  python tools/styles.py go-on <game>             draws what was asked for and is not there yet. `show` starts it
  python tools/styles.py take <game> <style> [<picture>] --answer Q-1a2b3c
        the person's choice, and only theirs: Assets/STYLE.txt, docs/star/ and the line in docs/direction.md, all in one go. On the page their click does it.
        Without a picture it is the game itself as they saw it in this style.
  python tools/styles.py beside <game>            the star and the game as it is now in one picture, .studio/beside.png: the three views above, the newest
                                                  pictures of the game below. For whoever builds or checks a piece.
  python tools/styles.py again <game> [--in pixel,water]   three moments of the game itself in other styles: .studio/styles/now-<style>-<1 to 3>.webp
  python tools/styles.py way <game>               how the person gets another look for a game that is there already: what to do next, in lines
  python tools/styles.py samples [--in pixel]     makes the studio's own examples anew, dashboard/static/styles/. For whoever works on the studio.

A drawing says in its first line what its views need: <svg ... data-lamps="300,120 640,80" data-near="420,200,320">: where lamps shine in the evening, in
units of the picture, and the left edge, the top and the width of the close view. A third number says how far a lamp shines: 640,80,60. Without it that is %d.

`take(game, style, picture)` makes one of them the star: Assets/STYLE.txt, docs/star/ and the line in docs/direction.md, all at once or not at all. The
pictures of the star are those that the person has seen, and not new ones.

catalog/styles.json holds the styles. What draws them is the template's own Assets/Game/Kit/Style.cs and the classes beside it: tools/godot_styles.cs puts
a drawing under them in a project that lies ready in .studio/styles/ of the studio, so the second time needs no build. Words lie in front of a style and
stay sharp, as in a game, in the letters of the style, or in those of the drawing when it has none. A speech bubble goes in front with its words: these are
the plain shapes, %d at most, in the group that the words stand in.

Python stdlib only.
"""
import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
import xml.etree.ElementTree as ElementTree
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import drafts  # noqa: E402
import letters  # noqa: E402
import palette  # noqa: E402
import photos  # noqa: E402
import records  # noqa: E402
import speed  # noqa: E402

STUDIO = Path(__file__).resolve().parent.parent
CATALOG = STUDIO / "catalog/styles.json"
VIEWS = ("whole", "evening", "near")
MADE, SHEET = ".studio/styles", ".studio/styles.png"  # in a game: what the person chooses from, and the sheet for whoever has drawn it
ROUND, SAID, AT_WORK = MADE + "/drawing.json", MADE + "/drawing.txt", MADE + "/drawing"  # what was asked for, what was said of it, and who holds this draws
NOBODY, CANNOT = "nobody is drawing it", "Godot could not draw it on this computer"
ENOUGH, BEGINS = 2, 60  # so many styles of a picture with their whole view, and the person can be asked. Seconds in which a program begins on a busy computer
READY = ".studio/styles"  # in the studio: the project that draws them
OURS = {"godot_styles.cs": "StudioStyles.cs", "godot_words.gd": "StudioWords.gd", "godot_settled.gd": "StudioSettled.gd"}  # what lies in it besides the template, and its name there
SAMPLES = STUDIO / "dashboard/static/styles"
SCENE, SAMPLE, REAL = "scene", STUDIO / "templates/scene/sample", "real"
STYLE, STAR = "Assets/STYLE.txt", "docs/star"
BESIDE = ".studio/beside.png"
WIDE, MOST = 1280, 240 * 1024  # of a picture that the person chooses from, and of the star: points, and bytes
SAMPLE_WIDE, SAMPLE_MOST = 800, 60 * 1024  # of the studio's own examples: eleven styles in three views stay under 2 MB
CELL = 480  # points of a picture on a sheet
SCENE_FILE = drafts.FOLDER + "/scene.cs"
SHINES, MOST_LAMPS = 130, 16  # units, when a drawing does not say how far a lamp does, and so many lamps at most
FLAMES = ("ffc27a", "fff0c0")  # what shines in the evening: tools/godot_styles.cs
NEAR = (320, 180, 320)  # the middle, when a drawing does not say where to look
PLAIN, MOST_BOARD = {letters.SVG + name for name in ("path", "rect", "circle", "ellipse", "polygon", "polyline", "line")}, 5  # what a speech bubble is made of
# Seconds: for one picture, which takes about two without a graphics card; for Godot to close after the last one; for all of one start; and to wait for another one
STILL, CLOSES, LIMIT, TURN = 600, 20, 3600, 600
__doc__ %= SHINES, MOST_BOARD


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
    """The files of the star: the whole, the evening, near. [] when the person has taken none. The last two can still be being drawn: see star.complete."""
    found = [Path(game_dir) / STAR / (view + ".webp") for view in VIEWS]
    return [path for path in found if path.is_file()] if chosen(game_dir) and found[0].is_file() else []


def says(style, data=None):
    """What Assets/STYLE.txt says for a game in this style. data: the drawing that it goes by, for pixel art has its colours and the size of its points from there."""
    if style != "pixel" or data is None:
        return style + "\n"
    seen = palette.evening(palette.drawn(data.decode("utf-8-sig", "replace")))  # the dark has colours of its own
    return "pixel\npalette: %s\npoints: %d\n" % (palette.palette(seen, keep=FLAMES), palette.points(views_of(data)[1][2]))


# ---------------------------------------------------------------- a style in the person's own words

# What names a style wherever it stands, and what does so only in a part of a sentence that is about what one sees (SEEN): "realistic weather" is no look.
NAMED = {
    "book": (r"(?:picture|story|children'?s) ?books? (?:look|style)", r"(?:picture|story|children'?s) ?books?"),
    "water": (r"water ?colou?r|aquarell", ""),
    "paper": (r"paper ?cut|papercraft|cut ?outs? (?:of|from|in) paper", r"paper|cardboard|cut ?outs?"),
    "pixel": (r"pixel ?(?:art|look|style|kunst|graphi[ck])|(?:8|16) ?bit", r"pixels?|old console|game ?boy"),
    "comic": (r"comic ?(?:books?|strips?)? ?(?:art|look|style)|cel ?shad", r"comics?"),
    "wood": (r"(?:wood|lino) ?cut|holzschnitt", r"engraving"),
    "toy": (r"toy world", r"toys?|toy ?box"),
    "facets": (r"low ?poly", ""),
    "neon": (r"neon (?:lines|look|style)|synthwave", r"neon|glowing lines"),
    "model": (r"tilt ?shift|diorama|miniature (?:world|look|style)", r"miniatures?|model landscape"),
    "real": (r"(?:photo|ultra|hyper) ?real|as real as|life ?like|real looking|looks? (?:\w+ )?real$|look(?:s|ing)? (?:\w+ ){0,3}(?:film|movie|photo)\b|fotoreal|so echt wie"
             r"|(?:it|game|everything) (?:\w+ ){0,3}realistic$", r"r[eé]alis(?:t\w*|m\w*)"),
}
SEEN = r"\b(?:looks?(?! (?:for|after|at|into|out|up|back|down|around)\b)|looking|styled?|graphics?|visuals?|drawn|painted|aussehen|grafik)\b"
NOT_IT = r"\b(?:(?:any|every)thing but|no|not|never|nothing|none|neither|nor|without|less|than|instead|avoid|unlike|kein\w*|nicht)\b|n't\b"


def named(text, before=""):
    """The style that somebody asks for in their own words, by its short name: "it should look as real as it gets" is real. before: what they had asked for until now. That stays
    when they say nothing of it, and is over when they do not want it. Two styles in one breath are none: then they choose when they see them. It is a wish and no choice."""
    wanted, refused, there = set(), set(), styles()
    for part in re.split(r"[.!?;:,()]|(?<!thing )\b(?:but|and|und|aber)\b", re.sub(r"[ \t_-]+", " ", text.lower().replace("\u2019", "'")).replace("\n", ".")):
        for name, ways in NAMED.items():
            for way, enough in zip(ways, (True, bool(re.search(SEEN, part)))):
                found = re.search(r"(?<!\w)(?:%s)" % way, part.strip()) if way and name in there else None
                if found and re.search(NOT_IT, part.strip()[:found.start()]):
                    refused.add(name)
                elif found and enough:
                    wanted.add(name)
    return wanted.pop() if len(wanted) == 1 else "" if wanted or before in refused else before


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


def _apart(data, boards=True):
    """(the drawing without its words, its words alone or "", the lines that Godot has to write into them). boards: what words lie on goes with them, as in
    a game: dark words on a speech bubble could not be read any more where the style makes the bubble dark."""
    shapes, lines = letters.drawn(data)
    if not lines:
        return shapes.decode("utf-8"), "", []
    alone, without = (ElementTree.fromstring(shapes) for _ in range(2))

    def word(part):
        return re.fullmatch(r"@\d+@", part.get("d", "")) is not None

    def board(group):
        """What the words of this group lie on: the plain shapes in it. Where there are many, it is a house with a sign and no speech bubble."""
        under = [part for part in group if part.tag in PLAIN and not word(part)]
        return under if len(under) <= MOST_BOARD and any(len(part) and all(word(one) for one in part) for part in group) else []

    def keep(part, words, front):
        """Does anything stay of this part? What is defined stays in both."""
        if part.tag in (letters.SVG + "defs", letters.SVG + "style"):
            return True
        for inside in list(part):
            if not keep(inside, words, front):
                part.remove(inside)
        return len(part) > 0 or (word(part) or part in front) == words
    for root, words in ((alone, True), (without, False)):
        keep(root, words, {part for group in root.iter(letters.SVG + "g") for part in board(group)} if boards else ())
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
    shapes, words, lines = _apart(data, style != "pixel")  # a game in pixel art cuts its boards into steps (Words.cs), and here its pass does that
    font = styles()[style]["letters"] or letters.named(data)
    made = []
    for view in views:
        box = near if view == "near" else [0, 0, 960]
        made.append({"style": says(style, data), "svg": _seen(shapes, box), "said": _seen(words, box), "box": box, "evening": view == "evening", "lamps": lamps if view == "evening" else [],
                     "words": {"font": str(letters.SHELF / (font + ".ttf")) if font else "", "lines": lines}, "wide": wide, "most": most, "to": str(to(view))})
    return made


def scene_jobs(style, views, to, wide=WIDE, most=MOST):
    """The same of a scene that is built."""
    return [{"style": says(style), "view": view, "wide": wide, "most": most, "to": str(to(view))} for view in views]


def sheet_job(rows, to, wide=CELL):
    """Pictures beside each other in one: a list for each row."""
    return {"sheet": [[str(one) for one in row] for row in rows], "wide": wide, "to": str(to)}


# ---------------------------------------------------------------- Godot

def _lay(to, scene=None, worn=False):
    """The project that draws: the template as a sketch has it, and the file that makes the pictures. scene: a class Scene in code, for three dimensions. worn: with
    the photographs that the person has had fetched (tools/photos.py), for the looks that wear them."""
    import godot_run
    sketch = godot_run.TEMPLATE.parent / "sketch"
    away = {godot_run.TEMPLATE / line for line in records.read_text(sketch / "AWAY.txt").splitlines() if line}
    shutil.copytree(godot_run.TEMPLATE, to, ignore=lambda folder, names: {name for name in names if Path(folder) / name in away} | set(godot_run.LEFT_OUT(folder, names)))
    shutil.copytree(sketch / "Assets", to / "Assets", dirs_exist_ok=True)
    for name, into in OURS.items():
        shutil.copyfile(Path(__file__).resolve().parent / name, to / "Assets/Game" / into)
    if scene is not None:
        (to / "Assets/Game/StudioScene.cs").write_bytes(scene)
    if worn and (to / photos.KIT).is_file():
        photos.lay(to)


@contextlib.contextmanager
def _project(godot, scene=None, worn=True):
    """The folder with a project that is built and ready, for as long as nobody else draws in it. It is made anew when anything in it has changed. worn: a scene gets
    the photographs that the person has had fetched."""
    import godot_run
    home = factory_common.studio_root() / READY
    home.mkdir(parents=True, exist_ok=True)
    place = home / ("scene" if scene is not None else "ready")
    with records.locked(place, TURN):
        worn = scene is not None and worn and photos.sign()
        of = godot_run.sum_of(godot_run._program(godot), godot_run._prints(godot_run.TEMPLATE, godot_run._names(godot_run.TEMPLATE)),
                              godot_run._prints(godot_run.TEMPLATE.parent / "sketch", godot_run._names(godot_run.TEMPLATE.parent / "sketch")),
                              godot_run._prints(Path(__file__).parent, list(OURS)), hashlib.sha256(scene or b"").hexdigest(), *([worn] if worn else []))
        made = place / "made.txt"
        if not made.is_file() or made.read_text(encoding="utf-8") != of:
            shutil.rmtree(place, ignore_errors=True)
            place.mkdir(exist_ok=True)
            _lay(place / "game", scene, worn)
            godot_run._must(godot_run.build(place / "game"))  # no import: everything in it is code
            made.write_text(of, encoding="utf-8")
        yield place


def draw(wanted, scene=None, tell=None, runs=None):
    """Let Godot make these pictures. Drawings all with one start; a scene is built once, and each style of it has a start of its own, for what paints three
    dimensions is made only once in a game. tell: hears of each picture as soon as it is there. Where a graphics card draws, each style is timed behind its
    pictures (tools/speed.py): that is kept beside them, or goes into the list `runs`. A scene of a game wears the photographs that the person has had fetched,
    in a look that wears any, and what it asks for is kept beside its pictures (tools/photos.py). Returns what is wrong, in sentences."""
    import godot_run
    godot = godot_run.binary()
    if godot is None:
        raise godot_run.Problem(godot_run.NO_GODOT)
    for one in wanted:
        Path(one["to"]).parent.mkdir(parents=True, exist_ok=True)
    starts, wrong, made, late, ear = {}, [], set(), False, speed.Ear(runs)
    example = any(SAMPLES in Path(one["to"]).parents for one in wanted)  # the studio's own pictures show what everybody gets, without photographs
    pictures = [one for one in wanted if not one.get("timed")]
    for one in wanted:
        starts.setdefault(one.get("style", "") if scene is not None else "", []).append(one)
    with _project(godot, scene, False) if example else _project(godot, scene) as place, tempfile.TemporaryDirectory(prefix="studio-styles-", ignore_cleanup_errors=True) as work:
        file, left = Path(work) / "jobs.json", set()

        def watch(line):
            ear.hear(line)
            name = line.partition("@ made ")[2]
            if tell and name in left:
                tell(Path(name))
            left.difference_update([name or line.partition("@ cannot ")[2]])
            return None if left else CLOSES + ear.lasts
        for some in starts.values():
            some.sort(key=lambda one: "timed" in one)  # what somebody waits for comes first
            file.write_text(json.dumps(some + speed.jobs(some)), encoding="utf-8")
            left.update([one["to"] for one in some if one in pictures] or [None])  # None: it is only timed, and that has to come to its end
            ran = godot_run.run([*godot_run._screen(), godot, "--path", place / "game", "--log-file", Path(work) / "godot.log", "--audio-driver", "Dummy", "--disable-vsync",
                                 "--resolution", "320x180", "--fixed-fps", "60", "--script", "res://Assets/Game/StudioStyles.cs", "--", "--jobs=%s" % file],
                                place / "game", LIMIT, watch=watch, quiet=STILL, also=godot_run._apart(place / "home"))
            if ran.code is None and not left:
                ran.code = 0  # every picture is there, and on a busy computer Godot takes long to close
            late = late or ran.code is None
            left.clear()
            if photos.asked(ran.out):
                photos.note(some[0]["to"], photos.asked(ran.out))
            made |= {line[7:] for line in ran.out.splitlines() if line.startswith("@ made ")}
            ran.out = "".join(line + "\n" for line in ran.out.splitlines() if not line.startswith("@ "))
            problem = godot_run.verdict(ran, "Godot")
            wrong += [problem] if problem else []
    missing = [Path(one["to"]).name for one in pictures if one["to"] not in made]
    if late and missing:
        return wrong + ["there was no time for %d of %d pictures: %s" % (len(missing), len(pictures), ", ".join(missing))]
    return wrong + ["%s: Godot cannot draw it" % name for name in missing]


def _leaves_it_out(game):
    """Does the project of this game build nothing in docs? Else the scene would be in the game, which does not know StudioStyles, and nothing would build."""
    try:
        return 'Compile Remove="docs/**"' in records.read_text(game / "Game.csproj")
    except (OSError, ValueError):
        return True  # a folder without a project builds nothing at all


def _along(only, views):
    """["real"] when a scene is drawn in several styles and all views without it: that is what the person chooses from. An early look at one style stays quick."""
    return [REAL] if for_them(only, views) and REAL not in only and REAL in fits(True) else []


def for_them(only, views):
    """Are these pictures what the person is to choose from? They are several styles in all views."""
    return len(set(only)) > 1 and set(views) == set(VIEWS)


def _source(game, name):
    """What a picture is drawn from, the scene or a drawing, or None."""
    file = game / SCENE_FILE if name == SCENE else drafts.file_of(game, name)
    return file if file and file.is_file() else None


def _asked(game, names, only, views):
    """([(the name of a picture, a style that fits it)], what is wrong with the rest, in sentences)."""
    names, wrong, pairs = list(names) or drafts.newest(game)[1] + ([SCENE] if (game / SCENE_FILE).is_file() else []), [], []
    if not names:
        return [], ["there is no picture in %s yet: a.svg, b.svg and c.svg are the first set" % drafts.FOLDER]
    for name in names:
        deep, file = name == SCENE, _source(game, name)
        if deep:
            said = ["%s is not there" % SCENE_FILE] if file is None else [] if _leaves_it_out(game) else [
                "this game was begun before there were scenes, and would build %s too. Take it away and draw a.svg, b.svg and c.svg" % SCENE_FILE]
        else:
            data, said = drafts.sound(file) if file else (b"", ["it is not there"])
            said = ["%s.svg: %s" % (name, one) for one in said]
            wrong += [] if said else ["%s.svg: %s" % (name, one) for one in ["Godot leaves out " + one for one in drafts.left_out(data)] + views_of(data)[2]]
        wrong += said
        mine = [] if said else [one for one in only or fits(deep) if one in fits(deep)]
        wrong += ["%s: no picture in %s, for that style is %s" % (name, one, "made for three dimensions" if not deep else "made for two dimensions")
                  if one in _drawn_by_kit() else "the kit cannot draw %s yet" % one for one in only if not said and one not in mine]
        pairs += [(name, style) for style in dict.fromkeys(mine + (_along(only, views) if deep and mine else []))]
    return pairs, wrong


def _file(name, style, view):
    return "%s-%s-%s.webp" % (name, style, view)


def _draw(game, some, sheet=None, tell=None):
    """Draw these, each (the name of a picture, a style, a view), and a sheet behind them. Drawings are one start of Godot, and each style of a scene another
    one. A picture gets the time at which its drawing was read: one that is changed meanwhile is drawn again. Returns what is wrong, in sentences."""
    began, flat, built, data, wrong = time.time(), [], [], {}, []
    for name in dict.fromkeys(name for name, _, _ in some):  # a drawing can be another one than when it was asked for
        data[name], said = (_source(game, name).read_bytes(), []) if name == SCENE else drafts.sound(_source(game, name))
        wrong += ["%s.svg: %s" % (name, one) for one in said]
        some = [one for one in some if one[0] != name] if said else some

    def told(file):
        if file != game / SHEET:
            with contextlib.suppress(OSError):
                os.utime(file, (began, began))
            if tell:
                tell(file)
    timed = speed.once_more(game, some)
    for name, style, view in some + timed:
        def to(view, name=name, style=style):
            return game / MADE / _file(name, style, view)
        its = scene_jobs(style, [view], to) if name == SCENE else jobs(data[name], style, [view], to)
        (built if name == SCENE else flat).extend(map(speed.job, its) if (name, style, view) in timed else its)
    last = [sheet] if sheet else []
    if built and not flat:  # a scene alone: its own project lays the sheet too, for a second one would be built for nothing else
        return wrong + draw([*built, *last], data[SCENE], tell=told)
    return wrong + (draw(built, data[SCENE], tell=told) if built else []) + (draw([*flat, *last], tell=told) if flat else [])


def _sheet(game, pairs, views=VIEWS):
    """All pictures beside each other: of one picture a row for each style with its views, of several a row for each picture in all styles."""
    names = list(dict.fromkeys(name for name, _ in pairs))
    of = {pair: [game / MADE / _file(*pair, view) for view in views] for pair in pairs}
    return sheet_job(list(of.values()) if len(names) == 1 else [[of[pair][0] for pair in pairs if pair[0] == name] for name in names], game / SHEET)


def show(game_dir, names=(), only=(), views=VIEWS, tell=None):
    """Draw the pictures of a game in several styles, and wait for all of them. Returns ([the files], what is wrong, in sentences)."""
    game = Path(game_dir).resolve()
    pairs, wrong = _asked(game, names, only, views)
    left = [(*pair, view) for pair in pairs for view in views if not _there(game, *pair, view)]
    if left:
        wrong += _draw(game, left, _sheet(game, pairs, views), tell)
    return [file for pair in pairs for view in views for file in [game / MADE / _file(*pair, view)] if file.is_file()], wrong


# ---------------------------------------------------------------- what the person chooses from: the whole views first, and the rest while they look

def _round(game):
    """What was asked for last for the person to choose from: {"asked": [(picture, style)], "never": {name of a file: why it does not come}}."""
    its = records.read_json(Path(game) / ROUND)[0]
    asked, never = (its.get("asked"), its.get("never")) if isinstance(its, dict) else ([], {})
    return {"asked": [tuple(one) for one in asked if isinstance(one, list) and len(one) == 2 and all(isinstance(part, str) for part in one)] if isinstance(asked, list) else [],
            "never": {name: str(why) for name, why in never.items()} if isinstance(never, dict) else {}}


@contextlib.contextmanager
def _changing(game):
    """The same, to be changed: whoever draws and whoever asks for more write in turn."""
    (game / MADE).mkdir(parents=True, exist_ok=True)
    with records.locked(game / ROUND):
        its = _round(game)
        yield its
        records.write_atomic(game / ROUND, json.dumps(its, indent=1).encode("utf-8"))


def at_work(game_dir):
    """Does a program draw these just now? The system frees what it holds when it ends, however it ends."""
    if not (Path(game_dir) / ROUND).is_file():
        return False
    try:
        with records.locked(Path(game_dir) / AT_WORK, 0.05):
            return False
    except records.Busy:
        return True


def waits_for(game_dir, files):
    """Of these pictures, named as they lie in .studio/styles, those that are not there: {name: "" while it is being drawn, else why it does not come}."""
    missing = [name for name in files if not (Path(game_dir) / MADE / name).is_file()]
    if not missing:
        return {}
    its = _round(game_dir)
    coming = {_file(*pair, view) for pair in its["asked"] for view in VIEWS} if at_work(game_dir) else set()
    def why(name):  # without the whole one its others are not drawn either
        return its["never"].get(name) or its["never"].get(_file(*Path(name).stem.split("-")[:2], VIEWS[0]))
    return {name: why(name) or ("" if name in coming else NOBODY) for name in missing}


def _there(game, name, style, view):
    """Is this picture there, as its drawing stands now? An older one goes: nobody may be asked about what is about to be another picture."""
    file, source = game / MADE / _file(name, style, view), _source(game, name)
    try:
        if source and file.stat().st_mtime < source.stat().st_mtime:
            file.unlink()
        return file.is_file()
    except OSError:
        return False


def _in_turn(asked):
    """The pictures in the order in which they are drawn: two styles of each, then `real`, for with these the person can be asked, then the others."""
    place = {}
    for name, style in asked:
        place[name, style] = sum(one == name for one, _ in place)
    return sorted(asked, key=lambda pair: ENOUGH - 0.5 if pair[1] == REAL and place[pair] >= ENOUGH else place[pair])


def _starts(game):
    """What is still to be drawn, a list for each start of Godot: [[(the name of a picture, a style, a view)]]. Every whole view comes before the first evening."""
    its, starts = _round(game), {}
    for n, some in enumerate((VIEWS[:1], VIEWS[1:])):
        for pair in _in_turn(its["asked"]):
            for view in some:
                if _source(game, pair[0]) and not _there(game, *pair, view) and not its["never"].keys() & {_file(*pair, VIEWS[0]), _file(*pair, view)}:
                    starts.setdefault((n, pair if pair[0] == SCENE else ""), []).append((*pair, view))
    return list(starts.values())


def enough(game_dir, pairs, also=()):
    """Is there enough of these for the person: of each picture the whole view of two styles, the first one among them, and of a scene the one in `real`? One that
    cannot be drawn is waited for no longer. also: as if these were there."""
    never, able = _round(game_dir)["never"], {}
    for pair in pairs:
        if _file(*pair, VIEWS[0]) not in never:
            able.setdefault(pair[0], {})[pair[1]] = (*pair, VIEWS[0]) in also or (Path(game_dir) / MADE / _file(*pair, VIEWS[0])).is_file()
    return len(able) == len({name for name, _ in pairs}) > 0 and all(
        next(iter(there.values())) and sum(there.values()) >= min(ENOUGH, len(there)) and (name != SCENE or there.get(REAL, True)) for name, there in able.items())


def _askable(game, pairs, also=()):
    """The names of the pictures of which there is enough."""
    return {name for name in dict(pairs) if enough(game, [pair for pair in pairs if pair[0] == name], also)}


ASK = "Now the person can be asked about "


def _ask(game, names):
    return ASK + "%s. What is there lies side by side in %s. The rest is drawn on by itself, and comes onto the card." % (", ".join(sorted(names)), factory_common.typed(game / SHEET))


def go_on(game_dir, say=lambda line: print(line, flush=True)):
    """Draw what was asked for and is not there yet, one start of Godot after the other, and say each picture as it comes. Somebody may ask for more meanwhile,
    or the person takes one: then only the rest of that one is still drawn, and laid beside the star."""
    import star as its
    game, told = Path(game_dir).resolve(), set()
    while _starts(game):  # once more when it has let go: somebody may have asked for more in that moment
        with records.locked(game / AT_WORK, 1):
            while True:
                starts, pairs = _starts(game), _in_turn(_round(game)["asked"])
                if not starts:
                    break
                some = starts[0]
                sheet = _sheet(game, pairs) if len(starts) == 1 or _askable(game, pairs, some) - told else None
                for one in _draw(game, some, sheet, lambda file: say("Made: %s" % factory_common.typed(file))):
                    say("PROBLEM: %s" % one)
                lost = [one for one in some if not (game / MADE / _file(*one)).is_file()]
                if lost:  # the rest of those that stood behind it is tried again, unless nothing came at all
                    with _changing(game) as now:
                        now["never"].update({_file(*one): CANNOT for one in lost if one[:2] == lost[0][:2] or lost == some})
                with contextlib.suppress(OSError):
                    its.complete(game)
                if _askable(game, pairs) - told:
                    told |= _askable(game, pairs)
                    say(_ask(game, told))


def begin(game_dir, pairs, only=False):
    """Have these drawn by a program of its own, which outlives whoever has asked. One that is at work on this game takes them on, before what was asked for
    earlier. only: nothing else is wanted any more. Returns (is anything left to draw, is there enough to ask the person already)."""
    game = Path(game_dir).resolve()
    try:
        since = (game / ROUND).stat().st_mtime
    except OSError:
        since = 0
    with _changing(game) as its:
        names = dict(pairs)
        anew = {name for name in names for source in [_source(game, name)] if source and source.stat().st_mtime > since}  # another drawing: what it was shown in before does not count
        again = set() if only or at_work(game) else {_file(*pair, view) for pair in pairs for view in VIEWS}  # who asks once more when nobody is at it wants it tried again
        its["asked"] = [*pairs, *(one for one in its["asked"] if not only and one not in pairs and one[0] not in anew)]
        its["never"] = {name: why for name, why in its["never"].items() if name not in again and name.partition("-")[0] not in anew}
    left, ready = bool(_starts(game)), _askable(game, pairs) == set(names)
    if left and not at_work(game):
        factory_common.on_its_own([Path(__file__).resolve(), "go-on", game], game / SAID, waited_for=True)
    return left, ready


def sooner(game_dir, pair):
    """The person waits for this one, so it is drawn before the others that are not there yet."""
    with _changing(Path(game_dir).resolve()) as its:
        if pair in its["asked"]:
            its["asked"] = [pair, *(one for one in its["asked"] if one != pair)]


def follow(game_dir, names, say):
    """Hand on what the program says that draws, line by line, until the person can be asked about these pictures or nothing comes any more."""
    game, read, seen, until = Path(game_dir).resolve(), 0, False, time.monotonic() + BEGINS
    while True:
        draws = at_work(game)
        try:
            new = (game / SAID).read_bytes()[read:]
        except OSError:
            new = b""
        lines = new[:new.rfind(b"\n") + 1]
        read += len(lines)
        for line in lines.decode("utf-8", "replace").splitlines():
            say(line)
            if line.startswith(ASK) and set(names) <= set(line[len(ASK):].partition(". ")[0].split(", ")):
                return
        seen = seen or draws
        if not draws and (seen or read or not _starts(game) or time.monotonic() > until):
            return
        time.sleep(0.3)


def samples(only=()):
    """The studio's own examples, for the gallery in which a new game begins. Returns (what is wrong, in sentences, and how quickly each look runs here, in lines).
    One that fits both kinds of games is timed in both, for in three dimensions it has far more to do."""
    data, flat, deep, runs = (SAMPLE / "kite.svg").read_bytes(), [], [], ([], [])
    for style in only or [name for name in styles() if name in fits(True) + fits(False)]:
        def to(view, style=style):
            return SAMPLES / ("%s-%s.webp" % (style, view))
        if style in fits(False):
            flat += jobs(data, style, VIEWS, to, SAMPLE_WIDE, SAMPLE_MOST)
            deep += [speed.job(one) for one in scene_jobs(style, VIEWS[:1], to) if style in fits(True)]
        else:
            deep += scene_jobs(style, VIEWS, to, SAMPLE_WIDE, SAMPLE_MOST)
    wrong = draw(flat, runs=runs[0]) if flat else []
    deep = [one for one in deep if runs[0] or not one.get("timed")]  # no card has drawn the others, so there is nothing to be timed in three dimensions either
    wrong += draw(deep, (SAMPLE / "Scene.cs").read_bytes(), runs=runs[1]) if deep else []
    rows = [("%s, %s dimensions" % (styles()[speed.of(file)[1]]["name"], many), one, SCENE) for many, some in zip(("two", "three"), runs) for file, one in some]
    return wrong, speed.table(rows) or [speed.NO_CARD]


# ---------------------------------------------------------------- the star

def beside(game_dir):
    """The star above and the newest pictures of the game below, in one. Returns (the file or None, what is wrong, in sentences)."""
    game = Path(game_dir).resolve()
    above = star(game)
    if not above:
        return None, ["this game has no star: the person has taken no style yet"]
    look = [path for path in (game / ".studio/look.png",) if path.is_file()]
    walked = sorted((game / ".studio/walk").glob("*.png"), key=lambda path: path.stat().st_mtime)[-3:]
    below = (walked + look if walked and not (look and look[0].stat().st_mtime > walked[-1].stat().st_mtime + 60) else look)[:3]
    if not below:
        return None, ["there is no picture of the game yet. First: python tools/godot_run.py picture %s" % factory_common.typed(game)]
    wrong = draw([sheet_job([above, below], game / BESIDE, 640)])
    return (None if wrong else game / BESIDE), wrong


def again(game_dir, only=()):
    """Three moments of the game itself in other styles, out of its newest recording, and how quickly it runs in each of them. Returns ([the files], what is
    wrong, in sentences)."""
    import godot_run
    import models
    game = Path(game_dir).resolve()
    if not (game / "Assets/Game/Kit/Style.cs").is_file():
        return [], ["this game was begun before games had styles. First: python tools/older.py"]
    deep = is_deep(game)
    with godot_run._Work() as work:
        tape = models._recording(game, work, lambda line: None)
        if tape is None:
            return [], ["there is no recording of this game yet. First: python tools/godot_run.py picture %s --played" % factory_common.typed(game)]
        ticks = int(json.loads(tape.read_text(encoding="utf-8-sig"))["ticks"])
        at = [max(1, ticks * part // 100) for part in (30, 60, 90)]
        its, made, wrong = chosen(game) or ("toy" if deep else "book"), [], []
        for style in only or [name for name in fits(deep) if name != its]:
            files = {tick: game / MADE / ("now-%s-%d.webp" % (style, n)) for n, tick in enumerate(at, 1)}
            said, ear = [], speed.Ear()

            def hears(line, said=said, ear=ear):
                said.append(line)
                return ear.hear(line)
            wrong += ["%s: %s" % (styles()[style]["name"], one) for one in godot_run.stills(
                game, [(tape, files)], also={"STUDIO_STYLE": style}, wide=WIDE, most=MOST, hears=hears)]
            if photos.asked("\n".join(said)):
                photos.note(files[at[0]], photos.asked("\n".join(said)))
            made += [path for path in files.values() if path.is_file()]
    return made, wrong


def is_deep(game_dir):
    """Is this game in three dimensions? Its views say so."""
    return any("new Space(" in path.read_text(encoding="utf-8", errors="replace") for path in (Path(game_dir) / "Assets/Game").glob("*.cs"))


def take(game_dir, style, picture=None, answer=None):
    """The person takes this style for their game, as they have seen it (tools/star.py). Raises star.Refused."""
    import star as its
    return its.take(game_dir, style, picture, answer)


def way(game_dir):
    """How the person gets another look for a game that is there, in lines for whoever takes up their wish: what stands in the way, and what comes first."""
    import older
    import question
    game = Path(game_dir).resolve()
    its = factory_common.typed(game)
    if not (game / older.LOOKS).is_file():
        how, which = older.how_far(game)
        stops = next((q["id"] for q in question.everything().values() if q["state"] == question.OPEN and "%s %s" % (game.name, which) in q["about"]), "")
        return ["This game was begun before there were styles, and gets them with the rest of what every new game has. " + {
            "waits": "The page asks the person for their yes to that already, with %s. Point them to it" % which,
            "comes": "%s has their yes and brings them: it is the next piece to build%s" % (which, ", as soon as they have answered %s on the page" % stops if stops else ""),
            "": "python tools/older.py ask --project-dir %s --again asks them on the page. Commit what it writes with log/events.jsonl" % its}[how] + ".",
            "Your answer to their wish says that in a sentence, and that they see their own game in several looks then and choose. After that this command says what comes next."]
    deep, now = is_deep(game), chosen(game)
    lines = ["%sAnother look for the whole game is the person's own click, and no request and no ticket. So they see it first:" % (
                 "They have taken a look for it: %s. " % styles()[now]["name"] if now else ""),
             "  python tools/styles.py again %s --in %s   draws three moments of their own game in it. In the background: a minute or more for each style" % (its, "pixel"),
             "  For this game there are: %s. Without --in it draws all of them" % ", ".join(fits(deep)),
             "Then the page of the game shows them, with \"Take this one\" on each, and the click changes all that is built. Your answer to their wish says that in a sentence."]
    only = [name for name in fits(True) if name not in fits(False)]
    if not deep and only and _leaves_it_out(game):
        lines += ["This game is drawn flat, so %s cannot be laid over it. When they want one of these, as real as it gets for one, they see a scene first:" % ", ".join(only),
                  "  The designer agent, in the background, for %s: one scene in three dimensions, docs/drafts/scene.cs, and the style that they want comes first in it. It shows a moment "
                  "that is in the game already, %s/.studio/look.png, and the agent gets their words" % (its, its),
                  "  When it is drawn, python tools/whats_next.py says how they are asked about it. Their yes brings the ticket that gives the game its view in three dimensions. Its rules stay."]
    return lines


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
    p.add_argument("game_dir", nargs="?", help="with this also how quickly its looks run on this computer")
    p.add_argument("--deep", dest="deep", action="store_const", const=True, default=None)
    p.add_argument("--flat", dest="deep", action="store_const", const=False)
    p = sub.add_parser("show", help="draw the pictures of a game in several styles and views")
    p.add_argument("game_dir")
    p.add_argument("names", nargs="*", help="such as a b c, or scene (without: the newest set)")
    p.add_argument("--in", dest="only", type=words, nargs="+", default=[], metavar="STYLE", help="such as pixel,water (without: all that fit)")
    p.add_argument("--views", type=words, nargs="+", default=[], help="such as whole,near (without: all three)")
    p = sub.add_parser("go-on", help="draw what was asked for and is not there yet")
    p.add_argument("game_dir")
    p = sub.add_parser("take", help="the person's choice: the style of the whole game, as they saw it")
    p.add_argument("game_dir")
    p.add_argument("style")
    p.add_argument("picture", nargs="?", help="such as b, or scene (without: the game itself, as `again` drew it)")
    p.add_argument("--answer", metavar="Q-1a2b3c", help="the question on the page in which they chose it")
    p = sub.add_parser("beside", help="the star and the game as it is now, in one picture")
    p.add_argument("game_dir")
    p = sub.add_parser("again", help="three moments of the game itself in other styles")
    p.add_argument("game_dir")
    p.add_argument("--in", dest="only", type=words, nargs="+", default=[], metavar="STYLE")
    p = sub.add_parser("way", help="how the person gets another look for a game that is there already")
    p.add_argument("game_dir")
    p = sub.add_parser("samples", help="the studio's own examples, for whoever works on the studio")
    p.add_argument("--in", dest="only", type=words, nargs="+", default=[], metavar="STYLE")
    args = ap.parse_args(argv)
    if args.command == "list":
        game = _game(args.game_dir) if args.game_dir else None
        if args.game_dir and game is None:
            print("PROBLEM: %s is not a game of this studio (no game.json)" % args.game_dir, file=sys.stderr)
            return 1
        timed = speed.of_looks(game, [(picture, style) for picture, some in speed.read(game).items() for style in some]) or [speed.NOT_YET] if game else []
        print("\n".join(_listed(args.deep) + timed))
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
    if args.command == "way" and _game(args.game_dir):
        print("\n".join(way(_game(args.game_dir))))
        return 0
    import godot_run
    only, views = ([one for part in getattr(args, key, []) for one in part] for key in ("only", "views"))  # PowerShell makes several words of pixel,water
    for one in [*(one for one in only if one not in styles()), *(one for one in views if one not in VIEWS)]:
        ap.error("there is no %r. Styles: %s. Views: %s" % (one, ", ".join(styles()), ", ".join(VIEWS)))
    game = _game(args.game_dir) if args.command != "samples" else STUDIO
    if game is None:
        print("PROBLEM: %s is not a game of this studio (no game.json)" % args.game_dir, file=sys.stderr)
        return 1
    told = []  # how quickly the looks run here
    try:
        if args.command == "samples":
            made, (wrong, told) = [], samples(only)
        elif args.command == "beside":
            file, wrong = beside(game)
            made = [file] if file else []
        elif args.command == "again":
            made, wrong = again(game, only)
            told = speed.of_looks(game, [speed.of(file) for file in made])
        elif args.command == "go-on":
            go_on(game)
            return 0
        else:
            return _shown(Path(game).resolve(), args.names, only, views or VIEWS)
    except (godot_run.Problem, OSError) as e:
        made, wrong = [], [str(e)]
    for line in ["Made: %s" % factory_common.typed(file) for file in made] + told:
        print(line)
    for one in wrong:
        print("PROBLEM: %s" % one, file=sys.stderr)
    return 1 if wrong else 0


def _shown(game, names, only, views):
    """The command `show`: an early look at once, and what the person is to choose from by a program of its own."""
    pairs, wrong = _asked(game, names, only, views)

    def say(line):
        wrong.append(line.partition(": ")[2]) if line.startswith("PROBLEM: ") else print(line, flush=True)
    if pairs and for_them([style for _, style in pairs], views):
        if _along(only, views) and (SCENE, REAL) in pairs:
            say("Drawn along: %s. A scene is shown in it each time, so name it among the \"styles\" of the question too." % REAL)
        (left, ready), names = begin(game, pairs), dict(pairs)
        if left and not ready:
            follow(game, names, say)
        else:
            say(_ask(game, names) if left else ASK + "%s. All of it is there, side by side in %s" % (", ".join(sorted(names)), factory_common.typed(game / SHEET)))
    elif pairs:
        made, wrong = show(game, names, only, views, lambda file: say("Made: %s" % factory_common.typed(file)))
        if made:
            say("Look at all of them in one: %s" % factory_common.typed(game / SHEET))
    for line in speed.of_looks(game, pairs):  # what is known by now: the looks that are still to be drawn are timed behind their pictures
        print(line)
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
