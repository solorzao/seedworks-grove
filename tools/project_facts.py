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
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402,F401  (it takes the `--as <role>` that a hook puts into an agent's command)
import game_schema  # noqa: E402

RENDERERS = ("forward_plus", "mobile", "gl_compatibility")
NAME = "application/config/name"
METHOD = "rendering/renderer/rendering_method"
# A setting can have further lines that count on some computers only, such as rendering_method.web. A game for the desktop
# never runs on these. For the first two Godot has a renderer of its own, also when the file says nothing about them.
ELSEWHERE = ("mobile", "web", "android", "ios", "visionos", "web_android", "web_ios", "web_linuxbsd", "web_macos", "web_windows")
BOOT = "Assets/Scenes/Boot.tscn"  # its one node starts the game, which makes everything else in code

# In every message here <game> stands for the folder of the game, until the message is passed on.
SETUP = "`python tools/godot_run.py setup <game>`"
EDIT = "`python tools/godot_run.py edit <game> <script.gd>`"
BY_HAND = "a person does that by hand, for no command of the studio changes that file"

# fact -> what to do when it cannot be read.
HINTS = {
    "engine": "game.json must state it as text",
    "editor_version": "the first line of Game.csproj must name it, as in Sdk=\"Godot.NET.Sdk/4.8.0\"",
    "renderer": "project.godot must name one of %s, and the same one for every desktop computer" % ", ".join(RENDERERS),
    "has_scene_objects": f"there is no scene file under Assets/: put it back from git. For a new game {SETUP} makes the first one",
}

_COMMENT = re.compile(r"<!--.*?-->", re.S)
_SDK = re.compile(r"""<Project\s[^>]*\bSdk\s*=\s*(["'])Godot\.NET\.Sdk/(.*?)\1""")

# The pieces of a project.godot. A text may go on over several lines and hold anything, also what looks like a [section].
# Behind a \u in it stand four digits and behind a \U six, or Godot gives up on the whole file.
_BLANK = re.compile(r"(?:[\x01-\x20]+|;[^\n]*)*")
_QUOTED = r'"([^"\\]*(?:\\(?:[^uU]|u[0-9a-fA-F]{4}|U[0-9a-fA-F]{6})[^"\\]*)*)"'
_TEXT = re.compile("[&@]?" + _QUOTED)
_SECTION = re.compile(r"\[([^\]\\]*(?:\\.[^\]\\]*)*)\]", re.S)
_NUMBER = re.compile(r"-?[0-9]+(?:\.[0-9]*)?(?:e[+-]?[0-9]*)?|#[0-9a-fA-F]*(?![0-9a-fA-F]|\Z)")  # or a color, as in #ff8800
_WORD = re.compile(r"-?[A-Za-z_][A-Za-z_0-9]*")
_BRACKET = re.compile(r";[^\n]*|" + _QUOTED + r'|(?P<open>[(\[{])|(?P<close>[)\]}])|(?P<torn>")')
_ESCAPE = re.compile(r"\\(?:u([0-9a-fA-F]{4})|U([0-9a-fA-F]{6})|(.))", re.S)
_ESCAPED = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r"}
# The words that are a value for Godot 4.8.0, and those that are one with a bracket behind them, old names among them.
_ALONE = ("true", "false", "null", "nil", "inf", "-inf", "inf_neg", "nan")
_KINDS = frozenset("""AABB Array Basis ByteArray Callable Color ColorArray Dictionary ExtResource FloatArray IntArray Matrix3 Matrix32
    NodePath Object PackedByteArray PackedColorArray PackedFloat32Array PackedFloat64Array PackedInt32Array PackedInt64Array PackedIntArray
    PackedRealArray PackedStringArray PackedVector2Array PackedVector3Array PackedVector4Array Plane PoolByteArray PoolColorArray
    PoolIntArray PoolRealArray PoolStringArray PoolVector2Array PoolVector3Array Projection Quat Quaternion RID Rect2 Rect2i Rect3
    Resource Signal StringArray SubResource Transform Transform2D Transform3D Vector2 Vector2Array Vector2i Vector3 Vector3Array Vector3i
    Vector4 Vector4i""".split())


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


def _torn(text, at, what):
    return ValueError("line %d: %s" % (text.count("\n", 0, at) + 1, what))


def _after_bracket(text, at):
    """Where the bracket that opens at `at` is closed again."""
    closes = []
    for piece in _BRACKET.finditer(text, at):
        if piece["open"]:
            closes.append({"(": ")", "[": "]", "{": "}"}[piece["open"]])
        elif piece["torn"] or piece["close"] and piece["close"] != closes.pop():
            break
        if not closes:
            return piece.end()
    raise _torn(text, at, "a bracket or a text in it that does not end")


def _after_value(text, at):
    """Where the value that begins at `at` ends: "text", 4, true, [..], {..}, PackedStringArray(..), Array[int]([..])."""
    plain, word = _TEXT.match(text, at) or _NUMBER.match(text, at), _WORD.match(text, at)
    if plain or word and word[0] in _ALONE:
        return (plain or word).end()
    if text.startswith(("[", "{"), at):
        return _after_bracket(text, at)
    if not word or word[0] not in _KINDS:
        raise _torn(text, at, "a text without its two quotes, or none of Godot's values")
    at = word.end()
    for opens in "[(" if word[0] in ("Array", "Dictionary") else "(":
        at = _BLANK.match(text, at).end()
        if not text.startswith(opens, at):
            raise _torn(text, word.start(), "%s without its brackets" % word[0])
        at = _after_bracket(text, at)
    return at


def _unescaped(quoted):
    """What a match of _TEXT says. Godot 4.8.0 spoils a letter beyond ASCII that stands there as \\u00e9; it never writes one so."""
    def one(escape):
        code = escape[1] or escape[2]
        if code:
            return chr(int(code, 16)) if int(code, 16) < 128 else "\ufffd"
        return _ESCAPED.get(escape[3], escape[3])
    return _ESCAPE.sub(one, quoted[1])


def _settings(text):
    """{"application/config/name": "Pong", ...}: what a project.godot says. A value that is no text is given as it is written,
    and None stands for null, which takes a setting back.

    It is read the way Godot 4.8.0 reads it: a name goes on up to its "=", whatever blanks and line ends are in it, and of
    two lines for one setting the later counts. ValueError, with the line, when the file is damaged. Of what stands in a
    bracket only the texts and the closing are looked at: Godot also gives up when a comma is missing there, when it does
    not know a word, or when a Vector2 has three numbers.
    """
    if "\0" in text:
        raise _torn(text, text.index("\0"), "a character that no text holds")
    found, section, name, at = {}, "", "", 0
    while at < len(text):
        if text[at] == ";":
            at = _BLANK.match(text, at).end()
        elif text[at] == "[" and not name:
            tag = _SECTION.match(text, at)
            if not tag:
                raise _torn(text, at, "a section that does not end")
            section, at = tag[1].strip(), tag.end()
        elif text[at] == '"':
            quoted = _TEXT.match(text, at)
            if not quoted:
                raise _torn(text, at, "a text that does not end")
            name, at = _unescaped(quoted), quoted.end()
        elif text[at] == "=":
            begins = _BLANK.match(text, at + 1).end()
            at = _after_value(text, begins)
            value, setting, name = text[begins:at], f"{section}/{name}" if section else name, ""
            quoted = _TEXT.fullmatch(value)
            found[setting] = _unescaped(quoted) if quoted else None if value in ("null", "nil") else value
        else:
            name += text[at] if text[at] > " " else ""
            at += 1
    return found


def _project(game_dir):
    """The settings that Godot goes by, and for each of them the file that it is from. ValueError says what is wrong and what to do.

    What override.cfg says wins, when there is one, and over that the file whose name a setting gives. When that begins with
    user:// it lies on the player's computer and is no part of the project.
    """
    game, found, source = Path(game_dir), {}, {}

    def read(name, else_do):
        try:  # as bytes: Python would make line ends of what is none for Godot. A byte order mark is a letter for it, too
            says = _settings((game / name).read_bytes().decode("utf-8"))
        except (OSError, ValueError) as e:
            why = "it is not UTF-8" if isinstance(e, UnicodeDecodeError) else getattr(e, "strerror", None) or str(e)
            raise ValueError(f"{name} cannot be read ({why}): {else_do}") from e
        for setting, value in says.items():
            found[setting], source[setting] = value, name
            if value is None:
                del found[setting], source[setting]

    if (game / "project.binary").exists():
        raise ValueError("project.binary is there, and Godot takes the settings out of it and not out of project.godot: "
                         f"delete it ({BY_HAND})")
    if not (game / "project.godot").exists():
        raise ValueError(f"project.godot is not there: put it back from git. For a new game {SETUP} makes it")
    read("project.godot", "put the last good one back from git")
    if found.get("application/config/disable_project_settings_override", "false") == "false":
        if (game / "override.cfg").exists():
            read("override.cfg", f"mend it or delete it ({BY_HAND})")
        further = found.get("application/config/project_settings_override", "").removeprefix("res://")
        if further and "://" not in further and (game / further).exists():
            read(further, "mend it or delete it")
    return found, source


def _named(project, setting, otherwise):
    """{"": what the project says for a setting, ".windows": what it says for Windows alone, ...}, desktop computers only."""
    named = {"": project.get(setting, otherwise)}
    for line, value in project.items():
        only = line[len(setting):] if line.startswith(setting + ".") else ""
        if set(only.split(".")[1:]) - set(ELSEWHERE):
            named[only] = value
    return named


def renderer(game_dir):
    """One of RENDERERS, or None when it cannot be read, is none of them, or is not the same on every desktop computer."""
    try:
        named = set(_named(_project(game_dir)[0], METHOD, RENDERERS[0]).values())  # the first is Godot's own choice
    except ValueError:
        return None
    return named.pop() if len(named) == 1 and named <= set(RENDERERS) else None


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
    for name, read in (("editor_version", _sdk), ("renderer", _project)):
        try:
            read(game_dir)
        except ValueError as e:
            hints[name] = str(e)
    facts = {
        "engine": _text(game.get("engine")),
        "editor_version": editor_version(game_dir),
        "renderer": renderer(game_dir),
        "has_scene_objects": has_scene_objects(game_dir),
    }
    problems = ["cannot determine '%s': %s" % (name, hints[name].replace("<game>", _shown(game_dir)))
                for name, value in facts.items() if value is None]
    return facts, problems + drift(game_dir)


def _looks(title):
    """A title without what nobody sees in it, so that two that look the same are the same."""
    return "".join(c for c in unicodedata.normalize("NFC", title) if not c.isspace() and unicodedata.category(c) != "Cf")


def _others(named, stated, quoted):
    """What the project says that game.json does not, as in `"Pong" and "Old Pong" for windows`."""
    return " and ".join(quoted(value) + (only and " for " + only[1:]) for only, value in named.items() if value != stated)


def _to_do(setting, named, stated, source):
    """What makes the project say what game.json does. `named` is from `_named`, and `source` says which file a line is in."""
    steps, calls, elsewhere = [], [], {}
    for only, value in named.items():
        line = setting + only
        if value == stated:
            continue
        if source.get(line, "project.godot") != "project.godot":
            elsewhere.setdefault(source[line], []).append(line)
        elif setting == NAME and not only:
            steps.append(f"run {SETUP}")
        else:
            calls.append('ProjectSettings.set_setting("%s", %s)' % (line, "null" if only else json.dumps(stated)))
    if calls:
        steps.append(f"run {EDIT} with a script that calls {', '.join(calls)} and ProjectSettings.save()")
    for name, lines in elsewhere.items():
        steps.append(f"take {' and '.join(lines)} out of {name}, which wins over project.godot, or delete that file"
                     + (f" ({BY_HAND})" if name == "override.cfg" else ""))
    return ", and ".join(steps)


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
    try:
        project, source = _project(game_dir)
    except ValueError as e:
        return problems + ([str(e).replace("<game>", shown)] if short or title or declared else [])
    if short:
        versions = re.findall(r'"([0-9]+\.[0-9]+)"', project.get("application/config/features", ""))
        if versions != [short.group(1)]:
            problems.append(f"project.godot is from Godot {' and '.join(versions) or 'of an unknown version'}, game.json says {wanted}: "
                            + f"run {SETUP}, or correct godot_version in game.json".replace("<game>", shown))
    named = _named(project, NAME, "")
    if title and any(name != title for name in named.values()):
        alike = any(name != title and _looks(name) == _looks(title) for name in named.values())
        said = _others(named, title, lambda name: json.dumps(name, ensure_ascii=alike))
        problems.append("game.json says title %s but the window is called %s: %s%s"
                        % (json.dumps(title, ensure_ascii=alike),
                           said + " (they look the same, but a blank or a letter differs)" * alike,
                           _to_do(NAME, named, title, source).replace("<game>", shown),
                           ", or correct title in game.json" if len(set(named.values())) == 1 and _text(named[""]) else ""))
    named = _named(project, METHOD, RENDERERS[0])
    if declared and any(value != declared for value in named.values()):
        ways = [_to_do(METHOD, named, declared, source).replace("<game>", shown)] if declared in RENDERERS else []
        if not ways or len(set(named.values())) == 1 and named[""] in RENDERERS:
            ways.append("correct renderer in game.json")
        problems.append("game.json says renderer '%s' but the project uses %s: %s"
                        % (declared if isinstance(declared, str) else json.dumps(declared),
                           _others(named, declared, "'{}'".format), ", or ".join(ways)))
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
