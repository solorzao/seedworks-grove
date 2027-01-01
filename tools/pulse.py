#!/usr/bin/env python3
"""How a game runs: how fast, how much of the computer it takes, and how much room on the disk. Measured, and never guessed.

  python tools/pulse.py take <game> [--seconds 20] [--piece T-0012] [--grows]
                                                                      lets its walk or its stand-in play, and measures where it has most to do
  python tools/pulse.py show <game>                                   the newest numbers, and what has become heavier since when
  python tools/pulse.py ready <game> --into <folder>                  the first step of `take`, which calls it. Nobody needs it by hand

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
  grows     what it needs more of with every minute one plays (tools/growth.py), or null while nobody can say it: {"memory": MB, "piles": nodes that stay and
            nobody needs, "minutes" of play, "by", "much": is it more than it may be, "sure": is that so beyond doubt, so that the studio mends it}
  worst     the slowest moment of the measuring in `from`: {"tick", "fps", "where", "draws"}, or null
  for       what the person wants it to run well on: "laptop", "computer" or "gaming" (tools/weight.py)
  disk      {"game", "pictures", "sounds", "words", "code", "rest", "work", "program"} in megabytes. computer: {"name", "card", "real_card"}

`after(game_dir, piece)` begins a measuring behind a landing, and a landing neither waits for it nor fails for it. What it said lies in .studio/pulse/said.txt.

A measuring goes in two steps. The first builds the game, lets its rules play the longest walk of tests/walks/, or without one the stand-in, and goes through
that recording quickly to find where most is drawn. It steps back behind all else on the computer. The second plays the recording in real time there, as
somebody would see it and without waiting for the screen. That one steps back behind nothing, or it would measure the others. It waits while a person plays
a game, and gives way when one begins to. The recording lies in .studio/pulse/studio.json, and the `tick` of its slowest moment is one of it.

With --grows, and now and then after a landing (`time_to_look`), the first step also plays the whole recording over and over, as somebody does who begins anew each
time. Nothing is drawn meanwhile, so many minutes of play take few. What the game has more of from round to round it never lets go of: tools/growth.py.

Python stdlib only.
"""
import argparse
import contextlib
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import growth  # noqa: E402
import records  # noqa: E402
import weight  # noqa: E402

RECORD = ".studio/pulse.jsonl"
FOLDER = ".studio/pulse"
TAPE, SAID = FOLDER + "/studio.json", FOLDER + "/said.txt"
SCRIPT, OLDER = (Path(__file__).resolve().parent / name for name in ("godot_pulse.gd", "godot_pulse.cs"))
ITS_OWN, LAID = "Assets/Game/Pulse.cs", "Assets/Game/StudioPulse.cs"
LOOKS = 120  # moments at which one looks how much is drawn, over the whole recording
LOOKING = 600  # seconds at most for that. A graphics card needs a few, and the processor alone may need minutes
BEFORE = 8  # seconds that go before the heaviest moment
WAITS = 3 * 3600  # seconds at most until it is its turn, and until nobody plays any more
KEPT = 200  # measurings
ROUNDS, GOES_ON = 12, 12  # the recording is played over and over at least so often, and for so many minutes of play
AT_MOST = 300  # seconds by the clock for that. A small game needs half a minute
PIECES = 5  # so many of them come into a game until it is time for that again
BUSY = 25  # percent of the processor that others took meanwhile. From there on times are kept and not compared
MIDDLE = ("cpu_ms", "gpu_ms", "rules_ms", "cpu", "gpu", "garbage")  # of these the middle second counts
MOST = ("memory", "graphics", "draws", "triangles", "nodes")  # and of these the most there was for two seconds on end
SCREEN = 60  # pictures a second. A measuring that does not wait for the screen draws more of them, and its share of the computer is told for so many
STEADY = ("draws", "triangles", "graphics", "disk")  # the same on every computer. Grown by half, and by what `matters` in catalog/pulse.json says, is heavier
TREND = ("fps", "cpu", "gpu", "memory", "draws", "triangles", "disk")
MB = 1_000_000
KINDS = {"pictures": ".png .jpg .jpeg .webp .svg .bmp .tga .exr .hdr .glb .gltf .obj .fbx .blend .gdshader .gdshaderinc".split(),
         "sounds": ".wav .ogg .mp3 .ogv".split(), "words": ".txt .md .json .jsonl .ttf .otf .woff .woff2 .csv .po".split(), "code": ".cs .gd .csproj".split()}
KIND_OF = {ending: kind for kind, endings in KINDS.items() for ending in endings}
WORK = {".godot", ".studio", "bin", "obj", "__pycache__"}  # what lies around and grows, and is no part of the game


def its_own_share(file):
    """What the game took of the processor in each second of such a file."""
    return [line["cpu"] for line in _lines(file) if _number(line.get("cpu")) is not None]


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


def read(file, since=None):
    """What a game has written of itself as one measuring, or None when no second in it counts. since: only what came after this tick."""
    lines = _lines(file)
    first = next((line for line in reversed(lines) if "pulse" in line), {})
    rows = [line for line in lines if "pulse" not in line and not line.get("idle") and _number(line.get("fps")) and (since is None or (_number(line.get("tick")) or 0) > since)]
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
    grows = growth.of_seconds(rows, made["real_card"], *_least())
    return {**made, **({"grows": grows} if grows else {})}


def _least():
    """So many MB and so many nodes at least have to come on top before anybody says that a game grows."""
    matters = weight.limits()["matters"]
    return [matters[what] for what in weight.GROWTH]


def time_to_look(lines, kind):
    """Is it time to play the recording over and over? It costs minutes. So: when nobody has done it yet, when it grew too much the last time or while
    somebody played since, and when PIECES have come into the game since."""
    last = next((n for n in reversed(range(len(lines))) if lines[n]["by"] == "studio" and isinstance(lines[n].get("grows"), dict)), None)
    return last is None or any(weight.grows(line, kind) for line in lines[last:]) or len({line.get("piece") for line in lines[last + 1:] if line["by"] == "studio"}) >= PIECES - 1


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
            data={name: line[name] for name in ("by", "fps", "low", "cpu", "gpu", "memory", "draws", "triangles", "real_card", "busy", "grows") if name in line} | {"disk": line["disk"]["game"]})
    if by == "studio":
        weight.look(game)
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
    """With which piece a steady number became heavier: by half or more, and by enough to matter. The newest first.
    A measuring that could not say a number is passed over."""
    found, before = [], {}
    for now in _by_piece(lines):
        for number in STEADY:
            one, other = before.get(number), _value(now, number)
            if other is None:
                continue
            before[number] = other
            if one is not None and other >= 1.5 * one and other - one >= weight.matter(number, {} if number == "disk" else now):  # the trend shows the game's own files
                found.insert(0, {"number": number, "was": one, "now": other, "piece": now.get("piece"), "name": (names or {}).get(now.get("piece"), ""),
                                 "at": now.get("at", "")})
    return found


def beyond(game_dir, lines):
    """What is more than the game may take (tools/weight.py), [{"number", "now", "may"}]."""
    return [{"number": one["what"], "now": one["now"], "may": one["may"]} for one in weight.too_heavy(lines, weight.kind_of(game_dir))]


def _growth(lines, kind):
    """(the measuring that says whether the game needs more with every minute, what the card says of that), (None, None) while nobody can say it.
    What makes it too heavy goes before what was measured last."""
    found = next((one["grows"] for one in weight.too_heavy(lines, kind) if one["what"] in weight.GROWTH), None)
    line = next((line for line in reversed(lines) if weight.grows(line, kind) is not None and (not found or line["grows"] == found)), None)
    if not line:
        return None, None
    its = line["grows"]
    return line, {"memory": its["memory"], "piles": growth.piled(its) if line["by"] == "studio" else None, "minutes": its.get("minutes"), "by": line["by"],
                  "much": weight.grows(line, kind), "sure": bool(found)}


# number: (up to here it is good, and up to here fair), and the word for each
# Memory and disk are good only as long as the game may take so much.
WORDS = {"cpu": ((35, 70), ("little", "a good part", "nearly all")), "gpu": ((60, 90), ("little", "a good part", "nearly all")),
         "memory": ((2000, 4000), ("little", "a good part", "much")), "disk": ((1000, 4000), ("little", "a good part", "much"))}
TONES = ("good", "fair", "poor")


def _said(number, value, kind=weight.USUAL):
    if value is None:
        return {"value": None, "word": "not measured here", "tone": ""}
    if number == "fps":
        one = 0 if value >= 55 else 1 if value >= 30 else 2
        return {"value": value, "word": ("smooth", "a little slow", "slow")[one], "tone": TONES[one]}
    (good, fair), words = WORDS[number]
    if number in ("memory", "disk"):
        good = min(good, weight.limits()["for"][kind]["takes"][number])
        fair = 2 * good
    one = 0 if value <= good else 1 if value <= fair else 2
    return {"value": value, "word": words[one], "tone": TONES[one]}


def _sentence(line, newest, too_much):
    """(what it comes to, its tone). line: the measuring that says how fast it is, or None. newest: the last one at all."""
    if not newest:
        return "Nobody has measured this game yet. The studio does it when the next piece comes into the game.", ""
    beyond = "it needs more and more the longer one plays" if all(one["number"] in weight.GROWTH for one in too_much) else "it takes more than it should"
    if not line and too_much:  # that is the same on every computer
        return beyond.capitalize() + ". Nobody can say here how fast it runs, for this computer " + (
            "was busy with other work when it was measured." if newest.get("real_card") is True else "has no graphics card of its own."), "fair"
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
        return "Runs smoothly on this computer, but %s." % beyond, "fair"
    if low < 30:
        return "Runs smoothly on this computer, but it stutters now and then." + place, "fair"
    spare = max(line.get("cpu_ms") or 0, line.get("gpu_ms") or 0) <= 1000 / SCREEN / 2
    return "Runs smoothly on this computer" + (", with room to spare." if spare else "."), "good"


def card(game_dir):
    """What the page shows of how a game runs: see the head of this file. Never raises."""
    lines, kind = all_of(game_dir), weight.kind_of(game_dir)
    names = _names(game_dir) if lines else {}
    play, studio = (next((line for line in reversed(lines) if line["by"] == by), None) for by in ("play", "studio"))
    newest = lines[-1] if lines else None
    tells = [line for line in (play, studio) if line and _tells(line) and _number(line.get("fps"))]
    line = max(tells, key=lambda one: lines.index(one), default=None)
    if len(tells) == 2 and play.get("piece") == studio.get("piece"):  # of the same game, what somebody has felt goes before what the studio has found out
        line = play
    too_much = beyond(game_dir, lines)
    sentence, tone = _sentence(line, newest, too_much)
    disk = newest and newest["disk"]
    memory = _number((line or newest or {}).get("memory"))
    its, grows = _by_piece(lines), _growth(lines, kind)[1]
    takes = _said("memory", memory, kind)
    if grows and grows["memory"] > weight.limits()["for"][kind]["takes"]["grows"]:  # little now, and much after an evening
        takes.update(word="more and more", tone="fair" if takes["tone"] == "good" else takes["tone"])
    return {
        "sentence": sentence, "tone": tone, "from": line["by"] if line else "", "play": play, "studio": studio,
        "numbers": {**{name: _said(name, _number(line.get(name)) if line else None) for name in ("fps", "cpu", "gpu")}, "memory": takes,
                    "disk": _said("disk", _number((disk or {}).get("program", (disk or {}).get("game"))), kind)},
        "piece": {"id": studio["piece"], "name": names.get(studio["piece"], "")} if studio and studio.get("piece") else None,
        "trend": {number: [{"piece": one.get("piece"), "name": names.get(one.get("piece"), ""), "at": one.get("at", ""), "value": _value(one, number)}
                           for one in its if _value(one, number) is not None] for number in TREND},
        "heavier": grown(lines, names), "beyond": too_much, "grows": grows, "for": kind, "worst": (line or {}).get("worst") or None, "disk": disk,
        "computer": {"name": newest.get("computer", ""), "card": newest.get("card", ""), "real_card": newest.get("real_card") is True} if newest else None}


PROGRAMS = ["/bin/ps", "-A", "-ww", "-o", "pid=", "-o", "time=", "-o", "comm="]  # a Mac's, and what it says: "  143  12:05.93 /usr/libexec/logd"
ALL, NOBODY = (0, ""), (0, "the system itself")  # the second: what no program there stands for, the system's own work and that of programs that have gone meanwhile
SHADERS = "MTLCompilerService"  # a Mac has this program make ready what somebody else's pictures are drawn with


def _clock(of=None):
    """(what the processors of this computer have worked, what time there was for it, what the program with the number `of` has worked of it) since it was started, in
    seconds or parts of them, or None where nobody can say it. On a Mac the first is {program: its seconds}, for some work there for the one that is timed (`_others`)."""
    with contextlib.suppress(OSError, ValueError, AttributeError, IndexError, subprocess.SubprocessError):
        import ctypes
        if os.name == "nt":
            idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
            if not ctypes.WinDLL("kernel32").GetSystemTimes(*map(ctypes.byref, (idle, kernel, user))):
                return None
            return kernel.value + user.value - idle.value, kernel.value + user.value, _worked_on_windows(of)  # the kernel's has the idle one in it
        if sys.platform == "darwin":
            system, ticks, count = ctypes.CDLL("/usr/lib/libSystem.dylib"), (ctypes.c_uint * 4)(), ctypes.c_uint(4)  # user, system, idle, nice
            if system.host_statistics(system.mach_host_self(), 3, ticks, ctypes.byref(count)):
                return None
            programs = _programs(subprocess.run(PROGRAMS, capture_output=True, text=True, errors="replace", timeout=20, check=True).stdout)
            return {**programs, ALL: (sum(ticks) - ticks[2]) / 100}, sum(ticks) / 100, next((seconds for (number, _), seconds in programs.items() if number == of), None)
        ticks, own = [int(one) for one in Path("/proc/stat").read_text(encoding="ascii").split("\n", 1)[0].split()[1:9]], None
        with contextlib.suppress(OSError):  # one that is gone
            own = sum(map(int, Path("/proc/%s/stat" % of).read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()[11:13])) if of else None
        return sum(ticks) - ticks[3] - ticks[4], sum(ticks), own


def _worked_on_windows(of):
    """What the program with this number has worked, in the parts of a second in which Windows says all of it, or None when it is gone."""
    import ctypes
    kernel32, times = ctypes.WinDLL("kernel32"), [ctypes.c_ulonglong() for _ in range(4)]  # when it began and ended, the system's work for it, its own
    kernel32.OpenProcess.restype, kernel32.OpenProcess.argtypes = ctypes.c_void_p, (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
    kernel32.GetProcessTimes.argtypes, kernel32.CloseHandle.argtypes = (ctypes.c_void_p, *[ctypes.c_void_p] * 4), (ctypes.c_void_p,)
    program = kernel32.OpenProcess(0x1000, False, of) if of else None  # PROCESS_QUERY_LIMITED_INFORMATION
    if not program:
        return None
    try:
        return times[2].value + times[3].value if kernel32.GetProcessTimes(program, *map(ctypes.byref, times)) else None
    finally:
        kernel32.CloseHandle(program)


def _programs(said):
    """{(its number, its name): the seconds that it has worked}, out of what PROGRAMS says."""
    found = {}
    for number, time_, name in (line.split(None, 2) for line in said.splitlines() if len(line.split(None, 2)) == 3):
        seconds = 0.0
        for part in time_.replace(",", ".").split(":"):
            seconds = 60 * seconds + float(part)
        found[int(number), name.strip().rpartition("/")[2]] = seconds
    return found


def _worked(one, other):
    """{program: the seconds that it worked between these two clocks}. Where nobody tells them apart, it is ALL of them."""
    if not isinstance(one[0], dict):
        return {ALL: other[0] - one[0]}
    each = {program: max(0.0, seconds - one[0].get(program, 0.0)) for program, seconds in other[0].items() if program != ALL}
    return {**each, NOBODY: max(0.0, other[0][ALL] - one[0][ALL] - sum(each.values()))}


def _others(one, other, own=None, brief=False):
    """Percent of the processor that others took between these two, when the game took `own` of it, or as much as both clocks say of it. None when nobody can say it."""
    if not one or not other or other[1] <= one[1]:
        return None
    if own is None and None not in (*one[2:3], *other[2:3]) and len(one) == len(other) == 3:
        own = 100.0 * (other[2] - one[2]) / (other[1] - one[1])
    if own is None:
        return None
    took = sum(seconds for program, seconds in _worked(one, other).items() if program[1] != SHADERS and not (brief and program == NOBODY))
    return round(max(0.0, 100.0 * took / (other[1] - one[1]) - own))


def beside(one, other, own=(), brief=False):
    """What a line says of the other programs: what they took between these two clocks, and whether that was so much that its times do not count.
    own: what the game took in each second, if the clocks do not say it. brief: there was only a second between them, in which hardly a program comes and goes. What a
    Mac's system did itself was its work for the card then, and that is the game's."""
    others = _others(one, other, statistics.fmean(own) if own else None, brief)
    return {"others": others, **({"busy": True} if others is not None and others >= BUSY else {})}


def busiest(one, other, most=5):
    """Who worked most between these two clocks, "mds_stores 41 %, Godot 20 %", or "" where nobody tells them apart."""
    of_each = {}
    for (_, name), seconds in (_worked(one, other) if one and other and other[1] > one[1] else {}).items():
        of_each[name] = of_each.get(name, 0) + 100.0 * seconds / (other[1] - one[1])
    return ", ".join("%s %d %%" % (name, round(of_each[name])) for name in sorted(of_each, key=of_each.get, reverse=True)[:most] if name and of_each[name] >= 0.5)


def _step_back():
    """From now on everything else goes before this program and what it starts."""
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype, kernel32.SetPriorityClass.argtypes = ctypes.c_void_p, (ctypes.c_void_p, ctypes.c_ulong)
        kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL
    else:
        with contextlib.suppress(OSError):
            os.nice(10)


def _lay(made):
    if not (made / ITS_OWN).is_file():
        shutil.copyfile(OLDER, made / LAID)


def _godot_line(godot, work, *more):
    import godot_run
    return [*godot_run._screen(), godot, "--path", str(work / "game"), "--log-file", str(work / "godot.log"), "--audio-driver", "Dummy", "--disable-vsync", *more[:-1],
            "--script", str(SCRIPT), "--", *more[-1]]


def _wait_for_them(report):
    """Until nobody plays any more."""
    import running
    ends, told = time.monotonic() + WAITS, False
    while running.somebody_plays():
        if time.monotonic() > ends:
            return False
        if not told:
            report("Somebody is playing. This waits until they are done")
            told = True
        time.sleep(5)
    return True


def _no_to_it(game):
    """For whoever looks at a ticket in its copy: a function that says whether somebody has said no to it already. None for everybody else: a builder
    measures what it mends, and the studio what is in the game."""
    import worktree
    return (lambda: worktree.refused(game)) if fc.current_role() in ("qa", "reviewer") and worktree.copied(game) else None


def _undisturbed(cmd, work, limit, listen, also, gone=None):
    """Let Godot run, until it ends or somebody begins to play: then it is ended, and this is None. So it is when nobody waits for it any more."""
    import godot_run
    import running
    with godot_run.ended_when(lambda: running.somebody_plays() or bool(gone and gone()), 1 if gone is None else 3) as stop:
        ran = godot_run.run(cmd, work / "game", limit, listen, also=also, stop=stop)
    return None if stop.is_set() else ran


def what_is_sure(game, draws, triangles, whole):
    """The most there is of both, as a line of the record has it. Who has not seen the whole recording knows no most: there may be more, and the game would
    seem to have grown the next time. But what is too much already is too much, and the heaviest games are the ones that a slow computer does not get through."""
    may = weight.limits()["for"][weight.kind_of(game)]["takes"]
    return {name: seen if whole or seen > may[name] else None for name, seen in (("draws", draws), ("triangles", triangles))}


def _over_and_over(godot, work, values, also, report):
    """Play the recording again and again, and see whether the game has more and more (tools/growth.py). Nothing is drawn, and so a minute of play is over in a few seconds.
    Returns what comes of it. Where nobody could see it, as in a game that no one can begin anew, that is {"memory": None}: nothing is wrong with the game for it."""
    rounds, ran = max(ROUNDS, math.ceil(GOES_ON * 3600 / values.ticks)), None
    while not ran:
        _wait_for_them(report)
        ran = _undisturbed(_godot_line(godot, work, "--fixed-fps", "60", [f"--rounds={rounds}", f"--until={values.ticks}", f"--seconds={AT_MOST}"]), work, AT_MOST + 300, values.listen, also)
    problem = values.verdict(ran)
    made = None if problem else growth.of_rounds(ran.out, values.ticks, *_least())
    report("Whether it needs more with every minute one plays, nobody can say: %s" % (problem or "this computer was too slow for it") if not made else
           "Played it over and over, %s times, %s minutes of play. %s" % (made["rounds"], made["minutes"], growth.in_words(made)))
    return made or {"memory": None}


def ready(game, into, report=print, grows=False):
    """The first step: everything that can be done before the clock counts. Lays the recording into `into`, and returns where most is drawn:
    {"tick", "most": the most there is of draws and of triangles at any moment, "by": who plays, "ticks"}. Every computer finds the same most. One that is too slow
    to come to the end of the recording knows none (what_is_sure). grows: play it over and over as well, and say in "grows" what came of it."""
    import godot_run
    godot = godot_run._godot()
    with godot_run._Work() as work:
        tapes, why = [], []
        for n, walk in enumerate(sorted((game / "tests" / "walks").glob("*.txt"))):
            (work / f"walk-{n}").mkdir()
            try:
                godot_run._walked(game, work / f"walk-{n}", walk, work / f"walk-{n}.json", lambda _: None)
                tapes.append((json.loads((work / f"walk-{n}.json").read_text(encoding="utf-8"))["ticks"], "the walk " + walk.stem, work / f"walk-{n}.json"))
            except godot_run.Problem as e:
                why.append(f"{walk.name}: {e}")
        if not tapes:
            tape = godot_run._round(game, work, None, 1, why.append)[0]
            tapes = [(0, "the stand-in" if tape == game / godot_run.ROUND else "the recording of the tests", tape)]
        _, by, tape = max(tapes, key=lambda one: one[0])
        shutil.copyfile(tape, into)
        values = godot_run._Recorded(into, lambda _: None)
        godot_run._must(godot_run.prepare(godot, game, work / "game", keep=True, tape=True, pulse=_lay))
        found = []

        def listen(line):
            values.listen(line)
            its = re.fullmatch(r"@ draws (\d+) (\d+) (\d+)", line)
            if its:
                found.append(tuple(map(int, its.groups())))
        cmd = _godot_line(godot, work, "--fixed-fps", "60", [f"--every={max(30, values.ticks // LOOKS)}", f"--until={values.ticks}", f"--seconds={LOOKING}"])
        ran, also = None, values.put_into(work / "game", work / "home")
        while not ran:
            found.clear()
            _wait_for_them(report)
            ran = _undisturbed(cmd, work, LOOKING + 120, listen, also)
        ran.out = re.sub(r"^@ .*\n", "", ran.out, flags=re.M)
        godot_run._must(values.verdict(ran))
        if not found:
            raise godot_run.Problem("nobody saw how much the game draws: it drew nothing")
        most = [max(1, max(one[n] for one in found)) for n in (1, 2)]
        tick, draws, triangles = max(found, key=lambda one: one[1] / most[0] + one[2] / most[1])
        report("Looked through %s, %d of %d ticks, at %d moments. Most is drawn at tick %d: %d draws, %d triangles" % (by, min(found[-1][0], values.ticks), values.ticks, len(found), tick, draws, triangles))
        return {"tick": tick, "most": what_is_sure(game, *most, whole=found[-1][0] >= values.ticks), "by": by, "ticks": values.ticks,
                **({"grows": _over_and_over(godot, work, values, also, report)} if grows else {})}


def _timed(game, work, its, seconds, report, gone=None):
    """The second step: the recording in real time, where most is drawn. Returns the measuring, or None when somebody began to play meanwhile."""
    import godot_run
    godot, tape, clocks, begins = godot_run._godot(), work / "tape.json", [], []
    godot_run._must(godot_run.prepare(godot, game, work / "game", keep=True, tape=True, pulse=_lay))
    values, file = godot_run._Recorded(tape, lambda _: None), work / "pulse.jsonl"

    def listen(line):
        values.listen(line)
        if line.startswith(("@ measures ", "@ measured ")):
            clocks.append(_clock())
            begins.append(int(line.split()[2]))

    since = max(0, min(its["tick"] - BEFORE * 60, its["ticks"] - (seconds + 1) * 60))
    ran = _undisturbed(_godot_line(godot, work, [f"--from={since}", f"--seconds={seconds}"]), work, 300 + 2 * seconds, listen,
                       {**values.put_into(work / "game", work / "home"), "STUDIO_PULSE": str(file)}, gone)
    if not ran:
        return None
    ran.out = re.sub(r"^@ .*\n", "", ran.out, flags=re.M)
    godot_run._must(values.verdict(ran))
    made = read(file, begins[0] if begins else 0)
    if not made or len(clocks) < 2:
        raise godot_run.Problem("the game wrote nothing about how it runs")
    own = [row["cpu"] for row in _lines(file) if _number(row.get("cpu")) is not None and (_number(row.get("tick")) or 0) > begins[0]]
    return {**made, **its["most"], "played": its["by"], **beside(*clocks[:2], own)}


NOT_NOW = "somebody has said no to this ticket already, so nobody weighs it now: that is done once all else is good, last before the yes (python tools/worktree.py points)"


def take(game_dir, seconds=20, piece=None, report=print, grows=False):
    """Measure a game, and add it to its record. Returns the line, or None when another piece has come into the game since `piece` did: then the numbers
    would stand at the wrong one, and the newer one has a measuring of its own. grows: see also whether it needs more with every minute. With a piece it does
    that by itself when it is time. Raises Problem when it cannot be measured."""
    import godot_run
    import running
    game = godot_run._game(game_dir, True)
    godot_run._its_own_copy(game)
    gone = _no_to_it(game)
    if gone and gone():
        raise godot_run.Problem(NOT_NOW)
    (game / FOLDER).mkdir(parents=True, exist_ok=True)
    try:
        with running.in_line(WAITS), godot_run._Work() as work:
            _wait_for_them(report)
            if piece and _last_piece(game) not in (None, piece):
                report("Another piece has come into the game since %s, and it has a measuring of its own" % piece)
                return None
            with godot_run.ended_when(gone) as stop:
                ran = godot_run.run([sys.executable, str(Path(__file__).resolve()), "ready", str(game), "--into", str(work), *(["--grows"] if grows or piece and time_to_look(all_of(game), weight.kind_of(game)) else [])],
                                    str(fc.studio_root()), 3600, also={"PYTHONIOENCODING": "utf-8"}, stop=stop)
            if stop and stop.is_set():
                raise godot_run.Problem(NOT_NOW)
            if ran.code != 0 or not (work / "ready.json").is_file():
                raise godot_run.Problem((ran.err or ran.out).strip().removeprefix("PROBLEM: ")[-1500:] or "it ended without a word")
            report(ran.out.strip())
            its, made = json.loads((work / "ready.json").read_text(encoding="utf-8")), None
            while not made:
                if gone and gone():
                    raise godot_run.Problem(NOT_NOW)
                if not _wait_for_them(report):
                    raise godot_run.Problem("somebody played for hours, and nothing was measured meanwhile")
                shutil.rmtree(work / "game", ignore_errors=True)
                with contextlib.suppress(FileNotFoundError):
                    (work / "pulse.jsonl").unlink()
                made = _timed(game, work, its, seconds, report, gone)
            shutil.copyfile(work / "tape.json", game / TAPE)
    except records.Busy as e:
        raise godot_run.Problem("other work of the studio took too long: %s" % e)
    return keep(game, {**made, **{name: its[name] for name in ("grows",) if name in its}}, "studio", piece)


def after(game_dir, piece):
    """Begin a measuring behind a landing, as tools/reached.py does, and wait for nothing. What it says lies in SAID. Returns whether it began."""
    game = Path(game_dir).resolve()
    plays = any((game / name).exists() for name in ("tests/walks", "SimTests/Measure.cs", "tests/tapes/sample.json"))
    if not plays or not (game / "project.godot").is_file() or not fc.godot_bin():
        return False
    (game / FOLDER).mkdir(parents=True, exist_ok=True)
    env = {name: value for name, value in os.environ.items() if name not in ("CLAUDECODE", "STUDIO_GOES_ON", *fc.OTHER_AGENTS)}  # nobody waits for it
    with open(game / SAID, "wb") as said:
        how = {"cwd": str(fc.studio_root()), "env": {**env, "PYTHONIOENCODING": "utf-8"}, "stdin": subprocess.DEVNULL, "stdout": said, "stderr": said, "start_new_session": os.name != "nt"}
        cmd, quiet = [sys.executable, str(Path(__file__).resolve()), "take", str(game), *(["--piece", piece] if piece else [])], getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:  # as in tools/goes_on.py: what the shell started may end with the shell
            subprocess.Popen(cmd, creationflags=quiet | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0), **how)
        except PermissionError:
            subprocess.Popen(cmd, creationflags=quiet, **how)
    return True


SAYS = {"draws": "draws in one frame", "triangles": "triangles in one frame", "graphics": "MB of the graphics card's memory", "disk": "MB on the disk"}


def told(game_dir):
    """The card in words, for an agent."""
    its = card(game_dir)
    line = its["studio"] or its["play"]
    if not line:
        return [its["sentence"]]

    def many(value, unit=""):
        return "not known" if value is None else f"{value:,}{unit}"
    name = line.get("piece") and " after %s \"%s\"" % (line["piece"], _names(game_dir).get(line["piece"], "")) or ""
    lines = ["Measured at %s%s, on %s with %s, by %s" % (str(line.get("at"))[:16].replace("T", " "), name, line.get("computer") or "a computer", line.get("card") or "no card",
                                                                  line.get("played") or "somebody who played"),
             "How much it draws, nobody can say: this computer did not come to the end of the recording" if line.get("draws") is None else
             "Drawn in one frame, %s: %s draws, %s triangles. The game has %s nodes" % (
                 "the most at any of %d moments of the recording, and the same on every computer" % LOOKS if line["by"] == "studio" else "the most there was",
                 *(many(line.get(one)) for one in ("draws", "triangles", "nodes")))]
    if _tells(line):
        lines.append("Pictures a second: %s, and %s in the slowest hundredth. One takes the processor %s and the graphics card %s" % (
            many(line.get("fps")), many(line.get("low")), many(line.get("cpu_ms"), " ms"), many(line.get("gpu_ms"), " ms")))
    else:
        lines.append("How fast it is, nobody can say from this: " + ("others took %s of the processor meanwhile" % many(line.get("others"), " %") if line.get("real_card") else
                                                                  "no graphics card draws here. Times count for nothing"))
    worst = line.get("worst") or {}
    if worst:
        lines.append("The slowest second ended at tick %s%s, with %s draws. The recording: %s" % (worst.get("tick"), " in " + worst["where"] if worst.get("where") else "", many(worst.get("draws")), TAPE))
    lines.append("Memory: %s, and %s on the graphics card. The code throws away %s a second" % (many(line.get("memory"), " MB"), many(line.get("graphics"), " MB"), many(line.get("garbage"), " KB")))
    grows = _growth(all_of(game_dir), its["for"])[0]
    if grows:
        lines.append("%s, %s: %s" % ("The same recording %s times over" % grows["grows"].get("rounds") if grows["by"] == "studio" else "While somebody played",
                                     "%s minutes of play" % weight.number(grows["grows"]["minutes"]), growth.in_words(grows["grows"])))
    disk = its["disk"]
    lines.append("On the disk: %s MB (%s). Beside it %s MB that the studio works with%s" % (
        disk.get("game"), ", ".join("%s %s" % (kind, disk.get(kind)) for kind in (*KINDS, "rest")), disk.get("work"), ", and the finished program has %s MB" % disk["program"] if disk.get("program") else ""))
    if line.get("others") is None and line["by"] == "studio":
        lines.append("How much of the processor others took meanwhile, nobody could say")
    lines.append("It shall run well on %s" % weight.limits()["for"][its["for"]]["name"])
    for one in its["heavier"]:
        lines.append("Heavier since %s \"%s\": %s %s, and %s before" % (one["piece"], one["name"], many(one["now"]), SAYS[one["number"]], many(one["was"])))
    for one in its["beyond"]:
        lines.append("TOO HEAVY: %s, and the limit is %s" % (weight.SAYS[one["number"]] % weight.number(one["now"]), weight.number(one["may"])))
    return lines


def main(argv=None):
    import godot_run
    ap = argparse.ArgumentParser(description="How a game runs.")
    sub = ap.add_subparsers(dest="command", required=True)
    one = sub.add_parser("take", help="measure it now, and add that to its record")
    one.add_argument("game_dir")
    one.add_argument("--seconds", type=int, default=20)
    one.add_argument("--piece", help="the ticket that came into the game with it (default: the last one)")
    one.add_argument("--grows", action="store_true", help="play its recording over and over as well, and see whether it needs more with every minute. After a landing that is done by itself now and then")
    one = sub.add_parser("show", help="the newest numbers, and what has become heavier since when")
    one.add_argument("game_dir")
    one = sub.add_parser("ready")  # the first step of take
    one.add_argument("game_dir")
    one.add_argument("--into", required=True)
    one.add_argument("--grows", action="store_true")
    args = ap.parse_args(argv)
    try:
        game = godot_run._game(args.game_dir)
        if args.command == "ready":
            _step_back()
            its = ready(game, Path(args.into) / "tape.json", grows=args.grows)
            records.write_atomic(Path(args.into) / "ready.json", json.dumps(its).encode("utf-8"))
            return 0
        if args.command == "take":
            take(game, max(3, args.seconds), args.piece, godot_run._say, args.grows)
        print("\n".join(told(game)))
        return 0
    except (godot_run.Problem, OSError) as e:
        if getattr(e, "said", ""):
            print(godot_run._shortened(e.said), file=sys.stderr)
        print("PROBLEM: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    import goes_on
    sys.exit(goes_on.run(main, "pulse.py", lambda: goes_on.files(*goes_on.named(), fc.TOOLS_DIR)) if "take" in sys.argv[1:2] else main())
