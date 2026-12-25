"""Facts about a game's Godot project that decide which techniques fit.

Controls: C25 (request contract: a technique's required facts must match these), C7 (static
gate: game.json may not contradict the project).
Principles: P3 (read the project, do not ask or guess), P5 (evidence).

Everything is read from files: game.json, Game.csproj, and what Godot wrote (project.godot and
the scenes). Nothing here runs Godot or .NET, and nothing here raises on a missing, unreadable or
malformed file: a fact that cannot be read is None and is reported, so callers stop instead of
guessing.

  python tools/project_facts.py <game_dir>

Prints the facts as JSON. Exit 0 when every fact was read and game.json agrees with the
project, 1 when there are problems (printed to stderr), 2 on a usage error.

Moving a game to another version of Godot touches three places: game.json, the Sdk of
Game.csproj, and project.godot, which Godot changes itself when it opens the game. One that is
forgotten shows in `drift`, and so does a title or a renderer that was changed in one place only.
Python stdlib only.
"""
import itertools
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402,F401  (it takes the `--as <role>` that a hook puts into an agent's command)
import game_schema  # noqa: E402

RENDERERS = ("forward_plus", "mobile", "gl_compatibility")
BOOT = "Assets/Scenes/Boot.tscn"  # its one node starts the game, which makes everything else in code

# In every message here <game> stands for the folder of the game, until the message is passed on.
SETUP = "`python tools/godot_run.py setup <game>`"
EDIT = "`python tools/godot_run.py edit <game> <script.gd>`"

# fact -> what to do when it cannot be read.
HINTS = {
    "engine": "game.json must state it as text",
    "editor_version": "the first line of Game.csproj must name it, as in Sdk=\"Godot.NET.Sdk/4.8.0\"",
    "renderer": "project.godot must be there and name one of %s, or none" % ", ".join(RENDERERS),
    "has_scene_objects": f"there is no scene file under Assets/: put it back from git. For a new game {SETUP} makes the first one",
}

_COMMENT = re.compile(r"<!--.*?-->", re.S)
_SDK = re.compile(r"""<Project\s[^>]*\bSdk\s*=\s*(["'])Godot\.NET\.Sdk/(.*?)\1""")


def _read(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None


def _game_json(game_dir):
    try:
        data = json.loads(_read(Path(game_dir) / "game.json") or "")
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _text(value):
    return value if isinstance(value, str) and value.strip() else None


def _setting(game_dir, name):
    """What project.godot says for a setting, without the quotes of a text; "" when it says nothing, None when it cannot be read.

    Only Godot writes that file (C24), each setting on a line of its own. C8 --godot starts the game with it, so a file that is
    damaged is seen there and not here. A file beside it that wins over it is refused as a whole (`drift`).
    """
    text = _read(Path(game_dir) / "project.godot")
    if text is None:
        return None
    found = re.search(r'^%s=(?:"((?:[^"\\]|\\.)*)"|(.*))' % re.escape(name), text, re.M)
    if not found:
        return ""
    return found[2] if found[1] is None else re.sub(r"\\(.)", r"\1", found[1])


def renderer(game_dir):
    """One of RENDERERS, or None when it cannot be read or is none of them. Without a line it is the first, Godot's own choice."""
    named = _setting(game_dir, "renderer/rendering_method")
    return (named or RENDERERS[0]) if named is not None and (named or RENDERERS[0]) in RENDERERS else None


def _sdk(game_dir):
    """The version of Godot.NET.Sdk in Game.csproj. ValueError says what is wrong and what to do."""
    text = _read(Path(game_dir) / "Game.csproj")
    if text is None:
        raise ValueError("Game.csproj cannot be read: put the last good one back from git")
    sdk = _SDK.search(_COMMENT.sub("", text))
    if not sdk or not sdk[2].strip():
        raise ValueError("Game.csproj does not name a version of Godot.NET.Sdk: " + HINTS["editor_version"])
    return sdk[2]


def editor_version(game_dir):
    """The exact version of Godot that the game is built with, e.g. '4.8.0', or None. project.godot says only 4.8."""
    try:
        return _sdk(game_dir)
    except ValueError:
        return None


def _holds_nodes(scene, count):
    """True when a scene file holds that many nodes. It is read only as far as the last one asked for.

    A scene can be very large, the dashboard asks this every few seconds, and on Windows no
    other program can replace a file while it is open here.
    """
    if scene.suffix == ".scn":  # not a text; nobody saves a scene without a node
        return True
    try:
        with open(scene, encoding="utf-8-sig", errors="replace") as lines:
            nodes = itertools.islice((line for line in lines if line.startswith("[node ")), count)
            return sum(1 for _ in nodes) == count
    except OSError:
        return False


def has_scene_objects(game_dir):
    """True when something is laid out in a scene file; None when there are no scenes.

    The one node of the boot scene does not count: it only starts the game.
    """
    boot = Path(game_dir) / BOOT
    try:
        scenes = sorted(p for p in (Path(game_dir) / "Assets").rglob("*") if p.suffix in (".tscn", ".scn") and p.is_file())
    except OSError:
        scenes = []
    if not scenes:
        return None
    return any(_holds_nodes(s, 2 if s == boot else 1) for s in scenes)


def _shown(game_dir):
    """The folder of a game as a command takes it: from the working folder when it lies below that."""
    game, here = Path(game_dir).resolve(), Path.cwd().resolve()
    name = game.relative_to(here).as_posix() if game.is_relative_to(here) else str(game)
    return name if re.fullmatch(r"[A-Za-z0-9_./-]+", name) else f'"{name}"'


def gather(game_dir):
    """Return (facts, problems). problems names every fact that could not be read, and then what `drift` finds.

    Facts are plain JSON values: text, true/false, or None for unknown.
    """
    game, hints = _game_json(game_dir), dict(HINTS)
    if not game:  # nothing stands in it, or it cannot be read at all
        hints["engine"] = game_schema.validate_file(Path(game_dir) / "game.json")[0]
    try:
        _sdk(game_dir)
    except ValueError as e:
        hints["editor_version"] = str(e)
    facts = {
        "engine": _text(game.get("engine")),
        "editor_version": editor_version(game_dir),
        "renderer": renderer(game_dir),
        "has_scene_objects": has_scene_objects(game_dir),
    }
    problems = ["cannot determine '%s': %s" % (name, hints[name].replace("<game>", _shown(game_dir)))
                for name, value in facts.items() if value is None]
    return facts, problems + drift(game_dir)


def drift(game_dir):
    """Problems where game.json states a fact the project contradicts, and what to do; empty means they agree.

    What game.json does not state is not compared, and what is wrong with game.json itself is for game_schema to say.
    """
    game, problems, shown = _game_json(game_dir), [], _shown(game_dir)
    wanted, title, declared = game.get("godot_version"), _text(game.get("title")), game.get("renderer")
    short = re.fullmatch(r"([0-9]+\.[0-9]+)\.[0-9]+", wanted) if isinstance(wanted, str) else None
    if short:
        try:
            sdk = _sdk(game_dir)
            if sdk != wanted:
                problems.append(f'Game.csproj is for Godot {sdk}, game.json says {wanted}: correct the first line of Game.csproj, '
                                f'Sdk="Godot.NET.Sdk/{wanted}", or godot_version in game.json')
        except ValueError as e:
            problems.append(str(e))
    problems += [f"{other} is there, and Godot takes settings out of it before those of project.godot: no command of the studio makes "
                 "such a file, so delete it" for other in ("override.cfg", "project.binary") if (Path(game_dir) / other).exists()]
    name = _setting(game_dir, "config/name")
    if name is None:
        gone = f"project.godot cannot be read: put it back from git. For a new game {SETUP} makes it"
        return problems + ([gone.replace("<game>", shown)] if short or title or declared else [])
    if short:
        versions = re.findall(r'"([0-9]+\.[0-9]+)"', _setting(game_dir, "config/features"))
        if versions != [short.group(1)]:
            problems.append(f"project.godot is from Godot {' and '.join(versions) or 'of an unknown version'}, game.json says {wanted}: "
                            + f"run {SETUP}, or correct godot_version in game.json".replace("<game>", shown))
    if title and name != title:
        problems.append(f"game.json says title {json.dumps(title)} but the window is called {json.dumps(name)}: "
                        + f"run {SETUP}".replace("<game>", shown) + ", or correct title in game.json" * bool(name))
    named = _setting(game_dir, "renderer/rendering_method") or RENDERERS[0]
    if declared and named != declared:
        ways = [f'run {EDIT} with a script that calls ProjectSettings.set_setting("rendering/renderer/rendering_method", "{declared}") '
                'and ProjectSettings.save()'.replace("<game>", shown)] if declared in RENDERERS else []
        ways += ["correct renderer in game.json"] if not ways or named in RENDERERS else []
        problems.append(f"game.json says renderer {declared!r} but the project uses {named!r}: " + ", or ".join(ways))
    return problems


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if list(argv) in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    if len(argv) != 1:
        sys.stderr.write("usage: python tools/project_facts.py <game_dir>\n")
        return 2
    facts, problems = gather(argv[0])
    print(json.dumps(facts, indent=2))
    for p in problems:
        sys.stderr.write("PROBLEM %s\n" % p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
