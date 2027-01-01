"""Tests for hooks/budget_guard.py: C14."""
import datetime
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

    def test_what_is_done_after_the_stop_counts_too_and_the_message_says_what_the_human_can_do(self):
        self.used(3)
        self.assertIn("used 3 tool calls (cap 3)", self.ask().stderr)
        self.used(2)  # reading for the report, and the two commands
        self.cap(5)
        said = self.ask().stderr
        self.assertIn("used 5 tool calls (cap 5)", said)
        self.assertIn("The human gives the ticket as many calls again, or splits it.", said)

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
                     "The conversation with the human moves the ticket to `blocked`", "gives it as many calls again"):
            self.assertIn(part, r.stderr)

    def test_a_long_command_is_read_in_a_moment(self):
        self.used(3)
        begun = time.monotonic()
        self.assertEqual(self.ask(command="worktree.py " * 20000).returncode, 2)
        self.assertLess(time.monotonic() - begun, 10)


class MoreStepsTests(AgentBase):
    """The person gives one ticket the whole limit once more (tools/ticket.py more-steps, which a click on the dashboard calls too)."""

    def more(self, ticket="T-0001", project="pong", actor="human"):
        fc.emit("ticket.more_steps", "x", project=project, actor=actor, ticket=ticket)

    def stopped(self):
        r = self.ask()
        return r.stderr.partition(". ")[0].partition(": ")[2] if r.returncode else ""

    def test_each_time_the_person_says_so_it_is_the_whole_limit_again(self):
        self.used(3)
        self.assertIn("used 3 tool calls (cap 3)", self.stopped())
        self.more()
        self.assertEqual(self.stopped(), "")
        self.used(3)
        self.assertIn("used 6 tool calls (cap 6)", self.stopped())
        self.more()
        self.more()
        self.used(5)
        self.assertEqual(self.stopped(), "")
        self.used(1)
        self.assertIn("used 12 tool calls (cap 12)", self.stopped())

    def test_only_what_the_person_has_said_counts_and_only_for_this_ticket_of_this_game(self):
        self.more()
        fc.emit("project.created", "pong begins anew", project="pong", actor="human")
        for not_theirs in ({"actor": "builder"}, {"actor": "producer"}, {"actor": "system"}, {"ticket": "T-0002"}, {"project": "frog"}):
            self.more(**not_theirs)
        self.used(3)
        self.assertIn("used 3 tool calls (cap 3)", self.stopped())


class ClockTests(AgentBase):
    """An agent is told after 45 minutes of its own, and stopped after 90. One has compared for 70 minutes how often Godot crashes."""

    ROLES = ("qa", "builder", "reviewer", "tech-lead", "designer", "producer")
    ENDS = ('python tools/worktree.py save --project-dir games/pong T-0001 -m "as it is"', "python tools/worktree.py --as qa/T-0001 verify T-0001",
            "python tools/ticket.py move --project-dir games/pong T-0001 building", "python tools/studio_events.py emit --type bug.reproduced")

    def lines(self, *ago, agent="a1", actor="qa", type="tool.used", tool="Bash"):
        """One line of the agent's for each of these, so many minutes ago."""
        now = datetime.datetime.now(datetime.timezone.utc)
        with open(self.events, "a", encoding="utf-8") as fh:
            for minutes in ago:
                when = (now - datetime.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
                fh.write(json.dumps({"ts": when, "project": "pong", "actor": actor, "type": type, "ticket": "T-0002",
                                     "data": {"agent_id": agent, "agent_type": actor, "tool_name": tool}}) + "\n")

    def told(self, r):
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        if not r.stdout:
            return None
        said = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(set(said), {"hookEventName", "additionalContext"})  # nothing that would also say yes to the call
        self.assertEqual(said["hookEventName"], "PreToolUse")
        return said["additionalContext"]

    def test_it_is_told_in_time_and_its_call_goes_through(self):
        for role in self.ROLES:
            with self.subTest(role):
                self.lines(*range(44, 0, -4), agent=role + "1", actor=role)
                self.assertIsNone(self.told(self.ask(role, agent=role + "1", cwd=self.root)))
                self.lines(*range(46, 0, -5), agent=role + "2", actor=role)
                for tool, given in (("Bash", {"command": "ls"}), ("Write", {"file_path": str(self.root / "a.txt")})):
                    said = self.told(self.ask(role, tool=tool, agent=role + "2", cwd=self.root, **given))
                    for part in ("at work for 46 minutes, and after 90 you are stopped", "what is known and what is not", "I could not find out"):
                        self.assertIn(part, said)
        self.assertNotIn("control.blocked", {e["type"] for e in self.log()})

    def test_it_is_stopped_when_it_goes_on_and_can_still_end(self):
        for role in self.ROLES:
            with self.subTest(role):
                self.lines(*range(91, 0, -9), agent=role, actor=role)
                r = self.ask(role, agent=role, cwd=self.root)
                self.assertEqual((r.returncode, r.stdout), (2, ""))
                self.assertTrue(r.stderr.startswith("BLOCKED [C14] C14 clock (P4): this %s agent has been at work for 91 minutes (limit 90)." % role),
                                r.stderr)
                stop = self.log()[-1]
                self.assertEqual((stop["type"], stop["control"], stop["status"], stop["actor"]), ("control.blocked", "C14", "blocked", role))
                self.assertEqual(stop["data"], {"minutes": 91, "cap": 90, "agent_id": role, "agent_type": role})
        for command in self.ENDS:
            self.assertEqual(self.ask("qa", agent="qa", command=command).returncode, 0, command)
        for command in ("python tools/worktree.py list", "python tools/ticket.py list", "python tools/godot_run.py boot games/pong"):
            self.assertEqual(self.ask("qa", agent="qa", command=command).returncode, 2, command)
        self.assertEqual(self.ask("qa", "Write", agent="qa", file_path=str(self.copy / "a.txt")).returncode, 2)

    def test_the_commands_with_which_it_ends_are_no_way_to_go_on_for_ever(self):
        self.lines(97, *range(88, 0, -8), *[2 - n / 20 for n in range(budget_guard.LAST_CALLS - 1)])  # three seconds from one to the next
        self.assertEqual(self.ask("qa", command=self.ENDS[1]).returncode, 0)
        self.lines(1)
        r = self.ask("qa", command=self.ENDS[1])
        self.assertEqual(r.returncode, 2)
        self.assertIn("No command and no edit of yours goes through any more", r.stderr)

    def test_what_it_has_sent_at_the_same_moment_takes_one_of_its_last_calls(self):
        self.lines(97, *range(88, 0, -8), *[1 - n / 600 for n in range(budget_guard.LAST_CALLS + 5)])  # a tenth of a second
        self.assertEqual(self.ask("qa", command="ls").returncode, 2)
        self.assertEqual(self.ask("qa", command=self.ENDS[0]).returncode, 0)

    def test_what_it_reads_after_its_time_takes_none_of_the_calls_with_which_it_ends(self):
        """This hook is not asked before a Read. Whoever reads once more what to answer could not save any more."""
        self.lines(97, *range(88, 0, -8))
        self.lines(*[1] * (budget_guard.LAST_CALLS + 5), tool="Read")
        self.assertEqual(self.ask("qa", command="ls").returncode, 2)
        self.assertEqual(self.ask("qa", command=self.ENDS[0]).returncode, 0)

    def test_an_agent_that_had_ended_and_is_begun_again_was_not_at_work_between(self):
        """The conversation goes on with the same tech-lead or producer again and again: eleven times here, for a minute each."""
        for ago in range(130, 0, -12):
            self.lines(ago, type="agent.started")
            self.lines(ago - 1, type="agent.stopped")
        self.assertIsNone(self.told(self.ask("qa")))

    def test_a_night_in_which_nothing_went_on_counts_as_ten_minutes(self):
        self.lines(620, 615, 5)  # 5 + 10 + 5: the computer slept, or Claude Code waited
        self.assertIsNone(self.told(self.ask("qa")))
        self.lines(600, 595, 590, 585, 580, agent="a2")  # 20 before the night and 10 of it, and no more however late it asks
        self.assertIsNone(self.told(self.ask("qa", agent="a2")))

    def test_its_time_begins_with_its_start_and_is_its_own(self):
        self.lines(50, type="agent.started")
        self.lines(*range(42, 0, -8))
        self.assertIn("for 50 minutes", self.told(self.ask("qa")))
        self.assertIsNone(self.told(self.ask("qa", agent="a2")))  # a fresh one of the same ticket
        self.assertIsNone(self.told(self.ask("qa", agent="a")))

    def test_the_time_goes_on_while_it_is_stopped(self):
        """Its refused calls leave no `tool.used`, and its stops are lines of its own: no limit comes down again."""
        self.lines(*range(100, 10, -9))
        for _ in range(3):
            self.assertEqual(self.ask("qa").returncode, 2)

    def test_the_conversation_and_the_person_have_no_clock(self):
        self.lines(*range(300, 0, -5), agent=None, actor="human")
        self.lines(*range(300, 0, -5), agent=None, actor="qa")
        self.assertIsNone(self.told(self.ask(None)))
        self.assertIsNone(self.told(self.ask(None, env={"STUDIO_ROLE": "qa"})))

    def test_the_builder_of_a_sketch_and_one_whose_ticket_is_not_known_have_it_too(self):
        self.lines(*range(95, 0, -5), actor="builder")
        self.assertIn("C14 clock", self.ask(cwd=self.root).stderr)
        self.assertIn("C14 clock", self.ask().stderr)

    def test_the_numbers_stand_in_studio_json_and_a_bad_one_is_the_default(self):
        shipped = json.loads((REPO / "studio.json").read_text(encoding="utf-8"))["budgets"]
        self.assertEqual((shipped["minutes_until_told"], shipped["minutes_until_stopped"]), (budget_guard.UNTIL_TOLD, budget_guard.UNTIL_STOPPED))
        self.lines(*range(30, 0, -5))
        self.lines(*range(95, 0, -5), agent="a2")
        for told, stopped, answers in ((20, 60, (True, 2)), (20, 25, (None, 2)), (200, 300, (False, 0)), ("soon", None, (False, 2)),
                                       (True, 1e400, (False, 2))):
            with self.subTest(told=told, stopped=stopped):
                (self.root / "studio.json").write_text(json.dumps({"budgets": {"minutes_until_told": told, "minutes_until_stopped": stopped}}),
                                                       encoding="utf-8")
                young = self.ask("qa")
                self.assertEqual((bool(young.stdout) if young.returncode == 0 else None, self.ask("qa", agent="a2").returncode), answers)
        (self.root / "studio.json").write_text("{ torn", encoding="utf-8")
        self.assertEqual(self.ask("qa", agent="a2").returncode, 2)

    def test_qa_and_build_say_what_comes_of_it(self):
        self.assertIn("When you are told how long you have been at work (C14), end", (REPO / ".claude/agents/qa.md").read_text(encoding="utf-8"))
        self.assertRegex((REPO / ".claude/skills/build/SKILL.md").read_text(encoding="utf-8").partition("## At a no")[2],
                         r"The clock has stopped an agent, .*\(C14\): a fresh one .* is one of the three rounds\. One without a ticket, .* half done .*: a fresh one")
        self.lines(*range(100, 0, -9), actor="tech-lead")
        self.assertIn("answer that your time was over: what is known", self.ask("tech-lead", command="ls").stderr)  # else a half plan looks like a whole one

    def test_lines_that_cannot_be_read_stop_nobody(self):
        self.lines(10)
        with open(self.events, "a", encoding="utf-8") as fh:
            for ts in (None, "2026-02-31T00:00:00.000000Z", "yesterday"):
                fh.write(json.dumps({"ts": ts, "type": "tool.used", "data": {"agent_id": "a1"}}) + "\n")
            fh.write('{"type": "tool.used", "data": "a1"}\n{"type": "tool.used", "data": {"agent_id": "a1"\n')
        self.assertIsNone(self.told(self.ask("qa")))

    def test_a_clock_that_was_ahead_stops_nobody(self):
        with mock.patch.object(fc, "_now", lambda: "2199-01-01T00:00:00.000000Z"):
            self.used(3, actor="qa")
        self.assertIsNone(self.told(self.ask("qa")))


class FaultTests(AgentBase):
    def test_a_cap_that_cannot_be_read_is_the_default(self):
        for budgets in (None, [], {}, {"tool_calls_per_ticket": "many"}, {"tool_calls_per_ticket": True}, {"tool_calls_per_ticket": 1e400}):
            with self.subTest(budgets):
                self.assertEqual(budget_guard.budget_cap({"budgets": budgets}), 250)
        self.assertEqual(budget_guard.budget_cap({}), 250)
        (self.root / "studio.json").write_text("{ torn", encoding="utf-8")
        self.used(249)
        self.assertEqual(self.ask().returncode, 0)
        self.used(1)
        r = self.ask()
        self.assertEqual(r.returncode, 2)
        self.assertIn("250 tool calls (cap 250)", r.stderr)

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
        self.assertEqual(budget_guard.calls_used("T-0001", "pong"), (2, 0))

    def test_no_other_line_is_parsed(self):
        with open(self.events, "w", encoding="utf-8") as fh:
            for n in range(20000):
                fh.write(json.dumps({"type": "tool.used", "ticket": "T-%04d" % (n // 100), "summary": "x" * 300}) + "\n")
        with mock.patch.object(budget_guard.json, "loads", side_effect=json.loads) as parsed:
            self.assertEqual(len(budget_guard.events_about(self.events, "T-0007")), 100)
        self.assertEqual(parsed.call_count, 100)


if __name__ == "__main__":
    unittest.main()
