"""Hook: block shell commands that do what the factory forbids, and tell the studio's tools who asks.

Controls: C5 Test protection, C3 Spec change control, C24 Scene safety, C16 Event log, C12 Worktree isolation,
C19 Human gates, C25 Request contract, C27 Experiment contract, C28 Map contract.
Principles: P3 (enforce, don't ask), P2 (builder never grades own work), P1 (spec before code), P5 (everything leaves
evidence), P6 (the person decides).

PreToolUse for Bash and PowerShell, and for every other tool whose input holds a command (Monitor). Reads hook JSON on
stdin. hooks/protect_tests.py sees the edit tools only; this hook sees `sed -i`, `cat > file <<EOF` and a line of Python.

It is a guard against habit and haste, not against somebody who sets out to deceive. It reads the text of a command
(hooks/shell_words.py says how, and what it does not see) and runs nothing of it. A program that lies in a file of its own (a
script, a C# file that dotnet runs, a project or a .targets file that it builds) can write what it likes, and so can a text
that is put together so that nobody recognises it. What changed is looked at once more, however it was written, when a
ticket's work is saved and when it lands (tools/worktree.py).

In this order:

1. The mark that the guards run in this session (factory_common.note_guards), before every command. `worktree.py create`
   looks for it.
2. Files. Every file that the command would write, move or delete is judged by protect_tests.decide, for whoever asks: the
   same rules and the same message as for the edit tools.
   - `*`, `?` and find mean the files that are there and fit, and one with a made-up name: `rm Assets/*.tscn` is a scene.
   - A folder that is deleted, moved or copied as a whole stands for what lies in it, as far as the studio, its games and
     their copies go. A game that is copied as a whole takes along what only Godot or the studio's tools write (C24, C16, C25,
     C27 and C28 do not mind) and the person's own pages, but out of a place where somebody tries something no file of Godot's
     that was changed there, and `rm -rf .godot SimTests/bin SimTests/obj` is allowed: Godot and
     dotnet make those anew. A copy that somebody made to try something, outside of the studio, comes and goes as a whole.
   - In such a copy Godot's files are written like any other (protect_tests.is_scratch). Not when the path may lead somewhere
     else by the time the command writes: a part of it is not known, or the command makes a link, or copies a folder back.
   - No agent deletes or moves a whole game of this studio, or writes another one over it (C25), or takes away a ticket's copy
     (C12). The conversation with the person may, unless git says that something in it is not committed. While it works by itself it
     takes away no game, and no request, experiment or ticket of one: giving something up is the person's.
   - A .uid or .import file may be deleted or moved with the file it belongs to, or when that file is gone.
   - A path with a part that nobody knows before the command runs: what is known of it is judged. The builder is stopped
     (C5) when the beginning is not known, or when the rest could lead into a protected place of the studio or a game.
   - What git puts back (checkout -- file, restore; reset --hard and stash for whom 5 lets them through) was judged when it
     was committed, so C24 does not count. The other rules do: the builder brings no test back, nobody throws away lines of
     log/events.jsonl that are not committed yet (after a `git stash` the next tool writes a line there, and then git refuses
     the `stash pop`), and no agent a decision of the person's. git itself is asked which files it would touch.
3. What only the person records: gates, answers, wishes, and whether the studio works by itself (C19), requests (C25),
   experiments (C27), the game map (C28), with the studio's tools or through the dashboard. Every agent is stopped, and every
   session whose STUDIO_ROLE is not the human. The conversation with the person is not: it writes down the person's own words.
   While it runs the studio by itself (tools/running.py) nobody is there who could have said them, and it is stopped too: the
   tools refuse it as well (factory_common.not_the_person), but not in a command that hides from them who asks. It may begin
   and end a run, and with `--answer` mark the map and give up a request or an experiment. `reject --help`, with nothing more, only
   prints and is free for everybody. A program or a `claude` that it starts then gets STUDIO_ROLE=system.
4. Who asks. A studio tool that an agent starts gets `--as <role>` or `--as <role>/T-0001` behind its name, and one that was
   typed there is taken out. Nothing else in the command changes. Where that cannot be written into the command (python -m, a
   name that comes out of a variable, bash -c, a Python program), the start is blocked (C16) and the message says how to write
   it. The same holds where the command itself sets another role or ticket: that would count for more. A Python program that
   loads the tools as modules, and a script on disk that names them, would work for the person: STUDIO_ROLE and STUDIO_TICKET
   go in front of it. What a script decides is not seen here (3). With the role in front the tools' commands refuse it, but the
   function studio_events.emit writes down whatever actor it is given. Which ticket an agent has is factory_common.asker's to
   know. An agent keeps the first ticket for which it has done something, and what a command does only this hook can say:
   `told` is there for hooks/emit_event.py, which asks after the command has run, and for hooks/budget_guard.py.
   A session of Claude Code's own that an agent starts (`claude -p`) would count as the person's: it gets the two in front as
   well. A role of the studio starts one only where the studio's hooks run in it too (C16): in the studio's
   folder or in a copy's, without --bare, --safe-mode, --settings that turn hooks off, and the like.
5. git (C12). No agent of the studio, and none that keeps a ticket, runs `git add` or `git commit`, nor stash, reset, merge and
   what else commits or puts work aside: tools/worktree.py saves its work, and only the conversation with the person commits by
   hand. That is said before the files are judged, for what git would do to them does not matter then. The builder may also
   not push, change branches, or make and remove copies. No agent at all, and no studio that works by itself, may push with force,
   write a setting of git (also with `git remote`, for one command with `git -c url...` or in GIT_CONFIG_*: it can send the next fetch
   to another place, and with it the question for a newer studio), or run `git revert`, which can take back a decision of the
   person's, or write a line `Studio-Role:` into a message: that line says whose work a commit is, and only tools/worktree.py
   writes it.

Block = exit code 2 and a reason on stderr. Let through = exit code 0; when a command is changed, the new one is on stdout as
the program wants it, without a word about permission.

Fails closed (P3) like protect_tests.py: once something says block, the exit code is 2, whatever goes wrong afterwards. A
command that cannot be read, wholly or in part, is a block for the builder, and for an agent when a studio tool is named in it;
for everybody else what could be read is judged. When shell_words.py is missing or broken, no agent may run any command but a
plainly HARMLESS one, whatever its role, and when protect_tests.py is, or cannot judge a path, none that writes files; the
conversation with the person goes on. Hook input that holds no command is exit 0.
"""
import filecmp
import json
import os
import re
import stat
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _folder in (HERE.parent / "tools", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

COMMAND_SHOWN = 200  # characters of a command that the event keeps
SECONDS = 1.5  # how long the files of one command may be looked at
FILES = 5000  # how many of them
# Commands that only look, without a sign that could make them more than that: nothing in them has to be read closely.
HARMLESS = re.compile(r"\s*(?:ls|pwd|cat|head|tail|wc|grep|which|whoami|date|sleep|true|git (?:status|log|diff|show))"
                      r"(?:[ \t]+(?!--output|-o)[\w./=:,@%+-]+)*\s*")
NOT_BY_HAND = ("C16", "C24", "C25", "C27", "C28")  # these keep files that only the studio's tools write, or Godot
STUDIO_TOOL = re.compile(r"\btools[\\/]+\w+\.py\b")
TICKET = re.compile(r"T-[0-9]{4,}")
COPY = re.compile(r"(?i)/[.]worktrees/[^/]+-T-[0-9]{4,}(?:/|\Z)")
SECRET = re.compile(r"(?i)((?:token|passw(?:or)?d|secret|api[_-]?key|authorization)[\"']?(?:\s*[=:]\s*|\s+)[\"']?(?:(?:bearer|basic)\s+)?)[^\s\"'&]+"
                    r"|(?<=://)[^\s/@]+(?=@)")
# What gives a file or a folder a second name, which is not there yet when the command is judged: for what shell_words.py does not follow.
# A lamp that blinks is none, nor is a line that is called ln: `for ln in lines: print(ln)`.
LINKS = re.compile(r"(?i)(?:sym(?:bolic)?|hard|mk)link|\blink(?:_to|sync)?\b|(?<![$\w-])ln\b(?![ \t]*(?:(?:in|for|if|else|and|or|not|is)\b|[])}=.:,;+!\[\n]|$))|"
                   r"type\s+[\"']?junction\b|\bmount\s+-|\b(?:(?:bsd)?tar|cpio|unzip)\b|tarfile|unpack_archive")  # links may lie in an archive too
JUNCTION = 0xA0000003  # of Windows: a folder that is another one. Python 3.11 has no os.path.isjunction
REPOSITORY = ("clone", "worktree", "init")  # of git: what makes a repository of a folder, or another copy of this one
ROLES = ("designer", "tech-lead", "builder", "qa", "producer", "reviewer", "human", "system")  # keep in step with factory_common.ACTORS
RECORD = re.compile(r"[RET]-[0-9]{4,}\.(?:json|md)")
ORDINARY = re.compile(r"[\w() +-][\w.() +-]*(\.[A-Za-z0-9]{1,9})")  # a name with an ending, without any sign that Windows reads in its own way
ROLE_LINE = re.compile(r"(?im)^[ \t]*Studio-Role[ \t]*:")
IN_FRONT = ("claude", "a program")  # what a command starts that takes who asks from the environment (shell_words.Start)

# What only the person records: tool -> (the words that do it, control, what the control says).
PERSONS = {
    "request": (("approve", "reject"), "C25", "C25 request contract (P1, P6): only the person says yes or no to a request"),
    "experiment": (("approve", "decide", "abandon", "tried"), "C27",
                   "C27 experiment contract (P6): only the person approves, decides or abandons an experiment"),
    "game_map": (("mark", "done", "reopen"), "C28",
                 "C28 map contract (P6): only the person says which parts a game needs and which of them are done"),
    "ticket": (("more-steps",), "C14", "C14 budget (P4, P6): only the person gives a ticket more steps"),
    "question": (("answer",), "C19", "C19 human gates (P6): only the person answers what the studio asks them"),
    "wish": (("say",), "C19", "C19 human gates (P6): only the person says what they wish"),
    "running": (("begin", "end", "pause", "go-on", "plans", "wishes", "awake", "numbers"), "C19",
                "C19 human gates (P6): only the person says whether the studio works by itself, is held or goes on, whether it waits "
                "for their yes to a plan or a wish, whether it keeps the computer awake, and whether a game shows its numbers"),
    "photos": (("fetch", "drop"), "C19", "C19 human gates (P6): only the person lets the studio fetch photographs from the Internet, or delete "
               "them again, with a click on the page. What is there shows `python tools/photos.py show`"),
    "models": (("take",), "C19", "C19 human gates (P6): only the person takes a version of a model into the game, with their click"),
    "styles": (("take",), "C19", "C19 human gates (P6): only the person chooses how their game looks, with their click"),
    "newer": (("bring",), "C19", "C19 human gates (P6): only the person brings a newer studio in"),
    "weight": (("runs-on",), "C19", "C19 human gates (P6): only the person says what kind of computer a game shall run on"),
    "story": (("change", "take"), "C3", "C3 spec change control (P6): only the person changes what happens in their story"),
}
GATE = ("C19", "C19 human gates (P6): only the person decides at a gate")
# What takes `--answer Q-...` in a run: the tool itself sees whether the person has said it there (factory_common.not_the_person).
ANSWERED = {("game_map", "mark"), ("game_map", "done"), ("game_map", "reopen"), ("request", "reject"), ("experiment", "abandon"),
            ("ticket", "more-steps"), ("story", "change"), ("story", "take"), ("models", "take"), ("styles", "take"), ("weight", "runs-on")}
# The same for what the dashboard is asked for (shell_words.API).
CALLS = {"gate": GATE, "request": PERSONS["request"][1:], "story": PERSONS["story"][1:], **dict.fromkeys(
    ("answer", "wish", "experiment", "run", "play", "program", "newer", "models", "styles", "pulse", "wait"), ("C19", "C19 human gates (P6): only the person presses the dashboard's buttons"))}
INSTEAD = (". This command would do it in their place. Write down what you advise and why, and end your work with that: "
           "the person decides, in the conversation or on the dashboard.")
ALONE = (". The studio works by itself here, and nobody is there who could have said it. What waits for the person stands on the dashboard. What "
         "stands on no card there goes into a question: `python tools/question.py ask`. Go on with something else until they have answered. "
         "If they have just written it into this conversation, ask them to write it once more, and record it before anything else.")
# Word for word as in protect_tests.py, which may be broken when this is needed.
NO_YES = ("No yes on the page opens this, and the person does not see this window, so do not ask for it. Go on with what does not need it. When a piece of a "
          "game cannot go on without it, put it aside and write the fault down: `python tools/studio_events.py fault \"<one sentence for the person: what is put "
          "aside>\" --why \"<what went wrong, and where>\" --about \"<slug> T-0001\"`.")
# What git does here is the work of tools/worktree.py: it commits, puts aside what is not committed, or hides that it has changed.
GIT_BY_HAND = ("add", "stage", "commit", "stash", "reset", "merge", "pull", "rebase", "cherry-pick", "revert", "am", "update-index")
SAVE = "`python tools/worktree.py save --project-dir <game> %s -m \"...\"%s`"


def who(payload):
    """(role, ticket, whether it is the builder of a ticket's copy, whether it is an agent). Never raises.

    An agent is whoever is not the person's own conversation: one with an agent_id, or whose role is not the human. The
    conversation itself may have an agent_type and no agent_id (claude --agent <name>): with the name of a role it counts
    as that role, with any other name it is the person.
    """
    kind = payload.get("agent_type")
    kind = kind.rsplit(":", 1)[-1].strip().lower() if isinstance(kind, str) else ""
    agent = isinstance(payload.get("agent_id"), str) and bool(payload.get("agent_id"))
    if not agent and kind not in ROLES:
        payload = dict(payload, agent_type=None)
    try:
        import protect_tests
        role, ticket, of_a_ticket = protect_tests.who_asks(payload)
    except BaseException:  # that file is missing or broken, or ends: the environment and the hook's own input still say who is asking
        role, ticket, of_a_ticket = (os.environ.get("STUDIO_ROLE") or "").strip().lower(), None, False
        if kind == "builder" or role and role not in ROLES:
            role = "builder"
        role = role or (kind if kind in ROLES else "system" if agent else "human")
    return role, ticket, of_a_ticket, agent or role != "human"


def with_files(payload, found):
    """The hook's input with what the command does, as factory_common.asker takes it: in "tickets" those for which it starts
    tools/ticket.py or tools/worktree.py, in "writes" the files that it writes.

    Without "writes" a command counts as work in every copy that it names, or that it is started in. So they are left out when
    something else may happen there too: git, a studio tool, a part that nobody could read, a path that is not known.
    """
    payload = dict(payload, tickets=found.tickets[:20]) if found.tickets else payload
    if not found.writes:
        return payload
    from shell_words import MARKS
    paths = [MARKS.sub("x", one.path) for one in found.writes]
    inside = [path for path in paths if COPY.search(path)]
    if not inside and (found.trouble or found.gits or found.starts or any(MARKS.search(one.path) for one in found.writes)):
        return payload
    return dict(payload, writes=(inside or paths)[:20])


# ---------------------------------------------------------------- 2. files

class Files:
    """Judges the files that a command would write. `first` gives (control, reason, path) for the first that is blocked."""

    def __init__(self, found, role, ticket, of_a_ticket, words, guard, session=None):
        self.session, self.role, self.ticket, self.of_a_ticket, self.words, self.guard = session, role, ticket, of_a_ticket, words, guard
        self.end, self.count, self.answers, self.writes, self.top = time.process_time() + SECONDS, 0, {}, found.writes, found.top
        self.gone, self.made, self.asks, self.fresh, self.sure = set(), set(), found.ask, found.fresh, True
        self.found, self.back, self.looked = found, None, 0
        self.alone, self.takes = role == "human" and guard.alone(session), False  # takes: this write takes away what was there
        # the names and endings that the file guard has a rule for: every text in its constants
        self.named = {text.lower() for name, value in vars(guard).items() if name.isupper() for text in (
            value if isinstance(value, tuple) else [value]) if isinstance(text, str)}

    def first(self):
        for write in self.writes:
            (self.gone if write.kind == "gone" else self.made).add(self.words.norm(self.meant(write.path)))
        for write in self.writes:
            path, result, self.takes = self.meant(write.path), None, write.kind in ("gone", "git")
            self.sure = self.thrown_away(path) and self.certain(write.path) and not self.leads_back()
            if self.role == "builder" and not self.words.exact(write.path):
                result = self.unknown(write.path)
            if self.tired():
                return None if self.role != "builder" else self.too_many(path)
            result = result or (self.git(write, path) if write.kind == "git" else self.one(write, path))
            if result:
                return result
        return None

    def ask(self, path):
        """What the file guard says about a path: (control, reason, path) or None."""
        folder, _, name = path.rpartition("/")
        plain, key = ORDINARY.fullmatch(name.lower()), (path, self.takes, self.sure)
        if plain and not {plain.group(), plain.group(1)} & self.named and not os.path.islink(path):
            key = folder, plain.group(1), self.takes  # thousands of files in one folder: one answer
        if key not in self.answers:
            self.count += 1
            try:
                result = self.guard.decide(path, self.role, None, self.of_a_ticket, self.session, self.sure) or self.a_record(folder, name)
            except Exception as e:  # as in protect_tests.main: a path nobody can judge is not known to be allowed
                result = None if self.role == "human" else (
                    "C5", "C5/C3 test and spec protection (P2, P1): role %r may not write %s: the path could not be judged (%s), "
                    "so it cannot be checked against the protected folders. Stop and escalate to tech-lead or the human."
                    % (self.role, path, e.__class__.__name__))
            self.answers[key] = result and (result[0], result[1], path)
        return self.answers[key]

    def a_record(self, folder, name):
        """What stops a studio that works by itself from taking away a request, an experiment or a ticket of a game: that would give it up, or
        take back the person's yes. Not in a ticket's copy, where work comes and goes."""
        if name.lower() == "game.json" and (self.role != "human" or self.alone) and not (self.takes and self.role == "system") and os.path.isfile(folder + "/game.json") and "templates" not in \
                folder.split("/") and not self.sure:  # where something is tried out it may be written, but not when the same command leads it back
            return ("C19", "C19 human gates (P6): no command writes the game.json of a game that is there (%s). It holds what the person has said the game shall "
                    "run on, and a command does not show what it changes. Something else in it is changed with the edit tool." % name)
        if not (self.alone and self.takes and RECORD.fullmatch(name) and folder.rpartition("/")[2] in ("requests", "experiments", "tickets")
                and os.path.isfile(folder + "/../game.json")) or COPY.search(folder):
            return None
        return ("C25", "C25 request contract (P1, P6): while the studio works by itself nobody takes away a request, an experiment or a ticket (%s), "
                "or what was decided about it. Giving it up is the person's: `python tools/question.py ask`, with `decides` in that choice." % name)

    def tired(self):
        return self.count > FILES or time.process_time() > self.end

    # ---- one path

    def one(self, write, path):
        """Judge a file, or a folder with all that is in it, that is written, moved or deleted."""
        parts = self.words.norm(path).split("/")
        low = [part.lower() for part in parts]
        for at, part in enumerate(low if write.kind == "gone" else ()):  # Godot makes all of that anew, and dotnet that of the tests
            if part == self.guard.GODOT_DIR or part in ("bin", "obj") and low[at - 1] == "simtests":
                return self.ask("/".join(parts[:at - (part != self.guard.GODOT_DIR)] + ["x"]))
        if (write.tree or write.kind == "gone") and self.thrown_away(path):
            return None
        filled = write.tree and write.kind == "write" and os.path.isdir(path)  # the folder is there and stays: only what is in it counts
        result = None if filled else self.ask(path)
        if result and result[0] == "C24":
            result = self.of_godot(write, path)
        if result or not write.tree:
            return result
        result = self.ask(path + "/x")  # the folder may be a protected one itself
        if result and result[0] == "C24":
            result = self.ask(path.rpartition("/")[0] + "/x")
        return result or self.beneath(write, path)

    def thrown_away(self, path):
        """True where somebody only tries something: in no studio, no ticket's copy, and no game but a copy of one that nobody keeps. There
        a folder comes and goes as a whole, with what only Godot writes (C24)."""
        inside = (path if os.path.isdir(path) else path.rpartition("/")[0]) + "/x"
        key = "thrown away", inside
        if key not in self.answers:
            p = Path(os.path.realpath(inside))
            try:
                self.answers[key] = not (self.guard.in_the_studio(p) or self.guard.in_a_copy(p)) and self.guard.is_scratch(
                    p, self.guard.holding(p, "game.json"))
            except (OSError, ValueError):
                self.answers[key] = False
        return self.answers[key]

    def leads_back(self):
        """True if what is written in a place to try something in could come into a game by this command, or may be a file of one already."""
        if self.back is None:
            found, words = self.found, self.words
            self.back = found.links or bool(LINKS.search(found.command)) or any(git.sub in REPOSITORY for git in found.gits) or any(
                w.source and w.kind == "write" and (not words.exact(w.source) or self.thrown_away(w.source)) and not self.thrown_away(self.meant(w.path))
                for w in found.writes) or any(self.holds_a_link(source) for source in dict.fromkeys(found.taken))
        return self.back

    def holds_a_link(self, source):
        """True if what is copied or moved has a second name somewhere, or may have one: whoever writes into it afterwards writes there too."""
        known = source if self.words.exact(source) else source[:self.words.MARKS.search(source).start()].rpartition("/")[0]
        places = [known.rstrip("/")]
        while places:
            self.looked += 1  # counted for itself: where `count` is too high, nobody looks at what else the command writes
            if not places[-1] or self.looked > FILES:
                return True
            try:
                about = os.lstat(places[-1])
                if stat.S_ISDIR(about.st_mode) and getattr(about, "st_reparse_tag", 0) != JUNCTION:
                    places[-1:] = [entry.path for entry in os.scandir(places[-1])]
                elif stat.S_ISREG(about.st_mode) and about.st_nlink < 2:
                    places.pop()
                else:
                    return True
            except FileNotFoundError:  # the command itself makes it first, out of something that is looked at as well
                places.pop()
            except OSError:
                return True
        return False

    def of_godot(self, write, path):
        """The file is Godot's own (C24). None when it may go all the same, else what stops it."""
        neutral = path.rpartition("/")[0] + "/x"  # what else speaks against a file in this folder
        owner, ending = os.path.splitext(self.words.norm(path))
        if ending.lower() in (".uid", ".import"):
            along = owner in self.gone if write.kind == "gone" else owner in self.made and self.moved(path)
            if along or write.kind == "gone" and not os.path.lexists(owner):
                return self.ask(owner) or self.ask(neutral)
        return self.ask(path)

    def moved(self, path):
        """True if a file of this ending is moved in the same command: one that is made up is not."""
        ending = os.path.splitext(path)[1]
        return any(gone.endswith(ending) and not self.thrown_away(gone) for gone in self.gone)  # there anybody may have written it

    def matters(self, folder):
        """True inside a studio, a game or a ticket's copy. Elsewhere the names of folders say nothing."""
        p = Path(folder) / "x"
        try:
            return self.guard.in_the_studio(p) or self.guard.in_a_copy(p) or bool(self.guard.game_roots(p, False))
        except (OSError, ValueError):
            return True

    def beneath(self, write, top):
        """Judge what lies in a folder that is moved, copied or deleted as a whole."""
        source = (write.source or top).rstrip("/") or "/"
        code = top.rstrip("/") + "/Assets"
        if self.role == "qa" and write.kind == "write" and os.path.isdir(code) and not (self.words.exact(source) and os.path.isdir(source)):
            return self.ask(code + "/x")  # code may come with it, and nobody knows yet whether that was changed
        if not self.words.exact(source) or not self.matters(top) or not os.path.isdir(source):
            return None
        tried = self.thrown_away(source) and not self.thrown_away(top)
        changed = tuple(one + "/" for one in self.made if (one + "/").startswith(self.words.norm(source) + "/")) if write.source else ()  # by this very command
        whole = set()  # folders of games, and of studios that are not this one, that go along as a whole
        home = str(self.guard.STUDIO_HOME).replace("\\", "/")
        for folder, folders, files in os.walk(source):
            here = folder.replace("\\", "/")
            below = here[len(source.rstrip("/")):]
            if any(name in files for name in ("project.godot", "game.json")) or "studio.json" in files and here != home or any(
                    below.startswith(w + "/") for w in whole):
                whole.add(below)
                if stopped := self.whole_game(top.rstrip("/") + below, write.kind == "gone"):
                    return stopped
            folders[:] = sorted({*folders} - {*self.words.SKIPPED}, key=lambda f: (f == self.guard.COPIES_DIR, f))  # a game before its copies
            for name in files:
                if self.tired():
                    return None if self.role != "builder" else self.too_many(top)
                result = self.ask(top.rstrip("/") + below + "/" + name)
                if tried and result and result[0] == "C24" and not same(folder + "/" + name, result[2]):
                    return result
                if result and result[0] == "C5" and self.role == "qa":  # code of the game in a ticket's copy
                    came, there = self.words.norm(here + "/" + name) + "/", top.rstrip("/") + below + "/" + name
                    if write.source and write.kind == "write" and not came.startswith(changed) and same(folder + "/" + name, there):
                        continue  # that lies there already
                    return result[0], result[1], there
                if result and result[0] == "C19" and same(folder + "/" + name, result[2]):
                    continue  # a try that went well comes back with all that stood there before
                if result and (result[0] in NOT_BY_HAND or name.lower() in (*self.guard.PERSONS_PAGES, self.guard.STYLE[1]) or below.lower().endswith(
                        "/" + "/".join(self.guard.STAR))) and below in whole:
                    result = None if self.role != "builder" else self.ask(top.rstrip("/") + below + "/x")
                if result and result[0] == "C24" and os.path.splitext(name)[1] in (".uid", ".import") and os.path.splitext(name)[0] in files:
                    continue  # it goes with its file, which is judged itself
                if result:
                    return result
        return None

    def whole_game(self, path, gone):
        """What stops a command that takes away (gone) a whole game of this studio or a ticket's copy, or that writes another game over one."""
        p = Path(os.path.realpath(path)) / "game.json"
        copy = COPY.search(p.as_posix())  # a ticket's copy lies in a folder beside its game
        if not p.is_file() or copy and not gone:
            return None
        import factory_common as fc
        places = [fc.studio_root() / place for place in ["games", *(game["path"] for game in fc.load_studio_json().get("projects", []))]]
        theirs = self.role == "human" and not (self.alone and not copy)  # the person is there, or it is only a copy
        if not any(self.guard.depths_of(place.parent if copy else place, p) for place in places) or theirs and not self.asks(
                p.parent.as_posix(), "status", "--porcelain", paths=["."]):
            return None
        if copy:
            return ("C12", "C12 worktree isolation (P4): a ticket's copy (%s) is taken away with `python tools/worktree.py remove`, which keeps "
                    "what is not saved in it." % copy.group().strip("/"), path)
        return ("C25", "C25 request contract (P1, P6): this would take away a whole game, or write another one over it (%s). The person's own "
                "words, requests and decisions lie in it, and %s" % (p.parent.name, (
                    "something in it is not committed. Commit it first, for nothing else brings it back." if theirs else
                    "nobody is there who could have said so: the studio works by itself." if self.alone else
                    "only the conversation with the person may take a game away. If it has to go, say so in your answer, and why.")), path)

    def too_many(self, path):
        return ("C5", "C5/C3 test and spec protection (P2, P1): role 'builder' may not run a command that touches more files than can be "
                "looked at (%s). Name the files, or take a smaller folder." % path, path)

    def git(self, write, path):
        """Judge what git puts back. Its content was judged when it was committed, so C24 does not count."""
        if write.names is None and self.role == "builder" and os.path.isdir(path) and self.top(path):  # it did not say which files
            result = self.unknown(path + "/" + self.words.SOME)
            if result:
                return result
        for one in [n.rstrip("/") for n in write.names] if write.names is not None else [path + "/x" if os.path.isdir(path) else path]:
            if self.tired():
                return None if self.role != "builder" else self.too_many(path)
            result = self.ask(one)
            if result and result[0] == "C24":
                result = self.ask(one.rpartition("/")[0] + "/x")
            if result and result[0] == "C3" and self.role == "human" and not self.alone:  # the style as it was committed is one that they took
                result = None
            if result and self.role == "builder" and result[0] not in ("C12", "C16"):
                return result[0], result[1] + " To take back a change of your own there: %s." % (SAVE % (self.ticket or "T-0001", " --put-back")), one
            if result and result[0] != "C12":
                return (result[0], result[1] + " Here git would take away what was written there since. Name the files that you mean%s."
                        % (", or commit it first" if self.role in ("human", "system") else ""), one)
            if result:
                return result
        return None

    # ---- paths that are not known in full

    def certain(self, path):
        """True if it is known which folder a path leads into. That is so for one that `mktemp` has just made, and for a * that the shell
        fills in, when the file lies in such a folder or in a copy of a game: what is there and fits is judged by its own name."""
        words, made = self.words, next((folder for folder in self.fresh if path.startswith(folder + "/")), "")
        path = words.MARKS.sub("x", made) + path[len(made):]
        folder, _, name = path.rpartition("/")
        if words.exact(path) or words.exact(folder) and words.ANY not in name:
            return True
        if any(sign in folder for sign in (words.ANY, words.PART, words.SOME)) or words.ANY in name:
            return False
        known = folder[:words.MARKS.search(folder).start()].rpartition("/")[0]
        return bool(made or self.guard.holding(Path(known) / "x", "game.json"))

    def meant(self, path):
        """The path that is judged for one with marks: its known parts, with a made-up name in the place of the marks."""
        words = self.words
        if words.exact(path):
            return path
        made = "/".join(words.MARKS.sub("x", p) for p in path.split("/") if p not in (words.DEEP, words.SOME))
        return made if made.startswith("/") or words.DRIVE.match(made) else "/unknown/" + made

    def unknown(self, path):
        """Stop the builder when what is not known of a path could lead into a protected place."""
        words, guard = self.words, self.guard
        shown = re.sub(words.MARKS, "...", path)
        reason = ("C5/C3 test and spec protection (P2, P1): role 'builder' may not write to a place that nobody can know before the command "
                  "runs (%s): %s. Write the path out.")
        if path.startswith(words.ANY):
            return ("C5", reason % (shown, "it could be a test, a spec or a setting"), shown)
        at = min((path.index(sign) for sign in (words.ANY, words.SOME) if sign in path), default=-1)
        if at < 0 or not self.matters(path[:at].rpartition("/")[0] or "/"):
            return None
        rest = words.MARKS.sub("x", path[at + 1:])
        for place in [*guard.PROTECTED_DIRS, "/".join(guard.ENGINE_TESTS), *guard.GUARD_DIRS]:
            result = self.ask(path[:at] + place + ("" if rest.startswith("/") else "/x") + rest)
            if result:
                return (result[0], reason % (shown, "it could lead into %s/" % place), shown)
        return None


def same(one, other):
    """True if two files hold the same."""
    try:
        return filecmp.cmp(one, other, shallow=False)
    except OSError:
        return False


# ---------------------------------------------------------------- 3. what only the person records

def works_alone(session):
    """True in the conversation of a studio that works by itself. Never raises."""
    try:
        import protect_tests
        return protect_tests.alone(session)
    except BaseException:  # as with every other broken part, the conversation goes on
        return False


OTHER_LOG = re.compile(r"STUDIO_(?:EVENTS|TRACE|ROOT)\b")
ANOTHER_PLACE = re.compile(r"(?i)STUDIO_PHOTOS_FROM[\"'\])}]*\s*(?:[=:,]|http)")  # where the tests let tools/photos.py fetch from: set for the dashboard, it would say what
# the person gets


def for_the_person(found, alone, command=""):
    """(control, reason, None) when the command would record what only the person decides. alone: the conversation itself asks. Then it
    names no other log either: what the person has said there, somebody else has written."""
    control, says = record_of(found, alone)
    if alone and not control and OTHER_LOG.search(command) and any(
            (s.tool, a) in ANSWERED or (s.tool, a) == ("request", "begin") for s in found.starts for a in s.args):
        control, says = "C19", "C19 human gates (P6): what the person has said stands in this studio's own log, and this command names another one"
    if not control and ANOTHER_PLACE.search(command):
        control, says = "C19", "C19 human gates (P6): where photographs are fetched from stands in catalog/photos.json, and only a test names another place"
    return (control, says + (ALONE if alone else INSTEAD), None) if control else None


def record_of(found, alone):
    """(control, what it says) for what the command would record that is the person's, or (None, "")."""
    for start in found.starts:
        words = [a for a in start.args if not a.startswith("-")]
        first = words[0] if words else ""
        if start.tool == "studio_events" and first == "emit":
            kinds = []
            for i, a in enumerate(start.args):
                name, sign, value = a.partition("=")
                if len(name) > 2 and "--type".startswith(name):
                    kinds.append(value if sign else start.args[i + 1] if i + 1 < len(start.args) else "")
            if any(k.strip() == "gate.decided" or found.marks.search(k) and not start.why for k in kinds):
                return GATE
        elif start.tool in PERSONS:
            verbs, control, says = PERSONS[start.tool]
            if first in verbs and list(start.args) in ([first, "-h"], [first, "--help"]):  # it prints how it is called, and decides nothing
                continue
            if alone and (start.tool == "running" and first in ("begin", "end") or (start.tool, first) in ANSWERED and any(
                    a.startswith("--answer") for a in start.args)):
                continue
            if first in verbs or found.marks.search(first):
                return control, says
    return next((CALLS[name] for name in CALLS if name in found.calls), (None, ""))


# ---------------------------------------------------------------- 4. who asks

def not_said(start, role, ticket):
    """(control, reason, None) for a studio tool that is started where `--as` cannot be written behind its name, and for a tool, a
    program or a `claude` that the command itself tells something else. None for every other start."""
    claude = start.tool == "claude"
    for name, given, known in ("STUDIO_ROLE", start.role, role), ("STUDIO_TICKET", start.ticket, ticket):
        given = known if given is None else given.strip()
        if not known or given.lower() == known.lower():
            continue
        if start.tool in IN_FRONT or given.lower() not in ("", "human") and known != "builder":  # `--as` counts more (factory_common)
            return ("C16", "C16 event log (P5, P3): this command sets %s itself, and %s would take that for who asks. Leave it out: a hook "
                    "says who asks." % (name, "what it starts" if start.tool in IN_FRONT else "tools/%s.py" % start.tool), None)
    if not start.why or claude and role in ("human", "system"):
        return None
    if claude:
        return ("C16", "C16 event log (P5, P3): the studio's hooks would not run in this session of Claude Code (%s). Nobody would write down "
                "what it does, or stop it at a test or a scene. Start it in the studio's folder, with the settings that lie there."
                % start.why, None)
    return ("C16", "C16 event log (P5, P3): tools/%s.py has to know who asks. A hook writes that behind the tool's name, and here it cannot "
            "(%s). Start it as a command of its own, with its name written out: `python tools/%s.py ...`"
            % (start.tool, start.why, start.tool), None)


def with_as(command, starts, role, ticket, power=False):
    """The command with `--as <role>[/T-0001]` behind the name of every studio tool, and without one that was typed.

    In front of a `claude` that it starts, or of a program that works with the studio's tools, stand STUDIO_ROLE and STUDIO_TICKET, or in
    PowerShell at the very beginning.
    """
    ticket = ticket if isinstance(ticket, str) and TICKET.fullmatch(ticket) else ""
    known = [("STUDIO_ROLE", role)] + ([("STUDIO_TICKET", ticket)] if ticket else [])
    session = "".join(("$env:%s = '%s'; " if power else "%s=%s ") % one for one in known)
    said = " --as " + role + ("/" + ticket if ticket else "")
    # What says it already stays word for word: behind a changed command Claude Code may refuse what came with it, or ask the person
    there = re.compile(r"\A%s" % re.escape(session) if power else r"(?:\A|(?<!\\)[;&|(\n])[ \t]*%s\Z" % re.escape(session))

    def told(start):
        return (start.role, start.ticket or "") == (role, ticket) and there.search(command, 0, len(command) if power else start.at)

    changes = {(start.at, start.at, session if start.tool in IN_FRONT else said) for start in starts if start.tool not in IN_FRONT or not told(start)}
    for start in starts:
        for begin, end in start.typed:
            while begin > start.at and command[begin - 1] in " \t":
                begin -= 1
            changes.add((begin, end, ""))
    for begin, end, text in sorted(changes, reverse=True):
        command = command[:begin] + text + command[end:]
    return command


# ---------------------------------------------------------------- 5. git

def by_hand(found, role, ticket):
    """(control, reason, None) when an agent of the studio would commit something itself, or put aside what is not committed. An agent of
    another kind that keeps a ticket is the builder (factory_common.asker)."""
    for git in found.gits if role not in ("human", "system") else ():
        if git.sub in GIT_BY_HAND and not (git.sub == "stash" and git.args[:1] in (["list"], ["show"])):
            return refused(git, role, ticket, " To take back a change of your own: `git restore <file>`." if git.sub in ("stash", "reset") else "")
    return None


def refused(git, role, ticket, more=""):
    """(control, reason, None) for something that this role may not ask of git."""
    return ("C12", "C12 worktree isolation (P4): role '%s' may not run `git %s`. What you changed in a ticket's copy is saved with %s%s%s" % (
        role, git.sub, SAVE % (ticket or "T-0001", ""), ", and it comes into the game with `land`, after QA's yes and not by the builder. If "
        "something else has to happen, stop and say so." if role == "builder" else ". What you changed anywhere else is committed in the "
        "conversation with the person: say in your answer which files.", more), None)


def of_git(found, role, ticket):
    """(control, reason, None) for what git may not be asked for by the builder, or by any agent."""
    for git in found.gits:
        flags = [a for a in git.args if a.startswith("-")]
        letters = "".join(a[1:] for a in flags if not a.startswith("--"))
        words = [a for a in git.args if not a.startswith("-")]
        if git.sub == "push" and ("f" in letters or any(a.startswith(("--force", "--mirror")) for a in flags) or any(a[:1] == "+" for a in words)):
            return ("C12", "C12 worktree isolation (P4, P5): no agent may push with force. It throws away what others have pushed, and "
                    "nobody can say afterwards what was there. Push without it; if that is refused, stop and say so.", None)
        if git.message and ROLE_LINE.search(git.message):
            return ("C12", "C12 worktree isolation (P4, P5): nobody writes `Studio-Role:` into a message. That line says whose work a "
                    "commit is, and only `python tools/worktree.py save` writes it, for whoever asks.", None)
        if git.sub == "revert":
            return ("C12", "C12 worktree isolation (P4, P6): %s may run `git revert`. It would take back whatever that commit brought, also "
                    "a decision of the person's. %s" % (
                        ("while the studio works by itself, nobody", "What is wrong in the game is mended with a ticket. " + NO_YES) if role == "human" else
                        ("no agent", "The conversation with the person does it: say in your answer which commit, and why.")), None)
        if git.sets:
            return ("C12", "C12 worktree isolation (P4, P3): %s may write a setting of git, or change one for a single command. It can send the next "
                    "fetch or push to another place, or start a program. To read them is free: `git config --list`. %s" % (
                        ("while the studio works by itself, nobody", NO_YES) if role == "human" else
                        ("no agent", "If one is missing or wrong, say in your answer which, and why.")), None)
        if role == "builder" and forbidden(git, flags, letters, words):
            return refused(git, role, ticket)
    return None


def forbidden(git, flags, letters, words):
    """True for what the builder may not do with git beside GIT_BY_HAND: what moves its copy or its branch."""
    if git.sub in ("push", "switch", "filter-branch", "update-ref", "symbolic-ref"):
        return True
    if git.sub == "worktree":
        return words[:1] != ["list"]
    if git.sub == "branch":
        return any(sign in letters for sign in "dDmMcCf") or any(a.startswith(("--delete", "--move", "--copy", "--force")) for a in flags) or bool(
            words) and not any(a.startswith(("--list", "--contains", "--merged", "--no-merged", "--points-at", "--sort", "--format")) for a in flags
                               ) and "l" not in letters
    return git.moves


# ---------------------------------------------------------------- the hook

def judge(found, command, role, ticket, of_a_ticket, agent, session=None, alone=False):
    """(control, reason, path) when the command is blocked, else None. alone: see works_alone."""
    result = by_hand(found, role, ticket) if agent else None
    if result is None and found.writes:
        try:
            import protect_tests
            import shell_words
            result = Files(found, role, ticket, of_a_ticket, shell_words, protect_tests, session).first()
        except BaseException as e:  # also SystemExit, from a file that ends the program that loads it
            result = None if not agent else (
                "C5", "C5/C3 test and spec protection (P2, P1): this command writes files that could not be judged, for hooks/protect_tests.py, "
                "which knows the protected ones, does not work (%s). So no agent may run it. Stop and say so." % e.__class__.__name__, None)
    if result is None and (agent or alone):
        result = for_the_person(found, alone, command) or next(filter(None, (
            not_said(start, role if agent else "system", ticket) for start in found.starts if agent or start.tool in IN_FRONT)), None)
    if result is None and (agent or alone):
        result = of_git(found, role, ticket)
    if result is None and found.trouble:
        why = found.trouble[0]
        if agent and isinstance(found, Unread):
            result = ("C5", "C5/C3 test and spec protection (P2, P1): %s. So no agent may run this command. Stop and say so." % why, None)
        elif role == "builder":
            result = ("C5", "C5/C3 test and spec protection (P2, P1): this command could not be read (%s), so nobody can say what it writes, and "
                      "role 'builder' may not run it. Write it more simply, or as several commands." % why, None)
        elif agent and STUDIO_TOOL.search(command):
            result = ("C16", "C16 event log (P5, P3): this command names one of the studio's tools and could not be read (%s), so the tool "
                      "would not know who asks. Start the tool as a command of its own: `python tools/<tool>.py ...`" % why, None)
    return result


class Unread:
    """What takes the place of a reading when hooks/shell_words.py does not work."""

    def __init__(self, why):
        self.writes, self.starts, self.tickets, self.gits, self.calls, self.trouble = [], [], [], [], [], [why]


def reading(payload):
    """What the reader finds in the command of a hook's input; None when it has no command, or one that only looks."""
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or HARMLESS.fullmatch(command):
        return None
    try:
        import shell_words
        cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) and payload.get("cwd") else os.getcwd()
        # every other tool whose input holds a command starts Bash: Bash itself, Monitor
        return shell_words.read(command, "powershell" if payload.get("tool_name") == "PowerShell" else "bash", cwd)
    except BaseException as e:
        return Unread("hooks/shell_words.py, which reads commands, does not work (%s)" % e.__class__.__name__)


def told(payload):
    """The input of a hook with what its shell command does (with_files), and under "wrote" each file in a ticket's copy that it writes, moves or
    deletes, with "*" for what nobody knows before it runs. Never raises."""
    try:
        found = reading(payload)
        if not found:
            return payload
        from shell_words import MARKS
        wrote = [path for path in (MARKS.sub("*", one.path) for one in found.writes) if COPY.search(path)]
        return dict(with_files(payload, found), wrote=wrote) if wrote else with_files(payload, found)
    except BaseException:
        return payload


def report(result, role, ticket, payload, command):
    """Tell the agent why, then record control.blocked. Nothing here can undo the block: see main."""
    control, reason, path = result
    try:
        import protect_tests
        note = protect_tests.role_note()
    except BaseException:
        note = ""
    try:
        sys.stderr.write("BLOCKED [%s] %s%s\n" % (control, reason + (" The command would write %s." % path if path else ""), note))
    except Exception:
        pass
    import factory_common as fc
    try:
        project = fc.project_slug(path or payload.get("cwd"))
    except BaseException:
        project = "studio"
    fc.emit("control.blocked", reason, project=project, actor=role, ticket=ticket, control=control, status="blocked",
            data={"tool_name": payload.get("tool_name"), "file_path": path, "agent_id": payload.get("agent_id"),
                  "command": SECRET.sub(r"\1***", command[:COMMAND_SHOWN * 20])[:COMMAND_SHOWN]})


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")  # what reads this reads UTF-8, on Windows too
        except Exception:
            pass
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8-sig", "replace") or "{}")
    except Exception:
        return 0  # nothing here says what is asked for
    if not isinstance(payload, dict):
        return 0
    try:
        import factory_common
        factory_common.note_guards(payload.get("session_id"))
    except BaseException:  # the mark could not be left: `worktree.py create` will say so, and the command is judged all the same
        pass
    found = reading(payload)
    command = payload["tool_input"]["command"] if found else ""
    if found is None or not (found.writes or found.starts or found.gits or found.calls or found.trouble or ANOTHER_PLACE.search(command)):
        return 0
    role, ticket, of_a_ticket, agent = who(with_files(payload, found))
    session = payload.get("session_id")
    alone = not agent and bool(found.starts or found.calls or found.gits) and works_alone(session)
    result = judge(found, command, role, ticket, of_a_ticket, agent, session, alone)
    if result is not None:
        try:
            report(result, role, ticket, payload, command)
        except BaseException:  # even SystemExit: a block is not undone by what follows it
            pass
        return 2
    starts = found.starts if agent else [start for start in found.starts if alone and start.tool in IN_FRONT]
    if not starts:
        return 0
    changed = with_as(command, starts, role if agent else "system", ticket, payload.get("tool_name") == "PowerShell")
    if changed != command:
        try:
            sys.stdout.write(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "updatedInput": dict(payload["tool_input"], command=changed)}}) + "\n")
            sys.stdout.flush()
        except Exception:  # unchanged, the tool would take the agent for the person
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
