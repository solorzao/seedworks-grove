"""Words that must stay in step with the code for the dashboard (C16, C19, C25)."""
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS = sorted((ROOT / ".claude" / "agents").glob("*.md"))
ROUTES = ("POST /api/gate", "POST /api/request")


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


class DashboardWords(unittest.TestCase):
    def test_every_agent_is_told_that_the_two_routes_are_the_persons(self):
        self.assertEqual(len(AGENTS), 6)
        for path in AGENTS:
            text = path.read_text(encoding="utf-8")
            self.assertIn("Never call the dashboard's `POST /api/gate` or `POST /api/request` (C19, C25).", text, path.name)

    def test_the_registry_names_each_route_on_its_control(self):
        rows = {line.split("|")[1].strip(): line for line in read("CONTROLS.md").splitlines() if line.startswith("| C")}
        self.assertIn("`POST /api/gate`", rows["C19"])
        self.assertIn("`POST /api/request`", rows["C25"])
        self.assertIn("cannot\n  tell an agent's shell command from the person's click", read("CONTROLS.md"))

    def test_the_command_and_the_skill_know_about_a_decision_on_the_page(self):
        self.assertIn("`POST /api/gate`", read(".claude", "commands", "gate.md"))
        self.assertIn("`POST /api/request`", read(".claude", "skills", "refine-request", "SKILL.md"))

    def test_a_gate_brief_counts_the_checks_the_page_counts(self):
        """Health leaves out what a builder's copy of the game gave; a brief beside it must not say otherwise."""
        self.assertIn("events for C7/C8/C9 whose `data.game_dir` is the game's own folder", read(".claude", "agents", "producer.md"))

    def test_the_layout_lists_every_route_the_server_has(self):
        server, plan = read("dashboard", "server.py"), read("PLAN.md")
        for route in set(re.findall(r'"(/api/\w+)"', server)):
            self.assertIn(route, plan)
        for route in ROUTES:
            self.assertRegex(server.split('"""')[1], r"(?m)^  %s\s" % route)
        self.assertIn("studio_view.py", plan)
        self.assertIn("data.run", plan)

    def test_the_plans_say_what_is_so_now(self):
        for name in ("2026-12-20-request-refinement.md", "2026-12-20-request-refinement-design.md"):  # both had no yes on the page
            self.assertIn("`docs/plans/2026-12-21-dashboard-design.md`", read("docs", "plans", name), name)
        self.assertIn("`/new-game` refuses a list it cannot read", read("docs", "plans", "2026-12-21-dashboard-design.md"))

    def test_the_readme_commands_exist(self):
        self.assertIn("python tools/demo_studio.py --out", read("README.md"))
        got = subprocess.run([sys.executable, str(ROOT / "tools" / "demo_studio.py"), "--help"], capture_output=True, text=True)
        self.assertEqual(got.returncode, 0)
        self.assertIn("--out", got.stdout)


if __name__ == "__main__":
    unittest.main()
