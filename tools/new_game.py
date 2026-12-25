"""Scaffold a new game from templates/godot-game.

Controls: C1 (creates tickets/ for the ticket contract), C3 (docs/ holds the specs the
builder may not edit), C21 (creates bugs/), C16 (emits project.created), C24 (has Godot write
the title into project.godot), C28 (writes game-map.json with every part "decide later").
Principles: P1 spec before code, P5 evidence.

  python tools/new_game.py <slug> --title "My Game" [--dest <dir>] [--company "My Studio"]

Emits project.created, copies templates/godot-game -> games/<slug> in the studio's own folder, writes game.json
(the identity file whose required shape is tools/game_schema.py, checked by C7), copies
templates/docs/* into docs/, creates tickets/, bugs/, requests/ and experiments/, puts an empty .gdignore into
every folder that is not the game (Godot would import the pictures in it), writes
game-map.json from catalog/game-map.json (every part "decide later"), emits map.created and appends the
project to studio.json (replaced in one step). A game-map.json at the top of the template
is never copied. A studio.json that is there but cannot be read stops everything before a file is
copied: writing it anew would lose the games it lists. So does a short name that a listed game has already:
the page and the event log know a game by that name alone, so the new one would take the other's place, and its
approvals. So do builders' copies of tickets (C12) that an older game with that name left beside the folder, and
in the studio's own repository the branches of its tickets.
A name that only the log still knows is let through with a warning: project.created begins the game anew, so nothing
that was approved before counts. That is why it comes first, and why nothing is made when it cannot be written.
One new game is made at a time: the lock of studio.json is held from the look at the list to the new
line in it. If the studio's map is missing or not valid, or the game map cannot be written,
it warns and writes no game map; the game is still made. If the template is missing or
empty it creates the skeleton directories and warns.

A game in the studio's folder belongs to the studio's repository and gets none of its own: in the cloud the hooks run
only in a session with that one repository. studio.json and the log name its folder as seen from the studio's
(games/<slug>), which is right on every computer. --dest puts a game elsewhere; its whole path is written down then,
and it needs a repository of its own. Neither is committed here: the lines that do it are printed at the end
(worktree.py needs a commit).

The title of the window stands in project.godot, and only Godot writes that file (C24). So the last step has Godot do it
(godot_run.setup, a few seconds). When GODOT_BIN is not set, or it fails, the game is made all the same, and the last
lines say what is still to do: C7 fails until then.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import game_map  # noqa: E402
import game_schema  # noqa: E402
import godot_run  # noqa: E402
import map_schema  # noqa: E402
import project_facts  # noqa: E402
import records  # noqa: E402

SKELETON = ("Assets/Sim", "Assets/Game", "Assets/Editor", "SimTests", "tests/tapes")
NOT_THE_GAME = ("bugs", "docs", "experiments", "requests", "SimTests", "tests", "tickets")  # each holds an empty .gdignore
IGNORE = shutil.ignore_patterns("bin", "obj", ".godot", ".studio", "__pycache__")
GODOT_VERSION = "4.8.0"  # for a studio of which neither the template nor studio.json names one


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
        return {"version": "0.1.0", "engine": "godot", "godot_version": GODOT_VERSION, "budgets": {}, "projects": []}
    if error is not None:
        raise error
    listed = studio.get("projects", []) if isinstance(studio, dict) else None
    if not isinstance(listed, list) or not all(isinstance(p, dict) for p in listed):
        raise ValueError("it must be a JSON object, and its projects a list of objects")
    return studio


def _listed(target, root):
    """The game's folder as studio.json and the log name it: seen from the studio's folder when it lies in there, else whole."""
    try:
        return target.relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(target)


def scaffold(slug, title, dest=None, root=None, company=None):
    root = Path(root) if root else fc.studio_root()
    if not re.match(r"^[a-z0-9][a-z0-9-]*$", slug):
        raise SystemExit("slug must be lowercase letters, digits and dashes: %r" % slug)
    if len(slug) > 64 or slug == "studio":  # the dashboard would not list it (studio_view.list_games)
        raise SystemExit("slug must be 64 characters at most, and not studio, the studio's own name in the event log: %r" % slug)
    target, studio_path = Path(dest or root / "games").resolve() / slug, root / "studio.json"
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
    place, name = target.parent / ".worktrees", re.compile(re.escape(slug) + r"-T-[0-9]+", re.I)
    try:
        return [str(place / n) for n in sorted(os.listdir(str(place))) if name.fullmatch(n)]
    except OSError:  # nearly always: there is no such place
        return []


def _left_branches(root, slug):
    """The branches of an older game's tickets in the studio's own repository: there they outlive the game's folder (C12)."""
    try:
        said = subprocess.run(["git", "-C", str(root), "for-each-ref", "--format=%(refname:short)", "refs/heads/ticket"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    except OSError:  # no git, so no branches
        return []
    name = re.compile("ticket/" + re.escape(slug) + r"-T-[0-9]+", re.I)
    return [branch for branch in said.splitlines() if name.fullmatch(branch)]


def _some(found):
    return ", ".join(found[:3]) + (" and %d more" % (len(found) - 3) if len(found) > 3 else "")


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
                         "move them away first." % _some(copies))
    listed = _listed(target, root)
    branches = [] if Path(listed).is_absolute() else _left_branches(root, slug)
    if branches:
        raise SystemExit("refusing to scaffold, so nothing was made. These branches hold the work on tickets of an older game with this "
                         "short name: %s. The tickets of the new game would go on with it. Choose another short name, or delete them "
                         "first." % _some(branches))

    template = root / "templates" / "godot-game"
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
                 "engine": studio.get("engine", "godot")})
    game.setdefault("godot_version", studio.get("godot_version", GODOT_VERSION))  # the template's, whose project is made for it
    # The renderer is stated from the copied project itself, further down, never carried over from the template's game.json.
    problems = game_schema.validate({field: value for field, value in game.items() if field != "renderer"})
    if problems:
        raise SystemExit("refusing to write an invalid game.json, so nothing was made: " + "; ".join(problems))
    # The studio's game map. Without a usable one the game is still made, with no game-map.json.
    studio_map, map_problems = map_schema.read_map(root / "catalog")  # (None, problems) unless it is valid

    # From this line on the game is a new one, whatever the log says of its name. So it stands there before the first file does.
    told_of = _told_of(slug)
    begun = fc.emit("project.created", "created %s (%s)" % (slug, title), project=slug,
                    actor=fc.current_role(), data={"title": title, "path": listed})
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

    renderer = project_facts.renderer(target)
    if renderer:
        game["renderer"] = renderer
    else:
        game.pop("renderer", None)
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

    for d in NOT_THE_GAME:
        (target / d).mkdir(exist_ok=True)
        (target / d / ".gdignore").touch()

    studio["projects"] = [p for p in studio.get("projects", []) if p.get("slug") != slug] + [
        {"slug": slug, "title": title, "path": listed}]
    try:
        records.write_atomic(studio_path, (json.dumps(studio, indent=2) + "\n").encode("utf-8"))
    except OSError as e:
        raise SystemExit("STOP the game was made in %s, but the list of this studio's games, %s, could not be changed: %s. Mend that, "
                         "delete the game's folder and run the same command again." % (target, studio_path, e))
    return target


def _title_undone(target):
    """Have Godot write the title into project.godot. Returns None when it has, else why it has not.

    The game is there by now, so nothing that goes wrong here may keep the command from its last lines.
    """
    try:
        godot_run.setup(target)
    except godot_run.Problem as e:
        return str(e)
    except KeyboardInterrupt:
        return "it was stopped"
    except Exception as e:  # noqa: BLE001
        return "%s: %s" % (type(e).__name__, e)
    return None


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # a console that cannot show a character must not raise
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass
    ap = argparse.ArgumentParser(description="Create a new game from the template.")
    ap.add_argument("slug")
    ap.add_argument("--title", required=True)
    ap.add_argument("--dest", help="parent directory of a game outside the studio; without it the game goes in games/<slug>")
    ap.add_argument("--company", help="publisher name; default is the studio's name in studio.json")
    a = ap.parse_args(argv)
    target, root = scaffold(a.slug, a.title, a.dest, company=a.company), fc.studio_root()
    print("Created %s" % target)
    if os.environ.get("GODOT_BIN"):
        print("Godot is writing the title \"%s\" into project.godot. This takes a few seconds." % a.title, flush=True)
    undone = _title_undone(target)
    listed = _listed(target, root)
    shown = listed if re.fullmatch(r"[A-Za-z0-9_./-]+", listed) else "\"%s\"" % listed  # as a command takes it
    changed = ["studio.json"] + (["log"] if fc.events_path().parent == root / "log" else [])  # STUDIO_EVENTS can name another file
    if Path(listed).is_absolute():
        print("The new files are not saved in git yet. This line (PowerShell) gives the game a repository of its own and saves them there:")
        print("  git -C \"%s\" init; git -C \"%s\" add -A; git -C \"%s\" commit -m \"Initial scaffold\"" % (target, target, target))
        print("These two save what the studio wrote down about it, in the studio's folder, %s:" % root)
    else:
        changed.insert(0, shown)
        print("The new files are not saved in git yet. These two lines do it, in the studio's folder, %s:" % root)
    print("  git add %s" % " ".join(changed))
    print("  git commit -m \"New game: %s\"" % a.slug)
    print("Next:")
    print("  python tools/checks.py %s" % shown)
    print("  Then write the game's docs/concept.md yourself and run /gate concept.")
    if (target / map_schema.MAP_FILE).is_file():
        print("  /map shows the parts a small game needs and suggests the next one.")
    if undone:
        print("STILL TO DO, better before the files are saved in git: Godot has not written the title \"%s\" into project.godot, and "
              "check C7 fails until it has. The reason: %s. Once that is mended:" % (a.title, undone.rstrip(".")))
        print("  python tools/godot_run.py setup %s" % shown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
