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

RENDERERS = ("forward_plus", "mobile", "gl_compatibility")
METHOD = "rendering/renderer/rendering_method"
# A setting can have further lines that count on some computers only, such as rendering_method.web. A game for the desktop
# never runs on these. For the first two Godot has a renderer of its own, also when the file says nothing about them.
ELSEWHERE = ("mobile", "web", "android", "ios", "visionos", "web_android", "web_ios", "web_linuxbsd", "web_macos", "web_windows")
BOOT = "Assets/Scenes/Boot.tscn"  # its one node starts the game, which makes everything else in code

# fact -> what to do when it cannot be read.
HINTS = {
    "engine": "game.json must state it as text",
    "editor_version": "the first line of Game.csproj must name it, as in Sdk=\"Godot.NET.Sdk/4.8.0\"",
    "renderer": "project.godot must be readable and name one of %s for every desktop computer" % ", ".join(RENDERERS),
    "has_scene_objects": "there is no scene file under Assets/; `python tools/godot_run.py setup <game>` makes the first one",
}

_SDK = re.compile(r'<Project\s[^>]*\bSdk="Godot\.NET\.Sdk/([^"]*)"')

# The pieces of a project.godot. A text may go on over several lines and hold anything, also what looks like a [section].
_BLANK = re.compile(r"(?:[\x01-\x20]+|;[^\n]*)*")
_TEXT = re.compile(r'&?"([^"\\]*(?:\\.[^"\\]*)*)"', re.S)
_SECTION = re.compile(r"\[([^\]\\]*(?:\\.[^\]\\]*)*)\]", re.S)
_WORD = re.compile(r"[\w.+#-]+")
_BRACKET = re.compile(r';[^\n]*|"[^"\\]*(?:\\.[^"\\]*)*"|(?P<open>[(\[{])|(?P<close>[)\]}])|(?P<torn>")', re.S)
_ESCAPE = re.compile(r"\\(?:u([0-9a-fA-F]{4})|U([0-9a-fA-F]{6})|(.))", re.S)
_ESCAPED = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r"}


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


def _after_bracket(text, at):
    """Where the bracket that opens at `at` is closed again."""
    depth = 0
    for piece in _BRACKET.finditer(text, at):
        depth += bool(piece["open"]) - bool(piece["close"])
        if piece["torn"]:
            break
        if not depth and piece["close"]:
            return piece.end()
    raise ValueError("a bracket or a text that does not end")


def _after_value(text, at):
    """Where the value that begins at `at` ends: "text", 4, true, [..], {..}, PackedStringArray(..), Array[int]([..])."""
    word = _WORD.match(text, at)
    if word:
        at = word.end()
        if word[0] in ("Array", "Dictionary") and text.startswith("[", at):
            at = _after_bracket(text, at)
        opens = _BLANK.match(text, at).end()
        return _after_bracket(text, opens) if text.startswith("(", opens) else at
    if text.startswith(("[", "{"), at):
        return _after_bracket(text, at)
    quoted = _TEXT.match(text, at)
    if not quoted:
        raise ValueError("a setting without a value")
    return quoted.end()


def _unescaped(quoted):
    """What a match of _TEXT says. Godot 4.8.0 spoils a letter beyond ASCII that stands there as \\u00e9; it never writes one so."""
    def one(escape):
        code = escape[1] or escape[2]
        if code:
            return chr(int(code, 16)) if int(code, 16) < 128 else "\ufffd"
        return _ESCAPED.get(escape[3], escape[3])
    return _ESCAPE.sub(one, quoted[1])


def _settings(text):
    """{"application/config/name": "Pong", ...}: what a project.godot says. A value that is no text is given as it is written.

    It is read the way Godot 4.8.0 reads it: a name goes on up to its "=", whatever blanks and line ends are in it, of
    two lines for one setting the later counts, and null takes a setting back. ValueError when the file is damaged.
    """
    if "\0" in text:
        raise ValueError("not a text")
    found, section, name, at = {}, "", "", 0
    while at < len(text):
        if text[at] == ";":
            at = _BLANK.match(text, at).end()
        elif text[at] == "[" and not name:
            tag = _SECTION.match(text, at)
            if not tag:
                raise ValueError("a section that does not end")
            section, at = tag[1].strip(), tag.end()
        elif text[at] == '"':
            quoted = _TEXT.match(text, at)
            if not quoted:
                raise ValueError("a text that does not end")
            name, at = _unescaped(quoted), quoted.end()
        elif text[at] == "=":
            begins = _BLANK.match(text, at + 1).end()
            at = _after_value(text, begins)
            value, setting, name = text[begins:at], f"{section}/{name}" if section else name, ""
            quoted = _TEXT.fullmatch(value)
            found[setting] = _unescaped(quoted) if quoted else value
            if value in ("null", "nil"):
                del found[setting]
        else:
            name += text[at] if text[at] > " " else ""
            at += 1
    return found


def _project(game_dir):
    """The settings that Godot goes by, or None when they cannot be read. What override.cfg says wins, when there is one."""
    project, override = Path(game_dir) / "project.godot", Path(game_dir) / "override.cfg"
    try:  # not utf-8-sig: for Godot a byte order mark is a letter of the first name, too
        found = _settings(project.read_text(encoding="utf-8"))
        if override.exists():
            found.update(_settings(override.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None
    return found


def _renderers(project):
    """{"": the renderer that the project names, ".windows": the one it names for Windows alone, ...}, desktop computers only."""
    named = {"": project.get(METHOD, RENDERERS[0])}  # Godot's own choice when the project names none
    for setting, value in project.items():
        only = setting[len(METHOD):] if setting.startswith(METHOD + ".") else ""
        if set(only.split(".")[1:]) - set(ELSEWHERE):
            named[only] = value
    return named


def renderer(game_dir):
    """One of RENDERERS, or None when it cannot be read, is none of them, or is not the same on every desktop computer."""
    project = _project(game_dir)
    named = set(_renderers(project).values()) if project is not None else set()
    return named.pop() if len(named) == 1 and named <= set(RENDERERS) else None


def editor_version(game_dir):
    """The exact version of Godot that the game is built with, e.g. '4.8.0', or None. project.godot says only 4.8."""
    sdk = _SDK.search(_read(Path(game_dir) / "Game.csproj") or "")
    return _text(sdk.group(1)) if sdk else None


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


def gather(game_dir):
    """Return (facts, problems). problems names every fact that could not be read.

    Facts are plain JSON values: text, true/false, or None for unknown.
    """
    facts = {
        "engine": _text(_game_json(game_dir).get("engine")),
        "editor_version": editor_version(game_dir),
        "renderer": renderer(game_dir),
        "has_scene_objects": has_scene_objects(game_dir),
    }
    problems = ["cannot determine '%s': %s" % (name, HINTS[name])
                for name, value in facts.items() if value is None]
    return facts, problems + drift(game_dir)


def drift(game_dir):
    """Problems where game.json states a fact the project contradicts; empty means they agree.

    What game.json does not state is not compared, and what is wrong with game.json itself is for game_schema to say.
    """
    game, project, problems = _game_json(game_dir), _project(game_dir), []
    wanted, title, declared = game.get("godot_version"), _text(game.get("title")), game.get("renderer")
    short = re.fullmatch(r"([0-9]+\.[0-9]+)\.[0-9]+", wanted) if isinstance(wanted, str) else None
    if short:
        text = _read(Path(game_dir) / "Game.csproj")
        sdk = _SDK.search(text or "")
        if text is None:
            problems.append("Game.csproj cannot be read")
        elif sdk is None:
            problems.append("Game.csproj does not name a version of Godot.NET.Sdk")
        elif sdk.group(1) != wanted:
            problems.append(f"Game.csproj is for Godot {sdk.group(1)}, game.json says {wanted}")
    if project is None:
        if short or title or declared:
            problems.append("project.godot cannot be read")
        return problems
    if short:
        versions = re.findall(r'"([0-9]+\.[0-9]+)"', project.get("application/config/features", ""))
        if versions != [short.group(1)]:
            problems.append(f"project.godot is from Godot {' and '.join(versions) or 'of an unknown version'}, game.json says {wanted}")
    also = " (override.cfg is there too, and what it says wins)" if (Path(game_dir) / "override.cfg").exists() else ""
    name = project.get("application/config/name", "")
    if title and title != name:
        problems.append("game.json says title %s but the window is called %s: run `python tools/godot_run.py setup <game>`%s"
                        % (json.dumps(title, ensure_ascii=False), json.dumps(name, ensure_ascii=False), also))
    named = _renderers(project)
    if declared and any(value != declared for value in named.values()):
        problems.append("game.json says renderer '%s' but the project uses %s: correct game.json, or change the project with "
                        "`python tools/godot_run.py edit <game> <script.gd>`%s"
                        % (declared if isinstance(declared, str) else json.dumps(declared),
                           " and ".join("'%s'%s" % (value, only and " for " + only[1:]) for only, value in named.items()), also))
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
