"""The studio that the tests of tickets, hooks and new games work in: a small one of their own in a temporary folder.

STUDIO_ROOT and STUDIO_EVENTS point there, so the real studio and its real log are never touched.
"""
import contextlib
import io
import json
import os
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import factory_common  # noqa: E402

GODOT = factory_common.godot_bin()  # the real one of this computer, or None
if GODOT:  # a studio that a test makes elsewhere has no .studio/godot.txt that would name it
    os.environ["GODOT_BIN"] = GODOT


def of_a_session(name):
    """True for a variable that tells a program which session started it. The tests ask as the person does, in a terminal of
    their own, also when an agent runs them."""
    return name.startswith("STUDIO_") or name in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", *factory_common.OTHER_AGENTS)


@contextlib.contextmanager
def a_run(session="run-1"):
    """In here a conversation runs the studio by itself, and nobody types into it."""
    import running
    with mock.patch.dict(os.environ, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID=session):
        factory_common.note_guards(session)
        assert running.begin() is None
        yield


def on_the_page(do):
    """What do() gives when the dashboard calls it, which runs outside of every conversation."""
    with mock.patch.dict(os.environ, {"CLAUDECODE": "", "CLAUDE_CODE_SESSION_ID": ""}):
        return do()


def answered(project, *about):
    """The number of a question about these things, which the person has answered on the dashboard."""
    import question
    qid = question.ask(project, {"title": "Shall it stay? %s" % (about,), "about": list(about), "then": "Do it.", "fields": [
        {"id": "x", "label": "Say it", "choices": [{"id": "yes", "label": "Yes"}, {"id": "no", "label": "No"}]}]})
    on_the_page(lambda: question.answer(qid, {"x": {"choice": "yes"}}))
    return qid


def remove_tree(folder):
    """git makes the files it keeps read-only, and Windows removes no such file."""
    for path, _, names in os.walk(str(folder)):
        for name in names:
            with contextlib.suppress(OSError):
                os.chmod(os.path.join(path, name), stat.S_IWRITE | stat.S_IREAD)
    shutil.rmtree(str(folder), ignore_errors=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studio-test-")).resolve()  # TEMP can hold a short name on Windows: RUNNER~1
        self.root = self.tmp / "studio"
        self.root.mkdir()
        (self.root / "studio.json").write_text(json.dumps(
            {"version": "0.1.0", "engine": "godot", "godot_version": "4.8.0",
             "budgets": {"tool_calls_per_ticket": 3}, "projects": []}), encoding="utf-8")
        shutil.copytree(REPO / "templates" / "docs", self.root / "templates" / "docs")
        self.events = self.tmp / "events.jsonl"
        self.env = {k: v for k, v in os.environ.items() if not of_a_session(k)}
        self.env.update(STUDIO_ROOT=str(self.root), STUDIO_EVENTS=str(self.events))
        self._saved = dict(os.environ)
        for k in list(os.environ):
            if of_a_session(k):
                del os.environ[k]
        os.environ.update(STUDIO_ROOT=str(self.root), STUDIO_EVENTS=str(self.events))
        self.game = self.tmp / "g" / "demo"
        for d in ("tests", "SimTests", "docs", "Assets/Sim", "tickets"):
            (self.game / d).mkdir(parents=True)
        (self.game / "game.json").write_text(json.dumps({"slug": "demo"}), encoding="utf-8")

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def log(self):
        if not self.events.exists():
            return []
        return [json.loads(l) for l in self.events.read_text(encoding="utf-8").splitlines() if l.strip()]

    def hook(self, script, payload, **extra_env):
        """What a hook answers, asked in this process: a program for every question would be most of the time of these tests.
        That a hook works as a program of its own, in any code page, is held by the tests that start one themselves
        (HookInputTests and OtherToolsBrokenTests in test_j_hook_failclosed.py, CommandTests in test_n_settings.py)."""
        given = io.TextIOWrapper(io.BytesIO(json.dumps(payload, ensure_ascii=False).encode("utf-8", "backslashreplace")), encoding="utf-8")
        out, err = (io.TextIOWrapper(io.BytesIO(), "utf-8", "backslashreplace", newline="", write_through=True) for _ in range(2))
        path, code = str(REPO / "hooks" / script), 0
        with mock.patch.multiple(sys, stdin=given, stdout=out, stderr=err, argv=[path], path=list(sys.path)), \
                mock.patch.dict(os.environ, dict(self.env, **extra_env), clear=True):
            try:
                runpy.run_path(path, run_name="__main__")
            except SystemExit as end:
                code = end.code or 0
        return subprocess.CompletedProcess([path], code, *(said.buffer.getvalue().decode("utf-8") for said in (out, err)))
