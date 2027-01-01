"""Why two looks in three dimensions ran at one picture a second on GitHub's Mac: a trial for .github/workflows/looks.yml alone. It goes when that is known.

  python .github/looks/slow.py [seconds [which ...]]      which: "water", or "water apart", or "water " for how it is

Each part of it is a start of its own of the studio's own example, in a view of 1920 x 1080, for twenty seconds behind the first picture: as it is, without what the style lays over the
finished picture, with nothing shown in the window, and once more when everything is made ready. Slow in all of them for good: it is the look. Slow only at first:
the card makes ready what it needs. Slow only where the window shows something: it is the window, and the number says nothing about the look. The last one puts the
window away for the first half of the time: does Godot draw nothing then, as its code says for a Mac? So it would be for a person whose browser lies over it.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import godot_run  # noqa: E402
import pulse  # noqa: E402
import styles  # noqa: E402

HOW = {"": "as it is", "again": "as it is, a second time", "bare": "without what it lays over the finished picture", "apart": "with nothing shown in the window",
       "hidden": "its window put away for the first half of the time"}
TRIALS = [(style, how) for style in ("water", "pixel") for how in ("", "again", "bare", "apart")] + [("toy", ""), ("toy", "hidden")]
KINDS = "what is flat", "a mesh", "a surface", "a picture", "its own case"  # Godot's five counters: why something had to be made ready


def cold(home):
    """Nothing is made ready from an earlier start: neither by Godot nor by the Mac, which keeps its own beside that of each program. Only on a machine of GitHub's."""
    shutil.rmtree(home, ignore_errors=True)
    if sys.platform == "darwin" and os.environ.get("GITHUB_ACTIONS"):
        kept = subprocess.run(["getconf", "DARWIN_USER_CACHE_DIR"], capture_output=True, text=True).stdout.strip()
        gone = [folder for folder in Path(kept).glob("*odot*") if folder.is_dir()] if kept else []
        for folder in gone:
            shutil.rmtree(folder, ignore_errors=True)
        return [folder.name for folder in gone]
    return []


def trial(godot, place, style, how, seconds):
    gone = [] if how == "again" else cold(place / "home")
    (place / "STYLE.txt").write_text(styles.says(style), encoding="utf-8", newline="\n")
    clocks, its = [], {}

    def watch(line):
        if line.startswith("@ begins") or line.startswith("@ slow "):
            clocks.append(pulse._clock())
        if line.startswith("@ slow "):
            its.update(json.loads(line[7:]))
            return 20  # seconds to close
        return None
    ran = godot_run.run([*godot_run._screen(), godot, "--path", place / "game", "--audio-driver", "Dummy", "--disable-vsync", "--resolution", "320x180", "--fixed-fps", "60",
                         "--script", "res://Assets/Game/StudioSlow.cs", "--", place / "STYLE.txt", seconds, how or "whole"],
                        place / "game", 600, watch=watch, quiet=300, also=godot_run._apart(place / "home"))
    print("\n%s, %s%s" % (styles.styles()[style]["name"], HOW[how], "  (thrown away before: %s)" % ", ".join(gone) if gone else ""))
    if not its:
        print("  it did not come to its end: %s" % (ran.out + ran.err)[-1500:])
        return
    print("  the first picture took %s seconds. Behind it:" % its["first"])
    print("  pictures in each second        %s" % " ".join("%3d" % one for one in its["drawn"]))
    if its["turns"] != its["drawn"]:
        print("  turns of Godot's loop in each  %s" % " ".join("%3d" % one for one in its["turns"]))
    if not all(its["seen"]):
        print("  the window counts as seen      %s" % " ".join("%3s" % ("yes" if one else "no") for one in its["seen"]))
    print("  made ready anew in each        %s" % " ".join("%3d" % one for one in its["news"]))
    if any(its["behind"]):
        print("  and that still went on         %s" % " ".join("%3s" % ("yes" if one else "no") for one in its["behind"]))
    print("  made ready before the first picture, with it and until the end: %s" % ", ".join("%s %s, %s, %s" % told for told in zip(KINDS, its["before"], its["then"], its["after"])))
    print("  the longest of these pictures took %s seconds, %s of them in drawing. Drawn by %s: %s, three dimensions at %s of it, edges %s, the window %s" % (
        its["longest"], its["within"], its["card"], " x ".join(map(str, its["view"])), its["scale"], its["edges"], " x ".join(map(str, its["window"]))))
    print("  who worked meanwhile: %s" % pulse.busiest(*clocks[:2], most=6), flush=True)


def main():
    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    only = sys.argv[2:]
    godot = godot_run.binary()
    with tempfile.TemporaryDirectory(prefix="studio-slow-", ignore_cleanup_errors=True) as work:
        place = Path(work)
        styles._lay(place / "game", (styles.SAMPLE / "Scene.cs").read_bytes())
        shutil.copyfile(Path(__file__).with_name("Slow.cs"), place / "game/Assets/Game/StudioSlow.cs")
        godot_run._must(godot_run.build(place / "game"))
        for style, how in TRIALS:
            if not only or "%s %s" % (style, how) in only or style in only:
                trial(godot, place, style, how, seconds)


if __name__ == "__main__":
    main()
