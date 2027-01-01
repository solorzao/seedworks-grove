"""Scaffold a new game from templates/godot-game.

Controls: C1 (creates tickets/ for the ticket contract), C3 (docs/ holds the specs the
builder may not edit), C12 (begins no game where the guards do not run), C21 (creates bugs/), C16
(emits project.created), C24 (has Godot write the title into project.godot), C28 (writes
game-map.json with every part "decide later").
Principles: P1 spec before code, P5 evidence.

  python tools/new_game.py <slug> --title "My Game" [--dest <dir>]
  python tools/new_game.py art <game_dir>

`art` gives a game that began before what it lacks to draw pictures (Assets/Game/Art.cs): that class, the line in Game.csproj that
puts Assets/Art/*.svg into the program, the folder and the line in Assets/ORIGINS.txt. What is there already stays as it is.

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
in the studio's own repository the branches of its tickets. So does a folder that cannot be written, or one in the
studio that git leaves out (.gitignore): the game would never be saved. When git is there and does not answer for the
studio's folder, nobody can tell, so that stops it too.
A name that only the log still knows is let through with a warning: project.created begins the game anew, so nothing
that was approved before counts. That is why it comes first, and why nothing is made when it cannot be written.
One new game is made at a time: the lock of studio.json is held from the look at the list to the new
line in it. If the studio's map is missing or not valid, or the game map cannot be written,
it warns and writes no game map; the game is still made. If the template is missing or
empty it creates the skeleton directories and warns. When the copying cannot go on, or is stopped, what was copied is
taken away again, so that the same command can be run once more.

Where an agent runs this and the studio's guards do not run (factory_common.guards_seen), nothing is made: no decision
about such a game could be recorded there, and none of its tickets would get a copy. Only a game called verify-tmp is made there
too: /verify-template tries it in a clone of the studio, where the guards leave no mark, and deletes it again.

A game in the studio's folder belongs to the studio's repository and gets none of its own: in the cloud the hooks run
only in a session with that one repository. studio.json and the log name its folder as seen from the studio's
(games/<slug>), which is right on every computer. --dest puts a game elsewhere; its whole path is written down then,
and it needs a repository of its own, with a .gitattributes of its own. Neither is committed here: the lines that do it
are printed at the end (worktree.py needs a commit).

The title of the window stands in project.godot, and only Godot writes that file (C24). So the last step has Godot do it
(godot_run.setup, a few seconds). When there is no Godot here, or it fails, the game is made all the same, and the last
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
ART, ORIGINS = "Assets/Game/Art.cs", "Assets/ORIGINS.txt"
NOT_THE_GAME = ("bugs", "docs", "experiments", "requests", "SimTests", "tests", "tickets")  # each holds an empty .gdignore
IGNORE = shutil.ignore_patterns("bin", "obj", ".godot", ".studio", "__pycache__")
GODOT_VERSION = "4.8.0"  # for a studio of which neither the template nor studio.json names one
WITH_A_VALUE = ("--title", "--dest")
FORMS = ("gate-brief.md", "ticket.md")  # blank forms in templates/docs/, filled in from there each time: no game needs a copy
# For a game with a repository of its own; one in the studio's has the file of the studio. Without it Git for Windows gives the files
# of a ticket's copy other line ends than Godot does, and then calls each of them changed that Godot has written.
GITATTRIBUTES = "* text=auto eol=lf\n*.png binary\n"
# What no game's folder may be called: Windows keeps the first names for itself, and git leaves the last two out (.gitignore).
NO_SLUG = re.compile(r"con|prn|aux|nul|com[0-9]|lpt[0-9]|bin|obj")
# Git takes these before it looks at the folder it is started in. They are set inside a git hook, and mean another place.
_NOT_OURS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
             "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX")


def _ignore_for(template):
    """IGNORE, and at the template's top a game-map.json (or its temp or lock file), file or folder.

    One the template carried would be nobody's decisions, so it is never copied: a copy
    that is read-only or a folder could not be removed or replaced afterwards. The temp file
    is game-map.json.tmp or game-map.json.<pid>.tmp, the lock file game-map.json.lock.
    What F9 wrote while somebody played the template (bugs/<time>/) is no bug of the new game either.
    """
    top, bugs = str(template), str(Path(template) / "bugs")
    name = map_schema.MAP_FILE.lower()

    def carried(n):
        n = n.lower()
        return n == name or (n.startswith(name + ".") and n.endswith((".tmp", ".lock")))

    def ignore(directory, names):
        skip = set(IGNORE(directory, names))
        if str(directory) == top:
            skip.update(n for n in names if carried(n))
        elif str(directory) == bugs:
            skip.update(n for n in names if n != ".gdignore")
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


def scaffold(slug, title, dest=None, root=None):
    root = Path(root) if root else fc.studio_root()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
        raise SystemExit("slug must be lowercase letters, digits and dashes: %r" % slug)
    if NO_SLUG.fullmatch(slug):
        raise SystemExit("slug must be none of the names that Windows keeps for itself (con, prn, aux, nul, com0 to com9, lpt0 to lpt9), "
                         "and not bin or obj, which git leaves out: %r" % slug)
    if len(slug) > 64 or slug == "studio":  # the dashboard would not list it (studio_view.list_games)
        raise SystemExit("slug must be 64 characters at most, and not studio, the studio's own name in the event log: %r" % slug)
    target, studio_path = Path(os.path.expanduser(dest or root / "games")).resolve() / slug, root / "studio.json"
    try:
        with records.locked(studio_path):
            return _scaffold(slug, title, target, root, studio_path)
    except records.Busy as e:
        raise SystemExit("refusing to scaffold, so nothing was made: %s" % e)


def _both_sides(path):
    """What to do when git has put the lists of two computers into studio.json, else nothing."""
    try:
        marked = re.search(rb"(?m)^<{7} ", path.read_bytes())
    except OSError:
        return ""
    return (". Two computers have each begun a game, and git has left the lists of both in there: keep the games of both, each in its own "
            "{ } with a comma between them, and take out the lines that begin with <<<<<<<, ======= and >>>>>>>") if marked else ""


def _is_at(game, root, target):
    """True when a line of the list in studio.json names this folder."""
    path = game.get("path")
    try:
        return isinstance(path, str) and path != "" and (root / path).resolve() == target.resolve()
    except (OSError, ValueError, RuntimeError):  # it leads nowhere: written by hand, or a link that leads back to itself
        return False


def _taken(studio, slug, root, target):
    """The folder of another game that has this short name in studio.json, as it is written there, or None.
    The same folder is no other game: what was there is gone, for the folder is empty."""
    for game in studio.get("projects", []):
        if game.get("slug") == slug and not _is_at(game, root, target):
            return game.get("path") or "a folder that studio.json does not name"
    return None


def _left_copies(target, slug):
    """The folders in which builders of an older game with this short name worked on its tickets (C12)."""
    place, name = target.parent / ".worktrees", re.compile(re.escape(slug) + r"-T-[0-9]+", re.I)
    try:
        return [str(place / n) for n in sorted(os.listdir(str(place))) if name.fullmatch(n)]
    except OSError:  # nearly always: there is no such place
        return []


def _git(root, *words):
    """What a git command said in the studio's folder, or None when there is no git, or that folder is in no repository."""
    program, env = shutil.which("git"), {k: v for k, v in os.environ.items() if k.upper() not in _NOT_OURS}
    if program is None:
        return None
    try:
        said = subprocess.run([program, "-C", str(root)] + list(words), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", env=dict(env, LANGUAGE="en"))
    except OSError as e:  # it is there and cannot be started
        return subprocess.CompletedProcess(words, 128, "", str(e))
    return None if "not a git repository (or any" in said.stderr else said


def _asked(root, *words):
    """The lines of git's answer, none when there is nobody to ask. A git that is there and refuses to answer stops the command."""
    said = _git(root, *words)
    if said is not None and said.returncode not in (0, 1):  # 1: check-ignore found nothing
        raise SystemExit("refusing to scaffold, so nothing was made. git does not answer for the studio's folder, %s, so nobody can tell "
                         "whether it would save the game, and whether an older game with this short name left branches of its tickets. "
                         "Mend that first. git says: %s" % (root, said.stderr.strip() or "exit code %d" % said.returncode))
    return said.stdout.splitlines() if said else []


def _left_branches(root, slug):
    """The branches of an older game's tickets in the studio's own repository, and as origin/... those on GitHub, from where
    tools/carry.py brings them here again: they outlive the game's folder (C12)."""
    # git's short form is another one when a tag has that name
    said = _asked(root, "for-each-ref", "--format=%(refname)", "refs/heads/ticket", "refs/remotes/origin/ticket")
    name = re.compile("(?:origin/)?ticket/" + re.escape(slug) + r"-T-[0-9]+", re.I)
    return [branch for branch in (re.sub("^refs/(?:heads|remotes)/", "", line) for line in said) if name.fullmatch(branch)]


def _some(found):
    return ", ".join(found[:3]) + (" and %d more" % (len(found) - 3) if len(found) > 3 else "")


def _cannot_be_made(target):
    """Why the game's folder cannot be made, or takes no file, else None. It is tried, and what that made is taken away again."""
    new = [folder for folder in [target] + list(target.parents) if not os.path.lexists(folder)]
    why = fc._not_writable(target)
    for folder in new:
        try:
            folder.rmdir()
        except OSError:  # it could not be made, or somebody else has put something into it
            pass
    return why


def _reason(e):
    """What went wrong with a file, for a message. copytree goes on with the others and gives a list at the end: [(from, to, why)]."""
    files = e.args[0] if isinstance(e, shutil.Error) and isinstance(e.args[0], list) else []
    if not files:
        return str(e)
    _, to, why = files[0]
    return (why if str(to) in why else "%s: %s" % (to, why)) + (" (and %d more files)" % (len(files) - 1) if files[1:] else "")


def _told_of(slug):
    """True when the log tells more of a game with this short name than that one was made, or was refused."""
    mine = [e.get("type") for e in fc.read_events_raw() if e.get("project") == slug]
    begun = max((i for i, kind in enumerate(mine) if kind == "project.created"), default=-1)
    return any(kind not in ("map.created", "control.blocked") for kind in mine[begun + 1:])


def _scaffold(slug, title, target, root, studio_path):
    """scaffold() once the slug is a good one and the lock of studio.json is held."""
    try:
        studio = _read_studio(studio_path)
    except (OSError, ValueError, RecursionError) as e:
        raise SystemExit("refusing to scaffold: %s lists the games of this studio and cannot be read, so nothing was made. "
                         "Mend it first: %s%s" % (studio_path, e, _both_sides(studio_path)))
    try:
        if target.exists() and not target.is_dir():
            raise SystemExit("target exists and is no folder: %s" % target)
        if target.exists() and any(target.iterdir()):
            raise SystemExit("target exists and is not empty: %s%s" % (target, "" if any(
                _is_at(game, root, target) for game in studio.get("projects", [])) else
                ". It is not in the list of this studio's games. A command that was stopped halfway leaves such a folder: delete it when "
                "nothing in it is needed, and run the same command again."))
    except OSError as e:
        raise SystemExit("refusing to scaffold, so nothing was made. The game's folder cannot be looked at: %s" % e)
    other = _taken(studio, slug, root, target)
    if other:
        raise SystemExit("this studio already has a game with the short name %s, in %s, so nothing was made. Choose another short "
                         "name. (If that game is gone for good, take it out of %s first.)" % (slug, other, studio_path))
    listed = _listed(target, root)
    copies, branches = _left_copies(target, slug), []
    # git leaves out the whole folder of the studio that the dashboard shows as a demo: there is nothing to ask then
    if not Path(listed).is_absolute() and not _asked(root, "check-ignore", "--", "."):
        if _asked(root, "check-ignore", "--", listed + "/"):
            raise SystemExit("refusing to scaffold, so nothing was made. git leaves out %s, so the game would never be saved. The line that says "
                             "so: %s. Choose another short name or another folder." % (
                                 listed, "".join(_asked(root, "check-ignore", "-v", "--", listed + "/")).split("\t")[0]))
        branches = _left_branches(root, slug)
    if copies or branches:
        told, how = [], []
        if copies:
            told.append("These folders are builders' copies of tickets of an older game with this short name: %s." % _some(copies))
            how.append("move those folders away or delete them" + ("" if branches else "."))
        if branches:
            told.append("These branches hold the work on tickets of an older game with this short name: %s." % _some(branches))
            there = [branch[len("origin/"):] for branch in branches if branch.startswith("origin/")]
            here = [branch for branch in branches if not branch.startswith("origin/")]
            lines = ["git worktree prune", "git branch -D " + " ".join(here)] if here else []
            lines += ["git push origin --delete " + " ".join(there)] if there else []
            how.append("run %s in the studio's folder, %s. That deletes the branches for good:%s" % (
                "this line" if len(lines) == 1 else "these lines", root, "".join("\n  " + line for line in lines)))
        raise SystemExit("refusing to scaffold, so nothing was made. %s The tickets of the new game would go on with that work. Choose another "
                         "short name. Or, when nobody needs that work any more, %s" % (" ".join(told), ", and then ".join(how)))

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
                 "studio_version": studio.get("version", "0.1.0"),
                 "engine": studio.get("engine", "godot")})
    game.setdefault("godot_version", studio.get("godot_version", GODOT_VERSION))  # the template's, whose project is made for it
    # The renderer is stated from the copied project itself, further down, never carried over from the template's game.json.
    problems = game_schema.validate({field: value for field, value in game.items() if field != "renderer"})
    if problems:
        came = {"title": "--title", "studio_version": "version in %s" % studio_path, "engine": "engine in %s" % studio_path,
                "godot_version": "godot_version in %s" % (template / "game.json" if "godot_version" in template_game else studio_path)}
        raise SystemExit("refusing to write an invalid game.json, so nothing was made: " + "; ".join(
            problem + "".join(". It comes from %s and is %s" % (came[field], ascii(game[field])[:60])
                              for field in came if "'%s'" % field in problem) for problem in problems))
    # The studio's game map. Without a usable one the game is still made, with no game-map.json.
    studio_map, map_problems = map_schema.read_map(root / "catalog")  # (None, problems) unless it is valid
    why = _cannot_be_made(target)
    if why:
        raise SystemExit("refusing to scaffold, so nothing was made. The game's folder cannot be written: %s" % why)

    # From this line on the game is a new one, whatever the log says of its name. So it stands there before the first file does.
    told_of = _told_of(slug)
    begun = fc.emit("project.created", "created %s (%s)" % (slug, title), project=slug,
                    actor=fc.current_role(), data={"title": title, "path": listed})
    if fc.not_written(begun):
        raise SystemExit("refusing to scaffold: the event log, %s, could not be written, so nothing was made. It has to say first that this "
                         "is a new game. Run the same command again. (%s)" % (fc.events_path(), fc.not_written(begun)))
    if told_of:
        sys.stderr.write("WARNING: the event log already tells of a game with the short name %s. Nothing of that counts any more, for this "
                         "is a new game: no approval, no gate that waits and no check, also not if that game's folder is put back.\n" % slug)

    try:
        _make(target, game, root, studio_map, map_problems)
    except BaseException as e:  # half a game would stand in the way of the same command
        shutil.rmtree(target, ignore_errors=True)  # nothing else was in there
        if not isinstance(e, OSError):
            raise
        raise SystemExit("STOP the game could not be made in %s: %s. Mend that%s and run the same command again." % (
            target, _reason(e), ", delete that folder" if os.path.lexists(target) else ""))

    studio["projects"] = [p for p in studio.get("projects", []) if p.get("slug") != slug] + [
        {"slug": slug, "title": title, "path": listed}]
    try:
        records.write_atomic(studio_path, (json.dumps(studio, indent=2) + "\n").encode("utf-8"))
    except OSError as e:
        raise SystemExit("STOP the game was made in %s, but the list of this studio's games, %s, could not be changed: %s. Mend that, "
                         "delete the game's folder and run the same command again." % (target, studio_path, e))
    return target


def _make(target, game, root, studio_map, map_problems):
    """Write every file of a new game into its folder, which is empty or not there."""
    slug, title, template = game["slug"], game["title"], root / "templates" / "godot-game"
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
            if f.name not in FORMS:
                (docs / f.name).write_bytes(f.read_bytes().replace(b"{{title}}", title.encode("utf-8")))
    else:
        sys.stderr.write("WARNING: %s not found; docs/ left empty.\n" % src_docs)

    for d in NOT_THE_GAME:
        (target / d).mkdir(exist_ok=True)
        (target / d / ".gdignore").touch()
    if Path(_listed(target, root)).is_absolute() and not (target / ".gitattributes").exists():
        (target / ".gitattributes").write_text(GITATTRIBUTES, encoding="utf-8", newline="\n")


def give_art(game, template):
    """Put into a game what it lacks to draw the pictures of Assets/Art. Returns what that was, as lines for the person."""
    game, template, said, new = Path(game), Path(template), [], {}

    def read(name):
        return (game / name).read_bytes().decode("utf-8", "surrogateescape") if (game / name).is_file() else ""

    def ended(text):
        end = "\r\n" if "\r\n" in text else "\n"
        return text + ("" if not text or text.endswith("\n") else end), end
    if not (game / ART).exists():
        for name in (ART, ART + ".uid"):
            new[name] = (template / name).read_bytes()
        said.append("%s, which draws them" % ART)
    project = read(godot_run.PROJECT)
    counts = re.sub(r"(?s)<!--.*?-->", "", project)  # what stands in a comment does nothing
    line = re.search(r"<EmbeddedResource [^\n]*Assets/Art/[^\n]*/>", (template / godot_run.PROJECT).read_text(encoding="utf-8"))[0]
    there = re.findall(r"(?s)<EmbeddedResource\s[^>]*?(?:/>|>.*?</EmbeddedResource>)", counts)
    there = [one for one in there if re.search(r"Assets[/\\]Art[/\\]", one)]
    asks = ART in new or '"Art/" + name' in read(ART)  # a class of the game's own may know them by other names
    if not there or asks and not any(re.search(r"[\">]Art/%\(Filename\)[\"<]", one) for one in there):
        lines = ['    <EmbeddedResource Remove="Assets/Art/*.svg" />'] * bool(there) + ["    " + line]  # the same file twice does not build
        before, last, behind = project.rpartition("</Project>")
        if counts.count("</Project>") != 1 or re.search(r"\S", behind):
            raise SystemExit("STOP nothing was changed: %s does not end as a project of .NET does" % (game / godot_run.PROJECT))
        end = ended(project)[1]
        new[godot_run.PROJECT] = (before + end.join(["  <ItemGroup>", *lines, "  </ItemGroup>", "", last]) + behind).encode("utf-8", "surrogateescape")
        said.append("the line in %s that puts Assets/Art/*.svg into the program" % godot_run.PROJECT)
    if not (game / "Assets/Art/.gdignore").exists():
        if list((game / "Assets/Art").glob("**/*.import")):  # Godot would lose the pictures that it has there
            said.append("nothing that keeps Godot out of Assets/Art, for it has imported pictures there. So `godot_run.py sync` after each new one")
        else:
            new["Assets/Art/.gdignore"] = b""
            said.append("the folder Assets/Art")
    origins, whose = read(ORIGINS), "Assets/Art:"
    if not re.search(r"(?m)^\s*Assets/Art/?\s*:", origins):
        text, end = ended(origins)
        its = next(row for row in (template / ORIGINS).read_text(encoding="utf-8").splitlines() if row.startswith(whose))
        new[ORIGINS] = (text + its + end).encode("utf-8", "surrogateescape")
        said.append("the line in %s that says who drew them" % ORIGINS)
    for name, data in new.items():
        (game / name).parent.mkdir(parents=True, exist_ok=True)
        records.write_atomic(game / name, data)
    return said if new else []


def _art(words):
    """The command `art`."""
    ap = argparse.ArgumentParser(prog="new_game.py art", description="Give a game that began before what it lacks to draw pictures.")
    ap.add_argument("game_dir")
    given = ap.parse_args(words).game_dir
    if fc.current_role() != "human":  # Game.csproj belongs to the build, and it is the game's own folder that changes
        msg = "C5 test protection (P2): only the conversation changes how a game is built, and here the role %r asks (new_game.py art)" % fc.current_role()
        fc.emit("control.blocked", msg, project=Path(given).name, actor=fc.current_role(), control="C5", status="blocked", data={"command": "new_game.py art"})
        sys.stderr.write("BLOCKED [C5] %s%s\n" % (msg, fc.role_note()))
        return 1
    game, root = Path(given).resolve(), fc.studio_root()
    if not (game / "game.json").is_file() or not (game / godot_run.PROJECT).is_file():
        sys.stderr.write("STOP this is no game of the studio: %s\n" % game)
        return 1
    said = give_art(game, root / "templates" / "godot-game")
    if not said:
        print("Nothing to do: the game can draw pictures already.")
        return 0
    print("The game can draw pictures now. Put in: %s." % "; ".join(said))
    listed = _listed(game, root)
    at = "git -C %s" % fc.typed(listed) if Path(listed).is_absolute() else "git"
    print("These two lines save it:\n  %s add %s\n  %s commit -m \"%s can draw pictures\"" % (
        at, "-A" if at != "git" else " ".join(fc.typed("%s/%s" % (listed, name)) for name in (ART, ART + ".uid", "Assets/Art", ORIGINS, godot_run.PROJECT)),
        at, game.name))
    return 0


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


def _as_one(argv):
    """The arguments, with a value in one word with its option: argparse takes a title that begins with a dash for another option."""
    words = []
    for word in argv:
        if words and words[-1] in WITH_A_VALUE and word.partition("=")[0] not in WITH_A_VALUE:
            words[-1] += "=" + word
        else:
            words.append(word)
    return words


def main(argv=None):
    words = list(sys.argv[1:] if argv is None else argv)
    if words[:1] == ["art"] and not any(word.partition("=")[0] == "--title" for word in words):  # with a title it is a game called art
        return _art(words[1:])
    ap = argparse.ArgumentParser(description="Create a new game from the template.")
    ap.add_argument("slug")
    ap.add_argument("--title", required=True)
    ap.add_argument("--dest", help="parent directory of a game outside the studio; without it the game goes in games/<slug>")
    a = ap.parse_args(_as_one(words))
    if fc.current_role() == "builder":
        msg = ("C3 spec change control (P1): role 'builder' may not begin a game: studio.json, game.json and docs/ are not the "
               "builder's to write (new_game.py). The person begins one with /new-game.")
        fc.emit("control.blocked", msg, project=a.slug, actor="builder", control="C3", status="blocked", data={"command": "new_game.py"})
        sys.stderr.write("BLOCKED [C3] %s%s\n" % (msg, fc.role_note()))
        return 1
    unguarded = None if a.slug == "verify-tmp" else fc.second_folder() or fc.guards_seen()
    if unguarded:  # the first evening would go into a game about which nothing can be decided
        msg = "C12 worktree isolation (P4): no game was made: %s (new_game.py)" % unguarded
        fc.emit("control.blocked", msg, project=a.slug, control="C12", status="blocked", data={"command": "new_game.py"})
        sys.stderr.write("BLOCKED [C12] %s\n" % msg)
        return 1
    target, root = scaffold(a.slug, a.title, a.dest), fc.studio_root()
    print("Created %s" % target)
    if fc.godot_bin():
        print("Godot is writing the title \"%s\" into project.godot. This takes a few seconds." % a.title, flush=True)
    undone = _title_undone(target)
    listed = _listed(target, root)
    shown, elsewhere, git = fc.typed(listed), Path(listed).is_absolute(), shutil.which("git")
    changed = [] if elsewhere else [shown]
    changed += ["studio.json"] + (["log"] if fc.events_path().parent == root / "log" else [])  # STUDIO_EVENTS can name another file
    lines = ["git add %s" % " ".join(changed), "git commit -m \"New game: %s\"" % a.slug]
    yet = "The new files are not saved in git yet. " + ("" if git else "git was not found on this computer, so install it first. ")
    if elsewhere:
        print(yet + "This line (PowerShell) gives the game a repository of its own and saves them there:")
        print("  git -C %s init; git -C %s add -A; git -C %s commit -m \"Initial scaffold\"" % (shown, shown, shown))
    if git and _git(root, "rev-parse") is None:
        print("The studio's folder, %s, is in no git repository, so nothing in there can be saved, and the tickets of a game in there get "
              "no copies (C12). These three lines make it one and save everything:" % root)
        lines[0:1] = ["git init", "git add -A"]
    elif elsewhere:
        print("These two save what the studio wrote down about it, in the studio's folder, %s. (When git says that there is nothing to "
              "commit, it is saved already.)" % root)
    else:
        print(yet + "These two lines do it, in the studio's folder, %s:" % root)
    for line in lines:
        print("  " + line)
    print("Next:")
    print("  python tools/checks.py %s" % shown)
    print("  Then the person says what the game is. In a run `python tools/whats_next.py` names how they are asked. Otherwise it goes into docs/concept.md in "
          "their own words, and /gate concept comes next.")
    if (target / map_schema.MAP_FILE).is_file():
        print("  /map shows the parts a small game needs and suggests the next one.")
    if undone:
        print("STILL TO DO: Godot has not written the title \"%s\" into project.godot, and check C7 fails until it has. The reason: %s. "
              "Once that is mended, these lines have it written and save it:" % (a.title, undone.rstrip(".")))
        print("  python tools/godot_run.py setup %s" % shown)
        at = "git -C %s" % shown if elsewhere else "git"
        print("  %s add %s" % (at, "-A" if elsewhere else shown))
        print("  %s commit -m \"The title of %s\"" % (at, a.slug))
    return 0


if __name__ == "__main__":
    sys.exit(main())
