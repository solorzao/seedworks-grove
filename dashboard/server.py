#!/usr/bin/env python3
"""Seedworks Grove dashboard server (stdlib only).

Implements control C16 (event log, read side), C19 (gates: the human decision
button emits gate.decided) and C25 (requests: the human's yes or no runs
tools/request.py). Principles P5: Everything leaves evidence, P6: humans decide.

The two POST routes are the person's own clicks. No agent may call them: an
agent's call would be logged as the person's decision. The server cannot tell the
two apart. hooks/shell_guard.py stops an agent's command that calls them; for what
it does not see, this is a written rule (CONTROLS.md C19 and C25, .claude/agents/).

Usage: python dashboard/server.py [--port 8788] [--host 127.0.0.1]

Routes:
  GET  /              dashboard/static/index.html
  GET  /<file>        static files (path traversal rejected)
  GET  /api/state     derived board state (no-cache)
  GET  /api/events?limit=N
  GET  /api/studio    everything the page shows (tools/studio_view.py; read only), whether this server is
                      still the one that lies on the disk (current), and which page lies there (page)
  POST /api/gate      {project, gate, decision, note, seen} -> emits gate.decided
  POST /api/request   {project, request, decision, seen} -> runs `tools/request.py approve`
                      or `reject` and passes on what the tool says
`seen` is the fingerprint that came with the item the person read, and nothing is decided without
it. Both answer 409, and decide nothing, when the gate or the request says something else by now.
/api/state and /api/events leave out the tool calls from more than six hours ago, as the page does:
in time they are nearly the whole log. What /api/ answers to a GET goes to this server's own page and
to programs on this computer, not to a page from anywhere else.
"""
import argparse
import json
import mimetypes
import os
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
TOOLS = HERE.parent / "tools"
sys.path.insert(0, str(TOOLS))
import factory_common  # noqa: E402
import records  # noqa: E402
import studio_events  # noqa: E402
import studio_view  # noqa: E402

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}
LISTENS_ON = ("127.0.0.1", "localhost", "0.0.0.0")  # what --host may say
SLUG_RE = studio_view.SLUG_RE
MAX_BODY = 64 * 1024  # bytes: the longest note fits, also when JSON writes each of its characters as twelve (\ud83d\udc38)
REQUEST_DECISIONS = ("approve", "reject")
TOOL_WAIT = 60  # seconds an answer waits for tools/request.py
_deciding = threading.Lock()  # one request decision at a time


def _written(file):
    """When a file was written last. None when it is gone."""
    try:
        return os.stat(file).st_mtime_ns
    except OSError:
        return None


# The files that this server runs on, each as old as it was at the start. An update of the studio writes them anew, and the
# server goes on with what it had read, while the page that it hands out is the new one.
RUNS_ON = {file: _written(file) for file in [HERE / "server.py", *(f for f in TOOLS.glob("*.py") if f.stem in sys.modules)]}


def _host_of(value):
    """Hostname part of a Host header, lowercased."""
    if not value:
        return None
    value = value.strip().lower()
    if value.startswith("["):
        end = value.find("]")
        return value[:end + 1] if end != -1 else value
    return value.rsplit(":", 1)[0] if ":" in value else value


def _finish(proc):
    """Wait for a tool nobody waits for any more, then let the next decision in."""
    try:
        proc.communicate()
    finally:
        _deciding.release()


GATE_CHANGED = "Nothing was decided. What this gate shows has changed since you read it. Look at it again, then decide."
GATE_GONE = "Nothing was decided. This gate is not waiting for a decision any more."


def _one_gate_at_a_time():
    """Hold this while a gate is looked at and the decision is written, or two at the same instant would both count.

    A file (records.locked), because the other one can be a second server on the same studio. It lies beside the log's
    second copy, where git passes over it. Raises records.Busy when the turn does not come.
    """
    kept, copy, _ = factory_common.log_files()
    beside = copy or kept
    beside.parent.mkdir(parents=True, exist_ok=True)
    return records.locked(beside.with_name("gates"))


def decide_request(game_dir, rid, decision, seen):
    """Run `request.py approve|reject` as the person. Returns (HTTP status, the answer).

    `seen` is the version of the request that the person read; the tool refuses any other.

    A child process, so every rule stays the tool's own and its words come back unchanged.
    It gets this server's studio, and its log files when they were named to this server too, so
    both write to the same two. A tool that is too slow is left to finish, never stopped:
    stopping it half way could leave a request without its tickets. That is also why it runs
    apart from the server's window: Ctrl-C there, or closing the window, would otherwise reach
    the tool too.
    """
    if not _deciding.acquire(timeout=TOOL_WAIT):
        return 503, {"error": "another decision was still running after %d seconds, so this one was not started" % TOOL_WAIT}
    env = dict(os.environ)
    env.update({k: str(Path(env[k]).resolve()) for k in ("STUDIO_EVENTS", "STUDIO_TRACE") if env.get(k)},
               STUDIO_ROOT=str(factory_common.studio_root()), PYTHONIOENCODING="utf-8")
    try:
        proc = subprocess.Popen(
            [sys.executable, str(TOOLS / "request.py"), decision, "--project-dir", str(game_dir), rid, "--expect", seen],
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), start_new_session=os.name != "nt")
    except OSError as e:
        _deciding.release()
        return 500, {"error": "tools/request.py could not be started: %s" % e}
    try:
        out, err = proc.communicate(timeout=TOOL_WAIT)
    except subprocess.TimeoutExpired:
        threading.Thread(target=_finish, args=(proc,), daemon=True).start()
        return 504, {"error": "the tool has not finished, so it is not known whether anything changed"}
    except BaseException:
        threading.Thread(target=_finish, args=(proc,), daemon=True).start()
        raise
    _deciding.release()
    out, err = (raw.decode("utf-8", "replace").strip() for raw in (out, err))
    if proc.returncode == 0:
        return 200, {"ok": True, "lines": out.splitlines()}
    if err.startswith(("BLOCKED", "STOP")):
        return 409, {"ok": False, "reason": err}
    last = (err or out or "no message").splitlines()[-1]
    return 500, {"error": "tools/request.py stopped with an error: %s" % last}


def _as_json(obj, **how):
    # ASCII only, so half a character (a lone surrogate) in a title or a note cannot stop the answer
    return json.dumps(obj, **how).encode("ascii")


class Handler(BaseHTTPRequestHandler):
    server_version = "StudioDashboard/0.1"

    def log_message(self, fmt, *args):
        pass

    # -- helpers
    def _send(self, code, body, ctype="application/json; charset=utf-8", nocache=True):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if nocache:
            self.send_header("Cache-Control", "no-cache, no-store")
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
            return 200, _as_json({**studio_view.build(), "current": all(_written(file) == at for file, at in RUNS_ON.items()),
                                  "page": str(_written(STATIC / "index.html"))}, allow_nan=False)
        if parts.path == "/api/state":
            return 200, _as_json(studio_events.state(studio_view.sound_events()))
        if parts.path == "/api/events":
            try:
                limit = int(parse_qs(parts.query).get("limit", ["100"])[0])
            except ValueError:
                return 400, _as_json({"error": "bad limit"})
            limit = max(1, min(limit, 1000))
            return 200, _as_json({"events": studio_view.sound_events()[:-limit - 1:-1]})
        return self._static(parts.path)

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
        return 200, body, ctype

    def _drain_body(self):
        """Read and discard a refused request's body (bounded), then close.

        Answering before the body is read makes Windows reset the connection
        while the client is still sending, so the client never sees the answer
        (403, 404 or 400). A body larger than MAX_BODY, or of no stated length, is
        not read: the connection is only closed.
        """
        self.close_connection = True
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return
        if 0 < length <= MAX_BODY:
            self.rfile.read(length)

    # -- POST
    def do_POST(self):
        if not self._local_ok():
            self._drain_body()
            return self._json(403, {"error": "forbidden origin"})
        route = {"/api/gate": self._gate, "/api/request": self._request}.get(self._address().path)
        if route is None:
            self._drain_body()
            return self._json(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._drain_body()
            return self._json(400, {"error": "bad content-length"})
        if length <= 0 or length > MAX_BODY:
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
        except Exception as e:  # noqa: BLE001  (the person is told; a dropped connection tells them nothing)
            code, answer = 500, {"error": "the server had a problem: %s: %s" % (type(e).__name__, e)}
        return self._json(code, answer)

    # Each route gives back (HTTP status, the answer).

    def _request(self, body):
        project, rid, decision = body.get("project"), body.get("request"), body.get("decision")
        if not isinstance(project, str) or not SLUG_RE.match(project) or project == "studio":
            return 400, {"error": "invalid project"}
        if not records.is_request_id(rid):
            return 400, {"error": "invalid request"}
        if decision not in REQUEST_DECISIONS:
            return 400, {"error": "invalid decision"}
        seen = body.get("seen")
        if not records.is_fingerprint(seen):
            return 400, {"error": "invalid seen"}
        game_dir = studio_view.game_dir(project)
        if game_dir is None:
            return 404, {"error": "no such game"}
        return decide_request(game_dir, rid, decision, seen)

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
        try:
            with _one_gate_at_a_time():
                now = [w["seen"] for w in studio_view.build()["waiting"] if (w["kind"], w["game"], w["id"]) == ("gate", project, gate)]
                if now != [seen]:
                    return 409, {"ok": False, "reason": GATE_CHANGED if now else GATE_GONE}
                ev = studio_events.emit(
                    "gate.decided", summary, project=project, actor="human", control="C19",
                    status="info", data={"gate": gate, "decision": decision, "note": note})
        except records.Busy as e:
            return 503, {"error": "another decision was being written the whole time, so this one was not (%s)" % e}
        return 200, {"ok": True, "event": ev}


class Server(ThreadingHTTPServer):
    """One server on one port, never two.

    With the library's settings a second server can start on a port in use while the first goes
    on answering, and a click could land in another studio. On Windows that is still so when
    one of the two was started with --host 0.0.0.0, unless each asks for the port alone.
    """
    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False

    def handle_error(self, request, client_address):
        """A page that was closed or loaded again before its answer came is no error: the window stays quiet."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def verify_request(self, request, client_address):
        """Only this computer is answered, whatever --host says: another one can write "localhost" in its Host line."""
        return client_address[0].startswith("127.")


def make_server(host="127.0.0.1", port=8788):
    return Server((host, port), Handler)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Seedworks Grove dashboard")
    ap.add_argument("--port", type=int, default=8788)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args(argv)
    if not 0 <= args.port <= 65535:
        raise SystemExit("Port %d cannot be used: a port is a number up to 65535. Give --port another one, or leave it out." % args.port)
    if args.host not in LISTENS_ON:
        raise SystemExit("--host %s cannot be used: this server answers only the computer it runs on, whatever it listens on. Leave "
                         "--host out, and open http://127.0.0.1:%d/" % (args.host, args.port))
    # They say who started the server. A click is the person's all the same.
    for name in ("STUDIO_ROLE", "STUDIO_PROJECT", "STUDIO_TICKET", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", *factory_common.OTHER_AGENTS):
        os.environ.pop(name, None)
    # One root for the log and for the games: the two modules fall back differently without it.
    os.environ.setdefault("STUDIO_ROOT", str(factory_common.studio_root()))
    at = "127.0.0.1" if args.host == "0.0.0.0" else args.host  # 0.0.0.0 is an address to listen on, not one to open
    try:
        srv = make_server(args.host, args.port)
    except OSError as e:
        raise SystemExit("Port %d cannot be used (%s). Perhaps a dashboard is already running there: look at "
                         "http://%s:%d/, stop it, or give --port another number." % (args.port, e, at, args.port))
    print("Dashboard on http://%s:%d/  (log: %s)\nLeave this window open while you use the page. Ctrl-C stops it." % (
        at, srv.server_address[1], studio_events.log_path()), flush=True)
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        print("Only this computer in the cloud can open that address: show the person a picture of the page.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
