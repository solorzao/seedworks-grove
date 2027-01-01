"""A command that can take longer than an agent's shell waits: it goes on in the background, says so, and the same line asks again where it stands.

Controls: C7 to C9 and C12 (what it starts are their checks; it judges nothing itself). Principles: P3, P5.

Claude Code ends a command after ten minutes at most, and then nobody reads what it has found. On a computer with much to do a boot test that
is well can need longer. So what an agent starts runs in a program of its own, and the agent's command only shows what that one says:

    sys.exit(goes_on.run(main, "checks.py", of))  at the end of tools/checks.py, worktree.py (verify, land), godot_run.py (boot) and program.py

After SHOWS seconds the command ends with the code GOES_ON and a line that says how far it is. Whoever gives the same line again is shown the
same run, to its end. That is so only as long as `of` is the same, all that the command goes by: when a file has changed since, the
run that was left is stopped and another one begins. What has ended counts once, and the next one is done anew.

Nothing is decided by what lies there: a yes or a landing is written down by the program that has run the checks, and by nothing else. Whoever
changed the files of a run would deceive only the reader of its words.
The person, the dashboard and a program of the studio are not waited for with a clock, so for them nothing of this happens.
A command that is ended before it has left its run takes it along, as ever: no Godot goes on that nobody asked for.

What lies in .studio/goes-on/<the line>/<a run>/, and not in git:
  out, err   what it has printed
  at         how far it is, in words (`at`)
  lives      its time is that of a few seconds ago as long as it runs
  code       how it ended
  ends       what it went by, as it was then
  left       the command that began it has gone, and it goes on
  stop       it is to end, or was ended from outside: what it says counts for nothing
  told       somebody has read its end

Python stdlib only.
"""
import _thread
import contextlib
import hashlib
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import records  # noqa: E402

SHOWS = 540  # seconds: an agent's shell ends a command after 600
GOES_ON = 75  # the exit code of a command whose work is not done yet: no pass, and no fail
LAST_LINE = "RESULT: STILL RUNNING"
LIVES, DEAD = 2, 90  # seconds between two signs of life, and without one after which a run is thought to be gone
KEPT = 24 * 3600  # seconds that a run lies there which nobody has asked about again


def at(text):
    """Say how far the work is, for whoever asks. Nothing happens where nobody can ask."""
    if os.environ.get("STUDIO_GOES_ON"):
        with contextlib.suppress(OSError):
            Path(os.environ["STUDIO_GOES_ON"], "at").write_text(text + "\n", encoding="utf-8")


def named():
    """The folders that the line names, wherever they stand in it: `game`, `--project-dir game` and `--project-dir=game`."""
    return [one for one in (word.split("=", 1)[-1] for word in sys.argv[1:]) if os.path.isdir(one)]


def files(*folders, out=(".git", ".godot", ".studio", ".worktrees", "bin", "obj", "__pycache__")):
    """A fingerprint of these folders, quick: the name, the size and the time of each file, and when the system saw it change, which nobody can set."""
    found = hashlib.sha256()
    for top in folders:
        for folder, inner, names in os.walk(top):
            inner[:] = sorted(name for name in inner if name not in out)
            for name in sorted(names):
                with contextlib.suppress(OSError):
                    its = os.stat(os.path.join(folder, name))
                    found.update(("%s %d %d %d\n" % (os.path.join(folder, name), its.st_size, its.st_mtime_ns, its.st_ctime_ns)).encode("utf-8", "surrogateescape"))
    return found.hexdigest()


def run(main, name, of=None, ends=None):
    """The exit code of `main`, done here, or in a program of its own when an agent asks. of: gives what the work goes by, as text.
    ends: the same for work that changes this itself. Nothing stops that one, but an end that nobody has read counts only as long as it is as it left it."""
    if os.environ.get("STUDIO_GOES_ON") and Path(os.environ["STUDIO_GOES_ON"], "begins").is_file():
        return _the_run(main, Path(os.environ["STUDIO_GOES_ON"]), ends)
    if os.environ.get("STUDIO_GOES_ON") or not (os.environ.get("CLAUDECODE") or any(os.environ.get(one) for one in fc.OTHER_AGENTS)):
        return main()
    line = [name, *sys.argv[1:]]
    its_name = _short("\0".join([os.getcwd(), str(fc.studio_root()), fc.current_role(), *line]))
    home = fc.trace_path().parent / "goes-on" / its_name
    now = _short(of() if of else "")
    try:
        its, waits = _begun_before(home, now, ends)
        its = its or _begin(home, now)
    except OSError:  # it cannot be kept, so it is done here, as it was ever
        os.environ["STUDIO_GOES_ON"] = str(home)
        return main()
    return _show(its, line, waits)


def _short(text):
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()[:16]


def _begun_before(home, now, ends):
    """(the run of this very line that is going on or has an end that nobody has read, whether the command may leave it again)."""
    found, leaves = None, True
    for its in sorted(home.glob("*")) if home.is_dir() else ():
        ended, left, lives = (its / "code").is_file(), (its / "left").is_file(), _lives(its)
        stale = ended and ends and _text(its / "ends") != _short(ends())
        if its.name.startswith(now) and not any((its / one).is_file() for one in ("told", "stop")) and (ended or lives) and not stale:
            found = its
        elif lives and not ended:
            if left:  # nobody waits for it, and it looks at files that are others by now
                _mark(its, "stop")
        else:
            leaves = leaves and (ended or not left)  # it was ended with the command that had left it: so this shell lets nothing go on
            shutil.rmtree(its, ignore_errors=True)
    for other in home.parent.glob("*/*") if home.parent.is_dir() else ():
        with contextlib.suppress(OSError):
            if time.time() - other.stat().st_mtime > KEPT and not _lives(other):
                shutil.rmtree(other, ignore_errors=True)
    return found, leaves


def _mark(its, name):
    with contextlib.suppress(OSError):
        (its / name).write_bytes(b"")


def _lives(its):
    try:
        return abs(time.time() - (its / "lives").stat().st_mtime) < DEAD  # also when the clock was put back
    except OSError:
        return False


def _begin(home, now):
    its = home / ("%s-%s" % (now, uuid.uuid4().hex[:8]))
    its.mkdir(parents=True)
    for name in ("begins", "lives"):
        (its / name).write_bytes(b"")
    with open(its / "out", "wb") as out, open(its / "err", "wb") as err:
        how = {"env": {**os.environ, "STUDIO_GOES_ON": str(its), "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
               "stdin": subprocess.PIPE, "stdout": out, "stderr": err, "start_new_session": os.name != "nt"}
        cmd, quiet = [sys.executable, *sys.argv], getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:  # out of the job as well, which on Windows can end all that is in it
            process = subprocess.Popen(cmd, creationflags=quiet | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0), **how)
        except PermissionError:
            process = subprocess.Popen(cmd, creationflags=quiet, **how)
    _begun[its] = process  # its input stays open as long as this command is there: see _leash
    return its


_begun = {}


def _the_run(main, its, ends):
    """What the program of its own does: the work, with a sign of life beside it."""
    with contextlib.suppress(OSError):
        (its / "begins").unlink()  # the programs that the work starts are no such run

    def cut_off(*_):
        _mark(its, "stop")
        sys.exit(1)
    signal.signal(signal.SIGTERM, cut_off)
    with open(os.devnull, "rb") as nothing:
        leash = os.dup(0)
        os.dup2(nothing.fileno(), 0)  # what the work starts has nothing to read there
    threading.Thread(target=_leash, args=(its, leash), daemon=True).start()
    threading.Thread(target=_signs, args=(its,), daemon=True).start()
    code = 1
    try:
        code = int(main() or 0)
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 0 if e.code is None else 1
    except KeyboardInterrupt:
        code = 130
    finally:
        sys.stdout.flush()
        sys.stderr.flush()
        if ends:
            with contextlib.suppress(Exception):
                (its / "ends").write_text(_short(ends()), encoding="utf-8")
        records.write_atomic(its / "code", b"%d" % code)
    return code


def _leash(its, leash):
    """End the run when the command that has begun it was ended, and had not left it."""
    with contextlib.suppress(OSError):
        while os.read(leash, 1):
            pass
    if not (its / "left").is_file():
        _end()


def _end():
    """End this program as somebody outside would, with all that it has started. On Windows a signal from outside would leave it no time for that."""
    if os.name == "nt":
        _thread.interrupt_main(signal.SIGTERM)
    else:
        os.kill(os.getpid(), signal.SIGTERM)


def _signs(its):
    while True:
        with contextlib.suppress(OSError):
            os.utime(its / "lives")
        if (its / "stop").is_file():
            return _end()
        time.sleep(LIVES)


def _show(its, line, leaves):
    """Print what a run says, as soon as it does. Returns its exit code, or GOES_ON when it is not done after SHOWS seconds."""
    ends, seen = time.monotonic() + SHOWS, {"out": 0, "err": 0}
    process = _begun.get(its)
    while True:
        code = _text(its / "code")
        gone = not code and (process.poll() is not None if process else not _lives(its))
        code = code or (_text(its / "code") if gone else "")  # it may have ended between the two looks
        for name, stream in (("out", sys.stdout), ("err", sys.stderr)):
            with contextlib.suppress(OSError), open(its / name, "rb") as file:
                file.seek(seen[name])
                new = file.read()
                if not code and not gone:  # whole lines, until there is nothing more to come
                    new = new[:new.rfind(b"\n") + 1]
                seen[name] += len(new)
                stream.write(new.decode("utf-8", "replace").replace("\r\n", "\n"))
                stream.flush()
        cut = (its / "stop").is_file()
        if code and not cut:
            _mark(its, "told")
            return int(code)
        if code or gone:
            _mark(its, "told")
            print("PROBLEM: it was ended from outside before it was done. Nothing is proven. Give the same line once more.", file=sys.stderr)
            return 1
        if leaves and time.monotonic() >= ends:
            _mark(its, "left")
            stands = _text(its / "at")
            print("Not done yet%s. It goes on in the background, for a command of yours would be ended after ten minutes. "
                  "Nothing hangs: what stands still is stopped and named. The same line, with the same files, says again where it stands, and waits for the end:  python tools/%s\n%s" % (
                      ": " + stands if stands else "", " ".join(_typed(word) for word in line), LAST_LINE), flush=True)
            return GOES_ON
        time.sleep(0.1)


def _typed(word):
    name, is_, value = word.partition("=") if word.startswith("--") else ("", "", word)
    return name + is_ + (fc._quoted(value) if value else "")


def _text(path):
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""
