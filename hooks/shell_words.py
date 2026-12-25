r"""Reads a shell command and says what it would do. Nothing of the command is run.

Controls: none of its own. hooks/shell_guard.py decides with it, for C3, C5, C12, C16, C19, C24, C25, C27 and C28.
Principles: P3 (enforce, don't ask).

`read(command, shell, cwd)` follows a command of Bash or PowerShell from its first word to its last and gives a Reader:

- writes   the files it writes, moves or deletes (Write)
- starts   the studio's own tools that it starts, and where in the command `--as` belongs (Start); also a `claude`, and whether the
           studio's hooks would run in it
- gits     what it asks of git (Git)
- calls    requests to the dashboard's /api/gate and /api/request
- trouble  why the command, or a part of it, could not be read; empty when all of it was

What decides where a path leads is followed: cd (into a folder that is not there: both what follows when it fails and what
follows when it does not), pushd, git -C, subshells, NAME=value, ~, $HOME, {a,b}, * and ?, loops, if and case (every way
through them), functions, here-documents, xargs, find, `$(...)` of the usual small programs, and programs that are given to
bash -c, eval, python -c, node -e, powershell -Command, cmd /c and the like.

A text that is not known before the command runs holds a mark in the place of what is missing:

- ANY   any text at all: a variable that nobody set here, or what an unknown program prints
- PART  a text without a slash: a number, a date, a name that a program picks
- STAR, ONE   the * and ? that the shell fills in with the files that are there
- DEEP  as the name of a folder: this folder and every folder below it
- SOME  as the name of a folder: one folder somewhere in here, and which one is not known

What it does not see: what a program does that lies in a file of its own (a script on disk, a C# file or a project file that
dotnet is given, a test run), what comes in from another machine, and names that are put together from pieces so that nobody
should recognise them. Python programs are read as Python; in other languages the names of files are looked for in the text.
"""
import collections
import fnmatch
import io
import itertools
import os
import posixpath
import re
import time

ANY, PART, STAR, ONE, DEEP, SOME = "\ue000", "\ue001", "\ue002", "\ue003", "\ue004", "\ue005"
MARKS = re.compile("[\ue000-\ue005]")
WINDOWS = os.name == "nt"
HOME = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the studio that this file belongs to
SECONDS = 2.0  # how long a command may take to read
DEEPEST = 40  # how deep commands may lie in each other
LONGEST = 200000  # characters of a text that is followed; a longer one is ANY
LONG_PATH = 5000  # characters of a path; Linux takes 4096
SKIPPED = (".git", ".godot", "bin", "obj", "node_modules", "__pycache__", ".vs")  # folders nobody looks into for files of a game

# path: absolute, with / between the names. kind: "write", "gone" (deleted or moved away), "git" (git puts back what a commit
# holds, and what was not committed is lost). tree: everything below the folder too; then source is the folder that is copied
# there, if there is one, and names are the files that git says it would touch, or None when it did not say.
Write = collections.namedtuple("Write", "path kind tree source names", defaults=(False, None, None))
# tool: "ticket". at: where in the command --as belongs, or None, and then why says what stands in the way. typed: the places of
# an --as that is there already. role, ticket: what the command itself has set STUDIO_ROLE and STUDIO_TICKET to by then, "" for
# one that it takes away, else None. For a session of Claude Code's own the tool is "claude", at is the place in front of the
# command that starts it (0 in PowerShell), and why says what keeps the studio's hooks from running in it, if anything does.
Start = collections.namedtuple("Start", "tool args at typed why role ticket")
# moves: it leaves the branch for another one or for a commit. message: the text of the commit that it makes.
Git = collections.namedtuple("Git", "sub args moves message")


class Unreadable(Exception):
    """The command, or a part of it, cannot be read. Its text says why."""


class TimeUp(Unreadable):
    """There is no time left to read any more of it."""


class Clock:
    """Stops a reading that takes too long. It counts the time this program works, not the time a busy machine lets pass."""

    def __init__(self, seconds):
        self.end, self.steps = time.process_time() + seconds, 0

    def tick(self):
        self.steps += 1
        if self.steps % 32 == 0 and time.process_time() > self.end:
            raise TimeUp("it takes too long to read")


# ---------------------------------------------------------------- Bash: from text to nested tuples

_RUN = re.compile(r"[^\s|&;()<>'\"\\$`*?\[\]{},~]+")  # what stands for itself outside of quotes
_IN_QUOTES = re.compile(r'[^"\\$`]+')
_IN_HERE = re.compile(r"[^\\$`]+")
_BLANKS = re.compile(r"(?:[ \t]|\\\r?\n|\r(?=\n|\Z))+")
_COMMENT = re.compile(r"#[^\n]*")
_END = r"(?=[\s;|&()<>]|$)"
_STOP = re.compile(r"(?:then|do|done|fi|elif|else|esac|\})" + _END)
_BEGIN = re.compile(r"(?:if|while|until|for|select|case|function|time|coproc|!|\{|\[\[)" + _END)
_TURN = re.compile(r"(\d+|\{\w+\})?(<<<|<<-|<<|<>|<&|<(?!\()|>>|>\||>&|>(?!\()|&>>|&>)")
_ASSIGN = re.compile(r"([A-Za-z_]\w*)(\[[^\]\n]*\])?(\+?=)")
_NAME = re.compile(r"[A-Za-z_]\w*")
_SPECIAL = re.compile(r"[0-9@*#?$!\-]")
_OPERATION = re.compile(r":?[-=?+]|%%?|##?|//?|\^\^?|,,?|@|:")
_IN_BRACES = re.compile(r"[^}\"'\\$`*?\[\]/]+")
_ANSI = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "v": "\v"}
_DECLARES = ("declare", "typeset", "local", "readonly", "export")


class Word:
    """One word: its parts, and where it stands in the text.

    A part is ("t", text, quoted), ("s", a sign that means something outside of quotes), ("v", name, index, operation, parts,
    quoted) for a variable, ("c", commands, quoted) for what commands print, ("n", parts, quoted) for a number that is worked
    out, or ("p", commands) for <( ) and >( ).
    """
    __slots__ = ("parts", "start", "end")

    def __init__(self, parts, start, end):
        self.parts, self.start, self.end = parts, start, end

    def bare(self):
        """The text of a word that is written out and not quoted, else None."""
        return "".join(p[1] for p in self.parts) if all(p[0] == "s" or p[0] == "t" and not p[2] for p in self.parts) else None


class Bash:
    """Reads Bash's grammar. `parse` gives (commands, what was wrong or None); the commands before a mistake are kept."""

    def __init__(self, text, clock, depth=0):
        self.text, self.n, self.i, self.clock, self.depth, self.here = text, len(text), 0, clock, depth, []

    def parse(self):
        done, wrong = [], None
        try:
            self.commands(done)
            if self.i < self.n:
                raise Unreadable("%r stands where a command should" % self.text[self.i:self.i + 12])
        except Unreadable as e:
            wrong = str(e)
        except RecursionError:
            wrong = "it is nested too deep"
        return ("list", done), wrong

    def at(self, pattern):
        return re.compile(pattern).match(self.text, self.i, self.n)

    def ahead(self, text):
        return self.text.startswith(text, self.i, self.n)

    def blanks(self):
        while self.i < self.n:
            m = _BLANKS.match(self.text, self.i, self.n)
            if m:
                self.i = m.end()
            elif self.text[self.i] == "#":
                self.i = _COMMENT.match(self.text, self.i, self.n).end()
            else:
                return

    def lines(self):
        """Pass over blanks, comments and line ends."""
        self.blanks()
        while self.i < self.n and self.text[self.i] == "\n":
            self.line_end()
            self.blanks()

    def line_end(self):
        """A line ends here. The texts of the here-documents that were begun in it come next."""
        self.i += 1
        waiting, self.here = self.here, []
        for here in waiting:
            _, tabs, quoted, delimiter = here[:4]
            line = r"(?m)^%s%s" % (r"\t*" if tabs else "", re.escape(delimiter))
            end = (re.compile(line + r"\r?$").search(self.text, self.i, self.n)
                   or re.compile(line + r"(?=\))").search(self.text, self.i, self.n))
            start, stop = self.i, end.start() if end else self.n
            parts = [("t", self.text[start:stop], True)]
            if not quoted:
                depth = self.depth
                try:
                    parts = self.quoted(_IN_HERE, stop)
                except Unreadable:  # Bash finds that out only when it fills in the text
                    self.depth, self.here = depth, []
                    parts.append(("t", ANY, True))
            if tabs:
                parts = [("t", re.sub(r"(?m)^\t+", "", p[1]), True) if p[0] == "t" else p for p in parts]
            here[4] = Word(parts, start, stop)
            self.i = end.end() if end else self.n
            if self.ahead("\n"):
                self.i += 1

    def eat(self, word):
        self.lines()
        if not self.at(re.escape(word) + (_END if word[-1].isalpha() or word == "}" else "")):
            raise Unreadable("%r is missing" % word)
        self.i += len(word)

    # ---- commands

    def commands(self, done=None):
        """Commands, up to a word or a sign that ends them."""
        done = [] if done is None else done
        while True:
            self.lines()
            if self.i >= self.n or self.text[self.i] in ");" or _STOP.match(self.text, self.i, self.n):
                return ("list", done)
            self.clock.tick()
            node = self.chain()
            self.blanks()
            if self.ahead("&"):
                node = ("back", node)
                self.i += 1
            elif self.ahead(";") and not self.ahead(";;") and not self.ahead(";&"):
                self.i += 1
            elif self.i < self.n and self.text[self.i] not in "\n);":
                raise Unreadable("%r stands where a command should end" % self.text[self.i:self.i + 12])
            done.append(node)

    def some(self):
        node = self.commands()
        if not node[1]:
            raise Unreadable("a command is missing")
        return node

    def chain(self):
        first, rest = self.pipeline(), []
        while True:
            self.blanks()
            op = self.text[self.i:min(self.i + 2, self.n)]
            if op not in ("&&", "||"):
                return ("chain", first, rest) if rest else first
            self.i += 2
            self.lines()
            rest.append((op, self.pipeline()))

    def pipeline(self):
        nodes = [self.command()]
        while True:
            self.blanks()
            if not self.ahead("|") or self.ahead("||"):
                return ("pipe", nodes) if len(nodes) > 1 else nodes[0]
            self.i += 2 if self.ahead("|&") else 1
            self.lines()
            nodes.append(self.command())

    def deeper(self, step):
        self.depth += step
        if self.depth > DEEPEST:
            raise Unreadable("it is nested too deep")

    def command(self):
        self.deeper(1)
        self.blanks()
        if self.i >= self.n:
            raise Unreadable("a command is missing")
        begin = _BEGIN.match(self.text, self.i, self.n)
        end = self.number_ends(self.i + 2) if self.ahead("((") else None
        if end is not None:
            node = ("math", self.within(self.i + 2, end))
            self.i = end + 2
            node = self.turned(node)
        elif self.ahead("("):
            self.i += 1
            node = ("sub", self.some())
            self.eat(")")
            node = self.turned(node)
        elif begin:
            self.i = begin.end()
            node = self.compound(begin.group())
        else:
            node = self.simple()
        self.deeper(-1)
        return node

    def compound(self, word):
        if word == "!":
            return self.command()
        if word in ("time", "coproc"):
            self.blanks()
            while word == "time" and self.at(r"-p(?=\s)|--(?=\s)"):
                self.i += 2
                self.blanks()
            if self.i >= self.n or self.text[self.i] in "\n;|&":
                return ("list", [])
            return self.command() if word == "time" else ("back", self.command())
        if word == "{":
            node = ("group", self.some())
            self.eat("}")
        elif word == "[[":
            node = ("test", self.condition())
        elif word == "if":
            node = self.if_()
        elif word in ("while", "until"):
            asked = self.some()
            node = ("loop", asked, self.body())
        elif word in ("for", "select"):
            node = self.for_()
        elif word == "case":
            node = self.case()
        else:  # function name [()] body
            self.blanks()
            name = self.word().bare() or ""
            self.blanks()
            m = self.at(r"\(\s*\)")
            self.i = m.end() if m else self.i
            self.lines()
            node = ("func", name, self.command())
        return self.turned(node)

    def if_(self):
        ways = []
        while True:
            asked = self.some()
            self.eat("then")
            ways.append((asked, self.some()))
            self.lines()
            m = _STOP.match(self.text, self.i, self.n)
            word = m.group() if m else ""
            self.i += len(word)
            if word == "fi":
                return ("if", ways, None)
            if word == "else":
                other = self.some()
                self.eat("fi")
                return ("if", ways, other)
            if word != "elif":
                raise Unreadable("'fi' is missing")

    def body(self):
        self.lines()
        begin, end = ("{", "}") if self.ahead("{") else ("do", "done")
        self.eat(begin)
        node = self.some()
        self.eat(end)
        return node

    def for_(self):
        self.blanks()
        if self.ahead("(("):
            end = self.number_ends(self.i + 2)
            if end is None:
                raise Unreadable("'))' is missing")
            head = ("math", self.within(self.i + 2, end))
            self.i = end + 2
            self.blanks()
            self.i += 1 if self.ahead(";") else 0
            return ("loop", ("list", [head]), self.body())
        m = _NAME.match(self.text, self.i, self.n)
        if not m:
            raise Unreadable("the name behind 'for' is missing")
        self.i, words = m.end(), None
        self.lines()
        if self.at(r"in(?=[\s;]|$)"):
            self.i, words = self.i + 2, []
            self.blanks()
            while self.i < self.n and self.text[self.i] not in ";\n":
                words.append(self.word())
                self.blanks()
        self.i += 1 if self.ahead(";") else 0
        return ("for", m.group(), words, self.body())

    def case(self):
        self.blanks()
        what, ways = self.word(), []
        self.eat("in")
        while True:
            self.lines()
            if self.at("esac" + _END):
                self.i += 4
                return ("case", what, ways)
            self.i += 1 if self.ahead("(") else 0
            patterns = []
            while True:
                self.blanks()
                patterns.append(self.word())
                self.blanks()
                if not self.ahead("|"):
                    break
                self.i += 1
            self.eat(")")
            ways.append((patterns, self.commands()))
            self.lines()
            m = self.at(";;&|;;|;&")
            self.i = m.end() if m else self.i

    def condition(self):
        """The words of [[ ... ]], where < and > compare and send nothing anywhere."""
        words = []
        while True:
            self.lines()
            if self.i >= self.n:
                raise Unreadable("']]' is missing")
            if self.at(r"\]\]" + _END):
                self.i += 2
                return words
            if self.text[self.i] in "()<>&|" and not self.at(r"[<>]\("):
                self.i += 1
                continue
            words.append(self.word())
            if words[-1].bare() == "=~":  # what follows is a pattern: the signs in it are no commands
                self.blanks()
                level, start, parts = 0, self.i, []
                while self.i < self.n and not (self.text[self.i].isspace() and level <= 0):
                    if self.text[self.i] in "()|&;<>" or self.text[self.i].isspace():
                        level += {"(": 1, ")": -1}.get(self.text[self.i], 0)
                        self.i += 1
                    else:
                        parts += self.word().parts
                words.append(Word(parts, start, self.i))

    def turned(self, node):
        found = []
        while True:
            self.blanks()
            one = self.turn()
            if one is None:
                return ("with", node, found) if found else node
            found.append(one)

    def turn(self):
        """A redirection that stands here: [sign, word, number in front], or ["<<", tabs, quoted, delimiter, text]. Else None."""
        m = _TURN.match(self.text, self.i, self.n)
        if not m:
            return None
        self.i, op = m.end(), m.group(2)
        self.blanks()
        if self.i >= self.n or self.text[self.i] in "\n;|&)":
            raise Unreadable("%s leads nowhere" % op)
        word = self.word()
        if op not in ("<<", "<<-"):
            return [op, word, m.group(1)]
        quoted = any(p[0] == "t" and p[2] for p in word.parts)
        plain = all(p[0] in "ts" for p in word.parts)
        here = ["<<", op == "<<-", quoted, "".join(p[1] for p in word.parts) if plain else self.text[word.start:word.end],
                Word([], self.i, self.i)]
        self.here.append(here)
        return here

    def simple(self):
        """NAME=value ..., words and redirections, up to the end of the command; or a function: name() { ... }."""
        self.clock.tick()
        sets, words, turns, declares = [], [], [], False
        while True:
            self.blanks()
            if self.i >= self.n or self.text[self.i] in "\n;|)" or self.ahead("&") and not self.ahead("&>"):
                break
            one = self.turn()
            if one is not None:
                turns.append(one)
                continue
            m = _ASSIGN.match(self.text, self.i, self.n) if not words or declares else None
            if m:
                self.i = m.end()
                if self.ahead("("):
                    value = self.array()
                elif self.i >= self.n or self.text[self.i] in " \t\r\n;|&)":
                    value = Word([], self.i, self.i)
                else:
                    value = self.word()
                sets.append((m.group(1), m.group(2), m.group(3), value))
                continue
            if self.text[self.i] == "(":
                m, name = self.at(r"\(\s*\)"), words[0].bare() if len(words) == 1 and not sets and not turns else None
                if not m or not name:
                    raise Unreadable("'(' stands where it means nothing")
                self.i = m.end()
                self.lines()
                return self.turned(("func", name, self.command()))
            words.append(self.word())
            declares = declares or len(words) == 1 and words[0].bare() in _DECLARES
        if not (sets or words or turns):
            raise Unreadable("a command is missing")
        return ("simple", sets, words, turns)

    def array(self):
        words = []
        self.i += 1
        while True:
            self.lines()
            if self.ahead(")"):
                self.i += 1
                return words
            if self.i >= self.n:
                raise Unreadable("')' is missing")
            m = self.at(r"\[[^\]\n]*\]\+?=")
            self.i = m.end() if m else self.i
            words.append(self.word())

    # ---- words

    def word(self):
        text, n, start, parts = self.text, self.n, self.i, []
        while self.i < n:
            m = _RUN.match(text, self.i, n)
            if m:
                parts.append(("t", m.group(), False))
                self.i = m.end()
                continue
            c = text[self.i]
            if c == "'":
                parts.append(self.single())
            elif c == '"':
                self.i += 1
                parts += self.quoted(_IN_QUOTES) or [("t", "", True)]
                self.i += 1
            elif c == "\\":
                m = _BLANKS.match(text, self.i, n)  # a line that goes on in the next one
                if not m:
                    parts.append(("t", text[self.i + 1:self.i + 2] or "\\", True))
                self.i = self.i + 2 if not m else self.i + (3 if text[self.i + 1] == "\r" else 2)
            elif c in "$`":
                parts.append(self.dollar(False))
            elif c in "<>" and text.startswith("(", self.i + 1, n):
                self.i += 2
                node = self.nested()
                self.eat(")")
                parts.append(("p", node))
            elif c == "(" and parts and parts[-1][:1] + parts[-1][2:] in (("s",), ("t", False)) and parts[-1][1][-1:] in tuple("?*+@!"):
                self.i = self.closing(self.i)  # !(a|b) and the like: read as a pattern that fits anything
                before = parts.pop()
                parts += [(before[0], before[1][:-1], *before[2:])] * (len(before[1]) > 1) + [("s", "*")]
            elif c in "*?[]{},~":
                parts.append(("s", c))
                self.i += 1
            else:
                break
        if self.i == start:
            raise Unreadable("%r stands where a word should" % text[self.i:self.i + 12])
        return Word(parts, start, self.i)

    def single(self):
        end = self.text.find("'", self.i + 1, self.n)
        if end < 0:
            raise Unreadable("a ' has no end")
        start, self.i = self.i + 1, end + 1
        return ("t", self.text[start:end], True)

    def closing(self, i):
        """Where the bracket ends that opens at i."""
        level = 0
        for m in re.compile("[()]").finditer(self.text, i, self.n):
            level += 1 if m.group() == "(" else -1
            if level == 0:
                return m.end()
        raise Unreadable("')' is missing")

    def quoted(self, run, end=None):
        """The parts of a text in double quotes, up to the closing one, or of a here-document, up to end."""
        parts, until, self.n = [], self.n, self.n if end is None else end
        try:
            while self.i < self.n:
                m, c = run.match(self.text, self.i, self.n), self.text[self.i]
                if m:
                    parts.append(("t", m.group(), True))
                    self.i = m.end()
                elif c == '"':
                    return parts
                elif c == "\\":
                    follows = self.text[self.i + 1:min(self.i + 2, self.n)]
                    if follows != "\n":
                        parts.append(("t", follows if follows and follows in ('$`\\' if end is not None else '$`"\\') else "\\" + follows, True))
                    self.i += 2
                else:
                    parts.append(self.dollar(True))
            if end is None:
                raise Unreadable('a " has no end')
            return parts
        finally:
            self.n = until

    def within(self, start, end):
        """The parts between two places, read as in double quotes: for commands that lie in an arithmetic expression."""
        self.i = start
        return self.quoted(_IN_HERE, end)

    def number_ends(self, start):
        """Where the )) of an arithmetic expression stands that begins at start, or None when it is none."""
        level = 0
        for m in re.compile(r"[()]|'[^']*'|\"(?:[^\"\\]|\\.)*\"|\\.", re.S).finditer(self.text, start, self.n):
            if m.group() == "(":
                level += 1
            elif m.group() == ")":
                if level == 0:
                    return m.start() if self.text.startswith("))", m.start(), self.n) else None
                level -= 1
        return None

    def dollar(self, quoted):
        """What a $ or a ` begins."""
        text, i, n = self.text, self.i, self.n
        if text[i] == "`":
            return self.backquoted(quoted)
        end = self.number_ends(i + 3) if text.startswith("$((", i, n) else None
        if end is not None:
            parts = self.within(i + 3, end)
            self.i = end + 2
            return ("n", parts, quoted)
        if text.startswith("$(", i, n):
            self.i = i + 2
            node = self.nested()
            self.eat(")")
            return ("c", node, quoted)
        if text.startswith("${", i, n):
            return self.braced(quoted)
        if text.startswith("$[", i, n) and text.find("]", i, n) > 0:
            self.i = text.find("]", i, n) + 1
            return ("n", [], quoted)
        if not quoted and text.startswith("$'", i, n):
            m = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S).match(text, i, n)
            if not m:
                raise Unreadable("a ' has no end")
            self.i = m.end()
            return ("t", re.sub(r"\\(x[0-9a-fA-F]{1,2}|u[0-9a-fA-F]{1,4}|U[0-9a-fA-F]{1,8}|[0-7]{1,3}|.)", _ansi, m.group(1), flags=re.S), True)
        if not quoted and text.startswith('$"', i, n):  # a text to be translated
            self.i = i + 1
            return ("t", "", False)
        m = _NAME.match(text, i + 1, n) or _SPECIAL.match(text, i + 1, n)
        self.i = m.end() if m else i + 1
        return ("v", m.group(), None, None, None, quoted) if m else ("t", "$", True)

    def backquoted(self, quoted):
        text, i, n = self.text, self.i, self.n
        end = i + 1
        while end < n and text[end] != "`":
            end += 2 if text[end] == "\\" else 1
        if end >= n:
            raise Unreadable("a ` has no end")
        raw = text[i + 1:end]
        inner = re.sub(r"\\([\\`$%s])" % ('"' if quoted else ""), r"\1", raw)
        if inner == raw:  # nothing had to be taken out, so it is read where it stands
            self.i, self.n = i + 1, end
            node = self.nested()
            wrong = "%r stands where a command should" % text[self.i:self.i + 12] if self.i < end else None
        else:
            inside = Bash(inner, self.clock, self.depth + 1)
            node, wrong = inside.parse()
            node = ("moved", node)
        self.i, self.n = end + 1, n
        if wrong:
            raise Unreadable(wrong)
        return ("c", node, quoted)

    def nested(self):
        self.deeper(1)
        waiting, self.here = self.here, []
        node = self.commands()
        self.here += waiting
        self.deeper(-1)
        return node

    def braced(self, quoted):
        """${name}, ${#name}, ${!name}, ${name[index]} and ${name<operation>parts}."""
        text, n, before = self.text, self.n, ""
        self.i += 2
        if text[self.i:self.i + 1] in ("#", "!") and text[self.i + 1:self.i + 2] not in ("}", ""):
            before = text[self.i]
            self.i += 1
        m = _NAME.match(text, self.i, n) or self.at("[0-9]+") or _SPECIAL.match(text, self.i, n)
        if not m:
            raise Unreadable("%r is no variable" % text[self.i - 2:self.i + 8])
        name, self.i, index, parts = m.group(), m.end(), None, None
        if self.ahead("["):
            end = text.find("]", self.i, n)
            if end < 0:
                raise Unreadable("']' is missing")
            index, self.i = text[self.i + 1:end], end + 1
        m = _OPERATION.match(text, self.i, n)
        if m:
            self.i = m.end()
            parts = self.to_brace(quoted and m.group().lstrip(":") in ("-", "=", "?", "+"))
        if not self.ahead("}"):
            raise Unreadable("'}' is missing")
        self.i += 1
        return ("v", name, index, before or (m.group() if m else None), parts, quoted)

    def to_brace(self, plain_quotes):
        """The parts up to the } that ends ${name...}. With plain_quotes a ' is a letter like any other."""
        parts, text = [], self.text
        while self.i < self.n and text[self.i] != "}":
            m, c = _IN_BRACES.match(text, self.i, self.n), text[self.i]
            if m:
                parts.append(("t", m.group(), False))
                self.i = m.end()
            elif c == '"':
                self.i += 1
                parts += self.quoted(_IN_QUOTES) or [("t", "", True)]
                self.i += 1
            elif c == "'" and not plain_quotes:
                parts.append(self.single())
            elif c == "\\":
                parts.append(("t", text[self.i + 1:self.i + 2], True))
                self.i += 2
            elif c in "$`":
                parts.append(self.dollar(False))
            else:
                parts.append(("t", c, False) if c == "'" else ("s", c))
                self.i += 1
        return parts


def _ansi(m):
    r"""One sign of $'...': \n, \t, \x41, \101 and the like."""
    code = m.group(1)
    if code[0] in "xuU" and len(code) > 1:
        return chr(min(int(code[1:], 16), 0x10FFFF))
    if code[0] in "01234567":
        return chr(int(code, 8) & 255)
    return _ANSI.get(code, code if code in "\\'\"?" else "\\" + code)


# ---------------------------------------------------------------- what is known while a command is followed

FOLDER = object()  # among World.files: a folder that the command itself made
WORLDS = 12  # how many ways through a command are followed side by side
VALUES = 2000  # how often the body of a loop is followed, each time with its own value
NUMBERS = ("?", "$", "!", "#", "RANDOM", "SECONDS", "LINENO", "UID", "EUID", "PPID", "BASHPID", "EPOCHSECONDS", "SRANDOM", "COLUMNS")
DEVICES = re.compile(r"/dev/(?!shm/)|(?i:(?:.*/)?(?:nul|con|aux|prn))\Z")
MSYS = re.compile(r"/(?:cygdrive/)?([A-Za-z])(?=/|\Z)")
DRIVE = re.compile(r"[A-Za-z]:")


class Arg(str):
    """A word as a program gets it. word: the Word of the command that it is, or None when it is made of something else.

    block and source: the commands in { ... } and their text, when PowerShell hands such a thing over.
    """
    word = block = None
    source = ""


def arg(text, word=None):
    made = Arg(text)
    made.word = word
    return made


class World:
    """What is known at one point of one way through a command."""
    __slots__ = ("cwd", "names", "functions", "given", "stack", "files", "left", "outer", "old", "out", "failed")

    def __init__(self, cwd):
        self.cwd = cwd
        self.old = ANY  # the folder before this one: `cd -`
        self.names = {}  # variables: a text, or a list for an array
        self.functions = {}
        self.given = []  # $1, $2 ...
        self.stack = ()  # of pushd
        self.files = {}  # what the files hold that this command wrote: path -> text, or FOLDER
        self.out = ""  # what was printed so far
        self.left = None  # "exit", "return" or "loop" once this way has come to one; what follows is not run in it
        self.outer = None  # in a function: what the variables held outside that are local in it
        self.failed = False  # the command before was a cd to a folder that is not there

    def copy(self, out=None):
        world = World(self.cwd)
        world.names, world.functions, world.files = dict(self.names), dict(self.functions), dict(self.files)
        world.given, world.stack, world.out, world.left = self.given, self.stack, self.out if out is None else out, self.left
        world.old, world.failed, world.outer = self.old, self.failed, self.outer and dict(self.outer)
        return world

    def same(self, other):
        """True if the two differ in nothing but what they printed and where they come from."""
        return all(getattr(self, name) == getattr(other, name) for name in self.__slots__[:-3])

    def join(self, other):
        """Another way led to the same."""
        self.old, self.failed = self.old if self.old == other.old else ANY, self.failed and other.failed


def one_of(texts):
    """One text for what several ways print: the lines of each of them, every line once."""
    if len(set(texts)) < 2:
        return texts[0] if texts else ""
    return "\n".join(dict.fromkeys(line for t in texts for line in t.split("\n") if line)) + "\n"


def exact(text):
    return not MARKS.search(text)


def fitting(name, wanted):
    """True if a name fits a pattern with * and ?. One so long that trying it takes its time counts as fitting."""
    return len(wanted) > 1000 or fnmatch.fnmatchcase(name, wanted)


def number(text):
    """The number that a text is, or None."""
    return int(text) if text and re.fullmatch("-?[0-9]{1,9}", text) else None


def slashes(path):
    return path.replace("\\", "/") if WINDOWS else path


def base(path):
    return path.rstrip("/").rpartition("/")[2]


def options(args, short="", long=(), glued=""):
    """({option: [its values, or True]}, the other arguments).

    short: the letters that take a value, long: the names that do. glued: letters whose value only ever follows at once (-i.bak).
    """
    found, others, i = {}, [], 0
    while i < len(args):
        a, i = args[i], i + 1
        if a == "--":
            others += args[i:]
            break
        if a.startswith("--") and len(a) > 2:
            name, sign, value = a[2:].partition("=")
            if not sign and name in long and i < len(args):
                value, sign, i = args[i], "=", i + 1
            found.setdefault(name, []).append(value if sign else True)
        elif a.startswith("-") and len(a) > 1 and a[1] not in "\ue000\ue001":
            for at, letter in enumerate(a[1:], 2):
                if letter in glued:
                    found.setdefault(letter, []).append(a[at:] or True)
                    break
                if letter in short:
                    if at < len(a):
                        value = a[at:]
                    else:
                        value, i = (args[i] if i < len(args) else ""), i + 1
                    found.setdefault(letter, []).append(value)
                    break
                found.setdefault(letter, []).append(True)
        else:
            others.append(a)
    return found, others


def has(found, *names):
    return any(name in found for name in names)


def last(found, *names):
    """The last value that one of these options was given, else None."""
    values = [v for name in names for v in found.get(name, []) if v is not True]
    return values[-1] if values else None


class Reader:
    """Follows a command. What it finds lies in writes, starts, gits, calls and trouble."""
    marks, exact = MARKS, staticmethod(exact)

    def __init__(self, command, seconds=SECONDS):
        self.command, self.clock = command, Clock(seconds)
        self.found, self.starts, self.gits, self.calls, self.trouble = {}, [], [], [], []
        self.inside = None  # what the text lies in that is read now ("bash -c"), None for the command itself
        self.front = 0  # where in the command itself the simple command begins that is followed now, behind its NAME=value
        self.depth = 0
        self.pipes = 0
        self.asked, self.waited = 0, 0.0  # how often git was asked, and the seconds that it took
        self.guess = False  # following something that perhaps never runs: a write to an unknown place does not count
        self.heard = False  # something reads what is printed now, so it is worth finding out
        self.power = False  # reading PowerShell or cmd, where a \\ parts the names of a path on every system
        self.unused = {}  # functions that nothing has called yet: name -> (function, world)
        self.held = {}  # PowerShell: { ... } as a value, by the text that stands for it: that text -> function
        self.mixed = set()  # texts whose lines come in an order that is not known: which of them `head` takes nobody can say

    @property
    def writes(self):
        return list(self.found)

    # ---- what is found

    def slashes(self, path):
        return path.replace("\\", "/") if WINDOWS or self.power else path

    def place(self, text, world):
        """The absolute path that a text means here."""
        self.clock.tick()  # every loop over names comes by here
        text = self.slashes(text)
        if WINDOWS:
            drive = MSYS.match(text)
            if drive:
                text = drive.group(1).upper() + ":" + (text[drive.end():] or "/")
            elif text == "/tmp" or text.startswith("/tmp/"):
                text = temp() + text[4:]
        if self.power and (text == "~" or text.startswith("~/")):
            text = self.home(world) + text[1:]
        if (WINDOWS or self.power) and DRIVE.match(text):
            return text
        if text[:1] in ("/", ANY):
            return text
        if text in ("", "."):
            return world.cwd
        return world.cwd.rstrip("/") + "/" + (text if text[:2] != "./" else re.sub(r"\A(?:\./+)+", "", text))

    def write(self, text, world, kind="write", tree=False, source=None, names=None):
        if "\n" in text:  # one of several, by the way that the command took
            for line in text.split("\n"):
                self.write(line, world, kind, tree, source, names)
            return
        if not text or DEVICES.match(text):
            return
        path = self.place(text, world)
        if len(path) > LONG_PATH:
            path = ANY
        if ".." in path and not exact(path):
            path = posixpath.normpath(path)
        if self.guess and path.startswith(ANY):
            return
        self.found[Write(path, kind, tree, source, names)] = True

    def folder(self, text, world):
        """True if this is a folder, as far as can be seen."""
        path = self.place(text, world)
        if text.endswith("/") or base(text) in (".", "..") or world.files.get(path) is FOLDER:
            return True
        return exact(path) and os.path.isdir(path)

    def content(self, text, world):
        """What a file holds: as this command wrote it, else as it lies there. ANY when that cannot be said."""
        path = self.place(text, world)
        if path in world.files:
            return world.files[path] if world.files[path] is not FOLDER else ""
        try:
            if exact(path) and os.path.isfile(path) and os.path.getsize(path) <= LONGEST:
                with open(path, encoding="utf-8", errors="replace") as f:
                    return f.read()
        except (OSError, ValueError):
            pass
        return ANY

    # ---- running nodes

    def bash(self, text, worlds, stdin=None, inside=None):
        """Follow a text of Bash. inside: what it lies in, when it is not the command itself."""
        if text.strip() in (ANY, SOME):
            self.trouble.append("what %s runs is not known before it runs" % (inside or "it"))
            return worlds
        self.depth += 1
        before, self.inside = self.inside, inside or self.inside
        try:
            if self.depth > 12:
                raise Unreadable("it is nested too deep")
            node, wrong = Bash(text, self.clock).parse()
            worlds = self.run(node, worlds, stdin)
            if wrong:
                self.trouble.append(wrong)
        finally:
            self.depth -= 1
            self.inside = before
        return worlds

    def run(self, node, worlds, stdin):
        step, done = getattr(self, "do_" + node[0]), []
        for world in worlds:
            self.clock.tick()
            world.failed = world.failed and bool(world.left)
            done += [world] if world.left else self.one(step, node, world, stdin)
        return self.fewer(done) if len(done) > 1 else done

    def one(self, step, node, world, stdin):
        """One node. What cannot be followed in it is noted, also a fault of this file, and what comes behind it is read all the same."""
        before = self.inside, self.front, self.depth, self.heard, self.guess, self.power
        try:
            return step(node, world, stdin)
        except (TimeUp, RecursionError):
            raise
        except Exception as e:
            self.stumbled(e)
            self.inside, self.front, self.depth, self.heard, self.guess, self.power = before
            return [world]

    def stumbled(self, e):
        why = str(e) if isinstance(e, Unreadable) else "it could not be followed (%s: %s)" % (e.__class__.__name__, e)
        if why not in self.trouble:
            self.trouble.append(why)

    def fewer(self, worlds):
        """The same worlds once each. When they are too many, one takes the place of all: what differs in them is not known."""
        kept = []
        for world in worlds:
            self.clock.tick()
            twin = next((k for k in kept if world.same(k)), None)
            if twin is None:
                kept.append(world)
                continue
            twin.join(world)
            if twin.out != world.out:
                twin.out = one_of([twin.out, world.out])[:LONGEST]
        if len(kept) <= WORLDS:
            return kept
        first = kept[0]
        for world in kept[1:]:
            for name in set(first.names) | set(world.names):
                if first.names.get(name) != world.names.get(name):
                    first.names[name] = ANY
            first.cwd = first.cwd if first.cwd == world.cwd else ANY
            first.functions.update(world.functions)
            first.files.update(world.files)
            first.left = first.left and world.left
            first.join(world)
        first.out = one_of([w.out for w in kept])
        return [first]

    def do_list(self, node, world, stdin):
        worlds = [world]
        for n in node[1]:
            worlds = self.run(n, worlds, stdin)
        return worlds

    def do_group(self, node, world, stdin):
        return self.run(node[1], [world], stdin)

    def do_moved(self, node, world, stdin):
        before, self.inside = self.inside, self.inside or "`...` with \\ in it"
        try:
            return self.run(node[1], [world], stdin)
        finally:
            self.inside = before

    def do_chain(self, node, world, stdin):
        """a && b || c: what stands behind && is taken to run, what stands behind || may run instead of what stands before it."""
        before, worlds, aside = [world.copy()], self.run(node[1], [world], stdin), []
        for op, n in node[2]:
            aside += [w for w in worlds if w.failed]
            worlds = [w for w in worlds if not w.failed]
            if op == "&&":
                before, worlds = [w.copy() for w in worlds], self.run(n, worlds, stdin)
            else:
                worlds = self.fewer(worlds + self.run(n, [w.copy() for w in before] + aside, stdin))
                aside = []
        return self.fewer(worlds + aside)

    def apart(self, node, world, stdin, heard=True):
        """Run it in a shell of its own: what it prints and what files hold comes back, nothing else."""
        before, self.heard = self.heard, self.heard or heard
        ends = self.run(node, [world.copy(out="")], stdin)
        self.heard = before
        for end in ends:
            world.files.update(end.files)
        return one_of([end.out for end in ends])

    def do_sub(self, node, world, stdin):
        world.out += self.apart(node[1], world, stdin, False)
        return [world]

    do_back = do_sub

    def do_pipe(self, node, world, stdin):
        for n in node[1]:
            mixed, stdin = stdin in self.mixed, self.apart(n, world, stdin, n is not node[1][-1])
            self.mixed.update([stdin] * mixed)
        world.out += stdin
        return [world]

    def do_if(self, node, world, stdin):
        worlds, ends = [world], []
        for asked, body in node[1]:
            worlds = self.run(asked, worlds, stdin)
            ends += self.run(body, [w.copy() for w in worlds if not w.failed], stdin)
        return ends + (self.run(node[2], worlds, stdin) if node[2] else worlds)

    def do_case(self, node, world, stdin):
        self.text(node[1], world)
        ends = [] if any(self.text(p, world) == STAR for patterns, _ in node[2] for p in patterns) else [world.copy()]
        for _, body in node[2]:
            ends += self.run(body, [world.copy()], stdin)
        return ends

    def rounds(self, body, worlds, stdin, values, setter):
        """The body of a loop, once for each value."""
        if len(values) > VALUES:
            values = values[:VALUES] + [ANY]
        if not values:  # it may be that the list was read wrongly: look at the body all the same
            before, self.guess = self.guess, True
            for world in worlds:
                inner = world.copy()
                setter(inner, ANY)
                self.run(body, [inner], stdin)
            self.guess = before
            return worlds
        for value in values:
            for world in worlds:
                if not world.left:
                    setter(world, value)
            worlds = self.run(body, worlds, stdin)
            for world in worlds:
                world.left = None if world.left == "loop" else world.left
        return worlds

    def do_for(self, node, world, stdin):
        _, name, words, body = node
        if words is None:
            values = list(world.given)
        elif self.power:  # a list is one line for each of its values there, and blanks do not part them
            values = [line for word in words for line in self.text(word, world).split("\n") if line]
        else:
            values = [a for word in words for a in self.fields(word, world)]
        if len(values) > 1 and all(v.isdigit() for v in values):
            values = [PART]
        return self.rounds(body, [world], stdin, values, lambda w, v: w.names.__setitem__(name, v))

    def do_loop(self, node, world, stdin):
        """while and until. `while read x` takes one line of what comes in at each turn."""
        asked, names, ends = node[1], None, None
        ends = asked[1][-1] if asked[0] == "list" and asked[1] else asked
        while ends[0] in ("chain", "with"):
            ends = ends[1]
        if ends[0] == "simple" and ends[2] and ends[2][0].bare() == "read":
            names = options([self.text(w, world) for w in ends[2][1:]], "adnNptui")[1] or ["REPLY"]
            between = [self.text(s[3], world) for s in ends[1] if s[0] == "IFS" and isinstance(s[3], Word)]
        worlds = self.run(asked, [world], stdin)
        if names is None:
            before = [w.copy() for w in worlds]
            ends = self.rounds(node[2], worlds, stdin, [ANY], lambda w, v: None)
            changed = [w.copy() for w in ends if not w.left and not any(w.same(b) for b in before)]
            if changed:  # what one turn leaves behind, the next one finds
                ends += self.rounds(node[2], changed, stdin, [ANY], lambda w, v: None)
            return ends
        lines = [line for line in stdin.splitlines() if line.strip()] if stdin else [ANY]
        return self.rounds(node[2], worlds, None, lines, lambda w, v: self.take(names, v, w, between[0] if between else " "))

    def take(self, names, line, world, between=" "):
        """What `read a b c` makes of a line. between: the sign that IFS holds."""
        rest = line.strip(" \t")
        for i, name in enumerate(names):
            head, sign, tail = rest.partition(between[0]) if i < len(names) - 1 and between else (rest, "", "")
            world.names[name], rest = head, ANY if ANY in head and not sign else tail.strip(" \t")

    def do_func(self, node, world, stdin):
        made = world.functions[node[1]] = (node[2], self.inside, self.power)
        self.unused.setdefault(node[1], (made, world.copy(out="")))
        return [world]

    def rest(self):
        """Look at the functions that nothing called: they may be started in a way that is not seen here."""
        self.guess = True
        while self.unused:
            _, ((body, self.inside, self.power), world) = self.unused.popitem()
            world.given = [ANY] * 9 if self.power else world.given
            self.run(body, [world], None)

    def do_params(self, node, world, stdin):
        """The parameters of a function of PowerShell get their values from the arguments of its call."""
        given, free = {}, []
        args = list(world.given)
        while args:
            self.clock.tick()
            a = args.pop(0)
            name, _, switch = next((p for p in node[1] if a[:1] == "-" and p[0].startswith(a[1:].lower()) and a[1:]), (None, None, False))
            if name:
                given[name] = "True" if switch else args.pop(0) if args else ""
            else:
                free.append(a)
        for name, value, switch in node[1]:
            other = self.text(value, world) if value else "" if switch else ANY
            world.names[name] = str(given[name] if name in given else free.pop(0) if free and not switch else other)
        return [world]

    def do_test(self, node, world, stdin):
        for word in node[1]:
            self.text(word, world)
        return [world]

    def do_math(self, node, world, stdin):
        self.pieces(node[1], world)
        return [world]

    def do_with(self, node, world, stdin):
        return self.turning(node[2], world, stdin, lambda w, given: self.run(node[1], [w], given))

    def do_simple(self, node, world, stdin):
        _, sets, words, turns = node
        args = [a for word in words for a in self.fields(word, world)]
        declares = args and args[0] in _DECLARES
        if world.outer is not None and declares and args[0] in ("local", "declare", "typeset"):
            for name in [s[0] for s in sets] + args[1:]:
                world.outer.setdefault(name, world.names.get(name))
        kept = {}
        for name, index, op, value in sets:
            kept.setdefault(name, world.names.get(name))
            self.assign(name, index, op, value, world)

        def act(w, given):
            if not args:
                return [w]
            if self.inside is None and not self.power:
                self.front = words[0].start
            worlds = self.call(args, w, given)
            for w in worlds if not self.power else ():
                w.names["_"] = str(args[-1])  # mkdir x && cd $_
            if not declares:  # NAME=value in front of a command holds for that command alone
                for w in worlds:
                    for name, value in kept.items():
                        if value is None:
                            w.names.pop(name, None)
                        else:
                            w.names[name] = value
            return worlds
        return self.turning(turns, world, stdin, act) if turns else act(world, stdin)

    def assign(self, name, index, op, value, world):
        if isinstance(value, list):
            value = [a for word in value for a in self.fields(word, world)]
            old = world.names.get(name)
            world.names[name] = (old if isinstance(old, list) else [old] if old else []) + value if op == "+=" else value
            return
        value, old = self.text(value, world), world.names.get(name, "")
        if index is not None or isinstance(old, list):
            world.names[name] = (old if isinstance(old, list) else [old] if old else []) + [value]
        elif op == "+=" and self.power and old and MARKS.sub("0", old).isdigit() and MARKS.sub("0", value).isdigit():
            world.names[name] = PART
        else:
            world.names[name] = (old + value if op == "+=" else value)[:LONGEST]

    def turning(self, turns, world, stdin, act):
        """Run something with its redirections: where its input comes from, and the files that its output goes to."""
        sink = True  # where the output goes: True on to the next one, None nowhere, else (file, whether it is put behind)
        for turn in turns:
            op = turn[0]
            if op == "<<":
                stdin = self.text(turn[4], world)
                continue
            if turn[2] and turn[2][0] == "{":
                world.names[turn[2][1:-1]] = PART  # {fd}>file: the shell puts a number into it
            target, first = self.text(turn[1], world), turn[2] in (None, "1")
            if op == "<<<":
                stdin = target + "\n"
            elif op == "<":
                stdin = "" if target == "/dev/null" else self.content(target, world)
            elif op == "<&" or op == ">&" and (re.fullmatch(r"\d+-?|-", target) or target.rstrip("-") == PART):
                if op == ">&" and first and target != "1":
                    sink = None
            else:
                self.write(target, world)
                if DEVICES.match(target):
                    kept = True if target.endswith(("/stdout", "/fd/1")) else None
                else:
                    kept = (target, op in (">>", "&>>"))
                if op in ("&>", "&>>") or op != "<>" and first:
                    sink = kept
                elif kept:
                    self.keep(target, ANY, world)
        before, world.out, heard = world.out, "", self.heard
        self.heard = heard or isinstance(sink, tuple)
        worlds = act(world, stdin)
        self.heard = heard
        for w in worlds:
            printed, w.out = w.out, before
            if sink is True:
                w.out += printed
            elif sink:
                self.keep(sink[0], printed, w, sink[1])
        return worlds

    def keep(self, target, text, world, more=False):
        """Remember what a file holds now."""
        path = self.place(target, world)
        if DEVICES.match(target) or not exact(path):
            return
        if more:
            text = self.content(target, world) + text
        world.files[path] = text if len(text) <= LONGEST else ANY

    # ---- words

    def text(self, word, world):
        """A word as one text, as behind = or >."""
        parts = word.parts
        if len(parts) == 1 and parts[0][0] == "t":
            return parts[0][1]
        return " ".join(self.pieces(parts, world, split=False))

    def fields(self, word, world):
        """The arguments that a word becomes."""
        parts, place = word.parts, word if self.inside is None else None
        if len(parts) == 1 and parts[0][0] == "t":
            return [arg(parts[0][1], place)]
        if len(parts) == 1 and parts[0][0] == "b":
            made = arg("{%d}" % id(parts[0]), place)
            made.block, made.source = parts[0][1:]
            self.held[made] = (made.block, self.inside, True)
            return [made]
        ways = braces(parts, self.clock) if any(p[0] == "s" and p[1] == "{" for p in parts) else [parts]
        texts = [t for way in ways for t in self.pieces(way, world, split=True)]
        names = [name for t in texts for name in ([t] if isinstance(t, Arg) else self.there(t, world))]
        return [name if isinstance(name, Arg) else arg(name, place if len(names) == 1 else None) for name in names]

    def there(self, text, world):
        """The files that are there and fit a pattern with * and ?, and the pattern: the command may make more of them."""
        if not (STAR in text or ONE in text) or any(sign in text for sign in (ANY, PART, DEEP, SOME)) or world.cwd == ANY or len(text) > LONG_PATH:
            return [text]
        found, parts = [""], text.rstrip("/").split("/")
        for i, part in enumerate(parts):
            if not exact(part):
                signs = {STAR: "*", ONE: "?", "*": "[*]", "?": "[?]", "[": "[[]"}
                fits, names = re.compile(fnmatch.translate("".join(signs.get(c, c) for c in part)), re.I if WINDOWS else 0), []
                for lead in found:
                    try:
                        inside = sorted(os.listdir(self.place(lead or ".", world)))
                    except (OSError, ValueError):
                        continue
                    names += [lead + n for n in inside if fits.fullmatch(n) and (n[0] != "." or part[0] == ".")]
                    self.clock.tick()
                found = names[:FILES]
            else:
                found = [lead + part for lead in found]
            if i < len(parts) - 1:
                found = [f + "/" for f in found]
        end = "/" if text.endswith("/") else ""
        return [f + end for f in found if os.path.lexists(self.place(f, world))] + [text]

    def pieces(self, parts, world, split=False):
        """The texts that the parts of a word become: one, or with split as many as the shell makes of it."""
        done, now, begun, at = [], "", False, 0
        last_close = next((i for i in range(len(parts) - 1, -1, -1) if parts[i][:2] == ("s", "]")), -1)

        def add(text):
            nonlocal now, begun
            now, begun = now + text if begun else text, True

        def end():
            nonlocal now, begun
            if begun:
                done.append(now)
            now, begun = "", False

        def spread(text):  # a value outside of quotes: blanks part it, * and ? are filled in
            text, ifs = text.replace("*", STAR).replace("?", ONE), world.names.get("IFS")
            for i, one in enumerate(re.split("[%s]+" % re.escape(ifs) if ifs and isinstance(ifs, str) else r"[ \t\n]+", text)):
                if i:
                    end()
                if one:
                    add(one)

        while at < len(parts):
            part = parts[at]
            kind, at = part[0], at + 1
            if kind == "t":
                add(part[1])
                continue
            if kind == "s":
                close = next(i for i in range(at + 1, len(parts)) if parts[i][:2] == ("s", "]")) if part[1] == "[" and at < last_close else 0
                add(ONE if close else self.sign(part[1], parts[at:at + 1], now, world))
                at = close + 1 if close else at
                continue
            if kind == "p":
                add(self.piped(part[1], world))
                continue
            quoted = kind not in "vcn" or part[-1] or not split
            if kind == "v":
                value = self.variable(part, world)
            elif kind == "c":
                value = self.apart(part[1], world, None).rstrip("\n")
            elif kind == "n":
                self.pieces(part[1], world)
                value = PART
            else:
                value = self.part(part, world)
            values = value if isinstance(value, list) else [value]
            if len(now) + sum(map(len, values)) > LONGEST:
                raise Unreadable("a text in it grows too long")
            for i, one in enumerate(values):  # more than one for "$@" and "${names[@]}"
                if i and split:
                    end()
                elif i:
                    add(" ")
                (add if quoted else spread)(one)
        end()
        return done if done or split else [""]

    def sign(self, sign, after, now, world):
        """What * ? [ ~ and the like mean outside of quotes. after: the part that follows, now: the text before it."""
        if sign == "*":
            return "" if now.endswith(STAR) else STAR
        if sign == "?":
            return ONE
        if sign == "~" and not now:
            if not after or after[0][0] == "t" and not after[0][2] and after[0][1][0] == "/":
                return self.home(world)
        return sign

    def home(self, world):
        value = world.names.get("HOME")
        return value if isinstance(value, str) and value else slashes(os.path.expanduser("~"))

    def piped(self, node, world):
        """<(commands) and >(commands): a file that holds what they print."""
        self.pipes += 1
        name = "/dev/fd/%d" % (62 + self.pipes)
        world.files[name] = self.apart(node, world, ANY)
        return name

    def variable(self, part, world):
        """The value of $name, ${name...}: a text, or a list for "$@" and "${name[@]}"."""
        _, name, index, operation, words, _ = part
        value = self.named(name, index, world)
        if operation is None:
            return ANY if value is None else value
        if operation == "#" and words is None:
            return PART
        if operation == "!":
            return self.named(value, None, world) or ANY if isinstance(value, str) and _NAME.fullmatch(value) else ANY
        kind = operation.lstrip(":") or ":"
        if kind in ("-", "=", "+", "?"):
            other = " ".join(self.pieces(words, world))
            if kind == "+":
                return other if value else ""
            if value or value == "" and operation[0] != ":":
                return value
            if kind == "=":
                world.names[name] = other
            return other if kind != "?" else ANY
        middle = words.index(("s", "/")) if operation[0] == "/" and ("s", "/") in words else len(words)
        words, by = words[:middle], "".join(self.pieces(words[middle + 1:], world))
        if operation == "/" and words and words[0][0] == "t" and not words[0][2] and words[0][1][0] in "#%":  # only at one end
            operation, words = "/" + words[0][1][0], [("t", words[0][1][1:], False)] + words[1:]
        given, fits = self.wanted(words, world)
        if isinstance(value, list):
            return [cut(v, operation, given, fits, by) for v in value]
        return cut(ANY if value is None else value, operation, given, fits, by)

    def wanted(self, parts, world):
        """What is looked for in ${name#...}: a text with marks, and a regular expression, which also knows what stands in [...]."""
        texts, found, at = [], [], 0
        while at < len(parts):
            to = next((i for i in range(at, len(parts)) if parts[i] == ("s", "[")), len(parts))
            if to > at:
                texts.append("".join(self.pieces(parts[at:to], world)))
                found.append(pattern(texts[-1]))
                at = to
                continue
            self.clock.tick()
            near = [p[1] if p[0] in "ts" else ANY for p in parts[at:at + 50]]
            m, ends = _SET.match("".join(near)), list(itertools.accumulate(map(len, near)))
            if m and ANY not in m.group() and m.end() in ends:
                texts.append(ONE)
                found.append(as_set(m, "!^"))
                at += ends.index(m.end()) + 1
            else:
                texts.append(ANY if m else "[")
                found.append(pattern(texts[-1]))
                at += 1
        return "".join(texts), "".join(found)

    def named(self, name, index, world):
        """A variable by its name, None when nobody set it."""
        if name in world.names:
            value = world.names[name]
            if not isinstance(value, list):
                return value
            if index in ("@", "*"):
                return value
            at = number(index or "0")
            return value[at] if at is not None and -len(value) <= at < len(value) else ANY
        if name in ("@", "*"):
            return "\n".join(world.given) if self.power else list(world.given)
        if name in NUMBERS:
            return PART
        if name.isdigit():
            at = int(name)
            # str: on its own the word is no longer in the place where --as could be put behind it
            return "bash" if at == 0 else str(world.given[at - 1]) if at <= len(world.given) else ANY if self.guess else ""
        if name == "PWD":
            return world.cwd
        if name == "HOME":
            return self.home(world)
        if name == "OLDPWD":
            return world.old
        if name == "_":  # the environment has one too, which is another
            return ANY
        if name == "BASH_SOURCE":
            return world.names.get("0")
        value = os.environ.get(name)
        if value is None and name in ("TMPDIR", "TEMP", "TMP"):
            return temp() if WINDOWS else None
        return slashes(value) if value is not None else None


def temp():
    """The folder for temporary files."""
    for name in ("TMPDIR", "TEMP", "TMP"):
        if os.environ.get(name):
            return slashes(os.environ[name]).rstrip("/")
    return "/tmp"


def braces(parts, clock):
    """The ways to read a word with {a,b} or {1..9} in it, each as a list of parts."""
    clock.tick()
    opened, groups = [], []  # for each { where it stands, where the commas in it stand, and where its } stands
    for at, part in enumerate(parts):
        if part[0] == "s" and part[1] == "{":
            opened.append([at])
        elif part[0] == "s" and part[1] in "}," and opened:
            opened[-1].append(at)
            if part[1] == "}":
                groups.append(opened.pop())
    for cuts in sorted(groups):
        start, inner = cuts[0], [parts[a + 1:b] for a, b in zip(cuts, cuts[1:])]
        if len(inner) == 1:
            text = "".join(p[1] for p in inner[0] if p[0] == "t")
            m = re.fullmatch(r"(-?\d+|\w)\.\.(-?\d+|\w)(\.\.-?\d+)?", text)
            if not m or len(inner[0]) != 1:
                continue
            inner = ([[("t", PART, False)]] if m.group(1).lstrip("-").isdigit() else
                     [[("t", chr(c), False)] for c in range(min(ord(m.group(1)), ord(m.group(2))), max(ord(m.group(1)), ord(m.group(2))) + 1)])
        ways = [parts[:start] + way + parts[cuts[-1] + 1:] for way in inner]
        done = [w for way in ways for w in braces(way, clock)]
        if len(done) > 1000:
            raise Unreadable("{...,...} in it makes too many words")
        return done
    return [parts]


def pattern(text):
    """The regular expression for a pattern of the shell that is written with marks."""
    return "".join({STAR: ".*", ONE: ".", ANY: ".*", PART: "[^/]*", SOME: ".*", DEEP: ".*"}.get(c) or re.escape(c) for c in text)


_SET = re.compile(r"(?<!\\)\[([!^]?)(\]?(?:\[:\w+:\]|[^\]])*)\]")  # [a-z], [^[:space:]]
_CLASSES = {"space": r"\s", "blank": r" \t", "digit": "0-9", "xdigit": "0-9a-fA-F", "upper": "A-Z", "lower": "a-z", "alpha": "a-zA-Z",
            "alnum": "a-zA-Z0-9", "punct": r"!-/:-@\[-`{-~"}


def as_set(m, nots="^"):
    """What _SET found, as Python writes it. nots: the signs that turn it round, which a shell and grep do not share."""
    inner = re.sub(r"\[:(\w+):\]|(?<!\\)[\[&~|]", lambda n: _CLASSES.get(n.group(1), r"\w") if n.group(1) else "\\" + n.group(), m.group(2))
    return "[%s%s]" % ("^" if m.group(1) and m.group(1) in nots else m.group(1), inner)


def cut(value, operation, given, fits, by):
    """${name%given}, ${name##given}, ${name/given/by}, ${name^^}, ${name:1:2}. fits: the regular expression for given."""
    if operation in ("^", ","):
        return (value[:1].upper() if operation == "^" else value[:1].lower()) + value[1:]
    if operation in ("^^", ",,"):
        return value.upper() if operation == "^^" else value.lower()
    if operation == "@":
        return value
    if operation == ":":
        numbers = [number(n.strip() or "0") for n in given.split(":")]
        if exact(value) and None not in numbers:
            return value[numbers[0]:][:numbers[1] if len(numbers) > 1 else None]
        return ANY if ANY in value or "/" in value else PART
    # A pattern that is not known, or that takes long to try.
    hard = not exact(given) and (len(value) > 300 or len(given) > 1000 or given.count(STAR) > 2 or any(
        sign in given for sign in (ANY, PART, DEEP, SOME)))
    if operation[0] == "/":
        if not given and operation in ("/", "//"):
            return value
        if hard or len(given) > 1000 or (value.count(given) if given and exact(given) else len(value)) * len(by) > LONGEST:
            return ANY
        if exact(given) and operation == "//":
            done = value.replace(given, by)
            return done.replace(ANY, PART) if given == "/" else done
        ends = {"/#": r"\A(?:%s)", "/%": r"(?:%s)\Z"}.get(operation)
        try:
            found = re.compile(ends % fits if ends else fits, re.S)
        except re.error:
            return ANY
        return found.sub(lambda m: by if m.group() or ends else "", value, count=0 if operation == "//" else 1)
    front, most = operation[0] == "#", len(operation) == 2
    if exact(given):
        return value[len(given):] if front and value.startswith(given) else (
            value[:len(value) - len(given)] if not front and given and value.endswith(given) else value)
    sign, rest = (given[0], given[1:]) if front else (given[-1], given[:-1])
    if sign == STAR and rest and exact(rest):  # ${path##*/} is its name, ${path%/*} its folder
        if rest not in value:
            return value.replace(ANY, PART) if rest == "/" and most else value
        if front:
            tail = value.rpartition(rest)[2] if most else value.partition(rest)[2]
            return tail.replace(ANY, PART) if rest == "/" and most else tail
        return value.partition(rest)[0] if most else value.rpartition(rest)[0]
    try:
        found, places = None if hard else re.compile(fits, re.S), range(len(value) + 1)
    except re.error:
        found = None
    if not found:
        return ANY
    for at in (places if front != most else reversed(places)):
        if front and found.fullmatch(value, 0, at):
            return value[at:]
        if not front and found.fullmatch(value, at):
            return value[:at]
    return value


# ---------------------------------------------------------------- programs

API = re.compile(r"/api/(gate|request)(?![\w-])")  # the dashboard's own addresses for what the person decides
FILES = 8000  # how many files a look into a folder may pass before it gives up
HEAVY = 30000000  # how many bytes of files a search may read
# Programs that run another one: the letters and names of their options that take a value, and how many words come before it.
WRAPPERS = {
    "sudo": ("ughpCrtTUDR", ("user", "group", "host", "prompt", "chdir"), 0), "nohup": ("", (), 0), "setsid": ("", (), 0),
    "time": ("fo", ("format", "output"), 0), "timeout": ("ks", ("kill-after", "signal"), 1), "nice": ("n", ("adjustment",), 0),
    "ionice": ("cnpPu", ("class", "classdata"), 0), "stdbuf": ("ioe", ("input", "output", "error"), 0), "exec": ("a", (), 0),
    "builtin": ("", (), 0), "busybox": ("", (), 0), "winpty": ("", (), 0), "npx": ("p", ("package",), 0),
    "xvfb-run": ("efnpsw", ("error-file", "auth-file", "server-num", "xauth-protocol", "server-args", "wait"), 0),
    "uv": ("p", ("with", "python", "project", "directory", "extra", "group", "env-file"), 1), "flock": ("wE", ("timeout",), 1),
}
# Programs that change the files they are given: the options without which they only look, or none.
CHANGERS = {
    "dos2unix": (), "unix2dos": (), "black": (), "gdformat": (), "prettier": ("w", "write"), "clang-format": ("i",), "yq": ("i", "inplace"),
}


# What `claude` is asked for when it begins no session; the first four wherever they stand.
NO_SESSION = ("-v", "--version", "-h", "--help", "mcp", "plugin", "plugins", "auth", "doctor", "install", "update", "upgrade", "agents", "logs",
              "attach", "stop", "kill", "rm", "purge", "setup-token", "auto-mode", "gateway", "import", "accept-program")


class Call:
    """One program as it is started. all: its name and arguments; args: the arguments; stdin: what it reads, None for nothing."""
    __slots__ = ("name", "all", "args", "world", "stdin")

    def __init__(self, name, all_, world, stdin):
        self.name, self.all, self.args, self.world, self.stdin = name, all_, all_[1:], world, stdin


def short(name):
    """The name of a program without its folder, its version and .exe."""
    name = base(slashes(name))
    name = re.sub(r"(?i)\.(?:exe|cmd|bat|com)\Z", "", name)
    name = name.lower() if WINDOWS or name[:1].isupper() else name
    if name == "py" or re.fullmatch(r"(?:python|pypy)w?[0-9.]*w?", name):
        return "python"
    return {"pwsh": "powershell", "dash": "bash", "sh": "bash", "zsh": "bash", "ksh": "bash", "ash": "bash", "nodejs": "node", "gawk": "awk",
            "mawk": "awk", "nawk": "awk", "egrep": "grep", "fgrep": "grep", "claude-code": "claude"}.get(name, name)


def behind(args, letters="", names=()):
    """The arguments behind the options that stand in front of them."""
    i = 0
    while i < len(args) and args[i][:1] == "-" and args[i] != "-":
        a, i = args[i], i + 1
        if a == "--":
            break
        if a[:2] == "--":
            i += a[2:] in names
        else:
            i += next((at == len(a) for at, letter in enumerate(a[1:], 2) if letter in letters), False)
    return args[i:]


class Test:
    """A pattern of grep or sed. Python cannot stop a search that has begun: the more * there are in it, the shorter the lines."""

    def __init__(self, found, stars):
        self.sub, self.search, self.most = found.sub, found.search, {0: LONGEST, 1: 2000}.get(stars, 200)

    def __call__(self, line):
        """Whether a line fits: True, False, or None when it is too long to say."""
        return True if self.search(line[:self.most]) else None if len(line) > self.most else False


def matcher(what, extended, fixed=False, any_case=False, word=False, line=False):
    """The Test for a pattern of grep or sed, or None when it is better not tried at all."""
    if not exact(what) or len(what) > 500:
        return None
    stars = 0
    if not fixed:
        what = _SET.sub(as_set, what).replace(r"\<", r"\b").replace(r"\>", r"\b")
        if not extended:  # there ( ) { } | + ? mean something only behind a \
            what = re.sub(r"\\([(){}|+?])|([(){}|+?])", lambda m: m.group(1) or "\\" + m.group(2), what)
        stars = len(re.findall(r"(?<!\\)[*+?{]", what))
        if stars > 2 or re.search(r"(?<!\\)\)[*+{]", what):
            return None
    try:
        found = re.compile((r"\b(?:%s)\b" if word else r"^(?:%s)$" if line else "%s") % (re.escape(what) if fixed else what),
                           re.I if any_case else 0)
    except (re.error, OverflowError, RecursionError):
        return None
    return Test(found, stars)


def ansi(text):
    r"""A text with \n, \t, \x41 and the like in it, as echo -e and printf read it."""
    return re.sub(r"\\(x[0-9a-fA-F]{1,2}|u[0-9a-fA-F]{1,4}|0?[0-7]{1,3}|.)", _ansi, text, flags=re.S) if "\\" in text else text


def norm(path):
    """A path without . and .. in it."""
    done = posixpath.normpath(path)
    return done[1:] if done.startswith("//") and not path.startswith("//") else done


class Programs(Reader):
    """What the programs do that a command starts. Each step gives what the program prints (None: nobody knows), or worlds."""

    def call(self, args, world, stdin):
        """Follow one command, given as the shell hands it over: its name and its arguments."""
        self.clock.tick()
        name = args[0].partition("\n")[0]  # "$(which python3 || which python)": one of them
        name = name.lower() if self.power else name
        if name in world.functions or name in self.held:
            return self.function(name, args[1:], world, stdin)
        tool, step = self.tool(name, world), self.cmdlet(name, args) if self.power else None
        if tool:
            self.start(tool, args, world)
            done = None
        else:
            kind = short(self.slashes(name))
            step = step or PROGRAMS.get(kind, Programs.p_other)
            if (WINDOWS or self.power) and step in BY_NAME:
                args = args[:1] + [arg(self.slashes(a), a.word) for a in args[1:]]
            done = step(self, Call(kind, args, world, stdin))
        if isinstance(done, list):
            return done
        world.out += ANY + "\n" if done is None else done
        if len(world.out) > LONGEST:
            world.out = ANY + "\n"
        return [world]

    def function(self, name, args, world, stdin):
        (body, inside, power), given, outer, names = world.functions.get(name) or self.held[name], world.given, world.outer, dict(world.names)
        self.unused.pop(name, None)
        if self.depth > 11:  # it calls itself
            return [world]
        before = self.inside, self.power
        self.depth, self.inside, self.power, world.given, world.outer = self.depth + 1, inside or self.inside, power, args, {}
        worlds = [world]
        for line in [x for x in stdin.split("\n") if x][:VALUES] if power and stdin else [None]:  # filter, process { }: $_ is each of them
            for w in worlds:
                w.names, w.left = dict(w.names, _=line) if line else w.names, None if w.left == "return" else w.left
            worlds = self.run(body, worlds, stdin)
        self.depth, (self.inside, self.power) = self.depth - 1, before
        for w in worlds:
            w.given, w.left = given, None if w.left == "return" else w.left
            if power:  # PowerShell: all that a function sets is its own
                w.names = dict(names)
            for local, value in w.outer.items():
                w.names[local] = value
                if value is None:
                    del w.names[local]
            w.outer = outer
        return worlds

    def process(self, args, world, stdin):
        """Run a command as a program of its own. Gives what it prints; what files hold stays."""
        inner = world.copy(out="")
        inner.functions = {}
        ends = self.call(args, inner, stdin)
        for end in ends:
            world.files.update(end.files)
        return one_of([end.out for end in ends])

    # ---- the studio's own tools

    def tool(self, text, world):
        """The name of the studio's tool that a path means ("ticket"), else None."""
        if not text.endswith(".py") or "\n" in text:
            return None
        path = norm(self.place(text, world))
        folder, _, name = path.rpartition("/")
        above, _, last_ = folder.rpartition("/")
        if (last_.lower() if WINDOWS else last_) != "tools" or not exact(name):
            return None
        if exact(above):
            if not os.path.isfile(above + "/studio.json") and norm(slashes(HOME)) != above:
                return None
        else:
            path = slashes(HOME) + "/tools/" + name
        try:  # a file that is no tool of the studio's would not understand --as
            with open(path, encoding="utf-8", errors="replace") as f:
                return name[:-3] if "factory_common" in f.read(LONGEST) else None
        except (OSError, ValueError):
            return None

    def start(self, tool, args, world, why=None):
        """Note that one of the studio's tools is started. args: its path as it was given, then its arguments."""
        word, rest, typed, at = getattr(args[0], "word", None), list(args[1:]), [], None
        while "--as" in rest or any(a.startswith("--as=") for a in rest):
            self.clock.tick()
            i = next(i for i, a in enumerate(rest) if a == "--as" or a.startswith("--as="))
            taken = rest[i:i + 1 + (rest[i] == "--as")]
            del rest[i:i + len(taken)]
            words = [getattr(a, "word", None) for a in taken]
            if None in words:
                why = why or "its --as is not written out in the command; leave it out"
            else:
                typed.append((words[0].start, words[-1].end))
        if word is None:
            why = why or self.inside or "its name comes out of something else"
        elif not re.search(r"%s\.py[\"']*\Z" % re.escape(tool), self.command[word.start:word.end]):
            why = why or "its name comes out of a variable"
        else:
            at = word.end
        self.starts.append(Start(tool, rest, None if why else at, typed, why, world.names.get("STUDIO_ROLE"), world.names.get("STUDIO_TICKET")))

    # ---- the shell's own words

    def p_quiet(self, call):
        return ""

    def p_number(self, call):
        return None if any("/" in a for a in call.args) or call.name == "wc" and options(call.args)[1] else PART + "\n"

    def p_cd(self, call):
        world, to = call.world, options(call.args)[1]
        if call.name == "popd":
            to, world.stack = world.stack[-1:] or (ANY,), world.stack[:-1]
        elif call.name == "pushd":
            world.stack += (world.cwd,)
            to = to or world.stack[-2:-1] or (ANY,)
        if call.args[-1:] == ["-"]:
            to = [world.old]
        cwd, ways = norm(self.place(to[0] if to else self.home(world), world)), [world]
        if exact(cwd) and not os.path.isdir(cwd) and world.files.get(cwd) is not FOLDER and not world.names.get("-e") and not any(
                w.tree and w.kind != "gone" and (cwd + "/").startswith(norm(w.path).rstrip("/") + "/") for w in self.found):
            ways.append(world.copy())  # it fails, and what comes behind it happens where it was, but for what && joins to it
            ways[1].failed = True
        world.old, world.cwd = world.cwd, cwd
        return ways

    def p_leave(self, call):
        call.world.left = {"return": "return", "break": "loop", "continue": "loop"}.get(call.name, "exit")
        return ""

    def p_set(self, call):
        if any(a == "errexit" or a[:1] == "-" and "e" in a and a[1:].isalpha() for a in call.args[:3]):  # what fails ends it all
            call.world.names["-e"] = "-e"
        if "--" in call.args:
            call.world.given = call.args[call.args.index("--") + 1:]
        elif call.args and call.args[0][:1] not in ("-", "+"):
            call.world.given = call.args
        return ""

    def p_shift(self, call):
        n = number(call.args[0] if call.args else "1")
        call.world.given = [arg(ANY)] if n is None or n < 0 else call.world.given[n:]
        return ""

    def p_unset(self, call):
        for name in options(call.args)[1]:
            call.world.names[name] = ""
        return ""

    def p_read(self, call):
        found, names = options(call.args, "adnNptui")
        lines = call.stdin.split("\n") if call.stdin else [ANY]
        if has(found, "a"):
            call.world.names[last(found, "a")] = lines[0].split()
        else:
            self.take(names or ["REPLY"], lines[0], call.world, call.world.names.get("IFS", " "))
        return ""

    def p_mapfile(self, call):
        names = options(call.args, "dnOsuCc")[1]
        call.world.names[names[0] if names else "MAPFILE"] = (call.stdin or ANY).rstrip("\n").split("\n")
        return ""

    def p_eval(self, call):
        return self.bash(" ".join(call.args), [call.world], call.stdin, "eval")

    def p_source(self, call):
        text = call.world.files.get(self.place(call.args[0], call.world)) if call.args else ""
        if text and text is not FOLDER:
            return self.bash(text, [call.world], call.stdin, "a file that it reads as commands")
        return None

    def p_trap(self, call):
        args = behind(call.args)
        if len(args) > 1 and args[0] not in ("", "-"):
            self.bash(args[0], [call.world.copy(out="")], None, "trap")
        return ""

    def p_shell(self, call):
        """bash, sh and the others: a text behind -c, a file that this command wrote, or what comes in."""
        args, world, text, name = call.args, call.world.copy(out=""), None, base(call.all[0])
        while args and args[0][:1] in ("-", "+") and len(args[0]) > 1:
            self.clock.tick()
            a, args = args[0], args[1:]
            if a == "--":
                break
            if a[0] == "-" and a[1] != "-" and "c" in a:
                args = behind(args)
                text, world.names["0"], world.given, args = args[0] if args else "", args[1] if args[1:] else "bash", args[2:], args[:0]
                name += " -c"
                break
            if a in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file"):
                args = args[1:]
        if text is None and args:
            text, world.names["0"], world.given = world.files.get(self.place(args[0], world)), args[0], args[1:]
            name = "a file that this command writes"
            if not isinstance(text, str) or text.strip() == ANY:
                return None  # not seen, like every script that lies there already
        elif text is None:
            text = call.stdin
            name = "what %s reads" % name
        if not text:
            return None
        world.functions = {}
        ends = self.bash(text, [world], call.stdin if name.endswith("-c") else None, name)
        for end in ends:
            call.world.files.update(end.files)
        return one_of([end.out for end in ends])

    # ---- programs that run others

    def p_wrap(self, call):
        letters, names, more = WRAPPERS[call.name]
        rest = behind(call.args, letters, names)[more:]
        if call.name == "flock" and rest[:1] == ["-c"]:
            return self.p_shell(Call("bash", rest[:0] + ["bash"] + rest, call.world, call.stdin))
        if more:
            rest = behind(rest, letters, names)
        if not rest:
            return ""
        if call.name in ("exec", "builtin"):
            return self.call(rest, call.world, call.stdin)
        return self.process(rest, call.world, call.stdin)

    def p_command(self, call):
        if call.args[:1] and call.args[0] in ("-v", "-V"):
            return self.p_which(call) if call.args[0] == "-v" else None
        rest = behind(call.args)
        return self.call(rest, call.world, call.stdin) if rest else ""

    def p_which(self, call):
        """which, command -v, type -P, where.exe: where a program lies. What counts is its name."""
        found, names = options(call.args)
        if call.name == "type" and not has(found, "P", "p"):
            return None
        return "".join(dict.fromkeys("/usr/bin/%s\n" % short(name) for name in names))

    def p_env(self, call):
        args, world = call.args, call.world.copy(out="")
        while args:
            self.clock.tick()
            a, args = args[0], args[1:]
            for name in ("STUDIO_ROLE", "STUDIO_TICKET"):
                if a in ("-i", "-", "--ignore-environment", "--unset=" + name, "-u" + name) or a in ("-u", "--unset") and args[:1] == [name]:
                    world.names[name] = ""
            m = re.match(r"(?s)-([uCS])(.*)|--(unset|chdir|split-string)(?:=(.*))?\Z", a)
            if m:
                value = m.group(2) or m.group(4)
                value, args = (value, args) if value else (args[0] if args else "", args[1:])
                if (m.group(1) or m.group(3)) in ("C", "chdir"):
                    world.cwd = norm(self.place(value, world))
                elif (m.group(1) or m.group(3)) in ("S", "split-string"):
                    return self.p_shell(Call("env", [a, "-c", " ".join([value] + args)], world, call.stdin))
            elif re.match(r"[A-Za-z_]\w*=", a):
                name, _, world.names[name] = a.partition("=")[0], None, a.partition("=")[2]
            elif a[:1] != "-":
                args = [a] + args
                break
        printed = self.process(args, world, call.stdin) if args else ANY + "\n"
        call.world.files.update(world.files)
        return printed

    def p_text(self, call):
        """su -c, script -c and watch: the command is one text."""
        found, others = options(call.args, "cgnsGt", ("command", "interval"))
        text = last(found, "c", "command") or (" ".join(others) if call.name == "watch" else "")
        if call.name == "script":
            for name in others[:1] or ["typescript"]:
                self.write(name, call.world)
        return self.p_shell(Call(call.name, [call.name, "-c", text], call.world, call.stdin)) if text else None

    def p_claude(self, call):
        """A session of Claude Code's own. It counts as the person's, so the guard says in front of it who starts it."""
        names = call.world.names
        self.starts.append(Start("claude", [arg(a) for a in call.args], self.front, [], self.unwatched(call.args, call.world),
                                 names.get("STUDIO_ROLE"), names.get("STUDIO_TICKET")))
        return None

    def unwatched(self, args, world):
        """Why the studio's hooks would not run in a session of Claude Code that is started like this, or None."""
        if args[:1] and args[0] in NO_SESSION or any(a in NO_SESSION[:4] for a in args):
            return None
        found, _ = options(args, long=("settings", "setting-sources"))
        for name in ("bare", "safe-mode", "restricted"):
            if has(found, name):
                return "--" + name
        if "project" not in (last(found, "setting-sources") or "project"):
            return "--setting-sources without project"
        for value in [v for v in found.get("settings", []) if v is not True]:
            text = value if "{" in value else self.content(value, world)
            if "disableAllHooks" in text or not exact(text):
                return "--settings"
        for name in ("CLAUDE_CODE_SAFE_MODE", "CLAUDE_CODE_SIMPLE"):
            if self.named(name, None, world) not in (None, "", "0", "false"):
                return name
        if not all(os.path.isfile(world.cwd + name) for name in ("/studio.json", "/.claude/settings.json")):
            return "the folder that it starts in is not the studio's own"
        return None

    def p_other(self, call):
        """A program that is not known here. It may be a script that runs what stands behind it, as `nice` does."""
        args = call.all
        for a, value in zip(args[1:], args[2:] + [""]):  # `-o docs/a.html`; what has no . and no / in it is something else, as in `ps -o pid`
            m = re.match(r"(?:-o|-out|--out|--output|--outfile|--output-file)(?:=(.+))?\Z", a, re.S)
            value = m and (m.group(1) or value)
            if value and re.search(r"[./]", value) and not re.search(r"\A-|[=,]", value):
                self.write(value, call.world)
        for i in range(1, min(len(args), 12)):
            if short(args[i]) == "python" and any(self.tool(a, call.world) for a in args[i + 1:i + 6]):
                return self.process(args[i:], call.world, call.stdin)
        at = next((i for i, a in enumerate(args[1:6], 1) if self.tool(a, call.world)), None) if not exact(args[0]) else None
        if at:
            self.start(self.tool(args[at], call.world), args[at:], call.world, "nobody can know the program that starts it")
        if "/" in args[0] and len(args) > 1:
            if self.tool(args[1], call.world) or PROGRAMS.get(short(args[1]), Programs.p_quiet) is not Programs.p_quiet:
                return self.process(args[1:], call.world, call.stdin)
        script = call.world.files.get(self.place(args[0], call.world)) if "/" in args[0] else None
        if isinstance(script, str) and args[0].lower().endswith(".ps1"):
            return self.p_powershell(Call("powershell", [arg("powershell"), arg("-File")] + args, call.world, call.stdin))
        plain = isinstance(script, str) and script[:2] != "#!" and re.search(r"/[^.]*\Z|\.sh\Z", args[0])  # Bash takes it for one of its own
        if plain or isinstance(script, str) and re.match(r"#!.*\b(?:ba|da|z|k)?sh\b", script):
            return self.p_shell(Call("bash", ["bash"] + args, call.world, call.stdin))
        if isinstance(script, str) and re.match(r"#!.*\bpython", script):
            return self.p_python(Call("python", ["python"] + args, call.world, call.stdin))
        return None

    def p_xargs(self, call):
        letters, names = "adEILnPs", ("arg-file", "delimiter", "max-args", "max-procs", "max-lines", "max-chars", "process-slot-var")
        rest = behind(call.args, letters, names)
        found, _ = options(call.args[:len(call.args) - len(rest)], letters, names)
        given = self.content(last(found, "a", "arg-file") or "", call.world) if has(found, "a", "arg-file") else call.stdin
        mark = last(found, "I", "replace") or ("{}" if has(found, "i", "replace") else None)
        whole = mark or has(found, "0", "null", "d", "delimiter", "L")
        items = [x for x in re.split(r"[\0\n]+" if whole else r"\s+", given or "") if x]
        items = [x.strip("\"'") for x in items] if not whole else items
        return self.each(rest or [arg("echo")], items, mark, call.world)

    def each(self, command, items, mark, world, apart=False):
        """Run a command with items behind it, or once for each item, in the place of mark."""
        before = self.guess
        if not items:  # nothing may come in, or it was read wrongly: look at the command all the same
            items, self.guess = [ANY], True
        if len(items) > VALUES and (mark or apart):
            if [a for a in command if mark in a] != [mark]:
                items = items[:VALUES] + [ANY]
            else:
                apart = False
                command, mark = [a for a in command if a != mark], None
        try:
            if mark is None:
                return self.process(command + [arg(i) for i in items], world, None)
            printed = []
            for item in items:
                printed.append(self.process([arg(a.replace(mark, item)) if mark in a else a for a in command], world, None))
            return "".join(printed)
        finally:
            self.guess = before

    # ---- programs that print what others go on with

    def p_echo(self, call):
        args, end, signs = call.args, "\n", False
        while args and re.fullmatch("-[neE]+", args[0]):
            self.clock.tick()
            end, signs, args = "" if "n" in args[0] else end, signs or "e" in args[0], args[1:]
        text = " ".join(args)
        return (ansi(text) if signs else text) + end

    def p_printf(self, call):
        found, rest = options(call.args[:2], "v") if call.args[:1] == ["-v"] else ({}, call.args)
        rest = call.args[2:] if found else behind(rest)
        if not rest:
            return ""
        form, args, printed, length = ansi(rest[0]), collections.deque(rest[1:]), [], 0

        def fill(m):
            sign = m.group()[-1]
            if sign == "%":
                return "%"
            flags, width, most = m.group(1) or "", m.group(2) or "", m.group(3)
            for _ in [n for n in (width, most) if n == "*" and args]:  # it takes this number from the arguments
                args.popleft()
            value, wide = args.popleft() if args else "", min(int(width), 99) if width.isdigit() else 0
            if sign in "sqb":
                value = value[:int(most or "0")] if most not in (None, "*") else value
                value = ansi(value) if sign == "b" else value
            elif sign not in "diu" or not value.isdigit() or width == "*" or most:
                return PART
            elif "0" in flags:
                return value.zfill(wide)
            return value.ljust(wide) if "-" in flags else value.rjust(wide)
        while length <= LONGEST:
            self.clock.tick()
            left = len(args)
            printed.append(re.sub(r"%(?:\([^)]{0,99}\)T|([-#+ 0]{0,9})(\*|\d{0,9})(?:\.(\*|\d{0,9}))?[a-zA-Z%])", fill, form))
            length += len(printed[-1])
            if not args or len(args) == left:
                break
        printed = "".join(printed) if length <= LONGEST else ANY
        if found:
            call.world.names[last(found, "v")] = printed
            return ""
        return printed

    def read_in(self, call, names):
        """The text of the files that a program is given, else what comes in."""
        if [n for n in names if n != "-"]:
            return "".join(self.content(n, call.world) if n != "-" else call.stdin or "" for n in names)
        return call.stdin or ""

    def p_cat(self, call):
        return self.read_in(call, options(call.args)[1])

    def p_head(self, call):
        args = [arg("-n" + a[1:]) if re.fullmatch(r"-\d+", a) and call.all[i] not in ("-n", "-c") else a for i, a in enumerate(call.args)]
        found, others = options(args, "ncs", ("lines", "bytes"))
        text = self.read_in(call, others)
        n = number(last(found, "n", "lines") or "10")
        if n is None or n < 0 or has(found, "c", "bytes") or text in self.mixed or any(sign in text for sign in (ANY, STAR, DEEP, SOME)):
            return text
        lines = text.splitlines(True)
        return "".join(lines[:n] if call.name == "head" else lines[-n:] if n else [])

    def p_same(self, call):
        """Programs that print the lines they are given, in another order or fewer of them."""
        found, others = options(call.args, "oktSTfswn", ("output", "key", "field-separator"))
        self.write(last(found, "o", "output") or "", call.world)
        text = self.read_in(call, others[:1] if call.name == "uniq" else others)
        self.mixed.add(text)
        return text

    def p_words(self, call):
        """Programs that print pieces of the lines they are given."""
        if call.name == "awk":
            self.awk(call)
        return PART + "\n" if call.stdin and not re.search("[/\\\\\ue000\ue004\ue005]", call.stdin) else None

    def p_pwd(self, call):
        return call.world.cwd + "\n"

    def p_basename(self, call):
        found, names = options(call.args, "s", ("suffix",))
        ending = last(found, "s", "suffix") or (names[1] if len(names) == 2 and not has(found, "a", "multiple") else "")
        names = [base(n).replace(ANY, PART) for n in (names if has(found, "a", "multiple", "s", "suffix") else names[:1])]
        return "".join((n[:-len(ending)] if ending and n.endswith(ending) and n != ending else n) + "\n" for n in names)

    def p_dirname(self, call):
        printed = ""
        for name in options(call.args)[1]:
            head, sign, tail = name.rstrip("/").rpartition("/")
            printed += (ANY if ANY in tail else head or sign or ".") + "\n"
        return printed

    def p_realpath(self, call):
        found, names = options(call.args)
        if call.name == "readlink" and not has(found, "f", "e", "m", "canonicalize") or has(found, "relative-to", "relative-base"):
            return None
        return "".join(norm(self.place(n, call.world)) + "\n" for n in names)

    def p_mktemp(self, call):
        found, names = options(call.args, "p", ())
        folder = last(found, "p", "tmpdir") or (temp() if not names or has(found, "t", "tmpdir", "p") else "")
        path = self.place((folder + "/" if folder else "") + re.sub("X{3,}", PART, names[0] if names else "tmp.XXXX"), call.world)
        call.world.files[path] = FOLDER if has(found, "d", "directory") else ""
        return path + "\n"

    def made(self, top):
        """What this command has written below a folder so far, as paths below it. "" stands for the folder itself."""
        top, found = top.rstrip("/"), []
        for path in [norm(w.path) for w in self.found if w.kind == "write"]:
            if path == top or path.startswith(top + "/") and exact(path):
                found.append(path[len(top) + 1:])
        return found

    def walk(self, top, into=None):
        """Every file and folder below a folder, as (path below it, its name, how deep, whether it is a folder).

        into(name, how deep) says whether a folder that was just given is looked into; without it all are. After FILES of
        them it ends with None: there is more. The files that the command itself has just made come last.
        """
        waiting, seen, closed = [("", 1)], 0, []
        while waiting:
            below, depth = waiting.pop()
            try:
                with os.scandir(top + "/" + below if below else top) as entries:
                    entries = sorted(((e.name, e.is_dir(follow_symlinks=False)) for e in entries), reverse=True)
            except (OSError, ValueError):
                continue
            for name, folder in entries:
                self.clock.tick()
                seen += 1
                if seen > FILES:
                    yield None
                    return
                path = below + "/" + name if below else name
                yield path, name, depth, folder
                if folder and (into is None or into(name, depth)):
                    waiting.append((path, depth + 1))
                elif folder:
                    closed.append(path + "/")
        for path in self.made(top):
            if path and not os.path.lexists(top + "/" + path) and not path.startswith(tuple(closed)):
                yield path, base(path), path.count("/") + 1, False

    def p_ls(self, call):
        found, names = options(call.args, "ITw", ("ignore", "hide"))
        if not self.heard or has(found, "l", "g", "o", "n", "i", "s", "R", "recursive"):
            return None
        printed = ""
        for name in names or ["."]:
            path = self.place(name, call.world)
            if not self.folder(name, call.world) or has(found, "d", "directory"):
                printed += name + "\n"
                continue
            try:
                inside = sorted(set(os.listdir(path) + [n.partition("/")[0] for n in self.made(path) if n])) if exact(path) else [PART]
            except (OSError, ValueError):
                inside = [PART]
            more = [SOME] if len(inside) > FILES else []
            printed += "".join(n + "\n" for n in inside[:FILES] + more if n[:1] != "." or has(found, "a", "A"))
        self.mixed.update([printed] * has(found, *"trScuUXvf", "sort", "reverse"))
        return printed

    def p_grep(self, call):
        letters = "eABCmfdDgtTjM"
        found, others = options(call.args, letters, ("regexp", "file", "include", "exclude", "exclude-dir", "glob", "type", "max-count",
                                                     "context", "after-context", "before-context", "color", "colour", "label"))
        whats = [v for name in ("e", "regexp") for v in found.get(name, []) if v is not True]
        if not whats and not has(found, "f", "file", "files"):
            whats, others = others[:1], others[1:]
        if has(found, "q", "quiet", "silent"):
            return ""
        fixed, any_case = has(found, "F", "fixed-strings") or call.all[0] == "fgrep", has(found, "i", "ignore-case")
        extended = call.name in ("rg", "ag") or has(found, "E", "P", "extended-regexp", "perl-regexp") or call.all[0] == "egrep"
        tests = [matcher(line, extended, fixed, any_case, has(found, "w", "word-regexp"), has(found, "x", "line-regexp"))
                 for what in whats for line in what.split("\n")]
        deep = has(found, "r", "R", "recursive", "dereference-recursive") or call.name in ("rg", "ag") and not call.stdin
        if has(found, "l", "files-with-matches", "L", "files-without-match", "files"):
            return self.holding(call, found, others or ["."], tests, deep)
        if has(found, "c", "count") and len(others) < 2 and not deep:
            return PART + "\n"
        if deep or len(others) > 1 or has(found, "n", "H", "o", "b", "c", "A", "B", "C", "context") or None in tests or not tests:
            return None if deep or others else self.p_words(call)
        lines = self.read_in(call, others).splitlines()
        turned = has(found, "v", "invert-match")
        printed = ""
        for line in lines:
            self.clock.tick()
            fits = [t(line) for t in tests] if exact(line) else [None]
            printed += line + "\n" if None in fits or (True in fits) != turned else ""
        return printed

    def holding(self, call, found, tops, tests, deep):
        """grep -l: the names of the files that hold a text."""
        if not self.heard:
            return None
        printed, read_, wanted = "", 0, not has(found, "L", "files-without-match")
        only = [v for name in ("include", "glob", "g") for v in found.get(name, []) if v is not True and v[:1] != "!"]
        leave = [v for v in found.get("exclude", []) if v is not True] + [v[1:] for v in found.get("glob", []) + found.get("g", [])
                                                                        if v is not True and v[:1] == "!"]
        out = [v.strip("*/") for v in found.get("exclude-dir", []) if v is not True] + [v.strip("*/") for v in leave]

        def holds(path):
            nonlocal read_
            unsure = False
            try:
                read_ += os.path.getsize(path)
                if read_ > HEAVY or None in tests:
                    return None
                with open(path, encoding="utf-8", errors="replace") as f:
                    for line in f:
                        self.clock.tick()
                        fits = [t(line) for t in tests]
                        if True in fits:
                            return True
                        unsure = unsure or None in fits
            except (OSError, ValueError):
                pass
            return None if unsure else not tests
        for top in tops:
            path = self.place(top, call.world)
            if not exact(path) or not os.path.isdir(path):
                hit = holds(path) if exact(path) and os.path.isfile(path) else None
                printed += top + "\n" if hit in (wanted, None) else ""
                continue
            lead = top.rstrip("/") + "/" if top != "." or call.name == "grep" else ""
            def enters(name, _):
                return name not in out and name != ".git" and (call.name == "grep" or name[:1] != ".")
            for entry in self.walk(path, enters) if deep else ():
                if entry is None or read_ > HEAVY:
                    printed += lead + SOME + "\n"
                    break
                below, name, _, folder = entry
                if not folder and (not only or any(fitting(name, o.rpartition("/")[2]) for o in only)) and not any(
                        fitting(name, v) for v in leave) and holds(path + "/" + below) in (wanted, None):
                    printed += lead + below + "\n"
        return printed

    def p_find(self, call):
        """find: which files it means is looked up in the folders that are there."""
        args, i, world, tops = call.args, 0, call.world, []
        while i < len(args) and args[i] in ("-H", "-L", "-P"):
            i += 1
        while i < len(args) and args[i][:1] != "-" and args[i] not in ("(", ")", "!", ","):
            tops.append(args[i])
            i += 1
        find = Find(args[i:])
        if find.last_ and not self.heard:
            return None
        for top in tops or ["."]:
            path, lead = self.place(top, world), top.rstrip("/")
            if not exact(path) or not os.path.isdir(path):
                find.act(find.anywhere(lead))
                if exact(path) and os.path.exists(path):
                    find.ask(top, base(top), 0, False)
                continue
            find.ask(top, base(path), 0, True)
            for entry in self.walk(path, lambda _, depth: not find.pruned and depth < find.most) if find.most else ():
                if entry is None:
                    find.act(find.anywhere(lead))
                    break
                find.ask(lead + "/" + entry[0], *entry[1:])
        printed = ""
        for action, words, hits in find.actions:
            if action == "-delete":
                for hit in hits:
                    self.write(hit, world, "gone")
            elif action in ("-fprint", "-fprint0", "-fls", "-fprintf"):
                self.write(words[0], world)
            elif words:
                if "execdir" in action or "okdir" in action:
                    hits = [self.place(h, world) for h in hits]
                if words[-1] == "+":
                    printed += self.process([a for w in words[:-1] for a in ([arg(h) for h in hits] if w == "{}" else [w])], world, None)
                else:
                    printed += self.each(words[:-1], hits, "{}", world, apart=True)
            else:
                printed += "".join(h + "\n" for h in hits)
        self.mixed.add(printed)
        return printed

    # ---- programs that write, move and delete

    def p_write(self, call):
        """touch, truncate and other programs whose arguments are files that they write."""
        for name in options(call.args, "drst", ("date", "reference", "time", "size"))[1]:
            self.write(name, call.world)
        return ""

    def p_tee(self, call):
        found, names = options(call.args)
        for name in names:
            self.write(name, call.world)
            self.keep(name, call.stdin or "", call.world, has(found, "a", "append"))
        return call.stdin or "" if call.name == "tee" else ""

    def p_rm(self, call):
        found, names = options(call.args, "ns" if call.name == "shred" else "", ("iterations", "size", "random-source"))
        for name in names:
            self.write(name, call.world, "gone", has(found, "r", "R", "recursive"))
            if call.name != "shred":
                call.world.files.pop(self.place(name, call.world), None)
        return ""

    def p_mkdir(self, call):
        for name in options(call.args, "m", ("mode",))[1]:
            path = norm(self.place(name, call.world))
            while path not in call.world.files and base(path) and len(path) <= LONG_PATH:
                call.world.files[path], path = FOLDER, path.rpartition("/")[0]
                if exact(path) and os.path.isdir(path):
                    break
        return ""

    def p_copy(self, call):
        """cp, mv, ln, install: the last argument, or -t, says where to."""
        found, names = options(call.args, "tSmogZ" if call.name == "install" else "tS",
                               ("target-directory", "suffix", "mode", "owner", "group"))
        if call.name == "install" and has(found, "d", "directory"):
            return self.p_mkdir(Call("mkdir", ["mkdir"] + names, call.world, None))
        into = last(found, "t", "target-directory")
        if into is None and len(names) < 2:
            if call.name == "ln" and names:
                self.write(base(names[0]), call.world)
            return ""
        sources, to = (names, into) if into is not None else (names[:-1], names[-1])
        self.copied(sources, to, call.world, into is not None or len(sources) > 1, call.name == "mv",
                    call.name == "mv" or has(found, "r", "R", "a", "recursive", "archive"), has(found, "T", "no-target-directory"))
        return ""

    def copied(self, sources, to, world, into, moved, deep, exactly=False):
        """Files or folders are copied or moved. into: to is a folder for sure. deep: a folder goes with all that is in it."""
        sources, to = [self.slashes(s) for s in sources], self.slashes(to)
        inside = not exactly and (into or self.folder(to, world) or any(STAR in base(s) for s in sources))
        for source in sources:
            at, tree = self.place(source, world), deep and (self.folder(source, world) or not exact(source))
            name = base(source) if base(source) not in (".", "..", "") else ""
            targets = [to.rstrip("/") + "/" + name if inside and name else to]
            if not inside and not exact(to) and not exactly:  # it may be a folder
                targets.append(to.rstrip("/") + "/" + name)
            if moved:
                self.write(source, world, "gone", tree)
            for target in targets:
                self.write(target, world, "write", tree, at if tree else None)
                if not tree and exact(at):
                    held = self.content(source, world) if at in world.files else None
                    if isinstance(held, str):
                        self.keep(target, held, world)

    def p_rsync(self, call):
        found, names = options(call.args, "efTBM", (
            "exclude", "include", "filter", "rsh", "files-from", "exclude-from", "include-from", "backup-dir", "suffix", "temp-dir", "log-file",
            "partial-dir", "link-dest", "compare-dest", "copy-dest", "chmod", "chown", "bwlimit", "timeout", "max-size", "min-size", "port"))
        if len(names) < 2 or has(found, "n", "dry-run", "list-only") or re.match(r"[^/]*:", names[-1]) and not WINDOWS:
            return None
        for source in names[:-1]:
            to = names[-1].rstrip("/") + ("" if source.endswith("/") else "/" + base(source))
            tree = self.folder(source, call.world) or not exact(source)
            self.write(to if tree else names[-1], call.world, "write", tree, self.place(source, call.world) if tree else None)
            if has(found, "remove-source-files"):
                self.write(source, call.world, "gone", True)
        if has(found, "delete", "delete-after", "delete-before", "del", "delete-excluded"):
            self.write(names[-1], call.world, "gone", True)
        return None

    def p_dd(self, call):
        for a in call.args:
            if a.startswith("of="):
                self.write(a[3:], call.world)
        return ""

    def p_sed(self, call):
        found, others = options(call.args, "efl", ("expression", "file", "line-length"), glued="i")
        scripts = [v for name in ("e", "expression") for v in found.get(name, []) if v is not True]
        if not scripts and not has(found, "f", "file"):
            scripts, others = others[:1], others[1:]
        for script in scripts:
            for name in re.findall(r"(?m)(?:^[\d,$]*|/[gpiI]*)w\s+(\S+)$", script):
                self.write(name, call.world)
        if has(found, "i", "in-place"):
            kept = last(found, "i", "in-place")  # -i.bak: the file as it was stays under that name
            for name in others:
                self.write(name, call.world)
                self.write(name + kept if kept and "*" not in kept else "", call.world)
                call.world.files.pop(self.place(name, call.world), None)
            return ""
        text = self.read_in(call, others)
        if len(scripts) == 1 and len(text) < 20000:
            quiet = has(found, "n", "quiet", "silent")
            m = re.fullmatch(r"(\d+)(?:,(\d+))?p", scripts[0].strip())
            if quiet and m and ANY not in text and text not in self.mixed:
                return "".join(text.splitlines(True)[int(m.group(1)) - 1:int(m.group(2) or m.group(1))])
            m = re.fullmatch(r"s(.)(.*?)(?<!\\)\1(.*?)(?<!\\)\1([gI]*)", scripts[0].strip()) if len(scripts[0]) < 500 else None
            test = matcher(m.group(2), has(found, "E", "r", "regexp-extended"), any_case="I" in m.group(4)) if m and not quiet else None
            if test and all(len(line) <= test.most for line in text.split("\n")):
                by = re.sub(r"\\(\d)|(\\?&)|\\(.)", lambda b: "\\g<%s>" % b.group(1) if b.group(1) else "\\g<0>" if b.group(2) == "&" else
                            "&" if b.group(2) else re.escape(b.group(3)) if b.group(3) == "\\" else b.group(3), m.group(3))
                try:
                    return "\n".join(test.sub(by, line, count=0 if "g" in m.group(4) else 1) for line in text.split("\n"))
                except (re.error, IndexError):
                    pass
        return self.p_words(call)

    def awk(self, call):
        found, others = options(call.args, "fFviE", ("file", "field-separator", "assign", "include"))
        programs = [self.content(v, call.world) for v in found.get("f", []) if v is not True] or others[:1]
        others = others if has(found, "f", "file") else others[1:]
        if "inplace" in found.get("i", []) + found.get("include", []):
            for name in others:
                self.write(name, call.world)
        names = dict(v.partition("=")[::2] for v in found.get("v", []) + found.get("assign", []) if v is not True)
        for m in re.finditer(r"\bprintf?\b([^;}\n>]{0,500})>>?\s*(\"(?:[^\"\\]|\\.)*\"|[A-Za-z_]\w*|[$(])[ \t]*([^\s;}]?)", "\n".join(programs)):
            if m.group(1).count("(") == m.group(1).count(")"):
                target = m.group(2)[1:-1] if m.group(2)[0] == '"' else names.get(m.group(2), ANY)
                self.write(target + (ANY if m.group(3) else ""), call.world)
        for m in re.finditer(r"\bsystem\(\s*\"((?:[^\"\\]|\\.)*)\"\s*(\)?)", "\n".join(programs)):
            self.bash(ansi(m.group(1)) + ("" if m.group(2) else ANY), [call.world.copy(out="")], None, "awk")

    def patched(self, text, folder, world, strip, kind="write"):
        """The files that a patch changes, by the names in it. strip: how many folders in front of them do not count, None when nobody said."""
        names = []
        for m in re.finditer(r"(?m)^(?:\+\+\+|---) ([^\t\r\n]+)|^diff --git a/(\S+) b/(\S+)|^rename (?:from|to) (.+)$", text):
            if m.group(4):
                names.append(m.group(4))
            elif m.group(2):
                names += [m.group(2), m.group(3)] if strip == 1 else []
            elif m.group(1).strip() != "/dev/null":
                name = m.group(1).strip()
                if strip is None and not self.folder(folder.rstrip("/") + "/" + name.rpartition("/")[0], world):
                    strip_ = name.count("/")  # patch goes by the file's own name then, in the folder where it is
                else:
                    strip_ = strip or 0
                names.append("/".join(name.split("/")[strip_:]) or name)
        if ANY in text and not names:
            names = [SOME]
        for name in dict.fromkeys(names):
            self.write(folder.rstrip("/") + "/" + name if name[:1] != "/" else name, world, kind)

    def p_patch(self, call):
        found, others = options(call.args, "iopdrBDFVYzg", ("input", "output", "strip", "directory", "reject-file", "suffix", "fuzz"))
        if has(found, "dry-run"):
            return None
        world, inside = call.world, last(found, "d", "directory")
        folder = self.place(inside, world) if inside else world.cwd
        source = last(found, "i", "input") or (others[1] if len(others) > 1 else None)
        text = self.content(source, world) if source else call.stdin or ANY
        strip = last(found, "p", "strip")
        target = last(found, "o", "output") or "".join(others[:1])
        if target:
            self.write(target, world)
        else:
            self.patched(text, folder, world, number(strip))
        return None

    def p_tar(self, call):
        args = list(call.args)
        if args and args[0][:1] != "-":  # tar xzf name
            args[0] = arg("-" + args[0])
        found, names = options(args, "fCTXbIgHKN", ("file", "directory", "exclude", "files-from", "exclude-from", "use-compress-program",
                                                    "strip-components"))
        source, folder = last(found, "f", "file"), last(found, "C", "directory") or "."
        if has(found, "x", "extract", "get") and not has(found, "O", "to-stdout"):
            held, less = self.names_in(source, call.world), number(last(found, "strip-components")) or 0
            for name in self.taken(held, names, found.get("exclude", [])) if held else names or [SOME]:
                parts = [p for p in name.split("/") if p][less:]
                if parts or not held:  # a name that could not be looked up may be a folder
                    self.write(folder.rstrip("/") + "/" + ("/".join(parts) or SOME), call.world, "write", not held and bool(parts) and name != SOME)
        elif source and source != "-" and has(found, "c", "create", "r", "append", "u", "update"):
            self.write(source, call.world)
        if has(found, "remove-files"):
            for name in names:
                self.write(name, call.world, "gone", True)
        return None

    def p_unzip(self, call):
        found, names = options(call.args, "dxP")
        if not names or has(found, "l", "t", "p", "v", "Z", "z"):
            return None
        folder, held, names = last(found, "d") or ".", self.names_in(names[0], call.world), names[1:] if not has(found, "x") else []
        for name in self.taken(held, names, ()) if held else names or [SOME]:
            self.write(folder.rstrip("/") + "/" + (base(name) if has(found, "j") else name), call.world)
        return None

    def names_in(self, archive, world):
        """The names of the files in an archive, as far as they are known. It may take the first half of the time for reading."""
        path = self.place(archive, world) if archive and archive != "-" else ANY
        return _names_in(path, self.clock.end - SECONDS / 2) if exact(path) else []

    def taken(self, held, names, left_out):
        """The files that come out of an archive: all, or those that are named and what lies below them, without those left out."""
        def fits(parts, patterns, anywhere):
            return any(fitting("/".join(parts[first:end]), pattern) for pattern in patterns for first in range(len(parts) if anywhere else 1)
                       for end in range(first + 1, len(parts) + 1))
        names = [n.rstrip("/") for n in names] if exact("".join(names)) else []
        left_out, done = [p for p in left_out if p is not True and exact(p)], []
        for name in held:
            self.clock.tick()
            parts = name.split("/")
            if name == SOME or len(parts) > 40 or (not names or fits(parts, names, False)) and not fits(parts, left_out, True):
                done.append(name)
        return done

    def p_pack(self, call):
        """gzip, gunzip and their like: another file takes the place of the one that is named."""
        found, names = options(call.args, "STo", ("suffix", "threads"))
        for name in names if not has(found, "c", "stdout", "l", "list", "t", "test") else ():
            if not has(found, "k", "keep") and "zst" not in call.name or has(found, "rm"):
                self.write(name, call.world, "gone", self.folder(name, call.world))
            stem = re.sub(r"\.(?:gz|bz2|xz|lzma|zst)\Z", "", name)
            packed = name + {"b": ".bz2", "x": ".xz", "z": ".zst"}.get(call.name[0], ".gz")
            self.write(last(found, "o") or (stem if stem != name else packed), call.world)
        return None

    def p_picture(self, call):
        """Programs that make a picture, a film or a sound of others: the last word is the file."""
        name = call.args[-1] if call.args else "-"
        if name[:1] != "-" and call.args[-2:-1] != ["-i"] and call.args[0] != "identify" and ":" not in name[2:]:
            self.write(name, call.world)
        return None

    def p_net(self, call):
        """curl, wget and other programs that talk to servers."""
        world, text = call.world, "\n".join(call.args)
        found, others = options(call.args, "AbcCdDeEFhHKmoPQrtTuUwxXyYz" if call.name == "curl" else "OPoaeUtTwQAR", (
            "output", "output-dir", "dump-header", "cookie-jar", "trace", "trace-ascii", "stderr", "output-document", "directory-prefix",
            "output-file", "append-output", "data", "header", "request", "url", "user", "post-data", "post-file", "data-binary", "data-raw", "json"))
        self.api(text + "\n" + (call.stdin or ""))
        for a in others + call.args:
            if a.startswith("@") and len(a) > 1:
                self.api(self.content(a[1:], world))
        urls = [u for u in others + found.get("url", []) if u is not True]
        if call.name == "curl":
            into = last(found, "output-dir")
            into = into.rstrip("/") + "/" if into else ""
            for name in ("o", "output", "D", "dump-header", "c", "cookie-jar", "trace", "trace-ascii", "stderr"):
                for value in found.get(name, []):
                    if value not in (True, "-", "%"):
                        self.write((into if name in ("o", "output") else "") + value, world)
            if has(found, "O", "remote-name", "remote-name-all"):
                for url in urls:
                    self.write(into + (base(url.partition("?")[0]) or PART), world)
        elif call.name == "wget":
            for value in [last(found, "o", "output-file"), last(found, "a", "append-output")]:
                self.write(value or "", world)
            target, into = last(found, "O", "output-document"), last(found, "P", "directory-prefix")
            if target not in (None, "-"):
                self.write(target, world)
            elif target is None and not has(found, "spider"):
                for url in urls:
                    self.write((into.rstrip("/") + "/" if into else "") + (base(url.partition("?")[0]) or "index.html"), world)
        return None

    def api(self, text):
        """Note a request to the dashboard's addresses for what only the person records."""
        self.calls += [found for found in dict.fromkeys(API.findall(text)) if found not in self.calls]

    def p_editor(self, call):
        """ed, ex, vim: with commands on the command line or coming in they write the file they are given."""
        found, others = options([a for a in call.args if a[:1] != "+"], "cStTuUwWip", ("cmd",))
        if call.name in ("ed", "ex") or has(found, "c", "S", "e", "s", "cmd") or any(a[:1] == "+" for a in call.args):
            for name in others:
                self.write(name, call.world)
            for value in found.get("c", []) + [call.stdin or ""]:
                for name in re.findall(r"(?m)^[ \t]*:?(?:[\d,$%.]*)(?:w|write|saveas)!?[ \t]+(\S+)", value if value is not True else ""):
                    self.write(name, call.world)
        return ""

    def p_change(self, call):
        found, others = options(call.args, "", ("config", "line-length", "profile"))
        needed = CHANGERS[call.name]
        if (not needed or has(found, *needed)) and not has(found, "check", "diff", "check-only", "version", "help"):
            for name in others:
                self.write(name, call.world, "write", self.folder(name, call.world))
        return None

    def p_dotnet(self, call):
        """dotnet writes project files when it adds or removes a package or a project, or makes a new one, and code when it formats it.
        A build event is a command, and a C# file that it runs is a program; one that lies there already is not seen, like every script."""
        args = call.args[:call.args.index("--")] if "--" in call.args else call.args  # what stands behind it is for the program that runs
        found, others = options(args, "onfrpcv", ("output", "name", "framework", "version", "project", "configuration", "source", "include",
                                                  "exclude", "severity", "verbosity", "file"))
        verb = others[0] if others else ""
        for m in [re.match(r"(?is)[-/].*?\b(?:pre|post)buildevent=(.+)", a) for a in args]:
            if m:
                self.process([arg(w) for w in (("cmd", "/c") if WINDOWS else ("bash", "-c"))] + [arg(m.group(1))], call.world, None)
        program = last(found, "file") or (others[verb == "run":] or [""])[0]
        if program == "-" or program.endswith(".cs"):
            return self.p_language(Call("dotnet", [call.all[0], program], call.world, call.stdin))
        if verb == "new" and others[1:2] and others[1] not in ("list", "search", "install", "uninstall", "update", "details"):
            folder = last(found, "o", "output") or (last(found, "n", "name") or ".")
            alone = {"sln": "x.sln", "solution": "x.sln", "globaljson": "global.json", "nugetconfig": "nuget.config"}
            for name in (alone.get(others[1], others[1]),) if others[1] in alone or "config" in others[1] else ("x.csproj", "x.cs"):
                self.write(folder.rstrip("/") + "/" + name, call.world)
        elif verb in ("add", "remove", "package", "reference") and any(o in ("package", "reference", "add", "remove") for o in others[:3]):
            named = [o for o in others[1:] if o.endswith("proj")][:1] or [last(found, "project")] or [None]
            self.write(named[0] or (others[1].rstrip("/") + "/x.csproj" if len(others) > 1 and self.folder(others[1], call.world) else "x.csproj"),
                       call.world)
        elif verb == "format" and not has(found, "verify-no-changes"):
            what = ([o for o in others[1:] if o not in ("whitespace", "style", "analyzers")] or ["."])[0]
            folder = what.rpartition("/")[0] or "." if what.endswith(("proj", ".sln")) else what
            for name in [v for v in found.get("include", []) if v is not True] or [folder]:
                self.write(name if name.endswith(".cs") else name.rstrip("/") + "/x.cs", call.world)
        elif verb == "sln" and any(o in ("add", "remove") for o in others[:3]):
            self.write(others[1] if others[1].endswith((".sln", ".slnx")) else "x.sln", call.world)
        return None


class _Timed(io.FileIO):
    """A file that nobody can read any more once the time is up: all of a tar is unpacked for the names in it, and a small one can
    hold a great deal. A zip has them all in one piece, which may not be too big."""
    until = 0.0

    def read(self, size=-1):
        if time.process_time() > self.until or size > HEAVY / 5:
            raise OSError("it takes too long")
        return super().read(size)


def _names_in(path, until):
    """The names of the files in an archive that lies there, as far as they can be read by then; SOME stands for more of them."""
    import tarfile
    import zipfile
    names = []
    try:
        with _Timed(path) as f:
            f.until = until
            if zipfile.is_zipfile(f):
                with zipfile.ZipFile(f) as z:
                    names = [n for n in z.namelist() if not n.endswith("/")]
                    return names[:FILES] + ([SOME] if len(names) > FILES else [])
            f.seek(0)
            with tarfile.open(fileobj=f) as t:
                for one in t:
                    names += [one.name] if not one.isdir() else []
                    if len(names) >= FILES:
                        break
            return names + ([SOME] if len(names) >= FILES else [])
    except Exception:  # not there, not an archive, broken, too big: what may come behind the names that were read is not known
        return names + [SOME] if names else []


class Find:
    """The expression of a find command. `ask` gives an entry to it; `actions` holds what is to be done with which entries."""
    VALUED = ("-name", "-iname", "-path", "-wholename", "-ipath", "-iwholename", "-regex", "-iregex", "-type", "-xtype", "-newer", "-anewer",
              "-cnewer", "-mtime", "-atime", "-ctime", "-mmin", "-amin", "-cmin", "-size", "-perm", "-user", "-group", "-uid", "-gid", "-links",
              "-inum", "-samefile", "-fstype", "-lname", "-ilname", "-regextype", "-used", "-context")
    ACTIONS = ("-print", "-print0", "-ls", "-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fls", "-fprintf", "-printf")

    def __init__(self, words):
        self.words, self.i, self.actions, self.most, self.least, self.names, self.pruned = words, 0, [], 99, 0, [], False
        self.test = self.either()
        if not any(a[0] for a in self.actions):
            self.actions.append(("-print", [], []))
            self.last_ = self.actions[-1]
        else:
            self.last_ = None

    def take(self):
        self.i += 1
        return self.words[self.i - 1] if self.i <= len(self.words) else ")"

    def next(self):
        return self.words[self.i] if self.i < len(self.words) else ")"

    def either(self):
        ways = [self.all()]
        while self.next() in ("-o", "-or", ","):
            self.take()
            ways.append(self.all())
        return ("or", ways) if len(ways) > 1 else ways[0]

    def all(self):
        ways = []
        while self.next() not in (")", "-o", "-or", ","):
            if self.next() in ("-a", "-and"):
                self.take()
                continue
            ways.append(self.one())
        return ("and", ways)

    def one(self):
        word = self.take()
        if word in ("!", "-not"):
            return ("not", self.one())
        if word == "(":
            inner = self.either()
            self.take()
            return inner
        if word in ("-maxdepth", "-mindepth"):
            value = number(self.take())
            if value is not None:
                self.most, self.least = (value, self.least) if word == "-maxdepth" else (self.most, value)
            return ("and", [])
        if word in self.ACTIONS:
            words = []
            if word in ("-exec", "-execdir", "-ok", "-okdir"):
                while self.i < len(self.words):
                    words.append(self.take())
                    if words[-1] == ";" or words[-1] == "+" and words[-2:-1] == ["{}"]:
                        break
            elif word[:3] in ("-fp", "-fl"):
                words.append(self.take())
            if word in ("-fprintf", "-printf"):
                self.take()
            self.actions.append((word, words, []))
            return ("do", self.actions[-1])
        if word in self.VALUED or word.startswith("-newer"):
            value = self.take().replace(STAR, "*").replace(ONE, "?")
            if word in ("-name", "-iname"):
                self.names.append(value)
            return (word, value)
        return ("prune",) if word == "-prune" else ("quit",) if word == "-quit" else ("maybe",) if word not in ("-true",) else ("and", [])

    def anywhere(self, top):
        """The entry for a folder that cannot be looked into: any file that has one of the names asked for."""
        name = self.names[0].replace("*", STAR).replace("?", ONE) if len(self.names) == 1 else STAR
        return top + ("/" + name if self.most == 1 else "/" + DEEP + "/" + name)

    def act(self, path):
        for _, _, hits in self.actions:
            hits.append(path)

    def ask(self, path, name, depth, folder):
        """Put one entry through the expression. Afterwards pruned says whether find leaves the folder out."""
        self.entry, self.pruned = (path, name, folder), False
        if depth >= self.least and self.holds(self.test) is not False and self.last_:
            self.last_[2].append(path)

    def holds(self, test):
        """True, False, or None when it cannot be said."""
        kind, (path, name, folder) = test[0], self.entry
        if kind in ("and", "or"):
            stop, unsure = kind == "or", False
            for one in test[1]:
                got = self.holds(one)
                if got is stop:
                    return stop
                unsure = unsure or got is None
            return None if unsure else not stop
        if kind == "not":
            got = self.holds(test[1])
            return None if got is None else not got
        if kind == "do":
            test[1][2].append(path)
            return True
        if kind == "prune":
            self.pruned = True
            return True
        if kind in ("-name", "-iname"):
            return fitting(name.lower(), test[1].lower()) if kind == "-iname" else fitting(name, test[1])
        if kind in ("-path", "-wholename", "-ipath", "-iwholename"):
            return fitting(path.lower(), test[1].lower()) if kind[1] == "i" else fitting(path, test[1])
        if kind == "-type" and test[1] in ("f", "d"):
            return folder == (test[1] == "d")
        return None


# ---------------------------------------------------------------- git

NETWORK = re.compile(r"(?i)https?:|urlopen|urllib|http\.client|requests|socket|fetch\(|axios|net::|lwp|curl|webclient|httpclient")
# What a question to git may hold in front of a --. Any other option could come out of the command, and make git write or delete a file.
QUESTION = re.compile(r"(?s)-?|[^-].*|-[zmocdxX]|--(?:name-only|cached|staged|others|modified|exclude-standard|porcelain|no-renames|dry-run"
                      r"|untracked-files=(?:all|no)|exclude=.*)")


class Repository(Programs):
    """What git does to files, and what it is asked for."""

    def ask(self, cwd, *args):
        """What git itself answers to a question that changes nothing, else None. It is asked a few times in one command at most."""
        words = args[:args.index("--")] if "--" in args else args
        if not exact(cwd) or not exact("".join(args)) or not all(map(QUESTION.fullmatch, words)) or self.asked > 9 or self.waited > 5:
            return None
        self.asked += 1
        begun = time.monotonic()
        import subprocess  # here: most commands ask git nothing, and it takes long to load
        try:
            done = subprocess.run(
                ["git", "--no-optional-locks", "-c", "core.quotepath=off", "-c", "core.fsmonitor=false", *args], cwd=cwd, timeout=5,
                stdin=subprocess.DEVNULL, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                env=dict(os.environ, LC_ALL="C", LANGUAGE="", GIT_TERMINAL_PROMPT="0", GIT_PAGER="", GIT_EXTERNAL_DIFF=""))
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        finally:
            self.waited += time.monotonic() - begun
        return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None

    def top(self, cwd):
        """The folder of the repository that a folder lies in, else None."""
        while exact(cwd):
            if os.path.exists(cwd + "/.git"):
                return cwd
            above = cwd.rpartition("/")[0]
            if above == cwd or not above:
                return None
            cwd = above
        return None

    def named_by(self, world, *question):
        """The files that git names in its answer, as whole paths, or None when it gave none."""
        top = self.top(world.cwd)
        answer = self.ask(world.cwd, *question) if top else None
        return None if answer is None else tuple(top + "/" + name for name in answer.split("\0") if name)

    def back(self, paths, world, *question):
        """git puts files back as a commit holds them: those below these paths that are not like that already."""
        for path in paths:
            names = self.named_by(world, *question, "--", path) if question else None
            self.write(path, world, "git", True, None, names)

    def p_git(self, call):
        args, world = list(call.args), call.world.copy(out="")
        while args and args[0][:1] == "-":
            self.clock.tick()
            a, _, value = args.pop(0).partition("=")
            if a in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env") and not value and args:
                value = args.pop(0)
            if a in ("-C", "--work-tree"):
                world.cwd = norm(self.place(value, world))
        if not args:
            return None
        sub, rest = args[0], args[1:]
        self.moves, self.message = False, None
        printed = getattr(self, "git_" + re.sub(r"\W", "_", sub), lambda *_: None)(rest, world, call.stdin)
        for a, value in zip(rest, rest[1:] + [""]):  # blame, shortlog and many others print into a file when they are told to
            if a == "--output" or a.startswith("--output="):
                self.write(a[9:] or value, world)
        self.gits.append(Git(sub, rest, self.moves, self.message))
        return printed

    def git_checkout(self, args, world, stdin):
        at = args.index("--") if "--" in args else None
        found, others = options(args[:at], "bB", ("orphan", "conflict", "pathspec-from-file"))
        paths = args[at + 1:] if at is not None else []
        if has(found, "b", "B", "orphan", "detach"):
            self.moves = True
        elif at is None and others and (MARKS.sub("", others[0]) != others[0] and others[0][:1] != ANY or others[0] == "." or
                                        exact(others[0]) and os.path.lexists(self.place(others[0], world)) or
                                        self.ask(world.cwd, "ls-files", "--", others[0])):
            paths, others = others, []
        elif at is None:
            paths = others[1:]
        if not paths and others and others[0] not in ("HEAD", "@"):
            self.moves = True
        if has(found, "f", "force") and not paths:
            paths = [self.top(world.cwd) or "."]
        self.back(paths, world, "diff", "--name-only", "-z", *others[:1])

    def git_clone(self, args, world, stdin):
        """Into a new folder: git refuses to clone into one that holds something."""
        others = options(args, "bcjou", ("branch", "config", "depth", "jobs", "origin", "reference", "filter", "separate-git-dir"))[1]
        if others:
            name = others[1] if others[1:] else re.sub(r"\.git\Z", "", base(others[0]))
            self.p_mkdir(Call("mkdir", ["mkdir", "--", name], world, None))
            if not os.path.exists(self.place(name, world)):
                self.write(name, world, tree=True)

    def git_switch(self, args, world, stdin):
        self.moves = True

    def git_restore(self, args, world, stdin):
        found, paths = options(args, "s", ("source", "pathspec-from-file"))
        if not has(found, "S", "staged") or has(found, "W", "worktree"):
            source = last(found, "s", "source") or ("HEAD" if has(found, "S", "staged") else None)
            self.back(paths, world, "diff", "--name-only", "-z", *([source] if source else []))

    def git_reset(self, args, world, stdin):
        found, others = options(args)
        if has(found, "hard", "merge", "keep"):
            self.back([self.top(world.cwd) or "."], world, "diff", "--name-only", "-z", *(others[:1] or ["HEAD"]))

    def git_stash(self, args, world, stdin):
        """push takes the changes of every file away. What pop and apply bring in was written before, and was judged then."""
        verb = args[0] if args and args[0][:1] != "-" else "push"
        found, others = options(args[1:] if args[:1] == [verb] else args, "m", ("message",))
        top = self.top(world.cwd) or "."
        if verb in ("push", "save"):
            loose = ["--untracked-files=all"] if has(found, "u", "a", "include-untracked", "all") else ["--untracked-files=no"]
            only = ["--"] + others if others and verb == "push" else []
            answer = self.ask(world.cwd, "status", "--porcelain", "-z", "--no-renames", *loose, *only)
            names = None if answer is None else tuple(top + "/" + line[3:] for line in answer.split("\0") if len(line) > 3)
            self.write(top, world, "git", True, None, names)

    def git_clean(self, args, world, stdin):
        found, paths = options(args, "e", ("exclude",))
        if has(found, "n", "dry-run") or not has(found, "f", "force"):
            return None
        flags = ["-" + letter for letter in "dxX" if has(found, letter)] + [
            "--exclude=" + v for name in ("e", "exclude") for v in found.get(name, []) if v is not True]
        answer = self.ask(world.cwd, "clean", "--dry-run", *flags, "--", *paths)
        if answer is not None:
            paths = [line[len("Would remove "):].strip('"') for line in answer.splitlines() if line.startswith("Would remove ")]
        for path in paths if answer is not None else paths or ["."]:
            self.write(path, world, "gone", True)

    def git_rm(self, args, world, stdin):
        """Also with --cached: the file stays, but the next commit no longer holds it."""
        found, paths = options(args, "", ("pathspec-from-file",))
        for path in paths if not has(found, "n", "dry-run") else []:
            self.write(path, world, "gone", has(found, "r"))

    def git_mv(self, args, world, stdin):
        found, names = options(args)
        if len(names) > 1 and not has(found, "n", "dry-run"):
            self.copied(names[:-1], names[-1], world, len(names) > 2, True, True)

    def git_apply(self, args, world, stdin):
        found, others = options(args, "pC", ("directory", "exclude", "include", "whitespace"))
        if has(found, "check", "stat", "numstat", "summary") and not has(found, "apply"):
            return
        text = "".join(self.content(o, world) for o in others if o != "-") if [o for o in others if o != "-"] else stdin or ANY
        folder, strip = last(found, "directory"), last(found, "p")
        top = self.top(world.cwd) or world.cwd
        self.patched(text, top + "/" + folder if folder else world.cwd, world, 1 if number(strip) is None else number(strip))

    git_am = git_apply

    def said(self, args, world, stdin):
        """commit, tag, merge, notes: the text that goes with it."""
        found, _ = options([a for a in args if a not in ("add", "append")], "mFCcSutX", (
            "message", "file", "trailer", "author", "date", "cleanup", "reuse-message", "reedit-message", "fixup", "squash", "template"))
        texts = [v for name in ("m", "message", "trailer") for v in found.get(name, []) if v is not True]
        for name in found.get("F", []) + found.get("file", []) + found.get("t", []) + found.get("template", []):
            texts.append((stdin or "") if name == "-" else self.content(name, world) if name is not True else "")
        self.message = "\n\n".join(re.sub(r"\A([\w-]+)=", r"\1: ", t) for t in texts)

    git_commit = git_tag = git_merge = git_notes = said

    def shown(self, args, world, stdin):
        """diff, log, show, archive, format-patch: they only write where --output or -o says."""
        found, others = options(args, "oSGOU", ("output", "output-directory", "format", "prefix", "remote"))
        for name in ("output", "o") if "output" in found or "o" in found else ():
            for value in found.get(name, []):
                self.write(value if value is not True else "", world)
        if has(found, "name-only") and self.heard and all(a[:1] != "-" or a in ("--name-only", "--cached", "--staged", "-z", "--") for a in args):
            return self.ask(world.cwd, "diff", *args) or SOME + "\n"
        return None

    git_diff = git_log = git_show = git_archive = git_format_patch = shown

    def git_ls_files(self, args, world, stdin):
        if all(a[:1] != "-" or a in ("-z", "-m", "-o", "-c", "--others", "--modified", "--cached", "--exclude-standard", "--") for a in args):
            answer = self.ask(world.cwd, "ls-files", *(a.replace(STAR, "*").replace(ONE, "?") for a in args)) if self.heard else ""
            if answer is not None:
                return answer
        return SOME + "\n"

    def git_grep(self, args, world, stdin):
        words = [a for a in args if a != "--cached"]
        return self.p_grep(Call("grep", [arg("grep"), arg("-r")] + words, world, None))

    def git_rev_parse(self, args, world, stdin):
        if "--show-toplevel" in args:
            return (self.top(world.cwd) or ANY) + "\n"
        return None if any(a in args for a in ("--abbrev-ref", "--symbolic-full-name", "--show-prefix", "--git-dir", "--git-common-dir",
                                               "--absolute-git-dir", "--show-cdup")) else PART + "\n"

    def counted(self, args, world, stdin):
        return PART + "\n"

    git_rev_list = git_merge_base = git_describe = git_hash_object = git_write_tree = counted


# ---------------------------------------------------------------- programs written into a command

QUOTED = re.compile(r"(?s)\"((?:[^\"\\\n]|\\.)*)\"|'((?:[^'\\\n]|\\.)*)'|`((?:[^`\\]|\\.)*)`")
PATHLIKE = re.compile(r"(?:[A-Za-z]:)?[\w.~@+\ue000-\ue005 -]*(?:[/\\][\w.~@+\ue000-\ue005 -]*)*")
# Calls that write, move or delete in JavaScript, Ruby, Perl, PHP, Lua and C#. Behind each stand the files, or the way to open one.
CHANGES = re.compile(
    r"\b(?P<both>rename(?:Sync)?|copyFile(?:Sync)?|cpSync|moveSync|FileUtils\.(?:mv|cp|cp_r|copy|move|install|ln_s\w*)|os\.rename|"
    r"File\.(?:Move|Copy|rename|Replace))"
    r"\s*[( ]"
    r"|\b(?P<one>(?:write|append|output)File(?:Sync)?|createWriteStream|unlink(?:Sync)?|rm(?:dir)?Sync|truncate(?:Sync)?|file_put_contents|"
    r"File\.(?:write|binwrite|delete|unlink|truncate|WriteAll\w+|AppendAll\w+|Create|CreateText|OpenWrite|AppendText|Delete)|IO\.(?:bin)?write|"
    r"Directory\.Delete|new\s+(?:[\w.]+\.)?(?:StreamWriter|FileStream(?=\s*\([^;]{0,300}FileMode\.(?:Create|OpenOrC|Append|Truncate)))|"
    r"FileUtils\.(?:rm\w*|touch|remove\w*)|os\.remove|Deno\.(?:write\w+|remove)|fs\.rm|Pathname\.new)\s*[( ]"
    r"|\b(?P<open>File\.(?:open|new)|fopen|io\.open|openSync|open)\s*[( ]")
SHELLS = re.compile(r"\b(?:execSync|exec|system|spawnSync|spawn|shell_exec|passthru|popen|os\.execute|execFileSync|Process\.Start|"
                    r"ProcessStartInfo)\s*[( ]\s*")


class Inline(Repository):
    """Programs of other languages that stand in the command itself."""

    def p_python(self, call):
        args, world = call.args, call.world
        while args and short(args[0]) == "python":  # $(which python3 || echo python) prints one of them
            self.clock.tick()
            args = args[1:]
        while args:
            self.clock.tick()
            a, args = args[0], args[1:]
            if a[:1] != "-" or a == "-":
                break
            letters = a[1:] if a[1:2] != "-" else ""
            if "c" in letters and not letters.startswith(("W", "X")):
                text = letters.partition("c")[2] or (args[0] if args else "")
                return self.python(text, [arg("-c")] + args[letters.endswith("c"):], world, "python -c")
            if "m" in letters and not letters.startswith(("W", "X")):
                name = letters.partition("m")[2]
                name, args = (name, args) if name else (args[0] if args else "", args[1:])
                return self.module(name, args, call)
            args = args[1:] if letters[-1:] in ("W", "X") or a == "--check-hash-based-pycs" else args
            a = ""
        else:
            a = "-"
        if a in ("-", "/dev/stdin"):
            return self.python(call.stdin, [arg("-")] + args, world, "a program that python reads")
        tool = self.tool(a, world)
        if tool:
            self.start(tool, [a] + args, world)
            return None
        text = world.files.get(self.place(a, world))
        if not isinstance(text, str) or text.strip() == ANY:
            return None  # not seen, like every program that lies there already
        return self.python(text, [a] + args, world, "a file that this command writes")

    def module(self, name, args, call):
        """python -m name: some modules run a script that is named behind them."""
        path = name.replace(".", "/") + ".py"
        tool = self.tool(path, call.world) or self.tool("tools/" + path, call.world) if name.partition(".")[0] not in ("json", "unittest") else None
        if tool:
            self.start(tool, [arg(path)] + args, call.world, "python -m")
        elif name in ("pdb", "cProfile", "profile", "trace", "coverage", "tracemalloc"):
            rest = behind(args[1:] if args[:1] == ["run"] else args, "osm", ("source", "omit", "include"))
            return self.p_python(Call("python", ["python"] + rest, call.world, call.stdin))
        elif name == "json.tool":
            for target in options(args, long=("indent",))[1][1:2]:
                self.write(target, call.world)
        elif name in ("zipfile", "tarfile") and args[:1] in (["-e"], ["--extract"]):
            self.write((args[2] if len(args) > 2 else ".").rstrip("/") + "/" + SOME, call.world)
        elif name in ("zipfile", "tarfile") and args[:1] in (["-c"], ["--create"]) and args[1:]:
            self.write(args[1], call.world)
        return None

    def python(self, text, argv, world, inside):
        """A program of Python, followed through its syntax tree; one that cannot be parsed is searched as text."""
        if not text or text is FOLDER:
            return ""
        if text.strip() == ANY:
            self.trouble.append("the text of %s is not known before it runs" % inside)
            return None
        if API.search(text) and NETWORK.search(text):
            self.api(text)
        before, self.inside = self.inside, inside
        try:
            import ast
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                tree = ast.parse(text)
        except (SyntaxError, ValueError, MemoryError, RecursionError):
            self.searched(text, world)
        else:
            Python(self, world, argv, text).program(tree)
        finally:
            self.inside = before
        return None

    def p_language(self, call):
        """node, deno, bun, ruby, perl, php, lua: a text behind -e, a file that this command wrote, or what comes in."""
        args, texts, world, files = list(call.args), [], call.world, []
        while args:
            self.clock.tick()
            a = args.pop(0)
            if a[:1] != "-" or a == "-":
                files = [a] + args
                break
            if call.name == "perl" and a[1:2] not in ("I", "M", "m", "x", "-"):
                at = next((i for i, c in enumerate(a[1:], 1) if c in "eEi"), None)
                if at and a[at] == "i":  # -i.bak: files are changed in their place
                    files.append("-i")
                    at = None if a[-1] not in "eE" or "." in a else len(a) - 1
                if at:
                    texts.append(a[at + 1:] or (args.pop(0) if args else ""))
            elif call.name == "ruby" and re.match(r"-[a-hj-z]*i", a):
                files.append("-i")
                if a.endswith("e"):
                    texts.append(args.pop(0) if args else "")
            elif a in ("-r", "--require", "--import", "--loader") and call.name in ("node", "bun"):
                args[:1] = []
            elif a in ("-e", "-p", "-pe", "--eval", "--print", "-r", "-ne", "-lane", "-E", "eval") or a[-1:] == "e" and a[:2] != "--":
                texts.append(args.pop(0) if args else "")
        inplace = "-i" in files or call.name in ("perl", "ruby") and any(re.match(r"-[a-hj-z0-9]*i", a) for a in call.args)
        named = [f for f in files if f != "-i"]
        if inplace:
            for name in named:
                self.write(name, world)
        elif not texts and (not named or named[0] == "-"):
            texts = [call.stdin or ""]
        elif not texts:
            held = world.files.get(self.place(named[0], world))
            texts = [held] if isinstance(held, str) and held.strip() != ANY else []
        for text in texts:
            if text.strip() == ANY:
                self.trouble.append("the program that %s runs is not known before it runs" % call.name)
                continue
            before, self.inside = self.inside, call.name + " -e"
            self.searched(text, world, files)
            self.inside = before
        return None

    def p_deno(self, call):
        return self.p_language(Call("node", [call.all[0], "-e"] + call.args[1:], call.world, call.stdin)) if call.args[:1] == ["eval"] else None

    def searched(self, text, world, more=()):
        """A program in a language that is not followed: the files that its writing calls name, or every path in it and in its arguments."""
        self.clock.tick()
        if API.search(text) and NETWORK.search(text):
            self.api(text)
        blind = False
        for m in CHANGES.finditer(text):
            self.clock.tick()
            given = self.literals(text, m.end())
            if m.group("open"):
                ways = [g for g in given[1:3] if re.fullmatch(r"\+?[<>|+:a-z0-9-]*", g.strip())]
                sign = re.match(r"\s*\+?>+(?!>)\s*(?!:)(?=\S)", given[0]) if given else None
                if sign:  # perl: open(F, ">name")
                    self.write(given[0][sign.end():], world)
                elif any(">" in w for w in given[:2]) and len(given) > 1:
                    self.write(given[-1], world)
                elif given and any(re.match("[wax]|r\\+", w) for w in ways):
                    self.write(given[0], world)
                elif re.match(r"[^;\n]{0,200}?(['\"])(?:\+?>+|[wax][bt+]*)\1", text[m.end():m.end() + 220]):
                    blind = True
                continue
            verb = m.group("both") or m.group("one")
            if m.group("both") and len(given) > 1:
                self.copied(given[:1], given[1], world, False, not re.search("(?i)cop|cp|ln|install", verb), True, "Utils" not in verb)
            elif given:
                gone = bool(re.search("(?i)unlink|rm|delete|remove", verb))
                self.write(given[0], world, "gone" if gone else "write", gone and self.folder(given[0], world))
            blind = blind or len(given) < (2 if m.group("both") else 1)
        for m in SHELLS.finditer(text):
            given = self.literals(text, m.end())
            if given:
                self.bash(given[0] if not given[1:] else " ".join(given), [world.copy(out="")], None, "a program")
        if blind:
            self.named_in([m.group(1) or m.group(2) or m.group(3) or "" for m in QUOTED.finditer(text)] + list(more), world)

    def literals(self, text, at):
        """The texts in quotes that stand at a place one behind the other, with commas, brackets and names between them."""
        found = []
        while len(found) < 6:
            before = re.compile(r"[\s,(\[]*(?:my\s+)?(?:\$?\w+\s*,\s*(?=['\"`]))?([$@]{0,2}(?=\"))?").match(text, at)
            m = QUOTED.match(text, before.end())
            if not m:
                return found
            inner = m.group(1) if m.group(1) is not None else m.group(2) if m.group(2) is not None else m.group(3)
            inner = inner if "@" in (before.group(1) or "") else ansi(inner)  # C#: a \ in @"..." is a \
            found.append(re.sub(r"\$\{[^}]{0,500}\}|#\{[^}]{0,500}\}|(?<!\\)\$\w+", ANY, inner))
            at = m.end()
            if re.compile(r"\s*[+.]\s*[\w(\"'`$]").match(text, at):  # more of it follows that is not written out
                found[-1] += ANY
                return found
        return found

    def named_in(self, texts, world):
        """A program writes somewhere, and where is not known: every path that is written out in it counts."""
        for text in dict.fromkeys(texts):
            if 2 < len(text) < 300 and PATHLIKE.fullmatch(text) and (re.search(r"[/\\]", text) or re.search(r"\w\.[A-Za-z]\w{0,9}\Z", text)):
                if not re.search(r"\s{2}|^[/\\ .-]*$|^\.\w+$", text):
                    self.write(text.strip().replace("\\", "/"), world)


# ---- Python

class Unknown:
    """A value that nobody can say."""

    def __repr__(self):
        return "?"


UNSEEN = Unknown()
CALLS = 150  # how often one function of a program is followed
MOST = 40  # how many values are kept that something may have; one that is not known stands for all others
WAYS = 2000  # how many ways are tried to put such values together
PROGRAM = 0.6  # seconds that one program may take. After them it is only searched for the names of files


class PathText(str):
    """A pathlib.Path."""


class Dotted(str):
    """Something of a module, by its whole name: os.path.join."""


class Either:
    """One of several values."""

    def __init__(self, ways):
        self.ways = ways


class Function:
    def __init__(self, node, scope, owner=None):
        self.node, self.scope, self.owner, self.used, self.gives = node, scope, owner, 0, None


class Thing:
    """An object of a class of the program: its attributes, and the class (also a Thing) that it is made from."""

    def __init__(self, kind=None):
        self.names, self.kind = {}, kind

    def find(self, name):
        thing = self
        while thing is not None:
            if name in thing.names:
                return thing.names[name]
            thing = thing.kind
        return UNSEEN


class Scope:
    def __init__(self, above=None):
        self.names, self.above = {}, above

    def find(self, name):
        scope = self
        while scope is not None:
            if name in scope.names:
                return scope.names[name]
            scope = scope.above
        return UNSEEN


class TooLong(Exception):
    """This program takes too long to follow."""


class Leaves(Exception):
    """return, break, continue, raise."""

    def __init__(self, how, value=UNSEEN):
        self.how, self.value = how, value


def ways(value):
    return value.ways if isinstance(value, Either) else [value]


def either(values):
    def same(a, b):
        return a is b or type(a) is type(b) and isinstance(a, (str, int, list, tuple)) and a == b
    kept = []
    for value in values:
        for way in ways(value):
            if not any(same(way, k) for k in kept):
                if len(kept) == MOST:
                    return Either(kept + [UNSEEN])
                kept.append(way)
    return kept[0] if len(kept) == 1 else Either(kept) if kept else UNSEEN


def text_of(value):
    """A value as part of a text."""
    if isinstance(value, bool) or value is None:
        return str(value)
    return str(value) if isinstance(value, (str, int, float)) and not isinstance(value, Dotted) else ANY


class Python:
    """Follows a program of Python far enough to say which files it writes, moves and deletes, and what it starts."""
    PURE = ("strip", "lstrip", "rstrip", "lower", "upper", "replace", "title", "capitalize", "removeprefix", "removesuffix", "zfill",
            "startswith", "endswith", "split", "rsplit", "splitlines", "partition", "rpartition", "count", "find", "rfind", "index",
            "casefold", "isdigit", "isidentifier", "ljust", "rjust", "expandtabs", "swapcase", "center", "isalpha", "isupper", "islower")
    BUILTINS = ("open", "exec", "eval", "print", "sorted", "list", "set", "tuple", "reversed", "enumerate", "zip", "str", "map", "filter", "dict",
                "len", "range", "__import__", "next", "iter", "any", "all", "int", "repr")
    WRITERS = ("write_text", "write_bytes", "touch")
    SAVERS = ("save", "savefig", "to_csv", "to_json", "to_excel", "to_parquet", "to_pickle", "to_html", "tofile", "write_image", "imwrite", "imsave",
              "savetxt", "screenshot", "export_png", "urlretrieve", "dump_stats")

    def __init__(self, reader, world, argv, text):
        self.reader, self.world, self.argv, self.text, self.blind = reader, world, argv, text, False
        self.functions, self.returns, self.depth, self.steps, self.end = [], [], 0, {}, time.process_time() + PROGRAM

    def program(self, tree):
        import ast
        self.ast, scope = ast, Scope()
        scope.names.update({"__name__": "__main__", "__file__": text_of(self.argv[0])})
        guess = self.reader.guess
        try:
            try:
                self.body(tree.body, scope)
            except Leaves:
                pass
            self.reader.guess = True
            for made in list(self.functions):  # handed to something that calls it, or never called
                if not made.used:
                    self.enter(made, [UNSEEN] * len(made.node.args.args), {})
        except (TooLong, RecursionError):
            self.blind = True
        self.reader.guess = guess
        if self.blind:
            self.reader.named_in([n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)], self.world)

    def step(self, kind, node):
        """The method that follows this kind of node, else None."""
        clock = self.reader.clock
        clock.tick()
        if clock.steps % 32 == 0 and time.process_time() > self.end:
            raise TooLong
        found = self.steps.get(type(node), self)
        if found is self:
            found = self.steps[type(node)] = getattr(self, kind + type(node).__name__, None)
        return found

    # ---- statements

    def body(self, nodes, scope):
        for node in nodes:
            step = self.step("s_", node)
            if step:
                step(node, scope)
            else:
                self.within(node, scope)

    def within(self, node, scope):
        """Nothing here follows this kind of node: look at the values in it."""
        for child in self.ast.iter_child_nodes(node):
            if isinstance(child, self.ast.expr):
                self.value(child, scope)
        return UNSEEN

    def s_Expr(self, node, scope):
        self.value(node.value, scope)

    def s_Import(self, node, scope):
        for one in node.names:
            scope.names[one.asname or one.name.partition(".")[0]] = Dotted(one.name if one.asname else one.name.partition(".")[0])

    def s_ImportFrom(self, node, scope):
        for one in node.names:
            scope.names[one.asname or one.name] = Dotted((node.module or "") + "." + one.name)

    def s_FunctionDef(self, node, scope):
        scope.names[node.name] = made = Function(node, scope)
        self.functions.append(made)

    s_AsyncFunctionDef = s_FunctionDef

    def s_ClassDef(self, node, scope):
        above = [self.value(b, scope) for b in node.bases]
        kind = Thing(next((b for b in above if isinstance(b, Thing)), None))
        inner = Scope(scope)
        inner.names = kind.names
        self.body(node.body, inner)
        scope.names[node.name] = kind

    def s_Assign(self, node, scope):
        value = self.value(node.value, scope)
        for target in node.targets:
            self.put(target, value, scope)

    def s_AnnAssign(self, node, scope):
        if node.value is not None:
            self.put(node.target, self.value(node.value, scope), scope)

    def s_AugAssign(self, node, scope):
        self.put(node.target, self.over(self.binary, type(node.op).__name__, self.value(node.target, scope), self.value(node.value, scope)), scope)

    def s_Return(self, node, scope):
        raise Leaves("return", self.value(node.value, scope) if node.value else None)

    def s_Break(self, node, scope):
        raise Leaves("loop")

    s_Continue = s_Break

    def s_Raise(self, node, scope):
        raise Leaves("raise")

    def s_If(self, node, scope):
        asked = self.truth(self.value(node.test, scope))
        if asked is not None:
            self.body(node.body if asked else node.orelse, scope)
            return
        self.fork([node.body, node.orelse], scope)

    def fork(self, bodies, scope):
        """Several ways on from here, one of which is taken: afterwards a name holds what one of them gave it."""
        before, ends, leaves = dict(scope.names), [], []
        for nodes in bodies:
            scope.names.clear()
            scope.names.update(before)
            try:
                self.body(nodes, scope)
                ends.append(dict(scope.names))
            except Leaves as left:
                leaves.append((left, dict(scope.names)))
        if not ends:
            values = [left.value for left, _ in leaves if left.how == "return"]
            raise Leaves("return", either(values)) if values else leaves[0][0]
        scope.names.clear()
        for name in {n: 1 for end in ends for n in end}:
            scope.names[name] = either([end[name] for end in ends if name in end])
        values = [left.value for left, _ in leaves if left.how == "return"]
        if values:
            self.returns += values

    def s_Match(self, node, scope):
        self.value(node.subject, scope)
        self.fork([case.body for case in node.cases] + [[]], scope)

    def s_For(self, node, scope):
        self.turns(self.items(self.value(node.iter, scope)), node.target, node.body, scope)
        self.body(node.orelse, scope)

    s_AsyncFor = s_For

    def turns(self, items, target, body, scope):
        for item in items[:FILES] + ([UNSEEN] if len(items) > FILES else []):
            self.put(target, item, scope)
            try:
                self.body(body, scope)
            except Leaves as left:
                if left.how != "loop":
                    if len(items) > 1:
                        if left.how == "return":
                            self.returns.append(left.value)
                        continue
                    raise

    def s_While(self, node, scope):
        self.value(node.test, scope)
        try:
            self.body(node.body, scope)
        except Leaves as left:
            if left.how == "return":
                self.returns.append(left.value)

    def s_With(self, node, scope):
        for one in node.items:
            value = self.value(one.context_expr, scope)
            if one.optional_vars is not None:
                self.put(one.optional_vars, value, scope)
        self.body(node.body, scope)

    s_AsyncWith = s_With

    def s_Try(self, node, scope):
        self.fork([node.body + node.orelse] + [h.body for h in node.handlers], scope) if node.handlers else self.body(node.body, scope)
        self.body(node.finalbody, scope)

    def put(self, target, value, scope):
        ast = self.ast
        if isinstance(target, ast.Name):
            scope.names[target.id] = value
        elif isinstance(target, ast.Starred):
            self.put(target.value, UNSEEN, scope)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for i, one in enumerate(target.elts):
                self.put(one, either([w[i] if isinstance(w, (list, tuple)) and i < len(w) else UNSEEN for w in ways(value)]), scope)
        elif isinstance(target, ast.Attribute):
            owner = self.value(target.value, scope)
            if isinstance(owner, Thing):
                owner.names[target.attr] = value
        elif isinstance(target, ast.Subscript):
            owner, key = self.value(target.value, scope), self.value(target.slice, scope)
            if isinstance(owner, dict) and isinstance(key, (str, int)):
                owner[key] = value
            elif owner == "os.environ" and isinstance(key, str):
                self.world.names[key] = text_of(value)

    # ---- values

    def value(self, node, scope):
        step = self.step("v_", node)
        return step(node, scope) if step else self.within(node, scope)

    def over(self, act, *given):
        """act(...) for every way that the values can be."""
        if not any(isinstance(g, Either) for g in given):
            return act(*given)
        rows = [()]
        for g in given:
            if len(rows) * len(ways(g)) > WAYS:
                return UNSEEN
            rows = [r + (w,) for r in rows for w in ways(g)]
        return either([act(*r) for r in rows])

    def v_Constant(self, node, scope):
        return node.value

    def v_Name(self, node, scope):
        value = scope.find(node.id)
        return Dotted("builtins." + node.id) if value is UNSEEN and node.id in self.BUILTINS else value

    def v_JoinedStr(self, node, scope):
        rows = [""]
        for part in node.values:
            value = self.value(part.value, scope) if isinstance(part, self.ast.FormattedValue) else part.value
            spec = part.format_spec if isinstance(part, self.ast.FormattedValue) else None
            texts = [self.formed(w, text_of(self.value(spec, scope))) if spec else text_of(w) for w in ways(value)]
            if len(rows) * len(texts) > WAYS:
                return UNSEEN
            rows = [(r + t)[:LONGEST] for r in rows for t in texts]
        return either(rows)

    def formed(self, value, spec):
        """What format(value, spec) gives: 7 and "04d" give 0007."""
        if exact(text_of(value)) and re.fullmatch(r"[<>=^+ -]?0?\d{0,2}[dsx]?", spec):
            try:
                return format(value, spec)
            except (TypeError, ValueError):
                pass
        return ANY

    def v_NamedExpr(self, node, scope):
        value = self.value(node.value, scope)
        self.put(node.target, value, scope)
        return value

    def v_List(self, node, scope):
        done = []
        for one in node.elts:
            if isinstance(one, self.ast.Starred):
                done += self.items(self.value(one.value, scope))
            else:
                done.append(self.value(one, scope))
        return done

    v_Tuple = v_Set = v_List

    def v_Dict(self, node, scope):
        done = {}
        for key, value in zip(node.keys, node.values):
            value = self.value(value, scope)
            if key is None:
                done.update(value if isinstance(value, dict) else {})
                continue
            key = self.value(key, scope)
            done[key if isinstance(key, (str, int, float)) else (ANY + str(len(done)))] = value
        return done

    def v_IfExp(self, node, scope):
        asked = self.truth(self.value(node.test, scope))
        ways_ = [self.value(n, scope) for n in ([node.body, node.orelse] if asked is None else [node.body if asked else node.orelse])]
        return either(ways_)

    def v_Lambda(self, node, scope):
        return Function(node, scope)

    def v_Await(self, node, scope):
        return self.value(node.value, scope)

    def v_YieldFrom(self, node, scope):
        self.returns.append(self.value(node.value, scope))
        return UNSEEN

    def v_Yield(self, node, scope):
        self.returns.append([self.value(node.value, scope)] if node.value else [])
        return UNSEEN

    def v_ListComp(self, node, scope):
        inner, done = Scope(scope), []

        def go(gens):
            if not gens:
                pair = isinstance(node, self.ast.DictComp)
                done.append([self.value(node.key, inner), self.value(node.value, inner)] if pair else self.value(node.elt, inner))
                return
            for item in self.items(self.value(gens[0].iter, inner)):
                self.put(gens[0].target, item, inner)
                if all(self.truth(self.value(t, inner)) is not False for t in gens[0].ifs):
                    go(gens[1:])
        go(node.generators)
        return done

    v_SetComp = v_GeneratorExp = v_ListComp

    def v_DictComp(self, node, scope):
        return {k if isinstance(k, (str, int)) else ANY: v for k, v in self.v_ListComp(node, scope)}

    def v_BoolOp(self, node, scope):
        kinds, is_or = [], isinstance(node.op, self.ast.Or)
        for one in node.values:
            value = self.value(one, scope)
            truth = self.truth(value)
            if truth is is_or:
                kinds.append(value)
                break
            if truth is None or one is node.values[-1]:
                kinds.append(value)
        return either(kinds)

    def v_UnaryOp(self, node, scope):
        value = self.value(node.operand, scope)
        if isinstance(node.op, self.ast.Not):
            truth = self.truth(value)
            return UNSEEN if truth is None else not truth
        return -value if isinstance(node.op, self.ast.USub) and isinstance(value, int) else UNSEEN

    def v_Compare(self, node, scope):
        left, result = self.value(node.left, scope), True
        for op, right in zip(node.ops, node.comparators):
            right = self.value(right, scope)
            one = self.over(self.compare, type(op).__name__, left, right)
            if one is False:
                return False
            result, left = result if one is True else UNSEEN, right
        return result

    def compare(self, op, a, b):
        def sure(v):
            return exact(v) if isinstance(v, str) else v is None or isinstance(v, (int, float)) or isinstance(v, (list, tuple)) and all(map(sure, v))
        if isinstance(b, dict):
            b = list(b)
        if op in ("In", "NotIn") and isinstance(b, (list, tuple)) and isinstance(a, str) and exact(a) and a in [w for w in b if isinstance(w, str)]:
            return op == "In"
        if not (sure(a) and sure(b)):
            return UNSEEN
        try:
            return {"Eq": lambda: a == b, "NotEq": lambda: a != b, "In": lambda: a in b, "NotIn": lambda: a not in b, "Is": lambda: a is b,
                    "IsNot": lambda: a is not b, "Lt": lambda: a < b, "Gt": lambda: a > b, "LtE": lambda: a <= b, "GtE": lambda: a >= b}[op]()
        except TypeError:
            return UNSEEN

    def truth(self, value):
        """True, False, or None when it is not known."""
        if isinstance(value, Either):
            all_ = {self.truth(w) for w in value.ways}
            return all_.pop() if len(all_) == 1 else None
        if isinstance(value, PathText) or isinstance(value, (Function, Thing, Dotted)):
            return True
        if isinstance(value, str):
            return True if MARKS.sub("", value) else None if value else False
        return None if value is UNSEEN else bool(value)

    def v_BinOp(self, node, scope):
        return self.over(self.binary, type(node.op).__name__, self.value(node.left, scope), self.value(node.right, scope))

    def binary(self, op, a, b):
        if op == "Div" and (isinstance(a, PathText) or isinstance(b, PathText)):
            return PathText(self.join(a, b))
        if op == "Add":
            if isinstance(a, list) or isinstance(b, list):
                return (a if isinstance(a, list) else [UNSEEN]) + (b if isinstance(b, list) else [UNSEEN])
            if isinstance(a, str) or isinstance(b, str):
                return (text_of(a) + text_of(b))[:LONGEST]
        if op == "Mod" and isinstance(a, str):
            values, form = list(b) if isinstance(b, list) else [b], a
            if self.grows(form.count("%"), values + list(b.values() if isinstance(b, dict) else [])):
                return ANY

            def put_in(m):
                if m.group(3) == "%":
                    return "%"
                value = b.get(m.group(1), UNSEEN) if m.group(1) and isinstance(b, dict) else values.pop(0) if values else UNSEEN
                return self.formed(value, m.group(2).replace("-", "<") + "d") if m.group(2) and m.group(3) == "d" else text_of(value)
            return re.sub(r"%(?:\((\w+)\))?([-#0 +]{0,9}\d{0,9})(?:\.\d{1,9})?([a-zA-Z%])", put_in, form)
        if isinstance(a, int) and isinstance(b, int) and op in ("Add", "Sub", "Mult") and abs(a) + abs(b) < 1 << 40:
            return a + b if op == "Add" else a - b if op == "Sub" else a * b
        return UNSEEN

    def grows(self, times, values):
        """True if a text with that many of these values in it would be too long to go on with."""
        return times * max([len(v) for v in values if isinstance(v, str)] or [1]) > LONGEST

    def join(self, *texts):
        done = ""
        for one in texts:
            one = self.reader.slashes(text_of(one))
            done = one if one.startswith("/") or DRIVE.match(one) or not done else done.rstrip("/") + "/" + one
        return done

    def items(self, value):
        """What a loop over a value goes through."""
        if isinstance(value, Either):
            return [i for w in value.ways for i in self.items(w)]
        if isinstance(value, (list, tuple)):
            return list(value)
        return list(value) if isinstance(value, dict) else [UNSEEN]

    def v_Subscript(self, node, scope):
        ast, owner = self.ast, self.value(node.value, scope)
        if isinstance(node.slice, ast.Slice):
            ends = [self.value(e, scope) if e is not None else None for e in (node.slice.lower, node.slice.upper, node.slice.step)]
            if isinstance(owner, (list, str)) and not isinstance(owner, Dotted) and all(e is None or isinstance(e, int) for e in ends):
                return owner[slice(*ends)] if not isinstance(owner, str) or exact(owner) else ANY
            return owner if isinstance(owner, list) else ANY if isinstance(owner, str) else UNSEEN
        return self.over(self.item, owner, self.value(node.slice, scope))

    def item(self, owner, key):
        if owner == "os.environ" and isinstance(key, str):
            return self.environ(key)
        if isinstance(owner, dict):
            return owner[key] if isinstance(key, (str, int)) and key in owner else either(list(owner.values())) if owner else UNSEEN
        if isinstance(owner, (list, str)) and not isinstance(owner, Dotted) and isinstance(key, int) and -len(owner) <= key < len(owner):
            return owner[key]
        return either(owner) if isinstance(owner, list) and owner else UNSEEN

    def environ(self, name, other=UNSEEN):
        value = self.reader.named(name, None, self.world)
        return value if isinstance(value, str) else other

    def v_Attribute(self, node, scope):
        return self.over(self.attribute, self.value(node.value, scope), node.attr)

    def attribute(self, owner, name):
        if isinstance(owner, Dotted):
            whole = Dotted(owner + "." + name)
            return list(self.argv) if whole == "sys.argv" else slashes(os.sep) if whole in ("os.sep", "os.path.sep") else whole
        if isinstance(owner, Thing):
            return owner.find(name)
        if isinstance(owner, str):  # also what os.scandir gives, whose .path is the path
            if name in ("name", "stem", "suffix"):
                whole = base(self.reader.slashes(owner)).replace(ANY, PART)
                stem, dot, end = whole.rpartition(".")
                stem, dot = (stem, dot) if stem else (whole, "")
                return whole if name == "name" else stem if name == "stem" else dot + end if dot else "" if exact(whole) else UNSEEN
            if name == "parent":
                return PathText(self.parent(owner))
            if name == "parents":
                above = [self.parent(owner)]
                while above[-1] not in ("/", ".", ANY) and len(above) < 40:
                    above.append(self.parent(above[-1]))
                return [PathText(a) for a in above]
            if name == "parts":
                return [p for p in self.reader.slashes(owner).split("/") if p]
            if name == "path":
                return str(owner)
        return UNSEEN

    def parent(self, path):
        head, sign, tail = self.reader.slashes(path).rstrip("/").rpartition("/")
        return ANY if ANY in tail or not tail and ANY in path else head or sign or "."

    # ---- calls

    def v_Call(self, node, scope):
        ast = self.ast
        args = []
        for one in node.args:
            if isinstance(one, ast.Starred):
                args += self.items(self.value(one.value, scope))
            else:
                args.append(self.value(one, scope))
        names = {k.arg: self.value(k.value, scope) for k in node.keywords}
        if None in names:
            more = names.pop(None)
            names.update(more if isinstance(more, dict) else {})
        if isinstance(node.func, ast.Attribute):
            owner = self.value(node.func.value, scope)
            results = []
            for way in ways(owner):
                if isinstance(way, Dotted):
                    results.append(self.by_name(Dotted(way + "." + node.func.attr), args, names, node))
                elif isinstance(way, Thing) and way.find(node.func.attr) is not UNSEEN:
                    results.append(self.enter(way.find(node.func.attr), args, names, way))
                else:
                    results.append(self.method(way, node.func.attr, args, names, node))
            return either(results)
        return either([self.by_name(f, args, names, node) if isinstance(f, Dotted) else self.enter(f, args, names)
                       for f in ways(self.value(node.func, scope))])

    def enter(self, function, args, names, owner=None):
        """Follow a call of a function of this program, or the making of an object of one of its classes."""
        if isinstance(function, Thing):
            made = Thing(function)
            if isinstance(function.find("__init__"), Function):
                self.enter(function.find("__init__"), args, names, made)
            return made
        if not isinstance(function, Function) or self.depth > 8 or function.used > CALLS:
            return UNSEEN
        node, scope, function.used = function.node, Scope(function.scope), function.used + 1
        spec, given = node.args, list(args)
        decorated = [getattr(d, "id", "") for d in getattr(node, "decorator_list", [])]
        if owner is not None and "staticmethod" not in decorated:
            given.insert(0, owner)
        plain = [a.arg for a in spec.posonlyargs + spec.args]
        named = [(a.arg, d) for a, d in zip(spec.kwonlyargs, spec.kw_defaults) if d]
        for name, node_ in list(zip(reversed(plain), reversed(spec.defaults))) + named:
            scope.names[name] = self.value(node_, function.scope)
        for name in plain + [a.arg for a in spec.kwonlyargs]:
            scope.names.setdefault(name, UNSEEN)
        scope.names.update(zip(plain, given))
        if spec.vararg:
            scope.names[spec.vararg.arg] = given[len(plain):]
        if spec.kwarg:
            scope.names[spec.kwarg.arg] = {k: v for k, v in names.items() if k not in scope.names}
        scope.names.update((k, v) for k, v in names.items() if k in scope.names)
        if isinstance(node, self.ast.Lambda):
            return self.value(node.body, scope)
        before, self.returns, self.depth = self.returns, [], self.depth + 1
        try:
            self.body(node.body, scope)
        except Leaves as left:
            if left.how == "return":
                self.returns.append(left.value)
        found, self.returns, self.depth = self.returns, before, self.depth - 1
        if function.gives is None:  # looked up once: does it yield?
            function.gives = any(isinstance(n, (self.ast.Yield, self.ast.YieldFrom)) for n in self.ast.walk(node))
        if function.gives:
            return [i for f in found for i in self.items(f)]
        return either(found) if found else None

    def write(self, target, kind="write", tree=False):
        for way in ways(target):
            if isinstance(way, str) and not isinstance(way, Dotted) and way != ANY:
                self.reader.write(way, self.world, kind, tree)
            elif way is not None and not isinstance(way, int):
                self.blind = True

    def opened(self, target, mode):
        """open(target, mode): a write when the mode says so. Gives an object whose text is what the file holds."""
        for way in ways(mode):
            if way is UNSEEN or isinstance(way, str) and re.search("[wax+]", way) and len(way) < 5:
                self.write(target)
                return Thing()
        held = Thing()
        held.names["text"] = self.held(target)
        return held

    def held(self, target):
        """What a file holds, when it is known which one."""
        return self.reader.content(target, self.world) if isinstance(target, str) and exact(target) else ANY

    def method(self, owner, name, args, names, node):
        """A call owner.name(...) on a value: a path, a text, a list, or something that is not known."""
        first, reader = args[0] if args else UNSEEN, self.reader
        if isinstance(owner, Thing) and name in ("read", "readlines", "readline") and "text" in owner.names:
            text = owner.names["text"]
            return text if name == "read" else [line for line in text.splitlines(True)] if exact(text) else [ANY]
        if name in self.WRITERS and (isinstance(owner, str) or owner is UNSEEN):
            self.write(owner)
            return None
        if name in ("unlink", "rmdir") and (isinstance(owner, str) or owner is UNSEEN):
            self.write(owner, "gone")
            return None
        if name in ("rename", "replace") and len(args) == 1 and (isinstance(owner, str) or owner is UNSEEN):
            self.write(owner, "gone", True)
            self.write(first)
            return first
        if name in ("symlink_to", "hardlink_to", "link_to"):
            self.write(owner)
            return None
        if name == "open" and (isinstance(owner, PathText) or owner is UNSEEN and isinstance(first, str) and re.fullmatch("[rwaxbt+]{1,3}", first)):
            return self.opened(owner, names.get("mode", args[0] if args else "r"))
        if name in ("extractall", "extract"):
            self.write(self.join(names.get("path", args[-1] if args and (name == "extractall" or len(args) > 1) else "."), SOME))
            return None
        if name in self.SAVERS and (isinstance(names.get("path", first), str) or isinstance(first, Either)):
            self.write(names.get("path", first))
            return None
        if isinstance(owner, dict):
            if name == "items":
                return [[k, v] for k, v in owner.items()]
            if name in ("values", "keys"):
                return list(getattr(owner, name)())
            if name in ("get", "pop", "setdefault"):
                return self.over(self.item, owner, first) if isinstance(first, str) and first in owner else args[1] if len(args) > 1 else None
            if name == "update" and isinstance(first, dict):
                owner.update(first)
            return UNSEEN
        if isinstance(owner, list):
            if name in ("append", "add"):
                owner.append(first)
            elif name in ("extend", "update"):
                owner.extend(self.items(first))
            elif name == "insert" and len(args) > 1:
                owner.insert(0, args[1])
            elif name == "copy":
                return list(owner)
            elif name == "pop":
                return either(owner) if owner else UNSEEN
            return UNSEEN
        if not isinstance(owner, str) or isinstance(owner, Dotted):
            return UNSEEN
        if name in ("glob", "rglob", "iterdir"):
            return self.found(owner, "*" if name == "iterdir" else text_of(first), name == "rglob")
        if name in ("read_text", "read_bytes"):
            return self.held(owner)
        if name == "joinpath":
            return PathText(self.join(owner, *args))
        if name in ("with_suffix", "with_name", "with_stem"):
            head, sign, tail = reader.slashes(owner).rpartition("/")
            stem, dot, end = tail.rpartition(".")
            stem, end = (stem, dot + end) if stem else (tail, "")
            new = text_of(first)
            return PathText(head + sign + {"with_suffix": stem + new, "with_name": new, "with_stem": new + end}[name])
        if name in ("resolve", "absolute", "expanduser"):
            return PathText(self.absolute(owner))
        if name in ("as_posix", "__str__", "decode", "encode"):
            return str(owner)
        if name == "relative_to" and isinstance(first, str):
            whole, top = norm(self.absolute(owner)), norm(self.absolute(first))
            return PathText(whole[len(top):].strip("/") or ".") if whole.startswith(top) else UNSEEN
        if name in ("is_file", "is_dir"):
            path = self.absolute(owner)
            folder = os.path.isdir(path) if exact(path) and os.path.exists(path) else None
            return UNSEEN if folder is None else folder == (name == "is_dir")
        if name == "join":
            given = [text_of(i) for i in self.items(first)] if isinstance(first, (list, tuple)) else [ANY]
            return owner.join(given) if not self.grows(len(given), given + [owner]) else ANY
        if name == "format":
            values = list(args)
            if self.grows(owner.count("{"), values + list(names.values())):
                return ANY

            def put_in(m):
                key = m.group(1)
                value = (names[key] if key in names else args[int(key)] if re.fullmatch("[0-9]{1,3}", key) and int(key) < len(args)
                         else values.pop(0) if not key and values else UNSEEN)
                return self.formed(value, m.group(2)[1:]) if m.group(2) else text_of(value)
            return re.sub(r"\{(\w*)([^{}\w][^{}]*)?\}", put_in, owner)
        if name in self.PURE and not names:
            if any(isinstance(a, int) and abs(a) > LONGEST for a in args):
                return ANY
            if name in ("replace", "expandtabs") and self.grows(len(owner), args[1:] or args):
                return ANY
            if exact(owner) and all(isinstance(a, (str, int)) and exact(text_of(a)) for a in args):
                try:
                    done = getattr(str(owner), name)(*(str(a) if isinstance(a, str) else a for a in args))
                    return list(done) if isinstance(done, tuple) else done if not isinstance(done, str) or len(done) <= LONGEST else ANY
                except (TypeError, ValueError):
                    return UNSEEN
            if name in ("startswith", "endswith") and isinstance(first, str) and exact(first):
                end = owner[-len(first):] if name == "endswith" else owner[:len(first)]
                return UNSEEN if not exact(end) else end == first
            return owner if name in ("strip", "lstrip", "rstrip") else ANY if name in ("replace", "lower", "upper") else UNSEEN
        return UNSEEN

    def absolute(self, path):
        path = os.path.expanduser(path) if path[:1] == "~" else path
        return self.reader.place(path, self.world)

    def found(self, top, pattern_, deep):
        """What Path.glob, rglob and glob.glob give."""
        whole, top = self.absolute(top), top if top != "." else ""
        lead = top.rstrip("/") + "/" if top else ""
        deep = deep or "**" in pattern_
        name = pattern_.rpartition("/")[2]
        if not exact(whole) or not exact(pattern_) or not os.path.isdir(whole) or "/" in pattern_.replace("**/", ""):
            signs = pattern_.replace("**", DEEP).replace("*", STAR).replace("?", ONE)
            return [PathText(lead + (DEEP + "/" if deep and DEEP not in signs else "") + signs)]
        done = []
        for entry in self.reader.walk(whole, lambda *_: deep):
            if entry is None:
                return done + [PathText(lead + SOME)]
            if fitting(entry[1], name):
                done.append(PathText(lead + entry[0]))
        return done

    def by_name(self, name, args, names, node):
        """A call of something that belongs to a module, or of one of Python's own functions."""
        reader, world = self.reader, self.world
        first, second = (list(args) + [UNSEEN, UNSEEN])[:2]
        last_ = name.rpartition(".")[2]
        head = name.partition(".")[0]
        if name in ("builtins.open", "io.open", "codecs.open", "gzip.open", "bz2.open", "lzma.open", "zipfile.ZipFile", "tarfile.open"):
            return self.over(self.opened, names.get("file", first), names.get("mode", second if len(args) > 1 else "r"))
        if name == "os.open":
            if node is None or re.search("O_(?:WRONLY|RDWR|CREAT|APPEND|TRUNC)", self.ast.unparse(node)):
                self.write(first)
            return UNSEEN
        if head in ("os", "shutil", "nt", "posix"):
            if last_ in ("remove", "unlink", "rmdir", "removedirs", "rmtree"):
                self.write(first, "gone", last_ == "rmtree")
                return None
            if last_ in ("rename", "renames", "replace", "move"):
                self.write(first, "gone", True)
                self.over(lambda a, b: self.copied(a, b, last_ == "move", True), first, second)
                return second
            if last_ in ("copy", "copy2", "copyfile", "copytree"):
                to = names.get("dst", second)
                self.over(lambda a, b: self.copied(a, b, last_ in ("copy", "copy2"), last_ == "copytree"), names.get("src", first), to)
                return to
            if last_ in ("symlink", "link"):
                self.write(second)
                return None
            if last_ == "truncate":
                self.write(first)
                return None
            if last_ == "unpack_archive":
                self.write(self.join(names.get("extract_dir", second if len(args) > 1 else "."), SOME))
                return None
            if name == "os.chdir":
                world.cwd = norm(self.absolute(text_of(first))) if isinstance(first, str) else ANY
                return None
            if name in ("os.getcwd", "os.getcwdb"):
                return world.cwd
            if name in ("os.getenv", "os.environ.get"):
                return self.environ(first, second if len(args) > 1 else None) if isinstance(first, str) else UNSEEN
            if name in ("os.system", "os.popen"):
                self.shell(first)
                return UNSEEN
            if re.match("exec|spawn|posix_spawn", last_):
                given = [a for a in args if isinstance(a, (str, list))]
                listed = next((a for a in given if isinstance(a, list)), given[1:])
                self.command(listed, None)
                return UNSEEN
            if name == "os.walk":
                return self.walked(first)
            if name in ("os.listdir", "os.scandir"):
                found = self.found(text_of(first) if args else ".", "*", False)
                return found if name == "os.scandir" else [base(f) for f in found]
            if name.startswith("os.path."):
                return self.over(lambda *a: self.path(last_, a), *args)
            return UNSEEN
        if head == "subprocess":
            if last_ in ("run", "call", "check_call", "check_output", "Popen", "getoutput", "getstatusoutput"):
                given = names.get("args", first)
                cwd = names.get("cwd")
                inner = world.cwd
                world.cwd = norm(self.absolute(text_of(cwd))) if isinstance(cwd, str) else inner if cwd is None or "cwd" not in names else ANY
                stdin = names.get("input")
                for way in ways(given):
                    if isinstance(way, list):
                        self.command(way, stdin if isinstance(stdin, str) else None)
                    elif isinstance(way, str) and (self.truth(names.get("shell", False)) is not False or last_[:3] == "get"):
                        self.shell(way)
                    elif isinstance(way, str):
                        self.command([way], None)
                world.cwd = inner
            return UNSEEN
        if head == "pathlib" or name in ("Path", "PurePath"):
            if last_ == "cwd":
                return PathText(world.cwd)
            if last_ == "home":
                return PathText(reader.home(world))
            return self.over(lambda *a: PathText(self.join(*a) or "."), *args) if args else PathText(".")
        if head == "glob" and last_ in ("glob", "iglob") and isinstance(first, str):
            folder, _, pattern_ = reader.slashes(first).rpartition("/")
            m = re.match(r"([^*?\[]*)/(.*)", first)
            folder, pattern_ = (m.group(1) or "/", m.group(2)) if m else (".", first)
            return [str(f) for f in self.found(folder, pattern_, False)]
        if head == "tempfile":
            if last_ in ("mkstemp", "NamedTemporaryFile", "TemporaryFile", "mktemp"):
                made = Thing()
                made.names["name"] = temp() + "/" + PART
                return [UNSEEN, temp() + "/" + PART] if last_ == "mkstemp" else made if last_ != "mktemp" else temp() + "/" + PART
            return temp() + ("" if last_ == "gettempdir" else "/" + PART)
        if head == "fileinput" and self.truth(names.get("inplace", False)):
            for one in self.items(names.get("files", first)) if not isinstance(names.get("files", first), str) else [names.get("files", first)]:
                self.write(one)
            return [UNSEEN]
        if name in ("runpy.run_path", "runpy.run_module"):
            tool = reader.tool(text_of(first) if last_ == "run_path" else text_of(first).replace(".", "/") + ".py", world)
            if tool:
                reader.start(tool, [arg(text_of(first))] + [arg(text_of(a)) for a in self.argv[1:]], world, reader.inside)
            return UNSEEN
        if head in ("urllib", "requests", "httpx", "http"):
            reader.api("\n".join(text_of(a) for a in list(args) + list(names.values())))
            if last_ == "urlretrieve":
                self.write(second)
            return UNSEEN
        if last_ in self.SAVERS and isinstance(names.get("path", first), str) and head not in ("json", "builtins"):
            self.write(names.get("path", first))
            return UNSEEN
        if last_ in ("main", "emit") and head in self.modules():
            self.studio(head, last_, args, names)
            return UNSEEN
        return self.own(last_, args, names) if head == "builtins" else UNSEEN

    def modules(self):
        """The names of the studio's tools, when this program can load them."""
        if "tools" not in self.text and not self.world.cwd.endswith("/tools"):
            return ()
        try:
            return [n[:-3] for n in os.listdir(os.path.join(HOME, "tools")) if n.endswith(".py")]
        except OSError:
            return ()

    def studio(self, tool, call, args, names):
        """One of the studio's tools is used from inside: nobody can put --as there."""
        if call == "emit":
            given = ["emit", "--type", text_of(names.get("type", args[0] if args else UNSEEN))]
            tool = "studio_events"
        else:
            given = [text_of(a) for a in self.items(args[0])] if args and isinstance(args[0], list) else [ANY]
        self.reader.start(tool, [arg(tool)] + [arg(g) for g in given], self.world, self.reader.inside)

    def own(self, name, args, names):
        first = args[0] if args else UNSEEN
        if name in ("sorted", "list", "set", "tuple", "reversed", "iter"):
            return self.items(first) if args and not isinstance(first, str) else [] if not args else [ANY]
        if name == "filter" and len(args) > 1:
            return self.items(args[1])
        if name == "map" and len(args) > 1:
            return [self.enter(first, [i], {}) if isinstance(first, Function) else self.by_name(first, [i], {}, None) if isinstance(first, Dotted)
                    and first not in ("builtins.open",) else UNSEEN for i in self.items(args[1])]
        if name == "enumerate":
            return [[UNSEEN, i] for i in self.items(first)]
        if name == "zip":
            return [list(row) for row in zip(*(self.items(a) for a in args))]
        if name == "range":
            return [PART]
        if name == "next":
            return either(self.items(first)) if self.items(first) else UNSEEN
        if name in ("str", "repr", "int"):
            return self.over(lambda a: text_of(a) if name == "str" else UNSEEN, first) if args else ""
        if name == "len":
            return len(first) if isinstance(first, (list, dict)) else UNSEEN
        if name == "__import__":
            return Dotted(first) if isinstance(first, str) else UNSEEN
        if name == "dict":
            return dict(first if isinstance(first, dict) else {}, **names)
        if name in ("exec", "eval") and isinstance(first, str) and MARKS.sub("", first):
            for tool in [t for t in self.modules() if "/%s.py" % t in self.text or '"%s.py"' % t in self.text]:
                self.reader.start(tool, [arg(tool)] + [arg(text_of(a)) for a in self.argv[1:]], self.world, self.reader.inside)
                return UNSEEN
            self.reader.python(first, self.argv, self.world, self.reader.inside)
        return UNSEEN

    def path(self, name, args):
        """os.path.name(...)"""
        texts = [text_of(a) for a in args]
        if not texts:
            return UNSEEN
        if name == "join":
            return self.join(*texts)
        if name in ("abspath", "realpath"):
            return norm(self.absolute(texts[0]))
        if name == "expanduser":
            return self.absolute(texts[0]) if texts[0][:1] == "~" else texts[0]
        if name == "normpath":
            return norm(texts[0])
        if name == "dirname":
            head = self.parent(texts[0])
            return "" if head == "." else head
        if name == "basename":
            return base(self.reader.slashes(texts[0])).replace(ANY, PART)
        if name in ("splitext", "split"):
            head, sign, tail = texts[0].rpartition("." if name == "splitext" else "/")
            return ([head, sign + tail] if head and "/" not in tail else [texts[0], ""]) if name == "splitext" else [head, tail]
        if name in ("isdir", "isfile"):
            return self.method(PathText(texts[0]), "is_dir" if name == "isdir" else "is_file", [], {}, None)
        return ANY if name in ("relpath", "commonpath") else UNSEEN

    def walked(self, top):
        """What os.walk gives: for each folder its path, the folders and the files in it."""
        if not isinstance(top, str):
            return [[UNSEEN, [], [UNSEEN]]]
        whole, rows = self.absolute(top), {"": ([], [])}
        if not exact(whole) or not os.path.isdir(whole):
            return [[top.rstrip("/") + "/" + DEEP, [], [STAR]]]
        for entry in self.reader.walk(whole):
            if entry is None:
                return [[top.rstrip("/") + "/" + (k or "."), d, f] for k, (d, f) in rows.items()] + [[top.rstrip("/") + "/" + SOME, [], [STAR]]]
            rows.setdefault(entry[0].rpartition("/")[0], ([], []))[0 if entry[3] else 1].append(entry[1])
            if entry[3]:
                rows.setdefault(entry[0], ([], []))
        return [[top + ("/" + k if k else ""), d, f] for k, (d, f) in rows.items()]

    def copied(self, source, to, into, tree):
        if isinstance(source, str) and isinstance(to, str) and ANY not in (source, to):
            if into and (self.reader.folder(to, self.world) or not exact(to)):
                to = self.join(to, base(self.reader.slashes(source)))
            self.reader.write(to, self.world, "write", tree, self.absolute(source) if tree else None)
        else:
            self.write(to)

    def shell(self, text):
        for way in ways(text):
            if isinstance(way, str):
                self.reader.bash(way, [self.world.copy(out="")], None, "a Python program")

    def command(self, words, stdin):
        """A list of words that is started as a program."""
        words = [arg(text_of(w)) for w in words]
        if words:
            words[0] = arg(words[0]) if words[0] != "sys.executable" else arg("python")
            for i, w in enumerate(words):
                if w == ANY and i == 0:
                    words[0] = arg("python" if "sys.executable" in self.text else ANY)
            self.reader.process(words, self.world, stdin)


# ---------------------------------------------------------------- PowerShell

_PS_BLANK = re.compile(r"(?:[ \t\r\f\v\u00a0]|`\r?\n|<#.*?#>)+", re.S)
_PS_WORD = re.compile(r"[^\s;|&(){},'\"`$@#<>]+")
_PS_KEYWORD = re.compile(
    r"(?i)(if|foreach|for|while|do|switch|function|filter|try|param|return|exit|throw|break|continue|begin|process|end|clean|dynamicparam|class|"
    r"enum|using|trap|data)(?=[\s({;}]|$)")
_PS_TYPE = r"\[[\w., `]*\]"  # [int], and below [string[]] and [Dictionary[string, List[int]]]
for _ in range(2):
    _PS_TYPE = r"\[[\w., `]*(?:%s[\w., `]*)*\]" % _PS_TYPE
_PS_ASSIGN = re.compile(
    r"(?:" + _PS_TYPE + r"\s*)*\$(?:\{([^}\n]{1,300})\}|((?:\w+:)?\w+))((?:\.\w+|\[[^\]\n]*\])*)\s*(=(?!=)|\+=|-=|\*=|/=|%=|\?\?=)\s*")
_PS_COUNT = re.compile(r"(?:\+\+|--)?\$(?:\{([^}\n]{1,300})\}|((?:\w+:)?\w+))(?:\+\+|--)?(?=\s*(?:[;)}\n]|$))")
_PS_NAME = re.compile(r"\$(?:\{([^}\n]{1,300})\}|((?:\w+:(?!:))?\w+|[?$^]))")
_PS_TURN = re.compile(r"([*1-6])?(>>?)(&[12])?")
_PS_OPERATOR = re.compile(r"-[A-Za-z]+(?![\w-])|\.\.|\?\?|\*(?![=>])|[/%+-](?!=)|\?|:|=")
_PS_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "a": "\a", "b": "\b", "f": "\f", "v": "\v", "e": "\x1b"}


class Power(Bash):
    """Reads PowerShell's grammar into the same nodes as Bash's.

    A value is a text here, and a list one line for each of its values. Parts of its own: ("m", parts, name, arguments) for
    value.name and value.name(...), ("b", commands) for { ... }, ("l", words) for a, b, ("u", words) for a value that is
    worked out from others.
    """

    def blanks(self):
        while self.i < self.n:
            m = _PS_BLANK.match(self.text, self.i, self.n)
            if m:
                self.i = m.end()
            elif self.text[self.i] == "#":
                self.i = _COMMENT.match(self.text, self.i, self.n).end()
            else:
                return

    def lines(self):
        self.blanks()
        while self.i < self.n and self.text[self.i] in "\n;":
            self.i += 1
            self.blanks()

    def commands(self, done=None):
        done = [] if done is None else done
        while True:
            self.lines()
            if self.i >= self.n or self.text[self.i] in ")}":
                return ("list", done)
            self.clock.tick()
            done.append(self.statement())
            self.blanks()
            if self.i < self.n and self.text[self.i] not in "\n;)}" and done[-1][0] not in ("if", "for", "loop", "func", "list", "case"):
                raise Unreadable("%r stands where a command should end" % self.text[self.i:self.i + 12])

    def sign(self, sign):
        self.lines()
        if not self.ahead(sign):
            raise Unreadable("%r is missing" % sign)
        self.i += len(sign)

    def block(self):
        """{ commands }"""
        self.deeper(1)
        self.sign("{")
        node = self.commands()
        self.sign("}")
        self.deeper(-1)
        return node

    def round(self):
        """( commands )"""
        self.deeper(1)
        self.sign("(")
        node = self.commands()
        self.sign(")")
        self.deeper(-1)
        return node

    def follows(self, word):
        """Pass over a word if it comes next, also behind line ends."""
        at = self.i
        self.lines()
        m = self.at(r"(?i)%s\b" % word)
        self.i = m.end() if m else at
        return bool(m)

    def statement(self):
        m = self.at(r"\[[\w.]+\(")
        while m:  # [CmdletBinding()] and the like
            self.i = self.closing(m.end() - 1)
            self.sign("]")
            self.lines()
            m = self.at(r"\[[\w.]+\(")
        if self.ahead(":") and self.at(r":\w+\s+(?=(?i:foreach|for|while|do|switch)\b)"):
            self.i = self.at(r":\w+\s+").end()
        m = _PS_KEYWORD.match(self.text, self.i, self.n)
        if not m:
            return self.chain()
        word, self.i = m.group(1).lower(), m.end()
        if word == "if":
            found, other = [(self.round(), self.block())], None
            while self.follows("elseif"):
                found.append((self.round(), self.block()))
            if self.follows("else"):
                other = self.block()
            return ("if", found, other)
        if word == "foreach":
            self.blanks()
            if self.at("(?i)-parallel"):
                self.i += 9
            self.sign("(")
            self.blanks()
            m = _PS_NAME.match(self.text, self.i, self.n)
            if not m:
                raise Unreadable("the name behind 'foreach' is missing")
            self.i = m.end()
            if not self.follows("in"):
                raise Unreadable("'in' is missing")
            start = self.i
            node = self.commands()
            self.sign(")")
            return ("for", self.named(m), [Word([("c", node, False)], start, self.i)], self.block())
        if word in ("for", "while"):
            asked = self.round()
            return ("loop", asked, self.block())
        if word == "do":
            body = self.block()
            if not self.follows("while") and not self.follows("until"):
                raise Unreadable("'while' is missing")
            return ("list", [body, ("loop", self.round(), body)])
        if word == "switch":
            return self.switch()
        if word in ("function", "filter"):
            self.blanks()
            m = self.at(r"[\w:.-]+")
            if not m:
                raise Unreadable("a name is missing")
            self.i = m.end()
            self.blanks()
            given = self.params() if self.ahead("(") else []
            return ("func", m.group().lower(), ("list", given + [self.block()]))
        if word == "try":
            found = [self.block()]
            while self.follows("catch"):
                self.blanks()
                m = self.at(r"(?:\[[^\]]*\][\s,]*)+")
                self.i = m.end() if m else self.i
                found.append(("if", [(("list", []), self.block())], None))
            if self.follows("finally"):
                found.append(self.block())
            return ("list", found)
        if word in ("begin", "process", "end", "clean", "dynamicparam", "trap", "data"):
            self.blanks()
            m = self.at(r"(?:\[[^\]]*\]|\w+)\s*(?=\{)")
            self.i = m.end() if m else self.i
            return ("list", [("sub", self.block()) if word == "trap" else self.block()])
        if word in ("class", "enum"):
            self.i = max(self.text.find("{", self.i, self.n), self.i)
            self.closing(self.i, "{}")
            self.i = self.closing(self.i, "{}")
            return ("list", [])
        if word == "using":
            self.i = self.at(r"[^\n;]*").end()
            return ("list", [])
        if word == "param":
            self.blanks()
            return ("list", self.params())
        self.blanks()
        found = [] if self.i >= self.n or self.text[self.i] in "\n;)}" else [self.chain()]
        if word == "throw":  # a catch may go on from here
            return ("list", found)
        return ("list", found + [("simple", [], [Word([("t", word, False)], m.start(), m.end())], [])])

    def params(self):
        """What stands in the brackets behind a function's name or behind param: (name, its value when nobody gives one, whether it is a switch)."""
        end, found = self.closing(self.i), []
        self.i += 1
        while True:
            self.lines()
            if self.i >= end - 1:
                self.i = end
                return [("params", found)]
            m, attribute = self.at(r"(?i)(\[switch\]\s*)?\$(\w+)\s*(=)?"), self.at(r"\[[\w.]+\(")
            if m:
                self.i = start = m.end()
                found.append((m.group(2).lower(), Word(self.expression(False), start, self.i) if m.group(3) else None, bool(m.group(1))))
            else:
                self.i = self.closing(attribute.end() - 1) if attribute else self.i + 1

    def switch(self):
        self.blanks()
        while self.at(r"-\w+"):
            self.i = self.at(r"-\w+").end()
            self.blanks()
        what = Word([("c", self.round(), False)], self.i, self.i) if self.ahead("(") else self.argument()
        self.sign("{")
        found = []
        while True:
            self.lines()
            if self.ahead("}"):
                self.i += 1
                return ("case", what, found)
            pattern_ = Word(self.unit(), self.i, self.i) if self.ahead("{") else self.argument()
            found.append(([pattern_], self.block()))

    def closing(self, i, pair="()"):
        """Where the bracket ends that opens at i; what stands in quotes does not count."""
        level = 0
        for m in re.compile(r"'[^']*'|\"(?:[^\"`]|`.)*\"|#[^\n]*|[(){}]", re.S).finditer(self.text, i, self.n):
            if m.group() in pair:
                level += 1 if m.group() == pair[0] else -1
                if level == 0:
                    return m.end()
        raise Unreadable("%r is missing" % pair[1])

    # ---- pipelines

    def pipeline(self):
        self.lines()
        m = _PS_ASSIGN.match(self.text, self.i, self.n)
        if m:
            self.i = m.end()
            start, value = self.i, self.statement()
            index = m.group(3) or None
            name = self.named(m)
            word, sign = Word([("c", value, True)], start, self.i), m.group(4)
            if sign in ("-=", "*=", "/=", "%="):
                word = Word([("n", word.parts, True)], start, self.i)
            return ("simple", [(name, None, "+=" if sign == "+=" else "=", word)] if not index else [("_member", None, "=", word)], [], [])
        m = _PS_COUNT.match(self.text, self.i, self.n)
        if m and m.group()[-2:] in ("++", "--") or m and m.group()[:1] in "+-":  # $i++
            self.i = m.end()
            return ("simple", [(self.named(m), None, "=", Word([("t", PART, True)], m.start(), m.end()))], [], [])
        nodes = [self.command()]
        while True:
            self.blanks()
            at = self.i
            if self.ahead("\n") and self.at(r"\s*\|(?!\|)"):
                self.lines()
            if not self.ahead("|") or self.ahead("||"):
                self.i = at
                break
            self.i += 1
            self.lines()
            nodes.append(self.command())
        if self.ahead("&") and not self.ahead("&&"):
            self.i += 1
            return ("back", ("pipe", nodes))
        return ("pipe", nodes) if len(nodes) > 1 else nodes[0]

    def command(self):
        self.deeper(1)
        self.clock.tick()
        self.blanks()
        if self.i >= self.n:
            raise Unreadable("a command is missing")
        node = None
        if self.at(r"(?:&(?!&)|\.(?=[\s\"'$({]))\s*[^\s&;|)}]"):
            self.i += 1
            self.blanks()
        elif self.text[self.i] in "$\"'([@{+-!,0123456789" and not self.at(r"\d+[A-Za-z_]\w*\b"):
            start = self.i
            node = ("say", [Word(self.expression(), start, self.i)])
        node = node or self.simple()
        turns = self.turns() if node[0] != "simple" else []
        self.deeper(-1)
        return ("with", node, turns) if turns else node

    def turns(self):
        found = []
        while True:
            self.blanks()
            m = _PS_TURN.match(self.text, self.i, self.n)
            if not m:
                return found
            self.i = m.end()
            if m.group(3):
                found.append([">&", Word([("t", m.group(3)[1:], True)], m.start(), m.end()), m.group(1)])
                continue
            self.blanks()
            word = self.argument()
            if self.text[word.start:word.end].lower() == "$null":
                word = Word([("t", "/dev/null", True)], word.start, word.end)
            found.append([("&>" if m.group(1) == "*" else m.group(2)), word, None if m.group(1) == "*" else m.group(1)])

    def simple(self):
        words, turns = [], []
        while True:
            self.blanks()
            if self.i >= self.n or self.text[self.i] in "\n;|&)}":
                break
            if self.at(r"[*1-6]?>"):
                turns += self.turns()
                continue
            if self.ahead("--%"):
                m = self.at(r"--%([^\n|]*)")
                for one in re.finditer(r"\"([^\"]*)\"|\S+", m.group(1)):
                    at = m.start(1)
                    words.append(Word([("t", one.group(1) or one.group(), True)], at + one.start(), at + one.end()))
                self.i = m.end()
                continue
            words.append(self.argument())
        if not words:
            raise Unreadable("%r stands where a command should" % self.text[self.i:self.i + 12])
        return ("simple", [], words, turns)

    def argument(self):
        """One argument of a command; a, b is one that holds two."""
        start, found = self.i, [self.one()]
        while True:
            at = self.i
            self.blanks()
            if not self.ahead(","):
                self.i = at
                break
            self.i += 1
            self.lines()
            found.append(self.one())
        return found[0] if len(found) == 1 else Word([("l", found)], start, self.i)

    def one(self):
        start, parts = self.i, []
        while self.i < self.n:
            c = self.text[self.i]
            m = _PS_WORD.match(self.text, self.i, self.n)
            if m:
                parts.append(("t", m.group(), False))
                self.i = m.end()
            elif c in "'\"":
                parts += self.string()
                if len(parts) == 1 and self.at(r"\.\w+\("):
                    parts = self.behind(parts)
            elif c == "`" and self.i + 1 < self.n:
                parts.append(("t", _PS_ESCAPES.get(self.text[self.i + 1], self.text[self.i + 1]), True))
                self.i += 2
            elif c == "$" or not parts and (c in "({" or c == "@" and self.at(r"@[({\"'\w]")):
                parts += self.behind(self.unit()) if not parts else self.unit()
                if c in "({@":
                    break
            elif c in "@#$<>" or c == "`":
                parts.append(("t", c, False))
                self.i += 1
            else:
                break
        if self.i == start:
            raise Unreadable("%r stands where a word should" % self.text[self.i:self.i + 12])
        return Word(parts, start, self.i)

    # ---- expressions

    def expression(self, lists=True):
        """The parts of a value: + puts texts behind each other, a comma makes a list, everything else is worked out by nobody."""
        found, parts = [], self.behind(self.unary())
        while True:
            self.blanks()
            if lists and self.ahead(","):
                self.i += 1
                self.lines()
                found.append(Word(parts, self.i, self.i))
                parts = self.behind(self.unary())
                continue
            m = _PS_OPERATOR.match(self.text, self.i, self.n)
            if not m or self.at(r"\+\+|--"):
                self.i += 2 if m else 0
                break
            self.i = m.end()
            self.lines()
            if self.i >= self.n or self.text[self.i] in ")};|":
                break
            other = self.behind(self.unary())
            both = [("u", [Word(parts, 0, 0), Word(other, 0, 0)])]
            parts = parts + other if m.group() == "+" else [("t", PART, True)] if m.group() == ".." else both
        return [("l", found + [Word(parts, self.i, self.i)])] if found else parts

    def unary(self):
        self.blanks()
        m = self.at(r"(?i)-(?:not|bnot|join|split|csplit|isplit)\b|!|\+\+|--|[+,-](?=[\s$(\"'\d])")
        if m:
            self.i = m.end()
            return [("u", [Word(self.behind(self.unary()), 0, 0)])]
        return self.unit()

    def unit(self):
        """A text, a variable, (...), @(...), { ... }, [Type]... or a number."""
        self.blanks()
        text, i = self.text, self.i
        if i >= self.n:
            raise Unreadable("a value is missing")
        c = text[i]
        if c in "'\"" or c == "@" and text[i + 1:i + 2] in ("'", '"'):
            return self.string()
        if text.startswith("$(", i) or text.startswith("@(", i):
            self.i += 1
            return [("c", self.round(), True)]
        if c == "(":
            return [("c", self.round(), True)]
        if c == "{":
            node = self.block()
            return [("b", node, text[i + 1:self.i - 1])]
        if text.startswith("@{", i):
            return self.table()
        if c == "@":
            self.i = self.at(r"@\w*").end()
            return [("t", ANY, True)]
        if c == "$":
            m = _PS_NAME.match(text, i, self.n)
            self.i = m.end() if m else i + 1
            return [self.variable(m)] if m else [("t", "$", True)]
        if c == "[":
            m = self.at(r"\[([\w.]+)(?:\[[\w.,\s\[\]]*\])?\]")
            if not m:
                raise Unreadable("%r cannot be read" % text[i:i + 12])
            self.i = m.end()
            call = self.at(r"::(\w+)")
            if not call:
                self.blanks()
                alone = self.i >= self.n or self.text[self.i] in ")]};,|&\n" or self.at(r"-(?:and|or|eq|ne)\b")
                return [("t", m.group(1), True)] if alone else self.behind(self.unary())  # a type itself, or a cast
            self.i = call.end()
            name = "[%s]::%s" % (re.sub(r"\Asystem\.", "", m.group(1).lower()), call.group(1).lower())
            words = [Word([("t", name, True)], i, self.i)] + (self.given() if self.ahead("(") else [])
            return [("c", ("simple", [], words, []), True)]
        m = self.at(r"(?i)\d\w*(?:\.\d\w*)?|\.\d+")
        if m:
            self.i = m.end()
            return [("t", m.group(), True)]
        m = _PS_WORD.match(text, i, self.n)
        if not m:
            raise Unreadable("%r stands where a value should" % text[i:i + 12])
        self.i = m.end()
        return [("t", m.group(), True)]

    def given(self):
        """The arguments in the brackets of a call."""
        self.sign("(")
        found = []
        while True:
            self.lines()
            if self.ahead(")"):
                self.i += 1
                return found
            if found:
                self.sign(",")
                self.lines()
            start, parts = self.i, self.expression()
            words = parts[0][1] if len(parts) == 1 and parts[0][0] == "l" else [Word(parts, start, self.i)]
            found += words

    def behind(self, parts):
        """.name, .name(...), [index] and ::name behind a value."""
        while True:
            m = self.at(r"(?:\?)?\.(\w+)|::(\w+)")
            if m:
                self.i = m.end()
                parts = [("m", parts, (m.group(1) or m.group(2)).lower(), self.given() if self.ahead("(") else None)]
            elif self.ahead("[") and parts and parts[-1][0] != "t":
                self.i += 1
                index = self.expression()
                self.sign("]")
                parts = [("m", parts, "[]", [Word(index, 0, 0)])]
            else:
                return parts

    def table(self):
        """@{ name = value; ... }: read for the commands in it."""
        self.i += 1
        self.sign("{")
        words = []
        while True:
            self.lines()
            if self.ahead("}"):
                self.i += 1
                return [("u", words)]
            self.unit()
            self.blanks()
            self.sign("=")
            self.lines()
            words.append(Word([("c", self.statement(), True)], self.i, self.i))

    def named(self, m):
        """The variable that a match names. The environment's keep their letters, all others are small."""
        name = m.group(1) or m.group(2)
        space, sign, rest = name.rpartition(":")
        if space.lower() == "env":
            return rest
        return {"home": "HOME", "pwd": "PWD", "psitem": "_"}.get(rest.lower(), rest.lower())

    def variable(self, m):
        name = self.named(m)
        if name in ("null", "true", "false"):
            return ("t", {"null": "", "true": "True"}.get(name, "False"), True)
        return ("v", name if name != "args" else "@", None, None, None, True)

    def string(self):
        """'...', "...", and the here-strings @'...'@ and @"..."@."""
        text, i, n = self.text, self.i, self.n
        if text[i] == "@":
            sign = text[i + 1]
            m = re.compile(r"@%s[ \t\r]*\n(.*?)(?:\r?\n|(?<=\n))%s@" % (sign, sign), re.S).match(text, i, n)
            if not m:
                raise Unreadable("a here-string has no end")
            self.i = m.end()
            return [("t", m.group(1), True)] if sign == "'" else self.filled(m.start(1), m.end(1), False)
        if text[i] == "'":
            m = re.compile(r"'((?:[^']|'')*)'").match(text, i, n)
            if not m:
                raise Unreadable("a ' has no end")
            self.i = m.end()
            return [("t", m.group(1).replace("''", "'"), True)]
        self.i += 1
        return self.filled(self.i, n, True)

    def filled(self, start, end, closes):
        """The parts of a text in double quotes, up to the closing one, or up to end."""
        parts, i, text = [], start, self.text
        while i < end:
            m = re.compile(r"[^\"`$]+").match(text, i, end)
            if m:
                parts.append(("t", m.group(), True))
                i = m.end()
            elif text[i] == '"':
                if closes and text[i + 1:i + 2] != '"':
                    self.i = i + 1
                    return parts or [("t", "", True)]
                parts.append(("t", '"', True))
                i += 2 if closes else 1
            elif text[i] == "`":
                parts.append(("t", _PS_ESCAPES.get(text[i + 1:i + 2], text[i + 1:i + 2]), True))
                i += 2
            elif text.startswith("$(", i):
                back, self.i = self.i, i + 1
                parts.append(("c", self.round(), True))
                i, self.i = self.i, back
            else:
                m = _PS_NAME.match(text, i, end)
                parts.append(self.variable(m) if m else ("t", "$", True))
                i = m.end() if m else i + 1
        if closes:
            raise Unreadable('a " has no end')
        return parts


# Cmdlets that matter here: which parameters their free arguments fill, in this order.
CMDLETS = {
    "set-content": ("path", "value"), "add-content": ("path", "value"), "clear-content": ("path",), "out-file": ("filepath", "encoding"),
    "tee-object": ("filepath",), "new-item": ("path",), "copy-item": ("path", "destination"), "move-item": ("path", "destination"),
    "remove-item": ("path",), "rename-item": ("path", "newname"), "clear-item": ("path",), "set-item": ("path", "value"),
    "export-csv": ("path", "delimiter"), "export-clixml": ("path",), "start-transcript": ("path",),
    "invoke-webrequest": ("uri",), "invoke-restmethod": ("uri",), "expand-archive": ("path", "destinationpath"),
    "compress-archive": ("path", "destinationpath"), "set-location": ("path",), "push-location": ("path",), "pop-location": (),
    "get-childitem": ("path", "filter"), "get-content": ("path",), "get-item": ("path",), "resolve-path": ("path",), "convert-path": ("path",),
    "get-command": ("name",),
    "join-path": ("path", "childpath", "additionalchildpath"), "split-path": ("path",), "test-path": ("path",), "get-location": (),
    "start-process": ("filepath", "argumentlist"), "invoke-expression": ("command",), "foreach-object": ("process",),
    "where-object": ("filterscript",), "invoke-command": ("scriptblock",), "start-job": ("scriptblock",), "start-threadjob": ("scriptblock",),
    "measure-command": ("expression",), "write-output": (), "write-host": (), "write-error": (), "write-warning": (), "write-verbose": (),
    "out-null": (), "out-string": (), "select-object": (), "sort-object": (), "select-string": ("pattern", "path"), "get-unique": (),
    "tee": (), "new-object": ("typename", "argumentlist"), "new-temporaryfile": (), "get-date": (), "get-random": (), "start-sleep": (),
    "set-variable": ("name", "value"), "import-module": (), "set-psdebug": (), "set-strictmode": (), "out-host": (), "out-default": (),
}
CMDLET_NAMES = {
    "sc": "set-content", "ac": "add-content", "clc": "clear-content", "tee": "tee-object", "ni": "new-item", "mkdir": "mkdir", "md": "mkdir",
    "cp": "copy-item", "copy": "copy-item", "cpi": "copy-item", "mv": "move-item", "move": "move-item", "mi": "move-item", "rm": "remove-item",
    "ri": "remove-item", "del": "remove-item", "erase": "remove-item", "rd": "remove-item", "rmdir": "remove-item", "ren": "rename-item",
    "rni": "rename-item", "cli": "clear-item", "si": "set-item", "epcsv": "export-csv", "iwr": "invoke-webrequest", "irm": "invoke-restmethod",
    "cd": "set-location", "chdir": "set-location", "sl": "set-location", "pushd": "push-location", "popd": "pop-location", "ls": "get-childitem",
    "dir": "get-childitem", "gci": "get-childitem", "cat": "get-content", "gc": "get-content", "type": "get-content", "gi": "get-item",
    "gcm": "get-command",
    "rvpa": "resolve-path", "cvpa": "convert-path", "gl": "get-location", "pwd": "get-location", "saps": "start-process", "start": "start-process",
    "iex": "invoke-expression", "%": "foreach-object", "foreach": "foreach-object", "?": "where-object", "where": "where-object",
    "icm": "invoke-command", "sajb": "start-job", "echo": "write-output", "write": "write-output", "select": "select-object",
    "sort": "sort-object", "sls": "select-string", "gu": "get-unique", "sleep": "start-sleep", "sv": "set-variable", "ipmo": "import-module",
}
SWITCHES = ("recurse", "force", "append", "whatif", "passthru", "nonewline", "asbytestream", "confirm", "verbose", "debug", "noclobber",
            "raw", "wait", "nonewwindow", "directory", "file", "name", "hidden", "leaf", "parent", "leafbase", "extension", "qualifier",
            "noqualifier", "resolve", "container", "usebasicparsing", "asjob", "unique", "simplematch", "quiet", "list", "allmatches",
            "casesensitive", "notmatch", "readonly", "notypeinformation", "update", "relative", "isvalid", "passthrough", "useculture",
            "utc", "asstring", "system", "skipcertificatecheck")
PARAMETERS = {"lp": "literalpath", "pspath": "literalpath", "target": "value", "type": "itemtype", "args": "argumentlist", "outf": "outfile",
              "s": "recurse", "r": "recurse", "rf": "recurse", "fr": "recurse", "f": "force", "ea": "erroraction", "command": "scriptblock"}


class Windows(Inline):
    """PowerShell's cmdlets, and cmd."""

    def powershell(self, text, worlds, stdin=None, inside=None):
        """Follow a text of PowerShell, as `bash` follows one of Bash."""
        if text.strip() in (ANY, SOME):
            self.trouble.append("what %s runs is not known before it runs" % (inside or "it"))
            return worlds
        self.depth += 1
        before, self.inside, power, self.power = self.inside, inside or self.inside, self.power, True
        try:
            if self.depth > 12:
                raise Unreadable("it is nested too deep")
            node, wrong = Power(text, self.clock).parse()
            worlds = self.run(node, worlds, stdin)
            if wrong:
                self.trouble.append(wrong)
        finally:
            self.depth -= 1
            self.inside, self.power = before, power
        return worlds

    def cmdlet(self, name, args):
        """The step for a cmdlet, or None when the name is that of another program."""
        if name[:1] == "[" and "::" in name:
            return Windows.p_dotnet_call
        if name in ("curl", "wget") and any(re.match(r"(?i)-(?:outf|uri|usebasic|method|body)", a) for a in args):
            return Windows.p_cmdlet
        return Windows.p_cmdlet if name in CMDLETS or name in CMDLET_NAMES else None

    def do_say(self, node, world, stdin):
        """The value of an expression, which goes on to the next command or to the screen."""
        for word in node[1]:
            text = self.text(word, world)
            world.out += text + "\n" if text else ""
        return [world]

    def part(self, part, world):
        """The value of a part that only PowerShell has."""
        kind = part[0]
        if kind == "l":
            return "\n".join(self.text(w, world) for w in part[1])
        if kind == "b":  # kept for later: what it would do is looked at like a function that nothing calls
            name = "{%d}" % id(part)
            made = self.held[name] = (part[1], self.inside, True)
            self.unused[name] = (made, world.copy(out=""))
            return name
        if kind == "u":
            for word in part[1]:
                self.text(word, world)
            return ANY
        return self.member("".join(self.pieces(part[1], world)), part[2], [self.text(w, world) for w in part[3] or []], world)

    def member(self, value, name, given, world):
        """value.name or value.name(...). A value of several lines is a list, and each of them is asked."""
        if "\n" in value and name not in ("count", "length"):
            self.clock.tick()
            return "\n".join(self.member(line, name, given, world) for line in value.split("\n"))
        path = value.replace("\\", "/")
        whole = base(path).replace(ANY, PART)
        stem = whole.rpartition(".")[0] or whole
        if name == "delete":
            self.write(path, world, "gone", True)
        elif name in ("moveto", "copyto") and given:
            self.copied([path], given[0].replace("\\", "/"), world, False, name == "moveto", True)
        elif name == "downloadfile" and len(given) > 1:
            self.write(given[1].replace("\\", "/"), world)
        elif name in ("uploadstring", "downloadstring", "uploaddata", "getstringasync", "postasync"):
            self.api("\n".join(given))
        elif name in ("fullname", "path", "source", "providerpath", "tostring", "value", "trim", "line"):
            return self.place(path, world) if name == "fullname" and path else value
        elif name in ("name", "pschildname"):
            return whole
        elif name == "basename":
            return stem
        elif name == "extension":
            return whole[len(stem):]
        elif name in ("directoryname", "directory", "parent", "psparentpath"):
            return self.place(path, world).rpartition("/")[0] or ANY
        elif name == "replace" and len(given) == 2 and exact(value):
            return value.replace(given[0], given[1]) if given[0] else value
        elif name == "[]":
            return value
        elif name in ("count", "length"):
            return PART
        return ANY

    def bound(self, call, places):
        """The arguments of a cmdlet by the names of its parameters, and those that are left over."""
        given, free, args = {}, [], list(call.args)
        known = (*places, "literalpath", "include", "exclude", "outfile", "filepath", "itemtype", "encoding", "stream", "erroraction", *SWITCHES)
        while args:
            self.clock.tick()
            a = args.pop(0)
            m = re.match(r"-([A-Za-z]\w*)(?::(.*))?\Z", a, re.S) if a.block is None else None
            if not m:
                free.append(a)
                continue
            name = m.group(1).lower()
            name = name if name in known else PARAMETERS.get(name) or next((k for k in known if k.startswith(name)), name)
            if name == "path" and "filepath" in places:
                name = "filepath"
            if name in SWITCHES and not (name == "name" and "typename" not in places and places[:1] == ("path",) and len(places) == 1):
                if (m.group(2) or "").lower() != "false":
                    given[name] = "True"
            elif m.group(2):
                given[name] = arg(m.group(2))
            else:
                given[name] = args.pop(0) if args else arg("")
        for place in places:
            if place in given or place in ("path", "filepath") and "literalpath" in given:
                continue
            if free:
                given[place] = free.pop(0)
        return given, free

    def files_of(self, given, world, stdin=None, name="path"):
        """The paths that a cmdlet is given: behind -LiteralPath as they are, behind -Path with * and ?, or what comes in."""
        if "literalpath" in given:
            text = given["literalpath"]
        elif name in given:
            text = re.sub(r"\[[^\]/\\\n]{1,99}\]", ONE, given[name]).replace("*", STAR).replace("?", ONE)
        else:
            text = stdin or ""
        return [self.place(name, world) for t in text.split("\n") if t for name in self.there(t.replace("\\", "/"), world)]

    def p_cmdlet(self, call):
        name = call.all[0].lower()
        name = {"curl": "invoke-webrequest", "wget": "invoke-webrequest"}.get(name) or CMDLET_NAMES.get(name, name)
        world, stdin = call.world, call.stdin
        if name == "mkdir":
            return self.p_mkdir(call)
        given, free = self.bound(call, CMDLETS.get(name, ()))
        if "whatif" in given:
            return ""
        paths = self.files_of(given, world, stdin)
        if name in ("set-content", "add-content", "clear-content", "out-file", "export-csv", "export-clixml", "set-item", "tee-object",
                    "start-transcript", "clear-item"):
            text = given.get("value", stdin or "") if name != "clear-content" else ""
            for path in self.files_of(given, world, None, "filepath" if name in ("out-file", "tee-object") else "path"):
                self.write(path, world)
                self.keep(path, text + "\n", world, name == "add-content" or "append" in given)
            return stdin or "" if name == "tee-object" else ""
        if name == "new-item":
            folder = "itemtype" in given and given["itemtype"].lower().startswith(("d", "j"))
            for path in paths or [world.cwd] if "name" in given else paths:
                path += "/" + given["name"].replace("\\", "/") if "name" in given else ""
                if folder:
                    self.p_mkdir(Call("mkdir", ["mkdir", path], world, None))
                else:
                    self.write(path, world)
            return "".join(p + "\n" for p in paths)
        if name == "remove-item":
            for path in paths:
                self.write(path, world, "gone", "recurse" in given)
            return ""
        if name in ("copy-item", "move-item"):
            to = given.get("destination", ".").replace("\\", "/")
            self.copied(paths, to, world, False, name == "move-item", name == "move-item" or "recurse" in given)
            return ""
        if name == "rename-item":
            for path in paths:
                self.write(path, world, "gone", True)
                to = given.get("newname", arg(ANY))
                to = PART if getattr(to, "block", None) else to.replace("\\", "/")
                self.write(path.rpartition("/")[0] + "/" + to, world, "write", self.folder(path, world), path if self.folder(path, world) else None)
            return ""
        if name in ("invoke-webrequest", "invoke-restmethod"):
            self.api("\n".join(call.args))
            if "outfile" in given:
                self.write(given["outfile"].replace("\\", "/"), world)
            return None
        if name in ("expand-archive", "compress-archive"):
            to = given.get("destinationpath", arg(".")).replace("\\", "/")
            if name == "compress-archive":
                self.write(to if to.endswith(".zip") else to + ".zip", world)
            else:
                held = [n for p in paths for n in self.names_in(p, world)]
                for one in held or [SOME]:
                    self.write(to.rstrip("/") + "/" + one, world)
            return ""
        if name in ("set-location", "push-location", "pop-location"):
            word = {"set-location": "cd", "push-location": "pushd", "pop-location": "popd"}[name]
            return self.p_cd(Call(word, [arg(word)] + ([arg("-")] if given.get("path") == "-" else [arg(p) for p in paths[:1]]), world, None))
        if name in ("get-childitem", "get-item", "resolve-path", "convert-path"):
            return self.listed(name, given, paths, world) if self.heard else None
        if name == "get-content":
            return "".join(self.content(p, world) for p in paths)
        if name == "get-location":
            return world.cwd + "\n"
        if name == "get-command":  # (Get-Command python).Source
            return given.get("name", ANY) + "\n"
        if name == "join-path":
            pieces = [t.replace("\\", "/") for t in [given.get(k, "") for k in ("path", "childpath", "additionalchildpath")] + free]
            return "\n".join("/".join([one.rstrip("/")] + [p.strip("/") for p in pieces[1:] if p]) for one in pieces[0].split("\n")) + "\n"
        if name == "split-path":
            kind = "name" if "leaf" in given else "basename" if "leafbase" in given else "extension" if "extension" in given else "directoryname"
            return "".join(self.member(p, kind, [], world) + "\n" for p in paths)
        if name == "test-path":
            return "True\n"
        if name == "start-process":
            listed = given.get("argumentlist", "").split("\n")
            words = [arg(given.get("filepath", ""))] + [arg(w.strip('"')) for one in listed for w in re.findall(r"\"[^\"]*\"|\S+", one)]
            for k in ("redirectstandardoutput", "redirectstandarderror"):
                self.write(given.get(k, "").replace("\\", "/"), world)
            before, self.inside, there = self.inside, self.inside or "Start-Process", world.copy(out="")
            if "workingdirectory" in given:
                there.cwd = norm(self.place(given["workingdirectory"], world))
            printed = self.process(words, there, None)
            world.files.update(there.files)
            self.inside = before
            return printed
        if name == "invoke-expression":
            return self.powershell(given.get("command") or stdin or "", [world], None, "Invoke-Expression")
        if name in ("foreach-object", "where-object", "invoke-command", "start-job", "start-threadjob", "measure-command"):
            return self.blocks(name, call, given, free)
        if name in ("write-output",):
            return "".join(a + "\n" for a in free) if free else stdin or ""
        if name in ("select-object", "sort-object", "get-unique", "out-string"):
            return stdin or ""
        if name == "select-string":
            return "".join(p + "\n" for p in paths) if "path" in given else stdin or ""
        if name == "new-object":
            kind = given.get("typename", "").lower()
            if re.search(r"streamwriter|filestream", kind):
                self.write(given.get("argumentlist", "").split("\n")[0].replace("\\", "/"), world)
            return None
        if name == "new-temporaryfile":
            return temp() + "/" + PART + "\n"
        if name in ("get-date", "get-random"):
            return PART + "\n" if not any("/" in a or "\\" in a for a in call.args) else None
        if name == "set-variable":
            world.names[given.get("name", "").lower()] = given.get("value", ANY)
        return "" if name in CMDLETS else None

    def listed(self, name, given, paths, world):
        """Get-ChildItem and Get-Item: whole paths, one in each line."""
        only = [t.replace(STAR, "*").replace(ONE, "?") for k in ("filter", "include") for t in given.get(k, "").split("\n") if t]
        printed = []
        for path in paths or [world.cwd]:
            head, _, tail = path.rpartition("/")
            wanted = only
            if name == "get-childitem" and STAR in tail and exact(head) and os.path.isdir(head):
                path, wanted = head, only or [tail.replace(STAR, "*").replace(ONE, "?")]
            if name != "get-childitem" or not exact(path) or not os.path.isdir(path):
                printed.append(path if not only else path + "/" + (DEEP + "/" if "recurse" in given else "") + only[0].replace("*", STAR))
                continue
            for entry in self.walk(path, lambda *_: "recurse" in given):
                if entry is None:
                    printed.append(path + "/" + SOME)
                    break
                below, one, _, folder = entry
                if not (folder and "file" in given or not folder and "directory" in given) and (
                        not wanted or any(fitting(one.lower(), w.lower()) for w in wanted)):
                    printed.append(one if "name" in given else path + "/" + below)
        return "".join(p + "\n" for p in printed)

    def blocks(self, name, call, given, free):
        """Cmdlets that run { ... }: once for each thing that comes in, or once."""
        world, words = call.world, [a for a in list(given.values()) + free if getattr(a, "block", None)]
        lines = [line for line in (call.stdin or "").split("\n") if line]
        if name == "where-object":
            m = re.fullmatch(r"\s*\$_\.(name|extension|fullname|basename)\s+-(not)?(eq|ne|like|match)\s+['\"]([^'\"]*)['\"]\s*",
                             words[0].source if words else "", re.I)
            if m:
                def fits(line):
                    value = self.member(line, m.group(1).lower(), [], world).lower()
                    if not exact(value):
                        return True
                    kind, text = m.group(3).lower(), m.group(4).lower()
                    test = matcher(text, True) if kind == "match" else None
                    hit = value == text if kind in ("eq", "ne") else fitting(value, text) if kind == "like" else test(value) if test else None
                    return hit is None or hit != (bool(m.group(2)) or kind == "ne")
                lines = [line for line in lines if fits(line)]
            else:
                for word in words:
                    self.block(word, world, lines[0] if lines else ANY)
            return "".join(line + "\n" for line in lines)
        if name != "foreach-object":
            return "".join(self.block(w, world, ANY) for w in words) if words else None
        if not words:
            wanted = (given.get("process") or arg("")).lower()
            return "".join(self.member(line, wanted, [], world) + "\n" for line in lines)
        printed = ""
        for line in lines[:FILES] + ([ANY] if not lines or len(lines) > FILES else []):
            before, self.guess = self.guess, self.guess or not lines
            printed += "".join(self.block(w, world, line) for w in words)
            self.guess = before
        return printed

    def block(self, word, world, item):
        """Run { ... } with $_ set. It changes the variables around it. What a cmdlet gives it as arguments is not known."""
        had, given = world.names.get("_"), world.given
        world.names["_"], world.given = item, [ANY] * 9
        out, world.out = world.out, ""
        ends = self.run(word.block, [world], item)
        printed = one_of([e.out for e in ends])
        for end in ends[:1]:
            world.names, world.cwd = end.names, end.cwd
        world.out, world.given = out, given
        world.left = None
        if had is None:
            world.names.pop("_", None)
        else:
            world.names["_"] = had
        return printed

    def p_dotnet_call(self, call):
        """[IO.File]::WriteAllText(...) and the like."""
        kind, _, name = call.all[0].partition("::")
        given, world = [a.replace("\\", "/") for a in call.args], call.world
        first = given[0] if given else ""
        if kind in ("[io.file]", "[file]"):
            if name.startswith(("write", "append", "create", "openwrite")) or name == "open" and len(given) > 1 and "read" not in given[-1].lower():
                self.write(first, world)
            elif name == "delete":
                self.write(first, world, "gone")
            elif name in ("move", "copy", "replace") and len(given) > 1:
                self.copied([first], given[1], world, False, name != "copy", False, True)
            elif name.startswith("read"):
                return self.content(first, world)
            return ""
        if kind in ("[io.directory]", "[directory]") and name in ("delete", "move"):
            self.write(first, world, "gone", True)
            if name == "move" and len(given) > 1:
                self.write(given[1], world, "write", True, self.place(first, world))
            return ""
        if kind in ("[io.streamwriter]", "[io.filestream]") and name == "new":
            self.write(first, world)
        if kind == "[io.path]":
            if name in ("combine", "join"):
                done = ""
                for one in given:
                    done = one if one.startswith("/") or DRIVE.match(one) or not done else done.rstrip("/") + "/" + one
                return done + "\n"
            if name in ("gettemppath", "gettempfilename"):
                return temp() + ("/" if name == "gettemppath" else "/" + PART) + "\n"
            wanted = {"getfilename": "name", "getfilenamewithoutextension": "basename", "getextension": "extension",
                      "getdirectoryname": "directoryname"}
            if name in wanted:
                return self.member(first, wanted[name], [], world) + "\n"
            return self.place(first, world) + "\n" if name == "getfullpath" else PART + "\n" if name == "getrandomfilename" else None
        if kind in ("[environment]",) and name == "currentdirectory":
            return world.cwd + "\n"
        return PART + "\n" if kind in ("[guid]", "[math]", "[datetime]", "[int]") else None

    def p_powershell(self, call):
        """powershell and pwsh, started from another shell or from itself."""
        args, text = list(call.args), None
        while args:
            self.clock.tick()
            a = args.pop(0)
            low = a.lower()
            if a.block is not None:
                return self.block(a, call.world, ANY)
            if low[:1] == "-" and "-command".startswith(low) and low != "-":
                if args and args[0].block is not None:
                    continue
                text = " ".join(args)
                break
            if low in ("-e", "-ec", "-en", "-enc") or low.startswith("-enco"):
                import base64
                try:
                    text = base64.b64decode(args[0]).decode("utf-16-le") if args else ""
                except ValueError:
                    text = ANY
                break
            if low[:2] == "-f" or low[:1] != "-":
                name = args[:1][0] if low[:2] == "-f" and args else a
                held = call.world.files.get(self.place(name.replace("\\", "/"), call.world))
                if low[:1] == "-" or a.lower().endswith(".ps1"):
                    text = held if isinstance(held, str) and held.strip() != ANY else ""  # not seen, like every script that lies there already
                else:
                    text = a + " " + " ".join(args)
                break
            if low.startswith(("-ex", "-ep", "-w", "-o", "-inp", "-v", "-co", "-se", "-cu")):
                args[:1] = []
        else:
            text = call.stdin
        if text == "-":
            text = call.stdin
        if not text:
            return None
        ends = self.powershell(text, [call.world.copy(out="")], None, "powershell -Command")
        for end in ends:
            call.world.files.update(end.files)
        return one_of([end.out for end in ends])

    # ---- cmd

    def p_cmd(self, call):
        """cmd /c text"""
        args = list(call.args)
        while args and args[0][:1] == "/" and args[0].lower().strip("/")[:1] not in ("c", "k", "r"):
            self.clock.tick()
            args.pop(0)
        if not args or args[0][:1] != "/":
            return None
        text = " ".join([args[0].lstrip("/")[1:]] + args[1:]).strip()
        if text[:1] == '"' and text[-1:] == '"' and text.count('"') != 2:
            text = text[1:-1]
        world, power = call.world.copy(out=""), self.power
        before, self.inside, self.power = self.inside, "cmd /c", True
        try:
            self.batch(text, world)
        finally:
            self.inside, self.power = before, power
        call.world.files.update(world.files)
        return None

    def p_batch(self, call):
        """A program of Windows whose options begin with / (// in Git Bash)."""
        self.batch_command([arg(call.name)] + [arg(re.sub(r"\A//", "/", a)) for a in call.args], call.world)
        return None

    def batch(self, text, world):
        """The commands of a line for cmd: read one after the other, whatever joins them."""
        for line in re.findall(r"(?:\^.|\"[^\"]*\"|[^&|\n^\"()])+", text):
            self.clock.tick()
            line = re.sub(r"\^(.)", r"\1", line)
            line = re.sub(r"%(\w+)%|!(\w+)!", lambda m: world.cwd if (m.group(1) or m.group(2)).lower() == "cd" else self.named(
                (m.group(1) or m.group(2)).upper(), None, world) or ANY, line)
            line = re.sub(r"%%?~?\w+", ANY, line)
            for m in re.finditer(r"(?<![0-9&])([012]?)>>?(?!&)\s*(\"[^\"]+\"|[^\s>]+)|&?\d?>&\d", line):
                if m.group(2):
                    self.write(m.group(2).strip('"').replace("\\", "/"), world)
            line = re.sub(r"\d?>>?(?:&\d|\s*(?:\"[^\"]+\"|[^\s>]+))|<\s*\S+", " ", line)
            words = [arg((a or b).strip('"')) for a, b in re.findall(r"\"([^\"]*)\"|(\S+)", line)]
            while words and words[0].lower().lstrip("@") in ("if", "else", "do", "for", "call", "start", "not", "exist", "in", ""):
                self.clock.tick()
                word = words.pop(0).lower()
                if word == "exist" and words:
                    words.pop(0)
                elif word == "for":
                    while words and words[0].lower() != "do":
                        words.pop(0)
                elif word == "start":  # start "" /wait program
                    while words and words[0][:1] in ("/", ""):
                        words.pop(0)
            if words:
                words[0] = arg(words[0].lstrip("@"))
                self.batch_command(words, world)

    def batch_command(self, words, world):
        name, paths = words[0].lower(), [w.replace("\\", "/") for w in words[1:]]
        flags = [p.lower() for p in paths if re.fullmatch(r"/[A-Za-z?](?::\S+)?|/mov(e)?|/mir", p, re.I)]
        paths = [arg(name) for p in paths if p.lower() not in flags for name in self.there(p.replace("*", STAR).replace("?", ONE), world)]
        if name in ("del", "erase", "rd", "rmdir"):
            for path in paths:
                self.write(path, world, "gone", "/s" in flags)
        elif name in ("copy", "move", "xcopy", "robocopy") and paths:
            to = paths[1] if len(paths) > 1 else "."
            if name == "robocopy":
                self.write(to, world, "write", True, self.place(paths[0], world))
                if "/mir" in flags or "/purge" in flags:
                    self.write(to, world, "gone", True)
            else:
                self.copied(paths[:1], to, world, False, name == "move", name != "copy")
            if name == "robocopy" and any(f.startswith("/mov") for f in flags):
                self.write(paths[0], world, "gone", True)
        elif name in ("ren", "rename") and len(paths) > 1:
            self.write(paths[0], world, "gone", True)
            self.write((paths[0].rpartition("/")[0] or ".") + "/" + paths[1], world)
        elif name == "mklink" and paths:
            self.write(paths[0], world)
        elif name in ("cd", "chdir", "pushd") and paths:
            world.cwd = norm(self.place(paths[0], world))
        elif name in ("md", "mkdir"):
            self.p_mkdir(Call("mkdir", [arg("mkdir")] + paths, world, None))
        elif name == "set" and paths:
            key, _, value = " ".join(words[1:]).partition("=")
            world.names[key.upper()] = value
        elif name not in ("echo", "type", "rem", "dir", "exit", "cls", "ver", "vol", "title", "echo.", "where", "findstr", "find", "sort", "more"):
            self.call(words, world, None)


def _programs():
    """Which step follows which program."""
    steps = {}
    for step, names in {
        "p_quiet": ": true false sleep wait kill pkill killall chmod chown chgrp chattr test [ shopt ulimit umask hash alias unalias bind stty "
                   "clear jobs fg bg disown export local declare typeset readonly let getopts compgen complete enable logout suspend times "
                   "sync renice",
        "p_number": "date nproc id whoami hostname uname wc expr bc tty arch uuidgen getconf cksum tput logname groups",
        "p_cd": "cd pushd popd chdir", "p_leave": "exit return break continue", "p_set": "set", "p_shift": "shift", "p_unset": "unset",
        "p_read": "read", "p_mapfile": "mapfile readarray", "p_eval": "eval", "p_source": "source .", "p_trap": "trap", "p_shell": "bash fish",
        "p_command": "command", "p_which": "which type where", "p_env": "env", "p_text": "su script watch", "p_xargs": "xargs", "p_echo": "echo",
        "p_printf": "printf", "p_cat": "cat less more bat nl", "p_head": "head tail", "p_same": "sort uniq shuf column tac",
        "p_words": "cut tr awk rev fold fmt paste join comm jq", "p_pwd": "pwd", "p_basename": "basename", "p_dirname": "dirname",
        "p_realpath": "realpath readlink", "p_mktemp": "mktemp", "p_ls": "ls dir", "p_grep": "grep rg ag", "p_find": "find",
        "p_write": "touch truncate", "p_tee": "tee sponge", "p_rm": "rm unlink shred rmdir", "p_mkdir": "mkdir",
        "p_copy": "cp mv ln install", "p_rsync": "rsync", "p_dd": "dd", "p_sed": "sed", "p_patch": "patch", "p_tar": "tar bsdtar",
        "p_picture": "import montage convert magick ffmpeg", "p_pack": "gzip gunzip bzip2 bunzip2 xz unxz zstd unzstd",
        "p_unzip": "unzip", "p_net": "curl wget http https xh nc ncat", "p_editor": "ed ex vi vim nvim", "p_change": " ".join(CHANGERS),
        "p_claude": "claude",
        "p_dotnet": "dotnet", "p_wrap": " ".join(WRAPPERS), "p_git": "git", "p_python": "python", "p_language": "node bun ruby perl php lua",
        "p_deno": "deno", "p_powershell": "powershell", "p_cmd": "cmd", "p_batch": "robocopy xcopy",
    }.items():
        steps.update(dict.fromkeys(names.split(), getattr(Windows, step)))
    return steps


PROGRAMS = _programs()
BY_NAME = tuple(getattr(Windows, "p_" + step) for step in (  # steps whose arguments are names of files: \\ becomes / in them
    "copy rm write tee mkdir rsync tar unzip change dotnet basename dirname realpath cat head cd ls patch dd editor").split())


def read(command, shell="bash", cwd=None, seconds=SECONDS):
    """Follow a command. shell: "bash" or "powershell"; cwd: the folder it is started in. Gives the Reader; never raises."""
    reader = Windows(command, seconds)
    world = World(slashes(cwd or os.getcwd()))
    try:
        (reader.powershell if shell == "powershell" else reader.bash)(command, [world])
        reader.rest()
    except RecursionError:
        reader.stumbled(Unreadable("it is nested too deep"))
    except Exception as e:  # the time is up, or there is a fault in this file: the guard decides what that means
        reader.stumbled(e)
    return reader
