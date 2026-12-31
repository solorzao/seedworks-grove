#!/usr/bin/env python3
"""Get this computer ready for the studio: what is there, what is missing, and how to get it. It fetches Godot itself.

Controls: none of its own. C7, C8 and C9 need the programs that it looks for.
Principles: P3 (enforce, don't ask), P5 (evidence).

  python tools/setup_computer.py                   Look, and change nothing. Its last part begins with READY or NOT READY.
  python tools/setup_computer.py --godot           The same, and when Godot is missing fetch its .NET build from its makers' page
                                                   on GitHub into .studio/godot/, prove that it is the file we know, and unpack
                                                   it there. Nothing is installed. When git has no name for what it saves,
                                                   it gets one of the studio's in this folder, which says nothing about anybody.
  python tools/setup_computer.py --godot <file>    Take the .zip that a browser has fetched, or a Godot that is on this computer
                                                   already: the path of the program (on Windows ..._console.exe).
  python tools/setup_computer.py --program windows|mac|linux [<file>]
                                                   Fetch what tools/program.py needs to make a program for that kind of computer:
                                                   Godot's own part for it, into .studio/godot/. <file> is the whole archive of these
                                                   parts, when a browser has fetched it.

It speaks to an agent that a person has told to get this repository running as much as to the person: every missing thing
comes with the line that brings it. The other programs belong to the whole computer, so this one only names the line.

.studio/godot.txt says where Godot is, and every tool of the studio reads it (factory_common.godot_bin). So no variable of the
environment has to be set, which a program that is already running would not see. GODOT_BIN goes before it.

An older Python has to be able to read this file down to the line that sends it away. Python stdlib only.
"""
import sys

OLDEST = (3, 11)
if sys.version_info < OLDEST:
    sys.exit("NOT READY. This is Python %d.%d (%s), and the studio needs %d.%d or newer: https://www.python.org/downloads/ . When there is "
             "a newer one already, this one comes first on PATH: take it away." % (sys.version_info[:2] + (sys.executable,) + OLDEST))

import argparse  # noqa: E402
import contextlib  # noqa: E402
import hashlib  # noqa: E402
import http.client  # noqa: E402
import itertools  # noqa: E402
import os  # noqa: E402
import platform  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import urllib.request  # noqa: E402
import zipfile  # noqa: E402
import zlib  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import godot_run  # noqa: E402
import worktree  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
GODOT = "4.8.0"  # as in studio.json. The files are those of its release, their sums stand in its SHA512-SUMS.txt
PAGE = "https://github.com/godotengine/godot/releases/download/4.8-stable/"
FILES = {  # system and processor -> (the .zip, the program in it, megabytes, the SHA-512 of the .zip)
    ("win32", "amd64"): (
        "Godot_v4.8-stable_mono_win64.zip", "Godot_v4.8-stable_mono_win64/Godot_v4.8-stable_mono_win64_console.exe", 101,
        "949d5e8cb5c6e59d6c62ba925e41eb944500a11f5bf3f1959bfc6adf7b416b61229814de9a9ab6f834f40db6324c7a7dd76c16bdd631a7829d1e128c234fca79"),
    ("win32", "arm64"): (
        "Godot_v4.8-stable_mono_windows_arm64.zip", "Godot_v4.8-stable_mono_windows_arm64/Godot_v4.8-stable_mono_windows_arm64_console.exe", 102,
        "71bb009ba201e60c0a8aebfd100cffdb2ed3dd9bd14e3329892455d1a03f6042564599f7a0ff9e21366e8b1920c746447c847f543a223209350f4a4055575237"),
    ("linux", "x86_64"): (
        "Godot_v4.8-stable_mono_linux_x86_64.zip", "Godot_v4.8-stable_mono_linux_x86_64/Godot_v4.8-stable_mono_linux.x86_64", 98,
        "1f1c74707951bb597000bdeaabf5b2ce3df30db558abb5c6a8acd626893bd2cce17b53bca544e1f5ef7431e24670195220e77c236cf4c6eb84e07b0dd337ca6c"),
    ("linux", "aarch64"): (
        "Godot_v4.8-stable_mono_linux_arm64.zip", "Godot_v4.8-stable_mono_linux_arm64/Godot_v4.8-stable_mono_linux.arm64", 94,
        "2f1af318aaaceefc5e2e374bb506c2edc73488b89632a5f05875d1b5c071536be4ad5c5ed8881b4b557f972587ac27a606bef48167b074fb19be6690be93fd6d"),
    ("darwin", "arm64"): (
        "Godot_v4.8-stable_mono_macos.arm64.zip", "Godot_mono.app/Contents/MacOS/Godot", 97,
        "bc0f45b37ae5ba971d2d679f6094801ed7dce044e8fe83d09079fc2d4ab5b0263a22b642e5a55c57ba5922b18028d0e52f60c13b9355bbcd8de11cf65961ef11"),
    ("darwin", "x86_64"): (
        "Godot_v4.8-stable_mono_macos.x86_64.zip", "Godot_mono.app/Contents/MacOS/Godot", 104,
        "8ccd66d914261b497b1c8d763cac8e622ff9acf8731c470d6160e2c56c8b960449df8b710374200084f2cfd4424c1f63d87183e7919709c2a4df825a7e48c496"),
}
PARTS_FILE = "Godot_v4.8-stable_mono_export_templates.tpz"
# Godot's own part of a finished program, for each kind of computer. All of them come in one .zip of 1185 MB, and one lies in it at a
# known place, so only that place is fetched. The sums were taken on 2026-12-31 from the whole file, after it had proved to be the one
# whose sum stands in SHA512-SUMS.txt (50110c08...130992c).
PARTS = {  # -> (its name in templates/, its first byte, how many bytes, the SHA-512 of the file, megabytes that .NET fetches besides)
    "windows": ("windows_release_x86_64.exe", 1147064496, 37449959, "20b2031c79ef3a90661fdd60c5d3d3749b72cdec016ecbdb9614584befd0ae61"
                "2ee009fea11d67ec32c28a55adb575f76c70a32f5bef96a36de2cbbbdba5ee54", 53),
    "mac": ("macos.zip", 857163036, 118572901, "b6c0d0685e28692c49de9cac2f9d157e942770a6f6512d5727eec000589dfd43"
            "037203f936ee631e6b8215dd175215f58b9bebca443c9d932bcee49b7134c397", 101),
    "linux": ("linux_release.x86_64", 826805440, 30357519, "1117255096a806371227caefca1cd8659d424f92941a2c9a1e498f6239e606fb"
              "f7528854a17ec1e9f23aa31017e01cfa412ca49e8dc08e21e6e8107b6d854c25", 53),
}
HERE = FILES.get((sys.platform, platform.machine().lower()))
NET = 10  # the .NET that a game is made for: <TargetFramework> in its Game.csproj
CLAUDE = (2, 1, 358)  # an older Claude Code lets a call through when a guard cannot start (C3)
LINE = "python tools/setup_computer.py --godot"
NAME = "Seedworks Grove"  # what git writes into what it saves when nobody has chosen a name
SUDO = "" if os.name == "nt" or os.geteuid() == 0 else "sudo "
HOW = {  # what is missing -> (the line that brings it, for each system; the page for everybody)
    "git": ({"win32": "winget install --id Git.Git --exact", "linux": SUDO + "apt-get install -y git", "darwin": "xcode-select --install"},
            "https://git-scm.com/downloads"),
    "dotnet": ({"win32": "winget install --id Microsoft.DotNet.SDK.%d --exact" % NET,  # Homebrew has none for a Mac with an Intel chip
                "linux": "%sapt-get update && %sapt-get install -y dotnet-sdk-%d.0" % (SUDO, SUDO, NET)},
               "https://dotnet.microsoft.com/download/dotnet/%d.0 (the SDK, not the runtime)" % NET),
}
USUAL = {"git": ("C:/Program Files/Git/cmd/git.exe",),  # where it lies when it is there and does not answer to its name
         "dotnet": ("C:/Program Files/dotnet/dotnet.exe", "/opt/homebrew/opt/dotnet@%d/bin/dotnet" % NET, "/usr/local/opt/dotnet@%d/bin/dotnet" % NET,
                    "/usr/local/share/dotnet/dotnet", "/usr/share/dotnet/dotnet", os.path.expanduser("~/.dotnet/dotnet"))}
ANEW = "Open the window anew. The Claude app has to be quit first, beside the clock on Windows: to close its window is not enough."


class Stop(Exception):
    """Why Godot was not put in its place, in full."""


def said(*words):
    """(What a program prints, "") when it ends well, else ("", what it says is wrong). It has a minute. One that ends badly may name
    versions too: pyenv, asked for a Python that nobody has chosen, lists those that it could start."""
    program = shutil.which(words[0])
    if not program:
        return "", ""
    try:
        ran = subprocess.run([program, *words[1:]], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return "", str(e)
    out, err = (text.decode("utf-8", "replace").strip() for text in (ran.stdout, ran.stderr))
    return (out, "") if ran.returncode == 0 else ("", err or out)


def number(text):
    """The first version number in a text, as numbers: (10, 0, 101). () when there is none."""
    return tuple(int(n) for n in (re.findall(r"\d+(?:\.\d+)+", text) or [""])[0].split(".") if n)


def named(word, program):
    """The line that lets a program answer to a word, at once and also in what is already running. None when another one that answers to
    it comes first on PATH: a link behind that is never asked. Not for Windows."""
    other, usual = shutil.which(word), "/usr/local/bin"
    path = [os.path.normpath(f) for f in os.environ.get("PATH", "").split(os.pathsep)]
    if other:
        path = list(itertools.takewhile(lambda f: f != os.path.normpath(os.path.dirname(other)), path))
    for folder in (os.path.dirname(program), "/opt/homebrew/bin", usual, os.path.expanduser("~/.local/bin")):
        if folder in path and os.access(folder, os.W_OK):
            return shlex.join(["ln", "-s", program, os.path.join(folder, word)])
    if other and usual not in path:
        return None
    line = "%sln -s %s %s/%s" % (SUDO, shlex.quote(program), usual, word)
    return line if os.path.isdir(usual) else "%smkdir -p %s && %s" % (SUDO, usual, line)  # a new Mac has no such folder


def how(program):
    """How to get it: a line for this computer, and the page."""
    there = None if shutil.which(program) else next((path for path in USUAL[program] if os.path.isfile(path)), None)
    if there and os.name == "nt":
        return ["It is installed, but the window or the app that runs this was open before that. %s Then run this once more." % ANEW]
    if there:
        return [named(program, there), "It is installed, and this lets it answer to its name."]
    lines, page = HOW[program]
    line = lines.get(sys.platform) if sys.platform != "linux" or shutil.which("apt-get") else None
    return [line, "When that brings none, or none that is new enough: " + page] if line else [page]


def to_name_python(answers):
    """What lets this Python answer to the word `python`. answers: another one does, which is too old."""
    first = "%s comes first on PATH. " % shutil.which("python")
    if os.name != "nt":
        return [named("python", sys.executable) or first + "Let a newer one answer there (pyenv global 3.13, or conda install python=3.13), "
                "or take that folder off PATH."]
    if answers:
        return [first + "Click Start, open \"Installed apps\" and take that Python away."]
    return ["When Python came from the Store or with its install manager: click Start, open \"Manage app execution aliases\" and switch on",
            "\"Python (default)\". Else start its installer once more, choose Modify, and tick \"Add Python to environment variables\"."]


def look():
    """[(True, False or None when nobody can tell; what; more lines), ...] for everything that the studio needs."""
    git = number(said("git", "--version")[0])
    fine = git >= worktree.GIT_NEEDED
    yield fine, "git " + ("%d.%d" % git[:2] if fine else "%d.%d or newer" % worktree.GIT_NEEDED), [] if fine else how("git")
    if fine:
        text, wrong = said("git", "rev-parse", "--git-dir")
        yield bool(text), "this folder is one of git's", [] if text else [  # all of it: git may name the line that helps
            *filter(None, map(str.strip, wrong.split("\n"))),
            "Without git nothing that is made here can be saved. A .zip from GitHub lacks it: get the folder with `git clone`."]
        name = saves_as()
        yield bool(name), "a name for what git saves" + (": " + name if name else ""), [] if name else [
            LINE, "It writes one of the studio's into this folder's settings: \"%s\", and no real address." % NAME]
    python = number(said("python", "-c", "import platform; print(platform.python_version())")[0])
    fine = python[:2] >= OLDEST
    yield fine, "Python " + ("%d.%d" % python[:2] if fine else "%d.%d or newer that answers to the word python" % OLDEST), [] if fine else [
        *to_name_python(python), "The guards of the studio are started with this word. Without it they refuse every change."]
    net = [n for n in map(number, said("dotnet", "--list-sdks")[0].split("\n")) if n[:1] == (NET,)]
    yield bool(net), "the .NET %d SDK" % NET + (": %s" % ".".join(map(str, net[-1])) if net else ""), [] if net else how("dotnet")
    yield godot()
    claude = number(os.environ.get("AI_AGENT", "").replace("-", ".") if os.environ.get("CLAUDECODE") else said("claude", "--version")[0])
    fine = claude >= CLAUDE if claude else None
    yield fine, "Claude Code " + (".".join(map(str, claude)) if fine else "%d.%d.%d or newer" % CLAUDE), [] if fine else [
        "claude update",
        "That is for the one in a terminal. The app brings its own, and updates it. Both need a plan that is paid for: https://claude.com/claude-code"]


def godot():
    what = "Godot %s with C#" % GODOT
    try:
        program = godot_run.binary()
        found = program and godot_run.version(program)
    except godot_run.Problem as e:
        return False, what, [str(e).partition(". `")[0] + ".", *to_get_godot()]
    if program and found != GODOT:
        return False, what, ["%s is Godot %s." % (program, found), *to_get_godot()]
    return bool(program), what + (": " + program if program else ""), [] if program else to_get_godot()


def to_get_godot():
    if os.environ.get("GODOT_BIN"):
        return ["The variable GODOT_BIN names it, and goes before every other one. Take it away, or let it name the right program."]
    if HERE:
        return [LINE, "It fetches %d MB from its makers' page on GitHub into this folder (.studio/godot). Nothing is installed." % HERE[2]]
    return ["Nobody has tried the studio on a computer of this kind (%s, %s). Look for its .NET build at" % (sys.platform, platform.machine()),
            PAGE.replace("/download/", "/tag/").rstrip("/") + " , unpack it, and name the program in it:", LINE + " <the program>"]


def saves_as():
    """The name under which git saves here, or "". Without the option git makes one up on a Mac, of the account and the computer. The e-mail
    address is nobody's business here."""
    return said("git", "-c", "user.useConfigOnly=true", "var", "GIT_AUTHOR_IDENT")[0].partition(" <")[0]


def name_for_git():
    """Without a name git saves nothing, and the first hour would begin with a question about git."""
    if not saves_as():
        said("git", "config", "--local", "user.name", NAME)
        said("git", "config", "--local", "user.email", "studio@example.invalid")


def get_godot(given):
    """Put Godot where every tool finds it. `given` is "" to fetch it, or the .zip or the program that is on this computer already."""
    if fc.current_role() != "human":
        raise Stop("which Godot is started is not for an agent of the studio to choose (C8). The conversation with the person does it.")
    if not given and godot()[0]:
        return
    if os.environ.get("GODOT_BIN"):
        raise Stop("the variable GODOT_BIN names %s, and goes before what this would bring. Take it away first." % os.environ["GODOT_BIN"])
    note = fc.godot_note()
    note.parent.mkdir(exist_ok=True)
    if given and not given.lower().endswith(".zip"):
        program = Path(given).resolve()
    elif not HERE:
        raise Stop(" ".join(to_get_godot()))
    else:
        program = note.parent / "godot" / GODOT / HERE[1]
        with tempfile.TemporaryDirectory(prefix="new-", dir=note.parent, ignore_cleanup_errors=True) as work:
            unpack(Path(given) if given else fetch(Path(work) / "godot.zip", HERE[0], HERE[2], LINE), note.parent / "godot" / GODOT)
    if not program.is_file():
        raise Stop("there is no such file: %s" % program)
    found = godot_run.version(program)
    if found != GODOT:
        raise Stop("%s is Godot %s, and the studio works with %s" % (program, found, GODOT))
    with contextlib.suppress(ValueError):  # as a path from here on it goes along when the whole folder is moved
        program = program.relative_to(note.parent)
    note.write_text(program.as_posix() + "\n", encoding="utf-8", newline="\n")
    for left in note.parent.glob("new-*"):  # by a run that was cut off. Not before: another one may still be fetching
        shutil.rmtree(left, ignore_errors=True)


def part(kind):
    """Where Godot's own part of a finished program lies, whether it is there or not."""
    return fc.godot_note().parent / "godot" / ("parts-" + GODOT) / PARTS[kind][0]


def to_get_part(kind):
    _, _, size, _, dotnet = PARTS[kind]
    return ("a part of Godot is still missing for a program for %s: %d MB from the page of its makers on GitHub. With the first such program .NET "
            "fetches %d MB more from nuget.org. Nothing is installed. Say to Claude that it may fetch that, or type: %s" % (
                {"windows": "Windows", "mac": "a Mac", "linux": "Linux"}[kind], round(size / 1e6), dotnet, LINE.replace("--godot", "--program " + kind)))


def get_part(kind, given):
    """Put Godot's own part for one kind of computer where tools/program.py finds it."""
    if fc.current_role() != "human":
        raise Stop("what is fetched from the internet is not for an agent of the studio to choose. The conversation with the person does it.")
    to = part(kind)
    if to.is_file():
        return
    name, first, size, digest, _ = PARTS[kind]
    to.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="new-", dir=fc.godot_note().parent, ignore_cleanup_errors=True) as work:
        try:
            if given:
                with zipfile.ZipFile(given) as z:
                    data = z.read("templates/" + name)
            else:
                packed = fetch(Path(work) / "part", PARTS_FILE, round(size / 1e6), LINE.replace("--godot", "--program " + kind), (first, first + size - 1))
                data = zlib.decompress(packed.read_bytes(), -15)
        except (zlib.error, zipfile.BadZipFile, KeyError):
            data = b""
        if hashlib.sha512(data).hexdigest() != digest:
            raise Stop("what came is not the whole %s that Godot's makers published, so it was not kept. Most often the download broke off: "
                       "fetch it once more." % name)
        (Path(work) / name).write_bytes(data)
        (Path(work) / name).chmod(0o755)
        os.replace(Path(work) / name, to)
    print("It is the part that Godot's makers published: %s" % to, flush=True)


def fetch(there, name, megabytes, line, piece=()):
    """Bring a file from the page of Godot's makers, or a piece of it: (its first byte, its last)."""
    address = PAGE + name
    print("Fetching %s%s, %d MB. This can take some minutes." % ("a piece of " if piece else "", address, megabytes), flush=True)
    try:
        asked = urllib.request.Request(address, headers={"Range": "bytes=%d-%d" % piece} if piece else {})
        with urllib.request.urlopen(asked, timeout=60) as answer, open(there, "wb") as out:
            if piece and answer.status != 206:
                raise OSError("the whole file came, and not the piece")
            shutil.copyfileobj(answer, out, 1 << 20)
            if getattr(answer, "length", 0):  # what has not come: Python itself says nothing about it
                raise OSError("it broke off half way")
    except (OSError, http.client.HTTPException) as e:  # URLError is an OSError
        # The Python from python.org knows no certificates on a Mac until a script beside it was run. curl does. The sum proves the
        # file, whoever has brought it.
        curl = shutil.which("curl")
        # A server may send the whole archive all the same. Then curl stops.
        only = ["-r", "%d-%d" % piece, "--max-filesize", str(piece[1] - piece[0] + 1)] if piece else []
        if not curl or subprocess.run([curl, "-fsSL", "--connect-timeout", "60", "--max-time", "1800", *only, "-o", there, address],
                                      stdin=subprocess.DEVNULL, capture_output=True).returncode:
            raise Stop("it did not come (%s). A browser can fetch it too: %s . Then: %s <that file>" % (e, address, line))
    return there


def unpack(zipped, to):
    """What lies there was left half done, or is the wrong one: no tool looks there before .studio/godot.txt says so. So that note goes
    first, or it would name a Godot that is half unpacked when this is cut off."""
    try:
        with open(zipped, "rb") as f:
            if hashlib.file_digest(f, "sha512").hexdigest() != HERE[3]:
                raise Stop("%s is not the whole %s that Godot's makers published, so it was not unpacked. Most often the download broke off: "
                           "fetch it once more." % (zipped, HERE[0]))
        print("It is the file that Godot's makers published. Unpacking it.", flush=True)
        fc.godot_note().unlink(missing_ok=True)
        shutil.rmtree(to, ignore_errors=True)
        with zipfile.ZipFile(zipped) as z:
            z.extractall(to)
        (to / HERE[1]).chmod(0o755)  # zipfile does not say who may start it
    except OSError as e:
        raise Stop("it could not be unpacked (%s)" % e)


def tell():
    """Print what is there and what is not, and how to go on. Returns the exit code."""
    print("What the studio in %s needs of this computer:" % ROOT)
    missing = 0
    for there, what, more in look():
        missing += there is False
        print("  %-8s %s" % ({True: "there", False: "MISSING", None: "?"}[there], what))
        for line in more:
            print("             " + line)
    print()
    if missing:
        print("NOT READY: %d missing. An agent asks the person before it installs a program. Then run this again: it says READY when all is there.\n"
              "What was open before a program was installed may not find it. %s" % (missing, ANEW))
        return 1
    print("READY. What comes next:")
    print("  python tools/checks.py templates/godot-game --godot")
    print("      proves that the small Pong works here, as which every game begins. The first time .NET fetches 27 MB for it: give it")
    print("      ten minutes. The last line has to be RESULT: PASS.")
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        print("  python tools/godot_run.py picture templates/godot-game .studio/pong.png --ticks 200")
        print("      A computer in the cloud has no screen. Show the person this picture. To play they need a computer of their own.")
    else:
        print("  python tools/godot_run.py play templates/godot-game")
        print("      opens it in a window, until somebody closes that. W and S or the arrow keys move the left paddle.")
        print("      An agent starts it in the background.")
    begin = ("/new-game with a name, and what the game is" if os.environ.get("CLAUDE_CODE_REMOTE") == "true" else
             "/run-studio in the mode Auto: the page opens, and there the person says what the first game is")
    if os.environ.get("CLAUDECODE") and not fc.guards_seen():
        print("  %s." % begin)
        return 0
    print("  Then the first game. An agent stops here and tells the person how to go on: the guards that hold every agent to the rules")
    print("  run only in a session that was started in this folder or was brought here, and without them no game is made.")
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        print("      in the cloud: a new session with this one repository and no other")
    else:
        # /cd wants the whole path, for the agent may have gone somewhere else meanwhile. It takes one with blanks as it is
        print("      in a terminal: %s" % ("type this into Claude Code, and the conversation goes on here:   /cd %s" % ROOT if os.environ.get("CLAUDECODE")
                                          else "cd %s     and then: claude" % fc.typed(ROOT, fc.TOOLS_DIR)))
        print("      in the app: a new session, Open a folder, this folder, to run on Local, with Worktree off")
    print("      and there: %s" % begin)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="What does the studio need of this computer, and what is missing?")
    ap.add_argument("--godot", nargs="?", const="", metavar="FILE",
                    help="fetch Godot %s when it is missing, or take this .zip or this program" % GODOT)
    ap.add_argument("--program", nargs="+", metavar=("KIND", "FILE"), help="fetch what a program for windows, mac or linux needs (tools/program.py)")
    a = ap.parse_args(argv)
    if a.program:
        if a.program[0] not in PARTS or len(a.program) > 2:
            ap.error("--program takes one of %s, and behind it the file when it is here already" % ", ".join(PARTS))
        try:
            get_part(a.program[0], "".join(a.program[1:]))
        except (Stop, OSError) as e:
            print("PROBLEM: %s" % e, file=sys.stderr)
            return 1
        return 0
    if a.godot is not None:
        try:
            get_godot(a.godot)
            name_for_git()
        except (Stop, godot_run.Problem, OSError) as e:
            print("PROBLEM: %s" % e, file=sys.stderr)
            return 1
    return tell()


if __name__ == "__main__":
    sys.exit(main())
