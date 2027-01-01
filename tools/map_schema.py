"""The game map: the parts a small game needs, and one game's decisions about them.

Controls: C28 (map contract: enforced by checks.py and tools/game_map.py).
Principles: P1 (a written contract before code), P3 (machine-checked, not trusted),
P6 (humans judge what machines can't: only the person marks a part).

A part may say what every new game has of it from its first day (`brought`): `has` in plain words, `proof`, the files of the
game without which it does not hold, `unless`, what a game can switch off so that it holds no more (`Frame.Escape = false;`), `ask`, the
questions that are left then, and `whole` when nothing has to be built for it. A game from before has no such file, and hears of none of it.

Two files. catalog/game-map.json is the studio's: the same parts for every game, each in the
stage where it first has to exist. <game>/game-map.json is one game's: for each part, whether
the game needs it, the person's reason when it does not, and the stage the person said it was
done for.

A part's state is worked out here from that file and from the requests and tickets that carry
the part's label. It is never stored, so /map, the gate brief, the producer's answer and check
C28 cannot disagree.

Both files can be written by hand, so nothing here raises on a wrong shape: the validators
return problems and the loaders return a safe value. Only `write_game_map` raises (OSError).

A request or a ticket file that nobody can read may hold open work on any part. `read_work` lists
those files: tools/game_map.py names them wherever it shows the map, and marks no part done while
there is one.

`contract_problems` is everything check C28 holds a game to: the studio's map and its guides,
the game's own file, the done marks against the labelled work, beside such a file the request and
ticket files that cannot be read, and every part label.

Python stdlib only.
"""
import json
import re
from pathlib import Path

import catalog_schema
import records
import request_schema
from ticket import FINISHED_STAGES, given_up, parts_in  # which tickets are finished or given up, and what they build, has one home: tools/ticket.py

MAP_FILE = "game-map.json"
STAGES = ("concept", "slice", "milestone", "release")  # the gate names: studio_events.GATES
NEEDED = ("later", "yes", "no")

DECIDE_LATER = "decide later"
NOT_NEEDED = "not needed"
NOT_STARTED = "not started"
IN_PROGRESS = "in progress"
WORK_FINISHED = "work finished"
DONE = "done for this stage"
STATES = (DECIDE_LATER, NOT_NEEDED, NOT_STARTED, IN_PROGRESS, WORK_FINISHED, DONE)
OPEN_STATES = (DECIDE_LATER, NOT_STARTED, IN_PROGRESS, WORK_FINISHED)  # still needs the person or the work
WHY_NEXT = {
    DECIDE_LATER: "Nobody has said yet whether this game needs it.",
    NOT_STARTED: "The game needs it and nothing has been started.",
    IN_PROGRESS: "Work on it is still open.",
    WORK_FINISHED: "The work is finished. Only you can say that it is done.",
}

_MAP_KEYS = ("version", "words", "stages", "parts")
_STAGE_KEYS = ("id", "title", "leaves_out")
_PART_TEXT = ("what", "why", "enough", "often_not_needed_when")
_PART_KEYS = ("id", "stage", "title") + _PART_TEXT + ("starter_questions", "guides", "answered_in", "brought")
_STAGE_LIST = ", ".join(STAGES)
_SLUG_RULE = "lowercase letters, digits and dashes"
_FILE_KEYS = ("map_version", "parts")
_ENTRY_KEYS = ("needed", "reason", "done")
_RETIRED = ("rejected", "superseded")  # requests whose work no longer counts
# How a game is mended after the studio map lost or renamed a part. Nothing does it for the person.
_MEND = ("once the person says so, delete this entry, or rename it to the part's new id "
         "(python tools/game_map.py affected lists every one)")

_SHOWN = 60  # the most characters of a key a problem repeats

_text = catalog_schema._text
_slug = catalog_schema._slug


def _one_line(value):
    return _text(value) and value.splitlines() == [value]  # no line break anywhere, the end included


def _whole(value, least):
    return isinstance(value, int) and not isinstance(value, bool) and value >= least


def _shown(name):
    """A key out of a file a person wrote, as a problem shows it: its repr, so a line break or a
    terminal escape in it stays on the line as an escape, and a very long one is cut short. A plain
    name reads the same as it would in quotes."""
    if isinstance(name, str) and len(name) > _SHOWN:
        return "%r (%d characters)" % (name[:_SHOWN] + "...", len(name))
    return repr(name)


def unusable(path, error):
    """What to say of a file that records.read_json gave this error for."""
    return "cannot read: %s" % error if isinstance(error, OSError) else request_schema.not_json(path, error)


def _unknown_keys(obj, allowed, label):
    prefix = "%s: " % label if label else ""
    return ["%sunknown key %s" % (prefix, _shown(key)) for key in sorted(obj) if key not in allowed]


# ---------------------------------------------------------------- the studio's map

def validate_map(game_map):
    """Return a list of problems with a parsed catalog/game-map.json; empty means valid."""
    if not isinstance(game_map, dict):
        return ["game map must be a JSON object"]
    problems = _unknown_keys(game_map, _MAP_KEYS, "")
    if not _whole(game_map.get("version"), 1):
        problems.append("'version' must be a whole number, 1 or more")
    words = game_map.get("words")
    if not isinstance(words, dict) or not all(_text(k) and _one_line(v) for k, v in words.items()):
        problems.append("'words' must be an object of term -> one plain line")

    stages = game_map.get("stages")
    if not isinstance(stages, list):
        problems.append("'stages' must be a list of {id, title, leaves_out}")
        stages = []
    for i, stage in enumerate(stages):
        if not isinstance(stage, dict):
            problems.append("stages[%d] must be an object" % i)
            continue
        label = "stage '%s'" % stage["id"] if _slug(stage.get("id")) else "stages[%d]" % i
        problems += _unknown_keys(stage, _STAGE_KEYS, label)
        for field in ("title", "leaves_out"):
            if not _one_line(stage.get(field)):
                problems.append("%s: '%s' must be one plain line" % (label, field))
    if isinstance(game_map.get("stages"), list) and \
            [s.get("id") if isinstance(s, dict) else None for s in stages] != list(STAGES):
        problems.append("'stages' must list exactly these ids, in this order: %s" % _STAGE_LIST)

    parts = game_map.get("parts")
    if not isinstance(parts, list) or not parts:
        problems.append("'parts' must be a non-empty list")
        return problems
    latest = -1  # the furthest stage seen so far, as an index into STAGES
    for i, part in enumerate(parts):
        if not isinstance(part, dict):
            problems.append("parts[%d] must be an object" % i)
            continue
        label = "part '%s'" % part["id"] if _slug(part.get("id")) else "parts[%d]" % i
        if not _slug(part.get("id")):
            problems.append("%s: 'id' must be %s" % (label, _SLUG_RULE))
        problems += _unknown_keys(part, _PART_KEYS, label)
        stage = part.get("stage")
        if not isinstance(stage, str) or stage not in STAGES:
            problems.append("%s: 'stage' must be one of: %s" % (label, _STAGE_LIST))
        elif STAGES.index(stage) < latest:
            problems.append("%s: stage '%s' comes after a part of stage '%s'; list the parts in stage order"
                            % (label, stage, STAGES[latest]))
        else:
            latest = STAGES.index(stage)
        if not _one_line(part.get("title")):
            problems.append("%s: 'title' must be one plain line" % label)
        for field in _PART_TEXT:
            if not _text(part.get(field)):
                problems.append("%s: '%s' must be a non-empty string" % (label, field))
        questions = part.get("starter_questions")
        if not isinstance(questions, list) or not 3 <= len(questions) <= 5 or not all(_text(q) for q in questions):
            problems.append("%s: 'starter_questions' must list 3 to 5 questions, each a non-empty string" % label)
        guides = part.get("guides")
        if not isinstance(guides, list) or not all(_slug(g) for g in guides):
            problems.append("%s: 'guides' must be a list of catalog topic names (%s); it may be empty"
                            % (label, _SLUG_RULE))
        if "answered_in" in part and not _text(part["answered_in"]):
            problems.append("%s: 'answered_in' must be a non-empty string when it is given" % label)
        if "brought" in part:
            problems += _brought_problems(part, "%s: 'brought'" % label)
    problems += catalog_schema._unique_ids(parts, "parts")
    return problems


def _brought_problems(part, label):
    its, asked = part["brought"], part.get("starter_questions")
    if not isinstance(its, dict):
        return ["%s must be an object {proof, has, unless, ask, whole}" % label]
    problems = _unknown_keys(its, ("proof", "has", "unless", "ask", "whole"), label)
    if not _one_line(its.get("has")):
        problems.append("%s: 'has' must be one plain line" % label)
    for field, some in (("proof", its.get("proof")), ("unless", its.get("unless", ["-"]))):
        if not isinstance(some, list) or not some or not all(_one_line(one) for one in some):
            problems.append("%s: '%s' must list at least one plain line" % (label, field))
    if not isinstance(its.get("whole", True), bool):
        problems.append("%s: 'whole' must be true or false" % label)
    ask = its.get("ask", [])
    if not isinstance(ask, list) or not all(_text(q) for q in ask) or isinstance(asked, list) and len(ask) > len(asked):
        problems.append("%s: 'ask' must list questions, and no more of them than 'starter_questions'" % label)
    return problems


def _switched_off(game_dir, names):
    """Does the game's own code set one of these to anything but true? What only a comment says does not count."""
    off = re.compile(r"^(?:(?!//).)*\b(?:%s)\s*=(?!=|\s*true\b)" % "|".join(map(re.escape, names)), re.M)
    texts = (path.read_text(encoding="utf-8", errors="replace") for path in (Path(game_dir) / "Assets" / "Game").rglob("*.cs"))
    return any(off.search(text) for text in texts if any(name in text for name in names))


def brought(part, game_dir):
    """What this game has of a part from its first day, or None: a file that proves it is not there, or the game has switched it off."""
    its = part.get("brought")
    try:
        there = its and all((Path(game_dir) / name).is_file() for name in its["proof"])
        return its if there and not ("unless" in its and _switched_off(game_dir, its["unless"])) else None
    except (OSError, ValueError):
        return None


def has_already(part, game_dir):
    """The same in words, or "". They read alike in a terminal, in a brief and on the dashboard."""
    its = brought(part, game_dir)
    return its["has"] + (" Nothing has to be built, unless you want more." if its.get("whole") else "") if its else ""


def questions(part, game_dir):
    """The starter questions of a part, without those that the game answers already."""
    return (brought(part, game_dir) or {}).get("ask", part["starter_questions"])


def map_path(catalog_root=None):
    """Where the studio's map is. The catalog root is read when called, so a test can move it."""
    return Path(catalog_root or catalog_schema.CATALOG_ROOT) / MAP_FILE


def read_map(catalog_root=None):
    """Read and validate catalog/game-map.json: (the map, []) or (None, problems)."""
    value, _, error = records.read_json(map_path(catalog_root))
    if isinstance(error, FileNotFoundError):
        return None, ["catalog/%s is missing" % MAP_FILE]
    if error is not None:
        return None, ["catalog/%s: %s" % (MAP_FILE, unusable(map_path(catalog_root), error))]
    problems = ["catalog/%s: %s" % (MAP_FILE, p) for p in validate_map(value)]
    return (None, problems) if problems else (value, [])


def load_map(catalog_root=None):
    """The studio's map, or None when the file is missing, unreadable or not valid."""
    return read_map(catalog_root)[0]


def guide_problems(game_map, engine, catalog_root=None):
    """Guides of a valid map that have no topic file for this engine.

    A guide is a bare topic name. It is looked up the way a request's topic is:
    catalog_schema.load_topic(engine, guide). An engine that is not a simple name gives no
    problems here: the game's game.json is then C7's problem, not the map's.
    """
    if not _slug(engine):
        return []
    return ["catalog/%s: part '%s': guide '%s' has no topic file catalog/%s/%s.json"
            % (MAP_FILE, part["id"], guide, engine, guide)
            for part in game_map["parts"] for guide in part["guides"]
            if catalog_schema.load_topic(engine, guide, catalog_root) is None]


def part_ids(game_map):
    """The part ids of a valid map, in the map's order."""
    return [part["id"] for part in game_map["parts"]]


def part_by_id(game_map, part_id):
    """One part of a valid map, or None when the map has no such part."""
    return next((part for part in game_map["parts"] if part["id"] == part_id), None)


# A label is text off a request or a ticket, so each of these shows it through _shown.
_NOT_AN_ID = "%s is not a part id; a part id looks like core-loop"
_NOT_ON_MAP = "part %s is not on the game map (catalog/" + MAP_FILE + ")"


def known_part_ids(catalog_root=None):
    """The part ids of the studio's map, in map order; None when the map is missing or not valid."""
    game_map = load_map(catalog_root)
    return None if game_map is None else tuple(part_ids(game_map))


def label_problem(part, catalog_root=None):
    """Why `part` cannot label a request or a ticket, or None when it can.

    The answer is a clause with no full stop, so a caller can put it in a longer message.
    """
    if not _slug(part):
        return _NOT_AN_ID % _shown(part)
    ids = known_part_ids(catalog_root)
    if ids is None:
        return "part %s cannot be checked: catalog/%s is missing or not valid" % (_shown(part), MAP_FILE)
    if part not in ids:
        return _NOT_ON_MAP % _shown(part)
    return None


# ---------------------------------------------------------------- one game's file

def validate_game_map(game_file, game_map=None):
    """Return a list of problems with a parsed <game>/game-map.json; empty means valid.

    With game_map (a valid studio map) a part the studio map does not have is a problem. A
    part the studio map has and the file lacks is not: it reads as "decide later".
    """
    if not isinstance(game_file, dict):
        return ["game map file must be a JSON object"]
    problems = _unknown_keys(game_file, _FILE_KEYS, "")
    if not _whole(game_file.get("map_version"), 1):
        problems.append("'map_version' must be a whole number, 1 or more")
    parts = game_file.get("parts")
    if not isinstance(parts, dict):
        problems.append("'parts' must be an object of part id -> {needed, reason, done}")
        return problems
    known = None if game_map is None else set(part_ids(game_map))
    for part_id, entry in parts.items():
        label = "part %s" % _shown(part_id)
        if not _slug(part_id):
            problems.append("%s: a part id must be %s" % (label, _SLUG_RULE))
            continue
        if known is not None and part_id not in known:
            problems.append("%s: is not a part of the studio map; %s" % (label, _MEND))
            continue
        if not isinstance(entry, dict):
            problems.append("%s: must be an object {needed, reason, done}" % label)
            continue
        problems += _unknown_keys(entry, _ENTRY_KEYS, label)
        needed = entry.get("needed")
        if not isinstance(needed, str) or needed not in NEEDED:
            problems.append("%s: 'needed' must be one of: %s" % (label, ", ".join(NEEDED)))
            needed = None
        reason = entry.get("reason")
        if not isinstance(reason, str):
            problems.append("%s: 'reason' must be a string" % label)
        elif needed == "no" and not reason.strip():
            problems.append("%s: 'reason' must say why the part is not needed" % label)
        elif needed in ("later", "yes") and reason != "":
            problems.append("%s: 'reason' must be empty unless 'needed' is 'no'" % label)
        done = entry.get("done")
        if "done" not in entry or (done is not None and not (
                isinstance(done, dict) and sorted(done) == ["seq", "stage"]
                and isinstance(done["stage"], str) and done["stage"] in STAGES and _whole(done["seq"], 0))):
            problems.append("%s: 'done' must be null or {stage: one of %s; seq: a whole number, 0 or more}"
                            % (label, _STAGE_LIST))
        elif done is not None and needed in ("later", "no"):
            problems.append("%s: has a done mark, but 'needed' is '%s'; only a needed part can be done"
                            % (label, needed))
    return problems


def game_map_path(game_dir):
    return Path(game_dir) / MAP_FILE


def read_game_map(game_dir, game_map=None):
    """Read and validate <game>/game-map.json: (the file, []), (None, problems) or (None, []).

    (None, []) means the game has no game map at all: an older game, or the raw template.
    """
    value, _, error = records.read_json(game_map_path(game_dir))
    if isinstance(error, FileNotFoundError):
        return None, []
    if error is not None:
        return None, ["%s: %s" % (MAP_FILE, unusable(game_map_path(game_dir), error))]
    problems = ["%s: %s" % (MAP_FILE, p) for p in validate_game_map(value, game_map)]
    return (None, problems) if problems else (value, [])


def _fresh():
    return {"needed": "later", "reason": "", "done": None}


def new_game_map(game_map):
    """The file a new game starts with: every part of the studio map, each "decide later"."""
    return {"map_version": game_map["version"], "parts": {pid: _fresh() for pid in part_ids(game_map)}}


def synced(game_file, game_map):
    """A valid game file brought up to the studio map: (the new file, the part ids added).

    Parts come out in the map's order. A part the file lacks is added as "decide later".
    Nothing else changes and nothing is dropped: a part the studio map no longer has stays,
    after the others, for C28 to report.
    """
    old = game_file["parts"]
    order = part_ids(game_map)
    parts = {pid: old.get(pid, _fresh()) for pid in order}
    parts.update((pid, entry) for pid, entry in old.items() if pid not in parts)
    return ({"map_version": game_map["version"], "parts": parts},
            [pid for pid in order if pid not in old])


def game_map_bytes(game_file):
    """The bytes a game map is stored as (the same form as a request record)."""
    return (json.dumps(game_file, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def write_game_map(game_dir, game_file):
    """Write <game>/game-map.json in one step. Raises OSError when it cannot."""
    try:
        data = game_map_bytes(game_file)
    except UnicodeEncodeError as e:  # half a character (a lone surrogate), from a hand edit or the command line
        raise OSError("it holds text that cannot be saved as UTF-8: %s" % e) from None
    records.write_atomic(game_map_path(game_dir), data, own_temp=True)


# ---------------------------------------------------------------- states, worked out

def _request_part(requests, rid):
    req = requests.get(rid)
    part = req.get("part") if isinstance(req, dict) else None
    return part.strip() if _text(part) else ""


def _retired(requests, rid):
    req = requests.get(rid)
    return isinstance(req, dict) and req.get("status") in _RETIRED


_GIT_MARK = re.compile(r"^(?:<{7}|>{7}) ", re.M)  # git writes such lines around two versions it cannot put together


def _front_matter(text):
    """The front matter of a ticket's text as it stands there, or None when it has none."""
    found = records._FRONT_MATTER.match(text)
    return found.group(2) if found else None


def ticket_fault(text):
    """Why nobody can tell a ticket's part and stage, or None. text: its text, or the OSError that stopped the read.

    Two versions in the front matter, as git leaves them, are such a reason too: each has a stage
    of its own, and reading only the last one would call a ticket finished that is not.
    """
    if isinstance(text, OSError):
        return "cannot read: %s" % text
    front = _front_matter(text)
    if _GIT_MARK.search(text if front is None else front):
        return ("git could not put two versions of it together and wrote both into it; keep one of them and take out "
                "the lines that begin with <<<<<<<, ======= and >>>>>>>")
    return "it does not begin with a line ---, its fields and a second line ---" if front is None else None


def read_work(game_dir):
    """A game's requests and tickets, and which of the files nobody can read: (requests, tickets, unread).

    requests and tickets are what `rows` takes. unread is [(the file, seen from the game's folder; why)].
    """
    requests, problems = request_schema.load_all(game_dir)
    unread = []
    for name, _, why in (problem.partition(": ") for problem in problems):
        rid = name[:-len(".json")]
        if records.is_request_id(rid) and rid not in requests:
            unread.append(("requests/" + name, why))
    tickets = request_schema.read_tickets(game_dir)
    faults = [(tid, ticket_fault(text)) for tid, text in tickets.items()]
    return requests, tickets, unread + [("tickets/%s.md" % tid, why) for tid, why in faults if why]


def labels(requests, tickets):
    """Every label as it is written: [(request or ticket id, part label)], sorted by id.

    Only a label on the record itself is listed, each part of a ticket that names several; a ticket that
    takes its part from its request has none of its own. C28 holds each to the studio map.
    """
    found = [(rid, _request_part(requests, rid)) for rid in requests]
    found += [(tid, part) for tid, text in tickets.items() if not isinstance(text, OSError)
              for part in parts_in(records.split_front_matter(text)[0].get("part"))]
    return sorted((rid, label) for rid, label in found if label)


def work_by_part(requests, tickets):
    """The work that carries each part's label: {part id: {"open": [ids], "finished": [ids]}}.

    requests is what request_schema.load_all gives ({id: record}); tickets is what
    request_schema.read_tickets gives ({id: text, or the OSError that stopped the read}).

    - A ticket's part is its own `part` line, which may name several: the ticket is work on each of
      them. With none, it is the part of the request its `request_ref` names.
    - A ticket is finished when its stage is one of ticket.FINISHED_STAGES. Every other
      stage is open, blocked too, and so is a stage nobody knows.
    - A ticket that cannot be read, or that has no front matter, counts as open for the part of
      the request that lists it. One whose front matter holds two versions is open.
    - A draft request is open work, and so is one whose status nobody knows. An approved request
      is judged by its tickets; with no ticket file naming it, it is open work itself.
    - A rejected or superseded request is not counted, and neither are the tickets that
      name it: they stay blocked for ever and would hold the part open.
    - A ticket that the person has given up is not counted either, as open or as finished. It
      still names its request, so that one is no open work for want of a ticket.
    """
    requests = requests if isinstance(requests, dict) else {}
    tickets = tickets if isinstance(tickets, dict) else {}
    work, named = {}, set()

    def add(part, kind, record_id):
        work.setdefault(part, {"open": [], "finished": []})[kind].append(record_id)

    for tid in sorted(tickets):
        text = tickets[tid]
        fault = ticket_fault(text)
        if fault and (isinstance(text, OSError) or _front_matter(text) is None):
            owners = [rid for rid in sorted(requests) if isinstance(requests[rid], dict)
                      and isinstance(requests[rid].get("tickets"), list) and tid in requests[rid]["tickets"]]
            named.update(owners)
            live = [rid for rid in owners if not _retired(requests, rid) and _request_part(requests, rid)]
            if live:
                add(_request_part(requests, live[0]), "open", tid)
            continue
        meta = records.split_front_matter(text)[0]
        ref = meta.get("request_ref", "").strip()
        named.add(ref)
        if _retired(requests, ref) or given_up(meta) and not fault:
            continue
        stage = meta.get("stage", "backlog").strip().lower()
        for part in parts_in(meta.get("part")) or filter(None, [_request_part(requests, ref)]):
            add(part, "finished" if stage in FINISHED_STAGES and not fault else "open", tid)
    for rid in sorted(requests):
        part = _request_part(requests, rid)
        if part and not _retired(requests, rid) and (requests[rid].get("status") != "approved" or rid not in named):
            add(part, "open", rid)
    return work


def state_of(needed, done, open_ids, finished_ids):
    """One part's state, from its mark and its labelled work.

    The person's mark comes first: a part nobody has marked needed is "decide later" or "not
    needed" whatever work carries its label. That work is still in the row's `open`, and
    `show` and `brief` print its ids beside the state, so it is never out of sight.
    """
    if needed == "no":
        return NOT_NEEDED
    if needed != "yes":
        return DECIDE_LATER
    if done:
        return DONE
    if open_ids:
        return IN_PROGRESS
    return WORK_FINISHED if finished_ids else NOT_STARTED


def rows(game_map, game_file, requests, tickets):
    """Every part of a valid studio map with this game's mark, work and state, in map order.

    game_file is a valid game file, or None for a game without one. A part the file lacks
    reads as "decide later". Each row is {id, stage, title, needed, reason, done, open,
    finished, state}: this is the one list /map, the gate brief and C28 all read.
    """
    work = work_by_part(requests, tickets)
    entries = game_file.get("parts") if isinstance(game_file, dict) else None
    entries = entries if isinstance(entries, dict) else {}
    out = []
    for part in game_map["parts"]:
        entry = entries.get(part["id"])
        entry = entry if isinstance(entry, dict) else _fresh()
        found = work.get(part["id"], {"open": [], "finished": []})
        needed = entry.get("needed") if entry.get("needed") in NEEDED else "later"
        done = entry.get("done") if isinstance(entry.get("done"), dict) else None
        out.append({"id": part["id"], "stage": part["stage"], "title": part["title"], "needed": needed,
                    "reason": entry.get("reason") if isinstance(entry.get("reason"), str) else "",
                    "done": done, "open": list(found["open"]), "finished": list(found["finished"]),
                    "state": state_of(needed, done, found["open"], found["finished"])})
    return out


CARRIED_AT = STAGES[1:3]  # the decisions whose yes calls parts good enough: something was built, and they have played it


def carried(part_rows, gate):
    """The rows that the person's yes at this gate makes done: their work is finished, and only their word is missing."""
    return [row for row in part_rows if gate in CARRIED_AT and row["stage"] == gate and row["state"] == WORK_FINISHED]


def with_your_yes(found):
    """What the person reads before that yes, with the titles of these parts behind it. "" when it makes none done."""
    return "With your yes %s good enough for this stage:" % ("this is" if len(found) == 1 else "these are") if found else ""


def next_part(part_rows):
    """The one suggested part: the first row that is not settled, or None when all are.

    Rows are in map order and the map lists its parts in stage order, so this is the first
    open part of the earliest stage that has one. Settled means "not needed" or "done for
    this stage".
    """
    return next((row for row in part_rows if row["state"] in OPEN_STATES), None)


# ---------------------------------------------------------------- check C28

_NEEDED_WORDS = (("yes", "needed"), ("no", "not needed"), ("later", "to decide"))


def _engine_of(game_dir):
    """The engine game.json states, or None when it is not there or is not a catalog folder name."""
    value, _, error = records.read_json(Path(game_dir) / "game.json")
    engine = value.get("engine") if error is None and isinstance(value, dict) else None
    return engine if _slug(engine) else None


def contract_problems(game_dir, catalog_root=None):
    """Everything check C28 reports for a game: (problems, detail).

    tools/checks.py (C28) and `game_map.py check` both report exactly this list. Each problem
    starts with the file or record it is about. detail is the passing summary, for example
    "23 parts (4 needed, 1 not needed, 18 to decide); 2 marked done" or "no game map"; it is
    "" when there are problems. Never raises.
    """
    game_map, problems = read_map(catalog_root)
    if game_map is not None:  # no engine: game.json is C7's to report, and guide_problems then gives []
        problems = guide_problems(game_map, _engine_of(game_dir), catalog_root)
    if problems:
        return problems, ""  # a game is not held to a map that is itself wrong

    game_file, problems = read_game_map(game_dir, game_map)  # (None, []) when the game has no file
    requests, tickets, unread = read_work(game_dir)
    part_rows = rows(game_map, game_file, requests, tickets)
    if game_file is not None:  # only a sound file has done marks worth judging
        for row in part_rows:
            if row["done"] and STAGES.index(row["done"]["stage"]) < STAGES.index(row["stage"]):
                # what `done --stage` refuses; a hand edit, or the studio map moved the part to a later stage
                problems.append("%s: part '%s' belongs to the %s stage, so it cannot be done for the %s stage; "
                                "have the person mark it done again or reopen it: python tools/game_map.py done "
                                "--project-dir <game> %s, or python tools/game_map.py reopen --project-dir <game> %s"
                                % (MAP_FILE, row["id"], row["stage"], row["done"]["stage"], row["id"], row["id"]))
            if row["done"] and row["open"]:
                problems.append("%s: part '%s' is marked done for %s, but work labelled with it is still open "
                                "(%s); finish that work or have the person reopen the part: python "
                                "tools/game_map.py reopen --project-dir <game> %s"
                                % (MAP_FILE, row["id"], row["done"]["stage"], ", ".join(row["open"]), row["id"]))
        problems += ["%s: %s; until it can be read, nobody can tell which part it is about and whether its work is open"
                     % found for found in unread]
    known = set(part_ids(game_map))
    for record_id, label in labels(requests, tickets):  # every record, whatever its status
        if label not in known:
            name = record_id + (".json" if record_id in requests else "")
            problems.append("%s: %s" % (name, (_NOT_ON_MAP if _slug(label) else _NOT_AN_ID) % _shown(label)))
    if problems:
        return problems, ""
    if game_file is None:
        return [], "no game map"

    needed = [row["needed"] for row in part_rows]
    counts = ", ".join("%d %s" % (needed.count(key), word) for key, word in _NEEDED_WORDS if needed.count(key))
    marked = sum(1 for row in part_rows if row["done"])
    return [], "%d part%s (%s); %d marked done" % (len(part_rows), "" if len(part_rows) == 1 else "s", counts, marked)
