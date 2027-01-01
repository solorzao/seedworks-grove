"""When one comes to each moment of a story, and what the game looks like there.

Controls: C9 (a recording goes the same way every time). Principles: P5 (what stands on the page was seen, and not guessed).

`python tools/story.py play <game>` calls this, and the studio does it by itself after each landing (tools/worktree.py). The game is played by its own rules, without
Godot: by its stand-in, and by every walk in tests/walks/. After each tick it looks whether the `Reached:` of a moment in docs/story.txt has become true. Then Godot
starts once for each recording that came to something, and draws those moments, a good second after they began.

What it leaves in .studio/story/ of the game, and not in git:
  played.json    {the id of a moment: the tick at which one first came to it, or null when somebody looked and nobody came}. 3600 ticks are a minute
  made.json      what each picture was made from: the next go makes only those anew that would be others
  <id>.webp      the picture of that moment, 640 wide
  said.txt       what this said the last time that the studio did it by itself

Python stdlib only.
"""
import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402
import records  # noqa: E402

FOLDER = ".studio/story"
PLAYED, MADE, SAID = FOLDER + "/played.json", FOLDER + "/made.json", FOLDER + "/said.txt"
WALKS = "tests/walks"
MINUTE, AFTER, LATER = 3600, 90, 180  # ticks: a moment is often only beginning when it is reached, and the great one takes longest.
TURN = 1200  # seconds to wait for another one that is at it
NOBODY = ("nobody can play this game for the studio yet: it has no stand-in (SimTests/Measure.cs) and no walk (%s/<name>.txt). So nobody knows when one comes to a moment, and there "
          "are no pictures of them" % WALKS)


def _read(file):
    try:
        found = json.loads(records.read_text(file))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def played(game_dir):
    """{id of a moment: its tick, or None when nobody came to it}, of the last time that the studio played. Empty when it never did."""
    return {name: tick for name, tick in _read(Path(game_dir) / PLAYED).items() if tick is None or type(tick) is int and tick >= 0}


def picture_of(game_dir, name):
    """Where the picture of this moment lies, seen from the game, or None: a name from outside leads to no other file."""
    return "%s/%s.webp" % (FOLDER, name) if re.fullmatch(r"[a-z0-9-]{1,60}", name or "") and (Path(game_dir) / FOLDER / (name + ".webp")).is_file() else None


def shot(game_dir, name):
    """When that picture was made, as the log writes a time, "" while there is none."""
    its = picture_of(game_dir, name)
    try:
        return datetime.fromtimestamp((Path(game_dir) / its).stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ") if its else ""
    except (OSError, ValueError, OverflowError):
        return ""


def renamed(game_dir, names):
    """Moments have another name now ({the id that was: the new one}): what was seen of them stays theirs until the studio plays the game anew."""
    for file in (PLAYED, MADE):
        its = _read(Path(game_dir) / file)
        if any(was in its for was in names):
            with contextlib.suppress(OSError):  # it is only what the next go finds out again
                records.write_atomic(Path(game_dir) / file, (json.dumps({names.get(one, one): value for one, value in its.items()}, indent=1) + "\n").encode())
    for was, now in names.items():
        if picture_of(game_dir, was) and not picture_of(game_dir, now):
            with contextlib.suppress(OSError):
                (Path(game_dir) / FOLDER / (was + ".webp")).replace(Path(game_dir) / FOLDER / (now + ".webp"))


def begin(game_dir):
    """Let a program of its own play the game, and wait for nothing: a landing does so, and nobody has to think of it. What it says lies in SAID. Returns whether it began."""
    import story
    found = story.of(game_dir)
    if not found or not any(one["reached"] for one in found["moments"]):
        return False
    (Path(game_dir) / FOLDER).mkdir(parents=True, exist_ok=True)
    env = {name: value for name, value in os.environ.items() if name not in ("CLAUDECODE", "STUDIO_GOES_ON", *factory_common.OTHER_AGENTS)}  # nobody waits for it
    with open(Path(game_dir) / SAID, "wb") as said:
        how = {"cwd": str(factory_common.studio_root()), "env": {**env, "PYTHONIOENCODING": "utf-8"}, "stdin": subprocess.DEVNULL, "stdout": said, "stderr": said,
               "start_new_session": os.name != "nt"}
        cmd, quiet = [sys.executable, str(Path(__file__).with_name("story.py")), "play", str(Path(game_dir).resolve())], sum(
            getattr(subprocess, name, 0) for name in ("CREATE_NO_WINDOW", "BELOW_NORMAL_PRIORITY_CLASS"))
        try:  # as in tools/goes_on.py: what the shell started may end with the shell
            its = subprocess.Popen(cmd, creationflags=quiet | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0), **how)
        except PermissionError:
            its = subprocess.Popen(cmd, creationflags=quiet, **how)
    if hasattr(os, "setpriority"):
        with contextlib.suppress(OSError):
            os.setpriority(os.PRIO_PROCESS, its.pid, 10)  # the next piece is being built meanwhile, and that goes first
    return True


def _named(names, most=3):
    """"The old poster", "The bridge" and 2 more."""
    names = ["\"%s\"" % name for name in names]
    names = names if len(names) <= most + 1 else names[:most] + ["%d more" % (len(names) - most)]
    return " and ".join([", ".join(names[:-1])] * (len(names) > 1) + names[-1:])


def notice(moments, ticks):
    """What the studio notices in a story that it has played: {"says", "about"}, or None. Only of what is in the game, and only when somebody has looked for it."""
    missed = [one for one in moments if one["state"] == "there" and one["id"] in ticks and ticks[one["id"]] is None]
    return missed and {"says": "Nobody has come to %s yet when the studio played it." % _named([one["name"] for one in missed]), "about": [one["id"] for one in missed]} or None


def _recordings(game, work, notes):
    """[(what it is, its file)]: the round of the stand-in, and each walk as far as it came. notes: what was wrong, and what changes in the state."""
    import godot_run
    found, whys = [], []
    try:
        tape = godot_run._round(game, work, None, 1, notes.append)[0]
        found.append(("the stand-in" if tape == game / godot_run.ROUND else "the recording of the tests", tape))
    except godot_run.Problem as e:
        whys.append(str(e))
    for n, walk in enumerate(sorted((game / WALKS).glob("*.txt"))):
        (work / ("walk-%d" % n)).mkdir()
        tape = work / ("walk-%d.json" % n)
        try:
            _, stopped = godot_run._walked(game, work / ("walk-%d" % n), walk, tape, lambda _: None)
            found.append(("the walk " + walk.stem, tape))
        except godot_run.Problem as e:
            stopped = str(e)
        if stopped:
            whys.append("%s/%s: %s" % (WALKS, walk.name, stopped.split(". The state then: ")[0]))
    return found, whys


def _first(found):
    """{condition: (recording, tick)}: the recording that comes to most of them tells of all that it comes to, and the others of what is left. So the minutes follow
    each other as they did for one who played, and Godot starts as seldom as it can."""
    first = {}
    for n in sorted(range(len(found)), key=lambda n: -len(found[n])):
        for one, tick in found[n].items():
            first.setdefault(one, (n, tick))
    return first


def _when(first, moments, ends, said):
    """{(recording, condition): the tick of its picture}: a good second after one came there, and before the next moment begins or the next thing is said."""
    at = {}
    for one, (n, tick) in first.items():
        after = min((other for where, other in first.values() if where == n and other > tick), default=ends[n] + 1)
        after = min(after, said[n].get(one, after))
        at[n, one] = max(1, min(tick + (LATER if moments[one]["great"] else AFTER), max(tick, after - 1), ends[n]))
    return at


def play(game_dir, report=print):
    """Play the game and look when one comes to each moment of its story, and what it looks like there. Returns what is wrong, as sentences. Raises Problem when nobody
    can play it at all: then all stays as it was."""
    import godot_run
    import story
    game = Path(game_dir).resolve()
    found = story.of(factory_common.own_game(game) or game)  # in the copy of a ticket: the story is the game's own (story.add)
    if not found or not found["moments"]:
        raise godot_run.Problem("this game has no story yet (%s)" % story.FILE)
    godot_run._its_own_copy(game)
    (game / FOLDER).mkdir(parents=True, exist_ok=True)
    try:
        with records.locked(game / FOLDER / "play", TURN):  # another piece may land while this one is being looked at
            return _play(game, found, report)
    except records.Busy:
        raise godot_run.Problem("the studio is playing this game already, and that takes longer than %d minutes" % (TURN // 60))


def _play(game, found, report):
    import godot_run
    moments, notes, wrong = [one for one in found["moments"] if one["reached"]], [], []
    with godot_run._Work() as work:
        tapes, whys = _recordings(game, work, notes)
        if not tapes:
            raise godot_run.Problem(NOBODY if not (game / WALKS).is_dir() and not (game / "SimTests/Measure.cs").is_file() else "nobody could play the game: " + "; ".join(whys))
        wrong += whys
        seen, said, unclear = godot_run.comes(game, work, [tape for _, tape in tapes], [one["reached"] for one in moments])
        raw = [Path(tape).read_bytes() for _, tape in tapes]
        first = _first(seen)
        ticks = {one["id"]: first[n][1] if n in first else None for n, one in enumerate(moments) if n not in unclear}
        records.write_atomic(game / PLAYED, (json.dumps(ticks, indent=1) + "\n").encode())
        ends = [json.loads(one)["ticks"] for one in raw]
        report("Played: %s." % ", ".join("%s (%.1f minutes)" % (name, end / MINUTE) for (name, _), end in zip(tapes, ends)))
        for n, one in enumerate(moments):
            if n in first:
                report("  %4.1f min  %s, with %s" % (first[n][1] / MINUTE, one["name"], tapes[first[n][0]][0]))
        never = [one["name"] for n, one in enumerate(moments) if n not in first and n not in unclear]
        if never:
            report("Nobody came to: %s" % ", ".join(never))
        has = {n: why.partition(". It has: ") for n, why in sorted(unclear.items())}
        wrong += ["`Reached: %s` of \"%s\" cannot be understood: %s. What is not built yet has no such line yet" % (moments[n]["reached"], moments[n]["name"], why[0]) for n, why in has.items()]
        names = max((why[2] for why in has.values()), key=len, default="")
        without = [one["name"] for one in found["moments"] if not one["reached"]]
        if without:
            report("Nobody can say when one comes to these, for they have no `Reached:` yet: %s" % ", ".join(without))
        if without or unclear:
            report("\n".join(line for line in notes if line.startswith("What changed in the state")))
        if names:
            report("The state has: " + names)
        wrong += _pictures(game, moments, first, ends, said, [tape for _, tape in tapes], raw, report)
    return wrong


def _age(file):
    try:
        return file.stat().st_mtime_ns
    except OSError:
        return None


def _pictures(game, moments, first, ends, said, tapes, raw, report):
    """Draw each moment that was reached, when its picture would be another one than the one that is there. Returns what was wrong."""
    import godot_run
    shows, made, wanted, at = godot_run.drawn_from(game), _read(game / MADE), {}, _when(first, moments, ends, said)
    of = {moments[one]["id"]: hashlib.sha256(raw[n] + ("%s %d" % (shows, tick)).encode()).hexdigest()[:16] for (n, one), tick in at.items()}
    for old in (game / FOLDER).glob("*.webp"):
        if old.stem not in of:
            records._past_a_meeting(lambda: old.unlink(missing_ok=True))
    for (n, one), tick in sorted(at.items()):
        name = moments[one]["id"]
        if made.get(name) != of[name] or not godot_run.whole(game / FOLDER / (name + ".webp")):
            wanted.setdefault(n, {}).setdefault(tick, []).append(name)
    wrong, drawn = [], 0
    if wanted:
        files = [(tapes[n], {tick: game / FOLDER / (names[0] + ".webp") for tick, names in its.items()}) for n, its in sorted(wanted.items())]
        before = {file: _age(file) for _, its in files for file in its.values()}  # the page shows the older ones until the new ones are there
        try:
            wrong = ["the pictures of the story: " + one for one in godot_run.stills(game, files)]
        except godot_run.Problem as e:
            wrong = ["no picture of the story was made: %s" % e]
        for file, age in before.items():
            if age is not None and _age(file) == age:  # it shows an older game, and would stay as if it were new
                records._past_a_meeting(lambda: file.unlink(missing_ok=True))
        for its in wanted.values():
            for names in its.values():
                there = game / FOLDER / (names[0] + ".webp")
                for name in names if there.is_file() else ():
                    drawn += 1
                    if name != names[0]:
                        godot_run._lay(there.read_bytes(), there.with_name(name + ".webp"), there.stat().st_mtime)
    kept = {name: its for name, its in of.items() if (game / FOLDER / (name + ".webp")).is_file()}
    records.write_atomic(game / MADE, (json.dumps(kept, indent=1) + "\n").encode())
    report("Pictures: %d new, %d as they were (%s)" % (drawn, len(kept) - drawn, game / FOLDER))
    return wrong
