"""How quickly each look of a game runs on this very computer, for whoever chooses one. Measured where its pictures are drawn, and never guessed.

Controls: none of its own. Principles: P5 (everything leaves evidence), P6 (the person decides: this only tells them).

tools/styles.py draws a game in its styles. Behind the pictures it gives tools/godot_styles.cs one job more for each style (`jobs`): the same view runs for a
second in a usual window, and nothing waits for the screen. That happens only where a graphics card draws. An `Ear` hears what comes of it and adds what other
programs took of the computer meanwhile, for by that and by the card a time counts or does not: the rule is the one of tools/pulse.py. `keep` lays it beside the
pictures, .studio/styles/speed.json in the game, by picture and style:

  {"scene": {"real": {"fps": 14.2, "window": [1920, 1080], "card": "...", "real_card": true, "computer": "...", "others": 3, "at": "2027-01-01T18:00:00Z"}}}

`busy` stands there too when others took so much that the time counts for nothing. `known` finds what counts for a picture in a style, `said` has the words for the
person, and `table` the same in lines for an agent. From how many pictures a second on a look is smooth stands in catalog/pulse.json ("looks"), with the reason.

Python stdlib only.
"""
import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import pulse  # noqa: E402
import records  # noqa: E402
import weight  # noqa: E402

NAME = "speed.json"
FILE = ".studio/styles/" + NAME
WINDOW, LONGEST = 1920, 2  # points from left to right of a usual window, and the seconds that a look may take
TIMES, BEGINS, ENDS = "@ times ", "@ begins", "@ timed "  # what godot_styles.cs says: so many are timed, and around the second that counts
SCENE, GAME = BUILT = ("scene", "now")  # a scene, and the game itself. Every other picture is a drawing
NO_CARD = "How quickly the looks run, nobody can say here: no graphics card draws, and the processor says nothing about one."


def job(whole):
    """The order to time a look: that for its whole view, in a usual window. No picture comes of it."""
    return dict(whole, timed=True, wide=WINDOW)


def jobs(pictures):
    """Behind these pictures: one for each style whose whole view is among them. One drawing says it for the others in that style, see `known`."""
    whole = {}
    for one in pictures:
        if not one.get("timed") and Path(one["to"]).stem.endswith("-whole"):
            whole.setdefault(of(one["to"])[1], one)
    return [job(one) for one in whole.values()]


def of(file):
    """(the picture, its style) that the file of a view shows: b-water-whole.webp. The studio's own example, water-whole.webp, has no name of a picture."""
    *picture, style, _ = Path(file).stem.split("-")
    return "-".join(picture), style


class Ear:
    """Hears what Godot says while it times, and lays each time beside its pictures at once. Or into the list `into`, as (the file of the whole view, the time)."""

    def __init__(self, into=None):
        self.into, self.lasts, self._began = into, 0, None  # lasts: the seconds that all of it may take, when the pictures are there

    def hear(self, line):
        if line.startswith(TIMES):
            self.lasts = LONGEST * int(line[len(TIMES):])
        elif line == BEGINS:
            self._began = pulse._clock()
        elif line.startswith(ENDS):
            ended = pulse._clock()
            try:
                its = json.loads(line[len(ENDS):])
                file, own = Path(its.pop("to")), pulse._number(its.pop("cpu", None))
            except (ValueError, KeyError, TypeError):
                return  # a line that is cut off
            one = (file, {**its, "real_card": True, "at": fc._now(), **pulse.beside(self._began, ended, [] if own is None else [own])})
            if self.into is not None:
                self.into.append(one)
            else:
                with contextlib.suppress(OSError):  # the pictures are what somebody waits for
                    keep(*one)


def read(game_dir):
    """{picture: {style: its measuring}}: all that was measured of a game's looks here, also what does not count."""
    return _read(Path(game_dir) / FILE)


def _read(file):
    its = records.read_json(file)[0]
    return {picture: {style: one for style, one in some.items() if isinstance(one, dict)} for picture, some in its.items() if isinstance(some, dict)} if isinstance(its, dict) else {}


def keep(picture, measured):
    """Lay this beside the picture that was timed, in place of an older one of the same picture and style."""
    file, (name, style) = Path(picture).with_name(NAME), of(picture)
    with records.locked(file):
        its = _read(file)
        its.setdefault(name, {})[style] = measured
        records.write_atomic(file, (json.dumps(its, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))


def _counts(measured):
    """Does this say how quickly a look runs? The rule of a game's own measurings: a real card, and a computer that did little else."""
    return pulse._tells(measured) and pulse._number(measured.get("fps")) is not None


def known(game_dir, picture, style):
    """The measuring that counts for a picture in a style, or None. A drawing costs what every other one costs in the same style, one picture and what the
    style lays over it. So each style is timed with one of them, and that holds for all."""
    its = read(game_dir)
    mine = its.get(picture, {}).get(style)
    if mine and _counts(mine):
        return mine
    others = [some[style] for name, some in its.items() if style in some and not {name, picture} & set(BUILT)]
    return max(filter(_counts, others), key=lambda one: str(one.get("at")), default=None)


def said(measured, picture=SCENE):
    """{"fps", "tone", "says"}: what it comes to, in words for the person, or None when nothing was measured that counts. A whole game has more to do than
    the scene or the drawing by which its look is chosen, so these have to be quicker than the game itself."""
    if not measured or not _counts(measured):
        return None
    fps, may = measured["fps"], weight.limits()["looks"]["game" if picture == GAME else "scene"]
    if fps >= may["smooth"]:
        tone, says = "good", "Runs smoothly on this computer"
    elif fps >= may["stutters"]:
        tone, says = "fair", "May stutter on this computer"
    else:
        many = max(1, round(fps))
        tone, says = "poor", "Too much for this computer: about %d picture%s a second" % (many, "" if many == 1 else "s")
    return {"fps": fps, "tone": tone, "says": says}


def table(rows, picture=SCENE):
    """What was measured, in lines: how many pictures a second, and what it comes to. rows: [(the name of a look, its measuring)]."""
    if not rows:
        return []
    of_all, wide = rows[-1][1], max(len(name) for name, _ in rows)
    lines = ["How quickly each look runs on this computer, in a window of %s. It is drawn by %s:" % (" x ".join(map(str, of_all.get("window") or ())), of_all.get("card") or "a card without a name")]
    for name, measured in rows:
        its = said(measured, picture)
        lines.append("  %-*s  %6.1f pictures a second  %s" % (wide, name, pulse._number(measured.get("fps")) or 0, its["says"].partition(":")[0] if its else
                                                             "It does not count: other programs took %s %% of the processor meanwhile" % measured.get("others")))
    return lines


def of_looks(game_dir, looks):
    """The same of a game's own pictures, each (the picture, its style), as far as something is known: a line for each style, and not for each picture."""
    its, rows = read(game_dir), {}
    for picture, style in looks:
        measured = known(game_dir, picture, style) or its.get(picture, {}).get(style)
        if measured and (style not in rows or picture in BUILT):  # in three dimensions a look has far more to do
            rows[style] = measured
    return table(list(rows.items()), GAME if any(picture == GAME for picture, _ in looks) else SCENE)
