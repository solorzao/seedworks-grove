#!/usr/bin/env python3
"""What a game is made of: its people, animals, buildings and things, its drawings, its sounds and tunes, each with a picture out of the game itself.

Controls: none of its own. It looks at a copy of the game and writes only below .studio/models of the game.
Principles: P5 (evidence: a picture is the thing itself, out of the running game), P6 (the person judges how it looks).

  python tools/models.py list <game_dir> [--json]      what it is made of, each with its id and the place in the code that makes it
  python tools/models.py show <game_dir> [<id> ...]    makes the pictures that are missing or out of date, or those of these ids anew

New versions of a model are made with `begin`, `keep`, `ask`, `take` and `versions`: tools/versions.py.

Both let the real game play its recording once, in a copy, without a picture of it, and change nothing in it. A game needs no list of its things: who stands
in its Space is asked where he was made, and that line of the game's own file gives the name. The same line many times is one thing with a count, or a
few kinds when these look different: the first says how many kinds there are, the others are `like` it. "more" says how many things are not in the list. The
drawings of Assets/Art are put together as the game draws them, and the sounds are those of `godot_run.py sounds`. tools/godot_models.cs does that.

.studio/models/models.json says what there is, and the pictures lie beside it, a folder for each id: turn.webp, a sheet of 24 sides, the front first,
poses.webp, how somebody stands, walks, sits and feels, and sound.wav. They are made once, and again only for what has changed. What a list names and
what has no picture yet has "turn", "poses" and "sound" all null. "of" of each is the print of the game that its pictures show, and "why" says in a
sentence for the person why there is nothing at all.

What one steers and whoever has a name comes first. Each lies there as soon as it is made, and `show` begins anew by itself until all are there: on a
quiet computer one takes two or three seconds, on a very busy one it took 38. Whoever ends it on its way loses nothing, and the next one goes on there.
Python stdlib only.
"""
import argparse
import colorsys
import contextlib
import hashlib
import json
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402,F401  (it also takes the `--as <role>` that a hook puts into an agent's command)
import godot_run  # noqa: E402
import records  # noqa: E402
import running  # noqa: E402
import styles  # noqa: E402

SCRIPT = Path(__file__).resolve().parent / "godot_models.cs"
IN_COPY = "Assets/Game/StudioModels.cs"
MODELS = ".studio/models"
LIMIT, ENOUGH = 540, 480  # seconds for one go, and after so many it ends by itself: an agent's shell ends after 600. The next go makes only the rest
PICTURES = (".svg", ".png", ".webp", ".jpg", ".jpeg", ".glb", ".gltf", ".obj")
WHY = ("This game paints all that you see with plain shapes while it runs, so it has no drawings or models of its own that could be shown here.",
       "This game has drawings of its own, but it uses them in a way that could not be followed, so they cannot be shown here one by one.")
DRAWS = re.compile(r"(?m)^(\s*public void Draw\(string name, Vector2 at, float turn[^)]*\)\s*\{)")  # in Assets/Game/Art.cs
SAYS = " StudioModels.Drew(name, at, turn, stretch, tint);"
KINDS = {"people": "People", "animals": "Animals", "buildings": "Buildings", "things": "Things", "drawings": "Drawings", "sounds": "Sounds", "music": "Music"}
SCENE = re.compile(r"(?i)\w.* (?:by|on|at|near|beside|behind|under|in) (?:the|a|an) (\w.*)")  # a method that builds the place of somebody: CatOnTheWell
DOES = re.compile(r"(?i)^(?:close|make|build|add|create) (?=\w)")  # CloseLamp draws the lamp from near
MANY = ((r"(?<=\w\w)ies$", "y"), (r"(?<=sh|ch|ss)es$", ""), (r"(?<=x)es$", ""), (r"(?<=\w\w[^siu])(?<!ve)s$", ""))  # a hundred trees are "Tree", and there are a hundred of it. Leaves stay leaves


MORE = "The game has %d more things than these. What matters most was taken first, so these are small ones"
LITTLE = ("far", "near", "small", "big", "large", "back", "front", "left", "right", "middle", "other", "open", "dark", "lit")  # says where or how, and not what
OF_KIT = {"Post": "Street lamp", "Halt": "Railway stop", "Drum": "Round thing"}  # what one sees of a piece of the kit whose name says little
HUES = ((0.03, "red"), (0.11, "orange"), (0.18, "yellow"), (0.45, "green"), (0.7, "blue"), (0.82, "purple"), (0.94, "pink"), (2, "red"))


def called(name, kind, count=1):
    """What a person calls it: the code says CatOnTheWell where it builds a well, and Houses where it builds one house five times."""
    if kind in ("people", "animals", "sounds", "music"):
        return name
    scene = SCENE.fullmatch(name) if kind != "drawings" else None
    name = DOES.sub("", scene[1] if scene else name, count=1)
    one = next((re.sub(ends, by, name) for ends, by in MANY if re.search(ends, name)), name) if count > 1 else name
    return one[:1].upper() + one[1:]


def _statement(game, where):
    """What stands in the game's own code at "Assets/Game/HarbourView.cs:244", until the statement ends. "" for what is no such place."""
    name, _, line = where.rpartition(":")
    try:
        lines = (Path(game) / name).read_text(encoding="utf-8-sig", errors="replace").splitlines()[int(line) - 1:][:7] if game and name.endswith(".cs") else []
    except (OSError, ValueError):
        return ""
    last = next((n for n, text in enumerate(lines) if re.sub(r"//.*", "", text).rstrip().endswith((";", "{"))), len(lines))
    return " ".join(re.sub(r"//.*", "", text).strip() for text in lines[:last + 1])


def colour(code):
    """The word for "f5f0e6", as one says it of a cat."""
    red, green, blue = (int(code[n:n + 2], 16) / 255 for n in (0, 2, 4))
    hue, light, full = colorsys.rgb_to_hls(red, green, blue)
    if light > 0.84 or light > 0.74 and full < 0.35:
        return "white"
    if light < 0.16 or light < 0.28 and full < 0.2:
        return "black"
    if full < 0.14:
        return "grey"
    warm = hue < 0.14 or hue > 0.94
    return "brown" if warm and light < 0.5 and full < 0.62 else next(word for ends, word in HUES if hue < ends)


def _told_apart(models, game=None):
    """What each is called. Where the name in the code says little, the drawing's file says more, or the piece of the kit that it is. Of two of the same name
    a drawing has what its file says beyond that, an animal or a thing its colour, and everything else its number."""
    names, plain = [], []
    for one in models:
        name = one["name"] if one["kind"] in ("sounds", "music") or not re.search(r"-\d+$", one["id"]) else re.sub(r" \d+$", "", one["name"])
        family = one.get("like") or one["id"]
        name = called(name, one["kind"], sum(other["count"] for other in models if family in (other["id"], other.get("like"))))
        words = " ".join(word for word in Path(one["from"]).stem.split("-") if len(word) > 1)
        if one["kind"] == "drawings" and name.lower() in LITTLE and words.lower().startswith(name.lower() + " "):
            name = words[:1].upper() + words[1:]
        plain.append(OF_KIT.get(name, name) if one["kind"] in ("things", "buildings") and ".%s(" % name in _statement(game, one["from"]) else name)
    for one, name in zip(models, plain):
        twins = [other for other, its in zip(models, plain) if (other["kind"], its) == (one["kind"], name)]
        if one["kind"] == "drawings" and (one["kind"], name) in names:
            words = " ".join(word for word in Path(one["from"]).stem.split("-") if len(word) > 1)
            name += ", " + words[len(name):].strip() if words.lower().startswith(name.lower() + " ") else ""
        elif one["kind"] in ("animals", "things", "buildings") and len(twins) > 1 and not any(other.get("like") for other in twins):
            tints = {other["id"]: colour(other["tint"]) if re.fullmatch("[0-9a-f]{6}", other.get("tint", "")) else "" for other in twins}
            mine = tints[one["id"]]
            name = "%s %s" % (mine.capitalize(), name.lower()) if mine and list(tints.values()).count(mine) == 1 else name
        number, first = 1, name
        while (one["kind"], name) in names:
            number += 1
            name = "%s %d" % (first, number)
        names.append((one["kind"], name))
    return [name for _, name in names]


def _print_of(folder, names):
    return hashlib.sha256(json.dumps([[name, hashlib.sha256((folder / name).read_bytes()).hexdigest()] for name in names]).encode()).hexdigest()[:16]


def print_of(game):
    """A fingerprint of all that could make a picture look different: what the game draws, sounds and does, and this tool. When only the tool has given
    other names, the list is made anew, and each picture stays: what it goes by is its own print, with `_kit`."""
    names = [name for name in godot_run._names(game) if name.startswith("Assets/") and not name.startswith(("Assets/Tests/", "Assets/Editor/"))
             and not name.endswith((".uid", ".import"))]
    return hashlib.sha256((_print_of(game, names) + _print_of(SCRIPT.parent, [SCRIPT.name, Path(__file__).name])).encode()).hexdigest()[:16]


def _kit(game):
    """Of the kit, the style and this tool: when they change, everybody may walk or look in another way."""
    its = [name for name in godot_run._names(game) if name.startswith(godot_run.KIT + "/") and name.endswith(".cs") or name == styles.STYLE]
    return _print_of(game, its) + _print_of(SCRIPT.parent, [SCRIPT.name])


def read(game_dir):
    """models.json of a game, or None when nobody has made it yet."""
    try:
        said = json.loads((Path(game_dir) / MODELS / "models.json").read_text(encoding="utf-8"))
        return said if isinstance(said, dict) and isinstance(said.get("models"), list) else None
    except (OSError, ValueError):
        return None


def up_to_date(game_dir):
    """Is every picture there, and of the game as it is now?"""
    said = read(game_dir)
    return bool(said) and said.get("of") == print_of(Path(game_dir)) and all(
        one.get("of") == said["of"] and _files(Path(game_dir) / MODELS, one) for one in said["models"])


def being_made(game_dir):
    """Is somebody making the pictures of this game at this moment?"""
    folder = Path(game_dir) / MODELS
    if not folder.is_dir():
        return False
    try:
        with records.locked(folder / "models.json", 0):
            return False
    except OSError:
        return True


def _rules(game):
    return _print_of(game, sorted("Assets/Sim/" + path.name for path in (game / "Assets/Sim").glob("*.cs")))


def _recording(game, work, report):
    """A recording in which as much as possible comes up: that of a played round, or what there is. A ticket's copy has none of its own, for git does not
    keep them, so it takes those of its game while the rules are the same: else what comes late in the game would be missing in there."""
    home = factory_common.own_game(game)
    home = home if home and _rules(home) == _rules(game) else game
    its = next((path for path in (game / godot_run.ROUND, home / godot_run.ROUND) if path.is_file()), game / godot_run.ROUND)
    if its.is_file() and its.stat().st_mtime >= max((path.stat().st_mtime for path in (its.parent.parent / "Assets/Sim").glob("*.cs")), default=0):
        return its
    others = [path for top in dict.fromkeys((game, home)) for path in (top / ".studio/walk.json", *sorted((top / "tests/tapes").glob("*.json"))) if path.is_file()]
    try:
        if not (game / "Assets/Sim/Sketch.cs").is_file():
            tape, _, _ = godot_run._round(game, work, None, 1, lambda line: None)
            others.append(Path(tape))
        elif its.is_file():
            others.append(its)
    except (godot_run.Problem, OSError):
        pass  # then what there is has to do

    def ticks(path):
        try:
            return int(json.loads(path.read_text(encoding="utf-8-sig"))["ticks"])
        except (OSError, ValueError, KeyError, TypeError):
            return 0
    best = max(others, key=ticks, default=None)
    if best is None or not ticks(best):
        report("There is no recording of this game, so only what is there from its beginning is found")
        return None
    return best


def _laid(to):
    """Lay the tool into the copy, and let Art say what it draws."""
    shutil.copyfile(SCRIPT, to / IN_COPY)
    art = to / "Assets/Game/Art.cs"
    if art.is_file():
        text = art.read_bytes().decode("utf-8", "surrogateescape")
        found = DRAWS.search(text)
        if found and "stretch" in found[1] and "tint" in found[1]:
            art.write_bytes((text[:found.end()] + SAYS + text[found.end():]).encode("utf-8", "surrogateescape"))


def make(game_dir, ids=None, into=None, draw=True, report=godot_run._say):
    """Let the game begin in a copy and make the pictures that are missing or out of date, or those of `ids` anew. Returns what models.json then
    says. Each one lies there as soon as it is made. What a go has no time for, or a Godot that crashed has left, the next go makes, until all are
    there or one makes nothing new. `into`: another folder than .studio/models of the game, for a version of a model."""
    game, godot = godot_run._game(game_dir, True), godot_run._godot()
    godot_run._its_own_copy(game)
    folder = Path(into) if into else game / MODELS
    folder.mkdir(parents=True, exist_ok=True)
    with records.locked(folder / "models.json", 1), godot_run._Work() as work, contextlib.ExitStack() as stack:
        with contextlib.suppress(records.Busy):  # somebody waits for these, so they wait for nothing. But what comes later waits for them
            stack.enter_context(running.in_line())
        since = time.monotonic()
        of, kit = print_of(game), _kit(game)
        said = {"made": "", "of": of, "why": "", "more": 0, "models": []}
        old = {one["id"]: one for one in ((read(game) or {}).get("models", ()) if not into else ())}
        out, made, amiss = work / "out", set(), set()
        out.mkdir()
        tape = _recording(game, work, report)
        godot_run._must(godot_run.prepare(godot, game, work / "game", keep=True, tape=True, sounds=(game / godot_run.KIT / "Waves.cs").is_file(), models=_laid))
        also = godot_run._apart(work / "home")
        if tape:
            held = godot_run._Recorded(tape, lambda line: None)
            also = {**held.put_into(work / "game", work / "home"), "STUDIO_TICKS": str(held.ticks)}

        def save():
            said["made"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            records.write_atomic(folder / "models.json", (json.dumps(said, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))

        def listen(line):
            word, _, rest = line.removeprefix("@ ").partition(" ") if line.startswith("@ ") else ("", "", "")
            if word == "more":
                said["more"] = int(rest)
            elif word == "list":
                said["models"] = [{**one, **{key: old.get(one["id"], {}).get(key) for key in ("turn", "poses", "sound")},
                                   **{key: old.get(one["id"], {}).get(key, "") for key in ("size", "print", "of")}} for one in json.loads(rest)]
                for one, name in zip(said["models"], _told_apart(said["models"], game)):
                    one["name"] = name
                save()
            elif word == "model":
                one = json.loads(rest)
                for path in sorted((out / one["id"]).glob("*")):
                    (folder / one["id"]).mkdir(exist_ok=True)
                    new = folder / one["id"] / (path.name + ".new")
                    shutil.copyfile(path, new)
                    records._past_a_meeting(lambda: new.replace(folder / one["id"] / path.name))
                for there in said["models"]:
                    if there["id"] == one["id"]:
                        there.update({key: value for key, value in one.items() if value is not None and key != "name"}, of=of)
                        report("%s (%s)%s" % (there["name"], one["id"], "" if one["turn"] or one["poses"] or one["sound"] else ": as it was"))
                made.add(one["id"])
                save()
            elif word == "amiss":
                amiss.add(rest.partition(" ")[0])
                report("No picture of %s: %s" % tuple(rest.split(" ", 1)))

        def behind():
            return [one["id"] for one in said["models"] if one["id"] not in made | amiss and (not ids or one["id"] in ids)] if draw else []
        cmd = [*godot_run._screen(), godot, "--path", str(work / "game"), "--log-file", str(work / "godot.log"), "--audio-driver", "Dummy", "--disable-vsync",
               "--resolution", "960x540", "--fixed-fps", "60", "--script", "res://" + IN_COPY, "--", "--out=%s" % out, "--had=%s" % (work / "had.json"), "--kit=" + kit,
               "--seconds=%d" % ENOUGH]
        while True:
            before = len(made)
            (work / "had.json").write_text(json.dumps({key: one["print"] for key, one in old.items() if one.get("print") and _files(folder, one)}), encoding="utf-8")
            ran = godot_run.run([*cmd, *(["--only=" + ",".join(behind() or ids)] if ids else []), *([] if draw else ["--list"])], work / "game", LIMIT, listen, also=also)
            left = behind()
            if not left or len(made) == before:
                break
            report("%d of %d are there, and the others follow. Who ends this now loses nothing: the same command goes on from here" % (
                len(said["models"]) - len(left), len(said["models"])))
            old = {one["id"]: one for one in said["models"]}
        ran.out = "".join(line + "\n" for line in ran.out.splitlines() if not line.startswith("@ "))
        problem = godot_run.verdict(ran, "the game")
        if problem and not said["models"]:
            raise godot_run.Problem(problem, godot_run._said(ran))
        if not into:
            there = {one["id"] for one in said["models"]}
            for gone in folder.iterdir():  # what the game no longer has, but never a version that somebody may still take
                if gone.is_dir() and gone.name not in there and said["models"] and not any(path.is_dir() for path in gone.iterdir()):
                    shutil.rmtree(gone, ignore_errors=True)
        if not said["models"]:
            said["why"] = WHY[any(name.startswith("Assets/") and name.lower().endswith(PICTURES) for name in godot_run._names(game))]
            save()
            report(said["why"])
        elif left:
            report("PROBLEM: %d of %d have no picture yet, and a new go made none: %s" % (len(left), len(said["models"]), problem or "the time was not enough for one"))
        elif problem:
            report("Meanwhile " + problem)
        if said["more"]:
            report(MORE % said["more"])
        report("%d in all, after %d seconds" % (len(said["models"]), time.monotonic() - since))
        return said


def _files(folder, one):
    """Do all pictures of this one lie there?"""
    names = [name for key, name in (("turn", "turn.webp"), ("poses", "poses.webp"), ("sound", "sound.wav")) if one.get(key)]
    return bool(names) and all((folder / one["id"] / name).is_file() for name in names)


def told(said):
    """What a game is made of, in lines."""
    lines = []
    for kind, title in KINDS.items():
        some = [one for one in said["models"] if one["kind"] == kind]
        if some:
            lines.append(title)
            lines += ["  %-18s %s%s%s   %s" % (one["id"], one["name"], " x %d" % one["count"] if one["count"] > 1 else "", ", " + one["size"] if one["size"] else
                                                ", %s seconds" % one["sound"]["seconds"] if one["sound"] else "",
                                                one["from"] + (", another kind of %s" % one["like"] if one.get("like") else "")) for one in some]
    if said.get("more"):
        lines.append(MORE % said["more"])
    return lines or [said.get("why") or "Nothing was found in this game that could be shown one by one."]


def main(argv=None):
    import versions  # here, for it takes the pictures from this file
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in versions.COMMANDS:
        return versions.main(argv)
    ap = argparse.ArgumentParser(description="What a game is made of, and its pictures.")
    sub = ap.add_subparsers(dest="command", required=True)
    one = sub.add_parser("list", help="what the game is made of, with the place in the code that makes each")
    one.add_argument("game_dir")
    one.add_argument("--json", action="store_true", help="as models.json has it")
    one = sub.add_parser("show", help="make the pictures that are missing or out of date, in .studio/models of the game")
    one.add_argument("game_dir")
    one.add_argument("ids", nargs="*", help="only these, and anew")
    args = ap.parse_args(argv)
    try:
        game = godot_run._game(args.game_dir, True)
        if args.command == "list":
            said = read(game)
            if not said or said.get("of") != print_of(game):
                said = make(game, draw=False, report=lambda line: print(line, file=sys.stderr))
            print(json.dumps(said, indent=1, ensure_ascii=False) if args.json else "\n".join(told(said)))
            return 0
        if not args.ids and up_to_date(game):
            print("The pictures show the game as it is: %s" % (game / MODELS))
            return 0
        said = make(game, args.ids or None)
        unknown = set(args.ids) - {one["id"] for one in said["models"]}
        if unknown:
            print("PROBLEM: there is no %s in this game. `python tools/models.py list` says what there is" % " and no ".join(sorted(unknown)), file=sys.stderr)
            return 1
        return 0 if all(one.get("of") == said["of"] for one in said["models"] if not args.ids or one["id"] in args.ids) else 1
    except records.Busy:
        print("PROBLEM: somebody is making the pictures of this game at this moment", file=sys.stderr)
        return 1
    except (godot_run.Problem, OSError) as e:
        if getattr(e, "said", ""):
            print(godot_run._shortened(e.said), file=sys.stderr)
        print("PROBLEM: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
