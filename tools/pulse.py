#!/usr/bin/env python3
"""How a game runs: how fast, how much of the computer it takes, and how much room on the disk. Measured, and never guessed.

Controls: none of its own. Principles: P5 (everything leaves evidence). docs/plans/2027-01-01-how-a-game-runs.md holds the names.

`read(file)` puts what Assets/Game/Pulse.cs has written together into one measuring, or gives None when nothing in it counts.
`keep(game_dir, measured, by)` adds one to the record, .studio/pulse.jsonl of the game, with the disk and the piece that came last.
`card(game_dir)` is what the page shows, and never raises:
  sentence  what it comes to, for the person. tone: "good", "fair", "poor", or "" when nobody knows how fast it is
  numbers   {"fps", "cpu", "gpu", "memory", "disk"}, each {"value", "word", "tone"}. value is null when it was not measured here
  from      the measuring that fps, cpu, gpu and memory come from: "play", "studio", or "" when none on this computer can say it
  play      the newest measuring while a person played, as a line of the record, or null. studio: the newest by the studio, or null
  piece     {"id", "name"} of the piece that the newest measuring by the studio was for, or null
  trend     {"fps", "cpu", "gpu", "memory", "draws", "triangles", "disk"}: each [{"piece", "name", "at", "value"}], a point for each piece, oldest first
  heavier   [{"number", "was", "now", "piece", "name", "at"}]: with which piece something became much heavier, the newest first
  beyond    [{"number", "now", "may"}]: what is more than the game may take
  worst     the slowest moment of the measuring in `from`: {"tick", "fps", "where", "draws"}, or null
  disk      {"game", "pictures", "sounds", "words", "code", "rest", "work", "program"} in megabytes. computer: {"name", "card", "real_card"}

Python stdlib only.
"""
import contextlib
import json
import math
import os
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import records  # noqa: E402

RECORD = ".studio/pulse.jsonl"
KEPT = 200  # measurings
BUSY = 25  # percent of the processor that others took meanwhile. From there on times are kept and not compared
MIDDLE = ("cpu_ms", "gpu_ms", "rules_ms", "cpu", "gpu", "garbage")  # of these the middle second counts
MOST = ("memory", "graphics", "draws", "triangles", "nodes")  # and of these the most there was for two seconds on end
SCREEN = 60  # pictures a second. A measuring that does not wait for the screen draws more of them, and its share of the computer is told for so many
STEADY = {"draws": 100, "triangles": 100_000, "graphics": 100, "disk": 20}  # the same on every computer. Grown by half, and by so much at least, is heavier
TREND = ("fps", "cpu", "gpu", "memory", "draws", "triangles", "disk")
MB = 1_000_000
KINDS = {"pictures": ".png .jpg .jpeg .webp .svg .bmp .tga .exr .hdr .glb .gltf .obj .fbx .blend .gdshader .gdshaderinc".split(),
         "sounds": ".wav .ogg .mp3 .ogv".split(), "words": ".txt .md .json .jsonl .ttf .otf .woff .woff2 .csv .po".split(), "code": ".cs .gd .csproj".split()}
KIND_OF = {ending: kind for kind, endings in KINDS.items() for ending in endings}
WORK = {".godot", ".studio", "bin", "obj", "__pycache__"}  # what lies around and grows, and is no part of the game


def _lines(file):
    """The lines of JSON in a file that are whole. One that is just being written is not yet one."""
    found = []
    try:
        for line in Path(file).read_bytes().splitlines():
            with contextlib.suppress(ValueError):
                one = json.loads(line)
                if isinstance(one, dict):
                    found.append(one)
    except OSError:
        pass
    return found


def _number(value):
    return value if type(value) in (int, float) and math.isfinite(value) else None


def _round(value):
    return None if value is None else round(value) if abs(value) >= 100 else round(value, 1)


def read(file):
    """What a game has written of itself as one measuring, or None when no second in it counts."""
    lines = _lines(file)
    first = next((line for line in reversed(lines) if "pulse" in line), {})
    rows = [line for line in lines if "pulse" not in line and not line.get("idle") and _number(line.get("fps"))]
    rows = rows[1:] if len(rows) > 5 else rows  # in its first second a game still loads
    if not rows:
        return None

    def of(name):
        return [row[name] for row in rows if _number(row.get(name)) is not None]
    fps, slow = statistics.fmean(of("fps")), sorted(of("slow"), reverse=True)
    made = {"computer": str(first.get("computer") or ""), "cores": _number(first.get("cores")), "card": str(first.get("card") or ""), "real_card": first.get("real_card") is True,
            "window": first.get("window"), "sync": first.get("sync") is not False, "seconds": len(rows), "fps": _round(fps), "low": None}
    if slow:  # a second tells of its longest frame alone: so this is the hundredth part of all frames, and at most that of every second second
        nth = min(math.ceil(sum(of("fps")) / 100), (len(slow) + 1) // 2)
        made["low"] = _round(min(fps, 1000 / slow[max(1, nth) - 1])) if slow[max(1, nth) - 1] > 0 else None
    for name in MIDDLE:
        made[name] = statistics.median(of(name)) if of(name) else None
    if not made["sync"] and fps > SCREEN:
        made.update({name: made[name] * SCREEN / fps for name in ("cpu", "gpu", "garbage") if made[name] is not None})
    for name in MIDDLE:
        made[name] = None if made[name] is None else round(made[name], 2 if name.endswith("_ms") else 1)
    for name in MOST:
        its = of(name)
        made[name] = _round(max(map(min, its, its[1:])) if len(its) > 1 else its[0] if its else None)
    made["opened"] = _round(_number(first.get("opened")))
    worst = min(rows, key=lambda row: (row["fps"], -(_number(row.get("slow")) or 0)))
    made["worst"] = {name: worst[name] for name in ("tick", "fps", "where", "draws") if worst.get(name) is not None}
    return made


def weigh(game_dir):
    """What lies on the disk, in megabytes: the game's own files by kind, what the studio works with, and the finished program when there is one."""
    game, sizes, work = Path(game_dir).resolve(), dict.fromkeys((*KINDS, "rest"), 0), 0
    folders = [(str(game), False)]
    copies = game.parent / ".worktrees"
    with contextlib.suppress(OSError):
        folders += [(one.path, True) for one in os.scandir(copies) if one.name.startswith(game.name + "-T-")]
    while folders:
        folder, aside = folders.pop()
        with contextlib.suppress(OSError), os.scandir(folder) as there:
            for one in there:
                with contextlib.suppress(OSError):
                    if one.is_dir(follow_symlinks=False):
                        folders.append((one.path, aside or one.name in WORK))
                    elif one.is_file(follow_symlinks=False):
                        size = one.stat(follow_symlinks=False).st_size
                        if aside:
                            work += size
                        else:
                            sizes[KIND_OF.get(os.path.splitext(one.name)[1].lower(), "rest")] += size
    made = {"game": sum(sizes.values()), **sizes, "work": work, "program": _program(game)}
    return {name: round(size / MB, 1) for name, size in made.items() if size is not None}


def _program(game):
    """The bytes of the newest finished program of this game (tools/program.py), None while there is none."""
    import re
    try:
        its = re.compile(re.escape(fc.game_slug(game)) + r"-\d{4}-\d\d-\d\d[a-z]*-(?:windows|mac|linux)\.zip")
        found = [file.stat() for file in (fc.studio_root() / "programs").iterdir() if its.fullmatch(file.name)]
        return max(found, key=lambda its: its.st_mtime).st_size if found else None
    except (OSError, TypeError):
        return None


def all_of(game_dir):
    """The record of a game: every measuring, the newest last."""
    return [line for line in _lines(Path(game_dir) / RECORD) if line.get("by") in ("play", "studio") and isinstance(line.get("disk"), dict)]


def _last_piece(game_dir):
    """The ticket that came into the game last, or None."""
    slug = fc.game_slug(Path(game_dir).resolve())
    return next((e.get("ticket") for e in reversed(fc.read_log(tool_calls=False, quietly=True)[0]) if e.get("type") == "ticket.landed" and e.get("project") == slug), None)


def keep(game_dir, measured, by, piece=None):
    """Add a measuring to the record of a game, with the time, the piece and the disk, and say so in the log. Returns the line."""
    game = Path(game_dir).resolve()
    line = {"at": fc._now(), "by": by, "piece": piece or _last_piece(game), **measured, "disk": weigh(game)}
    file = game / RECORD
    file.parent.mkdir(exist_ok=True)
    with records.locked(file):
        kept = [*_lines(file), line][-KEPT:]
        records.write_atomic(file, "".join(json.dumps(one, ensure_ascii=False) + "\n" for one in kept).encode("utf-8"))
    fc.emit("pulse.measured", "measured how the game runs, " + ("while somebody played" if by == "play" else "by the studio"), project=fc.game_slug(game), ticket=line["piece"],
            data={name: line[name] for name in ("by", "fps", "low", "cpu", "gpu", "memory", "draws", "triangles", "real_card", "busy") if name in line} | {"disk": line["disk"]["game"]})
    return line


def _value(line, number):
    """A number of a line for the trend, None where it does not count: times of a busy computer, or of one without a graphics card."""
    if number == "disk":
        return _number(line["disk"].get("game"))
    return _number(line.get(number)) if number in STEADY or number == "memory" or _tells(line) else None


def _tells(line):
    """Does this measuring say how fast the game is on a computer that somebody plays on?"""
    return line.get("real_card") is True and not line.get("busy")


def _names(game_dir):
    """{ticket: its title}: by that the person knows a piece."""
    found = {}
    for file in Path(game_dir).glob("tickets/T-*.md"):
        with contextlib.suppress(OSError, ValueError):
            pairs = dict(records.front_matter_pairs(records.read_text(file)))
            found[file.stem] = str(pairs.get("title") or "")
    return found


def _by_piece(lines):
    """The last measuring by the studio of each piece, the oldest first. What a person's play shows depends on where they went."""
    found = {}
    for line in lines:
        if line["by"] == "studio":
            found.pop(line.get("piece"), None)
            found[line.get("piece")] = line
    return list(found.values())


def grown(lines, names=None):
    """With which piece a steady number became heavier: by half or more, and by enough to matter. The newest first."""
    its, found = _by_piece(lines), []
    for was, now in zip(its, its[1:]):
        for number, least in STEADY.items():
            one, other = _value(was, number), _value(now, number)
            if one is not None and other is not None and other >= 1.5 * one and other - one >= least:
                found.insert(0, {"number": number, "was": one, "now": other, "piece": now.get("piece"), "name": (names or {}).get(now.get("piece"), ""), "at": now.get("at", "")})
    return found


def beyond(game_dir, line):
    """What in this measuring is more than the game may take, [{"number", "now", "may"}]."""
    return []


# number: (up to here it is good, and up to here fair), and the word for each
WORDS = {"cpu": ((35, 70), ("little", "a good part", "nearly all")), "gpu": ((60, 90), ("little", "a good part", "nearly all")),
         "memory": ((2000, 4000), ("little", "a good part", "much")), "disk": ((1000, 4000), ("little", "a good part", "much"))}
TONES = ("good", "fair", "poor")


def _said(number, value):
    if value is None:
        return {"value": None, "word": "not measured here", "tone": ""}
    if number == "fps":
        one = 0 if value >= 55 else 1 if value >= 30 else 2
        return {"value": value, "word": ("smooth", "a little slow", "slow")[one], "tone": TONES[one]}
    (good, fair), words = WORDS[number]
    one = 0 if value <= good else 1 if value <= fair else 2
    return {"value": value, "word": words[one], "tone": TONES[one]}


def _sentence(line, newest, too_much):
    """(what it comes to, its tone). line: the measuring that says how fast it is, or None. newest: the last one at all."""
    if not newest:
        return "Nobody has measured this game yet. The studio does it when the next piece comes into the game.", ""
    if not line:
        if newest.get("real_card") is True:
            return "This computer was busy with other work when the game was measured, so nobody can say yet how fast it runs.", ""
        return "This computer has no graphics card of its own, so nobody can say here how fast the game runs. How much it draws and how much room it takes is measured.", ""
    fps, low, worst = line["fps"], line.get("low") or line["fps"], line.get("worst") or {}
    place = " It was slowest here: %s." % worst["where"] if worst.get("where") else ""
    if fps < 30:
        return "Too slow on this computer." + place, "poor"
    if fps < 55:
        return "A little slow on this computer." + place, "fair"
    if too_much:
        return "Runs smoothly on this computer, but it takes more than it should.", "fair"
    if low < 30:
        return "Runs smoothly on this computer, but it stutters now and then." + place, "fair"
    spare = max(line.get("cpu_ms") or 0, line.get("gpu_ms") or 0) <= 1000 / SCREEN / 2
    return "Runs smoothly on this computer" + (", with room to spare." if spare else "."), "good"


def card(game_dir):
    """What the page shows of how a game runs: see the head of this file. Never raises."""
    lines = all_of(game_dir)
    names = _names(game_dir) if lines else {}
    play, studio = (next((line for line in reversed(lines) if line["by"] == by), None) for by in ("play", "studio"))
    newest = lines[-1] if lines else None
    tells = [line for line in (play, studio) if line and _tells(line) and _number(line.get("fps"))]
    line = max(tells, key=lambda one: lines.index(one), default=None)
    if len(tells) == 2 and play.get("piece") == studio.get("piece"):  # of the same game, what somebody has felt goes before what the studio has found out
        line = play
    too_much = beyond(game_dir, newest) if newest else []
    sentence, tone = _sentence(line, newest, too_much)
    disk = newest and newest["disk"]
    memory = _number((line or newest or {}).get("memory"))
    its = _by_piece(lines)
    return {
        "sentence": sentence, "tone": tone, "from": line["by"] if line else "", "play": play, "studio": studio,
        "numbers": {**{name: _said(name, _number(line.get(name)) if line else None) for name in ("fps", "cpu", "gpu")}, "memory": _said("memory", memory),
                    "disk": _said("disk", _number((disk or {}).get("program", (disk or {}).get("game"))))},
        "piece": {"id": studio["piece"], "name": names.get(studio["piece"], "")} if studio and studio.get("piece") else None,
        "trend": {number: [{"piece": one.get("piece"), "name": names.get(one.get("piece"), ""), "at": one.get("at", ""), "value": _value(one, number)}
                           for one in its if _value(one, number) is not None] for number in TREND},
        "heavier": grown(lines, names), "beyond": too_much, "worst": (line or {}).get("worst") or None, "disk": disk,
        "computer": {"name": newest.get("computer", ""), "card": newest.get("card", ""), "real_card": newest.get("real_card") is True} if newest else None}
