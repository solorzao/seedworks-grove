"""Tests for hooks/budget_guard.py: C14."""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from studio_case import REPO, Base

sys.path.insert(0, str(REPO / "hooks"))
import budget_guard  # noqa: E402
import factory_common as fc  # noqa: E402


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


class AgentBase(Base):
    """The cap of the test studio is 3. Agents work on ticket T-0001 of the game pong, in the ticket's copy."""

    def setUp(self):
        super().setUp()
        self.copy = self.root / "games" / ".worktrees" / "pong-T-0001" / "games" / "pong"
        (self.copy / "Assets").mkdir(parents=True)
        (self.copy / "game.json").write_text(json.dumps({"slug": "pong"}), encoding="utf-8")

    def used(self, n, actor="builder", agent="a1", ticket="T-0001", project="pong"):
        """n tool calls, as hooks/emit_event.py writes them."""
        for _ in range(n):
            fc.emit("tool.used", "Bash", project=project, actor=actor, ticket=ticket, data={"agent_id": agent, "agent_type": actor})

    def ask(self, kind="builder", tool="Bash", agent="a1", cwd=None, env=None, **tool_input):
        payload = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(cwd or self.copy), "tool_name": tool,
                   "tool_input": tool_input or {"command": "ls"}}
        if kind:
            payload.update(agent_id=agent, agent_type=kind)
        return subprocess.run([sys.executable, str(REPO / "hooks" / "budget_guard.py")], input=json.dumps(payload), capture_output=True,
                              encoding="utf-8", env=dict(self.env, **(env or {})))  # Claude Code reads it so, whatever Windows' code page is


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
        stops = self.log()[3:]  # every stop leaves its event, and the first is of its own kind. None has a folder of this machine
        self.assertEqual([e["type"] for e in stops], ["budget.exceeded"] + ["control.blocked"] * 4)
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
        self.hook("emit_event.py", {"hook_event_name": "PostToolUse", "session_id": "s1", "agent_id": "a1", "agent_type": "builder",
                                    "cwd": str(self.root), "tool_name": "Write", "tool_input": {"file_path": str(self.copy / "a.cs")}})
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

    def test_a_game_that_cannot_be_named_counts_every_call_of_the_ticket(self):
        self.used(2, project="tetris")
        env = {"STUDIO_TICKET": "T-0001", "STUDIO_ROLE": "builder"}
        self.assertEqual(self.ask(None, cwd=self.root, env=env).returncode, 0)
        self.used(1, project="studio")
        self.assertEqual(self.ask(None, cwd=self.root, env=env).returncode, 2)

    def test_a_session_with_a_ticket_is_held_whatever_its_role_and_everything_counts(self):
        self.used(1, actor="qa", agent=None)
        self.used(1, actor="human", agent=None)
        self.used(1)
        self.assertEqual(self.ask().returncode, 0)  # the builder has made one call
        for role in ("qa", "builder", "tech-lead", "human", ""):
            with self.subTest(role):
                self.assertEqual(self.ask(None, env={"STUDIO_TICKET": "T-0001", "STUDIO_ROLE": role}).returncode, 2)
        self.assertEqual(self.ask("qa", env={"STUDIO_TICKET": "T-0001"}).returncode, 2)

    def test_what_the_other_hook_writes_is_what_this_one_counts(self):
        call = {"session_id": "s1", "agent_id": "a1", "agent_type": "builder", "cwd": str(self.root), "tool_name": "Bash",
                "tool_input": {"command": "ls games/.worktrees/pong-T-0001"}}
        for event in ("PostToolUse", "PostToolUse", "PostToolUseFailure"):
            self.assertEqual(self.hook("budget_guard.py", dict(call, hook_event_name="PreToolUse")).returncode, 0)
            self.hook("emit_event.py", dict(call, hook_event_name=event))
        self.assertEqual(self.hook("budget_guard.py", dict(call, hook_event_name="PreToolUse")).returncode, 2)


class KeptTests(AgentBase):
    """That a cap was reached stands in the log that is kept in git. So it holds on a machine that knows nothing of the calls."""

    def setUp(self):
        super().setUp()
        self.trace = self.tmp / "trace.jsonl"  # and self.events is the kept log
        os.environ["STUDIO_TRACE"] = self.env["STUDIO_TRACE"] = str(self.trace)

    def line(self, minute, type, project="pong", ticket="T-0001", **data):
        with open(self.trace if type == "tool.used" else self.events, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": "2026-01-01T00:%02d:00.000000Z" % minute, "project": project, "actor": "builder", "type": type,
                                 "ticket": ticket, "data": data}) + "\n")

    def stops(self):
        return [(e["type"], e["data"]["used"], e["data"]["cap"]) for e in fc.read_events_raw() if e.get("status") == "blocked"]

    def cap(self, calls):
        (self.root / "studio.json").write_text(json.dumps({"budgets": {"tool_calls_per_ticket": calls}}), encoding="utf-8")

    def test_a_ticket_that_was_stopped_elsewhere_is_stopped_here_until_the_cap_is_higher(self):
        self.line(1, "budget.exceeded", used=4, cap=3)
        r = self.ask()
        self.assertEqual(r.returncode, 2)
        self.assertIn("ticket T-0001 has used 4 tool calls (cap 3)", r.stderr)
        self.assertEqual(self.stops(), [("control.blocked", 4, 3)])  # the kept log knows already that this cap was reached
        self.cap(4)
        self.assertEqual(self.ask().returncode, 2)
        self.assertEqual(self.stops()[1:], [("budget.exceeded", 4, 4)])
        self.cap(6)
        for _ in range(2):  # it goes on from 4, not from 0
            self.assertEqual(self.ask().returncode, 0)
            self.used(1)
        self.assertEqual([self.ask().returncode, self.ask().returncode], [2, 2])
        self.assertEqual(self.stops()[2:], [("budget.exceeded", 6, 6), ("control.blocked", 6, 6)])

    def test_the_calls_that_led_to_a_stop_are_not_counted_twice(self):
        for minute in range(3):
            self.line(minute, "tool.used")
        self.line(3, "budget.exceeded", used=3, cap=3)
        self.line(4, "tool.used")
        self.assertEqual(budget_guard.calls_used("T-0001", "pong", True), (4, [3]))

    def test_a_new_game_with_the_name_of_an_old_one_begins_at_nothing(self):
        for minute in range(3):
            self.line(minute, "tool.used")
        self.line(3, "budget.exceeded", used=3, cap=3)
        self.line(4, "project.created", project="tetris", ticket=None)
        self.assertEqual(self.ask().returncode, 2)
        self.line(5, "project.created", ticket=None)
        for minute in (6, 7):
            self.assertEqual(self.ask().returncode, 0)
            self.line(minute, "tool.used")
        self.line(8, "tool.used", project="studio")
        self.assertEqual(self.ask().returncode, 2)
        self.assertEqual(self.stops()[-1], ("budget.exceeded", 3, 3))  # the first stop of the new game's ticket

    def test_the_stop_of_another_game_or_ticket_is_not_this_ones(self):
        unnamed = {"cwd": self.root, "env": {"STUDIO_TICKET": "T-0001"}}  # no game can be named there
        self.line(1, "budget.exceeded", ticket="T-0002", used=9, cap=3)
        self.assertEqual(self.ask(None, **unnamed).returncode, 0)
        self.line(1, "budget.exceeded", project="tetris", used=9, cap=3)
        self.assertEqual(self.ask(None, **unnamed).returncode, 2)
        self.line(1, "budget.exceeded", project="studio", used=9, cap=3)  # the calls of all games, while one could not be named
        self.assertEqual(self.ask().returncode, 0)

    def test_a_kept_line_that_makes_no_sense_changes_nothing(self):
        with open(self.events, "w", encoding="utf-8") as fh:
            for data in (None, [], "x", {}, {"used": "many", "cap": 3}, {"used": None}, {"used": [9], "cap": [3]},
                         {"used": -5, "cap": {}}, {"cap": 1e400}):
                fh.write(json.dumps({"type": "budget.exceeded", "project": "pong", "ticket": "T-0001", "data": data}) + "\n")
            fh.write('{"type": "budget.exceeded", "ticket": "T-0001"\n["T-0001"]\n')
        self.used(2)
        self.assertEqual(self.ask().returncode, 0)
        self.used(1)
        self.assertEqual(self.ask().returncode, 2)

    def test_a_line_that_git_took_away_is_written_again(self):
        self.used(3)
        self.assertEqual([self.ask().returncode, self.ask().returncode], [2, 2])
        self.assertEqual(self.stops(), [("budget.exceeded", 3, 3), ("control.blocked", 3, 3)])
        self.events.unlink(missing_ok=True)
        self.trace.unlink()
        self.used(3)
        self.ask()
        self.assertEqual(self.stops(), [("control.blocked", 3, 3)])  # another call may be writing the line just now
        os.utime(self.tmp / "stops" / "pong-T-0001-3", (0, 0))
        self.ask()
        self.assertEqual(self.stops()[1:], [("budget.exceeded", 3, 3)])

    def test_the_line_is_written_also_where_no_such_file_can_be_made(self):
        (self.tmp / "stops").write_text("in its place", encoding="utf-8")
        self.used(3)
        self.assertEqual([self.ask().returncode, self.ask().returncode], [2, 2])
        self.assertEqual(self.stops(), [("budget.exceeded", 3, 3), ("control.blocked", 3, 3)])


class AfterTheCapTests(AgentBase):
    """Two commands go through after the cap, and no other call does."""

    GO = {  # {repo} is the studio's folder, {/repo} the same as Git Bash writes it on Windows. Each is typed in the studio's folder.
        "Bash": [
            'python tools/worktree.py save --project-dir games/pong T-0001 -m "The paddle moves"',
            "python tools/ticket.py move --project-dir games/pong T-0001 blocked",
            "python3 tools/ticket.py move T-0001 blocked --project-dir=games/pong",
            "py -3 ./tools/ticket.py move --project-dir 'games/my pong' T-0001 blocked",
            'cd "{repo}" && python tools/worktree.py save --project-dir "games/pong" T-0001 -m "a" -m "b"',
            'python "{repo}/tools/worktree.py" save --project-dir games/pong T-0001 -m a',
            'cd "{/repo}" && python tools/ticket.py move --project-dir "{/repo}/games/pong" T-0001 blocked',
            "python tools/worktree.py --as builder/T-0001 save --project-dir games/pong T-0001 -m a 2>&1",
            'python tools/worktree.py save --project-dir games/pong T-0001 -m "a" && '
            "python tools/ticket.py move --project-dir games/pong T-0001 blocked",
            "python tools/worktree.py save --project-dir games/pong T-0001 -m a; "
            "python tools/ticket.py move --project-dir games/pong T-0001 blocked\n",
            "# keep it\npython tools/worktree.py save \\\n  --project-dir games/pong \\\n  T-0001 -m a  # and go",
            'python tools/worktree.py save --project-dir games/pong T-0001 -m "Done: a > b, 5$ | \\"c\\" && d; $HOME; '
            'it\'s \\`not\\` run"',
            "python tools/worktree.py save --project-dir games/pong T-0001 -m 'Done: a > b, $(rm x) `y`'",
            "python tools/worktree.py save --project-dir games/pong T-0001 -m \"$(cat <<'EOF'\nThe paddle moves\n\n"
            "It's \"done\": $(nothing) runs `here`.\nEOF\n)\"",
            'python tools/worktree.py save --project-dir games/pong T-0001 -m "one\n\ntwo"',
            "python tools/worktree.py save --project-dir games/pong T-0001 -m a\r\n",
            "python tools/worktree.py save --project-dir games/pong T-0001 -m a --put-back",
        ],
        "PowerShell": [
            'python tools/worktree.py save --project-dir games/pong T-0001 -m "The paddle moves"',
            "python tools/ticket.py move --project-dir games/pong T-0001 blocked",
            'cd "{repo}"; python tools/ticket.py move --project-dir "games/pong" T-0001 blocked 2>&1  # and stop',
            "python tools/worktree.py save --project-dir games/pong T-0001 -m 'it''s \"done\"' -m \"a \"\"b\"\" `$c\"",
            "python tools/worktree.py save `\r\n  --project-dir games/pong T-0001 -m @'\r\nThe paddle moves\r\n\r\nIt's $(nothing)\r\n'@",
        ]}
    STOP = {
        "Bash": [
            "ls", "", "   ", "cd games/pong", "git add -A && git commit -m a", "python tools/checks.py games/pong",
            "python tools/worktree.py save --project-dir games/pong T-0002 -m T-0001",  # another ticket
            "python tools/worktree.py save --project-dir games/pong T-00011 -m a",
            "python tools/worktree.py save --force --project-dir games/pong T-0001 -m a",
            "python tools/worktree.py land --project-dir games/pong T-0001",
            "python tools/worktree.py remove --force --project-dir games/pong T-0001",
            "python tools/ticket.py move --project-dir games/pong T-0001 review",
            "python tools/ticket.py move --project-dir games/pong T-0001 blocked --put-back",
            "python tools/ticket.py move --project-dir games/pong T-0002 blocked",
            "python tools/ticket.py new --project-dir games/pong --title blocked",
            "python games/pong/tools/ticket.py move --project-dir games/pong T-0001 blocked",  # not the studio's
            "python games/pong/tools/worktree.py save --project-dir games/pong T-0001 -m a",
            "cd games && python tools/ticket.py move --project-dir pong T-0001 blocked",
            "cd nowhere; python ../tools/ticket.py move --project-dir games/pong T-0001 blocked",  # that cd fails
            "cd ~/x; python tools/ticket.py move --project-dir games/pong T-0001 blocked",
            "cd - && python tools/ticket.py move --project-dir games/pong T-0001 blocked",
            "./python tools/ticket.py move --project-dir games/pong T-0001 blocked",
            "python -c 'print(1)' tools/ticket.py move --project-dir games/pong T-0001 blocked",
            "PYTHONPATH=x python tools/ticket.py move --project-dir games/pong T-0001 blocked",
            "python $TOOL move --project-dir games/pong T-0001 blocked",
            'python "$TOOL" move --project-dir games/pong T-0001 blocked',
            'python tools/ticket.py move --project-dir games/pong T-0001 "$blocked"',
            "bash -c 'python tools/ticket.py move --project-dir games/pong T-0001 blocked'",
            "python tools/ticket.py move --project-dir games/pong T-0001 blocked ''2>&1"]  # the word 2
            + ["python tools/ticket.py move --project-dir games/pong T-0001 blocked" + more for more in (
                " && ls", "; ls", "\nls", " & ls", " | sh", " || ls", " > x", " >> x", " < x", " 2>x", " $(ls)", " `ls`", " <(ls)",
                " &", " {a,b}", " *", " extra", "\r ls", " 2>&1#; ls")]
            + ["python tools/worktree.py save --project-dir games/pong T-0001 -m " + said for said in (
                '"$(ls)"', '"`ls`"', '"${x:=y}"', '"$[1+1]"', "$x", "$'a'", '"open', "'open", '"a" ls | sh', '"a"$(ls)', "a\\",
                "*", "a#; ls",  # no comment begins inside of a word
                '"$(cat <<EOF\n$(ls)\nEOF\n)"',  # the shell reads this text
                '"$(cat <<\'EOF\'\na\nEOF\nls)"', '"$(cat <<\'EOF\'\na\nEOF\n\u00a0)"', '"$(cat <<\'EOF\'\na\nEOF\n)" ; ls',
                '"$(cat <<\'EOF\'\na\nEOF)"; ls "$(cat <<\'EOF\'\nb\nEOF\n)"',  # bash ends the text at EOF)
                '"$(cat x <<\'EOF\'\na\nEOF\n)"')],
        "PowerShell": [
            "dir", "", "git commit -m a",
            "python tools/ticket.py move --project-dir ~/pong T-0001 blocked",
            'python tools/ticket.py move --project-dir games/pong T-0001 "$blocked"',
            "& python tools/ticket.py move --project-dir games/pong T-0001 blocked",
            "2>&1 python tools/ticket.py move --project-dir games/pong T-0001 blocked",  # that would be a program's name
            "$x = 1; python tools/ticket.py move --project-dir games/pong T-0001 blocked"]
            + ["python tools/ticket.py move --project-dir games/pong T-0001 blocked" + more for more in (
                "; dir", " | iex", " > x", " $(dir)", " (dir)", " @x", " --% x", "\ndir", " && dir", " {dir}", " a,b")]
            + ["python tools/worktree.py save --project-dir games/pong T-0001 -m " + said for said in (
                '"$(dir)"', '"${x}"', '"open', "'open", '"a\u201d; dir; \u201cb"', "'a\u2019; dir; \u2018b'", '"a"b', "'a'; dir", "a#; dir",
                "@'\na\n'@; dir; @'\nb\n'@", "@'\na\n\u2019@; dir; @'\nb\n'@", '@"\n$(dir)\n"@')]}

    def ends(self, shell, command):
        command = command.replace("{repo}", str(REPO)).replace("{/repo}", re.sub("^([A-Za-z]):", r"/\1", REPO.as_posix()))
        return budget_guard.only_ends_the_work({"tool_name": shell, "cwd": str(REPO), "tool_input": {"command": command}}, "T-0001")

    def test_the_two_commands_however_they_are_typed(self):
        for shell, commands in self.GO.items():
            for command in commands:
                with self.subTest(shell, command=command):
                    self.assertTrue(self.ends(shell, command))

    def test_anything_more_or_anything_else_is_stopped(self):
        for shell, commands in self.STOP.items():
            for command in commands:
                with self.subTest(shell, command=command):
                    self.assertFalse(self.ends(shell, command))

    def test_what_is_no_command_is_stopped(self):
        command = self.GO["Bash"][0]
        for payload in ({}, {"tool_name": "Bash"}, {"tool_name": "Bash", "cwd": str(REPO), "tool_input": {"command": 5}},
                        {"tool_name": "Bash", "tool_input": {"command": command}},
                        {"tool_name": "Write", "cwd": str(REPO), "tool_input": {"command": command}},
                        {"tool_name": "Bash", "cwd": 7, "tool_input": {"command": command}}):
            with self.subTest(payload):
                self.assertFalse(budget_guard.only_ends_the_work(payload, "T-0001"))

    def test_a_long_command_is_read_in_a_moment(self):
        for command in ('"' + "a" * 200000, "'" + "\n" * 200000, "\\\n" * 100000, "a;" * 100000, "\"$(cat <<'E'\n" + "a\n" * 100000,
                        '"' + "\\\\" * 100000):
            with self.subTest(command[:9]):
                self.assertFalse(self.ends("Bash", command))

    def test_the_hook_lets_them_through_and_the_message_shows_them_as_they_are_typed(self):
        self.used(3)
        gone = self.copy / "gone"  # a hook is started all the same when the folder of the call is there no more
        for shell, cwd in (("Bash", REPO), ("Bash", self.copy), ("Bash", gone), ("PowerShell", REPO), ("PowerShell", self.copy)):
            r = self.ask(tool=shell, cwd=cwd, command="ls")
            shown = re.findall(r"`([^`]*)`", r.stderr)
            with self.subTest(shell, cwd=cwd, shown=shown):
                self.assertEqual((r.returncode, len(shown)), (2, 2))
                self.assertFalse(shell == "PowerShell" and "&&" in r.stderr)  # Windows' own PowerShell does not know it
                for command in shown:
                    r = self.ask(tool=shell, cwd=cwd, command=command.replace("<game>", "games/pong"))
                    self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(self.ask(tool="Edit", file_path=str(self.copy / "a.cs"), command=shown[0]).returncode, 2)

    def test_the_studios_folder_is_shown_as_it_is_called_also_on_a_windows_code_page(self):
        self.used(3)
        home = self.tmp / "J\u00f6rgs \u0141\u00f3d\u017a"
        for folder in ("hooks", "tools"):
            shutil.copytree(REPO / folder, home / folder, ignore=shutil.ignore_patterns("__pycache__"))
        payload = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": str(self.copy), "agent_id": "a1", "agent_type": "builder"}
        r = subprocess.run([sys.executable, str(home / "hooks" / "budget_guard.py")], input=json.dumps(payload).encode("utf-8"),
                           capture_output=True, env=dict(self.env, PYTHONIOENCODING="cp1252"))
        self.assertIn('`cd "%s" && python tools/worktree.py save' % home.resolve(), r.stderr.decode("utf-8"))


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

    def test_no_other_line_is_parsed(self):
        with open(self.events, "w", encoding="utf-8") as fh:
            for n in range(20000):
                fh.write(json.dumps({"type": "tool.used", "ticket": "T-%04d" % (n // 100), "summary": "x" * 300}) + "\n")
        with mock.patch.object(budget_guard.json, "loads", side_effect=json.loads) as parsed:
            self.assertEqual(len(budget_guard.events_about(self.events, "T-0007")), 100)
        self.assertEqual(parsed.call_count, 100)


if __name__ == "__main__":
    unittest.main()
