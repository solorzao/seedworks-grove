"""Rules the ticket and request tools share, each written once.

Controls: C1 (ticket contract), C25 (request contract). These are the low-level rules both
controls lean on: what a ticket id and a request id are, how text from a person is made safe
to write into a ticket, and how a request file is read, turned into bytes and replaced.
Principles: P3 (enforce, don't ask: one definition cannot drift from itself).

This module imports nothing else from tools/, so ticket.py, request_schema.py and
request.py can all import it without a cycle.

Python stdlib only.
"""
import contextlib
import hashlib
import json
import os
import re
import time
from pathlib import Path

# A ticket id is exactly what ticket.py hands out: "T-%04d". That is four digits up to
# T-9999 and, past that, as many digits as the number needs with no leading zero.
TICKET_ID = re.compile(r"T-(?:[0-9]{4}|[1-9][0-9]{4,})")


def is_ticket_id(value):
    return isinstance(value, str) and TICKET_ID.fullmatch(value) is not None


# A request id is R- and exactly four digits: request.py hands out R-0001 to R-9999.
REQUEST_ID = re.compile(r"R-[0-9]{4}")


def is_request_id(value):
    return isinstance(value, str) and REQUEST_ID.fullmatch(value) is not None


# An experiment id is E- and exactly four digits: experiment.py hands out E-0001 to E-9999.
EXPERIMENT_ID = re.compile(r"E-[0-9]{4}")


def is_experiment_id(value):
    return isinstance(value, str) and EXPERIMENT_ID.fullmatch(value) is not None


# On Windows a file cannot be replaced while another process has it open, and cannot be opened
# in the instant another process replaces it: each is refused with a PermissionError that is
# gone a few milliseconds later. A read and a replace are tried again after each of these
# pauses (seconds; about a third of a second in all) before the refusal is believed.
_MEETS_PAUSES = (0.005, 0.01, 0.02, 0.04, 0.08, 0.16)


def _past_a_meeting(action):
    """Run action(); while it raises PermissionError, run it again after each of _MEETS_PAUSES."""
    for pause in _MEETS_PAUSES:
        try:
            return action()
        except PermissionError:
            time.sleep(pause)
    return action()


def read_json(path):
    """Read a JSON file. Returns (value, bytes on disk, None) or (None, None, the exception).

    The exception is an OSError when the file could not be read, and a ValueError or
    RecursionError when what it holds is not JSON. A leading byte-order mark is allowed.
    What the value has to be (a request is a JSON object) is the caller's rule.
    A read that is refused because the file is being replaced at that instant is tried again
    (see _MEETS_PAUSES), so a reader beside a writer does not report a sound file as unreadable.
    """
    try:
        raw = _past_a_meeting(path.read_bytes)
    except OSError as e:
        return None, None, e
    try:
        return json.loads(raw.decode("utf-8-sig")), raw, None
    except (ValueError, RecursionError) as e:
        return None, None, e


def read_text(path, errors="replace"):
    """The text of a file, for a reader that takes what it can get: a byte that is no UTF-8 becomes a mark.

    A tool that writes the text back asks for errors="strict", and gets a UnicodeDecodeError for such a byte.
    Raises OSError when it cannot be read. Like read_json, it waits out the instant in which a tool replaces the file.
    """
    return _past_a_meeting(lambda: path.read_text(encoding="utf-8-sig", errors=errors))


def request_bytes(req):
    """The bytes a request record is stored as."""
    return (json.dumps(req, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


# What a decision names the version of a record by that the person read: see fingerprint().
FINGERPRINT = re.compile(r"[0-9a-f]{64}")


def is_fingerprint(value):
    return isinstance(value, str) and FINGERPRINT.fullmatch(value) is not None


def fingerprint(value):
    """One short name for exactly what a JSON value says, whatever its file is laid out like.

    The dashboard sends one with everything there is to decide on, and gets it back with the
    click (`seen`, and --expect of request.py). So a yes counts for what the person read, and
    not for something that was changed in between.
    """
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode("ascii")).hexdigest()


def one_line(text):
    """Text from a person as one line: every run of whitespace becomes a single space.

    Line breaks of every kind (\\n, \\r, \\x0b, \\x0c, \\x1c-\\x1e, \\x85, \\u2028, \\u2029)
    and tabs are whitespace, so the result cannot start a new front-matter line or a new
    list item in a ticket.
    """
    return " ".join(str(text).split())


def write_atomic(path, data, own_temp=False):
    """Put the bytes `data` at path in one step, so a failed write never leaves half a file.

    Raises OSError when it cannot; the file at path is then what it was, and no temp file
    is left behind. The temp file is `<name>.tmp`; with own_temp it is `<name>.<pid>.tmp`,
    this process's own, so two processes writing the same file can never share one.
    A replace that is refused because a reader has the file open at that instant is tried
    again (see _MEETS_PAUSES).
    """
    tmp = path.with_name("%s.%d.tmp" % (path.name, os.getpid()) if own_temp else path.name + ".tmp")
    try:
        tmp.write_bytes(data)
        _past_a_meeting(lambda: os.replace(str(tmp), str(path)))
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def write_new(path, data):
    """Make a new file at path with the bytes `data`. Raises FileExistsError when there is one already.

    When the write itself fails, the file this call had made is taken away again before the
    error is raised: an empty record would hold its id until somebody deleted it by hand.
    """
    fh = open(str(path), "xb")
    try:
        with fh:
            fh.write(data)
    except BaseException:
        try:
            path.unlink()
        except OSError:
            pass
        raise


class Busy(OSError):
    """`locked` could not have the lock: another process held it for the whole wait, or the
    lock file could not be opened at all."""


LOCK_WAIT = 10.0  # seconds a command waits for another one to finish its change
_LOCK_PAUSE = 0.02
# Seconds a lock file may go on refusing to open before that is taken as lasting. On Windows
# a lock file its last holder is taking away refuses for an instant; elsewhere nothing passes.
_OPEN_GRACE = 0.5 if os.name == "nt" else 0.0


def _try_lock(fd):
    """Take the operating system's lock on an open lock file, or raise OSError at once.

    The system gives the lock back when the process ends, however it ends, so a command that
    was killed never leaves the file locked.
    """
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _still_there(fd, lock):
    """True when the open lock file is still the file at its path (the last holder removes it).

    Always so on Windows, where a file that is open cannot be removed.
    """
    if os.name == "nt":
        return True
    try:
        mine, now = os.fstat(fd), os.stat(str(lock))
    except OSError:
        return False
    return (mine.st_dev, mine.st_ino) == (now.st_dev, now.st_ino)


@contextlib.contextmanager
def locked(path, wait=None):
    """Hold the lock for the file at path while a command reads it, changes it and writes it.

    Two commands that each read a file, change one thing and write the whole file back lose
    one of the two changes when they run at the same time. Inside `with locked(path):` only
    one process at a time is at work on that file; the others wait their turn, up to `wait`
    seconds (LOCK_WAIT when not given), and then raise Busy. Nothing is read or written by a
    command that raised Busy.

    The lock is the file `<name>.lock` beside path. It is there only while a command holds
    or waits for the lock, and it is not the file's content: reading path needs no lock.
    Raises Busy (an OSError) when the lock cannot be had; never anything else of its own.

    Only a lock file that opened and stayed locked by another process for the whole wait is
    "another command". A lock file that cannot be opened (a folder is in its place, it is
    read-only, the game's folder takes no new file or is not there) is said at once, or after
    _OPEN_GRACE where such a refusal can pass, with the system's own error: waiting and
    running the command again would not help.
    """
    lock = path.with_name(path.name + ".lock")
    started = time.monotonic()
    deadline = started + (LOCK_WAIT if wait is None else wait)
    refused_since = None  # when the lock file began to refuse to open, None while it opens
    while True:
        try:
            fd = os.open(str(lock), os.O_RDWR | os.O_CREAT, 0o644)
        except OSError as e:
            refused_since = time.monotonic() if refused_since is None else refused_since
            lasting = isinstance(e, (FileNotFoundError, NotADirectoryError))  # no folder to lock in
            if lasting or time.monotonic() - refused_since >= min(_OPEN_GRACE, deadline - started):
                raise Busy("cannot lock %s: %s" % (path.name, e)) from None
            time.sleep(_LOCK_PAUSE)
            continue
        refused_since = None
        try:
            _try_lock(fd)
            if _still_there(fd, lock):
                break
        except OSError:  # another process holds it
            pass
        os.close(fd)  # held, or the last holder removed that file as it let go: take the new one
        if time.monotonic() >= deadline:
            raise Busy("another command is changing %s; nothing was written, so run this one again" % path.name)
        time.sleep(_LOCK_PAUSE)
    try:
        yield
    finally:
        # Let go and take the lock file away. On Windows a file that is open cannot be removed,
        # so it is closed first; a command that opened it meanwhile keeps it and removes it
        # later. Elsewhere it is removed while still held: a command that had already opened
        # it sees that it is gone (_still_there) and takes the new one.
        if os.name == "nt":
            os.close(fd)
        try:
            os.unlink(str(lock))
        except OSError:
            pass
        if os.name != "nt":
            os.close(fd)


# Front matter is the block between a first line that is exactly --- and the next line
# that is exactly ---. Nothing else closes it, so text in a value cannot end it early.
_FRONT_MATTER = re.compile(r"\A(\ufeff?---\r?\n)(.*?)(\r?\n---(?:\r?\n|\Z))(.*)\Z", re.S)
_LINE_BREAK = re.compile(r"\r\n|\r|\n")


def _key_of(line):
    return line.split(":", 1)[0].strip() if ":" in line else None


def front_matter_pairs(text):
    """Every `key: value` line of a ticket's front matter, in order; [] when it has none."""
    m = _FRONT_MATTER.match(text)
    if not m:
        return []
    return [(_key_of(line), line.split(":", 1)[1].strip())
            for line in _LINE_BREAK.split(m.group(2)) if ":" in line]


def split_front_matter(text):
    """Return (front matter as a dict, body). A key written twice keeps its last value."""
    m = _FRONT_MATTER.match(text)
    if not m:
        return {}, text
    return dict(front_matter_pairs(text)), m.group(4)


def set_front_matter(text, key, value):
    """Return text with `key: value` in its front matter, or None when it has none.

    Only the front matter changes, never a line of the body that happens to look the same.
    The first line holding the key is rewritten and any later one is dropped; with no such
    line, one is added at the end of the block. With the value None every such line goes.
    """
    m = _FRONT_MATTER.match(text)
    if not m:
        return None
    eol = "\r\n" if m.group(1).endswith("\r\n") else "\n"
    out, done = [], False
    for line in _LINE_BREAK.split(m.group(2)):
        if _key_of(line) != key:
            out.append(line)
        elif not done and value is not None:
            out.append("%s: %s" % (key, value))
            done = True
    if not done and value is not None:
        out.append("%s: %s" % (key, value))
    return m.group(1) + eol.join(out) + m.group(3) + m.group(4)


def request_refs(text):
    """Every request_ref value in a ticket's front matter, blank ones left out.

    The ticket tool and the request contract both read a ticket through this module, so
    they cannot disagree about which request a ticket names.
    """
    return [value for key, value in front_matter_pairs(text) if key == "request_ref" and value]


_COMMENT = re.compile(r"<!--.*?-->", re.S)


def section_text(body, name):
    """Text under '## name' up to the next '## ' heading, comments stripped."""
    m = re.search(r"^##[ \t]+%s[ \t]*$(.*?)(?=^##[ \t]|\Z)" % re.escape(name), body, re.S | re.M | re.I)
    if not m:
        return ""
    return _COMMENT.sub("", m.group(1)).strip()


# The one picture that everything in a story leads to. It has a line of its own in the plan, so that no tool has to guess which sentence is meant.
_GREAT = re.compile(r"^[ \t]*(?:(?:[-*]|#+)[ \t]+)?\**The great moment\**:\**[ \t]*(\S.*)$", re.M | re.I)
GREAT = "its own camera, its own light, everybody in it who belongs there, and nothing in front of them"


def great_moment(game_dir):
    """What docs/spec.md says behind "The great moment:", "" when it has no such line."""
    try:
        found = _GREAT.search(_COMMENT.sub("", read_text(Path(game_dir) / "docs" / "spec.md")))
    except OSError:
        return ""
    return one_line(found[1]) if found else ""


# How one done_when entry of a request reads in a ticket's "Acceptance criteria": the outcome,
# then the kind of check and the evidence in brackets. request.py writes a criteria line from
# this and C25 finds the outcome again with it, so the two cannot drift apart.
_CRITERION = "%s (%s: %s)"
# What may stand in front of a criterion on its line: "- ", "* ", "1. ", and a checkbox.
_LIST_MARKER = re.compile(r"(?:[-*]|[0-9]+\.)[ \t]+(?:\[[ xX]\][ \t]+)?")
COMMENT_MARKS = ("<!--", "-->")


def criterion(outcome, check, evidence):
    """One done_when entry as the text of a criteria line, without its list marker."""
    return _CRITERION % (one_line(outcome), check, one_line(evidence))


def criterion_line(outcome, check, evidence):
    """The line request.py writes into a ticket for one done_when entry."""
    return "- [ ] " + criterion(outcome, check, evidence)


def _criterion_ends(outcome, check):
    """What comes before and after the evidence in a criterion: ("<outcome> (<check>: ", ")")."""
    return tuple((_CRITERION % (one_line(outcome), check, "\0")).split("\0"))


def is_criterion(text, outcome, check):
    """True when text, a criteria line without its marker, is this outcome and nothing else.

    It is the outcome alone, or the outcome followed by its kind of check and some evidence
    in brackets, as `criterion` writes it. The evidence may have been reworded; the outcome
    and the kind of check may not. A line that only contains the outcome is another line.
    """
    text = one_line(text)
    head, tail = _criterion_ends(outcome, check)
    return text == one_line(outcome) or (
        text.startswith(head) and text.endswith(tail) and len(text) > len(head) + len(tail))


def same_criterion(a, b):
    """True when a ticket line for one of two done_when entries could carry the other too.

    That is so when the two outcomes are the same text, or when one of them, with the start
    of the brackets `criterion` adds, is how the other begins once it has its own.
    """
    if one_line(a["outcome"]) == one_line(b["outcome"]):
        return True
    one, two = _criterion_ends(a["outcome"], a["check"])[0], _criterion_ends(b["outcome"], b["check"])[0]
    return one.startswith(two) or two.startswith(one)


def criteria(ticket_text):
    """Each line of a ticket's "Acceptance criteria" without its list marker or checkbox.
    Comments and blank lines are left out."""
    section = section_text(split_front_matter(ticket_text)[1], "Acceptance criteria")
    lines = (line.strip() for line in section.splitlines())
    return [_LIST_MARKER.sub("", line, count=1) if _LIST_MARKER.match(line) else line for line in lines if line]


def carries_outcome(ticket_text, entry):
    """True when the ticket's "Acceptance criteria" has a line that is this done_when entry.

    A whole line must be the outcome (see `is_criterion`): text elsewhere in the ticket,
    inside a comment, or as part of a longer line does not count.
    """
    return any(is_criterion(line, entry["outcome"], entry["check"]) for line in criteria(ticket_text))
