"""Tests for hooks/emit_event.py, and for the writer it falls back on: C16."""
import json
import subprocess
import sys
import unittest

from studio_case import REPO, Base

sys.path.insert(0, str(REPO / "hooks"))
from emit_event import without_secrets  # noqa: E402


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


class HookBase(Base):
    def tell(self, event, agent="builder", env=None, **more):
        """The event written for one start of the hook, which must print nothing and end well."""
        payload = dict({"hook_event_name": event, "session_id": "s1", "cwd": str(self.root / "games" / ".worktrees" / "pong-T-0001")}, **more)
        if agent:
            payload.update(agent_id="a1", agent_type=agent)
        before = len(self.log())
        r = self.hook("emit_event.py", payload, **(env or {}))
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        new = self.log()[before:]
        self.assertLessEqual(len(new), 1)
        return new[0] if new else None


class AgentTests(HookBase):
    """What Claude Code tells of an agent and of the conversation, and what of it is in the trace."""

    def test_a_tool_call_of_an_agent(self):
        e = self.tell("PostToolUse", tool_name="Write", tool_input={"file_path": "/x/World.cs", "content": "secret plan"})
        self.assertEqual((e["type"], e["summary"], e["actor"], e["ticket"], e["project"]),
                         ("tool.used", "Write World.cs", "builder", "T-0001", "pong"))
        self.assertEqual(e["data"], {"session_id": "s1", "agent_id": "a1", "agent_type": "builder", "tool_name": "Write", "file_path": "/x/World.cs"})

    def test_the_start_and_the_end_of_that_very_agent(self):
        for event, type in (("SubagentStart", "agent.started"), ("SubagentStop", "agent.stopped")):
            e = self.tell(event, agent="qa")
            self.assertEqual((e["type"], e["summary"], e["actor"], e["ticket"], e["project"]), (type, event, "qa", "T-0001", "pong"))
            self.assertEqual(e["data"], {"session_id": "s1", "agent_id": "a1", "agent_type": "qa", "hook_event": event})

    def test_the_conversation_is_no_agent(self):
        e = self.tell("Stop", agent=None)
        self.assertEqual((e["type"], e["summary"], e["actor"]), ("agent.stopped", "Stop", "human"))
        self.assertEqual(e["data"], {"session_id": "s1", "hook_event": "Stop"})
        self.assertEqual(self.tell("PostToolUse", agent=None, tool_name="TaskList")["data"], {"session_id": "s1", "tool_name": "TaskList"})

    def test_a_call_that_failed_is_a_call_and_says_so(self):
        e = self.tell("PostToolUseFailure", tool_name="Bash", tool_input={"command": "false"}, error="Exit code 1")
        self.assertEqual((e["type"], e["data"]["failed"], e["data"]["command"]), ("tool.used", True, "false"))

    def test_an_event_that_is_not_ours_writes_nothing(self):
        self.assertIsNone(self.tell("Notification"))

    def test_half_a_character_does_not_lose_the_event(self):
        self.assertEqual(self.tell("PostToolUse", tool_name="Bash", tool_input={"command": "echo \ud83d."})["data"]["command"], "echo ?.")
        self.assertEqual(self.tell("PostToolUse", tool_name="Edit", tool_input={"file_path": "/x/\ud83d.cs"})["summary"], "Edit ?.cs")

    def test_a_windows_code_page_loses_no_event(self):
        payload = {"hook_event_name": "PostToolUse", "tool_name": "PowerShell", "cwd": str(self.root),
                   "tool_input": {"command": "echo \u201c\u201d \u274c \u00c1"}}
        r = subprocess.run([sys.executable, str(REPO / "hooks" / "emit_event.py")], input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                           capture_output=True, env=dict(self.env, PYTHONIOENCODING="cp1252"))
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))
        self.assertEqual(self.log()[-1]["data"]["command"], "echo \u201c\u201d \u274c \u00c1")


class CommandTests(HookBase):
    def test_the_first_120_characters_of_either_shell_and_of_no_other_tool(self):
        for tool in ("Bash", "PowerShell"):
            self.assertEqual(self.tell("PostToolUse", tool_name=tool, tool_input={"command": "x" * 500})["data"]["command"], "x" * 120)
        self.assertNotIn("command", self.tell("PostToolUse", tool_name="Monitor", tool_input={"command": "x"})["data"])

    def test_nothing_of_a_command_is_in_the_log_that_is_kept(self):
        env = {k: v for k, v in self.env.items() if k != "STUDIO_EVENTS"}  # as in the real studio: two files
        payload = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "echo private"}, "cwd": str(self.root)}
        for event in ("PostToolUse", "PostToolUseFailure", "SubagentStart", "SubagentStop", "Stop"):
            subprocess.run([sys.executable, str(REPO / "hooks" / "emit_event.py")], input=json.dumps(dict(payload, hook_event_name=event)),
                           text=True, env=env, check=True)
        self.assertEqual(len((self.root / ".studio" / "trace.jsonl").read_text(encoding="utf-8").splitlines()), 5)
        self.assertFalse((self.root / "log" / "events.jsonl").exists())

    def test_a_password_is_cut_out(self):
        for typed, kept in {
            "TOKEN=hunter2 python x.py": "TOKEN=*** python x.py",
            "export GITHUB_TOKEN='hunter2 x' && git push": "export GITHUB_TOKEN=*** && git push",
            "$env:DB_PASS = \"hunter2 x\"; dir": "$env:DB_PASS = ***; dir",
            "x --password hunter2 -v": "x --password *** -v",
            "x --password=hunter2 -v": "x --password=*** -v",
            "openssl rsa -in k.pem -passin pass:hunter2": "openssl rsa -in k.pem -passin pass:***",
            "Connect-X -Token hunter2 -Name y": "Connect-X -Token *** -Name y",
            "aws --secret-access-key \"hunter2 x\" ls": "aws --secret-access-key *** ls",
            'curl -H "Authorization: Bearer hunter2" https://x.com': 'curl -H "Authorization: ***" https://x.com',
            "curl -H 'X-Api-Key: hunter2' https://x.com": "curl -H 'X-Api-Key: ***' https://x.com",
            "@{ Authorization = 'Basic hunter2' }": "@{ Authorization = '***' }",
            "echo bearer hunter2": "echo bearer ***",
            "curl -d '{\"password\": \"hunter2 x\", \"a\": 1}' x.com": "curl -d '{\"password\": ***, \"a\": 1}' x.com",
            'curl -d "{\\"password\\": \\"hunter2 x\\"}" x.com': 'curl -d "{\\"password\\": ***}" x.com',
            "curl 'https://x.com/?a=1&access_token=hunter2&b=2'": "curl 'https://x.com/?a=1&access_token=***&b=2'",
            "git clone https://me:hunter2@x.com/a.git": "git clone https://***@x.com/a.git",
            "curl -u me:hunter2 x.com": "curl -u *** x.com",
            "x" * 110 + " token=" + "hunter2" * 20: "x" * 110 + " token=***",
            "x" * 100 + " https://" + "hunter2" * 20 + "@x.com": "x" * 100 + " https://***@x.com",
        }.items():
            with self.subTest(typed):
                self.assertEqual(without_secrets(typed), kept)
                self.assertNotIn("hunter2", self.tell("PostToolUse", tool_name="Bash", tool_input={"command": typed})["data"]["command"])

    def test_an_ordinary_command_stays_as_it_is(self):
        for typed in ('grep -rn "CancellationToken" Assets | head', "python tools/checks.py games/pong 2>&1 | grep PASS", "git push -u origin part/x",
                      'git commit -m "The paddle: it moves" --author="a b"', "python tools/ticket.py --as builder/T-0001 move T-0001 blocked",
                      "cd $PWD/x && ls keys", "ssh git@github.com", "x --password-stdin --name me", "dotnet build SimTests -warnaserror"):
            with self.subTest(typed):
                self.assertEqual(without_secrets(typed), typed)


class ManyAtOnceTests(Base):
    """Agents work side by side, so their hooks write to the trace at the same moment. Both hooks append in one step."""

    def test_twenty_hooks_at_a_time_lose_no_line_and_tear_none(self):
        copy = str(self.root / "games" / ".worktrees" / "pong-T-0001")
        with open(self.events, "w", encoding="utf-8") as fh:
            for _ in range(3):  # the cap
                fh.write(json.dumps({"type": "tool.used", "ticket": "T-0001", "project": "pong", "actor": "builder"}) + "\n")
        for turn in range(4):
            started = []
            for n in range(20):
                hook, event = ("emit_event.py", "PostToolUse") if n % 2 else ("budget_guard.py", "PreToolUse")
                started.append((subprocess.Popen([sys.executable, str(REPO / "hooks" / hook)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                                 stderr=subprocess.DEVNULL, env=self.env),
                                {"hook_event_name": event, "tool_name": "Bash", "tool_input": {"command": "x" * 5000}, "cwd": copy,
                                 "session_id": "s", "agent_id": "a%d-%d" % (turn, n), "agent_type": "builder"}))
            for process, payload in started:  # each waits for its input, so all of them run on from here
                process.stdin.write(json.dumps(payload).encode("utf-8"))
                process.stdin.close()
            self.assertEqual([process.wait(300) for process, _ in started], [2, 0] * 10)  # twenty take 20 seconds on a busy Windows
        events = self.log()[3:]  # json.loads of every line: none is torn
        self.assertEqual(sorted((e["data"]["agent_id"], e["type"] == "tool.used") for e in events),
                         sorted(("a%d-%d" % (turn, n), n % 2 == 1) for turn in range(4) for n in range(20)))
        self.assertEqual([e["type"] for e in events if e["type"] != "tool.used" and e["type"] != "control.blocked"], ["budget.exceeded"])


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
