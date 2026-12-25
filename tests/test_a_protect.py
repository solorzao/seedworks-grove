"""Tests for hooks/protect_tests.py: C5, C3, C24, C16, C12.

The deeper ones, about paths and about a hook that is broken itself, are in test_j_hook_failclosed.py.
"""
import json
import subprocess
import sys
import unittest

from studio_case import REPO, Base


class ProtectTests(Base):
    def call(self, rel, role, tool="Write", absolute=None):
        path = absolute or str(self.game / rel)
        return self.hook("protect_tests.py", {"hook_event_name": "PreToolUse", "tool_name": tool,
                         "tool_input": {"file_path": path}, "cwd": str(self.game)},
                         STUDIO_ROLE=role)

    def test_builder_blocked_in_protected_dirs(self):
        for rel, ctl in (("tests/a.cs", "C5"), ("SimTests/Program.cs", "C5"), ("docs/spec.md", "C3")):
            r = self.call(rel, "builder")
            self.assertEqual(r.returncode, 2, rel)
            self.assertIn(ctl, r.stderr)
        self.assertTrue(any(e["type"] == "control.blocked" and e["control"] in ("C5", "C3")
                            for e in self.log()))

    def test_builder_allowed_in_sim_and_other_roles_in_tests(self):
        self.assertEqual(self.call("Assets/Sim/World.cs", "builder").returncode, 0)
        self.assertEqual(self.call("tests/a.cs", "qa").returncode, 0)
        self.assertEqual(self.call("docs/spec.md", "human").returncode, 0)

    def test_default_role_is_human(self):
        env = dict(self.env)
        r = subprocess.run([sys.executable, str(REPO / "hooks" / "protect_tests.py")],
                           input=json.dumps({"tool_input": {"file_path": str(self.game / "tests" / "a.cs")}}),
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0)

    def test_c24_blocks_every_role(self):
        for role in ("builder", "qa", "human", "tech-lead"):
            for name in ("Assets/Scenes/Boot.tscn", "Assets/a.scn", "Assets/theme.tres", "Assets/m.res", "Assets/a.png.import",
                         "Assets/Sim/World.cs.uid", "project.godot", "export_presets.cfg", "override.cfg", ".godot/imported/x.md5",
                         "PROJECT.GODOT", "Assets/Boot.TSCN "):
                r = self.call(name, role)
                self.assertEqual(r.returncode, 2, (role, name))
                self.assertIn("C24", r.stderr)

    def test_notebook_path_and_bad_input(self):
        r = self.hook("protect_tests.py", {"tool_input": {"notebook_path": str(self.game / "A.tscn")}})
        self.assertEqual(r.returncode, 2)
        bad = subprocess.run([sys.executable, str(REPO / "hooks" / "protect_tests.py")],
                             input="not json", capture_output=True, text=True, env=self.env)
        self.assertEqual(bad.returncode, 0)

    def test_nobody_edits_the_event_log(self):
        """It holds what the person decided. A line written by hand would be a decision that nobody made."""
        for role in ("builder", "qa", "human", "producer"):
            for path in (self.root / "log" / "events.jsonl", self.root / ".studio" / "trace.jsonl", self.events, self.game / ".studio" / "play" / "E-0001-a.json"):
                r = self.call(None, role, absolute=str(path))
                self.assertEqual((r.returncode, "[C16]" in r.stderr), (2, True), (role, path))
        self.assertEqual(self.call("log/events.jsonl", "human").returncode, 0)  # a game's own folder of that name is no log of the studio


class AgentTests(Base):
    """An ordinary agent is known by what the hook is given: no STUDIO_ROLE is set."""

    def setUp(self):
        super().setUp()
        self.real = self.root / "games" / "pong"
        self.copy = self.root / "games" / ".worktrees" / "pong-T-0001" / "games" / "pong"
        for game in (self.real, self.copy):
            (game / "tests").mkdir(parents=True)
            (game / "game.json").write_text(json.dumps({"slug": "pong"}), encoding="utf-8")

    def write(self, path, agent=None, **env):
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": str(path)}, "cwd": str(self.root)}
        if agent:
            payload.update(agent_type=agent, agent_id="a1")
        r = self.hook("protect_tests.py", payload, **env)
        return r.stderr.split("]")[0].split("[")[-1] if r.returncode == 2 else r.returncode

    def test_the_builder_is_known_without_a_session_of_its_own(self):
        self.assertEqual(self.write(self.copy / "tests" / "a.json", "builder"), "C5")
        self.assertEqual(self.write(self.copy / "docs" / "spec.md", "builder"), "C3")
        self.assertEqual(self.write(self.copy / "Assets" / "Tests" / "BootTest.cs", "builder"), "C5")
        self.assertEqual(self.write(self.copy / "Assets" / "Sim" / "World.cs", "builder"), 0)
        self.assertEqual(self.write(self.copy / "tests" / "a.json", "qa"), 0)
        self.assertEqual(self.write(self.copy / "tests" / "a.json"), 0)
        blocked = [e for e in self.log() if e["type"] == "control.blocked"]
        self.assertEqual({(e["actor"], e["ticket"], e["project"], e["data"]["agent_id"]) for e in blocked}, {("builder", "T-0001", "pong", "a1")})

    def test_an_agent_of_another_kind_that_builds_a_ticket_is_the_builder(self):
        self.assertEqual(self.write(self.copy / "tests" / "a.json", "general-purpose"), "C5")
        self.assertEqual(self.write(self.real / "tests" / "a.json", "general-purpose"), 0)

    def test_the_builder_writes_in_the_copy_of_its_ticket_only(self):
        inside = "Assets/Sim/World.cs"
        self.assertEqual(self.write(self.real / inside, "builder"), "C12")
        self.assertEqual(self.write(self.real / inside, STUDIO_ROLE="builder", STUDIO_TICKET="T-0001"), "C12")
        self.assertEqual(self.write(self.copy / inside, STUDIO_ROLE="builder", STUDIO_TICKET="T-0001"), 0)
        self.assertEqual(self.write(self.real / inside, "qa"), 0)
        self.assertEqual(self.write(self.root / "notes.md", "builder"), "C12")
        self.assertEqual(self.write(self.game / inside, "builder"), "C12")  # a game outside the studio's folder has copies too
        self.assertEqual(self.write(self.game.parent / ".worktrees" / "demo-T-0002" / inside, "builder"), 0)
        self.assertEqual(self.write(self.tmp / "scratch" / "notes.md", "builder"), 0)  # neither the studio nor a game


if __name__ == "__main__":
    unittest.main()
