"""Tests for hooks/emit_event.py, and for the writer it falls back on: C16."""
import json
import shutil
import subprocess
import sys
import time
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
    def told(self, event, agent="builder", id="a1", env=None, **more):
        """The events written for one start of the hook, which must print nothing and end well."""
        payload = dict({"hook_event_name": event, "session_id": "s1", "cwd": str(self.root / "games" / ".worktrees" / "pong-T-0001")}, **more)
        if agent:
            payload.update(agent_id=id, agent_type=agent)
        before = len(self.log())
        r = self.hook("emit_event.py", payload, **(env or {}))
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        return self.log()[before:]

    def tell(self, event, agent="builder", **more):
        """The same for one that writes no more than one event."""
        new = self.told(event, agent, **more)
        self.assertLessEqual(len(new), 1)
        return new[0] if new else None

    def studio_with(self, **files):
        """A copy of the hooks and tools with other files in it: hooks__a="..." is hooks/a.py. Gives back what starts its emit_event.py."""
        home = self.tmp / "home"
        for folder in ("hooks", "tools"):
            shutil.copytree(REPO / folder, home / folder, ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
        for name, text in files.items():
            (home / (name.replace("__", "/") + ".py")).write_text(text + "\n", encoding="utf-8")

        def start(event, **more):
            payload = dict({"hook_event_name": event, "session_id": "s1", "agent_id": "a1", "agent_type": "builder", "cwd": str(self.root)}, **more)
            r = subprocess.run([sys.executable, str(home / "hooks" / "emit_event.py")], input=json.dumps(payload).encode("utf-8"),
                               capture_output=True, env=self.env)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))
        return start

    def copy_of(self, game, ticket="T-0001"):
        copy = self.root / "games" / ".worktrees" / ("%s-%s" % (game, ticket)) / "games" / game
        copy.mkdir(parents=True, exist_ok=True)
        return copy


class AgentTests(HookBase):
    """What Claude Code tells of an agent and of the conversation, and what of it is in the trace."""

    def test_a_tool_call_of_an_agent(self):
        e = self.tell("PostToolUse", tool_name="Write", tool_input={"file_path": "/x/World.cs", "content": "secret plan"})
        self.assertEqual((e["type"], e["summary"], e["actor"], e["ticket"], e["project"]),
                         ("tool.used", "Write World.cs", "builder", "T-0001", "pong"))
        self.assertEqual(e["data"], {"session_id": "s1", "agent_id": "a1", "agent_type": "builder", "tool_name": "Write", "file_path": "/x/World.cs"})

    def test_the_start_and_the_end_of_that_very_agent(self):
        """An agent begins in the folder of the conversation, and nothing in what the program tells says which ticket it is for."""
        for event, type, ticket, project in (("SubagentStart", "agent.started", None, "studio"), ("SubagentStop", "agent.stopped", "T-0001", "pong")):
            e = self.tell(event, agent="qa", cwd=str(self.root))
            self.assertEqual((e["type"], e["summary"], e["actor"], e["ticket"], e["project"]), (type, event, "qa", ticket, project))
            self.assertEqual(e["data"], {"session_id": "s1", "agent_id": "a1", "agent_type": "qa", "hook_event": event})
            self.tell("PostToolUse", agent="qa", cwd=str(self.root), tool_name="Write", tool_input={"file_path": str(self.copy_of("pong") / "tests" / "a.json")})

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

    def test_the_id_of_a_call_is_in_its_event(self):
        for event in ("PostToolUse", "PostToolUseFailure"):
            self.assertEqual(self.tell(event, tool_name="Bash", tool_input={"command": "ls"}, tool_use_id="toolu_1")["data"]["tool_use_id"], "toolu_1")

    def test_a_tool_that_ends_the_program_does_not_end_the_hook_with_an_error(self):
        for broken in ("tools__studio_events", "tools__factory_common", "hooks__shell_guard"):
            for last_words in ("raise SystemExit(3)", "raise KeyboardInterrupt", "1 / 0", "not python"):
                before = len(self.log())
                with self.subTest(broken, last_words=last_words):
                    self.studio_with(**{broken: last_words})("PostToolUse", tool_name="Bash", tool_input={"command": "ls"})
                    if broken == "hooks__shell_guard":  # nothing is lost without that one
                        self.assertEqual(len(self.log()), before + 1)

    def test_an_agent_that_writes_with_a_command_keeps_its_ticket_too(self):
        """hooks/shell_guard.py of part shell reads which files a command writes. Here one that knows the answer takes its place."""
        copy = self.copy_of("pong")
        start = self.studio_with(hooks__shell_guard="def told(payload):\n    return dict(payload, writes=payload['tool_input']['command'].split(' > ')[1:])")
        start("PostToolUseFailure", tool_name="Bash", tool_input={"command": "echo x > %s" % (self.copy_of("tetris") / "a.cs")})
        start("PostToolUse", tool_name="Bash", tool_input={"command": "cat %s" % (copy / "a.cs")})
        start("SubagentStop")
        start("PostToolUse", tool_name="Bash", tool_input={"command": "cat %s > %s" % (self.copy_of("tetris") / "a.cs", copy / "a.cs")})
        start("SubagentStop")
        self.assertEqual([(e["type"], e["project"], e["ticket"]) for e in self.log()], [
            ("tool.used", "tetris", "T-0001"), ("tool.used", "pong", "T-0001"), ("agent.stopped", "studio", None),
            ("tool.used", "pong", "T-0001"), ("agent.stopped", "pong", "T-0001")])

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


class BatchTests(HookBase):
    """A call that was refused, and an Edit whose text is not in the file, are told of only in the batch they were made in."""

    NOT_THERE = "<tool_use_error>String to replace not found in file.\nString: a</tool_use_error>"

    def batch(self, *calls, **more):
        """calls: (id, tool, its input, what came of it)"""
        return self.told("PostToolBatch", cwd=str(self.root), tool_calls=[
            {"tool_name": tool, "tool_input": given, "tool_use_id": id, "tool_response": said} for id, tool, given, said in calls], **more)

    def test_a_call_that_has_no_line_gets_one(self):
        world = str(self.copy_of("pong") / "Assets" / "World.cs")
        done = [("toolu_%d" % n, "Bash", {"command": "ls"}, "a.cs") for n in (1, 11)]
        for id, tool, given, said in done:
            self.tell("PostToolUse" if id == "toolu_1" else "PostToolUseFailure", cwd=str(self.root), tool_name=tool, tool_input=given, tool_use_id=id)
        new = self.batch(done[0], ("toolu_2", "Edit", {"file_path": world, "old_string": "a"}, self.NOT_THERE), done[1],
                         ("toolu_3", "Write", {"file_path": world}, "PreToolUse:Write hook error: [command hook 1]: BLOCKED [C5] C5/C3 test"),
                         ("toolu_4", "Bash", {"command": "x --password hunter2"}, "Permission to use Bash has been denied."))
        self.assertEqual([(e["type"], e["summary"], e["actor"], e["ticket"], e["project"], e["data"]["tool_use_id"]) for e in new], [
            ("tool.used", "Edit World.cs", "builder", "T-0001", "pong", "toolu_2"),
            ("tool.used", "Write World.cs", "builder", "T-0001", "pong", "toolu_3"), ("tool.used", "Bash", "builder", None, "studio", "toolu_4")])
        self.assertEqual(new[2]["data"], {"session_id": "s1", "agent_id": "a1", "agent_type": "builder", "tool_name": "Bash",
                                          "command": "x --password ***", "failed": True, "tool_use_id": "toolu_4"})
        self.assertEqual(self.batch(("toolu_4", "Bash", {"command": "x"}, "")), [])  # it has one now

    def test_a_builder_that_repeats_a_refused_call_is_stopped_in_the_end(self):
        """No line was written for such a call, so the budget never saw it (C14)."""
        world = str(self.copy_of("pong") / "Assets" / "World.cs")
        call = {"hook_event_name": "PreToolUse", "session_id": "s1", "agent_id": "a1", "agent_type": "builder", "cwd": str(self.root),
                "tool_name": "Edit", "tool_input": {"file_path": world, "old_string": "a"}}
        for n in range(3):  # the cap
            self.assertEqual(self.hook("budget_guard.py", call).returncode, 0)
            self.batch(("toolu_%d" % n, "Edit", call["tool_input"], self.NOT_THERE))
        r = self.hook("budget_guard.py", call)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.batch(("toolu_9", "Edit", call["tool_input"], "PreToolUse:Edit hook error: [command hook 2]: " + r.stderr)), [])
        self.assertIn("has used 3 tool calls", self.hook("budget_guard.py", call).stderr)  # what C14 itself refused does not go on counting

    def test_a_refused_call_binds_nobody_to_a_ticket(self):
        """An agent keeps the ticket for which it has done something, and a slip that was refused is nothing done."""
        self.batch(("toolu_1", "Write", {"file_path": str(self.copy_of("tetris") / "a.cs")}, "PreToolUse:Write hook error: [x]: BLOCKED [C3] no"))
        self.assertEqual(self.tell("SubagentStop", cwd=str(self.root))["ticket"], None)

    def test_a_batch_that_makes_no_sense_writes_nothing(self):
        for calls in (None, "x", [], [None], [{}], [{"tool_name": "Bash", "tool_input": {"command": "ls"}}]):
            with self.subTest(calls):
                self.assertEqual(self.told("PostToolBatch", tool_calls=calls), [])


class StoppedTests(HookBase):
    """The program sends no SubagentStop for an agent that is stopped with TaskStop or Esc. It stayed at work in the trace for good."""

    def start(self, *kinds, **more):
        for kind in kinds:
            self.assertEqual(self.tell("SubagentStart", agent=kind, id=kind + "-1", cwd=str(self.root), **more)["type"], "agent.started")

    def ends(self, event, **more):
        """[(who, its id)] of the agents and conversations that have stopped, as one start of the hook says."""
        new = self.told(event, agent=None, cwd=str(self.root), **more)
        self.assertEqual({e["data"]["hook_event"] for e in new if e["type"] == "agent.stopped"} - {event}, set())
        return [(e["actor"], e["data"].get("agent_id")) for e in new if e["type"] == "agent.stopped"]

    def at_work(self):
        import studio_events
        return sorted(role for role, agent in studio_events.state(self.log())["agents"].items() if agent["status"] == "working")

    def test_an_agent_that_TaskStop_stops_has_stopped(self):
        self.start("builder", "qa")
        self.tell("PostToolUse", id="builder-1", cwd=str(self.root), tool_name="Write", tool_input={"file_path": str(self.copy_of("pong") / "a.cs")})
        call = {"tool_name": "TaskStop", "tool_input": {"task_id": "builder-1"},
                "tool_response": {"message": "Successfully stopped task", "task_id": "builder-1", "task_type": "local_agent"}}
        new = self.told("PostToolUse", agent=None, cwd=str(self.root), **call)
        self.assertEqual([(e["type"], e["summary"], e["actor"], e["ticket"], e["project"]) for e in new],
                         [("tool.used", "TaskStop", "human", None, "studio"), ("agent.stopped", "TaskStop", "builder", "T-0001", "pong")])
        self.assertEqual(self.at_work(), ["qa"])

    def test_TaskStop_of_a_command_in_the_background_stops_no_agent(self):
        self.start("builder")
        call = {"tool_name": "TaskStop", "tool_input": {"task_id": "bc4cgo03n"}, "tool_response": {"task_id": "bc4cgo03n", "task_type": "local_bash"}}
        self.assertEqual(self.ends("PostToolUse", **call), [])
        self.assertEqual(self.at_work(), ["builder"])

    def test_the_next_stop_says_which_agents_are_still_at_work(self):
        self.start("builder", "qa", "reviewer")
        self.tell("SubagentStop", agent="reviewer", id="reviewer-1")
        self.start("designer", session_id="s2")
        self.assertEqual(self.ends("Stop"), [("human", None)])  # an older program does not say it
        qa = {"id": "qa-1", "type": "subagent", "status": "running", "agent_type": "qa"}
        self.assertEqual(self.ends("Stop", background_tasks=[qa, {"id": "builder-1", "type": "subagent", "status": "running"}]), [("human", None)])
        self.assertEqual(self.ends("Stop", background_tasks=[qa]), [("human", None), ("builder", "builder-1")])
        self.assertEqual(self.at_work(), ["designer", "qa"])
        self.assertEqual(self.ends("Stop", background_tasks=[]), [("human", None), ("qa", "qa-1")])

    def test_nobody_is_at_work_when_the_session_has_ended(self):
        self.start("builder", "qa")
        self.start("designer", session_id="s2")
        self.assertEqual(self.ends("SessionEnd", reason="other"), [("human", None), ("builder", "builder-1"), ("qa", "qa-1")])
        self.assertEqual(self.at_work(), ["designer"])

    def test_the_end_of_an_agent_ends_no_other(self):
        self.start("builder", "qa")
        self.assertEqual(len(self.told("SubagentStop", agent="qa", id="qa-1", background_tasks=[])), 1)
        self.assertEqual(self.at_work(), ["builder"])


class SessionTests(HookBase):
    """A session with STUDIO_TICKET says a number, and every game has a T-0001."""

    def used(self, env=None, **call):
        e = self.tell("PostToolUse", agent=None, cwd=str(self.root), env=dict({"STUDIO_TICKET": "T-0001", "STUDIO_ROLE": "builder"}, **(env or {})), **call)
        return e["ticket"], e["project"]

    def test_its_game_is_the_one_for_which_it_first_does_something(self):
        ls = {"tool_name": "Bash", "tool_input": {"command": "ls"}}
        look = {"tool_name": "Read", "tool_input": {"file_path": str(self.copy_of("tetris") / "a.cs")}}
        self.assertEqual([self.used(**ls), self.used(**look)], [("T-0001", "studio")] * 2)
        for elsewhere in ({"file_path": str(self.copy_of("tetris", "T-0002") / "a.cs")}, {"file_path": str(self.game / "a.cs")}):
            self.assertEqual(self.used(tool_name="Write", tool_input=elsewhere), ("T-0001", "studio"))
        self.assertEqual(self.used(tool_name="Write", tool_input={"file_path": str(self.copy_of("pong") / "a.cs")}), ("T-0001", "pong"))
        self.assertEqual([self.used(**ls), self.used(**look)], [("T-0001", "pong")] * 2)
        self.assertEqual(self.used(env={"STUDIO_PROJECT": "chess"}, **ls), ("T-0001", "chess"))
        self.assertEqual(self.used(session_id="s2", **ls), ("T-0001", "studio"))

    def test_the_folder_it_runs_in_can_say_it_too(self):
        call = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "env": {"STUDIO_TICKET": "T-0001"}, "agent": None}
        for cwd, game in ((self.game, "demo"), (self.copy_of("pong"), "pong"), (self.root, "studio")):
            self.assertEqual(self.tell("PostToolUse", cwd=str(cwd), **call)["project"], game)

    def test_half_a_character_in_the_name_of_the_game(self):
        (self.game / "game.json").write_text('{"slug": "pong \\ud83d"}', encoding="utf-8")
        self.assertEqual(self.tell("PostToolUse", agent=None, cwd=str(self.game), tool_name="Read")["project"], "pong ?")


class CommandTests(HookBase):
    def test_the_first_120_characters_of_either_shell_and_of_no_other_tool(self):
        for tool in ("Bash", "PowerShell"):
            self.assertEqual(self.tell("PostToolUse", tool_name=tool, tool_input={"command": "x" * 500})["data"]["command"], "x" * 120)
        self.assertNotIn("command", self.tell("PostToolUse", tool_name="Monitor", tool_input={"command": "x"})["data"])

    def test_nothing_of_a_command_is_in_the_log_that_is_kept(self):
        env = {k: v for k, v in self.env.items() if k != "STUDIO_EVENTS"}  # as in the real studio: two files
        payload = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "echo private"}, "cwd": str(self.root)}
        payload["tool_calls"] = [dict(payload, tool_use_id="toolu_1", tool_response="no")]
        for event in ("PostToolUse", "PostToolUseFailure", "PostToolBatch", "SubagentStart", "SubagentStop", "Stop", "SessionEnd"):
            subprocess.run([sys.executable, str(REPO / "hooks" / "emit_event.py")], input=json.dumps(dict(payload, hook_event_name=event)),
                           text=True, env=env, check=True)
        self.assertEqual(len((self.root / ".studio" / "trace.jsonl").read_text(encoding="utf-8").splitlines()), 7)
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
            # as it is typed on Windows
            "setx GITHUB_TOKEN hunter2": "setx GITHUB_TOKEN ***",
            "setenv GITHUB_TOKEN hunter2": "setenv GITHUB_TOKEN ***",
            'setx /M GITHUB_TOKEN "hunter2 x"': "setx /M GITHUB_TOKEN ***",
            "set DB_PASSWORD=hunter2&& ./run": "set DB_PASSWORD=***&& ./run",
            '[Environment]::SetEnvironmentVariable("GITHUB_TOKEN", "hunter2 x", "User")': '[Environment]::SetEnvironmentVariable("GITHUB_TOKEN", ***, "User")',
            "Set-Item Env:GITHUB_TOKEN 'hunter2'; dir": "Set-Item Env:GITHUB_TOKEN ***; dir",
            "Set-Item -Path Env:GITHUB_TOKEN -Value hunter2": "Set-Item -Path Env:GITHUB_TOKEN -Value ***",
            '$password = ConvertTo-SecureString "hunter2 x" -AsPlainText -Force': "$password = ConvertTo-SecureString *** -AsPlainText -Force",
            "ConvertTo-SecureString -AsPlainText -Force -String hunter2": "ConvertTo-SecureString -AsPlainText -Force -String ***",
            "$p = 'hunter2' | ConvertTo-SecureString -AsPlainText": "$p = *** | ConvertTo-SecureString -AsPlainText",
            '$body = "{ `"api_key`": `"hunter2 x`" }"': '$body = "{ `"api_key`": *** }"',
            '$body = "{ ""api_key"": ""hunter2 x"" }"': '$body = "{ ""api_key"": *** }"',
            "cmdkey /add:x /user:me /pass:hunter2": "cmdkey /add:x /user:me /pass:***",
            # what a program is told to keep
            'dotnet user-secrets set "Db:Password" "hunter2 x"': 'dotnet user-secrets set "Db:Password" ***',
            "dotnet user-secrets set Smtp:Pin hunter2": "dotnet user-secrets set Smtp:Pin ***",
            "aws configure set aws_secret_access_key hunter2": "aws configure set aws_secret_access_key ***",
            "npm config set //registry.npmjs.org/:_authToken hunter2": "npm config set //registry.npmjs.org/:_authToken ***",
            **{"%s config set --global x.password hunter2" % tool: "%s config set --global x.password ***" % tool for tool in (
                "git", "npm", "pnpm", "yarn", "nuget", "gcloud")},
            **{"gh secret set DEPLOY %s 'hunter2 x'" % option: "gh secret set DEPLOY %s ***" % option for option in ("--body", "--value", "-b")},
            "gh auth login --with-token <<< hunter2": "gh auth login --with-token <<< ***",
            **{"%s hunter2 | %s" % (say, reads): "%s *** | %s" % (say, reads) for say, reads in (
                ("echo", "docker login -u me --password-stdin"), ("printf", "gh auth login --with-token"), ("Write-Output", "sudo -S ls"))},
            '<add key="ClearTextPassword" value="hunter2 x" />': '<add key="ClearTextPassword" value=*** />',
            "<password>hunter2 x</password>": "<password>***</password>",
            # each word that says so
            **{typed + "=hunter2": typed + "=***" for typed in (
                "Token", "client_secret", "passwort", "passwd", "PASSPHRASE", "PGPWD", "azure_credential", "pw", "pass", "p:pass", "DBPASS", "sshpass",
                "storepass", "keypass", "userpass", "rootpass", "adminpass", "apiKey", "AccessKey", "AccountKey", "privatekey", "encryptionKey",
                "SharedKey", "signingkey", "map_key", "api-key", "_auth", "DB_PAT", "x_pw")},
            "os.environ['API_TOKEN'] = 'hunter2'": "os.environ['API_TOKEN'] = ***",
            "Cookie: sid=hunter2; b=hunter2": "Cookie: ***",
            "curl --cookie 'sid=hunter2 x' x.com": "curl --cookie *** x.com",
            "curl -b sid=hunter2 x.com": "curl -b *** x.com",
            "x -----BEGIN RSA PRIVATE KEY-----\nhunter2\n-----END RSA PRIVATE KEY-----": "x -----BEGIN RSA PRIVATE KEY-----***-----END RSA PRIVATE KEY-----",
            # who signs in
            "curl --user me:hunter2 x.com": "curl --user *** x.com",
            "curl --user=me:hunter2 x.com": "curl --user=*** x.com",
            "curl -su 'me:hunter2 x' x.com": "curl -su *** x.com",
            "curl -ume:hunter2 x.com": "curl -u*** x.com",
            "git clone https://me@corp:hunter2@hunter2@x.com/a.git": "git clone https://***@x.com/a.git",
            **{"curl 'https://x.com/v1?a=1&%s=hunter2&b=2'" % name: "curl 'https://x.com/v1?a=1&%s=***&b=2'" % name for name in (
                "key", "sig", "signature", "auth", "pass")},
            # the tokens that are known by how they begin
            **{"echo %shunter2.hunter2 x" % known: "echo *** x" for known in (
                "ghp_", "gho_", "github_pat_", "glpat-", "xoxb-", "sk-ant-", "sk_live_", "dckr_pat_", "pypi-", "hf_", "AKIA", "AIza", "eyJhbGci.")},
            "echo npm_%s x" % ("hunter2" * 5): "echo *** x",
            "x" * 110 + " token=" + "hunter2" * 20: "x" * 110 + " token=***",
            "x" * 100 + " https://" + "hunter2" * 20 + "@x.com": "x" * 100 + " https://***@x.com",
        }.items():
            with self.subTest(typed):
                self.assertEqual(without_secrets(typed), kept)
        for tool in ("Bash", "PowerShell"):
            self.assertEqual(self.tell("PostToolUse", tool_name=tool, tool_input={"command": "setx API_TOKEN hunter2"})["data"]["command"], "setx API_TOKEN ***")

    def test_an_ordinary_command_stays_as_it_is(self):
        for typed in ('grep -rn "CancellationToken" Assets | head', "python tools/checks.py games/pong 2>&1 | grep PASS", "git push -u origin part/x",
                      'git commit -m "The paddle: it moves" --author="a b"', "python tools/ticket.py --as builder/T-0001 move T-0001 blocked",
                      "cd $PWD/x && ls keys", "ssh git@github.com", "x --password-stdin --name me", "dotnet build SimTests -warnaserror",
                      "docker run -u 1000:1000 x", "git config credential.helper store", "gh secret set DEPLOY < file", "setx PATH D:/godot",
                      "x --token-file a.txt --token-path a", "TOKEN_FILE=a ./run", "SECRET_PATH=a ./run", "docker login --password-stdin x.com",
                      "git log --author=me -b", "echo a | sort", "[ $a == token ] && ls", "iwr -uri:localhost:8080", "npm_config_registry=x npm ci"):
            with self.subTest(typed):
                self.assertEqual(without_secrets(typed), typed)

    def test_a_quote_that_closes_begins_nothing(self):
        """In a search for a word such as token or key, the name of the file behind it was cut out."""
        for typed in ("rg 'token:' Assets/Sim", 'grep -n "ui_key: " Assets/Game/Input.cs', "rg 'token=' -g '*.cs' && ls", "rg \"password:\"; git status",
                      "(rg 'secret=')", "grep -e 'a_key:' -e 'b_key:' Assets"):
            with self.subTest(typed):
                self.assertEqual(without_secrets(typed), typed)
        self.assertEqual(without_secrets("sed -i 's/left_key = A/x/' Input.cs"), "sed -i 's/left_key = ***' Input.cs")
        self.assertEqual(without_secrets("rg 'token:'hunter2"), "rg 'token:***")  # here a word goes on behind it

    def test_a_long_command_costs_no_time(self):
        for piece in ("token", "token\"", "password=\\\"", "`\"", "echo (", "setx -", "://", "'", "-key-", "$(", "secret set ", "\1", "\2"):
            with self.subTest(piece):
                before = time.process_time()
                without_secrets(piece * 1000)
                self.assertLess(time.process_time() - before, 1)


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
