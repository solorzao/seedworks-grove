"""The settings that start the hooks, and what may run without a question: .claude/settings.json.

Controls: C3, C5, C12, C14, C16 and C24, whose hooks have to run; C16 and C24 a second time, by the deny list.
Principles: P3 enforce don't ask, P5 everything leaves evidence.

JSON has no room for reasons, so they stand here. All of this was seen in Claude Code 2.1.358 on Linux, in a
throwaway studio. It is not tried again here. What the studio that works by itself hangs on is, in test_r_real_claude.py.

- A hook says no with exit code 2. One that cannot start (without python: 127, in PowerShell 1), that breaks, or that
  runs into its timeout lets the call through, unless it carries "onFailure": "block". An older Claude Code does not
  know that word.
- Python ends with 2 as well when the file it should run is not there. At the end of a turn (Stop) a 2 keeps the
  conversation from ending. That is why the command that writes the record ends in `; exit 0`.
- A hook's command runs in sh, on Windows in the one that comes with Git, and in PowerShell where that is missing.
  For PowerShell the program turns ${CLAUDE_PROJECT_DIR} into ${env:CLAUDE_PROJECT_DIR}, and it knows only the form
  with the braces. `cd`, `python`, the quotes, `;` and `exit` mean the same in both. The PowerShell that comes with Windows
  knows no `&&`.
- It begins in the folder that the conversation has gone to, or in the one of an agent that has a worktree of its own, while
  the program itself stays where it was started. A hook looks for the studio's log from the folder it runs in, so the command
  goes to the studio first. In a session that has a worktree of its own CLAUDE_PROJECT_DIR is that worktree.
- `python "${CLAUDE_PROJECT_DIR}/hooks/x.py"` would not do for every folder: Git Bash writes /c/games for C:\\games and
  puts that right for python, but not where the path has a ' or ; or ~ or [ ] in it (seen with Windows' programs under
  Wine). PowerShell's `cd` in turn does not find a folder with [ ] in its name, and then every call is blocked.
- The matcher Bash|PowerShell is asked about the tool Monitor too, as if it were Bash, but the program then starts the
  command as it was typed: what the hook had put into it, `--as system`, was lost, and an agent said yes to its own work
  as the person. With Monitor named in the matcher the changed command is the one that runs.
- A call that failed is told as PostToolUseFailure and not as PostToolUse, and one that was refused only by PostToolBatch,
  which comes when all calls made at the same time are over. An event that the program does not know is passed over, and
  the rest of the settings still counts.
- A deny rule for Edit holds for every edit tool and for what a shell command plainly writes, moves, copies or deletes (>, >>,
  tee, sed -i, cp, mv, rm, Set-Content), whatever the case of the letters, and also where no hook runs. For the edit tools
  it speaks before the hook: the agent reads "File is in a directory that is denied by your permission settings", and
  no control.blocked is written. For the shell it speaks after the hook: "Permission to use Bash with command ... has been
  denied". A scene may be read; `cp` from one is refused as well. A link to a scene is not seen by the rule, but by the hook.
- So nobody, the person's conversation included, takes a script's .uid along when the script is renamed or deleted, or
  deletes a .godot folder. The script goes alone, and `python tools/godot_run.py sync` does the rest. With "accept edits"
  on, `cp` and `rm` of a script run without a question and `mv` does not: it gets its new name by the first two.
- In a rule * stands for any text, also for blanks. `git -C * diff *` would let `git -C . push origin diff` through. So
  no allow rule has a * anywhere but at its end.
- A rule for a program that runs any file it is given would be a way round every guard: an agent that is stopped at a file
  could write a program that writes it, and nobody would be asked. So there is none for `python x.py` or `dotnet run x.cs`.
  `python -m unittest discover -s tests` has one as it stands and with nothing behind it, for the last -s wins: with
  `-s <folder>` it would run that folder. Some of the tests: `python tests/side_by_side.py --only <name>`.
- Even so the rules save questions and are no wall. They go by the words alone: `cd <folder> && python tools/checks.py`
  runs that folder's own checks.py, and nobody is asked, also when an agent has just written it. And `dotnet run --project
  SimTests` runs what the builder wrote in C#, as it must. What came of it is looked at once more by `python
  tools/worktree.py save` and `land`.
- A command is taken apart at &&, ; and |, and every part needs its own rule. One with $(...) is asked about.
- What only reads git (status, log, diff, show, branch, grep, ls-files, worktree list) runs without a question by
  itself, but not with -C or behind a cd. There is no rule for `git blame`, which PowerShell asks about: with --output it
  empties a file.
- `git add` and `git commit` have one: the conversation commits what the person decided, at once. The rule would hold for an
  agent as well, but hooks/shell_guard.py comes first and refuses both to every agent of the studio.
- An ask rule outranks an allow rule. `--force` may be shortened to `--f`.
- What is allowed counts only in a folder that the person has said to trust. In a session that was started in another
  folder than the studio's, also in a game's, nothing of this file counts.
"""
import functools
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from studio_case import REPO, Base

import test_j_hook_failclosed as hook_tests  # (helpers only; its test classes stay there)
from test_j_hook_failclosed import hooks_there_are

sys.path.insert(0, str(REPO / "hooks"))
import factory_common  # noqa: E402
import protect_tests  # noqa: E402
from keep_going import WAIT  # noqa: E402

SHELLS = ("Bash", "PowerShell")
ASKED = hook_tests.OtherToolsBrokenTests.ASKED  # hook -> (the call it is told of, what a sound one answers)
RECORD = "emit_event.py"  # writes down what happened, and never stops anything
FACTS = "session_facts.py"  # tells Claude at the start where it is, later what the person has decided, and never stops anything either
# Holds only the conversation that runs the studio, and says so on stdout, as JSON. One that cannot answer holds nobody: tests/test_p_running.py
KEEPS = "keep_going.py"
ASKED = dict(ASKED, **{KEEPS: (("Stop", "", {}), (0, ""))})
COMMAND = re.compile(r'cd "\$\{CLAUDE_PROJECT_DIR\}"; python hooks/([a-z_]+\.py)(; exit 0)?')
# These write wherever --out says, and are for somebody who looks around once.
# The third and the fourth one fetch a program, or say which one is started as Godot from then on. The fifth one gives GitHub the work, or mixes in
# what lies there. The second one brings a newer studio in, which the person does on the page. The last one takes a picture of the whole screen: it is
# for GitHub's computers, where nobody sits.
ASKED_ABOUT = ("tools/demo_studio.py", "tools/newer.py bring", "tools/setup_computer.py --godot", "tools/setup_computer.py --program", "tools/carry.py",
               "tests/seen_program.py")


def no_double_keys(pairs):
    """JSON takes the last of two equal keys and says nothing: the guards under the first would be gone."""
    keys = [key for key, _ in pairs]
    assert len(set(keys)) == len(keys), "twice in one place: %s" % keys
    return dict(pairs)


SETTINGS = json.loads((REPO / ".claude" / "settings.json").read_text(encoding="utf-8"), object_pairs_hook=no_double_keys)


def hooks_of(event):
    """[(matcher, hook), ...] for one event, in the order of the file."""
    return [(group.get("matcher"), hook) for group in SETTINGS["hooks"].get(event, []) for hook in group["hooks"]]


def sent_to(name):
    """The events of which this hook is told."""
    return {event for event in SETTINGS["hooks"] if any(file_of(hook) == name for _, hook in hooks_of(event))}


def file_of(hook):
    """The name of the program that a hook starts, or None when its command has another form than COMMAND."""
    found = COMMAND.fullmatch(hook["command"])
    return found and found.group(1)


def covers(rule, shell, command):
    """True if this rule is about this command: * is any text, and " *" at the end is nothing as well."""
    pattern = re.escape(rule[len(shell) + 1:-1]).replace(r"\*", ".*")
    if pattern.endswith(r"\ .*"):
        pattern = pattern[:-len(r"\ .*")] + "(?: .*)?"
    return rule.startswith(shell + "(") and re.fullmatch(pattern, command, re.S) is not None


def runs_unasked(shell, command):
    """True if a rule lets this command run without a question."""
    rules = SETTINGS["permissions"]
    return (any(covers(rule, shell, command) for rule in rules["allow"])
            and not any(covers(rule, shell, command) for rule in rules["ask"]))


class HookSettingsTests(unittest.TestCase):
    """Which hook is started when, and what happens when it cannot answer."""

    def test_which_hook_is_asked_when(self):
        self.assertEqual({event: [(matcher, file_of(hook)) for matcher, hook in hooks_of(event)] for event in SETTINGS["hooks"]}, {
            "SessionStart": [(None, FACTS)], "UserPromptSubmit": [(None, FACTS)],
            "PreToolUse": [("Edit|Write|NotebookEdit", "protect_tests.py"), ("Edit|Write|NotebookEdit", "budget_guard.py"),
                           ("Bash|PowerShell|Monitor", "shell_guard.py"), ("Bash|PowerShell|Monitor", "budget_guard.py"),
                           ("mcp__.*([Bb]rowser|[Cc]hrome|computer).*", KEEPS),
                           ("AskUserQuestion|EnterPlanMode|ExitPlanMode|CronCreate|ScheduleWakeup", KEEPS)],
            "PostToolUse": [("*", RECORD)], "PostToolUseFailure": [("*", RECORD)], "PostToolBatch": [(None, RECORD)],
            "SubagentStart": [(None, RECORD)], "SubagentStop": [(None, RECORD)], "Stop": [(None, RECORD), (None, KEEPS)],
            "StopFailure": [(None, KEEPS)], "PermissionRequest": [("*", KEEPS)], "Notification": [("permission_prompt", KEEPS)],
            "SessionEnd": [(None, RECORD), (None, KEEPS)]})

    def test_the_record_is_told_of_every_event_that_it_knows(self):
        """Its own header names them. Of one that is missing here nobody would ever hear."""
        said = re.search(r"Registered in \.claude/settings\.json for ([\w,\s]+)\.", (REPO / "hooks" / RECORD).read_text(encoding="utf-8"))
        self.assertEqual(set(re.findall(r"[A-Z]\w+", said.group(1))), sent_to(RECORD))

    def test_every_command_names_a_hook_that_exists_and_every_hook_is_started(self):
        started = {file_of(hook) for event in SETTINGS["hooks"] for _, hook in hooks_of(event)}
        self.assertEqual([name for name in started if not (REPO / "hooks" / name).exists()], [])
        self.assertEqual([name for name in hooks_there_are() if name not in started], [])

    def test_a_guard_that_cannot_answer_is_a_no(self):
        for matcher, hook in hooks_of("PreToolUse"):
            if file_of(hook) == KEEPS:
                continue
            with self.subTest(matcher=matcher, hook=file_of(hook)):
                self.assertEqual({key: value for key, value in hook.items() if key not in ("command", "timeout")},
                                 {"type": "command", "onFailure": "block"})
                self.assertFalse(hook["command"].endswith("exit 0"))
                self.assertTrue(10 <= hook["timeout"] <= 120, "long enough for a slow start of python, and no longer than somebody waits")

    def test_the_record_never_stops_anything(self):
        for event in SETTINGS["hooks"]:
            for _, hook in hooks_of(event):
                if event == "StopFailure":  # it waits in the background, and wakes the conversation with a 2 of its own. At most for a week
                    self.assertEqual(hook, {"type": "command", "command": 'cd "${CLAUDE_PROJECT_DIR}"; python hooks/keep_going.py',
                                            "timeout": 604800, "asyncRewake": True})
                elif event != "PreToolUse" or file_of(hook) == KEEPS:
                    with self.subTest(event=event):
                        self.assertEqual(set(hook), {"type", "command", "timeout"})
                        self.assertTrue(hook["command"].endswith("; exit 0"))
                        if event == "PermissionRequest":  # it waits for the person's answer in the window. Ended before its no, it would leave the run standing still
                            self.assertTrue(60 <= hook["timeout"] - WAIT <= 120)
                        else:
                            self.assertTrue(10 <= hook["timeout"] <= 60)

    def test_nothing_else_is_set(self):
        """Such as disableAllHooks, env with a STUDIO_ROLE, or a mode in which nobody is asked."""
        self.assertEqual(set(SETTINGS), {"hooks", "permissions"})
        self.assertEqual(set(SETTINGS["permissions"]), {"deny", "ask", "allow"})


class FactsTests(Base):
    """A command that looks at a variable makes Claude Code ask the person first, so a session is told these at its start."""

    def told(self, cwd=None, **env):
        kept = {key: value for key, value in self.env.items() if key not in ("CLAUDE_CODE_REMOTE", "STUDIO_ROOT")}
        r = subprocess.run([sys.executable, str(REPO / "hooks" / FACTS)], input=json.dumps({"cwd": cwd} if cwd else {}).encode(),
                           capture_output=True, env={**kept, "GODOT_BIN": "none", **env})
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        return r.stdout.decode("utf-8").splitlines()

    def test_where_it_runs_and_what_is_there(self):
        self.assertIn("does not run in the cloud", self.told()[0])
        self.assertIn("runs in the cloud (CLAUDE_CODE_REMOTE is true)", self.told(CLAUDE_CODE_REMOTE="true")[0])
        self.assertEqual(self.told(GODOT_BIN=sys.executable)[1], "Godot is %s." % sys.executable)
        self.assertRegex(self.told(GODOT_BIN=str(self.tmp / "Gödot"))[1], "^Godot is not at .*Gödot, .*`python tools/setup_computer.py`")
        nothing = self.told(PATH=str(self.tmp), STUDIO_ROOT=str(self.root))  # the studio itself may have a history that was cut off
        self.assertEqual(len(nothing), 3)
        for line, begins in zip(nothing[1:], ("Godot is not here", "There is no `dotnet` here")):
            self.assertRegex(line, "^%s, .*`python tools/setup_computer.py`" % begins)

    def test_a_history_that_was_cut_off_is_named(self):
        """As in the cloud: the commit that says why a ticket is blocked may be an older one."""
        before = self.told(STUDIO_ROOT=str(self.root))
        (self.root / ".git").mkdir()
        (self.root / ".git" / "shallow").touch()
        new = [line for line in self.told(STUDIO_ROOT=str(self.root)) if line not in before]
        self.assertRegex(" ".join(new), "^Git has only the newest part of the history here, .*`python tools/carry.py fetch` brings the rest, ")

    def test_a_second_folder_of_claude_codes_is_named_first(self):
        """The hook runs in the studio's own folder then, and only what it is handed says where the session works (C12)."""
        (self.root / "studio.json").touch()
        second = self.root / ".claude" / "worktrees" / "calm-otter"
        second.mkdir(parents=True)
        (second / "studio.json").touch()
        first, *others = self.told(str(second))
        self.assertRegex(first, "^Say this to the person before anything else: .* Worktree off[.]$")
        self.assertEqual(others, self.told(str(self.root)))

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_what_the_person_decided_reaches_the_conversation_until_a_commit_holds_it(self):
        """C16: a click on the dashboard commits nothing and tells no conversation. In a trial Claude did not look by itself."""
        def git(*args):
            subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false", *args],
                           cwd=self.events.parent, check=True, capture_output=True)

        def beside_the_next_message():
            r = self.hook(FACTS, {"hook_event_name": "UserPromptSubmit", "prompt": "/map demo \u00c1", "cwd": str(self.root), "session_id": "s1"})
            self.assertEqual((r.returncode, r.stderr), (0, ""))
            return r.stdout.splitlines()

        def decide(summary, **more):
            factory_common.emit(**dict({"type": "gate.decided", "summary": summary, "project": "demo", "actor": "human"}, **more))

        decide("Human approved: concept gate (heavy, like a real lamp)")
        self.assertEqual(beside_the_next_message(), [])  # no repository, so nobody can say
        git("init")
        git("commit", "--allow-empty", "-m", "begin")
        decide("concept gate requested", type="gate.requested", actor="producer")
        first, what, last = beside_the_next_message()
        self.assertIn("no commit holds it yet", first)
        self.assertRegex(what, r"^- demo, \d{4}-\d\d-\d\d \d\d:\d\d UTC: Human approved: concept gate \(heavy, like a real lamp\)$")
        self.assertIn("commit log/events.jsonl", last)
        git("add", self.events.name)
        git("commit", "-m", "decided")
        self.assertEqual(beside_the_next_message(), [])
        note = "\u00e4" * 4998 + " \u00a7"  # the longest that the dashboard takes, and its last word says what is wrong
        for n in range(10):
            decide("Human rejected: slice gate (%d %s)" % (n, note[2:]))
        said = beside_the_next_message()
        self.assertEqual((len(said), said[9]), (11, "- and 2 older ones"))
        self.assertEqual([note[2:] in line for line in said[1:9]], [False] * 7 + [True])  # the newest whole, whatever came before it
        self.assertEqual([line.endswith("(cut here; the whole of it stands in log/events.jsonl)") for line in said[1:9]], [True] * 7 + [False])
        self.assertLess(sum(len(line) + 1 for line in said), 10000)  # so many characters of what such a hook prints Claude Code keeps
        git("commit", "-am", "decided")
        decide("Human rejected: slice gate (%s)" % note)
        decide("R-0001 approved", type="request.approved")
        self.assertEqual([note in line for line in beside_the_next_message()], [False, True, False, False])


class CommitTests(Base):
    def test_a_rule_lets_the_person_commit_and_the_shell_guard_no_agent_of_the_studio(self):
        """C12: an agent's work is saved by tools/worktree.py, in its ticket's copy and with the name of its role."""
        for command in ("git add log/events.jsonl", "git commit -m x"):
            self.assertEqual([runs_unasked(shell, command) for shell in SHELLS], [True, True])
            for role in [role for role in protect_tests.KNOWN_ROLES if role not in ("human", "system")] + [None]:  # None: the person
                agent = {"agent_id": "a1", "agent_type": role} if role else {}
                r = self.hook("shell_guard.py", dict(agent, hook_event_name="PreToolUse", tool_name="Bash", tool_input={"command": command},
                                                     cwd=str(self.root), session_id="s1"))
                with self.subTest(command=command, role=role):
                    self.assertEqual((r.returncode, "BLOCKED [C12]" in r.stderr), (2, True) if role else (0, False), r.stderr)


class DenyListTests(unittest.TestCase):
    """C24, C16: the list in the settings and the one in hooks/protect_tests.py are the same."""

    def test_it_is_the_list_of_the_hook(self):
        """Godot's files in the studio's own folder: one slash. With two it is the whole computer, and then Claude Code refuses them also in a copy
        that somebody made to try something, where the hook lets them through (test_rr_guard.py sees it in the real program)."""
        guard = protect_tests
        wanted = (["Edit(/**/*%s)" % suffix for suffix in guard.GODOT_SUFFIXES + (guard.REMAP,)] + ["Edit(/**/%s)" % name for name in guard.GODOT_FILES]
                  + ["Edit(/**/%s/**)" % guard.GODOT_DIR, "Edit(//**/%s/**)" % guard.STUDIO_DIR, "Edit(/%s)" % "/".join(guard.KEPT_LOG)])
        self.assertEqual(sorted(SETTINGS["permissions"]["deny"]), sorted(wanted))

    def test_the_hook_says_no_to_each_for_every_role(self):
        for rule in SETTINGS["permissions"]["deny"]:
            rel = rule[len("Edit("):-1].replace("//**/", "/**/", 1).replace("/**/", "games/pong/", 1).replace("**", "a/b.txt").replace("*", "a").lstrip("/")
            for role in protect_tests.KNOWN_ROLES:
                with self.subTest(rule=rule, role=role):
                    self.assertIn((protect_tests.decide(str(REPO / rel), role, str(REPO)) or (None,))[0], ("C24", "C16"))


class SlashTests(unittest.TestCase):
    def test_what_is_typed_with_a_slash_comes_along_when_a_session_is_brought_here(self):
        """Seen in Claude Code 2.1.358, in a terminal. README.md has the person type `/cd <the studio's folder>` into the session that
        has fetched the studio. The hooks run from then on, and /new-game is there when it is a skill. As .claude/commands/new-game.md
        it was an "Unknown command" for the rest of that session."""
        self.assertFalse((REPO / ".claude" / "commands").exists())
        for name in ("bug", "build", "experiment", "gate", "map", "new-game", "playtest", "request", "verify-template"):
            self.assertIn("\ndescription: ", (REPO / ".claude" / "skills" / name / "SKILL.md").read_text(encoding="utf-8").split("\n---\n")[0])


class AllowListTests(unittest.TestCase):
    """What runs without a question: the studio's own tools, dotnet's builds and runs, what reads git, and a commit."""
    OTHERS = ("dotnet build", "dotnet run --project", "git ls-tree", "git add", "git commit")
    AS_IT_STANDS = ("python -m unittest discover -s tests", "python tools/newer.py", "python tools/setup_computer.py")  # and nothing behind it

    def programs(self):
        """The studio's programs that are started from the command line, such as tools/ticket.py. A single file of tests is none."""
        return sorted("%s/%s" % (folder, path.name) for folder in ("tools", "dashboard", "tests") for path in (REPO / folder).glob("*.py")
                      if not path.name.startswith("test_") and '__name__ == "__main__"' in path.read_text(encoding="utf-8"))

    def test_each_rule_is_for_one_program_that_exists(self):
        for rule in SETTINGS["permissions"]["allow"]:
            with self.subTest(rule=rule):
                found = re.fullmatch(r"(?:%s)\(([^*]+)( \*)?\)" % "|".join(SHELLS), rule)
                self.assertTrue(found, "no * but the last sign, or it stands for more than anybody meant")
                command = found.group(1)
                self.assertEqual(found.group(2) is None, command in self.AS_IT_STANDS)
                if command not in self.OTHERS + self.AS_IT_STANDS[:1]:
                    file = re.fullmatch(r"python ((?:tools|dashboard|tests)/[a-z_]+\.py)", command)
                    self.assertTrue(file, "not one of the studio's own programs")
                    self.assertTrue((REPO / file.group(1)).exists(), "there is no such program")

    def test_every_program_of_the_studio_has_its_rule(self):
        programs = self.programs()
        self.assertGreaterEqual(len(programs), 4)
        for shell in SHELLS:
            self.assertEqual([program for program in programs if not runs_unasked(shell, "python " + program) and program not in ASKED_ABOUT], [])
            self.assertEqual([program for program in ASKED_ABOUT if runs_unasked(shell, "python " + program)], [])

    def test_both_shells_have_the_same_rules(self):
        for kind in ("allow", "ask"):
            rules = {shell: [rule[len(shell):] for rule in SETTINGS["permissions"][kind] if rule.startswith(shell + "(")] for shell in SHELLS}
            self.assertEqual(rules["Bash"], rules["PowerShell"])
            self.assertEqual(sum(map(len, rules.values())), len(SETTINGS["permissions"][kind]))
            self.assertEqual(len(set(rules["Bash"])), len(rules["Bash"]))

    def test_what_a_day_of_work_needs(self):
        for command in ("python tools/checks.py games/pong --godot", "python tools/ticket.py",
                        "python tools/ticket.py --as builder/T-0001 move --project-dir games/pong T-0001 review",  # as hooks/shell_guard.py writes it
                        "python tools/worktree.py save --project-dir games/pong T-0001 -m \"The ball is faster\n\nas asked\"",
                        "python tools/worktree.py remove --project-dir games/pong T-0001",  # it refuses while something would be lost
                        "python tools/godot_run.py play games/pong", "python tools/program.py make games/pong --for mac",
                        "python tools/running.py begin", "python tools/whats_next.py --bell",
                        "python tools/question.py ask --project-dir games/pong drafts/q.json", "python tools/wish.py list", "python dashboard/server.py --port 8788",
                        "python -m unittest discover -s tests", "python tests/side_by_side.py --only test_a_tickets",
                        "dotnet build Game.csproj", "dotnet run --project SimTests -- --smoke --ticks=600", "git ls-tree HEAD games",
                        "git add log/events.jsonl games/pong/tickets", "git commit -m \"Pong: the concept is approved\" -- log/events.jsonl"):
            for shell in SHELLS:
                with self.subTest(command=command, shell=shell):
                    self.assertTrue(runs_unasked(shell, command))

    def test_what_pushes_deletes_installs_or_reaches_the_network_has_no_rule(self):
        for command in ("git push", "git push --force origin main", "git -C games/pong push origin diff", "git fetch", "git pull",
                        "git clone https://example.com/x.git", "git reset --hard", "git clean -fdx", "git branch -D x", "git checkout .",
                        "git diff --output=games/pong/tests/expected.json", "git blame --output=README.md README.md", "git stash",
                        "git -c core.editor=x commit", "git commit-tree x", "git merge x", "git switch x",
                        "rm -rf games", "Remove-Item -Recurse games", "pip install x", "python -m pip install x", "npm install x",
                        "winget install Godot", "dotnet add package X", "dotnet tool install x", "dotnet restore", "dotnet nuget push x",
                        "curl https://example.com", "Invoke-WebRequest https://example.com", "gh pr create", "ssh host",
                        "python", "python -c \"import shutil\"", "python x.py", "python tools/other.py", "python tools/checks.py.txt",
                        "dotnet run x.cs", "dotnet run --file x.cs", "dotnet run x.cs -- --project SimTests", "dotnet x.cs", "dotnet x.dll",
                        "python tools/../hooks/emit_event.py", "python other/tools/checks.py games/pong", "python -m unittest discover -s other",
                        "python -m unittest discover -s tests -s other", "python -m unittest discover -s tests -p \"x.py\" -s other",
                        "python -m unittest discover -s tests -t other", "python -m unittest other/x.py",
                        "python tools/worktree.py remove --project-dir games/pong T-0001 --force", "python tools/worktree.py remove --force T-0001",
                        "python tools/worktree.py --as qa remove --f --project-dir games/pong T-0001",
                        "python tools/worktree.py create --project-dir games/pong T-0001 --from-main"):
            for shell in SHELLS:
                with self.subTest(command=command, shell=shell):
                    self.assertFalse(runs_unasked(shell, command))

    def test_what_the_texts_tell_an_agent_to_run(self):
        """Every start of a tool that an agent, a command or a skill names, or CLAUDE.md."""
        texts = [path for path in [REPO / "CLAUDE.md"] + sorted((REPO / ".claude").rglob("*.md")) if path.exists()]
        for path in texts:
            for command in re.findall(r"(?:^|`)(python (?:tools/|dashboard/|tests/|-m )[^`\n]+|dotnet [a-z][^`\n]*)", path.read_text(encoding="utf-8"), re.M):
                if not command.startswith(tuple("python " + program for program in ASKED_ABOUT)):
                    with self.subTest(file=path.name, command=command):
                        self.assertTrue(runs_unasked("Bash", command.strip()))


@functools.lru_cache(maxsize=None)
def shells():
    """(name, how the line begins, what becomes of the command) for each shell here that Claude Code can run a hook in."""
    found = []
    sh = "/bin/sh"
    if os.name == "nt":
        git = shutil.which("git")
        sh = str(Path(git).parent.parent / "bin" / "bash.exe") if git else ""
    if os.path.exists(sh):
        found.append(("sh", [sh, "-c"], lambda command: command))
    for name in ("pwsh", "powershell"):
        if shutil.which(name):
            found.append((name, [shutil.which(name), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command"],
                          lambda command: command.replace("${CLAUDE_PROJECT_DIR}", "${env:CLAUDE_PROJECT_DIR}")
                          + "\n; if (-not $?) { if ($LASTEXITCODE -eq 2) { exit 2 } }"))
    # Wine has a powershell that runs nothing and ends in 0.
    return [shell for shell in found if subprocess.run(shell[1] + ["exit 3"], capture_output=True).returncode == 3]


class CommandTests(Base):
    """Each command of the settings, run as Claude Code runs it, for a studio in a folder with a difficult name."""

    def setUp(self):
        super().setUp()
        self.homes = {}
        for shell, _, _ in shells():
            self.homes[shell] = self.tmp / shell / ("Meine Spiele %s; ~1 & $HOME it's für Übung" % ("[neu]" if shell == "sh" else "(neu)"))
            for folder in ("hooks", "tools"):
                shutil.copytree(REPO / folder, self.homes[shell] / folder, ignore=shutil.ignore_patterns("__pycache__"))
        self.commands = {file_of(hook): hook["command"] for event in SETTINGS["hooks"] for _, hook in hooks_of(event)}
        with open(self.events, "w", encoding="utf-8") as fh:
            for _ in range(3):  # the cap of the test studio, so that the budget has something to stop
                fh.write(json.dumps({"type": "tool.used", "ticket": "T-0001", "project": "demo", "actor": "builder"}) + "\n")
        self.python = self.tmp / "bin"
        self.python.mkdir()
        if os.name == "nt":
            self.python = Path(sys.executable).parent
        else:  # there may be no `python` here, only a python3
            (self.python / "python").write_text('#!/bin/sh\nexec "%s" "$@"\n' % sys.executable, encoding="utf-8")
            os.chmod(self.python / "python", 0o755)

    def run_command(self, shell, name, path):
        """What the command for this hook ends with, and the beginning of the hook's own line on stderr. The shell may say something too."""
        kind, begin, made = shell
        event, tool, tool_input = ASKED[name][0]
        home = str(self.homes[kind])
        if kind == "sh" and os.name == "nt":  # C:\games as Git Bash writes it
            home = "/%s%s" % (home[0].lower(), home[2:].replace("\\", "/"))
        if "file_path" in tool_input:
            tool_input = {"file_path": str(self.game / tool_input["file_path"])}
        payload = {"hook_event_name": event, "tool_name": tool, "tool_input": tool_input, "cwd": str(self.game), "session_id": "s1"}
        r = subprocess.run(begin + [made(self.commands[name])], input=json.dumps(payload).encode("utf-8"), capture_output=True, cwd=str(self.game),
                           env=dict(self.env, STUDIO_ROLE="builder", STUDIO_TICKET="T-0001", CLAUDE_PROJECT_DIR=home, PATH=str(path)))
        return r.returncode, re.search(r"^BLOCKED.*|\Z", r.stderr.decode("utf-8", "replace"), re.M).group()[:13]

    def test_a_shell_was_found(self):
        self.assertTrue(shells(), "nothing here can run a hook, so the other tests of this class try nothing")

    def test_a_sound_hook_is_heard(self):
        for shell in shells():
            for name in hooks_there_are():
                with self.subTest(shell=shell[0], hook=name):
                    self.assertEqual(self.run_command(shell, name, self.python), ASKED[name][1])

    def test_a_hook_that_cannot_start_stops_the_call_and_never_the_record(self):
        """With "onFailure": "block" every end but 0 is a no. The record ends in 0 whatever happens."""
        nothing = self.tmp / "nothing"
        nothing.mkdir()
        for shell in shells():
            for name in self.commands:
                with self.subTest(shell=shell[0], hook=name, missing="python"):
                    self.assertEqual(self.run_command(shell, name, nothing)[0] == 0, name in (RECORD, FACTS, KEEPS))
                (self.homes[shell[0]] / "hooks" / name).unlink(missing_ok=True)
                with self.subTest(shell=shell[0], hook=name, missing="the hook"):
                    self.assertEqual(self.run_command(shell, name, self.python)[0], 0 if name in (RECORD, FACTS, KEEPS) else 2)

    def test_every_event_that_is_sent_to_the_record_lands_there(self):
        for event in sorted(sent_to(RECORD)):
            with self.subTest(event=event):
                before = len(self.log())
                call = {"tool_name": "Read", "tool_input": {}, "tool_use_id": "toolu_" + event}
                self.hook(RECORD, dict(call, hook_event_name=event, tool_calls=[call], cwd=str(self.game), session_id="s1"))
                self.assertEqual(len(self.log()), before + 1)


if __name__ == "__main__":
    unittest.main()
