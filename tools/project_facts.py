"""Where a game's Godot project and its game.json disagree.

Controls: C7 (static gate: checks.py fails a game when the two name different versions of Godot).
Principles: P3, P5.

Reads text files only, so it needs neither Godot nor .NET. Moving a game to another version of
Godot touches three places: game.json, the Sdk of Game.csproj, and project.godot, which Godot
changes itself when it opens the game. One that is forgotten shows here.
Python stdlib only.
"""
import json
import re
from pathlib import Path

_SDK = re.compile(r'<Project\s[^>]*\bSdk="Godot\.NET\.Sdk/([^"]*)"')
_FEATURES = re.compile(r"^config/features=PackedStringArray\((.*)\)", re.M)


def _read(path):
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None


def drift(game_dir):
    """Return a list of problems; empty means the project and game.json agree."""
    game_dir = Path(game_dir)
    try:
        wanted = json.loads(_read(game_dir / "game.json") or "")["godot_version"]
        short = re.fullmatch(r"([0-9]+\.[0-9]+)\.[0-9]+", wanted).group(1)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return []  # game_schema says what is wrong with game.json
    problems = []
    text = _read(game_dir / "Game.csproj")
    sdk = _SDK.search(text or "")
    if text is None:
        problems.append("Game.csproj cannot be read")
    elif sdk is None:
        problems.append("Game.csproj does not name a version of Godot.NET.Sdk")
    elif sdk.group(1) != wanted:
        problems.append(f"Game.csproj is for Godot {sdk.group(1)}, game.json says {wanted}")
    text = _read(game_dir / "project.godot")
    features = _FEATURES.search(text or "")
    versions = re.findall(r'"([0-9]+\.[0-9]+)"', features.group(1)) if features else []
    if text is None:
        problems.append("project.godot cannot be read")
    elif versions != [short]:
        problems.append(f"project.godot is from Godot {' and '.join(versions) or 'of an unknown version'}, game.json says {wanted}")
    return problems
