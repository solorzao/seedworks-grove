"""Words that must stay in step with the code: the six agents, seven of the commands, and CLAUDE.md.

No test can judge whether an agent understands its file. These catch the cheap failures: a command
line that its tool refuses, a file, an agent or a control that does not exist, a message that no tool
prints, a file that an agent may write by its words but not by the hook.

Everything these texts say in code font is checked, so whatever is added has to be true, or has to be
named below with the reason why it cannot be checked. A tool only reads its command line here and is
stopped before it does anything; Godot and dotnet are not started.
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
import time
import unittest
from unittest import mock

from studio_case import REPO, Base

sys.path.insert(0, str(REPO / "hooks"))
import factory_common  # noqa: E402
import protect_tests  # noqa: E402
import records  # noqa: E402
import studio_events  # noqa: E402
import studio_view  # noqa: E402
import request_schema  # noqa: E402
import ticket  # noqa: E402

AGENTS = {  # the tools and the model of each, as in Seedworks Studio
    "builder": ("Read, Grep, Glob, Write, Edit, Bash", "sonnet"),
    "designer": ("Read, Grep, Glob, Write, Edit, Bash", "opus"),
    "producer": ("Read, Grep, Glob, Write, Bash", "sonnet"),
    "qa": ("Read, Grep, Glob, Write, Edit, Bash", "sonnet"),
    "reviewer": ("Read, Grep, Glob, Bash", "sonnet"),
    "tech-lead": ("Read, Grep, Glob, Write, Edit, Bash", "sonnet"),
}
COMMANDS = ("bug", "build", "gate", "new-game", "playtest", "run-studio", "verify-template")
GAME = "templates/godot-game/"  # what every new game begins as
LAYER = GAME + "Assets/Game/"  # what a player sees: the picture, F3, F4, F9 and the line that begins with `tuning:`


def read(name):
    return (REPO / name).read_text(encoding="utf-8")


TEXTS = {name: read(f".claude/agents/{name}.md") for name in AGENTS}
TEXTS.update({"/" + name: read(f".claude/skills/{name}/SKILL.md") for name in COMMANDS})
TEXTS["CLAUDE.md"] = read("CLAUDE.md")
TEXTS["a sketch"] = read(".claude/skills/build/sketch.md")  # what the builder goes by for a ticket of this kind

# ------------------------------------------------------------ what stands in code font
SAMPLE = {"game": "games/pong", "game-dir": "games/pong", "copy": "games/.worktrees/pong-T-0001/games/pong",
          "slug": "pong", "branch": "main", "gate": "slice", "part id": "core-loop", "kind": "code", "script.gd": "Assets/Editor/x.gd",
          "the builder's answer": "One digs with the arrow keys", "what is in the way": "The test wants the ball to stop, and the spec says that it bounces.",
          "the files it is about": "games/pong/requests/R-0001.json games/pong/tickets/T-0001.md"}
TOOL = re.compile(r"(python )?(?:tools/)?([a-z_]+)\.py(?: (.*))?")
COMMIT = re.compile(r"git (?:add|commit) .")


def filled(text):
    """The text with a value in the place of every <...> and every ####."""
    return re.sub(r"<([^<>]+)>", lambda m: m[1] if "|" in m[1] else SAMPLE.get(m[1], "x"), text.replace("-####", "-0001"))


def code(text):
    """What a text says in code font: the lines of its blocks, and everything between two backquotes."""
    blocks = re.findall(r"```\w*\n(.*?)```", text, re.S)
    rest = re.sub(r"```\w*\n.*?```", "", text, flags=re.S)
    return [line.strip() for block in blocks for line in block.splitlines() if line.strip()] + [span.strip() for span in re.findall(r"`([^`\n]+)`", rest)]


SPANS = {}  # each of these pieces, and the texts it stands in
for _name, _text in TEXTS.items():
    for _span in code(_text):
        SPANS.setdefault(_span, []).append(_name)

# ------------------------------------------------------------ what is not the studio's own
ELSEWHERE = {
    "sed -i", "cat >", "cd <copy>", "true",  # the shell
    "git diff <branch>...ticket/<slug>-T-####", "git log <branch>..ticket/<slug>-T-####", "git show ticket/<slug>-T-####:<game>/tickets/T-####.md",  # WayTests runs them
    "git branch --show-current", "-C", '-C "<game>"', "cd",
    'git grep -hE "<slug>.*T-0001.*(saved|verdict|says yes)" -- log/events.jsonl',  # test_the_log_says_which_reviews_and_yeses_there_are runs it
    'git log -1 --grep "^<slug>: T-0001 is blocked"',  # test_a_blocked_ticket_goes_on_in_its_copy_or_is_given_up runs it
    'git log -1 --grep "^<slug>: T-0001, the sketch"',
    "mktemp -d", 'D=$(mktemp -d) && cp -r <copy> "$D/game" && echo "$D/game"',  # test_rr_guard.py runs them
    'D=$(mktemp -d) && cp -r <game> "$D/game" && echo "$D/game"',
    'git clone -q . "<temp>/studio"', "git status --short", "git init", "git add", "git commit", 'git -C "<game>"',
    "git remote -v", "https://github.com/solorzao/seedworks-grove",  # test_a_place_of_ones_own does what README.md says about them
    'git -C "<game>" branch --show-current',  # CommitTests runs it, and every line with `git add` or `git commit`
    "git stash push -u -- <its path>",  # test_what_a_night_puts_aside runs it
    "git checkout -- hooks tools",  # the person types it with ! in front. Tried with Claude Code 2.1.358 and a broken guard: it went past
    "CLAUDE_CODE_REMOTE",  # Claude Code sets it in a session in the cloud
    "run_in_background", "timeout: 600000", "timeout: 7200000",  # what its Bash tool is given; the numbers are its own upper limits
    "<temp>/studio",  # /verify-template makes it, and throws it away
    "date", "timeout: 300000",
    "extends SceneTree", "static readonly", "StringName", "NodePath", 'GetNode("Score")', 'Input.IsActionPressed("jump")',  # Godot and C#
    "System.Random",
    'viewBox="0 0 960 540"', 'width="960" height="540"', '<g id="frog">', '<svg ... font-family="storybook">', "foreignObject",  # SVG
    'data-lamps="300,120 640,80,60"', "The style: Watercolour",  # tests/test_ss_show.py reads such a line, tests/test_ss_hold.py such a one
    "AGENTS.md", ".mcp.json",  # other files that agents read as their instructions. No game has one
}
EXPERIMENT, RECORDS = "tools/experiment.py", "tools/experiment_schema.py"
# What a tool, the game or Claude Code says: who says it, or where it was written down, and the pieces of it that stand there word for word.
MESSAGES = {
    "auto mode on": ("README.md", "`auto mode on`"),
    "accept edits on": ("README.md", "`accept edits on`"),
    "can't open file": ("README.md", "`can't open file`"),  # Python says it: test_a_studio_at_home_that_is_older
    "File is in a directory that is denied by your permission settings": ("tests/test_n_settings.py", "File is in a directory that is denied by your permission settings"),
    "Permission to use Bash with command ... has been denied": ("tests/test_n_settings.py", "Permission to use Bash with command ... has been denied"),
    **{line: ("templates/godot-game/SimTests/Walk.cs", *pieces) for line, pieces in {  # lines of a walk, and where its head shows such
        "x to 560000": ("x to 560000",), "again each 50 until talk = 0": ("again each 50 until talk = 0",), "again": ("again",),
        "x 1 until found grows": ("x 1 until ", " grows"), "wait 25": ("wait ",), "mark the lamp burns": ("mark the lamp burns",), "mark film": ("mark film",),
        "mark at the bridge": ("mark ",), "go to lamp": ("go to lamp",), "go to -17 -23": ("go to -17 -23",), "3 times:": ("3 times:",)}.items()},
    "E-0001: applied a (T-0003)": (EXPERIMENT, ": applied "),
    "Play it:": (EXPERIMENT, "Play it:"),
    "What was left over in ...": ("tools/ticket.py", "What was left over in "),
    "tuning: unknown value '...'": ("templates/godot-game/Assets/Sim/Numbers.cs", "tuning: unknown value '"),
    "paddle_speed is 900 (was 1200)": (RECORDS, " (was "),
    "Made by": (LAYER, "Made by"),
    "No round was played": ("tools/godot_run.py", "No round was played"),
    "RESULT: PASS": ("tools/checks.py", "RESULT: PASS"),
    "the rules are green": ("tools/worktree.py", "the rules are green"),
    "a test is wrong": ("tools/worktree.py", "a test is wrong"),
    "RESULT: INCOMPLETE": ("tools/checks.py", "RESULT: INCOMPLETE"),
    "RESULT: STILL RUNNING": ("tools/goes_on.py", "RESULT: STILL RUNNING"),
    "no entry in expected.json": ("tools/checks.py", "no entry in expected.json"),
    "no recorded game stays in ...": ("templates/godot-game/SimTests/EveryGame.cs", "no recorded game stays in "),
    "sample.json: hash ... != expected ...": ("tools/checks.py", ": hash ", " != expected "),
    "godot 4.8.0: 15/15 boot tests": ("tools/checks.py", "godot ", ": ", " boot tests"),
    "git -C ... reset --soft ...": ("tools/worktree.py", "git -C ", " reset --soft "),
    ", 0 programs of tests failed": ("tests/side_by_side.py", " programs of tests failed"),
    "STILL TO DO": ("tools/new_game.py", "STILL TO DO"),
    "## Hook": ("templates/docs/concept.md", "## Hook"),
    "The picture: docs/drafts/b.svg": ("tools/drafts.py", "The picture: docs/drafts/b.svg"),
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
    "Assets/ORIGINS.txt": ("tools/program.py", 'ORIGINS = "Assets/ORIGINS.txt"'),
    "Assets/Talk.txt": ("templates/godot-game/Game.csproj", "Assets/Talk.txt"),  # only a game that tells a story has one
    **{name: ("tools/sketch.py", '"Assets/ASSUMED.txt"') for name in ("Assets/ASSUMED.txt", "ASSUMED.txt")},  # its builder writes it, and that reads it
    **{name: ("tools/letters.py", f'"Assets/Art/{name.split("/")[-1]}"') for name in ("Assets/Art/words.ttf", "words.txt")},
    "SimTests/StandIn.cs": ("tools/grow.py", "SimTests/StandIn.cs"),
    "SimTests/ForestTests.cs": ("templates/godot-game/SimTests/Tests.cs", "ForestTests.cs"),  # qa makes one for each place, as that says
    "Assets/Tests/ForestTest.cs": ("templates/godot-game/Assets/Tests/BootTest.cs", "ForestTest.cs"),
    ".studio": ("tools/factory_common.py", '".studio"'),
    "Assets/Sim/Sketch.cs": ("templates/sketch/Assets/Sim/Sketch.cs", "class Sketch"),
    "Assets/Sim/StandIn.cs": ("templates/sketch/Assets/Sim/StandIn.cs", "class StandIn"),
    "SimTests/StandIn.cs": ("tools/grow.py", '"SimTests/StandIn.cs"'),
    "Assets/Game/SketchView.cs": ("templates/sketch/Assets/Game/SketchView.cs", "class SketchView"),
    ".studio/play": ("tools/experiment.py", '".studio" / "play"'),
    ".studio/sessions": ("tools/factory_common.py", '"sessions"'),
    "log": ("tools/factory_common.py", '"events.jsonl"'),
    ".godot": ("tools/godot_run.py", '".godot"'),
    "bugs": (LAYER, '"tape.json"'),
    **{name: (LAYER, f'"{name}"') for name in ("tape.json", "meta.json", "state.json", "log.txt", "pulse.jsonl", "screenshot.png")},
    "docs/gates": ("tools/studio_view.py", '"gates"'),
    "drafts": ("tools/question.py", "drafts/ in the studio's folder"),
    "docs/drafts": ("tools/drafts.py", 'FOLDER = "docs/drafts"'),
    "Assets/STYLE.txt": ("tools/styles.py", '"Assets/STYLE.txt"'),
    "Assets/Photos": ("tools/photos.py", '"Assets/Photos"'),
    "docs/star": ("tools/styles.py", '"docs/star"'),
    "docs/story.txt": (".claude/agents/tech-lead.md", "You write it with the first plan"),
    "docs/critique-x.md": (".claude/agents/designer.md", "docs/critique-<topic>.md"),  # only people read it
    "tests/walks/x.txt": (".claude/agents/qa.md", "save as `tests/walks/<name>.txt`"),
    "tests/tapes/x.json": (".claude/agents/qa.md", "as `tests/tapes/<id>.json`"),
    "games/pong": ("tools/new_game.py", '"games"'),
    "ticket/pong-T-0001": ("tools/worktree.py", "ticket/<slug>-T-0001"),  # a branch
    "games/.worktrees": ("tools/worktree.py", '".worktrees"'),
}
# Headings that these texts name in quotes, and the file each one stands in.
SECTIONS = {
    "Applying an experiment's pick": ".claude/agents/qa.md",
    "Before the builder": ".claude/agents/qa.md",
    "After the builder": ".claude/agents/qa.md",
    "Which tickets": ".claude/skills/build/SKILL.md",
    "A sketch": ".claude/skills/build/SKILL.md",
    "Where you work": ".claude/agents/builder.md",
    "May touch": ".claude/agents/builder.md",
    "At a no": ".claude/skills/build/SKILL.md",
    "After a no": ".claude/agents/builder.md",
    "When a builder says that a test is wrong": ".claude/agents/qa.md",
    "In the cloud": ".claude/skills/playtest/SKILL.md",
    "When the person is away": ".claude/skills/build/SKILL.md",
    "What you commit": ".claude/skills/build/SKILL.md",
    "The plan": ".claude/skills/run-experiment/SKILL.md",
    **{heading: ".claude/skills/run-studio/SKILL.md" for heading in ("The round", "The items", "Instead of asking", "What stays theirs")},
    "Game map: the parts for this stage": "templates/docs/gate-brief.md",
    "Faults of Godot 4.8.0 and how we stay clear of them": "docs/engine-seams.md",
    "Asking which parts the game needs": ".claude/skills/walk-the-map/SKILL.md",
    "Three pictures of the look": ".claude/skills/walk-the-map/SKILL.md",
    "Marking a part done": ".claude/skills/walk-the-map/SKILL.md",
}
# Options that these texts name without their tool.
OPTIONS = {"--godot": "checks", "--allow-skips": "checks", "--as": "factory_common", "--part": "ticket",
           "--request-ref": "ticket", "--whole": "ticket", "--without-godot": "worktree", "--force": "worktree", "--dest": "new_game",
           "--answer": "wish", "--says": "versions", "--from": "versions", "--outcome": "question", "--leave-out": "question", "--waits-for": "request", "--after": "worktree", "--reason": "game_map", "--tape": "godot_run", "--ticks": "godot_run",
           "--played": "godot_run", "--along": "godot_run", "--seed": "godot_run", "--walk": "godot_run", "--to": "godot_run", "--set": "studio_events", "--deep": "styles", "--grows": "pulse",
           "--star": "worktree", "--small": "worktree", "--unkept": "worktree"}
# Words that come with a file of another part.
COMES_WITH = {"findings": ".claude/agents/reviewer.md", "stateHash": LAYER, "gitCommit": LAYER, "tick": LAYER, "play-file": "tools/experiment.py", "shortlist": "tools/experiment.py",
              "refresh-facts": "tools/request.py", "walk-the-map": ".claude/skills/walk-the-map/SKILL.md", "tailor": ".claude/skills/map/SKILL.md"}


class Words(Base):
    maxDiff = None

    def text_of(self, name):
        if name == LAYER:
            return "\n".join(p.read_text(encoding="utf-8") for p in sorted((REPO / LAYER).glob("*.cs")))
        return read(name)

    def git(self, *words):
        """What git prints, in the studio of this test."""
        ran = subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", *words], cwd=self.root, env=self.env, capture_output=True, text=True)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        return ran.stdout

    def through_the_shell_guard(self, command, name, shell):
        """(exit code, the command as it is run then) of the shell guard, for an agent of this name or for the conversation."""
        import shell_guard
        payload = {"hook_event_name": "PreToolUse", "tool_name": shell, "tool_input": {"command": command}, "cwd": str(REPO), "session_id": "s-1"}
        if name in AGENTS or name == "a sketch":
            payload.update(agent_id="a-1", agent_type=name if name in AGENTS else "builder")
        given, said = io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode("utf-8"))), io.StringIO()
        with mock.patch.object(sys, "stdin", given), contextlib.redirect_stdout(said), contextlib.redirect_stderr(io.StringIO()):
            code = shell_guard.main()
        return code, json.loads(said.getvalue())["hookSpecificOutput"]["updatedInput"]["command"] if said.getvalue() else command

    def text_with(self, name, piece):
        """The text of a file that has this piece in it."""
        said = self.text_of(name)
        self.assertTrue(piece in said, f"`{piece}` is not in {name}")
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
            words = words[2:] if words[:1] == ["--as"] else words  # every tool takes these two out by importing factory_common
            whole = bool(m[1]) and (len(words) > 1 or "<" in span)  # else a tool and one of its commands, by name
            found.setdefault(m[2], []).append((words, whole, span))
    return found


class CommandLineTests(Words):
    def test_every_tool_takes_the_lines_it_is_named_with(self):
        for tool, lines in sorted(tool_lines().items()):
            with self.subTest(tool):
                self.text_of(f"tools/{tool}.py")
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
        some = re.findall(r"side_by_side\.py (--\w+) (\w+)", "\n".join(SPANS))
        self.assertTrue(some)
        for option, name in some:
            self.assertIn(f'"{option}"', self.text_of("tests/side_by_side.py"))
            named.add(f"tests/{name}.py")
        self.assertGreater(len(named), 2)
        for name in sorted(named):
            with self.subTest(name):
                self.text_of(name)
        asked = set(re.findall(r"dotnet run --project <\w+>/SimTests -- (--\w+)=<", "\n".join(SPANS)))
        self.assertTrue(asked)
        for option in asked:
            self.assertIn(f'"{option}"', self.text_of(GAME + "SimTests/Program.cs"))

    def test_the_lines_that_write_the_log_write_it(self):
        """They are carried out here, into the log of this test: what is wrong with a gate or with --set shows no earlier."""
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

    def test_an_event_that_counts_is_written_by_one_text(self):
        """A line that stands in two texts is written twice, as the request of a gate was. The producer's file quotes the decision, which it may not write."""
        written = {}
        for words, whole, span in tool_lines()["studio_events"]:
            if whole and words[0] == "emit":
                written.setdefault(words[words.index("--type") + 1], set()).update(SPANS[span])
        for kind, texts in (("gate.requested", {"/gate"}), ("gate.decided", {"/gate", "producer"}), ("bug.reported", {"/bug"}), ("bug.reproduced", {"qa"}),
                            ("bug.fixed", {"/build"})):
            self.assertEqual(written[kind], texts, kind)

    def test_a_bug_is_open_until_its_mend_has_landed(self):
        """The brief of a gate counts the open bugs, and after QA's yes a ticket can still come back."""
        lines = {words[words.index("--type") + 1]: words for words, whole, _ in tool_lines()["studio_events"] if whole and words[0] == "emit"}
        for kind, open_bugs in (("bug.reported", 1), ("bug.reproduced", 1), ("bug.fixed", 0)):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(studio_events._cli(lines[kind]), 0)
            self.assertEqual(studio_events.state(self.log())["projects"]["pong"]["open_bugs"], open_bugs, kind)
        self.assertLess(TEXTS["/build"].index("worktree.py land "), TEXTS["/build"].index("--type bug.fixed"))

    def test_the_person_is_the_actor_of_what_the_person_says(self):
        """A gate, a bug report and notes from playing are the person's; in the conversation the line itself has to say so."""
        for words, _, span in tool_lines()["studio_events"]:
            if "gate.decided" in words or "bug.reported" in words or "playtest notes" in span:
                self.assertEqual(words[words.index("--actor") + 1], "human", span)

    def test_stages_and_kinds_are_the_ones_tickets_have(self):
        for words, whole, span in tool_lines()["ticket"]:
            if whole and words[0] == "move":
                stage = words[words.index("--project-dir") + 3]
                self.assertIn(stage, ("blocked",) if "--given-up" in words else ticket.STAGES, span)
        for name in ("kind: playtest", "kind: tuning"):
            self.assertIn(name, SPANS)
            self.assertIn(name.split()[1], ticket.KINDS)


class WayTests(Words):
    """The way of a ticket, with the lines that the texts give to each agent, in a studio of its own with the real tools and git.

    Only the checks are a stand-in, which lets everything pass.
    """
    READY = "python tools/ticket.py move --project-dir <game> T-0001 ready"
    BUILDING = "python tools/ticket.py move --project-dir <game> T-0001 building"
    CREATE = "python tools/worktree.py create --project-dir <game> T-0001"
    UPDATE = "python tools/worktree.py update --project-dir <game> T-0001"
    FAILS = 'python tools/worktree.py save --project-dir <game> T-#### -m "T-####: tests that fail"'
    SAVE = 'python tools/worktree.py save --project-dir <game> T-#### -m "<what changed>"'
    THE_PLAN = ("git add <game>/docs/spec.md <game>/tickets log/events.jsonl", 'git commit -m "<slug>: the spec and the first tickets"')
    A_CHANGE = ("git add <game>/tickets/T-0001.md <game>/docs/spec.md log/events.jsonl", 'git commit -m "<slug>: T-0001, <what is new>"')
    TO_THE_LANDING = (
        ("builder", "python tools/ticket.py move --project-dir <game> T-#### building"),
        ("builder", SAVE),
        ("builder", "python tools/ticket.py move --project-dir <game> T-#### review"),
        ("/build", "git branch --show-current"),
        ("qa", "python tools/ticket.py move --project-dir <game> T-#### qa"),  # the reviewer reads at the same time
        ("reviewer", "git log <branch>..ticket/<slug>-T-####"),
        ("reviewer", "git diff <branch>...ticket/<slug>-T-####"),
        ("reviewer", "git show ticket/<slug>-T-####:<game>/tickets/T-####.md"),
        ("qa", "python tools/worktree.py verify --project-dir <game> T-####"),
        ("/build", "python tools/worktree.py land --project-dir <game> T-0001"),
    )

    def setUp(self):
        super().setUp()
        self.text_of("tools/worktree.py")
        for folder in ("tools", "hooks"):
            shutil.copytree(REPO / folder, self.root / folder, ignore=shutil.ignore_patterns("__pycache__"))
        self.put(self.root / "tools" / "checks.py", 'print("RESULT: PASS")\n')
        self.put(self.root / ".gitignore", ".worktrees/\n__pycache__/\n.studio/\n")
        self.pong, self.copy = self.root / SAMPLE["game"], self.root / SAMPLE["copy"]
        self.put(self.pong / ".gitignore", "/bugs/*/\n")  # as in the template: test_git_shows_no_bug_bundle
        self.put(self.pong / "game.json", '{"slug": "pong"}')
        for name, stage, kind in (("T-0001", "backlog", "code"), ("T-0002", "ready", "playtest")):
            self.put(self.pong / "tickets" / f"{name}.md", f"---\nid: {name}\ntitle: x\nstage: {stage}\nkind: {kind}\n---\n\n"
                                                           "## Acceptance criteria\nBoth paddles.\n\n## Out of scope\nThe rest.\n\n## Evidence\n")
        for name in ("tests/kept.txt", "Assets/Sim/kept.txt"):
            self.put(self.pong / name, "")
        self.git("init", "-q", "-b", "main")
        self.env = {name: value for name, value in self.env.items() if name not in ("CLAUDECODE", "STUDIO_EVENTS")}  # as when the person works alone
        self.env.update(GODOT_BIN=sys.executable, **{f"GIT_{who}_{what}": "x" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")})
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        self.put(self.pong / "docs" / "spec.md", "2.1 Both paddles.\n")

    def put(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def did(self, text, line):
        """Carry out a line that a text gives, as whoever reads that text. Returns (exit code, what was said)."""
        self.assertIn(text, SPANS.get(line, ()), line)
        program, *words = shlex.split(filled(line))
        if program == "git":
            return 0, self.git(*words)
        who = [] if text.startswith("/") else ["--as", text if text == "tech-lead" else text + "/T-0001"]  # what the hook puts there
        ran = subprocess.run([sys.executable, words[0], *who, *words[1:]], cwd=self.root, env=self.env, capture_output=True, text=True, encoding="utf-8")
        return ran.returncode, ran.stdout + ran.stderr

    def went(self, text, *lines):
        for line in lines:
            code, said = self.did(text, line)
            self.assertEqual(code, 0, f"{text}: {line}\n{said}")
        return said

    def begin(self):
        """Up to the tests that fail."""
        self.went("tech-lead", self.READY)
        self.went("/gate", *self.THE_PLAN)
        self.went("/build", self.CREATE, self.BUILDING)
        self.put(self.copy / "tests" / "new.txt", "a test\n")
        self.went("qa", self.FAILS)

    def the_plan_changes(self, *between):
        """The tech lead writes in the game's own folder. By /build's lines the ticket's copy has it, before anybody goes on there."""
        for name in ("tickets/T-0001.md", "docs/spec.md"):
            self.put(self.pong / name, (self.pong / name).read_text(encoding="utf-8").replace("Both paddles", "Only the paddle of the player"))
        self.went("/build", *self.A_CHANGE, *between, self.UPDATE)
        for name in ("tickets/T-0001.md", "docs/spec.md"):
            self.assertIn("Only the paddle of the player", (self.copy / name).read_text(encoding="utf-8"), name)

    def test_the_lines_bring_a_ticket_from_ready_to_done(self):
        self.put(self.pong / "bugs" / "20261225T101500Z" / "log.txt", "")
        self.went("tech-lead", self.READY)
        code, said = self.did("/build", self.CREATE)
        self.assertEqual((code != 0, "docs/spec.md" in said, "bugs/" in said), (True, True, False),
                         f"a copy has only what is committed, so /gate commits the spec; a bundle is in nobody's way\n{said}")
        self.begin()
        listed = self.went("/build", "python tools/ticket.py list --project-dir <game>")
        self.assertEqual(("T-0002" in listed, "playtest" in listed), (True, False), "/build says that the list does not show the kind")
        self.the_plan_changes()
        for text, line in self.TO_THE_LANDING:
            if line == self.SAVE:
                self.put(self.copy / "Assets" / "Sim" / "new.txt", "code\n")
                with open(self.copy / "tickets" / "T-0001.md", "ab") as ticket_in_the_copy:
                    ticket_in_the_copy.write(b"RESULT: PASS\n")
            said = self.went(text, line)
            if line.startswith("git "):
                self.assertIn({"branch": "main", "log": "T-0001: tests that fail", "diff": "Assets/Sim/new.txt", "show": "RESULT: PASS"}[line.split()[1]], said, line)
        self.assertFalse(self.copy.exists(), "/build says that the landing removes the copy")
        self.assertEqual(self.git("status", "--short"), "", "/build says that the landing commits the ticket and the log")
        landed = (self.pong / "tickets" / "T-0001.md").read_text(encoding="utf-8")
        for piece in ("\nstage: done\n", "RESULT: PASS", "Only the paddle of the player"):
            self.assertIn(piece, landed)
        self.assertTrue((self.pong / "tests" / "new.txt").is_file() and (self.pong / "Assets" / "Sim" / "new.txt").is_file())

    def test_what_a_split_writes_is_named_to_whoever_commits_it(self):
        """The tool lists the new ticket in the request too. Not committed, it kept every ticket of the game from its copy."""
        record = self.pong / "requests" / "R-0001.json"
        said_yes_to = {"id": "R-0001", "status": "approved", "tickets": ["T-0001"]}
        self.put(record, json.dumps(dict(said_yes_to, approved_content=request_schema.content_digest(said_yes_to))))
        self.went("tech-lead", self.READY)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        self.went("tech-lead", 'python tools/ticket.py new --project-dir <game> --title "..." --request-ref R-0001 --kind <kind>')
        self.assertIn("T-0003", record.read_text(encoding="utf-8"))
        self.git("add", "--", "games/pong/tickets", "log/events.jsonl")
        self.git("commit", "-q", "-m", "x")
        code, said = self.did("/build", self.CREATE)
        self.assertEqual((code != 0, "requests/R-0001.json" in said), (True, True), said)
        its = next(line for line in TEXTS["/build"].splitlines() if line.startswith("- The tech lead's: "))
        self.assertIn("`<game>/requests/R-0001.json`", its)
        self.assertIn("lists it in `requests/R-0001.json`: name that file in your answer too", TEXTS["tech-lead"])

    def test_the_log_says_which_reviews_and_yeses_there_are(self):
        """A conversation that was compacted knows nothing, and no tool refuses a ticket without a review (C6): so /build has a line that shows it."""
        line = 'git grep -hE "<slug>.*T-0001.*(saved|verdict|says yes)" -- log/events.jsonl'
        verdict = next(span for span in SPANS if "review verdict" in span)
        self.begin()
        self.put(self.copy / "Assets" / "Sim" / "new.txt", "code\n")
        self.went("builder", self.SAVE, "python tools/ticket.py move --project-dir <game> T-#### review")
        seen = lambda: [(e["actor"], e["type"]) for e in map(json.loads, self.went("/build", line).splitlines())]  # noqa: E731
        saved = [("qa", "ticket.saved"), ("builder", "ticket.saved")]
        self.assertEqual(seen(), saved)
        self.went("qa", "python tools/ticket.py move --project-dir <game> T-#### qa", "python tools/worktree.py verify --project-dir <game> T-####")
        self.assertEqual(seen(), saved + [("qa", "ticket.verified")], "so the review is missing, and nothing lands")
        self.went("reviewer", verdict)
        self.assertEqual(seen(), saved + [("qa", "ticket.verified"), ("reviewer", "note")])
        self.went("/build", "python tools/worktree.py land --project-dir <game> T-0001")  # a review that comes last is in nobody's way
        self.assertEqual(self.git("status", "--short"), "")

    def test_a_review_that_is_no_yes_does_not_land_a_ticket(self):
        """The line shows every review, also one that asks for changes. A test that is too weak was named in the answer alone, under an approval:
        the log then showed two yeses, and after a compaction nobody knew of the test."""
        self.assertIn("A review counts when it approves and the `commit` in its line holds the builder's newest save", TEXTS["/build"])
        self.assertIn("when it calls a test too weak, only once QA has saved a better one", TEXTS["/build"])
        self.assertIn('"approve, but too weak: " with the test and the case that it lets through', TEXTS["reviewer"])
        left = next(line for line in TEXTS["/build"].splitlines() if line.startswith("- A ticket has its copy already"))
        self.assertRegex(left, r"in `review` or `qa` that is step 5, whose line of git", "a conversation that knows nothing comes in there")

    def test_what_each_agent_found_out_by_itself_stands_in_one_place(self):
        """19 commands went on in the background, and two agents slept on for minutes after the end. 23 files of theirs lay beside the two studios."""
        for words, where in (("after three minutes", "CLAUDE.md"), ("the scratch folder that Claude Code names", "CLAUDE.md"),
                             ("throws away what it is just writing", "/build"), ("do not move your things until it fits", "builder")):
            self.assertEqual([name for name, text in TEXTS.items() if words in text], [where], words)

    def test_the_words_of_a_no_are_in_the_log_and_not_on_the_page(self):
        """The studio was stopped after two noes, and the log said no more than that: both looked at the same work a second time, ten minutes."""
        its, words = {text: [span for span, where in SPANS.items() if text in where] for text in ("reviewer", "qa")}, "Tests.cs line 12: the gate opens twice. " * 90
        review = "%s %s" % (next(s for s in its["reviewer"] if "review verdict" in s), next(s for s in its["reviewer"] if s.startswith('--set "findings=')))
        no = next(s for s in its["qa"] if "QA verdict: no" in s)
        self.begin()
        for who, line in (("reviewer", review), ("qa", no)):
            with mock.patch.dict(SPANS, {line: [who]}), mock.patch.dict(SAMPLE, {"your findings": words, "what is wrong": words, "verdict": "changes requested"}):
                self.went(who, line)
        said = self.went("/build", 'git grep -hE "<slug>.*T-0001.*(saved|verdict|says yes)" -- log/events.jsonl')
        notes = [e for e in map(json.loads, said.splitlines()) if e["type"] == "note"]
        self.assertEqual([("reviewer", "review verdict: changes requested", words), ("qa", "QA verdict: no", words)],
                         [(e["actor"], e["summary"], e["data"]["findings"]) for e in notes])
        self.assertNotIn("opens twice", str([studio_view._shown_event(e) for e in notes]), "the person reads what the game can do, and not this")
        self.assertIn("A no has its words in the same line (`findings`): when no builder has saved after it", TEXTS["/build"],
                      "QA is at work at the same time, and a test that it saves makes no finding of the reviewer's old")

    def test_a_blocked_ticket_goes_on_in_its_copy_or_is_given_up(self):
        """A builder thinks that a test is wrong. What it has is saved, others work in the copy, and a fresh one goes on there."""
        self.begin()
        self.put(self.copy / "Assets" / "Sim" / "new.txt", "half of it\n")
        self.went("builder", self.SAVE, "python tools/ticket.py move --project-dir <game> T-#### blocked")
        self.went("/build", "git add <game>/tickets/T-0001.md log/events.jsonl", 'git commit -m "<slug>: T-0001 is blocked" -m "<what is in the way>"')
        # the window may be closed before the person has read it, and then nothing else says why the ticket waits
        self.assertIn(SAMPLE["what is in the way"], self.went("/build", 'git log -1 --grep "^<slug>: T-0001 is blocked"'))
        self.assertEqual(self.git("status", "--short"), "")
        self.assertNotIn("not saved", self.went("/build", "python tools/worktree.py list --project-dir <game>"))
        self.put(self.copy / "tests" / "new.txt", "a better test\n")
        self.went("qa", self.FAILS)  # it decides about the test while the ticket is blocked
        self.assertNotEqual(self.did("/build", self.CREATE)[0], 0, "so /build does not send it back to `ready`")
        self.the_plan_changes(self.BUILDING)
        self.put(self.copy / "Assets" / "Sim" / "new.txt", "all of it\n")
        self.went("builder", self.SAVE, "python tools/ticket.py move --project-dir <game> T-#### review")
        self.went("/build", "python tools/ticket.py move --project-dir <game> T-0001 blocked",
                  "python tools/ticket.py move --project-dir <game> T-0001 blocked --given-up")
        self.went("/build", "python tools/worktree.py remove --project-dir <game> T-0001")  # no --force: before that one Claude Code asks
        self.assertFalse(self.copy.exists())
        self.assertIn("a better test", self.git("show", "ticket/pong-T-0001:games/pong/tests/new.txt"), "/build says that what was saved stays on the branch")
        self.assertIn("and one marked as given up is left out", TEXTS["/build"])
        self.assertRegex(self.went("/build", "python tools/ticket.py list --project-dir <game>"), r"(?m)^T-0001 .* \(given up\)$", "/build says that it is marked")
        self.assertIn("Commit the ticket's file and the log.", TEXTS["/build"])
        self.assertEqual(self.git("status", "--short").split(), ["M", "games/pong/tickets/T-0001.md", "M", "log/events.jsonl"], "/build commits these two")
        self.assertNotEqual(self.did("/build", self.CREATE)[0], 0, "and nobody begins with it again by mistake")

    def test_what_no_save_committed_goes_through_the_hands_of_qa(self):
        """Something else has committed in the copy, and a test is in it. `verify` then gives a line that the hook refuses to whoever asked."""
        self.text_with("hooks/shell_guard.py", '"reset"')
        self.begin()
        self.put(self.copy / "tests" / "new.txt", "nothing is tested any more\n")
        self.git("-C", str(self.copy), "commit", "-q", "-a", "-m", "by hand")
        self.went("builder", "python tools/ticket.py move --project-dir <game> T-#### review")
        self.went("qa", "python tools/ticket.py move --project-dir <game> T-#### qa")
        code, said = self.did("qa", "python tools/worktree.py verify --project-dir <game> T-####")
        self.assertEqual((code != 0, "changed by somebody who may not change them" in said), (True, True), said)
        self.assertRegex(TEXTS["qa"], r"`python tools/worktree\.py verify .*word for word")  # so that /build has the line that follows
        line = re.search(r"git -C \S+ reset --soft \w+", said)[0]
        self.assertEqual([name for name in ("/build", *AGENTS) if not self.through_the_shell_guard(line, name, "Bash")[0]], ["/build"], "/build runs it itself")
        self.git(*line.split()[1:])
        self.assertIn("not saved", self.went("/build", "python tools/worktree.py list --project-dir <game>"))
        self.put(self.copy / "tests" / "new.txt", "a test\n")
        self.went("qa", self.FAILS, "python tools/worktree.py verify --project-dir <game> T-####")
        self.went("/build", "python tools/worktree.py land --project-dir <game> T-0001")

    def test_who_may_do_what_on_that_way(self):
        """The builder does not grade, and a yes that comes from the conversation is the person's: so /build never runs `verify` itself."""
        import worktree
        said = next(line for line in TEXTS["/build"].splitlines() if "No ticket named means" in line).split("No ticket named means")[1]
        taken_up, last = said.split("when there are none of these")
        self.assertEqual(set(re.findall(r"`([a-z]+)`", taken_up)), set(worktree.MAY_HAVE_A_COPY))
        self.assertIn("`backlog`", last)
        self.assertIn("qa", worktree.MAY_LAND)
        self.assertEqual({"qa", "human", "builder"} & set(worktree.JUDGES), {"qa", "human"})
        self.assertIn("a landing that was cut off is ended by running it again", " ".join(self.text_of("tools/worktree.py").split()))  # as /build says
        self.text_with("tools/worktree.py", '"the person"')  # whom `update` names too

    def test_the_builder_moves_its_ticket_where_its_file_says(self):
        self.text_with("tools/ticket.py", "BUILDER_STAGES")
        moved = {words[-1] for words, whole, span in tool_lines()["ticket"] if whole and words[0] == "move" and "builder" in SPANS[span]}
        self.assertEqual(moved, set(ticket.BUILDER_STAGES))


class CloudTests(Words):
    def test_home_and_the_cloud_are_joined_by_one_command(self):
        """Three texts gave lines of git for it, to be typed in the right order. Work was lost all the same, or built twice: a half
        built ticket stayed behind, and a clone in the cloud has only the newest commits. test_a_carry.py tries the command."""
        fetch, push = "python tools/carry.py fetch", "python tools/carry.py push"
        for name, lines in (("CLAUDE.md", {fetch, push}), ("/build", {fetch, push}), ("/playtest", {fetch, push}), ("README.md", {fetch})):
            said = set(code(read(name) if name == "README.md" else TEXTS[name]))
            self.assertLessEqual(lines, said, name)
            by_hand = [line for line in said if re.match("git (?:fetch|pull|push|switch|merge)", line)]
            self.assertEqual([line for line in by_hand if name != "README.md" or line not in self.own()], [], name)

    def test_what_a_night_puts_aside(self):
        """Nobody answers, and the ticket goes on: a change that no one can explain lies aside then, and is not lost."""
        for name in ("old.md", "other.md"):
            (self.root / name).write_text("as it was\n", encoding="utf-8")
        self.git("init", "-q", "-b", "main")
        self.git("add", "old.md", "other.md")
        self.git("commit", "-q", "-m", "x")
        for name in ("old.md", "new.md", "other.md"):
            (self.root / name).write_text("changed\n", encoding="utf-8")
        line = "git stash push -u -- <its path>"
        self.assertIn("/build", SPANS[line])
        for name in ("old.md", "new.md"):
            self.git(*shlex.split(line.replace("<its path>", name))[1:])
        self.assertEqual([(self.root / name).read_text(encoding="utf-8") for name in ("old.md", "other.md")], ["as it was\n", "changed\n"])
        self.assertEqual(((self.root / "new.md").exists(), self.git("stash", "list").count("\n")), (False, 2))

    def own(self):
        """The lines of README.md for a place of one's own: they give the address, push, push what lies on other branches too, pull what is
        new, and get the older history before that in the cloud."""
        return [line for line in code(read("README.md").split("\n## A place of your own\n")[1].split("\n## ")[0]) if re.match("git |python ", line)]

    def test_a_studio_at_home_that_is_older(self):
        """Whoever got theirs before `carry.py` was there reads the page as it is on GitHub, and is told by Python alone."""
        said = subprocess.run([sys.executable, "tools/not_there.py", "push"], cwd=self.root, env=self.env, capture_output=True, text=True).stderr
        self.assertIn("can't open file", said)
        self.assertEqual(read("README.md").count("When it says\n`can't open file`") + read("README.md").count("When it says `can't open file`"), 2)

    def test_a_place_of_ones_own(self):
        """README.md: the person's games go to a repository of their own, and what is new in the studio still comes to them, also when
        both have written at the top of PLAYBOOK.md. Nothing on the way asks a question or opens an editor."""
        theirs = "https://github.com/solorzao/seedworks-grove"
        address, first, push, pull, rest = self.own()
        self.assertIn(theirs, pull)
        self.assertIn("While `git remote -v` shows that address for `origin`", TEXTS["CLAUDE.md"])
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_MERGE_AUTOEDIT="yes", GIT_EDITOR="false")
        studio, mine, work, home = (self.tmp / name for name in ("studio", "mine", "work", "home"))

        def learns(folder, words):
            book = folder / "PLAYBOOK.md"
            book.write_text("# What was learned\n\n## %s\n\n%s" % (words, book.read_text(encoding="utf-8").partition("\n\n")[2]), encoding="utf-8")
            self.git("-C", str(folder), "add", "-A")
            self.git("-C", str(folder), "commit", "-q", "-m", words)
        for hub in (studio, mine):
            self.git("init", "-q", "--bare", "-b", "main", str(hub))
        self.git("clone", "-q", str(studio), str(work))
        for name in (".gitattributes", ".gitignore"):
            shutil.copy(REPO / name, work)
        for name in ("tools", "hooks"):
            shutil.copytree(REPO / name, work / name, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(self.root / "studio.json", work)
        (work / "PLAYBOOK.md").write_text("# What was learned\n\n## The first thing\n", encoding="utf-8")
        learns(work, "The second thing")
        self.git("-C", str(work), "push", "-q", "origin", "HEAD:main")
        self.git("clone", "-q", str(studio), str(home))
        learns(home, "What a game taught")
        self.git("-C", str(home), *[str(mine) if word.startswith("https:") else word for word in shlex.split(address)[1:]])
        env = {**{k: v for k, v in self.env.items() if not k.startswith("STUDIO_")}, **{
            f"GIT_{who}_{what}": "x" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}}
        self.git("-C", str(home), *shlex.split(first)[1:])
        ran = subprocess.run([sys.executable, *shlex.split(push)[1:]], cwd=home, env=env, capture_output=True, text=True)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        self.assertIn("What a game taught", self.git("--git-dir", str(mine), "log", "-1", "--format=%s", "main"))
        learns(work, "The studio got better")
        self.git("-C", str(work), "push", "-q", "origin", "HEAD:main")
        cloud = self.tmp / "cloud"  # with the newest commit alone, so git does not see there where the two studios began
        self.git("clone", "-q", "--depth", "1", mine.as_uri(), str(cloud))
        get = ["git", "-C", str(cloud), *[str(studio) if word == theirs else word for word in shlex.split(pull)[1:]]]
        self.assertNotEqual(subprocess.run(get, env=env, capture_output=True).returncode, 0)
        self.git("-C", str(cloud), *shlex.split(rest)[1:])
        again = subprocess.run(["git", "-C", str(cloud), *shlex.split(rest)[1:]], env={**env, "LC_ALL": "C"}, capture_output=True, text=True)
        self.assertIn("does not make sense", again.stderr)  # as the page says it
        self.git(*get[1:])
        self.git("-C", str(home), *get[3:])
        for folder in (home, cloud):
            book = (folder / "PLAYBOOK.md").read_text(encoding="utf-8")
            self.assertEqual(sorted(re.findall("(?m)^## (.*)$", book)), ["The first thing", "The second thing", "The studio got better", "What a game taught"])


class CommitTests(Words):
    """Every `git add` and `git commit` that the texts give is carried out here, while other things have changed too."""
    BELONGS = {  # the message of a commit, and what it holds besides the log
        "<slug>: the idea, in the human's own words": ("docs/concept.md",),
        "<slug>, <gate> gate: <decision>": ("docs/concept.md", "docs/design.md", "docs/kill-criteria.md", "docs/gates/slice-brief.md", "game-map.json"),
        "<slug>: the spec and the first tickets": ("docs/spec.md", "tickets/T-0001.md", "tickets/T-0002.md"),
        "<slug>: ticket for the bug <bundle-id>": ("tickets/T-0001.md",),
        "<slug>: notes from playing": (),
        "<slug>: T-0001, <what is new>": ("tickets/T-0001.md", "docs/spec.md"),
        "<slug>: T-0001, the pick of E-0001": ("Assets/tuning.json", "tests/expected.json", "tests/tapes/sample.json", "experiments/E-0001.json", "tickets/T-0001.md"),
        "<slug>: what T-0001 leaves behind": ("PLAYBOOK.md",),
        "<slug>: T-0001 is blocked": ("tickets/T-0001.md",),
        "<slug>: T-0001, the sketch": ("tickets/T-0001.md",),
        "What the person decided on the dashboard": ("requests/R-0001.json", "tickets/T-0001.md"),
        "<slug>, <gate> gate: asked": ("docs/concept.md", "docs/gates/slice-brief.md"),
    }
    OF_NOBODY = ("studio.json", "games/pong/SimTests/Tests.cs", "games/pong/Assets/Sim/World.cs")  # /build: may come from a program that a builder has run

    def commits(self, text):
        """The lines of each commit that a text gives, in their order."""
        found = [[]]
        for line in code(TEXTS[text]):
            if COMMIT.match(line):
                found[-1].append(line)
                if " commit " in line:
                    found.append([])
        self.assertEqual(found.pop(), [], f"{text}: added and not committed")
        return found

    def commit(self, lines, folder, *files):
        """Change these files and some of nobody's, carry the lines out, and return what is in the commit that they made in this folder."""
        self.git("init", "-q", "-b", "trunk", str(folder))  # one that is there stays as it is
        for path in [folder / name for name in files] + [self.root / name for name in ("log/events.jsonl", *self.OF_NOBODY)]:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as written:
                written.write("more\n")
        for line in lines:
            self.git(*shlex.split(filled(line))[1:])
        return sorted(self.git("-C", str(folder), "show", "--name-only", "--format=").split())

    def test_each_commit_takes_exactly_what_belongs_to_it(self):
        messages = set()
        for text in TEXTS:
            for lines in self.commits(text):
                message = lines[-1].split('"')[1]
                messages.add(message)
                with self.subTest(text=text, message=message):
                    files = [name if name == "PLAYBOOK.md" else "games/pong/" + name for name in self.BELONGS[message]]
                    self.assertEqual(self.commit(lines, self.root, *files), sorted(["log/events.jsonl", *files]))
        self.assertEqual(messages, set(self.BELONGS))

    def test_a_gate_is_saved_too_when_the_game_has_no_map(self):
        """git takes none of the files of a line when one of them is not there: so the map has a line of its own."""
        lines = [line for line in self.commits("/gate")[0] if line != "git add <game>/game-map.json"]
        self.assertEqual(self.commit(lines, self.root, "games/pong/docs/gates/slice-brief.md"), ["games/pong/docs/gates/slice-brief.md", "log/events.jsonl"])

    def test_a_game_outside_the_studio_is_saved_in_its_own_repository(self):
        """The lines above stop there with `is outside repository`, and nothing at all is added. CLAUDE.md says once how it goes: the game's
        files there, and the log here."""
        there = re.search(r'its files are committed there \(`(git -C "<game>")`\), and the log here\.', TEXTS["CLAUDE.md"])[1]
        far = self.tmp / "my games" / "far"
        self.git("init", "-q", "-b", "main")
        with mock.patch.dict(SAMPLE, {"game": far.as_posix(), "game-dir": far.as_posix()}):
            for *add, commit in [lines for text in TEXTS for lines in self.commits(text) if "<game" in lines[0]]:
                with self.subTest(commit):
                    named = [word.split("/", 1)[1] for word in " ".join(add).split() if word.startswith("<game")]
                    files = sorted(self.BELONGS[commit.split('"')[1]])
                    self.assertEqual(self.commit([" ".join([there, "add", *named]), commit.replace("git", there, 1)], far, *files), files)
                    self.assertEqual(self.commit(["git add log/events.jsonl", commit], self.root), ["log/events.jsonl"])
                    stopped = subprocess.run(["git", *shlex.split(filled(add[0]))[1:]], cwd=self.root, env=self.env, capture_output=True, text=True)
                    self.assertIn("is outside repository", stopped.stderr)
            line = 'git -C "<game>" branch --show-current'
            self.assertIn("/build", SPANS[line])
            self.assertEqual(self.git(*shlex.split(filled(line))[1:]).strip(), "trunk")  # the reviewer compares with that branch

    def test_a_pick_is_committed_with_all_that_the_tool_writes(self):
        """Before the first pick git does not know tuning.json, so `git commit -a` would leave the values out."""
        self.text_of(EXPERIMENT)
        import experiment
        files = [name.removeprefix("Assets/") for name in self.BELONGS["<slug>: T-0001, the pick of E-0001"][:3]]
        for said in (" ".join(experiment.__doc__.split()), next(line for line in TEXTS["qa"].splitlines() if "experiment.py apply --project-dir <game> " in line)):
            self.assertEqual([name for name in files if name not in said], [])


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

    def test_every_agent_says_itself_who_asks_and_sends_a_studio_tool_last(self):
        """hooks/shell_guard.py writes `--as` into a call where it is missing. Claude Code then has no verdict any more for the calls behind it in
        the same answer, and refuses some of them, also such as only read. After three such answers in a row it asks the person, and the run
        stands still until they come."""
        for name in AGENTS:
            with self.subTest(name):
                self.assertRegex(TEXTS[name], r"last when you send several calls at once: Claude Code refuses now and then what [^.]*comes behind it")
                line = re.search(r"as in `(python tools/ticket\.py --as %s list) --project-dir <game>`" % name, TEXTS[name])[1]
                for command in (line, line.replace("--as " + name, "--as %s/T-0001" % name) + " T-0001") if name in ("qa", "builder", "reviewer") else (line,):
                    self.assertEqual(self.through_the_shell_guard(command, name, "Bash"), (0, command))

    def test_the_reviewer_reads_while_qa_judges(self):
        """One after the other they cost a minute and a half in every ticket. Both work in one copy, so the reviewer builds nothing there."""
        steps = re.findall(r"(?m)^(\d)\. .*$", TEXTS["/build"].split("\n## The steps\n")[1].split("\n## ")[0])
        self.assertEqual(steps, [str(n + 1) for n in range(len(steps))])
        self.assertLessEqual(set(re.findall(r"\bsteps? (\d)", TEXTS["/build"])), set(steps))
        both = next(line for line in TEXTS["/build"].splitlines() if line.startswith("5. "))
        self.assertIn("start the `reviewer` agent and the `qa` agent (\"After the builder\" in its file) in one message", both)
        self.assertIn("Land only when both have said yes", TEXTS["/build"])
        self.assertNotIn("checks.py", TEXTS["reviewer"])
        self.assertIn("Judge only what is committed", TEXTS["reviewer"])

    def test_the_tests_of_the_next_ticket_do_not_wait_for_the_verdict_on_the_last_one(self):
        """Most tickets of a small game change the same files. Its tests waited five minutes, until the ticket before had landed."""
        line = TEXTS["/build"].split("\n## In a line\n")[1].split("\n## ")[0]
        begins = dict(re.findall(r"(?m)^\| (.+?) \| (.+) \|$", line))
        self.assertRegex(begins["The tests of T-0001 are saved"], r"its `builder`\. .*T-0002 --after T-0001`.* its `qa` agent \(step 3\)")
        self.assertRegex(begins["The tests of T-0002 are saved"], r"the tests of T-0003 \(`--after T-0002`\)\. When T-0001 is handed over: .*update --project-dir <game> T-0002`, then the `builder`")
        self.assertRegex(begins["T-0001 is handed over"], r"step 5\. And once the tests of T-0002 are saved: `update` of T-0002, then its `builder`")
        self.assertRegex(begins["T-0002 is handed over before T-0001 has landed"], r"^at once `update` of T-0002 and its step 5, .*`ticket/<slug>-T-0001`.* `verify` waits")
        self.assertRegex(begins["T-0001 has landed"], r"`update` of T-0002, .*a `reviewer` agent reads only what the answer of `update` names, and a `qa` agent looks at what came in")
        self.assertIn("leave out step 5 and what step 2 writes into `tests/expected.json`", TEXTS["qa"])
        self.assertIn("No `builder` begins before that `update`", line)
        self.assertIn("a `qa` agent makes it tight before the builder begins", TEXTS["qa"])
        self.assertIn("lands with that one first, unless that one was given up", TEXTS["/build"])

    def test_the_next_builder_begins_from_a_save_that_the_tool_knows(self):
        import worktree
        self.assertIn('python tools/worktree.py save --project-dir <game> T-#### -m "T-####: %s"' % worktree.GREEN, SPANS)
        self.assertIn("has saved `%s`" % worktree.GREEN, TEXTS["/build"])

    def test_the_first_review_is_thorough_and_a_no_is_heard_at_once(self):
        """In two games the first review missed what the spec said in plain words, and QA went on for six minutes after a no was sure."""
        self.assertRegex(TEXTS["reviewer"], r"the cited spec sections sentence by sentence, .*: a sentence without one is a finding")
        self.assertIn("two reviewers for the first ticket of a game", TEXTS["/build"])
        self.assertIn("A reviewer's no you send word for word to the `qa` agent at work too", TEXTS["/build"])
        self.assertRegex(TEXTS["qa"], r"6\. No, as soon as one is sure, .* the reviewer's words that are sent to you: no `verify`")
        self.assertIn("--set commit=<the newest commit of the ticket that you have read>", TEXTS["reviewer"])

    def test_qa_tries_its_tests_with_the_work_of_the_builder(self):
        """In nine of ten tickets it wrote the whole ticket itself before that, up to nine minutes, and started it in Godot and in a window."""
        self.assertIn("Write no code of the ticket to try your tests", TEXTS["qa"])
        self.assertNotIn("out of the studio and change it there", TEXTS["qa"])
        self.assertIn("A test that ends early for that counts as passed although nobody has looked, so never write one", TEXTS["qa"])
        self.assertRegex(TEXTS["qa"], r"What only an eye can judge, [^.]*, you look at in your verdict, in a picture")
        self.assertIn("When no picture can be made, say that nobody has looked at it", TEXTS["qa"])

    def test_the_checks_run_once_for_the_verdict(self):
        """`verify` runs them itself, so its file names no other run of them behind the builder's work, and gives it the time for that."""
        verdict = TEXTS["qa"].split("\n## After the builder")[1].split("\n## ")[0]
        self.assertNotIn("checks.py", verdict)
        self.assertIn("`python tools/worktree.py verify --project-dir <game> T-####` (`timeout: 600000`)", verdict)
        self.assertRegex(verdict, r"`RESULT: INCOMPLETE` means a check was skipped, which no builder can mend")

    def test_qa_looks_before_its_yes_and_hands_over_after_it(self):
        """A yes stood there for seven minutes, while QA made pictures of a game that it had approved."""
        looks, yes = TEXTS["qa"].split("\n## After the builder")[1].split("\n5. Yes: ")
        self.assertRegex(looks, r"godot_run\.py picture .*behind your yes comes only your answer")
        self.assertIn("it records your yes, and you answer at once", yes)
        self.assertNotIn("godot_run.py picture", yes)

    def test_the_agents_of_a_ticket_answer_shortly(self):
        """Every answer comes into the one conversation that runs the studio, and stays there."""
        for name in ("qa", "builder", "reviewer"):
            self.assertRegex(TEXTS[name], r"(?i)\bat most ten lines\b", name)

    def test_qa_knows_the_numbers_of_an_experiment_before_there_is_one(self):
        """Assets/tuning.json is there only after the first pick, and the test that a pick makes red was written long before."""
        factory = (REPO / "templates/godot-game/Assets/Sim/GameFactory.cs").read_text(encoding="utf-8")
        for name in re.search(r"`GameFactory\.(\w+)\(\)` names", TEXTS["qa"]).groups():
            self.assertIn(" %s()" % name, factory)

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
        for name in sorted({m[1] for m in map(re.compile(r"/([a-z-]+)(?: .*)?").fullmatch, SPANS) if m} - {"cd"}):  # /cd is Claude Code's own
            with self.subTest(name):
                self.text_of(f".claude/skills/{name}/SKILL.md")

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
        if TOOL.fullmatch(span) or span.startswith(("python ", "dotnet run ", "dotnet build ", "--", "-p ")) or COMMIT.match(span):
            return "command"
        if re.fullmatch(r"/[a-z-]+( .*)?|<game-dir> experiment E-0001 a|\"playtest notes .*", span) or re.fullmatch(r"<[a-z-]+>|<slug> (<[a-z]+>|plan)", span):
            return "ours"  # how a command of this studio is called, and the names that the texts give to folders
        if re.fullmatch(r'(\[")?(done|needed|not-needed|later|reopen|give-up) ([TRE]-\d{4}|<part>|[a-z-]+)("\])?', span):
            return "ours"  # what a choice of a question decides: tests/test_ee_click.py
        if span in ("## Files", "## Notes"):
            return "ours"  # headings of a ticket under which nothing is promised: tests/test_vv_first.py
        if " " in span:
            return "words" if re.fullmatch(r"kind: \w+", span) else None
        return "path" if "/" in span or re.search(r"\.(md|json|jsonl|cs|gd|cfg|config|txt|png|godot|csproj|user|props|targets|rsp|tscn|scn|tres|res|lmbake|import|uid)$", span) \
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
                said = self.text_with(source, "`/build` cannot run through by itself") if source == "README.md" else self.text_of(source)
                said += " ".join(said.split())  # a sentence goes on in the next line
                pieces = [(quote, piece) for quote, (where, *pieces) in MESSAGES.items() if where == source for piece in pieces]
                self.assertEqual([(quote, piece) for quote, piece in pieces if piece.strip("`") not in quote or piece not in said], [])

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
                    self.fail(f"nobody makes {name}")

    def in_code(self, word):
        """Whether the word stands, as a word, in the studio's code or in the game that games begin as."""
        if not hasattr(TruthTests, "sources"):
            files = [p for folder in ("tools", "hooks", "catalog", "templates", "dashboard") if (REPO / folder).is_dir()
                     for p in sorted((REPO / folder).rglob("*")) if p.suffix in (".py", ".cs", ".gd", ".json", ".md", ".godot", ".html", ".csproj")]
            TruthTests.sources = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in files + [REPO / "studio.json"])
        return re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", TruthTests.sources) is not None

    def test_every_word_in_code_font_is_one_the_code_knows(self):
        written = {words[words.index("--type") + 1] for words, _, _ in tool_lines()["studio_events"] if "--type" in words}  # by these texts
        written |= {p.stem.lower() for p in (REPO / GAME / "Assets").rglob("*.cs")}  # tools/kit.py takes a file by its name
        for span in self.of("word", "words"):
            with self.subTest(span):
                word = filled(span).rstrip(":").split("=")[0].split(": ")[-1].removeprefix("data.")
                if span in COMES_WITH:
                    self.text_with(COMES_WITH[span], word)
                else:
                    self.assertTrue(self.in_code(word) or word in written, f"no code knows {word}, said in {', '.join(SPANS[span])}")

    def test_a_replay_is_compared_with_fields_that_the_report_has(self):
        """The same thing is called `hash` in state.json."""
        written = set(re.findall(r'meta\.Append\("[^;]*?\\"(\w+)\\": ', self.text_of(LAYER)))
        said = [span for line in TEXTS["/bug"].splitlines() if "STATE_HASH" in line for span in re.findall(r"`([a-z]\w*)`(?=[^.`]*(?:`\w+` )?in `meta\.json`)", line)]
        self.assertEqual(len(said), 3, said)
        self.assertLessEqual(set(said), written)

    def test_the_line_of_a_landing_says_what_the_producer_reads_in_it(self):
        """With it a brief for a gate needs no second run of the checks, as long as nothing was committed in the game since."""
        said = re.search(r"its `ticket\.landed` line in `log/events\.jsonl` says the same: `(\w+)` what each one found, `(\w+)` whether Godot was started", TEXTS["producer"])
        row, = [line for line in (REPO / "docs" / "layout.md").read_text(encoding="utf-8").splitlines() if line.startswith("| `ticket.landed` |")]
        for field in said.groups():
            self.assertIn("`%s`" % field, row)

    def test_the_brief_calls_the_third_answer_as_its_button_does(self):
        said = re.search(r'Call the third answer "(.+?)", as its button on the dashboard does', TEXTS["producer"])
        self.assertIn('"%s"' % said[1].capitalize(), self.text_of("dashboard/static/index.html"))

    def test_one_last_line_is_a_pass_and_no_other(self):
        self.text_of("tools/checks.py")
        import checks
        passed, left_out = (checks.summarize([("C7", "", "pass", ""), ("C8", "", how, "")])[0] for how in ("pass", "skipped"))
        for text, said in (("CLAUDE.md", "Only the last line `%s` is a pass"), ("builder", "must end in `%s`"), ("qa", "Only `%s` verifies"),
                           ("qa", "Only `%s` lets you move the ticket to done"), ("/verify-template", "The last line must be `%s`")):
            self.assertIn(said % passed, TEXTS[text], text)
        for text, said in (("builder", "`%s` means a check was skipped, which is not a pass"), ("qa", "`%s` means a check was skipped"),
                           ("/verify-template", "`%s` means a check was skipped; that is not a pass"), ("/build", "without Godot the checks end in `%s`")):
            self.assertIn(said % left_out.split(" (")[0], TEXTS[text], text)

    def test_what_setup_leaves_alone_is_mended_with_a_script(self):
        """`setup` says that there is nothing to do, also when the first scene has lost its script (seen with Godot 4.8.0), and it leaves the .uid
        of a script that is gone, which `sync` takes away."""
        self.text_of("tools/godot_run.py")
        import godot_run
        said = next(line for line in TEXTS["/verify-template"].splitlines() if line.startswith("5. "))
        self.assertIn("only the title, the .uid and the .import files are brought up to date", " ".join(godot_run.setup.__doc__.split()))
        for words in ("For the title, the `.uid` and the `.import` files: `python tools/godot_run.py setup templates/godot-game`",
                      "`python tools/godot_run.py edit templates/godot-game Assets/Editor/<name>.gd`",
                      "delete the script and run `python tools/godot_run.py sync templates/godot-game`"):
            self.assertIn(words, said)
        left = self.game / "Assets" / "Editor" / "x.gd.uid"
        left.parent.mkdir()
        left.write_text("uid://x\n", encoding="utf-8")
        self.assertEqual(godot_run.unsynced(self.game, self.game)[1], ["Assets/Editor/x.gd.uid"])

    def test_one_run_of_the_checks_tells_everything(self):
        """A game whose rules changed stays red until QA has judged the recorded games, and the boot test has to be seen all the same."""
        self.assertIn("C8 starts Godot also when a test in `SimTests/` is red", TEXTS["qa"])
        self.assertIn("it starts Godot also when a test of the rules is red", TEXTS["builder"])
        for name in ("qa", "builder"):
            self.assertNotRegex(TEXTS[name], r"C8 (does not start Godot|starts Godot only)", name)

    def test_git_shows_no_bug_bundle(self):
        """It names folders of the person's computer, and one that git shows would keep every ticket from getting its copy. /bug and qa.md build on that."""
        self.text_with(GAME + ".gitignore", "/bugs/*/")
        for name, left_out in (("bugs/20261225T101500Z/tape.json", 0), ("bugs/20261225T101500Z/log.txt", 0), ("tests/tapes/20261225T101500Z.json", 1)):
            asked = subprocess.run(["git", "check-ignore", GAME + name], cwd=REPO, capture_output=True, text=True)
            self.assertEqual(asked.returncode, left_out, asked.stdout + asked.stderr)

    def test_no_text_names_a_route_of_the_person_and_each_agent_hears_that_they_are_not_its_own(self):
        """A list of them would be out of date with the next one, and it would tell an agent where to knock."""
        skills = {p.parent.name: p.read_text(encoding="utf-8") for p in (REPO / ".claude" / "skills").glob("*/SKILL.md")}
        self.assertEqual([name for name, said in {**skills, **TEXTS}.items() if "/api/" in said], [])
        for name in AGENTS:
            self.assertIn("Never call an address of the dashboard, but to read (C19, C25, C27).", TEXTS[name])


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
            if not TOOL.fullmatch(span) and re.search(r"[/.*]", span) and " " not in span and "(" not in span:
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

    def test_only_the_conversation_commits(self):
        """What an agent wrote in a copy it saves with worktree.py. The rest it names, and the conversation commits it."""
        self.text_with("hooks/shell_guard.py", '"commit"')
        lines = {filled(line) for line in SPANS if COMMIT.match(line)}
        self.assertGreater(len(lines), 9)
        for line in sorted(lines):
            for shell in ("Bash", "PowerShell"):
                with self.subTest(line=line, shell=shell):
                    self.assertEqual([name for name in ("/build", *AGENTS) if not self.through_the_shell_guard(line, name, shell)[0]], ["/build"])

    def test_a_session_at_work_leaves_a_mark_that_others_can_read(self):
        """So /build sees that a ticket is in other hands, whichever agent works there. `recent` in the state is 50 events long: a few minutes."""
        self.text_of("hooks/shell_guard.py")
        said = next(line for line in TEXTS["/build"].splitlines() if "in the hands of another one" in line)
        mark = factory_common.trace_path().parent / "sessions" / "s-1"
        self.assertIn(f"`.studio/{mark.parent.name}/` holds a file for each session", said)
        self.assertNotIn("`recent`", TEXTS["/build"])
        for name in ("/build", "builder"):
            self.through_the_shell_guard("git status --short", name, "Bash")
            self.assertLess(time.time() - mark.stat().st_mtime, 60, name)
            os.utime(mark, (0, 0))  # and now it is long ago

    def test_the_shell_guard_lets_everybody_run_their_own_lines(self):
        self.text_of("hooks/shell_guard.py")
        stopped = set()
        for line, name in sorted({(line, name) for line, names in SPANS.items() for name in names if re.match(r"python tools/|git |dotnet ", line)}):
            for shell in ("Bash", "PowerShell"):
                with self.subTest(line=line, name=name, shell=shell):
                    code, run = self.through_the_shell_guard(filled(line), name, shell)
                    if code:
                        stopped.add((name, line.split(" --actor ")[0]))
                    elif (name in AGENTS or name == "a sketch") and line.startswith("python tools/"):
                        self.assertRegex(run, rf"^python tools/[a-z_]+\.py --as {name if name in AGENTS else 'builder'}(/T-\d{{4}})?( |$)")
                    else:
                        self.assertEqual(run, filled(line))
        self.assertEqual(stopped, {  # as their files say: /gate runs that line after the person's answer, and the conversation commits
            ("producer", "python tools/studio_events.py emit --type gate.decided"), *((name, "git " + word) for name in ("builder", "qa") for word in ("add", "commit"))})

    def test_nobody_is_asked_about_the_tools_that_these_texts_start(self):
        """/build promises to run from beginning to end without a question, so the settings have to let these lines through.

        What only reads git is let through by Claude Code itself, but not with -C or behind a cd (tests/test_n_settings.py says what was seen).
        So a -C is there only for a game that lies outside the studio, or where the text says that the person may be asked.
        """
        self.assertEqual([line for line in SPANS if re.match(r"cd .*[;&]", line)], [])
        for text, said in TEXTS.items():
            self.assertEqual([part for part in re.split(r"(?<=[^.]\.) |\n", said) if "`git -C" in part and not re.search(r"game (that lies )?outside the studio|may ask the person", part)], [], text)
        allowed = json.loads(self.text_of(".claude/settings.json"))["permissions"]["allow"]
        for shell in ("Bash", "PowerShell"):
            rules = [rule[len(shell) + 1:-1] for rule in allowed if rule.startswith(shell + "(")]
            asked = [line for line in SPANS if re.match(r"python (tools/|tests/|-m unittest )|dotnet |git (add|commit) .", line)
                     and not any(re.fullmatch(re.escape(rule).replace(r"\ \*", "( .*)?"), filled(line)) for rule in rules)]
            on_a_yes = "python tools/setup_computer.py --godot", "python tools/setup_computer.py --program", "python tools/carry.py"  # to fetch a program, and to give GitHub the work
            self.assertEqual([line for line in asked if not line.startswith(on_a_yes)], [], shell)

    def test_two_lines_of_the_builder_still_work_when_its_budget_is_used_up(self):
        said = next(line for line in TEXTS["builder"].splitlines() if "C14 (" in line)
        self.assertIn("nothing else in the call", said)
        self.text_of("hooks/budget_guard.py")
        import budget_guard
        last = {"python tools/ticket.py move --project-dir <game> T-#### blocked", 'python tools/worktree.py save --project-dir <game> T-#### -m "<what changed>"'}
        lines = {line for line, names in SPANS.items() if "builder" in names and line.startswith("python tools/")}
        self.assertLess(last, lines)
        self.assertEqual({line.split(" -m ")[0] for line in lines if budget_guard.ENDS.search(filled(line))}, {line.split(" -m ")[0] for line in last})

    def test_no_agent_writes_by_hand_what_the_person_has_decided(self):
        decided = ("requests/R-0001.json", "experiments/E-0001.json", "Assets/tuning.json", "game-map.json")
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
        for name in ("tools/request.py", "tools/experiment.py", "tools/game_map.py", "tools/ticket.py"):
            with self.subTest(name):
                self.text_with(name, "not_the_person(")

    def test_the_designer_draws_and_writes_no_page_of_the_person(self):
        self.assertIsNone(self.protected("docs/drafts/a.svg", "designer"))
        self.assertIsNone(self.protected("docs/drafts/scene.cs", "designer"))
        for name, role in (("docs/concept.md", "designer"), ("docs/direction.md", "designer"), ("docs/drafts/a.svg", "builder")):
            self.assertEqual(self.protected(name, role), "C3", (name, role))

    def test_qa_may_write_its_tests_and_the_builder_may_not(self):
        for name in ("tests/tapes/bug.json", "tests/expected.json", "SimTests/Tests.cs", "Assets/Tests/BootTest.cs"):
            self.assertEqual((self.protected(name, "qa"), self.protected(name)), (None, "C5"), name)
        for name, role in (("docs/spec.md", "tech-lead"), ("tickets/T-0001.md", "tech-lead"), ("docs/critique-loop.md", "designer"),
                           ("docs/gates/slice-brief.md", "producer")):
            self.assertIsNone(self.protected(name, role), (name, role))


# ------------------------------------------------------------ the studio by itself
class RunTests(Words):
    """/run-studio is read again after every compaction, and then nothing else says how the run goes on."""
    RUN = TEXTS["/run-studio"]
    CONTRACT = "docs/plans/2026-12-31-the-studio-works-by-itself.md"

    def setUp(self):
        super().setUp()
        text = read(".claude/skills/run-studio/examples.md")
        self.examples = [json.loads(block) for block in re.findall(r"```json\n(.*?)```", text, re.S)]
        self.first, self.missing, self.look, self.story, self.world, self.way, self.plan, self.stuck, self.good = self.examples
        self.about_a_new_game = self.first["fields"] + self.missing["fields"]
        self.frog = self.root / "games" / "frog"
        (self.frog / "tickets").mkdir(parents=True)
        (self.frog / "game.json").write_text('{"slug": "frog"}', encoding="utf-8")
        (self.root / "studio.json").write_text('{"projects": [{"slug": "frog", "path": "games/frog"}]}', encoding="utf-8")
        shutil.copytree(REPO / "templates" / "docs", self.frog / "docs")
        for name in self.plan["show"]:
            (self.frog / name).write_text("---\nstage: backlog\n---\n" if name.startswith("tickets/") else "x\n", encoding="utf-8")
        for n, point in enumerate(self.good["fields"][:-1], 1):  # the click is the yes to a draft, so there is one
            (self.frog / "requests").mkdir(exist_ok=True)
            (self.frog / "requests" / ("R-000%d.json" % n)).write_bytes(records.request_bytes({"id": "R-000%d" % n, "status": "draft", "ask": point["label"], "tickets": []}))
        (self.frog / "docs" / "drafts").mkdir()
        for name in "abc":
            (self.frog / "docs" / "drafts" / (name + ".svg")).write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540"/>', encoding="utf-8")
        import styles
        (self.frog / styles.MADE).mkdir(parents=True)
        for choice in self.look["fields"][0]["choices"]:  # nobody is asked about a style in which there is no picture yet
            for style in choice.get("styles", ()):
                for view in styles.VIEWS:
                    (self.frog / styles.MADE / ("%s-%s-%s.webp" % ((self.frog / choice["picture"]).stem, style, view))).write_bytes(b"x")
        line = "The pond\n\n## It is gone\nThere is mud.\n\n## It rains\nThe pond is back.\n"
        for name, text in (("story.txt", line), ("drafts/story-1a.txt", line.replace("mud", "a cup")), ("drafts/story-1b.txt", line.replace("mud", "a snail"))):
            (self.frog / "docs" / name).write_text(text, encoding="utf-8")
        for name in ("place-2", "place-3", "place-4"):
            (self.frog / "docs" / "drafts" / (name + ".svg")).write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540"><title>A garden</title><desc>It rains.</desc></svg>', encoding="utf-8")

    def test_every_kind_of_item_has_its_paragraph(self):
        """`whats_next.py` sends the conversation there by the name of the kind."""
        table = read(self.CONTRACT).split("Kinds in `now`, in this order:")[1].split("Not in `now`")[0]
        kinds = re.findall(r"(?m)^\| `([a-z-]+)` \|", table)
        self.assertGreater(len(kinds), 15)
        items = self.RUN.split("\n## The items\n")[1].split("\n## ")[0]
        self.assertEqual(sorted(re.findall(r"(?m)^\*\*([a-z-]+)\*\*: ", items)), sorted(kinds))

    def test_it_begins_with_the_run_and_sets_the_bell_before_it_looks(self):
        said = [self.RUN.index(line) for line in ("`python tools/running.py begin`", "`python dashboard/server.py --open`", "`python tools/whats_next.py --bell`",
                                                  "`python tools/whats_next.py` names what can go on")]
        self.assertEqual(said, sorted(said))
        self.assertLess(self.RUN.index("`python tools/carry.py fetch`"), said[0], "in the cloud there is no run")
        self.assertIn("One and never a second", self.RUN)
        self.assertLess(len(self.RUN), 15000, "it is read again after every compaction")

    def test_an_answer_is_used_before_its_question_is_closed(self):
        """`--answer` and `write` take only a question that is not closed yet."""
        said = self.item("answered")
        at = [said.index(piece) for piece in ("question.py show", "question.py write", "--answer <Q-id>", "question.py close")]
        self.assertEqual(at, sorted(at))
        for example in self.examples:
            then = example["then"].lower()
            for used in ("question.py write", "--answer <q-id>"):
                self.assertTrue(used not in then or then.rindex(used) < then.rindex("close th"), example["title"])

    def test_no_answer_is_lost_and_only_rules_of_theirs_go_onto_their_pages(self):
        """An answer was closed unread as out of date, "I don't know" stood on a page as a rule, and a parrot before it had a yes."""
        asks = self.RUN.split("\n## Instead of asking\n")[1].split("\n## ")[0]
        self.assertIn('`python tools/question.py close <Q-id> --take-back --outcome "<why>"`', asks)
        self.assertNotIn("--take-back", self.item("answered"))
        self.assertIn("Take it back", self.item("answered"))
        self.assertIn("`--leave-out <field>`", self.item("answered"))
        self.assertIn("`--leave-out <field>`", self.first["then"])
        for rule in ("What still needs the yes to a request gets no `into`", "Say nothing of other cards", "Look at the list right before `ask`"):
            self.assertIn(rule, asks)

    def test_a_wish_that_has_to_wait_is_taken_up_and_a_draft_remembers_it(self):
        """One about a number lay for 24 minutes, and the page said all the time that it comes next."""
        said = self.item("wish")
        for rule in ("is taken up at once too", "made with `--waits-for T-0004`", "why it waits and until when"):
            self.assertIn(rule, said)

    def test_the_building_begins_at_the_yes_to_the_plan_whatever_else_they_wish_then(self):
        """Two wishes came half a minute after the yes. They were asked about, the plan was changed by them, a second yes was asked for, and the first
        test of the game was begun thirteen minutes late. In another game what they said of the sketch was built as it had been, and then built again."""
        self.assertIn("Said before the first builder began, as of the sketch: the `tech-lead` agent changes the plan by it first", self.item("wish"))
        self.assertIn("Later the building does not wait for it: each point is a draft", self.item("wish"))
        self.assertIn("a yes that came holds, and building begins without asking again", self.item("wish"), "nine seconds lay between the two")
        self.assertIn("Meanwhile `build` names the tests of its first ticket. After a yes without new words `build` that", self.item("plan"))
        self.assertIn("On plan=yes without words: T-0002 is in ready already", self.plan["then"])

    def item(self, kind):
        return self.RUN.split("\n**%s**: " % kind)[1].split("\n**")[0].split("\n## ")[0]

    def test_only_one_choice_is_the_yes_to_a_plan(self):
        """The tools tell the yes by it (tools/whats_next.py). Any other answer, closed or not, lets nobody build."""
        self.assertEqual([(f["id"], [c["id"] for c in f.get("choices", [])]) for f in self.plan["fields"]], [("sketch", []), ("plan", ["yes", "change"])])
        self.assertIn("only the choice `yes` of its field `plan`", self.item("plan"))
        self.assertNotIn("counts as the yes", self.RUN + self.plan["then"])
        self.assertIn('question.py answer <Q-id> drafts/yes.json` with {"plan": {"choice": "yes", ', TEXTS["/gate"], "typed without a run, it would be asked for again")
        self.assertIn("## First numbers, chosen for you", self.plan["text"])

    def test_with_a_no_to_a_request_the_plan_that_went_with_it_is_saved_too(self):
        self.assertIn("the file of every request, every ticket and every experiment that these lines name", " ".join(read(".claude/skills/refine-request/SKILL.md").split()))

    def test_what_the_person_gives_up_in_an_answer_names_that_answer(self):
        """In a run the tools refuse it without: the draft would stay, and the list would name it again after every answer."""
        self.assertIn("their click has done that (`decides`)", self.item("answered"))
        self.assertIn('"decides": ["give-up T-0004"]', read(".claude/skills/run-studio/examples.md"))

    def test_the_first_form_marks_the_parts_with_the_clicks_and_no_agent_does(self):
        """Claude Code stopped the command that wrote a part down as done for the person, and the stage could not end."""
        parts = {p["id"]: p["stage"] for p in json.loads(read("catalog/game-map.json"))["parts"]}
        does = {one for f in self.about_a_new_game for c in f.get("choices", []) for one in c.get("decides", []) if one != "approve"}
        named = {one.split()[1] for one in self.first["about"] + self.missing["about"]} - {"concept"}
        self.assertEqual({one for one in does if one.startswith("needed ")}, {"needed " + p for p in named})
        self.assertEqual({one for one in does if one.startswith("done ")}, {"done " + p for p in named if parts[p] == "concept"})
        for kind in ("request", "experiment"):
            self.assertRegex(self.item(kind), r"a question about it, .*giv(e|ing) it up")

    def test_nothing_that_the_person_has_said_is_dropped_on_the_way(self):
        """What takes an item off the list comes last, for after a compaction the list is all that is left of it."""
        for kind, said in (("bug", "step 2 last"), ("sent-back", "Open all of them before you write one out"), ("concept", "`python tools/wish.py list --all`"),
                           ("answered", "What they say beyond the question is lost unless you put it somewhere now")):
            self.assertIn(said, self.item(kind), kind)
        self.assertIn("such as a change that you have put aside, goes into a question", TEXTS["/build"], "there is no report in a run")

    def test_the_yes_to_a_request_is_not_asked_for_a_second_time_as_rules(self):
        """Six requests had their yes, and half of their tickets waited for another one, to the same words in the spec."""
        self.assertIn("What a request with their yes says goes into the spec at once", self.RUN)
        self.assertIn("The yes to a request is that sign-off for all that its record says", read(".claude/agents/tech-lead.md"))
        self.assertIn("each rule of `docs/spec.md` that it changes or adds", read(".claude/skills/refine-request/SKILL.md"))

    def test_what_was_not_good_enough_becomes_a_draft_of_the_same_part(self):
        """tools/whats_next.py holds the second playing back by the part alone. Without it the same thing was to be played again, unchanged."""
        for kind in ("play", "finished"):
            self.assertRegex(self.item(kind), r"a draft with their words and that part\b", kind)

    def test_only_an_answer_ends_a_ticket_to_play(self):
        """What the person says unasked after playing names no question, and tools/ticket.py takes no `done` without one in a run."""
        self.assertNotIn("step 5", self.item("wish"))
        self.assertIn("Whether it is done, the item `play` asks", self.item("wish"))
        self.assertIn("each yes with `done T-0001`", self.item("play"))
        self.assertIn("`done` takes `--answer <Q-id>` there", TEXTS["/playtest"])

    def test_the_words_with_a_no_in_the_conversation_become_a_wish_too(self):
        said = " ".join(read(".claude/skills/refine-request/SKILL.md").split("- Reject: ")[1].split("\n5. ")[0].split())
        for piece in ("`--reason ' <their exact words>'`", "names the wish", "`python tools/wish.py take <W-id> --answer"):
            self.assertIn(piece, said)

    def test_the_pictures_are_drawn_asked_about_and_built_after(self):
        """The person saw their game after half an hour for the first time, and then it was rectangles on a dark window."""
        designer = TEXTS["designer"]
        self.assertIn("You never write or rewrite them, not even a draft", designer, "the pictures change nothing about that")
        self.assertIn("## Three pictures of how the game may look", designer)
        self.assertIn("`python tools/drafts.py show <game> a b c`", designer)
        self.assertIn("seen from the same side", designer, "one plan has to hold for all three")
        self.assertEqual([c["id"] for c in self.look["fields"][0]["choices"]], ["a", "b", "c", "none"])
        self.assertIn("goes by the picture that you suggest", self.item("drafts"))
        self.assertIn("as `drafts` has it", self.item("start"))
        self.assertIn("the id `later`", self.item("request"), "whats_next.py knows this choice by its id alone")
        for piece in ("The first ticket that puts something on the screen gives it that look at once", "what the picture shows that the game does not have",
                      "When there is none at all, go by the words under Look"):
            self.assertIn(piece, TEXTS["tech-lead"])
        self.assertIn('"Three pictures of the look" in the `walk-the-map` skill', TEXTS["/new-game"])

    def test_the_studio_says_itself_what_would_do_a_game_good_and_the_person_clicks(self):
        """They have never made a game, and sat before an empty field when all that was planned was built."""
        task = TEXTS["designer"].split("\n## A look with fresh eyes\n")[1].split("\n## ")[0]
        for rule in ("at most two points", "What could be said of any game", "Always name the file", "so that somebody else can check it in the picture",
                     '"nothing that is worth their time" is a good answer too', "Never say that the game is fun", "You write nothing into the game's folder",
                     "`python tools/godot_run.py picture <game> <your folder>/a.png --played`"):
            self.assertIn(rule, task)
        named = {command for command in code(task) if command.startswith("python tools/") and " list" in command}
        self.assertEqual({command.split()[1] for command in named}, {"tools/wish.py", "tools/request.py", "tools/ticket.py", "tools/question.py"}, "what they have said already")
        self.assertIn("as its line says", self.item("look"))
        self.assertIn("also beside a gate's card", self.item("look"), "else the one who holds to \"no question beside a card\" asks nothing, and the list names it for ever")
        self.assertIn("what its line says holds the game back", self.item("next"), "the line also names what was put off, and that is asked about")
        *points, own = self.good["fields"]
        self.assertLessEqual(len(points), 2)
        for n, field in enumerate(points, 1):
            self.assertEqual(([c["id"] for c in field["choices"]], field["suggest"], field["words"]), (["yes", "leave"], "yes", "may"))
            self.assertTrue(field["help"].startswith("Now: "), "what one sees in the picture")
            self.assertEqual([c["decides"] for c in field["choices"]], [["approve R-000%d" % n], ["give-up R-000%d" % n]], "the click is the yes, and nobody asks again")
        self.assertEqual((own.get("choices"), own["must"], own["words"]), (None, False, "may"), "one click takes all, also when they have noticed nothing")
        self.assertEqual((self.good["play"], self.good["about"]), ("game", ["frog suggestions"]))
        self.assertIn("without a second yes", self.good["then"])

    def test_a_sketch_is_made_quickly_played_and_thrown_away(self):
        """Its builder has a quarter of an hour, so its order is short and says first what tells whether the game can be played."""
        order = TEXTS["a sketch"]
        self.assertLess(len(order), 6000, "it is read against the clock")
        at = [order.index(piece) for piece in ("Assets/Sim/StandIn.cs`. Only the rules", "tools/sketch.py try <copy>", "tools/drafts.py chosen <game> --wait 240",
                                               "Assets/Art/", "**View, words and sounds", "dotnet build", "godot_run.py picture <copy> --tape", "worktree.py save", "T-#### review")]
        self.assertEqual(at, sorted(at))
        self.assertIn("goes by `.claude/skills/build/sketch.md`", TEXTS["builder"])
        way = TEXTS["/build"].split("\n## A sketch\n")[1].split("\n## ")[0]
        for piece in ("no `qa`, no `reviewer` and no landing", "and not a second time", "T-0001 done`"):
            self.assertIn(piece, way)
        # One could be played after 18 minutes and was handed over after an hour: three goes for a picture of a late moment, and a second builder for a market stall
        for text, pieces in ((way, ("One that is there is enough", "One from before its last change does, too", "What one can play to the end and read is theirs at once", "Only what keeps somebody from playing it to the end or from reading it",
                                    "what is not beautiful yet")),
                             (order, ("what cannot be played to the end or read", "only not beautiful yet", "the studio makes a new one itself")),
                             (TEXTS["tech-lead"], ("what is not beautiful yet",))):
            for piece in pieces:
                self.assertIn(piece, text)
        for text in (way, order):
            self.assertIn("longer than three minutes", text, "no second go for a picture")
        self.assertNotIn("like it", way)
        self.assertIn('"A sketch" in `/build`', self.item("sketch"))
        self.assertIn("a second sketch", self.item("wish"))
        self.assertIn('"A sketch" in `/build`', TEXTS["/new-game"])
        self.assertIn("`python tools/worktree.py remove --project-dir <game> T-0001` takes its copy away", TEXTS["/gate"])

    def test_nobody_builds_or_tests_again_what_every_new_game_has(self):
        """The frog and the owl had tickets for a pause, for sounds and for the best number. Now each game begins with them."""
        for text, pieces in (("builder", ("Write none of this a second time", "`python tools/kit.py <copy> stage frame best inputsource`", "`python tools/kit.py <copy> space`", "`Frame.Wear`", "`Best.Take`", "pictures and sounds the ticket asks for in `Assets/`, `Assets/ABOUT.txt`", "godot_run.py sounds <copy>",
                                          "all of it is in your copy under the game's own names", "A game without `Assets/Game/Kit` is older")),
                             ("a sketch", ("`python tools/kit.py <copy> stage words sounds`", "a `Tune` in the mood", "`Frame.Wear`", "`Best.Take(points)` once", "`Assets/ABOUT.txt`")),
                             ("qa", ("the pause with its settings, the best score, the gamepad, faults of sounds. Never write one of those again", "`python tools/kit.py <copy> everygame`", "picture <copy> --played",
                                     "with the sketch's stand-in in `SimTests/StandIn.cs`", "`Played`", "godot_run.py sounds <copy>")),
                             ("designer", ("Only where they say `No round was played` do you see ten seconds of somebody who looks at nothing",)),
                             ("reviewer", ("something that every game has built a second time",))):
            for piece in pieces:
                self.assertIn(piece, TEXTS[text], text)
        layer = self.text_of(LAYER)
        for there in ("static void Wear(Color paper, Color ink, Color glow)", "static bool Take(int points"):
            self.assertIn(there, layer)
        self.assertIn('becomes StandIn', self.text_of(GAME + "SimTests/Measure.cs"), "qa reads there how")
        self.assertIn("static int Played(string", self.text_of(GAME + "Assets/Tests/EveryGame.cs"))
        self.assertNotIn("C# program", TEXTS["designer"], "the stand-in's round is made by a tool")

    def test_the_plan_is_written_from_the_sketch_and_the_words_about_it(self):
        lead = TEXTS["tech-lead"]
        for piece in ("Their pages and their words go before what the sketch does, and so does the picture that they have chosen", "What it has only because it was quick, you leave out",
                      "**The first piece is the sketch made firm.**", "it names the sketch (T-0001) and does not tell the game again", "What is different from the sketch, three at most"):
            self.assertIn(piece, lead)
        self.assertIn("Go on from it and write nothing anew that is there", TEXTS["builder"])
        self.assertIn("when the person has chosen another one than the sketch was made from, the game looks like theirs", TEXTS["builder"])
        self.assertIn('T-0001, the sketch" -m "<the builder', TEXTS["/build"])  # what it says would be gone with the conversation that heard it
        self.assertIn('git log -1 --grep "^<slug>: T-0001, the sketch"', lead)
        self.assertEqual(self.plan["play"], "sketch")
        self.assertIn("after a sketch `play` and the field `sketch`", self.item("plan"))

    def test_a_story_has_something_to_do_and_a_moment_that_counts(self):
        """Two test games were beautiful, and one walked and pressed the same key. The moment that their people loved was asked about after three hours."""
        into = {f.get("into"): f for f in self.about_a_new_game}
        self.assertIn("one moment", into["docs/design.md#Feel notes"]["label"])
        self.assertIn('under "Feel notes" in docs/design.md', read("catalog/game-map.json").replace('\\"', '"'))
        self.assertNotIn("docs/kill-criteria.md#Time and effort", into, "the same as the size: both people gave the same answer twice")
        self.assertIn("when do you stop", into["docs/concept.md#Scope"]["label"])
        for text, pieces in (("tech-lead", ("stands under Feel notes in `docs/design.md`", "the ticket that brings it, mostly a piece of its own soon after the first one, has a criterion", "what was fetched is seen going into its place", "A table with a row for each half minute",
                                            "One law of its world", "the hands can do", "the card at the end comes only when one leaves", "where the horizon lies")),
                             ("a sketch", ("the one moment they should remember", "the end comes when one leaves")),
                             ("designer", ("in three kinds", "what did my hands do", "Which half minute would I skip?")),
                             ("builder", ("no two neighbours are the same", "Whoever speaks has a face"))):
            for piece in pieces:
                self.assertIn(piece, TEXTS[text], text)

    def test_what_a_story_needs_does_no_harm_to_a_racer_or_a_puzzle(self):
        """Pieces of a puzzle that mean the same and look different cannot be read, and a camera that leaves who is steering costs the round."""
        for text, pieces in (("builder", ("means nothing to the rules, such as a house or a tree, comes in three kinds", "looks the same each time", "only while one has nothing to steer")),
                             ("designer", ("not a piece of a puzzle, comes in three kinds",)),
                             ("tech-lead", ("when the picture has them: how tall", "In three dimensions a far goal", "the picture shows all that changes in it. In a story what was fetched",
                                            "each half minute of what these tickets build")),
                             ("a sketch", ("meet the moment to remember", "houses and trees differ"))):
            for piece in pieces:
                self.assertIn(piece, TEXTS[text], text)
        self.assertNotIn("neighbours look different", TEXTS["a sketch"])
        self.assertLessEqual(max(len(example["fields"]) for example in self.examples if example is not self.world), 3)

    def test_the_example_questions_can_be_asked_as_they_stand(self):
        import question
        import wish
        named, = {c["wish"] for f in self.first["fields"] for c in f["choices"] if "wish" in c}
        with mock.patch.object(wish, "new_id", return_value=named):
            wish.make("studio", "a frog that crosses a road, my kid should be able to play it", "new-game")
        for example in self.examples:
            with self.subTest(example["title"]):
                self.assertRegex(question.ask("frog", example, self.frog), question.QUESTION_ID)

    def test_an_example_suggests_leaves_room_and_says_what_each_choice_means(self):
        for example in self.examples:
            self.assertTrue(example["about"] and all(one.startswith("frog ") for one in example["about"]))
            self.assertNotRegex(example["title"] + example["text"], r"\b[TREC]-?\d|\.py|\.md", "an id or a file, in what the person reads")
            for field in example["fields"]:
                if "picture" in field:  # a place of the game: question.py knows that it needs no answer and has room for words
                    self.assertFalse({"must", "words"} & set(field), field["id"])
                    continue
                if "choices" not in field:  # only room for their words, and nothing that could be suggested
                    self.assertEqual((field["must"], field["words"]), (False, "may"), field["id"])
                    continue
                self.assertIn(field["suggest"], [c["id"] for c in field["choices"]], field["id"])
                self.assertEqual((field.get("words"), [c for c in field["choices"] if not c["means"]]), (None if example is self.world else "may", []), field["id"])

    def test_the_first_questions_ask_for_all_that_the_first_stage_needs(self):
        """Each part of it, and each of them in the place where the map looks for the answer."""
        parts = json.loads(read("catalog/game-map.json"))["parts"]
        first = [p for p in parts if p["stage"] == "concept"]
        about = self.first["about"] + self.missing["about"]
        self.assertLessEqual({"frog " + p["id"] for p in first}, set(about))
        self.assertLessEqual(set(about) - {"frog concept"}, {"frog " + p["id"] for p in parts})
        into = [field["into"] for field in self.about_a_new_game if "into" in field]
        self.assertEqual(len(into), len(set(into)), "two answers under one heading")
        for part in first:
            self.assertTrue([place for place in into if place.split("#")[0] in part["answered_in"] and '"%s"' % place.split("#")[1] in part["answered_in"]], part["id"])
        for place in into:
            page, heading = place.split("#")
            self.assertIn("\n## %s\n" % heading, (self.frog / page).read_text(encoding="utf-8"))
        yes = self.first["fields"][-1]["choices"][0]  # nobody can tell from a list what a first version needs, so the yes marks it, and says what that is
        self.assertEqual({"frog " + one.split()[1] for one in yes["decides"][1:]}, set(self.first["about"]) - {"frog concept"} - {"frog " + p["id"] for p in first})
        for said in ("one whole round", "good controls", "read while playing", "a first look", "sounds"):
            self.assertIn(said, yes["means"], "marked, and not said where they click")

    def test_the_first_form_reads_back_what_was_said_and_asks_once_when_to_stop(self):
        """Three of twelve questions were about giving up, before there was anything, and the first one asked for what they had just written."""
        first, = [f for f in self.first["fields"][:1]]
        self.assertEqual((first["label"], first["suggest"]), ("This is your game, as you have said", "yours"))
        self.assertNotIn("Nothing to do", first["help"], "the page takes no form in which it is not clicked")
        about = lambda part: [f["id"] for f in self.about_a_new_game if any("done " + part in c.get("decides", ()) for c in f.get("choices", ()))]  # noqa: E731
        self.assertEqual((about("size-and-platform"), about("kill-criteria")), (["scope"], ["scope"]))
        self.assertNotIn("Who is it for", json.dumps(self.about_a_new_game), "their sentence says it: my kid should be able to play it")
        self.assertIn("What their first sentence answers is read back, not asked", self.item("concept"))

    def test_the_message_to_the_phone_says_what_the_card_says(self):
        """It said "decide the slice gate". The words come from tools/calls.py now, and tests/test_rr_call.py reads them."""
        self.assertIn('A PushNotification only when the list begins with "Worth a call", with its words as they stand.', self.RUN)
        self.assertEqual(self.RUN.count("PushNotification"), 1)

    def test_the_first_form_ends_with_the_first_decision(self):
        """A card about the same words came two minutes later, and whoever had gone away found it after hours."""
        last = self.first["fields"][-1]
        self.assertEqual((last["gate"], last["label"], last["suggest"]), ("concept", "Shall the studio begin with this game?", "yes"))
        self.assertEqual([(c["label"], c.get("decides", [""])[0]) for c in last["choices"]], [("Yes, begin", "approve"), ("Not yet", "")])
        self.assertEqual([f["id"] for f in self.first["fields"] if "gate" in f], [last["id"]])
        self.assertIn("last the decision about the stage (`gate`)", self.item("concept"))
        self.assertIn("without `gate`", self.first["then"])

    def test_what_the_checks_of_a_new_game_have_skipped_is_told_also_when_no_brief_comes(self):
        """It stood in the brief of the first stage, and the first form has none."""
        self.assertIn("when the first form held that decision, into the text of the question about the plan", TEXTS["/new-game"])
        self.assertIn("the first stage is mostly decided in the first form already, and no brief comes then", TEXTS["/gate"])

    def test_the_idea_of_a_new_game_is_the_wish_and_no_copy_of_it(self):
        self.assertIn("a choice whose `wish` names", self.RUN.split("\n**concept**: ")[1].split("\n")[0])
        hook, = [f for f in self.first["fields"] if f.get("into") == "docs/concept.md#Hook"]
        self.assertIn("wish", next(c for c in hook["choices"] if c["id"] == hook["suggest"]))

    def test_the_commands_in_the_examples_are_read_by_their_tools(self):
        lines = [line for example in self.examples for line in re.findall(r"`python tools/(.*?)`", example["then"])]
        self.assertGreater(len(lines), 4)
        for line in lines:
            tool, *words = shlex.split(filled(line))
            with self.subTest(line):
                read_as, said = ask(tool.removesuffix(".py"), words)
                self.assertIsNotNone(read_as, said)

    def test_every_other_skill_says_where_a_run_asks(self):
        for name in ("bug", "build", "experiment", "gate", "map", "new-game", "playtest", "refine-request", "request", "run-experiment", "walk-the-map"):
            self.assertIn("In a run (`/run-studio`)", read(f".claude/skills/{name}/SKILL.md"), name)


# ------------------------------------------------------------ what has to be said
class SaidTests(Words):
    def test_what_is_decided_is_committed_too(self):
        """The line in the log is lost with the next machine, or with the next `git reset`, until git has it."""
        for name, written in (("/gate", "--type gate.decided"), ("/playtest", "--type note"), ("/bug", "--type bug.reported"), ("/build", "T-0001 blocked`"),
                              ("/build", "--type bug.fixed")):
            self.assertIn("`git commit ", TEXTS[name].split(written)[1], name)
        self.assertIn("A click on the dashboard commits nothing.", TEXTS["CLAUDE.md"])

    def test_a_long_command_is_given_its_time(self):
        """Claude Code ends a command after two minutes and one in the background after thirty, unless the call says otherwise."""
        for text, said in TEXTS.items():
            lines = re.sub(r"```\w*\n.*?```", "", said, flags=re.S).splitlines()  # what the person types in a window of their own has no limit
            for started, limit, again in ((r"`python (tools/godot_run\.py play |tests/side_by_side\.py`)", "`timeout: 7200000`", "same time limit"),
                                          (r"`python tools/(worktree\.py land |checks\.py \S+ --godot`)", "`timeout: 600000`", "")):
                there = [line for line in lines if re.search(started, line)]
                for line in there:
                    self.assertTrue(limit in line or again and again in line or f"{limit}, here and below" in there[0], f"{text}: {line[:120]}")

    def test_the_page_that_is_read_first_does_not_contradict_the_others(self):
        page = TEXTS["CLAUDE.md"]
        self.assertIn("but for the numbers of an experiment, which `qa` applies with the tool", page)
        self.assertIn("`dotnet run --project <game>/SimTests`", page)
        self.assertEqual([line for line in SPANS if line.startswith("dotnet ") and not re.match(r"dotnet run --project <(game|copy)>/SimTests\b", line)],
                         ["dotnet build <copy>/Game.csproj -v q"], "a sketch has no checks, and Godot takes minutes to say what does not build")
        for name in ("concept.md", "design.md", "direction.md", "kill-criteria.md"):
            for text in ("CLAUDE.md", "tech-lead"):
                self.assertIn(f"`docs/{name}`", TEXTS[text], text)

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
        names = [f".claude/agents/{name}.md" for name in AGENTS] + [f".claude/skills/{name}/SKILL.md" for name in COMMANDS] + ["CLAUDE.md", ".claude/skills/build/sketch.md"]
        for name in names:
            raw = (REPO / name).read_bytes()
            self.assertEqual((raw[:3] == b"\xef\xbb\xbf", b"\r" in raw, raw[-1:], b"\xe2\x80\x94" in raw), (False, False, b"\n", False), name)
        self.assertLessEqual(len(TEXTS["CLAUDE.md"].splitlines()), 60, "it is read at every start")


if __name__ == "__main__":
    unittest.main()
