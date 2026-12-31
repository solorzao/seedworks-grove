"""Tests for the first sketch of a game: its ticket, its copy, the stand-ins that try it (tools/sketch.py; C1, C12)."""
import contextlib
import io
import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import Base  # noqa: E402
import sketch  # noqa: E402
import ticket  # noqa: E402


class Sketches(Base):
    def ticket(self, number, kind="sketch", stage="ready"):
        tid = "T-%04d" % number
        (self.game / "tickets" / (tid + ".md")).write_text("---\nid: %s\ntitle: x\nstage: %s\nkind: %s\n---\n" % (tid, stage, kind), encoding="utf-8")
        return tid

    def copy(self, tid, inside=""):
        copy = self.game.parent / ".worktrees" / ("demo-" + tid) / inside
        copy.mkdir(parents=True)
        (copy / "game.json").write_text('{"slug": "demo"}', encoding="utf-8")
        return copy


class WhichTests(Sketches):
    def test_the_sketch_of_a_game_is_the_newest_that_is_done_and_whose_copy_is_there(self):
        self.assertIsNone(sketch.of(self.game))
        self.ticket(1, stage="done"), self.ticket(2, stage="done"), self.ticket(3, stage="done"), self.ticket(4, "code", "done")
        first, second = self.copy("T-0001"), self.copy("T-0002", "g/demo")
        self.copy("T-0004")
        self.assertEqual({"ticket": "T-0002", "copy": second, "done": ""}, sketch.of(self.game))
        shutil.rmtree(second)
        self.assertEqual(first, sketch.of(self.game)["copy"])
        self.ticket(1, stage="building")
        self.assertIsNone(sketch.of(self.game))

    def test_one_is_being_made_from_ready_to_review(self):
        for stage, there in (("backlog", False), ("ready", True), ("building", True), ("review", True), ("done", False), ("blocked", False)):
            self.ticket(1, stage=stage)
            self.assertEqual({"ticket": "T-0001", "stage": stage, "since": ""} if there else None, sketch.making(self.game), stage)
        self.ticket(1, "code", "building")
        self.assertIsNone(sketch.making(self.game))

    def test_the_command_line_makes_no_ticket_of_this_kind(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            ticket.main(["new", "--project-dir", str(self.game), "--title", "x", "--kind", "sketch"])
        self.assertEqual([], list((self.game / "tickets").iterdir()))


if __name__ == "__main__":
    unittest.main()
