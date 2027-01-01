"""The required shape of a refined work request: <game>/requests/R-0001.json.

Controls: C25 (request contract: enforced by checks.py and tools/request.py).
Principles: P1 (a written contract before code), P3 (machine-checked, not trusted),
P6 (humans judge what machines can't: 'human' outcomes go to the playtest gate).

A request records what a person asked for in their own words, the engine feature chosen to
answer it, the alternatives ruled out, and how each outcome will be verified. A draft may
be incomplete; an approved request must be complete.

`request.py approve` keeps in the record what the person said yes to: `approved_content`, the
digest of APPROVED_FIELDS. An approved request without it, or with another content by now, has
nobody's yes behind it: that is all that is said about it, and no tickets are made for it. The
digest catches a status written by hand and a careless edit. It is not a signature.

Only an approved request is held to its tickets: it must list at least one, every ticket it
lists must exist and point back at it, and every `done_when` outcome must still be in the
"Acceptance criteria" of one of them. A superseded or rejected request keeps its `tickets`
list as history and is not held to it, so a ticket deleted later cannot fail the check for
ever. A broken link or a missing outcome has a way out with tools/request.py alone:
`tickets <id>` repairs an approved request, and approving a request that supersedes it
retires it. Only a ticket that names a request which does not exist is mended by hand.

Tickets are made for an approved request only. So a draft that has some was written over after
the yes, and one of a rejected or a superseded request that is neither done nor blocked is work
that nobody wants any more: both are reported.

A request may carry `part`, the id of the part of the game map it works on (see
catalog/game-map.json). It is optional and is left out when there is none. Only its form is
checked here; that the part is on the map is checked by tools/request.py before approval and
by check C28. A draft may carry `waits_for`, the tickets that have to be in the game before it
is written out: until then the studio leaves it alone (tools/studio_view.py). It says nothing
about what was approved, and no check goes by it.

`needs_yes` says in one plain sentence what of it costs money, takes something away that is there,
changes what the game is, or stores or sends something outside of the game, and "nothing" when it
does none of that. `request.py new` writes it empty, and a draft is not ready before it is filled in.
One from before there was this field may lack it. `request.py begin` begins only what says "nothing".

Request records are written by a person or an agent, so nothing here raises on a wrong
shape: the validators return problems and the loaders return a safe value. A file that is
there and cannot be used is reported once, and nothing is said about what points at it.

Python stdlib only.
"""
import json
import re
import unicodedata
from pathlib import Path

import catalog_schema
import factory_common
import records

STATUSES = ("draft", "approved", "rejected", "superseded")
UNCATALOGUED = "uncatalogued"
# What a person says yes to: all that a record says but its state (status, tickets) and its label for the map (part).
APPROVED_FIELDS = ("id", "ask", "goal", "topic", "engine", "facts", "answers", "choice", "ruled_out", "done_when",
                   "supersedes")
# What the studio never begins by itself, also where the person's own words need no second yes: the record says it in `needs_yes`.
NEEDS_YES = "costs money, takes something away that is there, changes what the game is, or stores or sends something outside of the game"
# What a text says that is mostly not "nothing": a word too many costs them one click, and a word too few their money or a part of their game.
_OUTSIDE = re.compile(r"""\b(?:(?:costs?|real)\ money|dollars?|euros?|paid|purchase[sd]?|hire[sd]?|subscription|an\ account|licen[cs]e|online|internet|website|web\ page
    |server|uploads?|downloads?|e-?mails?)\b|(?:^|(?<=[.!?;:]\ ))(?:please\ )?(?:buy|pay)\b""", re.I | re.X | re.M)
_TAKES = re.compile(r"""\b(?:remov(?:e[sd]?|ing)|delet(?:e[sd]?|ing)|get(?:s|ting)?\ rid\ of|replace[sd]?|leave\ out|instead|throw\ (?:[\w'-]+\ ){0,5}away
    |take\ (?:[\w'-]+\ ){0,5}(?:away|out\ of\ the\ game|out(?=\ please|\s*(?:[.,;:!?]|$))))\b""", re.I | re.X | re.M)
NOT_PLAIN = "must be plain text: it holds a character that cannot be shown"
# Lines that git writes into a file when it cannot put two versions of it together.
_MERGE_MARK = re.compile(r"^(?:<{7}|>{7}) ", re.M)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _pairs(value, a, b, allow_empty):
    """True when value is a list of objects that each have non-empty strings a and b."""
    if not isinstance(value, list) or (not value and not allow_empty):
        return False
    return all(isinstance(v, dict) and _text(v.get(a)) and _text(v.get(b)) for v in value)


def validate(req, approving=False):
    """Return a list of problems with a parsed request; empty means valid.

    `approving`: the person is about to say yes to it. Only then does it need an outcome that a test can see. A request
    that was approved without one, when nobody asked for it yet, keeps its yes.
    """
    if not isinstance(req, dict):
        return ["request must be a JSON object"]
    problems = []
    if not records.is_request_id(req.get("id")):
        problems.append("'id' must look like R-0001")
    if req.get("status") not in STATUSES:
        problems.append("'status' must be one of: " + ", ".join(STATUSES))
    if not _text(req.get("ask")):
        problems.append("'ask' must hold the person's original words")
    sup = req.get("supersedes")
    if sup is not None and (not records.is_request_id(sup) or sup == req.get("id")):
        problems.append("'supersedes' must be the id of a different request")
    part = req.get("part")
    if part is not None and not catalog_schema._slug(part):
        problems.append("'part' must be a part id like core-loop")
    waits_for = req.get("waits_for", [])
    if not isinstance(waits_for, list) or not all(records.is_ticket_id(t) for t in waits_for):
        problems.append("'waits_for' must be a list of ticket ids like T-0001")
    approved = req.get("status") == "approved"
    tickets = req.get("tickets")
    if ("tickets" in req or approved) and (
            not isinstance(tickets, list) or not all(records.is_ticket_id(t) for t in tickets)):
        problems.append("'tickets' must be a list of ticket ids like T-0001")
    if not approved:
        return problems

    if _text(req.get("ask")) and holds_controls(req["ask"]):
        problems.append("'ask' " + NOT_PLAIN)
    for field in ("goal", "topic"):
        if not _text(req.get(field)):
            problems.append("'%s' must be a non-empty string" % field)
    engine = req.get("engine")
    if not isinstance(engine, dict) or not _text(engine.get("name")) or not _text(engine.get("editor_version")):
        problems.append("'engine' must be {name, editor_version}")
    if not isinstance(req.get("facts"), dict) or not req.get("facts"):
        problems.append("'facts' must hold the project facts the choice depended on")
    if not _pairs(req.get("answers"), "question", "answer", allow_empty=False):
        problems.append("'answers' must list at least one {question, answer}")
    choice = req.get("choice")
    if (not isinstance(choice, dict)
            or not all(_text(choice.get(f)) for f in ("technique", "engine_name", "reason"))
            or choice.get("cost") not in catalog_schema.COST_LEVELS):
        problems.append("'choice' must be {technique, engine_name, reason, cost: %s}"
                        % "|".join(catalog_schema.COST_LEVELS))
    if not _pairs(req.get("ruled_out"), "technique", "reason", allow_empty=True):
        problems.append("'ruled_out' must be a list of {technique, reason}")
    elif any(holds_controls(r["technique"]) or holds_controls(r["reason"]) for r in req["ruled_out"]):
        problems.append("'ruled_out' " + NOT_PLAIN)
    if "needs_yes" in req and (not _text(req["needs_yes"]) or holds_controls(req["needs_yes"]) or len(req["needs_yes"].strip().splitlines()) != 1):
        problems.append("'needs_yes' must say in one plain sentence what of it %s. When it does none of that: \"nothing\"" % NEEDS_YES)
    done = req.get("done_when")
    done_problems = catalog_schema.validate_checks(done, "done_when")
    problems += ["'done_when' " + p[len("done_when "):] if p.startswith("done_when ") else p for p in done_problems]
    if not done_problems:
        problems += _outcome_problems(done)
    if approving and not done_problems and not catalog_schema.has_test(done):
        problems.append("'done_when' " + catalog_schema.NO_TEST)
    return problems


def content_digest(req):
    """The digest of what the person approves (APPROVED_FIELDS), or None when it cannot be written as JSON.

    `request.py approve` stores it as `approved_content`. How the record is laid out in its file does not change it.
    """
    try:
        kept = {"needs_yes": req["needs_yes"]} if "needs_yes" in req else {}  # one that was approved before there was this field keeps its yes
        return records.fingerprint(dict({field: req.get(field) for field in APPROVED_FIELDS}, **kept))
    except (TypeError, ValueError, RecursionError):
        return None


def needs_yes(req, agreed=False):
    """What of a request needs the person's own yes, whatever they have decided about their own words: a sentence, or "" when nothing does.
    agreed: they have said yes to its `ask`, as it stands. Then only what goes beyond that is left to ask."""
    said = req.get("needs_yes")
    if not _text(said):
        return "nobody has written down whether it %s" % NEEDS_YES
    if said.strip(" .!").casefold() not in ("nothing", "none", "no"):
        return records.one_line(said)
    choice = req["choice"] if isinstance(req.get("choice"), dict) else {}
    parts = [req.get("ask"), req.get("goal"), *(one.get("outcome") for one in req.get("done_when") or [] if isinstance(one, dict))]
    for speaks, where, may in ((_OUTSIDE, (*parts, choice.get("technique"), choice.get("cost")), "cost something or reach outside of the game"),
                               (_TAKES, parts[:2], "take something away that is there, or change what the game is")):
        known = req["ask"].casefold() if agreed and _text(req.get("ask")) else ""
        found = next((one[0] for text in where if isinstance(text, str) for one in speaks.finditer(text) if not known or one[0].casefold() not in known), "")
        if found:
            return 'its text says "%s", so it may %s' % (records.one_line(found), may)
    return ""


# Words that lead to no thing, and things that every game and every test of one has.
_SMALL = """a an the and or but nor so if then than that this these those there here it its itself they them their he him his she her hers we us our you your i me my one
    ones two three four five six seven eight nine ten is are was were be been being am do does did done has have had having can could will would shall should may might must
    of in on at by to from into onto out off over under up down with without within for as about after before between through during until till while when where which who
    whom whose what why how no not never only also too very more most less least much many few some any every each all both other another same such own else again once twice
    still yet already soon now always often first second third last next new old"""
_IN_EVERY_GAME = """game round screen picture minute player start begin end pause number key button gamepad way side top part place moment version test replay file time row
    sound music tune light colour color look feel window middle bottom left right back front edge head instant distance thing kind rest something nothing somebody everything
    whole half line text word step life goal check tick metre meter centimetre pixel percent degree thousandth computer person people state size speed point pair length
    height width shape list turn change press run name area corner small large big little short high low dark bright loud quiet soft good bad lit
    long call hide grow keep"""
_THING = re.compile(r"\b(an?|the|each|every|another|its|their|his|her|two|three|four|five|six)\s+((?:[a-z]+(?:-[a-z]+)?\s+){0,2}?[a-z]+(?:-[a-z]+)?)"
                    r"(?=\s+(?:%s)\b|[.,;:!?()]|$)" % "|".join(_SMALL.split()), re.I)
MOST_ADDED = 8


def _stem(word):
    word = word.lower()
    return next((word[:-len(end)] for end in ("ing", "ies", "es", "ed", "ly", "er", "s", "e") if word.endswith(end) and len(word) - len(end) >= 3), word)


def added(req, pages=""):
    """The things in the goal and the outcomes, which become the tickets, that stand neither in the person's words (`ask`, and what they have
    answered) nor in `pages`, what is written of the game already. It reads English, and goes by where a word stands: what follows an article.
    So it may miss one, and it refuses nothing: the card, `check` and the log say it, for only the person knows whether they meant it."""
    done, answers = ([one for one in req.get(key) or [] if isinstance(one, dict)] if isinstance(req.get(key), list) else [] for key in ("done_when", "answers"))
    theirs = " ".join(str(one) for one in (req.get("ask"), *(one.get("answer") for one in answers), pages, _IN_EVERY_GAME, _SMALL))
    known, named, found = {_stem(word) for word in re.findall(r"[a-z]+", theirs.lower())}, [], {}
    for text in (req.get("goal"), *(one.get("outcome") for one in done)):
        for one in _THING.finditer(text if isinstance(text, str) else ""):
            words = one[2].lower().split()
            if len(words) > 1 and one[1].lower() in ("a", "an", "each", "every", "another") and words[-1].endswith("s") and not words[-1].endswith("ss"):
                words.pop()  # "a dragon sleeps": what it does, and no thing
            while len(words) > 1 and one[1].lower() in ("two", "three", "four", "five", "six") and not words[-1].endswith("s") and any(w.endswith("s") for w in words):
                words.pop()  # "two lights burn"
            named.append(words)
    sure = known | {_stem(words[-1]) for words in named if not words[-1].endswith("s")}
    for words in named:
        if len(words) > 1 and words[-1].endswith("s") and _stem(words[-2]) in sure:  # "the dragon wakes"
            words.pop()
        if not {_stem(words[-1]), *map(_stem, words[-1].split("-"))} & known:
            found.setdefault(_stem(words[-1]), words[-1])
    return list(found.values())[:MOST_ADDED]

def approval_fault(req):
    """Why nobody's yes stands behind a request that says it is approved, or None when one does.

    Only call this on an approved record that passed `validate`. One fault gives one message.
    """
    kept = req.get("approved_content")
    if kept is None:
        return ("says that it is approved, but `request.py approve` did not write that: set its status back to "
                "\"draft\" and let the person decide")
    if kept != content_digest(req):
        return ("was changed after the person approved it: put it back as it was, or let the person approve a new "
                "request that supersedes it")
    return None


def holds_controls(text):
    """True when text holds a character that nobody can see and that is no space or line break."""
    return any(unicodedata.category(c) == "Cc" and not c.isspace() for c in text)


def _outcome_problems(done):
    """Problems with how the outcomes of a well-formed done_when list are worded.

    Each outcome is written into a ticket as one line and looked for there again (C25), so
    it must be one line, must not open or close a comment (the ticket would hide it), must hold
    no character that nobody can see, and must not read the same as another outcome of the request.
    """
    problems = []
    for i, entry in enumerate(done):
        for field in ("outcome", "evidence"):
            if any(mark in entry[field] for mark in records.COMMENT_MARKS):
                problems.append("done_when[%d]: '%s' must not contain '<!--' or '-->'; say it without those "
                                "characters" % (i, field))
            if holds_controls(entry[field]):
                problems.append("done_when[%d]: '%s' %s" % (i, field, NOT_PLAIN))
        if len(entry["outcome"].strip().splitlines()) != 1:
            problems.append("done_when[%d]: 'outcome' must be a single line" % i)
        if holds_controls(entry["outcome"]):
            continue  # reported above; what it reads like in a ticket cannot be told
        twin = next((j for j in range(i) if not holds_controls(done[j]["outcome"])
                     and records.same_criterion(done[j], entry)), None)
        if twin is not None:
            problems.append("done_when[%d]: 'outcome' cannot be told apart from done_when[%d]'s in a ticket; "
                            "word one of them differently" % (i, twin))
    return problems


def _catalog_technique(req, catalog_root):
    """Return (the catalog entry for the request's chosen technique, None), or (None, why not)."""
    topic = req.get("topic")
    engine = req.get("engine")
    name = engine.get("name") if isinstance(engine, dict) else None
    if not isinstance(topic, str) or not isinstance(name, str):
        return None, "'topic' and 'engine.name' must be text before the catalog can be checked"
    data = catalog_schema.load_topic(name, topic, catalog_root)
    if data is None:
        root = Path(catalog_root or catalog_schema.CATALOG_ROOT)
        if catalog_schema._slug(name) and catalog_schema._slug(topic) and (root / name / (topic + ".json")).exists():
            return None, ("catalog/%s/%s.json cannot be read, and has to be mended before anything can be chosen from it"
                          % (name, topic))
        return None, "topic '%s' is not in the %s catalog (use '%s' when that is intended)" % (topic, name, UNCATALOGUED)
    choice = req.get("choice")
    technique = choice.get("technique") if isinstance(choice, dict) else None
    if not isinstance(technique, str):
        return None, "'choice.technique' must be text before the catalog can be checked"
    techniques = data.get("techniques")
    tech = next((t for t in techniques if isinstance(t, dict) and t.get("id") == technique),
                None) if isinstance(techniques, list) else None
    if tech is None:
        return None, "technique '%s' is not in catalog topic '%s'" % (technique, topic)
    return tech, None


def _misfit_problems(req, tech):
    facts = req.get("facts")
    try:
        json.dumps(facts)
    except (TypeError, ValueError, RecursionError):
        return ["'facts' must hold plain JSON values, so the technique's needs cannot be checked"]
    return ["technique '%s' does not fit this project: %s" % (req["choice"]["technique"], m)
            for m in catalog_schema.misfits(tech, facts)]


def catalog_problems(req, catalog_root=None):
    """Problems between an approved request and the catalog; empty means consistent."""
    if not isinstance(req, dict):
        return ["request must be a JSON object"]
    if req.get("topic") == UNCATALOGUED:
        return []
    tech, problem = _catalog_technique(req, catalog_root)
    if tech is None:
        return [problem]
    problems = []
    choice, technique = req["choice"], req["choice"]["technique"]
    cost = tech.get("cost")
    level = cost.get("level") if isinstance(cost, dict) else None
    if level not in catalog_schema.COST_LEVELS:
        problems.append("catalog technique '%s' has no readable cost level" % technique)
    elif not (isinstance(choice.get("cost"), str) and choice.get("cost") == level):
        problems.append("'choice.cost' must be '%s', the cost the catalog gives technique '%s'" % (level, technique))
    return problems + _ruled_out_problems(req, catalog_root) + _misfit_problems(req, tech)


def _ruled_out_problems(req, catalog_root):
    """'ruled_out' against the topic: each entry a catalog id of that topic, never the chosen one.

    Each entry becomes a "Do not use ..." line in every ticket, so a name the catalog does
    not have, or the chosen technique itself, would misdirect the work.
    """
    data = catalog_schema.load_topic(req["engine"]["name"], req["topic"], catalog_root)
    known = [t.get("id") for t in data.get("techniques", []) if isinstance(t, dict)]
    chosen = req["choice"]["technique"]
    ruled = req.get("ruled_out")
    named = [r.get("technique") for r in ruled if isinstance(r, dict)] if isinstance(ruled, list) else []
    problems = []
    for name in named:
        if name == chosen:
            problems.append("'ruled_out' names '%s', which is the chosen technique" % name)
        elif name not in known:
            problems.append("'ruled_out' names '%s', which is not in catalog topic '%s'" % (name, req["topic"]))
    return problems


def fit_problems(req, catalog_root=None):
    """Reasons the recorded choice does not fit the recorded facts.

    Empty when it fits, and also when there is nothing to judge yet: no choice, an
    uncatalogued topic, or a technique the catalog does not list (`catalog_problems`
    reports those).
    """
    if not isinstance(req, dict) or req.get("topic") == UNCATALOGUED:
        return []
    tech, _ = _catalog_technique(req, catalog_root)
    return [] if tech is None else _misfit_problems(req, tech)


def path_for(game_dir, rid):
    """The file for a request id, or None when rid is not an id like R-0001.

    The id comes from a request record, a ticket or a command line, so anything that is
    not exactly an id is refused: it cannot name a file outside <game>/requests/.
    """
    if not records.is_request_id(rid):
        return None
    return Path(game_dir) / "requests" / ("%s.json" % rid)


def two_versions(path):
    """What puts a file right in which git wrote two versions that it could not put together; None when it holds no such lines.

    Of a request or an experiment the two may be different ones, written down on two computers under the same number.
    """
    try:
        if not _MERGE_MARK.search(records.read_text(path)):
            return None
    except OSError:
        return None
    said = ("git could not put two versions of it together and wrote both into it; keep one of them and take out the lines "
            "that begin with <<<<<<<, ======= and >>>>>>>")
    kind = "request" if records.is_request_id(path.stem) else "experiment" if records.is_experiment_id(path.stem) else None
    if kind is None:
        return said
    from experiment_schema import command  # here, not at the top: that module asks this one
    return ("%s. When it is one %s that was decided in two ways, the person says which decision holds. When they are two "
            "different ones, keep both: the second one as a new %s (`%s`), which needs the person's yes again"
            % (said, kind, kind, command(path.parent.parent, "new --ask ...", kind + ".py")))


def not_json(path, error):
    """What to say of a request file that is no JSON: where it is damaged, and what puts it right."""
    return "not valid JSON: %s" % (two_versions(path) or
                                   "%s; put that place right, or take the last good version from git" % error)


def _read(path):
    """Return (parsed JSON, None), or (None, why the file could not be used)."""
    value, _, error = records.read_json(path)
    if error is None:
        return value, None
    return None, "cannot read: %s" % error if isinstance(error, OSError) else not_json(path, error)


def request_ids(game_dir):
    """The id of every request that has a file, whether that file can be used or not, in order."""
    try:
        return sorted(p.stem for p in (Path(game_dir) / "requests").glob("R-*.json") if records.is_request_id(p.stem))
    except OSError:
        return []


def load_all(game_dir):
    """Read every requests/*.json. Returns ({id: request}, problems).

    The id is the file name. A file whose name is not a request id is reported and left
    out; so is a file that is not a JSON object.
    """
    requests, problems = {}, []
    try:
        paths = sorted((Path(game_dir) / "requests").glob("*.json"), key=lambda p: p.name)
    except OSError:
        paths = []
    for path in paths:
        if not records.is_request_id(path.stem):
            problems.append("%s: file name must look like R-0001.json" % path.name)
            continue
        req, problem = _read(path)
        if problem is not None:
            problems.append("%s: %s" % (path.name, problem))
            continue
        problems += ["%s: %s" % (path.name, p) for p in validate(req)]
        if isinstance(req, dict):
            if req.get("id") != path.stem:
                problems.append("%s: 'id' must match the file name" % path.name)
            requests[path.stem] = req
    return requests, problems


def read_tickets(game_dir):
    """Every ticket file of a game: {ticket id: its text, or the OSError that stopped the read}.

    Only a file named as a ticket id is a ticket; "T-0001 copy.md" or "T-1.md" is not read.

    In a ticket's copy the tickets lie as they were committed, and the stage of each is kept in the game's own folder. So the
    stage is taken from there, and whether it was given up, or a check could fail in the copy over a ticket that is long done.
    One that is done or given up in the copy stays so: when it was opened again since, the copy's map still has its part marked
    done, and rightly so. What a landing writes below the copy's .studio/ to check it has both as they are there already
    (tools/worktree.py).
    """
    own = None if ".studio" in Path(game_dir).resolve().parts else factory_common.own_game(game_dir)
    try:
        paths = sorted((Path(game_dir) / "tickets").glob("T-*.md"), key=lambda p: p.name)
    except OSError:
        paths = []
    tickets = {}
    for path in paths:
        if not records.is_ticket_id(path.stem):
            continue
        try:
            tickets[path.stem] = records.read_text(path)
        except OSError as e:
            tickets[path.stem] = e
            continue
        here = records.split_front_matter(tickets[path.stem])[0]
        if own and here.get("stage") != "done" and here.get("given_up") != "yes":
            try:
                there = records.split_front_matter(records.read_text(own / "tickets" / path.name))[0]
            except OSError:  # it is not there, or no longer
                continue
            for key in ("stage", "given_up"):
                if there.get(key):
                    tickets[path.stem] = records.set_front_matter(tickets[path.stem], key, there[key]) or tickets[path.stem]
    return tickets


def tickets_of(rid, tickets, requests=None, unfinished=False):
    """The ids of the tickets that were made for one request, of read_tickets' answer.

    A ticket that names a second request too may have been made for that one. It counts only when that one is in
    `requests` ({id: request}) and is not approved. `unfinished`: only those that are neither done nor blocked.
    """
    from ticket import FINISHED_STAGES  # here, not at the top, so that ticket.py can ask this module
    found = []
    for tid, text in tickets.items():
        refs = records.request_refs(text) if isinstance(text, str) else []
        others = [(requests or {}).get(ref) for ref in refs if ref != rid]
        if rid in refs and all(other is not None and other.get("status") != "approved" for other in others):
            stage = records.split_front_matter(text)[0].get("stage", "backlog")
            if not unfinished or stage not in FINISHED_STAGES + ("blocked",):
                found.append(tid)
    return found


def written_over(rid, tids):
    """What is wrong with a draft that has tickets: an approved request was changed in place."""
    return ("tickets were made for it already (%s), so it was approved once and then written over; put "
            "requests/%s.json back as it was, or reject it, move its tickets to blocked and write a new request"
            % (", ".join(tids), rid))


def _left_over(rid, tickets, requests):
    """Problems with the tickets of a request that is not approved: none, or one message."""
    status = requests[rid].get("status")
    by = next((other for other, req in requests.items()
               if req.get("status") == "approved" and req.get("supersedes") == rid), None)
    if by and status != "superseded":
        return []  # the way out is the one that is named for that request: `tickets <by>` retires this one
    if status == "draft":
        tids = tickets_of(rid, tickets, requests)
        return ["%s: is a draft, but %s" % (rid, written_over(rid, tids))] if tids else []
    tids = tickets_of(rid, tickets, requests, unfinished=True) if status in ("rejected", "superseded") else []
    return ["%s: is %s, but still has open tickets (%s); %s"
            % (rid, status, ", ".join(tids), "run `request.py tickets %s` to block them" % by if by else
               "move them to blocked with tools/ticket.py")] if tids else []


def uncovered_outcomes(req, ticket_texts):
    """The done_when entries of a complete request that none of the given tickets carries.

    An outcome is carried when a whole line of the ticket's "Acceptance criteria" section
    is that outcome, as tools/request.py writes it there (records.is_criterion). A ticket
    may hold more criteria, and two tickets may carry the same outcome; only a removed or
    reworded outcome is missing.
    """
    return [o for o in req["done_when"]
            if not any(records.carries_outcome(text, o) for text in ticket_texts)]


def validate_game(game_dir, catalog_root=None):
    """Every rule for one game: each record, the catalog, and links to tickets.

    An approved request and its tickets must point at each other: each ticket's request_ref
    names the request, and the request's 'tickets' lists the ticket. It must list at least
    one, and together they must still carry every done_when outcome. A request that is not
    approved is not held to its tickets, but nobody may be at work for it. One fault gives one
    message: a file that cannot be read, or an approval that nobody gave, is all that is said
    about that request and about what points at it.
    """
    game_dir = Path(game_dir)
    requests, problems = load_all(game_dir)
    damaged = set(request_ids(game_dir)) - set(requests)
    unsettled = set()  # approved requests without anybody's yes
    tickets = read_tickets(game_dir)
    # refs_of[tid] is None when the ticket could not be read
    refs_of = {tid: None if isinstance(text, OSError) else records.request_refs(text)
               for tid, text in tickets.items()}
    ticket_problems = ["%s: cannot read: %s" % (tid, text) for tid, text in tickets.items()
                       if isinstance(text, OSError)]
    claimed_elsewhere = set()  # tickets already reported as listed by a request they do not name
    for rid, req in requests.items():
        approved = req.get("status") == "approved"
        complete = approved and not validate(req)
        fault = approval_fault(req) if complete else None
        if fault:
            unsettled.add(rid)
            problems.append("%s: %s" % (rid, fault))
            continue
        problems += _left_over(rid, tickets, requests)
        listed = req.get("tickets")
        linked = True  # every listed ticket exists and points back
        for tid in listed if approved and isinstance(listed, list) else []:
            if not isinstance(tid, str):
                continue
            if tid not in refs_of:
                problems.append("%s: ticket %s does not exist; run `request.py tickets %s` to put its list right"
                                % (rid, tid, rid))
                linked = False
                continue
            refs = refs_of[tid]
            if refs is not None and rid in refs:
                continue
            linked = False
            # A ticket that cannot be read, or a ref that is malformed or names no request, is
            # reported below, once.
            if refs is None or not all(ref in requests for ref in refs):
                continue
            problems.append("%s: lists ticket %s, but %s has %s; run `request.py tickets %s` to put its list right"
                            % (rid, tid, tid, "request_ref " + ", ".join(refs) if refs else "no request_ref", rid))
            claimed_elsewhere.add(tid)
        sup = req.get("supersedes")
        if records.is_request_id(sup) and sup != rid:
            # A superseded or rejected request is history: what it named may be gone.
            if sup in damaged:
                pass  # reported once, as a file that cannot be used
            elif sup not in requests:
                if req.get("status") in ("draft", "approved"):
                    problems.append("%s: supersedes %s, which does not exist" % (rid, sup))
            elif approved and requests[sup].get("status") != "superseded":
                problems.append("%s: supersedes %s, so %s must have status 'superseded'; run `request.py tickets %s` "
                                "to finish that" % (rid, sup, sup, rid))
        if not approved:
            continue
        if complete:
            problems += ["%s: %s" % (rid, p) for p in catalog_problems(req, catalog_root)]
        if isinstance(listed, list) and not listed:
            problems.append("%s: is approved but lists no tickets; run `request.py tickets %s` to create them"
                            % (rid, rid))
        elif complete and linked:
            problems += ["%s: outcome %s is not in the Acceptance criteria of any of its tickets; put it back, "
                         "or run `request.py tickets %s` to make a ticket for it"
                         % (rid, json.dumps(records.one_line(o["outcome"]), ensure_ascii=False), rid)
                         for o in uncovered_outcomes(req, [tickets[tid] for tid in listed])]
    problems += ticket_problems
    for tid, refs in refs_of.items():
        for ref in refs or []:
            if ref in damaged or ref in unsettled:
                continue
            if not records.is_request_id(ref):
                problems.append("%s: request_ref '%s' must look like R-0001" % (tid, ref))
            elif ref not in requests:
                problems.append("%s: request_ref %s does not exist; correct the request_ref line in "
                                "tickets/%s.md or delete that file" % (tid, ref, tid))
            elif requests[ref].get("status") == "approved":
                listed = requests[ref].get("tickets")
                if not isinstance(listed, list):
                    continue  # the record's own problem, already reported
                if tid in listed or (len(refs) == 1 and tid in claimed_elsewhere):
                    continue
                problems.append("%s: request_ref %s, but %s does not list %s in 'tickets'; run "
                                "`request.py tickets %s` to add it" % (tid, ref, ref, tid, ref))
    return problems


def contract_problems(game_dir, catalog_root=None):
    """Everything check C25 reports for a game: (catalog topic count, problems).

    tools/checks.py (C25) and `request.py check` both report exactly this list, so the two
    can never disagree about whether a game's requests are in order.
    """
    root = Path(catalog_root or catalog_schema.CATALOG_ROOT)
    topics, found = catalog_schema.validate_all(root)
    problems = ["catalog " + p for p in found]
    if topics == 0:  # nothing to check requests against is not a valid catalog
        problems.append("no catalog topics found in %s" % root)
    return topics, problems + validate_game(game_dir, root)
