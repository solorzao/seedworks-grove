"""Tests for tools/demo_studio.py: the pretend studio (C16). Temp dirs only."""
import contextlib
import datetime
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import demo_studio  # noqa: E402
import studio_events  # noqa: E402
import studio_view  # noqa: E402


class TestDemoStudio(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = Path(holder.name).resolve()
        self.real = self.tmp / "real.jsonl"  # stands for the log of the person who runs it
        patch = mock.patch.dict(os.environ, STUDIO_EVENTS=str(self.real), STUDIO_ROLE="builder", STUDIO_PROJECT="mine")
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("STUDIO_ROOT", None)
        self.before = dict(os.environ)

    def make(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(demo_studio.main(["--out", str(self.tmp / "demo"), *args]), 0)
        self.assertEqual(dict(os.environ), self.before)
        self.assertFalse(self.real.exists(), "the real log was written")
        return out.getvalue()

    def look(self):
        root = self.tmp / "demo"
        with mock.patch.dict(os.environ, STUDIO_ROOT=str(root), STUDIO_EVENTS=str(root / ".studio" / "events.jsonl")):
            return studio_view.build()

    def test_the_full_studio_shows_every_state(self):
        said = self.make()
        self.assertIn("server.py\" --port %d" % demo_studio.PORT, said)
        self.assertNotEqual(demo_studio.PORT, 8787, "8787 is the real dashboard's")
        root = self.tmp / "demo"  # without these two settings the server would show the real studio, and decide there
        self.assertIn('$env:STUDIO_ROOT = "%s"; $env:STUDIO_EVENTS = "%s"' % (root, root / ".studio" / "events.jsonl"), said)
        got = self.look()
        self.assertEqual(got["studio"]["problems"], [])
        self.assertEqual([(g["slug"], g["stage_now"], g["waiting"]) for g in got["games"]],
                         [("block-drop", "slice", 3), ("rally", "concept", 0), ("lantern-maze", "slice", 0)])
        self.assertEqual([w["kind"] for w in got["waiting"]], ["gate", "request", "experiment"])
        game = got["game"]["block-drop"]
        self.assertEqual({r["status"] for r in game["requests"]["list"]}, {"draft", "approved", "rejected", "superseded"})
        self.assertTrue(all(game["tickets"]["by_stage"].values()), game["tickets"]["by_stage"])
        self.assertEqual([(e["status"], e["problem"]) for e in game["experiments"]["list"]],
                         [("ran", ""), ("abandoned", ""), ("decided", "")])
        self.assertEqual([r["verdict"] for r in game["checks"]["runs"]], ["INCOMPLETE", "FAIL", "PASS"])
        self.assertIn("One round.", game["gates"]["stages"]["slice"]["brief"])
        self.assertEqual([(got["agents"][role]["status"], got["agents"][role]["ticket"]) for role in ("builder", "tech-lead")],
                         [("working", "T-0005"), ("idle", "")])
        self.assertEqual(game["checks"]["bugs"], 1)
        self.assertTrue(got["game"]["lantern-maze"]["map"]["problems"])

    def test_the_log_is_in_order_and_ends_now(self):
        now = datetime.datetime(2026, 1, 3, 12, tzinfo=datetime.timezone.utc)
        times = [e["ts"] for e in studio_events.read_events(demo_studio.make(self.tmp / "demo", now=now))]
        self.assertEqual(times, sorted(times))
        self.assertEqual((times[0], times[-1]), ("2026-01-01T14:00:00.000000Z", "2026-01-03T12:00:00.000000Z"))

    def test_the_empty_studio(self):
        self.make("--empty")
        self.assertEqual(self.look()["games"], [])

    def test_a_byte_order_mark_in_the_real_studio_json_does_not_stop_it(self):
        (self.tmp / "studio.json").write_bytes(b"\xef\xbb\xbf" + (REPO / "studio.json").read_bytes())
        with mock.patch.object(demo_studio, "REPO", self.tmp):
            self.make("--empty")
        self.assertEqual(self.look()["studio"]["problems"], [])

    def test_a_folder_name_the_window_cannot_show_does_not_stop_it(self):
        with open(self.tmp / "window", "w", encoding="ascii") as window, contextlib.redirect_stdout(window):
            self.assertEqual(demo_studio.main(["--out", str(self.tmp / "\u65e5"), "--empty"]), 0)
        self.assertIn("--port %d" % demo_studio.PORT, (self.tmp / "window").read_text(encoding="ascii"))

    def test_the_hostile_game(self):
        self.make("--hostile")
        got = self.look()
        self.assertEqual(got["games"][-1]["title"], demo_studio.HOSTILE)
        self.assertEqual(sum(w["game"] == "awkward" for w in got["waiting"]), 3)

    def test_a_folder_with_something_in_it_is_refused(self):
        (self.tmp / "demo").mkdir()
        (self.tmp / "demo" / "mine.txt").write_text("keep", encoding="utf-8")
        with self.assertRaises(SystemExit) as stop:
            demo_studio.main(["--out", str(self.tmp / "demo")])
        self.assertIn("must be a new or empty folder", str(stop.exception))
        self.assertEqual([p.name for p in (self.tmp / "demo").iterdir()], ["mine.txt"])

    def test_the_real_studio_json_stays_as_it_is(self):
        before = (REPO / "studio.json").read_bytes()
        self.make()
        self.assertEqual((REPO / "studio.json").read_bytes(), before)
        self.assertEqual(len(json.loads((self.tmp / "demo" / "studio.json").read_text(encoding="utf-8"))["projects"]), 3)


if __name__ == "__main__":
    unittest.main()
