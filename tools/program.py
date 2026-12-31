#!/usr/bin/env python3
"""Make a program out of a game, for somebody who has neither Godot nor .NET nor this studio.

Controls: C8 (boot smoke: the program is started once before anybody calls it finished), C24 (only Godot writes how it is made,
in a copy: tools/godot_program.gd). Principles: P3 (enforce, don't ask), P5 (evidence).

  python tools/program.py make <game_dir> [--for windows|mac|linux]

Without --for it is for the computer that this runs on. The .zip lies in programs/, in the studio's folder. Git does not look there,
and the person finds it: Finder hides .studio/. Beside it lies a text of the same name that says whether it was started, and what
whoever gets it has to press.

A pass is only what was seen. The .zip is unpacked into an empty folder and started there without a window, with nothing of Godot, .NET
or the studio in its environment. It has to run for some seconds, print no error, and say with which values it plays, which only the game's
own code does. One that fails is not kept. One for another kind of computer cannot be started here, and the tool says so.

It needs Godot's own part for that kind of computer (`python tools/setup_computer.py --program <kind>`), and .NET fetches its parts
from nuget.org the first time. Nothing in the game's folder is changed. The boot test and what is no part of the game stay out.
Where a picture, a sound or a font in the game comes from stands in Assets/ORIGINS.txt, a line for each file or folder:
  Assets/Art/frog.png: Frogs by Ann Example, https://example.com/frogs, CC0
The words go along in LICENSES.txt, and the text names each such file of which nothing stands there.
Python stdlib only.
"""
import argparse
import datetime
import json
import os
import platform
import re
import shutil
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import godot_run  # noqa: E402
import setup_computer  # noqa: E402

SCRIPT = Path(__file__).resolve().parent / "godot_program.gd"
LICENCE = Path(__file__).resolve().parent.parent / "LICENSE"  # every game has parts of the template in it
ORIGINS = "Assets/ORIGINS.txt"
OF_SOMEBODY = set(".png .jpg .jpeg .webp .svg .bmp .tga .exr .hdr .wav .ogg .mp3 .ogv .ttf .otf .woff .woff2 .fnt .glb .gltf .obj .fbx .blend".split())
KINDS = {  # -> (what Godot calls it, the processors that it is for, how the file ends that Godot makes, what .NET calls it)
    "windows": ("Windows Desktop", "x86_64", ".exe", "win-x64"),
    "mac": ("macOS", "universal", ".zip", "osx-arm64"),
    "linux": ("Linux", "x86_64", ".x86_64", "linux-x64"),
}
HERE = {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")
CALLED = {"windows": "Windows", "mac": "a Mac", "linux": "Linux"}
PRESS = {  # nobody has signed the program, and that costs money each year
    "windows": "Unpack the .zip and open the program in it. Windows may warn that it has protected the PC, because nobody has signed the "
               "program: press \"More info\", then \"Run anyway\".",
    "mac": "Unpack the .zip, move the game into the folder Applications and open it. The Mac refuses it the first time, because nobody has "
           "signed the program: open System Settings, Privacy & Security, and press \"Open Anyway\" there.",
    "linux": "Unpack the .zip and open the program in it. When nothing happens, allow in its properties that it is run as a program.",
}
SOLUTION = f"""Microsoft Visual Studio Solution File, Format Version 12.00
Project("{{FAE04EC0-301F-11D3-BF4B-00C04F79EFBC}}") = "Game", "{godot_run.PROJECT}", "{{6B1D9928-0000-4000-8000-000000000001}}"
EndProject
Global
	GlobalSection(SolutionConfigurationPlatforms) = preSolution
		ExportRelease|Any CPU = ExportRelease|Any CPU
	EndGlobalSection
	GlobalSection(ProjectConfigurationPlatforms) = postSolution
		{{6B1D9928-0000-4000-8000-000000000001}}.ExportRelease|Any CPU.ActiveCfg = ExportRelease|Any CPU
		{{6B1D9928-0000-4000-8000-000000000001}}.ExportRelease|Any CPU.Build.0 = ExportRelease|Any CPU
	EndGlobalSection
EndGlobal
"""  # not the newer Game.slnx: on Windows Godot 4.8.0 does not find that
EXPORT_LIMIT = 1800  # seconds: .NET may have to fetch its parts first. Without that it takes half a minute, for a Mac longer
FRAMES = 600  # so many the program plays by itself. Without a window Godot rests after each, so they take more than 4 seconds
START_LIMIT = 90
SIGN = re.compile(r"^tuning: (?!.*\(not playing\))", re.M)  # Assets/Game/SimRunner.cs prints it when the game begins to play
LEFT_OUT = {  # what is in Godot's part for this kind of computer and not in Godot's own list. The words of both licences stand in that list
    "windows": "\n\nAlso in it:\n\nMesa 25.3.1, the part that translates shaders, https://mesa3d.org\n  (c) 2014, Connor Abbott\n"
               "  (c) 2010, 2015, Intel Corporation\n  (c) Microsoft Corporation\n  Licence: Expat\n",
    "mac": "\n\nAlso in it:\n\nMoltenVK, https://github.com/KhronosGroup/MoltenVK\n  (c) 2015-2026, The Brenwill Workshop Ltd.\n  Licence: Apache-2.0\n",
}
RUNTIME = re.compile(r'"runtimepack\.(Microsoft\.NETCore\.App\.Runtime\.[\w-]+)/([\w.-]+)"')  # which .NET is in it, in Game.deps.json


def _strip(made):
    """Take out of a copy what does not belong into the program."""
    for folder in [path.parent for path in made.rglob(".gdignore")] + [made / "Assets" / "Tests", made / "Assets" / "Editor"]:
        shutil.rmtree(folder, ignore_errors=True)
    # game.json and the map: the game reads what lies in Assets/. And what an editor has left there: beside SOLUTION Godot takes no second one
    for path in [path for ending in ("json", "md", "sln", "slnx") for path in made.glob("*." + ending)]:
        path.unlink()


def _origins(made):
    """(What stands in the game about where its pictures, sounds and fonts come from, the names of those of which nothing stands there)"""
    path = made / ORIGINS
    text = path.read_text(encoding="utf-8-sig", errors="replace").strip() if path.is_file() else ""
    known = [line.partition(":")[0].strip().rstrip("/") for line in text.split("\n") if line.partition(":")[2].strip()]
    files = [file.relative_to(made) for file in sorted(made.rglob("*")) if file.suffix.lower() in OF_SOMEBODY]
    return text, [file.as_posix() for file in files if not {file.as_posix(), *(folder.as_posix() for folder in file.parents)} & set(known)]


def _dotnets_licences(names):
    """The licence texts of the .NET that is in the program, out of the very packages that it came from."""
    ran = godot_run.run([shutil.which("dotnet"), "nuget", "locals", "global-packages", "--list"], Path.cwd(), 60)
    found = re.search(r"global-packages: *(.+)", ran.out)
    folder = found and Path(found[1].strip())
    texts = []
    for name, version in names[:1]:  # the same words for every processor
        for file in ("LICENSE.TXT", "THIRD-PARTY-NOTICES.TXT"):
            path = folder / name.lower() / version / file if folder else Path(file)
            if not path.is_file():
                raise godot_run.Problem(f"the licence of .NET was not found ({path}), and no program may be given away without it")
            texts.append(path.read_text(encoding="utf-8-sig", errors="replace"))
    if not texts:
        raise godot_run.Problem("the program holds no .NET, so the game's own code cannot run in it")
    return "\n\n".join(texts)


def _export(godot, made, game, name, kind, work, report):
    """Let Godot make the program out of a copy. Returns the folder that is to be packed."""
    what, processors, ending, dotnets = KINDS[kind]
    options = {"custom_template/release": str(setup_computer.part(kind)), "binary_format/architecture": processors,
               "dotnet/include_debug_symbols": False}  # with them the program names the folders of this computer, and so its owner
    settings = {}
    if kind == "mac":
        options |= {"application/bundle_identifier": "seedworks.grove." + re.sub(r"[^A-Za-z0-9-]", "-", game["slug"]),
                    "codesign/codesign": 1}  # Godot's own, without a name: a Mac with Apple's processor starts nothing without any
        settings = {"rendering/textures/vram_compression/import_etc2_astc": True}  # Godot makes none for a Mac without
    given = work / "program.json"
    given.write_text(json.dumps({"platform": what, "options": options, "settings": settings, "licences": str(work / "godot.txt")}),
                     encoding="utf-8")
    godot_run._must(godot_run.verdict(godot_run.windowless(godot, made, "--script", str(SCRIPT), "--", str(given), timeout=120,
                                                           log=work / "1.log"), "writing how the program is made"))
    # Without this file Godot packs the game without its code, prints an error and ends well
    (made / "Game.sln").write_text(SOLUTION, encoding="utf-8")
    godot_run._must(godot_run.import_assets(godot, made) or godot_run.build(made))  # Godot does not say why a build failed
    report(f"Making the program for {CALLED[kind]}. This takes a minute or two, and longer the first time, when .NET fetches its parts.")
    folder = work / "out" / name
    folder.mkdir(parents=True)
    out = folder / (name + ending)
    ran = godot_run.windowless(godot, made, "--export-release", "program", str(out), timeout=EXPORT_LIMIT, log=work / "2.log")
    problem = godot_run.verdict(ran, "making the program") or (None if out.is_file() else "Godot reported no error but made no program")
    if problem:
        if "Failed to build project" in godot_run._said(ran):  # Godot does not say why, and .NET does when it is asked for the same
            problem = godot_run.build(made, more=("-c", "ExportRelease", "-r", dotnets, "--self-contained")) or problem
        raise godot_run.Problem(problem, godot_run._said(ran))
    if kind == "mac":
        with zipfile.ZipFile(out) as z:
            inside = [z.read(entry).decode("utf-8") for entry in z.namelist() if entry.endswith("/Game.deps.json")]
    else:
        inside = [path.read_text(encoding="utf-8") for path in folder.glob("data_*/Game.deps.json")]
    texts = [f"{name} has free programs of others in it. Their makers ask that these texts go along with every copy.",
             "Godot, https://godotengine.org\n\n" + (work / "godot.txt").read_text(encoding="utf-8") + LEFT_OUT.get(kind, ""),
             ".NET, https://dotnet.microsoft.com\n\n" + _dotnets_licences(RUNTIME.findall("\n".join(inside))),
             "Seedworks Grove, https://github.com/solorzao/seedworks-grove\n\n" + LICENCE.read_text(encoding="utf-8")]
    if origins := _origins(made)[0]:
        texts.insert(1, "Pictures, sounds and fonts\n\n" + origins)
    (folder / "LICENSES.txt").write_text(("\n\n" + "=" * 100 + "\n\n").join(texts), encoding="utf-8", newline="\n")
    return folder


def _pack(folder, kind, to):
    """Everything in one .zip, with the folder's name in front. Each file says that it may be started, or not, also when this is Windows,
    which knows nothing of that."""
    its = folder / (folder.name + ".zip")
    with zipfile.ZipFile(to, "w", zipfile.ZIP_DEFLATED) as z:
        if kind == "mac":  # as Godot has packed it, for the signature counts every file
            with zipfile.ZipFile(its) as made:
                for entry in made.infolist():
                    data, entry.filename = made.read(entry), f"{folder.name}/{entry.filename}"
                    z.writestr(entry, data)
        for path in sorted(path for path in folder.rglob("*") if path.is_file() and path != its):
            entry = zipfile.ZipInfo.from_file(path, f"{folder.name}/{path.relative_to(folder).as_posix()}")
            entry.compress_type, entry.create_system = zipfile.ZIP_DEFLATED, 3
            starts = kind == "linux" and path.parent == folder and path.suffix == KINDS[kind][2]
            entry.external_attr = (0o100755 if starts else 0o100644) << 16
            z.writestr(entry, path.read_bytes())


def _unpack(zipped, to):
    """As whoever gets it does: with the rights that stand in the .zip, which Python leaves out."""
    with zipfile.ZipFile(zipped) as z:
        for entry in z.infolist():
            path = Path(z.extract(entry, to))
            if entry.external_attr >> 16 and not path.is_dir():
                path.chmod(entry.external_attr >> 16 & 0o777)


def can_start(kind):
    """Can a program of this kind run on this computer?"""
    return kind == HERE and (kind != "linux" or platform.machine().lower() in ("x86_64", "amd64"))


def start(zipped, kind, work):
    """Unpack the program into an empty folder and let it play by itself for some seconds. Raises Problem when it did not go well."""
    there, home = work / "unpacked", work / "home"
    home.mkdir()
    _unpack(zipped, there)
    found = [path for path in (there.glob("*/*.app/Contents/MacOS/*") if kind == "mac" else there.glob("*/*" + KINDS[kind][2]))]
    if len(found) != 1:
        raise godot_run.Problem("the .zip does not hold one program to start")
    bare = {name: "" for name in os.environ if name.upper().startswith(("PATH", "DOTNET", "NUGET", "GODOT", "STUDIO", "MSBUILD"))}
    bare |= dict.fromkeys(("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"), str(home))
    log = work / "program.log"
    ran = godot_run.run([found[0], "--headless", "--log-file", log, "--quit-after", str(FRAMES)], found[0].parent, START_LIMIT, also=bare)
    if not godot_run.HEADER.search(ran.out) and log.is_file():  # on Windows a finished program may print nowhere else
        ran.out = log.read_text(encoding="utf-8", errors="replace")
    problem = godot_run.verdict(ran, "the finished program") or (
        None if SIGN.search(ran.out) else "the finished program started, but nothing shows that the game's own code ran") or (
        None if ran.seconds >= godot_run.SHORT else f"the finished program closed itself after {ran.seconds:.1f} seconds, so nobody could play it")
    if problem:
        raise godot_run.Problem(problem, godot_run._said(ran))
    return ran.seconds


def make(game_dir, kind=HERE, report=godot_run._say):
    """Make the program. Returns (the .zip, the text that says what was seen)."""
    game = godot_run._game(game_dir, is_set_up=True)
    godot_run._must(godot_run._hidden(game))
    about, godot = json.loads((game / "game.json").read_text(encoding="utf-8-sig")), godot_run._its_godot(game)
    if not setup_computer.part(kind).is_file():
        raise godot_run.Problem(setup_computer.to_get_part(kind))
    name = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "", str(about["title"])).strip(" .")[:60] or about["slug"]  # what no system allows in a name
    today = datetime.date.today().isoformat()
    to = fc.studio_root() / "programs" / f"{about['slug']}-{today}-{kind}.zip"
    with godot_run._Work() as work:
        report("Preparing the game.")
        made, zipped = work / "game", work / to.name
        commit = godot_run._commit(game)
        godot_run.copy(game, made)
        _strip(made)
        unknown = _origins(made)[1]
        _pack(_export(godot, made, about, name, kind, work, report), kind, zipped)
        if can_start(kind):
            report("Starting it once, without a window, as somebody would who has neither Godot nor .NET.")
            seen = f"It was started on this computer and ran for {start(zipped, kind, work):.0f} seconds without a window and without an error."
        else:
            seen = f"Nobody has started it. That takes {'a computer with ' if kind != 'mac' else ''}{CALLED[kind]}: try it on one before you give it away."
        to.parent.mkdir(exist_ok=True)
        part = to.with_suffix(".part")
        try:
            shutil.copyfile(zipped, part)
            os.replace(part, to)
        except PermissionError:  # Windows replaces no file that a program has open
            if not to.is_file():
                raise
            raise godot_run.Problem(f"the program that was made today is open in another window or program ({to.name}), so the new one could not "
                                    "take its place. Close it there, and make the program once more")
        finally:
            part.unlink(missing_ok=True)
    also = "" if re.search(r'^config/icon="[^"]', (game / "project.godot").read_text(encoding="utf-8"), re.M) else (
        "The game has no icon of its own, so the program shows Godot's.\n")
    if unknown:
        also += (f"Nobody has written down where these come from: {godot_run._few(unknown)}. Find out whether you may give them away "
                 "before you give away the program.\n")
    text = f"{name} for {CALLED[kind]}, made on {today}.\n{seen}\n{also}For whoever gets it: {PRESS[kind]}\nMade from: {commit}\n"
    to.with_suffix(".txt").write_text(text, encoding="utf-8", newline="\n")
    return to, text


@godot_run._stoppable()
def main(argv=None):
    ap = argparse.ArgumentParser(description="Make a program out of a game, to give to somebody else.")
    p = ap.add_subparsers(dest="command", required=True).add_parser("make", help="make it, and start it once")
    p.add_argument("game_dir")
    p.add_argument("--for", dest="kind", choices=list(KINDS), default=HERE, help="the kind of computer (default: this one)")
    args = ap.parse_args(argv)
    try:
        to, text = make(args.game_dir, args.kind)
        print(f"{text}The program: {to}", flush=True)
        return 0
    except (godot_run.Problem, OSError, ValueError, KeyError) as e:
        if getattr(e, "said", ""):
            print(godot_run._shortened(e.said), file=sys.stderr)
        print(f"PROBLEM: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
