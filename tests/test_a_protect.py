"""Tests for hooks/protect_tests.py: C3, C5, C12, C16, C24, C25, C27, C28.

The deeper ones, about paths and about a hook that is broken itself, are in test_j_hook_failclosed.py.
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import unittest
from pathlib import PureWindowsPath
from unittest import mock

from studio_case import REPO, Base

import test_j_hook_failclosed as hook_tests  # (helpers only; its test classes stay there)

STUDIO_ROLES = ("builder", "qa", "tech-lead", "producer", "designer", "reviewer")
AGENTS = STUDIO_ROLES + ("system",)  # and every other role is the person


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
                         "PROJECT.GODOT", "Assets/Boot.TSCN ", "project.binary", "Assets/Hall.lmbake", "Assets/Scenes/Boot.tscn.remap"):
                r = self.call(name, role)
                self.assertEqual(r.returncode, 2, (role, name))
                self.assertIn("C24", r.stderr)

    def test_notebook_path_and_bad_input(self):
        for harmless in ({}, {"file_path": str(self.game / "Assets" / "a.cs")}):  # beside another path it counts as well
            r = self.hook("protect_tests.py", {"tool_input": dict(harmless, notebook_path=str(self.game / "A.tscn"))})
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

    def write(self, path, agent=None, agent_id="a1", **env):
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": {"file_path": str(path)}, "cwd": str(self.root)}
        if agent:
            payload.update(agent_type=agent, agent_id=agent_id)
        r = self.hook("protect_tests.py", payload, **env)
        return r.stderr.split("]")[0].split("[")[-1] if r.returncode == 2 else r.returncode

    def test_the_builder_is_known_without_a_session_of_its_own(self):
        self.assertEqual(self.write(self.copy / "tests" / "a.json", "builder"), "C5")
        self.assertEqual(self.write(self.copy / "docs" / "spec.md", "builder"), "C3")
        for name in ("Assets/Tests/BootTest.cs", "Assets/Tests/EveryGame.cs", "SimTests/EveryGame.cs", "SimTests/Tests.cs", "SimTests/Measure.cs"):
            self.assertEqual(self.write(self.copy / name, "builder"), "C5")
        self.assertEqual(self.write(self.copy / "Assets" / "Sim" / "World.cs", "builder"), 0)
        self.assertEqual(self.write(self.copy / "tests" / "a.json", "qa"), 0)
        self.assertEqual(self.write(self.copy / "tests" / "a.json"), 0)
        blocked = [e for e in self.log() if e["type"] == "control.blocked"]
        self.assertEqual({(e["actor"], e["ticket"], e["project"], e["data"]["agent_id"]) for e in blocked}, {("builder", "T-0001", "pong", "a1")})

    def test_an_agent_of_another_kind_that_builds_a_ticket_is_the_builder(self):
        self.assertEqual(self.write(self.copy / "tests" / "a.json", "general-purpose"), "C5")
        self.assertEqual(self.write(self.real / "tests" / "a.json", "general-purpose", agent_id="a2"), 0)  # one that has no ticket

    def test_the_builder_writes_in_the_copy_of_its_ticket_only(self):
        inside = "Assets/Sim/World.cs"
        self.assertEqual(self.write(self.real / inside, "builder"), "C12")
        self.assertEqual(self.write(self.real / inside, STUDIO_ROLE="builder", STUDIO_TICKET="T-0001"), "C12")
        self.assertEqual(self.write(self.copy / inside, STUDIO_ROLE="builder", STUDIO_TICKET="T-0001"), 0)
        self.assertEqual(self.write(self.real / inside, "qa"), 0)
        self.assertEqual(self.write(self.root / "notes.md", "builder"), "C12")
        self.assertEqual(self.write(self.tmp / "scratch" / "notes.md", "builder"), 0)  # neither the studio nor a game

    def test_the_builder_keeps_the_ticket_that_it_began_with(self):
        """It writes in no other copy from then on. It has it by the first call that went through (`asker`, tools/factory_common.py):
        a write that was refused, or a call that failed, shuts nobody out of its own copy."""
        other = self.root / "games" / ".worktrees" / "pong-T-0002" / "games" / "pong"
        other.mkdir(parents=True)
        (other / "game.json").write_text(json.dumps({"slug": "pong"}), encoding="utf-8")

        def after(event, path, agent):
            self.hook("emit_event.py", {"hook_event_name": event, "tool_name": "Write", "tool_input": {"file_path": str(path)},
                                        "cwd": str(self.root), "agent_type": "builder", "agent_id": agent})
        for agent, mine, foreign in (("a1", self.copy, other), ("a2", other, self.copy)):
            self.assertEqual(self.write(foreign / "tests" / "a.json", "builder", agent_id=agent), "C5")
            after("PostToolUseFailure", foreign / "a.cs", agent)
            self.assertEqual(self.write(mine / "a.cs", "builder", agent_id=agent), 0)
            after("PostToolUse", mine / "a.cs", agent)
            self.assertEqual([self.write(copy / "a.cs", "builder", agent_id=agent) for copy in (foreign, mine)], ["C12", 0])

    def test_studio_project_names_no_game_of_an_agent(self):
        """The person may have set it for the conversation. An agent's game is the one that its copy is made of."""
        for project in ("tetris", "pong"):
            self.assertEqual([self.write(game / "a.cs", "builder", STUDIO_PROJECT=project) for game in (self.copy, self.real)], [0, "C12"])
        session = {"STUDIO_ROLE": "builder", "STUDIO_TICKET": "T-0001"}  # there it was set together with the ticket
        self.assertEqual([self.write(self.copy / "a.cs", STUDIO_PROJECT=project, **session) for project in ("pong", "tetris")], [0, "C12"])

    def test_a_conversation_started_as_an_agent(self):
        """`claude --agent <name>`: the hook is given the kind and no number. The builder is the builder, a name of another's is the person."""
        def write(path, kind):
            payload = {"tool_name": "Write", "tool_input": {"file_path": str(path)}, "cwd": str(self.root), "agent_type": kind}
            r = self.hook("protect_tests.py", payload)
            return r.stderr.split("]")[0].split("[")[-1] if r.returncode == 2 else r.returncode
        self.assertEqual([write(self.real / "Assets" / "a.cs", "builder"), write(self.copy / "tests" / "a.json", "builder")], ["C12", "C5"])
        self.assertEqual([write(self.copy / "tests" / "a.json", kind) for kind in ("my-helper", "qa", "human")], [0, 0, 0])
        self.assertEqual(write(self.copy / "project.godot", "my-helper"), "C24")

    def test_in_a_run_nobody_writes_the_persons_pages_by_hand(self):
        """Their words come from their answer on the dashboard, also when the conversation itself would write them down (C3)."""
        import running
        concept = self.real / "docs" / "concept.md"
        payload = {"tool_name": "Edit", "tool_input": {"file_path": str(concept)}, "cwd": str(self.root), "session_id": "s-1"}
        for run, code in (({"session": "s-1", "state": "working", "here": False}, 2), ({"session": "s-1", "state": "resting"}, 2),
                          ({"session": "s-1", "state": "working", "here": True}, 0), ({"session": "s-1", "state": "ended", "here": True}, 0),
                          ({"session": "s-1", "state": "ended"}, 2), ({"session": "s-2", "state": "working"}, 0),
                          ({"session": "s-2", "state": "working", "before": ["s-1"]}, 2), ("cut off", 2)):  # the end of a run brings nobody back
            running.run_file().write_text(run if isinstance(run, str) else json.dumps(run), encoding="utf-8")
            with self.subTest(run=run):
                r = self.hook("protect_tests.py", payload)
                self.assertEqual((r.returncode, "`python tools/question.py write <Q-id>`" in r.stderr), (code, code == 2))
        running.run_file().write_text(json.dumps({"session": "s-1", "state": "working"}), encoding="utf-8")
        for path, said in ((self.copy / "docs" / "design.md", "C3"), (self.real / "docs" / "direction.md", "C3"),
                           (self.real / "docs" / "kill-criteria.md", "C3"), (self.real / "docs" / "spec.md", 0), (self.real / "concept.md", 0),
                           (self.real / "game-map.json", "C28"), (self.real / "Assets" / "tuning.json", "C27"),
                           (self.real / "requests" / "R-0001.json", 0), (self.real / "experiments" / "E-0001.json", 0),
                           (self.root / "templates" / "docs" / "concept.md", 0), (self.root / "catalog" / "game-map.json", 0),
                           (self.root / ".studio" / "run.json", "C16"),
                           (self.root / ".studio" / "paused", "C16")):
            with self.subTest(path=path):
                r = self.hook("protect_tests.py", dict(payload, tool_input={"file_path": str(path)}))
                self.assertEqual(r.stderr.split("]")[0].split("[")[-1] if r.returncode else 0, said)

    def test_the_message_says_where_the_builder_writes(self):
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(self.real / "a.cs")}, "agent_type": "builder", "agent_id": "a1"}
        r = self.hook("protect_tests.py", payload)
        for said in ("games/.worktrees/<game>-T-0001/games/<game>/", "(a.cs is not in one)", "`python tools/worktree.py list --project-dir <game>`",
                     "keeps the first ticket", "stop and say so"):
            self.assertIn(said, r.stderr)

    def test_it_holds_without_the_tools(self):
        lonely = self.tmp / "lonely" / "hooks"
        lonely.mkdir(parents=True)
        shutil.copy(REPO / "hooks" / "protect_tests.py", lonely / "protect_tests.py")

        def run(path, agent):
            payload = {"tool_name": "Write", "tool_input": {"file_path": str(path)}, "cwd": str(self.root), "agent_type": agent, "agent_id": "a1"}
            r = subprocess.run([sys.executable, str(lonely / "protect_tests.py")], input=json.dumps(payload), capture_output=True, text=True,
                               env=self.env)
            return r.stderr.split("]")[0].split("[")[-1] if r.returncode == 2 else r.returncode
        self.assertEqual([run(self.real / "Assets" / "a.cs", "builder"), run(self.copy / "Assets" / "a.cs", "builder"),
                          run(self.copy / "tests" / "a.cs", "builder"), run(self.game / "Assets" / "a.cs", "builder")], ["C12", 0, "C5", "C12"])
        self.assertEqual([run(self.real / "Assets" / "a.cs", "qa"), run(self.real / "tests" / "a.cs", "qa")], [0, 0])
        for role in STUDIO_ROLES:  # and none of them counts as the person, who may write all of these
            for path, control in ((self.real / "requests" / "R-0001.json", "C25"), (self.real / "Assets" / "tuning.json", "C27"),
                                  (self.real / "game-map.json", "C28"), (self.root / "hooks" / "x.py", "C3")):
                self.assertEqual(run(path, role), control, role)
        for unknown in ("Explore", "human", None, 5):  # nothing here can say where it works
            self.assertEqual(run(self.real / "Assets" / "a.cs", unknown), "C12", unknown)


class InProcess(Base):
    """Asked in this process: a hook started for each of the many paths would take minutes."""

    def setUp(self):
        super().setUp()
        self.mod = hook_tests.load_hook("protect_tests")

    def control(self, path, role="builder", of_a_ticket=False, just_so=False, **env):
        """The control that blocks a write to path, or None. It is one below the studio, unless it is absolute. just_so: the text as it is."""
        with mock.patch.dict(os.environ, env):
            blocked = self.mod.decide(path if just_so else str(self.root / path), role, str(self.root), of_a_ticket)
        return blocked and blocked[0]

    def make_game(self, folder, slug=None):
        (folder / "Assets").mkdir(parents=True, exist_ok=True)
        (folder / "game.json").write_text(json.dumps({"slug": slug or folder.name}), encoding="utf-8")
        return folder

    def link(self, link, target):
        """Make the folder link lead to the folder target."""
        target.mkdir(parents=True, exist_ok=True)
        if not hook_tests.junction(link, target):
            self.skipTest("a junction cannot be made here")
        self.addCleanup(hook_tests.unlink, link)


class CopyTests(InProcess):
    """C12: the builder of a ticket writes in the game in its ticket's copy, and nowhere else in the studio and its games."""
    COPY = "games/.worktrees/pong-T-0001/"

    def setUp(self):
        super().setUp()
        for rel in ("games/pong", self.COPY + "games/pong", "games/.worktrees/pong-T-0002/games/pong"):
            self.make_game(self.root / rel)

    def ask(self, path, **env):
        return self.control(path, of_a_ticket=True, **env)

    def test_the_game_in_the_copy_is_the_builders(self):
        for rel in ("Assets/Game/a.cs", "Assets/Editor/add_menu.gd", "notes.md", "tickets/T-0001.md", "Assets/new/deep/er.cs",
                    "Assets/Game/.worktrees/x-T-0009/a.cs"):
            with self.subTest(rel=rel):
                self.assertIsNone(self.ask(self.COPY + "games/pong/" + rel))
                self.assertEqual(self.ask("games/pong/" + rel), "C12")

    def test_its_folder_is_the_builders_too(self):
        """hooks/shell_guard.py asks about the folder itself, for `cp -r new/. .` and the like."""
        self.make_game(self.root / "games/.worktrees/solo-T-0001")  # a game with a repository of its own
        for path, control in ((self.COPY + "games/pong", None), (self.COPY + "games/pong/Assets/..", None), ("games/.worktrees/solo-T-0001", None),
                              ("games/pong", "C12"), (self.COPY + "games", "C12"), (self.COPY, "C12"), ("games/.worktrees", "C12"), ("games", "C12")):
            with self.subTest(path=path):
                self.assertEqual(self.ask(path), control)
        self.assertEqual(self.control(self.COPY + "games/pong", of_a_ticket="pong-T-0002"), "C12")

    def test_what_lies_beside_that_game_is_not(self):
        """The copy is one of the studio's own repository: what lies there becomes the studio's when the ticket lands."""
        for rel, control in (("README.md", "C12"), ("games/tetris/Assets/a.cs", "C12"), ("games/a.cs", "C12"), ("a.cs", "C12"),
                             ("hooks/protect_tests.py", "C3"), ("tools/checks.py", "C3"), ("catalog/godot/ui.json", "C3"),
                             (".claude/settings.json", "C3"), ("log/events.jsonl", "C16"), (".git", "C12")):
            with self.subTest(rel=rel):
                self.assertEqual(self.ask(self.COPY + rel), control)
                if control == "C3":  # a session with STUDIO_ROLE=builder and no ticket is held to it as well
                    self.assertEqual(self.control(self.COPY + rel), control)

    def test_another_game_in_the_same_copy_is_not(self):
        """The copy holds every game of the studio, and the ticket is about one."""
        self.make_game(self.root / self.COPY / "games" / "tetris")
        for whose in (True, "T-0001", "pong-T-0001"):
            with self.subTest(whose=whose):
                self.assertEqual([self.control(self.COPY + rel, of_a_ticket=whose) for rel in ("games/tetris/Assets/a.cs", "games/tetris", "games/pong/Assets/a.cs")],
                                 ["C12", "C12", None])

    def test_a_game_whose_folder_has_another_name(self):
        """tools/worktree.py calls the copy after the slug in game.json, and after the folder where no slug stands there."""
        copy = self.root / "games" / ".worktrees" / "pong-T-0003" / "games"
        self.make_game(copy / "Ball Game", slug="Pong")
        self.make_game(copy / "other", slug="tetris")
        self.assertEqual([self.ask(copy / name / "Assets" / "a.cs") for name in ("Ball Game", "other")], [None, "C12"])
        (copy / "Ball Game" / "game.json").write_text("[]", encoding="utf-8")
        self.assertEqual(self.ask(copy / "Ball Game" / "Assets" / "a.cs"), "C12")

    def test_a_link_on_the_way(self):
        """A short way to a long path. The place where the file is written counts."""
        copy, real = self.root / self.COPY / "games" / "pong", self.root / "games" / "pong"
        for link, target in ((self.root / "games" / "mine", copy), (real / "Assets" / "in", copy / "Assets"), (copy / "Assets" / "out", real / "Assets")):
            self.link(link, target)
        for path, control in (("games/mine/Assets/a.cs", None), ("games/mine/tests/a.cs", "C5"), ("games/mine/requests/a.json", "C25"),
                              ("games/pong/Assets/in/a.cs", None), (self.COPY + "games/pong/Assets/out/a.cs", "C12"),
                              ("games/pong/Assets/in", "C12"), (self.COPY + "games/pong/Assets/out", "C12")):  # rm and mv take the link itself
            with self.subTest(path=path):
                self.assertEqual(self.ask(path), control)

    def test_folders_that_only_look_like_a_copy(self):
        for name in ("pong", "pong-T-1", "pong-T-0001-old", "pong-T-0001 (2)", "-T-0001", "T-0001", "pong_T-0001", "pong-T-0001x"):
            self.make_game(self.root / "games" / ".worktrees" / name / "games" / "pong")
            with self.subTest(name=name):
                self.assertEqual(self.ask("games/.worktrees/%s/games/pong/a.cs" % name), "C12")
        for rel in ("games/.worktrees/a.cs", "games/.worktrees/pong-T-0003/games/pong/a.cs", "games/worktrees/pong-T-0001/a.cs"):
            with self.subTest(rel=rel):  # the second is a copy that nobody made: there is no game in it
                self.assertEqual(self.ask(rel), "C12")

    def test_a_folder_of_that_name_inside_a_game_is_an_ordinary_folder(self):
        for rel in ("games/pong/.worktrees/x-T-0001", "games/pong/Assets/.worktrees/x-T-0001"):
            with self.subTest(rel=rel):
                self.assertEqual(self.ask(rel + "/a.cs"), "C12")
                self.make_game(self.root / rel / "games" / "x")  # and a game in it does not change that
                self.assertEqual(self.ask(rel + "/games/x/a.cs"), "C12")

    def test_a_studio_that_lies_in_a_folder_of_that_name(self):
        """Then the name stands in every path, and says nothing."""
        home = self.tmp / ".worktrees" / "grove-T-0001" / "studio"
        self.make_game(home / "games" / "pong")
        self.make_game(home / "games" / ".worktrees" / "pong-T-0001" / "games" / "pong")
        (home / "studio.json").write_text("{}", encoding="utf-8")
        self.assertEqual(self.ask(home / "games" / "pong" / "a.cs"), "C12")
        self.assertIsNone(self.ask(home / "games" / ".worktrees" / "pong-T-0001" / "games" / "pong" / "a.cs"))

    def test_a_session_with_a_ticket_writes_in_the_copy_of_that_one(self):
        first, second = self.COPY + "games/pong/a.cs", "games/.worktrees/pong-T-0002/games/pong/a.cs"
        for ticket, answers in (("T-0001", (None, "C12")), (" t-0001 ", (None, "C12")), ("T-0002", ("C12", None)), ("", (None, None)),
                                ("T-00", ("C12", "C12")), ("0001", ("C12", "C12")), ("nonsense", ("C12", "C12"))):
            with self.subTest(ticket=ticket):
                self.assertEqual((self.ask(first, STUDIO_TICKET=ticket), self.ask(second, STUDIO_TICKET=ticket)), answers)

    def test_a_ticket_that_is_set_in_an_odd_way(self):
        """`set STUDIO_TICKET=T-0001 && claude` leaves a blank behind it on Windows. What is no ticket's id has no copy, and is shown."""
        for ticket, whose, answers in ((" t-0001 ", "pong-t-0001", (None, "C12")), ("T-1", "pong-T-1", ("C12", "C12")), ("  ", False, (None, None))):
            for path, answer in zip((self.COPY + "games/pong/a.cs", "games/pong/a.cs"), answers):
                payload = {"tool_name": "Write", "tool_input": {"file_path": str(self.root / path)}, "cwd": str(self.root)}
                with self.subTest(ticket=ticket, path=path), mock.patch.dict(os.environ, STUDIO_ROLE="builder", STUDIO_TICKET=ticket):
                    role, _, of_a_ticket = self.mod.who_asks(payload)
                    self.assertEqual((role, of_a_ticket), ("builder", whose))
                    self.assertEqual(self.control(path, of_a_ticket=of_a_ticket), answer)

    def test_an_agent_that_has_a_ticket_writes_in_the_copy_of_that_one(self):
        """Which ticket and game an agent has is for asker to say (tools/factory_common.py). Every game counts its tickets from T-0001."""
        import factory_common as fc
        self.make_game(self.root / "games" / ".worktrees" / "ping-pong-T-0001" / "games" / "ping-pong")
        payload = {"agent_id": "a1", "agent_type": "builder"}
        copies = [self.COPY + "games/pong/a.cs", "games/.worktrees/pong-T-0002/games/pong/a.cs", "games/.worktrees/ping-pong-T-0001/games/ping-pong/a.cs"]
        for project, ticket, whose, answers in (("pong", "T-0001", "pong-T-0001", (None, "C12", "C12")), ("Pong", "T-0002", "Pong-T-0002", ("C12", None, "C12")),
                                                ("studio", "T-0001", "T-0001", (None, "C12", None)), (None, None, True, (None, None, None))):
            with self.subTest(project=project, ticket=ticket), mock.patch.object(
                    fc, "asker", lambda payload: fc.Asker("builder", ticket, project, "a1", "builder", "s")):
                self.assertEqual(self.mod.who_asks(payload), ("builder", ticket, whose))
                self.assertEqual(tuple(self.control(path, of_a_ticket=whose) for path in copies), answers)
        self.assertIn("(a.cs is not in that of pong-T-0002)", self.mod.decide(str(self.root / copies[0]), "builder", None, "pong-T-0002")[1])

    def test_a_game_with_a_repository_of_its_own(self):
        """It may lie anywhere. Its copy is the game itself, so a folder named tools in it is the game's."""
        copy = self.make_game(self.game.parent / ".worktrees" / "demo-T-0002")
        self.assertEqual(self.ask(self.game / "Assets" / "a.cs"), "C12")
        for rel, control in (("Assets/a.cs", None), ("tools/a.cs", None), ("log/events.jsonl", None), ("tests/a.cs", "C5"), ("docs/spec.md", "C3")):
            with self.subTest(rel=rel):
                self.assertEqual(self.ask(copy / rel), control)

    def test_a_worktree_that_claude_code_made(self):
        """An agent with `isolation: worktree` is in <studio>/.claude/worktrees/agent-..., which is a whole studio and no ticket's copy."""
        tree = self.root / ".claude" / "worktrees" / "agent-a1b2"
        for folder in (tree / "games" / "pong", tree / self.COPY / "games" / "pong"):
            self.make_game(folder)
        (tree / "studio.json").write_text("{}", encoding="utf-8")
        for rel, builder, qa in (("games/pong/Assets/a.cs", "C12", None), ("games/pong/tests/a.cs", "C5", None), ("hooks/x.py", "C3", "C3"),
                                 (".claude/settings.json", "C3", "C3"), ("log/events.jsonl", "C16", "C16"), ("games/pong/project.godot", "C24", "C24"),
                                 (self.COPY + "games/pong/Assets/a.cs", None, "C5"), (self.COPY + "games/pong/tests/a.cs", "C5", None)):
            with self.subTest(rel=rel):
                self.assertEqual((self.ask(tree / rel), self.control(tree / rel, "qa")), (builder, qa))

    def test_other_roles_go_where_they_like(self):
        for role in ("qa", "tech-lead", "human", "reviewer"):
            for path in ("games/pong/a.cs", self.COPY + "README.md", self.COPY + "games/pong/a.cs", "notes.md"):
                self.assertIsNone(self.control(path, role, True), (role, path))


class DecisionTests(InProcess):
    """C25, C27, C28: what the person decides is written by a tool, on their word. C3: so are the rules that the agents work under."""

    def setUp(self):
        super().setUp()
        self.places = ("games/pong/", CopyTests.COPY + "games/pong/")
        for rel in self.places + ("templates/godot-game",):
            self.make_game(self.root / rel)

    def test_no_agent_writes_what_the_person_decides(self):
        for rel, control in (("requests/R-0001.json", "C25"), ("requests/notes/a.md", "C25"), ("requests", "C25"), ("Requests./R-0001.json", "C25"),
                             ("experiments/E-0001.json", "C27"), ("experiments", "C27"), ("Assets/tuning.json", "C27"), ("game-map.json", "C28")):
            for place in self.places:
                with self.subTest(path=place + rel):
                    self.assertEqual({role: self.control(place + rel, role, role == "builder") for role in AGENTS}, dict.fromkeys(AGENTS, control))
                    self.assertIsNone(self.control(place + rel, "human"))

    def test_the_message_says_what_writes_it_and_who_decides(self):
        for rel, tool in (("requests/R-0001.json", "request.py"), ("Assets/tuning.json", "experiment.py"), ("game-map.json", "game_map.py")):
            for role in ("builder", "tech-lead", "system"):
                said = self.mod.decide(str(self.root / "games" / "pong" / rel), role, None)[1]
                for part in ("python tools/" + tool, "role %r" % role, rel.rsplit("/")[-1], "say so in your answer: the person decides."):
                    with self.subTest(rel=rel, role=role, part=part):
                        self.assertIn(part, said)

    def test_no_agent_writes_the_persons_own_pages(self):
        """C3: what the game is to be, and what would end it. The rest of docs/ is written by the studio's roles."""
        for name in ("concept.md", "design.md", "direction.md", "kill-criteria.md", "Design.MD"):
            for place in self.places:
                with self.subTest(path=place + "docs/" + name):
                    self.assertEqual({role: self.control(place + "docs/" + name, role, role == "builder") for role in AGENTS}, dict.fromkeys(AGENTS, "C3"))
                    self.assertIsNone(self.control(place + "docs/" + name, "human"))
            for other in ("docs/", "games/pong/", "games/pong/docs/old/", "templates/godot-game/docs/"):
                with self.subTest(path=other + name):
                    self.assertEqual([self.control(other + name, "system"), self.control(other + name, "human")], [None, None])
        self.assertIsNone(self.control("games/pong/docs/spec.md", "tech-lead"))
        said = self.mod.decide(str(self.root / "games" / "pong" / "docs" / "concept.md"), "designer", None)[1]
        self.assertIn("role 'designer' may not write docs/concept.md. This page holds the person's own words. Write what you propose into your report", said)

    def test_the_template_and_the_catalog_hold_no_decision(self):
        """What a new game begins with, and the map that every game's own is made of. They are the studio's."""
        for rel in ("templates/godot-game/requests/README.md", "templates/godot-game/experiments/a.json", "templates/godot-game/Assets/tuning.json",
                    "templates/godot-game/game-map.json", "catalog/godot/game-map.json"):
            with self.subTest(rel=rel):
                self.assertEqual({role: self.control(rel, role) for role in STUDIO_ROLES}, dict.fromkeys(STUDIO_ROLES, "C3"))
                self.assertEqual([self.control(rel, role) for role in ("system", "human")], [None, None])

    def test_names_of_that_kind_outside_a_game(self):
        """There they say nothing, except to the builder: it is held to them in any folder."""
        for path, control in ((self.root / "notes" / "game-map.json", "C28"), (self.tmp / "notes" / "tuning.json", "C27"),
                              (self.tmp / "notes" / "requests" / "a.md", "C25")):
            with self.subTest(path=path.relative_to(self.tmp)):
                self.assertEqual([self.control(path, role) for role in ("builder", "qa", "system", "human")], [control, None, None, None])
        for rel in ("Assets/requests/a.cs", "Assets/Game/experiments/a.cs", "Assets/tuning.json.md", "my-game-map.json"):
            with self.subTest(rel=rel):
                self.assertEqual([self.control("games/pong/" + rel, role) for role in AGENTS], [None] * len(AGENTS))

    def test_no_studio_role_writes_the_studios_own_files(self):
        """An agent of another kind does: it works on the studio itself, for the conversation."""
        for rel in ("hooks/protect_tests.py", "tools/checks.py", "tests/test_x.py", "catalog/godot/ui.json", "templates/docs/x.md", "dashboard/server.py",
                    ".claude/settings.json", ".claude/agents/qa.md", "CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".mcp.json", "hooks", ".claude",
                    "studio.json", "notes/studio.json", "games/pong/studio.json"):  # the nearest one holds the limits that stop an agent (C14)
            for place in ("", CopyTests.COPY):  # in a ticket's copy it becomes the studio's when the ticket lands
                with self.subTest(path=place + rel):
                    self.assertEqual({role: self.control(place + rel, role) for role in STUDIO_ROLES}, dict.fromkeys(STUDIO_ROLES, "C3"))
                    self.assertEqual([self.control(place + rel, role) for role in ("system", "human")], [None, None])
        for rel in ("README.md", "docs/a.md", "log/notes.md", "notes/tests/test_x.py", "notes/hooks/a.py", "notes/CLAUDE.md", "games/pong/tools/a.py",
                    "games/pong/CLAUDE.md"):
            for role in STUDIO_ROLES[1:]:
                with self.subTest(rel=rel, role=role):
                    self.assertIsNone(self.control(rel, role))


class ScratchTests(InProcess):
    """A copy of a game that somebody made to try something: nothing in it is a test, a spec or a decision. Only C16 holds."""
    FILES = ("tests/a.cs", "docs/spec.md", "SimTests/SimTests.csproj", "Assets/Game/a.cs", "game.json", "CLAUDE.md", ".claude/settings.json",
             "requests/R-0001.json", "experiments/E-0001.json", "Assets/tuning.json", "game-map.json", "tests")

    def setUp(self):
        super().setUp()
        self.make_game(self.root / "games" / "pong")
        self.trial = self.make_game(self.tmp / "try" / "pong")
        self.list_games(pong="games/pong")

    def list_games(self, **games):
        studio = json.loads((self.root / "studio.json").read_text(encoding="utf-8"))
        studio["projects"] = [{"slug": slug, "path": str(path)} for slug, path in games.items()]
        (self.root / "studio.json").write_text(json.dumps(studio), encoding="utf-8")

    def answers(self, game):
        """What the builder of a ticket is told about each of FILES in this game."""
        return [self.control(game / rel, of_a_ticket="pong-T-0001") for rel in self.FILES]

    def assert_closed(self, game):
        self.assertEqual(self.answers(game), ["C5", "C3", "C5", "C12", "C3", "C3", "C3", "C25", "C27", "C27", "C28", "C5"])

    def test_every_agent_may_take_it_to_pieces(self):
        for folder in ("pong", "another name"):
            game = self.make_game(self.tmp / "try" / folder, slug="pong")
            self.assertEqual(set(self.answers(game)), {None})
            for role in AGENTS:
                self.assertEqual({self.control(game / rel, role) for rel in self.FILES}, {None}, role)
                self.assertEqual([self.control(game / rel, role) for rel in ("project.godot", "Assets/Boot.tscn", ".studio/trace.jsonl")], [None, None, "C16"])

    def test_what_is_no_such_copy(self):
        self.assert_closed(self.root / "games" / "pong")
        with self.subTest("a game that studio.json does not name: nobody can say whose it is"):
            self.assert_closed(self.game)
        with self.subTest("a game inside such a one"):
            self.assert_closed(self.make_game(self.game / "Assets" / "pong"))
        with self.subTest("the game itself, which may lie outside the studio"):
            self.list_games(pong=self.trial)
            self.assert_closed(self.trial)
        with self.subTest("nobody can read which games there are"):
            (self.root / "studio.json").write_text("{", encoding="utf-8")
            self.assert_closed(self.trial)

    def test_a_repository_is_somebodys(self):
        for place in (self.trial, self.trial.parent):
            (place / ".git").mkdir()
            self.assert_closed(place if place == self.trial else self.trial)
            (place / ".git").rmdir()
        (self.trial / ".git").write_text("gitdir: elsewhere", encoding="utf-8")  # so it looks in a copy that git made
        self.assert_closed(self.trial)

    def test_a_tickets_copy_is_none(self):
        """That of a game with a repository of its own lies outside the studio too."""
        solo = self.make_game(self.tmp / "away" / "solo")
        copy = self.make_game(self.tmp / "away" / ".worktrees" / "solo-T-0001", slug="solo")
        self.list_games(solo=solo)
        self.assertEqual([self.control(copy / rel, of_a_ticket="solo-T-0001") for rel in ("tests/a.cs", "Assets/a.cs", "requests/R-0001.json")], ["C5", None, "C25"])
        self.assertEqual(self.control(copy / "Assets" / "a.cs", of_a_ticket="solo-T-0002"), "C12")

    def test_a_folder_with_no_game_above_it(self):
        """The builder of a ticket makes such a copy and takes a folder out of it with one command. The names of files still say what they are."""
        for rel, control in (("tests/a.cs", None), ("docs/spec.md", None), ("Assets/Tests/x.cs", None), ("tests", None), ("notes.md", None),
                             ("SimTests/SimTests.csproj", None), ("a.props", "C5"), ("game.json", "C3"), ("CLAUDE.md", "C3"), (".claude/settings.json", "C3"),
                             (".git/config", "C12"), ("requests/R-0001.json", "C25"), ("game-map.json", "C28"), ("Assets/Boot.tscn", None)):
            with self.subTest(rel=rel):
                self.assertEqual(self.control(self.tmp / "try" / "new" / rel, of_a_ticket="pong-T-0001"), control)
        for rel, control in (("tests/a.cs", "C5"), ("docs/spec.md", "C3"), ("Assets/Tests/x.cs", "C5"), ("notes.md", None)):
            with self.subTest(rel=rel, ticket=None):  # a session that says of no ticket that it is building it
                self.assertEqual(self.control(self.tmp / "try" / "new" / rel), control)
        (self.tmp / "try" / ".git").mkdir()
        self.assertEqual(self.control(self.tmp / "try" / "new" / "tests" / "a.cs", of_a_ticket="pong-T-0001"), "C5")


class FoldersThatMatterTests(InProcess):
    def test_what_the_shell_guard_asks_about_a_folder(self):
        """hooks/shell_guard.py looks into a folder that is moved or deleted only where one of these three, called like this, says yes."""
        copy, plain = self.root / CopyTests.COPY, self.tmp / "plain"
        plain.mkdir()
        self.make_game(copy / "games" / "pong")
        away = self.make_game(self.tmp / "away" / "tetris")
        for folder, answers in ((self.root, (True, False, False)), (self.root / "games", (True, False, False)), (copy, (True, False, False)),
                                (copy / "games" / "pong", (True, True, True)), (copy / "games" / "pong" / "Assets", (True, True, True)),
                                (away, (False, False, True)), (away / "Assets", (False, False, True)), (plain, (False, False, False))):
            with self.subTest(folder=folder.relative_to(self.tmp)):
                p = folder / "x"
                self.assertEqual((self.mod.in_the_studio(p), self.mod.in_a_copy(p), bool(self.mod.game_roots(p, False))), answers)


class WhatElseTheBuilderLeavesAloneTests(InProcess):
    def test_gits_settings_are_written_by_no_agent(self):
        """One line there sends the question for a newer studio to another place."""
        for role in ("tech-lead", "qa", "system", "builder"):
            for rel in (".git/config", ".git/config.worktree", "games/pong/.git/config", "../.gitconfig", "../.config/git/config"):
                with self.subTest(role=role, rel=rel):
                    self.assertEqual(self.control(self.root / rel, role), "C12")
            self.assertIsNone(self.control(self.tmp / "app" / "config", role))
        self.assertIsNone(self.control(self.root / ".git/config", "human"))

    def test_gits_own_files(self):
        """C12: a hook or a setting in .git runs for whoever uses git next."""
        self.make_game(self.root / "games" / "pong")
        for rel in (".git/hooks/post-merge", ".git/config", ".git", ".GIT./config", ".git::$INDEX_ALLOCATION/config", "games/pong/.git/HEAD",
                    "games/pong/.git"):
            with self.subTest(rel=rel):
                self.assertEqual(self.control(rel), "C12")
                self.assertEqual(self.control(rel, "qa"), "C12" if rel.endswith("config") else None)
        for rel in (".gitignore", "games/pong/.gitignore", ".github/x.yml", "games/pong/Assets/git/a.cs"):
            with self.subTest(rel=rel):
                self.assertIsNone(self.control(rel))

    def test_what_agents_read_as_their_instructions(self):
        """C3: the agents that grade the work read it too."""
        for folder in ("", "games/pong/", "games/pong/Assets/Game/", "notes/"):
            for name in ("CLAUDE.md", "claude.md", "CLAUDE.local.md", "AGENTS.md", ".mcp.json", "CLAUDE.md. ", "Claude.MD::$DATA"):
                with self.subTest(folder=folder, name=name):
                    self.assertEqual(self.control(folder + name), "C3")
                    self.assertEqual(self.control(folder + name, "tech-lead"), None if folder else "C3")  # the studio's own is read by all
        for rel in ("games/pong/Assets/Game/Claude.cs", "CLAUDE.md.txt", "games/pong/agents.md.bak", "mcp.json"):
            with self.subTest(rel=rel):
                self.assertIsNone(self.control(rel))

    def test_a_protected_folder_itself(self):
        """Whoever writes a file where the folder belongs, or deletes the folder, takes away what is in it."""
        for rel, control, qa in (("tests", "C5", None), ("SimTests", "C5", None), ("Assets/Tests", "C5", None), ("docs", "C3", None), ("requests", "C25", "C25"),
                                 ("experiments", "C27", "C27"), (".claude", "C3", "C3"), ("TESTS.", "C5", None)):
            with self.subTest(rel=rel):
                self.assertEqual((self.control(self.game / rel), self.control(self.game / rel, "qa")), (control, qa))
        for rel in ("Assets", "Assets/Game/tests", "Assets/Game/docs", "tests.cs", "tickets", "hooks"):
            with self.subTest(rel=rel):
                self.assertIsNone(self.control(self.game / rel))

    def test_a_studio_json_put_into_a_guarded_folder(self):
        """It makes a nearer studio of that folder. The rules of the studio above still hold."""
        for folder in ("hooks", "tools", "templates/docs", ".claude/agents"):
            (self.root / folder).mkdir(parents=True, exist_ok=True)
            (self.root / folder / "studio.json").write_text("{}", encoding="utf-8")
            with self.subTest(folder=folder):
                self.assertEqual(self.control(folder + "/x.md"), "C3")

    def test_the_studio_that_studio_root_names(self):
        bare = self.tmp / "bare"
        bare.mkdir()
        self.assertIsNone(self.control(bare / "hooks" / "x.py"))
        self.assertEqual(self.control(bare / "hooks" / "x.py", STUDIO_ROOT=str(bare)), "C3")
        self.assertEqual(self.control(bare / "a.md", of_a_ticket=True, STUDIO_ROOT=str(bare)), "C12")

    def test_the_studio_under_a_second_name(self):
        """A share, or a drive that `subst` made: the name says nothing then, and Windows knows that it is the same folder."""
        second, same = self.tmp / "second", os.path.samefile
        (self.root / "hooks").mkdir()
        with mock.patch.object(os.path, "samefile", lambda *both: same(*(str(p).replace(str(second), str(self.root)) for p in both))):
            for rel, control in (("hooks/x.py", "C3"), ("log/events.jsonl", "C16"), ("a.md", "C12")):
                with self.subTest(rel=rel):
                    self.assertEqual(self.control(second / rel, of_a_ticket=True), control)
        self.assertIsNone(self.control(second / "a.md", of_a_ticket=True))


class SpellingTests(InProcess):
    """Other ways to write a path that lead to a protected file."""

    def test_a_drive_as_git_bash_writes_it(self):
        for text, wanted in (("/c/games/pong/a.cs", "c:\\games/pong/a.cs"), ("/C/games", "C:\\games"), ("/d", "d:\\"), ("/d/", "d:\\"),
                             ("/cygdrive/c/games", "c:\\games"), ("/proc/cygdrive/c/games", "c:\\games"), (" /c/games ", "c:\\games"),
                             ("/mnt/c/games", "c:\\games")):
            with self.subTest(text=text):
                self.assertEqual(self.mod.readings(text, windows=True), [text.strip(), wanted])
                self.assertEqual(self.mod.readings(text, windows=False), [text.strip()])
        for text in ("c/games/a.cs", "//c/games/a.cs", "\\\\c\\games\\a.cs", "C:/games/a.cs", "C:\\games\\a.cs", "a.cs", "..\\a.cs"):
            with self.subTest(text=text):
                self.assertEqual(self.mod.readings(text, windows=True), [text])

    def test_half_a_path_of_windows(self):
        """The program adds the folder or the drive that it was started in, which is the studio's, and not the one it is in by now."""
        self.mod.STUDIO_HOME = PureWindowsPath("C:\\My Games\\grove")
        for text, wanted in (("C:log\\events.jsonl", "C:\\My Games\\grove\\log\\events.jsonl"), ("c:hooks/x.py", "c:\\My Games\\grove\\hooks/x.py"),
                             ("\\My Games\\a.cs", "C:\\My Games\\a.cs"), ("/games/c/a.cs", "C:/games/c/a.cs"), ("D:a.cs", None)):
            with self.subTest(text=text):
                self.assertEqual([PureWindowsPath(p) for p in self.mod.readings(text, windows=True)], [PureWindowsPath(p) for p in (text, wanted) if p])
                self.assertEqual(self.mod.readings(text, windows=False), [text])

    def test_a_home_folder_with_a_backslash(self):
        """A program may take it for the home folder, or for a folder named ~."""
        with mock.patch.object(os.path, "expanduser", lambda path: "C:\\Users\\me" + path[1:]):
            for text, wanted in ((" ~\\games\\a.cs", ["C:\\Users\\me\\games\\a.cs", "~\\games\\a.cs"]), ("~/games/a.cs", ["C:\\Users\\me/games/a.cs"])):
                with self.subTest(text=text):
                    self.assertEqual(self.mod.readings(text, windows=True), wanted)

    def test_only_what_the_write_tools_trim_is_trimmed(self):
        """trim() of JavaScript, tried in Node 22. A sign that stays makes a path that begins with it a relative one."""
        trimmed = {0x20, 0xa0, 0x1680, 0x2028, 0x2029, 0x202f, 0x205f, 0x3000, 0xfeff, *range(0x09, 0x0e), *range(0x2000, 0x200b)}
        self.assertEqual({c for c in range(0x10000) if self.mod.TRIMMED.sub("", "%sx%s" % (chr(c), chr(c))) == "x"}, trimmed)
        for sign in ("\x1c", "\x1f", "\x85"):
            for rel, control in (("hooks/protect_tests.py", "C3"), ("log/events.jsonl", "C16"), ("a.md", "C12")):
                with self.subTest(sign=sign, rel=rel):
                    self.assertEqual(self.control(sign + "/../" + rel, of_a_ticket=True, just_so=True), control)

    def test_the_folder_that_the_hook_runs_in_is_gone(self):
        """An agent may delete the folder it is in. What is protected still is. (Windows keeps such a folder, and names it all the same.)"""
        with contextlib.chdir(self.tmp), mock.patch.object(os, "getcwd", side_effect=FileNotFoundError):
            for path, control in ((str(self.game / "tests" / "a.cs"), "C5"), ("log/events.jsonl", "C16"), ("games/../hooks/x.py", "C3"), ("a.md", "C12")):
                with self.subTest(path=path):
                    self.assertEqual(self.control(path, of_a_ticket=True, just_so=True), control)
            self.assertEqual(self.mod.as_written("a/../b.cs", str(self.game)), self.game / "b.cs")
            for path, role, control in (("Boot.tscn", "qa", "C24"), ("tests/a.cs", "builder", "C5"), ("a.cs", "builder", None)):
                with self.subTest(path=path, cwd=None):
                    blocked = self.mod.decide(path, role, None)
                    self.assertEqual(blocked and blocked[0], control)

    def test_a_link_that_is_reached_past_another(self):
        """The write tools take away/.. out before they follow a link; to the system it is the folder above the one that away leads to."""
        game = self.game / "Assets" / "Game"
        game.mkdir()
        self.link(game / "away", self.tmp / "elsewhere" / "deep")
        self.link(game / "j", self.game / "tests")
        for rel, control in (("away/../j/a.json", "C5"), ("j/a.json", "C5"), ("away/../a.cs", None), ("away/a.cs", None), ("away/../j/../a.cs", None)):
            with self.subTest(rel=rel):
                self.assertEqual(self.control(str(game) + "/" + rel), control)

    @unittest.skipIf(os.name == "nt", "there //./ begins the name of a device")
    def test_a_path_that_only_begins_like_one_of_windows(self):
        """Elsewhere //./tmp is /tmp, and the links on the way are followed as ever."""
        self.link(self.game / "Assets" / "pictures", self.game / ".godot")
        for role in ("builder", "qa", "human"):
            for before in ("//.", "/.", ""):
                with self.subTest(role=role, before=before):
                    self.assertEqual(self.control("%s%s/Assets/pictures/a.png" % (before, self.game), role, just_so=True), "C24")
        self.assertIsNone(self.control("//.%s/Assets/a.png" % self.game, just_so=True))

    @unittest.skipUnless(os.name == "nt", "drive letters")
    def test_a_drive_as_git_bash_writes_it_leads_to_the_file(self):
        for path, control in ((self.game / "tests" / "a.cs", "C5"), (self.root / "hooks" / "x.py", "C3"), (self.root / "log" / "events.jsonl", "C16")):
            text = str(path).replace("\\", "/")
            for spelled in ("/%s%s" % (text[0], text[2:]), "/cygdrive/%s%s" % (text[0].lower(), text[2:])):
                with self.subTest(path=spelled):
                    self.assertEqual(self.control(spelled, just_so=True), control)

    def test_a_folder_that_is_another_one_for_each_program(self):
        """/proc/self/cwd: the hook runs in the studio, a shell where the conversation is, and the program that writes stays where it was started."""
        folders = ["/proc/self/cwd/", "/proc/thread-self/cwd/", "/proc/123/root/", "/proc/self/task/9/cwd/", "/proc/self/fd/3/", "/dev/fd/3/",
                   "/tmp/../proc/./self//cwd/", "../" * 40 + "proc/self/cwd/"]
        if os.name != "nt":  # there it is a share on a computer named proc, and asking for one that is not there takes long
            folders.append("//proc/self/cwd/")
        with contextlib.chdir(self.tmp):  # where the links lead now, to no studio and no game
            for folder in folders:
                with self.subTest(folder=folder):
                    self.assertEqual([self.control(folder + rel, role, just_so=True) for role in ("builder", "qa", "system", "human")
                                      for rel in ("a.md", "log/events.jsonl")], ["C5", "C16"] * 3 + [None, "C16"])
            for path in ("/dev/null", "/dev/stderr", "/dev/fd/2", "/proc/self/fd/2", "/proc/self/cwd.txt", str(self.game / "proc" / "cwd" / "a.cs")):
                with self.subTest(path=path):
                    self.assertIsNone(self.control(path, just_so=True))

    def test_an_accent_written_as_a_sign_of_its_own(self):
        """The write tools put the two together, so u + the two dots leads into the folder with the one letter."""
        game = self.make_game(self.tmp / "M\u00fcller" / "pong")
        for path, control in ((game / "Assets" / "a.cs", "C12"), (game / "tests" / "a.cs", "C5")):
            for form in ("NFC", "NFD"):
                with self.subTest(form=form, path=path.name):
                    self.assertEqual(self.control(unicodedata.normalize(form, str(path)), of_a_ticket=True), control)

    def test_a_path_that_nobody_can_judge(self):
        """An error on the way to an answer is a no for every agent."""
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(self.game / "a.cs")}, "cwd": str(self.game)}
        for role in AGENTS + ("human",):
            with self.subTest(role=role), mock.patch.dict(os.environ, STUDIO_ROLE=role), mock.patch.object(self.mod, "judge", side_effect=RuntimeError("boom")), \
                    mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), mock.patch.object(sys, "stderr", io.StringIO()) as said:
                self.assertEqual((self.mod.main(), "BLOCKED [C5]" in said.getvalue()), (0, False) if role == "human" else (2, True))

    def test_the_prefixes_of_windows(self):
        for text, wanted, lost in (("\\\\?\\C:\\x", "C:\\x", False), ("\\\\.\\C:\\x", "C:\\x", False), ("\\??\\C:\\x", "C:\\x", False),
                                   ("//?/C:/x", "C:/x", False), ("\\\\?\\UNC\\host\\share\\x", "\\\\host\\share\\x", False),
                                   ("\\??\\UNC\\host\\share\\x", "\\\\host\\share\\x", False), ("\\\\host\\share\\x", "\\\\host\\share\\x", False),
                                   ("\\\\?\\GLOBALROOT\\Device\\x", "GLOBALROOT\\Device\\x", True), ("\\??\\Volume{1}\\x", "Volume{1}\\x", True),
                                   ("C:\\x", "C:\\x", False)):
            with self.subTest(text=text):
                self.assertEqual((self.mod.plain(text, windows=True), self.mod.unplaceable(text, windows=True)), (wanted, lost))
                self.assertEqual((self.mod.plain(text, windows=False), self.mod.unplaceable(text, windows=False)), (text, False))


class MessageTests(InProcess):
    def test_the_commands_in_the_messages_are_there(self):
        """An agent types them as they stand. The help of each tool must know the command and its options."""
        self.make_game(self.root / "games" / "pong")
        refused = [self.mod.decide(str(self.root / "games" / "pong" / rel), role, None, True) for role in ("builder", "qa") for rel in (
            "a.cs", "tests/a.cs", "docs/a.md", "Assets/Tests/a.cs", "Assets/a.tscn", "Assets/a.tscn.remap", ".studio/x", ".git/config", "game.json",
            "a.csproj", "CLAUDE.md", ".claude/x", "requests/R-0001.json", "Assets/tuning.json", "game-map.json")]
        commands = {command for result in refused if result for command in re.findall(r"`python ([^`]+)`", result[1])}
        self.assertEqual(len({command.split()[0] for command in commands}), 5, commands)  # worktree, godot_run, request, experiment, game_map
        for command in sorted(commands):
            tool, *words = command.split()
            with self.subTest(command=command):
                asked = words[:1] if words and words[0].isalpha() else []
                r = subprocess.run([sys.executable, str(REPO / tool), *asked, "--help"], capture_output=True, encoding="utf-8", env=self.env)
                self.assertEqual(r.returncode, 0, r.stderr)
                known = re.findall(r"(?<![\w-])--?[a-z][a-z-]*", r.stdout)
                self.assertEqual([word for word in words if word.startswith("-") and word not in known], [])


if __name__ == "__main__":
    unittest.main()
