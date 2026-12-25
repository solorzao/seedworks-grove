"""The facts in the documents: files, commands, controls, events, environment variables.

Controls: none of its own; it holds what CONTROLS.md says of every one of them. Principles: P5 (a claim
without a trace is not accepted), P3 (enforce, don't ask).

No test can judge whether a document reads well. These catch the cheap failures: a file that is not
there, an option that a tool does not have, a control that the code names and the table does not, an event
that nobody wrote down. Where a sentence promises something, such as that only the person decides, the guards and the
tools themselves are asked. Nothing here needs Godot or dotnet, or writes a file but in a temporary folder.
"""
import ast
import contextlib
import functools
import importlib
import io
import json
import os
import re
import subprocess
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "godot-game"
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "hooks"), str(ROOT / "tests")]
import checks  # noqa: E402
import factory_common  # noqa: E402
import protect_tests  # noqa: E402
import studio_case  # noqa: E402
import studio_events  # noqa: E402
import ticket  # noqa: E402

README, CONTROLS, PLAYBOOK = "README.md", "CONTROLS.md", "PLAYBOOK.md"
LAYOUT, SEAMS = "docs/layout.md", "docs/engine-seams.md"
DOCUMENTS = (README, CONTROLS, PLAYBOOK, LAYOUT, SEAMS)

WHO_ASKS = "tools/factory_common.py says def not_the_person("
# Parts of the studio that are built at the same time as these documents. While one is not there, a test that needs it is
# skipped and names it. Once it is there it is held like everything else. When all of them are there, make this an empty
# tuple: test_nothing_is_still_to_come then says so.
COMING = (
    "CLAUDE.md", ".claude/settings.json", ".claude/agents/", ".claude/commands/build.md", ".claude/commands/bug.md",
    ".claude/commands/experiment.md", ".claude/commands/gate.md", ".claude/commands/map.md",
    ".claude/commands/new-game.md", ".claude/commands/playtest.md", ".claude/commands/request.md",
    ".claude/commands/verify-template.md", ".claude/skills/refine-request/", ".claude/skills/run-experiment/",
    ".claude/skills/walk-the-map/", "catalog/game-map.json", "catalog/godot/", "dashboard/",
    "hooks/budget_guard.py", "hooks/emit_event.py", "hooks/shell_guard.py", "hooks/shell_words.py",
    "tools/demo_events.py", "tools/demo_studio.py", "tools/experiment.py", "tools/game_map.py", "tools/godot_files.gd",
    "tools/godot_names.cs", "tools/godot_names.py", "tools/godot_picture.gd", "tools/new_game.py", "tools/request.py",
    "tools/studio_view.py", "tools/worktree.py",
    "templates/godot-game/README.md", "templates/godot-game/.gitignore", "templates/godot-game/Assets/Editor/",
    "templates/godot-game/bugs/", "templates/godot-game/tickets/", "templates/godot-game/requests/",
    "templates/godot-game/experiments/", "templates/godot-game/docs/",
    "tests/test_a_budget.py", "tests/test_a_emit.py", "tests/test_a_new_game.py", "tests/test_a_worktree.py",
    "tests/test_b_server.py", "tests/test_e_catalog.py", "tests/test_f_project_facts.py",
    "tests/test_g_ticket_links.py", "tests/test_godot_names.py", "tests/test_h_request_tool.py", "tests/test_i_c25.py",
    "tests/test_j_hook_failclosed.py", "tests/test_k_c27.py", "tests/test_k_experiment_tool.py",
    "tests/test_k_hook_experiments.py", "tests/test_l_c28.py", "tests/test_l_hook_map.py", "tests/test_l_map_schema.py",
    "tests/test_l_map_tool.py", "tests/test_l_part_labels.py", "tests/test_m_dashboard.py", "tests/test_m_page.py",
    "tests/test_m_ready_and_runs.py", "tests/test_n_settings.py", "tests/test_n_shell_guard.py",
    "tests/test_n_words_of_agents.py",
    "tools/godot_run.py edit", "tools/godot_run.py sync", WHO_ASKS,
    "tools/experiment.py says not_the_person(", "tools/game_map.py says not_the_person(",
    "tools/checks.py says DEFAULT = tuple(NAMES)", "tools/checks.py says not started in Godot",
    ".claude/commands/build.md says bug.fixed", "tools/worktree.py says STUDIO_OWN",
    "tools/factory_common.py says def own_game(", "hooks/protect_tests.py says C25",
    "hooks/protect_tests.py says .lmbake", "hooks/protect_tests.py says .remap", "templates/godot-game/.gitignore says /bugs/*/",
    "hooks/emit_event.py says PostToolBatch", ".claude/settings.json says PostToolBatch", "hooks/shell_guard.py says BY_HAND",
)

# Names that docs/engine-seams.md takes from Seedworks Studio or from Godot to compare with.
ELSEWHERE = ("PLAN.md", "BootPlayModeTests.cs", "TuningSourceTests.cs", "Assets/Editor/StudioSetup.cs", "test_a_factory.py")
# A number or a name in a document, and where the code has it. Each is a regular expression with that in brackets.
FACTS = (
    (README, r"runs in Godot ([\d.]+) ", "studio.json", r'"godot_version": "([\d.]+)"'),
    (README, r"\| Godot ([\d.]+), the \.NET build", "studio.json", r'"godot_version": "([\d.]+)"'),
    (README, r"the \.NET (\d+) SDK", "templates/godot-game/SimTests/SimTests.csproj", r"<TargetFramework>net(\d+)\."),
    (README, r"a number that begins with (\d+)", "templates/godot-game/SimTests/SimTests.csproj", r"<TargetFramework>net(\d+)\."),
    (README, r"`git --version` says (\d+)\.(\d+) or more", "tools/worktree.py", r"(?m)^GIT_NEEDED = \((\d+), (\d+)\)"),
    (README, r"`python --version` says ([\d.]+) or more", "tools/factory_common.py", r"# Python ([\d.]+) does not know that line"),
    (README, r"`claude --version` says ([\d.]+) or more", "tests/test_n_settings.py", r"seen in Claude Code ([\d.]+) on Linux"),
    (CONTROLS, r"tried with Claude Code ([\d.]+)\. ", "tests/test_n_settings.py", r"seen in Claude Code ([\d.]+) on Linux"),
    (PLAYBOOK, r"tried in Claude Code ([\d.]+),", "tests/test_n_settings.py", r"seen in Claude Code ([\d.]+) on Linux"),
    (README, r"F(\d) shows a line", "templates/godot-game/Assets/Game/InputSource.cs", r'"game_debug_toggle", Key\.F(\d)'),
    (README, r"F(\d) is slow motion", "templates/godot-game/Assets/Game/InputSource.cs", r'"game_slow_mo", Key\.F(\d)'),
    (README, r"F(\d) reports a bug", "templates/godot-game/Assets/Game/InputSource.cs", r'"game_bug_report", Key\.F(\d)'),
    (CONTROLS, r"(\d+) steps of play", "tools/checks.py", r'"--ticks=(\d+)"'),
    (CONTROLS, r"; (\d+) when that cannot be read", "hooks/budget_guard.py", r"(?m)^DEFAULT_BUDGET = (\d+)$"),
    (CONTROLS, r"believe it for (\d+) minutes", "tools/factory_common.py", r"(?m)^_MARK_HOLDS = (\d+) \* 60\b"),
    (PLAYBOOK, r"The mark counts for (\d+) minutes", "tools/factory_common.py", r"(?m)^_MARK_HOLDS = (\d+) \* 60\b"),
    (CONTROLS, r"An edit that the `deny` list stops leaves (no) line in the log", "tests/test_n_settings.py",
     r"(no) control\.blocked is written"),
    (LAYOUT, r"its first (\d+) characters", "hooks/emit_event.py", r"(?m)^COMMAND_SHOWN = (\d+)\b"),
    (LAYOUT, r"worktree\.py (\w+) --project-dir <game> T-0001` makes its copy", "tools/worktree.py", r"(?m)^(\w+) +makes the copy"),
    (LAYOUT, r"is called `(\.\w+-)` and a number", "tools/worktree.py", r'(?m)^GONE = "([^"]+)"'),
    (LAYOUT, r"both save with `python tools/worktree\.py (\w+) ", "tools/worktree.py", r"(?m)^(\w+) +commits everything in the copy"),
    (LAYOUT, r"or yes: `python tools/worktree\.py (\w+) ", "tools/worktree.py", r"(?m)^(\w+) +records the yes"),
    (LAYOUT, r"worktree\.py (\w+) --project-dir <game> T-0001` leads here", "tools/worktree.py",
     r"(?m)^(\w+) +brings the ticket into the game"),
    (LAYOUT, r"and this one already as `(\w+)`", "tools/worktree.py", r'now = "(\w+)" if file\.stem == copy\.ticket'),
    (LAYOUT, r"keep the games of both, (each in its own) `\{ \}` with a comma between them", "tools/new_game.py",
     r'keep the games of both, (each in its own) "\s+"\{ \} with a comma between them'),
    (SEAMS, r"a port of its own, (\d+)", "dashboard/server.py", r'"--port", type=int, default=(\d+)'),
    (SEAMS, r"starts Godot (\d+) times in each", "tools/godot_run.py", r'"--times", type=int, default=(\d+)'),
    (SEAMS, r"machine of GitHub's does (\d+) of each", ".github/workflows/windows.yml", r"crashes templates/godot-game --times (\d+)"),
)
# Programs that the documents name and the studio does not hold; the studio's folder after `git clone`, and a game to put in.
NOT_OURS = ("git", "claude", "cat", "sed", "tee", "seedworks-grove", "my-game")
STUDIO_FOLDERS = ("tools/", "hooks/", "dashboard/", "catalog/", "templates/", "tests/", "docs/", ".claude/")
A_FILE = re.compile(r"(?:[\w.<>*-]+/)+[\w.<>*-]*|[\w-]+\.(?:py|md|json|jsonl|cs|gd|html|csproj|godot|tscn|png|txt)")
UNITY = re.compile(r"unity|\.prefab|\.meta\b|playmode|editmode|scriptableobject|monobehaviour|\.asmdef|library/studioplay"
                   r"|streamingassets|batchmode|render pipeline", re.I)
EVENT_TYPE = re.compile(r"(?:project|map|ticket|request|experiment|gate|bug|tool|agent|check|control|budget)"
                        r"\.(?!(?:godot|binary|md|py|json)\b)[a-z]+(?:_[a-z]+)*|note")


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def flat(rel):
    """A document without its line ends, to look for a sentence."""
    return " ".join(read(rel).split())


def listed(names):
    """The names as a document lists them: `a`, `b` and `c`."""
    names = ["`%s`" % name for name in names]
    return " and ".join([", ".join(names[:-1])] * (len(names) > 1) + names[-1:])


def git(*args, fine=(0,)):
    """What git says of this studio. Without git, or in a folder that it does not know, the test that asks is left out."""
    try:
        ran = subprocess.run(["git", *args], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError as e:
        raise unittest.SkipTest("git cannot be asked: %s" % e)
    if ran.returncode not in fine:
        raise unittest.SkipTest("git cannot be asked: %s" % ran.stderr.strip())
    return ran


def has_come(entry):
    """Is this entry of COMING there: a file, a folder, a command that a tool did not have before, or a text in a file?"""
    name, _, more = entry.partition(" ")
    if more.startswith("says "):
        return (ROOT / name).is_file() and more[len("says "):] in read(name)
    return (ROOT / name).exists() and (not more or help_of(name, more)[0])


def still_to_come(rel):
    """The entry of COMING that `rel` waits for, or None. A folder waits for what is coming into it."""
    for path in COMING:
        if not has_come(path) and (rel == path or path.endswith("/") and (rel + "/").startswith(path)
                                   or rel.endswith("/") and path.startswith(rel) and not (ROOT / rel).exists()):
            return path
    return None


def waiting_for():
    return [entry for entry in COMING if not has_come(entry)]


def fenced(text):
    """[(language, the lines of the block)] of a document."""
    return [(kind, body.split("\n")) for kind, body in re.findall(r"(?ms)^```(\w*)\n(.*?)\n```$", text)]


def prose(text):
    """The document without its blocks of code."""
    return re.sub(r"(?ms)^```\w*\n.*?\n```$", "", text)


def spans(text):
    """What stands between backticks, blocks of code left out."""
    return re.findall(r"`([^`\n]+)`", prose(text))


def section(text, heading):
    """The text under a heading, up to the next heading of the same or a higher level."""
    level = len(heading) - len(heading.lstrip("#"))
    found = re.search(r"(?ms)^%s$(.*?)(?=^#{1,%d} |\Z)" % (re.escape(heading), level), text)
    return found.group(1) if found else ""


def rows(text):
    """The rows of every table in the text, without the head: lists of cells."""
    got = []
    for table in re.findall(r"(?m)(?:^\|.*\|$\n?)+", text):
        lines = table.strip().split("\n")
        got += [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[2:]]
    return got


def tree(lines):
    """{path: comment} of a drawn folder: two blanks for each level, two or more before a comment."""
    got, above, last = {}, [], None
    for line in lines:
        found = re.fullmatch(r"((?:  ){0,5})(\S+)(?: {2,}(.*))?", line)
        if not found:  # a comment that goes on in the next line
            got[last] += " " + line.strip()
            continue
        depth, name = len(found.group(1)) // 2, found.group(2)
        del above[depth:]
        last = "".join(above) + name
        got[last] = found.group(3) or ""
        above.append(name)
    return got


@functools.lru_cache(maxsize=None)
def code_files():
    """The studio's own programs: hooks, tools and the dashboard."""
    return tuple(p for folder in ("hooks", "tools", "dashboard") for p in sorted((ROOT / folder).rglob("*.py")))


@functools.lru_cache(maxsize=None)
def corpus():
    """Everything the studio is made of but its documents and tests, as one text."""
    got = [read(name) for name in ("studio.json", ".gitignore", ".gitattributes")]
    for folder in ("hooks", "tools", "dashboard", ".claude", "templates", "catalog"):
        for p in sorted((ROOT / folder).rglob("*")):
            if p.is_file() and p.suffix in (".py", ".md", ".json", ".cs", ".gd", ".html", ".csproj", ".godot", ".tscn"):
                got.append(p.relative_to(ROOT).as_posix() + "\n" + p.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(got)


def rel(path):
    return path.relative_to(ROOT).as_posix()


def _keys(node, inside, seen=()):
    """The names of the fields that an expression given as `data` can hold, as far as they can be read off."""
    def of(*nodes):
        return set().union(*(_keys(n, inside, seen) for n in nodes))
    if isinstance(node, ast.Dict):
        return ({k.value for k in node.keys if isinstance(k, ast.Constant)}
                | of(*(v for k, v in zip(node.keys, node.values) if k is None)))  # {**more}
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "dict":
        return {k.arg for k in node.keywords if k.arg} | of(*node.args)
    if isinstance(node, ast.IfExp):
        return of(node.body, node.orelse)
    if isinstance(node, ast.BoolOp):
        return of(*node.values)
    if isinstance(node, ast.GeneratorExp) and isinstance(node.generators[0].iter, ast.Tuple):  # (k, v) for k, v in (("a", 1), ...)
        return {pair.elts[0].value for pair in node.generators[0].iter.elts if isinstance(pair, ast.Tuple)}
    got = set()
    if isinstance(node, ast.Name) and inside is not None and node.id not in seen:
        for n in ast.walk(inside):  # what the function puts into that name
            if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "update" and getattr(n.func.value, "id", "") == node.id:
                got.update(k.arg for k in n.keywords if k.arg)
                got.update(*(_keys(more, inside, seen + (node.id,)) for more in n.args))
            for target in n.targets if isinstance(n, ast.Assign) else ():
                if isinstance(target, ast.Name) and target.id == node.id:
                    got |= _keys(n.value, inside, seen + (node.id,))
                elif (isinstance(target, ast.Subscript) and getattr(target.value, "id", "") == node.id
                        and isinstance(target.slice, ast.Constant)):
                    got.add(target.slice.value)
    return got


def _words(node):
    """The texts that an argument can be: one, or both of "a" if ... else "b"."""
    if isinstance(node, ast.IfExp):
        return _words(node.body) + _words(node.orelse)
    return [node.value] if isinstance(node, ast.Constant) and isinstance(node.value, str) else []


@functools.lru_cache(maxsize=None)
def written():
    """{type: {file: the fields of its data}} of every event that the code writes, and that agents are told to write."""
    got = {}
    for path in code_files():
        if path.name.startswith("demo_"):  # pretend events
            continue
        module = ast.parse(path.read_text(encoding="utf-8"))
        owner, here, loose = {}, {}, set()
        for f in ast.walk(module):
            if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for n in ast.walk(f):
                    owner[n] = f  # the innermost one wins: ast.walk goes from the outside in
        for n in ast.walk(module):
            if not isinstance(n, ast.Call):
                continue
            called = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
            if called not in ("emit", "_emit", "_event", "note"):
                continue
            given = [a for a in n.args] + [k.value for k in n.keywords if k.arg == "data"]
            if called == "note":  # tools/worktree.py: every keyword is a field
                given.append(ast.Dict([ast.Constant(k.arg) for k in n.keywords], [k.value for k in n.keywords]))
            kinds = next((words for words in map(_words, given) if words and all(map(EVENT_TYPE.fullmatch, words))), [])
            fields = set()
            for a in given:
                fields |= _keys(a, owner.get(n))
            for kind in kinds:
                here.setdefault(kind, set()).update(fields)
            loose |= set() if kinds else fields
        for kind, fields in here.items():  # a file with one type of its own may name it in one place and hand the data to that
            got.setdefault(kind, {})[rel(path)] = fields | (loose if len(here) == 1 else set())
    for path in sorted((ROOT / ".claude").rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        for kind, rest in re.findall(r"emit --type ([a-z_.]+)([^`\n]*)", text):
            fields = set(re.findall(r'"([a-z_]+)\\?":', rest))
            got.setdefault(kind, {}).setdefault(rel(path), set()).update(fields)
    return got


@functools.lru_cache(maxsize=None)
def types_in_code():
    """{type: the files that name it}: also the ones that only read it."""
    got = {kind: set(files) for kind, files in written().items()}
    for path in code_files():
        for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and EVENT_TYPE.fullmatch(n.value):
                got.setdefault(n.value, set()).add(rel(path))
    return got


def event_rows():
    """[(type, "kept" or "trace", cell of the writers, cell of the fields)] of docs/layout.md."""
    log, got = section(read(LAYOUT), "## The event log"), []
    for heading, where in (("### Kept, in `log/events.jsonl`", "kept"), ("### Not kept, in `.studio/trace.jsonl`", "trace")):
        got += [(r[0].strip("`"), where, r[1], r[3]) for r in rows(section(log, heading))]
    return got


@functools.lru_cache(maxsize=None)
def variables():
    """{name of an environment variable: the files that read or set it}."""
    got = {}

    def is_environ(node):
        return getattr(node, "attr", getattr(node, "id", "")) == "environ"
    for path in code_files():
        for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(n, ast.Call):
                called = getattr(n.func, "attr", getattr(n.func, "id", ""))
                if called == "getenv" or called in ("get", "pop", "setdefault") and is_environ(getattr(n.func, "value", None)):
                    names = n.args[:1]
                elif called == "dict" and any(map(is_environ, n.args)) or called == "update" and is_environ(getattr(n.func, "value", None)):
                    names = [ast.Constant(k.arg) for k in n.keywords if k.arg]  # dict(os.environ, NAME="1")
            elif isinstance(n, ast.Subscript) and is_environ(n.value):
                names = [n.slice]
            for name in names:
                if isinstance(name, ast.Constant) and isinstance(name.value, str):
                    got.setdefault(name.value, set()).add(rel(path))
    for path in [ROOT / "CLAUDE.md"] + sorted((ROOT / ".claude").rglob("*")):  # what agents are told, and the settings
        if path.suffix in (".md", ".json") and path.is_file():
            for name in re.findall(r"\b(?:STUDIO|CLAUDE|GODOT)_[A-Z_]+\b|\bCLAUDECODE\b", path.read_text(encoding="utf-8")):
                got.setdefault(name, set()).add(rel(path))
    return got


def controls():
    """{id: cells} of the table in CONTROLS.md."""
    return {r[0]: r for r in rows(read(CONTROLS).split("\n## ")[0])}


def commands(text):
    """[(tool, subcommand or None, options)] of every command a document gives, blocks of code included."""
    got = []
    for line in re.findall(r"(?:python )?((?:tools|dashboard)/\w+\.py(?: [^`\n#]*)?)(?=[`\n#])", text + "\n"):
        words = line.replace("[", " ").replace("]", " ").split()
        sub = words[1] if len(words) > 1 and re.fullmatch(r"[a-z][a-z-]+", words[1]) else None
        got.append((words[0], sub, tuple(sorted({w.split("=")[0] for w in words[1:] if w.startswith("--")}))))
    return got


@functools.lru_cache(maxsize=None)
def help_of(tool, sub):
    """(did it take the subcommand, what it prints for --help)."""
    got = subprocess.run([sys.executable, str(ROOT / tool)] + ([sub] if sub else []) + ["--help"], cwd=str(ROOT),
                         capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    return got.returncode == 0, got.stdout


class Case(unittest.TestCase):
    maxDiff = None

    def judge(self, found):
        """found: [(what is wrong, the part that is still to come and would set it right, else None)].

        Fails on what nothing is coming for. Without any of that, a test that waits is skipped and says for what.
        """
        self.assertEqual(sorted({text for text, late in found if not late}), [])
        waiting = sorted({late for _, late in found if late})
        if waiting:
            self.skipTest("still to come: " + ", ".join(waiting))

    def wait_for(self, *entries):
        """Skip while one of these entries of COMING is not there."""
        late = [entry for entry in entries if still_to_come(entry)]
        if late:
            self.skipTest("still to come: " + ", ".join(late))

    def judge_when_all_is_here(self, problems):
        """For what can only be known once nothing is still to come."""
        if waiting_for():
            self.skipTest("still to come: " + ", ".join(waiting_for()))
        self.judge([(text, None) for text in problems])


class FileTests(Case):
    def test_every_file_and_folder_that_is_named_is_there(self):
        """Of the studio: it is there. Of a game: it is in the template, or some tool knows its name."""
        found = []
        for doc in DOCUMENTS:
            for span in spans(read(doc)):
                name = span.split("#")[0].removeprefix("<studio>/")
                if not A_FILE.fullmatch(name) or name in ELSEWHERE and doc == SEAMS:
                    continue
                of_game = name.startswith(("<game>/", "games/"))
                name = re.sub(r"^(?:<game>|games/<\w+>)/", "", name)
                plain = re.split(r"[<*]", name)[0]  # as far as it is written out
                bases = (ROOT, TEMPLATE, ROOT / "templates")
                if doc == README and "/" in name and not of_game:
                    bases = (ROOT,)  # its reader opens what it names, so a file of a game stands there with the game's folder
                if any((base / plain).exists() for base in bases) and plain:
                    continue
                if "/" not in name and list(ROOT.glob("*/" + name)) + list(TEMPLATE.rglob(name)):
                    continue
                late = still_to_come(plain) or still_to_come("templates/godot-game/" + plain)
                if late or name.startswith(STUDIO_FOLDERS) and not of_game:
                    found.append(("%s names %s, which is not there" % (doc, span), late))
                elif name.rstrip("/").split("/")[-1].split("<")[0].strip("*.") not in corpus():
                    found.append(("%s names %s, which nothing makes" % (doc, span), ", ".join(waiting_for())))
        self.judge(found)

    def test_the_tree_of_the_studio(self):
        drawn = tree(fenced(section(read(LAYOUT), "## The studio"))[0][1])
        found = [("%s is drawn and is not there" % name, still_to_come(name)) for name in drawn
                 if not (ROOT / name).exists() and name not in ("games/", "log/", "log/events.jsonl")]  # made with the first game
        for folder in sorted({n for n in drawn if any(m != n and m.startswith(n) for m in drawn)} - {"docs/", "log/"}):
            for p in sorted((ROOT / folder).iterdir()) if (ROOT / folder).is_dir() else ():
                name = rel(p) + ("/" if p.is_dir() else "")
                if p.name != "__pycache__" and not p.name.endswith((".tmp", ".local.json")) \
                        and not any(n == name or n.startswith(name) for n in drawn):
                    found.append(("%s is there and is not drawn" % name, None))
        self.judge(found)

    def test_the_controls_behind_a_program_are_those_in_its_head(self):
        """All of them for a hook. For a tool the table names the main ones, and its head can name more."""
        found = []
        for name, words in tree(fenced(section(read(LAYOUT), "## The studio"))[0][1]).items():
            drawn = set(re.findall(r"\bC\d+\b", words))
            if drawn and name.endswith(".py") and (ROOT / name).is_file():
                head = re.search(r"(?s)Controls?:(.*?)(?:Principles?:|\n\n)", ast.get_docstring(ast.parse(read(name))) or "")
                own = set(re.findall(r"\bC\d+\b", head.group(1))) if head else drawn
                if drawn - own or name.startswith("hooks/") and drawn != own:
                    found.append(("%s: the tree says %s, its head %s" % (name, sorted(drawn), sorted(own)),
                                  still_to_come("hooks/protect_tests.py says C25") if name.endswith("protect_tests.py") else None))
        self.judge(found)

    def test_everything_at_the_top_of_the_studio_is_drawn(self):
        drawn = tree(fenced(section(read(LAYOUT), "## The studio"))[0][1])
        top = {name.partition("/")[0] + ("/" if "/" in name else "") for name in git("ls-files", "-z").stdout.split("\0") if name}
        self.assertEqual(sorted(top - set(drawn)), [])

    def test_the_tree_of_a_game(self):
        drawn = tree(fenced(section(read(LAYOUT), "## A game"))[0][1])
        found = [("%s is drawn and is not in the template" % name, still_to_come("templates/godot-game/" + name))
                 for name in drawn if not (TEMPLATE / name).exists()]
        for folder in (TEMPLATE, TEMPLATE / "Assets"):
            for p in sorted(folder.iterdir()):
                name = p.relative_to(TEMPLATE).as_posix() + ("/" if p.is_dir() else "")
                if name not in drawn and p.name not in (".godot", ".studio") and p.suffix not in (".uid", ".import"):
                    found.append(("%s is in the template and is not drawn" % name, None))
        self.judge(found)

    def test_what_is_called_not_in_git_is_what_git_leaves_out(self):
        layout, found = read(LAYOUT), []
        later = [(r[0], True) for r in rows(section(layout, "## The studio"))]
        later += [(r[0], "Not in git" in r[2]) for r in rows(section(layout, "## A game"))]
        self.assertGreater(len(later), 5)
        for name, left_out in later:
            path = name.strip("`").replace("<game>", "templates/godot-game").replace("<session id>", "x")
            path = re.sub("[<>]", "", path) + ("x" if path.endswith("/") else "")
            if (git("check-ignore", "-q", "--no-index", path, fine=(0, 1)).returncode == 0) != left_out:
                found.append(("%s: git %s" % (name, "takes it" if left_out else "leaves it out"),
                              still_to_come("templates/godot-game/.gitignore" + (" says /bugs/*/" if "/bugs/" in path else ""))))
        self.judge(found)

    def test_what_the_studio_puts_into_its_own_folder(self):
        """.studio/ is made while the studio runs, so nobody can look a name up in git: docs/layout.md has every one."""
        made, put = {}, r'(?:"\.studio"|_dot_studio\(\)|trace_path\(\)\.parent)\)? / "([\w.-]+)"|[ "=]\.studio/([\w-][\w.-]*)'
        for path in code_files():
            for name in re.findall(put, read(rel(path))):
                made.setdefault("".join(name), set()).add(rel(path))
        self.assertGreater(len(made), 2)
        named = set(re.findall(r"\.studio/([\w-][\w.-]*)", read(LAYOUT)))
        locks = {"godot-files"}  # tools/records.py puts .lock behind it, and the page says of all of those what they are
        self.judge([("%s puts %s into .studio/, and docs/layout.md does not name it" % (", ".join(sorted(made[name])), name), None)
                    for name in set(made) - named - locks])

    def test_a_name_is_in_the_file_that_is_said_to_hold_it(self):
        found = []
        for doc in DOCUMENTS:
            for name, path in re.findall(r"`(\w+)` (?:in|of) `((?:\w|[./-])+\.\w+)`", flat(doc)):
                late = still_to_come(path) or (still_to_come(WHO_ASKS) if path == "tools/factory_common.py" else None)
                if not (ROOT / path).is_file() or not re.search(r"\b%s\b" % name, read(path)):
                    found.append(("%s says that %s is in %s" % (doc, name, path), late))
        self.judge(found)

    def test_what_is_called_a_copy_is_still_as_it_came(self):
        """docs/engine-seams.md, "Copied without a change": whoever changes one of them takes it off that list."""
        names, came, commit, changed = [], {}, "", set()
        for item in re.split(r"(?m)^- ", section(read(SEAMS), "## Copied without a change"))[1:]:
            first, *more = spans(re.split(r",\s+but\s+for\s", item)[0])
            names += [first + name for name in more] or [first]
        self.assertGreater(len(names), 10)
        found = [("%s is not there" % name, still_to_come(name)) for name in names if not (ROOT / name).exists()]
        for line in git("log", "--diff-filter=A", "--name-only", "--format=@%H", "--", *names).stdout.split("\n"):
            if line.startswith("@"):
                commit = line[1:]
            elif line:
                came[line] = commit  # the first time wins: git begins with the newest
        for commit in set(came.values()):
            files = [name for name in came if came[name] == commit]
            changed |= set(git("diff", "--name-only", commit, "--", *files).stdout.split("\n")) - {""}
        self.judge(found + [("%s was changed since it was copied" % name, None) for name in changed])

    def test_what_stands_between_backticks_is_a_word_the_studio_knows(self):
        """Options, fields, stages, lines a tool prints: each word of them is in the code. The seams compare two studios."""
        problems, known = [], corpus()
        for doc in (README, CONTROLS, PLAYBOOK, LAYOUT):
            for span in spans(read(doc)):
                if "/" in span or A_FILE.fullmatch(span) or span.startswith("python ") \
                        or re.fullmatch(r"[CPTRE]-?\d+|[\d:.TZ-]+", span):
                    continue  # paths, files and commands have tests of their own; ids and times are examples
                if re.match(r'"\w+": ', span) and span not in known:  # a setting with its value
                    problems.append("%s: %s" % (doc, span))
                for word in re.findall(r"[A-Za-z_][\w-]*[A-Za-z0-9_]", re.sub(r"<[^>]*>|\"\.\.\.\"", " ", span)):
                    if word not in known and word not in NOT_OURS:
                        problems.append("%s: %s (%s)" % (doc, span, word))
        self.judge_when_all_is_here(problems)


class CommandTests(Case):
    def test_every_command_is_one_the_tool_takes(self):
        found = []
        for doc in DOCUMENTS:
            for tool, sub, options in sorted(set(commands(read(doc))), key=str):
                if not (ROOT / tool).is_file():
                    found.append(("%s: there is no %s" % (doc, tool), still_to_come(tool)))
                    continue
                if sub is None and not options:
                    continue
                takes, words = help_of(tool, sub)
                if not takes:
                    found.append(("%s: %s %s does not answer to --help" % (doc, tool, sub or ""),
                                  still_to_come("%s %s" % (tool, sub))))
                    continue
                found += [("%s: %s %s has no %s" % (doc, tool, sub or "", option), None) for option in options
                          if not re.search(re.escape(option) + r"(?![\w-])", words)]
        self.judge(found)

    def test_every_slash_command_and_agent_is_there(self):
        found = []
        for doc in DOCUMENTS:
            for name in sorted(set(re.findall(r"`/([a-z][a-z-]+)(?: [^`]*)?`", read(doc)))):
                path = ".claude/commands/%s.md" % name
                if not (ROOT / path).is_file():
                    found.append(("%s names /%s, which is not there" % (doc, name), still_to_come(path)))
        typed = {p.stem for p in (ROOT / ".claude" / "commands").glob("*.md")} - {"verify-template"}  # for work on the studio
        told = set(re.findall(r"`/([a-z][a-z-]+)", section(read(README), "## How a game comes to be")))
        self.assertEqual(sorted(typed - told), [], "a command that nobody hears of")
        agents = {p.stem for p in (ROOT / ".claude" / "agents").glob("*.md")}
        for name in set(factory_common.ACTORS) - {"human", "system"} ^ agents:
            found.append(("%s is a role without an agent, or an agent without a role" % name, still_to_come(".claude/agents/x.md")))
        self.judge(found)


class ControlTests(Case):
    def test_the_table_and_the_code_name_the_same_controls(self):
        table, ids = controls(), [r[0] for r in rows(read(CONTROLS).split("\n## ")[0])]
        self.assertEqual(ids, sorted(set(ids), key=lambda c: int(c[1:])), "in the order of their numbers, each once")
        self.assertNotIn("C26", table)
        named = set()
        for text in [corpus()] + [read(doc) for doc in DOCUMENTS]:
            named |= set(re.findall(r"\bC[1-9][0-9]?\b", text))
        self.assertEqual(sorted(named - set(table) - {"C26"}), [])
        self.assertEqual({r[4] for r in table.values()}, {"ON", "off"})

    def test_the_numbers_and_names_are_the_ones_in_the_code(self):
        found = []
        for doc, said, name, here in FACTS:
            if still_to_come(name):
                found.append(("%s is not there" % name, still_to_come(name)))
                continue
            pair = [re.findall(said, flat(doc)), re.findall(here, read(name))]
            if len(pair[0]) != 1 or pair[0] != pair[1][:1]:
                found.append(("%s says %s and %s says %s" % (doc, pair[0], name, pair[1]),
                              None if pair[1] else ", ".join(waiting_for())))
        self.judge(found)

    def test_a_control_that_is_on_is_named_by_what_enforces_it_and_by_a_test(self):
        found = []
        for cid, row in controls().items():
            files = [s for s in spans(row[3] + " " + row[5])
                     if s.startswith(STUDIO_FOLDERS + ("Assets/Tests/",)) and re.fullmatch(r"[\w./-]+\.\w+", s)]
            here = [base / f for f in files for base in (ROOT, TEMPLATE) if (base / f).is_file()]
            found += [("%s: %s is not there" % (cid, f), still_to_come(f)) for f in files
                      if not (ROOT / f).exists() and not (TEMPLATE / f).exists()]
            if row[4] != "ON":
                if row[5].startswith("`"):
                    found.append(("%s is off, so its last cell says when to turn it on" % cid, None))
                continue
            if not [f for f in files if f.split("/")[-1].lower().startswith(("test_", "boottest"))]:
                found.append(("%s is ON and names no test" % cid, None))
            if len(here) == len(files) and not any(re.search(r"\b%s\b" % cid, p.read_text(encoding="utf-8")) for p in here):
                found.append(("%s: none of the files in its row names it" % cid, None))
        self.judge(found)

    def test_every_row_begins_with_its_rule_in_plain_words(self):
        """README.md sends somebody there who does not program, to read what each rule is."""
        self.assertEqual([cid for cid, row in controls().items() if not re.match(r"\*\*[A-Z][^`*]+\.\*\* ", row[3])], [])

    def test_every_control_that_is_on_says_what_it_cannot_do(self):
        limits = section(read(CONTROLS), "## What the controls that are ON cannot do")
        named = set(re.findall(r"\bC\d+\b", limits))
        self.assertEqual([c for c, row in controls().items() if row[4] == "ON" and c not in named], [])

    def test_the_checks_are_the_ones_the_checker_runs(self):
        self.assertEqual([c for c in checks.NAMES if controls()[c][4] != "ON"], [])
        text = " ".join(read(LAYOUT).split())
        self.assertIn("--controls " + ",".join(checks.NAMES), text)
        for cid, name in checks.NAMES.items():
            self.assertIn("%s %s" % (cid, name), text)
        self.assertIn("(%s)" % ", ".join(checks.NAMES), read(README))
        self.assertIn("Without `--controls` all of them run", text)
        self.judge([("a run without --controls leaves out %s" % cid, still_to_come("tools/checks.py says DEFAULT = tuple(NAMES)"))
                    for cid in checks.NAMES if cid not in checks.DEFAULT])

    def test_what_the_agents_may_use(self):
        """C13 is off, and its row says what is there all the same."""
        self.wait_for(".claude/agents/")
        may = {p.stem: re.split(r",\s*", re.search(r"(?m)^tools: (.*)$", p.read_text(encoding="utf-8")).group(1))
               for p in (ROOT / ".claude" / "agents").glob("*.md")}
        self.assertIn("the reviewer's file in `.claude/agents/` gives it no tool that edits. All six have the shell", controls()["C13"][3])
        self.assertEqual([len(may), sorted(set(may["reviewer"]) & {"Write", "Edit", "MultiEdit", "NotebookEdit"})], [6, []])
        self.assertEqual([name for name, tools in may.items() if "Bash" not in tools], [])


class PromiseTests(studio_case.Base, Case):
    """What the documents promise, asked of the guards and the tools in a small studio of the test's own."""
    # How a sentence of the table begins that says what may not be written, and whom it holds.
    WHO = (("None of the studio's agents may write ", set(factory_common.ACTORS) - {"human", "system"}),
           ("No agent writes ", set(factory_common.ACTORS) - {"human"}),
           ("The builder may not write ", {"builder"}), ("The builder may also not write ", {"builder"}),
           ("Nobody, in any role, writes by hand ", set(factory_common.ACTORS)))

    def refused(self, path, role):
        """The control that the file guard names when somebody in this role writes that file, or None."""
        found = protect_tests.decide(str(path), role, str(self.root))
        return found and found[0]

    def told(self, tool, *argv, **env):
        """(exit code, all that was said) of a tool of the studio."""
        said, tool = io.StringIO(), importlib.import_module(tool)
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            try:
                code = (tool.main if hasattr(tool, "main") else tool._cli)(list(argv))
            except SystemExit as e:
                code = e.code
        return code, said.getvalue()

    def test_the_file_guard_and_the_table_name_the_same_files(self):
        """The guard itself is asked about every name that a row gives, and every name that it knows is in the documents."""
        self.wait_for("tests/test_j_hook_failclosed.py")
        found, asked = [], set()
        for cid, row in controls().items():
            for begins, roles in self.WHO:
                for names in re.findall(re.escape(begins) + r"(.*?)(?:, and none |[.:] )", row[3]):
                    asked.add((cid, begins))
                    for name in spans(names):
                        wait = (" says " + name[1:] if name in ("*.lmbake", "*.remap") else
                                " says C25" if len(roles) > 1 and cid != "C24" else "")
                        late = still_to_come("hooks/protect_tests.py" + wait)
                        path = name.replace("*", "x") + ("x" if name.endswith("/") else "")
                        found += [("%s: the guard lets %s write %s" % (cid, role, name), late) for role in sorted(roles)
                                  if cid not in (self.refused(self.game / path, role), self.refused(self.root / path, role))]
        self.assertEqual([cid for cid, _ in sorted(asked, key=lambda a: int(a[0][1:]))], ["C3", "C3", "C5", "C24", "C25", "C27", "C28"])
        self.assertIsNone(self.refused(self.game / "Assets" / "Game" / "x.cs", "builder"))
        self.assertIn("The conversation and a person can write a request or a game's map by hand", flat(CONTROLS))
        self.assertEqual([self.refused(self.game / name, "human") for name in ("requests/R-0001.json", "game-map.json")], [None, None])
        said = (read(CONTROLS) + read(LAYOUT)).lower()
        for constant, value in vars(protect_tests).items():
            if constant.endswith(("_DIR", "_DIRS", "_FILE", "_FILES", "_SUFFIXES")):
                for name in [value] if isinstance(value, str) else value:
                    self.assertTrue(name in said, "%s (%s) is in no document" % (name, constant))
        self.judge(found)

    def test_only_the_person_decides(self):
        """README.md and the rows C19, C25, C27 and C28: what the shell guard keeps for the person, its tool refuses to every
        agent, and to everybody where no guard runs, because nobody can tell there who asks."""
        self.wait_for("hooks/shell_guard.py", "tools/request.py", WHO_ASKS,
                      "tools/experiment.py says not_the_person(", "tools/game_map.py says not_the_person(")
        guard = importlib.import_module("shell_guard")
        which = {"request": "R-0001", "experiment": "E-0001", "game_map": "core-loop"}
        more = {"decide": ["a", "--reason", "x"], "abandon": ["--reason", "x"], "mark": ["needed"]}
        asked = [(control, tool, [verb, "--project-dir", str(self.game), which[tool], *more.get(verb, [])])
                 for tool, (verbs, control, _) in guard.PERSONS.items() for verb in verbs]
        asked.append((guard.GATE[0], "studio_events", ["emit", "--type", "gate.decided", "--project", "demo", "--summary", "x",
                                                       "--data", '{"gate": "concept", "decision": "approve"}']))
        self.assertGreater(len(asked), 8)
        for who in ({"STUDIO_ROLE": "qa"}, {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "s-without-guards"}):
            for control, tool, argv in asked:
                code, said = self.told(tool, *argv, **who)
                self.assertEqual((code, "BLOCKED [%s]" % control in said), (1, True), "%s: %s %s: %s" % (who, tool, argv[0], said))
        self.assertEqual({e["type"] for e in self.log()}, {"control.blocked"})
        self.assertIn("The tools that write down a decision of yours refuse everybody", flat(CONTROLS))
        self.assertIn("Nobody else may: a guard stops an agent that tries", flat(README))

    def test_what_a_run_without_godot_ends_in(self):
        """CONTROLS.md, C8. dotnet is stood in for: this is about the last line, and tests/test_c_checks.py about the rest."""
        def played(_, *args):
            return types.SimpleNamespace(returncode=0, stderr="", stdout="SMOKE OK ticks=600\n" if args else "ALL 3 TESTS PASSED\n")
        with mock.patch.multiple(checks.Runner, build=lambda _: (True, ""), simtests=played), \
                mock.patch.object(checks.shutil, "which", return_value="dotnet"):
            os.environ.pop("GODOT_BIN", None)
            said = [self.told("checks", str(TEMPLATE), "--controls", "C8", *godot)[1].splitlines() for godot in ([], ["--godot"])]
        ends = tuple(re.findall(r"\w+", out[-1])[1] for out in said)
        self.assertIn("Without that option the run looks at the rules alone and can still end in %s. Its line then says `not started in "
                      "Godot`. With the option, and without `GODOT_BIN`, the run ends in %s." % ends, flat(CONTROLS))
        self.assertIn("When C8 passed without `--godot`, its own line says `not started in Godot`", flat(LAYOUT))
        self.assertIn("It prints nothing until it has finished", flat(README))
        self.assertEqual([out[0].split()[0] for out in said], ["ID", "ID"])  # the head of the table
        row = next(line for line in said[0] if line.startswith("C8 "))
        self.judge([] if "not started in Godot" in row else [(row, still_to_come("tools/checks.py says not started in Godot"))])

    def test_the_last_line_of_the_checks(self):
        ends = {how: checks.summarize([("C8", "boot smoke", how, "")])[0] for how in ("pass", "skipped", "fail")}
        self.assertIn("The last line must say `%s`. %s means that a program is missing, %s that something is not as it should be"
                      % (ends["pass"], ends["skipped"].split()[1], ends["fail"].split()[1]), flat(README))
        self.assertIn("The last line is `%s`, `%s` or `%s`" % (
            ends["pass"], ends["skipped"].replace("C8", "..."), ends["fail"].replace("C8", "...")), flat(LAYOUT))

    def test_which_stages_a_rule_leaves_open(self):
        self.wait_for(WHO_ASKS)
        self.assertIn("into no stage but %s while Acceptance criteria" % listed(ticket.UNWRITTEN_STAGES), flat(CONTROLS))
        self.assertIn("moves its ticket only to %s (" % listed(ticket.BUILDER_STAGES), flat(CONTROLS))
        self.assertIn("The builder moves a ticket only to %s (C12)" % listed(ticket.BUILDER_STAGES), flat(LAYOUT))

    def test_what_a_landing_looks_at_outside_the_copy(self):
        self.wait_for("tools/worktree.py says STUDIO_OWN")
        worktree = importlib.import_module("worktree")
        own = set(worktree.STUDIO_OWN)
        said = next(re.findall(re.escape(begins) + r"(.*?)\. ", controls()["C3"][3])[0] for begins, _ in self.WHO)
        self.assertEqual({name.strip("/") for name in spans(said)} - own, set(), "what no agent may write is looked at once more")
        self.assertIn("They do not look at the rest, such as the log (C16) or a game's requests and its map", flat(CONTROLS))
        self.assertEqual({"log", "requests", "game-map.json"} & (own | set(worktree.GAME_OWN)), set())

    def test_who_may_change_the_game_itself(self):
        """CONTROLS.md, C12 and below C3, C5 and C12: what holds the builder does not hold the others, but only the conversation
        commits by hand, and no ticket lands before."""
        self.wait_for("hooks/shell_guard.py says BY_HAND", "tools/worktree.py says STUDIO_OWN")
        self.assertIn("None of the studio's agents may run `git commit` and the like", flat(CONTROLS))
        self.assertIn("Each of them, and the conversation, can change the code of a game itself without a ticket, a review or a check. "
                      "Of these only the conversation can commit it. As long as nobody has, no ticket of that game lands", flat(CONTROLS))
        self.assertIn("Assets", importlib.import_module("worktree").GAME_OWN)
        call = {"session_id": "s-1", "cwd": str(self.game), "tool_name": "Bash", "tool_input": {"command": "git commit -am x"}}
        for role in sorted(set(factory_common.ACTORS) - {"system"}):
            agent = {} if role == "human" else {"agent_type": role, "agent_id": "a-" + role}
            asked = self.hook("shell_guard.py", dict(call, hook_event_name="PreToolUse", **agent))
            self.assertEqual((asked.returncode, "BLOCKED [C12]" in asked.stderr), (0, False) if role == "human" else (2, True), role)
            self.assertIsNone(self.refused(self.game / "Assets" / "Sim" / "World.cs", role), role)

    def test_a_tickets_stage_is_kept_in_the_game(self):
        """docs/layout.md, of a copy whose ticket was committed before it went on."""
        self.wait_for("tools/factory_common.py says def own_game(")
        self.assertIn("The stage is kept in the game's own folder. A copy can show an older one, and the checks there go by the game's",
                      flat(LAYOUT))
        copy = self.game.parent / ".worktrees" / "demo-T-0001" / "demo"
        (copy / "tickets").mkdir(parents=True)
        for folder, stage in ((self.game, "done"), (copy, "ready")):
            (folder / "game.json").write_text('{"slug": "demo"}', encoding="utf-8")
            (folder / "tickets" / "T-0001.md").write_text("---\nid: T-0001\nstage: %s\n---\n" % stage, encoding="utf-8")
        self.assertIn("stage: done", checks.request_schema.read_tickets(copy)["T-0001"])

    def test_what_lies_outside_is_nobodys(self):
        """CONTROLS.md, below C3, C5 and C12, asked for the builder as /build starts it."""
        self.wait_for("hooks/protect_tests.py says C25")
        self.assertIn("What lies outside the studio, its games and their tickets' copies is nobody's: the builder may write there, "
                      "also in a copy of the game that it made to try something", flat(CONTROLS))
        listing = {"projects": [{"slug": "pong", "title": "Pong", "path": "games/pong"}]}
        (self.root / "studio.json").write_text(json.dumps(listing), encoding="utf-8")
        call = {"session_id": "s-1", "hook_event_name": "PreToolUse", "cwd": str(self.root), "agent_id": "a-1", "agent_type": "builder"}
        got = []
        for folder in (self.root / "games" / "pong", self.tmp / "tried" / "pong"):
            folder.mkdir(parents=True)
            (folder / "game.json").write_text('{"slug": "pong"}', encoding="utf-8")
            wanted = {"tool_name": "Write", "tool_input": {"file_path": str(folder / "SimTests" / "New.cs"), "content": "x"}}
            got.append(self.hook("protect_tests.py", dict(call, **wanted)).returncode)
        self.assertEqual(got, [2, 0])

    def test_what_counts_for_the_builders_budget(self):
        """CONTROLS.md, C14. The hooks are asked about calls that were refused, and about those after the first stop."""
        self.wait_for("hooks/budget_guard.py", "hooks/emit_event.py says PostToolBatch", ".claude/settings.json says PostToolBatch")
        self.assertIn("counts calls, not money or time, also those that failed or were refused", flat(CONTROLS))
        self.assertIn('"PostToolBatch"', read(".claude/settings.json"), "nothing else tells the hook of a call that was refused")
        self.assertIn("goes on when the number in `studio.json` is higher than the calls used by then", flat(CONTROLS))
        call = {"session_id": "s-1", "cwd": str(self.game), "tool_name": "Edit",
                "tool_input": {"file_path": str(self.game / "Assets" / "x.cs")}}
        builder = {"STUDIO_ROLE": "builder", "STUDIO_TICKET": "T-0001"}

        def asked(cap):
            (self.root / "studio.json").write_text(json.dumps({"budgets": {"tool_calls_per_ticket": cap}}), encoding="utf-8")
            got = self.hook("budget_guard.py", dict(call, hook_event_name="PreToolUse"), **builder)
            return got.returncode, "has used 5 tool calls" in got.stderr
        for n in range(3):
            self.hook("emit_event.py", dict(call, hook_event_name="PostToolUse", tool_use_id="toolu_%d" % n), **builder)
        said = "PreToolUse:Edit hook error: BLOCKED [C5] C5 test protection (P2)"  # Claude Code tells of these in one list
        refused = [dict(call, tool_use_id="toolu_%d" % n, tool_response=said) for n in (3, 4)]
        self.hook("emit_event.py", dict(call, hook_event_name="PostToolBatch", tool_calls=refused), **builder)
        self.assertEqual([asked(cap) for cap in (3, 4, 5, 6)], [(2, True)] * 3 + [(0, False)])
        self.events.unlink()
        self.events.mkdir()  # nobody can read a count out of a folder
        self.assertIn("It also goes on when the guard stumbles or cannot read the count", flat(CONTROLS))
        self.assertEqual(asked(3), (0, False))

    def test_which_passwords_are_cut_out(self):
        """CONTROLS.md, C16."""
        self.wait_for("hooks/emit_event.py says PostToolBatch")
        self.assertIn("when a word such as `password` or `token` stands before it, when it stands where git and curl take one, or "
                      "when it begins as GitHub's tokens do. Otherwise it is not: one behind `-p` stays", flat(CONTROLS))
        cut = importlib.import_module("emit_event").without_secrets
        for typed in ("tool --password Geheim123", "API_TOKEN=Geheim123 tool", "git clone https://me:Geheim123@example.invalid/a",
                      "curl -u me:Geheim123 https://example.invalid", "tool ghp_Geheim123Geheim123Geheim123Geheim123"):
            self.assertNotIn("Geheim123", cut(typed))
        self.assertIn("Geheim123", cut("tool -p Geheim123"))

    def test_where_the_logs_go(self):
        self.assertIn("Without `STUDIO_TRACE` it takes both logs", flat(LAYOUT))
        self.assertEqual(factory_common.trace_path(), factory_common.events_path())  # this test's studio sets STUDIO_EVENTS alone

    def test_what_the_state_counts(self):
        """C23 is off, and its row says what is counted all the same."""
        self.wait_for(WHO_ASKS)
        self.assertIn("`python tools/studio_events.py state` counts what was blocked, checks that failed, and bugs", controls()["C23"][3])
        code, said = self.told("studio_events", "state")
        self.assertEqual(code, 0)
        self.assertLessEqual({"controls_blocked", "checks_fail", "bugs_reported"}, set(json.loads(said)["metrics"]))


class ReadmeTests(Case):
    """README.md is for somebody who has never programmed and does what it says, line by line."""

    def test_godot_is_the_one_that_was_tried(self):
        """Where to get it and where it then lies: on Windows as on GitHub's machine, in the cloud as tools/cloud_setup.sh does it."""
        readme, windows, cloud = read(README), read(".github/workflows/windows.yml"), read("tools/cloud_setup.sh")
        name = re.search(r"(?m)^  GODOT: (\S+)$", windows).group(1)
        address = re.search(r'"(https://\S+)"', windows).group(1).replace("$env:GODOT", name)
        self.assertIn("(%s)" % address, readme)
        self.assertIn('setx GODOT_BIN "C:\\Godot\\%s\\%s_console.exe"' % (name, name), readme)
        there = re.search(r"(?m)^name=(\S+)$", cloud).group(1)
        self.assertIn('unzip -q "$zip" -d /opt/godot', cloud)
        self.assertIn("\nGODOT_BIN=/opt/godot/%s/%s\n" % (there, there.replace("linux_x86_64", "linux.x86_64")), readme)
        self.assertEqual(name.replace("win64", ""), there.replace("linux_x86_64", ""), "the same version in both")
        wanted = json.loads(read("studio.json"))["godot_version"]
        self.assertTrue(name.startswith("Godot_v%s-stable_mono_" % wanted.removesuffix(".0")), wanted)
        net = re.search(r"<TargetFramework>net(\d+)", read("templates/godot-game/Game.csproj")).group(1)
        self.assertIn("dotnet-sdk-%s.0 " % net, cloud)

    def test_what_is_typed_can_be_typed(self):
        blocks = ["\n".join(lines) for kind, lines in fenced(read(README)) if kind == "powershell"]
        self.assertEqual([b for b in blocks if "<" in b or ">" in b], [], "PowerShell takes these for signs of its own")
        self.assertEqual([b for b in blocks if re.search(r"(?m)^claude\b", b)], ["claude"],
                         "it fills the window: what stands behind it would be typed into Claude Code")
        self.assertNotIn("play templates/", read(README), "what F9 saves there would come into every new game")
        first = [next(i for i, b in enumerate(blocks) if words in b) for words in
                 ("git config --global user.name", "cd seedworks-grove", "checks.py templates/godot-game --godot", "claude")]
        self.assertEqual(first, sorted(first), "name and address, the folder, the check, and only then Claude Code")

    def test_who_is_asked_before_a_file_is_written(self):
        """The studio's settings choose no permission mode, so README.md says how a person does it. These are the words on the
        screen of Claude Code 2.1.358, which begins with `auto mode on` by itself."""
        self.wait_for(".claude/settings.json")
        self.assertIn("`auto mode on` or `accept edits on` has to stand there. With `manual mode on` Claude Code asks you", flat(README))
        self.assertNotIn("defaultMode", read(".claude/settings.json"))

    def test_what_only_the_cloud_asks_for(self):
        """The conversation is told to ask whether to push, and the person what happens without it."""
        self.wait_for("CLAUDE.md")
        cloud = " ".join(section(read(README), "## Start in the cloud").split())
        self.assertIn("with this one repository and no other", cloud)
        self.assertIn("What was not pushed, that is sent to GitHub, is lost with that computer. Say yes when Claude asks", cloud)
        self.assertIn("whatever is not pushed is lost with the machine: say so, and push when the person says yes", flat("CLAUDE.md"))

    def test_the_person_is_told_what_to_write(self):
        """The three documents that the first gate and the plan are made from, by the map's own word, and where they lie."""
        self.wait_for("catalog/game-map.json", "templates/godot-game/docs/")
        wanted = [re.match(r"docs/([\w-]+\.md)", part["answered_in"]).group(1)
                  for part in json.loads(read("catalog/game-map.json"))["parts"] if part["stage"] == "concept"]
        row = next(r[1] for r in rows(section(read(README), "## How a game comes to be")) if r[0] == "Your idea")
        self.assertEqual({s for s in spans(row) if s.endswith(".md")}, set(wanted))
        self.assertIn("in three files in `games/<name>/docs/`", row)
        blanks = {p.name for folder in (TEMPLATE / "docs", ROOT / "templates/docs") for p in folder.glob("*.md")}
        self.assertEqual(set(wanted) - blanks, set())


class LayoutTests(Case):
    def test_every_event_type_is_written_down_with_its_writer(self):
        found, table = [], {}
        for kind, where, writers, fields in event_rows():
            self.assertNotIn(kind, table, "twice")
            table[kind] = (where, spans(writers), set(re.findall(r"`(\w+)`", fields)))
        for kind, files in types_in_code().items():
            if kind not in table:
                found.append(("%s (%s) is not in the table" % (kind, ", ".join(sorted(files))), None))
        for kind, (where, writers, fields) in table.items():
            if (where == "trace") != (kind in factory_common.TRACE_TYPES):
                found.append(("%s goes to the other file" % kind, still_to_come(WHO_ASKS)
                              if kind == "budget.exceeded" else None))  # it is kept from the same change on
            there = [w for w in writers if (ROOT / w).is_file()]
            moved = still_to_come(".claude/commands/build.md says bug.fixed") if kind == "bug.fixed" else None  # from qa.md
            found += [("%s: %s is not there" % (kind, w), still_to_come(w)) for w in writers if w not in there]
            found += [("%s does not write %s" % (w, kind), moved) for w in there if kind not in re.findall(EVENT_TYPE, read(w))]
            found += [("%s writes %s, and the table does not say so" % (w, kind), moved) for w in written().get(kind, {})
                      if w not in writers and not w.startswith((".claude/agents/", ".claude/skills/"))]
            if len(there) == len(writers):
                text = "\n".join(read(w) for w in there)
                found += [("%s: nothing in %s says %s" % (kind, ", ".join(writers), f), still_to_come(
                    "hooks/emit_event.py says PostToolBatch") if f in ("since", "tool_use_id") else None)
                          for f in fields if not re.search(r"\b%s\b" % f, text)]
            if kind != "control.blocked":  # its fields differ with each refusal, and the table says so
                found += [("%s: %s also gives %s" % (kind, w, f), None) for w, given in written().get(kind, {}).items()
                          for f in given - fields]
        self.judge(found)

    def test_the_words_of_an_event_are_the_codes(self):
        cells = {r[0].strip("`"): set(spans(r[1])) for r in rows(section(read(LAYOUT), "## The event log"))}
        self.assertEqual(cells["actor"], set(factory_common.ACTORS))
        self.assertEqual(cells["status"], set(factory_common.STATUSES))
        gate = [r for r in event_rows() if r[0] == "gate.decided"][0][3]
        self.assertLessEqual(set(studio_events.GATES) | set(studio_events.DECISIONS), set(spans(gate)))

    def test_the_life_of_a_ticket(self):
        life = section(read(LAYOUT), "## The life of a ticket")
        self.assertEqual([r[0].strip("`") for r in rows(life)], list(ticket.STAGES))
        for kind in ticket.KINDS:
            self.assertIn("`%s`" % kind, life)
        for field in ticket._FIELDS + ("experiment_ref", "part"):
            self.assertIn("`%s`" % field, life)

    def test_every_environment_variable(self):
        table = {name for r in rows(section(read(LAYOUT), "## The environment variables")) for name in spans(r[0])}
        theirs = ("DOTNET_", "MSBUILD", "PYTHON", "GIT_", "LC_", "LANG")  # dotnet's, Python's, git's, and the system's
        used = {name for name in variables() if not name.startswith(theirs)}
        self.assertEqual(sorted(used - table), [])
        self.judge_when_all_is_here(["%s is in the table and in no file" % name for name in table - used])

    def test_every_route_of_the_dashboard(self):
        self.wait_for("dashboard/server.py")
        server = read("dashboard/server.py")
        routes = set(re.findall(r"`((?:GET|POST) /api/\w+)`", section(read(LAYOUT), "### What is worked out from it")))
        self.assertEqual({r.split()[1] for r in routes}, set(re.findall(r'"(/api/\w+)"', server)))
        for route in routes:
            self.assertRegex(server, r"(?m)^  %s\s+%s\b" % tuple(route.split()))


class WordTests(Case):
    def test_unity_is_named_only_where_the_two_studios_are_compared(self):
        for doc in (README, CONTROLS, PLAYBOOK, LAYOUT):
            for part in re.split(r"\n\s*\n|\n(?=[-|#])", read(doc)):
                if UNITY.search(part):
                    self.assertIn("Seedworks Studio", " ".join(part.split()), "%s: %s" % (doc, part[:200]))

    def test_the_form_of_the_playbook(self):
        text = read(PLAYBOOK)
        entries = re.split(r"(?m)^### ", section(text, "## Entries"))[1:]
        dates = [e[:10] for e in entries]
        for entry in entries:
            self.assertRegex(entry, r"\A\d{4}-\d\d-\d\d \S")
            self.assertEqual(re.findall(r"(?m)^- ([^:\n]+):", entry), ["Project / ticket", "What happened",
                             "Why it got through", "Change made", "Control(s) affected"], entry[:60])
        self.assertEqual(dates, sorted(dates, reverse=True), "newest first")
        brought = re.split(r"(?m)^### ", section(text, "## Brought along from Seedworks Studio"))[1:]
        self.assertTrue(entries and brought)
        for entry in brought:
            self.assertEqual(re.findall(r"(?m)^- ([^:\n]+):", entry), ["Learned", "What holds it", "Story", "Control(s) affected"],
                             entry[:60])

    def test_they_are_plain_files(self):
        for doc in DOCUMENTS + ("tools/cloud_setup.sh",):
            raw = (ROOT / doc).read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or b"\t" in raw, doc)
            self.assertTrue(raw.endswith(b"\n") and not raw.endswith(b"\n\n"), doc)

    def test_what_the_other_documents_and_the_agents_point_at(self):
        """Tools, agents and commands name these headings. A new wording here would leave them pointing at nothing."""
        self.assertTrue(section(read(CONTROLS), "## How to turn a control on"))
        self.assertTrue(section(read(PLAYBOOK), "## Entry format"))
        self.assertIn("### YYYY-MM-DD short title", read(PLAYBOOK))
        self.assertTrue(section(read(SEAMS), "## Faults of Godot 4.8.0 and how we stay clear of them"))

    def test_nothing_is_still_to_come(self):
        self.judge_when_all_is_here(["all of it is here now: make COMING an empty tuple"] if COMING else [])


if __name__ == "__main__":
    unittest.main()
