"""Tests for hooks/budget_guard.py: C14."""
import json
import unittest

from studio_case import Base


class BudgetTests(Base):
    def seed(self, n, ticket="T-0001", project="demo"):
        with open(self.events, "a", encoding="utf-8") as fh:
            for _ in range(n):
                fh.write(json.dumps({"type": "tool.used", "ticket": ticket, "project": project}) + "\n")

    def call(self, **env):
        return self.hook("budget_guard.py", {"hook_event_name": "PreToolUse", "tool_name": "Edit",
                         "tool_input": {}, "cwd": str(self.game)}, **env)

    def test_no_ticket_allows(self):
        self.seed(10)
        self.assertEqual(self.call().returncode, 0)

    def test_under_cap_allows(self):
        self.seed(2)
        self.assertEqual(self.call(STUDIO_TICKET="T-0001").returncode, 0)

    def test_at_cap_blocks_and_emits(self):
        self.seed(3)
        self.seed(5, ticket="T-0002")
        r = self.call(STUDIO_TICKET="T-0001")
        self.assertEqual(r.returncode, 2)
        self.assertIn("C14", r.stderr)
        ev = [e for e in self.log() if e["type"] == "budget.exceeded"]
        self.assertEqual(ev[0]["ticket"], "T-0001")
        self.assertEqual(self.call(STUDIO_TICKET="T-0009").returncode, 0)


if __name__ == "__main__":
    unittest.main()
