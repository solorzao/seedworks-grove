"""The required shape of a game's game.json: its identity file.

Controls: C7 (static gate: checks.py fails a game whose game.json is missing or malformed).
Principles: P1 (a written contract before code), P3 (machine-checked, not trusted).

game.json holds identity facts only: what the game is called, who makes it, which studio
and engine version it was made with, and which renderer its Godot project uses
(tools/project_facts.py reads the project; C7 fails when title, version or renderer differ).
Every agent reads it first, and Godot reads it to write the title into project.godot
(tools/godot_setup.gd). Design intent lives in docs/, not here.

Python stdlib only.
"""
import json
import re
from pathlib import Path

SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
ENGINES = ("godot",)
COMPUTERS = ("laptop", "computer", "gaming")  # each has its numbers in catalog/pulse.json
RENDERERS = ("forward_plus", "mobile", "gl_compatibility")
VERSION_RE = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
# Godot names the folder of a player's data after the title. A folder with a longer name cannot be made, and on Windows
# none with a line break, a tab or another character of this kind in its name. The last ones are halves of characters,
# which Godot cannot read.
TITLE_BYTES = 255
NOT_IN_A_TITLE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]")

# field -> one-line meaning. All are non-empty strings.
REQUIRED = {
    "slug": "project id: lowercase letters, digits and dashes",
    "title": "display name of the game",
    "studio_version": "studio.json version the game was scaffolded with",
    "engine": "one of: " + ", ".join(ENGINES),
    "godot_version": "exact Godot version, three numbers, e.g. 4.8.0",
}
# Checked only when present.
OPTIONAL = {
    "renderer": "one of: " + ", ".join(RENDERERS) + "; must match the Godot project",
    "for": "what the game shall run well on, as the person has said it (tools/weight.py), one of: " + ", ".join(COMPUTERS),
}


def validate(game):
    """Return a list of problems with a parsed game.json; empty means valid."""
    if not isinstance(game, dict):
        return ["game.json must be a JSON object"]
    problems = []
    for field in REQUIRED:
        if field not in game:
            problems.append("game.json: missing required field '%s'" % field)
    for field in list(REQUIRED) + list(OPTIONAL):
        if field in game and (not isinstance(game[field], str) or not game[field].strip()):
            problems.append("game.json: '%s' must be a non-empty string" % field)
    if isinstance(game.get("slug"), str) and game["slug"].strip() and not SLUG_RE.fullmatch(game["slug"]):
        problems.append("game.json: 'slug' must be lowercase letters, digits and dashes")
    title = game.get("title")
    if isinstance(title, str) and title.strip():
        if NOT_IN_A_TITLE.search(title):
            problems.append("game.json: 'title' must be one line of text, without tabs or other control characters")
        if len(title.encode("utf-8", "surrogatepass")) > TITLE_BYTES:
            problems.append("game.json: 'title' must not be longer than %d bytes in UTF-8, or Godot cannot make the folder "
                            "of a player's data, which it names after the title" % TITLE_BYTES)
    if isinstance(game.get("engine"), str) and game["engine"].strip() and game["engine"] not in ENGINES:
        problems.append("game.json: 'engine' must be one of: " + ", ".join(ENGINES))
    if isinstance(game.get("godot_version"), str) and game["godot_version"].strip() \
            and not VERSION_RE.fullmatch(game["godot_version"]):
        problems.append("game.json: 'godot_version' must be three numbers with dots, e.g. 4.8.0")
    if isinstance(game.get("renderer"), str) and game["renderer"].strip() and game["renderer"] not in RENDERERS:
        problems.append("game.json: 'renderer' must be one of: " + ", ".join(RENDERERS))
    if isinstance(game.get("for"), str) and game["for"].strip() and game["for"] not in COMPUTERS:
        problems.append("game.json: 'for' must be one of: " + ", ".join(COMPUTERS))
    return problems


def validate_file(path):
    """Read and validate a game.json file. Returns a list of problems."""
    try:
        game = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except OSError:
        return ["game.json is missing"]
    except ValueError as e:
        return ["game.json is not valid JSON: %s" % e]
    except RecursionError:
        return ["game.json is not valid JSON: nested too deep to read"]
    return validate(game)
