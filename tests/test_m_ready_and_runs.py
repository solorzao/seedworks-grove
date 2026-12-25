"""Tests for the two small doors the dashboard needs in other tools: request.approval_problems
(is this draft ready for the person's yes? C25) and the run id on check.run events (C16).
Temp dirs only.
"""
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from test_h_request_tool import ToolBase  # noqa: E402
import checks  # noqa: E402
import request as request_tool  # noqa: E402


class TestApprovalProblems(ToolBase):
    def test_an_empty_draft_says_what_is_missing(self):
        rid = self.new()
        problems, old = request_tool.approval_problems(self.game, rid, self.read(rid))
        self.assertIn("'goal' must be a non-empty string", problems)
        self.assertIsNone(old)

    def test_a_ready_draft_has_no_problems_and_asking_changes_nothing(self):
        rid = self.new()
        req = self.fill(rid)
        files, events = self.snapshot(), self.log()
        self.assertEqual(request_tool.approval_problems(self.game, rid, req), ([], None))
        self.assertEqual((self.snapshot(), self.log()), (files, events))


class TestRunId(ToolBase):
    def run_checks(self):
        self.call(checks.main, [str(self.game), "--controls", "C25,C28"])
        return [e["data"]["run"] for e in self.events_of("check.run")]

    def test_one_run_has_one_id_and_the_next_run_another(self):
        first = self.run_checks()
        self.assertEqual(len(first), 2)
        self.assertEqual(len(set(first)), 1)
        self.assertTrue(re.fullmatch(r"[0-9a-f]{32}", first[0]))
        self.assertEqual(self.events_of("check.run")[0]["data"]["controls"], ["C25", "C28"])  # known from the first event on
        self.assertEqual(len(set(self.run_checks())), 2)


if __name__ == "__main__":
    unittest.main()
