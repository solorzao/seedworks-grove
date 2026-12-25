"""Words that must stay in step with the code: the six agents, five of the commands, and CLAUDE.md.

No test can judge whether an agent understands its file. These catch the cheap failures: a command
line that its tool refuses, a file, an agent or a control that does not exist, a message that no tool
prints, a file that an agent may write by its words but not by the hook.

Everything these texts say in code font is checked, so whatever is added has to be true, or has to be
named below with the reason why it cannot be checked. A tool only reads its command line here and is
stopped before it does anything; Godot and dotnet are not started.

Some tools and files come with other parts of the studio. What needs one of them is skipped, by name,
until it is here. Once all of them are here nothing is skipped any more: what is missing then is a fault.
"""
import argparse
import contextlib
import io
import json
import os
import re
import runpy
import shlex
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from studio_case import REPO, Base

sys.path.insert(0, str(REPO / "hooks"))
import factory_common  # noqa: E402
import protect_tests  # noqa: E402
import studio_events  # noqa: E402
import ticket  # noqa: E402

AGENTS = {  # the tools and the model of each, as in Seedworks Studio
    "builder": ("Read, Grep, Glob, Write, Edit, Bash", "sonnet"),
    "designer": ("Read, Grep, Glob, Write, Edit, Bash", "opus"),
    "producer": ("Read, Grep, Glob, Write, Bash", "sonnet"),
    "qa": ("Read, Grep, Glob, Write, Edit, Bash", "sonnet"),
    "reviewer": ("Read, Grep, Glob, Bash", "sonnet"),
    "tech-lead": ("Read, Grep, Glob, Write, Edit, Bash", "sonnet"),
}
COMMANDS = ("bug", "build", "gate", "playtest", "verify-template")
GAME = "templates/godot-game/"  # what every new game begins as
LAYER = GAME + "Assets/Game/"  # what a player sees: the picture, F3, F4, F9 and the line that begins with `tuning:`

# What the other parts of the studio bring.
OTHERS = ("CONTROLS.md", "PLAYBOOK.md", "docs/layout.md", "dashboard/server.py", "hooks/shell_guard.py", "hooks/budget_guard.py", "tools/worktree.py", "tools/new_game.py",
          "tools/request.py", "tools/experiment.py", "tools/game_map.py", "tools/studio_view.py", LAYER + "TuningSource.cs", GAME + "Assets/Editor/README.md", GAME + ".gitignore",
          "catalog/game-map.json", ".claude/settings.json", ".claude/skills/walk-the-map/SKILL.md",
          ".claude/commands/new-game.md", ".claude/commands/request.md", ".claude/commands/experiment.md", ".claude/commands/map.md")
WHOLE = all((REPO / name).exists() for name in OTHERS)


def read(name):
    return (REPO / name).read_text(encoding="utf-8")


TEXTS = {name: read(f".claude/agents/{name}.md") for name in AGENTS}
TEXTS.update({"/" + name: read(f".claude/commands/{name}.md") for name in COMMANDS})
TEXTS["CLAUDE.md"] = read("CLAUDE.md")

# ------------------------------------------------------------ what stands in code font
SAMPLE = {"game": "games/pong", "game-dir": "games/pong", "copy": "games/.worktrees/pong-T-0001/games/pong",
          "slug": "pong", "branch": "main", "gate": "slice", "part id": "core-loop", "kind": "code", "script.gd": "Assets/Editor/x.gd"}
TOOL = re.compile(r"(python )?(?:tools/)?([a-z_]+)\.py(?: (.*))?")


def filled(text):
    """The text with a value in the place of every <...> and every ####."""
    return re.sub(r"<([^<>]+)>", lambda m: m[1] if "|" in m[1] else SAMPLE.get(m[1], "x"), text.replace("-####", "-0001"))


def code(text):
    """What a text says in code font: the lines of its blocks, and everything between two backquotes."""
    blocks = re.findall(r"```\w*\n(.*?)```", text, re.S)
    rest = re.sub(r"```\w*\n.*?```", "", text, flags=re.S)
    return [line.strip() for block in blocks for line in block.splitlines() if line.strip()] + re.findall(r"`([^`\n]+)`", rest)


SPANS = {}  # each of these pieces, and the texts it stands in
for _name, _text in TEXTS.items():
    for _span in code(_text):
        SPANS.setdefault(_span, []).append(_name)

# ------------------------------------------------------------ what is not the studio's own
ELSEWHERE = {
    "sed -i", "cat >", "cd <copy>", "true",  # the shell
    "git diff <branch>...ticket/<slug>-T-####", "git log <branch>..ticket/<slug>-T-####", "git branch --show-current", "-C", "-C <game>", "cd",
    'git clone -q . "<temp>/studio"', "git fetch", "git pull --autostash", "git switch -m <branch>", "git status --short",
    "git add <game>/docs/gates <game>/game-map.json log/events.jsonl", 'git commit -m "<slug>, <gate> gate: <decision>"',
    "git add log/events.jsonl", 'git commit -m "<slug>: notes from playing"',
    "git add <game>/tickets/T-####.md <game>/bugs/<bundle-id> log/events.jsonl", 'git commit -m "<slug>: ticket for the bug <bundle-id>"',
    "CLAUDE_CODE_REMOTE",  # Claude Code sets it in a session in the cloud
    "<temp>/studio",  # /verify-template makes it, and throws it away
    "extends SceneTree", "static readonly", "StringName", "NodePath", 'GetNode("Score")', 'Input.IsActionPressed("jump")',  # Godot and C#
    "System.Random",
    "AGENTS.md", ".mcp.json",  # other files that agents read as their instructions. No game has one
}
EXPERIMENT, RECORDS = "tools/experiment.py", "tools/experiment_schema.py"
# What a tool or the game says: who says it, and the pieces of it that stand there word for word.
MESSAGES = {
    "BLOCKED [C27] ...": (EXPERIMENT, "BLOCKED [C27]"),
    "E-0001: applied a (T-0003)": (EXPERIMENT, ": applied "),
    "E-0001 cannot be abandoned: <problem>; correct that in experiments/E-0001.json first": (EXPERIMENT, " cannot be abandoned: ", "; correct that in ", " first"),
    "STOP E-0001.json is not valid JSON": (EXPERIMENT, " is not valid JSON"),
    "STOP E-0006 must be fixed or abandoned before a new experiment can be opened: ...": (EXPERIMENT, " must be fixed or abandoned before a new experiment can be opened"),
    "Play it:": (EXPERIMENT, "Play it:"),
    "cannot be read (...)": (EXPERIMENT, "cannot be read ("),
    "could not be moved to blocked": (EXPERIMENT, "could not be moved to blocked"),
    "created T-#### again (T-#### was missing)": (EXPERIMENT, "created ", " again (", " was missing)"),
    "does not name E-0002 as its experiment_ref": (EXPERIMENT, "does not name ", " as its experiment_ref"),
    "fix the other experiment records first": (EXPERIMENT, "fix the other experiment records first"),
    "is done and stays there": (EXPERIMENT, " and stays there"),
    "is missing": (EXPERIMENT, "is missing"),
    "the game's values changed after it was opened": (EXPERIMENT, "the game's values changed after it was opened"),
    "paddle_speed is 900 (was 1200)": (RECORDS, " (was "),
    "tuning.json holds E-0001's pick, but E-0001 is not noted as applied": (RECORDS, "tuning.json holds ", "'s pick, but ", " is not noted as applied"),
    "PROBLEM T-0002: is done, but E-0002 was never applied; ...": (RECORDS, "is done, but ", " was never applied; "),
    "PROBLEM T-0002: names E-0002, which was abandoned; move it to blocked": (RECORDS, ", which was abandoned; move it to blocked"),
    "PROBLEM T-0002: stage 'Doing' is not one of: backlog, ready, building, review, qa, done, blocked": (RECORDS, " is not one of: "),
    "RESULT: PASS": ("tools/checks.py", "RESULT: PASS"),
    "RESULT: INCOMPLETE": ("tools/checks.py", "RESULT: INCOMPLETE"),
    "no entry in expected.json": ("tools/checks.py", "no entry in expected.json"),
    "sample.json: hash ... != expected ...": ("tools/checks.py", ": hash ", " != expected "),
    "godot 4.8.0: 15/15 boot tests": ("tools/checks.py", "godot ", ": ", " boot tests"),
    "30 of 30 sound": ("tools/godot_run.py", " of ", " sound"),
    "as opening the editor does it": ("tools/godot_run.py", "as opening the editor does it"),
    ", 0 programs of tests failed": ("tests/side_by_side.py", " programs of tests failed"),
    "STILL TO DO": ("tools/new_game.py", "STILL TO DO"),
    "invalid --data JSON": ("tools/studio_events.py", "invalid --data JSON"),
    "done for this stage": ("tools/map_schema.py", "done for this stage"),
    "tuning:  (defaults)": (LAYER, "tuning: ", " (defaults)"),
    "tuning:  {...}": (LAYER, "tuning: "),
    "tuning: E-0001/a {...}": (LAYER, "tuning: "),
    "tuning: NOT E-0001/a (not playing): <reason>": (LAYER, "tuning: NOT ", " (not playing): "),
    "tuning: this game's tuning file cannot be used (not playing): ...": (LAYER, "tuning: this game's tuning file cannot be used (not playing): "),
    "variant E-0001/a": (LAYER, "variant "),
    "THIS IS NOT THE VARIANT": (LAYER, "THIS IS NOT THE VARIANT"),
    "This game's tuning file cannot be used": (LAYER, "This game's tuning file cannot be used"),
}
# Files and folders that are not there until somebody makes them: who does, and the piece of the code that shows it.
MADE = {
    "tickets": ("tools/ticket.py", '"tickets"'),
    "requests": ("tools/request.py", '"requests"'),
    "experiments": ("tools/experiment.py", '"experiments"'),
    "game-map.json": ("tools/map_schema.py", '"game-map.json"'),
    **{name: ("tools/experiment.py", '"tuning.json"') for name in ("tuning.json", "Assets/tuning.json")},
    ".studio": ("tools/factory_common.py", '".studio"'),
    ".studio/play": ("tools/experiment.py", '".studio" / "play"'),
    "log": ("tools/factory_common.py", '"events.jsonl"'),
    ".godot": ("tools/godot_run.py", '".godot"'),
    "bugs": (LAYER, '"tape.json"'),
    **{name: (LAYER, f'"{name}"') for name in ("tape.json", "meta.json", "state.json", "log.txt", "screenshot.png")},
    "docs/gates": ("tools/studio_view.py", '"gates"'),
    "docs/critique-x.md": (".claude/agents/designer.md", "docs/critique-<topic>.md"),  # only people read it
    "tests/tapes/x.json": (".claude/agents/qa.md", "as `tests/tapes/<id>.json`"),
    "games/pong": ("tools/new_game.py", '"games"'),
    "games/.worktrees": ("tools/worktree.py", '".worktrees"'),
}
# Headings that these texts name in quotes, and the file each one stands in.
SECTIONS = {
    "Applying an experiment's pick": ".claude/agents/qa.md",
    "Before the builder": ".claude/agents/qa.md",
    "After the builder": ".claude/agents/qa.md",
    "In the cloud": ".claude/commands/playtest.md",
    "Game map: the parts for this stage": "templates/docs/gate-brief.md",
    "Faults of Godot 4.8.0 and how we stay clear of them": "docs/engine-seams.md",
    "How to turn a control on": "CONTROLS.md",
    "Asking which parts the game needs": ".claude/skills/walk-the-map/SKILL.md",
    "Marking a part done": ".claude/skills/walk-the-map/SKILL.md",
}
# Options that these texts name without their tool.
OPTIONS = {"--godot": "checks", "--allow-skips": "checks", "--as": "factory_common", "--data": "studio_events", "--part": "ticket",
           "--request-ref": "ticket", "--without-godot": "worktree"}
# Words that come with a file of another part.
COMES_WITH = {"stateHash": LAYER, "gitCommit": LAYER, "tick": LAYER, "play-file": "tools/experiment.py", "shortlist": "tools/experiment.py",
              "incomplete": "tools/studio_events.py",
              "refresh-facts": "tools/request.py", "walk-the-map": ".claude/skills/walk-the-map/SKILL.md"}


class Words(Base):
    maxDiff = None

    def missing(self, what):
        """Something of another part is not here: skip, by name. In the whole studio that is a fault."""
        if WHOLE:
            self.fail(f"{what} is not here")
        self.skipTest(f"{what} is not here yet")

    def text_of(self, name):
        if name == LAYER:
            self.text_of(LAYER + "TuningSource.cs")  # all of it comes at once
            return "\n".join(p.read_text(encoding="utf-8") for p in sorted((REPO / LAYER).glob("*.cs")))
        if not (REPO / name).is_file():
            self.missing(name)
        return read(name)

    def text_with(self, name, piece):
        """The text of a file that another part is about to change, once this piece is in it."""
        said = self.text_of(name)
        if piece not in said:
            self.missing(f"`{piece}` in {name}")
        return said


# ------------------------------------------------------------ command lines
class _Read(BaseException):
    """The tool has read its command line. Raised before it does anything."""


def ask(tool, words):
    """(what the parser of tools/<tool>.py makes of these words, or None; what it said). Nothing is carried out."""
    real, said = argparse.ArgumentParser.parse_args, io.StringIO()

    def parse_args(self, args=None, namespace=None):
        raise _Read(real(self, args, namespace))

    script = str(REPO / "tools" / (tool + ".py"))
    with mock.patch.object(argparse.ArgumentParser, "parse_args", parse_args), mock.patch.object(sys, "argv", [script, *words]), \
            mock.patch.object(sys, "path", list(sys.path)), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        try:
            runpy.run_path(script, run_name="__main__")
        except _Read as e:
            return e.args[0], said.getvalue()
        except SystemExit:
            return None, said.getvalue()
    raise AssertionError(f"tools/{tool}.py did something without reading its command line")


def tool_lines():
    """{tool: [(the words behind its name, whether that is a whole command line, as it is written)]}"""
    found = {}
    for span in SPANS:
        m = TOOL.fullmatch(span)
        if m:
            words = shlex.split(filled(m[3] or ""))
            whole = bool(m[1]) and (len(words) > 1 or "<" in span)  # else a tool and one of its commands, by name
            found.setdefault(m[2], []).append((words, whole, span))
    return found


class CommandLineTests(Words):
    def test_every_tool_takes_the_lines_it_is_named_with(self):
        for tool, lines in sorted(tool_lines().items()):
            with self.subTest(tool):
                self.text_of(f"tools/{tool}.py")
                if tool == "godot_run" and ask(tool, ["edit", "--help"])[1].find("usage: godot_run.py edit") < 0:
                    self.missing("`edit` of tools/godot_run.py")  # it comes with `sync` and with `play --tuning`
                wrong = []
                for words, whole, span in lines:
                    read_as, said = ask(tool, words if whole else words[:1] + ["--help"])
                    if read_as is None if whole else not all(w in said for w in ["usage:", *words[1:]]):
                        wrong.append(f"{span}   in {', '.join(SPANS[span])}: {' '.join(said.split())[-160:]}")
                self.assertEqual(wrong, [], "\n".join(wrong))

    def test_every_option_named_alone_is_an_option_of_its_tool(self):
        for span in SPANS:
            if span.startswith("--"):
                with self.subTest(span):
                    self.assertIn(span.split()[0], OPTIONS)
                    self.assertIn(f'"{span.split()[0]}"', self.text_of(f"tools/{OPTIONS[span.split()[0]]}.py"))

    def test_every_other_program_is_there(self):
        """The page, all tests at once, one file of tests, and what the test program of a game is asked for."""
        named = set(re.findall(r"python ((?!tools/)\w+/\w+\.py)", "\n".join(SPANS)))
        named.update("tests/" + name for name in re.findall(r'-p "(\w+\.py)"', "\n".join(SPANS)))
        self.assertGreater(len(named), 2)
        for name in sorted(named):
            with self.subTest(name):
                self.text_of(name)
        asked = set(re.findall(r"dotnet run --project <\w+>/SimTests -- (--\w+)=<", "\n".join(SPANS)))
        self.assertTrue(asked)
        for option in asked:
            self.assertIn(f'"{option}"', self.text_of(GAME + "SimTests/Program.cs"))

    def test_the_lines_that_write_the_log_write_it(self):
        """They are carried out here, into the log of this test: what is wrong with a gate or with --data shows no earlier."""
        lines = [(words, span) for words, whole, span in tool_lines()["studio_events"] if whole and words[0] == "emit"]
        self.assertGreater(len(lines), 8)
        for words, span in lines:
            with self.subTest(span):
                said = io.StringIO()
                with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                    self.assertEqual(studio_events._cli([w.replace("approve|reject|kill", "approve") for w in words]), 0, said.getvalue())
                event = json.loads(said.getvalue())
                self.assertIn(event["actor"], protect_tests.KNOWN_ROLES)
                self.assertIn(event["type"], ("note", "check.run", "bug.reported", "bug.reproduced", "bug.fixed", "gate.requested", "gate.decided"))

    def test_the_person_is_the_actor_of_what_the_person_says(self):
        """A gate, a bug report and notes from playing are the person's; in the conversation the line itself has to say so."""
        for words, _, span in tool_lines()["studio_events"]:
            if "gate.decided" in words or "bug.reported" in words or "playtest notes" in span:
                self.assertEqual(words[words.index("--actor") + 1], "human", span)

    def test_stages_and_kinds_are_the_ones_tickets_have(self):
        for words, whole, span in tool_lines()["ticket"]:
            if whole and words[0] == "move":
                self.assertIn(words[-1], ticket.STAGES, span)
        for name in ("kind: playtest", "kind: tuning"):
            self.assertIn(name, SPANS)
            self.assertIn(name.split()[1], ticket.KINDS)


class WayTests(Words):
    """The way of a ticket, with the lines that the texts give to each agent, in a studio of its own with the real tools and git.

    Only the checks are a stand-in, which lets everything pass.
    """
    WAY = (
        ("tech-lead", "python tools/ticket.py move --project-dir <game> T-0001 ready"),
        ("/build", "python tools/worktree.py create --project-dir <game> T-0001"),
        ("/build", "python tools/ticket.py move --project-dir <game> T-0001 building"),
        ("qa", 'python tools/worktree.py save --project-dir <game> T-#### -m "T-####: tests that fail"'),
        ("builder", "python tools/ticket.py move --project-dir <game> T-#### building"),
        ("builder", 'python tools/worktree.py save --project-dir <game> T-#### -m "<what changed>"'),
        ("builder", "python tools/ticket.py move --project-dir <game> T-#### review"),
        ("/build", "git branch --show-current"),
        ("reviewer", "git log <branch>..ticket/<slug>-T-####"),
        ("reviewer", "git diff <branch>...ticket/<slug>-T-####"),
        ("qa", "python tools/ticket.py move --project-dir <game> T-#### qa"),
        ("qa", "python tools/worktree.py verify --project-dir <game> T-####"),
        ("/build", "python tools/worktree.py land --project-dir <game> T-0001"),
    )

    def git(self, *words):
        ran = subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", *words], cwd=self.root, env=self.env, capture_output=True, text=True)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        return ran.stdout

    def test_the_lines_bring_a_ticket_from_ready_to_done(self):
        self.text_of("tools/worktree.py")
        for folder in ("tools", "hooks"):
            shutil.copytree(REPO / folder, self.root / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / "tools" / "checks.py").write_text('print("RESULT: PASS")\n', encoding="utf-8")
        (self.root / ".gitignore").write_text(".worktrees/\n__pycache__/\n.studio/\n", encoding="utf-8")
        game, copy = self.root / SAMPLE["game"], self.root / SAMPLE["copy"]
        for folder in ("tickets", "tests", "Assets/Sim"):
            (game / folder).mkdir(parents=True)
            (game / folder / "kept.txt").write_text("", encoding="utf-8")
        (game / "game.json").write_text('{"slug": "pong"}', encoding="utf-8")
        said = "## Acceptance criteria\nIt says so.\n\n## Out of scope\nThe rest.\n\n## Evidence\n"
        (game / "tickets" / "T-0001.md").write_text(f"---\nid: T-0001\ntitle: x\nstage: backlog\nkind: code\n---\n\n{said}", encoding="utf-8")
        self.git("init", "-q", "-b", "main")
        self.env = {name: value for name, value in self.env.items() if name not in ("CLAUDECODE", "STUDIO_EVENTS")}  # as when the person works alone
        self.env.update(GODOT_BIN=sys.executable, **{f"GIT_{who}_{what}": "x" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")})
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        bundle = game / "bugs" / "20261225T101500Z" / "log.txt"
        bundle.parent.mkdir(parents=True)
        bundle.write_text("", encoding="utf-8")
        for text, line in self.WAY:
            self.assertIn(text, SPANS.get(line, ()), line)
            if "worktree.py create" in line:
                ran = subprocess.run([sys.executable, *shlex.split(filled(line))[1:]], cwd=self.root, env=self.env, capture_output=True, text=True)
                self.assertIn(bundle.name, ran.stdout + ran.stderr, "/bug and /build say that nothing gets a copy while a bundle is not committed")
                self.git("add", "-A")
                self.git("commit", "-q", "-m", "x")
            if "tests that fail" in line:
                (copy / "tests" / "new.txt").write_text("a test\n", encoding="utf-8")
            if "<what changed>" in line:
                (copy / "Assets" / "Sim" / "new.txt").write_text("code\n", encoding="utf-8")
                with open(copy / "tickets" / "T-0001.md", "a", encoding="utf-8") as ticket_in_the_copy:
                    ticket_in_the_copy.write("RESULT: PASS\n")
            program, tool, *words = shlex.split(filled(line))
            if program == "git":
                self.assertIn({"branch": "main", "log": "T-0001: tests that fail", "diff": "Assets/Sim/new.txt"}[tool], self.git(tool, *words), line)
                continue
            who = [] if text.startswith("/") else ["--as", text if text == "tech-lead" else text + "/T-0001"]  # what the hook puts there
            ran = subprocess.run([sys.executable, tool, *who, *words], cwd=self.root, env=self.env, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(ran.returncode, 0, f"{text}: {line}\n{ran.stdout}{ran.stderr}")
        self.assertFalse(copy.exists(), "/build says that the landing removes the copy")
        self.assertEqual(self.git("status", "--short"), "", "/build says that the landing commits the ticket and the log")
        landed = (game / "tickets" / "T-0001.md").read_text(encoding="utf-8")
        self.assertIn("\nstage: done\n", landed)
        self.assertIn("RESULT: PASS", landed)
        self.assertTrue((game / "tests" / "new.txt").is_file() and (game / "Assets" / "Sim" / "new.txt").is_file())

    def test_each_commit_takes_exactly_what_belongs_to_it(self):
        """The two lines with which /gate, /playtest and /bug save what was decided. What somebody else has changed meanwhile stays out."""
        belongs = {"/gate": ("docs/gates/slice-brief.md", "game-map.json"), "/playtest": (), "/bug": ("tickets/T-0001.md", "bugs/x/tape.json")}
        self.git("init", "-q", "-b", "main")
        other = "games/pong/tickets/T-0002.md"
        for text, files in belongs.items():
            for name in ("log/events.jsonl", other, *("games/pong/" + name for name in files)):
                (self.root / name).parent.mkdir(parents=True, exist_ok=True)
                with open(self.root / name, "a", encoding="utf-8") as written:
                    written.write(text + "\n")
            lines = [shlex.split(filled(line))[1:] for line in code(TEXTS[text]) if line.startswith(("git add ", "git commit "))]
            with self.subTest(text):
                self.assertEqual([words[0] for words in lines], ["add", "commit"])
                for words in lines:
                    self.git(*words)
                in_it = self.git("show", "--name-only", "--format=").split()
                self.assertEqual(sorted(in_it), sorted(["log/events.jsonl", *("games/pong/" + name for name in files)]))

    def test_who_may_do_what_on_that_way(self):
        """The builder does not grade, and a yes that comes from the conversation is the person's: so /build never runs `verify` itself."""
        self.text_of("tools/worktree.py")
        import worktree
        self.assertEqual(set(worktree.MAY_HAVE_A_COPY), {"ready", "building", "review", "qa"})  # the stages that /build takes up by itself
        self.assertIn("qa", worktree.MAY_LAND)
        self.assertEqual({"qa", "human", "builder"} & set(worktree.JUDGES), {"qa", "human"})

    def test_the_builder_moves_its_ticket_where_its_file_says(self):
        self.text_with("tools/ticket.py", "BUILDER_STAGES")
        moved = {words[-1] for words, whole, span in tool_lines()["ticket"] if whole and words[0] == "move" and "builder" in SPANS[span]}
        self.assertEqual(moved, set(ticket.BUILDER_STAGES))


# ------------------------------------------------------------ names
class NameTests(Words):
    def test_the_six_agents_are_who_they_say_they_are(self):
        self.assertEqual(sorted(p.stem for p in (REPO / ".claude" / "agents").glob("*.md")), sorted(AGENTS))
        for name, (tools, model) in AGENTS.items():
            with self.subTest(name):
                head = TEXTS[name].split("---\n")[1].splitlines()
                self.assertEqual([line.split(": ")[0] for line in head], ["name", "description", "tools", "model"])
                self.assertEqual((head[0], head[2], head[3]), (f"name: {name}", f"tools: {tools}", f"model: {model}"))
                self.assertEqual(head[1].count(": "), 1, "a second colon in the line is not YAML: Claude Code would not find the agent")
                self.assertIn(name, protect_tests.KNOWN_ROLES)

    def test_the_commands_say_what_they_are_for(self):
        for name in COMMANDS:
            with self.subTest(name):
                head = TEXTS["/" + name].split("---\n")[1].splitlines()
                self.assertRegex(head[0], r"^description: [^:]+ \((C\d+, )*C\d+; P\d(, P\d)*\)$")
                self.assertEqual("$ARGUMENTS" in TEXTS["/" + name], any(line.startswith("argument-hint: ") for line in head))

    def test_every_agent_named_exists(self):
        named = set()
        for text in TEXTS.values():
            named.update(re.findall(r"`([a-z-]+)` (?:sub)?agent", text), re.findall(r"agent `([a-z-]+)`", text))
        self.assertGreater(len(named), 4)
        self.assertLessEqual(named, set(AGENTS))

    def test_every_command_named_exists(self):
        for name in sorted({m[1] for m in map(re.compile(r"/([a-z-]+)(?: .*)?").fullmatch, SPANS) if m}):
            with self.subTest(name):
                self.text_of(f".claude/commands/{name}.md")

    def test_every_control_and_principle_named_exists(self):
        for letter, name in (("P", "PRINCIPLES.md"), ("C", "CONTROLS.md")):
            with self.subTest(name):
                there = set(re.findall(rf"\b{letter}\d+\b", self.text_of(name)))
                for text, said in TEXTS.items():
                    self.assertLessEqual(set(re.findall(rf"\b{letter}\d+\b", said)), there, text)

    def test_a_control_called_off_is_off(self):
        table = self.text_of("CONTROLS.md")
        off = {number for text in TEXTS.values() for number in re.findall(r"\b(C\d+)[^,.()]* \(off\)", text)}
        self.assertTrue(off)
        for number in sorted(off):
            self.assertRegex(table, rf"(?m)^\| {number} \|.*\| off \|")


# ------------------------------------------------------------ files, messages, words
class TruthTests(Words):
    def kind(self, span):
        """What a piece of code font is, or None when nothing here can tell."""
        if span in ELSEWHERE:
            return "elsewhere"
        if span in MESSAGES:
            return "message"
        if TOOL.fullmatch(span) or span.startswith(("python ", "dotnet run ", "--", "-p ")):
            return "command"
        if re.fullmatch(r"/[a-z-]+( .*)?|<game-dir> experiment E-0001 a|\"playtest notes .*", span) or re.fullmatch(r"<[a-z-]+>", span):
            return "ours"  # how a command of this studio is called, and the names that the texts give to folders
        if re.fullmatch(r"POST /api/[a-z]+", span):
            return "route"
        if " " in span:
            return "words" if re.fullmatch(r"kind: \w+", span) else None
        return "path" if "/" in span or re.search(r"\.(md|json|jsonl|cs|gd|cfg|config|txt|png|godot|csproj|user|props|targets|rsp|tscn|scn|tres|res|import|uid)$", span) \
            else "word"

    def of(self, *kinds):
        return sorted(span for span in SPANS if self.kind(span) in kinds)

    def test_everything_in_code_font_is_of_a_kind_that_is_checked(self):
        self.assertEqual({span: SPANS[span] for span in SPANS if self.kind(span) is None}, {})
        for text, said in TEXTS.items():
            odd = [line[:80] for line in said.splitlines() if line.count("`") % 2 and not line.lstrip().startswith("```")]
            self.assertEqual(odd, [], f"{text}: a backquote without its partner")

    def test_what_is_named_here_is_still_said(self):
        self.assertEqual(sorted(set(MESSAGES) - set(SPANS)), [])
        self.assertEqual(sorted(ELSEWHERE - set(SPANS)), [])

    def test_every_message_is_one_that_its_tool_prints(self):
        for source in sorted({source for source, *_ in MESSAGES.values()}):
            with self.subTest(source):
                said = self.text_of(source)
                pieces = [(quote, piece) for quote, (where, *pieces) in MESSAGES.items() if where == source for piece in pieces]
                self.assertEqual([(quote, piece) for quote, piece in pieces if piece not in quote or piece not in said], [])

    def test_every_heading_named_is_there(self):
        everything = "\n".join(TEXTS.values())
        for heading, name in SECTIONS.items():
            with self.subTest(heading):
                self.assertIn(f'"{heading}"', everything)
                self.assertRegex(self.text_of(name), rf"(?m)^#+ {re.escape(heading)}")

    def test_every_file_named_is_there_or_has_a_maker(self):
        for span in self.of("path"):
            with self.subTest(span):
                name = re.sub(r"^(games/\.worktrees/pong-T-0001/)?games/pong/(?=.)", "", filled(span)).rstrip("/")
                folders = name.split("/")
                made = next((MADE[key] for n in range(len(folders), 0, -1) if (key := "/".join(folders[:n])) in MADE), None)
                if made:
                    self.assertIn(made[1], self.text_of(made[0]))
                elif "*" in name or span in (".uid", ".import") or name in protect_tests.BUILD_FILES + protect_tests.GODOT_FILES:
                    continue  # what may not be written, or by whom: GuardTests
                elif not any((REPO / folder / name).exists() for folder in ("", GAME, "templates")):
                    self.assertTrue(any(f"{other}/".startswith((f"{name}/", f"{GAME}{name}/")) for other in OTHERS), f"nobody makes {name}")
                    self.missing(name)

    def in_code(self, word):
        """Whether the word stands, as a word, in the studio's code or in the game that games begin as."""
        if not hasattr(TruthTests, "sources"):
            files = [p for folder in ("tools", "hooks", "catalog", "templates", "dashboard") if (REPO / folder).is_dir()
                     for p in sorted((REPO / folder).rglob("*")) if p.suffix in (".py", ".cs", ".gd", ".json", ".md", ".godot", ".html", ".csproj")]
            TruthTests.sources = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in files + [REPO / "studio.json"])
        return re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", TruthTests.sources) is not None

    def test_every_word_in_code_font_is_one_the_code_knows(self):
        written = {words[words.index("--type") + 1] for words, _, _ in tool_lines()["studio_events"] if "--type" in words}  # by these texts
        for span in self.of("word", "words"):
            with self.subTest(span):
                word = filled(span).rstrip(":").split("=")[0].split(": ")[-1].removeprefix("data.")
                if span in COMES_WITH:
                    self.text_with(COMES_WITH[span], word)
                else:
                    self.assertTrue(self.in_code(word) or word in written, f"no code knows {word}, said in {', '.join(SPANS[span])}")

    def test_godot_starts_only_when_the_other_tests_pass(self):
        """qa.md says in which order to write the tests, because nobody sees a boot test fail while a test of the rules is red."""
        c8 = self.text_of("tools/checks.py").split("def check_c8(")[1].split("\ndef ")[0]
        self.assertLess(c8.index("unit tests failed: "), c8.index("godot_tier("))
        self.assertIn("C8 starts Godot only when the tests in `SimTests/` pass", TEXTS["qa"])

    def test_git_shows_a_bug_bundle(self):
        """/bug commits the bundle with its ticket. If git left it out, that sentence would have to go."""
        self.text_of(GAME + ".gitignore")
        for name in ("tape.json", "log.txt", "screenshot.png"):
            asked = subprocess.run(["git", "check-ignore", f"{GAME}bugs/20261225T101500Z/{name}"], cwd=REPO, capture_output=True, text=True)
            self.assertEqual(asked.returncode, 1, asked.stdout + asked.stderr)

    def test_the_two_routes_of_the_person_are_routes_of_the_page(self):
        page = self.text_of("dashboard/server.py")
        for span in self.of("route"):
            self.assertIn(span.split()[1], page)


# ------------------------------------------------------------ what the hooks say to it
class GuardTests(Words):
    def setUp(self):
        super().setUp()
        self.copy = self.root / SAMPLE["copy"]
        self.copy.mkdir(parents=True)
        (self.copy / "game.json").write_text('{"slug": "pong"}', encoding="utf-8")

    def protected(self, name, role="builder"):
        """The control that stops this role from writing a file of the game, in the ticket's copy, or None."""
        found = protect_tests.decide(str(self.copy / name), role, str(self.copy), role == "builder")
        return found and found[0]

    def bullets(self, text, begins):
        found = [line for line in TEXTS[text].splitlines() if line.startswith(begins)]
        self.assertTrue(found, begins)
        return found

    def files(self, line):
        """The files and folders a line names, each as a file that could be written."""
        for span in re.findall(r"`([^`]+)`", line):
            if not TOOL.fullmatch(span) and not span.startswith("python ") and re.search(r"[/.*]", span) and "(" not in span:
                yield span, filled(span).replace("**/", "a/").replace("*", "x") + ("x" if span.endswith("/") else "")

    def test_the_builder_may_write_what_its_file_says(self):
        for line in self.bullets("builder", "- `Assets/Sim/**/*.cs`"):
            for span, name in self.files(line):
                with self.subTest(span):
                    self.assertIsNone(self.protected(name.removeprefix(SAMPLE["copy"] + "/")))
        self.assertIsNone(self.protected("Assets/Editor/change.gd"))
        self.assertIsNone(self.protected("Assets/ball.png"))

    def test_the_hook_stops_the_builder_where_its_file_says_never(self):
        never, by_hand = self.bullets("builder", "- Never")
        for span, name in [*self.files(never), *self.files(by_hand)]:
            if span.startswith((".uid", ".import", "Assets/Editor/")):
                continue  # named there as what Godot makes, and as the way to do it
            with self.subTest(span):
                if span in ("*.csproj.user", "CLAUDE.md", "AGENTS.md", ".mcp.json", ".git") and not hasattr(protect_tests, "CLAUDE_FILES"):
                    self.missing("the hook that stops the builder there")
                ours = span.rstrip("/") in protect_tests.GUARD_DIRS  # the studio's own folder, not one of the game's
                at = str(REPO / name) if ours else name
                self.assertIsNotNone(self.protected(at), f"the hook lets the builder write {name}")
                if line_says := re.search(rf"`{re.escape(span)}`[^`]*? \((C\d+)", never):
                    self.assertEqual(self.protected(at), line_says[1])
        for folder in protect_tests.GUARD_DIRS:
            self.assertIn(f"`{folder}/`", never)

    def test_godots_own_files_are_the_same_everywhere(self):
        """The list in CLAUDE.md, the one in the builder's file and the one in the hook; and the hook stops everybody."""
        own = {"*" + suffix for suffix in protect_tests.GODOT_SUFFIXES} | set(protect_tests.GODOT_FILES)
        own.discard("project.binary")  # the hook stops it too, but no game here has one
        for text in ("CLAUDE.md", "builder"):
            said = next(line for line in TEXTS[text].splitlines() if "`*.scn`" in line)
            self.assertEqual({s for s in re.findall(r"`([^`]+)`", said) if s in own}, own, text)
        for name in own:
            for role in ("human", *AGENTS):
                self.assertEqual(self.protected(name.replace("*", "Assets/x"), role), "C24", (name, role))

    def through_the_shell_guard(self, command, name, shell):
        """(exit code, the command as it is run then) of the shell guard, for an agent of this name or for the conversation."""
        import shell_guard
        payload = {"hook_event_name": "PreToolUse", "tool_name": shell, "tool_input": {"command": command}, "cwd": str(REPO), "session_id": "s-1"}
        if name in AGENTS:
            payload.update(agent_id="a-1", agent_type=name)
        given, said = io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode("utf-8"))), io.StringIO()
        with mock.patch.object(sys, "stdin", given), contextlib.redirect_stdout(said), contextlib.redirect_stderr(io.StringIO()):
            code = shell_guard.main()
        return code, json.loads(said.getvalue())["hookSpecificOutput"]["updatedInput"]["command"] if said.getvalue() else command

    def test_the_shell_guard_lets_everybody_run_their_own_lines(self):
        self.text_of("hooks/shell_guard.py")
        stopped = set()
        for line, name in sorted({(line, name) for line, names in SPANS.items() for name in names if re.match(r"python tools/|git |dotnet ", line)}):
            for shell in ("Bash", "PowerShell"):
                with self.subTest(line=line, name=name, shell=shell):
                    code, run = self.through_the_shell_guard(filled(line), name, shell)
                    if code:
                        stopped.add((name, re.search(r"--type (\S+)|$", line)[1]))
                    elif name in AGENTS and line.startswith("python tools/"):
                        self.assertRegex(run, rf"^python tools/[a-z_]+\.py --as {name}(/T-\d{{4}})?( |$)")
                    else:
                        self.assertEqual(run, filled(line))
        self.assertEqual(stopped, {("producer", "gate.decided")})  # its file says so: /gate runs that line, after the person's answer

    def test_nobody_is_asked_about_the_tools_that_these_texts_start(self):
        """/build promises to run from beginning to end without a question, so the settings have to let these lines through.

        What only reads git is let through by Claude Code itself, but not with -C or behind a cd (tests/test_n_settings.py says what was seen).
        """
        self.assertEqual([line for line in SPANS if re.match(r"git -C|cd .*[;&]", line)], [])
        allowed = json.loads(self.text_of(".claude/settings.json"))["permissions"]["allow"]
        for shell in ("Bash", "PowerShell"):
            rules = [rule[len(shell) + 1:-1] for rule in allowed if rule.startswith(shell + "(")]
            asked = [line for line in SPANS if re.match(r"python (tools/|-m unittest )|dotnet ", line)
                     and not any(re.fullmatch(re.escape(rule).replace(r"\*", ".*"), filled(line) + " ") for rule in rules)]
            self.assertEqual(asked, [], shell)

    def test_two_lines_of_the_builder_still_work_when_its_budget_is_used_up(self):
        said = next(line for line in TEXTS["builder"].splitlines() if "C14 (" in line)
        self.assertIn("nothing else in the call", said)
        self.text_of("hooks/budget_guard.py")
        import budget_guard
        last = {"python tools/ticket.py move --project-dir <game> T-#### blocked", 'python tools/worktree.py save --project-dir <game> T-#### -m "<what changed>"'}
        lines = {line for line, names in SPANS.items() if "builder" in names and line.startswith("python tools/")}
        self.assertLess(last, lines)
        for shell in ("Bash", "PowerShell"):
            through = {line for line in lines if budget_guard.only_ends_the_work(
                {"tool_name": shell, "cwd": str(REPO), "tool_input": {"command": filled(line)}}, "T-0001")}
            self.assertEqual(through, last, shell)

    def test_no_agent_writes_by_hand_what_the_person_has_decided(self):
        decided = ("requests/R-0001.json", "experiments/E-0001.json", "Assets/tuning.json", "game-map.json")
        if self.protected(decided[0], "qa") is None:
            self.missing("the rule of the file guard that stops every agent there")
        for name in decided:
            for role in AGENTS:
                self.assertIsNotNone(self.protected(name, role), (name, role))
        for name in decided[:2]:  # the conversation writes a draft, and mends a broken record on the person's word
            self.assertIsNone(self.protected(name, "human"), name)

    def test_the_tools_too_stop_an_agent_that_records_a_decision(self):
        self.text_with("tools/studio_events.py", "not_the_person(")
        words = next(words for words, _, _ in tool_lines()["studio_events"] if "gate.decided" in words)
        said = io.StringIO()
        with mock.patch.dict(os.environ, STUDIO_ROLE="producer"), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            self.assertEqual(studio_events._cli([w.replace("approve|reject|kill", "approve") for w in words]), 1, said.getvalue())
        self.assertIn("C19", said.getvalue())
        self.assertEqual([event for event in self.log() if event["type"] == "gate.decided"], [])
        for name in ("tools/request.py", "tools/experiment.py", "tools/game_map.py"):
            with self.subTest(name):
                self.text_with(name, "not_the_person(")

    def test_qa_may_write_its_tests_and_the_builder_may_not(self):
        for name in ("tests/tapes/bug.json", "tests/expected.json", "SimTests/Tests.cs", "Assets/Tests/BootTest.cs"):
            self.assertEqual((self.protected(name, "qa"), self.protected(name)), (None, "C5"), name)
        for name, role in (("docs/spec.md", "tech-lead"), ("tickets/T-0001.md", "tech-lead"), ("docs/critique-loop.md", "designer"),
                           ("docs/gates/slice-brief.md", "producer")):
            self.assertIsNone(self.protected(name, role), (name, role))


# ------------------------------------------------------------ what has to be said
class SaidTests(Words):
    def test_every_agent_knows_what_is_only_the_persons(self):
        for name in AGENTS:
            with self.subTest(name):
                said = TEXTS[name]
                self.assertIn("Never call the dashboard's `POST /api/gate` or `POST /api/request` (C19, C25).", said)
                self.assertIn("are decided by the person alone (C19, C25, C27, C28). An agent that tries to record a decision is stopped, by a hook and by the tool "
                              "itself, and so is one that writes a request, an experiment's record, `tuning.json` or `game-map.json` by hand.", said)

    def test_what_is_decided_is_committed_too(self):
        """The line in the log is lost with the next machine, or with the next `git reset`, until git has it."""
        for name, written, committed in (("/gate", "--type gate.decided", "`git commit "), ("/playtest", "--type note", "`git commit "),
                                         ("/bug", "--type bug.reported", "`git commit "), ("/build", "T-0001 blocked`", "commit the ticket and `log/events.jsonl`")):
            self.assertIn(committed, TEXTS[name].split(written)[1], name)
        self.assertIn("A click on the dashboard commits nothing.", TEXTS["CLAUDE.md"])

    def test_every_agent_leaves_alone_what_the_hook_puts_into_its_commands(self):
        for name in AGENTS:
            with self.subTest(name):
                self.assertRegex(TEXTS[name], rf"A hook puts `--as {name}(/T-####)?`( or `--as {name}/T-####`)? behind the name of a studio tool in your "
                                              r"commands\. You may see it there; leave it alone\.")

    def test_a_ticket_goes_through_the_steps_in_their_order(self):
        said = TEXTS["/build"].split("## The steps")[1].split("## At a no")[0]
        at = [said.index(step) for step in ("worktree.py create", "the `qa` agent writes them", "the `builder` agent", "the `reviewer` agent",
                                            "worktree.py verify", "worktree.py land")]
        self.assertEqual(at, sorted(at))
        self.assertIn("**At most three rounds**", TEXTS["/build"])

    def test_no_word_of_unity_is_left(self):
        pattern = re.compile(r"unity|\.meta\b|prefab|\.asset\b|\.unity|StreamingAssets|StudioPlay|Library/|EditMode|PlayMode|batchmode|executeMethod"
                             r"|MonoBehaviour|Build/Game|Packages/|ProjectSettings|worktree per|second terminal", re.I)
        for text, said in TEXTS.items():
            self.assertEqual(pattern.findall(said), [], text)

    def test_the_files_are_written_as_the_others_are(self):
        names = [f".claude/agents/{name}.md" for name in AGENTS] + [f".claude/commands/{name}.md" for name in COMMANDS] + ["CLAUDE.md"]
        for name in names:
            raw = (REPO / name).read_bytes()
            self.assertEqual((raw[:3] == b"\xef\xbb\xbf", b"\r" in raw, raw[-1:], b"\xe2\x80\x94" in raw), (False, False, b"\n", False), name)
        self.assertLessEqual(len(TEXTS["CLAUDE.md"].splitlines()), 60, "it is read at every start")


if __name__ == "__main__":
    unittest.main()
