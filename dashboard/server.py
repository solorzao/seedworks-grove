#!/usr/bin/env python3
"""Seedworks Grove dashboard server (stdlib only).

Implements control C16 (event log, read side), C19 (gates: the human decision
button emits gate.decided; answers and wishes are the person's words), C25 (requests: the
human's yes or no runs tools/request.py) and C27 (experiments: the same with
tools/experiment.py). Principles P5: Everything leaves evidence, P6: humans decide.

The POST routes are the person's own clicks. No agent may call them: an
agent's call would be logged as the person's decision. The server answers only a call that
names this page as where it comes from, as a browser does and curl or a script does not.
Whoever makes that up cannot be told apart. hooks/shell_guard.py stops an agent's command that
calls them; for what it does not see, this is a written rule (CONTROLS.md C19 and C25, .claude/agents/).

Usage: python dashboard/server.py [--port 8788] [--host 127.0.0.1] [--open]
  --open  opens the page in the browser. When this studio's dashboard runs on that port already, it
          opens that one, waits until it ends, and then takes its place. One from before an update of the
          studio stays where it is: the new one runs on the next free port then.
  --again waits up to half a minute for the port. So the server starts the new one of itself when the person has brought a newer studio in.
  --try   loads everything, builds once what the page shows, and ends with 0 when that works. Before the server leaves it asks the new one so.

Routes:
  GET  /              dashboard/static/index.html
  GET  /<file>        static files (path traversal rejected)
  GET  /api/state     derived board state (no-cache)
  GET  /api/events?limit=N
  GET  /api/studio    everything the page shows (tools/studio_view.py; read only), whether this server is
                      still the one that lies on the disk (current), and which page lies there (page);
                      what the studio does next (next, tools/whats_next.py), the game's window (playing), the finished program (program),
                      whether this computer can show one (screen), what a newer studio has (newer, tools/newer.py), whether it waits for the yes to a plan
                      (plans), whether this computer is kept awake (awake, tools/awake.py),
                      the last call to somebody who is not at the page (call, tools/calls.py), the games for which nothing is left to do (idle, the same),
                      since when this server runs (started), and how the one stands that is to take its place (new_page: "", "starting" or "fails")
  GET  /api/picture?project=<slug>   the game as it looks now: its .studio/look.png, and with &film=1 its .studio/film.webp;
                      with &sketch=1 those of its first sketch (tools/sketch.py), with &piece=T-0002 those of a piece of it (tools/album.py),
                      with &making=T-0003 those in the copy of a piece that is being made now, or has stopped on the way: the newest picture
                      there is of it,
                      with &moment=<id> that of a moment of its story (tools/reached.py),
                      with &slow=1 that of the slowest moment when it was measured last. It is drawn when somebody asks for it first, and until
                      then the answer is 202
  GET  /api/pulse?project=<slug>   how a game runs: {card: what tools/pulse.py says of it, kinds and may: what it shall run on and what that
                      allows (tools/weight.py), slow: whether its slowest moment can be drawn, live: while a person plays it {ran, seconds:
                      the last two minutes, now}, else null}. With &live=1 that alone: the page asks for it once a second
                      with &style=b-water-near one of those in which the person chooses how it is drawn, with &star=whole one of its north star (tools/styles.py)
  GET  /api/styles    every style with its name, what one sees, and the studio's own example in three views
  GET  /api/shelf?project=<slug>   what this game can have, in pictures, and what of it is in it already (tools/shelf.py). Without a game: all there is
  GET  /api/story?project=<slug>&draft=story-1a   a way the story of a game could go: what /api/studio gives of a story, and what is new in it
  GET  /api/draft?project=<slug>&name=a   how the game may look: its docs/drafts/a.svg, only when tools/drafts.py finds nothing wrong with it
  GET  /api/pointed?project=<slug>&wish=<W-id>   the picture with their numbers on it that came with what they have said
  GET  /api/models?project=<slug>   what a game is made of (tools/models.py), with what is said of each version
  GET  /api/model?project=<slug>&id=hanne&version=1a&what=turn   one of its files: all sides (turn), how it stands and moves (poses) or its sound (sound).
                      Without a version it is the one in the game
  POST /api/gate      {project, gate, decision, note, seen} -> emits gate.decided; before a yes `tools/game_map.py done` with the
                      parts that the card names (`parts` of what waits)
  POST /api/request   {project, request, decision, reason, seen} -> runs `tools/request.py approve`
                      or `reject` and passes on what the tool says
  POST /api/experiment {project, experiment, decision, choice, reason, seen} -> the same with
                      `tools/experiment.py approve`, `decide` or `abandon`. With {project, decision: keep|leave, seen} `tried yes|no`:
                      what becomes of the numbers that the person found with the sliders in the game's window
  POST /api/answer    {question, answers, seen} -> tools/question.py `answer`; with at_once: true, and only with the yes to a plan,
                      the studio begins with each plan from then on without waiting (tools/running.py)
  POST /api/wait      {question, look} -> a picture of an open question that is still being drawn is drawn next (tools/styles.py `sooner`). It decides nothing
  POST /api/wish      {project, text, kind, title, about} -> tools/wish.py `make`. About a model also {pins, picture}: the spots that they have pinned, whose
                      words go into the text, and what they saw with the numbers on it, which is laid beside the model under the id of the wish.
                      About a picture of the game (`about`: "picture now") the same, with {at, second}: when it was made, and how far its film had come
  POST /api/models    {project} -> makes the pictures of what the game is made of (tools/models.py show). With {id, name} the person calls one of them so
  POST /api/styles    {project, do: "ask"} -> asks whether a game that began before there were styles shall get them (tools/older.py ask);
                      {project, do: "show"} -> draws the moments of the game itself in other styles (tools/styles.py again);
                      {project, do: "take", style} -> the person takes one of those that they have seen
  POST /api/pulse     {project, for: "laptop", "computer" or "gaming"} -> what the game shall run well on (tools/weight.py)
  POST /api/story     {project, sign, do, moment, ...} -> one change of the person's in the story of a game (tools/story.py `change`); `sign` is that of
                      the story that they saw, and the answer names the `moment` that it is about now: a new one, or the new name of this one
  POST /api/run       {do: "pause", "go-on", "plans-at-once", "plans-ask-first", "wishes-at-once", "wishes-ask-first",
                      "awake-on", "awake-off", "awake-on-battery", "numbers-on", "numbers-off",
                      "calls-on", "calls-off", "quiet-on", "quiet-off", "photos-on" or "photos-off"} -> tools/running.py. "photos-on" also has a
                      program fetch what is missing, and "photos-off" one that takes it away (tools/photos.py)
  POST /api/play      {project, variant, numbers} -> opens the game's window here (tools/godot_run.py play), with {project, sketch: true} that of its first
                      sketch, and with numbers: true it shows what it measures of itself from the beginning
  POST /api/program   {project} -> makes a finished program out of the game, for this kind of computer (tools/program.py)
  POST /api/newer     {seen} -> brings a newer studio in (tools/newer.py), and then a new server takes the place of this one
`seen` is the fingerprint that came with the item the person read, and nothing is decided without
it. The answer is 409, and nothing is decided, when the item says something else by now.
/api/state and /api/events leave out the tool calls from more than six hours ago, as the page does:
in time they are nearly the whole log. What /api/ answers to a GET goes to this server's own page and
to programs on this computer, not to a page from anywhere else.
"""
import argparse
import base64
import binascii
import contextlib
import datetime
import http.client
import io
import json
import mimetypes
import os
import re
import signal
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

HERE = Path(__file__).resolve().parent
MEND = """import sys
sys.path.insert(0, sys.argv[1])
import worktree as wt
try:
    top, common, _, branch = wt.repository(sys.argv[2])
    wt.mend(wt.Place(top, "studio", wt.as_typed(top), top, "", common, branch, "human", ""), top)
except wt.Stop as e:
    sys.exit("NOTE %s" % e)"""


def _in_order():
    """The computer went off while git wrote the studio's files: some are new, some old, and what is imported below may not fit together.
    Git has all of one age, so the tools from there put the folder in order (tools/worktree.py, mend), and nothing of the studio is imported before."""
    top = HERE.parent
    if not (top / ".git" / "studio-forward.json").exists():
        return
    try:
        whole = subprocess.run(["git", "-C", str(top), "archive", "--format=zip", "HEAD", "tools", "hooks"], stdin=subprocess.DEVNULL, capture_output=True,
                               check=True).stdout
        with tempfile.TemporaryDirectory(prefix="studio-whole-", ignore_cleanup_errors=True) as old:
            zipfile.ZipFile(io.BytesIO(whole)).extractall(old)
            subprocess.run([sys.executable, "-I", "-c", MEND, str(Path(old) / "tools"), str(top)], stdin=subprocess.DEVNULL, check=True)
    except (OSError, subprocess.CalledProcessError, zipfile.BadZipFile):  # what is there may fit together all the same
        print("The studio's files are half new and half old, and could not be put in order.", file=sys.stderr, flush=True)


if __name__ == "__main__":
    _in_order()
STATIC = HERE / "static"
DRAWN = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; font-src data:; sandbox"}  # an agent's file, opened by itself, runs nothing and asks for nothing
KEPT = {"Cache-Control": "private, max-age=86400"}
TOOLS = HERE.parent / "tools"
sys.path.insert(0, str(TOOLS))
import album  # noqa: E402
import awake  # noqa: E402
import calls  # noqa: E402
import drafts  # noqa: E402
import experiment  # noqa: E402
import experiment_schema  # noqa: E402
import factory_common  # noqa: E402
import godot_run  # noqa: E402
import letters  # noqa: E402
import newer  # noqa: E402
import older  # noqa: E402
import photos  # noqa: E402
import pulse  # noqa: E402
import question  # noqa: E402
import reached  # noqa: E402
import records  # noqa: E402
import running  # noqa: E402
import shelf  # noqa: E402
import sketch  # noqa: E402
import story  # noqa: E402
import studio_events  # noqa: E402
import studio_view  # noqa: E402
import styles  # noqa: E402
import versions  # noqa: E402
import weight  # noqa: E402
import whats_next  # noqa: E402
import wish  # noqa: E402

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}
LISTENS_ON = ("127.0.0.1", "localhost", "0.0.0.0")  # what --host may say
SLUG_RE = studio_view.SLUG_RE
MAX_BODY = 64 * 1024  # bytes: the longest note fits, also when JSON writes each of its characters as twelve (\ud83d\udc38)
REQUEST_DECISIONS = ("approve", "reject")
EXPERIMENT_DECISIONS = ("approve", "decide", "abandon")
TRIED_DECISIONS = {"keep": "yes", "leave": "no"}  # the numbers that the person found while playing: no experiment yet
VARIANT = re.compile(records.EXPERIMENT_ID.pattern + "/" + experiment_schema.VARIANT_ID.pattern)
PORTS = 10  # so many ports are tried when an old dashboard of this studio is in the way
TOOL_WAIT = 60  # seconds an answer waits for a tool. The page waits 75
MAX_ANSWER = question.MOST_FIELDS * MAX_BODY  # the same for each field of a question
MAX_SEEN = 400 * 1024  # bytes of the picture that comes with what they say about a model or a picture of the game
MAX_WISH = MAX_BODY + MAX_SEEN * 4 // 3 + 64
MOST_PINS, MOST_PIN = 12, 200
_deciding = threading.Lock()  # one request or experiment is decided at a time
_at_work = None  # what the tool was started with that `_deciding` is held for
_refused_late = {}  # the same of a tool that refused after its answer was given -> what it said, for the next click
_opening = threading.Lock()  # one window at a time
_window = None  # the game's window that was opened last: see `play`
STARTED = factory_common._now()  # the page knows a new server by it
ASK_AGAIN = 4 * 3600  # seconds from one question for a newer studio to the next
_newer = None  # what it has: see `_look_for_newer`
DOOR = 30  # seconds that a new server waits for the port of the one before it
TRY = 30  # seconds that a new server may take to show that it can work
_new_page = ""  # "starting" while the one that lies on the disk shows that, "fails" when it could not
_tried = None  # the files as they were then
_try_at = float("inf")  # when it is tried once more although they are the same: it was only too slow, or another program had the port


def _written(file):
    """When a file was written last. None when it is gone."""
    try:
        return os.stat(file).st_mtime_ns
    except OSError:
        return None


# The files that this server runs on, each as old as it was at the start. An update of the studio writes them anew, and the
# server goes on with what it had read, while the page that it hands out is the new one.
RUNS_ON = {file: _written(file) for file in [HERE / "server.py", *(f for f in TOOLS.glob("*.py") if f.stem in sys.modules)]}


def _current():
    return all(_written(file) == at for file, at in RUNS_ON.items())


def _on_disk():
    return {file: _written(file) for file in [HERE / "server.py", STATIC / "index.html", *TOOLS.glob("*.py")]}


def _can_start():
    """Whether the server that lies on the disk now can take the place of this one. Else nobody would have a page any more."""
    global _tried, _try_at
    _tried, _try_at = _on_disk(), float("inf")
    try:
        return subprocess.run([sys.executable, str(HERE / "server.py"), "--try"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=TRY, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode == 0
    except subprocess.TimeoutExpired:  # perhaps the computer had much to do
        _try_at = time.monotonic() + 600
    except OSError:
        pass
    return False


def _host_of(value):
    """Hostname part of a Host header, lowercased."""
    if not value:
        return None
    value = value.strip().lower()
    if value.startswith("["):
        end = value.find("]")
        return value[:end + 1] if end != -1 else value
    return value.rsplit(":", 1)[0] if ":" in value else value


def _finish(proc, args):
    """Wait for a tool nobody waits for any more, then let the next decision in."""
    try:
        code, answer = _what_it_said(proc, args[0], *proc.communicate())
        if code != 200:
            _refused_late[args] = code, answer
    finally:
        _deciding.release()


GATE_CHANGED = "Nothing was decided. What you were shown for this decision has changed since you read it. Look at it again, then decide."
GATE_GONE = "Nothing was decided. This decision does not wait for you any more."


def _one_gate_at_a_time():
    """Hold this while a gate is looked at and the decision is written, or two at the same instant would both count.

    A file (records.locked), because the other one can be a second server on the same studio. It lies beside the log's
    second copy, where git passes over it. Raises records.Busy when the turn does not come.
    """
    kept, copy, _ = factory_common.log_files()
    beside = copy or kept
    beside.parent.mkdir(parents=True, exist_ok=True)
    return records.locked(beside.with_name("gates"))


# What stands between this server and a tool that has to outlive it: it starts the tool and is gone. Claude Code ends a command in the
# background with everything below it, on Windows from parent to child (taskkill /T), and below a program that is gone it finds nothing.
# The tool gets the pipe to this server as its input. Nobody reads or writes there: it closes when the tool has ended.
APART = ("import os, subprocess, sys; subprocess.Popen(sys.argv[1:], stdin=1, stdout=2, stderr=2, "
         "creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), start_new_session=os.name != 'nt')")


def _start_apart(args, name, also=None):
    """Start a tool that goes on when this server ends, or is ended with everything that it started. Returns it, and the file that
    holds what it says: a new one each time, for a tool that an earlier server has started may still write into its own.
    `_until_closed` knows when it is over."""
    running.home().mkdir(parents=True, exist_ok=True)
    for old in running.home().glob(name + "*.log"):
        with contextlib.suppress(OSError):  # on Windows one that is still written to stays
            old.unlink()
    out, said = tempfile.mkstemp(prefix=name, suffix=".log", dir=running.home())
    with open(out, "wb"):
        if fcntl:
            fcntl.flock(out, fcntl.LOCK_EX)  # the tool gets it with the file, and holds it to its end: see `_at_work_on`
        how = {"before": ["-I", "-c", APART, sys.executable], "stdout": subprocess.PIPE, "stderr": out, "also": also}
        try:  # out of the job as well, which on Windows can end all that is in it
            return _start(args, flags=getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0), **how), Path(said)
        except PermissionError:  # this job lets nobody out
            return _start(args, **how), Path(said)


def _at_work_on(said):
    """Does the tool still run that writes into this file? The system knows, and no number of a process that may be another one's by now: what
    `_start_apart` has locked stays so until the tool ends, and Windows renames no file, not even to its own name, that a program writes to."""
    try:
        if not fcntl:
            os.rename(said, said)
            return False
        with open(said, "rb") as file:
            fcntl.flock(file, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except (BlockingIOError, PermissionError):
        return True
    except OSError:
        pass
    return False


def _write_down(name, it):
    """What was opened or begun, for the server that comes after this one."""
    kept = {k: sorted(v) if isinstance(v, set) else v.name if k == "said" else str(v) if isinstance(v, Path) else v for k, v in it.items()}
    with contextlib.suppress(OSError):  # then only that one does not know of it
        records.write_atomic(running.home() / name, json.dumps(kept).encode("ascii"), own_temp=True)


def _taken_up(name):
    """What an earlier server has written down there, and how it stands now. None when it is over for more than a day."""
    try:
        it = json.loads(records.read_text(running.home() / name))
        it = {**it, "said": running.home() / Path(it["said"]).name, "game": Path(it["game"]), "before": set(it["before"]), "until": ""}
        if not all(isinstance(it[k], str) for k in ("project", "variant", "since")):
            return None
        if _at_work_on(it["said"]):
            threading.Thread(target=_until_gone, args=(it,), daemon=True).start()
        else:
            it["until"] = _last_word(it["said"])
            if running.age(it["until"]) > 24 * 3600:
                return None
        return it
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _last_word(said):
    return datetime.datetime.fromtimestamp(said.stat().st_mtime, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")  # as in the log


def _until_gone(it):
    """As `_until_closed`, for a tool that an earlier server has started."""
    while _at_work_on(it["said"]):
        time.sleep(0.5)
    it["until"] = factory_common._now()


def _take_up():
    global _window, _program, _models, _styles
    _window, _program, _models, _styles = (_taken_up(name) for name in ("play.json", "program.json", "models.json", "styles.json"))
    question._safely(question.draw_on)


def _start(args, before=(), flags=0, also=None, **how):
    """Start a tool of the studio as the person: its name, then what it is given.

    It gets this server's studio, and its log files when they were named to this server too, so both write to the same
    two. It runs apart from the server's window: Ctrl-C there, or closing the window, would otherwise reach the tool too.
    """
    env = dict(os.environ)
    env.update({k: str(Path(env[k]).resolve()) for k in ("STUDIO_EVENTS", "STUDIO_TRACE") if env.get(k)},
               STUDIO_ROOT=str(factory_common.studio_root()), PYTHONIOENCODING="utf-8", **(also or {}))
    return subprocess.Popen([sys.executable, *before, str(TOOLS / args[0]), *args[1:]], env=env, stdin=subprocess.DEVNULL,
                            creationflags=flags | getattr(subprocess, "CREATE_NO_WINDOW", 0), start_new_session=os.name != "nt", **how)


def _what_it_said(proc, tool, out, err):
    """(HTTP status, the answer) for a tool that has ended."""
    out, err = (raw.decode("utf-8", "replace").strip() for raw in (out, err))
    if proc.returncode == 0:
        return 200, {"ok": True, "lines": out.splitlines()}
    if err.startswith(("BLOCKED", "STOP")):
        return 409, {"ok": False, "reason": err}
    if err.startswith("PROBLEM "):  # the game itself refuses the values of a version: "PROBLEM E-0001: variant b: ..."
        said = " ".join(re.sub(r"^PROBLEM [^ ]+: ", "", line) for line in err.splitlines())
        return 409, {"ok": False, "reason": "Nothing was decided. The game does not take what this experiment wants to try: " + said}
    last = (err or out or "no message").splitlines()[-1]
    return 500, {"error": "tools/%s stopped with an error: %s" % (tool, last)}


def _decide(*args):
    """Run a tool that writes down a decision of the person's. Returns (HTTP status, the answer).

    A child process, so every rule stays the tool's own and its words come back unchanged. A tool that is too slow is
    left to finish, never stopped: stopping it half way could leave a request without its tickets. When it refuses after
    that, the same click once more brings what it said.
    """
    global _at_work
    ends = time.monotonic() + TOOL_WAIT  # for its turn and for the tool together: the page waits no longer than that
    if not _deciding.acquire(timeout=TOOL_WAIT):
        if _at_work == args:
            return 504, {"error": NOT_FINISHED}
        return 503, {"error": "another decision was still running after %d seconds, so this one was not started" % TOOL_WAIT}
    proc = None
    try:
        if args in _refused_late:
            code, answer = _refused_late.pop(args)  # the studio may have put it right since
            return code, {k: v + LATE if k in ("reason", "error") else v for k, v in answer.items()}
        _at_work = args
        try:
            proc = _start(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as e:
            return 500, {"error": "tools/%s could not be started: %s" % (args[0], e)}
        try:
            said = proc.communicate(timeout=max(0, ends - time.monotonic()))
        except subprocess.TimeoutExpired:
            return 504, {"error": NOT_FINISHED}
        return _what_it_said(proc, args[0], *said)
    finally:
        if proc is None or proc.returncode is not None:
            _deciding.release()
        else:
            threading.Thread(target=_finish, args=(proc, args), daemon=True).start()


OLD_NUMBERS = ("Nothing was decided. The numbers in the game have changed since these versions were tried, so none of them fits it any more. "
               "Pick \u201cKeep it as it is\u201d here. If you still want to know which is best, tell the studio, and it tries new ones.")
NOT_FINISHED = "the tool has not finished, so it is not known whether anything changed"
LATE = " That is what became of your click before this one. To try it again, send it once more."
STILL_ASKED = ("This takes longer than usual, most often because the game is being asked about its values first. "
               "It goes on by itself. If this still waits for you in a few minutes, send the same once more, and you hear what became of it.")


def decide_request(game_dir, rid, decision, reason, seen):
    """Run `request.py approve|reject` as the person. `seen` is the version of the request that they read; the tool refuses any other."""
    said = ["--reason=" + reason] if decision == "reject" and reason.strip() else []
    return _decide("request.py", decision, "--project-dir", str(game_dir), rid, *said, "--expect", seen)


def decide_experiment(game_dir, eid, decision, choice, reason, seen):
    """Run `experiment.py approve|decide|abandon` as the person.

    For a yes and for the pick of a version it builds the game's rules and asks them for their values: some seconds as a rule,
    and at most ten minutes for each time that it asks.
    """
    given = {"approve": [], "decide": [choice, "--reason=" + reason], "abandon": ["--reason=" + reason]}[decision]
    code, answer = _decide("experiment.py", decision, "--project-dir", str(game_dir), eid, *given, "--expect", seen)
    if decision == "decide" and "the game's values changed after it was opened" in answer.get("reason", "") and experiment._ABANDON in answer["reason"]:
        answer["reason"] = OLD_NUMBERS  # the numbers in the game's rules: the page knows only those of the tuning file, so the card still waits
    return code, dict(answer, ok=False, reason=STILL_ASKED) if code == 504 else answer


def decide_tried(game_dir, said, seen):
    """Run `experiment.py tried yes|no` as the person. For a yes the game is built and played with what they have found."""
    code, answer = _decide("experiment.py", "tried", "--project-dir", str(game_dir), said, "--expect", seen)
    return code, dict(answer, ok=False, reason=STILL_ASKED) if code == 504 else answer


# ---------------------------------------------------------------- the game's window

NO_SCREEN = "This computer has no screen that could show the game. Play it on a computer of your own."
ONE_WINDOW = "The game is open already, or is just being opened. Close its window first, then open the next one."
NO_SKETCH = "The sketch is not there any more."
OPENED = "Opening the window."  # godot_run.play says this when the game is ready, and the next one when it is over
NOT_PLAYING = re.compile(r"tuning: .*?\(not playing\): ")  # a game that cannot use its values shows a dark window with the reason
WAS_OPEN = re.compile(r"The game was open for ([0-9.]+) seconds\.")


def screen():
    """Can a game open a window here? Not in the cloud, and not on a Linux without a display."""
    return os.environ.get("CLAUDE_CODE_REMOTE") != "true" and (
        not sys.platform.startswith("linux") or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")))


def _bundles(game_dir):
    """The bug reports that F9 has written in a game."""
    return {file.parent.name for file in (game_dir / "bugs").glob("*/meta.json")}


def _until_closed(proc, window):
    proc.communicate()  # until the tool lets go of the pipe: the program that started it ended long ago
    window["until"] = factory_common._now()


def play(project, game_dir, variant, is_sketch=False, numbers=False):
    """Open the game's window, with the values of a version of an experiment when `variant` names one. `is_sketch`: `game_dir` is that of
    the first sketch, and the page says so. `numbers`: the board with what the game measures of itself is open from the beginning. The answer
    comes at once; `playing` says how it goes on. The window stays open when the server ends, and the tool clears its copy of the game away."""
    global _window
    if not screen():
        return 409, {"ok": False, "reason": NO_SCREEN}
    with _opening:
        if _window and not _window["until"]:
            return 409, {"ok": False, "reason": ONE_WINDOW}
        given = []
        if variant:
            eid, version = variant.split("/")
            tool = "experiment.py"
            proc = _start([tool, "play-file", "--project-dir", str(game_dir), eid, version], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            code, answer = _what_it_said(proc, tool, *proc.communicate())
            if code != 200:
                return code, answer
            given = ["--tuning", answer["lines"][0], "--variant", variant]
        since, before = factory_common._now(), _bundles(game_dir)
        proc, said = _start_apart(["godot_run.py", "play", str(game_dir), *given], "play-", {"STUDIO_BOARD": "1"} if numbers else None)
        _window = window = {"project": project, "variant": variant, "sketch": is_sketch, "since": since, "until": "", "said": said, "game": game_dir, "before": before}
        _write_down("play.json", window)
        threading.Thread(target=_until_closed, args=(proc, window), daemon=True).start()
    return 200, {"ok": True}


def playing():
    """How the window stands that was opened last, for the page, or None. It has "failed" when nobody can have played: the game
    never came as far as its window, was gone again at once, or did not play the values that it was opened for."""
    window = _window
    if window is None:
        return None
    until = window["until"]  # before the file is read: what it says then is all there is
    try:
        lines = window["said"].read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lines = []
    opened = any(line.startswith(OPENED) for line in lines)
    dark = ["PROBLEM: " + line[len("tuning: "):] for line in lines if NOT_PLAYING.match(line)]
    if until:
        opened = opened and not dark and not any(float(was[1]) < godot_run.SHORT for was in map(WAS_OPEN.fullmatch, lines) if was)
        opened = opened and (not window["variant"] or any(line.startswith("tuning: %s " % window["variant"]) for line in lines))
    said = [line[:600] for line in dark[:1] + lines if line.startswith("PROBLEM")][:20]
    if until and not opened and not said:
        said = ["PROBLEM: the game could not be started: %s" % (lines or ["no message"])[-1][:600]]
    return {"project": window["project"], "variant": window["variant"], "sketch": window["sketch"],
            "state": ("closed" if opened else "failed") if until else "open" if opened else "starting", "since": window["since"], "until": until,
            "said": said, "bundles": len(_bundles(window["game"]) - window["before"])}


ONE_PROGRAM = "A program is being made already. Wait until it is there, then make the next one."
MADE = "The program: "  # tools/program.py says this last, and then where it lies
_program = None  # the finished program that was asked for last: see `make_program`


def make_program(project, game_dir):
    """Begin to make a finished program out of a game, for this kind of computer. The answer comes at once; `program` says how it goes on."""
    global _program
    with _opening:
        if _program and not _program["until"]:
            return 409, {"ok": False, "reason": ONE_PROGRAM}
        since = factory_common._now()
        proc, said = _start_apart(["program.py", "make", str(game_dir)], "program-")
        _program = now = {"project": project, "variant": "", "since": since, "until": "", "said": said, "game": game_dir, "before": set()}
        _write_down("program.json", now)
        threading.Thread(target=_until_closed, args=(proc, now), daemon=True).start()
    return 200, {"ok": True}


def program():
    """How the finished program stands that was asked for last, for the page, or None."""
    now = _program
    if now is None:
        return None
    until = now["until"]  # before the file is read, as in `playing`
    try:
        lines = now["said"].read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lines = []
    file = next((line[len(MADE):] for line in lines if line.startswith(MADE)), "")
    said = [line for line in lines if line.startswith("PROBLEM")]
    if until and not file and not said:
        said = ["PROBLEM: no program was made: %s" % (lines or ["no message"])[-1]]
    beside = Path(file or "none").with_suffix(".txt")  # says whether it was started, and what whoever gets it has to press
    if file and beside.is_file():
        said = [line for line in beside.read_text(encoding="utf-8").splitlines() if not line.startswith("Made from")]
    return {"project": now["project"], "state": "making" if not until else "made" if file else "failed", "since": now["since"], "until": until,
            "said": [line[:600] for line in said][:20], "file": file}


LIVE = 120  # seconds of a game that is being played, for the page
STILL = 15  # seconds without a word after which nobody plays it any more, or it hangs


def live(game_dir):
    """What a game that a person plays just now has measured of itself: {"ran": where it runs, "seconds": the last two minutes,
    "now": the words for the last of them}, or None. Several games can
    run at once, and each has a file of its own (tools/godot_run.py play). A line that is half written is not yet one."""
    files = sorted((game_dir / godot_run.PULSE).glob("play-*.jsonl"))
    try:
        with open(files[-1], "rb") as file:
            if not -STILL < time.time() - os.fstat(file.fileno()).st_mtime < STILL:
                return None
            first = file.readline(4096)
            ends = os.fstat(file.fileno()).st_size
            file.seek(max(len(first), ends - LIVE * 1024))
            last = file.read().splitlines()
    except (IndexError, OSError):
        return None
    lines = []
    for line in [first, *last]:
        with contextlib.suppress(ValueError):
            lines.append(json.loads(line, parse_constant=lambda _: None))
    lines = [line for line in lines if isinstance(line, dict)]
    if not lines or "pulse" not in lines[0]:
        return None
    ran, seconds = lines[0], [line for line in lines if isinstance(line.get("at"), (int, float)) and "pulse" not in line][-LIVE:]
    last = seconds[-1] if seconds and ran.get("real_card") is True else {}
    return {"ran": ran, "seconds": seconds, "now": {**{name: pulse._said(name, last.get(name)) for name in ("fps", "cpu", "gpu")},
                                                    "memory": pulse._said("memory", (seconds or [{}])[-1].get("memory"), weight.kind_of(game_dir))}}


def _with_pulse(games):
    """For each game that was built whether somebody plays it now, by what the page knows that there is a new measuring, and whether it can measure
    itself: one that began before every game could does not."""
    for game in games:
        game_dir = studio_view.game_dir(game["slug"]) if game.get("built") else None
        if game_dir:
            game["pulse"] = {"sign": "%s %s" % (_written(game_dir / pulse.RECORD), _written(game_dir / "game.json")), "live": live(game_dir) is not None,
                             "itself": (game_dir / pulse.ITS_OWN).is_file()}


_slow = None  # the picture of a slowest moment that was asked for last: see `slowest`


def _slow_file(game_dir, its):
    """(where the picture of the slowest moment lies once it is drawn, its tick, the recording), or None when there is no recording of that round:
    a game that was ended from outside leaves none."""
    tick, tape = (its["worst"] or {}).get("tick"), game_dir / {"studio": pulse.TAPE, "play": godot_run.PLAYED}.get(its["from"], "none")
    if type(tick) is not int or tick < 1 or not tape.is_file():
        return None
    return game_dir / pulse.FOLDER / ("slow-%s-%d-%d.png" % (its["from"], tick, tape.stat().st_mtime)), tick, tape


def slowest(game_dir):
    """The slowest moment of the last measuring as a picture: the first who asks has it drawn, and it is kept until there is another. While that
    goes on the answer is 202."""
    global _slow
    of = _slow_file(game_dir, pulse.card(game_dir))
    none = 404, _as_json({"error": "no picture"})
    if not of:
        return none
    file, tick, tape = of
    with _opening:
        drawn = _slow and _slow["file"] == file
        if not file.is_file():
            if drawn and _slow["until"]:
                return none
            if not _slow or _slow["until"]:
                for old in file.parent.glob("slow-*.png"):
                    with contextlib.suppress(OSError):
                        old.unlink()
                proc, said = _start_apart(["godot_run.py", "picture", str(game_dir), str(file), "--tape", str(tape), "--ticks", str(tick)], "slow-")
                _slow = {"file": file, "said": said, "until": ""}
                threading.Thread(target=_until_closed, args=(proc, _slow), daemon=True).start()
            return 202, _as_json({"drawing": True})
    return 200, file.read_bytes(), "image/png"


ONE_LOOK = "The studio is looking at a game already. Wait until that is done."
_models = None  # the pictures of what a game is made of, as they were asked for last: see `make_models`


def _looks_at(before, project, game_dir, tool, does):
    """Begin to let a tool make pictures of a game, one game at a time: (the answer, what was begun or what stands there). The answer comes at once."""
    if before and not before["until"]:
        return (409, {"ok": False, "reason": ONE_LOOK}), before
    since = factory_common._now()
    proc, said = _start_apart([tool + ".py", does, str(game_dir)], tool + "-")
    now = {"project": project, "variant": "", "since": since, "until": "", "said": said, "game": game_dir, "before": set()}
    _write_down(tool + ".json", now)
    threading.Thread(target=_until_closed, args=(proc, now), daemon=True).start()
    return (200, {"ok": True}), now


def make_models(project, game_dir):
    """Begin to make the pictures of what a game is made of. `games[].models.making` says how it goes on."""
    global _models
    with _opening:
        answer, _models = _looks_at(_models, project, game_dir, "models", "show")
    return answer


_styles = None  # the moments of a game in other styles, as they were asked for last: see `make_styles`


def make_styles(project, game_dir):
    """Begin to draw the moments of a game in every style that fits it. `games[].styles.making` says how it goes on."""
    global _styles
    with _opening:
        answer, _styles = _looks_at(_styles, project, game_dir, "styles", "again")
    return answer


def _trouble(now, made):
    """What the tool has said that did not work, "" while it is at work or when it has made something."""
    if not now["until"]:
        return ""
    try:
        lines = [line for line in now["said"].read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
    except OSError:
        lines = []
    trouble = [line for line in lines if line.startswith("PROBLEM")] or ([] if made else lines[-1:] or ["no message"])
    return trouble[0][:600] if trouble else ""


def _with_looks(games):
    """What is being made of them now, or could not be: `making`, and the tool's own `trouble`."""
    for game in games:
        now = _models
        if now and game["models"] and game["slug"] == now["project"]:
            until, trouble = now["until"], _trouble(now, game["models"]["made"])
            game["models"].update(making=not until or game["models"]["making"], trouble=trouble)
        now = _styles
        if game["styles"]:
            its = now and game["slug"] == now["project"]
            game["styles"].update(making=bool(its and not now["until"]), trouble=_trouble(now, game["styles"]["shown"]) if its else "")
    return games


def _pins(value):
    """The pins that came with their words, or None when they are none: each belongs to one side of the model (`step`), or to one of its poses."""
    if not isinstance(value, list) or len(value) > MOST_PINS:
        return None
    out = []
    for pin in value:
        if not isinstance(pin, dict) or not _is_text(pin.get("says")) or not pin["says"].strip() or len(pin["says"]) > MOST_PIN:
            return None
        x, y, step, pose = pin.get("x"), pin.get("y"), pin.get("step", 0), pin.get("pose", "")
        if not all(isinstance(n, (int, float)) and not isinstance(n, bool) and 0 <= n <= 1 for n in (x, y)):
            return None
        if not isinstance(step, int) or isinstance(step, bool) or not 0 <= step < 1000 or not _is_text(pose) or len(pose) > 60:
            return None
        out.append({"step": step, "pose": pose, "x": round(x, 4), "y": round(y, 4), "says": pin["says"].strip()})
    return out


def _seen_by_them(value):
    """(the bytes, the ending) of the picture that the page has drawn, or None when it is none."""
    found = re.fullmatch(r"data:image/(png|webp|jpeg);base64,([A-Za-z0-9+/]+={0,2})", value) if isinstance(value, str) else None
    try:
        raw = base64.b64decode(found[2], validate=True) if found else b""
    except (binascii.Error, ValueError):
        return None
    sound = raw.startswith({"png": b"\x89PNG\r\n\x1a\n", "jpeg": b"\xff\xd8\xff"}[found[1]]) if found and found[1] != "webp" else raw.startswith(b"RIFF") and raw[8:12] == b"WEBP"
    return (raw, "." + found[1].replace("jpeg", "jpg")) if sound and len(raw) <= MAX_SEEN else None


def _look_for_newer(over, srv):
    """Beside the server, until `over` is set: whether there is a newer studio. The network is asked at the start and then every few hours;
    what came since by another way, such as git in a window of the person's, is seen within a minute. So is a new server that did not start and was mended."""
    global _newer
    due = time.monotonic()
    while True:
        if time.monotonic() >= due:
            due += ASK_AGAIN
            newer.ask()
        _newer = newer.found()
        if _new_page == "fails" and (_on_disk() != _tried or time.monotonic() >= _try_at) and _can_start():  # somebody has mended it
            srv.newer = True
            return srv.shutdown()
        if over.wait(60):
            return


def _goes_on():
    """Can the studio go on by itself? Then this computer stays awake (tools/awake.py)."""
    def more():
        view = studio_view.build()
        return bool(_next(view)) or any(not agent["quiet"] for agent in view["working"])
    return awake.goes_on(running.read(), running.status(), more)


_keeper = None  # the thread that sees to it, while the page is served


def _awake():
    """For the page: what the person wants, how it stands (awake.Keeper), and when this computer slept although the studio would have gone on."""
    return {"how": running.awake(studio_view.sound_events()), "state": _keeper.state if _keeper else "", "asleep": awake.last_sleep(running.read())}


def _next(view):
    """What the studio does next, for the page. None when nobody can say."""
    try:
        return [{k: v for k, v in item.items() if k != "how"} for item in whats_next.items(view)["now"]]
    except Exception:  # noqa: BLE001  (the page still gets everything else)
        return None


def _call(view, found):
    """The last call to somebody who is not at the page, and a new one first when there is something worth it (tools/calls.py)."""
    try:
        if found is not None:
            calls.look(view, found, view["run"]["state"] == running.RESTING)
    except Exception:  # noqa: BLE001  (as above)
        pass
    return calls.last()


def _idle(view, found):
    """The games for which the studio has nothing left to do, so that it is the person's turn (tools/calls.py)."""
    try:
        return [] if found is None else calls.idle(view, found, view["run"]["state"] == running.RESTING)
    except Exception:  # noqa: BLE001  (as above)
        return []


def _studio():
    """Everything the page shows, as JSON."""
    view = studio_view.build()
    _with_looks(view["games"])
    _with_pulse(view["games"])
    found = _next(view)
    return _as_json({**view, "next": found or [], "call": _call(view, found), "idle": _idle(view, found), "plans": whats_next.plans(view), "awake": _awake(), "numbers": running.numbers(studio_view.sound_events()), "photos": photos.state(studio_view.sound_events()), "playing": playing(), "program": program(), "screen": screen(),
                     "current": _current(), "newer": _newer, "started": STARTED, "new_page": _new_page,
                     "page": str(_written(STATIC / "index.html"))}, allow_nan=False)


NO_START = "The newer studio is here, but its page does not start. So this one stays."


def _sentence(refused):
    """Why the tool said no, as a sentence for the page."""
    text = str(refused)
    return text[:1].upper() + text[1:] + ("" if text.endswith((".", "!", "?")) else ".")


def _is_text(value):
    """Text that a file and a program can be given: a NUL ends an argument, and half a character is none."""
    try:
        return isinstance(value, str) and "\0" not in value and value.encode("utf-8") is not None
    except UnicodeEncodeError:
        return False


def _as_json(obj, **how):
    # ASCII only, so half a character (a lone surrogate) in a title or a note cannot stop the answer
    return json.dumps(obj, **how).encode("ascii")


class Handler(BaseHTTPRequestHandler):
    server_version = "StudioDashboard/0.1"

    def log_message(self, fmt, *args):
        pass

    # -- helpers
    def _send(self, code, body, ctype="application/json; charset=utf-8", nocache=True, more=()):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if nocache:
            self.send_header("Cache-Control", "no-cache, no-store")
        for name, value in dict(more).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def end_headers(self):
        """Every answer ends its headers here, also one the library writes by itself, such as 501 for PUT."""
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")  # no other page may put these buttons under its own
        super().end_headers()

    def _json(self, code, obj):
        self._send(code, _as_json(obj))

    def _local_ok(self):
        """True when the call is for this computer and comes from this server's own page, or from no page.

        The port counts: another program's page on this computer is "localhost" too.
        """
        host = self.headers.get("Host")
        if _host_of(host) not in LOCAL_HOSTS:
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin.strip().lower() == "http://" + host.strip().lower()

    def _for_us(self):
        """False when a browser says that a page from somewhere else asks. Such a page gets no answer to read, but it could
        make this computer work: an image with the address of a route is enough. Another port of this computer is
        "same-site" there, and it is another page too."""
        return self.headers.get("Sec-Fetch-Site", "none").strip().lower() in ("same-origin", "none")

    def _address(self):
        try:
            return urlsplit(self.path)
        except ValueError:  # such as http://[
            return urlsplit("/no-address")

    # -- GET
    def do_GET(self):
        if not self._local_ok():
            return self._json(403, {"error": "forbidden host"})
        parts = self._address()
        if parts.path.startswith("/api/") and not self._for_us():
            return self._json(403, {"error": "forbidden origin"})
        what = "the studio could not be read" if parts.path == "/api/studio" else "the server had a problem"
        try:
            answer = self._read(parts)
        except Exception as e:  # noqa: BLE001  (the page says so and asks again; the server goes on, and its window stays quiet)
            answer = 500, _as_json({"error": "%s: %s: %s" % (what, type(e).__name__, e)})
        return self._send(*answer)

    do_HEAD = do_GET

    def _read(self, parts):
        """The answer to a GET: what _send takes."""
        if parts.path == "/api/studio":
            return 200, _studio()
        if parts.path == "/api/state":
            return 200, _as_json(studio_events.state(studio_view.sound_events()))
        if parts.path == "/api/events":
            try:
                limit = int(parse_qs(parts.query).get("limit", ["100"])[0])
            except ValueError:
                return 400, _as_json({"error": "bad limit"})
            limit = max(1, min(limit, 1000))
            return 200, _as_json({"events": studio_view.sound_events()[:-limit - 1:-1]})
        if parts.path == "/api/styles":
            return 200, _as_json(studio_view.gallery(STATIC))
        if parts.path == "/api/shelf":
            asked = parse_qs(parts.query).get("project", [""])[0]
            game_dir = studio_view.game_dir(asked) if asked else None
            return (404, _as_json({"error": "no such game"})) if asked and not game_dir else (200, _as_json(shelf.on_page(STATIC, game_dir)))
        if parts.path == "/api/picture":
            asked = parse_qs(parts.query)
            game_dir = studio_view.game_dir(asked.get("project", [""])[0])
            if "style" in asked or "star" in asked:
                name = studio_view.style_file(asked.get("style", [""])[0], asked.get("star", [""])[0])
                found = self._picture(game_dir if name else None, name)
                return found if found[0] != 200 else (*found, False, KEPT)  # its address says when it was made, and the card shows many of them
            if game_dir and asked.get("slow") == ["1"]:
                return slowest(game_dir)
            if game_dir and "moment" in asked:
                name = reached.picture_of(game_dir, asked["moment"][0])
                return self._picture(game_dir if name else None, name)
            piece, making = (asked.get(name, [""])[0] for name in ("piece", "making"))
            if game_dir and making:
                game_dir, piece = studio_view.copy_in_hand(game_dir, making), ""
                seen = game_dir and studio_view.seen_in(game_dir)
                if asked.get("film") != ["1"]:
                    return self._picture(game_dir if seen else None, seen and seen[0].relative_to(game_dir))
            one = album.of(game_dir).get(piece) if game_dir and piece else None  # the album says which files it has: nothing from outside leads to one
            if one:
                file = one["film" if asked.get("film") == ["1"] else "file"]
                return self._picture(game_dir if file else None, file)
            if game_dir and (piece or asked.get("sketch") == ["1"]):
                there = sketch.of(game_dir)
                game_dir = there and piece in ("", there["ticket"]) and there["copy"]  # whose picture comes into the album only when its copy goes
            return self._picture(game_dir, godot_run.film_of(game_dir).relative_to(game_dir) if game_dir and asked.get("film") == ["1"] else godot_run.LOOK)
        if parts.path == "/api/pulse":
            asked = parse_qs(parts.query)
            game_dir = studio_view.game_dir(asked.get("project", [""])[0])
            if not game_dir:
                return 404, _as_json({"error": "no such game"})
            its = {"live": live(game_dir)}
            if asked.get("live") != ["1"]:
                card, kinds = pulse.card(game_dir), weight.limits()["for"]
                its.update({"card": card, "slow": bool(_slow_file(game_dir, card)), "may": kinds[card["for"]]["takes"],
                            "kinds": [{"id": kind, "name": one["name"], "means": one["means"]} for kind, one in kinds.items()]})
            return 200, _as_json(its, allow_nan=False)
        if parts.path in ("/api/models", "/api/model"):
            asked = parse_qs(parts.query)
            game_dir = studio_view.game_dir(asked.get("project", [""])[0])
            if parts.path == "/api/models":
                return (200, _as_json(studio_view.models_of(game_dir), allow_nan=False)) if game_dir else (404, _as_json({"error": "no such game"}))
            name = studio_view.model_file(*(asked.get(k, [""])[0] for k in ("id", "version", "what")))
            return self._picture(game_dir if name else None, name)
        if parts.path == "/api/pointed":
            asked = parse_qs(parts.query)
            game_dir = studio_view.game_dir(asked.get("project", [""])[0])
            one = wish.everything().get(asked.get("wish", [""])[0]) if game_dir else None
            seen = one and one["project"] == asked["project"][0] and wish.seen_by_them(game_dir, one)
            return self._picture(game_dir if seen else None, seen and seen.relative_to(game_dir))
        if parts.path == "/api/draft":
            asked = parse_qs(parts.query)
            return self._draft(asked.get("project", [""])[0], asked.get("name", [""])[0])
        if parts.path == "/api/story":
            asked = parse_qs(parts.query)
            return self._story(asked.get("project", [""])[0], asked.get("draft", [""])[0])
        return self._static(parts.path)

    def _story(self, project, draft):
        """A way the story of a listed game could go, with what is new, changed, moved and gone in it."""
        game_dir = studio_view.game_dir(project)
        found = story.seen(game_dir, story.tickets_of(game_dir), draft) if game_dir and draft else None
        return (404, _as_json({"error": "no such story"})) if found is None else (200, _as_json(found))

    def _draft(self, project, name):
        """One of the pictures of how a listed game may look, and no other file."""
        game_dir = studio_view.game_dir(project)
        file = drafts.file_of(game_dir, name) if game_dir else None
        raw, wrong = drafts.sound(file) if file else (b"", True)
        return (404, _as_json({"error": "no picture"})) if wrong else (200, letters.dressed(raw), "image/svg+xml; charset=utf-8", True, DRAWN)

    def _picture(self, game_dir, name):
        """The one picture of a listed game, or of its sketch, or its film, and no other file: a link that lies in its place is not followed, and what
        is no picture stays here."""
        try:
            file = (game_dir / name).resolve() if game_dir else None
            if file and file == game_dir.resolve() / name:
                raw = file.read_bytes()
                if raw.startswith(b"\x89PNG\r\n\x1a\n"):
                    return 200, raw, "image/png"
                if raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
                    return 200, raw, "image/webp"
                if raw.startswith(b"\xff\xd8\xff") and re.fullmatch(r"W-[0-9a-f]{6}\.jpg", file.name):  # of a browser that writes no WebP
                    return 200, raw, "image/jpeg"
                if raw.startswith(b"RIFF") and raw[8:12] == b"WAVE" and file.name == studio_view.MODEL_FILES["sound"]:
                    return 200, raw, "audio/wav"
        except (OSError, RuntimeError):  # RuntimeError: links in a circle, in an older Python
            pass
        return 404, _as_json({"error": "no picture"})

    def _static(self, path):
        missing = 404, _as_json({"error": "not found"})
        if path in ("", "/"):
            path = "/index.html"
        if "\x00" in path or "\\" in path:
            return missing
        try:
            target = (STATIC / path.lstrip("/")).resolve()
            target.relative_to(STATIC.resolve())
            if not target.is_file():
                return missing
            body = target.read_bytes()
        except (ValueError, OSError):  # OSError: a name longer than a file's may be, too
            return missing
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        return (200, body, "image/webp", False, KEPT) if target.parent.name in ("styles", shelf.PICTURES) else (200, body, ctype)  # their addresses say how old they are

    def _drain_body(self):
        """Read and discard a refused request's body (bounded), then close.

        Answering before the body is read makes Windows reset the connection
        while the client is still sending, so the client never sees the answer
        (403, 404 or 400). A body larger than any that is meant for this page, or of
        no stated length, is not read: the connection is only closed.
        """
        self.close_connection = True
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return
        if 0 < length <= 2 * MAX_ANSWER:  # one that is a little too long gets its answer too
            self.rfile.read(length)

    # -- POST
    def do_POST(self):
        if not self._local_ok() or not self._for_us():  # a browser can be set to leave its Origin out
            self._drain_body()
            return self._json(403, {"error": "forbidden origin"})
        route = {"/api/gate": self._gate, "/api/request": self._request, "/api/experiment": self._experiment, "/api/answer": self._answer,
                 "/api/wish": self._wish, "/api/story": self._change_story, "/api/run": self._run, "/api/play": self._play,
                 "/api/program": self._make_program, "/api/models": self._look_at_models, "/api/styles": self._other_styles, "/api/wait": self._wait_for, "/api/pulse": self._runs_on, "/api/newer": self._bring}.get(self._address().path)
        if route is None or "?" in self.path:  # hooks/shell_words.py lets such an address through: with a question behind it one only reads
            self._drain_body()
            return self._json(404, {"error": "not found"})
        if self.headers.get("Origin") is None:  # a browser names the page with every click; curl and a script name none
            self._drain_body()
            return self._json(403, {"error": "only the person decides, with a click on the page, and this came from no page"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._drain_body()
            return self._json(400, {"error": "bad content-length"})
        if length <= 0 or length > {self._answer: MAX_ANSWER, self._wish: MAX_WISH}.get(route, MAX_BODY):
            self._drain_body()
            return self._json(400, {"error": "bad body size"})
        raw = self.rfile.read(length)
        if len(raw) < length:  # whoever sent it was cut off: what is there may be whole by chance, and is not all of it
            self.close_connection = True
            return self._json(400, {"error": "the body ended too early"})
        try:
            body = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return self._json(400, {"error": "invalid JSON"})
        if not isinstance(body, dict):
            return self._json(400, {"error": "body must be an object"})
        try:
            code, answer = route(body)
        except (question.Refused, story.Refused, weight.Refused, versions.Refused) as e:
            code, answer = 409, {"ok": False, "reason": _sentence(e)}
        except records.Busy as e:
            code, answer = 503, {"error": "another decision was being written the whole time, so this one was not (%s)" % e}
        except Exception as e:  # noqa: BLE001  (the person is told; a dropped connection tells them nothing)
            code, answer = 500, {"error": "the server had a problem: %s: %s" % (type(e).__name__, e)}
        try:
            self._json(code, answer)
        finally:  # also when the page was closed meanwhile
            if route == self._bring and code == 200:
                self.server.newer = True
                self.server.shutdown()  # this thread is not the one that it waits for

    # Each route gives back (HTTP status, the answer).

    def _request(self, body):
        project, rid, decision = body.get("project"), body.get("request"), body.get("decision")
        if not isinstance(project, str) or not SLUG_RE.match(project) or project == "studio":
            return 400, {"error": "invalid project"}
        if not records.is_request_id(rid):
            return 400, {"error": "invalid request"}
        if decision not in REQUEST_DECISIONS:
            return 400, {"error": "invalid decision"}
        reason, seen = body.get("reason", ""), body.get("seen")
        if not _is_text(reason) or len(reason) > studio_view.MAX_NOTE:
            return 400, {"error": "invalid reason"}
        if not records.is_fingerprint(seen):
            return 400, {"error": "invalid seen"}
        game_dir = studio_view.game_dir(project)
        if game_dir is None:
            return 404, {"error": "no such game"}
        return decide_request(game_dir, rid, decision, reason, seen)

    def _gate(self, body):
        project = body.get("project")
        gate = body.get("gate")
        decision = body.get("decision")
        note = body.get("note", "")
        if not isinstance(project, str) or not SLUG_RE.match(project) or project == "studio":
            return 400, {"error": "invalid project"}
        if gate not in studio_events.GATES:
            return 400, {"error": "invalid gate"}
        if not isinstance(decision, str) or decision not in studio_events.DECISIONS:
            return 400, {"error": "invalid decision"}
        if note is None:
            note = ""
        if not isinstance(note, str) or len(note) > studio_view.MAX_NOTE:
            return 400, {"error": "invalid note"}
        try:
            note.encode("utf-8")
        except UnicodeEncodeError:  # half a character: the log could not hold it
            return 400, {"error": "invalid note"}
        seen = body.get("seen")
        if not records.is_fingerprint(seen):  # the click counts for what the person read, and for nothing else
            return 400, {"error": "invalid seen"}
        summary = "Human %s: %s gate" % (
            {"approve": "approved", "reject": "rejected", "kill": "killed"}[decision], gate)
        if note.strip():
            summary += " (%s)" % note.strip()
        with _one_gate_at_a_time():
            def waits():
                return [w for w in studio_view.build()["waiting"] if (w["kind"], w["game"], w["id"]) == ("gate", project, gate)]
            now = waits()
            if [w["seen"] for w in now] != [seen]:
                return 409, {"ok": False, "reason": GATE_CHANGED if now else GATE_GONE}
            # The parts that this yes calls good enough, as the card said. Before the yes: when something stops in between, the card still waits
            if decision == "approve" and now[0]["parts"]:
                code, answer = _decide("game_map.py", "done", "--project-dir", str(studio_view.game_dir(project)), *(p["id"] for p in now[0]["parts"]))
                if code == 409 and [w["seen"] for w in waits()] != [seen]:  # it changed in this very moment: in plain words, as above
                    return 409, {"ok": False, "reason": GATE_CHANGED}
                if code != 200:
                    return code, answer
            ev = studio_events.emit(
                "gate.decided", summary, project=project, actor="human", control="C19",
                status="info", data=dict({"gate": gate, "decision": decision, "note": note},
                                         **({"parts": [p["id"] for p in now[0]["parts"]]} if decision == "approve" and now[0]["parts"] else {})))
        return 200, {"ok": True, "event": ev}

    def _experiment(self, body):
        project, eid, decision, seen = (body.get(k) for k in ("project", "experiment", "decision", "seen"))
        choice, reason = body.get("choice", ""), body.get("reason", "")
        if not isinstance(project, str) or not SLUG_RE.match(project) or project == "studio":
            return 400, {"error": "invalid project"}
        if isinstance(decision, str) and decision in TRIED_DECISIONS:
            game_dir = studio_view.game_dir(project)
            if not records.is_fingerprint(seen):
                return 400, {"error": "invalid seen"}
            return (404, {"error": "no such game"}) if game_dir is None else decide_tried(game_dir, TRIED_DECISIONS[decision], seen)
        if not records.is_experiment_id(eid):
            return 400, {"error": "invalid experiment"}
        if not isinstance(decision, str) or decision not in EXPERIMENT_DECISIONS:
            return 400, {"error": "invalid decision"}
        if decision == "decide" and not (isinstance(choice, str) and (
                choice == experiment_schema.NO_CHOICE or experiment_schema.VARIANT_ID.fullmatch(choice))):
            return 400, {"error": "invalid choice"}
        if decision != "approve" and not (_is_text(reason) and reason.strip() and len(reason) <= studio_view.MAX_NOTE):
            return 400, {"error": "invalid reason"}
        if not records.is_fingerprint(seen):
            return 400, {"error": "invalid seen"}
        game_dir = studio_view.game_dir(project)
        if game_dir is None:
            return 404, {"error": "no such game"}
        return decide_experiment(game_dir, eid, decision, choice, reason, seen)

    def _answer(self, body):
        qid, answers, seen = body.get("question"), body.get("answers"), body.get("seen")
        if not question.is_question_id(qid):
            return 400, {"error": "invalid question"}
        if not isinstance(answers, dict):
            return 400, {"error": "invalid answers"}
        if not records.is_fingerprint(seen):
            return 400, {"error": "invalid seen"}
        if not isinstance(body.get("at_once", False), bool):
            return 400, {"error": "invalid at_once"}
        said, now = question.answer(qid, answers, seen), question.everything()[qid]
        if body.get("at_once") and whats_next.is_yes(now, said["project"]):
            refused = running.set_plans(True)
            return 200, {"ok": True, **({"not_set": refused} if refused else {"at_once": True})}
        star = question.star_of(now)  # the click on a picture in a style: it is laid in already
        return 200, {"ok": True, **({"outcome": now["outcome"]} if now["state"] == question.CLOSED else {}), **({"star": star} if star else {})}  # the click has done all there was to do

    def _wish(self, body):
        project, text, kind = body.get("project", ""), body.get("text"), body.get("kind", "wish")
        title, about = body.get("title", ""), body.get("about", "")
        if not isinstance(project, str) or project not in ("", "studio") and not SLUG_RE.match(project):
            return 400, {"error": "invalid project"}
        for name, value in (("text", text), ("kind", kind), ("title", title), ("about", about)):
            if not isinstance(value, str):
                return 400, {"error": "invalid " + name}
        if project in ("", "studio"):
            project = "studio"
        elif studio_view.game_dir(project) is None:
            return 404, {"error": "no such game"}
        if kind == "picture":
            return self._about_picture(studio_view.game_dir(project) if project != "studio" else None, project, body)
        if kind == "model":
            return self._about_model(studio_view.game_dir(project), project, body)
        return 200, {"ok": True, "wish": wish.make(project, text, kind, title, about)}

    def _about_model(self, game_dir, project, body):
        """What they say about a model. What they have pinned stands in the words of the wish too: who reads only those misses nothing."""
        pins, seen = _pins(body.get("pins", [])), body.get("picture", "")
        picture = _seen_by_them(seen) if seen else None
        mid, _, version = body.get("about", "").partition(" ")[2].partition("/")
        one = next((m for m in studio_view.models_of(game_dir)["models"] if m["id"] == mid), None) if game_dir else None
        if pins is None or seen and not picture:
            return 400, {"error": "invalid " + ("pins" if pins is None else "picture")}
        if one is None or version and version not in [v["id"] for v in one["versions"]]:
            return 409, {"ok": False, "reason": "This is not there any more. Look at what the game is made of once more."}
        return self._said_with(pins, picture, game_dir / ".studio" / "models" / mid / "notes", project, body)

    def _said_with(self, pins, picture, folder, project, body, shows=""):
        """Writes down what they said, and lays what they saw into the folder, with the numbers on it, under the id of the wish."""
        text = "\n".join([body["text"].strip(), *("Pin %d: %s" % (n, pin["says"]) for n, pin in enumerate(pins, 1))]).strip()
        wid = wish.make(project, text, body["kind"], "", body["about"], shows)
        try:
            if picture:
                folder.mkdir(parents=True, exist_ok=True)
                records.write_atomic(folder / (wid + picture[1]), picture[0])
        except OSError:  # what they have said is written down all the same
            pass
        return 200, {"ok": True, "wish": wid}

    def _about_picture(self, game_dir, project, body):
        """What they have pointed at on a picture of their game. Which moment of the game it is, the studio looks up itself."""
        about = body.get("about", "")
        pins, seen, at, second = _pins(body.get("pins", [])), body.get("picture", ""), body.get("at", ""), body.get("second")
        picture, which = _seen_by_them(seen) if seen else None, about.partition(" ")[2]
        if pins is None or seen and not picture:
            return 400, {"error": "invalid " + ("pins" if pins is None else "picture")}
        if not _is_text(at) or not re.fullmatch(r"[0-9TZ:.+-]{0,40}", at):
            return 400, {"error": "invalid at"}
        if second is not None and (not isinstance(second, (int, float)) or isinstance(second, bool) or not 0 <= second < 3600):
            return 400, {"error": "invalid second"}
        shows = studio_view.seen_on(game_dir, which, at, second) if game_dir and about.startswith("picture ") and wish.ABOUT.fullmatch(about) else None
        if shows is None:
            return 409, {"ok": False, "reason": "This picture is not there any more. Point at a newer one."}
        return self._said_with(pins, picture, game_dir / wish.POINTED, project, body, shows)

    def _look_at_models(self, body):
        project = body.get("project")
        if not isinstance(project, str) or not SLUG_RE.match(project) or project == "studio":
            return 400, {"error": "invalid project"}
        game_dir = studio_view.game_dir(project)
        if game_dir is None:
            return 404, {"error": "no such game"}
        if "name" in body:
            model, name = body.get("id"), body["name"]
            if not _is_text(model) or not studio_view.MODEL_ID.fullmatch(model) or not _is_text(name) or len(name) > 200:
                return 400, {"error": "invalid name"}
            versions.name_it(game_dir, model, name)
            return 200, {"ok": True}
        return make_models(project, game_dir)

    def _other_styles(self, body):
        """The game in other styles, and the one of them that the person takes. An older game has to get them first."""
        project, style, do = body.get("project"), body.get("style", ""), body.get("do")
        if not isinstance(project, str) or not SLUG_RE.match(project) or project == "studio":
            return 400, {"error": "invalid project"}
        if do not in ("ask", "show", "take"):
            return 400, {"error": "invalid do"}
        game_dir = studio_view.game_dir(project)
        if game_dir is None:
            return 404, {"error": "no such game"}
        its = studio_view.in_styles(game_dir, project)
        if do == "ask":
            if its is not None:
                return 409, {"ok": False, "reason": "Your game can be drawn in other styles already."}
            code, answer = _decide("older.py", "ask", "--project-dir", str(game_dir), "--again")  # also when they have said no to it once
            if code == 200 and not older.how_far(game_dir)[0]:
                return 409, {"ok": False, "reason": "The studio has nothing to ask here. Say in your own words under \u201cTell the studio\u201d how your game shall look."}
            return code, answer
        if its is None:
            return 409, {"ok": False, "reason": "This game was begun before there were styles, and cannot be drawn in another one yet."}
        if do == "show":
            return make_styles(project, game_dir)
        if style not in [one["id"] for one in its["shown"]]:
            return 409, {"ok": False, "reason": "You have not seen your game in this style yet. Look at it first."}
        try:
            styles.take(game_dir, style)  # it writes that down itself (style.taken), with the fingerprint that C7 holds the star against
        except ValueError as e:
            return 409, {"ok": False, "reason": _sentence(e)}
        return 200, {"ok": True}

    def _wait_for(self, body):
        """They wait for one of the pictures of an open card that is still being drawn, so it is drawn next. It decides nothing."""
        qid, name = body.get("question"), body.get("look")
        its = question.everything().get(qid) if question.is_question_id(qid) else None
        pairs = {"%s-%s" % (Path(c["picture"]).stem, one): (Path(c["picture"]).stem, one) for f in its["fields"] for c in f["choices"] for one in c["styles"]} if its else {}
        if not isinstance(name, str) or name not in pairs:
            return 400, {"error": "invalid look"}
        game_dir = studio_view.game_dir(its["project"])
        if game_dir is None:
            return 404, {"error": "no such game"}
        styles.sooner(game_dir, pairs[name])
        return 200, {"ok": True}

    def _runs_on(self, body):
        """What the game shall run well on (C19, tools/weight.py)."""
        project, kind = body.get("project"), body.get("for")
        if not isinstance(project, str) or not SLUG_RE.match(project) or project == "studio":
            return 400, {"error": "invalid project"}
        if not isinstance(kind, str) or kind not in weight.KINDS:
            return 400, {"error": "invalid for"}
        game_dir = studio_view.game_dir(project)
        if game_dir is None:
            return 404, {"error": "no such game"}
        weight.runs_on(game_dir, kind)
        return 200, {"ok": True, "for": kind}

    def _change_story(self, body):
        project, sign = body.get("project"), body.get("sign")
        if not isinstance(project, str) or not SLUG_RE.match(project) or project == "studio":
            return 400, {"error": "invalid project"}
        if not isinstance(sign, str) or not sign:
            return 400, {"error": "invalid sign"}
        for name in ("do", "moment", "name", "text", "who", "feels", "says", "other", "before", "behind", "in"):
            if not _is_text(body.get(name, "")):
                return 400, {"error": "invalid " + name}
        if not isinstance(body.get("ways", []), list) or not all(_is_text(one) for one in body.get("ways", [])):
            return 400, {"error": "invalid ways"}
        game_dir = studio_view.game_dir(project)
        if game_dir is None:
            return 404, {"error": "no such game"}
        story.change(game_dir, body, sign)
        return 200, {"ok": True, "moment": story.id_of(body["name"]) if body.get("name") else body.get("moment", "")}

    def _run(self, body):
        do = body.get("do")
        if do in ("plans-at-once", "plans-ask-first", "wishes-at-once", "wishes-ask-first"):
            refused = (running.set_plans if do.startswith("plans") else running.set_wishes)(do.endswith("at-once"))
            return (409, {"ok": False, "reason": _sentence(refused)}) if refused else (200, {"ok": True})
        if do in ("awake-on", "awake-off", "awake-on-battery"):
            refused = running.set_awake(do[len("awake-"):])
            if _keeper:
                _keeper.again.set()
            return (409, {"ok": False, "reason": _sentence(refused)}) if refused else (200, {"ok": True})
        switch = {"numbers": running.set_numbers, "calls": running.set_calls, "quiet": running.set_quiet, "photos": running.set_photos}.get(str(do).rpartition("-")[0])
        if switch and do.endswith(("-on", "-off")):
            refused = switch(do.endswith("-on"))
            if switch is running.set_photos and not refused:  # the click itself: no agent comes this way, and nothing else starts either of them
                refused = photos.begin() if do.endswith("-on") else photos.end()
            return (409, {"ok": False, "reason": _sentence(refused)}) if refused else (200, {"ok": True})
        if do not in ("pause", "go-on"):
            return 400, {"error": "invalid do"}
        refused = running.pause() if do == "pause" else running.go_on()
        return (409, {"ok": False, "reason": refused}) if refused else (200, {"ok": True, "paused": running.paused()})

    def _play(self, body):
        project, variant = body.get("project"), body.get("variant", "")
        if not isinstance(project, str) or not SLUG_RE.match(project) or project == "studio":
            return 400, {"error": "invalid project"}
        if not isinstance(variant, str) or variant and not VARIANT.fullmatch(variant):
            return 400, {"error": "invalid variant"}
        is_sketch = body.get("sketch", False)
        if not isinstance(is_sketch, bool) or is_sketch and variant:
            return 400, {"error": "invalid sketch"}
        numbers = body.get("numbers", False)
        if not isinstance(numbers, bool):
            return 400, {"error": "invalid numbers"}
        game_dir = studio_view.game_dir(project)
        if game_dir is None:
            return 404, {"error": "no such game"}
        if is_sketch:
            there = sketch.of(game_dir)
            if not there:
                return 409, {"ok": False, "reason": NO_SKETCH}
            game_dir = there["copy"]
        return play(project, game_dir, variant, is_sketch, numbers)

    def _make_program(self, body):
        project = body.get("project")
        if not isinstance(project, str) or not SLUG_RE.match(project) or project == "studio":
            return 400, {"error": "invalid project"}
        game_dir = studio_view.game_dir(project)
        if game_dir is None:
            return 404, {"error": "no such game"}
        return make_program(project, game_dir)

    def _bring(self, body):
        global _newer, _new_page
        seen = body.get("seen")
        if not isinstance(seen, str) or not re.fullmatch("[0-9a-f]{40,64}", seen):
            return 400, {"error": "invalid seen"}
        try:
            newer.bring(seen)
        except newer.Refused as e:
            return 409, {"ok": False, "reason": str(e)}
        _newer, _new_page = newer.found(), "starting"
        if _can_start():
            return 200, {"ok": True}
        _new_page = "fails"
        return 409, {"ok": False, "reason": NO_START}


class Server(ThreadingHTTPServer):
    """One server on one port, never two.

    With the library's settings a second server can start on a port in use while the first goes
    on answering, and a click could land in another studio. On Windows that is still so when
    one of the two was started with --host 0.0.0.0, unless each asks for the port alone.
    """
    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False
    newer = False  # a newer studio was brought in, and a new server takes the place of this one

    def handle_error(self, request, client_address):
        """A page that was closed or loaded again before its answer came is no error: the window stays quiet."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)  # the library's own asks the network for this computer's name, and some Macs wait half a minute for it

    def verify_request(self, request, client_address):
        """Only this computer is answered, whatever --host says: another one can write "localhost" in its Host line."""
        return client_address[0].startswith("127.")


def make_server(host="127.0.0.1", port=8788):
    return Server((host, port), Handler)


def _runs_there(at, port):
    """The dashboard of this same studio on that port: True, or False when it was started before the studio was updated. None when it is
    something else. The folder of its tools and of its log say so."""
    mine = [studio_view._text(str(factory_common.TOOLS_DIR.parent), 600), studio_view._text(str(studio_events.trace_path()), 400)]
    conn = http.client.HTTPConnection(at, port, timeout=20)
    try:
        conn.request("GET", "/api/studio")
        told = json.loads(conn.getresponse().read())
        return bool(told.get("current")) if [told["studio"]["folder"], told["studio"]["trace"]] == mine else None
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None
    finally:
        conn.close()


def _when_it_ends(host, port):
    """A server on this port as soon as the one that is there has ended. None when the studio was updated meanwhile: this program is an old one
    then."""
    while True:
        time.sleep(2)
        try:
            srv = make_server(host, port)
        except OSError:
            continue
        if _current():
            return srv
        srv.server_close()
        return None


def _at_the_door(host, port, wait):
    """A server on this port. `wait`: the one before it has just closed its door. On Windows the port is free only when its last answers
    are out, and one that waits for the end of that one (_when_it_ends) may hold it for a moment."""
    ends = time.monotonic() + wait
    while True:
        try:
            return make_server(host, port)
        except OSError:
            if time.monotonic() >= ends:
                raise
            time.sleep(0.2)


def _the_new_one(host, port):
    """Start the server that lies on the disk now, in the place of this one, and wait for it. So it is a child of whoever started this one, and
    ends with it. Returns only when that one has failed soon, although it had shown that it can work: whether it was the port that it never got."""
    began, stopped = time.monotonic(), []
    new = subprocess.Popen([sys.executable, str(HERE / "server.py"), "--host", host, "--port", str(port), "--again"])
    before = signal.signal(signal.SIGTERM, lambda *_: (stopped.append(True), new.terminate()))
    while True:
        try:
            code = new.wait()
            break
        except KeyboardInterrupt:  # Ctrl-C reaches the new one too, and it ends
            stopped.append(True)
    if code == 0 or stopped or time.monotonic() - began > 2 * DOOR:
        raise SystemExit(code)
    signal.signal(signal.SIGTERM, before)
    return time.monotonic() - began >= DOOR


def main(argv=None):
    global _new_page, _tried, _try_at, _keeper
    ap = argparse.ArgumentParser(description="Seedworks Grove dashboard")
    ap.add_argument("--port", type=int, default=8788)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--open", action="store_true", help="open the page in the browser")
    ap.add_argument("--again", action="store_true", help="wait for the port: a server of this studio has just left it")
    ap.add_argument("--try", dest="only_try", action="store_true", help="show that this server can work, and end")
    args = ap.parse_args(argv)
    if not 0 <= args.port <= 65535:
        raise SystemExit("Port %d cannot be used: a port is a number up to 65535. Give --port another one, or leave it out." % args.port)
    if args.host not in LISTENS_ON:
        raise SystemExit("--host %s cannot be used: this server answers only the computer it runs on, whatever it listens on. Leave "
                         "--host out, and open http://127.0.0.1:%d/" % (args.host, args.port))
    # They say who started the server. A click is the person's all the same. And a click on "Fetch them" asks the library that the page names, and no pretended one.
    for name in ("STUDIO_ROLE", "STUDIO_PROJECT", "STUDIO_TICKET", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "STUDIO_PHOTOS_FROM", *factory_common.OTHER_AGENTS):
        os.environ.pop(name, None)
    # One root for the log and for the games: the two modules fall back differently without it.
    os.environ.setdefault("STUDIO_ROOT", str(factory_common.studio_root()))
    if args.only_try:
        _studio(), (STATIC / "index.html").read_bytes()
        return
    at = "127.0.0.1" if args.host == "0.0.0.0" else args.host  # 0.0.0.0 is an address to listen on, not one to open
    old = ""  # the page of a server from before an update. Nobody here can stop it, so the new one goes onto the next free port
    for port in range(args.port, min(args.port + PORTS, 65536)):
        page = "http://%s:%d/" % (at, port)
        try:
            srv = _at_the_door(args.host, port, DOOR if args.again else 0)
            break
        except OSError as e:
            why, there = e, _runs_there(at, port) if args.open else None
        if there:
            shown = screen() and webbrowser.open(page)
            print("The dashboard of this studio is running already, on %s%s\nThis one waits, and takes its place when it ends. Ctrl-C stops it." % (
                page, "  It opens in your browser now." if shown else ""), flush=True)
            args.open, old = False, ""
            try:
                srv = _when_it_ends(args.host, port)  # it may belong to a conversation that is closed before this one
            except KeyboardInterrupt:
                return
            if not srv:
                raise SystemExit("The studio was updated meanwhile, so this one does not take its place. Start it anew: python dashboard/server.py")
            break
        if there is None and not old:
            raise SystemExit("Port %d cannot be used (%s). Perhaps a dashboard is already running there: look at "
                             "%s, stop it, or give --port another number." % (port, why, page))
        old = old or page
    else:
        raise SystemExit("The studio was updated, but its old dashboard is still running on %s and no port behind it is free. Stop it." % old)
    if old:
        print("The studio was updated, and its old dashboard is still running on %s  Close that page: this is the new one." % old, flush=True)
    print("Dashboard on http://%s:%d/  (log: %s)\nLeave this window open while you use the page. Ctrl-C stops it." % (
        at, srv.server_address[1], studio_events.log_path()), flush=True)
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        print("Only this computer in the cloud can open that address: show the person a picture of the page.", flush=True)
    if args.open and screen():  # beside the server: some browsers hold up whoever opens them, and wait for the page themselves
        threading.Thread(target=webbrowser.open, args=("http://%s:%d/" % (at, srv.server_address[1]),), daemon=True).start()
    _take_up()
    while True:
        over = threading.Event()
        threading.Thread(target=_look_for_newer, args=(over, srv), daemon=True).start()
        _keeper = awake.Keeper(_goes_on, lambda: running.awake(studio_view.sound_events()))
        _keeper.start()
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            over.set()
            _keeper.end()
            srv.server_close()
        if srv.newer is not True:
            return
        print("A newer studio was brought in. The new dashboard takes the place of this one.", flush=True)
        port = srv.server_address[1]
        _try_at = time.monotonic() + 600 if _the_new_one(args.host, port) else float("inf")
        _new_page, _tried = "fails", _on_disk()
        try:
            srv = _at_the_door(args.host, port, DOOR)
        except OSError as e:
            raise SystemExit("Port %d cannot be used any more (%s), so there is no dashboard now. Start it anew: python dashboard/server.py" % (port, e))
        print("The new dashboard did not start, so this one goes on. Ctrl-C stops it.", flush=True)


if __name__ == "__main__":
    main()
