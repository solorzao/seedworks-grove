#!/usr/bin/env python3
"""The album of a game: one picture for each piece that went into it, so that the person sees how it has grown.

Controls: none of its own. Principle: P5 (everything leaves evidence).

Nobody calls this by hand. tools/worktree.py keeps a picture when a ticket lands, and that of a sketch when its copy is taken away, and the
dashboard shows them (tools/studio_view.py). They lie in .studio/album of the game, which is not in git:

  T-0002.webp                    the picture that was made of the game in the ticket's copy, as old as that one
  T-0002.film-100-10-10.webp     its film: how many moments, how many beside each other, how many go by in a second (godot_run.py, FILM)

Godot writes a small copy of every picture that it makes for the dashboard (look.webp, film.webp), and this takes that one. A picture from before
that, or from another computer, is taken as it is. Nothing larger than MOST comes in here. What is missing is missing: a piece without a picture
is not in the album, and a picture without a film stands still. Nothing here ever fails for whoever calls it.
"""
import contextlib
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import godot_run  # noqa: E402
import records  # noqa: E402

ALBUM = ".studio/album"
BEFORE = "before"  # in the place of a ticket: how an older game looked when its album began
MOST = 800_000  # bytes of one file. One picture came to 35 KB, and a film with much falling snow to 578
_NAME = re.compile(r"(T-[0-9]+|before)(?:\.film-([1-9]\d{0,3})-([1-9]\d?)-([1-9]\d?))?\.(?:webp|png)")


def _whole(file):
    """Is this a picture to its last byte? The page would show the half of one for good."""
    raw = file.read_bytes()
    return raw.startswith(b"RIFF") and raw[8:12] == b"WEBP" and len(raw) >= 8 + int.from_bytes(raw[4:8], "little") or godot_run.whole(file)


def _small(picture):
    """The small copy of a picture, when it shows the same moment, or the picture itself. None when there is no whole one, or it is too large."""
    made = picture.stat().st_mtime_ns
    for file in (picture.with_suffix(".webp"), picture):
        if file.is_file() and not file.is_symlink() and file.stat().st_mtime_ns == made and file.stat().st_size <= MOST and _whole(file):
            return file
    return None


def _lay(file, album, name):
    new = album / (name + ".new")
    shutil.copy2(file, new)  # with its time
    records._past_a_meeting(lambda: os.replace(new, album / (name + file.suffix)))


def keep(game_dir, tid, shown, before=False):
    """Put the picture of the game in the folder `shown`, and its film, into the album of `game_dir` as that of the ticket. Says whether one
    is there now. before: pieces went into the game already. When it has no album then, the picture that it has now comes in first."""
    with contextlib.suppress(OSError, RuntimeError):  # RuntimeError: links in a circle, in an older Python
        look, film = (Path(shown) / name for name in (godot_run.LOOK, godot_run.FILM))
        album = Path(game_dir).resolve() / ALBUM
        if album.resolve() != album:  # a link: what lies there is not ours
            return False
        if before and not album.exists():
            keep(game_dir, BEFORE, game_dir)
        picture = None if look.is_symlink() or not look.is_file() else _small(look)
        if not picture:
            return False
        album.mkdir(parents=True, exist_ok=True)
        for old in [file for file in album.iterdir() if file.name.startswith(tid + ".")]:
            records._past_a_meeting(old.unlink)  # the page may be reading it
        moves = godot_run.film_in(film) if film.is_file() and not film.is_symlink() else None
        reel = moves and _small(film)
        if reel:
            _lay(reel, album, "%s.film-%d-%d-%d" % (tid, moves["moments"], moves["across"], moves["rate"]))
        _lay(picture, album, tid)
        return True
    return False


def of(game_dir):
    """{ticket: {"file", "film": the file of its film or None, "moves": {"moments", "across", "rate"} or None}} of what lies in the album."""
    found, films = {}, {}
    with contextlib.suppress(OSError):
        for file in (Path(game_dir).resolve() / ALBUM).iterdir():
            name = _NAME.fullmatch(file.name)
            if name and file.is_file() and not file.is_symlink() and file.resolve() == file:
                if name[2]:
                    films[name[1]] = {"film": file, "moves": dict(zip(("moments", "across", "rate"), map(int, name.groups()[1:])))}
                else:
                    found[name[1]] = {"file": file, "film": None, "moves": None}
    return {tid: {**one, **films.get(tid, {})} for tid, one in found.items()}


def same(game_dir, tid):
    """Does the picture that the game has now show the very same as that of this piece?"""
    with contextlib.suppress(OSError, KeyError):
        look = Path(game_dir) / godot_run.LOOK
        now, its = None if look.is_symlink() else _small(look), of(game_dir)[tid]["file"]
        return bool(now) and now.stat().st_size == its.stat().st_size and now.read_bytes() == its.read_bytes()
    return False
