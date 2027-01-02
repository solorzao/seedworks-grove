#!/usr/bin/env python3
"""Make a program out of a game, for somebody who has neither Godot nor .NET nor this studio.

Controls: C8 (boot smoke: the program is started once before anybody calls it finished), C24 (only Godot writes how it is made,
in a copy: tools/godot_program.gd). Principles: P3 (enforce, don't ask), P5 (evidence).

  python tools/program.py make <game_dir> [--for windows|mac|linux]

Without --for it is for the computer that this runs on. The .zip lies in programs/, in the studio's folder. Git does not look there,
and the person finds it: Finder hides .studio/. Beside it lies a text of the same name that says whether it was started, what somebody
might still want to add, and what whoever gets it has to press.

In the .zip lies READ ME.txt: what the game is, how to start it, its keys, known problems, who made it, and how to get rid of it. The game's
own words in it come from Assets/ABOUT.txt, a text that begins with one or two sentences about the game. Then come the headings `Keys` (a line
for each, with a colon), `Made by` and `Known problems`, each on a line of its own. What is missing is left out, and nobody is named whose
name does not stand there.
The version is the day, in Assets/VERSION.txt of the program and in its name. When the game has changed since the one that was made earlier
on that day, it gets a letter: 2027-01-01b.
The icon is Assets/Art/icon.svg: a whole picture, square, that can still be told at 16 pixels. Without it Godot draws one from the figure in
Assets/Art that is called like the game or has the most in it, out of the near view of the north star that the person has chosen (docs/star), or from the
first letter of the game's name (tools/godot_program.gd).
The window shows it too until the game draws, in place of Godot's sign.

A pass is only what was seen. The .zip is unpacked into an empty folder and started there without a window, with nothing of Godot, .NET
or the studio in its environment. It has to run for some seconds, print no error, and say with which values it plays, which only the game's
own code does. READ ME.txt and the icon are read out of the .zip again. One that fails is not kept. One for another kind of computer cannot be started here, and the tool says so.

It needs Godot's own part for that kind of computer (`python tools/setup_computer.py --program <kind>`), and .NET fetches its parts
from nuget.org the first time. Nothing in the game's folder is changed. The boot test and what is no part of the game stay out.
Where a picture, a sound or a font in the game comes from stands in Assets/ORIGINS.txt, a line for each file or folder:
  Assets/Art/frog.png: Frogs by Ann Example, https://example.com/frogs, CC0
The words go along in LICENSES.txt, and the text names each such file of which nothing stands there. The licence of the game's letters stands
in there whole (tools/letters.py).
Python stdlib only.
"""
import argparse
import datetime
import json
import os
import platform
import re
import shutil
import struct
import sys
import textwrap
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import drafts  # noqa: E402
import factory_common as fc  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import godot_run  # noqa: E402
import goes_on  # noqa: E402
import letters  # noqa: E402
import photos  # noqa: E402
import setup_computer  # noqa: E402
import styles  # noqa: E402

SCRIPT = Path(__file__).resolve().parent / "godot_program.gd"
LICENCE = Path(__file__).resolve().parent.parent / "LICENSE"  # every game has parts of the template in it
ORIGINS = "Assets/ORIGINS.txt"
ABOUT = "Assets/ABOUT.txt"
PONGS = LICENCE.parent / "templates" / "godot-game" / ABOUT  # a new game begins with these words, and they are about Pong
HEADINGS = ("Keys", "Made by", "Known problems")
README = "READ ME.txt"
ICON = "program-icon.png"  # in the copy
OF_SOMEBODY = set(".png .jpg .jpeg .webp .svg .bmp .tga .exr .hdr .wav .ogg .mp3 .ogv .ttf .otf .woff .woff2 .fnt .glb .gltf .obj .fbx .blend".split())
KINDS = {  # -> (what Godot calls it, the processors that it is for, how the file ends that Godot makes, what .NET calls it)
    "windows": ("Windows Desktop", "x86_64", ".exe", "win-x64"),
    "mac": ("macOS", "universal", ".zip", "osx-arm64"),
    "linux": ("Linux", "x86_64", ".x86_64", "linux-x64"),
}
HERE = {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")
CALLED = {"windows": "Windows", "mac": "a Mac", "linux": "Linux"}
PRESS = {  # nobody has signed the program, and that costs money each year. {name} is the game's
    "windows": ("Click the .zip with the right mouse button and press \"Extract All\". Do not start the game inside the .zip.",
                "Open the folder that comes out of it, then the folder {name}, and in it the program {name}, the one with the picture. "
                "Leave everything in that folder together.",
                "Windows may warn that it has protected the PC, because nobody has signed the program: press \"More info\", then \"Run anyway\"."),
    "mac": ("Open the .zip. A folder comes out of it.",
            "Move the game {name} out of that folder into the folder Applications, and open it there.",
            "The Mac refuses it the first time, because nobody has signed the program: open System Settings, Privacy & Security, and press "
            "\"Open Anyway\" there."),
    "linux": ("Unpack the .zip.",
              "Open the folder {name} that comes out of it, and in it the program {name}.x86_64. Leave everything in that folder together.",
              "When nothing happens, allow in the program's properties that it is run as a program."),
}
KEPT = {  # where games keep what they keep, and how somebody gets there
    "windows": ("%APPDATA%/", "Hold the Windows key and press R, type this and press Enter:"),
    "mac": ("~/Library/Application Support/", "In the Finder press Shift, Command and G, type this and press Enter:"),
    "linux": ("~/.local/share/", "Open your files, press Ctrl and L, type this and press Enter:"),
}
FRAMES_KEYS = ("Escape: pause and settings", "M: sound off and on", "F11: the whole screen", "F9: report a problem",
               "F1: how the game runs")  # Assets/Game/Frame.cs
ICO = (16, 32, 48, 64, 128, 256)  # the sizes that Godot takes for Windows, and what a Mac calls those that it wants
ICNS = {"ic11": 32, "ic12": 64, "ic07": 128, "ic13": 256, "ic08": 256, "ic14": 512, "ic09": 512, "ic10": 1024}
EXPORT_LIMIT = 1800  # seconds: .NET may have to fetch its parts first. Without that it takes half a minute, for a Mac longer
FRAMES = 600  # so many the program plays by itself. Without a window Godot rests after each, so they take more than 4 seconds
START_LIMIT, START_MOST = 90, 900  # seconds without a word, and for all of them: it says every second how many it has drawn, also on a busy computer
SIGN = re.compile(r"^tuning: (?!.*\(not playing\))", re.M)  # Assets/Game/SimRunner.cs prints it when the game begins to play
LEFT_OUT = {  # what is in Godot's part for this kind of computer and not in Godot's own list. The words of both licences stand in that list
    "windows": "\n\nAlso in it:\n\nMesa 25.3.1, the part that translates shaders, https://mesa3d.org\n  (c) 2014, Connor Abbott\n"
               "  (c) 2010, 2015, Intel Corporation\n  (c) Microsoft Corporation\n  Licence: Expat\n",
    "mac": "\n\nAlso in it:\n\nMoltenVK, https://github.com/KhronosGroup/MoltenVK\n  (c) 2015-2026, The Brenwill Workshop Ltd.\n  Licence: Apache-2.0\n",
}
# Without this file Godot packs the game without its code, prints an error and ends well. It has to have this name: Godot searches each one for
# the project by its whole path, and does not find it on Windows, where the folder for temporary files is often called C:/Users/SOMEON~1/...
SOLUTION = f"""Microsoft Visual Studio Solution File, Format Version 12.00
Project("{{9A19103F-16F7-4668-BE54-9A1E7A4F7556}}") = "Game", "{godot_run.PROJECT}", "{{5EED0000-0000-4000-8000-000000000001}}"
EndProject
"""
RUNTIME = re.compile(r'"runtimepack\.(Microsoft\.NETCore\.App\.Runtime\.[\w-]+)/([\w.-]+)"')  # which .NET is in it, in Game.deps.json


def _strip(made):
    """Take out of a copy what does not belong into the program."""
    # Assets/Art and Assets/Photos stay: Godot packs nothing of them, but .NET builds them into the game's own code (Game.csproj)
    for folder in [path.parent for path in made.rglob(".gdignore") if path.parent not in (made / "Assets" / "Art", made / photos.IN_A_GAME)] + [made / "Assets" / "Tests", made / "Assets" / "Editor"]:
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


def _read(line):
    try:
        return line.decode("utf-8")
    except UnicodeDecodeError:  # Notepad has saved it in its old way
        return line.decode("cp1252", errors="replace")


def about(path):
    """What Assets/ABOUT.txt says: {"": [what the game is], and the lines under each heading that is there}. {} when it says nothing."""
    data = path.read_bytes() if path.is_file() else b""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):  # Notepad calls that Unicode
        text = data.decode("utf-16", errors="replace")
    else:
        text = "\n".join(map(_read, data.removeprefix(b"\xef\xbb\xbf").splitlines()))
    if PONGS.is_file() and text.split() == PONGS.read_text(encoding="utf-8-sig").split():
        return {}  # nobody has written anything about this game yet
    said, under = {}, ""
    for line in (re.sub(r"[\x00-\x08\x0e-\x1f\x7f-\x9f]", "", line).strip() for line in text.splitlines()):
        if line in HEADINGS:
            under = line
        elif re.search(r"\w", line):
            said.setdefault(under, []).append(line)
    return said


def _wrapped(line):
    hang = re.match(r"\d\. |- |", line)[0]
    return line if line.startswith(" ") else textwrap.fill(line, 78, subsequent_indent=" " * len(hang), break_long_words=False, break_on_hyphens=False)


def readme(made, name, kind, version, home):
    """The words of READ ME.txt. `home` is where the game keeps what it keeps, as Godot says it: "godot/app_userdata/My Game"."""
    its = about(made / ABOUT)
    framed = (made / "Assets/Game/Frame.cs").is_file()
    hears = {"F9": ("Frame.cs", "BugReporter.cs"), "F1": ("Pulse.cs",)}  # a game that was made earlier has keys of its own
    keys = [key for key in FRAMES_KEYS if any((made / "Assets/Game" / name).is_file() for name in hears.get(key.partition(":")[0], ("Frame.cs",)))]
    # A game may take Escape or M for itself, with `Frame.M = false;`. Then its own words say what that key does
    code = "\n".join(path.read_text(encoding="utf-8-sig", errors="replace") for path in made.glob("Assets/Game/**/*.cs"))
    keys = [key for key in keys if not re.search(rf"^\s*Frame\.{key.partition(':')[0]}\s*=\s*false\s*;", code, re.M)]
    begins, get_there = KEPT[kind]
    above, _, last = home.rpartition("/")
    folder = (begins + (above if kind == "linux" else re.sub(r"^godot\b", "Godot", above))).rstrip("/")
    parts = {"How to start it": [f"{i}. {step.format(name=name)}" for i, step in enumerate(PRESS[kind], 1)],
             "Keys": [*its.get("Keys", []), *keys],
             "Known problems": ["- " + line.lstrip("-* ") for line in its.get("Known problems", [])],
             "How to get rid of it": ["1. Delete the game.", f"2. {get_there}", "   " + (folder.replace("/", "\\") if kind == "windows" else folder),
                                      f"3. Delete the folder {last} in there. It holds " + (
                                          "your best score, your settings and the problems that you have reported." if framed else "what the game has kept.")],
             "About this program": [*(["Made by " + ", ".join(its["Made by"])] if its.get("Made by") else []), f"Version {version}, for {CALLED[kind]}",
                                    *(["Its stone, wood and ground wear photographs of real ones. They are from Poly Haven, polyhaven.com."] if (
                                        made / photos.IN_A_GAME / photos.LIST).is_file() else []),
                                    "It has free programs of others in it. What their makers say stands in LICENSES.txt."]}
    text = [name, "=" * len(name), "", *([_wrapped(" ".join(its[""])), ""] if its.get("") else [])]
    for heading, lines in parts.items():
        text += [heading.upper(), *map(_wrapped, lines), ""] if lines else []
    return "\n".join(text)


def _icons(folder):
    """The pictures in this folder in one file, as Windows wants it and as a Mac does."""
    data = {int(path.stem): path.read_bytes() for path in folder.glob("*.png")}
    ico, at = struct.pack("<3H", 0, 1, len(ICO)), 6 + 16 * len(ICO)
    for size in ICO:
        ico += struct.pack("<4B2H2I", size % 256, size % 256, 0, 0, 1, 32, len(data[size]), at)
        at += len(data[size])
    pieces = b"".join(called.encode() + struct.pack(">I", 8 + len(data[size])) + data[size] for called, size in ICNS.items())
    return ico + b"".join(data[size] for size in ICO), b"icns" + struct.pack(">I", 8 + len(pieces)) + pieces


def _look_into(zipped, name, kind, words, icons):
    """Raises Problem when somebody would get a program without READ ME, or with another icon than the game's."""
    with zipfile.ZipFile(zipped) as z:
        def only(ending):
            found = [entry for entry in z.namelist() if entry.endswith("/" + ending)]
            return z.read(found[0]) if len(found) == 1 else b""
        if only(README).decode("utf-8-sig", errors="replace").replace("\r\n", "\n") != words:
            raise godot_run.Problem(f"{README} does not lie in the .zip as it was written")
        # Windows shows what is in the program itself, a Mac what lies beside it. On Linux only the window has a picture, out of the game's own files
        holds = only({"windows": name + ".exe", "mac": "Contents/Resources/icon.icns", "linux": name + ".pck"}[kind])
    sizes = {"windows": ICO, "mac": (), "linux": (256,)}[kind]
    if not all(piece in holds for piece in [(icons / f"{size}.png").read_bytes() for size in sizes] or [_icons(icons)[1]]):
        raise godot_run.Problem("the game's icon is not in the program that Godot has made")


def _version(slug, commit):
    """The day, and a letter when the game may have changed since the program that was made earlier on that day."""
    day = datetime.date.today().isoformat()
    for letter in ("", *"bcdefghijklmnopqrstuvwxyz"):
        made = [path for kind in KINDS if (path := fc.studio_root() / "programs" / f"{slug}-{day}{letter}-{kind}.txt").is_file()]
        if not made or re.fullmatch("[0-9a-f]+", commit) and all(
                f"\nMade from: {commit}\n" in path.read_text(encoding="utf-8", errors="replace") for path in made):
            break
    return day + letter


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


def _export(godot, made, game, name, kind, version, draft, work, report, star=None):
    """Let Godot make the program out of a copy. Returns (the folder that is to be packed, the words of READ ME, from what the icon was made)."""
    what, processors, ending, dotnets = KINDS[kind]
    options = {"custom_template/release": str(setup_computer.part(kind)), "binary_format/architecture": processors,
               "dotnet/include_debug_symbols": False}  # with them the program names the folders of this computer, and so its owner
    icons = work / "icon"
    icons.mkdir()
    settings = {"application/config/icon": "res://" + ICON}  # the window shows it, and so does the taskbar
    numbers = version[:10].replace("-0", "-").replace("-", ".")  # Windows and the Mac want nothing else
    if kind == "windows":
        four = f"{numbers}.{ord(version[10:] or 'a') - ord('a')}"
        options |= {"application/icon": str(work / "icon.ico"), "application/product_name": name, "application/file_description": name,
                    "application/company_name": ", ".join(about(made / ABOUT).get("Made by", [])),
                    "application/file_version": four, "application/product_version": four}
    if kind == "mac":
        options |= {"application/bundle_identifier": "seedworks.grove." + re.sub(r"[^A-Za-z0-9-]", "-", game["slug"]),
                    "application/icon": str(work / "icon.icns"), "application/version": numbers, "application/short_version": numbers,
                    "codesign/codesign": 1}  # Godot's own, without a name: a Mac with Apple's processor starts nothing without any
        settings |= {"rendering/textures/vram_compression/import_etc2_astc": True}  # Godot makes none for a Mac without
    given = work / "program.json"
    given.write_text(json.dumps({"platform": what, "options": options, "settings": settings, "licences": str(work / "godot.txt"),
                                 "title": str(game["title"]), "draft": str(draft if draft and draft.suffix == ".svg" else ""), "icon": str(icons), "star": str(star or ""), "told": str(work / "told.json")}),
                     encoding="utf-8")
    godot_run._must(godot_run.verdict(godot_run.windowless(godot, made, "--script", str(SCRIPT), "--", str(given), timeout=120,
                                                           log=work / "1.log"), "writing how the program is made"))
    told = json.loads((work / "told.json").read_text(encoding="utf-8"))
    for file, data in zip(("icon.ico", "icon.icns"), _icons(icons)):
        (work / file).write_bytes(data)
    shutil.copyfile(icons / "256.png", made / ICON)
    (made / "Assets" / "VERSION.txt").write_text(version + "\n", encoding="utf-8", newline="\n")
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
    if (made / letters.FONT).is_file() and (made / letters.LICENCE).is_file():
        texts.insert(2, "The letters of this game\n\n" + (made / letters.LICENCE).read_text(encoding="utf-8-sig", errors="replace").strip())
    (folder / "LICENSES.txt").write_text(("\n\n" + "=" * 100 + "\n\n").join(texts), encoding="utf-8", newline="\n")
    words = readme(made, name, kind, version, told["home"])
    # An old Notepad knows neither a line's end without \r nor, without the mark in front, a letter such as an umlaut
    (folder / README).write_bytes(words.replace("\n", "\r\n").encode("utf-8-sig") if kind == "windows" else words.encode("utf-8"))
    return folder, words, told["icon"]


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
    bare |= dict.fromkeys(godot_run.PERSONS, str(home))
    log = work / "program.log"
    ran = godot_run.run([found[0], "--headless", "--log-file", log, "--print-fps", "--quit-after", str(FRAMES)], found[0].parent, START_MOST, quiet=START_LIMIT, also=bare)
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
    its, godot = json.loads((game / "game.json").read_text(encoding="utf-8-sig")), godot_run._its_godot(game)
    if not setup_computer.part(kind).is_file():
        raise godot_run.Problem(setup_computer.to_get_part(kind))
    name = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "", str(its["title"])).strip(" .")[:60].strip(" .") or its["slug"]  # what no system allows in a name
    commit = godot_run._commit(game)
    version = _version(its["slug"], commit)
    to = fc.studio_root() / "programs" / f"{its['slug']}-{version}-{kind}.zip"
    with godot_run._Work() as work:
        report("Preparing the game.")
        made, zipped = work / "game", work / to.name
        godot_run.copy(game, made)
        _strip(made)
        unknown, said = _origins(made)[1], about(made / ABOUT)
        folder, words, icon = _export(godot, made, its, name, kind, version, drafts.chosen(game), work, report, (styles.star(game) or [None])[-1])
        _pack(folder, kind, zipped)
        _look_into(zipped, name, kind, words, work / "icon")
        if can_start(kind):
            report("Starting it once, without a window, as somebody would who has neither Godot nor .NET.")
            seen = f"It was started on this computer and ran for {start(zipped, kind, work):.0f} seconds without a window and without an error."
        else:
            seen = f"Nobody has started it. That takes {'a computer with ' if kind != 'mac' else ''}{CALLED[kind]}: try it on one before you give it away."
        to.parent.mkdir(exist_ok=True)
        part = to.with_suffix(f".{os.getpid()}.part")  # of its own: the same game may be made twice at once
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
    missing = [what for key, what in (("", "what the game is about"), ("Keys", "its keys"), ("Made by", "who made it")) if not said.get(key)]
    also = f"{README} in it says how to start it" + (f", but not {' or '.join(missing)}. Tell Claude, if you want that in it" if missing else "") + "."
    if not said.get("Known problems"):
        also += " It names no known problem. If you know of one, tell Claude that too."
    also += {"own": "", "figure": "\nIts icon was made from a picture of the game. Claude can draw one of its own, if you want another.",
             "star": "\nIts icon was cut out of the picture of your north star. Claude can draw one of its own, if you want another.",
             "letter": "\nIts icon is a plain one, for the game has no picture that would do. Claude can draw one, if you want."}[icon] + "\n"
    if unknown:
        also += (f"Nobody has written down where these come from: {godot_run._few(unknown)}. Find out whether you may give them away "
                 "before you give away the program.\n")
    press = " ".join(PRESS[kind]).format(name=name)
    text = f"{name} for {CALLED[kind]}, version {version}.\n{seen}\n{also}For whoever gets it: {press}\nMade from: {commit}\n"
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
    sys.exit(goes_on.run(main, "program.py", lambda: goes_on.files(*goes_on.named(), fc.TOOLS_DIR)))
