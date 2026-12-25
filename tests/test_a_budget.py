"""Tests for hooks/budget_guard.py: C14."""
import io
import json
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

from studio_case import REPO, Base

sys.path.insert(0, str(REPO / "hooks"))
import budget_guard  # noqa: E402
import factory_common as fc  # noqa: E402


class AgentBase(Base):
    """The cap of the test studio is 3. Agents work on ticket T-0001 of the game pong, in the ticket's copy."""

    def setUp(self):
        super().setUp()
        self.copy = self.root / "games" / ".worktrees" / "pong-T-0001" / "games" / "pong"
        (self.copy / "Assets").mkdir(parents=True)
        (self.copy / "game.json").write_text(json.dumps({"slug": "pong"}), encoding="utf-8")

    def used(self, n, actor="builder", agent="a1", ticket="T-0001", project="pong", session=None):
        """n tool calls, as hooks/emit_event.py writes them."""
        for _ in range(n):
            fc.emit("tool.used", "Bash", project=project, actor=actor, ticket=ticket,
                    data={"session_id": session, "agent_id": agent, "agent_type": actor})

    def ask(self, kind="builder", tool="Bash", agent="a1", cwd=None, env=None, session="s1", **tool_input):
        payload = {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(cwd or self.copy), "tool_name": tool,
                   "tool_input": tool_input or {"command": "ls"}}
        if kind:
            payload.update(agent_id=agent, agent_type=kind)
        return subprocess.run([sys.executable, str(REPO / "hooks" / "budget_guard.py")], input=json.dumps(payload), capture_output=True,
                              encoding="utf-8", env=dict(self.env, **(env or {})))  # Claude Code reads it so, whatever Windows' code page is

    def made(self, tool="Bash", kind="builder", agent="a1", cwd=None, env=None, session="s1", **tool_input):
        """A call that went through, as hooks/emit_event.py is told of it. That is also how an agent comes to its ticket."""
        payload = {"hook_event_name": "PostToolUse", "session_id": session, "cwd": str(cwd or self.root), "tool_name": tool,
                   "tool_input": tool_input or {"command": "git status"}}
        if kind:
            payload.update(agent_id=agent, agent_type=kind)
        self.hook("emit_event.py", payload, **(env or {}))


class WhoIsHeldTests(AgentBase):
    def test_a_builder_is_stopped_at_the_cap_and_not_before(self):
        self.used(2)
        self.assertEqual(self.ask().returncode, 0)
        self.used(1)
        for tool, given in (("Edit", {"file_path": str(self.copy / "Assets" / "a.cs")}), ("Write", {"file_path": str(self.copy / "a.cs")}),
                            ("NotebookEdit", {"notebook_path": str(self.copy / "a.ipynb")}), ("Bash", {"command": "ls"}),
                            ("PowerShell", {"command": "dir"})):
            with self.subTest(tool):
                r = self.ask(tool=tool, **given)
                self.assertEqual((r.returncode, r.stdout), (2, ""))
                self.assertTrue(r.stderr.startswith("BLOCKED [C14] C14 budget (P4): ticket T-0001 has used 3 tool calls (cap 3)."), r.stderr)
        stops = self.log()[3:]  # every stop leaves its event
        self.assertEqual([e["type"] for e in stops], ["control.blocked"] * 5)
        for e in stops:
            self.assertEqual((e["control"], e["status"], e["actor"], e["ticket"], e["project"], e["summary"]),
                             ("C14", "blocked", "builder", "T-0001", "pong", "C14 budget (P4): ticket T-0001 has used 3 tool calls (cap 3)"))
            self.assertEqual(e["data"], {"used": 3, "cap": 3, "agent_id": "a1", "agent_type": "builder"})

    def test_all_builders_of_a_ticket_count_together(self):
        for agent in ("a1", "a2", None):
            self.used(1, agent=agent)
        self.assertEqual(self.ask(agent="a4").returncode, 2)

    def test_qa_the_reviewer_and_the_person_go_on(self):
        self.used(3)
        for kind in ("qa", "reviewer", "tech-lead", None):
            with self.subTest(kind):
                self.assertEqual(self.ask(kind, agent="a9").returncode, 0)
        self.assertEqual({e["type"] for e in self.log()}, {"tool.used"})

    def test_what_qa_does_is_not_on_the_builders_budget(self):
        self.used(5, actor="qa", agent="a2")
        self.used(5, actor="human", agent=None)
        self.used(2)
        self.assertEqual(self.ask().returncode, 0)

    def test_an_agent_of_another_kind_is_the_builder_in_a_tickets_copy(self):
        self.used(3)
        self.assertEqual(self.ask("general-purpose", agent="a7").returncode, 2)

    def test_a_builder_that_names_no_copy_is_known_by_its_ticket(self):
        self.used(2, agent="a3")
        self.made("Write", file_path=str(self.copy / "a.cs"))
        self.assertEqual(self.ask(cwd=self.root).returncode, 2)
        self.assertEqual(self.ask(cwd=self.root, agent="a2").returncode, 0)  # this one has worked on nothing yet

    def test_calls_without_a_game_count_and_those_of_another_game_or_ticket_do_not(self):
        self.used(3, project="tetris")
        self.used(3, ticket="T-0002")
        self.used(3, ticket="T-00012")
        self.used(2)
        self.assertEqual(self.ask().returncode, 0)
        self.used(1, project="studio")  # written while game.json could not be read
        self.assertEqual(self.ask().returncode, 2)

    def test_what_the_other_hook_writes_is_what_this_one_counts(self):
        call = {"session_id": "s1", "agent_id": "a1", "agent_type": "builder", "cwd": str(self.root), "tool_name": "Bash",
                "tool_input": {"command": "ls games/.worktrees/pong-T-0001"}}
        for event in ("PostToolUse", "PostToolUse", "PostToolUseFailure"):
            self.assertEqual(self.hook("budget_guard.py", dict(call, hook_event_name="PreToolUse")).returncode, 0)
            self.hook("emit_event.py", dict(call, hook_event_name=event))
        self.assertEqual(self.hook("budget_guard.py", dict(call, hook_event_name="PreToolUse")).returncode, 2)

    def test_a_ticket_that_only_the_command_names_is_known_too(self):
        """A call that failed binds no agent to its ticket (tools/factory_common.py): one that fails again and again would go on for ever."""
        (self.root / "tools").mkdir()
        (self.root / "tools" / "ticket.py").write_text("import factory_common\n", encoding="utf-8")
        command = "timeout 60 python tools/ticket.py move --project-dir games/pong T-0001 building"
        call = {"cwd": str(self.root), "tool_name": "Bash", "tool_input": {"command": command}}
        for kind, answers in (("builder", [0, 0, 0, 2]), ("general-purpose", [2]), ("qa", [0])):
            call.update(agent_id=kind, agent_type=kind)
            for answer in answers:
                self.assertEqual(self.hook("budget_guard.py", dict(call, hook_event_name="PreToolUse")).returncode, answer, kind)
                if answer == 0:
                    self.hook("emit_event.py", dict(call, hook_event_name="PostToolUseFailure"))


class KeptTests(AgentBase):
    """When its game was made stands in the log that is kept in git, and the calls in the trace."""

    def setUp(self):
        super().setUp()
        self.trace = self.tmp / "trace.jsonl"  # and self.events is the kept log
        os.environ["STUDIO_TRACE"] = self.env["STUDIO_TRACE"] = str(self.trace)

    def line(self, minute, type, project="pong", ticket="T-0001", **data):
        with open(self.trace if type == "tool.used" else self.events, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": "2026-01-01T00:%02d:00.000000Z" % minute, "project": project, "actor": "builder", "type": type,
                                 "ticket": ticket, "data": data}) + "\n")

    def cap(self, calls):
        (self.root / "studio.json").write_text(json.dumps({"budgets": {"tool_calls_per_ticket": calls}}), encoding="utf-8")

    def test_a_new_game_with_the_name_of_an_old_one_begins_at_nothing(self):
        for minute in range(3):
            self.line(minute, "tool.used")
        self.line(4, "project.created", project="tetris", ticket=None)
        self.assertEqual(self.ask().returncode, 2)
        self.line(5, "project.created", ticket=None)
        for minute in (6, 7):
            self.assertEqual(self.ask().returncode, 0)
            self.line(minute, "tool.used")
        self.line(8, "tool.used", project="studio")
        self.assertEqual(self.ask().returncode, 2)

    def test_what_git_took_out_of_the_log_is_read_from_the_second_copy(self):
        for name in ("STUDIO_EVENTS", "STUDIO_TRACE"):
            del os.environ[name], self.env[name]
        self.used(3)
        fc.emit("project.created", "pong", project="pong")
        log = self.root / "log" / "events.jsonl"
        self.assertEqual(self.ask().returncode, 0)
        log.write_bytes(b"")
        self.assertEqual(self.ask().returncode, 0)
        self.used(3)
        self.assertEqual(self.ask().returncode, 2)

    def test_a_clock_that_was_ahead_counts_no_call_twice_and_hides_none(self):
        """The log is read in the order of time. Calls from a clock that was ahead lay behind the stop which had counted them, so every higher
        cap was answered by a higher count; and a game that was made in the future had no calls at all."""
        with mock.patch.object(fc, "_now", lambda: "2199-01-01T00:00:00.000000Z"):
            self.used(3)
        self.assertEqual(self.ask().returncode, 2)
        self.cap(4)
        self.assertEqual(self.ask().returncode, 0)
        self.used(1)
        self.assertIn("used 4 tool calls (cap 4)", self.ask().stderr)
        with mock.patch.object(fc, "_now", lambda: "2199-02-01T00:00:00.000000Z"):
            fc.emit("project.created", "pong", project="pong")
        for _ in range(4):
            self.assertEqual(self.ask().returncode, 0)
            self.used(1)
        self.assertEqual(self.ask().returncode, 2)

    def test_what_is_done_after_the_stop_counts_too_and_the_message_says_so(self):
        self.used(3)
        self.assertIn("used 3 tool calls (cap 3)", self.ask().stderr)
        self.used(2)  # reading for the report, and the two commands
        self.cap(5)
        said = self.ask().stderr
        self.assertIn("used 5 tool calls (cap 5)", said)
        self.assertIn("What you still do counts too, so the new number has to be well above this one.", said)

class AfterTheCapTests(AgentBase):
    """The commands with which a builder ends still go through, or its work would be lost."""

    ENDS = ('python tools/worktree.py save --project-dir games/pong T-0001 -m "The paddle moves"',
            "cd /studio && python tools/worktree.py --as builder/T-0001 save --project-dir games/pong T-0001 -m \"$(cat <<'EOF'\nIt\nEOF\n)\"",
            "python tools/ticket.py move --project-dir games/pong T-0001 blocked",
            "python3 tools/worktree.py save T-0001 -m a; python3 tools/ticket.py move T-0001 blocked")

    def test_saving_and_handing_back_go_through_and_nothing_else_does(self):
        self.used(3)
        for tool in ("Bash", "PowerShell"):
            for command in self.ENDS:
                with self.subTest(tool, command=command):
                    self.assertEqual(self.ask(tool=tool, command=command).returncode, 0)
            for command in ("ls", "python tools/checks.py games/pong", "python tools/worktree.py list", "python tools/ticket.py move T-0001 review",
                            "echo " + "x" * 3000 + self.ENDS[0]):
                with self.subTest(tool, command=command[:60]):
                    self.assertEqual(self.ask(tool=tool, command=command).returncode, 2)

    def test_they_are_no_way_to_go_on_for_ever(self):
        self.used(3 + budget_guard.LAST_CALLS - 1)
        self.assertEqual(self.ask(command=self.ENDS[0]).returncode, 0)
        self.assertIn("Two commands still work", self.ask().stderr)
        self.used(1)
        r = self.ask(command=self.ENDS[2])
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("still work", r.stderr)  # it was told so, and then refused one of the two
        for part in ("has used 13 tool calls (cap 3)", "No command and no edit of yours goes through any more", "what is not saved",
                     "The conversation with the human moves the ticket to `blocked`", "budgets.tool_calls_per_ticket in studio.json"):
            self.assertIn(part, r.stderr)

    def test_a_long_command_is_read_in_a_moment(self):
        self.used(3)
        begun = time.monotonic()
        self.assertEqual(self.ask(command="worktree.py " * 20000).returncode, 2)
        self.assertLess(time.monotonic() - begun, 10)


class FaultTests(AgentBase):
    def test_a_cap_that_cannot_be_read_is_the_default(self):
        for budgets in (None, [], {}, {"tool_calls_per_ticket": "many"}, {"tool_calls_per_ticket": True}, {"tool_calls_per_ticket": 1e400}):
            with self.subTest(budgets):
                self.assertEqual(budget_guard.budget_cap({"budgets": budgets}), 150)
        self.assertEqual(budget_guard.budget_cap({}), 150)
        (self.root / "studio.json").write_text("{ torn", encoding="utf-8")
        self.used(149)
        self.assertEqual(self.ask().returncode, 0)
        self.used(1)
        r = self.ask()
        self.assertEqual(r.returncode, 2)
        self.assertIn("150 tool calls (cap 150)", r.stderr)

    def test_an_inner_error_allows(self):
        self.used(3)
        script = [sys.executable, str(REPO / "hooks" / "budget_guard.py")]
        for raw in (b"{{{", b"[1]", b"\xff\xfe\xfa"):
            with self.subTest(raw):
                self.assertEqual(subprocess.run(script, input=raw, capture_output=True, env=dict(self.env, STUDIO_TICKET="T-0001")).returncode, 0)
        self.events.unlink()
        self.assertEqual(self.ask().returncode, 0)  # no trace
        self.events.mkdir()
        self.assertEqual(self.ask().returncode, 0)  # a folder in its place

    def test_once_it_is_decided_no_error_undoes_the_block(self):
        self.used(3)
        payload = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": str(self.copy), "agent_id": "a1", "agent_type": "builder"}
        given = mock.Mock(buffer=io.BytesIO(json.dumps(payload).encode("utf-8")))
        with mock.patch.object(sys, "stdin", given), mock.patch.object(sys, "stderr", None), mock.patch.object(fc, "emit", side_effect=SystemExit(0)):
            self.assertEqual(budget_guard.main(), 2)

    def test_a_windows_code_page_changes_nothing(self):
        """The hook is given UTF-8. Read in code page 1252, a closing quote of typography would raise, and the call would be allowed."""
        self.used(3)
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(self.copy / "a.cs"), "content": "\u201c\u201d \u274c \u00c1"},
                   "cwd": str(self.copy), "agent_id": "a1", "agent_type": "builder"}
        r = subprocess.run([sys.executable, str(REPO / "hooks" / "budget_guard.py")], input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                           capture_output=True, env=dict(self.env, PYTHONIOENCODING="cp1252"))
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stderr.startswith(b"BLOCKED [C14]"))


class ReadingTests(Base):
    """Only the lines that name the ticket are parsed."""

    def test_the_same_events_as_the_plain_way(self):
        def line(**event):
            return json.dumps(event, ensure_ascii=False).encode("utf-8")
        self.events.write_bytes(b"\n".join([
            b"\xef\xbb\xbf" + line(n=1, ticket="T-0001"), line(n=2, ticket="T-0002"), b"", line(n=3, ticket="T-0001", said="\u00e4\u274c"),
            b'{"n": 4, "ticket": "T-0001", "torn": "', line(n=5, ticket="T-0001") + b"\r",
            b'{"n": 6, "ticket": "T-0001", "bad": "\xff\xc3"}', b'["T-0001"]', b"   " + line(n=7, ticket="T-0001"),
            line(n=8, ticket="T-00011", deep={"a": ["T-0001"]}), line(n=9), b"[" * 200000 + b"T-0001", line(n=10, ticket="T-0001")]))
        found = budget_guard.events_about(self.events, "T-0001")
        self.assertEqual([e["n"] for e in found], [1, 3, 5, 6, 7, 8, 10])
        self.assertEqual(found, [e for e in fc.read_events_raw() if "T-0001" in json.dumps(e)])

    def test_a_ticket_with_odd_signs_is_found_as_it_is_written(self):
        for ticket in ('a "quoted" one', "back\\slash", "\u00fcml\u00e4ut"):
            fc.emit("tool.used", "x", ticket=ticket)
            self.assertEqual([e["ticket"] for e in budget_guard.events_about(self.events, ticket)], [ticket])

    def test_a_line_that_holds_two_of_the_words_is_one_event(self):
        """With one file for both logs, a call whose command spoke of project.created counted twice."""
        for command in ("grep project.created log/events.jsonl", "ls"):
            fc.emit("tool.used", "Bash", project="pong", actor="builder", ticket="T-0001", data={"command": command})
        self.assertEqual(len(budget_guard.events_about(self.events, "T-0001", "project.created")), 2)
        self.assertEqual(budget_guard.calls_used("T-0001", "pong"), 2)

    def test_no_other_line_is_parsed(self):
        with open(self.events, "w", encoding="utf-8") as fh:
            for n in range(20000):
                fh.write(json.dumps({"type": "tool.used", "ticket": "T-%04d" % (n // 100), "summary": "x" * 300}) + "\n")
        with mock.patch.object(budget_guard.json, "loads", side_effect=json.loads) as parsed:
            self.assertEqual(len(budget_guard.events_about(self.events, "T-0007")), 100)
        self.assertEqual(parsed.call_count, 100)


if __name__ == "__main__":
    unittest.main()
