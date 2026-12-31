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
    def test_every_agent_is_told_that_the_buttons_are_the_persons(self):
        self.assertEqual(len(AGENTS), 6)
        for path in AGENTS:
            text = path.read_text(encoding="utf-8")
            self.assertIn("Never call an address of the dashboard, but to read (C19, C25, C27).", text, path.name)

    def test_the_registry_names_each_route_on_its_control(self):
        rows = {line.split("|")[1].strip(): line for line in read("CONTROLS.md").splitlines() if line.startswith("| C")}
        self.assertIn("`POST /api/gate`", rows["C19"])
        self.assertIn("`POST /api/request`", rows["C25"])
        self.assertIn("cannot\n  tell an agent's shell command from the person's click", read("CONTROLS.md"))

    def test_the_command_and_the_skill_know_about_a_decision_on_the_page(self):
        self.assertIn("The human may also decide on the dashboard.", read(".claude", "skills", "gate", "SKILL.md"))
        self.assertIn("The person may also say yes or no on the dashboard.", read(".claude", "skills", "refine-request", "SKILL.md"))

    def test_the_layout_lists_every_route_the_server_has(self):
        server, layout = read("dashboard", "server.py"), read("docs", "layout.md")
        for route in set(re.findall(r'"(/api/\w+)"', server)):
            self.assertIn(route, layout)
        for route in ROUTES:
            self.assertRegex(server.split('"""')[1], r"(?m)^  %s\s" % route)
        self.assertIn("studio_view.py", layout)
        self.assertIn("data.run", layout)

    def test_the_readme_commands_exist(self):
        self.assertIn("python tools/demo_studio.py --out", read("README.md"))
        got = subprocess.run([sys.executable, str(ROOT / "tools" / "demo_studio.py"), "--help"], capture_output=True, text=True)
        self.assertEqual(got.returncode, 0)
        self.assertIn("--out", got.stdout)


if __name__ == "__main__":
    unittest.main()
