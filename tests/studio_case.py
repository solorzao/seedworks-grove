"""The studio that the tests of tickets, hooks and new games work in: a small one of their own in a temporary folder.

STUDIO_ROOT and STUDIO_EVENTS point there, so the real studio and its real log are never touched.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))


def of_a_session(name):
    """True for a variable that tells a program which session started it. The tests ask as the person does, in a terminal of
    their own, also when an agent runs them."""
    return name.startswith("STUDIO_") or name in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID")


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
        """Start a hook as Claude Code does: it is given UTF-8, and what it says is read as UTF-8. Another code page shows as \\xfc."""
        env = dict(self.env)
        env.update(extra_env)
        return subprocess.run([sys.executable, str(REPO / "hooks" / script)], input=json.dumps(payload, ensure_ascii=False),
                              capture_output=True, encoding="utf-8", errors="backslashreplace", env=env)
