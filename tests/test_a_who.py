"""Tests for who is asking: tools/factory_common.py asker, --as, guards_seen, not_the_person (C5, C12, C14, C19). And for what a tool
starts: a program that it looks for on PATH, and Godot."""
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from studio_case import REPO, Base

sys.path.insert(0, str(REPO / "hooks"))
import factory_common as fc  # noqa: E402
import shell_guard  # noqa: E402


class AskerTests(Base):
    def ask(self, agent=None, role=None, ticket=None, cwd=None, tool="Bash", project=None, **tool_input):
        payload = {"tool_name": tool, "tool_input": tool_input, "cwd": str(cwd or self.root), "session_id": "s1"}
        if agent is not None:
            payload.update(agent_type=agent, agent_id="a1")
        env = {k: v for k, v in (("STUDIO_ROLE", role), ("STUDIO_TICKET", ticket), ("STUDIO_PROJECT", project)) if v}
        with mock.patch.dict(os.environ, env):
            return fc.asker(payload)

    def test_the_conversation_is_the_person_and_an_agent_is_what_it_is_called(self):
        self.assertEqual(self.ask().role, "human")
        for name in ("builder", "qa", "tech-lead", "designer", "producer", "reviewer"):
            self.assertEqual(self.ask(name).role, name)
        self.assertEqual([self.ask(name).role for name in ("Builder", " QA ", "grove:builder", "Tech-Lead", "grove:sub:builder")],
                         ["builder", "qa", "builder", "tech-lead", "builder"])

    def test_an_agent_that_is_none_of_the_studios_is_not_the_person(self):
        for name in ("general-purpose", "Explore", "human", "system", ""):
            with self.subTest(name):
                self.assertEqual(self.ask(name).role, "system")

    def test_a_conversation_begun_with_an_agents_name_is_still_the_conversation(self):
        """`claude --agent <name>` sends agent_type and no agent_id."""
        def begun_as(name, **env):
            with mock.patch.dict(os.environ, env):
                return fc.asker({"tool_name": "Bash", "tool_input": {"command": "ls"}, "agent_type": name, "session_id": "s1"}).role
        self.assertEqual([begun_as(name) for name in ("assistant", "general-purpose", "human", "system", "builder", "grove:qa")],
                         ["human", "human", "human", "human", "builder", "qa"])
        self.assertEqual(begun_as("assistant", STUDIO_ROLE="qa"), "qa")

    def test_an_unknown_agent_at_work_in_a_tickets_copy_is_held_to_the_builders_rules(self):
        copy = self.root / "games" / ".worktrees" / "pong-T-0007"
        for how in ({"cwd": copy, "command": "dotnet build"}, {"tool": "Write", "file_path": str(copy / "games" / "pong" / "a.cs")},
                    {"command": "cat games/.worktrees/pong-T-0007/x"}, {"command": r"type C:\grove\games\.worktrees\pong-T-0007\x"},
                    {"command": "cd games/.worktrees && echo {} > pong-T-0007/games/pong/tests/expected.json"},
                    {"command": "W=games/.worktrees; echo {} > $W/pong-T-0007/games/pong/tests/expected.json"},
                    {"command": "cd games/.worktrees && git -C pong-T-0007 commit -am x"}):
            with self.subTest(how):
                who = self.ask("general-purpose", **how)
                self.assertEqual((who.role, who.ticket, who.project), ("builder", "T-0007", "pong"))
        self.assertEqual((self.ask("qa", cwd=copy).role, self.ask(cwd=copy).role), ("qa", "human"))

    def test_an_unknown_agent_that_writes_elsewhere_is_no_builder_although_it_began_in_a_copy(self):
        copy = self.root / "games" / ".worktrees" / "pong-T-0007"
        for how in ({"tool": "Write", "file_path": str(self.game / "docs" / "spec.md")}, {"tool": "Read", "file_path": str(copy / "a.cs")}):
            with self.subTest(how):
                self.assertEqual(self.ask("general-purpose", cwd=copy, **how).role, "system")

    def test_a_hook_can_say_which_files_a_command_writes(self):
        copy = self.root / "games" / ".worktrees" / "pong-T-0007"
        def role(*writes):
            return fc.asker({"tool_name": "Bash", "tool_input": {"command": "cat %s/a.cs" % copy}, "cwd": str(self.root), "agent_id": "a1",
                             "agent_type": "Explore", "writes": list(writes)}).role
        self.assertEqual((role(), role("/tmp/x"), role(str(copy / "a.cs"))), ("system", "system", "builder"))

    def test_the_stricter_of_the_two_counts(self):
        self.assertEqual(self.ask("qa", role="builder").role, "builder")
        self.assertEqual(self.ask("general-purpose", role="builder").role, "builder")
        self.assertEqual(self.ask("builder", role="qa").role, "builder")
        self.assertEqual(self.ask("reviewer", role="qa").role, "reviewer")
        self.assertEqual(self.ask("Explore", role="qa").role, "qa")
        self.assertEqual(self.ask("qa", role="bulder").role, "builder")  # a misspelt role is the builder

    def test_the_ticket_is_the_one_set_or_the_one_that_the_call_names(self):
        self.assertIsNone(self.ask("builder", command="ls").ticket)
        self.assertEqual(self.ask("builder", command="ls games/.worktrees/pong-T-0004/a").ticket, "T-0004")
        self.assertEqual(self.ask("builder", ticket="T-0001", command="ls games/.worktrees/pong-T-0004/a").ticket, "T-0001")
        self.assertIsNone(self.ask(command="ls").ticket)

    def test_the_file_says_more_than_the_folder_and_what_is_set_more_than_both(self):
        one, two = (str(self.root / "games" / ".worktrees" / name) for name in ("pong-T-0001", "tetris-T-0002"))
        for tool, key in (("Read", "file_path"), ("Read", "notebook_path"), ("Grep", "path"), ("Glob", "path")):
            with self.subTest(tool=tool, key=key):
                who = self.ask("builder", tool=tool, cwd=one, **{key: two + "/a"})
                self.assertEqual((who.ticket, who.project), ("T-0002", "tetris"))
        who = self.ask("builder", cwd=one, command="cat %s/a" % two)
        self.assertEqual((who.ticket, who.project), ("T-0002", "tetris"))
        who = self.ask("builder", tool="Write", cwd=one, file_path="/x/World.cs")  # in no copy: then the folder is all there is to go by
        self.assertEqual((who.ticket, who.project), ("T-0001", "pong"))
        self.assertEqual(self.ask("builder", project=" pacman ", tool="Read", file_path=two + "/a").project, "pacman")
        self.assertEqual(self.ask(tool="Read", file_path=str(self.game / "a.cs")).project, "demo")  # no copy at all: whose folder it is
        self.assertEqual(self.ask(cwd=self.game / "docs", command="ls").project, "demo")

    def test_a_command_says_which_game_an_agent_without_a_ticket_is_at_work_on(self):
        """The tech lead wrote a plan for minutes with `cat games/pong/...`, in the studio's folder. The log had it at work on nothing, and
        the page went on asking the person for that plan."""
        (self.root / "studio.json").write_text(json.dumps({"projects": [
            {"slug": "pong", "path": "games/pong"}, {"slug": "pong-2", "path": "games/pong-2"}, {"slug": "far", "path": "D:/my games/far"},
            {"slug": "no-path"}, "nonsense", {"slug": "empty", "path": ""}]}), encoding="utf-8")
        for command, game in (
                ("ls . games/pong games/pong/docs; cat games/pong/docs/{concept,design}.md", "pong"), ("cd /x/studio/games/pong; cat Assets/Sim/World.cs", "pong"),
                (r'type C:\x\Games\Pong\game.json', "pong"), ('python tools/ticket.py new --project-dir "games/pong" --title "x"', "pong"),
                ("cat games/pong-2/README.md", "pong-2"), ('python tools/checks.py "D:/my games/far" --godot', "far"),
                (r'cd "D:\my games\far" && git status', "far"),
                ("cat docs/engine-seams.md", "studio"), ("diff games/pong/a games/pong-2/a", "studio"), ("ls mygames/pong games/pong.old games/pong_", "studio")):
            with self.subTest(command):
                self.assertEqual([self.ask(agent, command=command).project for agent in ("tech-lead", None)], [game, game])
        self.assertEqual(self.ask("tech-lead", cwd=self.game, command="cat ../../studio/games/pong/game.json").project, "pong")  # more than the folder
        self.assertEqual(self.ask("tech-lead", project="far", command="ls games/pong").project, "far")
        who = self.ask("builder", ticket="T-0001", command="ls games/pong")  # what a rule goes by stays as it was
        self.assertEqual((who.ticket, who.project), ("T-0001", "studio"))
        who = self.ask("qa", command="cat games/pong-2/a games/.worktrees/pong-T-0001/games/pong/a")
        self.assertEqual((who.ticket, who.project), ("T-0001", "pong"))

    def test_windows_does_not_mind_capitals_in_the_name_of_a_copy(self):
        for text in (r"c:\grove\games\.worktrees\pong-t-0007\games\pong\a.cs", r"C:\GROVE\GAMES\.WORKTREES\pong-T-0007", "/x/.Worktrees/pong-t-0007"):
            self.assertEqual(fc.copy_of(text), ("pong", "T-0007"))
        for text in ("games/pong-T-0007/a", ".worktrees/pong-T-0007x/a", ".worktrees/pong-T-0007-old/a", ".worktrees/pong-T-07/a", ".worktrees/T-0007", None):
            self.assertEqual(fc.copy_of(text), (None, None), text)
        (self.root / "studio.json").write_text('{"projects": [{"slug": "Pong", "path": "games/Pong"}]}', encoding="utf-8")
        self.assertEqual(self.ask("builder", command="cat games/.worktrees/PONG-t-0007/a").project, "Pong")  # as the log knows it

    def test_whatever_the_hook_is_given_it_answers(self):
        for payload in (None, [], {}, {"tool_input": None}, {"tool_input": [1]}, {"agent_type": 5, "agent_id": {}, "cwd": 7, "session_id": []},
                        {"tool_input": {"file_path": 3, "command": ["a"]}, "cwd": "\x00"}, {"tool_input": {"command": "ls"}, "writes": "all"},
                        {"tool_name": "Write", "tool_input": {"file_path": "\ud83d\x00" + "x" * 300}, "cwd": "/nowhere"}):
            with self.subTest(payload):
                self.assertEqual(fc.asker(payload).role, "human")
        self.assertEqual(fc.asker({"writes": [3, None, "\x00", {}], "agent_id": "a", "tool_input": {"command": "x"}}).role, "system")

    def test_it_answers_in_a_folder_that_is_gone_and_about_one_that_may_not_be_looked_into(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "agent_type": "builder", "agent_id": "a1"}
        with mock.patch("os.getcwd", side_effect=FileNotFoundError(2, "gone")), mock.patch.object(Path, "cwd", side_effect=FileNotFoundError(2, "gone")):
            self.assertEqual((fc.asker(payload).role, fc.asker(payload).project, fc.project_slug()), ("builder", "studio", "studio"))
            with mock.patch.dict(os.environ):
                del os.environ["STUDIO_ROOT"]
                self.assertEqual(fc.studio_root(), REPO)
        with mock.patch.object(Path, "is_file", side_effect=PermissionError(13, "Permission denied")):
            self.assertEqual(fc.asker(dict(payload, tool_input={"file_path": str(self.game / "a.cs")})).project, "studio")


class KeptTicketTests(Base):
    """An agent works on one ticket for as long as it lives (.studio/agents/<its id>). `call` is one that went through."""

    def setUp(self):
        super().setUp()
        games = self.root / "games"
        (self.root / "studio.json").write_text(json.dumps({"projects": [{"slug": s, "path": "games/" + s} for s in ("pong", "tetris")]}), encoding="utf-8")
        for slug, tid in (("pong", "T-0001"), ("pong", "T-0002"), ("tetris", "T-0002")):
            for place in (games / slug, games / ".worktrees" / ("%s-%s" % (slug, tid)) / "games" / slug):
                (place / "tickets").mkdir(parents=True, exist_ok=True)
                (place / "game.json").write_text(json.dumps({"slug": slug}), encoding="utf-8")
                (place / "tickets" / (tid + ".md")).write_text("---\nid: %s\n---\n" % tid, encoding="utf-8")
        (self.root / "tools").mkdir()
        for name in ("ticket.py", "worktree.py"):  # hooks/shell_words.py takes nothing else for a tool of the studio's
            (self.root / "tools" / name).write_text("import factory_common\n", encoding="utf-8")
        self.one, self.two, self.other = (str(games / ".worktrees" / name) for name in ("pong-T-0001", "pong-T-0002", "tetris-T-0002"))
        self.kept = self.events.parent / "agents"

    def call(self, tool="Bash", what="ls", agent="builder", agent_id="a1", cwd=None, **more):
        key = {"Bash": "command", "Grep": "path", "Glob": "path"}.get(tool, "file_path")
        who = fc.asker(shell_guard.told({"hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": {key: what}, "agent_type": agent,
                                         "agent_id": agent_id, "cwd": str(cwd or self.root), **more}))  # as hooks/emit_event.py asks
        return who.role, who.ticket, who.project

    def test_it_keeps_the_ticket_in_whose_copy_it_first_wrote(self):
        mine = ("builder", "T-0002", "pong")
        self.assertEqual(self.call("Write", self.two + "/games/pong/World.cs", cwd=self.one), mine)  # it began in the folder of another one
        written = (self.kept / "a1").read_bytes()
        self.assertEqual(json.loads(written), {"role": "builder", "ticket": "T-0002", "project": "pong"})
        for tool, what in (("Read", self.one + "/a.cs"), ("Grep", self.one), ("Glob", self.other), ("Bash", "ls"), ("Bash", "cat '%s/a.cs'" % self.one),
                           ("Bash", "python tools/ticket.py move --project-dir games/pong T-0001 review"), ("Edit", self.one + "/b.cs"),
                           ("Write", self.other + "/games/tetris/b.cs"), ("Write", str(self.root / "games" / "pong" / "a.cs"))):
            with self.subTest(tool=tool, what=what):
                self.assertEqual(self.call(tool, what, cwd=self.one), mine)
        self.assertEqual((self.kept / "a1").read_bytes(), written)
        self.assertEqual(self.call(agent_id="a2"), ("builder", None, "studio"))  # another agent has none yet

    def test_it_keeps_the_ticket_for_which_it_first_runs_a_tool(self):
        (Path(self.two) / "games" / "pong" / "game.json").write_text("{", encoding="utf-8")  # a builder may write it: the folder tells the game
        for n, command in enumerate((
                "cd '%s/games/pong' && python '%s/tools/ticket.py' move --project-dir . T-0002 building" % (self.two, self.root),
                "python tools/ticket.py move --project-dir games/pong T-0002 building",
                "python3 ./tools/worktree.py save --project-dir=games/pong T-0002 -m 'not T-0001'",
                "cd '%s' && python tools/ticket.py --as builder/T-0001 move T-0002 building --project-dir games/pong" % self.root,
                "STUDIO_PROJECT=pong python '%s/tools/worktree.py' save --project-dir '%s/games/pong' -m \"T-0001\" T-0002; ls" % (REPO, self.root),
                "git status # T-0001\npython tools/ticket.py list --project-dir games/pong && python tools/ticket.py move --project-dir games/pong T-0002 qa",
                # what the shell guard sees counts, however it is written: there was a second reader here, which saw less
                "if ! python tools/worktree.py save --project-dir games/pong T-0002 -m T-0001; then echo no; fi",
                "timeout 60 python -X utf8 tools/ticket.py move --project games/pong T-0002 building",
                "G=games/pong; for t in T-0002; do python tools/ticket.py move --project-dir $G $t building; done",
                "cd games/pong && python ../../tools/ticket.py move --project-dir . T-0077 qa; python ../../tools/ticket.py move --project-dir . T-0002 qa")):
            with self.subTest(command):
                for what in (command, "ls", "cat '%s/a.cs'" % self.one):
                    self.assertEqual(self.call(what=what, agent_id="b%d" % n), ("builder", "T-0002", "pong"))

    def test_a_call_that_was_refused_or_failed_binds_nothing(self):
        """One slip, a refused write or a mistyped number, shut a builder out of its own copy for the rest of its life."""
        mine = self.one + "/games/pong/World.cs"
        for agent in ("builder", "general-purpose"):
            for n, slip in enumerate((("Write", self.two + "/games/pong/tests/a.json"), ("Bash", "python tools/ticket.py move --project-dir games/pong T-0002 building"))):
                for event in ("PreToolUse", "PostToolUseFailure", None):  # before the guards have judged it, and when it failed
                    with self.subTest(agent=agent, slip=slip, event=event):
                        self.assertEqual(self.call(*slip, agent=agent, agent_id="s", hook_event_name=event), ("builder", "T-0002", "pong"))
                        self.assertEqual(self.call("Write", mine, agent=agent, agent_id="s", hook_event_name="PreToolUse"), ("builder", "T-0001", "pong"))
                        self.assertFalse(self.kept.exists())
        self.call("Write", mine)
        self.assertEqual(self.call("Write", self.two + "/a.cs", hook_event_name="PreToolUse"), ("builder", "T-0001", "pong"))

    def test_what_it_only_reads_or_names_binds_nothing(self):
        for n, (tool, what, ticket) in enumerate((
                ("Read", self.one + "/a.cs", "T-0001"), ("Grep", self.one, "T-0001"), ("Glob", self.one, "T-0001"),
                ("Bash", "git -C '%s' log" % self.one, "T-0001"), ("Bash", "cp '%s/a.cs' ." % self.one, "T-0001"),
                ("Bash", "dotnet build # .worktrees/pong-T-9999", "T-9999"),
                ("Bash", "python tools/ticket.py move --project-dir games/pong T-0077 building", "T-0077"),  # there is no such ticket
                ("Bash", "cd games/pong; python ../../tools/ticket.py move T-0001 building; ls", "T-0001"),  # the tool wants --project-dir
                ("Write", str(self.root / "games" / ".worktrees" / "pong-T-0055" / "a.cs"), "T-0055"),  # nor such a copy
                ("Bash", 'echo "python tools/ticket.py move --project-dir games/pong T-0001 building"', None),
                ("Bash", "cat > notes.txt <<EOF\npython tools/ticket.py move --project-dir games/pong T-0001 building\nEOF", None),
                ("Bash", "python tools/ticket.py new --project-dir games/pong --title 'After T-0001'", None),
                ("Bash", "git commit -m 'python tools/ticket.py move --project-dir games/pong T-0001 done'", None))):
            with self.subTest(tool=tool, what=what):
                self.assertEqual(self.call(tool, what, agent_id="c%d" % n)[:2], ("builder", ticket))
                self.assertEqual(self.call(agent_id="c%d" % n), ("builder", None, "studio"))
        self.assertEqual(self.call(cwd=self.one, agent_id="d")[1], "T-0001")  # the folder that it was started in
        self.assertEqual(self.call(agent_id="d")[1], None)
        self.assertFalse(self.kept.exists())

    def test_one_that_is_none_of_the_studios_is_the_builder_from_then_on_in_every_call(self):
        def role(*call):
            return self.call(*call, agent="general-purpose")[0]
        self.assertEqual([role(), role("Read", self.one + "/a.cs")], ["system", "system"])
        self.assertEqual(role("Write", self.one + "/games/pong/World.cs"), "builder")
        for what in ("ls", "python tools/worktree.py save --project-dir games/pong T-0001 -m x", "dotnet test", "cat docs/PLAYBOOK.md"):
            with self.subTest(what):
                self.assertEqual(self.call(what=what, agent="general-purpose"), ("builder", "T-0001", "pong"))
        self.assertEqual(role("Read", str(self.root / "README.md")), "builder")
        self.assertEqual([self.call(*call, agent="qa", agent_id="q") for call in (("Write", self.one + "/tests/a.json"), ())], [("qa", "T-0001", "pong")] * 2)

    def test_who_plans_looks_after_many_tickets(self):
        for role in ("designer", "tech-lead", "producer"):
            with self.subTest(role):
                for tid in ("T-0001", "T-0002"):
                    command = "python tools/ticket.py move --project-dir games/pong %s ready" % tid
                    self.assertEqual(self.call(what=command, agent=role, agent_id=role), (role, tid, "pong"))
                self.assertIsNone(self.call(agent=role, agent_id=role)[1])
                self.assertEqual(self.call("Write", self.two + "/docs/a.md", agent=role, agent_id=role)[1], "T-0002")
                self.assertEqual(self.call(agent=role, agent_id=role)[1], "T-0002")

    def test_a_ticket_that_is_set_comes_first(self):
        self.call("Write", self.two + "/a.cs")
        with mock.patch.dict(os.environ, STUDIO_TICKET="T-0009", STUDIO_PROJECT="pacman"):
            self.assertEqual(self.call(), ("builder", "T-0009", "pacman"))
            self.assertEqual(self.call("Write", self.one + "/a.cs"), ("builder", "T-0009", "pacman"))
        self.assertEqual(self.call(), ("builder", "T-0002", "pong"))

    def test_the_conversation_itself_is_bound_to_none(self):
        for agent in (None, "builder"):
            fc.asker({"tool_name": "Write", "tool_input": {"file_path": self.one + "/a.cs"}, "agent_type": agent, "session_id": "s", "cwd": str(self.root)})
        self.assertFalse(self.kept.exists())

    def test_the_first_of_several_hooks_wins(self):
        """Several hooks run for one call at the same moment, and an agent can make several calls at once."""
        begin = threading.Barrier(8)

        def write(n):
            begin.wait()
            return self.call("Write", (self.one, self.two, self.other)[n % 3] + "/a.cs")
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            said = set(pool.map(write, range(8)))
        self.assertEqual(len(said), 1, said)
        self.assertEqual({self.call()}, said)

    def test_a_file_that_another_hook_is_just_writing_is_waited_for(self):
        self.kept.mkdir()
        (self.kept / "a1").write_bytes(b"")
        late = threading.Timer(0.02, lambda: (self.kept / "a1").write_bytes(b'{"role": "builder", "ticket": "T-0002", "project": "pong"}'))
        late.start()
        self.assertEqual(self.call(), ("builder", "T-0002", "pong"))
        late.join()

    def test_an_id_that_can_be_no_file_and_a_folder_that_takes_none_hold_for_the_call(self):
        for odd in ("../../x", "a b", "x" * 300, "\ud83d", "\x00", "."):
            with self.subTest(odd):
                self.assertEqual(self.call("Write", self.one + "/a.cs", agent_id=odd), ("builder", "T-0001", "pong"))
                self.assertIsNone(self.call(agent_id=odd)[1])
        self.assertFalse(self.kept.exists())
        self.kept.write_bytes(b"a file is in the place of the folder")
        self.assertEqual(self.call("Write", self.one + "/a.cs"), ("builder", "T-0001", "pong"))

    def test_who_has_no_ticket_costs_no_look_into_the_log(self):
        """It was read from beginning to end at every such call, by three hooks."""
        with mock.patch.object(fc, "_events_of", side_effect=AssertionError("the log was read")):
            self.assertEqual(self.call(agent="designer", what="ls"), ("designer", None, "studio"))


class AsTests(Base):
    """The hook writes `--as qa/T-0001` into an agent's command; every tool takes it out by importing factory_common."""

    def left(self, *argv, **env):
        code = ("import sys, os, json; sys.path.insert(0, %r); sys.argv = ['tool.py'] + json.loads(%r); import factory_common as fc; "
                "print(json.dumps([sys.argv[1:], fc.current_role(), os.environ.get('STUDIO_TICKET')]))" % (str(REPO / "tools"), json.dumps(argv)))
        ran = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=dict(self.env, **env))
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return json.loads(ran.stdout)

    def taken(self, named, role="", ticket=""):
        """(role, ticket) of a session with these two set, once `--as <named>` was taken out."""
        with mock.patch.dict(os.environ, STUDIO_ROLE=role, STUDIO_TICKET=ticket), mock.patch.object(sys, "argv", ["tool.py", "--as", named, "x"]):
            fc._take_as()
            self.assertEqual(sys.argv, ["tool.py", "x"])
            return fc.current_role(), os.environ["STUDIO_TICKET"]

    def test_it_is_taken_out_and_sets_who_asks(self):
        self.assertEqual(self.left("--as", "qa/T-0001", "move", "x"), [["move", "x"], "qa", "T-0001"])
        self.assertEqual(self.left("--as", "reviewer", "list"), [["list"], "reviewer", None])
        self.assertEqual(self.left("move", "x"), [["move", "x"], "human", None])
        self.assertEqual((self.taken("QA/t-0001"), self.taken("/T-0001")), (("qa", "T-0001"), ("builder", "T-0001")))

    def test_only_the_first_argument_counts(self):
        self.assertEqual(self.left("new", "--title", "--as", "qa"), [["new", "--title", "--as", "qa"], "human", None])
        self.assertEqual(self.left("--as"), [["--as"], "human", None])

    def test_it_can_only_make_a_session_stricter(self):
        for role in fc.ACTORS + ("", "bulder"):  # "": the person's own session
            for named in fc.ACTORS + ("", "bulder"):
                asks, own = named if named in fc.ACTORS else "builder", role if role in fc.ACTORS else "builder"
                with self.subTest(session=role, named=named):
                    self.assertEqual(self.taken(named, role)[0], asks if role in ("", "human") else "builder" if asks == "builder" else own)
        self.assertEqual(self.taken("qa/T-0002", ticket="T-0001"), ("qa", "T-0001"))
        self.assertEqual(self.taken("qa/../x"), ("qa", ""))

    def test_a_tickets_id_is_taken_as_it_was_meant(self):
        """Windows' `set STUDIO_TICKET=T-0001 && ...` leaves a blank behind it, and such a ticket had a budget of its own."""
        for ticket in ("T-0001 ", " t-0001", "T-0001"):
            self.assertEqual(self.taken("qa/T-0002", ticket=ticket)[1], "T-0001")
            with mock.patch.dict(os.environ, STUDIO_TICKET=ticket):
                self.assertEqual((fc.asker({}).ticket, fc.role_note()), ("T-0001", ""))
        for odd in ("T-1", '"T-0001"', "../T-0001", "7"):
            self.assertEqual(self.taken("qa/T-0002", ticket=odd)[1], "T-0002")
            with mock.patch.dict(os.environ, STUDIO_TICKET=odd):
                self.assertIsNone(fc.asker({}).ticket)
                self.assertIn(" STUDIO_TICKET is set to %s, which is no ticket's id" % ascii(odd), fc.role_note())

    def test_every_tool_that_can_be_started_takes_it(self):
        """A tool that does not import factory_common before it reads its arguments would refuse every agent. So it is asked what is left
        of the arguments when it reads them: with --help a tool without subcommands ends well either way."""
        seen = ("import argparse, runpy, sys\n"
                "def seen(self, args=None, namespace=None): print(sys.argv[1:] if args is None else list(args)); sys.exit(0)\n"
                "argparse.ArgumentParser.parse_args = argparse.ArgumentParser.parse_known_args = seen\n"
                "sys.argv = sys.argv[1:]; sys.path.insert(0, %r)\n"
                "runpy.run_path(sys.argv[0], run_name='__main__')" % str(REPO / "tools"))
        started = 0
        for tool in sorted((REPO / "tools").glob("*.py")):
            text = tool.read_text(encoding="utf-8")
            if 'if __name__ == "__main__":' not in text:
                continue
            with self.subTest(tool.name):
                run = [sys.executable, "-c", seen, str(tool)] if "argparse" in text else [sys.executable, str(tool)]
                ran = subprocess.run(run + ["--as", "reviewer/T-0001", "--help"], capture_output=True, text=True, env=self.env)
                self.assertEqual(ran.returncode, 0, ran.stderr[-300:])
                if "argparse" in text:
                    self.assertEqual(ran.stdout.strip(), "['--help']")
            started += 1
        self.assertGreater(started, 3)


class GuardsSeenTests(Base):
    """The guards run in Claude Code, before every command. One that is typed with ! goes past them."""

    def setUp(self):
        super().setUp()
        self.marks = self.events.parent / "sessions"
        os.environ.update(CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="5c1f-22")

    def test_outside_claude_code_nobody_needs_them(self):
        del os.environ["CLAUDECODE"]
        self.assertIsNone(fc.guards_seen())

    def test_an_agent_of_another_maker_never_has_them(self):
        """Its shell is no terminal of the person's: a wish could be approved there by the agent that had written it. Claude Code can be
        started from such a shell too, and then the mark counts."""
        fc.note_guards("5c1f-22")
        for name in ("CODEX_THREAD_ID", "CODEX_CI", "CURSOR_AGENT", "GEMINI_CLI"):
            with self.subTest(name), mock.patch.dict(os.environ, {name: "1"}):
                self.assertIsNone(fc.guards_seen())
                del os.environ["CLAUDECODE"]
                said = fc.guards_seen()
                self.assertRegex(said, r"^an agent asks here that is not Claude Code \(%s is set\), and .+[^.]$" % name)
                self.assertIn("nobody can tell here whether the person asks or an agent: " + said, fc.not_the_person("The approval of R-0001"))

    def test_inside_the_hooks_of_this_very_session_must_have_run(self):
        self.assertIn("the studio's guards do not run in this session", fc.guards_seen())
        fc.note_guards("another")
        self.assertIsNotNone(fc.guards_seen())
        self.assertIsNone(fc.note_guards("5c1f-22"))
        fc.note_guards("5c1f-22")
        self.assertIsNone(fc.guards_seen())
        for odd in ("", "../another", "a b", "x" * 101):
            os.environ["CLAUDE_CODE_SESSION_ID"] = odd
            self.assertIn("no session id", fc.note_guards(odd))
            self.assertIsNotNone(fc.guards_seen(), odd)
        self.assertEqual(sorted(p.name for p in self.marks.iterdir()), ["5c1f-22", "another"])

    def test_a_mark_holds_for_ten_minutes_and_every_command_renews_it(self):
        """The hooks can stop in the middle of a session: another branch, other settings, a second repository in the cloud."""
        fc.note_guards("5c1f-22")
        for minutes, holds in ((9, True), (11, False), (60 * 24 * 300, False), (-9, True), (-11, False)):
            then = time.time() - 60 * minutes
            os.utime(self.marks / "5c1f-22", (then, then))
            with self.subTest(minutes=minutes):
                self.assertEqual(fc.guards_seen() is None, holds)
        said = fc.guards_seen()
        self.assertIn(time.strftime("last left their mark in this session at %Y-%m-%d %H:%M", time.localtime(then)), said)
        self.assertIn("run the same command once more", said)
        fc.note_guards("5c1f-22")
        self.assertIsNone(fc.guards_seen())

    def test_each_cause_has_its_own_sentence_and_each_can_stand_behind_a_colon(self):
        none = fc.guards_seen()
        self.assertIn("A command that is typed with ! goes past them: let Claude run it.", none)
        self.assertIn(str(self.root), none)
        fc.note_guards("5c1f-22")
        os.utime(self.marks / "5c1f-22", (0, 0))
        old = fc.guards_seen()
        shutil.rmtree(self.marks)
        self.marks.write_bytes(b"a file is in the place of the folder")
        self.assertIn(str(self.marks), fc.note_guards("5c1f-22"))  # and it does not raise: the command is to be judged all the same
        held = fc.guards_seen()
        self.assertIn("cannot be written (%s: " % self.marks, held)
        self.assertNotIn("Start Claude Code in", held)  # they sit in the right folder already
        for said in (none, old, held):
            self.assertRegex(said, r"^[a-z].*[^.]$")
        self.marks.unlink()
        self.assertEqual((fc.guards_seen(), fc.guards_seen()), (none, none))
        self.assertEqual(list(self.marks.iterdir()), [])  # looking leaves nothing behind

    def test_only_the_person_decides(self):
        """An agent says who it is, or a hook does. Where the guards do not run nobody can tell, so nothing is recorded there."""
        what = "The approval of R-0001"
        self.assertIn("nobody can tell here whether the person asks or an agent: " + fc.guards_seen(), fc.not_the_person(what))
        self.assertIn("Two ways are always open to the person: the dashboard, and a terminal outside Claude Code.", fc.not_the_person(what))
        for asks in ({"CLAUDE_CODE_SESSION_ID": "5c1f-22"}, {"CLAUDECODE": ""}):
            fc.note_guards("5c1f-22")
            with mock.patch.dict(os.environ, asks):
                self.assertIsNone(fc.not_the_person(what))
                for role in ("designer", "tech-lead", "builder", "qa", "producer", "reviewer", "system", "bulder"):
                    with self.subTest(role), mock.patch.dict(os.environ, STUDIO_ROLE=role):
                        said = fc.not_the_person(what)
                        self.assertTrue(said.startswith("The approval of R-0001 is for the person alone, and here the role '%s' asks."
                                                        % (role if role in fc.ACTORS else "builder")), said)


class ClaudeWorktreeTests(Base):
    """An agent can have a second working folder of the studio, <studio>/.claude/worktrees/<name>. Claude Code takes it away again."""

    def setUp(self):
        super().setUp()
        for name in ("STUDIO_ROOT", "STUDIO_EVENTS"):
            del os.environ[name]
        self.addCleanup(os.chdir, os.getcwd())
        self.second = self.root / ".claude" / "worktrees" / "agent-1"
        for folder in (self.second, self.second / ".claude" / "worktrees" / "agent-2", self.root / "worktrees" / "x", self.tmp / ".claude" / "worktrees" / "y"):
            folder.mkdir(parents=True)
            (folder / "studio.json").write_text("{}", encoding="utf-8")

    def test_what_is_measured_there_belongs_to_the_studio(self):
        own = self.root.resolve() / ".studio"
        for folder in (self.root, self.second, self.second / ".claude" / "worktrees" / "agent-2"):
            with self.subTest(folder=folder):
                os.chdir(folder)
                self.assertEqual(fc.studio_root(), folder.resolve())
                self.assertEqual((fc.trace_path(), fc.events_path()), (own / "trace.jsonl", folder.resolve() / "log" / "events.jsonl"))
                fc.emit("control.blocked", folder.name, status="blocked")
        self.assertEqual([e["summary"] for e in fc._read(own / "trace.jsonl")], ["studio", "agent-1", "agent-2"])
        for folder in (self.root / "worktrees" / "x", self.tmp / ".claude" / "worktrees" / "y"):  # no studio round about, or another folder
            os.chdir(folder)
            self.assertEqual(fc.trace_path(), folder.resolve() / ".studio" / "trace.jsonl")

    def test_a_mark_that_a_hook_left_outside_is_found_inside(self):
        with mock.patch.dict(os.environ, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s1"):
            os.chdir(self.root)
            fc.note_guards("s1")
            os.chdir(self.second)
            self.assertIsNone(fc.guards_seen())

    def test_who_works_there_is_told_where_the_studio_is(self):
        """The app starts a session in such a folder when its switch Worktree is on (C12)."""
        for folder in (self.second, self.second / ".claude" / "worktrees" / "agent-2"):
            os.chdir(folder)
            said = fc.second_folder()
            self.assertIn("Claude Code's, %s . " % folder.resolve(), said)
            self.assertTrue(said.endswith("a new session in %s , in the app with Worktree off" % self.root.resolve()), said)
            os.chdir(self.root)
            self.assertEqual((fc.second_folder(str(folder)), fc.second_folder()), (said, None))
        for folder in (self.root / "worktrees" / "x", self.tmp / ".claude" / "worktrees" / "y"):
            self.assertIsNone(fc.second_folder(str(folder)))

    def test_its_name_does_not_make_it_a_tickets_copy(self):
        self.assertEqual(fc.copy_of(str(self.root / ".claude" / "worktrees" / "pong-T-0001" / "a.cs")), (None, None))


class ProgramTests(Base):
    """A program is looked for on PATH, and never in the folder that a tool was started from: a builder can write there (C5)."""

    def setUp(self):
        super().setUp()
        self.addCleanup(os.chdir, os.getcwd())
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for folder, name in ((self.game, "only-here"), (self.game, "both"), (self.bin, "both"), (self.bin, "only-there")):
            for end in ("", ".CMD", ".EXE"):
                (folder / (name + end)).write_text("#!/bin/sh\n", encoding="utf-8")
                os.chmod(folder / (name + end), 0o755)
        os.chdir(self.game)

    def test_what_the_tools_ask(self):
        with mock.patch.dict(os.environ, PATH=str(self.bin)):
            self.assertIsNone(shutil.which("only-here"))
            self.assertEqual(Path(shutil.which("both")).parent, self.bin)

    def test_as_it_is_done_on_windows_before_python_3_12(self):
        with mock.patch.object(fc, "_which_of_python", lambda *a: ("python's own", a), create=True), mock.patch.dict(os.environ, PATHEXT=".EXE;.CMD"):
            for path in (str(self.bin), os.pathsep.join(("", ".", "bin", str(self.bin))), os.pathsep.join((str(self.tmp / "gone"), str(self.bin)))):
                with self.subTest(path):
                    self.assertIsNone(fc._which("only-here", path=path))
                    self.assertEqual(fc._which("both", path=path), str(self.bin / "both.EXE"))  # PATHEXT says which comes first
                    self.assertEqual(fc._which("both.CMD", path=path), str(self.bin / "both.CMD"))
            with mock.patch.dict(os.environ, PATH=str(self.bin)):
                self.assertEqual(fc._which("only-there"), str(self.bin / "only-there.EXE"))
            self.assertEqual(fc._which(str(self.game / "only-here"))[0], "python's own")  # who names a folder means it


class GodotTests(Base):
    """Where Godot is on this computer: GODOT_BIN says it, else a note that tools/setup_computer.py or tools/cloud_setup.sh has written."""

    def setUp(self):
        super().setUp()
        os.environ.pop("GODOT_BIN", None)  # tearDown puts it back
        self.note, self.clouds = self.root / ".studio" / "godot.txt", self.tmp / "opt" / "godot" / "godot.txt"
        for note in (self.note, self.clouds):
            note.parent.mkdir(parents=True)

    def found(self, studio=None):
        """What the tools of a studio answer. For them /opt lies in this test's folder: this computer can have a note there too."""
        with mock.patch.multiple(fc, TOOLS_DIR=(studio or self.root) / "tools", Path=lambda path: self.tmp / path.lstrip("/")):
            return fc.godot_bin()

    def test_the_variable_goes_before_the_studios_note_and_that_before_the_clouds(self):
        self.assertIsNone(self.found())
        for note in (self.clouds, self.note):
            note.write_text("godot/Godot\n", encoding="utf-8")
            self.assertEqual(self.found(), str(note.parent / "godot" / "Godot"))
        for named, godot in (("another", "another"), ("none", None), ("", str(self.note.parent / "godot" / "Godot"))):
            with self.subTest(named), mock.patch.dict(os.environ, GODOT_BIN=named):
                self.assertEqual(self.found(), godot)

    def test_a_whole_path_in_a_note_stays_what_it_is(self):
        """So a person's own Godot can lie where it always lay."""
        own = str(self.tmp / "Eigene Programme" / "Gödot")
        self.note.write_text(own + "\n", encoding="utf-8")
        self.assertEqual(self.found(), own)

    def test_a_note_that_says_nothing_or_cannot_be_read_does_not_count(self):
        for raw in (b"", b" \r\n", "godot/Godot".encode("utf-16")):  # the last is what > writes in the PowerShell of Windows
            self.note.write_bytes(raw)
            with self.subTest(raw):
                self.assertIsNone(self.found())
        self.note.unlink()
        self.note.mkdir()
        self.assertIsNone(self.found())

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_the_note_of_the_main_folder_counts_in_every_copy_of_the_studio(self):
        """A ticket's copy and a second working folder of Claude Code's have tools of their own, and git brings no .studio/ along."""
        self.note.write_text("godot/Godot", encoding="utf-8")
        copies = [self.root / "games" / ".worktrees" / "pong-T-0001", self.root / ".claude" / "worktrees" / "x"]
        git = ["git", "-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false"]
        env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}  # a git hook that runs the tests sets some
        for words in (["init", "-q"], ["add", "studio.json"], ["commit", "-q", "-m", "x"],
                      *(["worktree", "add", "-q", str(copy)] for copy in copies)):
            subprocess.run(git + words, cwd=self.root, env=env, check=True)
        for copy in copies:
            with self.subTest(copy.name):
                self.assertTrue((copy / ".git").is_file())
                self.assertEqual(self.found(copy), str(self.note.parent / "godot" / "Godot"))

    def test_studio_root_does_not_change_where_it_is_looked_for(self):
        """It names the games and the log of another studio, such as the pretend one. The computer stays the same."""
        self.note.write_text("godot/Godot", encoding="utf-8")
        with mock.patch.dict(os.environ, STUDIO_ROOT=str(self.tmp / "another")):
            self.assertEqual(self.found(), str(self.note.parent / "godot" / "Godot"))

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "needs a Bash of its own system")
    def test_the_note_that_the_cloud_gets_names_the_program_that_was_unpacked_there(self):
        """Nobody sees tools/cloud_setup.sh at work. What is in the .zip stands in tools/setup_computer.py."""
        import setup_computer
        name, program, _, checksum = setup_computer.FILES["linux", "x86_64"]
        script = (REPO / "tools" / "cloud_setup.sh").read_text(encoding="utf-8")
        begin = script.index("name=%s\nsum=%s\n" % (name.removesuffix(".zip"), checksum))  # the same .zip, or this would fetch another one
        (self.clouds.parent / program).parent.mkdir()
        (self.clouds.parent / program).touch()
        subprocess.run(["bash", "-c", script[begin:].replace("/opt/godot", str(self.clouds.parent))], check=True)
        self.assertEqual(self.found(), str(self.clouds.parent / program))


if __name__ == "__main__":
    unittest.main()
