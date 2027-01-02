"""Does a game need more and more of the computer the longer one plays it? Out of what was measured, and never guessed.

Controls: C11 (performance budget).  Principle: P3 (a number, not an impression).

A game that makes something in every second and never lets go of it is light in the first minute and heavy in the second hour, and the highest number of a
measuring does not show that. Here it is looked at how a number went in one go of at least three minutes.

    of_seconds(rows, ...)   while somebody plays: the seconds that Assets/Game/Pulse.cs has written (tools/pulse.py, `read`)
    of_rounds(said, ...)    the same recording, played over and over: what tools/godot_pulse.gd says of it (--rounds)

Each gives None when it was too short to say anything, else {"minutes": how long that go was, "memory": so many MB more with every minute, 0 when it does not
grow}, and what grows with it, each so many more with every minute: "nodes" (in the picture), "lost" (nodes that are in no picture any more), "resources"
(pictures, sounds, shapes, materials), "objects" (all that Godot counts). "rounds" and "made" are only there of a recording: how often it was played, and
which nodes became more.

The first third does not count, for a game still loads there. Then only what can be held against each other is: of a recording the same moments of each round,
and of somebody who walks about the seconds in one place, from when on nothing new has come: what a place brings along when one comes there first is no
growth. What is left is cut into parts, and it grows when
  from part to part it goes on evenly: all steps but one in five bring at least a quarter of what they bring on the average, and none takes away as much,
  the end brings no less than half of what the beginning brought: what fills up once and is full then is no growth,
  and it is enough to matter (`matters` in catalog/pulse.json), also without the largest step, which may have been anything that was loaded.
C# lets its rubbish lie for a while, and the room for it stays with the program. So the most that ever lay there is taken off. It also takes room in large pieces, so
that a list which grows evenly shows in steps. While a recording is played over and over it is therefore told twice to clear away, and what it holds then counts.

Python stdlib only.
"""
import collections
import itertools
import math
import re
import statistics

LONG = 180      # seconds that one go has to last at least
PARTS = 6       # of which the seconds of a person's play are cut; and a recording has to have as many rounds that count
LOADS = 5       # seconds that a place needs until all of it is there
EVENING = 120   # minutes: so long somebody may sit at a game in one go
LIES = 64       # MB of rubbish that C# lets lie at most (reckoned: it goes by the cache of the processor). It counts where a game does not say how much it is
COUNTED = ("nodes", "lost", "resources", "objects")
_HOLDS = re.compile(r"^@ holds((?: \d+){11})$", re.M)
_MADE = re.compile(r"^@ made (\d+) (.+)$", re.M)
NAMES = ("round", "tick", "ticks", "nodes", "lost", "objects", "resources", "card", "program", "fresh", "kept")  # of a line of godot_pulse.gd; the last four in KB


def climbs(points, least, whole=None):
    """So much more with every minute, or 0.0 when it does not go up steadily. points: [(minute, value)], the oldest first. whole: the minutes of the
    recording, when each point is the beginning of a round."""
    steps = [(after - before, later - earlier) for (earlier, before), (later, after) in zip(points, points[1:])]
    minutes, half = points[-1][0] - points[0][0], len(points) // 2
    usual = (points[-1][1] - points[0][1]) / minutes
    begins, ends = ((points[b][1] - points[a][1]) / (points[b][0] - points[a][0]) for a, b in ((0, half), (len(points) - 1 - half, len(points) - 1)))
    even = sum(more >= took * usual / 4 for more, took in steps) >= len(steps) - len(steps) // 5 and all(more > -took * usual for more, took in steps)
    if usual <= 0 or not even or ends < begins / 2:
        return 0.0
    largest = max(steps, key=lambda step: step[0] - step[1] * usual)
    more = points[-1][1] - points[0][1] - largest[0]
    return min(more / (minutes - largest[1]), ends) * (_in_whole_rounds(steps, whole) if whole else 1.0) if more >= least else 0.0


def _in_whole_rounds(steps, whole):
    """The share of it that is left when each round is as long as the recording. On a slow computer all are shorter, and what a game does not clear away when a new
    one begins would count many times over. What comes with the time is the more the longer a round was, and the other is not."""
    usual, middle = statistics.fmean(took for _, took in steps), statistics.fmean(more for more, _ in steps)
    spread = sum((took - usual) ** 2 for _, took in steps)
    if usual >= whole or spread < len(steps) * (usual / 10) ** 2:
        return 1.0
    with_time = min(max(0.0, sum((took - usual) * (more - middle) for more, took in steps) / spread), middle / usual)
    return (with_time + (middle - with_time * usual) / whole) * usual / middle


def _made(points, minutes, least, things, card, whole=None):
    """The result out of the parts, each {"at": minute, and what there was}. The graphics card's memory comes on top where it has one of its own."""
    def of(name):
        its = [(one["at"], one[name]) for one in points if one.get(name) is not None]
        return its if len(its) == len(points) else []
    memory = [(at, value - one["lies"] + (one.get("graphics") or 0 if card else 0)) for one, (at, value) in zip(points, of("memory"))]
    out = {"minutes": round(minutes, 1), "memory": round(climbs(memory, least, whole), 1) if memory else None}
    return out | {name: round(more, 1) for name in COUNTED for more in [climbs(of(name), things, whole) if of(name) else 0.0] if more}


def _middle(values):
    """The middle half of them, put together: one second that is unlike all others changes nothing."""
    values = sorted(values)
    return statistics.fmean(values[len(values) // 4:len(values) - len(values) // 4])


def _is_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _rubbish(rows):
    """For each of these seconds the most MB of rubbish that had lain there until then. Where the game does not say it, all that it throws away may be it."""
    if any(_is_number(row.get("fresh")) for row in rows):
        return list(itertools.accumulate((row["fresh"] if _is_number(row.get("fresh")) else 0.0 for row in rows), max))
    thrown = itertools.accumulate(row["garbage"] / 1024 if _is_number(row.get("garbage")) else 0.0 for row in rows)
    return [min(LIES, much) for much in thrown]


def of_seconds(rows, card, least, things):
    """How it went while somebody played. rows: the seconds that count, one after the other. card: has the graphics card a memory of its own?"""
    if len(rows) < LONG:
        return None
    places = [row.get("where") for row in rows]
    seen, begins = {places[0]}, len(rows) // 3
    for n, place in enumerate(places):
        if place not in seen:
            seen.add(place)
            begins = max(begins, n + LOADS)
    place = max(places[begins:], key=collections.Counter(places[begins:]).get, default=None)  # where most of the time was spent
    fair = [(n / 60, row) for n, row in enumerate(rows) if n >= begins and row.get("where") == place]
    if len(fair) < LONG * 2 // 3:
        return None
    points, lies = [], _rubbish(rows)
    for part in range(PARTS):
        its = fair[len(fair) * part // PARTS:len(fair) * (part + 1) // PARTS]
        point = {"at": statistics.fmean(at for at, _ in its), "lies": statistics.fmean(lies[round(at * 60)] for at, _ in its)}
        for name in ("memory", "graphics", *COUNTED):
            values = [row[name] for _, row in its if _is_number(row.get(name)) and row[name] >= 0]
            point[name] = _middle(values) if len(values) > len(its) // 2 else None
        points.append(point)
    return _made(points, len(rows) / 60, least, things, card)


def _kept(rounds, whole, least):
    """So many MB more with every minute that C# holds when it has cleared away. It is told to do that before two of the rounds. Where they are shorter than the recording, nobody
    knows whether it came with the time or with each new round, and it is the lesser of both."""
    held = [(n, its[0]["ticks"] / 3600, its[0]["kept"] / 1024) for n, its in enumerate(rounds) if its[0]["kept"]]
    if len(held) < 2:
        return 0.0
    (first, begins, had), (last, ends, has) = held[0], held[-1]
    return (has - had) / max(ends - begins, (last - first) * whole) if has - had >= least else 0.0


def of_rounds(said, ticks, least, things):
    """How it went while the same recording, of so many ticks, was played over and over. said: what Godot has printed."""
    rounds = collections.defaultdict(list)
    for line in _HOLDS.findall(said):
        one = dict(zip(NAMES, map(int, line.split())))
        rounds[one["round"]].append(one)
    rounds = [its for _, its in sorted(rounds.items())]
    lies = list(itertools.accumulate((its[0]["fresh"] / 1024 for its in rounds), max))
    begins, minutes = max(1, len(rounds) // 3), rounds[-1][-1]["ticks"] / 3600 if rounds else 0
    if len(rounds) - begins < PARTS or minutes * 60 < LONG:
        return None
    same = min(map(len, rounds[begins:]))  # a slow computer does not come equally far in each of them
    fair = [{"at": its[0]["ticks"] / 3600, "memory": its[0]["program"] / 1024, "lies": lies[begins + n], "graphics": its[0]["card"] / 1024,
             **{name: statistics.fmean(one[name] for one in its[:same]) for name in COUNTED}} for n, its in enumerate(rounds[begins:])]
    made = {**_made(fair, minutes, least, things, True, ticks / 3600), "rounds": len(rounds)}
    made["memory"] = max(made["memory"], round(_kept(rounds, ticks / 3600, least), 1))
    more = ["%s %s" % (count, what) for count, what in _MADE.findall(said)]
    return made | ({"made": more} if more and (made.get("nodes") or made.get("lost")) else {})


def piled(grows):
    """So many more nodes with every minute, in the picture and out of it, or None when nobody has looked."""
    return sum(grows.get(name) or 0 for name in ("nodes", "lost")) if grows.get("minutes") else None


def in_words(grows):
    """What it comes to, for an agent."""
    memory, piles = grows.get("memory") or 0, piled(grows) or 0
    if not memory and not piles:
        return "It needs no more at the end than before"
    each = (["%g MB more of memory" % memory] if memory else []) + (["%d more nodes" % piles] if piles else [])
    after = (["%d MB" % round(memory * EVENING, -1)] if memory else []) + (["{:,} nodes".format(round(piles * EVENING))] if piles else [])
    return "With every minute it needs %s, after two hours %s. %s" % (" and ".join(each), " and ".join(after), where_to_look(grows))


def where_to_look(grows):
    """For who mends it: what becomes more with every minute, and what it usually comes from."""
    nodes, lost = (grows.get(name) or 0 for name in ("nodes", "lost"))
    other = (grows.get("objects") or 0) - nodes - lost
    found = ["More than before there are in the end: %s." % "; ".join(grows["made"])] if grows.get("made") else []
    if nodes or lost or other >= 1:
        found.append("With every minute there are")
    if nodes:
        found.append("%d more nodes in the tree: whatever calls AddChild again and again has to call QueueFree for it as well, or to use the old one once more." % nodes)
    if lost:
        found.append("%d more nodes that are in no tree: taken out with RemoveChild and never freed, or made and never added." % lost)
    if other >= 1:
        found.append("%d more things of Godot's that are no nodes: pictures, sounds, shapes, materials, tweens. Make each once and keep it, and Dispose() one that is made anew." % other)
    return " ".join(found) or ("Godot counts no more of anything, so it is in the code: a list that is only added to, an event with += and never -=, "
                               "or something that the rules remember for ever.")
