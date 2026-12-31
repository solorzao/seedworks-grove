"""The real Claude Code with a pretended model, for tests/test_r_real_claude.py: a server on this computer that speaks as much of the Messages API as
Claude Code asks for and says what the test has written down for it. No account, no key, no cost, and nothing leaves the computer.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import godot_run  # noqa: E402

NAME = "claude-opus-4-6"
# What a program needs of its computer. Nothing else gets to Claude Code: a session that starts these tests has an account in its environment
FROM_HERE = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "TMPDIR", "TEMP", "TMP", "USERPROFILE", "USERNAME", "HOMEDRIVE", "HOMEPATH",
             "APPDATA", "LOCALAPPDATA", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "PROGRAMFILES", "PROGRAMFILES(X86)",
             "PROGRAMW6432", "PROGRAMDATA", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "OS",
             "LD_LIBRARY_PATH")
QUIET = {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1", "DISABLE_TELEMETRY": "1", "DISABLE_ERROR_REPORTING": "1",
         "DISABLE_BUG_COMMAND": "1", "CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL": "1", "CLAUDE_CODE_IDE_SKIP_AUTO_INSTALL": "1"}


def say(text):
    return {"type": "text", "text": text}


def call(tool, **given):
    return {"type": "tool_use", "name": tool, "input": given}


def shell(command, **given):
    """A command, by the tool that Claude Code offers on this computer: PowerShell where Windows has no Git Bash."""
    return call("Bash|PowerShell", command=command, **given)


def cut(value, most=600):
    value = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return value if len(value) <= most else "%s ... (%d characters)" % (value[:most], len(value))


def parts(message):
    content = message.get("content")
    return [say(content)] if isinstance(content, str) else [part for part in content or [] if isinstance(part, dict)]


def words(part):
    """The text of a part of a message, also of what a tool gave back."""
    if part.get("type") == "tool_result":
        return "\n".join(map(words, parts(part)))
    return part.get("text") or ""


class Asked:
    """One request: when it came, for whom, and what is new in it."""

    def __init__(self, path, body):
        self.at, self.path, self.body, self.answer = time.time(), path, body, None
        messages = body.get("messages") or []
        last = max((i for i, m in enumerate(messages) if m.get("role") == "assistant"), default=-1)
        self.new = [part for m in messages[last + 1:] if m.get("role") != "assistant" for part in parts(m)]
        self.all = "\n".join(words(part) for m in messages for part in parts(m))
        self.said = "\n".join(map(words, self.new))
        self.tools = [tool.get("name") for tool in body.get("tools") or []]


class Model:
    """Each line of talk is known by a word that stands in it, and gets its steps one after the other: lists of `say` and `call`,
    or a function that gives such a list, and takes as long as it wants."""

    def __init__(self):
        self.asked, self.steps, self.lock = [], {}, threading.Condition()
        model = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                try:
                    body = json.loads(raw)
                except ValueError:
                    body = {}
                model.reply(self, body if isinstance(body, dict) else {})

            def do_GET(self):
                model.reply(self, {})

            do_HEAD = do_CONNECT = do_PUT = do_DELETE = do_GET

        class Server(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, *args):  # Claude Code was ended in the middle of an answer
                pass

        self.server = Server(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d" % self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def will(self, word, *steps):
        """What it answers from now on where `word` stands."""
        with self.lock:
            self.steps.setdefault(word, []).extend(steps)

    def wait(self, which, limit, since=0):
        """The first request, counted from `since`, that `which` is true for, or None when there is none within the limit."""
        ends = time.monotonic() + limit
        with self.lock:
            while True:
                found = next((one for one in self.asked[since:] if which(one)), None)
                if found or time.monotonic() >= ends:
                    return found
                self.lock.wait(min(1, max(0.01, ends - time.monotonic())))

    def reply(self, handler, body):
        asked = Asked(handler.command + " " + handler.path, body)
        messages = handler.command == "POST" and handler.path.split("?")[0].endswith("/v1/messages")
        with self.lock:
            if not messages:
                asked.answer = "nothing"
            elif asked.tools:  # the newest word that stands in it, so that an agent and what it was asked for are told apart
                word = max((w for w in self.steps if w in asked.all), key=asked.all.rfind, default=None)
                asked.answer = self.steps[word].pop(0) if word and self.steps[word] else [say("Done.")]
            else:
                asked.answer = [say("ok")]
            self.asked.append(asked)
            number = len(self.asked)
            self.lock.notify_all()
        if not messages:
            counts = "count_tokens" in handler.path
            said = {"input_tokens": 100} if counts else {"type": "error", "error": {"type": "not_found_error", "message": "not here"}}
            return self.send(handler, 200 if counts else 404, "application/json", json.dumps(said).encode())
        asked.answer = asked.answer() if callable(asked.answer) else asked.answer
        blocks = [dict(block, id="toolu_%04d%04d" % (number, i), name=next((n for n in block["name"].split("|") if n in asked.tools), block["name"]))
                  if block["type"] == "tool_use" else block for i, block in enumerate(asked.answer)]
        why = "tool_use" if any(block["type"] == "tool_use" for block in blocks) else "end_turn"
        message = {"id": "msg_%06d" % number, "type": "message", "role": "assistant", "model": body.get("model") or NAME, "content": [],
                   "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 100, "output_tokens": 10}}
        if not body.get("stream"):
            return self.send(handler, 200, "application/json", json.dumps(dict(message, content=blocks, stop_reason=why)).encode())
        lines = [{"type": "message_start", "message": message}]
        for i, block in enumerate(blocks):
            tool = block["type"] == "tool_use"
            whole = {"type": "input_json_delta", "partial_json": json.dumps(block["input"])} if tool else dict(block, type="text_delta")
            lines += [{"type": "content_block_start", "index": i, "content_block": dict(block, input={}) if tool else say("")},
                      {"type": "content_block_delta", "index": i, "delta": whole},
                      {"type": "content_block_stop", "index": i}]
        lines += [{"type": "message_delta", "delta": {"stop_reason": why, "stop_sequence": None}, "usage": {"output_tokens": 10}},
                  {"type": "message_stop"}]
        self.send(handler, 200, "text/event-stream", "".join("event: %s\ndata: %s\n\n" % (line["type"], json.dumps(line)) for line in lines).encode())

    @staticmethod
    def send(handler, code, kind, said):
        try:
            handler.send_response(code)
            handler.send_header("Content-Type", kind)
            handler.send_header("Content-Length", str(len(said)))
            handler.end_headers()
            if handler.command != "HEAD":
                handler.wfile.write(said)
        except OSError:  # Claude Code was ended meanwhile
            pass

    def story(self):
        """What came, for a test that is red."""
        with self.lock:
            asked = list(self.asked)
        lines = []
        for i, one in enumerate(asked, 1):
            at = time.strftime("%H:%M:%S", time.gmtime(one.at))
            lines.append("%d. %s %s, model %s, %d tools" % (i, at, one.path, one.body.get("model"), len(one.tools)))
            for part in one.new:  # of what it tells every conversation, only what our hooks have said is of interest
                text = words(part)
                own = part.get("type") != "tool_result" and text.startswith("<system-reminder>") and "hook" not in text[:80]
                lines += [] if own else ["   %s: %s" % ("result" if part.get("type") == "tool_result" else "said", cut(text, 1200))]
            lines.append("   answered: " + ("not yet" if callable(one.answer) else cut(one.answer)))
        return "\n".join(lines)


def program():
    """The program itself. npm puts a command file in front of it on Windows, and whoever ends that one leaves Claude Code there."""
    found = shutil.which("claude")
    behind = found and Path(found).parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
    return str(behind) if found and os.name == "nt" and Path(found).suffix.lower() != ".exe" and behind.is_file() else found


def version(claude):
    try:
        said = subprocess.run([claude, "--version"], capture_output=True, timeout=60, env=environment(**QUIET)).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return ()
    found = re.match(r"(\d+)\.(\d+)\.(\d+)", said.strip())
    return tuple(map(int, found.groups())) if found else ()


def environment(**more):
    return dict({k: v for k, v in os.environ.items() if k.upper() in FROM_HERE}, **more)


class Claude:
    """Claude Code in a studio, started as the app does it: messages as JSON on its input, and what it does as JSON on its output."""

    def __init__(self, claude, studio, folder, model, mode="auto"):
        settings = folder / "claude"
        settings.mkdir(parents=True)
        (settings / ".claude.json").write_text(json.dumps({"hasCompletedOnboarding": True, "projects": {
            name: {"hasTrustDialogAccepted": True} for name in (str(studio), studio.as_posix())}}), encoding="utf-8")
        # Whatever wants to leave this computer all the same comes to the pretended model too, and gets a no
        self.env = environment(CLAUDE_CONFIG_DIR=str(settings), ANTHROPIC_BASE_URL=model.url, ANTHROPIC_API_KEY="sk-ant-made-up",
                               HTTPS_PROXY=model.url, HTTP_PROXY=model.url, NO_PROXY="127.0.0.1,localhost", CLAUDE_CODE_ENTRYPOINT="claude-desktop",
                               CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS="0", BROWSER="true", PYTHONDONTWRITEBYTECODE="1", **QUIET)
        self.lines, self.came = [], threading.Condition()
        self.errors = open(folder / "claude-errors.txt", "w+b")
        self.process = subprocess.Popen(
            [claude, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--permission-mode", mode,
             "--permission-prompt-tool", "stdio", "--strict-mcp-config", "--model", NAME],
            cwd=str(studio), env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors)
        # No group of its own: whoever ends the test by force, as side_by_side.py does it, ends Claude Code too, and its bell follows it
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def read(self):
        for line in self.process.stdout:
            with self.came:
                self.lines.append(line.decode("utf-8", "replace").rstrip())
                self.came.notify_all()

    def send(self, line):
        try:
            self.process.stdin.write(json.dumps(line).encode() + b"\n")
            self.process.stdin.flush()
        except OSError:  # it has ended. The test sees that when it waits for what comes of this, and tells what was printed
            pass

    def say(self, text):
        self.send({"type": "user", "message": {"role": "user", "content": [say(text)]}})

    def questions(self):
        """What it has asked in its window so far."""
        return [line for line in self.told() if line.get("type") == "control_request" and line["request"].get("subtype") == "can_use_tool"]

    def mode(self, name):
        """The person switches the mode of the window."""
        self.send({"type": "control_request", "request_id": "mode", "request": {"subtype": "set_permission_mode", "mode": name}})

    def end(self, limit=30):
        """The ordinary end, as a program asks for it that has started it. True when it has ended within the limit."""
        self.send({"type": "control_request", "request_id": "end", "request": {"subtype": "end_session"}})
        return self.ended(limit)

    def told(self):
        """What it has put out so far."""
        with self.came:
            lines = list(self.lines)
        return [json.loads(line) for line in lines if line.startswith("{")]

    def ended(self, limit):
        try:
            self.process.wait(limit)
            return True
        except subprocess.TimeoutExpired:
            return False

    def kill(self):
        """By force, and only this one program: what it has started is not told."""
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/PID", str(self.process.pid)], capture_output=True)
        else:
            self.process.kill()
        self.ended(20)

    def close(self):
        """Whatever happened: nothing of it goes on."""
        if self.process.poll() is None:
            godot_run._end(self.process) if os.name == "nt" else self.kill()
        self.reader.join(5)
        for pipe in (self.process.stdin, self.process.stdout):
            try:
                pipe.close()
            except OSError:
                pass
        self.errors.close()

    def story(self):
        self.errors.flush()
        self.errors.seek(0)
        with self.came:
            lines = list(self.lines)
        errors = cut(self.errors.read().decode("utf-8", "replace"), 6000)
        return "\n".join([*(cut(line, 900) for line in lines), "--- on its other output:", errors])
