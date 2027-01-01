#!/usr/bin/env python3
"""Open the finished program of a game in its window, as whoever was given it does, press a key in it, take pictures of the screen and
close it again. For GitHub's machines (.github/workflows/tests.yml): a real Windows and a real Mac. What the pictures show somebody has
to look at; what this says by itself is that the program opens a window, is still there after the keys, and on Windows ends well when its window
is closed. On a Mac the pictures leave the window out (see mac_window), so there the size of it is all that is known.

Usage: python tests/seen_program.py <folder for the pictures>     (after: python tools/program.py make templates/godot-game)
On Linux it needs a screen: xvfb-run python tests/seen_program.py <folder>
"""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import factory_common as fc  # noqa: E402
import godot_run  # noqa: E402
import program  # noqa: E402

OPENS, DRAWS = 90, 10  # seconds: until the window is there, and until the game has drawn in it
CLOSES = 20
UP = (0x57, 0x11)  # the key W, as Windows numbers it and as the keyboard does: Godot reads the place of a key
WINDOWS_PICTURE = (
    "Add-Type -AssemblyName System.Windows.Forms, System.Drawing; $all = [System.Windows.Forms.SystemInformation]::VirtualScreen; "
    "$seen = New-Object System.Drawing.Bitmap $all.Width, $all.Height; "
    "[System.Drawing.Graphics]::FromImage($seen).CopyFromScreen($all.Location, [System.Drawing.Point]::Empty, $all.Size); "
    "$seen.Save($env:SEEN_TO)")
MAC_WINDOWS = ("ObjC.import('CoreGraphics'); JSON.stringify(ObjC.deepUnwrap(ObjC.castRefToObject("
               "$.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly, 0))))")


def picture(to):
    """What the whole screen shows, as a file."""
    if os.name == "nt":
        command, also = ["powershell", "-NoProfile", "-Command", WINDOWS_PICTURE], {"SEEN_TO": str(to)}
    elif sys.platform == "darwin":
        command, also = ["sh", "-c", 'screencapture -x "$0" && sips -Z 1000 "$0" > /dev/null', str(to)], {}  # a big screen: as wide as on Windows
    else:
        command, also = ["import", "-window", "root", str(to)], {}
    subprocess.run(command, check=True, timeout=60, env=dict(os.environ, **also))


def its_window(pid):
    """Windows: the window of this program that can be seen, or None."""
    user32, found = ctypes.WinDLL("user32"), []
    user32.GetWindowThreadProcessId.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
    user32.IsWindowVisible.argtypes = (ctypes.c_void_p,)

    @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
    def each(window, _):
        of = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(window, ctypes.byref(of))
        if of.value == pid and user32.IsWindowVisible(window):
            found.append(window)
        return 1
    user32.EnumWindows(each, None)
    return found[0] if found else None


def mac_window(pid):
    """A Mac: how big the window of this program on the screen is, or None. Whose windows there are and how big a Mac tells everybody. What is in
    them it shows only to a program that has been allowed to see it, and leaves them out of a picture of the screen."""
    told = subprocess.run(["osascript", "-l", "JavaScript", "-e", MAC_WINDOWS], capture_output=True, text=True, timeout=60)
    try:
        all_of_them = json.loads(told.stdout)
    except ValueError:
        raise SystemExit("The Mac did not say which windows there are: " + (told.stderr or told.stdout)[:600]) from None
    sizes = [(one["kCGWindowBounds"]["Width"], one["kCGWindowBounds"]["Height"]) for one in all_of_them if one.get("kCGWindowOwnerPID") == pid]
    return max(sizes, default=None)


def hold_key(window, seconds):
    """Windows: bring the window to the front and hold the key W in it."""
    user32 = ctypes.WinDLL("user32")
    user32.SetForegroundWindow.argtypes = (ctypes.c_void_p,)
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    user32.SetForegroundWindow(window)
    time.sleep(0.5)
    print("its window is in front:", user32.GetForegroundWindow() == window)
    user32.keybd_event(*UP, 0, 0)
    time.sleep(seconds)
    user32.keybd_event(*UP, 2, 0)


def main(to):
    to.mkdir(parents=True, exist_ok=True)
    made = sorted((fc.studio_root() / "programs").glob(f"*-{program.HERE}.zip"), key=lambda path: path.stat().st_mtime)
    if not made:
        raise SystemExit("There is no program for this computer. Make one first: python tools/program.py make templates/godot-game")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work:
        work = Path(work)
        home = work / "home"
        home.mkdir()
        program._unpack(made[-1], work / "unpacked")
        found = list((work / "unpacked").glob("*/*.app/Contents/MacOS/*" if program.HERE == "mac" else "*/*" + program.KINDS[program.HERE][2]))
        log = work / "program.log"
        begun = time.monotonic()
        its = subprocess.Popen([str(found[0]), "--log-file", str(log)], cwd=str(found[0].parent), env=dict(os.environ, **dict.fromkeys(godot_run.PERSONS, str(home))))
        try:
            window = None
            look = its_window if os.name == "nt" else mac_window if program.HERE == "mac" else None
            while look and window is None and its.poll() is None and time.monotonic() - begun < OPENS:
                time.sleep(0.2)
                window = look(its.pid)
            took = time.monotonic() - begun
            time.sleep(DRAWS)
            if its.poll() is not None or look and window is None:
                raise SystemExit(f"The program ended by itself, with {its.returncode}." if its.poll() is not None else "It showed no window.")
            if window:
                print(f"Its window was there after {took:.1f} seconds.", "" if os.name == "nt" else "%d x %d" % window)
            picture(to / "program-1.png")
            if os.name == "nt":
                hold_key(window, 0.7)
            time.sleep(0.5)
            picture(to / "program-2.png")
            if its.poll() is not None:
                raise SystemExit(f"The program ended by itself, with {its.returncode}.")
            if os.name == "nt":
                ctypes.WinDLL("user32").PostMessageW(ctypes.c_void_p(window), 0x10, None, None)  # as a click on the cross does
            else:
                its.terminate()
            code = its.wait(CLOSES)
            if os.name == "nt":
                print("Its window was closed, and it ended with", code)
                if code or not program.SIGN.search(log.read_text(encoding="utf-8", errors="replace")):
                    raise SystemExit("A game that is closed ends with 0, and has said before that it plays.")
        finally:
            if its.poll() is None:
                its.kill()
                its.wait()
            print("What it said:\n" + (log.read_text(encoding="utf-8", errors="replace") if log.is_file() else "(nothing)"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]).resolve())
