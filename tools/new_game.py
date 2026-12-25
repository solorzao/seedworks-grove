"""Scaffold a new game repo from templates/unity-game.

Controls: C1 (creates tickets/ for the ticket contract), C3 (docs/ holds the specs the
builder may not edit), C21 (creates bugs/), C16 (emits project.created),
C28 (writes game-map.json with every part "decide later").
Principles: P1 spec before code, P5 evidence.

  python tools/new_game.py <slug> --title "My Game" --dest <dir> [--company "My Studio"]

Emits project.created, copies templates/unity-game -> <dest>/<slug>, writes game.json (the identity
file whose required shape is tools/game_schema.py, checked by C7), copies
templates/docs/* into docs/, creates tickets/, bugs/, requests/ and experiments/ (with .gitkeep), writes
game-map.json from catalog/game-map.json (every part "decide later"), emits map.created and appends the
project to studio.json (replaced in one step). A game-map.json at the top of the template
is never copied. A studio.json that is there but cannot be read stops everything before a file is
copied: writing it anew would lose the games it lists. So does a short name that a listed game has already:
the page and the event log know a game by that name alone, so the new one would take the other's place, and its
approvals. So do builders' copies of tickets (C12) that an older game with that name left beside the folder.
A name that only the log still knows is let through with a warning: project.created begins the game anew, so nothing
that was approved before counts. That is why it comes first, and why nothing is made when it cannot be written.
One new game is made at a time: the lock of studio.json is held from the look at the list to the new
line in it. If the studio's map is missing or not valid, or the game map cannot be written,
it warns and writes no game map; the game is still made. If the template is missing or
empty it creates the skeleton directories and warns. It does not run git: init and commit yourself
(worktree.py needs a commit).
"""
import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import game_map  # noqa: E402
import game_schema  # noqa: E402
import map_schema  # noqa: E402
import project_facts  # noqa: E402
import records  # noqa: E402
import worktree  # noqa: E402

SKELETON = ("Assets/Sim", "Assets/Game", "Assets/Editor", "SimTests", "tests/tapes")
IGNORE = shutil.ignore_patterns("bin", "obj", "Library", "Temp", "Logs", "UserSettings", "__pycache__")


def _ignore_for(template):
    """IGNORE, and at the template's top a game-map.json (or its temp or lock file), file or folder.

    One the template carried would be nobody's decisions, so it is never copied: a copy
    that is read-only or a folder could not be removed or replaced afterwards. The temp file
    is game-map.json.tmp or game-map.json.<pid>.tmp, the lock file game-map.json.lock.
    """
    top = str(template)
    name = map_schema.MAP_FILE.lower()

    def carried(n):
        n = n.lower()
        return n == name or (n.startswith(name + ".") and n.endswith((".tmp", ".lock")))

    def ignore(directory, names):
        skip = set(IGNORE(directory, names))
        if str(directory) == top:
            skip.update(n for n in names if carried(n))
        return skip
    return ignore


def _read_studio(path):
    """studio.json as a dict, or a new one when there is none. Raises OSError, ValueError or
    RecursionError when it is there and cannot be used: writing it anew would lose every game it lists."""
    studio, _, error = records.read_json(path)
    if isinstance(error, FileNotFoundError):
        return {"version": "0.1.0", "engine": "unity", "unity_version": "6", "budgets": {}, "projects": []}
    if error is not None:
        raise error
    listed = studio.get("projects", []) if isinstance(studio, dict) else None
    if not isinstance(listed, list) or not all(isinstance(p, dict) for p in listed):
        raise ValueError("it must be a JSON object, and its projects a list of objects")
    return studio


def scaffold(slug, title, dest, root=None, company=None):
    root = Path(root) if root else fc.studio_root()
    if not re.match(r"^[a-z0-9][a-z0-9-]*$", slug):
        raise SystemExit("slug must be lowercase letters, digits and dashes: %r" % slug)
    if len(slug) > 64 or slug == "studio":  # the dashboard would not list it (studio_view.list_games)
        raise SystemExit("slug must be 64 characters at most, and not studio, the studio's own name in the event log: %r" % slug)
    target, studio_path = Path(dest).resolve() / slug, root / "studio.json"
    try:
        with records.locked(studio_path):
            return _scaffold(slug, title, target, root, studio_path, company)
    except records.Busy as e:
        raise SystemExit("refusing to scaffold, so nothing was made: %s" % e)


def _taken(studio, slug, root, target):
    """The folder of another game that has this short name in studio.json, as it is written there, or None.
    The same folder is no other game: what was there is gone, for the folder is empty."""
    for game in studio.get("projects", []):
        path = game.get("path")
        if game.get("slug") == slug and not (isinstance(path, str) and path and (root / path).resolve() == target.resolve()):
            return path or "a folder that studio.json does not name"
    return None


def _left_copies(target, slug):
    """The folders in which builders of an older game with this short name worked on its tickets (C12)."""
    place, name = worktree.worktree_path(target, "").parent, re.compile(re.escape(slug) + r"-T-[0-9]+", re.I)
    try:
        return [str(place / n) for n in sorted(os.listdir(str(place))) if name.fullmatch(n)]
    except OSError:  # nearly always: there is no such place
        return []


def _told_of(slug):
    """True when the log tells more of a game with this short name than that one was made."""
    mine = [e.get("type") for e in fc.read_events_raw() if e.get("project") == slug]
    begun = max((i for i, kind in enumerate(mine) if kind == "project.created"), default=-1)
    return any(kind != "map.created" for kind in mine[begun + 1:])


def _scaffold(slug, title, target, root, studio_path, company):
    """scaffold() once the slug is a good one and the lock of studio.json is held."""
    if target.exists() and any(target.iterdir()):
        raise SystemExit("target exists and is not empty: %s" % target)
    try:
        studio = _read_studio(studio_path)
    except (OSError, ValueError, RecursionError) as e:
        raise SystemExit("refusing to scaffold: %s lists the games of this studio and cannot be read, so nothing was made. "
                         "Mend it first: %s" % (studio_path, e))
    other = _taken(studio, slug, root, target)
    if other:
        raise SystemExit("this studio already has a game with the short name %s, in %s, so nothing was made. Choose another short "
                         "name. (If that game is gone for good, take it out of %s first.)" % (slug, other, studio_path))
    copies = _left_copies(target, slug)
    if copies:
        raise SystemExit("refusing to scaffold, so nothing was made. These folders are builders' copies of tickets of an older game with "
                         "this short name: %s. They would be taken for copies of the new game's tickets. Choose another short name, or "
                         "move them away first." % (", ".join(copies[:3]) + (" and %d more" % (len(copies) - 3) if len(copies) > 3 else "")))

    template = root / "templates" / "unity-game"
    # Looked at before anything is copied, so a refusal leaves nothing behind.
    try:
        template_game = json.loads((template / "game.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        template_game = {}
    if not isinstance(template_game, dict):
        raise SystemExit("refusing to scaffold: %s must be a JSON object" % (template / "game.json"))
    game = dict(template_game)
    game.update({"slug": slug, "title": title,
                 "company": company or studio.get("name") or "DefaultCompany",
                 "studio_version": studio.get("version", "0.1.0"),
                 "engine": studio.get("engine", "unity"), "unity_version": studio.get("unity_version", "6")})
    if studio.get("unity_editor_version"):
        game["unity_editor_version"] = studio["unity_editor_version"]
    else:
        game.pop("unity_editor_version", None)
    # The render pipeline is stated from the copied project itself, further down, never carried over from the template's game.json.
    problems = game_schema.validate({field: value for field, value in game.items() if field != "render_pipeline"})
    if problems:
        raise SystemExit("refusing to write an invalid game.json, so nothing was made: " + "; ".join(problems))
    # The studio's game map. Without a usable one the game is still made, with no game-map.json.
    studio_map, map_problems = map_schema.read_map(root / "catalog")  # (None, problems) unless it is valid

    # From this line on the game is a new one, whatever the log says of its name. So it stands there before the first file does.
    told_of = _told_of(slug)
    begun = fc.emit("project.created", "created %s (%s)" % (slug, title), project=slug,
                    actor=fc.current_role(), data={"title": title, "path": str(target)})
    if begun not in fc.read_events_raw():
        raise SystemExit("refusing to scaffold: the event log, %s, could not be written, so nothing was made. It has to say first that this "
                         "is a new game. Run the same command again." % fc.events_path())
    if told_of:
        sys.stderr.write("WARNING: the event log already tells of a game with the short name %s. Nothing of that counts any more, for this "
                         "is a new game: no approval, no gate that waits and no check, also not if that game's folder is put back.\n" % slug)

    if template.is_dir() and any(template.iterdir()):
        shutil.copytree(template, target, ignore=_ignore_for(template), dirs_exist_ok=True)
    else:
        sys.stderr.write("WARNING: %s is missing or empty; creating skeleton directories only.\n" % template)
        target.mkdir(parents=True, exist_ok=True)
        for d in SKELETON:
            (target / d).mkdir(parents=True, exist_ok=True)

    pipeline = project_facts.render_pipeline(target)
    if pipeline:
        game["render_pipeline"] = pipeline
    else:
        game.pop("render_pipeline", None)
    (target / "game.json").write_text(json.dumps(game, indent=2) + "\n", encoding="utf-8", newline="\n")

    if studio_map is None:
        sys.stderr.write("WARNING: %s cannot be used, so no %s was written: %s\n" % (
            root / "catalog" / map_schema.MAP_FILE, map_schema.MAP_FILE,
            "; ".join(map_problems[:3])))
    else:
        fresh = map_schema.new_game_map(studio_map)
        try:
            map_schema.write_game_map(target, fresh)
            game_map.created(target, fresh, slug=slug)
        except OSError as e:  # the game is still made, with no game map and no map.created
            sys.stderr.write("WARNING: %s could not be written in %s: %s\n" % (map_schema.MAP_FILE, target, e))

    # Fill the template's placeholder tokens in the game's README too.
    readme = target / "README.md"
    if readme.is_file():
        text = readme.read_text(encoding="utf-8")
        for token, value in (("__SLUG__", slug), ("__TITLE__", title),
                             ("__STUDIO_VERSION__", game["studio_version"])):
            text = text.replace(token, value)
        readme.write_text(text, encoding="utf-8", newline="\n")

    docs = target / "docs"
    docs.mkdir(exist_ok=True)
    src_docs = root / "templates" / "docs"
    if src_docs.is_dir():
        for f in sorted(src_docs.glob("*.md")):
            shutil.copyfile(f, docs / f.name)
    else:
        sys.stderr.write("WARNING: %s not found; docs/ left empty.\n" % src_docs)

    for d in ("tickets", "bugs", "requests", "experiments"):
        (target / d).mkdir(exist_ok=True)
        (target / d / ".gitkeep").write_text("", encoding="utf-8")

    studio["projects"] = [p for p in studio.get("projects", []) if p.get("slug") != slug] + [
        {"slug": slug, "title": title, "path": str(target)}]
    try:
        records.write_atomic(studio_path, (json.dumps(studio, indent=2) + "\n").encode("utf-8"))
    except OSError as e:
        raise SystemExit("STOP the game was made in %s, but the list of this studio's games, %s, could not be changed: %s. Mend that, "
                         "delete the game's folder and run the same command again." % (target, studio_path, e))
    return target


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # a console that cannot show a character must not raise
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass
    ap = argparse.ArgumentParser(description="Create a new game from the template.")
    ap.add_argument("slug")
    ap.add_argument("--title", required=True)
    ap.add_argument("--dest", required=True, help="parent directory; game goes in <dest>/<slug>")
    ap.add_argument("--company", help="publisher name; default is the studio's name in studio.json")
    a = ap.parse_args(argv)
    target = scaffold(a.slug, a.title, a.dest, company=a.company)
    print("Created %s" % target)
    print("Next (PowerShell):")
    print("  git -C \"%s\" init; git -C \"%s\" add -A; git -C \"%s\" commit -m \"Initial scaffold\"" % (target, target, target))
    print("  python tools/checks.py \"%s\"" % target)
    print("  Then write docs/concept.md yourself and run /gate concept.")
    if (target / map_schema.MAP_FILE).is_file():
        print("  /map shows the parts a small game needs and suggests the next one.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
