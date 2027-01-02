#!/usr/bin/env python3
"""Start Godot from the command line, with a time limit, and read what it says.

Controls: C8 (boot smoke: the Godot tier of tools/checks.py is built on this),
C24 (scene safety: `setup`, `edit` and `sync` let Godot write its own files; `amiss` finds what is broken, missing or left over).
Principles: P3 (enforce, don't ask), P5 (evidence).

  python tools/godot_run.py setup <game_dir>     For a new game: Godot writes project.godot, the scene it starts with and
                                                 the .uid files. Safe to run again, also later: it brings the title of
                                                 game.json into project.godot, and leaves the scenes as they are.
  python tools/godot_run.py edit <game_dir> <script.gd> [-- arguments]
                                                 Change a scene, a resource or a setting of the project. Godot runs the
                                                 script, which lies in the game's Assets/Editor/ (an example is below).
  python tools/godot_run.py sync <game_dir>      After scripts, pictures or sounds were added, renamed or taken away: the
                                                 .uid and .import files that belong to them. A renamed file that git knows
                                                 under its old name keeps its uid and the settings of its import.
  python tools/godot_run.py play <game_dir> [--tuning <file> --variant E-0001/a]
                                                 Open the game in a window, also with the values of one variant of an
                                                 experiment. Bug reports made meanwhile lie in the game's bugs/ folder.
  python tools/godot_run.py boot <game_dir> [--only "words" ["others" ...]]
                                                 The boot test alone, test by test. C8 (checks.py --godot) runs it, too,
                                                 looks at more, and says of a red test all that stands here. With --only
                                                 just the tests that have these words in their names: to try a few often.
  python tools/godot_run.py picture <game_dir> [<file.png>] [--ticks 60] [--tuning <file> --variant E-0001/a]
                                                 What the game looks like after so many ticks, 60 to a second, with
                                                 nobody at the keys. The next one of an unchanged game takes seconds.
                                                 Without a file it is .studio/look.png in the game.
                                                 `Look at this:` names what cannot be read on a picture, here and in all of the next four, measured on
                                                 it: words and bars with too little contrast, too small, cut off, or behind one another.
  python tools/godot_run.py picture <game_dir> [<file.png>] --tape <tape.json> [--ticks 120,300,480]
                                                 The same while the game plays a recorded game, such as one of tests/tapes/
                                                 or the tape.json of a bug report. Without --ticks: nine moments, from
                                                 the beginning to the end. Several moments, also without a tape, come into
                                                 one picture. Without a file that is .studio/looks.png, and the moment on
                                                 which most is to be seen alone .studio/look.png, and when --ticks is not given
                                                 either, the last ten seconds .studio/film.webp, which the page shows as a film.
                                                 The recording of the tests, tests/tapes/sample.json, never takes the place of a played
                                                 round or a walk there: then only .studio/looks.png is written.
  python tools/godot_run.py picture <game_dir> [<file.png>] --played [--seed 2] [--ticks 120,300,480]
                                                 The same of a real round: the game's own stand-in (SimTests/Measure.cs) plays
                                                 it from the beginning to the end and into the next, or for two minutes when
                                                 the game does not say when a round is over. .studio/round.json in the game keeps it.
                                                 The same seed is the same round, so a moment of it can be asked for again. The film is
                                                 the last thing that happens in it before it is over, and what comes of that.
                                                 When the stand-in cannot play, or nothing comes of it, it says so and shows
                                                 tests/tapes/sample.json.
  python tools/godot_run.py picture <game_dir> [<file.png>] --along [3]
                                                 One whole place that is wider than the window, from its left end to its right one, without
                                                 the words: does the same house stand there seven times? 3 is the place with that number,
                                                 in a game with several (Assets/Sim/Places.cs). .studio/along.png, or along-3.png. A long
                                                 one goes on below, as writing does.
  python tools/godot_run.py picture <game_dir> [<file.png>] --walk <file.txt>
                                                 The same of somebody who does what stands in that file, in a few lines such as
                                                 `x to 560000`, `go to lamp`, `again each 50 until talk = 0` and `mark the lamp burns`
                                                 (templates/godot-game/SimTests/Walk.cs says all of them). The game's own rules walk it, so
                                                 no number of theirs has to be known. It says what each mark finds in the state, and shows
                                                 every mark: together in .studio/walk.png and each alone and large in .studio/walk/. When
                                                 a line cannot be done it says why, what the state was then, and shows that moment as well,
                                                 or no picture at all when it came to no mark.
                                                 From `mark film` on, ten seconds of it become the film on the person's page, with the
                                                 fullest of the marks in them as the picture. Without that mark the page stays as it is.
                                                 The recording lies in .studio/walk.json, or beside <file.png> outside of the studio.
  python tools/godot_run.py land <game_dir> [<file.png>] [--from <place>] [--to <place>] [--place 2]
                                                 A land that one walks on (Assets/Sim/Land.cs), from above, without Godot: heights, water, paths,
                                                 what is too steep, what stands there, where one cannot get to, and all places that the rules have
                                                 a name for, with a line every 10 or 20 metres. In words, of each place: how high and steep it is there,
                                                 how far on foot from the start, and from how much of the path it is seen. With --from or --to only
                                                 of these two, and the way between them: by a name that the other answer gave, or in metres, as in
                                                 `--to -15 6`. --place is the second of several places. Without a file it is
                                                 .studio/land.png in the game.
  python tools/godot_run.py sounds <game_dir> [--waves <folder>]
                                                 For somebody who cannot hear: every sound of the game with its name in the code,
                                                 how long, how loud and how high it is, and what would be heard as a fault, such
                                                 as a click. With a picture of them all, .studio/sounds.png in the game. --waves
                                                 also saves each as a .wav file, for somebody who can.

All of them work on a fresh copy of the game in a temporary folder. `boot`, `picture` and `sounds` import and build again only
what has changed. `setup`, `edit` and `sync` put the files that Godot wrote back into the game, all of them or none, and
only when every step went well. One of them at a time works on a game; another one waits. They take the Godot that
game.json names and no other. The builder can use them only in the copy of its ticket, and that is where its pictures
go as well (C12).

A script for `edit`, here Assets/Editor/add_menu.gd. `res://` is the copy of the game:

  extends SceneTree

  func _initialize() -> void:
      var menu := Control.new()
      menu.name = "Menu"
      var scene := PackedScene.new()
      scene.pack(menu)
      ResourceSaver.save(scene, "res://Assets/Scenes/Menu.tscn")
      menu.free()
      ProjectSettings.set_setting("application/run/main_scene", "res://Assets/Scenes/Menu.tscn")
      ProjectSettings.save()
      quit()

To change a scene that is there, it opens the scene as the editor does (GEN_EDIT_STATE_MAIN). Else the values of every
scene inside it would be copied into it, and it would no longer follow them. A node without an owner is not saved:

      var there: PackedScene = load("res://Assets/Scenes/Boot.tscn")
      var root := there.instantiate(PackedScene.GEN_EDIT_STATE_MAIN)
      var title := Label.new()
      title.name = "Title"
      root.add_child(title)
      title.owner = root
      there.pack(root)
      ResourceSaver.save(there)
      root.free()

To delete or rename a scene it uses DirAccess, as in DirAccess.remove_absolute("res://Assets/Scenes/Old.tscn"), and
changes what names that scene as well: an edit that leaves a scene broken is refused. When a C# file has got another name,
an edit gives the new one to the scenes that name the old one: root.set_script(load("res://Assets/Game/New.cs")).

A MultiMesh keeps nothing without a window that is set for one instance alone. Its `buffer` takes the numbers of all of
them, for each one those of its Transform2D `t`: t.x.x, t.y.x, 0, t.origin.x, t.x.y, t.y.y, 0, t.origin.y. Of a Transform3D
they are t.basis.x.x, t.basis.y.x, t.basis.z.x, t.origin.x, then the same four with .y at the end, and with .z. Behind them
stand four for its colour and four of its own data, when it uses these. The pictures inside a Cubemap, a Texture2DArray or a
PortableCompressedTexture2D are lost without a window, and nobody says so: let Godot import such a picture from a file of its own.

A script may change what Godot owns (`of_godot`) and nothing else. That holds inside the copy: it can write anywhere on the
computer. What it changes in the game itself is found and named, but nothing here can stop it or undo it. An edit may begin
with a game that does not start, to mend it, but afterwards the game has to start.

Which Godot: the one that tools/setup_computer.py has fetched, or the one that GODOT_BIN names (factory_common.godot_bin).
On Windows that is the file whose name ends in _console.exe: it waits for Godot and passes on what it prints.

Godot's exit code alone proves little: it is 0 when every frame threw an exception, and when a
build did nothing. So `errors` reads what was printed. A healthy run without a window prints
nothing at all on the error stream.
Python stdlib only.
"""
import argparse
import atexit
import concurrent.futures
import contextlib
import hashlib
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import goes_on  # noqa: E402
import records  # noqa: E402

PROJECT = "Game.csproj"  # the same in every game; project.godot names it as its assembly
SCENE = "Assets/Scenes/Boot.tscn"  # what a new game starts with
TALK = "Assets/Talk.txt"  # what is said in the game: its rules read it (Assets/Sim/Talk.cs)
BOOT_TEST = "res://Assets/Tests/BootTest.cs"
EVERY_GAME = "Assets/Tests/EveryGame.cs"  # what BootTest.cs begins with: the tests that hold for every game, and what goes through them all
BUILD_LIMIT = 1800  # seconds for a build, which takes about ten and says nothing on its way. On a very busy computer 600 were too few
BOOT_LIMIT = 120  # seconds in which no test of the boot test ends and no game makes a tick, in none of its Godots: then those still at work stand still
BOOT_LONG = 900  # seconds for one test whose game goes on. So one that waits for what never comes has an end, too
BOOT_SLOW = 4  # or so many times as long as a test has taken until now, when that is more: on a busy computer all of them are slow
BOOT_MOST = 3600  # seconds for all of it, whatever it says. That of a new game takes about 12. As long as its tests end or its game ticks, it goes on
CRASHES = ".studio/crashes"  # where the traces of a Godot lie that crashed in the boot test
CRASHES_KEPT = 8  # the newest
AT_ONCE = 8  # Godots at most, each with a part of the boot test, and two for each processor: they mostly wait (docs/engine-seams.md)
IMPORT_LIMIT = 3600  # seconds for an import, which takes 5 to 30 for a small game. It names each file that it takes up, and so long it goes on
STANDSTILL = 60  # seconds without a new line, after which it is thought to hang, and begins anew. Then it has ten times as long for each file
EDITS = "Assets/Editor"  # where the scripts of `edit` lie
EDIT_LIMIT = 60  # seconds for such a script, which takes about 1
ERROR_LIMIT = 5  # seconds it still has after its first error: that ends the function it is in, so quit() may never come
WORK = "studio-godot-"  # so begins the name of a temporary folder with a copy of a game
TURN_LIMIT = 60  # seconds to wait for another setup, edit or sync of the same game
PICTURE_LIMIT = 150  # seconds for a picture, which takes about 5, and one more for every
SLOWEST = 10  # ticks: so few come in a second when each is drawn without a graphics card on a busy computer
PICTURE_MOST = 480  # seconds: an agent's shell ends a command after 600, with the import and the build in it, and then nobody reads why
KEPT = ".studio/moments"  # where those lie that a picture had when its time was up, for the next go: it takes only the others
PICTURE_SAVING = 30  # the last of these seconds: nothing more is drawn, and the moments that are there are saved
AFRESH = {"MESA_SHADER_CACHE_DISABLE": "true"}  # Mesa draws without what it kept, which may be for another processor (docs/engine-seams.md)
SHORT = 3  # seconds: nobody has played a game whose window was open for less
GODOT_NAMES = ("project.godot", "export_presets.cfg", "override.cfg")  # with GODOT_ENDINGS: what only Godot writes (C24).
GODOT_ENDINGS = (".tscn", ".scn", ".tres", ".res", ".lmbake", ".import", ".uid")  # Keep in step with hooks/protect_tests.py.
WRITTEN = (".uid", ".import")  # what Godot puts beside a script and beside a picture or a sound
# For any file x Godot loads what x.remap names, and for a script x also what x.import names, and does not say so: the boot test
# could be another one. It makes a .remap file only in an exported game, and never an .import file for any of these.
SWAPS = (".remap", *(ending + ".import" for ending in (".cs", ".gd", ".gdshader", ".gdshaderinc", *GODOT_ENDINGS)))
NOT_SET_UP = "the game has no project.godot yet. Run `setup` first"
HELP = "`python tools/setup_computer.py` says how to get the right one"
NO_GODOT = "there is no Godot on this computer yet. `python tools/setup_computer.py` says how to get it"
SETUP = Path(__file__).resolve().parent / "godot_setup.gd"
FILES = Path(__file__).resolve().parent / "godot_files.gd"
LOST = "ERROR: Godot cannot load it"  # what godot_files.gd says of such a file
PICTURE = Path(__file__).resolve().parent / "godot_picture.gd"
ALONG_SCRIPT = Path(__file__).resolve().parent / "godot_along.gd"
ALONG_TICKS, ALONG_LIMIT = 90, 180  # so long a place is there before it is looked at, and seconds for all of it
LOOK = ".studio/look.png"  # where the picture of a game lies that the dashboard shows
LOOKS = ".studio/looks.png"  # and where several moments lie together
FILM = ".studio/film.webp"  # and the moments that the dashboard shows one after the other: it shows the same game as the look.png beside it, or is not there
OLD_FILM = ".studio/film.png"  # that of an older studio, half as sharp. A film.webp beside it is its small copy and does not say that it is a film
FILM_RATE = 10  # moments of it in a second
FILM_MOST = 100  # moments: of a longer recording the last ones, for tests lead up to what is new
EDGES, _SOFT = 50, bytes([*range(12), *range(245, 256)])  # a picture with fewer numbers in it than that which differ by more than this shows nothing
FILM_ACROSS = 10  # so many of them beside each other
TAPE = Path(__file__).resolve().parent / "godot_tape.cs"
SOUNDS = Path(__file__).resolve().parent / "godot_sounds.cs"
SOUNDS_SCRIPT, EAR, KIT = "Assets/Tests/StudioSounds.cs", "Assets/Tests/Ear.cs", "Assets/Game/Kit"  # where it lies in the copy, and what it needs there
HEARD = ".studio/sounds.png"  # where the picture of a game's sounds lies
SOUNDS_LIMIT = 120  # seconds, which takes about 3
PLAY = Path(__file__).resolve().parent / "godot_play.cs"  # lets the stand-in of an older game play
PULSE = ".studio/pulse"  # in the game: what it measures of itself while a person plays, until that is in its record (tools/pulse.py)
PLAYED = PULSE + "/play.json"  # the recording of the round in which the last play was slowest: the picture of that moment is drawn from it
ROUND = ".studio/round.json"  # what the stand-in did, of --played. It is no tape of the game's: nobody has recorded it
WALK, WALKED = "SimTests/Walk.cs", ".studio/walk.png"  # what plays a walk, of the template, and where its pictures lie
SAMPLE = "tests/tapes/sample.json"
# What the template's Program.cs asks of a game with several places, for one from before there were any
NO_PLACES = ("namespace Game.Sim { public interface IPlaces { StudioNoPlaces Places { get; } } "
             "public abstract class StudioNoPlaces { public bool Left; public abstract bool Done(int place); } }")
PLAY_LIMIT, PLAY_BUILD_LIMIT = 60, 180  # seconds. They take about one and ten
SHELF = ".studio/prepared"  # where a game keeps what was made of it for the last run, for the next one
SLOTS = ("import", "game", "taped", "heard", "played", "walked", "land", "rules", "reader", "models", "pulse", "tests")  # what lies there, each once. "rules" and "reader" are of checks.py, and "tests" is of tests_first.py
MAP, LAND, SEEN = Path(__file__).resolve().parent / "godot_land.cs", "Assets/Sim/Land.cs", ".studio/land.png"  # what draws a land, where its rules are, and the picture
LAND_LIMIT = 180  # seconds, which takes about two
TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "godot-game"
# The folders that the template hides from Godot with a .gdignore: no model and no picture lies there, and of Assets/Art no import takes the drawings
NO_ASSETS, ART = ("bugs/", "docs/", "experiments/", "requests/", "SimTests/", "tests/", "tickets/"), "Assets/Art/"
# The photographs that a game wears (tools/photos.py), which a .gdignore hides too, and the letters of a game: .NET builds both into its code
WORN, LETTERS = "Assets/Photos/", (".ttf", ".otf")
# What else no build takes in, as long as the project file is the template's
NOT_BUILT = (".md", ".json", ".uid", ".import", ".tscn", ".tres", ".png", ".jpg", ".jpeg", ".webp", ".wav", ".ogg", ".mp3", ".ttf", ".otf")
# Where a recorded game comes into the copy of a game that `picture` makes, all in the one line: so .NET names the right lines of the file
TAPE_PLACES = {
    "Assets/Sim/World.cs": ("public void Step(IReadOnlyList<Command> commands)", "{0} {{ do StudioStep(StudioTape.Next(Tick, commands)); "
                            "while (StudioTape.Done(this)); }} private void StudioStep(IReadOnlyList<Command> commands)"),
    "Assets/Sim/GameFactory.cs": ("public static World CreateWorld(int seed, Tuning tuning)", "{0} {{ StudioTape.Begin(ref seed, ref tuning); "
                                  "return StudioWorld(seed, tuning); }} private static World StudioWorld(int seed, Tuning tuning)")}
# Where godot_marks.cs learns what words, boards and bars are drawn, in such a copy: the lines of Kit/Words.cs and Kit/Marks.cs that draw them. A game with an
# older kit has some of them, and one without it none: then nobody says what cannot be read
MARKS, MARKS_SCRIPT = Path(__file__).resolve().parent / "godot_marks.cs", "Assets/Game/StudioMarks.cs"
MARK_PLACES = {
    "Assets/Game/Kit/Words.cs": {
        "_on.DrawString(Art.Heavy, at, words, HorizontalAlignment.Left, -1f, made, color, oversampling: sharp);": "StudioMarks.Word(art.Stage, words, x, y, size, color, lies, art == Screen); ",
        "_on.DrawStyleBox(_board, box);": "StudioMarks.Board(Screen.Stage, box, _board.BgColor); ",
        "if (!_clear.Contains(box)) _clear.Add(box);": "StudioMarks.Free(Screen.Stage, box, false); "},
    "Assets/Game/Kit/Marks.cs": {
        "_on.DrawStyleBox(_plain, box);": "StudioMarks.Board(Screen.Stage, box, color); StudioMarks.Bar(Screen.Stage, box, color); ",
        "Say(word, x, y + size + 9f, 15f, new Color(Ink, show), 0.5f, false);": "StudioMarks.Bar(Screen.Stage, new Rect2(x - size, y - size, 2f * size, 2f * size), new Color(face, show), word); ",
        "_faces.Add(box);": "StudioMarks.Free(Screen.Stage, box, true); "}}
TAPE_LOOKS = '{"seed": 1, "ticks": 200, "commands": [[40, 1, "hop", 1]]}'
SETTLES, AT_REST = 300, 60  # ticks that each have a frame before a moment of a recorded game: those before them go by in a few (godot_tape.cs)
# What goes by Godot's own clock, and not by the ticks of the rules as all of the kit does. It needs the more of them until it has come to rest
GODOTS_CLOCK = re.compile(r"\b(?:Create(?:Tween|Timer)|Tween|Timer|ToSignal|_(?:Physics|physics_)[Pp]rocess|TIME|\w*Animat(?:ion|ed)\w*|\w*Particles\w*|SubViewport\w*"
                          r"|(?:Rigid|Soft|Character|Vehicle)Body\w*|\w*Volumetric\w*|Sdfgi\w*|VoxelGI|ReflectionProbe|VisibleOnScreen\w*|AutoExposure\w*|(?:Use)?Taa"
                          r"|(?:Position|Rotation)Smoothing\w*|(?:position|rotation)_smoothing\w*)\b")
MOMENTS = 9  # of a recorded game, when nobody says which
# What no copy of a game takes along. A .user file can change what is built, the tests too, and git does not show it to anybody.
LEFT_OUT = shutil.ignore_patterns(".godot", ".git", "bin", "obj", ".studio", ".worktrees", "__pycache__", "*.user")
STOPS = [getattr(signal, name) for name in ("SIGTERM", "SIGHUP", "SIGBREAK") if hasattr(signal, name)]  # and Ctrl+C is SIGINT
HEADER = re.compile(r"^Godot Engine v(\S+)", re.M)  # the first line of every start
_VERSION = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?\.([a-z]+\d*)\.(.+)")
_COLOUR = re.compile(r"\x1b\[[0-9;]*m")
_ERROR = re.compile(r"(?:[A-Z]+ )?ERROR: ")
_WARNING = re.compile(r"(?:[A-Z]+ )?WARNING: |MESA[\w-]*: (?:warning|info): ")  # Mesa draws on Linux, and has something to say about older chips
# Stands below an error over what this computer lacks: Vulkan, a sound card, X11 where there is only Wayland.
_LOOKED_FOR = re.compile(r"\s+at: .*\((?:drivers|platform[\\/]linuxbsd[\\/]x11)[\\/]")
_ANOTHER_WAY = re.compile(r"WARNING: (.*(?:switching|falling back) to .*)")
_TUNING = re.compile(r"(?:ERROR: )?(tuning:.*)")  # what a game says about the values it plays with (Assets/Game/TuningSource.cs)
# macOS says the first of every window that takes keys; nobody has seen it with Godot yet. The second is Godot's own: one frame, mostly the first, took the
# graphics processor of a Mac more than a second. Godot goes on with the next one (docs/engine-seams.md, fault 4), and how quick a game is, tools/pulse.py says
_THE_MACS = re.compile(r"\d{4}-\d\d-\d\d [\d:.]+ [^\[]+\[\w+:\w+\] (?:\+\[IMK\w+ subclass\]: chose|error messaging the mach port for) IMK\w+$|ERROR: timeout waiting for fence$")
_NOT_FETCHED = re.compile(r"Could not resolve SDK|\bNU1(?:101|301)\b")  # .NET could not get a package: no internet, or an agent's sandbox
# What the shell of xvfb-run says of a crash. Its exit code alone is not enough: it is 5 when it could not tidy up after itself.
_CRASH = re.compile(r"^(?:Illegal instruction|Aborted|Segmentation fault)\b", re.M)
# What Godot's crash handler prints, to the end. It can crash itself on the way
_TRACE = re.compile(r"^(?:={20,}\n)?(?:handle_crash|CrashHandlerException): Program crashed(?: with signal (\d+))?.*|^={20,}\n?\Z", re.M | re.S)
# How a program ends that crashed by itself. SIGKILL and SIGTERM are not here, nor Windows' code for Ctrl+C: there somebody has ended it.
SIGNALS = {4: "SIGILL", 5: "SIGTRAP", 6: "SIGABRT", getattr(signal, "SIGBUS", 7): "SIGBUS", 8: "SIGFPE", 11: "SIGSEGV"}
CRASHED = {**{code: name for number, name in SIGNALS.items() for code in (-number, 128 + number)},
           0xC0000005: "access violation", 0xC000001D: "illegal instruction", 0xC0000094: "division by zero", 0xC00000FD: "stack overflow",
           0xC0000374: "heap corruption", 0xC0000409: "abort"}
# On Windows a program ends with one of these, once Godot's crash handler has spoken. Without its words they are ordinary codes
_HANDLED, _HANDLER = (1, 3), re.compile(r"^CrashHandlerException: Program crashed", re.M)
_VARIANT = re.compile(records.EXPERIMENT_ID.pattern + "/[a-z]")
_CAME_TO = re.compile(r"^@ tick (\d+)\n", re.M)  # godot_picture.gd says it once a second
_ACROSS = re.compile(r"^@ across (\d+)\n", re.M)  # godot_picture.gd says how many moments lie beside each other
_FULLEST = re.compile(r"^@ fullest (\d+)\n", re.M)  # and on which of them most is to be seen
_AMISS = re.compile(r"^@ amiss (\d+) (.*)\n", re.M)  # and what cannot be read on one, as godot_marks.cs says it
_LEFT_OUT = re.compile(r"^(photos: .+)$", re.M)  # a photograph that the kit could not read
_MISSING = re.compile(r"^@ missing ([\d,]+)\n", re.M)  # and for which there was no time left
_TIMED = re.compile(r"^@ (?:times|begins|timed)\b.*\n", re.M)  # and how quickly the game runs here (tools/speed.py)
_PLAYED = re.compile(r"^PLAYED seed=(-?\d+) ticks=(\d+) rounds=(-|\d+)(?: over=([\d,-]+))? hash=\w+(.*)$", re.M)  # what SimTests -- --play says
_WHEN = re.compile(r"^WHEN (.*)$", re.M)  # and then when something changed in the state
_FILM = re.compile(r"^FILM (\d+)$", re.M)  # and where the ten seconds begin that are to be its film
_MARK = re.compile(r"^MARK (\d+) (.*?) \| ?(.*)$", re.M)  # what Walk.cs says of each mark: its tick, its name, and what has changed
_ROUND_BY_ITSELF = re.compile(r"\bvoid StandIn\s*\(\s*ISimulation\b"), re.compile(r"\bRun\s*\(\s*int \w+,\s*int \w+,\s*Tuning \w+\s*\)")  # now, and in older games
_FILMED = re.compile(r"^@ film (\d+)\n", re.M)  # and how many lie in the film
_SOUND = re.compile(r"^@ (sound|wrong) (.*)", re.M)  # godot_sounds.cs says one of a sound, and the other of what is wrong with it
_TESTED = re.compile(r"  (?:PASS|FAIL)  ")  # what the boot test says about one of its tests
# The list of the tests, and the one place that goes through it: in EveryGame.cs, or in BootTest.cs in a game from before there was one. In a
# copy `prepare` gives the list another name, and its own name to a part of it, all in the one line, so that .NET names the right lines of
# the file. No game has to know of it.
_BOTH = re.compile(r"^([ \t]*private static )(KeyValuePair<string, Func<BootTest, Task>>\[\]) All => (.+);[ \t]*$", re.M)  # in EveryGame.cs: its own and the game's
_LIST = re.compile(r"^([ \t]*private static )readonly (KeyValuePair<string, Func<BootTest, Task>>\[\]) All =[ \t]*$", re.M)
_ALL_OF_IT = re.compile(r"\bforeach \(.* in All\)")
# The loop, and twice the length for the results. One more, and a test looks at the list itself: then it has to see all of it.
_USES = re.compile(r"\bin All\b|(?<![\w.])(?:BootTest\.)?All\s*[.\[]|[(,=]\s*(?:BootTest\.)?All\s*[,;)]")
_ITS_LIST = "StudioListOfTests"
# Once a second the copy writes down at what tick its game is, so that a long test is not taken for one that hangs. An older game may have another
# name for its runner, and goes without.
_RUNNER = re.compile(r"^[ \t]*(?:protected|private) SimRunner _runner;", re.M)
_STUDIO_TICKS = (r'if (!global::System.IO.File.Exists(part[2] + ".tick")) { global::System.IO.File.WriteAllText(part[2] + ".tick", ""); '
                 r"ulong next = 0; BootTest its = (BootTest)global::Godot.Engine.GetMainLoop(); its.ProcessFrame += () => { "
                 r"ulong now = global::Godot.Time.GetTicksMsec(); if (now < next || its._runner?.World == null) return; next = now + 1000; "
                 r'try { global::System.IO.File.WriteAllText(part[2] + ".tick", its._runner.World.Tick.ToString()); } '
                 r"catch (global::System.IO.IOException) { /* somebody reads it */ } }; } ")
_STUDIO_PART = (r"\1\2 StudioPart(\2 all) { "
                r'string told = global::System.Environment.GetEnvironmentVariable("STUDIO_BOOT_PART"); if (string.IsNullOrEmpty(told)) return all; '
                r"string[] part = told.Split('\\n', 4); int at = int.Parse(part[0]), of = int.Parse(part[1]); "
                r"all = global::System.Linq.Enumerable.ToArray(global::System.Linq.Enumerable.Where(all, test => "
                r"global::System.Linq.Enumerable.Any(part[3].Split('\\n'), words => "
                r"test.Key.Contains(words, global::System.StringComparison.OrdinalIgnoreCase)))); "
                "STUDIO_TICKS"
                r"global::System.IO.File.WriteAllText(part[2], string.Join('\\0', global::System.Linq.Enumerable.Select(all, test => test.Key))); "
                r"return global::System.Linq.Enumerable.ToArray(global::System.Linq.Enumerable.Where(all, (test, n) => n % of == at)); }")
_A_PART = r"\1\2 All => StudioPart(" + _ITS_LIST + "); " + _STUDIO_PART + r" \1readonly \2 " + _ITS_LIST + " ="
_A_PART_OF_BOTH = r"\1\2 All => StudioPart(" + _ITS_LIST + "); " + _STUDIO_PART + r" \1\2 " + _ITS_LIST + r" => \3;"
# Where a program looks for the folders of the person: with others it neither reads nor changes anything there, such as the best score
PERSONS = ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME")


def _apart(home):
    """The environment for a Godot that has these folders in place of the person's, and in place of those of a second Godot that
    plays the same game at the same moment: Godot keeps its shaders there too, and two that write them at once read half a file."""
    Path(home).mkdir(exist_ok=True)
    return dict.fromkeys(PERSONS, str(home))


class Problem(Exception):
    """Something the person has to know; the message says it in full. `said` is what Godot printed, when that helps."""

    def __init__(self, message, said=""):
        super().__init__(message)
        self.said = said


class Blocked(Problem):
    """What this role may not do (C12)."""


class Ran:
    """How a program ended and what it said. code is None when the time limit ended it."""

    def __init__(self, code, out, err, seconds=0.0):
        self.code, self.out, self.err, self.seconds = code, out, err, seconds


def _end(process):
    """End the program and everything it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(30)


def _text(raw):
    return _COLOUR.sub("", raw.decode("utf-8", "replace")).replace("\r\n", "\n")


class _Watched:
    """A file that a program prints into, read line by line while it does.

    The file is opened a second time for this: the program writes wherever the handle stands that it was given.
    """

    def __init__(self, path, watch):
        self.file, self.watch, self.rest = open(path, "rb"), watch, b""
        self.last, self.since = None, time.monotonic()  # the last line, and since when it has been the last one

    def look(self):
        """Give `watch` the lines that are new. Returns the numbers that it answered with."""
        *lines, self.rest = (self.rest + self.file.read()).split(b"\n")
        for line in lines:
            if line != self.last:
                self.last, self.since = line, time.monotonic()
        answers = [self.watch(_text(line).rstrip("\r")) for line in lines if self.watch]
        return [answer for answer in answers if answer is not None]


def _wait(process, ends, watched, quiet, stop=None):
    """The exit code of a program that ended by itself, or None when the time `ends` came before that, or when it had said
    nothing but the same line for `quiet` seconds, or `quiet` itself says that it stands still, or when `stop` was set."""
    still = quiet if callable(quiet) else lambda: quiet is not None and time.monotonic() >= max(each.since for each in watched) + quiet
    while True:
        try:
            return process.wait(max(0, min(0.1, ends - time.monotonic())))
        except subprocess.TimeoutExpired:
            for each in watched:
                ends = min([ends, *(time.monotonic() + seconds for seconds in each.look())])
            if stop and stop.is_set() or time.monotonic() >= ends or still():
                return None


_JOB_GONE, _JOB_LIMITS = 0x2000, 9  # Windows: JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, JobObjectExtendedLimitInformation


def _job(process):
    """Windows: put a program and all that it starts into a job that the system ends when this program is gone. Returns what lets go of it."""
    import ctypes
    from ctypes import wintypes
    size, number = ctypes.c_size_t, ctypes.c_ulonglong

    class Limits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [("times", number * 2), ("flags", wintypes.DWORD), ("least", size), ("most", size), ("programs", wintypes.DWORD), ("where", size),
                    ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD), ("read_and_written", number * 6), ("memory", size * 4)]
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    kernel32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    job = kernel32.CreateJobObjectW(None, None)

    def limit(flags):
        limits = Limits(flags=flags)
        return kernel32.SetInformationJobObject(job, _JOB_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits))

    def let_go():
        if limit(0):
            kernel32.CloseHandle(job)
    if limit(_JOB_GONE):
        kernel32.AssignProcessToJobObject(job, int(process._handle))
    return let_go


@contextlib.contextmanager
def _not_alone(process):
    """While this lasts, the program and what it starts end with this one, also when this one is killed and can do nothing any more. A
    small shell sees to that: its input ends when this program does. Where that cannot be had, it goes on until it ends by itself."""
    let_go = None
    with contextlib.suppress(OSError):
        if os.name == "nt":
            let_go = _job(process)
        else:
            shell = subprocess.Popen(["/bin/sh", "-c", 'read -r _ || kill -s KILL -- "-$0"', str(process.pid)], stdin=subprocess.PIPE,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

            def let_go():
                shell.communicate(b"\n")
    try:
        yield
    finally:
        if let_go:
            let_go()


@contextlib.contextmanager
def _stoppable():
    """While this lasts, a program that somebody ends from outside stops as it does at Ctrl+C: the Godot that it has started
    is ended too, and the temporary folders go. Where somebody else sees to such a signal, it is left to them."""
    def stop(number, _):
        raise SystemExit(128 + number)
    mine = [number for number in STOPS if threading.current_thread() is threading.main_thread() and signal.getsignal(number) == signal.SIG_DFL]
    for number in mine:
        signal.signal(number, stop)
    try:
        yield
    finally:
        for number in mine:
            signal.signal(number, signal.SIG_DFL)


def run(cmd, cwd, timeout, watch=None, quiet=None, also=None, stop=None):
    """Run a program with a time limit.

    What it prints goes to files and not to pipes. On Windows the program we start may start another, which would hold
    a pipe open, and waiting for the end of the pipe would then outlast the limit.

    `watch` gets each line that the program prints, as soon as it is there. When it answers with a number, the program has
    that many seconds left and no more. `quiet` is how many seconds it may go on without a new line: one that hangs can print
    the same one again and again. Or it is a function that says whether it stands still. `also` holds more environment variables for it. `stop` is
    a threading.Event
    that ends it: Ctrl+C reaches only the main thread, and not one that waits for a program beside others.
    """
    env = {**os.environ, "DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_NOLOGO": "1", "DOTNET_CLI_UI_LANGUAGE": "en",
           "MSBUILDDISABLENODEREUSE": "1", **(also or {})}
    started = time.monotonic()
    with _stoppable(), contextlib.ExitStack() as stack:
        watched = []
        if watch is None and quiet is None:
            out, err = (stack.enter_context(tempfile.TemporaryFile()) for _ in range(2))
        else:  # with a name, so that they can be opened twice
            folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="studio-run-", ignore_cleanup_errors=True)))
            out, err = (stack.enter_context(open(folder / name, "w+b")) for name in ("out", "err"))
            watched = [_Watched(folder / name, watch) for name in ("out", "err")]
            for each in watched:
                stack.enter_context(each.file)
        process = subprocess.Popen([str(part) for part in cmd], cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=err, start_new_session=os.name != "nt")
        try:
            with _not_alone(process):
                code = _wait(process, float("inf") if timeout is None else started + timeout, watched, quiet, stop)
            if code is None:
                _end(process)
        except BaseException:  # Ctrl+C, or somebody ends this program: leave nothing running
            _end(process)
            raise
        for each in watched:  # what came at the very end
            each.look()
        said = []
        for stream in (out, err):
            stream.seek(0)
            said.append(_text(stream.read()))
    return Ran(code, said[0], said[1], time.monotonic() - started)


@contextlib.contextmanager
def ended_when(gone, each=3):
    """The `stop` of `run` for a program that is ended as soon as nobody waits for it any more: gone() says so, and is asked again every few seconds.
    None when there is nothing to ask. What cannot be read at a moment ends nothing."""
    if gone is None:
        yield None
        return
    stop, over = threading.Event(), threading.Event()

    def look():
        while not over.wait(each):
            with contextlib.suppress(Exception):
                if gone():
                    return stop.set()
    threading.Thread(target=look, daemon=True).start()
    try:
        yield stop
    finally:
        over.set()


def completed(cmd, cwd, timeout, **how):
    """`run` with the answers of subprocess.run: a CompletedProcess, or TimeoutExpired. `dotnet run` starts the game's rules as
    a program of their own, and rules that never end went on using a processor after the one that was started had been ended."""
    ran = run(cmd, cwd, timeout, **how)
    if ran.code is None:
        raise subprocess.TimeoutExpired(cmd, ran.seconds)
    return subprocess.CompletedProcess(cmd, ran.code, ran.out, ran.err)


def errors(ran):
    """Every complaint in what Godot printed: a line that says ERROR anywhere, and whatever else stands on the error
    stream, except warnings. Lines that belong to the one above them are indented and are left out. What this computer
    lacks is no fault of the game when Godot goes on without it. Of a Godot that crashed, what its crash handler prints is no complaint."""
    found = []
    for text, all_of_it in (ran.out, False), (_TRACE.sub("", ran.err) if _crashed(ran.code, ran.err) else ran.err, True):
        lines, lacks = text.split("\n"), []
        for line, below in zip(lines, [*lines[1:], ""]):
            if _ANOTHER_WAY.match(line):
                lacks = []
            elif _THE_MACS.match(line):
                pass
            elif _ERROR.match(line) or all_of_it and line.strip() and not line[0].isspace() and not _WARNING.match(line):
                (lacks if _LOOKED_FOR.match(below) or line.startswith("ALSA lib ") else found).append(line.strip())  # ALSA: Linux's own words over sound
        found += lacks
    return found


def _said(ran):
    """What a program printed, without the first line of Godot."""
    return "\n".join(line for line in [*ran.out.rstrip("\n").split("\n"), *ran.err.split("\n")] if not HEADER.match(line)).strip()


def _shortened(text, most=60, longest=400):
    """The beginning and the end of what a program printed. It can be endless."""
    lines = [line if len(line) <= longest else line[:longest] + " ..." for line in text.split("\n")]
    if len(lines) <= most:
        return "\n".join(lines)
    return "\n".join([*lines[:most // 2], f"... {len(lines) - most} more lines ...", *lines[-(most // 2):]])


def _crashed(code, err=""):
    """A crash is a signal on Linux and Mac, and on Windows a code from 0xC0000000, or what Godot's crash handler has said there."""
    return code is not None and (code < 0 or code in CRASHED or code >= 0xC0000000 or code in _HANDLED and bool(_HANDLER.search(err)))


def _ended(ran):
    """How it ended, in words."""
    return f"crashed (exit code {ran.code})" if _crashed(ran.code, ran.err) else f"exited {ran.code}"


def _signal(ran):
    """Why a Godot crashed, in a word, and its exit code. Its crash handler ends with SIGABRT, whatever signal it was called for."""
    said = _TRACE.search(ran.err)
    return f"{SIGNALS.get(int(said[1]), 'signal ' + said[1]) if said and said[1] else CRASHED.get(ran.code, 'a crash')}, exit code {ran.code}"


def verdict(ran, what):
    """None when the run is sound, else what is wrong with it, in one line.

    A crash can also look like a run that never ends: Godot's own crash handler can block on a lock that the crash left
    taken (docs/engine-seams.md, "Faults of Godot 4.8.0"). The time limit is what catches that.
    """
    if ran.code is None:
        return f"{what} did not end by itself within {ran.seconds:.0f} seconds"
    complaints = errors(ran)
    if complaints:
        more = f" (+{len(complaints) - 1} more)" if len(complaints) > 1 else ""
        crashed = "" if _ended(ran).startswith("exited") else f" {_ended(ran)} and"
        return f"{what}{crashed} printed errors: {complaints[0][:300]}{more}"
    if ran.code != 0:
        return f"{what} {_ended(ran)}"
    if not HEADER.search(ran.out):  # nothing came through, so no error could have either
        return f"{what}: nothing of what Godot prints could be read, so nothing is proven (on Windows it has to be the Godot that ends in _console.exe)"
    return None


def binary():
    """The path of Godot's .NET build, or None when there is none here."""
    value = factory_common.godot_bin()
    if not value:
        return None
    if Path(value).is_dir():
        raise Problem(f"this is a folder, and Godot is the program in it (on Windows the file that ends in _console.exe): {value}. {HELP}")
    if not Path(value).is_file():
        raise Problem(f"Godot is not where it should be: {value}. {HELP}")
    return value


def version(godot, timeout=60):
    """The version as game.json writes it, such as 4.8.0, or 4.9.0-dev1. Refuses a Godot that cannot run C#.

    Godot leaves out a last number of 0: 4.8.0 calls itself 4.8.stable.mono.official.<commit>.
    """
    try:
        ran = run([godot, "--version"], Path(godot).resolve().parent, timeout)
    except OSError as e:
        raise Problem(f"Godot cannot be started: {e}")
    found = [_VERSION.fullmatch(line.strip()) for line in ran.out.split("\n")]
    found = [m for m in found if m]
    if ran.code != 0 or len(found) != 1:
        raise Problem(f"{godot} does not answer like Godot when asked for its version: {(ran.out + ran.err).strip()[:200]!r}")
    major, minor, patch, stage, rest = found[0].groups()
    if "mono" not in rest.split("."):
        raise Problem(f"this is the Godot without C#: {godot}. {HELP}")
    return f"{major}.{minor}.{patch or 0}" + ("" if stage == "stable" else "-" + stage)


def copy(game, to):
    """The game as it lies on disk, without anything Godot or .NET made from it."""
    _hold(Path(to).parent)
    shutil.copytree(game, to, ignore=LEFT_OUT)


def of_godot(name):
    """Is this the name of a file that only Godot writes (C24)?"""
    last = name.rpartition("/")[2].lower()
    return last in GODOT_NAMES or last.endswith(GODOT_ENDINGS)


def _names(folder, seen=False, leave_out=LEFT_OUT):
    """The names of the files in a game, with / between the parts, without what `copy` leaves out. With `seen` only those
    that Godot looks at: nothing in a folder that has a .gdignore, and nothing whose name begins with a dot."""
    found = []
    for path, folders, files in os.walk(folder, followlinks=True):  # as `copy` does
        if seen and ".gdignore" in files:
            folders.clear()
            continue
        out = leave_out(path, folders + files) | {name for name in folders + files if seen and name.startswith(".")}
        folders[:] = sorted(set(folders) - out)
        found += [Path(path, name).relative_to(folder).as_posix() for name in files if name not in out]
    return sorted(found)


def _hidden(game):
    """What is wrong with files of a game that no copy takes along, because they lie in a folder called bin or obj. Or None. What
    a build has left there, beside a project file, does not count."""
    def built(path, names):
        return {"bin", "obj"} if any(name.endswith(".csproj") for name in names) else set()
    found = [name for name in _names(game, seen=True, leave_out=built)
             if {"bin", "obj"} & set(name.lower().split("/")[:-1])]  # Windows does not mind capitals
    return (f"{_few(found)}: what lies in a folder called bin or obj is not part of the game. Git leaves it out, and so do the "
            "studio's tools. Give the folder another name") if found else None


def _of_godot(folder):
    """The files of a game that only Godot writes: {name: bytes}."""
    return {name: (Path(folder) / name).read_bytes() for name in _names(folder) if of_godot(name)}


def _prints(folder, names):
    """A fingerprint of each of these files, to see later whether it is still the same: {name: text}."""
    prints = {}
    for name in names:
        with open(Path(folder) / name, "rb") as file:
            prints[name] = hashlib.file_digest(file, "sha256").hexdigest()
    return prints


def _differ(one, other):
    """The names of what is not the same in both: a file that changed, or that only one of them has."""
    return sorted(name for name in one.keys() | other.keys() if one.get(name) != other.get(name))


def _few(names, most=6):
    return ", ".join(names[:most]) + (f" (+{len(names) - most} more)" if len(names) > most else "")


def build_errors(text, folder, kinds="error", most=12):
    """The errors in what a build printed, in one line. Each is there once, with its first place: a name that is missing is an
    error wherever it stands, and whoever has to write it wants to read of all of them at once."""
    places = {}
    for line in text.split("\n"):
        if re.search(rf"\b(?:{kinds})\b(?!\(s\))", line, re.I):  # and not "2 Error(s)"
            # MSBuild repeats each error, with the project's path behind it and its own folder in front of it.
            line = re.sub(r"\s*\[[^\[\]]*\]$", "", line.strip()).replace(str(Path(folder).resolve()) + os.sep, "")
            line = re.sub(r" and no accessible extension method .*| \(are you missing a .*", "", line)
            places.setdefault(re.sub(r"^.*?: ", "", line), {})[line] = True
    said = [next(iter(found)) + (f" (and {len(found) - 1} more of these)" if len(found) > 1 else "") for found in places.values()]
    return " | ".join(said[:most]) + (f" | and {len(said) - most} others" if len(said) > most else "")


def build(project_dir, timeout=BUILD_LIMIT, more=()):
    """Build the game's C#. Returns None when it is built, else what is wrong.

    dotnet does it and not `godot --build-solutions`: that one says that a build failed but not why, and it exits 0
    when it found nothing to build.
    """
    dotnet = shutil.which("dotnet")
    if dotnet is None:
        return "dotnet not found"
    ran = run([dotnet, "build", PROJECT, "-nologo", "-v:q", "-nodeReuse:false", "-p:UseSharedCompilation=false", *more],
              project_dir, timeout)
    if ran.code == 0:
        return None
    if ran.code is None:
        return f"the build did not end within {timeout} seconds"
    said = build_errors(ran.out + "\n" + ran.err, project_dir) or (ran.out + ran.err).strip()[-300:]
    if _NOT_FETCHED.search(said):
        said += " | .NET fetches what it lacks from nuget.org. It needs the internet, and an agent's sandbox may keep it off"
    return "the game does not build: " + said


def windowless(godot, project_dir, *args, timeout, log=None, watch=None, quiet=None, also=None, stop=None):
    """Start Godot without a window in a project."""
    keep = ["--log-file", str(log)] if log else []  # else a game leaves its log in a folder of the person's own
    return run([godot, "--headless", "--path", str(project_dir), *keep, *args], project_dir, timeout, watch, quiet, also, stop)


@contextlib.contextmanager
def _aside(project_dir, name):
    """Without this file of a copy for a while. One that comes in its place meanwhile stays."""
    path, away = Path(project_dir) / name, Path(project_dir).parent / (name + ".aside")
    there = path.exists()
    if there:
        records._past_a_meeting(lambda: path.replace(away))  # a virus scanner looks at a file that was just made
    try:
        yield
    finally:
        if there and not path.exists():
            records._past_a_meeting(lambda: away.replace(path))


def _failed(folder, name):
    """Is this an .import file that says that Godot could not import its file?"""
    return name.endswith(".import") and b"\nvalid=false" in (Path(folder) / name).read_bytes()


def import_assets(godot, project_dir):
    """Let Godot import what lies in the project. Returns what is wrong, or None.

    The C# project is put aside meanwhile. An import starts Godot's editor mode, and in 4.8.0 that can crash on Windows
    when it finds a C# project (https://github.com/godotengine/godot/issues/126525). An import does without. So this is
    only for a copy: in the game itself an import that is cut off would leave it without its project.

    What the import says at its first go is not always so. Godot begins with what project.godot names, such as a theme, the
    picture of the mouse cursor and the translations, and complains of every font, picture and table in them that it has not
    imported yet. So after an error it imports everything once more, with what it made at first in its place, and what it
    says then counts. An import can also stand still for good, at random (seen with a 3D texture). Then it begins anew.
    """
    project_dir = Path(project_dir)
    made = project_dir / ".godot"

    def go(quiet=10 * STANDSTILL):
        for name in _names(project_dir, seen=True):
            if _failed(project_dir, name):  # Godot would neither try again nor say a word about it
                (project_dir / name).unlink()
        return windowless(godot, project_dir, "--import", timeout=IMPORT_LIMIT, quiet=quiet)

    with _aside(project_dir, PROJECT):
        ran = go(STANDSTILL)
        if ran.code is None and ran.seconds < IMPORT_LIMIT:
            shutil.rmtree(made, ignore_errors=True)
            ran = go(10 * STANDSTILL)  # it may only have been slow
        if ran.code == 0 and errors(ran):
            shutil.rmtree(made / "editor", ignore_errors=True)  # which files it has seen
            for name in made.glob("imported/*.md5"):  # which of them it has imported
                name.unlink()
            ran = go()
    return verdict(ran, "the import")


def everything(folder):
    return _names(folder, leave_out=lambda *_: set())


def sum_of(*what):
    return hashlib.sha256(json.dumps(what).encode()).hexdigest()


def _program(path):
    its = os.stat(path)
    return [os.path.realpath(path), its.st_size, its.st_mtime_ns]


def dotnet_here(folder):
    """What tells the .NET that builds in this folder from another one. A global.json has a say in it."""
    dotnet = shutil.which("dotnet")
    if dotnet is None:
        raise FileNotFoundError("dotnet")
    ran = run([dotnet, "--version"], folder, 60)
    if ran.code != 0:
        raise OSError("dotnet does not say its version")
    return [*_program(dotnet), ran.out]


def is_the_templates(game, name):
    """Is this file of a game still what the template has?"""
    one, other = ((Path(folder) / name).read_bytes().replace(b"\r\n", b"\n") for folder in (game, TEMPLATE))
    return one == other


def _imported_from(godot, made):
    """All that an import goes by. Of a script that is its name alone: the import runs without the C# project, and reads none. What a
    .gdignore hides counts too, but for the template's own folders and the photographs: a 3D model can name a file there, and Godot takes it in."""
    seen = _names(made, seen=True)
    hidden = [name for name in set(_names(made)) - set(seen) if not name.startswith((*NO_ASSETS, WORN)) and not (name.startswith(ART) and name.endswith(".svg"))]
    return sum_of(_program(godot), _prints(Path(__file__).parent, [Path(__file__).name]), [name for name in seen if name.endswith(".cs")],
                  _prints(made, sorted(name for name in [*seen, *hidden] if not name.endswith(".cs"))))


def _built_from(made):
    """All that the build of a game goes by. When in doubt that is every file."""
    names = [name for name in _names(made) if not name.startswith("tickets/") or name.endswith(".cs")]
    if is_the_templates(made, PROJECT) and not any(name.endswith((".props", ".targets", ".rsp")) for name in names):
        names = [name for name in names if "/" not in name or not name.endswith(NOT_BUILT) or name.startswith(WORN) or name.startswith(ART) and name.endswith(LETTERS)]
    return sum_of(dotnet_here(made), _prints(Path(__file__).parent, [Path(__file__).name]), _prints(made, names))


def take(shelf, slot, of, to):
    """Put what was kept of an earlier run into the folder `to`, when it was made of the very same (`of`) and is whole. Returns
    whether it was. Raises OSError when it cannot be read: then `to` may hold half of it."""
    place = Path(shelf) / slot
    Path(shelf).mkdir(parents=True, exist_ok=True)
    with records.locked(Path(shelf), TURN_LIMIT):
        try:
            said = json.loads((place / "made.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return False
        if said != {"of": of, "files": _prints(place / "made", everything(place / "made"))}:  # also one that was cut off
            return False
        shutil.copytree(place / "made", to, dirs_exist_ok=True)
    return True


def put(shelf, slot, of, folder, names):
    """Keep these files of a folder, in place of what was kept before. When that is not possible, nothing is."""
    place = Path(shelf) / slot
    with contextlib.suppress(OSError), records.locked(Path(shelf), TURN_LIMIT):
        for old in Path(shelf).iterdir():
            if old.name == slot or old.name not in SLOTS:
                shutil.rmtree(old, ignore_errors=True)
        for name in names:
            (place / "made" / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(folder) / name, place / "made" / name)
        records.write_atomic(place / "made.json", json.dumps({"of": of, "files": _prints(folder, names)}).encode("utf-8"))


def _once(shelf, slot, goes_by, to, make):
    """Let `make` do its work in the folder `to`, or take what it made of the very same files before. Returns what is wrong, or None."""
    if shelf is None:
        return make()
    of = goes_by()
    if take(shelf, slot, of, to):
        return None
    before = _prints(to, everything(to))
    problem = make()
    if not problem:
        after = _prints(to, everything(to))
        if not before.keys() - after.keys():  # what it takes away could not be kept
            put(shelf, slot, of, to, [name for name in _differ(before, after) if "/mono/temp/obj/" not in name])
    return problem


def prepare(godot, game, to, keep=False, tape=False, sounds=False, models=None, pulse=None, look=None):
    """Make a copy of the game in the folder `to`, imported and built, ready to start. Returns what is wrong, or None.

    A copy, so that nothing an earlier import or build left in the game counts, and nothing in the game is changed.
    With `keep` what Godot and .NET make is kept in the game (SHELF), and the next time the import is taken from there when nothing that
    it goes by has changed, and the build likewise. What has changed is made from nothing: neither goes on from half of an older one
    (docs/engine-seams.md). That is for an agent at work. What lets a ticket into the game does without `keep`.
    With `tape` the copy can play a recorded game, where that is possible. With `sounds` it can list its sounds.
    `models` lays into the copy what shows the things of a game (tools/models.py), and `pulse` what measures it (tools/pulse.py). In the second one
    nobody listens to what is drawn: that takes time of its own.
    look: the style in which it will be drawn, "" for the game's own. One that wears photographs then gets them into the copy, when the game has none yet
    (tools/photos.py). Without it the copy has what the game has.
    """
    if not (Path(game) / PROJECT).is_file():
        return f"{PROJECT} is missing"
    if not (Path(game) / "project.godot").is_file():
        return NOT_SET_UP
    hidden = _hidden(game)
    if hidden:
        return hidden

    def go(shelf):
        copy(game, to)
        if look is not None:
            import photos
            photos.dress(to, look)
        _divisible(to)
        problem = _once(shelf, "import", lambda: _imported_from(godot, to), to, lambda: import_assets(godot, to))
        if tape and not problem:
            with contextlib.suppress(Problem):
                for file, text in _with_tape(to).items():
                    (Path(to) / file).write_bytes(text.encode("utf-8", "surrogateescape"))
                shutil.copyfile(TAPE, Path(to) / "Assets/Sim/StudioTape.cs")
            marked = {} if pulse else _with_marks(to)
            for file, text in marked.items():
                (Path(to) / file).write_bytes(text.encode("utf-8", "surrogateescape"))
            if marked:
                shutil.copyfile(MARKS, Path(to) / MARKS_SCRIPT)
        if sounds and not problem:
            (Path(to) / EAR).parent.mkdir(exist_ok=True)
            if not (Path(to) / EAR).exists():  # a sketch has no tests, and neither has a game that began before there was this one
                shutil.copyfile(TEMPLATE / EAR, Path(to) / EAR)
            if not (Path(to) / KIT / "Tune.cs").exists():  # an older kit: it makes the same sounds, and cannot be asked for them
                for name in ("Tune.cs", "Waves.cs"):
                    shutil.copyfile(TEMPLATE / KIT / name, Path(to) / KIT / name)
            shutil.copyfile(SOUNDS, Path(to) / SOUNDS_SCRIPT)
        if models and not problem:
            models(Path(to))
        if pulse and not problem:
            pulse(Path(to))
        return problem or _once(shelf, "pulse" if pulse else "models" if models else "taped" if tape else "heard" if sounds else "game", lambda: _built_from(to), to, lambda: build(to))
    if keep:
        try:
            return go(Path(game) / SHELF)
        except OSError:  # a program holds a file, or another run has the turn for too long
            shutil.rmtree(to, ignore_errors=True)
    return go(None)


def _lists(made):
    """The file with the list of the boot test and what goes through it."""
    every = Path(made) / EVERY_GAME
    return every if every.is_file() else Path(made) / BOOT_TEST.removeprefix("res://")


def _divisible(made):
    """Change that file in a copy, so that a Godot can be told to play only a part of its tests. One that is not
    written as in the template stays as it is, and its tests run in one go."""
    path = _lists(made)
    if path.is_file():
        text = path.read_bytes().decode("utf-8", "surrogateescape").replace("\r\n", "\n")
        if _ITS_LIST in text or len(_ALL_OF_IT.findall(text)) != 1:
            return

        def write(the_list, a_part):
            a_part = a_part.replace("STUDIO_TICKS", _STUDIO_TICKS if _RUNNER.search(text) else "")
            path.write_bytes(the_list.sub(a_part, text).encode("utf-8", "surrogateescape"))
        if len(_BOTH.findall(text)) == 1:
            write(_BOTH, _A_PART_OF_BOTH)
        elif len(_LIST.findall(text)) == 1 and len(_USES.findall(text)) <= 3 \
                and not re.search(r"/\*|^[ \t]*#", _LIST.split(text)[-1].partition("};")[0], re.M):  # then not each line of it is a test
            write(_LIST, _A_PART)


def _at_once(made):
    """How many Godots share the boot test of a prepared copy, no more than it has tests. 0 when it cannot be shared."""
    try:
        text = _lists(made).read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return 0
    # Of EveryGame.cs only its own are counted: they are more than AT_ONCE.
    its = _ITS_LIST in text and re.search(r" (?:General|" + _ITS_LIST + r") =\s*\{\n(.*?)^[ \t]*\};", text, re.M | re.S)
    return min(len(re.findall(r"^[ \t]*Test\(", its[1], re.M)), 2 * (os.cpu_count() or 1), AT_ONCE) if its else 0


def _named(made):
    """The names of the tests in the files of the boot test: the game's own first."""
    first, last = (Path(made) / name for name in (BOOT_TEST.removeprefix("res://"), EVERY_GAME))
    files = [first, *_by_part(made), last]
    return [name for file in files if file.is_file() for name in re.findall(r'^[ \t]*Test\("([^"\n]+)"', file.read_text(encoding="utf-8", errors="replace"), re.M)]


def _without_a_test(words, made):
    """Which of these stand in no name of a test. None where a name is put together in the code, for only the game itself knows that one."""
    texts, names = [path.read_text(encoding="utf-8", errors="replace") for path in Path(made).glob("Assets/Tests/*.cs")], _named(made)
    if sum(len(re.findall(r"^[ \t]*Test\(", text, re.M)) for text in texts) > len(names):
        return []
    return [each for each in words if not any(each.lower() in name.lower() for name in names)]


def _none_has(words, made):
    return f"no test of the boot test has {' or '.join(map(repr, words))} in its name. These are there: {' | '.join(_named(made))}"


def _by_part(made):
    """The files of the boot test that hold the tests of one place or part of the game: Assets/Tests/ForestTest.cs."""
    its = (BOOT_TEST.rpartition("/")[2], EVERY_GAME.rpartition("/")[2])
    return [path for path in sorted((Path(made) / EVERY_GAME).parent.glob("*.cs")) if path.name not in its]


def not_run(files, form, ran):
    """What to say of tests that stand in these files, each in a line such as `T("its name", ...)`, and that nobody has run, or ""."""
    missing = [(path.name, name) for path in files for name in re.findall(r'(?m)^[ \t]*' + form + r'\("([^"\\\n]+)"\s*,', path.read_text(encoding="utf-8", errors="replace"))
               if name not in ran]  # one whose name is put together cannot be told by it
    return missing and (f"{len(missing)} tests were never run, such as {missing[0][1]!r} in {missing[0][0]}: its list has to be a static field, "
                        f"and EveryGame.cs has to look for it (Own in that of the template), else they belong into the file with all tests") or ""


def _tests(path, run_id):
    """The tests in what the boot test wrote. Raises Problem when the file is not a sound one of this very run."""
    try:
        said = json.loads(Path(path).read_text(encoding="utf-8"))
        tests = said["tests"]
        if said["run"] != run_id:
            raise Problem("the results file is of another run")
        if not isinstance(tests, list) or said["total"] != len(tests):
            raise Problem(f"the results file lists {len(tests)} tests and says {said['total']}")
        passed = sum(t["passed"] is True for t in tests)
        if said["passed"] != passed:
            raise Problem(f"the results file lists {passed} passed tests and says {said['passed']}")
        return [(str(t["name"]), t["passed"] is True, " ".join(t["message"].split())) for t in tests]
    except FileNotFoundError:
        raise Problem("it ended without writing its results")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        raise Problem(f"unreadable results file: {type(e).__name__}: {e}")


def _failed_tests(tests, count):
    """What to say of the tests that failed, or None. `count` is how many tests there are."""
    failed = [name + (f" ({message[:500]})" if message else "") for name, passed, message in tests if not passed]
    return f"{len(failed)} of {count} failed: " + " | ".join(failed[:12]) + (f" | and {len(failed) - 12} others" if len(failed) > 12 else "") if failed else None


def read_results(path, run_id):
    """Read what the boot test wrote. Returns (ok, text). ok only when the file is of this very run, at least one test
    ran and every test passed; else the text says why not."""
    try:
        tests = _tests(path, run_id)
    except Problem as e:
        return False, str(e)
    if not tests:
        return False, "0 tests ran"
    failed = _failed_tests(tests, len(tests))
    return not failed, failed or f"{len(tests)}/{len(tests)}"


class _Signs:
    """Whether the boot test still goes on: as long as a test ends now and then in one of its Godots, or the game in it makes a tick, none of them
    is ended. On a computer with much to do each is slow, and five of eight were called red once in the middle of tests that passed."""

    def __init__(self):
        self.last, self.longest, self.limit, self.parts, self.looked = time.monotonic(), 0, BOOT_LIMIT, [], 0

    def still(self):
        now = time.monotonic()
        if now - self.looked >= 1:
            self.looked = now
            if any([part.goes_on() for part in self.parts]):  # each of them is asked
                self.last = now
        return now - self.last >= max(self.limit, BOOT_SLOW * self.longest)

    def one(self, took=0):
        self.last, self.longest = time.monotonic(), max(self.longest, took)


class _Part:
    """One Godot of the boot test, which plays the tests `at`, `at` + `of` and so on of the list, counted from 0. With `of` 0 it is
    told nothing and plays them all. Nothing that it writes to is there for another one, too, or is the person's."""

    def __init__(self, made, work, at, of, watch, stop, only, signs):
        self.at, self.of, self.watch, self.stop, self.only, self.signs = at, of, watch, stop, only, signs
        self.work = Path(work) / str(at + 1)  # short, as is the name of the copy: Windows takes no path of more than 260 signs
        self.work.mkdir(exist_ok=True)
        self.made, self.told, self.crashes, self.trace, self.slow, self.why = Path(made), set(), [], "", "", ""
        self.ticks, self.tick, self.since, self.long = None, "", 0, False
        signs.parts.append(self)
        if at:
            self.made = self.work / "g"
            shutil.copytree(made, self.made)

    def listen(self, line):
        if _TESTED.match(line):
            self.done += 1
            self.red = self.red or line.startswith("  FAIL  ")
            if line not in self.again:  # one that hangs can print the same line again and again
                self.again.add(line)
                self.signs.one(time.monotonic() - self.since)
                self.since = time.monotonic()
            if self.watch and line not in self.told:  # at a second go nobody reads the same line twice
                self.watch(line)
            self.told.add(line)
        else:
            self.others.append(line)

    def goes_on(self):
        """Has its game made a tick since this was asked last? After BOOT_LONG seconds of one test that counts no more."""
        try:
            tick = self.ticks.read_text(encoding="utf-8") if self.ticks else ""
        except OSError:  # its Godot has not begun, or writes it at this moment
            return False
        if tick in ("", self.tick):
            return False
        self.tick, self.long = tick, time.monotonic() - self.since >= BOOT_LONG
        return not self.long

    def play(self, godot):
        """Once, and a second time only when Godot crashed by itself: no test had failed, and no error was printed before."""
        self._go(godot, self.work, BOOT_MOST)
        if self.crashed():
            (self.work / "b").mkdir(exist_ok=True)  # with new folders, for the first go has left things in its own
            self._go(godot, self.work / "b", BOOT_MOST - self.ran.seconds)
            self.crashed()

    def out_of_time(self):
        """Did its time run out, and nothing else is wrong as far as it came? A computer with much to do looks like that, too."""
        return self.ran.code is None and not self.long and not (self.red or self.crashes or errors(self.ran))

    def alone(self, godot):
        """Once more, when no other one is at work. Returns whether it came to its end."""
        (self.work / "b").mkdir(exist_ok=True)
        stood = self.left() or self.where()
        self.signs.limit = BOOT_LIMIT / 2
        self._go(godot, self.work / "b", BOOT_MOST)
        if self.ran.code is not None:
            self.slow = stood
        else:
            self.why = " when it was played once more, alone: it hangs, or this computer is very busy"
        return self.ran.code is not None

    def crashed(self):
        """Did Godot crash by itself? Then it is noted how and where."""
        known = self.ran.code in CRASHED or self.ran.code in _HANDLED and _crashed(self.ran.code, self.ran.err)
        itself = known and not self.red and all(passed for _, passed, _ in self.tests) and not errors(self.ran)
        if itself:
            self.crashes.append((self.ran, self.where()))
        return itself

    def _go(self, godot, folder, most):
        (folder / "home").mkdir(exist_ok=True)
        self.again, self.since = set(), time.monotonic()
        self.signs.one()
        self.others, self.done, self.red, its_list = [], 0, False, folder / "list.txt"
        self.ticks, self.tick, self.long = folder / "list.txt.tick", "", False
        run_id = uuid.uuid4().hex  # an old file, or one the game wrote, does not carry it
        results, also = folder / "results.json", dict.fromkeys(PERSONS, str(folder / "home"))
        also["STUDIO_BOOT_PART"] = f"{self.at}\n{self.of}\n{its_list}\n{self.only}" if self.of else ""
        self.ran = windowless(godot, self.made, "--script", BOOT_TEST, "--", f"--results={results}", f"--run={run_id}", timeout=most,
                              log=folder / "godot.log", watch=self.listen, quiet=self.signs.still, also=also, stop=self.stop)
        try:
            self.names = its_list.read_bytes().decode("utf-8").split("\0") if self.of else None
        except FileNotFoundError:
            self.names = None
        self.problem, self.tests, self.lost = verdict(self.ran, "the boot test"), [], None
        try:
            self.tests = _tests(results, run_id)
            mine = self.names[self.at::self.of] if self.names else []
            if self.of and [name for name, *_ in self.tests] != mine:
                self.lost = f"it played {len(self.tests)} tests that are not the {len(mine)} which it was told to play"
            elif not self.tests:
                self.lost = "0 tests ran"
        except Problem as e:
            self.lost = str(e)

    def left(self):
        """The test that it was at, or nothing."""
        return next(iter(self.names[self.at::self.of][self.done:]), "") if self.names else ""

    def stood(self):
        """At which test a part stood that has left no results."""
        game = "" if self.ran.code is not None or not self.tick else f", and its game was at tick {self.tick}" + (
            f" and went on: one test has {BOOT_LONG // 60} minutes. Skip in EveryGame.cs goes a long way without drawing it" if self.long else "")
        return f" (it stood at: {self.left()}{game})" if self.left() else ""

    def where(self):
        """What a Godot did when it crashed."""
        return f'while it played "{self.left()}"' if self.left() else "after its last test" if self.names or self.tests else \
            f"after {self.done} of its tests" if self.done else "before its first test"


def _side_by_side(godot, project_dir, work, watch, only):
    """Start the Godots of the boot test, and wait for them all. Whoever stops this program ends each of them."""
    stop, of, alone, signs, ended, count = threading.Event(), _at_once(project_dir), threading.Lock(), _Signs(), set(), len(_named(project_dir))
    if only:
        if not of:
            raise Problem("the list of this game's boot test is written in another way than in a new game, so it cannot be played in parts. Leave --only out")
        of = 1  # for a few tests one Godot is enough, and nobody knows yet how many they are

    def one_at_a_time(line):
        with alone:
            ended.add(line)
            goes_on.at(f"{len(ended)} of the {count} tests of the boot test have ended")
            if watch:
                watch(line)
    with _stoppable(), concurrent.futures.ThreadPoolExecutor(max(1, of)) as pool:
        try:  # each copy is made before the first Godot starts, for that one plays in `project_dir` itself
            parts = [_Part(project_dir, work, at, of, one_at_a_time, stop, only, signs) for at in range(max(1, of))]
            jobs = [pool.submit(part.play, godot) for part in parts]
            while concurrent.futures.wait(jobs, 0.2, concurrent.futures.FIRST_EXCEPTION).not_done and not any(
                    job.done() and job.exception() for job in jobs):
                pass
            if parts[1:] and not any(job.exception() for job in jobs if job.done()):
                for part in parts:
                    if part.out_of_time() and not part.alone(godot):
                        break  # a game that hangs is red soon after: the others are not waited for a second time
        finally:
            stop.set()
    for job in jobs:
        job.result()
    return parts


def _home(game):
    """The game's folder that stays. A ticket's copy is gone when it has landed."""
    game = Path(game).resolve()
    above, copies, _ = game.as_posix().partition("/.worktrees/")
    home = Path(above) / game.name
    return home if copies and (home / PROJECT).is_file() else game


def _keep_trace(game, part, ends):
    """Write down all that a Godot printed that crashed, each time that it did. Returns where that lies, in words for the line of the check."""
    if not game:
        return ""
    folder, now = _home(game) / CRASHES, time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    part.trace = part.trace or f"{now}-{part.at + 1}-{os.getpid()}.txt"  # one file, also when there is more to say of this part later
    file = folder / part.trace
    try:
        folder.mkdir(parents=True, exist_ok=True)
        file.write_text("\n".join(f"Godot {_ended(ran)} {where}\n\n{_shortened(ran.err, 2000, 2000)}\n\nWhat it had printed before:\n"
                                  f"{_shortened(ran.out, 2000, 2000)}\n" for ran, where in ends), encoding="utf-8")
        kept = sorted(folder.glob("*.txt"))
    except OSError:  # a check says the same without it
        return ""
    with contextlib.suppress(OSError):  # somebody has an old one open
        for old in kept[:-CRASHES_KEPT]:
            old.unlink(missing_ok=True)
    # One in a thousand boot tests ends so by chance. What a game does wrong now and then comes again, and passes at the second go, too.
    day = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(time.time() - 24 * 3600))
    often = sum(old.name >= day for old in kept)
    trace = any(_TRACE.search(ran.err) for ran, _ in ends)  # Godot can crash without a word, too
    return f". {'Its trace' if trace else 'What it printed'}: {factory_common.typed(file)}" + (
        f". That was crash {often} in this game within a day, so look for a fault of the game's" if often > 1 else "")


def boot_test(godot, project_dir, work, watch=None, only="", game=None):
    """Run Assets/Tests/BootTest.cs in a prepared copy. Returns (ok, text).

    Nearly all of its tests only wait for frames. So several Godots play it side by side, each a part of the list.
    ok needs all of it, from each of them: Godot ended by itself with exit code 0, printed no error, and left results of this
    run in which every test passed. And together they played each test of the list once. `work` is a folder for what they
    write. `watch` gets the line of each test as soon as it is done, and at the end what else was printed, one Godot after the other.
    With `only` nothing but the tests that have these words in their names, or those of another of its lines: no check may ask for that.

    A part in which Godot crashed by itself is played once more (_Part.play), and one whose time ran out, after the others and alone
    (_side_by_side). When all is well then, the text says so behind the count, after a "; ". `game` is where the trace is kept.
    """
    parts = _side_by_side(godot, project_dir, work, watch, only)
    for part in parts if watch else ():
        for line in part.others:
            watch(line)
    names = next((part.names for part in parts if part.names), None)
    tests = [test for part in parts for test in part.tests]

    def never(ran):
        asked = only.lower().split("\n")
        others = {name for name in _named(project_dir) if not any(words in name.lower() for words in asked)}
        return not_run(_by_part(project_dir), "Test", ran | others)
    if only and names == [""]:
        return False, never(set()) or _none_has(only.split("\n"), project_dir)
    count = len(names) if names else len(tests)
    failed = _failed_tests(sorted(tests, key=lambda test: names.index(test[0]) if names and test[0] in names else 0), count)
    said, known, notes, twice = [f"the boot test: {failed}"] if failed else [], set(), [], [part for part in parts if len(part.crashes) > 1]
    for part in twice[:1]:
        (first, where), (second, there) = part.crashes
        others = f" {len(twice) - 1} more of the {len(parts)} Godots did the same" if twice[1:] else ""
        said.append(f"Godot itself crashed twice: {where} ({_signal(first)}), and when it was started again, "
                    f"{there} ({_signal(second)}){_keep_trace(game, part, part.crashes)}" + (f".{others}" if others else ""))
    for part in parts:
        if part in twice:
            continue
        for ran, where in part.crashes:
            notes.append(f"Godot itself crashed once, {where} ({_signal(ran)}), and was started again"
                         f"{_keep_trace(game, part, part.crashes)}")
        complaints = errors(part.ran)
        again = bool(complaints) and complaints[0] in known  # a fault of the game's is printed by every Godot, and to read it once is enough
        known.update(complaints[:1])
        if part.ran.code is None:
            said.append(part.problem + part.stood() + part.why)
            continue
        trace = _keep_trace(game, part, [*part.crashes, (part.ran, part.where())]) if _crashed(part.ran.code, part.ran.err) and not again else ""
        if part.lost:
            said.append(f"the boot test: {part.lost}{part.stood()}" + (
                f"; {part.problem}{trace}" if (complaints or _crashed(part.ran.code, part.ran.err)) and not again else ""))
        elif part.problem and not again and (complaints or all(passed for _, passed, _ in part.tests)):
            said.append(part.problem + ("" if failed else f", although its results say {len(part.tests)}/{len(part.tests)}") + trace)
    slow = [part.slow for part in parts if part.slow and not part.lost]
    if slow:  # with the test that each was at: a game that hangs only now and then passes that way too
        notes.append(f"this computer is very busy: the time of {len(slow)} of the {len(parts)} Godots ran out (at: {' | '.join(slow)}), "
                     f"and alone {'each' if slow[1:] else 'it'} came to its end")
    if failed and len(parts) > 1:  # one that passed as long as another ran before it: nothing else would say why
        said.append(f"{len(parts)} Godots share the list, so a test may not count on one before it")
    if not said and (len(tests) != count or any(part.names != names for part in parts)):
        said.append(f"the boot test: {len(tests)} tests ran, and its list has {count}")
    lost = "" if said else never({name for name, _, _ in tests})
    if lost:
        said.append(f"the boot test: {lost}")
    return not said, "; ".join(dict.fromkeys([*(said or [f"{count}/{count}"]), *notes]))


# --------------------------------------------------------------------------- the files that Godot writes
# In an .import file: where Godot has put the result, and in which form. That depends on the computer.
_ELSEWHERE = re.compile(r"^(?:path(?:\.\w+)?=.*|dest_files=.*|metadata=\{\n(?:.*\n)*?\})\n", re.M)


def unsynced(game, made):
    """What does not fit between the files of a game and the .uid and .import files that Godot puts beside them.
    Returns (missing, left over), two lists of names. `made` is a copy of the game that Godot has imported.

    An import also unpacks the pictures out of a 3D model, every time anew. They are not in the game, so their .import
    files are not missing in it. A file that the import has written anew counts as missing: one from a time when its picture
    was broken or lay in another place, or when a table had other languages. So does one with the uid of another file
    (`_twins`). But an addon may come with one of another Godot.
    Left over is what belongs to a file that is gone, and what Godot does not make (SWAPS); but an addon may come with some.
    """
    here, there = set(_names(game)), set(_names(made))

    def beside(names, a_file_of_the_game):
        return sorted(name for name in names if name.endswith(WRITTEN) and (name.rpartition(".")[0] in here) == a_file_of_the_game)

    def says(folder, name):
        return _ELSEWHERE.sub("", (Path(folder) / name).read_text(encoding="utf-8", errors="replace"))
    anew = {name for name in beside(here & there, True) if not name.startswith("addons/") and says(game, name) != says(made, name)}
    swaps = {name for name in here if name.lower().endswith(SWAPS) and not name.startswith("addons/")}
    return beside(there - here | anew | {*_twins(game)}, True), sorted({*beside(here, False), *swaps})


_UID = re.compile(r'\A\[gd_(?:scene|resource) [^\n]*?\buid="(uid://\w+)"|^uid="(uid://\w+)"$|\A(uid://\w+)\s*\Z', re.M)  # .tscn, .import, .uid


def _uids(folder):
    """The uids by which others can name a file of the game: {the file in which it stands: uid}. It stands in the first line of a
    scene or a resource, and for every other file in the .import or .uid file beside it."""
    found = {}
    for name in _names(folder, seen=True):
        if name.lower().endswith((".tscn", ".tres", *WRITTEN)):
            uid = _UID.search((Path(folder) / name).read_text(encoding="utf-8", errors="replace"))
            if uid:
                found[name] = uid[1] or uid[2] or uid[3]
    return found


def _twins(folder):
    """The .uid and .import files that have the uid of another file, because they were copied together with their own. Godot takes
    one file for the other then, and only warns of it at the import. One of them keeps the uid and is not named: that of an addon,
    or the .import file that was made for the file beside it, or else the first."""
    uids, seen, twins = _uids(folder), set(), []

    def is_the_copy(name):
        elsewhere = name.endswith(".import") and (
            f'\nsource_file="res://{name.removesuffix(".import")}"' not in (Path(folder) / name).read_text(encoding="utf-8", errors="replace"))
        return not name.startswith("addons/"), elsewhere, name
    for name in sorted((name for name in uids if name.endswith(WRITTEN)), key=is_the_copy):
        if uids[name] in seen and not name.startswith("addons/"):
            twins.append(name)
        seen.add(uids[name])
    return twins


def _with_helper(godot, made, what, given, limit=120):
    """Run godot_files.gd in a prepared copy. Returns how it ended; it says `@ done` when it came to its end."""
    work = Path(made).parent
    (work / "files.json").write_text(json.dumps(given), encoding="utf-8")
    return windowless(godot, made, "--script", str(FILES), "--", what, str(work / "files.json"), timeout=limit, log=work / "files.log")


def _load(godot, made):
    """Let Godot load the scenes and the resources of a prepared copy. Returns {name: what is wrong with it, a list} for those
    that are broken, and all that Godot complained of meanwhile.

    Broken is a file that Godot cannot load, that needs one which is gone, or that holds what godot_files.gd names. What else
    Godot complains of is no proof: it does so also of sound resources of some kinds that its own editor has saved. Not looked
    at is addons/, which holds what somebody else has made, maybe with another Godot.
    """
    ran = _with_helper(godot, made, "load", [name for name in _names(made, seen=True) if not name.startswith("addons/")
                                             and name.lower().endswith((".tscn", ".scn", ".tres", ".res"))])
    before, *said = re.split(r"^@ (.*)\n", ran.err, flags=re.M)  # then a name, what was said of it, the next name and so on
    if not re.search(r"^@ done$", ran.out, re.M) or not said or said[-2]:  # after the last file comes one without a name
        ran.err = before + "".join(said[1::2])
        raise Problem(f"Godot did not get through the scenes of the game{' (' + said[-2] + ')' if said and said[-2] else ''}: "
                      f"{verdict(ran, 'loading them') or 'it did not say that it was done'}")
    broken, known = {}, errors(Ran(0, "", before))
    for name, complaints in zip(said[:-2:2], said[1:-2:2]):
        faults = re.findall(r"^@! (.*)$", complaints, re.M)
        others = errors(Ran(0, "", re.sub(r"^@! .*\n", "", complaints, flags=re.M)))
        if LOST in others and not faults:
            faults = [f"Godot cannot load it: {others[0].removeprefix('ERROR: ')}"]
        if faults:
            broken[name] = faults
        known += others
    return broken, known


def amiss(godot, game, made):
    """What is wrong with the files of a game that only Godot writes (C8, C24), in one line with the command to run, or None.
    `made` is a prepared copy of the game. Who has written a sound file, nobody can tell."""
    typed = factory_common.typed(Path(game).resolve())
    missing, left_over = unsynced(game, made)
    new = [name for name in missing if not (Path(game) / name).is_file()]
    said = [f"{_few(names)} {'is' if len(names) == 1 else 'are'} {what}" for names, what in
            ((new, "missing"), ([name for name in missing if name not in new], "not what Godot makes of the file beside it now"),
             (left_over, "left over from a file that is gone, or not made by Godot")) if names]
    if said:
        return f"{' and '.join(said)}: run `python tools/godot_run.py sync {typed}`"
    try:
        broken = [f"{name} ({_few(faults, 3)})" for name, faults in _load(godot, made)[0].items()]
    except Problem as e:
        return str(e)
    return (f"not sound: {_few(broken, 3)}. Put back what is gone, or mend the scene with a script and "
            f"`python tools/godot_run.py edit {typed} <script.gd>`") if broken else None


# --------------------------------------------------------------------------- commands
def _must(problem):
    if problem:
        raise problem if isinstance(problem, Problem) else Problem(problem)


def _say(text):
    print(text, flush=True)  # at once, also when an agent reads it out of a file


def _game(game_dir, is_set_up=False):
    game = Path(game_dir).resolve()
    if not (game / PROJECT).is_file():
        raise Problem(f"{game} is not a Godot game of this studio (no {PROJECT})")
    if is_set_up and not (game / "project.godot").is_file():
        raise Problem(NOT_SET_UP)
    return game


def _godot():
    godot = binary()
    if godot is None:
        raise Problem(NO_GODOT)
    return godot


def _to_write(game_dir, is_set_up=False):
    """The game, for a command that writes into it. Refuses one that it must not touch, or of which it would lose something."""
    game = _game(game_dir, is_set_up)
    _its_own_copy(game)
    _must(_hidden(game))
    return game


def _its_godot(game):
    """Godot, for a command that writes into this game: another version than the game's would write its files in its own way."""
    godot = _godot()
    try:
        wanted = json.loads((game / "game.json").read_text(encoding="utf-8-sig"))["godot_version"]
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise Problem(f"game.json does not say which Godot the game is made with ({type(e).__name__}: {e})")
    found = version(godot)
    if found != wanted:
        raise Problem(f"Godot {found} is here, and the game is made with {wanted}. {HELP}")
    return godot


def _its_own_copy(folder):
    """C12: the builder lets these commands write in the copy of its ticket only, as hooks/protect_tests.py lets it write there
    only by hand. A copy of the game that it made somewhere else to try something is nobody's."""
    if factory_common.current_role() != "builder":
        return
    mine, there = os.environ.get("STUDIO_TICKET"), factory_common.copy_of(str(folder))[1]
    mine = mine if records.is_ticket_id(mine) else None
    if there == mine if mine else there:
        return
    listed = factory_common.load_studio_json().get("projects")
    games = [(factory_common.studio_root() / p["path"]).resolve() for p in (listed if isinstance(listed, list) else ())
             if isinstance(p, dict) and isinstance(p.get("path"), str)]
    if not there and not any(above in games or (above / "studio.json").exists() or (above / ".git").exists() for above in (folder, *folder.parents)):
        return
    said = (f"C12 worktree isolation (P4): the builder writes in the copy of its ticket{' ' + mine if mine else ''} only, a folder like "
            f"games/.worktrees/<game>-T-0001/games/<game>, and {folder} is not there")
    factory_common.emit("control.blocked", said, project=factory_common.project_slug(str(folder)), actor="builder", ticket=mine, control="C12",
                        status="blocked", data={"path": str(folder)})
    raise Blocked(said + "." + factory_common.role_note())


_held = {}  # the temporary folders of this program: {path: its lock}


def _hold(folder):
    """Say that this program is at work in a temporary folder, for as long as it lives, and take away what others have left: a command
    that was killed leaves its copy of the game behind. tools/checks.py and tools/godot_names.py make such a folder too, and fill it with `copy`.

    What says so is the lock <folder>.lock beside it. The system lets go of that when a program is gone, however it ended. So nobody has to
    ask whether a number still means the same program, and a folder without such a file is never touched."""
    folder = Path(folder)
    if folder in _held or not folder.name.startswith(WORK) or folder.parent != Path(tempfile.gettempdir()):
        return
    if not _held:
        _clear()
    with contextlib.suppress(OSError):  # without it the folder is only not taken away when this program is killed
        lock = records.locked(folder)
        lock.__enter__()
        _held[folder] = lock
        atexit.register(_let_go, folder)
        folder.mkdir(0o700, exist_ok=True)  # another one that was clearing up may have been quicker than the lock


def _let_go(folder):
    lock = _held.pop(folder, None)
    if lock:
        lock.__exit__(None, None, None)
        _named_if_there(folder)


def _named_if_there(folder):
    """On Windows a file that somebody has open cannot be deleted: then the lock file stays, and a later run tries again."""
    if folder.exists():
        with contextlib.suppress(OSError):
            folder.with_name(folder.name + ".lock").touch()


def _clear():
    """Take away the temporary folders whose program is gone."""
    for lock in Path(tempfile.gettempdir()).glob(WORK + "*.lock"):
        folder = lock.with_suffix("")
        with contextlib.suppress(OSError):  # records.Busy: somebody is at work in it
            with records.locked(folder, 0):
                shutil.rmtree(folder, ignore_errors=True)
            _named_if_there(folder)


class _Work:
    """A temporary folder that is gone afterwards."""

    def __enter__(self):
        self.path = Path(tempfile.mkdtemp(prefix=WORK))
        _hold(self.path)
        return self.path

    def __exit__(self, *_):
        shutil.rmtree(self.path, ignore_errors=True)
        _let_go(self.path)


@contextlib.contextmanager
def _alone(game):
    """Hold off every other setup, edit and sync of this game: each works on a copy and would not see what the other did."""
    try:
        (game / ".studio").mkdir(exist_ok=True)
        with records.locked(game / ".studio" / "godot-files", TURN_LIMIT):
            yield
    except records.Busy as e:
        raise Problem(str(e).replace("godot-files", "Godot's files of this game"))


def _first_scene(folder):
    """The scene that project.godot starts the game with, or None when it names none. The editor may write a uid:// there."""
    try:
        text = (Path(folder) / "project.godot").read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return None
    found = re.search(r'^run/main_scene="([^"]+)"', text, re.M)
    return found[1].removeprefix("res://") if found else None


def _news(before, made, here):
    """What Godot has changed in the copy `made`: {name: bytes, or None for a file that is gone}. `before` is what the copy
    began with and `here` are the names of all files that the game has (see `unsynced` for why)."""
    after = _of_godot(made)
    return {name: after.get(name) for name in _differ(before, after)
            if name not in after or not name.endswith(WRITTEN) or name.rpartition(".")[0] in here}


def _write(path, data):
    if data is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        records.write_atomic(path, data, own_temp=True)
    elif path.exists():
        records._past_a_meeting(path.unlink)


def _changed(game, held):
    """What Godot looks at in the game and is no longer as in `held`, the fingerprints from when the copy was made."""
    return _differ(held, _prints(game, _names(game, seen=True)))


def _take_over(game, held, news):
    """Put what Godot has written into the game: {name: bytes, or None for a file that goes}. All of it or nothing, and nothing
    when the game is no longer as it was when the copy was made: `held` are the fingerprints from then."""
    changed = _changed(game, held)
    if changed:
        raise Problem(f"the game was changed while Godot was working ({_few(changed)}), so nothing was written. Run this again")

    def there(name):
        return (game / name).read_bytes() if (game / name).is_file() else None
    old, done = {name: there(name) for name in news}, []
    try:
        for name in sorted(news, key=lambda name: (news[name] is not None, name)):  # on Windows menu.tscn and Menu.tscn are one file
            done.append(name)
            _write(game / name, news[name])
    except BaseException as e:  # also when somebody stops this program
        for name in reversed(done):
            with contextlib.suppress(OSError):
                _write(game / name, old[name])
        if not isinstance(e, OSError):
            raise
        left = [name for name in done if there(name) != old[name]]
        raise Problem(f"{done[-1]} cannot be written ({e.strerror or e}). Is it open in another program? "
                      + (f"Could not be put back: {_few(left)}" if left else "The game is as it was"))


def setup(game_dir):
    """Let Godot write its own files of a new game. Returns the names of those that are new or changed.

    The first scene is made only when project.godot names none yet. From then on it belongs to the game, which may change
    it, rename it or start with another one, and only the title, the .uid and the .import files are brought up to date.
    """
    game = _to_write(game_dir)
    godot, first = _its_godot(game), _first_scene(game)
    if first and not first.startswith("uid://") and not (game / first).is_file():
        raise Problem(f"project.godot starts the game with {first}, which is not there. Put it back, or name another scene with an edit")
    with _alone(game):
        with _Work() as work:
            made, script = work / "game", ("--script", str(SETUP), "--")
            before, held = _to_change(game, made)
            if not (made / "project.godot").exists():
                (made / "project.godot").touch()  # Godot wants a file to be there. It fills it in itself
            with _aside(made, "override.cfg"):  # Godot would mix its settings into project.godot
                _must(verdict(windowless(godot, made, *script, "settings", timeout=120, log=work / "1.log"), "writing the settings"))
            _must(build(made))
            if first is None:
                _must(verdict(windowless(godot, made, *script, "scene", timeout=120, log=work / "2.log"), "writing the boot scene"))
            _must(import_assets(godot, made))
            scripts = [name for name in _names(made, seen=True) if name.endswith(".cs")]
            missing = [name for name in ("project.godot", *([SCENE] if first is None else []), *(name + ".uid" for name in scripts))
                       if not (made / name).is_file() or not (made / name).stat().st_size]
            if missing:
                raise Problem("Godot reported no error but did not write " + _few(missing))
            news = _news(before, made, set(_names(game)))
        _take_over(game, held, news)
    return sorted(news, key=lambda name: name.endswith(WRITTEN))


def _to_change(game, made):
    """Make the copy `made` of a game, for a command that brings something back. In the copy the .uid and .import files already
    follow files with another name, and no two have the same uid. Returns what the game has now: Godot's files as
    {name: bytes}, and the fingerprints for `_take_over`."""
    copy(game, made)
    before, held = _of_godot(made), _prints(made, _names(made, seen=True))
    _along(game, made)
    for name in _twins(made):  # without its uid the file gets one of its own at the import. The settings in an .import file stay
        if name.endswith(".uid"):
            (made / name).unlink()
        else:
            (made / name).write_bytes(re.sub(rb'(?m)^uid="uid://.*\n', b"", (made / name).read_bytes()))
    return before, held


def _along(game, made):
    """Files that have got another name: let their .uid or .import file go along, and with it their uid and the settings of the
    import. Only git can tell that it is the same file: it knows what the old one held, also when that is committed already."""
    names = set(_names(made))
    alone = {name: name.rpartition(".")[0] for name in sorted(names) if name.endswith(WRITTEN) and name.rpartition(".")[0] not in names}
    held = _last_in_git(game, sorted(set(alone.values()))) if alone else {}
    kinds, new = {Path(name).suffix.lower() for name in held}, {}
    for name in sorted(names) if held else ():
        if Path(name).suffix.lower() in kinds and not any(name + ending in names for ending in WRITTEN):
            data = (Path(made) / name).read_bytes()
            for form in {data, data.replace(b"\r\n", b"\n")}:  # git may keep a text with other line ends
                new.setdefault(hashlib.sha1(b"blob %d\0" % len(form) + form).hexdigest(), set()).add(name)
    for name, owner in alone.items():
        same = new.get(held.get(owner), set())
        if same:
            its = min(same, key=lambda name: (Path(name).name != Path(owner).name, name))  # when a whole folder was moved
            same.remove(its)
            (Path(made) / name).replace(Path(made) / (its + "." + name.rpartition(".")[2]))


def _last_in_git(game, names):
    """What git last held under each of these names of a game: {name: the id of the content}. Empty without git."""
    git, found = shutil.which("git"), {}
    ask = [git, "--no-optional-locks", "--literal-pathspecs", "-C", str(game), "log", "--format=", "--raw", "--no-abbrev", "--no-renames",
           "--relative", "-z", "--"]
    with contextlib.suppress(OSError):
        for some in (names[i:i + 100] for i in range(0, len(names), 100)) if git else ():
            for mode, old, new, name in re.findall(r":\d+ (\d+) (\w+) (\w+) \w\0([^\0]+)", run([*ask, *some], game, 60).out):
                found.setdefault(name, old if mode == "000000" else new)  # the latest comes first, and that may have been its end
    return found


def sync(game_dir):
    """Give every new script and asset the .uid or .import file that Godot makes for it, let the one of a renamed file go along
    with it, bring the one of a moved, copied or changed file up to date, and take away what is left over (`unsynced`). Nothing
    else is changed. Returns (written, taken away), two lists of names."""
    game = _to_write(game_dir, is_set_up=True)
    godot = _its_godot(game)
    with _alone(game):
        with _Work() as work:
            made = work / "game"
            _, held = _to_change(game, made)
            problem = import_assets(godot, made)
            if problem and "res://" in problem:
                problem += ". When a scene or a setting names a file that is gone or has another name now, mend that first, with an edit"
            _must(problem)
            missing, left_over = unsynced(game, made)
            news = {**{name: (made / name).read_bytes() for name in missing}, **dict.fromkeys(left_over)}
        _take_over(game, held, news)
    return missing, left_over


def _edit_script(game, script):
    """The name of an edit script in its game, such as Assets/Editor/add_menu.gd."""
    there = [path.resolve() for path in (Path(script), game / script) if path.is_file()]
    if not there:
        raise Problem(f"{script} is not there. An edit is a GDScript file of the game, in {EDITS}/")
    found = next((path for path in there if path.is_relative_to(game / EDITS) and path.suffix == ".gd"), None)
    if found is None:
        raise Problem(f"{there[0]} is not a GDScript file (.gd) in the game's {EDITS}/, and nothing else can be an edit")
    code = found.read_text(encoding="utf-8", errors="replace")
    if not re.search(r"\bquit\b|\bfunc _(?:physics_)?process\b", code):  # the second ends Godot when it returns true
        raise Problem(f"{found.name} has no quit(), so Godot would run it and not end. An edit calls it when it is done, also when a step fails")
    if places := re.search(r"\.(set_instance_(?:transform|transform_2d|color|custom_data))\s*\(", code):
        raise Problem(f"{found.name} calls {places[1]}(), which does nothing without a window: the MultiMesh would be saved empty. Set its `buffer`, "
                      "which holds the places and colours of all instances in one PackedFloat32Array")
    return found.relative_to(game).as_posix()


def _start(godot, made):
    """Start the game for a moment, without a window. Returns what is wrong, or None."""
    if _first_scene(made) is None:
        return "project.godot names no scene to start with"
    return verdict(windowless(godot, made, "--quit-after", "10", timeout=60, log=Path(made).parent / "start.log",
                              also=_apart(Path(made).parent / "home")), "the game")


def _without(known, text):
    """What Godot printed, without these complaints and the lines that belong to them."""
    kept, skipped = [], False
    for line in text.split("\n"):
        skipped = line.strip() in known or skipped and line[:1].isspace()
        if not skipped:
            kept.append(line)
    return "\n".join(kept)


def _run_edit(godot, made, script, arguments, known):
    """Run an edit script. Returns what it printed. `known` is what Godot complains of without it, too."""
    with _aside(made, "override.cfg"):  # Godot would mix its settings into project.godot
        ran = windowless(godot, made, "--script", "res://" + script, "--", *arguments,
                         timeout=EDIT_LIMIT, log=Path(made).parent / "edit.log",
                         watch=lambda line: ERROR_LIMIT if _ERROR.match(line) and line.strip() not in known else None)
    ran.out, ran.err = _without(known, ran.out), _without(known, ran.err)
    said = _said(ran)
    found = [line for line in errors(ran) if _ERROR.match(line)]  # when Godot cannot use a script, something else stands above that
    if found:
        more = f" (+{len(found) - 1} more)" if len(found) > 1 else ""
        cut = ". It did not come to its end: an error ends the function that it happens in, here before quit()" if ran.code is None else ""
        raise Problem(f"{script} printed errors: {found[0][:300].rstrip('.')}{more}{cut}", said)
    problem = verdict(ran, script)
    if problem:
        raise Problem(problem + (". It has to call quit() in every case" if ran.code is None else ""), said)
    return said


def _keep_uids(godot, made, had):
    """Give the scenes and resources that a script has saved their uid back: only the editor writes it, and project.godot or
    another file may name them by it. `had` is what `_uids` found before."""
    has = _uids(made)
    lost = [(name, uid) for name, uid in had.items() if not name.endswith(WRITTEN) and name not in has and (made / name).is_file()]
    if lost:
        ran = _with_helper(godot, made, "uids", lost)
        _must(verdict(ran, "giving the scenes their uid back") or (None if "@ done" in ran.out else "Godot did not give the scenes their uid back"))


def _change(godot, made, script, arguments, report):
    """Let an edit script change a copy of the game. Raises Problem when it did not go well or left something unsound."""
    def everything():
        return _prints(made, _names(made, leave_out=lambda path, names: {".godot"}))

    # The game may be unsound before, because an edit may be what mends it: a setting or a scene that names a file which is
    # gone, say. So what Godot complains of without the script does not count against it. But afterwards all has to be well.
    unsound = import_assets(godot, made)
    _must(build(made))
    (broken, known), there, had = _load(godot, made), everything(), _uids(made)
    said = _run_edit(godot, made, script, arguments, known)
    if said:
        report(said)
    _keep_uids(godot, made, had)
    changed = _differ(there, everything())
    others = [name for name in changed if not of_godot(name)]
    if others:
        raise Problem(f"{script} also changed {_few(others)}. An edit is for the files that only Godot writes, such as .tscn and .tres; "
                      "the others you change yourself")
    if not changed:
        raise Problem(f"{script} came to its end and changed nothing. Did it save, with ResourceSaver.save() or ProjectSettings.save()?")
    _must(_hidden(made))
    anew = bool(unsound) or any(name == "project.godot" or name.endswith(".import") for name in changed)
    if anew:  # from the beginning, as C8 does it: such a change can come out otherwise there, and Godot says some things only once
        shutil.rmtree(made / ".godot", ignore_errors=True)
    problem = import_assets(godot, made)
    if problem and problem == unsound:
        problem += ". It did so before, too"
    problem = problem or (build(made) if anew else None)
    if not problem:
        now = {name: [fault for fault in faults if fault not in broken.get(name, ())] for name, faults in _load(godot, made)[0].items()}
        said = [f"{name} is not sound ({_few(faults, 3)})" for name, faults in now.items() if faults]
        problem = _few(said, 3) if said else _start(godot, made)
    _must(problem and f"after {script} {problem}")


def edit(game_dir, script, arguments=(), report=_say):
    """Let Godot run a script of the game that changes its scenes, its resources or its settings. Returns {name: "new",
    "changed" or "gone"}. `report` gets what the script printed.

    It works on a copy. What it wrote comes into the game when it ended without an error and wrote nothing but files of
    Godot's, when no scene is broken that was not broken before (`_load`), and when the game still starts.
    """
    game = _to_write(game_dir, is_set_up=True)
    script, godot = _edit_script(game, script), _its_godot(game)
    with _alone(game):
        with _Work() as work:
            made = work / "game"
            before, held = _to_change(game, made)
            try:
                _change(godot, made, script, arguments, report)
                news = _news(before, made, set(_names(game)))
                _must(not news and f"what {script} wrote was gone again after Godot had imported the game, so nothing has changed")
            except Problem as e:
                changed = _changed(game, held)
                state = (f"But {_few(changed)} changed in the game itself meanwhile. When the script did that, take it back: it has to write "
                         "to res://, which is the copy it works on") if changed else "The game is as it was"
                raise Problem(f"{str(e).rstrip('.')}. {state}", e.said)
        _take_over(game, held, news)
    return {name: "gone" if data is None else "changed" if name in before else "new" for name, data in news.items()}


def _commit(game):
    """The commit that a game is at, with "+changes" when it is not as it was committed, or "unknown". Bug reports that are
    not committed yet are no change of the game."""
    git = shutil.which("git")
    ask = [git, "--no-optional-locks", "-C", str(game)]
    try:
        head = run([*ask, "rev-parse", "HEAD", "HEAD:./"], game, 30) if git else None  # the second is there when it holds the game
        if head is None or head.code != 0:
            return "unknown"
        changes = run([*ask, "status", "--porcelain", "--", ".", ":(exclude)bugs"], game, 30)
    except OSError:
        return "unknown"
    return head.out.split("\n")[0] + ("+changes" if changes.code != 0 or changes.out.strip() else "")


class _Values:
    """The values that a game is to play with: those of one variant of an experiment, or its own when both are None."""

    def __init__(self, tuning, variant, report):
        if (tuning is None) != (variant is None):
            raise Problem("--tuning and --variant belong together: the file with the values, and what they are called")
        if variant is not None and not _VARIANT.fullmatch(variant):
            raise Problem(f"--variant is an experiment and one of its variants, such as E-0001/a, and not {variant}")
        if tuning is not None and not Path(tuning).is_file():
            raise Problem(f"{tuning} is not there. `python tools/experiment.py play-file` writes it")
        self.given = [] if tuning is None else [f"--tuning={Path(tuning).resolve()}", f"--variant={variant}"]  # behind the --
        self.variant, self.report, self.played, self.since = variant, report, variant is None, None

    def listen(self, line):
        """Hand on what the game says about its values, at once: it has to be read before anybody judges the game."""
        found = _TUNING.match(line)
        if found:
            self.since = self.since or time.monotonic()  # from now on there is something to see
            self.played |= found[1].startswith(f"tuning: {self.variant} ")
            self.report(found[1])

    def verdict(self, ran):
        """What was wrong with the game, or None. A variant that the game did not confirm is wrong."""
        problem = verdict(ran, "the game")
        if not self.played:
            return f"the game never said that it plays {self.variant}, so nobody has seen that variant" + (f"; {problem}" if problem else "")
        return problem


class _Recorded(_Values):
    """A recorded game that a game is to play, with the seed and the values of that recording."""

    def __init__(self, path, report):
        super().__init__(None, None, report)
        self.path, self.played = Path(path).resolve(), False
        try:
            tape = json.loads(self.path.read_text(encoding="utf-8-sig"))
            self.ticks, self.tuning = tape["ticks"], tape.get("tuning", {})
            whole = [tape["seed"], self.ticks, *self.tuning.values(), *(n for at, player, _, value in tape["commands"] for n in (at, player, value))]
            if not all(type(n) is int for n in whole) or not all(type(row[2]) is str for row in tape["commands"]) or self.ticks < 1:
                raise ValueError("a number is not a whole one, or an action is no text")
        except OSError as e:
            raise Problem(f"{self.path} cannot be read: {e.strerror}")
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise Problem(f"{self.path} is no recorded game ({type(e).__name__}: {e}). One looks like {TAPE_LOOKS}: in each command "
                          "the tick, the player, the action and its value")
        self.says = f"tape: seed {tape['seed']}, {self.ticks} ticks"

    def listen(self, line):
        self.played |= line == self.says
        super().listen(line)

    def verdict(self, ran):
        problem = verdict(ran, "the game")
        if not self.played:
            return "the game never said that it plays the recorded game, so this is no picture of it" + (f"; {problem}" if problem else "")
        return problem

    def put_into(self, made, home):
        """Give a prepared copy the values of the recording, for the view reads them, too. Returns the environment for Godot: with other
        folders for the person's, or a best score that the recording reaches would become theirs."""
        shipped = Path(made) / "Assets/tuning.json"
        shipped.unlink(missing_ok=True)
        if self.tuning:
            shipped.write_text(json.dumps(self.tuning), encoding="utf-8")
        return {"STUDIO_TAPE": str(self.path), **_apart(home)}


def _walker(game, home):
    """Build the program that walks through the game, as _player does. It needs nothing but the rules, so it does for a sketch and for an older game, too."""
    main = ("namespace SimTests { static class Program { static int Main(string[] given) { "
            "System.Console.SetOut(Utf8(System.Console.OpenStandardOutput())); System.Console.SetError(Utf8(System.Console.OpenStandardError())); "
            "try { if (given[0] == \"--comes\") return Walk.Comes(given); return Walk.Play(given[0], given[1], 1, given.Length > 2 ? Game.Sim.Tuning.Load(given[2]) : Game.Sim.Tuning.Default); } "
            "catch (System.Exception ex) { System.Console.Error.WriteLine(ex.GetType().Name + \": \" + ex.Message); return 2; } } "
            "static System.IO.TextWriter Utf8(System.IO.Stream to) { return new System.IO.StreamWriter(to, new System.Text.UTF8Encoding(false)) { AutoFlush = true }; } } }")
    return _rules_with(game, home, (TEMPLATE / WALK,), {"Program.cs": main}, "walked", "what walks through the game")


def _player(game, home):
    """Build the program that lets the game's own stand-in play, in the folder `home`, or take it from the last time. Returns its file. The
    game's tests stay out of it, and its own Program.cs, too: an older one cannot do it."""
    its = [path for path in sorted((game / "SimTests").glob("*.cs")) if not path.name.endswith("Tests.cs") and path.name not in ("Program.cs", "EveryGame.cs", "Walk.cs")]
    text = "\n".join(path.read_text(encoding="utf-8-sig") for path in its)
    asked, whole = (shape.search(text) for shape in _ROUND_BY_ITSELF)
    if not asked and not whole:
        raise Problem("SimTests/Measure.cs holds no stand-in that could play")
    if asked:  # without the tests, which that program would begin when it is asked for nothing
        return _rules_with(game, home, (*its, TEMPLATE / "SimTests/Program.cs", TEMPLATE / WALK), {
            "EveryGame.cs": "namespace SimTests { static class EveryGame { public static int RunAll() { return 1; } } }",
            **({} if (game / "Assets/Sim/Places.cs").is_file() else {"Places.cs": NO_PLACES})}, "played", "its stand-in")
    step = TAPE_PLACES["Assets/Sim/World.cs"][0]
    text = (game / "Assets/Sim/World.cs").read_text(encoding="utf-8-sig")
    if text.count(step) != 1:
        raise Problem(f"nobody can see what its stand-in does: `{step}` has to stand in Assets/Sim/World.cs exactly once")
    return _rules_with(game, home, (*its, PLAY, TEMPLATE / WALK), {"../Assets/Sim/World.cs": text.replace(
        step, step + " { SimTests.StudioPlay.Saw(this, commands); StudioStep(commands); } private void StudioStep(IReadOnlyList<Command> commands)")}, "played", "its stand-in")


def _rules_with(game, home, files, texts, slot, what):
    """Build the game's rules with these files and texts beside them, in the folder `home`, or take it from the slot of the shelf. Returns the program."""
    (home / "SimTests").mkdir(parents=True)
    shutil.copytree(game / "Assets/Sim", home / "Assets/Sim")
    if (game / TALK).is_file():
        shutil.copyfile(game / TALK, home / TALK)
    for path in (*files, TEMPLATE / "SimTests/SimTests.csproj"):
        shutil.copyfile(path, home / "SimTests" / path.name)
    for name, text in texts.items():
        (home / "SimTests" / name).write_text(text, encoding="utf-8")
    dotnet = shutil.which("dotnet")
    if dotnet is None:
        raise Problem("dotnet was not found")

    def make():
        ran = run([dotnet, "build", "SimTests/SimTests.csproj", "-nologo", "-v:q", "-nodeReuse:false", "-p:UseSharedCompilation=false",
                   "--artifacts-path", home / "made", *factory_common.DOTNET_BUILD_ALONE], home, PLAY_BUILD_LIMIT)
        shutil.rmtree(home / "made/obj", ignore_errors=True)
        if ran.code is None:
            return f"{what} was not built within {PLAY_BUILD_LIMIT} seconds"
        return f"{what} does not build: " + (build_errors(ran.out + "\n" + ran.err, home) or (ran.out + ran.err).strip()[-300:]) if ran.code else None
    try:
        _must(_once(game / SHELF, slot, lambda: sum_of(dotnet_here(home), _prints(home, everything(home))), home, make))
    except OSError:  # a program holds a file of the shelf
        _must(make())
    return home / "made/bin/SimTests/debug/SimTests.dll"


def _round(game, work, seed, last, report):
    """Let the game's stand-in play a round, into ROUND, and say how it went. `last`: the last moment that is asked for. Without a seed it is the
    first of three rounds in which something is counted. Returns the file with the recording, or that of SAMPLE, which was all there was before, and the
    stretches of ticks in which a round was over, and the tick at which its film begins, or None."""
    its, tape, shipped = game / ROUND, work / "round.json", game / "Assets/tuning.json"
    its.parent.mkdir(exist_ok=True)
    records._past_a_meeting(lambda: its.unlink(missing_ok=True))  # an older one would show another game
    try:
        program = _player(game, work / "play")

        def go(seed, *more):
            ran = run([shutil.which("dotnet"), program, f"--play={tape}", f"--seed={seed}", *([f"--tuning={shipped}"] if shipped.is_file() else []), *more],
                      work, PLAY_LIMIT)
            said = _PLAYED.search(ran.out)
            if ran.code != 0 or not said:
                raise Problem("its stand-in stopped: " + (f"it was not done within {PLAY_LIMIT} seconds" if ran.code is None else
                                                          (ran.err or ran.out).strip()[-300:] or "it ended the program without a word"))
            return ran, said
        for one in (1, 2, 3) if seed is None else (seed,):
            ran, said = go(one)
            if re.search(r"=(?!0\b)", said[5]) or not said[5].strip() and said[3] not in ("-", "0"):  # one that grows out of its sketch counts nothing yet
                break
        else:
            if seed is None:
                raise Problem("nothing came of it in three rounds: " + said[5].strip())
        if last > int(said[2]):
            ran, said = go(one, f"--ticks={last}")
        if not json.loads(tape.read_text(encoding="utf-8"))["commands"]:
            raise Problem("its stand-in did nothing")
    except (Problem, OSError, UnicodeError) as e:
        if not (game / SAMPLE).is_file():
            raise Problem(f"no round was played: {e}. There is no {SAMPLE} either") from e
        report(f"No round was played, so this is {SAMPLE}: {e}")
        return game / SAMPLE, [], None
    shutil.copyfile(tape, its)
    report("The game's stand-in played, seed %s, %s ticks. At the end: %s. %sThe recording: %s" % (said[1], said[2], ", ".join(said[5].split()) or "nothing is counted", {
        "-": "The game does not say when a round is over (Over in SimTests/Measure.cs). ", "0": "No round came to its end. "}.get(said[3], ""), its))
    when = _WHEN.findall(ran.out)
    if when:
        report("What changed in the state, and after which tick: " + "; ".join(when))
    return its, [range(int(since), int(until or said[2]) + 1) for since, until in re.findall(r"(\d+)-(\d*)", said[4] or "")], max(
        map(int, _FILM.findall(ran.out)), default=None)


def _walked(game, work, walk, to, report):
    """Let the game's rules do what stands in `walk`, and say what each mark found. Writes the recording to `to`. Returns the marks as (tick, name), and
    what kept it from its end, or None: then the last mark is the moment at which it stopped."""
    if not Path(walk).is_file():
        raise Problem(f"{walk} is not there. A walk is a text with lines such as `x to 560000`, `go to -17 -23`, `again`, `wait 20`, `mark the lamp burns`. {WALK} of a new game says all of them")
    tape, shipped = work / "walk.json", game / "Assets/tuning.json"
    program = _walker(game, work / "walk")
    ran = run([shutil.which("dotnet"), program, str(Path(walk).resolve()), str(tape), *([str(shipped)] if shipped.is_file() else [])], work, PLAY_LIMIT)
    marks = [(max(1, int(tick)), name) for tick, name, _ in _MARK.findall(ran.out)]
    for n, (tick, name, state) in enumerate(_MARK.findall(ran.out), 1):
        report(f"{n} {name}: tick {tick}" + (f", {state}" if state else ""))
    for line in re.findall(r"^NOTE (.*)$", ran.out, re.M):
        report(line)
    problem = (f"the walk was not done within {PLAY_LIMIT} seconds" if ran.code is None else
               re.sub(r"^ERROR: ", "the walk stopped in ", (ran.err or ran.out).strip()[:3000]) if ran.code else None)  # it begins with the reason
    if not tape.is_file():
        raise Problem(problem or "the walk left no recording")
    to.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(tape, to)
    return marks, problem


def comes(game, work, tapes, conditions):
    """When each condition, such as `stage = 3 and lamp = 1`, is true for the first time in each of these recordings: ([{number of the condition: tick}], the same with the tick
    at which somebody says the next thing after that, {number: why it cannot be understood}). It takes no Godot."""
    program, wanted = _walker(game, work / "comes"), work / "conditions.txt"
    wanted.write_text("".join(one + "\n" for one in conditions), encoding="utf-8")
    ran = run([shutil.which("dotnet"), program, "--comes", str(wanted), *map(str, tapes)], work, PLAY_LIMIT)
    if ran.code != 0:
        raise Problem("the recordings could not be looked through: " + (f"it was not done within {PLAY_LIMIT} seconds" if ran.code is None else (ran.err or ran.out).strip()[-300:]))
    found, said = [{} for _ in tapes], [{} for _ in tapes]
    for what, tape, one, tick in re.findall(r"^(COMES|SAID) (\d+) (\d+) (\d+)$", ran.out, re.M):
        (found if what == "COMES" else said)[int(tape)][int(one)] = int(tick)
    return found, said, {int(one): why for one, why in re.findall(r"^WRONG (\d+) (.*)$", ran.out, re.M)}


def drawn_from(game):
    """A fingerprint of all in a game that one can see in a picture of it: not its plans, its tests and its tickets."""
    names = [name for name in _names(game) if not name.startswith(("docs/", "tests/", "tickets/", "requests/", "bugs/", "experiments/", "SimTests/", "Assets/Tests/"))]
    return sum_of(_prints(game, names), TAPE.read_text(encoding="utf-8"), TAPE_PLACES)[:16]


def stills(game_dir, wanted, report=_say, also=None, wide=None, most=None, hears=None):
    """Small pictures of moments of some recordings, for the story on the person's page. wanted: [(the file of a recording, {tick: the .webp file})]. Godot starts
    once for each recording. What was made is laid there at once. also: more environment variables; wide, most: points and bytes of a larger picture. hears: gets
    each line of Godot's, and then the game is timed behind its pictures as well, in the name of the first one (tools/speed.py). In another
    look the game wears the photographs of that one, when there are any (`prepare`). Returns what was wrong, in sentences."""
    game, godot, wrong = _game(game_dir), _godot(), []
    _its_own_copy(game)
    _with_tape(game)
    screen = _screen()
    with _Work() as work:
        began = time.time()
        _must(prepare(godot, game, work / "game", keep=True, tape=True, **({"look": also["STUDIO_STYLE"]} if also and "STUDIO_STYLE" in also else {})))
        settles = _settles(game)
        for n, (tape, files) in enumerate(wanted):
            values, out, ticks = _Recorded(tape, lambda _: None), work / f"stills-{n}", sorted(files)
            out.mkdir()
            limit = 3 * _time_for(max(ticks))  # no shell ends it after ten minutes (tools/goes_on.py), and after a landing the next piece is built beside it

            def listen(line, listen=values.listen):
                if hears:
                    hears(line)
                return listen(line)
            ran = run([*screen, godot, "--path", str(work / "game"), "--log-file", str(work / "godot.log"), "--audio-driver", "Dummy", "--disable-vsync", "--fixed-fps", "60",
                       "--script", str(PICTURE), "--", f"--stills={out}", f"--ticks={','.join(map(str, ticks))}", f"--seconds={limit - PICTURE_SAVING}", f"--settles={settles}",
                       *([f"--stills-wide={wide}", f"--stills-most={most}"] if wide else []), *([f"--times={files[ticks[0]]}"] if hears else [])],
                      work / "game", limit, listen, also={**values.put_into(work / "game", work / "home"), **(also or {})})
            for tick in ticks:
                if whole(out / f"{tick}.webp"):
                    files[tick].parent.mkdir(parents=True, exist_ok=True)
                    _lay((out / f"{tick}.webp").read_bytes(), files[tick], began)
            left = [tick for tick in ticks if not (out / f"{tick}.webp").is_file()]
            for line in (_CAME_TO, _MISSING, _AMISS, _TIMED):
                ran.out = line.sub("", ran.out)
            problem = values.verdict(ran) or (f"{len(left)} of {len(ticks)} pictures did not come within {limit} seconds" if left else None)
            if problem:
                wrong.append(problem)
    return wrong


def _with_tape(game):
    """What the two places in a game are to be, so that it can play a recorded game: {name: text}."""
    found = {}
    for name, (line, now) in TAPE_PLACES.items():
        path = Path(game) / name
        text = path.read_bytes().decode("utf-8", "surrogateescape") if path.is_file() else ""
        if text.count(line) != 1:
            raise Problem(f"a recorded game cannot be shown in this game: it comes in at `{line}`, which has to stand in {name} exactly once, "
                          f"as in templates/godot-game, and stands there {text.count(line)} times. Without --tape a picture can be made")
        found[name] = text.replace(line, now.format(line))
    return found


def _with_marks(game):
    """The files of the kit as they are to be in a copy that says what it draws: {name: text}. Empty in a game without the kit."""
    found = {}
    for name, places in MARK_PLACES.items():
        path = Path(game) / name
        text = path.read_bytes().decode("utf-8", "surrogateescape") if path.is_file() else ""
        for line, before in places.items():
            text = text.replace(line, before + line)
        if "StudioMarks." in text:
            found[name] = text
    return found


def unread(said, names=None):
    """What godot_marks.cs has said of each picture, in words that say what to do: a line for each fault. said: [(tick, "kind|what|number|where")].
    names: what a tick is called, for a walk."""
    found = {}
    for tick, line in said:
        kind, what, number, where = line.split("|")
        one, _, other = what.partition("\x01")
        key = kind, re.sub(r"\d+", "0", what), where  # a number that counts is the same one each time
        found.setdefault(key, (one, other, []))[2].append((float(number), tick))
    lines = []
    for (kind, _, where), (one, other, times) in found.items():
        number = min(times)[0] if "edge" not in kind else max(times)[0]
        one, other = (f'"{words if len(words) <= 40 else words[:37] + "..."}"' if words else "" for words in (one, other))
        bar = f"the bar or dial {'of ' + one + ' ' if one else ''}({where})"
        ticks = sorted({int(tick) for _, tick in times})
        when = ", ".join(f"{names[tick]} ({tick})" if names and tick in names else str(tick) for tick in ticks[:4]) + (f" and {len(ticks) - 4} more" if len(ticks) > 4 else "")
        lines.append({
            "dim": f"{one} ({where}) is hard to read: {number} to 1 against what lies behind it, and words need 4.5. Put it on a board (Words.Line, Words.Name, Words.Boards = true), or make it lighter or darker",
            "dim large": f"{one} ({where}) is hard to read: {number} to 1 against what lies behind it, and large words need 3. Put it on a board (Words.Boards = true), or make it lighter or darker",
            "small": f"{one} ({where}) is {number} high, too small in a window of 960 x 540: make it 15 or more",
            "edge": f"{one} ({where}) is cut off at the edge of the window, by {number}: move it in",
            "under": f"{one} ({where}) lies behind {'the board of ' + other if other else 'a board'}: move one of them, or leave it out while the other is there",
            "over": f"{one} and {other} ({where}) lie on top of each other: move one of them. Words.Name and Words.Line make room by themselves",
            "bar": f"the bar {'beside ' + one + ' ' if one else ''}({where}) does not show how full it is: {number} to 1 against its trough, and it needs 3. Words.Bar stands out by itself",
            "edge bar": f"{bar} is cut off at the edge of the window, by {number}: move it in",
            "small bar": f"{bar} is only {number} wide, too small in a window of 960 x 540: make it larger",
            "under bar": f"{bar} lies behind {'the board of ' + other if other else 'a board'}: move one of them, or leave it out while the other is there",
            "face": f"{one or 'a board'} lies over a face ({where}): move it, or let Words.Name, Words.Line or Dots.Key find the place",
            "free": f"{one or 'a board'} lies over what Words.Clear keeps free ({where}): move it"}[kind] + f" (after tick {when})")
    return lines


def _another_way(ran, report):
    """Say what Godot did without on this computer: with another way to draw a game may look a little different."""
    for line in _ANOTHER_WAY.findall(ran.out + "\n" + ran.err):
        report(f"About this computer, Godot says: {line}")


@contextlib.contextmanager
def _in_front():
    """While this lasts, the window that Godot opens lies above all others until the person clicks into it, and from then on it is one
    like the others. Only on Windows: it opens the window of a program that was started from the background behind the browser, and then
    nothing seems to happen. Where a Mac opens it, nobody has seen yet."""
    if os.name != "nt":
        yield
        return
    import ctypes
    user32, handle, number = ctypes.WinDLL("user32"), ctypes.c_void_p, ctypes.c_int
    user32.FindWindowExW.argtypes, user32.FindWindowExW.restype = (handle, handle, ctypes.c_wchar_p, ctypes.c_wchar_p), handle
    user32.SetWindowPos.argtypes, user32.IsWindowVisible.argtypes = (handle, handle, *[number] * 4, ctypes.c_uint), (handle,)
    user32.GetForegroundWindow.restype = handle

    def shown():
        found, last = [], None
        while (last := user32.FindWindowExW(None, last, "Engine", None)) and last not in found:  # so Godot calls each of its windows
            found.append(last)
        return {window for window in found if user32.IsWindowVisible(window)}

    def place(windows, where):
        for window in windows:
            user32.SetWindowPos(window, where, 0, 0, 0, 0, 0x13)  # where it is, as big as it is, and the keyboard stays where it is

    def lift():
        new = set()
        while not new and not over.wait(0.1):
            new = shown() - before
        place(new, -1)  # HWND_TOPMOST
        while not over.wait(0.1):
            if user32.GetForegroundWindow() in new:
                return place(new, -2)  # HWND_NOTOPMOST

    before, over = shown(), threading.Event()
    threading.Thread(target=lift, daemon=True).start()
    try:
        yield
    finally:
        over.set()


@contextlib.contextmanager
def _measured(game, counts):
    """What a window needs to know so that the game measures itself. Once the window is gone, this puts the measuring into the record: also when
    the page was closed before it, and when the game was ended from outside. counts: False for other numbers than the game's own."""
    import pulse
    folder = game / PULSE
    file = folder / time.strftime("play-%Y%m%dT%H%M%SZ.jsonl", time.gmtime())
    with contextlib.suppress(OSError):
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("play-*"):  # the computer went off meanwhile. When that was nobody knows, so it is not put into the record
            if time.time() - old.stat().st_mtime > 60:
                old.unlink()
    began = pulse._clock()
    yield {"STUDIO_PULSE": str(file)}
    ended = pulse._clock()  # the studio builds on while somebody plays, and for that no game is called slow
    tape = file.with_suffix(".tape.json")  # the game lays it there when its window is closed, and one that was ended from outside does not
    try:
        its = pulse.read(file) if counts else None
        if its and its["seconds"] >= 5:
            beside = pulse.beside(began, ended, pulse.its_own_share(file))
            (game / PLAYED).unlink(missing_ok=True)  # it is of the play before
            if tape.is_file():
                os.replace(tape, game / PLAYED)
            pulse.keep(game, {**its, **beside}, "play")
        for done in (file, tape):
            done.unlink(missing_ok=True)
    except (OSError, records.Busy):  # nobody loses more by it than these numbers
        pass


def play(game_dir, tuning=None, variant=None, report=_say):
    """Open a copy of the game in a window, with the values of a variant when `tuning` names the file that holds them.
    Returns a Problem when something was wrong meanwhile, or None."""
    game, godot = _game(game_dir), _godot()
    values, bugs = _Values(tuning, variant, report), game / "bugs"
    given = [f"--bugs={bugs}", f"--commit={_commit(game)}", *values.given,
             *([] if variant else [f"--tried={game / '.studio/tried.json'}"])]  # other numbers that the person wants to keep: see numbers_found in experiment.py

    def bundles():
        return {path.name for path in bugs.iterdir() if path.is_dir()} if bugs.is_dir() else set()

    with _Work() as work:
        report("Preparing the game. This takes a few seconds.")
        _must(prepare(godot, game, work / "game"))
        report("Opening the window. Close it when you are done. When something in the game is wrong, press F9 in it: that keeps the moment and your "
               "words about it.")
        import running
        before = bundles()
        with running.plays(), _measured(game, not variant) as also, _in_front():
            opened = time.monotonic()  # only now: `plays` may have waited for another window
            ran = run([godot, "--path", str(work / "game"), "--log-file", str(work / "godot.log"), "--", *given], work / "game", None, values.listen, also=also)
    seconds = ran.seconds - ((values.since or opened) - opened)
    report(f"The game was open for {seconds:.{0 if seconds >= 10 else 1}f} seconds.")
    for name in sorted(bundles() - before):
        report(f"New bug report: {bugs / name}")
    _another_way(ran, report)
    problem = values.verdict(ran)
    if not problem and seconds < SHORT:
        problem = f"the window closed after {seconds:.1f} seconds, so nobody can have played it. Does the game end by itself?"
    return Problem(problem, _said(ran)) if problem else None


def boot(game_dir, report=_say, only=()):
    """Run the boot test in a copy of the game, or `only` the tests with one of these in their names. Returns how many passed, such as 15/15.
    `report` gets a line for each test as soon as it is done. What else was printed only matters when one failed, so it comes with the Problem.
    Behind the count stands whether Godot crashed once (boot_test)."""
    game, godot, others = _game(game_dir), _godot(), []
    lost = _without_a_test(only, game)
    if lost and len(lost) == len(only):  # before the import and the build: a wrong name has cost four minutes
        raise Problem(_none_has(only, game))
    for words in lost:
        report(f"No test of the boot test has {words!r} in its name")

    def listen(line):
        if _TESTED.match(line):
            report(line)
        elif not HEADER.match(line):
            others.append(line)

    with _Work() as work:
        _must(prepare(godot, game, work / "game", keep=True))
        ok, text = boot_test(godot, work / "game", work, listen, "\n".join(only), game)
    if not ok:
        raise Problem(text, "\n".join(others).strip())
    return text


def _screen():
    """What stands before a command that opens a window which nobody needs to see: on Linux a screen of its own, else nothing."""
    if not sys.platform.startswith("linux"):
        return []
    makes_one = shutil.which("xvfb-run")
    if makes_one:
        return [makes_one, "-a", "-s", "-screen 0 1920x1080x24"]
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        return []
    raise Problem("there is no screen here, and without one Godot draws nothing. xvfb-run makes one (on Debian and Ubuntu in the package xvfb)")


def _print_of(godot, game):
    """What tells this game from every other one that a picture could be made of, and from itself after a change."""
    names = [name for name in _names(game) if not name.startswith("tickets/")]  # pictures lie there, too
    of_all = [str(godot), os.path.getmtime(godot), _hidden(game), _prints(game, names), TAPE.read_text(encoding="utf-8"), TAPE_PLACES, MARKS.read_text(encoding="utf-8"), MARK_PLACES]
    return hashlib.sha256(json.dumps(of_all).encode()).hexdigest()[:16]


def _kept(game, of, *what):
    """A folder for the moments of this very picture: what an earlier go had no time to finish. None when nobody knows that it is the same game."""
    if not of:
        return None
    its = game / KEPT / sum_of(of, *what)[:16]
    for old in (game / KEPT).glob("*") if (game / KEPT).is_dir() else ():
        if old != its and time.time() - old.stat().st_mtime > 3600:  # another picture of the game may be in work
            shutil.rmtree(old, ignore_errors=True)
    its.mkdir(parents=True, exist_ok=True)
    for file in its.iterdir():
        if not whole(file):  # somebody ended Godot while it wrote
            file.unlink()
    return its


def _settles(game):
    """How many of the ticks before a moment get a frame each."""
    drawn = (game / name for name in _names(game) if name.startswith("Assets/") and not name.startswith(("Assets/Sim/", "Assets/Tests/"))
             and name.endswith((".cs", ".gd", ".gdshader", ".gdshaderinc", ".tscn", ".tres")))
    return SETTLES if any(GODOTS_CLOCK.search(path.read_text(encoding="utf-8", errors="replace")) for path in drawn) else AT_REST


def _time_for(ticks):
    """How many seconds a picture after so many ticks may take."""
    return min(PICTURE_LIMIT + ticks // SLOWEST, PICTURE_MOST)


def _too_long(ran, ticks):
    """What to say of a picture that did not come in time: how far the game was, and what would fit. Fewer ticks get less time,
    and a quarter of that is left over."""
    came = max(map(int, _CAME_TO.findall(ran.out)), default=0)
    fits = max((n for n in range(10, came, 10) if n * ran.seconds / came <= (_time_for(n) - PICTURE_SAVING) * 3 / 4), default=0)
    return (f"it had come to tick {came} of {ticks}. "
            + (f"Ask for fewer ticks: --ticks {fits} should fit" if fits else "So fewer ticks would not help: it hangs, or this computer is very busy"))


def _moments(text):
    """The numbers of --ticks."""
    try:
        return [int(n) for n in text.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError(f"whole numbers with commas and no spaces between them, such as 120,300,480, and not {text!r}")


def _joined(words):
    """The words of a command, with the numbers of --ticks as one: PowerShell makes three words of 120,300,480."""
    whole = []
    for word in words:
        if whole[-2:-1] == ["--ticks"] and word.isdigit():
            whole[-1] += "," + word
        else:
            whole.append(word)
    return whole


def as_film(raw, moments, across=FILM_ACROSS, rate=FILM_RATE, of="", begins=0):
    """A picture that also says how many moments lie in it, how many beside each other, and how many go by in a second. So this cannot be out of
    step with the picture. `film_in` reads it. of: the game that it shows (_print_of). begins: the tick of its first moment. Into a PNG it goes as a text, and into a WebP as Godot
    writes one, lossy and without glass, behind the picture, where the format has room for what others do not know."""
    said = b"studio-film\0%d %d %d %s" % (moments, across, rate, of.encode()) + (b" tick=%d." % begins if begins else b"")
    if raw.startswith(b"\x89PNG"):
        said = b"tEXt" + said
        return raw[:33] + struct.pack(">I", len(said) - 4) + said + struct.pack(">I", zlib.crc32(said)) + raw[33:]
    wide, high = (n & 0x3FFF for n in struct.unpack("<2H", raw[26:30]))
    chunks = (b"VP8X" + struct.pack("<2I", 10, 0) + (wide - 1).to_bytes(3, "little") + (high - 1).to_bytes(3, "little")
              + raw[12:] + b"FILM" + struct.pack("<I", len(said)) + said + b"\0" * (len(said) % 2))
    return b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WEBP" + chunks


def _says(path):
    """What `as_film` has written into the file, or nothing. Only as much of it is read as that takes."""
    with contextlib.suppress(OSError), open(path, "rb") as f:
        head, start = f.read(150), 37
        if head.startswith(b"RIFF") and head[8:16] == b"WEBPVP8X" and head[30:34] == b"VP8 ":
            size = int.from_bytes(head[34:38], "little")
            f.seek(38 + size + size % 2)
            head, start = f.read(150), 0
        if head[start:].startswith((b"tEXtstudio-film\0", b"FILM")):
            return head[start:].partition(b"studio-film\0")[2]
    return b""


def film_in(path):
    """What `as_film` has written into the file: {"moments", "across", "rate"}. None when this is no film."""
    found = re.match(rb"([1-9]\d{0,3}) ([1-9]\d?) ([1-9]\d?)(?!\d)", _says(path))
    return dict(zip(("moments", "across", "rate"), map(int, found.groups()))) if found else None


def _played(raw, tick=0):
    """The picture of somebody who plays, with a sign that says so. `shows_play` finds it, also in another copy of the game. tick: of the recording."""
    said = b"tEXtstudio-shows\0somebody who plays" + (b", tick=%d." % tick if tick else b"")
    return raw[:33] + struct.pack(">I", len(said) - 4) + said + struct.pack(">I", zlib.crc32(said)) + raw[33:]


def tick_in(path, second=None):
    """Which tick of its recording this picture of a game shows, or the film of one after so many seconds. None when it does not say so: those of an older studio do not."""
    head = b""
    with contextlib.suppress(OSError), open(path, "rb") as f:
        head = f.read(200)
    found = re.search(rb"tick=(\d{1,9})\.", head.partition(b"studio-shows\0")[2] if second is None else _says(path))
    return int(found[1]) + round((second or 0) * 60) if found else None


def shows_play(path):
    """Does this picture of a game, and the film beside it, show a played round or a walk, and not only the recording of the tests?"""
    with contextlib.suppress(OSError), open(path, "rb") as f:
        return b"tEXtstudio-shows\0" in f.read(200)
    return False


def film_of(game):
    """Where the film of a game lies: that of an older studio counts as long as there is no newer one."""
    new, old = (Path(game) / name for name in (FILM, OLD_FILM))
    return old if film_in(old) and not film_in(new) else new


def whole(path):
    """Is this a picture from its first sign to its last? One that was cut off in the middle has no end."""
    try:
        raw = Path(path).read_bytes()
    except OSError:
        return False
    return (raw.startswith(b"RIFF") and raw[8:12] == b"WEBP" and len(raw) >= 8 + int.from_bytes(raw[4:8], "little")
            or raw.startswith(b"\x89PNG\r\n\x1a\n") and raw.endswith(b"IEND\xaeB`\x82"))


def blank(path):
    """Is there nothing to see in this picture: is it black, of one colour, or so dark that nothing has an edge? What is no PNG as Godot writes them is not
    judged. What lies packed in one is how much each point differs from those beside it, so nothing has to be drawn for this."""
    try:
        raw = Path(path).read_bytes()
        wide, high, deep, kind, *_, woven = struct.unpack(">2I5B", raw[16:29])
        if not raw.startswith(b"\x89PNG") or deep != 8 or woven or kind not in (0, 2, 4, 6):
            return False
        at, packed = 8, []
        while at < len(raw):
            size = int.from_bytes(raw[at:at + 4], "big")
            packed += [raw[at + 8:at + 8 + size]] if raw[at + 4:at + 8] == b"IDAT" else []
            at += size + 12
        rows = zlib.decompress(b"".join(packed))
    except (OSError, struct.error, zlib.error):
        return False
    each = {0: 1, 2: 3, 4: 2, 6: 4}[kind]
    return len(rows.translate(None, _SOFT)) < EDGES or rows == (b"\0" + rows[1:1 + each] * wide) * high


def _lay(raw, file, began):
    """Write a picture at one go: the page would show also the half of it, and never ask again."""
    new = file.with_name(file.name + ".new")
    new.write_bytes(raw)
    os.utime(new, (began, began))  # as old as the game that it shows: that may have been changed since (tools/ticket.py)
    records._past_a_meeting(lambda: new.replace(file))


def _lay_both(made, file, began, small=True):
    """A picture that the dashboard shows, and before it its small copy for the album, which counts while it is as old (tools/album.py)."""
    if small and made.with_suffix(".webp").is_file():
        _lay(made.with_suffix(".webp").read_bytes(), file.with_suffix(".webp"), began)
    _lay(made.read_bytes(), file, began)


def picture(game_dir, file, ticks=None, tuning=None, variant=None, tape=None, report=_say, played=False, seed=None, walk=None):
    """Play a copy of the game for so many ticks, with nobody at the keys or as it was recorded in `tape`, and save what its window
    shows then. `ticks` is one number or a list of them. On Windows and on a Mac the window opens for a moment. Returns a Problem
    when something was wrong meanwhile, or None. The picture is saved all the same: it may show what was wrong. When the drawing
    crashes without a graphics card, it is tried once more. When the time is nearly up, the moments that are there are saved.
    With `played` the tape is a round that the game's own stand-in plays first, and with `walk` what that file says, and its marks are the moments."""
    game, godot = _game(game_dir), _godot()
    if played and (tape or tuning or variant) or seed is not None and not played:
        raise Problem("--played makes a recording of its own, so it goes without --tape and --variant. --seed is for --played alone")
    if walk and (played or tape or tuning or variant or ticks):
        raise Problem("--walk makes a recording of its own and shows its marks, so it goes without --tape, --played, --ticks and --variant")
    ends, spent, marks, stopped, begins, page = [], 0, [], None, None, not file
    if walk:
        _its_own_copy(game)
        _with_tape(game)
        file = Path(file or game / WALKED).resolve()
        if file.suffix != ".png":
            raise Problem(f"{file.name} does not end in .png, and nothing else is written")
        # Beside the picture only where no studio and no game is: there a .json may be a recording that the tests hold
        away = not any((above / name).exists() for above in file.parents for name in ("studio.json", "game.json", ".git"))
        tape, before = (file if away else game / WALKED).with_suffix(".json"), time.monotonic()
        _its_own_copy(tape.parent)
        with _Work() as work:
            marks, stopped = _walked(game, work, walk, tape, report)
        if stopped and len(marks) < 2:  # the last one is where it stopped. Drawing that takes half a minute, and mostly it was a wrong word
            raise Problem(stopped.replace(". The state then: ", ". No picture was made, for it came to no mark. The state then: ", 1))
        ticks, spent = sorted({tick for tick, _ in marks}), round(time.monotonic() - before)
        begins = next((tick for tick, name in marks if name.lower() == "film"), None) if page and not stopped else None
    if played:
        if (game / "Assets/Sim/Sketch.cs").is_file():
            raise Problem(f"this is a quick sketch. `python tools/sketch.py try` lets its stand-ins play, and then --tape {ROUND} in it shows a round")
        _its_own_copy(game)
        _with_tape(game)
        before = time.monotonic()
        with _Work() as work:
            tape, ends, begins = _round(game, work, seed, max(ticks if isinstance(ticks, list) else [ticks or 1]), report)
        spent = round(time.monotonic() - before)
    if tape and (tuning or variant):
        raise Problem("--tape and --variant do not go together: a recorded game is played with the values that it was recorded with")
    values = _Recorded(tape, report) if tape else _Values(tuning, variant, report)
    film, plays = [], bool(tape) and Path(tape).name != Path(SAMPLE).name
    if tape:
        _with_tape(game)
        if begins and walk or not ticks and not file:
            last = min(values.ticks, begins + (FILM_MOST - 1) * 60 // FILM_RATE) if begins else values.ticks
            film = list(range(last, 0, -60 // FILM_RATE))[FILM_MOST - 1::-1]
        ticks = ticks or sorted({max(1, values.ticks * n // MOMENTS) for n in range(1, MOMENTS + 1)})
    ticks = ticks if isinstance(ticks, list) else [60 if ticks is None else ticks]
    if tape and not plays and (page or Path(file).resolve() == game / LOOK) and shows_play(game / LOOK):
        film, file = [], game / LOOKS
        report("The person's page keeps its picture and its film: they show somebody who plays, and this is only the recording of the tests")
    if walk and film:  # the picture is the fullest of the marks in the film, and that one itself only when it is alone there
        others = [tick for tick in ticks if film[0] <= tick <= film[-1] and tick != begins]
        ends = [range(film[0]), range(film[-1] + 1, values.ticks + 1), *([range(begins, begins + 1)] if others else [])]
    alone = game / LOOK if len(ticks) > 1 and not file or walk and film else None  # for the dashboard. A round ends with a panel, and that is not what a game looks like
    file = Path(file or game / (LOOKS if alone else LOOK)).resolve()
    if file.suffix != ".png":
        raise Problem(f"{file.name} does not end in .png, and nothing else is written")
    its = game if file.is_relative_to(game) else factory_common.find_game_root(file)  # it may be another copy of the game
    inside = [folder for folder in file.parents if its and folder.is_relative_to(its) and folder != its]
    if its and not any(folder.name.startswith(".") or (folder / ".gdignore").is_file() for folder in inside):
        raise Problem(f"Godot would take {file.relative_to(its).as_posix()} for a part of the game. Put the picture into .studio/, or into a "
                      "folder with a .gdignore, such as tickets/")
    _its_own_copy(file.parent)
    if min(ticks) < 1:
        raise Problem("--ticks must be at least 1")
    if tape and max(ticks) > values.ticks:
        raise Problem(f"the recorded game ends with tick {values.ticks}, and --ticks asks for {max(ticks)}")
    screen, limit = _screen(), min(_time_for(max(ticks)), PICTURE_MOST - spent)  # both together end before the agent's shell does
    began = time.time()
    with _Work() as work:
        (work / "each").mkdir()
        of = ""
        with contextlib.suppress(OSError):
            of = _print_of(godot, game)
        gives = _takes_photographs(game)
        _must(prepare(godot, game, work / "game", keep=True, tape=True, **({"look": ""} if gives else {})))
        with contextlib.suppress(OSError):
            of = of if _print_of(godot, game) == of else ""  # somebody has changed the game meanwhile
        kept = _kept(game, of, Path(tape or tuning).read_bytes().hex() if tape or tuning else "", str(variant))
        cmd = [*screen, godot, "--path", str(work / "game"), "--log-file", str(work / "godot.log"), "--audio-driver", "Dummy", "--disable-vsync",
               "--fixed-fps", "60", "--script", str(PICTURE), "--", f"--picture={work / 'picture.png'}", f"--ticks={','.join(map(str, ticks))}",
               f"--seconds={limit - PICTURE_SAVING}",
               *([f"--kept={kept}"] if kept else []),
               *([f"--settles={_settles(game)}"] if tape else []),
               *([f"--fullest={work / 'fullest.png'}"] if alone else []),
               *([f"--each={work / 'each'}"] if marks else []),
               *([f"--ended={','.join(str(n) for n in ticks if any(n in end for end in ends))}"] if alone and ends else []),
               *([f"--film={work / 'film.webp'}", f"--film-ticks={','.join(map(str, film))}", f"--film-across={FILM_ACROSS}"] if film else []),
               *values.given]
        also = values.put_into(work / "game", work / "home") if tape else _apart(work / "home")
        ran = run(cmd, work / "game", limit, values.listen, also=also)
        # Mesa calls the processor llvmpipe when it draws in place of a graphics card
        filming = film and (work / "picture.png").is_file()  # the pictures are saved before the film, and only that was too much for the computer
        if "llvmpipe" in ran.out and not filming and (_crashed(ran.code) or ran.code and _CRASH.search(ran.out + "\n" + ran.err)):
            ran = run(cmd, work / "game", limit, values.listen, also={**also, **AFRESH})
            if ran.code == 0:
                report("This computer draws without a graphics card, and that crashed at first. A second try went well, and the game looks the same.")
        missing = [int(n) for found in _MISSING.findall(ran.out) for n in found.split(",")]
        filming = filming and ran.code is not None and not (work / "film.webp").is_file()
        came, ticks = max(ticks), [tick for tick in ticks if tick not in missing]
        there, late_film = (work / "picture.png").is_file(), ""
        if there:
            file.parent.mkdir(parents=True, exist_ok=True)
            if walk and film and not whole(work / "film.webp"):
                alone, film, late_film = None, [], ", and the film, so the page stays as it is"  # these marks are not what it is to show
            if alone and alone.is_file() and began <= alone.stat().st_mtime < time.time() + 60:  # two pieces have landed, and the later one was quicker
                alone, film = None, []
                report("The person's page keeps its picture: it shows a newer game than this one")
            stays = not film and bool(of) and b" " + of.encode() in _says(film_of(game))  # a film of the very same game
            if (alone or file == game / LOOK) and (plays or stays and shows_play(game / LOOK)):
                shown = work / ("fullest.png" if alone else "picture.png")
                shown.write_bytes(_played(shown.read_bytes(), int(_FULLEST.findall(ran.out)[0]) if alone else max(ticks)))
            if (alone or file == game / LOOK) and not stays:
                for old in (FILM, OLD_FILM):
                    records._past_a_meeting(lambda: (game / old).unlink(missing_ok=True))  # it showed an older game, and the page may be reading it
            _lay_both(work / "picture.png", file, began, small=file == game / LOOK)
            across = int((_ACROSS.findall(ran.out) or [len(ticks)])[0])
            rows = " / ".join(", ".join(map(str, ticks[n:n + across])) for n in range(0, len(ticks), across))
            report(f"Saved: {file}" + (f" (row by row, from the left, after tick {rows})" if len(ticks) > 1 else ""))
            if marks:
                report("Each mark alone and large: " + ", ".join(_each_mark(work / "each", marks, file.with_suffix(""))) + f". The recording: {tape}")
            if alone:
                _lay_both(work / "fullest.png", alone, began)
                report(f"Saved: {alone} (after tick {_FULLEST.findall(ran.out)[0]} alone)")
            if film and whole(work / "film.webp"):  # as_film would give the half of one a right length, and nobody could tell any more
                _lay(as_film((work / "film.webp").read_bytes(), int((_FILMED.findall(ran.out) or [len(film)])[0]), of=of, begins=film[0]), game / FILM, began)
                report(f"Saved: {game / FILM} (from tick {film[0]} on, for the dashboard)")
            _ask_for_the_moment(game, bool(film), report)
    for line in unread(_AMISS.findall(ran.out), dict(marks)) + _LEFT_OUT.findall(ran.out):
        report("Look at this: " + line)
    if gives:
        _photographs(game, ran.out, report)
    _another_way(ran, report)
    cut = film and there and int((_FILMED.findall(ran.out) or [len(film)])[0]) < len(film)
    late = _too_long(ran, came) if ran.code is None or missing or cut else None
    laid = len(list(kept.iterdir())) if kept and late else 0
    if kept and not late:
        shutil.rmtree(kept, ignore_errors=True)
    if laid:
        late = late.partition(". ")[0] + f". The same command once more takes only what is missing: {laid} moment{'s are' if laid > 1 else ' is'} there"
    elif late and marks:  # fewer ticks would be another walk
        late = f"the walk itself is there: `--tape {factory_common.typed(Path(tape))} --ticks {','.join(map(str, (missing or ticks)[:3]))}` shows a few of its moments"
    for line in (_CAME_TO, _ACROSS, _FULLEST, _MISSING, _FILMED, _AMISS):
        ran.out = line.sub("", ran.out)
    problem = values.verdict(ran) or (None if there or missing else "the game ended before the picture was taken")
    if missing or cut:
        less = f"this took too long, and {'the picture of tick ' * bool(missing)}{' and '.join(map(str, missing)) or 'the end of the film'} is missing" + (
            (", and the end of the film" if film and there else late_film) if missing else "") + (". What was there by then is saved" if there else "")
        problem = f"{problem}; {less}" if problem else less
    problem = f"{problem}; {late}" if late else problem
    if problem and filming:
        problem += "; that was while the film was saved, and the pictures are there. It takes much memory for a moment: the same command again when less is running"
    problem = f"{stopped}; {problem}" if stopped and problem else stopped or problem
    return Problem(problem, _said(ran)) if problem else None


def _takes_photographs(game):
    """Is this the copy of a builder, who saves what comes into it? A new version of one model (kind look) brings nothing else, and tools/worktree.py refuses the rest."""
    import ticket
    mine = factory_common.copy_of(str(game))[1]
    if factory_common.current_role() != "builder" or not mine:
        return False
    try:
        return ticket.split_front_matter(records.read_text(game / "tickets" / (mine + ".md")))[0].get("kind") != "look"
    except (OSError, ValueError):
        return True


def _photographs(game, said, report):
    """What the surfaces of a game ask for comes into the copy of whoever builds it, when the person has had photographs fetched."""
    import photos
    with contextlib.suppress(OSError):
        had = (game / photos.IN_A_GAME / photos.LIST).is_file()
        new = photos.give(game, photos.asked(said)) if photos.wears(game) else []
        if new:
            report("New in the copy: photographs of real %s (%s), for the surfaces of this game ask for them, and the kit puts them on by itself. Save them with the rest.%s" % (
                ", ".join(new), photos.IN_A_GAME, " This picture was drawn without these: the same command once more shows them." if had else ""))


def _ask_for_the_moment(game, film, report):
    """Under each picture of a game that leads to one great moment: whoever opens it looks for that first."""
    moment = records.great_moment(game)
    if moment or (game / "Assets" / "Game" / "SketchView.cs").is_file() and (game / "Assets" / "Talk.txt").is_file():
        report("Look for the great moment%s. It is the finest picture of the game: %s. When it is not in %s: `--ticks` with its tick, or `mark film` in a "
               "walk, a second before it." % (": " + moment.rstrip(".") if moment else "", records.GREAT, "this picture and the film" if film else "this picture"))


def along(game_dir, file=None, place=0, report=_say):
    """One picture of a whole place that is wider than the window. place: its number in a game with several, 0: where the game begins."""
    game, godot = _game(game_dir), _godot()
    file = Path(file or game / (f".studio/along-{place}.png" if place else ".studio/along.png")).resolve()
    if file.suffix != ".png":
        raise Problem(f"{file.name} does not end in .png, and nothing else is written")
    _its_own_copy(file.parent)
    _with_tape(game)
    with _Work() as work:
        tape = work / "place.json"
        tape.write_text(json.dumps({"seed": 1, "ticks": ALONG_TICKS, "commands": [[0, 1, "place", place]] if place else []}), encoding="utf-8")
        values = _Recorded(tape, report)
        _must(prepare(godot, game, work / "game", keep=True, tape=True))
        ran = run([*_screen(), godot, "--path", str(work / "game"), "--log-file", str(work / "godot.log"), "--audio-driver", "Dummy", "--disable-vsync",
                   "--resolution", "960x540", "--fixed-fps", "60", "--script", str(ALONG_SCRIPT), "--", f"--picture={work / 'along.png'}", f"--ticks={ALONG_TICKS}"],
                  work / "game", ALONG_LIMIT, values.listen, also=values.put_into(work / "game", work / "home"))
        wide, rows = (int((re.findall(rf"^@ {word} (\d+)$", ran.out, re.M) or [0])[0]) for word in ("wide", "rows"))
        ran.out = re.sub(r"^@ (?:wide|rows) .*\n", "", ran.out, flags=re.M)
        problem = values.verdict(ran)
        if problem:
            raise Problem(problem, _said(ran))
        if wide <= 960:
            raise Problem("there is nothing to go along here: " + ("the place is as wide as the window, so one picture shows all of it" if wide else
                          "the view of this game does not say how wide its world is, as one on Kit/Stage.cs does (Wide)")
                          + f". To see the game:  python tools/godot_run.py picture {factory_common.typed(Path(game_dir))} --played")
        file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(work / "along.png", file)
    more = f", in {rows} rows: each goes on in the one below it" if rows > 1 else ""
    report(f"Saved: {file} ({wide} units from the left end to the right one{more}). A moon goes along with whoever walks, so there can be several.")


def land(game_dir, file=None, to=None, start=None, place=0, report=_say):
    """One picture of a land from above, and what there is to say about its places in words. to, start: a name or two numbers, as the words of a command line."""
    game = _game(game_dir)
    file = Path(file or game / SEEN).resolve()
    if file.suffix != ".png":
        raise Problem(f"{file.name} does not end in .png, and nothing else is written")
    _its_own_copy(file.parent)
    its = (game / LAND).read_text(encoding="utf-8-sig") if (game / LAND).is_file() else ""
    made = "        // ---- how it is made ----\n"
    if "bool Way(" not in its:  # an older one: its own land, and the way over it that new games have
        new = (TEMPLATE / LAND).read_text(encoding="utf-8")
        its = its.replace("\r\n", "\n").replace(made, new[new.index("        // ---- the way to a place ----\n"):new.index(made)] + made, 1)
    walks = re.compile(r"(public bool Walk\(ref int x, ref int z, int dx, int dz, params Spots\[\] standing\)\s*\{)")
    if not its:
        raise Problem(f"this game has no land that one walks on ({LAND}). To see it:  python tools/godot_run.py picture {factory_common.typed(Path(game_dir))} --played")
    if len(walks.findall(its)) != 1:
        raise Problem(f"nobody can see who walks there: Walk has to stand in {LAND} as in {LAND} of a new game")
    with _Work() as work:
        program = _rules_with(game, work / "land", (MAP,), {"../" + LAND: walks.sub(r"\1 StudioLand.Seen(this, x, z, dx, dz, standing);", its)}, "land", "what looks at its land")
        given = {"--picture": work / "land.png", "--tape": game / SAMPLE, "--tuning": game / "Assets/tuning.json", "--place": place or None,
                 "--from": start and " ".join(start), "--to": to and " ".join(to)}
        ran = run([shutil.which("dotnet"), program, *(f"{name}={value}" for name, value in given.items() if value and not (isinstance(value, Path) and name != "--picture" and not value.is_file()))],
                  work, LAND_LIMIT)
        if ran.code != 0:
            raise Problem(f"this was not done within {LAND_LIMIT} seconds" if ran.code is None else re.sub(r"^ERROR: ", "", (ran.err or ran.out).strip()[:3000]))
        report(ran.out.strip())
        file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(work / "land.png", file)
    report(f"Saved: {file}")


def _each_mark(drawn, marks, folder):
    """Lay the picture of each mark into `folder`, in place of those of the last walk. Returns their names."""
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("[0-9][0-9]-*.png"):
        records._past_a_meeting(old.unlink)
    names = {}
    for n, (tick, name) in enumerate(marks, 1):
        if (drawn / f"{tick}.png").is_file():
            to = folder / f"{n:02}-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:40] or 'mark'}.png"
            shutil.copyfile(drawn / f"{tick}.png", to)
            names[n] = to.name if names else str(to)
    return names.values()


def sounds(game_dir, waves=None, report=_say):
    """Say of every sound of a game what it is like and what is wrong with it, and save a picture of them. With `waves` also each as a file there."""
    game, godot = _game(game_dir), _godot()
    if not (game / KIT / "Waves.cs").is_file():
        raise Problem(f"this game makes its sounds in a way of its own, and this can only look at those of {KIT}/Waves.cs")
    _its_own_copy(game)
    with _Work() as work:
        (work / "waves").mkdir()
        _must(prepare(godot, game, work / "game", keep=True, sounds=True))
        ran = windowless(godot, work / "game", "--script", "res://" + SOUNDS_SCRIPT, "--", f"--picture={work / 'sounds.png'}",
                         *([f"--waves={work / 'waves'}"] if waves else []), timeout=SOUNDS_LIMIT, log=work / "godot.log", also=_apart(work / "home"))
        said = _SOUND.findall(ran.out)
        for kind, line in said:
            report(line if kind == "sound" else "  WRONG " + line)
        ran.out = _SOUND.sub("", ran.out)
        problem = verdict(ran, "the game")
        if problem:
            raise Problem(problem, _said(ran))
        if not said:
            report("The game has no sound: none of its classes has a static readonly float[] or a Tune.")
            return
        (game / HEARD).parent.mkdir(exist_ok=True)
        shutil.copyfile(work / "sounds.png", game / HEARD)
        report(f"Saved: {game / HEARD} (of each sound on the left how loud it is from its beginning to its end, on the right how high: the two marks are 100 and 1000 Hz. Of a tune its notes are on the left: gold is the theme, light blue the song, dark the chords, and a line begins each bar)")
        if waves:
            Path(waves).mkdir(parents=True, exist_ok=True)
            for file in sorted((work / "waves").iterdir()):
                shutil.copyfile(file, Path(waves) / file.name)
            report(f"Saved: each as a .wav file in {Path(waves).resolve()}")


def _tell(written, gone, nothing=""):
    if written:
        print("Godot wrote: " + ", ".join(written))
    if gone:
        print("Taken away: " + ", ".join(gone))
    if not written and not gone:
        print(f"Nothing to do: {nothing}.")


# What `--help` says below the options of each command, so that nobody reads this file for it.
MORE = {
    "setup": """  python tools/godot_run.py setup games/owl
Once for a new game, and again when game.json has another title. The scenes stay as they are.""",
    "edit": f"""  python tools/godot_run.py edit <copy> Assets/Editor/add_menu.gd
It works on a fresh copy of the game and has {EDIT_LIMIT} seconds. What Godot wrote there comes back into the game, all of it or nothing.

""" + __doc__[__doc__.index("A script for `edit`"):__doc__.index("A script may change what Godot owns")],
    "sync": """  python tools/godot_run.py sync <copy>
After every C# file, picture or sound that was added, renamed or removed. Nothing else has to be written by hand for it.""",
    "play": """  python tools/godot_run.py play games/owl
Opens a window, so it is for a person. Whoever has none looks with `picture`.""",
    "boot": f"""  python tools/godot_run.py boot <copy> --only "the lamp" "the forest"
plays the tests with one of these in their names, in any case. Without --only all of them: several Godots share them, so no test may count on
one before it. It ends when for {BOOT_LIMIT} seconds no test has come to its end and no game has made a tick. One test has {BOOT_LONG // 60} minutes as
long as its game goes on, and all together have {BOOT_MOST // 60}. A new game takes about 12 seconds, a large one a minute or two, and a busy
computer longer, so give it ten minutes. A test that only a slow computer makes red waits for a time, and not for the rules.""",
    "picture": f"""  python tools/godot_run.py picture <copy> --ticks 300
      with nobody at the keys: {LOOK}
  python tools/godot_run.py picture <copy> --played
      a round of the stand-in, nine moments of it: {LOOKS}, and the film on the person's page. With --seed 2 another round
  python tools/godot_run.py picture <copy> <your folder>/a.png --played --ticks 300,312
      these moments of the same round, in a file of your own
  python tools/godot_run.py picture <copy> --walk <your folder>/a.txt
      what stands in that file, in lines such as `x to 560000`, `again each 50 until talk = 0`, `mark the lamp burns`: every mark with the
      state at it, in .studio/walk.png, and each large in .studio/walk/. The head of templates/godot-game/SimTests/Walk.cs has all such lines
  python tools/godot_run.py picture <copy> --tape <copy>/tests/tapes/sample.json
      a recorded game, nine moments of it
  python tools/godot_run.py picture <copy> --along 2
      the whole place with that number: .studio/along.png, with its number in the name
The files lie in the game unless you name one. Godot is stopped after {PICTURE_LIMIT} seconds, and some more for each moment.""",
    "land": """  python tools/godot_run.py land <copy> --to -15 6
Needs no Godot. Without --to it speaks of every place that the rules have a name for, and draws the land (.studio/land.png in the game).""",
    "sounds": """  python tools/godot_run.py sounds <copy>
One line for each sound, with WRONG where somebody would hear a fault, and a picture of them all (.studio/sounds.png in the game).""",
}


@_stoppable()
def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cut = argv.index("--") if "--" in argv else len(argv)  # by hand: argparse does it differently from one Python to the next
    ap = argparse.ArgumentParser(description="Start Godot for a game of this studio.", epilog="Each of them shows an example: python tools/godot_run.py picture --help")
    sub = ap.add_subparsers(dest="command", required=True)
    for name, text in (("setup", "let Godot write its own files of a new game, or the title of game.json into project.godot"),
                       ("edit", "let Godot run a script of the game that changes its scenes, its resources or its settings; what "
                                "is behind -- goes to the script"),
                       ("sync", "after files were added or taken away: the .uid and .import files that belong to them"),
                       ("play", "open the game in a window"),
                       ("boot", "run the boot test alone"),
                       ("picture", "save what the game looks like, with nobody at the keys or in a recorded game"),
                       ("land", "a land that one walks on, from above and in words: can one get there, how far is it, from where is it seen"),
                       ("sounds", "list the game's sounds, what would be heard as a fault in them, and draw them")):
        p = sub.add_parser(name, help=text, description=text[0].upper() + text[1:] + ".", epilog="For example:\n" + MORE[name],
                           formatter_class=argparse.RawDescriptionHelpFormatter)
        p.add_argument("game_dir", nargs="?" if name == "boot" else None, help="the game, or a ticket's copy of it (<copy>)")
        if name == "edit":
            p.add_argument("script", help=f"a .gd file in the game's {EDITS}/")
        if name == "boot":
            p.add_argument("--only", nargs="+", action="extend", default=[], metavar="WORDS",
                           help="play just the tests with these words in their names, or with the next ones")
        if name == "picture":
            p.add_argument("file", nargs="?", help=f"the .png file to write (default: the game's own, {LOOK}, and {LOOKS} for several moments)")
            p.add_argument("--ticks", type=_moments, help="how long the game plays before that; 60 are a second (default 60). Several, such as "
                           "120,300,480, come into one picture")
            p.add_argument("--played", action="store_true", help="let the game's own stand-in play a round first, and show that")
            p.add_argument("--seed", type=int, help="with --played: another round")
            p.add_argument("--along", type=int, nargs="?", const=0, metavar="NUMBER", help="one picture of a whole place that is wider than the window; "
                           "in a game with several the number of the place")
            p.add_argument("--tape", help=f"a recorded game to play, such as one of tests/tapes/ (without --ticks: {MOMENTS} moments of it)")
            p.add_argument("--walk", help="a text that says what somebody does, in lines such as `x to 560000` and `mark the lamp burns`: shows each mark")
        if name == "land":
            p.add_argument("file", nargs="?", help=f"the .png file to write (default: the game's own, {SEEN})")
            p.add_argument("--from", dest="start", nargs="+", metavar="PLACE", help="a name, or two numbers in metres (default: where one begins)")
            p.add_argument("--to", nargs="+", metavar="PLACE", help="the same: can one walk there, how far is it, from where is it seen")
            p.add_argument("--place", type=int, default=0, metavar="NUMBER", help="in a game with several places the number of this one")
        if name == "sounds":
            p.add_argument("--waves", help="a folder outside the game for each sound as a .wav file")
        if name in ("play", "picture"):
            p.add_argument("--tuning", help="a file with the values of one variant of an experiment")
            p.add_argument("--variant", help="what that variant is called, such as E-0001/a")
    args, more = ap.parse_args(_joined(argv[:cut])), argv[cut + 1:]
    if args.command == "boot" and not args.game_dir:  # it stands behind --only, which takes all that comes
        if len(args.only) < 2 or not os.path.isdir(args.only[-1]):
            ap.error("the game is missing: boot <copy>")
        args.game_dir = args.only.pop()
    if more and args.command != "edit":
        ap.error("only `edit` takes something behind --")
    try:
        if args.command == "setup":
            _tell(setup(args.game_dir), [], "Godot's files are as they should be")
        elif args.command == "edit":
            done = edit(args.game_dir, args.script, more)
            _tell([name + (" (new)" if what == "new" else "") for name, what in done.items() if what != "gone"],
                  [name for name, what in done.items() if what == "gone"])
        elif args.command == "sync":
            _tell(*sync(args.game_dir), "every script and every asset has the file that Godot makes for it, and none is left over")
        elif args.command == "play":
            _must(play(args.game_dir, args.tuning, args.variant))
        elif args.command == "boot":
            count, crashed, note = boot(args.game_dir, only=args.only).partition("; ")
            print(f"The boot test: {count} passed" + (", and the others were not played: C8 plays them all" if args.only else "") + crashed + note)
        elif args.command == "sounds":
            sounds(args.game_dir, args.waves)
        elif args.command == "land":
            land(args.game_dir, args.file, args.to, args.start, args.place)
        elif args.along is not None:
            if args.ticks or args.tape or args.played or args.seed is not None or args.variant:
                raise Problem("--along goes alone: it shows a place as it is when one comes there")
            along(args.game_dir, args.file, args.along)
        else:
            _must(picture(args.game_dir, args.file, args.ticks, args.tuning, args.variant, args.tape, *([_say, args.played, args.seed] if args.played or args.seed is not None else []), **({"walk": args.walk} if args.walk else {})))
        return 0
    except (Problem, OSError) as e:
        if getattr(e, "said", ""):
            print(_shortened(e.said), file=sys.stderr)
        print(f"{'BLOCKED [C12]' if isinstance(e, Blocked) else 'PROBLEM:'} {e}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, SystemExit) as e:  # Ctrl+C, or somebody ended it from outside
        state = " The game is as it was" if args.command in ("setup", "edit", "sync") else ""
        print(f"PROBLEM: stopped before it was done.{state}", file=sys.stderr)
        return e.code if isinstance(e, SystemExit) else 128 + signal.SIGINT


if __name__ == "__main__":
    sys.exit(goes_on.run(main, "godot_run.py", lambda: goes_on.files(*goes_on.named(), factory_common.TOOLS_DIR)) if sys.argv[1:2] == ["boot"] else main())
