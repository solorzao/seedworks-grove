r"""Reads a shell command and says what it would do. Nothing of the command is run.

Controls: none of its own. hooks/shell_guard.py decides with it, for C3, C5, C12, C16, C19, C24, C25, C27 and C28.
Principles: P3 (enforce, don't ask).

`read(command, shell, cwd)` follows a command of Bash or PowerShell from its first word to its last and gives a Reader:

- writes   the files it writes, moves or deletes (Write)
- starts   the studio's own tools that it starts, and where in the command `--as` belongs (Start); also a `claude`, and whether the
           studio's hooks would run in it
- tickets  (the game's folder or "", the ticket) for each tools/ticket.py and tools/worktree.py that it starts for one
- gits     what it asks of git (Git)
- calls    requests to the dashboard's addresses for what the person decides (API); in PowerShell every text that names one of
           them and a word that sends (SENDS)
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

A text that is one of several, such as what `ls | head -1` or `[ -f x ] && echo a || echo b` prints, holds each of them on a line of
its own (Ways). So does the name that is made with it.

What it does not see: what a program does that lies in a file of its own (a script on disk, a C# file or a project file that
dotnet is given, a test run), what comes in from another machine, and names that are put together from pieces so that nobody
should recognise them. A script on disk is only looked at for the names of the studio's tools (Start). Behind it
tools/worktree.py looks at what was really changed. So this file knows what an ordinary command needs, and leaves out the rest
on purpose:

- Bash         `!(a|b)` and its like cannot be read. What stands in [[ ]] is not looked at, so both ways behind it are followed. But
               a `cd` behind such a test, `[ -d x ] && cd x`, is taken to have run. The commands of a `while` are followed once, and of
               all the ways through a command no more than WORLDS.
- zsh          is read as Bash, but for `**/` and `>!`. That its arrays begin at 1 and that $x is one word there is not known, nor what
               only zsh has: zmv, ^a.txt, $f:r.
- Python       is read one statement after the other. What an object of a class of its own holds, what a generator gives and what
               exec runs is not known. When the file that a program writes is not known, every path in the program counts.
- PowerShell   and cmd are read as words, without their grammar: what a function is given, the values of @{ } and the methods of a
               file are not known.
- node, perl   and other languages: the names of files are looked for in the text. A name stands for the text that the program gives
               it, and a + b and path.join(a, b) for one text. C# is not read at all.
- programs     that _programs() does not name write only what stands behind -o, --output and the like: `7z x`, `zip -m` and many
               others are not known. tmux and screen are; a server of theirs that runs already keeps the environment it has.
- git          is asked which files it would touch. A path that begins with `:/` or another of its signs is not known.
- archives     are not opened: what comes out of one is SOME in its folder.
"""
import bisect
import collections
import fnmatch
import functools
import os
import posixpath
import re
import sys
import time

ANY, PART, STAR, ONE, DEEP, SOME = "\ue000", "\ue001", "\ue002", "\ue003", "\ue004", "\ue005"
MARKS = re.compile("[\ue000-\ue005]")
WINDOWS, MAC = os.name == "nt", sys.platform == "darwin"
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
# command that starts it (0 in PowerShell), and why says what keeps the studio's hooks from running in it, if anything does. For
# a program of the agent's own that works with the studio's tools the tool is "a program", and at is that same place. No tool can
# have that name: one is called tools/program.py.
Start = collections.namedtuple("Start", "tool args at typed why role ticket")
# moves: it leaves the branch for another one or for a commit. message: the text of the commit that it makes. sets: it writes a setting of
# git's, or goes by another one than those that are written down.
Git = collections.namedtuple("Git", "sub args moves message sets")


class Unreadable(Exception):
    """The command, or a part of it, cannot be read. Its text says why."""


class TimeUp(Unreadable):
    """There is no time left to read any more of it."""


class Clock:
    """Stops a reading that takes too long. It counts the time this program works, not the time a busy machine lets pass."""

    def __init__(self, seconds):
        self.end, self.steps, self.last = time.process_time() + seconds, 0, seconds / 4

    def tick(self):
        self.steps += 1
        if self.steps % 32 == 0 and time.process_time() > self.end:
            raise TimeUp("it takes too long to read")

    def late(self):
        """True when three quarters of the time are gone."""
        return time.process_time() > self.end - self.last


# ---------------------------------------------------------------- Bash: from text to nested tuples

_RUN = re.compile(r"[^\s|&;()<>'\"\\$`*?\[\]{},~]+")  # what stands for itself outside of quotes
_IN_QUOTES = re.compile(r'[^"\\$`]+')
_IN_HERE = re.compile(r"[^\\$`]+")
_BLANKS = re.compile(r"(?:[ \t]|\\\r?\n|\r(?=\n|\Z))+")
_COMMENT = re.compile(r"#[^\n]*")
_END = r"(?=[\s;|&()<>]|$)"
_STOP = re.compile(r"(?:then|do|done|fi|elif|else|esac|\})" + _END)
_BEGIN = re.compile(r"(?:if|while|until|for|select|case|function|time|!|\{|\[\[)" + _END)
_TURN = re.compile(r"(\d+|\{\w+\})?(<<<|<<-|<<|<>|<&|<(?!\()|>>|>&|>(?!\()|&>>|&>)(?:(?<=[>&])[|!])?")  # zsh, a Mac's shell, has >! for >|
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
        self.closed = False  # the command that was just read ended with a word or a sign of its own: done, fi, }, )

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
            elif self.i < self.n and self.text[self.i] not in "\n);" and not (self.closed and _STOP.match(self.text, self.i, self.n)):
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
        if word == "time":
            m = self.at(r"\s+-p(?=\s)")
            self.i = m.end() if m else self.i
            return self.command()
        if word == "{":
            node = ("group", self.some())
            self.eat("}")
        elif word == "[[":
            node = self.condition()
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
        """[[ ... ]] only asks: nothing in it is looked at, and it ends at the first ]] that stands alone."""
        m = self.at(r"(?s).*?\s\]\]" + _END)
        if not m:
            raise Unreadable("']]' is missing")
        self.i = m.end()
        return ("list", [])

    def turned(self, node):
        found = []
        while True:
            self.blanks()
            one = self.turn()
            if one is None:
                self.closed = not found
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
        self.closed = False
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
        if not quoted and text.startswith("$'", i, n):
            m = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S).match(text, i, n)
            if not m:
                raise Unreadable("a ' has no end")
            self.i = m.end()
            return ("t", re.sub(r"\\(x[0-9a-fA-F]{1,2}|u[0-9a-fA-F]{1,4}|U[0-9a-fA-F]{1,8}|[0-7]{1,3}|.)", _ansi, m.group(1), flags=re.S), True)
        m = _NAME.match(text, i + 1, n) or _SPECIAL.match(text, i + 1, n)
        self.i = m.end() if m else i + 1
        return ("v", m.group(), None, None, None, quoted) if m else ("t", "$", True)

    def backquoted(self, quoted):
        """`commands`, read where they stand: a \\ in them is taken as it is anywhere else."""
        m = re.compile(r"(?s)`((?:[^`\\]|\\.)*)`").match(self.text, self.i, self.n)
        if not m:
            raise Unreadable("a ` has no end")
        before, self.i, self.n = self.n, m.start(1), m.end(1)
        node = self.nested()
        wrong, self.i, self.n = self.i < self.n, m.end(), before
        if wrong:
            raise Unreadable("the commands in `...` cannot be read")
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
        elif text[self.i:self.i + 1] in ("=", "~") and _NAME.match(text, self.i + 1, n):  # zsh's own: the value is parted at its blanks, or * filled in
            quoted = quoted and text[self.i] != "="
            self.i += 1
        m = _NAME.match(text, self.i, n) or self.at("[0-9]+") or _SPECIAL.match(text, self.i, n)
        if not m:
            raise Unreadable("%r is no variable" % text[self.i - 2:self.i + 8])
        name, self.i, index, parts = m.group(), m.end(), None, None
        if self.ahead("["):
            end, level = -1, 0
            for m in re.compile(r"[\[\]]").finditer(text, self.i, n):  # ${files[$((${#files[@]}-1))]}
                level += 1 if m.group() == "[" else -1
                if level == 0:
                    end = m.start()
                    break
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
VALUES = 5000  # how often the bodies of loops are followed, each time with their own value
NUMBERS = ("?", "$", "!", "#", "RANDOM", "SECONDS", "LINENO", "UID", "EUID", "PPID", "BASHPID", "EPOCHSECONDS", "SRANDOM", "COLUMNS")
COUNTS = re.compile(r"\b([A-Za-z_]\w*)\b\s*(?:\+\+|--|(?:[-+*/%&|^]|<<|>>)?=(?!=))|(?:\+\+|--)\s*([A-Za-z_]\w*)")  # what n++ and n += 2 change
DEVICES = re.compile(r"/dev/(?!shm/)|(?i:(?:.*/)?(?:nul|con|aux|prn))\Z")
MSYS = re.compile(r"/(?:cygdrive/)?([A-Za-z])(?=/|\Z)")
DRIVE = re.compile(r"[A-Za-z]:")


class Arg(str):
    """A word as a program gets it. word: the Word of the command that it is, or None when it is made of something else."""
    word = None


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


class Ways(Arg):
    """One of several texts, each on a line of its own. So "d/$name.txt" is one of as many names."""


def one_of(texts):
    """One text for what several ways print: the lines of each of them, every line once."""
    if len(set(texts)) < 2:
        return texts[0] if texts else ""
    text = "\n".join(dict.fromkeys(line for t in texts for line in t.split("\n") if line)) + "\n"
    return Ways(text) if all(isinstance(t, Ways) or "\n" not in t[:-1] for t in texts) and len(text) < LONGEST else text


def joined(one, other):
    """Two texts one behind the other, of which each may be one of several."""
    if not isinstance(one, Ways) and not isinstance(other, Ways):
        return one + other
    lines = [t.split("\n") if isinstance(t, Ways) else [t] for t in (one, other)]
    if len(lines[0]) * len(lines[1]) > 2000:  # too many to write each of them down
        return one_in(lines[0]) + one_in(lines[1])
    return Ways("\n".join(a + b for a in lines[0] for b in lines[1]))


def by_way(text, turn):
    """What a text is turned into: each of them, when it is one of several."""
    return Ways("\n".join(turn(line) for line in text.split("\n"))) if isinstance(text, Ways) else turn(text)


def put_on(out, more):
    """What was printed so far, and more of it."""
    return more if not out else out + more if out[-1:] == "\n" else joined(out, more)


def in_lines(texts):
    """Texts as a program prints them, each on a line of its own."""
    return Ways(texts[0] + "\n") if len(texts) == 1 and isinstance(texts[0], Ways) else "".join(t + "\n" for t in texts)


def parted(text, sign="="):
    """NAME=value as (NAME, value)."""
    return text.partition(sign)[0], by_way(text, lambda line: line.partition(sign)[2])


def exact(text):
    return not MARKS.search(text)


_LETTERS = {"upper": "A-Z\xc0-\xd6\xd8-\xde", "lower": "a-z\xdf-\xf6\xf8-\xff", "digit": "0-9", "xdigit": "0-9A-Fa-f", "space": " \t\n\r\f\v", "blank": " \t",
            "punct": "!-/:-@[-`{-~", "print": " -~\xa0-\U0010ffff", "graph": "!-~\xa1-\U0010ffff", "cntrl": "\0-\x1f\x7f"}
_LETTERS.update(alpha=_LETTERS["upper"] + _LETTERS["lower"], alnum=_LETTERS["upper"] + _LETTERS["lower"] + "0-9")


@functools.lru_cache(1000)
def for_python(wanted, wide=False):
    """A pattern as Python's fnmatch takes it. In a shell, for find and for git \\* is a star itself, [^a] is [!a], and there is [[:upper:]].
    wide: from A to Z as a dictionary has it, with the small letters in between."""
    def sign(m):
        if m.group(1):
            return "[%s]" % m.group(1) if m.group(1) in "*?[" else m.group(1)
        inside = re.sub("([A-Za-z])-([A-Za-z])", lambda r: "%s-%s%s-%s\xc0-\xd6\xd8-\xf6\xf8-\xff" % (
            r[1].lower(), r[2].lower(), r[1].upper(), r[2].upper()), m.group(3)) if wide else m.group(3)
        return "[%s%s]" % ("!" * len(m.group(2)), re.sub(r"\[([:.=])([^\[\]]*)\1\]", lambda c: _LETTERS.get(c.group(2), c.group(2)), inside))
    return re.sub(r"(?s)\\(.)|\[([!^]?)(\]?(?:\[[:.=][^\[\]]*[:.=]\]|[^\]])*)\]", sign, wanted)


def fitting(name, wanted, way=for_python):
    """True if a name fits a pattern. One so long that trying it takes its time counts as fitting. way: str for one that Python itself reads."""
    return len(wanted) > 1000 or fnmatch.fnmatchcase(name, way(wanted))


def perhaps_fitting(name, wanted):
    """The same for a program that goes by the language of the computer: None when that decides. A Mac's find takes x.cs for [A-Z]*."""
    plain = fitting(name, wanted)
    return plain if plain == fitting(name, wanted, lambda w: for_python(w, True)) else None


def as_typed(text):
    """A pattern with its * and ? written out again: so a program gets it when no file fits it."""
    return text.replace(STAR, "*").replace(ONE, "?").replace(DEEP, "**")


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
            sign, (name, value) = "=" in a, parted(a)
            name = name[2:]
            if not sign and name in long and i < len(args):
                value, sign, i = args[i], True, i + 1
            found.setdefault(name, []).append(value if sign else True)
        elif a.startswith("-") and len(a) > 1 and a[1] not in "\ue000\ue001":
            for at, letter in enumerate(a[1:], 2):
                if letter in glued:
                    found.setdefault(letter, []).append(a[at:] or True)
                    break
                if letter in short:
                    if at < len(a):
                        value = by_way(a, lambda line: line[at:])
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
    """Follows a command. What it finds lies in writes, starts, tickets, gits, calls and trouble."""
    marks, exact = MARKS, staticmethod(exact)

    def __init__(self, command, seconds=SECONDS):
        self.command, self.clock = command, Clock(seconds)
        self.found, self.starts, self.tickets, self.gits, self.calls, self.trouble = {}, [], [], [], [], []
        self.inside = None  # what the text lies in that is read now ("bash -c"), None for the command itself
        self.front = 0  # where in the command itself the simple command begins that is followed now, behind its NAME=value
        self.depth = 0
        self.pipes = 0
        self.asked = 0  # how often git was asked
        self.seen = 0  # how many files were passed in looking into folders
        self.turns = 0  # how often the body of a loop was followed, all loops together
        self.running = []  # programs of Python that are followed now, one within the other
        self.guess = False  # following something that perhaps never runs: a write to an unknown place does not count
        self.heard = False  # something reads what is printed now, so it is worth finding out
        self.power = False  # reading PowerShell or cmd, where a \\ parts the names of a path on every system
        self.exported = {}  # functions that a shell started here knows too: export -f
        self.unused = {}  # functions that nothing has called yet: name -> (function, world)
        self.links = False  # it gives a file or a folder a second name: ln, cp -l
        self.taken = []  # what is copied or moved
        self.fresh = []  # folders that mktemp makes: nobody knows the name, and nothing was there before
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

    def is_there(self, text, world):
        """True if there is something of this name, as far as can be seen."""
        path = self.place(text, world)
        return path in world.files or os.path.lexists(path)

    def content(self, text, world):
        """What a file holds: as this command wrote it, else as it lies there. ANY when that cannot be said."""
        path = self.place(text, world)
        if path in world.files:
            return world.files[path] if world.files[path] is not FOLDER else ""
        try:
            if exact(path) and os.path.isfile(path) and os.path.getsize(path) <= LONGEST and path[:6] not in ("/proc/", "/sys/k"):  # some have no end
                with open(path, encoding="utf-8", errors="replace") as f:
                    return f.read()
        except (OSError, ValueError):
            pass
        return ANY

    # ---- running nodes

    def bash(self, text, worlds, stdin=None, inside=None):
        """Follow a text of Bash. inside: what it lies in, when it is not the command itself."""
        if MARKS.search(text) and not MARKS.sub("", text).strip():
            self.trouble.append("what %s runs is not known before it runs" % (inside or "it"))
            return worlds
        self.depth += 1
        before, self.inside = self.inside, inside or self.inside
        try:
            if self.depth > 12:
                raise Unreadable("it is nested too deep")
            node, wrong = Bash(text, self.clock).parse()
            worlds = self.leaving(self.run(node, worlds, stdin))
            if wrong:
                self.trouble.append(wrong)
        finally:
            self.depth -= 1
            self.inside = before
        return worlds

    def leaving(self, worlds):
        """A shell ends: what a `trap` in it has put aside runs now, with all that is known by then."""
        for world in worlds:
            text = world.names.pop("trap ", None)
            if text:
                last_ = world.copy(out="")
                last_.left = None
                self.bash(text, [last_], None, "trap")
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
        """The same worlds once each, and no more than WORLDS of them."""
        kept = []
        for world in worlds:
            self.clock.tick()
            twin = next((k for k in kept if world.same(k)), None)
            if twin is None:
                kept.append(world)
            elif twin.out != world.out:
                out = one_of([twin.out, world.out])
                twin.out = out if len(out) < LONGEST else out[:LONGEST]
        return sorted(kept, key=lambda world: bool(world.left))[:WORLDS]  # a way that has ended makes room for one that goes on

    def do_list(self, node, world, stdin):
        worlds = [world]
        for n in node[1]:
            worlds = self.run(n, worlds, stdin)
        return worlds

    def do_group(self, node, world, stdin):
        return self.run(node[1], [world], stdin)

    def do_chain(self, node, world, stdin):
        """a && b || c: what stands behind && is taken to run, what stands behind || may run instead of what stands before it. When b
        leaves, or gives a variable another value, the way without it is followed too."""
        before, worlds, aside = [world.copy()], self.run(node[1], [world], stdin), []
        for op, n in node[2]:
            aside += [w for w in worlds if w.failed]
            worlds = [w for w in worlds if not w.failed]
            if op == "&&":
                before, worlds = [w.copy() for w in worlds], self.run(n, worlds, stdin)
                aside += self.or_not(before, worlds, failed=True)  # a third command does not run then either
            else:
                worlds = self.fewer(worlds + self.run(n, [w.copy() for w in before] + aside, stdin))
                aside = []
        return self.fewer(worlds + aside)

    def or_not(self, before, worlds, failed=False):
        """The ways in which what stands behind a test or in a loop has not run at all. They count too when all others have ended,
        [ ... ] && exit, or when those gave another value to a name that had one, [ ... ] && to=$2. A name that had none is empty in them."""
        ways, ended = [], all(w.left for w in worlds)
        for old in before if worlds else ():
            if ended or all(w.given != old.given or any(w.names.get(k) != v for k, v in old.names.items() if k.isidentifier() and k != "_")
                            for w in worlds):
                ways.append(old.copy())
                ways[-1].failed = failed
                ways[-1].names = {**{k: "" for w in worlds for k in w.names if k.isidentifier() and k != "IFS"}, **old.names}
        return ways

    def apart(self, node, world, stdin, heard=True, ways=None):
        """Run it in a shell of its own: what it prints and what files hold comes back, nothing else. ways: a list for how it ended."""
        before, self.heard, inner = self.heard, self.heard or heard, world.copy(out="")
        inner.names.pop("trap ", None), inner.names.pop("read ", None)
        ends = self.leaving(self.run(node, [inner], stdin))
        self.heard = before
        for end in ends:
            world.files.update(end.files)
        if ways is not None:
            ways += ends
        return one_of([end.out for end in ends])

    def do_sub(self, node, world, stdin):
        world.out = put_on(world.out, self.apart(node[1], world, stdin, False))
        return [world]

    do_back = do_sub

    def do_pipe(self, node, world, stdin):
        """a | b: each in a shell of its own. But in zsh the last one runs in this one, so what it sets may hold behind it."""
        for n in node[1]:
            ways, mixed, made = [], stdin in self.mixed, Ways if isinstance(stdin, Ways) else str
            stdin = self.apart(n, world, stdin, n is not node[1][-1], ways)
            stdin = stdin if made is str else made(stdin)  # what is made of one of several lines is one of several too
            self.mixed.update([stdin] * mixed)
        world.out = put_on(world.out, stdin)
        worlds = [world]
        for way in ways:
            if (way.names, way.cwd) != ({k: v for k, v in world.names.items() if k != "trap "}, world.cwd):
                worlds.append(world.copy())
                worlds[-1].names.update(way.names)
                worlds[-1].cwd = way.cwd
        return self.fewer(worlds) if len(worlds) > 1 else worlds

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
        """The body of a loop, once for each value. After VALUES rounds of all loops together, or when the time gets short, five values and a
        mark that stands for the others have to do: one loop in the other makes many."""
        if not values:  # it may be that the list was read wrongly: look at the body all the same
            before, self.guess = self.guess, True
            for world in worlds:
                inner = world.copy()
                setter(inner, ANY)
                self.run(body, [inner], stdin)
            self.guess = before
            return worlds
        for n, value in enumerate(values):
            self.turns += 1
            enough = n > 4 and (self.turns > VALUES or self.clock.late())
            for world in worlds:
                if not world.left:
                    setter(world, ANY if enough else value)
            worlds = self.run(body, worlds, stdin)
            for world in worlds:
                world.left = None if world.left == "loop" else world.left
            if enough:
                break
        return worlds

    def do_for(self, node, world, stdin):
        _, name, words, body = node
        if words is None:
            values = list(world.given)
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
            before, worlds = [w.copy() for w in worlds], self.rounds(node[2], worlds, stdin, [ANY], lambda w, v: None)
            return self.fewer(worlds + self.or_not(before, worlds))
        lines = [line for line in stdin.splitlines() if line.strip()] if stdin else [ANY]
        return self.rounds(node[2], worlds, None, lines, lambda w, v: self.take(names, v, w, *between[:1]))

    def take(self, names, line, world, between=" \t"):
        """What `read a b c` makes of a line. between: the signs that IFS holds."""
        rest = by_way(line, lambda text: text.strip(" \t"))
        for i, name in enumerate(names):
            head, *tail = re.split("[%s]" % re.escape(between), rest, maxsplit=1) if i < len(names) - 1 and between else [rest]
            unknown = "" if tail else ANY if ANY in head else PART if PART in head else ""  # it may have been more than one word
            world.names[name], rest = head, unknown or "".join(tail).strip(" \t")

    def do_func(self, node, world, stdin):
        made = world.functions[node[1]] = (node[2], self.inside)
        self.unused.setdefault(node[1], (made, world.copy(out="")))
        return [world]

    def rest(self):
        """Look at the functions that nothing called: they may be started in a way that is not seen here."""
        self.guess = True
        while self.unused:
            _, ((body, self.inside), world) = self.unused.popitem()
            self.run(body, [world], None)

    def do_math(self, node, world, stdin):
        self.counted_up("".join(self.pieces(node[1], world)), world)
        return [world]

    def counted_up(self, text, world):
        """An arithmetic expression may give a variable another number: n++, --n, n = 1, n += 2."""
        for behind_, front in COUNTS.findall(text):
            world.names[behind_ or front] = PART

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
                w.out = put_on(w.out, given or "" if turns and not sets else "")  # $(<file) is what is in it
                return [w]
            if self.inside is None:
                self.front = words[0].start
            worlds = self.call(args, w, given)
            for w in worlds:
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
            old, at = list(old) if isinstance(old, list) else [old] if old else [], number((index or "0").strip("[]"))
            if at is not None and -len(old) <= at < len(old):
                old[at] = old[at] + value if op == "+=" else value
            else:
                old.append(value)
            world.names[name] = old
        else:
            value = joined(old, value) if op == "+=" else value
            world.names[name] = value if len(value) < LONGEST else value[:LONGEST]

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
            else:  # Bash writes to the one file that a pattern fits, zsh to each of them, and to each of {a,b}
                for name in self.fields(turn[1], world) if any(p[0] == "s" for p in turn[1].parts) else [target]:
                    self.write(name, world)
                if DEVICES.match(target):
                    kept = True if target.endswith(("/stdout", "/fd/1")) else None
                else:
                    kept = (target, op in (">>", "&>>"))
                if op in ("&>", "&>>") or op != "<>" and first:
                    sink = kept
                elif kept:
                    self.keep(target, ANY, world)
        before, world.out, heard, begun = world.out, "", self.heard, world.names.pop("read ", 0)
        self.heard = heard or isinstance(sink, tuple)
        worlds = act(world, stdin)
        self.heard = heard
        for w in worlds:
            w.names.pop("read ", None)
            if begun:
                w.names["read "] = begun
            printed, w.out = w.out, before
            if sink is True:
                w.out = put_on(w.out, printed)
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
        made = self.pieces(parts, world, split=False)
        return made[0] if len(made) == 1 else " ".join(made)

    def fields(self, word, world):
        """The arguments that a word becomes."""
        parts, place = word.parts, word if self.inside is None else None
        if len(parts) == 1 and parts[0][0] == "t":
            return [arg(parts[0][1], place)]
        ways = braces(parts, self.clock) if any(p[0] == "s" and p[1] == "{" for p in parts) else [parts]
        texts = [t for way in ways for t in self.pieces(way, world, split=True)]
        names = [name for t in texts for name in ([t] if isinstance(t, Arg) else self.there(t, world))]
        return [name if isinstance(name, Arg) else arg(name, place if len(names) == 1 else None) for name in names]

    def there(self, text, world):
        """The files that are there and fit a pattern with * and ?, and the pattern: the command may make more of them."""
        if not any(sign in text for sign in (STAR, ONE, DEEP)) or any(sign in text for sign in (ANY, PART, SOME)) or world.cwd == ANY or len(
                text) > LONG_PATH:
            return [text]
        flat = self.there(text.replace(DEEP, STAR), world)[:-1] if DEEP in text else []  # so Bash reads it, and goes through links too
        found, parts, seen = [""], text.rstrip("/").split("/"), self.seen
        for i, part in enumerate(parts):
            if part == DEEP:
                below = [(lead, e) for lead in found for e in self.walk(self.place(lead or ".", world), lambda name, _: name[0] != ".")]
                if None in [e for _, e in below]:  # there are more than can be looked at
                    return flat + [text, text.replace(DEEP, SOME)]
                self.seen = seen  # the next pattern may look at as many
                found += [lead + e[0] + "/" for lead, e in below if e[3] and e[1][0] != "."]
                continue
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
        found = [f + end * (f[-1:] != "/") for f in found if f and os.path.lexists(self.place(f, world))]
        return (list(dict.fromkeys(flat + found)) if flat else found) + [text]

    def pieces(self, parts, world, split=False):
        """The texts that the parts of a word become: one, or with split as many as the shell makes of it."""
        done, now, begun, at = [], "", False, 0
        each = [i for i, part in enumerate(parts) if part[:2] == ("s", "]")]
        ends = [i for i in each if not i or parts[i - 1][0] != "t" or not re.search(r"(?s)\A([:.=]).*\1\Z", parts[i - 1][1])], each  # not that of [:upper:]

        def add(text):
            nonlocal now, begun
            now, begun = joined(now, text) if begun else text, True

        def end():
            nonlocal now, begun
            if begun:
                done.append(now)
            now, begun = "", False

        def spread(text):  # a value outside of quotes: blanks part it, * and ? are filled in
            one_way, ifs = isinstance(text, Ways), world.names.get("IFS")
            text = text.replace("*", STAR).replace("?", ONE)
            if one_way:  # the words of one of its lines, and nobody knows of which
                lines = [line.split() for line in text.split("\n") if line.strip()]
                for i in range(max(map(len, lines), default=1) - 1):
                    add(Ways("\n".join(words[i] for words in lines if len(words) > i + 1)))
                    end()
                add(Ways("\n".join(words[-1] for words in lines)))
                return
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
                close = next((e[bisect.bisect_right(e, at)] for e in ends if e and e[-1] > at), 0) if part[1] == "[" else 0  # not right behind it
                add(ONE if close else self.sign(part[1], parts[at:at + 3], now, world))
                at = close + 1 if close else at
                continue
            if kind == "p":
                add(self.piped(part[1], world))
                continue
            quoted = kind not in "vcn" or part[-1] or not split
            if kind == "v":
                value = self.variable(part, world, not quoted)
            elif kind == "c":
                value = self.apart(part[1], world, None)
                value = type(value)(value.rstrip("\n"))
            else:
                self.counted_up("".join(self.pieces(part[1], world)), world)
                value = PART
            if quoted and kind == "v" and "*" in part[1:3] and isinstance(value, list):
                value = str(world.names.get("IFS", " "))[:1].join(value)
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
        """What * ? [ ~ and the like mean outside of quotes. after: the three parts that follow, now: the text before it."""
        if sign == "*":
            behind_ = [p for p in after if p[:2] != ("s", "*")]
            if now[-1:] in ("", "/") and after[:1] != behind_[:1] and behind_ and behind_[0][0] == "t" and behind_[0][1][:1] == "/":
                return DEEP  # **/ is one folder in Bash, and in zsh every folder below; ***/ too
            return "" if now.endswith((STAR, DEEP)) else STAR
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

    def variable(self, part, world, spread=False):
        """The value of $name, ${name...}: a text, or a list for "$@" and "${name[@]}". With spread a list comes whole without an index
        too: outside of quotes zsh takes all of it, and Bash the first entry."""
        _, name, index, operation, words, _ = part
        index = "@" if spread and index is None else index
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
            if index not in (None, "@", "*") and number(index) is None:  # nobody knows whether it is there
                return ANY
            if kind == "+":
                return other if value else ""
            if value or value == "" and operation[0] != ":":
                return value
            if kind == "=":
                world.names[name] = other
            return other if kind != "?" else ANY
        middle = words.index(("s", "/")) if operation[0] == "/" and ("s", "/") in words else len(words)
        given, by = "".join(self.pieces(words[:middle], world)), "".join(self.pieces(words[middle + 1:], world))
        if isinstance(value, list):
            if operation == ":" and {part[2], name} & {"@", "*"}:
                return some_of(value, given, name in ("@", "*"))
            return [cut(v, operation, given, by) for v in value]
        if isinstance(value, Ways):
            return by_way(value, lambda v: cut(v, operation, given, by))
        return cut(ANY if value is None else value, operation, given, by)

    def named(self, name, index, world):
        """A variable by its name, None when nobody set it."""
        if name in world.names:
            value = world.names[name]
            if not isinstance(value, list):
                return value
            if index in ("@", "*"):
                return value
            at = number(index or "0")
            return one_in(value) if at is None else value[at] if -len(value) <= at < len(value) else ANY
        if name in ("@", "*"):
            return list(world.given)
        if name in NUMBERS:
            return PART
        if name.isdigit():
            at = int(name)
            # str: on its own the word is no longer in the place where --as could be put behind it
            return "bash" if at == 0 else by_way(world.given[at - 1], str) if at <= len(world.given) else ANY if self.guess else ""
        if name == "PWD":
            return world.cwd
        if name == "IFS":
            return " \t\n"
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


def swapped(test, to, line, once):
    """A line after s/test/to/. Where a mark in it was taken for a letter, as by [^a-z], nobody knows what comes out."""
    new = test.sub(to, line, count=int(once))
    if exact(line) or MARKS.findall(new) == MARKS.findall(line):
        return new
    tries = [test.sub(to, MARKS.sub(lambda m: long if m.group() in (ANY, SOME, DEEP) else short_, line), count=int(once))
             for long, short_ in (("a", "a"), ("B/7", "B-7"))]
    return tries[0] if tries[0] == tries[1] else ANY if "/" in tries[1] else PART


def cut(value, operation, given, by):
    """${name%given}, ${name##given}, ${name/given/by}, ${name^^}, ${name:1:2}. given: a text with a mark for *. What fits a ? or a
    [...] nobody looks at."""
    if operation[0] in "^,":
        change = str.upper if operation[0] == "^" else str.lower
        return change(value) if len(operation) > 1 else change(value[:1]) + value[1:]
    if operation == ":":
        numbers = [number(n.strip() or "0") for n in given.split(":")]
        if exact(value) and None not in numbers:
            return value[numbers[0]:][:numbers[1] if len(numbers) > 1 else None]
        return ANY if ANY in value or "/" in value else PART
    if operation == "@" or not given:
        return value
    if operation == "##" and given == STAR + "/":  # the name of a path
        return value.rpartition("/")[2].replace(ANY, PART)
    if not exact(given.replace(STAR, "")) or given.count(STAR) > 1 or given == STAR or len(value) > 2000:
        return PART if operation[0] == "/" and ONE in given and exact(value) and "/" not in value + by else ANY
    front, most = operation[0] == "#", len(operation) == 2
    end, given = (given[0], given[1:]) if operation == "/" and given[0] in "#%" else ("", given)
    fits = "".join((".*" if most or operation == "/" else ".*?") if c == STAR else re.escape(c) for c in given)
    fits = re.compile("^" * (end == "#") + fits + "$" * (end == "%"), re.S)
    if operation[0] == "/":
        return fits.sub(lambda _: by, value, count=0 if most else 1)[:LONGEST]
    if front:
        m = fits.match(value)
        return value[m.end():] if m else value
    return next((value[:at] for at in (range(len(value) + 1) if most else range(len(value), -1, -1)) if fits.fullmatch(value, at)), value)


def one_in(values):
    """${names[$i]}: a text that fits each of them, for nobody knows which one it is."""
    front = os.path.commonprefix(values)
    back = os.path.commonprefix([v[len(front):][::-1] for v in values])[::-1]
    parts = {v[len(front):len(v) - len(back)] for v in values} or {ANY}
    return front + ("" if parts == {""} else ANY if any(re.search("[/%s%s]" % (ANY, SOME), p) for p in parts) else PART) + back


def some_of(values, given, counted):
    """${names[@]:1:2} and ${@:2}: entries of a list, not letters of them. counted: $1 is the first one, for $0 stands in front of it."""
    numbers = [number(n.strip() or "0") for n in given.split(":")]
    if None in numbers:
        return values
    start = numbers[0] - (counted and numbers[0] > 0)
    return values[max(start, -len(values)):][:numbers[1] if len(numbers) > 1 else None]


# ---------------------------------------------------------------- programs

API = re.compile(r"/api/(gate|request|answer|wait|wish|experiment|run|play|program|newer|story|models|styles|pulse)(?![\w-]|(?<=story)\?|(?<=models)\?|(?<=styles)\?|(?<=pulse)\?)")  # the dashboard's addresses for what the person decides. With a question
# behind them the last four are only read, and the dashboard takes no click there
FILES = 20000  # how many files a command's looks into folders may pass before they give up
_SIGNS = r"\[(?:\^\]|\]|(?!\^\])[^\]\n])[^\]\n]*\]"  # [a-z], []a] and [^]a]: there is one way to read it, so that no text makes this take long
SWAP = re.compile(r"\s*s([^\w\s\\])((?:" + _SIGNS + r"|\[(?!" + _SIGNS[2:] + r")|(?!\1)[^\\\n\[]|\\.)*)\1((?:(?!\1)[^\\\n]|\\.)*)\1([gI]*)[ \t]*"
                  r"(?:[;\n]\s*|\Z)")  # sed's s/a/b/, one of many
AWK_TEXTS = re.compile(r'"(?:[^"\\\n]|\\.)*"|#[^\n]*|(?:(?<=[(,~!&|{};\n])|\A)[ \t]*/(?:[^/\\\n]|\\.)+/')
HEAVY = 30000000  # how many bytes of files a search may read
# Programs that run another one: the letters of their options that take a value, and how many words come before it.
WRAPPERS = {"sudo": ("ughpCrtTUDR", 0), "nohup": ("", 0), "setsid": ("", 0), "time": ("fo", 0), "timeout": ("ks", 1), "nice": ("n", 0),
            "ionice": ("cnpPu", 0), "stdbuf": ("ioe", 0), "exec": ("a", 0), "builtin": ("", 0), "winpty": ("", 0), "npx": ("p", 0),
            "xvfb-run": ("efnpsw", 0), "uv": ("p", 1), "flock": ("wE", 1)}
VALUED = ("user", "group", "format", "output", "kill-after", "signal", "adjustment", "class", "classdata", "input", "error", "package", "server-num",
          "server-args", "with", "python", "timeout", "arg-file", "delimiter", "max-args", "max-procs", "max-lines", "max-chars")
# What `claude` is asked for when it begins no session; the first four wherever they stand.
NO_SESSION = ("-v", "--version", "-h", "--help", "mcp", "plugin", "plugins", "auth", "doctor", "install", "update", "upgrade", "agents", "logs",
              "attach", "stop", "kill", "rm", "purge", "setup-token", "auto-mode", "gateway", "import", "accept-program")


class Call:
    """One program as it is started. all: its name and arguments; args: the arguments; stdin: what it reads, None for nothing."""
    __slots__ = ("name", "all", "args", "world", "stdin")

    def __init__(self, name, all_, world, stdin):
        self.name, self.all, self.args, self.world, self.stdin = name, all_, all_[1:], world, stdin


def short(name):
    """The name of a program without its folder, its version and .exe, and without the g that GNU's programs get on a Mac: gsed."""
    name = re.sub(r"(?i)\.(?:exe|cmd|bat|com)\Z", "", base(slashes(name)))
    name = name.lower() if WINDOWS or name[:1].isupper() else name
    if name == "py" or re.fullmatch(r"(?:python|pypy)w?[0-9.]*w?", name):
        return "python"
    if name[:1] == "g" and name not in PROGRAMS and name[1:] in PROGRAMS:
        return name[1:]
    return {"pwsh": "powershell", "dash": "bash", "sh": "bash", "zsh": "bash", "nodejs": "node", "mawk": "awk", "egrep": "grep",
            "fgrep": "grep", "claude-code": "claude"}.get(name, name)


def behind(args, letters=""):
    """The arguments behind the options that stand in front of them."""
    i = 0
    while i < len(args) and args[i][:1] == "-" and args[i] != "-":
        a, i = args[i], i + 1
        if a == "--":
            break
        i += a[2:] in VALUED if a[:2] == "--" else next((at for at, letter in enumerate(a) if at and letter in letters), 0) == len(a) - 1
    return args[i:]


def matcher(what, extended, any_case=False, word=False):
    """The search for a pattern of grep or sed, or None when it is better not tried: Python cannot stop one that has begun."""
    if not extended:  # there ( ) { } | + ? mean something only behind a \
        what = re.sub(r"\\([(){}|+?])|([(){}|+?])", lambda m: m.group(1) or "\\" + m.group(2), what)
    if not exact(what) or len(what) > 500 or "[[:" in what or len(re.findall(r"(?<!\\)[*+{]", what)) > 2 or re.search(r"(?<!\\)\)[*+{]", what):
        return None
    try:
        return re.compile(r"\b(?:%s)\b" % what if word else what, re.I if any_case else 0)
    except (re.error, OverflowError, RecursionError):
        return None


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
        if any(one.startswith("GIT_CONFIG") and value for one, value in world.names.items()):  # a program that starts git hands them on
            self.gits.append(Git("config", [], False, None, True))
        if name in world.functions:
            return self.function(name, args[1:], world, stdin)
        tool = self.tool(name, world)
        if tool:
            self.start(tool, args, world)
            done = None
        else:
            kind = short(self.slashes(name))
            step = PROGRAMS.get(kind, Programs.p_other)
            if (WINDOWS or self.power) and step in BY_NAME:
                args = args[:1] + [arg(self.slashes(a), a.word) for a in args[1:]]
            done = step(self, Call(kind, args, world, stdin))
        if isinstance(done, list):
            return done
        world.out = put_on(world.out, ANY + "\n" if done is None else done)
        if len(world.out) > LONGEST:
            world.out = ANY + "\n"
        return [world]

    def function(self, name, args, world, stdin):
        (body, inside), given, outer = world.functions[name], world.given, world.outer
        self.unused.pop(name, None)
        if self.depth > 11:  # it calls itself
            return [world]
        before = self.inside
        self.depth, self.inside, world.given, world.outer = self.depth + 1, inside or self.inside, args, {}
        worlds = self.run(body, [world], stdin)
        self.depth, self.inside = self.depth - 1, before
        for w in worlds:
            w.given, w.left = given, None if w.left == "return" else w.left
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
        if tool in ("ticket", "worktree"):  # argparse takes --project for --project-dir too
            given, words = options([re.sub(r"\A--pr[a-z-]*", "--project-dir", a) for a in rest], "m", ("project-dir", "message", "title", "spec-ref"))
            game = last(given, "project-dir") or ""  # without one both refuse to do anything for a ticket
            self.tickets += [(game and self.place(game, world), w) for w in words if re.fullmatch("T-[0-9]{4,}", w)]

    def program(self, world):
        """Note that a program begins which works with the studio's tools: who asks has to stand in its environment."""
        self.starts.append(Start("a program", [], self.front, [], None, world.names.get("STUDIO_ROLE"), world.names.get("STUDIO_TICKET")))

    def unseen(self, name, world):
        """A script or a program that lies there already is not followed. If it names the studio's tools, who asks goes along; the studio's own,
        in the four folders where it keeps them, are left as they are."""
        above, _, folder = norm(self.place(name, world)).rpartition("/")[0].rpartition("/")
        if re.search(r"(?m)\b(?:tools|dashboard)(?:[\\/.]\w|\\?['\"]|\s+import\b)|\b(?:factory_common|studio_events)\b|(?:^|[\s;|&(\"'])claude(?:[\s\"']|$)",
                     self.content(name, world)) and not (
                folder in ("tests", "tools", "dashboard", "hooks") and os.path.isfile(above + "/studio.json")):
            self.program(world)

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
        if call.args[-1:] == ["-"]:
            to = [world.old]
        if to and "\n" in to[0]:  # into one of several folders
            folders = to[0].split("\n")
            return [w for to in (folders if len(folders) <= WORLDS else [one_in(folders)])
                    for w in self.p_cd(Call("cd", ["cd", arg(to)], world.copy(), call.stdin))]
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
        return ""

    def p_let(self, call):
        self.counted_up("\n".join(call.args), call.world)
        return ""

    def p_shift(self, call):
        n = number(call.args[0] if call.args else "1")
        call.world.given = [arg(ANY)] if n is None or n < 0 else call.world.given[n:]
        return ""

    def p_unset(self, call):
        call.world.names.update(dict.fromkeys(options(call.args)[1], ""))
        return ""

    def p_read(self, call):
        found, names = options(call.args, "adnNptui" if call.name == "read" else "dnOsuCc")
        lines, between, begun = call.stdin.splitlines() if call.stdin else [ANY], call.world.names.get("IFS", " \t"), call.world.names.get("read ", 0)
        if call.name != "read":
            call.world.names[(names or ["MAPFILE"])[0]] = lines
            return ""
        line, call.world.names["read "] = "".join(lines[begun:begun + 1]) if call.stdin else ANY, begun + 1
        line = call.stdin.rstrip("\n") if call.stdin and last(found, "d") == "" else line
        if begun < len(lines) > 1 and (isinstance(call.stdin, Ways) or call.stdin in self.mixed) and len(names) < 2 and not has(found, "a"):
            line = Ways("\n".join(lines))  # any of them may be the first one
        if has(found, "a"):
            call.world.names[last(found, "a")] = re.split("[%s]" % re.escape(between), line) if between.strip() else line.split()
        else:
            self.take(names or ["REPLY"], line, call.world, between)
        return ""

    def p_export(self, call):
        if "-f" in call.args:
            self.exported.update((name, call.world.functions[name]) for name in call.args if name in call.world.functions)
        return ""

    def p_eval(self, call):
        return self.bash(" ".join(call.args), [call.world], call.stdin, "eval")

    def p_source(self, call):
        text = call.world.files.get(self.place(call.args[0], call.world)) if call.args else ""
        if text and text is not FOLDER:
            return self.bash(text, [call.world], call.stdin, "a file that it reads as commands")
        return self.lying(call.args, call)

    def p_trap(self, call):
        names = call.world.names
        if call.args[1:] and call.args[0] not in ("", "-"):
            names["trap "] = names.get("trap ", "") + call.args[0] + "\n"
        elif {"EXIT", "0"} & set(call.args[1:]):  # `trap - EXIT` takes it back
            names["trap "] = ""
        return ""

    def p_shell(self, call):
        """bash, sh and the others: a text behind -c, a file that this command wrote, or what comes in."""
        args, world, stdin, name = call.args, call.world.copy(out=""), None, base(call.all[0])
        given = next((i for i, a in enumerate(args) if (a[:1] not in ("-", "+") or a in ("-", "--")) and not (
            i and re.fullmatch("[-+][a-zA-Z]*[oO]|--rcfile|--init-file", args[i - 1]))), len(args))  # -euo pipefail
        flags = [a for a in args[:given] if re.match("-[a-zA-Z]", a)]
        if any(re.match("-[a-z]*n", a) for a in flags):  # it only looks whether that can be read
            return None
        if any("c" in a for a in flags):
            text, world.given, stdin = (args[given:] or [""])[0], args[given + 2:], call.stdin
            world.names["0"], name = str((args[given + 1:] or [name])[0]), name + " -c"
        elif any("s" in a for a in flags) or args[given:given + 1] == ["/dev/stdin"]:
            text, world.given, name = call.stdin, args[given + (args[given:given + 1] in (["--"], ["/dev/stdin"])):], "what %s reads" % name
        elif args[given:] and args[given] not in ("-", "--"):
            text, world.names["0"], world.given = world.files.get(self.place(args[given], world)), args[given], args[given + 1:]
            name = "a file that this command writes"
            if not isinstance(text, str) or text.strip() == ANY:
                return self.lying(args[given:], call)
        else:
            text, name = call.stdin, "what %s reads" % name
        if not text:
            return None
        world.functions = dict(self.exported)
        ends = self.bash(text, [world], stdin, name)
        for end in ends:
            call.world.files.update(end.files)
        return one_of([end.out for end in ends])

    # ---- programs that run others

    def p_wrap(self, call):
        letters, more = WRAPPERS[call.name]
        rest = behind(behind(call.args, letters)[more:], letters)
        if not rest:
            return ""
        return (self.call if call.name in ("exec", "builtin") else self.process)(rest, call.world, call.stdin)

    def p_arch(self, call):
        """A Mac's own runs a command: arch -arm64 <command>. Without one it prints what the machine is, as everywhere."""
        args = call.args
        while args and args[0][:1] == "-":
            args = args[2 if args[0] in ("-arch", "-d", "-e") else 1:]
        return self.process(args, call.world, call.stdin) if args else self.p_number(call)

    def p_tmux(self, call):
        """tmux and screen: a command behind their options runs in a window of its own; one word alone is a line for a shell."""
        tmux, args = call.name == "tmux", call.args
        while tmux and args and (args[0][:1] == "-" or not re.match("new|split|respawn|send", args[0])):  # tmux -L name kill-server
            args = args[2 if args[0] in ("-L", "-S", "-f") else 1:]
        letters = "csnxyteFSTp" + "h" * (not tmux) + "l" * ("".join(args[:1])[:4] != "send")  # -h of tmux and -l of send-keys take no value
        words, known = [w for w in behind(args[tmux:], letters) if w not in ("Enter", "C-m")], len(self.trouble)
        if len(words) > 1:
            self.process(words, call.world, None)
        elif words:
            self.p_shell(Call("bash", [arg(call.name), arg("-c")] + words, call.world, None))
        if args[:1] and args[0][:4] == "send":  # keys may be meant for any program, and need not be a command
            del self.trouble[known:]
        return ""

    def p_command(self, call):
        if call.args[:1] == ["-v"]:
            return self.p_which(call)
        rest = behind(call.args)
        return self.call(rest, call.world, call.stdin) if rest else ""

    def p_which(self, call):
        """which, command -v, where.exe: where a program lies. What counts is its name."""
        found, names = options(call.args)
        return "".join(dict.fromkeys("/usr/bin/%s\n" % short(name) for name in names)) if call.name != "type" or has(found, "P", "p") else None

    def p_env(self, call):
        args, world = list(call.args), call.world.copy(out="")
        while args and (args[0][:1] == "-" or re.match(r"[A-Za-z_]\w*=", args[0])):
            self.clock.tick()
            a = args.pop(0)
            if a[:1] != "-":
                world.names[a.partition("=")[0]] = a.partition("=")[2]
            elif a in ("-i", "-", "--ignore-environment"):
                world.names.update(STUDIO_ROLE="", STUDIO_TICKET="")
            elif a[:2] == "-u" or a[:7] == "--unset":
                world.names[re.sub(r"\A(?:-u|--unset=?)", "", a) or (args.pop(0) if args else "")] = ""
            elif a[:2] == "-C" or a[:7] == "--chdir":
                world.cwd = norm(self.place(re.sub(r"\A(?:-C|--chdir=?)", "", a) or (args.pop(0) if args else ""), world))
        printed = self.process(args, world, call.stdin) if args else ANY + "\n"
        call.world.files.update(world.files)
        return printed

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
        given = last(found, "settings") or "{}"
        text = given if "{" in given else self.content(given, world)
        if "disableAllHooks" in text or not exact(text):
            return "--settings"
        if not all(os.path.isfile(world.cwd + name) for name in ("/studio.json", "/.claude/settings.json")):
            return "the folder that it starts in is not the studio's own"
        return None

    def lying(self, args, call):
        """A script that lies there already is not followed. But what stands behind it may be a command that it runs."""
        if not args or args[0] in ("-", "--"):
            return None
        return self.p_other(Call(args[0], [args[0] if "/" in args[0] else arg("./" + args[0])] + args[1:], call.world, call.stdin))

    def p_other(self, call):
        """A program that is not known here. It may be a script that runs what stands behind it, as `nice` does."""
        args, world = call.all, call.world
        for a, value in zip(args[1:], args[2:] + [""]):  # `-o docs/a.html`; what has no . and no / in it is something else, as in `ps -o pid`
            m = re.match(r"(?:-o|-out|--out|--output|--outfile|--output-file|--record-sample|--play)(?:=(.+))?\Z", a, re.S)
            value = m and (m.group(1) or value)
            if value and re.search(r"[./]", value) and not re.search(r"\A-|[=,]", value):
                self.write(value, world)
        for i in range(1, min(len(args), 12)):
            if short(args[i]) == "python" and any(self.tool(a, world) for a in args[i + 1:i + 6]):
                return self.process(args[i:], world, call.stdin)
        at = next((i for i, a in enumerate(args[1:6], 1) if self.tool(a, world)), None) if not exact(args[0]) else None
        if at:
            self.start(self.tool(args[at], world), args[at:], world, "nobody can know the program that starts it")
        if "/" not in self.slashes(args[0]):
            return None
        if len(args) > 1 and (self.tool(args[1], world) or PROGRAMS.get(short(args[1]), Programs.p_quiet) is not Programs.p_quiet):
            return self.process(args[1:], world, call.stdin)
        script = world.files.get(self.place(args[0], world))
        if isinstance(script, str) and script.strip() != ANY:  # one that this command wrote
            if re.match(r"#!.*\bpython", script):
                return self.p_python(Call("python", ["python"] + args, world, call.stdin))
            if re.match(r"#!.*sh\b", script) or script[:2] != "#!" and re.search(r"/[^.]*\Z|\.sh\Z", args[0]):
                return self.p_shell(Call("bash", ["bash"] + args, world, call.stdin))
        self.unseen(args[0], world)
        return None

    def p_xargs(self, call):
        rest, after = behind(call.args, "adEIJLnPRsS"), []
        found, _ = options(call.args[:len(call.args) - len(rest)], "adEIJLnPRsS", VALUED)
        if last(found, "J") in rest:  # a Mac's own: this word stands where all of them go
            at = rest.index(last(found, "J"))
            rest, after = rest[:at], rest[at + 1:]
        given = self.content(last(found, "a", "arg-file") or "", call.world) if has(found, "a", "arg-file") else call.stdin or ""
        mark = last(found, "I", "replace") or ("{}" if has(found, "i", "replace") else None)
        whole = mark or has(found, "0", "null", "d", "delimiter")
        items = [x.strip("\"'") for x in re.split(r"[\0\n]+" if whole else r"\s+", given) if x]
        if has(found, "L", "max-lines") and not mark:  # so many lines at a time, each with all of its words
            many, lines = number(last(found, "L", "max-lines")) or 1, [line for line in given.splitlines() if line.strip()]
            return "".join(self.each(rest or [arg("echo")], " ".join(lines[at:at + many]).split(), None, call.world, after)
                           for at in range(0, max(1, len(lines)), many))
        return self.each(rest or [arg("echo")], items, mark, call.world, after, number(last(found, "n", "max-args")))

    def each(self, command, items, mark, world, after=(), many=None):
        """Run a command with items behind it, all of them or so many at a time, and what comes after them, or once for each item, in the
        place of mark."""
        before = self.guess
        if items and mark is None and re.search("[%s%s]" % (ANY, PART), items[-1]):  # it may be more than one word
            items = [*items, *[items[-1]] * ((many or 2) - 1)]
        if not items:  # nothing may come in, or it was read wrongly: look at the command all the same
            items, self.guess = [ANY], True
        try:
            if mark is None:
                many = many if many and many > 0 else len(items)
                parts = [items[at:at + many] for at in range(0, min(len(items), VALUES * many), many)] + [[ANY]] * (len(items) > VALUES * many)
                return "".join(self.process(command + [arg(i) for i in part] + list(after), world, None) or "" for part in parts)
            return "".join(self.process([arg(a.replace(mark, item)) if mark in a else a for a in command], world, None)
                           for item in items[:VALUES] + [ANY] * (len(items) > VALUES))
        finally:
            self.guess = before

    # ---- programs that print what others go on with

    def p_echo(self, call):
        args, end, signs = call.args, "\n", not WINDOWS  # zsh and sh read \n without -e too
        while args and re.fullmatch("-[neE]+", args[0]):
            end, signs, args = "" if "n" in args[0] else end, "e" in args[0] or signs and "E" not in args[0], args[1:]
        text = " ".join(args)
        if any(isinstance(a, Ways) for a in args):
            text = functools.reduce(lambda one, other: joined(joined(one, " "), other), args)
            return Ways((ansi(text) if signs else text) + end) if isinstance(text, Ways) else text + end
        return (ansi(text) if signs else text) + end

    def p_printf(self, call):
        to, rest = (call.args[1:2], call.args[2:]) if call.args[:1] == ["-v"] else ([], behind(call.args))
        if not rest:
            return ""
        at = next((i for i, a in enumerate(rest) if isinstance(a, Ways)), None)
        if at is not None and not to:
            after = [one_in(a.split("\n")) if isinstance(a, Ways) else a for a in rest[at + 1:]]  # else each of one with each of the other
            return by_way(rest[at], lambda line: self.p_printf(Call(call.name, ["printf"] + rest[:at] + [line] + after, call.world, None)))
        form, args, printed = ansi(rest[0]), collections.deque(rest[1:]), ""

        def fill(m):
            value = "%" if m.group()[-1] == "%" else args.popleft() if args else ""
            return value if m.group() in ("%s", "%%", "%d") else ansi(value) if m.group() == "%b" else PART
        while len(printed) <= LONGEST:
            self.clock.tick()
            left = len(args)
            printed += re.sub(r"%[-#+ 0-9.*]{0,9}[a-zA-Z%]", fill, form)
            if not args or len(args) == left:
                break
        if to:
            call.world.names[to[0]], printed = printed, ""
        return printed

    def read_in(self, call, names):
        """The text of the files that a program is given, else what comes in."""
        if [n for n in names if n != "-"]:
            return functools.reduce(put_on, [self.content(n, call.world) if n != "-" else call.stdin or "" for n in names])
        return call.stdin or ""

    def p_cat(self, call):
        found, names = options(call.args)
        text = self.read_in(call, names)
        return "".join(PART + "\t" + line for line in text.splitlines(True)) if call.name == "nl" or has(found, "n", "b", "number") else text

    def p_head(self, call):
        args = [arg("-n" + a[1:]) if re.fullmatch(r"-\d+", a) and before not in ("-n", "-c") else a for before, a in zip([""] + call.args, call.args)]
        found, others = options(args, "ncs", ("lines", "bytes"))
        letters, count, printed = has(found, "c", "bytes"), str(last(found, "c", "bytes", "n", "lines") or "10"), ""
        n = number(count.lstrip("+")) or 0
        kept = slice(None, n) if call.name == "head" else slice(n - 1, None) if count[0] == "+" else slice(-abs(n), None)
        for text in [self.read_in(call, [name]) for name in others] or [self.read_in(call, others)]:
            if n and text not in self.mixed and exact(text):
                text = text[kept] if letters else "".join(text.splitlines(True)[kept])
            elif n in (1, -1) and count != "+1" and not letters and text in self.mixed and (n > 0 or call.name == "tail"):
                text = Ways(text)  # $(ls -t | head -1) is one of them
            printed = put_on(printed, text)
        return printed

    def p_same(self, call):
        """Programs that print the lines they are given, in another order or fewer of them."""
        found, others = options(call.args, "oktSTfswn", ("output", "key", "field-separator"))
        self.write(last(found, "o", "output") or "".join(others[1:][-1:] if call.name == "uniq" else []), call.world)
        text = self.read_in(call, others[:1] if call.name == "uniq" else others)
        if call.name == "uniq" and has(found, "c", "count"):
            text = "".join(PART + " " + line for line in text.splitlines(True))
        self.mixed.add(text)
        return text

    def p_words(self, call):
        """Programs that print pieces of the lines they are given."""
        for name in call.args if "inplace" in call.args else ():
            self.write(name, call.world)
        if call.name == "awk":
            self.awk(call)
        return PART + "\n" if call.stdin and not re.search("[/\\\\\ue000\ue004\ue005]", call.stdin) else None

    def awk(self, call):
        """What a program of awk writes and starts: print > "a" $1 ".txt", printf(...) >> name, print | "sort > b", system("rm " $1)."""
        found, others = options(call.args, "Ffvie", ("field-separator", "file", "assign", "include", "source"))
        texts, known, world = [], {}, call.world
        program = "\n".join([self.content(n, world) for n in found.get("f", []) + found.get("file", [])]) if has(found, "f", "file") else "".join(others[:1])

        def hold(m):  # texts first, so that no sign in them counts; comments and patterns between two / hold no name
            texts.append(ansi(m.group()[1:-1]))
            return "\x01%d\x01" % (len(texts) - 1) if m.group()[0] == '"' else "" if m.group()[0] == "#" else " 1 "
        flat = AWK_TEXTS.sub(hold, program.replace("\\\n", " "))

        def value(text):
            text = text.strip()
            while text[:1] == "(" and text[-1:] == ")":
                text = text[1:-1].strip()
            if re.search(r"[(?\[]", text):  # a function, a choice, an entry of a list
                return ANY
            return functools.reduce(joined, [texts[int(m.group(1))] if m.group(1) else known.get(m.group(), PART if m.group() in (
                "NR", "FNR", "NF") else ANY) for m in re.finditer(r"\x01(\d+)\x01|\$?\w+|\S", text)], "")
        known.update(parted(a) for a in found.get("v", []) + found.get("assign", []) + others[1:] if a is not True)
        for name, text in re.findall(r"\b([A-Za-z_]\w*)\s*=(?!=)([^;}\n]*)", flat):
            many = one_of([known[name], value(text)]) if name in known else value(text)
            known[name] = type(many)(many.strip("\n"))
        for m in re.finditer(r"\b(?:printf?|system)\b", flat):
            level, begin, sign, end = 0, m.end(), "", len(flat)
            self.clock.tick()
            for t in re.compile(r">>?|\|\|?&?|[();}\n]").finditer(flat, m.end()):
                level += {"(": 1, ")": -1}.get(t.group(), 0)
                if level == 0 and t.group() in (*";}\n", *[")"] * (m.group() == "system")):
                    end = t.start()
                    break
                if level == 0 and t.group()[0] in ">|" and t.group() != "||" and not sign:
                    begin, sign = t.end(), t.group()[0]
            if sign == ">":
                self.write(value(flat[begin:end]), world)
            elif sign or m.group() == "system":
                self.bash(value(flat[begin:end].strip().lstrip("(")), [world.copy(out="")], ANY, "awk")

    def p_pwd(self, call):
        return call.world.cwd + "\n"

    def p_basename(self, call):
        found, names = options(call.args, "s", ("suffix",))
        ending = last(found, "s", "suffix") or (names[1] if len(names) == 2 and not has(found, "a", "multiple") else "")

        def cut_off(name):
            name = base(name).replace(ANY, PART)
            return name[:-len(ending)] if ending and name.endswith(ending) and name != ending else name
        return in_lines([by_way(n, cut_off) for n in (names if has(found, "a", "multiple", "s", "suffix") else names[:1])])

    def p_dirname(self, call):
        def folder(name):
            head, sign, tail = name.rstrip("/").rpartition("/")
            return ANY if ANY in tail else head or sign or "."
        return in_lines([by_way(name, folder) for name in options(call.args)[1]])

    def p_realpath(self, call):
        found, names = options(call.args)
        if call.name == "readlink" and not has(found, "f", "e", "m", "canonicalize") or has(found, "relative-to", "relative-base"):
            return None
        return "".join(norm(self.place(n, call.world)) + "\n" for n in names)

    def p_mktemp(self, call):
        found, names = options(call.args, "p")
        folder = last(found, "p", "tmpdir") or (temp() if not names or has(found, "t", "tmpdir", "p") else "")
        path = self.place((folder + "/" if folder else "") + re.sub("X{3,}", PART, names[0] if names else "tmp.XXXX"), call.world)
        is_folder = has(found, "d", "directory")
        call.world.files[path] = FOLDER if is_folder else ""
        if is_folder and PART in path and exact(path.rpartition("/")[0]):
            self.fresh.append(path)
        return path + "\n"

    def made(self, top):
        """What this command has written below a folder so far, as paths below it. "" stands for the folder itself."""
        top, found = top.rstrip("/"), []
        for path in [norm(w.path) for w in self.found if w.kind == "write"]:
            if path == top or path.startswith(top + "/") and exact(path):
                found.append(path[len(top) + 1:])
        return found

    def walk(self, top, into=None, links=False):
        """Every file and folder below a folder, as (path below it, its name, how deep, whether it is a folder).

        into(name, how deep) says whether a folder that was just given is looked into; without it all are. links: it also goes where a link
        leads, but not round and round. After FILES of them, in all the folders of a command together, it ends with None: there is more.
        The files that the command itself has just made come last.
        """
        waiting = [("", 1, {os.path.realpath(top)} if links else None)]
        while waiting:
            below, depth, above = waiting.pop()
            try:
                with os.scandir(top + "/" + below if below else top) as entries:
                    entries = sorted(((e.name, e.is_dir(follow_symlinks=links)) for e in entries), reverse=True)
            except (OSError, ValueError):
                continue
            for name, folder in entries:
                self.clock.tick()
                self.seen += 1
                if self.seen > FILES:
                    yield None
                    return
                path = below + "/" + name if below else name
                yield path, name, depth, folder
                if folder and (into is None or into(name, depth)):
                    leads = {os.path.realpath(top + "/" + path)} if links else set()
                    if not links or not leads & above:
                        waiting.append((path, depth + 1, above | leads if links else None))
        for path in self.made(top):
            if path and not os.path.lexists(top + "/" + path):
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
                inside = sorted(set(os.listdir(path) + [n.partition("/")[0] for n in self.made(path) if n]))[:FILES]
            except (OSError, ValueError):
                inside = [PART]
            printed += "".join(n + "\n" for n in inside if n[:1] != "." or has(found, "a", "A"))
        self.mixed.update([printed] * has(found, *"trScuUXvf", "sort", "reverse"))
        return printed

    def p_grep(self, call):
        found, others = options(call.args, "eABCmfdDgtTjM", ("regexp", "file", "include", "exclude", "exclude-dir", "glob", "type", "max-count"))
        whats = [v for name in ("e", "regexp") for v in found.get(name, []) if v is not True]
        if not whats and not has(found, "f", "file", "files"):
            whats, others = others[:1], others[1:]
        if has(found, "q", "quiet", "silent"):
            return ""
        fixed, rg = has(found, "F", "fixed-strings") or call.all[0] == "fgrep", call.name in ("rg", "ag")
        if rg and has(found, "L"):  # there it says that links are followed
            found["follow"] = found.pop("L")
        whole = fixed or rg or has(found, "E", "P") or call.all[0] == "egrep"
        tests = [matcher(re.escape(line) if fixed else line, whole, has(found, "i"), has(found, "w"))
                 for what in whats for line in what.split("\n")]
        deep = has(found, "r", "R", "recursive") or rg and not call.stdin
        if has(found, "l", "files-with-matches", "L", "files-without-match", "files"):
            return self.holding(found, others or ["."], tests, call.world) if self.heard else None
        if has(found, "c", "count") and len(others) < 2 and not deep:
            return PART + "\n"
        if deep or len(others) > 1 or has(found, "n", "H", "o", "b", "c", "A", "B", "C") or None in tests or not tests:
            return None if deep or others else self.p_words(call)
        lines, turned = self.read_in(call, others).splitlines(), has(found, "v", "invert-match")
        return "".join(line + "\n" for line in lines if not exact(line) or len(line) > 2000 or any(t.search(line) for t in tests) != turned)

    def holding(self, found, tops, tests, world):
        """grep -l: the names of the files that hold a text."""
        printed, wanted, left = "", not has(found, "L", "files-without-match"), HEAVY
        found = {name: [as_typed(v) for v in values if v is not True] for name, values in found.items()}
        only = [v for name in ("include", "glob", "g") for v in found.get(name, []) if v[:1] != "!"]
        out = [v.strip("*/!") for name in ("exclude", "exclude-dir", "glob", "g") for v in found.get(name, []) if name[0] == "e" or v[:1] == "!"]
        for top in tops:
            path = self.place(top, world)
            entries = [("", base(path), 0, False)]
            if exact(path) and os.path.isdir(path):
                entries = self.walk(path, lambda name, _: name not in out + [".git"],
                                    has(found, "R", "S", "dereference-recursive", "follow"))
            for entry in entries:
                name, hit = top.rstrip("/") + "/" + (entry[0] if entry else SOME) if entry is None or entry[0] else top, None
                if entry and (entry[3] or entry[1] in out or only and entry[0] and all(
                        perhaps_fitting(entry[1], o.rpartition("/")[2]) is False for o in only)):
                    continue
                try:
                    left -= os.path.getsize(self.place(name, world)) if exact(name) else left
                    if left > 0 and None not in tests:
                        text = self.content(name, world)
                        hit = not tests or any(t.search(line[:2000]) for line in text.split("\n") for t in tests)
                except (OSError, ValueError):
                    pass
                printed += name + "\n" if hit in (wanted, None) else ""
        return printed

    def p_find(self, call):
        """find: each of its actions gets the files that are there and come to it, as find itself goes through its tests. What only a closer
        look can tell, such as -newer or what a program behind -exec says, may be so."""
        args, world, tops, wanted, actions, most, least, turned = list(call.args), call.world, [], [], [], 99, 0, False
        stays, links = False, "-follow" in args  # whether it leaves the folder that it looks at now alone, and goes where a link leads
        unsure = False  # whether it comes to this test at all
        first = "-depth" not in args and "-delete" not in args  # else it looks at a folder after all that is in it, and -prune does nothing
        begins = links  # whether it goes on where one of the folders that it is given is a link
        while args and re.fullmatch("-(?:[EHLPXdsx]+|O[0-9]?)", args[0]):
            links, first, begins = links or "L" in args[0], first and "d" not in args[0], begins or "H" in args[0]
            args.pop(0)
        while args and args[0][:1] not in ("-", "(", "!"):
            tops.append(args.pop(0))

        def act(*words):
            """An action, and the names that come to it."""
            actions.append((words, []))
            return lambda path, *_, hits=actions[-1][1]: hits.append(path) or (True if words[0] in ("-print", "-printf") else None)

        def shaped(form, path):
            """What -printf prints of a file: %p is its name, %f the last part of it, %h the folder, %P the name from where find began."""
            begun = next((t.rstrip("/") + "/" for t in tops or ["."] if path.startswith(t.rstrip("/") + "/")), path)
            told = {"%p": path, "%f": base(path), "%h": path.rpartition("/")[0] or ".", "%P": path[len(begun):], "%%": "%", "%l": ANY}
            return ansi(re.sub(r"%[-0-9.]*(?:[TAC].|.)", lambda m: told.get("%" + m.group()[-1] if m.group()[1:2] not in "TAC" else "", PART), form))

        def kind(path, folder):
            at = "" if folder else self.place(path, world)
            return "d" if folder else "l" if os.path.islink(at) and not (links and os.path.exists(at)) else "f"

        def prune(*_):
            return True

        def one():
            """One test or action, as a function of (path, name, whether it is a folder): True, False, or None for perhaps."""
            nonlocal most, least, turned
            self.clock.tick()
            a = args.pop(0)
            if a in ("!", "-not") and args:
                turned = not turned
                test, turned = one(), not turned
                return lambda *file: {True: False, False: True}.get(test(*file))
            if a == "(":
                test = either()
                del args[:1]
                return test
            if a in ("-exec", "-execdir", "-ok", "-okdir"):
                end = next((i for i, w in enumerate(args) if w == ";" or w == "+" and args[i - 1] == "{}"), len(args))
                words = args[:end + 1]
                del args[:end + 1]
                return act(*[a] * (a[-3:] == "dir"), *words) if words else lambda *_: None
            if a in ("-delete", "-print", "-print0", "-ls"):
                return act(a.rstrip("0"))
            if a == "-printf" and args:
                return act(a, args.pop(0))
            if a == "-prune":
                return prune
            if a in ("-true", "-false"):
                return lambda *_: a == "-true"
            if not re.match(r"-(?:i?name|i?path|i?wholename|i?lname|x?type|m..depth|i?regex|regextype|[acmB]?newer\w*|size|perm|user|group|[ug]id|links"
                            r"|inum|samefile|fstype|used|[macB](?:time|min)|fprint0?|fprintf|fls)\Z", a) or not args:
                return lambda *_: None
            value = as_typed(args.pop(0))
            if a[:2] == "-f" and a != "-fstype":
                self.write(value, world)
                del args[:a == "-fprintf"]
            elif a in ("-maxdepth", "-mindepth"):
                most, least = (number(value), least) if a == "-maxdepth" else (most, number(value) or 0)
                return lambda *_: True
            elif a == "-type":
                return lambda path, name, folder: kind(path, folder) in value.split(",")
            elif a.endswith(("name", "path")) and a != "-lname" and a != "-ilname":
                whole, same = not a.endswith("ename") and a.endswith("path") or "whole" in a, str.lower if a[1] == "i" else str
                wanted.extend([value] * (not whole and not turned))
                if not exact(value) or "\n" in value or same is str.lower and "[:" in value:  # what -i makes of [:upper:] is not the same everywhere
                    return lambda *_: None
                return lambda path, name, _: perhaps_fitting(same(path if whole else name), same(value))
            return lambda *_: None

        def both():
            """Tests one behind the other, up to -o or a ): the first one that says no ends it. A -prune in them holds only when all of them say
            yes, for GNU's find asks for names before it comes to it, wherever they stand."""
            tests = []
            while args and args[0] not in ("-o", "-or", ",", ")"):
                if args[0] in ("-a", "-and"):
                    args.pop(0)
                    continue
                tests.append(one())

            def test(*file):
                nonlocal stays, unsure
                said, before = True, (stays, unsure)
                for t in tests:
                    got = t(*file)
                    if got is False:
                        stays, unsure = before
                        return False
                    said = said and got
                    unsure = unsure or not said
                stays, unsure = bool(said) and (stays or prune in tests and first and not before[1]), before[1]
                return said
            return test

        def either():
            """Ways joined by -o, or by a comma: the first one that says yes ends it, but a comma goes on. Of what a comma joins the last
            one should count, but GNU's find does not always hold to that."""
            ways = [(None, both())]
            while args and args[0] in ("-o", "-or", ","):
                ways.append((args.pop(0), both()))

            def test(*file):
                nonlocal unsure
                said, earlier, before = False, False, unsure
                for sign, way in ways:
                    if sign == ",":
                        said, earlier = False, earlier or said is not False
                    if said is not True:
                        unsure = before or said is None
                        got = way(*file)
                        said = got if got or said is False else said
                unsure = before
                return None if earlier and said is False else said
            return test

        tests = []
        while args:
            tests.append(either())
            del args[:1]  # a ) that nothing has opened
        if not actions:
            if not self.heard:
                return None
            shown = act("-print")
            tests = [lambda *file, all_=tests: all(t(*file) is not False for t in all_) and shown(*file)]
        begun = []  # (what it begins with, what stands in front of all below it, its own name). GNU's takes one / away from the end,
        for top in tops or ["."]:  # a new Mac's too. An older one's takes none, and there a folder with a / behind it has no name
            bare = top[:-1] if top.endswith("/") else top
            begun += [(top, bare, base(top) or "/")] + ([(top, bare, ""), (top, top, "")] if MAC and bare and bare != top else [])
        for top, lead, own in begun:
            path = self.place(top, world)
            if not exact(path) or not os.path.lexists(path):
                for _, hits in actions:
                    hits += [lead + "/" + DEEP + "/" + name.replace("*", STAR).replace("?", ONE) for name in wanted or ["*"]]
                continue
            stays, folder = False, os.path.isdir(path) and (links or begins or top[-1:] == "/" or not os.path.islink(path))
            for test in tests if not least else ():
                test(top, own, folder)
            goes = folder and not stays and most != 0
            for entry in self.walk(path, lambda name, depth: not stays and (most is None or depth < most), links) if goes else ():
                if entry is None:
                    for _, hits in actions:
                        hits.append(lead + "/" + SOME)
                    break
                stays = False
                for test in tests if entry[2] >= least else ():
                    test(lead + "/" + entry[0], entry[1], entry[3])
        printed = ""
        for words, hits in actions:
            if words[0] == "-delete":
                for hit in hits:
                    self.write(hit, world, "gone")
            elif words[0] in ("-print", "-ls"):
                printed += "".join(hit + "\n" for hit in hits)
            elif words[0] == "-printf":
                printed += "".join(shaped(words[1], hit) for hit in hits)
            elif words[0] in ("-execdir", "-okdir"):  # it runs in the folder of each file
                for hit in hits:
                    there = world.copy()
                    there.cwd = self.place(hit.rpartition("/")[0] or ".", world)
                    printed += self.process([arg(w.replace("{}", "./" + base(hit))) if "{}" in w else w for w in words[1:]
                                             if w not in (";", "+")], there, None) or ""
            elif words[-1] == "+":
                printed += self.process([a for w in words[:-1] for a in ([arg(h) for h in hits] if w == "{}" else [w])], world, None)
            else:
                printed += self.each(list(words[:-1] if words[-1] == ";" else words), hits, "{}", world)
        self.mixed.add(printed)
        return printed

    # ---- programs that write, move and delete

    def p_write(self, call):
        """Programs whose arguments are files that they write, but for those that only look then."""
        found, names = options(call.args, "drstTlS" if call.name in ("touch", "truncate") else "", ("date", "reference", "size", "config"))
        looks = has(found, "check", "diff", "version", "stdout", "l", "t") or has(found, "c") and call.name not in ("touch", "truncate", "ex", "vi", "vim")
        if not looks and (call.name not in ("prettier", "clang-format", "yq") or has(found, "w", "i", "write", "inplace")):
            for name in names:
                self.write(name, call.world, "write", self.folder(name, call.world))
        return ""

    def p_tee(self, call):
        found, names = options(call.args)
        for name in names:
            self.write(name, call.world)
            self.keep(name, call.stdin or "", call.world, has(found, "a", "append"))
        return call.stdin or "" if call.name == "tee" else ""

    def p_rm(self, call):
        found, names = options(call.args)
        for name in names:
            self.write(name, call.world, "gone", has(found, "r", "R", "recursive") or call.name == "trash")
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
        """cp, mv, ln, install, rsync: the last argument, or -t, says where to."""
        if call.name in ("robocopy", "xcopy"):  # their options begin with a /, in Git Bash with two
            return self.write(([a for a in call.args if not re.match(r"//?[A-Za-z][\w:+-]*\Z", a)] + ["", ""])[1], call.world, "write", True)
        found, names = options(call.args, {"install": "tSmogZ", "rsync": "efTBM"}.get(call.name, "tS"),
                               ("target-directory", "suffix", "mode", "owner", "group", "exclude", "include", "filter", "rsh"))
        if call.name == "install" and has(found, "d", "directory"):
            return self.p_mkdir(Call("mkdir", ["mkdir"] + names, call.world, None))
        if call.name == "ditto" and has(found, "c", "x"):  # into an archive, or out of one
            return self.write("".join(names[1:][-1:]) + ("/" + SOME) * has(found, "x"), call.world)
        self.links = self.links or call.name == "ln" or call.name == "cp" and has(found, "l", "link", "s", "symbolic-link") or has(found, "link-dest")
        into = last(found, "t", "target-directory") if call.name != "rsync" else None
        if into is None and len(names) < 2 or call.name == "rsync" and has(found, "n", "dry-run"):
            if call.name == "ln" and names:
                self.write(base(names[0]), call.world)
            elif names and not exact(names[0]):  # it may be more than one word: cp $(head -1 pairs.txt)
                self.write(names[0], call.world)
            return ""
        sources, to = (names, into) if into is not None else (names[:-1], names[-1])
        many = into is not None or len(sources) > 1
        if MAC and base(call.all[0]) == "cp":  # its own takes what is in `folder/`, and not the folder
            sources = [s + "." if s[-1:] == "/" else s for s in sources]
        if call.name in ("ditto", "rsync"):  # what is in the folder goes, and not the folder
            files = [isinstance(call.world.files.get(at), str) or os.path.isfile(at) for at in (self.place(s, call.world) for s in sources)]
            sources = [s.rstrip("/") + "/." if s[-1:] == "/" or call.name == "ditto" and not file else s for s, file in zip(sources, files)]
        if has(found, "parents"):  # the folders in a name come along
            for source in sources:
                self.copied([source], to.rstrip("/") + "/" + source.lstrip("/"), call.world, False, False, has(found, "r", "R", "a", "recursive", "archive"), True)
            return ""
        self.copied(sources, to, call.world, many, call.name == "mv",
                    call.name in ("mv", "rsync", "ditto") or has(found, "r", "R", "a", "recursive", "archive"), has(found, "T", "no-target-directory"))
        if any(name.startswith("del") for name in found):  # rsync --delete
            self.write(to, call.world, "gone", True)
        return ""

    def copied(self, sources, to, world, into, moved, deep, exactly=False):
        """Files or folders are copied or moved. into: to is a folder for sure. deep: a folder goes with all that is in it."""
        sources, to = [self.slashes(s) for s in sources], self.slashes(to)
        inside = not exactly and (into or self.folder(to, world) or any(STAR in base(s) for s in sources))
        for source in sources:
            at, tree = self.place(source, world), deep and (self.folder(source, world) or not exact(source))
            name = base(source) if base(source) not in (".", "..", "") else ""
            self.taken.append(at)
            targets = [to.rstrip("/") + "/" + name if inside and name else to]
            if not inside and not exact(to) and not exactly:  # it may be a folder
                targets.append(to.rstrip("/") + "/" + name)
            if inside and not self.folder(to, world):  # of a pattern perhaps one file is left, and then it is no folder
                targets.append(to)
            if moved:
                self.write(source, world, "gone", tree)
            for target in targets:
                self.write(target, world, "write", tree, at if tree else None)
                if not tree and isinstance(world.files.get(at), str):
                    self.keep(target, world.files[at], world)

    def p_dd(self, call):
        for a in call.args:
            self.write(parted(a)[1] if a.startswith("of=") else "", call.world)
        return ""

    def p_sed(self, call):
        args = []
        for a in call.args:  # a Mac's own takes the word behind -i for the ending of what it keeps, and '' for: keep nothing. GNU's for a file
            if args and re.fullmatch(r"-[aEHlnrsuz]*[iI]", args[-1]) and re.fullmatch(r"(?:\.[^/\s]*)?", a) and not (a and self.is_there(a, call.world)):
                args[-1] = arg(args[-1] + a)
            else:
                args.append(a)
        found, others = options(args, "efl", ("expression", "file", "line-length"), glued="iI")
        scripts = [v for name in ("e", "expression") for v in found.get(name, []) if v is not True]
        if not scripts and not has(found, "f", "file"):
            scripts, others = others[:1], others[1:]
        for script in scripts:
            for name in re.findall(r"(?m)(?:^[\d,$]*|/[gpiI]*)w\s+(\S+)$", script):
                self.write(name, call.world)
        if has(found, "i", "I", "in-place"):
            kept = last(found, "i", "I", "in-place")  # -i.bak: the file as it was stays under that name
            for name in others:
                self.write(name, call.world)
                self.write(name + kept if kept and "*" not in kept else "", call.world)
                call.world.files.pop(self.place(name, call.world), None)
            return ""
        text, script, steps = self.read_in(call, others), "\n".join(scripts), []
        while script and len(script) < 500 and len(text) < 20000 and not has(found, "n"):  # s/a/b/;s/c/d/: one behind the other
            m = SWAP.match(script)
            test = matcher(m.group(2), has(found, "E", "r"), "I" in m.group(4)) if m else None
            if not test:
                break
            steps.append((test, m))
            script = script[m.end():]
        if steps and not script and all(len(line) < 2000 for line in text.split("\n")):
            for test, m in steps:
                def by(hit, to=m.group(3)):  # & is what was found, \1 a part of it
                    return re.sub(r"\\(.)|&", lambda k: hit.group() if k.group() == "&" else hit.group(int(k.group(1))) or "" if k.group(1).isdigit() else
                                  {"n": "\n", "t": "\t"}.get(k.group(1), k.group(1)), to)
                text = "\n".join(swapped(test, by, line, "g" not in m.group(4)) for line in text.removesuffix("\n").split("\n")) + "\n"
            return text
        return self.p_words(call)

    def patched(self, text, folder, world, strip, counts=lambda path: True):
        """The files that a patch changes, by the names in it. strip: how many folders in front of them do not count. counts(path) says
        whether one of them is touched at all."""
        names = re.findall(r"(?m)^(?:\+\+\+|---) ([^\t\r\n]+)|^rename (?:from|to) (.+)$", text)
        names = [moved or "/".join(name.strip().split("/")[strip:]) for name, moved in names if name.strip() != "/dev/null"] or [SOME] * (ANY in text or SOME in text)
        for path in dict.fromkeys(folder.rstrip("/") + "/" + name for name in names):
            self.write(path if counts(path) else "", world)

    def p_patch(self, call):
        found, others = options(call.args, "iopdrBDFVYzg", ("input", "output", "strip", "directory"))
        inside, source = last(found, "d", "directory"), last(found, "i", "input") or "".join(others[1:2])
        text = self.content(source, call.world) if source else call.stdin or ANY
        target = last(found, "o", "output") or "".join(others[:1])
        if target:
            self.write(target, call.world)
        elif not has(found, "dry-run"):
            self.patched(text, self.place(inside, call.world) if inside else call.world.cwd, call.world, number(last(found, "p", "strip")) or 0)
        return None

    def p_tar(self, call):
        """tar and unzip. What an archive holds is not looked up: without names behind it anything may come out below the folder."""
        tar, args = call.name != "unzip", list(call.args)
        if tar and args and args[0][:1] != "-":  # tar xzf name
            args[0] = arg("-" + args[0])
        found, names = options(args, "fCTXbIgHKN" if tar else "dxP", ("file", "directory", "exclude", "files-from", "exclude-from",
                                                                        "strip-components"))
        source, folder = last(found, "f", "file") if tar else "".join(names[:1]), last(found, "C", "directory", "d") or "."
        if has(found, "x", "extract", "get") and not has(found, "O", "to-stdout") if tar else source and not has(found, "l", "t", "p", "v", "Z", "z"):
            for name in names[not tar:] if not has(found, "strip-components") and names[not tar:] else [SOME]:
                self.write(folder.rstrip("/") + "/" + name, call.world, "write", name != SOME)
        elif tar and source and source != "-" and has(found, "c", "create", "r", "append", "u", "update"):
            self.write(source, call.world)
        return None

    def p_picture(self, call):
        """Programs that make a picture, a film or a sound of others: the last word is the file."""
        name = call.args[-1] if call.args else "-"
        if name[:1] != "-" and call.args[-2:-1] != ["-i"] and call.args[0] != "identify" and ":" not in name[2:]:
            self.write(name, call.world)
        return None

    def p_net(self, call):
        """curl, wget and other programs that talk to servers."""
        curl, world = call.name == "curl", call.world
        found, others = options(call.args, "AbcCdDeEFhHKmoPQrtTuUwxXyYz" if curl else "OPoaeUtTwQAR", (
            "output", "output-dir", "dump-header", "cookie-jar", "output-document", "directory-prefix", "output-file", "data", "header", "request", "url",
            "user"))
        self.api("\n".join(call.args) + "\n" + (call.stdin or ""))
        into = last(found, "output-dir", *([] if curl else ["P", "directory-prefix"]))
        into = into.rstrip("/") + "/" if into else ""
        for name in ("o", "output", "D", "dump-header", "c", "cookie-jar") if curl else ("O", "output-document", "o", "output-file", "a"):
            for value in found.get(name, []):
                if value not in (True, "-", "%"):
                    self.write((into if curl and name in ("o", "output") else "") + value, world)
        if has(found, "O", "remote-name") if curl else call.name == "wget" and not has(found, "O", "output-document", "spider"):
            for url in others:
                self.write(into + (base(url.partition("?")[0]) or PART), world)
        return None

    def api(self, text):
        """Note a request to the dashboard's addresses for what only the person records."""
        self.calls += [found for found in dict.fromkeys(API.findall(text)) if found not in self.calls]

    def p_dotnet(self, call):
        """dotnet writes project files when it adds or removes a package or a project, or makes a new one, and code when it formats it. The
        program that it runs is a game's simulation, which writes its sample tape and the round that its stand-in has played."""
        for a in call.args:
            self.write(a.partition("=")[2] if a.startswith(("--record-sample=", "--play=")) else "", call.world)
        args = call.args[:call.args.index("--")] if "--" in call.args else call.args  # what stands behind it is for the program that runs
        found, others = options(args, "onfrpcv", ("output", "name", "framework", "version", "project", "configuration", "source", "include"))
        verb, there = (others or [""])[0], next((o for o in others[1:] if o not in ("add", "remove", "package", "whitespace", "style")), "")
        if verb == "new" and others[1:2] and others[1] not in ("list", "search", "install", "uninstall", "update", "details"):
            folder = last(found, "o", "output") or last(found, "n", "name") or "."
            self.write(folder.rstrip("/") + "/x." + (there if there in ("gitignore", "editorconfig") else "sln" if there[:1] == "s" else "csproj"),
                       call.world)
        elif verb in ("add", "remove", "package", "reference") and len(others) > 1 or verb == "sln" and has(dict.fromkeys(others), "add", "remove"):
            self.write(there if there.endswith(("proj", ".sln")) else (there if self.folder(there, call.world) else ".") + "/x.csproj", call.world)
        elif verb == "format" and not has(found, "verify-no-changes", "h", "help"):
            folder = ((there.rpartition("/")[0] if there.endswith(("proj", ".sln")) else there) or ".").rstrip("/")
            m = re.search(r"(?m)^--include[=:\n]((?:(?!-).+\n?)+)", "\n".join(args))  # one name or more, up to the next option
            for name in m.group(1).split() if m else (folder + "/x.cs", folder + "/Assets/Tests/(every file, for want of --include).cs"):
                self.write(name, call.world)
        elif verb in ("build", "publish", "pack") and has(found, "o", "output"):
            self.write(last(found, "o", "output").rstrip("/") + "/x.dll", call.world)
        return None


# ---------------------------------------------------------------- git

NETWORK = re.compile(r"(?i)https?://[^\s'\"]*/api/|urlopen|urllib|http\.(?:client|request)|requests\.\w+\(|socket|fetch\(|axios|net::|lwp|curl|"
                     r"httpclient")


class Repository(Programs):
    """What git does to files, and what it is asked for."""
    # Settings that lead a fetch or a push elsewhere, or start a program
    LEADS = re.compile(r"(?i)(?:url|remote|include|includeif|http|alias|core\.(?:sshcommand|gitproxy|hookspath|fsmonitor))(?:\.|=|\Z)")

    def ask(self, cwd, *args, given=(), paths=()):
        """What git itself answers to a question that changes nothing, else None. given: words of the command, so no option may be among
        them: it could make git write a file."""
        if not exact(cwd) or not exact("".join([*args, *given, *paths])) or any(g[:1] == "-" for g in given) or self.asked > 9:
            return None
        self.asked += 1
        import subprocess  # here: most commands ask git nothing, and it takes long to load
        try:
            done = subprocess.run(
                ["git", "--no-optional-locks", "-c", "core.quotepath=off", "-c", "core.fsmonitor=false", *args, *given, "--", *paths], cwd=cwd,
                timeout=2, stdin=subprocess.DEVNULL, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                env=dict(os.environ, LC_ALL="C", LANGUAGE="", GIT_TERMINAL_PROMPT="0", GIT_PAGER="", GIT_EXTERNAL_DIFF=""))
        except (OSError, ValueError, subprocess.SubprocessError):
            return None
        return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None

    def top(self, cwd):
        """The folder of the repository that a folder lies in, else None."""
        while exact(cwd) and cwd.rpartition("/")[0] not in ("", cwd):
            if os.path.exists(cwd + "/.git"):
                return cwd
            cwd = cwd.rpartition("/")[0]
        return None

    def back(self, paths, world, commits=()):
        """git puts files back as a commit holds them: those below these paths that are not like that already."""
        for path in paths:
            answer = self.ask(world.cwd, "diff", "--name-only", "-z", given=commits, paths=[path])
            top = self.top(world.cwd)
            self.write(path, world, "git", True, None, None if answer is None or not top else tuple(top + "/" + n for n in answer.split("\0") if n))

    def p_git(self, call):
        args, world, sets = list(call.args), call.world.copy(out=""), False
        while args and args[0][:1] == "-":
            self.clock.tick()
            a, _, value = args.pop(0).partition("=")
            if a in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env") and not value and args:
                value = args.pop(0)
            sets = sets or a in ("-c", "--config-env") and bool(self.LEADS.match(value))
            if a in ("-C", "--work-tree"):
                world.cwd = norm(self.place(value, world))
        if not args:
            return None
        sub, rest = args[0], args[1:]
        self.moves, self.message, self.sets = False, None, sets
        printed = getattr(self, "git_" + re.sub(r"\W", "_", sub), lambda *_: None)(rest, world, call.stdin)
        for a, value in zip(rest, rest[1:] + [""]):  # diff, log, archive and many others write a file when they are told to
            if a == "--output" or a.startswith("--output=") or a == "-o" and sub in ("archive", "format-patch"):
                self.write(a[9:] or value, world)
        self.gits.append(Git(sub, rest, self.moves, self.message, self.sets))
        return printed

    def git_config(self, args, world, stdin):
        """With a name alone it reads, and with a value behind it writes. git takes the beginning of an option for the whole."""
        found, words = options(args, "ft", ("file", "blob", "type", "default", "value", "url", "comment"))
        reads = "l" in found or words[:1] in (["get"], ["list"]) or any(name.startswith(("get", "list")) for name in found)
        self.sets = self.sets or not reads and (len(words) > 1 or words == ["edit"]) or "e" in found or any(
            name.startswith(("ad", "un", "rem", "ren", "rep", "ed")) for name in found)

    def git_remote(self, args, world, stdin):
        self.sets = self.sets or options(args)[1][:1] in (["add"], ["set-url"], ["rename"], ["remove"], ["rm"], ["set-branches"])

    def git_checkout(self, args, world, stdin):
        at = args.index("--") if "--" in args else None
        found, others = options(args[:at], "bB", ("orphan",))
        paths = args[at + 1:] if at is not None else []
        if has(found, "b", "B", "orphan", "detach"):
            self.moves = True
        elif at is None and others and (STAR in others[0] or DEEP in others[0] or others[0] == "." or os.path.lexists(self.place(others[0], world))):
            paths, others = others, []
        elif at is None:
            paths = others[1:]
        if not paths and others and others[0] not in ("HEAD", "@"):
            self.moves = True
        if has(found, "f", "force") and not paths:
            paths = [self.top(world.cwd) or "."]
        self.back(paths, world, others[:1])

    def git_clone(self, args, world, stdin):
        others = options(args, "bcjou", ("branch", "config", "depth", "jobs", "origin", "reference", "filter"))[1]
        if others:
            name = others[1] if others[1:] else re.sub(r"\.git\Z", "", base(others[0]))
            self.p_mkdir(Call("mkdir", ["mkdir", "--", name], world, None))
            self.write(name if not os.path.exists(self.place(name, world)) else "", world, tree=True)

    def git_switch(self, args, world, stdin):
        self.moves = True
        self.git_read_tree(args, world, stdin, ("f", "force", "discard-changes"))

    def git_read_tree(self, args, world, stdin, flags=("reset",)):
        """switch and read-tree throw away what is not committed only when they are told to, and read-tree only with -u."""
        found = options(args)[0]
        if has(found, *flags) and ("f" in flags or has(found, "u")):
            self.back([self.top(world.cwd) or "."], world, ["HEAD"])

    def git_checkout_index(self, args, world, stdin):
        found, paths = options(args, "", ("prefix",))
        if has(found, "f", "force") and not has(found, "prefix"):  # --prefix=<folder>/ puts the files elsewhere
            self.back(["."] if has(found, "a", "all") else paths, world)

    def git_restore(self, args, world, stdin):
        found, paths = options(args, "s", ("source",))
        if not has(found, "S", "staged") or has(found, "W", "worktree"):
            source = last(found, "s", "source")
            self.back(paths, world, [source] if source else ["HEAD"] if has(found, "S", "staged") else [])

    def git_reset(self, args, world, stdin):
        found, others = options(args)
        if has(found, "hard", "merge", "keep"):
            self.back([self.top(world.cwd) or "."], world, others[:1] or ["HEAD"])

    def git_stash(self, args, world, stdin):
        """push takes the changes of every file away. What pop and apply bring in was written before, and was judged then."""
        if not args or args[0][:1] == "-" or args[0] in ("push", "save"):
            paths = args[args.index("--") + 1:] if "--" in args else []
            self.back(paths or [self.top(world.cwd) or "."], world, ["HEAD"])

    def git_clean(self, args, world, stdin):
        found, paths = options(args, "e", ("exclude",))
        if has(found, "f", "force") and not has(found, "n", "dry-run"):
            answer = self.ask(world.cwd, "clean", "--dry-run", *["-" + letter for letter in "dxX" if has(found, letter)], paths=paths)
            for path in paths or ["."] if answer is None else re.findall(r'(?m)^Would remove "?(.*?)"?$', answer):
                self.write(path, world, "gone", True)

    def git_rm(self, args, world, stdin):
        """Also with --cached: the file stays, but the next commit no longer holds it."""
        found, paths = options(args)
        for path in paths if not has(found, "n", "dry-run") else []:
            if re.search(r"[*?\[]", path):  # git fills that in itself, in every folder below
                for name in (self.ask(world.cwd, "ls-files", "-z", paths=[path]) or SOME).split("\0"):
                    self.write(name, world, "gone")
            self.write(path, world, "gone", has(found, "r"))

    def git_mv(self, args, world, stdin):
        names = options(args)[1]
        if len(names) > 1:
            self.copied(names[:-1], names[-1], world, len(names) > 2, True, True)

    def git_worktree(self, args, world, stdin):
        for path in options(args)[1][1:] if args[:1] == ["remove"] else []:
            self.write(path, world, "gone", True)

    def git_am(self, args, world, stdin):
        """Like apply, from the top of the repository."""
        self.git_apply(args, world, stdin, True)

    def git_apply(self, args, world, stdin, everywhere=False):
        """The names in a patch that git made count from the top of the repository, wherever it is applied, and those outside the folder that
        git is started in are left out. In any other patch they count from that folder."""
        found, others = options(args, "pC", ("directory", "exclude", "include", "whitespace"))
        if has(found, "check", "stat", "numstat", "summary") and not has(found, "apply"):
            return
        text, strip = self.read_in(Call("cat", ["cat"], world, ANY if stdin is None else stdin), others), number(last(found, "p"))
        top, folder = self.top(world.cwd) or world.cwd, last(found, "directory")
        only, out = [[as_typed(v) for v in found.get(name, []) if v is not True] for name in ("include", "exclude")]
        whole = bool(re.search("(?m)^diff --git ", text))
        if only and not whole and ANY in text:  # what is in it nobody knows, but no more than these are touched
            text, whole = "".join("+++ a/%s\n" % o for o in only), True

        def counts(path):
            name = path[len(top) + 1:]
            here = everywhere or path.startswith(world.cwd.rstrip("/") + "/")
            return here and (any(fitting(name, o) for o in only) or not only and not any(fitting(name, o) for o in out))
        self.patched(text, top + "/" + folder if folder else top if whole else world.cwd, world, 1 if strip is None else strip, counts)


    def said(self, args, world, stdin):
        """commit, tag, merge, notes: the text that goes with it."""
        found, _ = options([a for a in args if a not in ("add", "append")], "mFCcSutX", ("message", "file", "trailer", "author", "date", "fixup",
                                                                                          "squash"))
        texts = [v for name in ("m", "message", "trailer") for v in found.get(name, []) if v is not True]
        texts += [stdin or "" if name == "-" else self.content(name, world)
                  for name in found.get("F", []) + found.get("file", []) if name is not True]
        self.message = "\n\n".join(re.sub(r"\A([\w-]+)=", r"\1: ", t) for t in texts)

    git_commit = git_tag = git_merge = git_notes = said

    def git_diff(self, args, world, stdin, sub=("diff",)):
        """What comes behind it may go on with the names (--name-only), or apply the patch: there only the names of its files matter."""
        if not self.heard:
            return None
        at, only = args.index("--") if "--" in args else len(args), "--name-only" in args
        flags, others = [a for a in args[:at] if a in ("--cached", "--staged", "-z")], [a for a in args[:at] if a[:1] != "-"]
        names = [a for a in others if at == len(args) and os.path.lexists(self.place(a, world))]  # without a -- git finds out itself what is a file
        others = [a for a in others if a not in names]
        other = any(a.startswith(("--stat", "--name", "--num", "--short", "--raw", "--rel", "--word")) for a in args)
        if not only and (other or ":" in "".join(others)):
            return None
        found = self.ask(world.cwd, *sub, "--name-only", *flags, given=others, paths=names + [as_typed(a) for a in args[at + 1:]])
        if only or not found:
            return found or (SOME + "\n" if only or found is None else "")
        return "".join("diff --git a/{0} b/{0}\n--- a/{0}\n+++ b/{0}\n".format(name) for name in found.split("\n") if name) + ANY + "\n"

    def git_show(self, args, world, stdin):
        return self.git_diff(args, world, stdin, ("show", "--format="))

    def git_ls_files(self, args, world, stdin):
        flags = [a for a in args if a in ("-z", "-m", "-o", "-c", "--others", "--modified", "--cached", "--exclude-standard")]
        others = options(args)[1]
        return self.ask(world.cwd, "ls-files", *flags, paths=[as_typed(o) for o in others]) or SOME + "\n" if self.heard else None

    def git_grep(self, args, world, stdin):
        """A * in a name behind -- stands for the files in all folders below."""
        at, names = args.index("--") if "--" in args else len(args), []
        for name in map(as_typed, args[at + 1:]):
            plain, sign, _ = re.sub(r"[?\[]", "*", name).partition("*")
            names += [(plain.rpartition("/")[0] or ".") if sign else name] + ["--include=" + base(name)] * bool(sign)
        return self.p_grep(Call("grep", [arg("grep"), arg("-r")] + [arg(a) for a in args[:at] + names if a != "--cached"], world, None))

    def git_rev_parse(self, args, world, stdin):
        if "--show-toplevel" in args:
            return (self.top(world.cwd) or ANY) + "\n"
        return None if any(a[:2] == "--" and a != "--short" for a in args) else PART + "\n"

    def counted(self, args, world, stdin):
        return PART + "\n"

    git_rev_list = git_merge_base = git_describe = git_hash_object = git_write_tree = counted


# ---------------------------------------------------------------- programs written into a command

BEHIND = re.compile(r"\s*[$\w.]+\s*[+.]\s*(['\"`])([^'\"`\n]{1,300})\1")  # a name and, joined to it, a text
QUOTED = re.compile(r"(?s)\"((?:[^\"\\\n]|\\.)*)\"|'((?:[^'\\\n]|\\.)*)'|`((?:[^`\\]|\\.)*)`")
PATHLIKE = re.compile(r"(?:[A-Za-z]:)?[\w.~@+\ue000-\ue005 -]*(?:[/\\][\w.~@+\ue000-\ue005 -]*)*")
# Calls that write, move or delete in JavaScript, Ruby, Perl, PHP and Lua. Behind each stand the files, or the way to open one.
CHANGES = re.compile(
    r"\b(?P<both>rename(?:Sync)?|copyFile(?:Sync)?|cpSync|moveSync|FileUtils\.(?:mv|cp|cp_r|copy|move|install|ln_s\w*)|os\.rename|File\.rename)\s*[( ]"
    r"|\b(?P<one>(?:write|append)File(?:Sync)?|createWriteStream|unlink(?:Sync)?|rm(?:dir)?Sync|truncate(?:Sync)?|file_put_contents|"
    r"File\.(?:write|binwrite|delete|unlink|truncate)|IO\.(?:bin)?write|FileUtils\.(?:rm\w*|touch|remove\w*)|os\.remove|fs\.rm)\s*[( ]"
    r"|\b(?P<open>File\.(?:open|new)|fopen|io\.open|openSync|open)\s*[( ]")
_TEXT = r"(?:\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\$]|\\.)*`)"  # one in quotes
_HELD = re.compile(r"(?<![\w.])([$@]?[A-Za-z_]\w*)\s*=\s*(%s)(?=\s*(?:[;,)\n]|\Z))" % _TEXT)  # const p = 'a/b';
_NAMED = re.compile(_TEXT + r"|`(?:[^`\\]|\\.)*`|(?<![\w.$@])([$@]?[A-Za-z_]\w*)(?!\w|\s*=[^=])")
_JOINED = re.compile((r"((?:\b(?:path|File|posix)|\brequire\(@\))\.(?:join|resolve)\(\s*)(@)\s*,\s*(@)|(@)\s*[+.]\s*(@)"
                      r"|@|`(?:[^`\\]|\\.)*`").replace("@", _TEXT))
SHELLS = re.compile(r"\b(?:execSync|exec|system|spawnSync|spawn|shell_exec|passthru|popen|os\.execute|execFileSync)\s*[( ]\s*")


class Inline(Repository):
    """Programs of other languages that stand in the command itself."""

    def p_python(self, call):
        args, world = call.args, call.world
        while args and short(args[0]) == "python":  # $(which python3 || echo python) prints one of them
            args = args[1:]
        while args and args[0][:1] == "-" and args[0] != "-":
            self.clock.tick()
            a, args = args[0], args[1:]
            m = re.match(r"-[a-zA-Z]*?([cmWX])(.*)", a, re.S) if a[:2] != "--" else None
            if m:
                value, args = (m.group(2), args) if m.group(2) else ((args or [""])[0], args[1:])
                if m.group(1) == "c":
                    return self.python(value, [arg("-c")] + args, world, "python -c")
                if m.group(1) == "m":
                    return self.module(value, args, call)
        if not args or args[0] in ("-", "/dev/stdin"):
            return self.python(call.stdin, args or [arg("-")], world, "a program that python reads")
        tool = self.tool(args[0], world)
        if tool:
            self.start(tool, args, world)
            return None
        text = world.files.get(self.place(args[0], world))
        if not isinstance(text, str) or text.strip() == ANY:
            return self.unseen(args[0], world)
        return self.python(text, args, world, "a file that this command writes")

    def module(self, name, args, call):
        """python -m name."""
        path = name.replace(".", "/") + ".py"
        tool = self.tool(path, call.world) or self.tool("tools/" + path, call.world)
        if tool:
            self.start(tool, [arg(path)] + args, call.world, "python -m")
        elif name == "json.tool":
            for target in options(args, long=("indent",))[1][1:2]:
                self.write(target, call.world)
        elif name in ("black", "zipfile", "tarfile") and args:
            return self.p_write(Call(name, [arg(name)] + args[-1:], call.world, None)) if "-l" not in args else None
        return None

    def python(self, text, argv, world, inside):
        """A program of Python, followed through its syntax tree; one that cannot be parsed is searched as text."""
        if not text or text is FOLDER or text in self.running:  # it starts itself once more
            return ""
        if text.strip() == ANY:
            self.trouble.append("the text of %s is not known before it runs" % inside)
            return None
        before, self.inside = self.inside, inside
        self.running.append(text)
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
            self.running.pop()
            self.inside = before
        return None

    def p_language(self, call):
        """node, bun, ruby, perl, php, lua: a text behind -e, a file that this command wrote, or what comes in. -i: it changes the files."""
        args, texts, world, change = list(call.args), [], call.world, False
        while args and args[0][:1] == "-" and args[0] != "-":
            self.clock.tick()
            a = args.pop(0)
            if a in (("-l", "--syntax-check") if call.name == "php" else ("--check", "-c", "-wc", "-cw")):  # it only looks whether that can be read
                return None
            change = change or call.name in ("perl", "ruby") and bool(re.match(r"-[a-hj-z0-9]*i", a))
            if re.match(r"-\w*[eE]\Z|--eval\Z|--print\Z", a) or a == ("-r" if call.name == "php" else "-p" if call.name in ("node", "bun") else "-e"):
                texts.append(args.pop(0) if args else "")
            elif a in ("-r", "--require", "--import") or call.name == "php" and a in ("-c", "-d"):
                args[:1] = []
        for name in args if change else ():
            self.write(name, world)
        if not texts and not change:
            texts = [call.stdin or "" if args[:1] in ([], ["-"]) else world.files.get(self.place(args[0], world))]
        for text in texts:
            if isinstance(text, str) and text.strip() == ANY and not args:
                self.trouble.append("the program that %s runs is not known before it runs" % call.name)
            elif isinstance(text, str):
                before, self.inside = self.inside, call.name + " -e"
                self.searched(text, world, args)
                self.inside = before
            elif text is None:
                self.unseen(args[0], world)
        return None

    def searched(self, text, world, more=()):
        """A program in a language that is not followed: the files that its writing calls name, or every path in it and in its arguments."""
        if API.search(text) and NETWORK.search(text):
            self.api(text)
        blind, text = False, self.filled(text) if CHANGES.search(text) or SHELLS.search(text) else text
        for m in CHANGES.finditer(text):
            self.clock.tick()
            given, verb = self.literals(text, m.end()), m.group("both") or m.group("one")
            if m.group("open"):  # open(name, "w"), and Perl's open(F, ">", name) and open(F, ">name")
                way = re.search(r"['\"](\+?>+|[wax][bt+]*|r\+)(?::\w+)?(?=['\"\w./])([^'\"]*)['\"](?:\s*,\s*['\"]([^'\"]+))?", text[m.end():m.end() + 300].split(";")[0])
                if way and way.group(1)[0] in "wrax":
                    given, blind = given[:1], blind or not given or given[0] == way.group(1)
                else:
                    given = [way.group(2) or way.group(3) or ANY] if way else []
                self.write(given[0] if given else "", world)
            elif m.group("both") and len(given) > 1:
                self.copied(given[:1], given[1], world, False, not re.search("(?i)cop|cp|ln|install", verb), True, "Utils" not in verb)
            elif given and not m.group("both"):
                self.write(given[0], world, "gone" if re.search("unlink|rm|delete|remove", verb) else "write", self.folder(given[0], world))
            else:
                blind, behind = True, BEHIND.match(text, m.end())
                if behind and m.group("one"):  # d + "/tests/a.cs" is judged as if d were here
                    self.write(behind.group(2).lstrip("/"), world)
        for m in SHELLS.finditer(text):
            given = self.literals(text, m.end())
            if len(given) > 1 and (" " not in given[0] or re.match(r"[^\[;\n]*,\s*\[", text[m.end():])):  # a program and its arguments
                self.process([arg(g) for g in given], world.copy(out=""), None)
            elif given:
                self.bash(given[0], [world.copy(out="")], None, "a program")
        if blind:
            self.named_in([m.group(1) or m.group(2) or m.group(3) or "" for m in QUOTED.finditer(text)] + list(more), world)

    def filled(self, text):
        """A program with each name's text in the place of the name, and with 'a' + 'b' and path.join('a', 'b') as one text. A name that is
        given two texts stays as it is: then every path in the program counts."""
        text = re.sub(r"\b(?:__dirname|__DIR__|process\.cwd\(\)|Dir\.pwd)", "'.'", text)
        for _ in range(4):  # a name may be made of others
            self.clock.tick()
            held, before = set(_HELD.findall(text)), text
            often = collections.Counter(name for name, _ in held)
            held = {name: value for name, value in held if often[name] == 1}

            def put(m):
                return held.get(m.group(1), m.group()) if m.group(1) else re.sub(r"[$#]\{(\w+)\}|(\$\w+)", lambda v: held.get(
                    v.group(1) or v.group(2), " %s " % v.group())[1:-1], m.group())

            def join(m):
                start, a, b, c, d = m.groups()
                return start + a[:-1] + "/" + b[1:-1] + a[0] if start else c[:-1] + d[1:-1] + c[0] if c else m.group()
            text = re.sub(r"[\w.]+\.(?:join|resolve)\(\s*(%s)\s*\)" % _TEXT, r"\1", _JOINED.sub(join, _NAMED.sub(put, text) if held else text))
            if text == before:
                break
        return text

    def literals(self, text, at):
        """The texts in quotes that stand at a place one behind the other, with commas and brackets between them."""
        found = []
        while len(found) < 6:
            m = QUOTED.match(text, re.compile(r"[\s,(\[]*").match(text, at).end())
            if not m:
                return found
            found.append(re.sub(r"\$\{[^}]{0,500}\}|#\{[^}]{0,500}\}|(?<!\\)\$\w+", ANY, ansi(m.group(1) or m.group(2) or m.group(3) or "")))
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

class Dotted(str):
    """Something of a module, by its whole name: os.path.join."""


class Function:
    def __init__(self, node, names):
        self.node, self.names, self.used = node, names, 0


class TooLong(Exception):
    """This program takes too long to follow."""


CALLS = 60  # how often one function of a program is followed
PROGRAM = 0.6  # seconds that one program may take. After them it is only searched for the names of files


def text_of(value):
    """A value as part of a text."""
    return str(value) if isinstance(value, (str, int, float)) and not isinstance(value, Dotted) else ANY


def known(value):
    return exact(value) if isinstance(value, str) else all(map(known, value)) if isinstance(value, (list, dict)) else isinstance(value, (int, float))


class Python:
    """Follows a program of Python, one statement after the other, far enough to say which files it writes, moves and deletes, and what
    it starts. A value is a text (a path too), a number, a list, a dict, a Function or a Dotted name, and None is one that nobody
    knows. An `if` that cannot be decided is followed both ways, one behind the other. When a file is written and its name is not
    known, every path that is written out in the program counts."""
    BUILTINS = ("open", "sorted", "list", "set", "tuple", "reversed", "enumerate", "zip", "str", "len")
    SAVERS = ("save", "savefig", "to_csv", "to_json", "to_excel", "to_parquet", "to_pickle", "to_html", "tofile", "write_image", "imwrite", "imsave",
              "savetxt", "screenshot", "export_png", "dump_stats")

    def __init__(self, reader, world, argv, text):
        self.reader, self.world, self.argv, self.text, self.blind = reader, world, argv, text, False
        self.functions, self.given, self.depth, self.end, self.tools = [], [], 0, time.process_time() + PROGRAM, self.modules()

    def program(self, tree):
        import ast
        names, guess = collections.ChainMap({"__name__": "__main__", "__file__": str(self.argv[0])}), self.reader.guess
        self.ast = ast
        try:
            self.body(tree.body, names)
            self.reader.guess = True
            for made in list(self.functions):  # handed to something that calls it, or never called
                if not made.used:
                    self.enter(made, [], {})
        except (TooLong, RecursionError):
            self.blind = True
        self.reader.guess = guess
        if self.blind:
            self.reader.named_in([n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)], self.world)

    # ---- statements

    def body(self, nodes, names):
        """Statements, one after the other. True when what stands behind them is not reached."""
        for node in nodes:
            self.reader.clock.tick()
            if self.reader.clock.steps % 32 == 0 and time.process_time() > self.end:
                raise TooLong
            kind = type(node).__name__.removeprefix("Async")
            if kind in ("Return", "Break", "Continue", "Raise"):
                self.given += [self.value(node.value, names) if node.value else None] if kind == "Return" else []
                return True
            step = getattr(self, "s_" + kind, self.within)
            if step(node, names) is True:
                return True
        return False

    def within(self, node, names):
        """Nothing here follows this kind of node: look at the values in it, and at the ways of a `match`."""
        for child in self.ast.iter_child_nodes(node):
            if isinstance(child, self.ast.expr):
                self.value(child, names)
            else:
                self.body(getattr(child, "body", ()), names)

    def s_Import(self, node, names):
        for one in node.names:
            whole = one.name if one.asname else one.name.partition(".")[0]
            names[one.asname or whole] = Dotted(whole)
            self.loaded(one.name)

    def s_ImportFrom(self, node, names):
        for one in node.names:
            names[one.asname or one.name] = whole = Dotted((node.module or "") + "." + one.name)
            self.loaded(whole)

    def loaded(self, name):
        """A module of the studio's tools asks the environment who it works for."""
        if name.removeprefix("tools.").removeprefix("dashboard.").partition(".")[0] in self.tools:
            self.reader.program(self.world)

    def s_FunctionDef(self, node, names):
        names[node.name] = made = Function(node, names)
        self.functions.append(made)

    def s_ClassDef(self, node, names):
        self.body(node.body, names.new_child())

    def s_Assign(self, node, names):
        value = self.value(node.value, names)
        for target in node.targets:
            self.put(target, value, names)

    def s_AnnAssign(self, node, names):
        self.put(node.target, self.value(node.value, names) if node.value else None, names)

    def s_AugAssign(self, node, names):
        self.put(node.target, self.binary(type(node.op).__name__, self.value(node.target, names), self.value(node.value, names)), names)

    def s_If(self, node, names):
        asked = self.truth(self.value(node.test, names))
        if asked is not None:
            return self.body(node.body if asked else node.orelse, names)
        left = self.body(node.body, names)
        return self.body(node.orelse, names) and left

    def s_For(self, node, names):
        for item in self.items(self.value(node.iter, names)):
            self.put(node.target, item, names)
            self.body(node.body, names)
        self.body(node.orelse, names)

    def s_While(self, node, names):
        self.value(node.test, names)
        self.body(node.body, names)

    def s_With(self, node, names):
        for one in node.items:
            value = self.value(one.context_expr, names)
            if one.optional_vars is not None:
                self.put(one.optional_vars, value, names)
        return self.body(node.body, names)

    def s_Try(self, node, names):
        left = [self.body(nodes, names) for nodes in [node.body + node.orelse] + [h.body for h in node.handlers]]
        return self.body(node.finalbody, names) or all(left)

    def put(self, target, value, names):
        if isinstance(target, self.ast.Name):
            names[target.id] = value
        elif isinstance(target, (self.ast.Tuple, self.ast.List)):
            for i, one in enumerate(target.elts):
                self.put(one, value[i] if isinstance(value, list) and i < len(value) else None, names)
        elif isinstance(target, self.ast.Subscript):
            owner, key = self.value(target.value, names), self.value(target.slice, names)
            if isinstance(owner, dict) and isinstance(key, (str, int)):
                owner[key] = value
            elif owner == "os.environ" and isinstance(key, str):
                self.world.names[key] = text_of(value)

    # ---- values

    def value(self, node, names):
        """What an expression is worth. What goes wrong in one that calls nothing only leaves its value unknown. Anywhere else nobody can say
        what was not seen, and the command counts as one that could not be read."""
        try:
            return getattr(self, "v_" + type(node).__name__, self.within)(node, names)
        except (TooLong, Unreadable, RecursionError):
            raise
        except Exception:
            if any(isinstance(n, self.ast.Call) for n in self.ast.walk(node)):
                raise
            return None

    def v_Constant(self, node, names):
        return node.value

    def v_Name(self, node, names):
        return names[node.id] if node.id in names else Dotted("builtins." + node.id) if node.id in self.BUILTINS else None

    def v_JoinedStr(self, node, names):
        return "".join(p.value if not hasattr(p, "conversion") else PART if p.format_spec else text_of(self.value(p.value, names))
                       for p in node.values)[:LONGEST]

    def v_List(self, node, names):
        done = []
        for one in node.elts:
            done += self.items(self.value(one.value, names)) if isinstance(one, self.ast.Starred) else [self.value(one, names)]
        return done

    v_Tuple = v_Set = v_List

    def v_Dict(self, node, names):
        keys = [self.value(k, names) if k else None for k in node.keys]
        return {k if isinstance(k, (str, int)) else ANY + str(i): self.value(v, names) for i, (k, v) in enumerate(zip(keys, node.values))}

    def v_IfExp(self, node, names):
        asked, one, other = self.truth(self.value(node.test, names)), self.value(node.body, names), self.value(node.orelse, names)
        return (one if one == other else None) if asked is None else one if asked else other

    def v_Lambda(self, node, names):
        return Function(node, names)

    def v_ListComp(self, node, names):
        names, done = names.new_child(), []

        def go(loops):
            if not loops:
                done.append(self.value(node.elt, names))
            for item in self.items(self.value(loops[0].iter, names)) if loops else ():
                self.put(loops[0].target, item, names)
                if all(self.truth(self.value(test, names)) is not False for test in loops[0].ifs):
                    go(loops[1:])
        go(node.generators)
        return done

    v_SetComp = v_GeneratorExp = v_ListComp

    def v_BoolOp(self, node, names):
        is_or, values = isinstance(node.op, self.ast.Or), [self.value(n, names) for n in node.values]
        for value in values[:-1]:
            if self.truth(value) in (is_or, None):
                return value if self.truth(value) is is_or else None
        return values[-1]

    def v_UnaryOp(self, node, names):
        value = self.value(node.operand, names)
        truth = self.truth(value)
        return None if truth is None or not isinstance(node.op, self.ast.Not) else not truth

    def v_Compare(self, node, names):
        a, b = self.value(node.left, names), [self.value(n, names) for n in node.comparators][0]
        op = type(node.ops[0]).__name__
        if op[:2] in ("Gt", "Lt") and isinstance(a, int) and isinstance(b, int):
            return a > b if op == "Gt" else a >= b if op == "GtE" else a < b if op == "Lt" else a <= b
        if op not in ("Eq", "NotEq", "In", "NotIn") or not known(a) or not known(b) or op[-2:] == "In" and not (
                isinstance(b, (str, list)) or isinstance(b, dict) and isinstance(a, (str, int))):  # a list is in no dict, and asking for it is an error
            return None
        return (a == b if op[-2:] == "Eq" else str(a) in b if isinstance(b, str) else a in b) != op.startswith("Not")

    def truth(self, value):
        """True, False, or None when it is not known."""
        return None if value is None or isinstance(value, str) and value and not MARKS.sub("", value) else bool(value)

    def v_BinOp(self, node, names):
        return self.binary(type(node.op).__name__, self.value(node.left, names), self.value(node.right, names))

    def binary(self, op, a, b):
        if op == "Div" and (isinstance(a, str) or isinstance(b, str)):
            return self.join(a, b)
        if op == "Add" and (isinstance(a, list) or isinstance(b, list)):
            return (a if isinstance(a, list) else [None]) + (b if isinstance(b, list) else [None])
        if op == "Add" and (isinstance(a, str) or isinstance(b, str)):
            return (text_of(a) + text_of(b))[:LONGEST]
        if op == "Mod" and isinstance(a, str):
            values = list(b) if isinstance(b, list) else [b]
            return ANY if len(a) + sum(map(len, map(text_of, values))) > LONGEST else re.sub(
                r"%[-#0 +.\d]*[a-zA-Z]", lambda m: text_of(values.pop(0)) if values else ANY, a)
        return None

    def join(self, *texts):
        done = ""
        for one in texts:
            one = self.reader.slashes(text_of(one))
            done = one if one.startswith("/") or DRIVE.match(one) or not done else done.rstrip("/") + "/" + one
        return done

    def items(self, value):
        """What a loop over a value goes through."""
        return list(value)[:FILES] if isinstance(value, (list, dict)) else [None]

    def v_Subscript(self, node, names):
        owner = self.value(node.value, names)
        if isinstance(node.slice, self.ast.Slice):
            ends = [self.value(e, names) if e is not None else None for e in (node.slice.lower, node.slice.upper)]
            return owner[ends[0]:ends[1]] if isinstance(owner, list) and all(isinstance(e, (int, type(None))) for e in ends) else None
        key = self.value(node.slice, names)
        if owner == "os.environ" and isinstance(key, str):
            return self.reader.named(key, None, self.world)
        if isinstance(owner, dict):
            return owner.get(key) if isinstance(key, (str, int)) else None
        return owner[key] if isinstance(owner, list) and isinstance(key, int) and -len(owner) <= key < len(owner) else None

    def v_Attribute(self, node, names):
        owner, name = self.value(node.value, names), node.attr
        if isinstance(owner, Dotted):
            return {"sys.argv": list(self.argv), "sys.path": [self.parent(self.argv[0])]}.get(owner + "." + name, Dotted(owner + "." + name))
        if not isinstance(owner, str):
            return None
        if name == "parents":
            ups = [self.parent(owner)]
            while self.parent(ups[-1]) != ups[-1] and len(ups) < DEEPEST:
                ups.append(self.parent(ups[-1]))
            return ups
        whole = base(self.reader.slashes(owner)).replace(ANY, PART)
        stem, dot, end = whole.rpartition(".")
        return {"name": whole, "stem": stem or whole, "suffix": dot + end if stem else "", "parent": self.parent(owner), "path": str(owner),
                "parts": [p for p in self.reader.slashes(owner).split("/") if p]}.get(name)

    def parent(self, path):
        head, sign, tail = self.reader.slashes(path).rstrip("/").rpartition("/")
        return ANY if ANY in tail or not tail and ANY in path else head or sign or "."

    # ---- calls

    def v_Call(self, node, names):
        args = self.v_List(self.ast.List(node.args), names)
        given = {k.arg: self.value(k.value, names) for k in node.keywords}
        if isinstance(node.func, self.ast.Attribute):
            owner = self.value(node.func.value, names)
            if not isinstance(owner, Dotted):
                return self.method(owner, node.func.attr, args, given)
        what = self.value(node.func, names)
        return self.by_name(what, args, given) if isinstance(what, Dotted) else self.enter(what, args, given)

    def enter(self, function, args, given):
        """Follow a call of a function of this program."""
        if not isinstance(function, Function) or self.depth > 8 or function.used > CALLS:
            return None
        function.used += 1
        node, names, spec = function.node, function.names.new_child(), function.node.args
        plain = [a.arg for a in spec.posonlyargs + spec.args]
        names.update(dict.fromkeys(plain + [a.arg for a in spec.kwonlyargs]))
        for name, value in [*zip(reversed(plain), reversed(spec.defaults)), *zip([a.arg for a in spec.kwonlyargs], spec.kw_defaults)]:
            names[name] = self.value(value, function.names) if value else None
        names.update(zip(plain, args))
        names.update((k, v) for k, v in given.items() if k in names.maps[0])
        if spec.vararg:
            names[spec.vararg.arg] = args[len(plain):]
        if isinstance(node, self.ast.Lambda):
            return self.value(node.body, names)
        before, self.given, self.depth = self.given, [], self.depth + 1
        self.body(node.body, names)
        found, self.given, self.depth = self.given, before, self.depth - 1
        return found[0] if found and all(f == found[0] for f in found) else None

    def write(self, target, kind="write", tree=False):
        """A target whose beginning nobody knows is judged as if it began here, and every other path in the program counts too."""
        if isinstance(target, str) and not isinstance(target, Dotted):
            self.blind = self.blind or target[:1] == ANY
            if target.strip(ANY + "/"):
                self.reader.write(target.lstrip(ANY + "/") if target[0] == ANY else target, self.world, kind, tree)
        elif not isinstance(target, int):  # a number is a file that is open already
            self.blind = True

    def opened(self, target, mode):
        """open(target, mode): a write when the mode says so."""
        if not isinstance(mode, str) or re.search("[wax+]", mode):
            self.write(target)

    def method(self, owner, name, args, given):
        """A call owner.name(...) on a text, a path, a list, or something that is not known."""
        first = args[0] if args else None
        path = owner is None or isinstance(owner, str)
        if name in ("write_text", "write_bytes", "touch", "symlink_to", "hardlink_to") and path:
            return self.write(owner)
        if name in ("unlink", "rmdir") and path:
            return self.write(owner, "gone")
        if name in ("rename", "replace") and len(args) == 1 and path:
            self.write(owner, "gone", True)
            self.write(first)
            self.reader.taken.append(self.absolute(owner) if isinstance(owner, str) else ANY)
            return first
        if name == "open" and (isinstance(owner, str) or isinstance(first, str) and re.fullmatch("[rwaxbt+]{1,3}", first)):
            return self.opened(owner, given.get("mode", first if args else "r"))
        if name in ("request", "post"):  # connection.request("POST", "/api/gate"), session.post(url)
            self.reader.api("\n".join(map(text_of, args)))
        if name in ("extractall", "extract"):
            return self.write(self.join(given.get("path", args[-1] if args and (name == "extractall" or len(args) > 1) else "."), SOME))
        if name in self.SAVERS and isinstance(given.get("path", first), str):
            return self.write(given.get("path", first))
        if isinstance(owner, dict):
            return ([[k, v] for k, v in owner.items()] if name == "items" else list(owner.values()) if name == "values" else list(owner)
                    if name == "keys" else owner.get(first, args[1] if len(args) > 1 else None) if name == "get" and isinstance(first, str) else None)
        if isinstance(owner, list):
            if name in ("append", "add"):
                owner.append(first)
            elif name in ("extend", "update"):
                owner.extend(self.items(first))
            return None
        if not isinstance(owner, str):
            return None
        if name in ("glob", "rglob", "iterdir"):
            return self.found(owner, "*" if name == "iterdir" else text_of(first), name == "rglob")
        if name == "joinpath":
            return self.join(owner, *args)
        if name in ("with_suffix", "with_name"):
            head, sign, tail = self.reader.slashes(owner).rpartition("/")
            return head + sign + (tail.rpartition(".")[0] or tail if name == "with_suffix" else "") + text_of(first)
        if name in ("resolve", "absolute", "expanduser", "as_posix", "encode", "decode"):
            return self.absolute(owner) if name in ("resolve", "absolute", "expanduser") else owner
        if name == "join":
            texts = [text_of(i) for i in self.items(first)]
            return owner.join(texts) if sum(map(len, texts)) + len(owner) * len(texts) < LONGEST else ANY
        wide = [a if isinstance(a, int) else len(text_of(a)) for a in args] + [int(n[:9]) for n in re.findall("[0-9]{6,}", owner) if name == "format"]
        small = max(1, len(owner)) * max([1, *wide]) < LONGEST  # "".ljust(10 ** 9) is a long text too
        if small and hasattr(str, name) and known(owner) and known(args) and not given:
            try:
                done = getattr(str(owner), name)(*args)
            except Exception:  # "{a.b}".format(1), and whatever else a text can be asked for in vain
                return None
            return list(done) if isinstance(done, tuple) else done if not isinstance(done, str) or len(done) <= LONGEST else ANY
        return ANY if hasattr(str, name) and name[:2] != "is" and not name.endswith("with") else None

    def absolute(self, path):
        return norm(self.reader.place(os.path.expanduser(path) if path[:1] == "~" else path, self.world))

    def found(self, top, wanted, deep):
        """What Path.glob, rglob and glob.glob give: the files that are there, and the pattern itself for those that will be."""
        whole, lead = self.absolute(top), top.rstrip("/") + "/" if top != "." else ""
        deep, name = deep or "**" in wanted, wanted.rpartition("/")[2]
        done = [lead + (DEEP + "/" if deep else "") + wanted.replace("**/", "").replace("**", "*").replace("*", STAR).replace("?", ONE)]
        if exact(whole) and exact(wanted) and "/" not in wanted.replace("**/", "") and os.path.isdir(whole):
            done += [lead + (entry[0] if entry else SOME) for entry in self.reader.walk(whole, lambda *_: deep)
                     if not entry or fitting(entry[1], name, str)]
        return done

    def by_name(self, name, args, given):
        """A call of something that belongs to a module, or of one of Python's own functions."""
        reader, world, name = self.reader, self.world, name.removeprefix("tools.")
        first, second = (list(args) + [None, None])[:2]
        head, last_ = name.partition(".")[0], name.rpartition(".")[2]
        if name in ("builtins.open", "io.open", "codecs.open", "gzip.open", "zipfile.ZipFile", "tarfile.open"):
            return self.opened(given.get("file", first), given.get("mode", second if len(args) > 1 else "r"))
        if head in ("os", "shutil"):
            if last_ in ("remove", "unlink", "rmdir", "removedirs", "rmtree"):
                return self.write(first, "gone", last_ == "rmtree")
            if last_ in ("rename", "renames", "replace", "move", "copy", "copy2", "copyfile", "copytree"):
                source, to, tree = given.get("src", first), given.get("dst", second), last_ not in ("copy", "copy2", "copyfile")
                reader.taken.append(self.absolute(source) if isinstance(source, str) else ANY)
                if tree and last_ != "copytree":
                    self.write(source, "gone", True)
                if not isinstance(source, str) or not isinstance(to, str) or ANY in (source[:1], to[:1]):
                    return self.write(to)
                to = self.join(to, base(reader.slashes(source))) if last_ in ("move", "copy", "copy2") and reader.folder(to, world) else to
                return reader.write(to, world, "write", tree, self.absolute(source) if tree else None)
            if last_ in ("symlink", "link", "truncate"):
                return self.write(first if last_ == "truncate" else second)
            if name == "os.chdir":
                world.cwd = self.absolute(first) if isinstance(first, str) else ANY
            if name in ("os.system", "os.popen"):
                self.shell(first)
            if name in ("os.listdir", "os.scandir", "os.walk"):
                found = self.found(text_of(first) if args else ".", "*", last_ == "walk")
                return [base(f) for f in found] if last_ == "listdir" else found if last_ == "scandir" else [
                    [self.parent(f), [base(f)], [base(f)]] for f in found]
            if last_ in ("getenv", "get") and isinstance(first, str):
                return reader.named(first, None, world) or (second if len(args) > 1 else None)
            return world.cwd if last_ == "getcwd" else self.path(last_, args) if name.startswith("os.path.") else None
        if head == "subprocess":
            what, cwd, before = given.get("args", first), given.get("cwd"), world.cwd
            world.cwd = self.absolute(cwd) if isinstance(cwd, str) else ANY if "cwd" in given else before
            if isinstance(what, list):
                self.command(what, given.get("input"))
            elif isinstance(what, str):
                self.shell(what)
            world.cwd = before
            return None
        if head in ("xml", "lxml"):  # tree = ElementTree.parse(path), and later tree.write(path)
            if last_ == "write":
                return self.write(given.get("file_or_filename", first))
            return Dotted("xml.tree") if last_ in ("parse", "ElementTree") else None
        if name in ("shlex.split", "shlex.quote"):  # a text that is started is read as a line of Bash
            return first
        if head == "pathlib":
            return world.cwd if last_ == "cwd" else reader.home(world) if last_ == "home" else self.join(*args) or "."
        if head == "glob" and isinstance(first, str):
            m = re.match(r"([^*?\[]*)/(.*)", reader.slashes(first))
            return self.found(*((m.group(1) or "/", m.group(2)) if m else (".", first)), False)
        if head == "tempfile":
            made = temp() + ("" if last_ == "gettempdir" else "/" + PART)
            return [None, made] if last_ == "mkstemp" else made
        if head in ("urllib", "requests", "httpx", "http"):
            reader.api("\n".join(text_of(a) for a in args + list(given.values())))
            return self.write(second) if last_ == "urlretrieve" else None
        if head == "fileinput" and given.get("inplace", second):  # what its loop prints goes into the files
            files = given.get("files", first) or list(self.argv[1:])
            for one in files if isinstance(files, list) else [files]:
                self.write(one)
        if last_ in self.SAVERS and isinstance(given.get("path", first), str) and head != "json":
            return self.write(given.get("path", first))
        if last_ in ("main", "emit", "run_path") and head in ("runpy",) + self.tools:
            return self.studio(head, last_, args, given)
        return self.own(last_, args) if head == "builtins" else None

    def modules(self):
        """The names of the studio's tools, when this program can load them, and of the dashboard, which loads them all and does what a click does."""
        try:
            return ("server", *(n[:-3] for n in os.listdir(os.path.join(HOME, "tools")) if n.endswith(".py"))) if any(
                one in self.text or self.world.cwd.endswith("/" + one) for one in ("tools", "dashboard")) else ()
        except OSError:
            return ()

    def studio(self, tool, call, args, given):
        """One of the studio's tools is used from inside: nobody can put --as there."""
        if call == "run_path":
            tool = self.reader.tool(text_of(args[0] if args else None), self.world)
            words = list(self.argv[1:])
        elif call == "emit":
            tool, words = "studio_events", ["emit", "--type", text_of(given.get("type", args[0] if args else None))]
        else:
            words = [text_of(a) for a in self.items(args[0])] if args and isinstance(args[0], list) else [ANY]
        if tool:
            self.reader.start(tool, [arg(tool)] + [arg(w) for w in words], self.world, self.reader.inside)

    def own(self, name, args):
        first = args[0] if args else None
        if name in ("sorted", "list", "set", "tuple", "reversed"):
            return self.items(first) if args else []
        if name == "enumerate":
            return [[None, i] for i in self.items(first)]
        if name == "zip":
            return [list(row) for row in zip(*map(self.items, args))]
        return text_of(first) if name == "str" else len(first) if name == "len" and isinstance(first, (list, dict)) else None

    def path(self, name, args):
        """os.path.name(...)"""
        first = text_of(args[0] if args else None)
        if name in ("join", "abspath", "realpath", "expanduser", "normpath", "dirname"):
            return self.join(*args) if name == "join" else self.absolute(first) if name in ("abspath", "realpath") or first[:1] == "~" else (
                {"dirname": self.parent(first).replace(".", "") if first[:1] != "." else self.parent(first)}.get(name, first))
        return base(self.reader.slashes(first)).replace(ANY, PART) if name == "basename" else [
            first.rpartition(".")[0] or first, ""] if name == "splitext" else None

    def shell(self, text):
        if isinstance(text, str):
            self.reader.bash(text, [self.world.copy(out="")], None, "a Python program")

    def command(self, words, stdin):
        """A list of words that is started as a program."""
        words = [arg("python" if w == "sys.executable" else text_of(w)) for w in words]
        if words and words[0] == ANY and "sys.executable" in self.text:
            words[0] = arg("python")
        if words:
            self.reader.process(words, self.world, stdin if isinstance(stdin, str) else None)


# ---------------------------------------------------------------- PowerShell, and cmd

_PS_VARIABLE = r"\$(?:\{([^}\n]{1,300})\}|((?:\w+:(?!:))?\w+|[?$^]))"
_PS_WORD = re.compile(
    r"(?P<blank>(?:[ \t\r\f\v\u00a0]|`\r?\n|<#.*?#>|(?<![^\s;|&(){},])#[^\n]*)+)|(?P<here>@(?P<sign>['\"])[ \t\r]*\n(?P<lines>.*?)\r?\n?(?P=sign)@)"
    r"|(?P<plain>'(?:[^']|'')*')|(?P<filled>\"(?:[^\"`$]|`.|\"\"|\$(?!\()|\$\((?:[^()\"']|\"[^\"]*\"|'[^']*'|\([^()]*\))*\))*\")"
    r"|(?P<turn>[*1-6]?>>?)(?P<to>&[12])?|(?P<type>\[[\w.]+(?:\[[\w.,\[\] ]*\])?\])(?:::(?P<call>\w+))?"
    r"|(?P<sign_>&&|\|\||[;\n|&(){},]|@(?=[({]))|(?P<bare>(?:`.|<[\w ,.'-]+>|[^\s;|&(){},'\"<>`])+)|(?P<other>.)", re.S)
_PS_SET = re.compile(r"(?:\[[^\]\n]+\]+\s*)*" + _PS_VARIABLE + r"((?:\.\w+|\[[^\]\n]*\])*)\s*(\+|-|\*|/|%|\?\?)?=(?!=)\s*")
_PS_LOOP = re.compile(r"(?i)foreach\s*(?:-parallel\s*)?\(\s*\$(\w+)\s+in\s")
_PS_KEYWORDS = ("if", "else", "elseif", "foreach", "for", "while", "do", "until", "switch", "try", "catch", "finally", "param", "return", "exit",
                "throw", "break", "continue", "begin", "process", "end", "trap", "in")
_PS_SWITCH = re.compile(r"(?i)-(?:r|rf|s|f|rec\w*|fo\w*|app\w*|pass\w*|non\w*|nocl\w*|noty\w*|wi|what\w*|conf\w*|ver\w*|deb\w*|raw|wait|"
                        r"dir\w*|file|hidden|as\w+|use\w*|leaf\w*|parent|extension|quiet|unique|list|simple\w*|case\w*|notm\w*|allm\w*|container)\Z")
_PS_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0"}
CMDLETS = {
    "sc": "set-content", "ac": "add-content", "clc": "clear-content", "tee": "tee-object", "ni": "new-item", "md": "mkdir", "cp": "copy-item",
    "copy": "copy-item", "cpi": "copy-item", "mv": "move-item", "move": "move-item", "mi": "move-item", "rm": "remove-item", "ri": "remove-item",
    "del": "remove-item", "erase": "remove-item", "rd": "remove-item", "rmdir": "remove-item", "ren": "rename-item", "rni": "rename-item",
    "epcsv": "export-csv", "iwr": "invoke-webrequest", "curl": "invoke-webrequest", "wget": "invoke-webrequest", "irm": "invoke-restmethod",
    "cd": "set-location", "chdir": "set-location", "sl": "set-location", "pushd": "push-location", "popd": "pop-location", "ls": "get-childitem",
    "dir": "get-childitem", "gci": "get-childitem", "cat": "get-content", "gc": "get-content", "type": "get-content", "gi": "get-item",
    "gcm": "get-command", "saps": "start-process", "start": "start-process", "iex": "invoke-expression", "%": "foreach-object",
    "foreach": "foreach-object", "?": "where-object", "where": "where-object", "echo": "write-output", "write": "write-output",
    "select": "select-object", "sort": "sort-object", "pwd": "get-location", "gl": "get-location", "sls": "select-string",
}
# A word that sends something, in PowerShell: `\b` and `(?! /)` leave out a search for do_POST or for "POST /api/gate".
SENDS = re.compile(r"(?i)\bpost(?! /)|webclient|webrequest|httpclient|\b(?:irm|iwr|invoke-restmethod)\b[^;|\n]{0,200}\s@\w")
# Which file a cmdlet writes: the parameters that may name it. What stands without a name comes first, or second behind a path.
WRITING = ("set-content", "add-content", "clear-content", "out-file", "tee-object", "export-csv", "export-clixml", "set-item", "clear-item",
           "start-transcript")


class Power:
    """Reads PowerShell as words, without its grammar. What stands between ; | { } ( ) and line ends is a command, and all of them are followed
    in the order of the text, also those that perhaps never run; a loop is followed once for each value. A value is a text, and a list
    one line for each of its values. What is worked out in any other way is not known."""

    def __init__(self, reader, text, world):
        self.reader, self.text, self.world, self.i = reader, text, world, 0

    def run(self, comes="", comma="list", ends=""):
        """Commands, up to the bracket that closes them or to the end. comes: what comes in for the first; comma: what a , makes of the
        word behind it; ends: the bracket that has to come. Gives what they print."""
        printed, words, target, held, turns, value, glued, call, bare = "", [], None, "", [], False, False, False, ""

        def end(more=False):
            """The command ends here. more: what it prints goes on to the next one."""
            nonlocal printed, words, target, held, turns, value, call, comes
            out = ""
            if words:
                out = "\n".join(words) + "\n" if value and not call else self.command(words, comes)
            for to in turns:
                self.reader.write(to.replace("\\", "/"), self.world)
            comes, words, turns, value, call = out if more else "", [], [], False, False
            if not more:
                if target:
                    self.world.names[target] = held if held == PART else (held + out).rstrip("\n")
                printed, target, held = printed + out if not target else printed, None, ""

        while self.i < len(self.text):
            self.reader.clock.tick()
            m = not words and target is None and _PS_LOOP.match(self.text, self.i)
            if m:
                self.i = m.end()
                items = self.run().split("\n")
                self.i = self.text.find("{", self.i) + 1 or len(self.text)
                printed += self.block(m.group(1).lower(), [i for i in items if i] or [ANY])
                continue
            m = not words and target is None and _PS_SET.match(self.text, self.i)
            if m:
                self.i, target = m.end(), self.name(m) if not m.group(3) else "_member"
                held = self.world.names.get(target, "") if m.group(4) == "+" else ""
                held = PART if held.isdigit() or held == PART else held
                continue
            m = _PS_WORD.match(self.text, self.i)
            kind, text, at, self.i = m.lastgroup, m.group(), self.i, m.end()
            kind = "sign_" if m.group("sign_") else "here" if m.group("here") else "type" if m.group("type") else "turn" if m.group("turn") else kind
            if kind == "blank":
                glued = glued == comma and comma
                continue
            if kind == "sign_" and text in ("(", "{", "@"):
                if text == "@":  # @( ) and @{ }
                    continue
                if text == "{":
                    name = CMDLETS.get(words[0].lower(), words[0].lower()) if words and not (value and not call) else None
                    lines = [line for line in comes.split("\n") if line]
                    if name == "foreach-object":
                        comes, words = self.block("_", lines or [ANY]), [arg("write-output")]
                    else:
                        out = self.block("_", lines[:1] or [ANY])
                        if target:  # $x = if (...) { ... } else { ... }
                            held, words, value = held + out, [], False
                        elif not words or value and not call:
                            printed, words, value = printed + out, [], False
                        elif name == "rename-item":
                            words.append(arg(out.rstrip("\n")))
                    glued = False
                    continue
                had = glued and words and words[0].lower() != "new-object"
                text = self.run("", comma, ")").rstrip("\n")
                if had:  # the arguments of a method: what it gives nobody knows
                    if bare.lower().endswith((".save", ".saveas")):  # $xml.Save(path)
                        self.reader.write(text.partition("\n")[0].replace("\\", "/"), self.world)
                    words[-1] = arg(self.static(words[-1], text))
                    continue
                value = value or not words
            elif kind == "sign_":
                if text == "," and comma:
                    glued = comma
                elif text == "&" and not words:
                    call = True
                elif text in (")", "}"):
                    break
                elif text != "\n" or words or target is None:
                    if text != "\n" or words or not comes:  # a pipe goes on in the next line
                        end(text == "|")
                    glued = False
                continue
            elif kind == "turn":
                if not m.group("to"):
                    to = self.one_word()
                    turns.append(to)
                continue
            elif kind == "bare":
                low, bare = text.lower(), text
                if not words and not call and (low in _PS_KEYWORDS or text == "."):
                    if low == "param":  # its commas part the parameters
                        self.i = self.text.find("(", self.i) + 1 or len(self.text)
                        self.run("", None, ")")
                    continue
                if not words and low in ("function", "filter"):
                    self.function()
                    continue
                if re.fullmatch(r"\$\w+(?:\+\+|--)|-?\w+\.\.-?[\w$]+", text):  # $i++ and 1..9: which number nobody follows
                    self.world.names[text[1:-2].lower()], text = PART, PART
                if glued and text[:1] == "." and words:
                    words[-1] = arg(self.member(words[-1], text))
                    continue
                value = value or not words and (text[0] in "$-!+@" + PART or text[0].isdigit())
                text = self.fill(text, True)
            elif kind == "type":
                if m.group("call"):
                    text, value = "%s::%s" % (m.group("type").lower().replace("[system.", "["), m.group("call").lower()), value or not words
                elif words and not value:
                    text = self.fill(text, True)
                else:
                    continue
            else:  # a text in quotes
                value = value or not words
                text = (m.group("lines") if m.group("sign") == "'" else self.fill(m.group("lines"))) if kind == "here" else (
                    text[1:-1].replace("''", "'") if kind == "plain" else self.fill(text[1:-1].replace('""', '`"')) if kind == "filled" else text)
                if kind == "other" and text in "'\"":
                    raise Unreadable("a %s has no end" % text)
            if glued == "list" and words:
                words[-1] = arg(words[-1] + "\n" + text)
            elif glued and words:
                words[-1] = arg(words[-1] + text)
            elif value and not call and words:  # + puts texts behind each other; what any other sign makes of them nobody knows
                words = [arg(words[0] + ("" if text == "+" else text) if text == "+" or value == "+" else ANY)]
                value = "+" if text == "+" else True
            else:
                words.append(arg(text, Word([], at, self.i) if self.reader.inside is None else None))
            glued = True
        end()
        if ends and self.text[self.i - 1:self.i] != ends:
            raise Unreadable("%r is missing" % ends)
        return printed

    def one_word(self):
        """The word that follows, as the file of a redirection."""
        m = re.compile(r"[ \t]*\$?\(").match(self.text, self.i)
        if m:
            self.i = m.end()
            return self.run("", "list", ")").rstrip("\n") or ANY
        m = re.compile(r"[ \t]*('(?:[^']|'')*'|\"(?:[^\"`]|`.)*\"|[^\s;|&(){}]+)").match(self.text, self.i)
        if not m:
            return ANY
        self.i, text = m.end(), m.group(1)
        return text[1:-1] if text[0] == "'" else self.fill(text.strip('"'), text[0] != '"')

    def name(self, m):
        """The variable that a match names. The environment's keep their letters, all others are small."""
        space, _, rest = (m.group(1) or m.group(2)).rpartition(":")
        return rest if space.lower() == "env" else {"home": "HOME", "pwd": "PWD", "psitem": "_"}.get(rest.lower(), rest.lower())

    def fill(self, text, bare=False):
        """A text with the values of its variables. bare: it is not in quotes, so $x.Name is a member of $x."""
        def put(m):
            if m.group()[0] == "`":
                return _PS_ESCAPES.get(m.group()[1:], m.group()[1:])
            if m.group().startswith("$("):
                inner = Power(self.reader, m.group()[2:-1], self.world)
                return inner.run().rstrip("\n")
            name = self.name(m)
            value = {"null": "", "true": "True", "false": "False"}.get(name)
            value = self.reader.named(name, None, self.world) if value is None else value
            value = value if isinstance(value, str) else ANY
            return self.member(value, m.group(3)) if bare and m.group(3) else value + (m.group(3) or "")
        return re.sub(r"`.|\$\((?:[^()\"']|\"[^\"]*\"|'[^']*'|\([^()]*\))*\)|" + _PS_VARIABLE + r"((?:\.[A-Za-z]\w*|\[[^\]\n]*\])*)",
                      put, text, flags=re.S)

    def member(self, value, names):
        """What .FullName, .Name and the like give, for each line of a value."""
        name = names.strip(".").lower().rpartition(".")[2]
        if name in ("fullname", "path", "source", "providerpath", "line", "trim", "trimend", "tostring") or name[-1:] == "]":
            return value
        lines = [line.replace("\\", "/") for line in value.split("\n")]
        whole = [base(line).replace(ANY, PART) for line in lines]
        if name == "basename":
            whole = [w.rpartition(".")[0] or w for w in whole]
        elif name in ("directoryname", "directory", "parent"):
            whole = [line.rpartition("/")[0] or ANY for line in lines]
        elif name not in ("name", "pschildname"):
            whole = [PART if name in ("count", "length") else ANY]
        return "\n".join(whole)

    def static(self, name, text):
        """[IO.File]::WriteAllText(...) and the like, or a method of a value."""
        kind, sign, name = name.partition("::")
        if not sign:  # what a method gives nobody knows, but for the few that `member` has a value for
            return kind
        given, reader, world = [t.replace("\\", "/") for t in text.split("\n")], self.reader, self.world
        if kind in ("[io.file]", "[file]", "[io.directory]", "[directory]"):
            if name in ("move", "copy", "replace"):
                reader.copied(given[:1], (given + [ANY])[1], world, False, name != "copy", "dir" in kind, True)
            elif name == "delete" or re.match("write|append|create|open(?!read|text)", name) and "dir" not in kind:
                reader.write(given[0], world, "gone" if name == "delete" else "write", "dir" in kind)
        if kind in ("[io.streamwriter]", "[streamwriter]") and name == "new":
            reader.write(given[0], world)
        return "/".join(given) if kind in ("[io.path]", "[path]") and name in ("combine", "join") else given[0] if name == "getfullpath" else ANY

    def block(self, name, items):
        """The commands in { ... }, behind its first bracket, once for each value of a variable."""
        start, printed, world = self.i, "", self.world
        had = world.names.get(name)
        for item in items[:VALUES]:
            self.i, world.names[name] = start, item
            printed += self.run(ends="}")
        world.names[name] = had if had is not None else ANY
        return printed

    def function(self):
        """Its commands are looked at where they stand, and nobody knows what it will be given."""
        m = re.compile(r"\s*[\w:.-]+\s*").match(self.text, self.i)
        self.i = m.end() if m else self.i
        given = re.findall(r"\$(\w+)", self.text[self.i:self.text.find("{", self.i)])
        self.i = self.text.find("{", self.i) + 1 or len(self.text)
        self.world.names.update((name.lower(), ANY) for name in given)
        before, self.reader.guess = self.reader.guess, True
        self.block("_", [ANY])
        self.reader.guess = before

    def command(self, words, comes):
        """One command, given as its words."""
        world, before = self.world, self.world.out
        world.out = ""
        if not re.match(r"[\w%?.-]+\Z", words[0]) or not self.cmdlet(CMDLETS.get(words[0].lower(), words[0].lower()), words, comes):
            words = [words[0]] + [arg(w.replace("\\", "/"), w.word) for w in words[1:]]
            if words[0] == ANY + "" and len(words) == 1:
                return ANY + "\n"
            self.world = self.reader.call(words, world, comes)[0]
        printed, self.world.out = self.world.out, before
        return printed

    def cmdlet(self, name, words, comes):
        """A cmdlet that matters here. False for every other name."""
        reader, world, given, free, args = self.reader, self.world, {}, [], words[1:]
        while args:
            reader.clock.tick()
            a, args = args[0], args[1:]
            m = re.match(r"-([A-Za-z]\w*)(?::(.*))?\Z", a, re.S)
            if not m or name == "write-output":
                free.append(a)
            elif _PS_SWITCH.match(a) and not m.group(2):
                given["-" + m.group(1)[0].lower()] = ""
            else:
                given[m.group(1).lower()], args = (m.group(2), args) if m.group(2) else (args[0] if args else "", args[1:])
        free = [f.replace("\\", "/") for f in free]
        named = [v.replace("\\", "/") for k, v in given.items() if k in ("path", "literalpath", "filepath", "lp", "pspath")]
        tree, paths = "-r" in given or "-s" in given, []
        for text in (named or free[:1] or [comes]):
            for one in filter(None, text.split("\n")):
                paths += reader.there(re.sub(r"\[[^\]/]{1,99}\]", ONE, one).replace("*", STAR).replace("?", ONE), world)
        other = (free[0 if named else 1:] or [ANY])[0]
        if "-w" in given and name != "start-process":  # -WhatIf
            return True
        if name in WRITING:
            for path in paths:
                reader.write(path, world)
                reader.keep(path, given.get("value", comes), world, name == "add-content" or "-a" in given)
            world.out = comes if name == "tee-object" else ""
        elif name in ("new-item", "mkdir"):
            for path in [p + "/" + given["name"] for p in (named or free[:1] or ["."])] if "name" in given else named or free[:1]:
                if name == "mkdir" or (given.get("itemtype") or given.get("type") or "f")[0].lower() in "dj":
                    reader.p_mkdir(Call("mkdir", ["mkdir", path], world, None))
                else:
                    reader.write(path, world)
        elif name == "remove-item":
            for path in paths:
                reader.write(path, world, "gone", tree)
        elif name in ("copy-item", "move-item"):
            to = (given.get("destination") or given.get("dest") or (other if other != ANY else ".")).replace("\\", "/")
            reader.copied(paths, to, world, False, name == "move-item", tree or name == "move-item")
        elif name == "rename-item":
            for path in paths:
                reader.write(path, world, "gone", True)
                reader.write((path.rpartition("/")[0] or ".") + "/" + given.get("newname", other), world)
        elif name in ("invoke-webrequest", "invoke-restmethod"):
            reader.api("\n".join(words))
            reader.write(given.get("outfile", "").replace("\\", "/"), world)
            world.out = ANY + "\n"
        elif name in ("expand-archive", "compress-archive"):
            to = (given.get("destinationpath") or (other if other != ANY else ".")).replace("\\", "/")
            reader.write(to + "/" + SOME if name == "expand-archive" else to, world)
        elif name in ("set-location", "push-location", "pop-location"):
            if name[:2] == "po":
                world.cwd, world.stack = world.stack[-1] if world.stack else ANY, world.stack[:-1]
            else:
                world.stack += (world.cwd,) if name[:2] == "pu" else ()
                world.cwd = norm(reader.place(paths[0], world)) if paths else reader.home(world)
        elif name in ("get-childitem", "get-item", "resolve-path"):
            wanted = given.get("filter") or given.get("include") or "*"
            for path in paths or ["."]:
                folder = name == "get-childitem" and exact(path) and reader.folder(path, world)
                world.out += "".join(p + "\n" for p in ([path] if not folder else self.listed(path, wanted, tree)))
        elif name == "get-content":
            world.out = "".join(reader.content(p, world) + "\n" for p in paths)
        elif name == "start-process":
            line = " ".join(w.replace("\n", " ") for w in [given.get("filepath", ""), *free, given.get("argumentlist", "")] if w)
            for key in ("redirectstandardoutput", "redirectstandarderror"):
                reader.write(given.get(key, "").replace("\\", "/"), world)
            there = world.copy(out="")
            there.cwd = norm(reader.place(given["workingdirectory"], world)) if "workingdirectory" in given else world.cwd
            reader.powershell("& " + line, [there], None, "Start-Process")
        elif name == "invoke-expression":
            reader.powershell(given.get("command") or (free or [comes])[0], [world], None, "Invoke-Expression")
        elif name == "join-path":
            world.out = "\n".join("/".join([one.rstrip("/")] + [t.strip("/") for t in free[1:]]) for one in (free or [ANY])[0].split("\n")) + "\n"
        elif name == "split-path":
            world.out = self.member((free or named or [comes])[0], "name" if "-l" in given else "parent") + "\n"
        elif name in ("write-output", "get-command"):
            world.out = "".join(f + "\n" for f in free[:1 if name == "get-command" else None]) or comes
        elif name in ("select-object", "sort-object", "where-object", "get-unique", "out-string"):
            world.out = comes
        elif name == "get-location":
            world.out = world.cwd + "\n"
        elif not re.match(r"[a-z]+-[a-z]+\Z", name):
            return False
        elif name.startswith(("get-", "new-", "convert")):
            m = re.search(r"(?i)\bio\.streamwriter(?: -arg\w*)? ?([^\n]+)", " ".join(words))
            if m:  # New-Object System.IO.StreamWriter('a.txt')
                reader.write(m.group(1).replace("\\", "/"), world)
            world.out = ANY + "\n"
        return True

    def listed(self, top, wanted, tree):
        """The files in a folder that Get-ChildItem gives."""
        found = []
        for entry in self.reader.walk(self.reader.place(top, self.world), lambda *_: tree):
            if entry is None or fitting(entry[1].lower(), wanted.lower()):
                found.append(top.rstrip("/") + "/" + (entry[0] if entry else SOME))
        return found or [top.rstrip("/") + "/" + (DEEP + "/" if tree else "") + wanted.replace("*", STAR)]


# What a commit says, as far as nothing in it runs.
NOTE = re.compile(r"""(?is)(\bgit(?:\.exe)?\s[^;|&\n]{0,200}?\s-[a-z]*m\s*)(?:@'\r?\n.{0,2000}?\n'@|'[^']*'|"[^"$`]*")""")


class Windows(Inline):
    """The shells of Windows."""

    def powershell(self, text, worlds, stdin=None, inside=None):
        """Follow a text of PowerShell, as `bash` follows one of Bash."""
        if text.strip() in (ANY, SOME):
            self.trouble.append("what %s runs is not known before it runs" % (inside or "it"))
            return worlds
        # With the address in a table, made by -f, or given to a class of .NET, nobody follows it.
        if API.search(text) and SENDS.search(NOTE.sub(r"\1", text)):
            self.api(text)
        before, self.inside, power, self.power = self.inside, inside or self.inside, self.power, True
        self.depth += 1
        try:
            if self.depth > 12:
                raise Unreadable("it is nested too deep")
            for world in worlds:
                world.out += Power(self, text, world).run()
        finally:
            self.depth -= 1
            self.inside, self.power = before, power
        return worlds

    def p_powershell(self, call):
        """powershell and pwsh, started from another shell or from itself: a text behind -Command, or what comes in."""
        args = list(call.args)
        while args and re.match(r"(?i)-(?:e[xp]|(?![cef]))", args[0]):
            args = args[2 if args[0].lower().startswith(("-ex", "-ep", "-w", "-o", "-inp", "-v")) else 1:]
        if args and args[0][:2].lower() == "-f":
            return self.unseen(args[1], call.world) if args[1:] else None
        if args and args[0][:2].lower() == "-e":
            text = ANY  # -EncodedCommand
        else:
            text = " ".join(args[args[0][:1] == "-":]) if args else call.stdin or ""
        world = call.world.copy(out="")
        self.powershell(text, [world], None, "powershell -Command")
        call.world.files.update(world.files)
        return world.out

    def p_cmd(self, call):
        """cmd /c text: its commands are read like PowerShell's, which has most of their names too."""
        first = next((i for i, a in enumerate(call.args) if re.match(r"(?i)//?[ckr]", a)), 0) + 1
        words = ['"%s"' % a if i > first and " " in a and '"' not in a else a for i, a in enumerate(call.args)]  # cmd /c del "a b.cs"
        text = re.sub(r"(?i)\A(?://?[a-z]\s+)*//?[ckr]\s*", "", " ".join(words)).strip()
        text = re.sub(r"(?i)\bif\s+(?:not\s+)?exist\s+(?:\"[^\"]*\"|\S+)|\bfor\s.*?\bdo\b|\bcall\b|\bstart\s+\"[^\"]*\"|@", ";", text)
        text = re.sub(r"(?i)(?<=\s)//?([a-z])(?::?\w{0,3})(?=\s|\Z)", lambda m: "-r" if m.group(1) in "sS" else "", text)
        text = re.sub(r"%(\w+)%|%%?~?\w+", lambda m: "$env:" + m.group(1) if m.group(1) else ANY, text)
        text = re.sub(r"(?i)\b(curl|wget)(?=\s)", r"\1.exe", text)  # here these are programs, and no cmdlets
        self.powershell(text, [call.world.copy(out="")], None, "cmd /c")
        return None


def _programs():
    """Which step follows which program."""
    steps = {}
    for step, names in {
        "p_quiet": ": true false sleep wait kill pkill killall chmod chown chgrp chattr test [ shopt ulimit umask hash alias unalias bind stty "
                   "clear jobs fg bg disown local declare typeset readonly getopts compgen complete enable logout suspend times "
                   "sync renice",
        "p_number": "seq date nproc id whoami hostname uname wc expr bc tty uuidgen getconf cksum tput logname groups",
        "p_cd": "cd pushd popd chdir", "p_leave": "exit return break continue", "p_set": "set", "p_shift": "shift", "p_let": "let", "p_export": "export", "p_unset": "unset",
        "p_read": "read mapfile readarray", "p_eval": "eval", "p_source": "source .", "p_trap": "trap", "p_shell": "bash fish",
        "p_command": "command", "p_which": "which type where", "p_env": "env", "p_xargs": "xargs", "p_echo": "echo",
        "p_printf": "printf", "p_cat": "cat less more bat nl", "p_head": "head tail", "p_same": "sort uniq shuf column tac",
        "p_words": "cut tr awk rev fold fmt paste join comm jq", "p_pwd": "pwd", "p_basename": "basename", "p_dirname": "dirname",
        "p_realpath": "realpath readlink", "p_mktemp": "mktemp", "p_ls": "ls dir", "p_grep": "grep rg ag", "p_find": "find",
        "p_write": "touch truncate gzip gunzip bzip2 bunzip2 xz unxz zstd black gdformat dos2unix unix2dos prettier clang-format yq ed ex vi vim",
        "p_tee": "tee sponge", "p_rm": "rm unlink shred rmdir trash", "p_mkdir": "mkdir", "p_copy": "cp mv ln install rsync ditto robocopy xcopy",
        "p_dd": "dd", "p_sed": "sed", "p_patch": "patch", "p_tar": "tar bsdtar unzip", "p_picture": "import montage convert magick ffmpeg",
        "p_net": "curl wget http https xh nc ncat", "p_claude": "claude", "p_dotnet": "dotnet", "p_wrap": " ".join(WRAPPERS), "p_arch": "arch", "p_git": "git",
        "p_tmux": "tmux screen",
        "p_python": "python", "p_language": "node bun deno ruby perl php lua", "p_powershell": "powershell", "p_cmd": "cmd",
    }.items():
        steps.update(dict.fromkeys(names.split(), getattr(Windows, step)))
    return steps


PROGRAMS = _programs()
BY_NAME = tuple(getattr(Windows, "p_" + step) for step in (  # steps whose arguments are names of files: \\ becomes / in them
    "copy rm write tee mkdir tar dotnet basename dirname realpath cat head cd ls patch dd").split())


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
