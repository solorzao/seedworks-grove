"""Tests for hooks/emit_event.py, and for the writer it falls back on: C16."""
import subprocess
import sys
import unittest

from studio_case import REPO, Base


class EmitTests(Base):
    def test_post_tool_use_writes_event(self):
        r = self.hook("emit_event.py", {"hook_event_name": "PostToolUse", "tool_name": "Edit",
                      "tool_input": {"file_path": str(self.game / "Assets/Sim/World.cs")},
                      "cwd": str(self.game), "session_id": "s1"},
                      STUDIO_ROLE="builder", STUDIO_TICKET="T-0001")
        self.assertEqual(r.returncode, 0)
        e = self.log()[-1]
        self.assertEqual((e["type"], e["actor"], e["ticket"], e["project"]),
                         ("tool.used", "builder", "T-0001", "demo"))

    def test_stop_events_and_garbage(self):
        self.hook("emit_event.py", {"hook_event_name": "SubagentStop", "cwd": str(self.game)})
        self.assertEqual(self.log()[-1]["type"], "agent.stopped")
        bad = subprocess.run([sys.executable, str(REPO / "hooks" / "emit_event.py")],
                             input="{{{", capture_output=True, text=True, env=self.env)
        self.assertEqual(bad.returncode, 0)


class FallbackTests(Base):
    def test_emit_falls_back_when_studio_events_unavailable(self):
        import factory_common as fc
        saved = sys.modules.get("studio_events", "absent")
        sys.modules["studio_events"] = None  # makes `import studio_events` raise ImportError
        try:
            ev = fc.emit("note", "fallback", project="demo")
        finally:
            if saved == "absent":
                del sys.modules["studio_events"]
            else:
                sys.modules["studio_events"] = saved
        self.assertEqual(self.log()[-1]["summary"], "fallback")
        self.assertEqual(ev["type"], "note")


if __name__ == "__main__":
    unittest.main()
