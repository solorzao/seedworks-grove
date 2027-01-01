"""How quickly each look of a game runs on this very computer, for whoever chooses one. Measured where its pictures are drawn, and never guessed.

Controls: none of its own. Principles: P5 (everything leaves evidence), P6 (the person decides: this only tells them).

tools/styles.py draws a game in its styles. Behind the pictures it gives tools/godot_styles.cs one job more for each style (`jobs`): the same view runs for a
second in a usual window, and nothing waits for the screen. That happens only where a graphics card draws, and the second begins when the card has made ready all
that the look needs: the first pictures of a look can take it a hundred times as long as the later ones. An `Ear` hears what comes of it and adds what other
programs took of the computer meanwhile, for by that and by the card a time counts or does not: the rule is the one of tools/pulse.py. `keep` lays it beside the
pictures, .studio/styles/speed.json in the game, by picture and style:

  {"scene": {"real": {"fps": 14.2, "window": [1920, 1080], "card": "...", "real_card": true, "computer": "...", "others": 3, "at": "2027-01-01T18:00:00Z"}}}

`busy` stands there too when others took so much that the time counts for nothing, and `early` when the card was not ready in all the time that a look may take.
`after` is how many seconds it needed until then. `known` finds what counts for a picture in a style, `said` has the words for the person, and `table` the same in
lines for an agent. From how many pictures a second on a look is smooth stands in catalog/pulse.json ("looks"), with the reason.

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
WINDOW = 1920  # points from left to right of a usual window
LONGEST, PATIENT = 6, 20  # seconds that a look may take. Behind its pictures it takes one and a half, for the card has made ready then what it needs. And for the studio's own examples
TIMES, BEGINS, ENDS = "@ times ", "@ begins ", "@ timed "  # what godot_styles.cs says: the seconds that all of it may take, and around each second that may be the one that counts
SCENE, GAME = BUILT = ("scene", "now")  # a scene, and the game itself. Every other picture is a drawing
WHOLE = "whole"  # the view that is timed
NO_CARD = "How quickly the looks run, nobody can say here: no graphics card draws, and the processor says nothing about one."
NOT_YET = "How quickly the looks of this game run on this computer is not known: `show` measures it behind the pictures, where a graphics card draws."


def job(whole, longest=LONGEST):
    """The order to time a look: that for its whole view, in a usual window. No picture comes of it."""
    return dict(whole, timed=longest, wide=WINDOW)


def jobs(pictures, longest=LONGEST):
    """Behind these pictures: one for each style whose whole view is among them. One drawing says it for the others in that style, see `known`."""
    whole = {}
    for one in pictures:
        if not one.get("timed") and Path(one["to"]).stem.endswith("-" + WHOLE):
            whole.setdefault(of(one["to"])[1], one)
    return [job(one, longest) for one in whole.values()]


def of(file):
    """(the picture, its style) that the file of a view shows: b-water-whole.webp. The studio's own example, water-whole.webp, has no name of a picture."""
    *picture, style, _ = Path(file).stem.split("-")
    return "-".join(picture), style


class Ear:
    """Hears what Godot says while it times, and lays each time beside its pictures at once. Or into the list `into`, as (the file of the whole view, the time): so
    the studio's own examples are timed, for which there is more time, and it is said who worked meanwhile."""

    def __init__(self, into=None):
        self.into, self.longest, self._program, self._began = into, LONGEST if into is None else PATIENT, None, None
        self.lasts = 0  # the seconds that all of it may take, when the pictures are there

    def hear(self, line):
        if line.startswith(TIMES):
            self.lasts = int(line[len(TIMES):])
        elif line.startswith(BEGINS):  # also once more, when the card was not ready yet
            self._program = int(line[len(BEGINS):])
            self._began = pulse._clock(self._program)
        elif line.startswith(ENDS):
            ended = pulse._clock(self._program)
            try:
                its = json.loads(line[len(ENDS):])
                file = Path(its.pop("to"))
            except (ValueError, KeyError, TypeError):
                return  # a line that is cut off
            early = {} if its.pop("ready", True) else {"early": True}
            one = {**its, "real_card": True, "at": fc._now(), **early, **pulse.beside(self._began, ended, brief=True)}
            if self.into is not None:
                self.into.append((file, {**one, "busiest": pulse.busiest(self._began, ended)}))
            else:
                with contextlib.suppress(OSError):  # the pictures are what somebody waits for
                    keep(file, one)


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
    """Does this say how quickly a look runs? The rule of a game's own measurings: a real card, and a computer that did little else. And the card was ready for it."""
    return pulse._tells(measured) and not measured.get("early") and pulse._number(measured.get("fps")) is not None


def known(its, picture, style):
    """The measuring that counts for a picture in a style, or None. its: what `read` gives. A drawing costs what every other one costs in the same style, one
    picture and what the style lays over it. So each style is timed with one of them, and that holds for all."""
    return next(filter(_counts, _of(its, picture, style)), None)


def _of(its, picture, style):
    """All that was measured of a picture in a style: itself first, and of a drawing then the others in that style, the newest first."""
    mine = [its[picture][style]] if style in its.get(picture, {}) else []
    others = [] if picture in BUILT else [some[style] for name, some in its.items() if style in some and name not in (*BUILT, picture)]
    return mine + sorted(others, key=lambda one: str(one.get("at")), reverse=True)


def once_more(game_dir, views):
    """Those of these views (the name of a picture, a style, a view) whose look was timed here and it did not count, each once, as its whole view: when the rest of
    its pictures is drawn, there may be more room. One that stands among them whole is timed anyway."""
    its, whole, found = read(game_dir), {one[:2] for one in views if one[2] == WHOLE}, {}
    for picture, style, _ in views:
        if _of(its, picture, style) and not known(its, picture, style) and (picture, style) not in whole:
            found.setdefault((picture if picture in BUILT else "", style), (picture, style, WHOLE))
    return list(found.values())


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


def looks(game_dir, pairs):
    """{(picture, style): {"fps", "tone", "says"}} of these, as far as it is known."""
    its = read(game_dir)
    found = {pair: said(known(its, *pair), pair[0]) for pair in pairs}
    return {pair: one for pair, one in found.items() if one}


def in_words(game_dir, picture, styles):
    """How one picture runs here in these styles, for whoever suggests one of them, "" when nothing is known."""
    runs = looks(game_dir, [(picture, style) for style in styles])
    said = ["%s %s" % (style, {"good": "runs smoothly", "fair": "may stutter"}.get(one["tone"], "is too much (about %d pictures a second)" % max(1, round(one["fps"])))) for (_, style), one in runs.items()]
    return "On this computer %s" % ", ".join(said) if said else ""


def table(rows):
    """What was measured, in lines: how many pictures a second, and what it comes to. rows: [(the name of a look, its measuring, of which picture it is)]."""
    if not rows:
        return []
    of_all, wide = rows[-1][1], max(len(name) for name, _, _ in rows)
    lines = ["How quickly each look runs on this computer, in a window of %s. It is drawn by %s:" % (" x ".join(map(str, of_all.get("window") or ())), of_all.get("card") or "a card without a name")]
    for name, measured, picture in rows:
        its, after = said(measured, picture), pulse._number(measured.get("after")) or 0
        why = "the card was still making ready what it needs for it" if measured.get("early") else "other programs took %s %% of the processor meanwhile" % measured.get("others")
        more = [words for words, told in (("the card needed %.1f seconds to get ready" % after, after > 1), ("who worked meanwhile: %s" % measured.get("busiest"), measured.get("busiest"))) if told]
        lines.append("  %-*s  %6.1f pictures a second  %s%s" % (wide, name, pulse._number(measured.get("fps")) or 0, its["says"].partition(":")[0] if its else
                                                               "It does not count: " + why, " (%s)" % "; ".join(more) if more else ""))
    return lines


def of_looks(game_dir, pairs):
    """The same of a game's own pictures, each (the picture, its style), as far as something was measured: a line for each style, and not for each drawing."""
    its, rows = read(game_dir), {}
    for picture, style in pairs:
        measured = known(its, picture, style) or next(iter(_of(its, picture, style)), None)
        if measured:
            rows.setdefault((style, picture if picture in BUILT else ""), (style + (", the game itself" if picture == GAME else ""), measured, picture))
    return table(list(rows.values()))
