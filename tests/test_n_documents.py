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

# Names that docs/engine-seams.md takes from Seedworks Studio or from Godot to compare with.
ELSEWHERE = (".claude/commands/", "PLAN.md", "BootPlayModeTests.cs", "TuningSourceTests.cs", "Assets/Editor/StudioSetup.cs", "test_a_factory.py")
# A number or a name in a document, and where the code has it. Each is a regular expression with that in brackets.
FACTS = (
    (README, r"runs in Godot ([\d.]+) ", "studio.json", r'"godot_version": "([\d.]+)"'),
    (README, r"\| Godot ([\d.]+), the \.NET build", "studio.json", r'"godot_version": "([\d.]+)"'),
    (README, r"the \.NET (\d+) SDK", "templates/godot-game/SimTests/SimTests.csproj", r"<TargetFramework>net(\d+)\."),
    (README, r"git, (\d+)\.(\d+) or newer", "tools/worktree.py", r"(?m)^GIT_NEEDED = \((\d+), (\d+)\)"),
    (README, r"Python, (\d+)\.(\d+) or newer", "tools/setup_computer.py", r"(?m)^OLDEST = \((\d+), (\d+)\)"),
    ("tools/setup_computer.py", r"OLDEST = \((\d+), (\d+)\)", "tools/factory_common.py", r"(?m)^if sys\.version_info < \((\d+), (\d+)\)"),
    (README, r"Claude Code, (\d+)\.(\d+)\.(\d+) or newer", "tools/setup_computer.py", r"(?m)^CLAUDE = \((\d+), (\d+), (\d+)\)"),
    (README, r"Claude Code, ([\d.]+) or newer", "tests/test_n_settings.py", r"seen in Claude Code ([\d.]+) on Linux"),
    (CONTROLS, r"tried with Claude Code ([\d.]+)\. ", "tests/test_n_settings.py", r"seen in Claude Code ([\d.]+) on Linux"),
    (PLAYBOOK, r"tried in Claude Code ([\d.]+),", "tests/test_n_settings.py", r"seen in Claude Code ([\d.]+) on Linux"),
    (README, r"F(\d) shows and hides", "templates/godot-game/Assets/Game/InputSource.cs", r'"game_debug_toggle", Key\.F(\d)'),
    (README, r"F(\d) is slow motion", "templates/godot-game/Assets/Game/InputSource.cs", r'"game_slow_mo", Key\.F(\d)'),
    (README, r"F(\d) reports a bug", "templates/godot-game/Assets/Game/InputSource.cs", r'"game_bug_report", Key\.F(\d)'),
    (CONTROLS, r"(\d+) steps of play", "tools/checks.py", r'"--ticks=(\d+)"'),
    (CONTROLS, r"; (\d+) when that cannot be read", "hooks/budget_guard.py", r"(?m)^DEFAULT_BUDGET = (\d+)$"),
    (CONTROLS, r"believe it for (\d+) minutes", "tools/factory_common.py", r"(?m)^_MARK_HOLDS = (\d+) \* 60\b"),
    (PLAYBOOK, r"The mark counts for (\d+) minutes", "tools/factory_common.py", r"(?m)^_MARK_HOLDS = (\d+) \* 60\b"),
    (CONTROLS, r"An edit that the `deny` list stops leaves (no) line in the log", "tests/test_n_settings.py",
     r"(no) control\.blocked is written"),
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
)
# Programs that the documents name and the studio does not hold; the studio's folder after `git clone`, and a game to put in.
NOT_OURS = ("git", "claude", "cat", "sed", "tee", "seedworks-grove", "my-game")
STUDIO_FOLDERS = ("tools/", "hooks/", "dashboard/", "catalog/", "templates/", "tests/", "docs/", ".claude/")
A_FILE = re.compile(r"(?:[\w.<>*-]+/)+[\w.<>*-]*|[\w-]+\.(?:py|md|json|jsonl|cs|gd|html|csproj|godot|tscn|png|txt)")
UNITY = re.compile(r"unity|\.prefab|\.meta\b|playmode|editmode|scriptableobject|monobehaviour|\.asmdef|library/studioplay"
                   r"|streamingassets|batchmode|render pipeline", re.I)
EVENT_TYPE = re.compile(r"(?:studio|project|map|ticket|request|experiment|gate|question|wish|model|plans|wishes|awake|numbers|bug|tool|agent"
                        r"|check|control|budget|story|pulse|style|calls|quiet|photos)"
                        r"\.(?!(?:godot|binary|md|py|json|jsonl|txt)\b)[a-z]+(?:_[a-z]+)*|note")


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
    """What git says of this studio. Without git, or in a folder that it does not know, the test that asks is left out. When git
    does not understand the question, the test fails: left out, it would hide what is wrong."""
    try:
        ran = subprocess.run(["git", *args], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError as e:
        raise unittest.SkipTest("git cannot be asked: %s" % e)
    if ran.returncode not in fine:
        raise (unittest.SkipTest if "not a git repository" in ran.stderr else AssertionError)("git cannot be asked: %s" % ran.stderr.strip())
    return ran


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
                given.append(ast.Dict([k.arg and ast.Constant(k.arg) for k in n.keywords], [k.value for k in n.keywords]))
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
    for path in sorted((ROOT / "templates").rglob("*.cs")) + [ROOT / "tools/godot_styles.cs"]:  # what a game reads itself, and whoever draws its looks
        for name in re.findall(r'"(STUDIO_[A-Z_]+)"', path.read_text(encoding="utf-8-sig")):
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
        """found: what is wrong, one text for each."""
        self.assertEqual(sorted(set(found)), [])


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
                if name.startswith(STUDIO_FOLDERS) and not of_game:
                    found.append("%s names %s, which is not there" % (doc, span))
                elif name.rstrip("/").split("/")[-1].split("<")[0].strip("*.") not in corpus():
                    found.append("%s names %s, which nothing makes" % (doc, span))
        self.judge(found)

    def test_the_tree_of_the_studio(self):
        drawn = tree(fenced(section(read(LAYOUT), "## The studio"))[0][1])
        found = ["%s is drawn and is not there" % name for name in drawn
                 if not (ROOT / name).exists() and name not in ("games/", "log/", "log/events.jsonl")]  # made with the first game
        for folder in sorted({n for n in drawn if any(m != n and m.startswith(n) for m in drawn)} - {"docs/", "log/"}):
            for p in sorted((ROOT / folder).iterdir()) if (ROOT / folder).is_dir() else ():
                name = rel(p) + ("/" if p.is_dir() else "")
                if p.name != "__pycache__" and not p.name.endswith((".tmp", ".local.json")) \
                        and not any(n == name or n.startswith(name) for n in drawn):
                    found.append("%s is there and is not drawn" % name)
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
                    found.append("%s: the tree says %s, its head %s" % (name, sorted(drawn), sorted(own)))
        self.judge(found)

    def test_everything_at_the_top_of_the_studio_is_drawn(self):
        drawn = tree(fenced(section(read(LAYOUT), "## The studio"))[0][1])
        top = {name.partition("/")[0] + ("/" if "/" in name else "") for name in git("ls-files", "-z").stdout.split("\0") if name}
        self.assertEqual(sorted(top - set(drawn)), [])

    def test_the_tree_of_a_game(self):
        drawn = tree(fenced(section(read(LAYOUT), "## A game"))[0][1])
        found = ["%s is drawn and is not in the template" % name for name in drawn if not (TEMPLATE / name).exists()]
        for folder in (TEMPLATE, TEMPLATE / "Assets"):
            for p in sorted(folder.iterdir()):
                name = p.relative_to(TEMPLATE).as_posix() + ("/" if p.is_dir() else "")
                if name not in drawn and p.name not in (".godot", ".studio") and p.suffix not in (".uid", ".import"):
                    found.append("%s is in the template and is not drawn" % name)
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
                found.append("%s: git %s" % (name, "takes it" if left_out else "leaves it out"))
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
        self.judge("%s puts %s into .studio/, and docs/layout.md does not name it" % (", ".join(sorted(made[name])), name)
                   for name in set(made) - named - locks)

    def test_a_name_is_in_the_file_that_is_said_to_hold_it(self):
        found = []
        for doc in DOCUMENTS:
            for name, path in re.findall(r"`(\w+)` (?:in|of) `((?:\w|[./-])+\.\w+)`", flat(doc)):
                if not (ROOT / path).is_file() or not re.search(r"\b%s\b" % name, read(path)):
                    found.append("%s says that %s is in %s" % (doc, name, path))
        self.judge(found)

    def test_what_is_called_a_copy_is_still_as_it_came(self):
        """docs/engine-seams.md, "Copied without a change": whoever changes one of them takes it off that list."""
        names, came, commit, changed = [], {}, "", set()
        for item in re.split(r"(?m)^- ", section(read(SEAMS), "## Copied without a change"))[1:]:
            first, *more = spans(re.split(r",\s+but\s+for\s", item)[0])
            names += [first + name for name in more] or [first]
        self.assertGreater(len(names), 7)
        found = ["%s is not there" % name for name in names if not (ROOT / name).exists()]
        for line in git("log", "--diff-filter=A", "--name-only", "--format=@%H", "--", *names).stdout.split("\n"):
            if line.startswith("@"):
                commit = line[1:]
            elif line:
                came[line] = commit  # the first time wins: git begins with the newest
        for commit in set(came.values()):
            files = [name for name in came if came[name] == commit]
            changed |= set(git("diff", "--name-only", commit, "--", *files).stdout.split("\n")) - {""}
        self.judge(found + ["%s was changed since it was copied" % name for name in changed])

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
        self.judge(problems)


class CommandTests(Case):
    def test_every_command_is_one_the_tool_takes(self):
        found = []
        for doc in DOCUMENTS:
            for tool, sub, options in sorted(set(commands(read(doc))), key=str):
                if not (ROOT / tool).is_file():
                    found.append("%s: there is no %s" % (doc, tool))
                    continue
                if sub is None and not options:
                    continue
                takes, words = help_of(tool, sub)
                if not takes:
                    found.append("%s: %s %s does not answer to --help" % (doc, tool, sub or ""))
                    continue
                found += ["%s: %s %s has no %s" % (doc, tool, sub or "", option) for option in options
                          if not re.search(re.escape(option) + r"(?![\w-])", words)]
        self.judge(found)

    def test_every_slash_command_and_agent_is_there(self):
        found = []
        for doc in DOCUMENTS:
            for name in sorted(set(re.findall(r"`/([a-z][a-z-]+)(?: [^`]*)?`", read(doc))) - {"cd", "remote-control", "config"}):  # Claude Code's own
                path = ".claude/skills/%s/SKILL.md" % name
                if not (ROOT / path).is_file():
                    found.append("%s names /%s, which is not there" % (doc, name))
        typed = {p.parent.name for p in (ROOT / ".claude" / "skills").glob("*/SKILL.md") if "\nargument-hint: " in p.read_text(encoding="utf-8")} - {"run-studio"}
        self.assertEqual(len(typed), 8, "the others are read by these, or are for work on the studio, as /verify-template is")
        told = set(re.findall(r"`/([a-z][a-z-]+)", section(read(README), "## How a game comes to be")))
        self.assertEqual(sorted((typed | {"run-studio"}) - told), [], "a command that nobody hears of")
        agents = {p.stem for p in (ROOT / ".claude" / "agents").glob("*.md")}
        for name in set(factory_common.ACTORS) - {"human", "system"} ^ agents:
            found.append("%s is a role without an agent, or an agent without a role" % name)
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
            pair = [re.findall(said, flat(doc)), re.findall(here, read(name))]
            if len(pair[0]) != 1 or pair[0] != pair[1][:1]:
                found.append("%s says %s and %s says %s" % (doc, pair[0], name, pair[1]))
        self.judge(found)

    def test_a_control_that_is_on_is_named_by_what_enforces_it_and_by_a_test(self):
        found = []
        for cid, row in controls().items():
            files = [s for s in spans(row[3] + " " + row[5])
                     if s.startswith(STUDIO_FOLDERS + ("Assets/Tests/",)) and re.fullmatch(r"[\w./-]+\.\w+", s)]
            here = [base / f for f in files for base in (ROOT, TEMPLATE) if (base / f).is_file()]
            found += ["%s: %s is not there" % (cid, f) for f in files if not (ROOT / f).exists() and not (TEMPLATE / f).exists()]
            if row[4] != "ON":
                if row[5].startswith("`"):
                    found.append("%s is off, so its last cell says when to turn it on" % cid)
                continue
            if not [f for f in files if f.split("/")[-1].lower().startswith(("test_", "boottest"))]:
                found.append("%s is ON and names no test" % cid)
            if len(here) == len(files) and not any(re.search(r"\b%s\b" % cid, p.read_text(encoding="utf-8")) for p in here):
                found.append("%s: none of the files in its row names it" % cid)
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
        self.assertNotIn("C8, C9", read(README), "whoever reads it first knows no numbers: they stand in docs/layout.md")
        self.assertIn("Without `--controls` all of them run", text)
        self.assertEqual(checks.DEFAULT, tuple(checks.NAMES))

    def test_what_the_agents_may_use(self):
        """C13 is off, and its row says what is there all the same."""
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
        found, asked = [], set()
        for cid, row in controls().items():
            for begins, roles in self.WHO:
                for names in re.findall(re.escape(begins) + r"(.*?)(?:, and none |[.:] )", row[3]):
                    asked.add((cid, begins))
                    for name in spans(names):
                        path = name.replace("*", "x") + ("x" if name.endswith("/") else "")
                        found += ["%s: the guard lets %s write %s" % (cid, role, name) for role in sorted(roles)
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
        """README.md and the rows C12, C19, C25, C27 and C28: what the shell guard keeps for the person, its tool refuses to every
        agent, and to everybody where no guard runs, because nobody can tell there who asks. A ticket is given up in the same way."""
        guard = importlib.import_module("shell_guard")
        which = {"request": "R-0001", "experiment": "E-0001", "game_map": "core-loop"}
        more = {"decide": ["a", "--reason", "x"], "abandon": ["--reason", "x"], "mark": ["needed"]}
        asked = [(control, tool, [verb, "--project-dir", str(self.game), "yes" if verb == "tried" else which[tool], *more.get(verb, [])])
                 for tool, (verbs, control, _) in guard.PERSONS.items() if tool in which for verb in verbs]
        asked += [("C19", "question", ["answer", "Q-000000", str(self.game / "game.json")]), ("C19", "wish", ["say", " x"]),
                  ("C19", "running", ["pause"]), ("C19", "running", ["go-on"]), ("C19", "running", ["plans", "at-once"]),
                  ("C19", "running", ["wishes", "at-once"]), ("C19", "running", ["awake", "off"]), ("C19", "weight", ["runs-on", str(self.game), "laptop"]),
                  ("C19", "photos", ["fetch"]), ("C19", "photos", ["drop"])]
        asked.append((guard.GATE[0], "studio_events", ["emit", "--type", "gate.decided", "--project", "demo", "--summary", "x",
                                                       "--data", '{"gate": "concept", "decision": "approve"}']))
        self.assertIn("Only you give a ticket up, and only you take it up again: `tools/ticket.py` refuses both to every agent", controls()["C12"][3])
        asked.append(("C12", "ticket", ["move", "--project-dir", str(self.game), "T-0001", "blocked", "--given-up"]))
        (self.game / "tickets" / "T-0009.md").write_text("---\nid: T-0009\ntitle: The red ball\nstage: blocked\ngiven_up: yes\n---\n", encoding="utf-8")
        asked.append(("C12", "ticket", ["move", "--project-dir", str(self.game), "T-0009", "backlog"]))
        self.assertGreater(len(asked), 8)
        for who in ({"STUDIO_ROLE": "qa"}, {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "s-without-guards"}):
            for control, tool, argv in asked:
                code, said = self.told(tool, *argv, **who)
                self.assertEqual((code, "BLOCKED [%s]" % control in said), (1, True), "%s: %s %s: %s" % (who, tool, argv[0], said))
        self.assertEqual({e["type"] for e in self.log()}, {"control.blocked"})
        self.assertIn("The tools that write down a decision of yours refuse everybody", flat(CONTROLS))
        self.assertIn("take the word of whoever gives the command, and so does C12 when you give a ticket up", flat(CONTROLS))
        self.assertIn("Every role but the builder can move a ticket to `done` with `tools/ticket.py`, and can write by hand in a ticket's file. That you "
                      "gave it up no agent writes there (`hooks/protect_tests.py`), but one could take it out by hand", flat(CONTROLS))
        for old, new, kept in (("stage: blocked", "stage: blocked\ngiven_up: yes", True), ("given_up: yes", "given_up: no", False)):
            path = self.game / "tickets" / "T-0009.md"
            path.write_text("---\nid: T-0009\nstage: blocked\n%s---\n" % ("" if kept else "given_up: yes\n"), encoding="utf-8")
            self.assertEqual(bool(protect_tests.by_hand(str(path), "tech-lead", str(self.root), None, {"old_string": old, "new_string": new})), kept, new)
        self.assertEqual({self.refused(self.game / "tickets" / "T-0001.md", role) for role in factory_common.ACTORS if role != "builder"}, {None})
        self.assertIn("Nobody else may: a guard stops an agent that tries", flat(README))

    def test_what_a_run_without_godot_ends_in(self):
        """CONTROLS.md, C8. dotnet is stood in for: this is about the last line, and tests/test_c_checks.py about the rest."""
        def played(_, *args):
            return types.SimpleNamespace(returncode=0, stderr="", stdout="SMOKE OK ticks=600\n" if args else "ALL 3 TESTS PASSED\n")
        with mock.patch.multiple(checks.Runner, build=lambda _: (True, ""), simtests=played), \
                mock.patch.object(checks.shutil, "which", return_value="dotnet"):
            os.environ["GODOT_BIN"] = "none"
            said = [self.told("checks", str(TEMPLATE), "--controls", "C8", *godot)[1].splitlines() for godot in ([], ["--godot"])]
        ends = tuple(re.findall(r"\w+", out[-1])[1] for out in said)
        self.assertIn("Without that option the run looks at the rules alone and can still end in %s. Its line then says `not started in "
                      "Godot`. With the option, and without Godot on this computer, the run ends in %s." % ends, flat(CONTROLS))
        self.assertIn("When C8 passed without `--godot`, its own line says `not started in Godot`", flat(LAYOUT))
        self.assertIn("It prints nothing until it has finished", flat(README))
        self.assertEqual([out[0].split()[0] for out in said], ["ID", "ID"])  # the head of the table
        row = next(line for line in said[0] if line.startswith("C8 "))
        self.assertIn("not started in Godot", row)

    def test_the_last_line_of_the_checks(self):
        ends = {how: checks.summarize([("C8", "boot smoke", how, "")])[0] for how in ("pass", "skipped", "fail")}
        self.assertIn("The last line must say `%s`. %s means that a program is missing, %s that something is not as it should be"
                      % (ends["pass"], ends["skipped"].split()[1], ends["fail"].split()[1]), flat(README))
        self.assertIn("The last line is `%s`, `%s` or `%s`" % (
            ends["pass"], ends["skipped"].replace("C8", "..."), ends["fail"].replace("C8", "...")), flat(LAYOUT))

    def test_which_stages_a_rule_leaves_open(self):
        self.assertIn("into no stage but %s while Acceptance criteria" % listed(ticket.UNWRITTEN_STAGES), flat(CONTROLS))
        self.assertIn("moves its ticket only to %s (" % listed(ticket.BUILDER_STAGES), flat(CONTROLS))
        self.assertIn("The builder moves a ticket only to %s (C12)" % listed(ticket.BUILDER_STAGES), flat(LAYOUT))

    def test_what_a_landing_looks_at_outside_the_copy(self):
        worktree = importlib.import_module("worktree")
        own = set(worktree.STUDIO_OWN)
        said = next(re.findall(re.escape(begins) + r"(.*?)\. ", controls()["C3"][3])[0] for begins, _ in self.WHO)
        self.assertEqual({name.strip("/") for name in spans(said)} - own, set(), "what no agent may write is looked at once more")
        self.assertIn("They do not look at the rest, such as the log (C16) or a game's requests and its map", flat(CONTROLS))
        self.assertEqual({"log", "requests", "game-map.json"} & (own | set(worktree.GAME_OWN)), set())

    def test_where_the_logs_go(self):
        self.assertIn("Without `STUDIO_TRACE` it takes both logs", flat(LAYOUT))
        self.assertEqual(factory_common.trace_path(), factory_common.events_path())  # this test's studio sets STUDIO_EVENTS alone

    def test_what_the_state_counts(self):
        """C23 is off, and its row says what is counted all the same."""
        self.assertIn("`python tools/studio_events.py state` counts what was blocked, checks that failed, and bugs", controls()["C23"][3])
        code, said = self.told("studio_events", "state")
        self.assertEqual(code, 0)
        self.assertLessEqual({"controls_blocked", "checks_fail", "bugs_reported"}, set(json.loads(said)["metrics"]))


class ReadmeTests(Case):
    """README.md is for somebody who has never programmed and does what it says, line by line."""

    def test_the_tool_and_the_table_send_people_to_the_same_pages(self):
        import setup_computer
        table = " ".join(r[2] for r in rows(section(read(README), "### What it needs")))
        self.assertEqual([page for _, page in setup_computer.HOW.values() if "(%s)" % page.split()[0] not in table], [])
        self.assertIn("dotnet-sdk-%d.0 " % setup_computer.NET, read("tools/cloud_setup.sh"))

    def test_an_agent_can_get_it_running(self):
        """The first section sends an agent that was given the address and nothing else to its lines. What stands there is what the tool
        says next, in the same order, and it ends before the first game."""
        import setup_computer
        first, steps = section(read(README), "## Get it running"), section(read(README), "## Line by line")
        self.assertIn('Claude goes by "Line by line", further down', first)
        said = io.StringIO()
        with mock.patch.object(setup_computer, "look", return_value=[]), contextlib.redirect_stdout(said), mock.patch.dict(os.environ):
            for name in ("CLAUDE_CODE_REMOTE", "CLAUDECODE"):
                os.environ.pop(name, None)
            self.assertEqual(setup_computer.tell(), 0)
        lines = re.findall(r"(?m)^  (python \S+\.py.*)$", said.getvalue())
        self.assertEqual(len(lines), 2, said.getvalue())
        typed = [line for kind, block in fenced(steps) if kind == "powershell" for line in block]
        self.assertEqual(typed[2:], [setup_computer.LINE] + lines)
        address = "https://github.com/solorzao/seedworks-grove"
        self.assertEqual(typed[:2], ["git clone " + address, "cd seedworks-grove"])
        self.assertIn("> Clone %s and get it running as its README says." % address, first)
        self.assertIn("**5. An agent stops here**, unless its session was started in this very folder.", steps)
        self.assertIn("steps 1 to 4 under \"Line by line\" in [README.md](README.md)", flat("AGENTS.md"))
        for name in ("Open a folder", "Local", "Worktree off"):  # the words of the app, once for the person and once in the tool
            self.assertIn(name, first)
            self.assertIn(name, said.getvalue())

    def test_what_is_typed_can_be_typed(self):
        blocks = ["\n".join(lines) for kind, lines in fenced(read(README)) if kind == "powershell"]
        self.assertEqual([b for b in blocks if "<" in b or ">" in b], [], "PowerShell takes these for signs of its own")

    def test_a_day_begins_with_one_command(self):
        """/run-studio stands behind the setting up and before every other command, with what the studio needs while it works by itself."""
        page = read(README)
        self.assertEqual(re.findall(r"(?i)type `(/[a-z-]+)", section(page, "## Get it running")), ["/cd", "/run-studio"])
        heads = re.findall(r"(?m)^## (.+)$", page)
        self.assertEqual(heads[:3], ["A sentence goes in, a small game comes out", "Get it running", "A day with the studio"])
        self.assertLess(heads.index("Look at the state"), heads.index("Line by line"))  # what a newcomer needs comes first
        day = section(page, "## A day with the studio")
        self.assertLess(page.index(day), page.index("## How a game comes to be"))
        for said in ('in the mode "Auto"', "it keeps the computer from falling asleep", "On battery it does not do that", "the window of Claude Code open", "Your silence is no yes", "goes on with the rest",
                     "**While you sleep**", "**To hold it**", "**To end it**", "the allowance of your plan", "`/remote-control`", "In the cloud there is no page"):
            self.assertIn(said, " ".join(day.split()))

    def test_who_is_asked_before_a_file_is_written(self):
        """The studio's settings choose no permission mode, so README.md says how a person does it. The app has other words for them
        than the line at the bottom of a terminal: these are the ones of its documentation, and of the screen of Claude Code 2.1.358."""
        self.assertIn('choose the mode "Auto". In the app it stands under the box you type in. In a terminal it stands in the line at the bottom, '
                      '`auto mode on`,', flat(README))
        self.assertIn('"Accept edits", `accept edits on`,', flat(README))
        self.assertNotIn("defaultMode", read(".claude/settings.json"))

    def test_a_question_in_the_window_is_told_as_the_guard_treats_it(self):
        """It waited there for ever once, and one document went on saying so when it no longer did."""
        import keep_going
        self.assertEqual((round(keep_going.WAIT / 60), keep_going.MOST), (2, 3))
        for page in (README, CONTROLS):
            for said in ("two minutes", "the answer is no", 'In another mode than "Auto"', "three times"):
                self.assertIn(said, flat(page), page)
        self.assertNotIn("would stand still at once", read("docs/plans/2026-12-31-the-studio-works-by-itself.md"))

    def test_the_machines_of_github_are_counted(self):
        self.assertEqual(len(re.findall(r"\{system: ", read(".github/workflows/tests.yml"))), 10)
        self.assertIn("on ten machines that share the tests", flat(SEAMS))

    def test_the_head_of_a_tool_names_every_option_that_it_takes(self):
        """An agent reads the head and not the code. `--answer` was missing in three of them, and a run gets nothing given up without it."""
        for tool in sorted((ROOT / "tools").glob("*.py")):
            text = tool.read_text(encoding="utf-8")
            head = ast.get_docstring(ast.parse(text)) or ""
            for short, option in re.findall(r'add_argument\((?:"(-\w)", )?"(--[a-z-]+)"', text):
                self.assertRegex(head, r"(?<![\w-])(%s)(?![\w-])" % "|".join(filter(None, (short, option))), "%s %s" % (tool.name, option))

    def test_what_only_the_cloud_asks_for(self):
        """The conversation is told to ask whether to push, and the person what happens without it."""
        cloud = " ".join(section(read(README), "## In the cloud").split())
        self.assertRegex(cloud, r'^[^*]*first get what is new in it \("A place of your own"\): an older one lacks files')  # before step 1
        self.assertIn("with this one repository and no other", cloud)
        self.assertIn("What was not pushed, that is sent to GitHub, is lost with that computer. Say yes when Claude asks", cloud)
        self.assertIn("whatever is not pushed is lost with the machine. Say so, and ask whether you may push it to `main`", flat("CLAUDE.md"))

    def test_the_person_is_told_what_to_write(self):
        """The three documents that the first gate and the plan are made from, by the map's own word, and where they lie."""
        wanted = [re.match(r"docs/([\w-]+\.md)", part["answered_in"]).group(1)
                  for part in json.loads(read("catalog/game-map.json"))["parts"] if part["stage"] == "concept"]
        row = next(r[1] for r in rows(section(read(README), "## How a game comes to be")) if r[0] == "Your idea")
        self.assertEqual({s for s in spans(row) if s.endswith(".md")}, set(wanted))
        self.assertIn("in three files in `games/<name>/docs/`", row)
        blanks = {p.name for folder in (TEMPLATE / "docs", ROOT / "templates/docs") for p in folder.glob("*.md")}
        self.assertEqual(set(wanted) - blanks, set())

    def test_the_pictures_are_there_and_small_and_have_words(self):
        """Every copy of the studio carries them. What a program hides in a picture, such as a path or a name, nobody sees by looking."""
        shown = dict((name, words) for words, name in re.findall(r"!\[([^\]]*)\]\(([^)]+)\)", read(README)))
        self.assertGreater(len(shown), 1)
        self.assertEqual(set(shown), {rel(p) for p in (ROOT / "docs" / "pictures").iterdir() if p.name[0] != "."})  # a Mac puts a hidden one there
        self.assertIn("a program pressed the key", section(read(README), "## A sentence goes in, a small game comes out"))  # nobody has played it
        for name, words in shown.items():
            data, film = (ROOT / name).read_bytes(), name.endswith(".webp")
            at, kinds = 12 if film else 8, set()
            while at < len(data):
                kinds.add(data[at:at + 4] if film else data[at + 4:at + 8])
                size = int.from_bytes(data[at + 4:at + 8], "little") if film else int.from_bytes(data[at:at + 4], "big")
                at += 8 + size + size % 2 if film else 12 + size
            with self.subTest(name):
                self.assertGreater(len(words), 40, "somebody who cannot see it is told too little")
                self.assertLess(len(data), 300_000)
                self.assertLessEqual(int.from_bytes(data[24:27], "little") + 1 if film else int.from_bytes(data[16:20], "big"), 1600)
                self.assertLessEqual(kinds, {b"VP8X", b"ANIM", b"ANMF"} if film else {b"IHDR", b"PLTE", b"IDAT", b"IEND"})


class LayoutTests(Case):
    def test_every_event_type_is_written_down_with_its_writer(self):
        found, table = [], {}
        for kind, where, writers, fields in event_rows():
            self.assertNotIn(kind, table, "twice")
            table[kind] = (where, spans(writers), set(re.findall(r"`(\w+)`", fields)))
        for kind, files in types_in_code().items():
            if kind not in table:
                found.append("%s (%s) is not in the table" % (kind, ", ".join(sorted(files))))
        for kind, (where, writers, fields) in table.items():
            if (where == "trace") != (kind in factory_common.TRACE_TYPES):
                found.append("%s goes to the other file" % kind)
            there = [w for w in writers if (ROOT / w).is_file()]
            found += ["%s: %s is not there" % (kind, w) for w in writers if w not in there]
            found += ["%s does not write %s" % (w, kind) for w in there if kind not in re.findall(EVENT_TYPE, read(w))]
            found += ["%s writes %s, and the table does not say so" % (w, kind) for w in written().get(kind, {})
                      if w not in writers and not w.startswith((".claude/agents/", ".claude/skills/"))]
            if len(there) == len(writers):
                text = "\n".join(read(w) for w in there)
                found += ["%s: nothing in %s says %s" % (kind, ", ".join(writers), f) for f in fields if not re.search(r"\b%s\b" % f, text)]
            if kind != "control.blocked":  # its fields differ with each refusal, and the table says so
                found += ["%s: %s also gives %s" % (kind, w, f) for w, given in written().get(kind, {}).items()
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
        for field in ticket._FIELDS + ("experiment_ref", "part", "given_up"):
            self.assertIn("`%s`" % field, life)

    def test_every_environment_variable(self):
        table = {name for r in rows(section(read(LAYOUT), "## The environment variables")) for name in spans(r[0])}
        theirs = ("DOTNET_", "MSBUILD", "PYTHON", "GIT_", "LC_", "LANG", "SystemRoot")  # dotnet's, Python's, git's, and the system's
        used = {name for name in variables() if not name.startswith(theirs)}
        self.assertEqual(sorted(used - table), [])
        self.assertEqual(sorted(table - used), [], "in the table and in no file")

    def test_every_route_of_the_dashboard(self):
        server = read("dashboard/server.py")
        routes = set(re.findall(r"`((?:GET|POST) /api/\w+)`", section(read(LAYOUT), "### What is worked out from it")))
        self.assertEqual({r.split()[1] for r in routes}, set(re.findall(r'"(/api/\w+)"', server)))
        for route in routes:
            self.assertRegex(server, r"(?m)^  %s\s+%s\b" % tuple(route.split()))
        words = {word for row in rows(section(read(LAYOUT), "### What is worked out from it")) for word in spans(row[1]) if re.fullmatch(r"[a-z-]+", word)}
        self.assertEqual(sorted(word for word in words if not re.search(r"['\"]%s['\"]" % word, server)), [], "a field that the server does not know")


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


if __name__ == "__main__":
    unittest.main()
