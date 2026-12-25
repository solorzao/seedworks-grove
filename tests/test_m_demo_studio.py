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
        patch = mock.patch.dict(os.environ, STUDIO_EVENTS=str(self.real), STUDIO_ROLE="builder", STUDIO_PROJECT="mine",
                                CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="abc")
        patch.start()
        self.addCleanup(patch.stop)
        for key in ("STUDIO_ROOT", "STUDIO_TRACE"):
            os.environ.pop(key, None)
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
        with mock.patch.dict(os.environ, STUDIO_ROOT=str(root), STUDIO_EVENTS=str(root / "log" / "events.jsonl"),
                             STUDIO_TRACE=str(root / ".studio" / "trace.jsonl")):
            return studio_view.build()

    def test_the_full_studio_shows_every_state(self):
        said = self.make()
        self.assertIn("server.py\" --port %d" % demo_studio.PORT, said)
        self.assertNotEqual(demo_studio.PORT, 8787, "8787 is the real dashboard's")
        root = self.tmp / "demo"  # without these three settings the server would show the real studio, and decide there
        self.assertIn('$env:STUDIO_ROOT = "%s"; $env:STUDIO_EVENTS = "%s"; $env:STUDIO_TRACE = "%s"\n'
                      % (root, root / "log" / "events.jsonl", root / ".studio" / "trace.jsonl"), said)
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
        self.assertEqual({role: agent["status"] for role, agent in got["agents"].items()},
                         {"builder": "working", "qa": "working", "tech-lead": "idle"})
        self.assertEqual([(w["role"], w["project"], w["ticket"], w["summary"], w["quiet"]) for w in got["working"]],
                         [("qa", "block-drop", "T-0008", "Read World.cs", True), ("builder", "block-drop", "T-0005", "Edit World.cs", False),
                          ("builder", "block-drop", "T-0006", "Edit Pieces.cs", False)])
        self.assertEqual([t["stage"] for t in game["tickets"]["list"] if t["id"] in ("T-0005", "T-0006", "T-0008")],
                         ["building", "building", "qa"])
        self.assertEqual(game["checks"]["bugs"], 1)
        self.assertTrue(got["game"]["lantern-maze"]["map"]["problems"])

    def test_the_two_logs_are_in_order_and_end_now(self):
        now = datetime.datetime(2026, 1, 3, 12, tzinfo=datetime.timezone.utc)
        kept, trace = (studio_events.read_events(path) for path in demo_studio.make(self.tmp / "demo", now=now))
        self.assertEqual({e["type"] for e in trace}, {"agent.started", "agent.stopped", "check.run", "tool.used"})
        self.assertEqual({e["type"] for e in kept} & set(studio_events.TRACE_TYPES), set())
        times = [[e["ts"] for e in log] for log in (kept, trace)]
        self.assertEqual(times, [sorted(log) for log in times])
        self.assertEqual((min(sum(times, [])), max(sum(times, []))), ("2026-01-01T14:00:00.000000Z", "2026-01-03T12:00:00.000000Z"))
        # a check that was run between two gates is still between them: the times go through both files
        both = [e["type"] for e in studio_events.in_order(kept, trace) if e["project"] == "block-drop"]
        self.assertLess(both.index("gate.decided"), both.index("check.run"))
        self.assertLess(both.index("check.run"), len(both) - 1 - both[::-1].index("gate.requested"))

    def test_nothing_happened_twice(self):
        """The log has a second copy (.studio/kept.jsonl). With the times that its lines had at first, each event was there twice,
        a game was made again after its own history, and all of that seemed to be from a log that nobody had saved."""
        log, _ = demo_studio.make(self.tmp / "demo")
        self.assertEqual((self.tmp / "demo" / ".studio" / "kept.jsonl").read_bytes(), log.read_bytes())
        made = [e["project"] for e in self.look()["recent"] if e["type"] == "project.created"]
        self.assertEqual(sorted(made), sorted(set(made)))

    def test_its_tools_do_not_hear_who_runs_it(self):
        """They refuse a person's decision to an agent, and to Claude Code where the studio's guards do not run."""
        real, heard = demo_studio.request_tool.approve, []

        def approve(*args, **kwargs):
            heard.append(sorted(k for k in os.environ if k.startswith("STUDIO_") or k in demo_studio.SESSION))
            return real(*args, **kwargs)
        with mock.patch.object(demo_studio.request_tool, "approve", approve):
            self.make()
        self.assertEqual(heard, [["STUDIO_EVENTS", "STUDIO_ROOT", "STUDIO_TRACE"]] * 2)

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
        projects = json.loads((self.tmp / "demo" / "studio.json").read_text(encoding="utf-8"))["projects"]
        self.assertEqual([p["path"] for p in projects], ["games/block-drop", "games/rally", "games/lantern-maze"])  # as new_game.py lists one of the studio's own


if __name__ == "__main__":
    unittest.main()
