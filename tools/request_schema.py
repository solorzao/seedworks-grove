"""The required shape of a refined work request: <game>/requests/R-0001.json.

Controls: C25 (request contract: enforced by checks.py and tools/request.py).
Principles: P1 (a written contract before code), P3 (machine-checked, not trusted),
P6 (humans judge what machines can't: 'human' outcomes go to the playtest gate).

A request records what a person asked for in their own words, the engine feature chosen to
answer it, the alternatives ruled out, and how each outcome will be verified. A draft may
be incomplete; an approved request must be complete.

Only an approved request is held to its tickets: it must list at least one, every ticket it
lists must exist and point back at it, and every `done_when` outcome must still be in the
"Acceptance criteria" of one of them. A superseded or rejected request keeps its `tickets`
list as history and is not held to it, so a ticket deleted later cannot fail the check for
ever. A broken link or a missing outcome has a way out with tools/request.py alone:
`tickets <id>` repairs an approved request, and approving a request that supersedes it
retires it. Only a ticket that names a request which does not exist is mended by hand.

A request may carry `part`, the id of the part of the game map it works on (see
catalog/game-map.json). It is optional and is left out when there is none. Only its form is
checked here; that the part is on the map is checked by tools/request.py before approval and
by check C28.

Request records are written by a person or an agent, so nothing here raises on a wrong
shape: the validators return problems and the loaders return a safe value.

Python stdlib only.
"""
import json
from pathlib import Path

import catalog_schema
import records

STATUSES = ("draft", "approved", "rejected", "superseded")
UNCATALOGUED = "uncatalogued"


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _pairs(value, a, b, allow_empty):
    """True when value is a list of objects that each have non-empty strings a and b."""
    if not isinstance(value, list) or (not value and not allow_empty):
        return False
    return all(isinstance(v, dict) and _text(v.get(a)) and _text(v.get(b)) for v in value)


def validate(req):
    """Return a list of problems with a parsed request; empty means valid."""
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
    approved = req.get("status") == "approved"
    tickets = req.get("tickets")
    if ("tickets" in req or approved) and (
            not isinstance(tickets, list) or not all(records.is_ticket_id(t) for t in tickets)):
        problems.append("'tickets' must be a list of ticket ids like T-0001")
    if not approved:
        return problems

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
        choice = {}
    if not _pairs(req.get("ruled_out"), "technique", "reason", allow_empty=True):
        problems.append("'ruled_out' must be a list of {technique, reason}")
    done = req.get("done_when")
    done_problems = catalog_schema.validate_checks(done, "done_when")
    problems += ["'done_when' " + p[len("done_when "):] if p.startswith("done_when ") else p for p in done_problems]
    if not done_problems:
        problems += _outcome_problems(done)
    if not done_problems and choice.get("cost") not in (None, "none") and not catalog_schema.has_machine_check(done):
        problems.append("the chosen technique has a cost, so 'done_when' needs at least one check that is not 'human'")
    return problems


def _outcome_problems(done):
    """Problems with how the outcomes of a well-formed done_when list are worded.

    Each outcome is written into a ticket as one line and looked for there again (C25), so
    it must be one line, must not open or close a comment (the ticket would hide it), and
    must not read the same as another outcome of the request.
    """
    problems = []
    for i, entry in enumerate(done):
        for field in ("outcome", "evidence"):
            if any(mark in entry[field] for mark in records.COMMENT_MARKS):
                problems.append("done_when[%d]: '%s' must not contain '<!--' or '-->'; say it without those "
                                "characters" % (i, field))
        if len(entry["outcome"].strip().splitlines()) != 1:
            problems.append("done_when[%d]: 'outcome' must be a single line" % i)
        twin = next((j for j in range(i) if records.same_criterion(done[j], entry)), None)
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


def _read(path):
    """Return (parsed JSON, None), or (None, why the file could not be used)."""
    value, _, error = records.read_json(path)
    if error is None:
        return value, None
    return None, ("cannot read: %s" if isinstance(error, OSError) else "not valid JSON: %s") % error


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
    """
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
    return tickets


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
    approved is not held to its tickets. One fault gives one message.
    """
    game_dir = Path(game_dir)
    requests, problems = load_all(game_dir)
    tickets = read_tickets(game_dir)
    # refs_of[tid] is None when the ticket could not be read
    refs_of = {tid: None if isinstance(text, OSError) else records.request_refs(text)
               for tid, text in tickets.items()}
    ticket_problems = ["%s: cannot read: %s" % (tid, text) for tid, text in tickets.items()
                       if isinstance(text, OSError)]
    claimed_elsewhere = set()  # tickets already reported as listed by a request they do not name
    for rid, req in requests.items():
        approved = req.get("status") == "approved"
        listed = req.get("tickets")
        linked = True  # every listed ticket exists and points back
        for tid in listed if approved and isinstance(listed, list) else []:
            if not isinstance(tid, str):
                continue
            if tid not in refs_of:
                problems.append("%s: ticket %s does not exist" % (rid, tid))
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
            problems.append("%s: lists ticket %s, but %s has %s"
                            % (rid, tid, tid, "request_ref " + ", ".join(refs) if refs else "no request_ref"))
            claimed_elsewhere.add(tid)
        sup = req.get("supersedes")
        if records.is_request_id(sup):
            # A superseded or rejected request is history: what it named may be gone.
            if sup not in requests:
                if req.get("status") in ("draft", "approved"):
                    problems.append("%s: supersedes %s, which does not exist" % (rid, sup))
            elif approved and requests[sup].get("status") != "superseded":
                problems.append("%s: supersedes %s, so %s must have status 'superseded'" % (rid, sup, sup))
        if not approved:
            continue
        complete = not validate(req)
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
