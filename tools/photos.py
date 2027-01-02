#!/usr/bin/env python3
"""Photographs of real rock, bark, planks, roofs and ground for the looks that go as far as they can: fetched once, and only when the person wants it.

Controls: C19 (human gates: only the person's click lets the studio fetch anything), C7 (what came is looked at before it counts).
Principles: P6 (the person decides), P3 (enforce, don't ask).

  python tools/photos.py show                     whether they are switched on, and what lies here. All that an agent needs
  python tools/photos.py lay <game> [rock bark]   puts them into a game, or a copy of one. From what lies here, and never from the Internet
  python tools/photos.py fetch                    fetches what is missing. The switch on the page starts it, and it does nothing while that is off
  python tools/photos.py drop                     takes away what was fetched, once the switch is off. Games keep what they have

They come from the free library Poly Haven, whose pictures belong to everybody (CC0). catalog/photos.json says which: for each material of the
kit one photograph, and others that stand in for it when it is gone, each with the metres that it shows, and how strongly it counts against the game's own
colour. Nothing else is ever asked for: only the two addresses of that table, only https, and no redirect is followed. What is sent is the name
of the program and that of the photograph. Where Python does not know who vouches for the answer, the computer's own curl asks in the same way.

.studio/photos/ holds them once for the whole studio, and git leaves it out:
  <material>/colour.jpg, normal.jpg, arm.jpg, height.jpg   there is such a folder only when all came whole: by size, by sum, and by how they begin. A few
                photographs have no height
  photos.json   "materials": {name: its id, name, authors, metres, when it came ("at"), and the bytes of its "files"}, "missing": {name: why, in a sentence},
                "asked" and "ended" (when it was last begun, and when that came to its end), "why" (what stopped it, in a sentence, or ""), "left" (how
                many could not be deleted, for another program had something of them open)
.studio/photos.lock is there while they are fetched or taken away, and .studio/photos.txt has what was said of that.
In a game they lie in Assets/Photos/, with PHOTOS.txt: a line for each material, `rock: rock_face_03, 2.7 m, 0.5`, its id, its metres, and how much its light
and dark and its colour count. They belong to the game and are kept with it, so a finished program has them, and nothing breaks when the library is gone one day.

Whether the person wants them stands in the kept log as `photos.set` with `on` (tools/running.py). The tests give another address, and only this computer can
be one: STUDIO_PHOTOS_FROM=http://127.0.0.1:<port>.

Python stdlib only.
"""
import argparse
import contextlib
import datetime
import errno
import hashlib
import http.client
import json
import os
import queue
import re
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402  (it also takes the `--as <role>` that a hook puts into an agent's command)
import records  # noqa: E402
import running  # noqa: E402

CATALOG = Path(__file__).resolve().parent.parent / "catalog/photos.json"
FILE, SAID = "photos.json", "photos.txt"
IN_A_GAME, LIST = "Assets/Photos", "PHOTOS.txt"
FILES, MAY_LACK = ("colour.jpg", "normal.jpg", "arm.jpg", "height.jpg"), ("height.jpg",)  # the kit does without the last one
AT_ONCE = 3  # requests at the same time, and no more
# Seconds: without a sign of an answer; for one file; before it is tried the second and last time; the longest that the service may ask us to wait for that; for all
# of them together; to wait for another fetch to let go; and in which a program begins on a busy computer
WAITS, ONE, PAUSE, LONGEST_PAUSE, ALL, TURN, BEGINS = 30, 300, 3, 60, 3600, 30, 60
HELD = 20  # seconds, until another program lets go of a file. One that looks for viruses opens what was just written, and Windows renames and deletes nothing that is open
GIVES_UP = 3  # photographs in a row without an answer: then nobody is there, and nobody is asked any more
AN_ANSWER = 1 << 20  # bytes of what the service says about a photograph: about 30,000
_ID, _MD5, _PATH = re.compile(r"[A-Za-z0-9_-]{1,80}"), re.compile(r"[0-9a-f]{32}"), re.compile(r"[A-Za-z0-9._/-]{1,300}")
_TEST = re.compile(r"http://127\.0\.0\.1:[0-9]{1,5}")
OFF = "the photographs are switched off. The person switches them on, on the studio's page under \"How the studio works with you\""


class Refused(Exception):
    """It is not done, and why: a sentence."""


class Silent(Exception):
    """No answer, or one that broke off. Another photograph would not come either. after: the seconds that the service asks for."""
    after = None


class Wrong(Exception):
    """What was said or sent is not what was asked for: another photograph takes its place."""


class Held(Exception):
    """It came, and cannot be put into its place, for another program has something of it open and does not let go. The others go on."""


class Stopped(Exception):
    """Nothing more can come: no room, or the person has switched it off. Its words say why, and are empty when they know."""


# ---------------------------------------------------------------- what there is

def table():
    """What catalog/photos.json says."""
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def store():
    return running.home() / "photos"


def _notes():
    """What photos.json in the store says, in its own shape whatever stands there."""
    its = records.read_json(store() / FILE)[0]
    its = its if isinstance(its, dict) else {}
    def words(key):
        return its[key] if isinstance(its.get(key), str) else ""
    def each(key, kind):
        return {name: one for name, one in its[key].items() if isinstance(one, kind)} if isinstance(its.get(key), dict) else {}
    return {"asked": words("asked"), "ended": words("ended"), "why": words("why"), "materials": each("materials", dict), "missing": each("missing", str),
            "left": its["left"] if type(its.get("left")) is int else 0}


def _write(notes):
    store().mkdir(parents=True, exist_ok=True)
    records.write_atomic(store() / FILE, (json.dumps(notes, indent=1, ensure_ascii=False) + "\n").encode("utf-8"), own_temp=True)


def _patiently(action):
    """Run action(); while it is refused because another program has the file open, again for as long as HELD."""
    until = time.monotonic() + HELD
    while True:
        try:
            return action()
        except PermissionError:
            if time.monotonic() > until:
                raise
        time.sleep(0.2)


def _whole(name, its):
    """Do the files of this material lie here as they came, and is it known what they are?"""
    try:
        return its["metres"] > 0 and all(isinstance(its[key], str) for key in ("id", "name")) and all(
            its["files"][one] == (store() / name / one).stat().st_size > 0 for one in FILES if one in its["files"] or one not in MAY_LACK)
    except (OSError, KeyError, TypeError):
        return False


def _size(its):
    return sum(size for one, size in its["files"].items() if one in FILES)


def there(notes=None):
    """{material: what photos.json says of it} of those that lie here whole, in the order of the table."""
    its = (notes or _notes())["materials"]
    return {name: its[name] for name in table()["materials"] if name in its and _whole(name, its[name])}


def at_work():
    """Does a program fetch them just now? The system frees what it holds when it ends, however it ends."""
    try:
        with records.locked(store(), 0.05):
            return False
    except records.Busy:
        return store().parent.is_dir()


def state(events=None):
    """How it stands, for the page: on; fetches (somebody is at it); there, of; mb (what lies here), about (what all of it is); why (what stopped the fetch
    before its end, or how many did not come, in a sentence, or ""); missing (the materials that the library does not give just now); left (how many are here
    still although it is off, for another program had them open when they were deleted)."""
    on, notes, its = running.photos(events), _notes(), table()
    have, of = there(notes), len(its["materials"])
    begun = running.age(notes["asked"]) < BEGINS and not notes["ended"]
    fetches = on and len(have) < of and (begun or at_work())
    missing = [name for name in notes["missing"] if name not in have]
    ended = notes["why"] or ("%d of them cannot be had just now." % len(missing) if missing else "")
    return {"on": on, "fetches": fetches, "there": len(have), "of": of, "mb": round(sum(map(_size, have.values())) / 1e6), "about": its["mb"],
            "why": "" if fetches or not on or len(have) == of else ended if notes["ended"] else CUT if notes["asked"] else "",
            "missing": missing, "left": _left() if notes["left"] and not on else 0}


def _left():
    """Of how many something lies here, whatever photos.json says."""
    return sum(bool(files) for folder, _, files in os.walk(store()) if Path(folder) != store())


CUT = "It was cut off."


# ---------------------------------------------------------------- the library, and nobody else

def _from():
    """(where it is asked, where its files lie): the two addresses of the table, or this computer itself in a test."""
    test, its = os.environ.get("STUDIO_PHOTOS_FROM") or "", table()["from"]
    if test and not _TEST.fullmatch(test):
        raise Refused("STUDIO_PHOTOS_FROM is for the studio's own tests, and can only be http://127.0.0.1:<port>")
    return (test, test) if test else (its["asks"], its["files"])


class _Stays(urllib.request.HTTPRedirectHandler):
    """No redirect is followed: the service itself names the address of each file, and it has to be one of the two."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        fp.close()
        raise Wrong("it sends to another address")


def _trusts():
    """Whom this computer trusts. The Python from python.org knows no certificates on a Mac until a script beside it was run, but the system has its own."""
    its = "/etc/ssl/cert.pem"
    try:
        context = ssl.create_default_context()
    except ssl.SSLError:  # one certificate in the store of Windows is broken, and Python 3.11 and 3.12 read none then. Who knows nobody asks curl
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if not context.cert_store_stats()["x509_ca"] and os.path.isfile(its):
        with contextlib.suppress(OSError):
            context.load_verify_locations(its)
    return context


def _opener():
    """Goes through the proxy that this computer names, as a browser does. For a test there is none."""
    test = _from()[0].startswith("http:")
    return urllib.request.build_opener(_Stays, urllib.request.ProxyHandler({} if test else None), urllib.request.HTTPSHandler(context=_trusts()))


def _no(code, after=""):
    """What an answer means that brings nothing. after: the seconds that the service asks for."""
    if code == 429 or code >= 500:
        silent = Silent("it answers with an error (%d)" % code)
        silent.after = min(int(after), LONGEST_PAUSE) if after.isdigit() else None
        return silent
    return Wrong("it sends to another address" if 300 <= code < 400 else "it is not there any more (%d)" % code)


def _curl():
    """The system's own first. One that another program has brought along, such as Git on Windows, knows only its own list of whom to trust."""
    its = Path(os.environ.get("SystemRoot", "C:/Windows"), "System32/curl.exe") if os.name == "nt" else Path("/usr/bin/curl")
    return str(its) if its.is_file() else shutil.which("curl") or "curl"


def _by_curl(address, most):
    """As `_bytes_of`, by the computer's own curl. A program that looks for viruses and some firms look into https and sign it themselves: the system knows them and
    Python does not, and curl asks the system. It checks no less than Python, goes through the same proxy, reads no settings of its own (-q), and follows no redirect."""
    way, nobody = urllib.request.getproxies().get("https"), Stopped("This computer cannot tell whether it is really %s that answers." % table()["from"]["site"])
    # Windows also asks whether a certificate was taken back. Whoever signs it on this computer has no list of that, and a list that is not there is no reason to refuse
    asks = [_curl(), "-q", "-fsS", "--proto", "=https", *(["--ssl-revoke-best-effort"] if os.name == "nt" else []), "--connect-timeout", str(WAITS),
            "--speed-time", str(WAITS), "--max-time", str(ONE), "--max-filesize", str(most), "-A", table()["program"], "-w", "%{http_code}", address]
    try:
        ran = subprocess.Popen(asks, env={**os.environ, **({"https_proxy": way} if way else {})}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:  # there is none
        raise nobody from None
    with ran:
        got = ran.stdout.read(most + 4)  # the three digits of the answer stand behind it
        if len(got) > most + 3:
            ran.kill()
            raise Wrong("it is larger than it may be")
        said = ran.stderr.read()
    got, code = got[:-3], int(got[-3:]) if got[-3:].isdigit() else 0
    if ran.returncode in (2, 35, 51, 60, 77):  # curl does not know them either, or it is so old that it does not know what it is asked
        raise nobody
    if code >= 300:
        raise _no(code)
    if ran.returncode == 63:
        raise Wrong("it is far larger than it may be")
    if ran.returncode:
        raise Silent("it does not answer (%s)" % records.one_line(said.decode("utf-8", "replace"))[:200])
    return got


def _bytes_of(opener, address, most):
    """What lies at an address of the library, at most so many bytes. Raises Silent or Wrong."""
    until, got = time.monotonic() + ONE, bytearray()
    try:
        with opener.open(urllib.request.Request(address, headers={"User-Agent": table()["program"]}), timeout=WAITS) as answer:
            told = answer.headers.get("Content-Length") or ""
            if told.isdigit() and int(told) > most:
                raise Wrong("it is far larger than it may be")
            while True:
                piece = answer.read1(1 << 16)  # what is there by now: `read` would wait for all of it, however slowly it comes
                if not piece:
                    break
                got += piece
                if len(got) > most:
                    raise Wrong("it is larger than it may be")
                if time.monotonic() > until:
                    raise Silent("it took too long")
            if answer.length:
                raise Silent("it broke off half way")
    except urllib.error.HTTPError as e:
        with e:
            raise _no(e.code, (e.headers.get("Retry-After") or "").strip()) from None
    except (OSError, http.client.HTTPException) as e:  # URLError and a time that is over are an OSError
        if not isinstance(getattr(e, "reason", e), ssl.SSLCertVerificationError):
            raise Silent("it does not answer (%s)" % (getattr(e, "reason", None) or e or type(e).__name__)) from None
        got = None  # to try again would not help
    return bytes(got) if got is not None else _by_curl(address, most)


def _twice(what):
    """Do it, and once more after a pause when it came to nothing. A second no is believed."""
    try:
        return what()
    except (Silent, Damaged) as e:
        time.sleep(PAUSE if getattr(e, "after", None) is None else e.after)
        return what()


class Damaged(Wrong):
    """It came, and is not what the service itself says that it is."""


def _asked(opener, what, name):
    """What the service says of a photograph: `files` or `info`."""
    data = _twice(lambda: _bytes_of(opener, "%s/%s/%s" % (_from()[0], what, name), AN_ANSWER))
    try:
        its = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        its = None
    if not isinstance(its, dict):
        raise Wrong("what is said of it cannot be read")
    return its


def _parts(opener, name):
    """{colour.jpg: (address, size, sum)} of a photograph. Raises Wrong when one that the kit needs is not there, or lies anywhere else."""
    its, found, at, most = _asked(opener, "files", name), {}, table(), table()["most"]["one"]
    for file in FILES:
        one = its
        for key in (at["maps"][file[:-4]], at["size"], "jpg"):
            one = one.get(key) if isinstance(one, dict) else None
        if one is None and file in MAY_LACK:
            continue
        address, size, md5 = (one.get(key) for key in ("url", "size", "md5")) if isinstance(one, dict) else (None,) * 3
        base = _from()[1] + "/"
        if not isinstance(address, str) or not isinstance(md5, str) or not _MD5.fullmatch(md5) or type(size) is not int:
            raise Wrong("one of its pictures is not there")
        if not address.startswith(base) or not _PATH.fullmatch(address[len(base):]):
            raise Wrong("one of its pictures lies at another address")
        if not 0 < size <= most:
            raise Wrong("one of its pictures is larger than it may be")
        found[file] = address, size, md5
    return found


def _picture(opener, address, size, md5):
    data = _bytes_of(opener, address, size)
    if len(data) != size or hashlib.md5(data, usedforsecurity=False).hexdigest() != md5 or data[:3] != b"\xff\xd8\xff":
        raise Damaged("one of its pictures came damaged")
    return data


# ---------------------------------------------------------------- one fetch

class _Round:
    """What is missing, three at a time. Each has its folder under another name until all files of it are there."""

    def __init__(self, notes, left, say):
        self.notes, self.say, self.opener, self.gate = notes, say, _opener(), threading.Lock()
        self.left, self.over, self.silent, self.switch = queue.SimpleQueue(), None, 0, [None, True]
        self.bytes = sum(map(_size, there(notes).values()))
        for name in left:
            self.left.put(name)

    def goes_on(self):
        """Raises Stopped when nothing more is wanted. The log is read again only when something was written into it."""
        if self.over is None:
            with self.gate:
                try:
                    its = fc.events_path().stat()
                    mark = its.st_mtime_ns, its.st_size
                except OSError:
                    mark = None
                if mark != self.switch[0]:
                    self.switch = [mark, running.photos()]
                if not self.switch[1]:
                    self.over = ""
        if self.over is not None:
            raise Stopped(self.over)

    def stop(self, why):
        with self.gate:
            self.over = why if self.over is None else self.over

    def work(self):
        """One of the three. It ends when nothing is left, or nothing more can come."""
        try:
            while True:
                self.goes_on()
                name = self.left.get_nowait()
                try:
                    self.one(name)
                    self.silent = 0
                except Silent as e:
                    self.lost(name, str(e))
                    self.silent += 1
                    if self.silent >= GIVES_UP:
                        self.stop("%s does not answer." % table()["from"]["site"])
                except (Wrong, Held) as e:
                    self.lost(name, str(e))
        except queue.Empty:
            return
        except Stopped as e:
            self.stop(str(e))
        except OSError as e:  # of this computer: what the library does is never one here
            self.stop("There is no room left on this computer." if e.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", None))
                      else "They cannot be written on this computer: %s" % (e.strerror or e))

    def one(self, name):
        """The first photograph of this material that comes whole."""
        last = Wrong("there is none for it")
        for its, metres in table()["materials"][name]["ids"].items():
            try:
                return self.bring(name, its, metres)
            except Wrong as e:
                last = e
        raise last

    def bring(self, name, its, metres):
        parts = _parts(self.opener, its)
        size = sum(one[1] for one in parts.values())
        with self.gate:
            if self.bytes + size > table()["most"]["all"]:
                raise Wrong("it would be more than the studio fetches")
            self.bytes += size
        new = store() / (".new-%s-%d" % (name, time.time_ns()))  # of one that came to nothing something can lie here still, when another program has it open
        try:
            new.mkdir()
            for file, part in parts.items():
                self.goes_on()
                (new / file).write_bytes(_twice(lambda part=part: _picture(self.opener, *part)))
            try:
                about = _asked(self.opener, "info", its)
            except (Silent, Wrong):  # its name and who has made it. The photograph is as good without
                about = {}
            made, until = about.get("authors"), time.monotonic() + HELD
            what = {"id": its, "name": records.one_line(about.get("name") or its)[:80], "authors": [records.one_line(one)[:80] for one in made][:20] if isinstance(made, dict) else [],
                    "metres": metres, "at": fc._now(), "files": {file: part[1] for file, part in parts.items()}}
            while no := self.placed(name, new, what):
                if time.monotonic() > until:
                    raise Held("it cannot be put into its place (%s)" % no)
                time.sleep(0.2)
            self.say("%s: %s, %.1f MB" % (name, its, size / 1e6))
        except BaseException:
            shutil.rmtree(new, ignore_errors=True)
            with self.gate:
                self.bytes -= size
            raise

    def placed(self, name, new, what):
        """Its folder gets its name, and photos.json says what it is. Returns "", or why that is refused: on Windows while something in it is open. The others go on
        between two tries."""
        self.goes_on()
        with self.gate:
            if self.over is not None:
                raise Stopped(self.over)
            try:
                shutil.rmtree(store() / name, ignore_errors=True)
                os.replace(new, store() / name)
            except OSError as e:
                return e.strerror or str(e)
            self.notes["materials"][name] = what
            self.notes["missing"].pop(name, None)
            _patiently(lambda: _write(self.notes))
            return ""

    def lost(self, name, why):
        with self.gate:
            if self.over is None:
                self.notes["missing"][name] = why
                _patiently(lambda: _write(self.notes))
                self.say("PROBLEM: %s: %s" % (name, why))


def fetch(say=lambda line: print(line, flush=True)):
    """Fetch what the table names and does not lie here yet. Returns "" when all of it is there, else what is wrong, in a sentence. Raises Refused."""
    refused = fc.not_the_person("Fetching photographs from the Internet")
    if refused or not running.photos():
        raise Refused(refused or OFF)
    _from()
    store().mkdir(parents=True, exist_ok=True)
    try:
        with records.locked(store(), TURN):
            return _fetch(say) if running.photos() else ""
    except records.Busy as e:
        return "They are being fetched already." if at_work() else str(e)


def _fetch(say):
    notes = _notes()
    notes["materials"], notes["missing"] = there(notes), {}
    notes.update(asked=fc._now(), ended="", why="", left=0)
    _tidy()  # somebody has pulled the plug
    left, its = [name for name in table()["materials"] if name not in notes["materials"]], None
    _patiently(lambda: _write(notes))
    if left and shutil.disk_usage(store()).free < 2 * table()["most"]["all"]:
        notes["why"] = "There is not enough room left on this computer."
    elif left:
        its = _Round(notes, left, say)
        three = [threading.Thread(target=its.work, daemon=True) for _ in range(min(AT_ONCE, len(left)))]  # daemon: none of them keeps this program alive
        for one in three:
            one.start()
        until = time.monotonic() + ALL
        while any(one.is_alive() for one in three):
            try:
                its.goes_on()
            except Stopped:
                break
            if time.monotonic() > until:
                its.stop("It took too long.")
            time.sleep(0.1)
        its.stop("")
        for one in three:
            one.join(1)  # one that still waits for an answer then is left alone, and writes nothing any more
        _tidy()
        with its.gate:
            notes["why"] = its.over
    if its is None or running.photos():
        notes["ended"] = fc._now()
        _patiently(lambda: _write(notes))
    return notes["why"] or ("%d of them cannot be had just now: %s." % (len(notes["missing"]), ", ".join(notes["missing"])) if notes["missing"] else "")


def offer():
    """What was built already in a look that wears them: each such game has a small piece of work on the page now, and the person says yes or no to it (tools/older.py)."""
    import older
    import request_schema
    import ticket
    listed = fc.load_studio_json().get("projects")
    for one in listed if isinstance(listed, list) else ():
        game = fc.studio_root() / str(one.get("path")) if isinstance(one, dict) and one.get("path") else None
        if game and game.is_dir() and wanted_by(game):
            heads = [ticket.split_front_matter(text)[0] for text in request_schema.read_tickets(game).values() if isinstance(text, str)]
            if any(head.get("stage") == "done" and head.get("kind") not in older.NO_PIECE for head in heads) and older.WORN in older.to_offer(game):
                older.ask(game)


def _tidy():
    for half in store().glob(".new-*"):
        shutil.rmtree(half, ignore_errors=True)


def begin():
    """The person has switched them on, or asks once more: a program of its own fetches them, and the page looks how far it is. Returns why not, or None.
    One that is at it still, for they have switched off and on again in a moment, is waited for."""
    try:
        store().mkdir(parents=True, exist_ok=True)
        if not at_work():
            notes = _notes()
            notes.update(asked=fc._now(), ended="", why="")
            _write(notes)
        fc.on_its_own([Path(__file__).resolve(), "fetch"], store().parent / SAID)
    except OSError as e:
        return "they cannot be written on this computer: %s" % (e.strerror or e)


def end():
    """They have switched them off: what was fetched goes, as soon as nobody is at it any more. Returns why not, or None. Once more for what was left the last time."""
    try:
        notes = _notes()
        if notes["left"]:
            _write(dict(notes, left=0))  # the page says it again when it is so again
        fc.on_its_own([Path(__file__).resolve(), "drop"], store().parent / SAID)
    except OSError as e:
        return "what was fetched is still there: %s" % (e.strerror or e)


def drop():
    """Take away what was fetched. Returns "" when all of it is gone, else what is not, in a sentence: then the page says so, and has a button to try it again.
    Raises Refused."""
    refused = fc.not_the_person("Deleting the photographs that the studio has fetched")
    if refused:
        raise Refused(refused)
    if not store().is_dir():
        return ""
    try:
        with records.locked(store(), 2 * WAITS):
            if running.photos():
                raise Refused("they are switched on. The person switches them off on the studio's page, and then they go")
            until = time.monotonic() + HELD
            while True:
                shutil.rmtree(store(), ignore_errors=True)  # past whatever another program has open
                left = _left()
                if not left:
                    return ""
                if time.monotonic() > until:
                    break
                time.sleep(0.2)
            with contextlib.suppress(OSError):
                _patiently(lambda: _write({"left": left}))
            return "%d of them could not be deleted, because another program has something of them open" % left
    except records.Busy:
        raise Refused("they are being fetched just now")


# ---------------------------------------------------------------- in a game

LOOKS, KIT = ("real", "model"), "Assets/Game/Kit/Photos.cs"  # the looks that wear them, and what of the kit knows how
PROJECT, ORIGINS = "Game.csproj", "Assets/ORIGINS.txt"
BUILT_IN = ("    <EmbeddedResource Include=\"Assets/Photos/PHOTOS.txt\" LogicalName=\"Text/PHOTOS\" Condition=\"Exists('Assets/Photos/PHOTOS.txt')\" />\n"
            '    <EmbeddedResource Include="Assets/Photos/*/*.jpg" LogicalName="Photos/%(RecursiveDir)%(Filename)" />')  # as in templates/godot-game
_ASKS = re.compile(r"^\[photos\] ([a-z ]+?)\s*$", re.M)  # what the kit says while it draws: the newest line has all that its surfaces want


def wears(game_dir, style=None):
    """Shall this game, or this copy of one, have them in the look that it has, or in this one: does that wear them, does its kit know how, and are they
    switched on and here?"""
    import styles  # here, for that one knows this file
    return (style or styles.chosen(game_dir)) in LOOKS and (Path(game_dir) / KIT).is_file() and running.photos() and bool(there())


def wanted_by(game_dir):
    """Does this game look like that already, and has none of them? Its kit can be older."""
    import styles
    return styles.chosen(game_dir) in LOOKS and not _lines(Path(game_dir) / IN_A_GAME) and running.photos() and bool(there())


def lay(game_dir, only=None):
    """Put them into a game, or a copy of one: all that lie here, or of these names those that do. What the game has already stays. Returns the names of what
    it has then."""
    have, game, its = there(), Path(game_dir), table()
    to = game / IN_A_GAME
    lines = _lines(to)
    new = [name for name in have if name not in lines and (only is None or name in only)]
    for name in new:
        (to / name).mkdir(parents=True, exist_ok=True)
        for file in FILES:
            if file in have[name]["files"]:
                shutil.copyfile(store() / name / file, to / name / file)
            else:
                (to / name / file).unlink(missing_ok=True)
        lines[name] = "%s, %s m, %s" % (have[name]["id"], _plain(have[name]["metres"]), _plain(its["materials"][name]["counts"]))
    if new:
        (to / ".gdignore").touch()  # the program carries these files itself (Game.csproj), and Godot has nothing to import
        records.write_atomic(to / LIST, "".join("%s: %s\n" % one for one in lines.items()).encode("utf-8"))
        _told(game, "%s: photographs of real materials from %s, https://%s, CC0. %s in there names each" % (IN_A_GAME, its["from"]["name"], its["from"]["site"], LIST))
    return list(lines)


def _told(game, origin):
    """The project of a game that began before there were photographs builds them in now, and Assets/ORIGINS.txt says where they come from."""
    for file, known, new in ((PROJECT, IN_A_GAME + "/", "  <ItemGroup>\n%s\n  </ItemGroup>\n\n" % BUILT_IN), (ORIGINS, IN_A_GAME + ":", origin + "\n")):
        text = (game / file).read_bytes().decode("utf-8", "surrogateescape") if (game / file).is_file() else ""
        if known in text or not text and file == PROJECT:
            continue
        before, last, behind = text.rpartition("</Project>") if file == PROJECT else (text + "\n" * bool(text and not text.endswith("\n")), "", "")
        records.write_atomic(game / file, (before + new.replace("\n", "\r\n" if "\r\n" in text else "\n") + last + behind).encode("utf-8", "surrogateescape"))


def give(game_dir, names):
    """Put these into a game, as far as they lie here. Returns the names of those that are new there."""
    had = _lines(Path(game_dir) / IN_A_GAME)
    return [name for name in lay(game_dir, names) if name not in had] if names else []


def dress(copy, style=None):
    """Put all of them into a copy of a game that is thrown away again, for a picture in a look that wears them: then it says which ones its surfaces ask for. One that
    has some already is drawn with these, as the game is. Returns whether it got any."""
    return not _lines(Path(copy) / IN_A_GAME) and wears(copy, style) and bool(lay(copy))


def files_in(game_dir):
    """All that `lay` may have written in a game."""
    game = Path(game_dir)
    return [*sorted(path for path in (game / IN_A_GAME).rglob("*") if path.is_file()), game / ORIGINS, game / PROJECT]


def asked(said):
    """The names of what the surfaces want to wear, out of all that Godot has printed: "[photos] grass path rock". One more can be wanted later: then another line says all."""
    known = table()["materials"]
    return [name for name in (_ASKS.findall(said) or [""])[-1].split() if name in known]


def note(picture, names):
    """Keep beside a picture of a game in another look what its surfaces have asked for: .studio/styles/photos.json, {"scene-real": ["rock", "path"]}."""
    file = Path(picture).parent / FILE
    file.parent.mkdir(parents=True, exist_ok=True)
    with records.locked(file):
        its = records.read_json(file)[0]
        its = its if isinstance(its, dict) else {}
        its[Path(picture).stem.rpartition("-")[0]] = names
        records.write_atomic(file, json.dumps(its).encode("utf-8"))


def noted(game_dir, picture, style):
    """What a picture of a game, such as scene, has asked for in this look."""
    its = records.read_json(Path(game_dir) / ".studio/styles" / FILE)[0]
    names = its.get("%s-%s" % (picture, style)) if isinstance(its, dict) else None
    return [name for name in names if isinstance(name, str)] if isinstance(names, list) else []


def sign():
    """A fingerprint of all that a picture would be given now: "" when they are switched off or none is here."""
    have = there() if running.photos() else {}
    return hashlib.sha256(json.dumps([have, table()["materials"]], sort_keys=True).encode("utf-8")).hexdigest() if have else ""


def for_ticket(game_dir, copy):
    """The line in the ticket of a game that looks as real as it gets already and shall wear them from now on. copy: as one types it."""
    return ["- builder: this game wears photographs of real stone, wood and ground from now on, for the person has switched them on. `python tools/godot_run.py picture %s --played` "
            "lays into the copy those that its world asks for (%s). The kit puts them on by itself, and the colours stay those of the picture. Look at each surface beside "
            "the star (`python tools/styles.py beside %s`), and take nothing else into this piece." % (copy, IN_A_GAME, copy)] if wanted_by(game_dir) else []


def _lines(folder):
    """{material: the rest of its line} in the PHOTOS.txt of a game."""
    try:
        said = records.read_text(folder / LIST)
    except OSError:
        return {}
    return {name.strip(): rest.strip() for name, sign, rest in (line.partition(":") for line in said.splitlines()) if sign and (folder / name.strip()).is_dir()}


def _plain(number):
    return "%g" % number if number % 1 else "%.1f" % number


# ---------------------------------------------------------------- the command

def shown():
    """What lies here, in lines for an agent."""
    its, now, notes = table(), state(), _notes()
    if not now["on"]:
        return ["No photographs: %s. No agent fetches any, and every look is right without them." % OFF]
    have = there(notes)
    lines = ["Photographs for the looks \"real\" and \"model\": %d of %d, %d MB%s" % (
        now["there"], now["of"], now["mb"], ", and the rest is being fetched." if now["fetches"] else ". " + now["why"] if now["why"] else ".")]
    lines += ["  %-8s %s (%s), %s m wide" % (name, one["name"], one["id"], _plain(one["metres"])) for name, one in have.items()]
    return lines + ["They come from %s, %s, and belong to everybody (CC0). No agent fetches any: what is not here is left out." % (its["from"]["name"], its["from"]["site"])]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Photographs for the looks that are as real as it gets")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("show", help="whether they are switched on, and what lies here")
    p = sub.add_parser("lay", help="put them into a game, or a copy of one")
    p.add_argument("game_dir")
    p.add_argument("names", nargs="*", help="such as rock bark (without: all that lie here)")
    sub.add_parser("fetch", help="the person's: fetch what is missing")
    sub.add_parser("drop", help="the person's: take away what was fetched")
    args = ap.parse_args(argv)
    try:
        if args.command == "show":
            print("\n".join(shown()))
        elif args.command == "lay":
            if not (Path(args.game_dir) / "Assets").is_dir():
                raise Refused("%s is not a game" % args.game_dir)
            copy, mine = fc.copy_of(str(Path(args.game_dir).resolve()))[1], os.environ.get("STUDIO_TICKET")
            if fc.current_role() != "human" and (not copy or records.is_ticket_id(mine) and mine != copy):
                raise Refused("an agent puts them into the copy of its ticket and nowhere else. `python tools/godot_run.py picture <copy>` does it by itself")
            unknown = [name for name in args.names if name not in table()["materials"]]
            if unknown:
                raise Refused("there is no material %s. These are: %s" % (", ".join(unknown), ", ".join(table()["materials"])))
            if not running.photos():
                raise Refused(OFF)
            has = lay(args.game_dir, args.names or None)
            print("In the game: %s" % ", ".join(has) if has else "Nothing lies here yet")
        elif args.command == "fetch":
            why = fetch()
            offer()
            if why:
                print("PROBLEM: %s" % why, file=sys.stderr)
                return 1
            print("All of them are there.")
        else:
            why = drop()
            if why:
                print("PROBLEM: %s" % why, file=sys.stderr)
                return 1
            print("They are gone. Games keep what they have.")
    except (Refused, OSError) as e:
        print("%s %s" % ("BLOCKED [C19]" if isinstance(e, Refused) and args.command in ("fetch", "drop") else "STOP", e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
