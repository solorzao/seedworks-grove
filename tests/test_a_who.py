"""Tests for who is asking: tools/factory_common.py asker, --as, guards_seen (C5, C12, C14, C19)."""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from studio_case import REPO, Base

import factory_common as fc


class AskerTests(Base):
    def ask(self, agent=None, role=None, ticket=None, cwd=None, **tool_input):
        payload = {"tool_name": "Bash", "tool_input": tool_input, "cwd": str(cwd or self.root), "session_id": "s1"}
        if agent is not None:
            payload.update(agent_type=agent, agent_id="a1")
        env = {k: v for k, v in (("STUDIO_ROLE", role), ("STUDIO_TICKET", ticket)) if v}
        with mock.patch.dict(os.environ, env):
            return fc.asker(payload)

    def test_the_conversation_is_the_person_and_an_agent_is_what_it_is_called(self):
        self.assertEqual(self.ask().role, "human")
        for name in ("builder", "qa", "tech-lead", "designer", "producer", "reviewer"):
            self.assertEqual(self.ask(name).role, name)
        self.assertEqual([self.ask(name).role for name in ("Builder", " QA ", "grove:builder")], ["builder", "qa", "builder"])

    def test_an_agent_that_is_none_of_the_studios_is_not_the_person(self):
        for name in ("general-purpose", "Explore", "human", "system", ""):
            with self.subTest(name):
                self.assertEqual(self.ask(name).role, "system")

    def test_an_unknown_agent_in_a_tickets_copy_is_held_to_the_builders_rules(self):
        copy = self.root / "games" / ".worktrees" / "pong-T-0007"
        for how in ({"cwd": copy}, {"file_path": str(copy / "games" / "pong" / "a.cs")}, {"command": "cat games/.worktrees/pong-T-0007/x"},
                    {"command": r"type C:\grove\games\.worktrees\pong-T-0007\x"}):
            with self.subTest(how):
                who = self.ask("general-purpose", **how)
                self.assertEqual((who.role, who.ticket, who.project), ("builder", "T-0007", "pong"))
        self.assertEqual((self.ask("qa", cwd=copy).role, self.ask(cwd=copy).role), ("qa", "human"))

    def test_the_stricter_of_the_two_counts(self):
        self.assertEqual(self.ask("qa", role="builder").role, "builder")
        self.assertEqual(self.ask("general-purpose", role="builder").role, "builder")
        self.assertEqual(self.ask("builder", role="qa").role, "builder")
        self.assertEqual(self.ask("reviewer", role="qa").role, "reviewer")
        self.assertEqual(self.ask("Explore", role="qa").role, "qa")
        self.assertEqual(self.ask("qa", role="bulder").role, "builder")  # a misspelt role is the builder

    def test_the_ticket_is_the_one_set_or_named_or_the_last_one_of_this_agent(self):
        self.assertIsNone(self.ask("builder", command="ls").ticket)
        fc.emit("tool.used", "Read", project="pong", actor="builder", ticket="T-0003", data={"agent_id": "a1"})
        fc.emit("tool.used", "Read", project="tetris", actor="builder", ticket="T-0009", data={"agent_id": "a2"})
        fc.emit("tool.used", "Read", project="pong", actor="builder", data={"agent_id": "a1"})
        who = self.ask("builder", command="ls")
        self.assertEqual((who.ticket, who.project), ("T-0003", "pong"))
        self.assertIsNone(self.ask(command="ls").ticket)  # the conversation has worked on many
        self.assertEqual(self.ask("builder", command="ls games/.worktrees/pong-T-0004/a").ticket, "T-0004")
        self.assertEqual(self.ask("builder", ticket="T-0001", command="ls games/.worktrees/pong-T-0004/a").ticket, "T-0001")

    def test_whatever_the_hook_is_given_it_answers(self):
        for payload in (None, [], {}, {"tool_input": None}, {"tool_input": [1]}, {"agent_type": 5, "agent_id": {}, "cwd": 7, "session_id": []},
                        {"tool_input": {"file_path": 3, "command": ["a"]}, "cwd": "\x00"}):
            with self.subTest(payload):
                self.assertEqual(fc.asker(payload).role, "human")


class AsTests(Base):
    """The hook writes `--as qa/T-0001` into an agent's command; every tool takes it out by importing factory_common."""

    def left(self, *argv, **env):
        code = ("import sys, os, json; sys.path.insert(0, %r); sys.argv = ['tool.py'] + json.loads(%r); import factory_common as fc; "
                "print(json.dumps([sys.argv[1:], fc.current_role(), os.environ.get('STUDIO_TICKET')]))" % (str(REPO / "tools"), json.dumps(argv)))
        ran = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=dict(self.env, **env))
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return json.loads(ran.stdout)

    def test_it_is_taken_out_and_sets_who_asks(self):
        self.assertEqual(self.left("--as", "qa/T-0001", "move", "x"), [["move", "x"], "qa", "T-0001"])
        self.assertEqual(self.left("--as", "reviewer", "list"), [["list"], "reviewer", None])
        self.assertEqual(self.left("move", "x"), [["move", "x"], "human", None])

    def test_only_the_first_argument_counts(self):
        self.assertEqual(self.left("new", "--title", "--as", "qa"), [["new", "--title", "--as", "qa"], "human", None])
        self.assertEqual(self.left("--as"), [["--as"], "human", None])

    def test_it_can_only_make_a_session_stricter(self):
        self.assertEqual(self.left("--as", "qa", "x", STUDIO_ROLE="builder")[1], "builder")
        self.assertEqual(self.left("--as", "human", "x", STUDIO_ROLE="builder")[1], "builder")
        self.assertEqual(self.left("--as", "bulder", "x")[1], "builder")
        self.assertEqual(self.left("--as", "", "x")[1], "builder")
        self.assertEqual(self.left("--as", "qa/T-0002", "x", STUDIO_TICKET="T-0001")[2], "T-0001")
        self.assertEqual(self.left("--as", "qa/../x", "x"), [["x"], "qa", None])

    def test_every_tool_that_can_be_started_takes_it(self):
        """A tool that does not import factory_common before it reads its arguments would refuse every agent."""
        started = 0
        for tool in sorted((REPO / "tools").glob("*.py")):
            text = tool.read_text(encoding="utf-8")
            if 'if __name__ == "__main__":' not in text:
                continue
            with self.subTest(tool.name):
                ran = subprocess.run([sys.executable, str(tool), "--as", "reviewer/T-0001", "--help"], capture_output=True, text=True, env=self.env)
                self.assertEqual(ran.returncode, 0, ran.stderr[-300:])
            started += 1
        self.assertGreater(started, 3)


class GuardsSeenTests(Base):
    def test_outside_claude_code_nobody_needs_them(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("CLAUDECODE", None)
            self.assertIsNone(fc.guards_seen())

    def test_inside_the_hooks_of_this_very_session_must_have_run(self):
        with mock.patch.dict(os.environ, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="5c1f-22"):
            self.assertIn("the studio's guards do not run in this session", fc.guards_seen())
            fc.note_guards("another")
            self.assertIsNotNone(fc.guards_seen())
            fc.note_guards("5c1f-22")
            fc.note_guards("5c1f-22")
            self.assertIsNone(fc.guards_seen())
            for odd in ("", "../another", "a b", "x" * 101):
                os.environ["CLAUDE_CODE_SESSION_ID"] = odd
                fc.note_guards(odd)
                self.assertIsNotNone(fc.guards_seen(), odd)
        self.assertEqual(sorted(p.name for p in (self.events.parent / "sessions").iterdir()), ["5c1f-22", "another"])


if __name__ == "__main__":
    unittest.main()
