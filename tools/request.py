"""Create, check, approve and list refined work requests inside a game repo.

Controls: C25 Request contract (enforced here), C3 Spec change control (the builder role may
not create or change a request), C16 Event log (request.created, request.approved,
request.superseded, request.rejected, request.facts_refreshed, request.tickets_repaired,
request.tickets_failed).
Principles: P1 Spec before code, P3 enforce don't ask, P6 humans decide.

  python tools/request.py facts         --project-dir <game>
  python tools/request.py topics        --project-dir <game>
  python tools/request.py new           --project-dir <game> --ask "better lighting" [--part core-loop]
  python tools/request.py check         --project-dir <game> [R-0001]
  python tools/request.py refresh-facts --project-dir <game> R-0001
  python tools/request.py approve       --project-dir <game> R-0001 [--expect <fingerprint>]
  python tools/request.py reject        --project-dir <game> R-0001 [--expect <fingerprint>]
  python tools/request.py list          --project-dir <game>
  python tools/request.py tickets       --project-dir <game> R-0001   (run by approve; safe to repeat)

`new` writes a draft holding the person's words and the project facts. The refine-request
skill fills in the rest of the file. `approve` is run only after the human's own yes; it
refuses (exit 1, control.blocked) unless the record is a complete draft, its technique is in
the catalog, that technique fits the project facts, and the facts in the record are still
what the project says. Only a draft can be approved or rejected. Every event records the
role that ran the command (STUDIO_ROLE), so the log shows who acted.

`--expect` says which version of the record was read (records.fingerprint). When the record
says something else by now, nothing is decided. The dashboard always sends it: between its
last look at the file and the person's click an agent may have written in it.

`--part` labels the request with one part of the game map. A part that is not on the map is
refused, by `new` and again by `approve` (a draft can be edited by hand in between). A request
that supersedes another states its own part: nothing is carried over.

`check` with no id reports exactly what check C25 reports (exit 1 only for those problems)
and adds one DRAFT line per draft, which never changes the exit code: an unfinished draft is
not a fault. `check R-0001` tests that one request the way `approve` will: PROBLEM lines and
exit 1 when it cannot be approved, `R-0001: ready to approve` and exit 0 when it can.

`refresh-facts` is for a draft whose project changed after `new` (a package added, the
editor upgraded): it reads the facts again, writes them and the engine into the draft, prints
each change, and says so when the recorded choice no longer fits. Nothing else may edit the
facts, and only a draft can be refreshed.

Approving creates the request's tickets: one per `sim-test` or `unity-test` outcome, and one
`playtest` ticket holding every `human` and `measure` outcome. Each is born in backlog with
its acceptance criteria and out of scope written, so it already meets C1. Approval is all or
nothing: if a ticket cannot be created, the tickets already written are removed, the request
is a draft again, request.tickets_failed is emitted and the exit code is 1.

Approving a request that supersedes another also retires the old one: it becomes
`superseded`, its tickets that are neither done nor already blocked are moved to `blocked`
through tools/ticket.py, and request.superseded records which. This happens only after the
new request's tickets exist, so a failed approval leaves the old tickets where they were. A
ticket that cannot be moved is reported; it does not undo the approval.

`tickets` is also the repair for an approved request: it drops from the request's list any
ticket whose file is gone or no longer names the request, adds to the list any ticket that
names the request but is not listed, and creates tickets for exactly the outcomes none of
those tickets carries. Run on a request whose tickets are in order it changes nothing.

C3: hooks/protect_tests.py keeps the builder role out of requests/. The same rule holds
here, so running this tool is not a way round the hook: with STUDIO_ROLE=builder, `new`,
`approve`, `reject`, `refresh-facts` and `tickets` are refused (exit 1, control.blocked with
C3) before any file is touched. `facts`, `topics`, `check` and `list` only read and are open
to every role.

`approve`, `reject`, `refresh-facts` and `tickets` hold the request's lock from the read to the
last write (ticket.request_held), and `approve` also that of the request it replaces. Of a yes on
the dashboard and a no in a terminal at the same moment the second one waits, and is then told
that the request is no longer a draft.

Request files are written by a person or an agent, so nothing here raises on a missing,
unreadable or malformed file: every refusal is a message on stderr and exit 1, and a refusal
writes nothing.

Python stdlib only.
"""
import argparse
import contextlib
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalog_schema  # noqa: E402
import factory_common as fc  # noqa: E402
import map_schema  # noqa: E402
import project_facts  # noqa: E402
import records  # noqa: E402
import request_schema  # noqa: E402
import ticket  # noqa: E402

LAST_NUMBER = 9999


def _stop(message):
    sys.stderr.write("STOP %s\n" % message)


def _is_game_dir(project_dir):
    """True when project_dir is a directory; otherwise says so on stderr."""
    try:
        ok = Path(project_dir).is_dir()
    except (OSError, ValueError):
        ok = False
    if not ok:
        _stop("%s is not a directory, so it cannot be a game" % (project_dir,))
    return ok


def _read(path):
    """Return (request, bytes on disk, None), or (None, None, why it cannot be used)."""
    req, raw, error = records.read_json(path)
    if isinstance(error, FileNotFoundError):
        return None, None, "No such request: %s" % path
    if isinstance(error, OSError):  # it is there, so saying it is not would send the reader the wrong way
        return None, None, "%s cannot be read: %s" % (path.stem, getattr(error, "strerror", None) or error)
    if error is not None:
        return None, None, "%s is not valid JSON: %s" % (path.name, error)
    if not isinstance(req, dict):
        return None, None, "%s must hold a JSON object" % path.name
    return req, raw, None


def _open(project_dir, rid):
    """Return (path, request, bytes on disk), or None after saying why on stderr."""
    path = request_schema.path_for(project_dir, rid)
    if path is None:
        _stop("%r is not a request id. Use the form R-0001." % (rid,))
        return None
    req, raw, problem = _read(path)
    if problem:
        _stop(problem)
        return None
    return path, req, raw


def _replace(path, data):
    """Put data at path in one step, so a failed write never leaves half a file."""
    records.write_atomic(path, data)


def _refuse(project_dir, rid, message, data=None):
    """A C25 refusal: control.blocked, a BLOCKED line on stderr, exit code 1."""
    msg = "C25 request contract (P1): %s" % message
    fc.emit("control.blocked", msg, project=ticket.slug_of(project_dir), actor=fc.current_role(),
            control="C25", status="blocked", data=dict(data or {}, request=rid))
    sys.stderr.write("BLOCKED [C25] %s\n" % msg)
    return 1


def _builder(project_dir, what):
    """True, after a C3 refusal, when the builder role tries a command that writes."""
    refused = ticket.refuse_builder(project_dir, "request.py %s" % what)
    if refused:
        sys.stderr.write(refused + "\n")
    return refused is not None


def next_id(project_dir):
    """The next free request id, or None when R-9999 is taken."""
    try:
        stems = [p.stem for p in (Path(project_dir) / "requests").glob("R-*.json")]
    except OSError:
        stems = []
    nums = [int(stem[2:]) for stem in stems if records.is_request_id(stem)]
    number = max(nums, default=0) + 1
    return "R-%04d" % number if number <= LAST_NUMBER else None


def new_request(project_dir, ask, part=None):
    """Write a draft and return its id, or None when it cannot be written.

    Refused when the ask is empty or a project fact cannot be read: a draft never holds a
    guessed fact.
    """
    if _builder(project_dir, "new"):
        return None
    if not _is_game_dir(project_dir):
        return None
    if not isinstance(ask, str) or not ask.strip():
        _stop("--ask must hold the person's words")
        return None
    if part is not None:
        problem = map_schema.label_problem(part)
        if problem:
            _stop("--part: %s" % problem)
            return None
    facts, problems = project_facts.gather(project_dir)
    if problems:
        for p in problems:
            _stop(p)
        return None
    rdir = Path(project_dir) / "requests"
    for _ in range(5):  # another writer may take the id between choosing it and writing it
        rid = next_id(project_dir)
        if rid is None:
            _stop("R-%04d is taken, so there is no request id left" % LAST_NUMBER)
            return None
        draft = {
            "id": rid, "status": "draft", "ask": ask, "goal": "", "topic": "",
            "engine": {"name": facts["engine"], "editor_version": facts["editor_version"]},
            "facts": facts, "answers": [], "choice": {}, "ruled_out": [], "done_when": [], "tickets": [],
        }
        data = {"request": rid, "ask": ask}
        if part is not None:  # an unlabelled draft has no 'part' key at all
            draft["part"] = data["part"] = part
        try:
            rdir.mkdir(parents=True, exist_ok=True)
            records.write_new(rdir / (rid + ".json"), records.request_bytes(draft))
        except FileExistsError:
            if not rdir.is_dir():
                _stop("%s is not a directory, so the request cannot be written" % rdir)
                return None
            continue
        except (OSError, ValueError) as e:  # ValueError: half a character in the ask, which no file can hold
            _stop("cannot write %s: %s" % (rdir / (rid + ".json"), e))
            return None
        fc.emit("request.created", "%s: %s" % (rid, ask), project=ticket.slug_of(project_dir),
                actor=fc.current_role(), data=data)
        return rid
    _stop("could not find a free request id in %s" % rdir)
    return None


def _same(a, b):
    """Equal as JSON: true is not 1, and key order does not matter."""
    try:
        return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    except (TypeError, ValueError, RecursionError):
        return False


def _fact_problems(project_dir, candidate):
    """Problems where the record's facts or engine are not what the project says now."""
    facts, problems = project_facts.gather(project_dir)
    if problems:
        return ["the project facts cannot be read, so the choice cannot be checked: " + "; ".join(problems)]
    out = []
    recorded = candidate.get("facts")
    recorded = recorded if isinstance(recorded, dict) else {}
    wrong = ["%s is recorded as %s but the project says %s"
             % (k, json.dumps(recorded.get(k)), json.dumps(facts.get(k)))
             for k in sorted(set(facts) | set(recorded)) if not _same(recorded.get(k), facts.get(k))]
    if wrong:
        out.append("'facts' must be what `request.py facts` prints for this project: " + "; ".join(wrong))
    engine = candidate.get("engine")
    engine = engine if isinstance(engine, dict) else {}
    want = {"name": facts["engine"], "editor_version": facts["editor_version"]}
    if not _same({k: engine.get(k) for k in want}, want):
        out.append("'engine' must be %s, as the project says" % json.dumps(want, sort_keys=True))
    return out


def approval_problems(project_dir, rid, req):
    """Return (problems, old): every reason the draft cannot be approved, and the request it
    supersedes as (path, request, bytes on disk) when it names one that can be superseded."""
    candidate = dict(req, status="approved")
    problems = request_schema.validate(candidate)
    if candidate.get("id") != rid:
        problems.append("'id' must match the file name %s.json" % rid)
    if candidate.get("tickets"):
        problems.append("'tickets' must be empty before approval")
    part = candidate.get("part")
    if not problems and part is not None:
        problem = map_schema.label_problem(part)
        if problem:
            problems.append(problem)
    if not problems:
        problems = request_schema.catalog_problems(candidate)
    if not problems:
        problems = _fact_problems(project_dir, candidate)
    old = None
    sup = candidate.get("supersedes")
    if not problems and sup is not None:
        old_path = request_schema.path_for(project_dir, sup)
        old_req, old_raw, problem = _read(old_path)
        if problem:
            problems.append("supersedes %s, which does not exist or cannot be read" % sup)
        elif old_req.get("status") != "approved":
            problems.append("supersedes %s, which is not an approved request" % sup)
        else:
            old = (old_path, old_req, old_raw)
    return problems, old


def _not_as_read(project_dir, rid, req, expect, done):
    """None when the record is the one that was read, else the exit code after saying so."""
    if expect is None:
        return None
    try:
        now = records.fingerprint(req)
    except (TypeError, ValueError, RecursionError):
        now = None
    return None if now == expect else _refuse(
        project_dir, rid, "%s cannot be %s: it changed after it was read. Read it again, then decide." % (rid, done))


def approve(project_dir, rid, expect=None):
    """Return 0 when approved, 1 when refused. A refusal writes nothing. `expect`: the --expect above."""
    if _builder(project_dir, "approve %s" % (rid,)):
        return 1
    if not _is_game_dir(project_dir):
        return 1
    found = _open(project_dir, rid)
    if found is None:
        return 1
    path, req, raw = found
    status = req.get("status")
    if status != "draft":
        return _refuse(project_dir, rid, "%s cannot be approved: %s" % (rid, _not_a_draft(status)),
                       {"status": status})
    changed = _not_as_read(project_dir, rid, req, expect, "approved")
    if changed is not None:
        return changed
    replaced = req.get("supersedes")
    with ticket.request_held(project_dir, replaced if replaced != rid else None):  # that one is written too
        return _approve(project_dir, rid, path, req, raw)


def _approve(project_dir, rid, path, req, raw):
    """approve(), once the record is a draft and says what was read."""
    problems, old = approval_problems(project_dir, rid, req)
    if problems:
        return _refuse(project_dir, rid, "%s cannot be approved: %s" % (rid, "; ".join(problems)),
                       {"problems": problems})
    candidate = dict(req, status="approved")
    written = []
    try:
        if old is not None:
            _replace(old[0], records.request_bytes(dict(old[1], status="superseded")))
            written.append((old[0], old[2]))
        approved = records.request_bytes(candidate)
        _replace(path, approved)  # ticket.py links only to an approved request
        written.append((path, raw))
    except (OSError, ValueError, RecursionError) as e:
        _undo_writes(written)
        _stop("%s was not approved: cannot write the request: %s" % (rid, e))
        return 1
    created, failure = _create_tickets(project_dir, rid, candidate, path, approved)
    if failure:
        not_undone = _undo_writes(written)
        _stop("%s was not approved: %s%s" % (rid, failure, _by_hand(not_undone)))
        if not not_undone:
            sys.stderr.write("%s is a draft again; fix the cause and run approve again.\n" % rid)
        return 1
    choice = candidate["choice"]
    data = {"request": rid, "topic": candidate["topic"], "technique": choice["technique"],
            "tickets": created, "supersedes": old[0].stem if old is not None else None}
    if candidate.get("part") is not None:  # an unlabelled request says nothing about a part
        data["part"] = candidate["part"]
    fc.emit("request.approved", "%s approved: %s" % (rid, choice["technique"]),
            project=ticket.slug_of(project_dir), actor=fc.current_role(), data=data)
    print("%s: approved" % rid)
    print("%s: created %s" % (rid, ", ".join(created)))
    if old is not None:
        _retire(project_dir, old[0].stem, rid, old[1])
    return 0


def _retire(project_dir, old_rid, new_rid, old_req):
    """Block the unfinished tickets of a request that has just been superseded, and log it.

    Runs only once the new request is approved and has its tickets, so there is nothing
    here to undo. A ticket that cannot be moved is reported, never raised: the approval stands.
    """
    reason = "%s was superseded by %s" % (old_rid, new_rid)
    listed = old_req.get("tickets")
    listed = list(dict.fromkeys(t for t in listed if records.is_ticket_id(t))) if isinstance(listed, list) else []
    tickets = request_schema.read_tickets(project_dir)
    blocked, left = [], {}
    for tid in listed:
        text = tickets.get(tid)
        if text is None:
            left[tid] = "tickets/%s.md does not exist" % tid
        elif isinstance(text, OSError):
            left[tid] = "tickets/%s.md cannot be read (%s)" % (tid, text)
        elif old_rid not in records.request_refs(text):
            left[tid] = "its request_ref does not name %s" % old_rid
        elif ticket.split_front_matter(text)[0].get("stage", "backlog") in ticket.FINISHED_STAGES + ("blocked",):
            left[tid] = "it is already %s" % ticket.split_front_matter(text)[0]["stage"]
        else:
            said = io.StringIO()
            try:  # ticket.py owns the stage rules (C1 and the rest); its answer is final
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(said):
                    refused = ticket.move_ticket(project_dir, tid, "blocked", reason=reason)
                why = records.one_line(said.getvalue()) or "ticket.py refused the move"
            except Exception as e:  # noqa: BLE001  (a ticket that will not move must not undo an approval)
                refused, why = 1, str(e) or e.__class__.__name__
            if refused:
                left[tid] = why
            else:
                blocked.append(tid)
    fc.emit("request.superseded", "%s superseded by %s" % (old_rid, new_rid), project=ticket.slug_of(project_dir),
            actor=fc.current_role(),
            data={"request": old_rid, "superseded_by": new_rid, "tickets": listed, "blocked": blocked,
                  "not_blocked": left, "reason": reason})
    print("%s: superseded by %s" % (old_rid, new_rid))
    if blocked:
        print("%s: blocked %s" % (old_rid, ", ".join(blocked)))
    for tid, why in left.items():
        print("%s: %s not blocked: %s" % (old_rid, tid, why))


def _by_hand(not_undone):
    return " This could not be undone, so undo it by hand: %s." % "; ".join(not_undone) if not_undone else ""


def _undo_writes(written):
    """Put back the original bytes of each (path, bytes). Returns what could not be undone."""
    failed = []
    for path, raw in reversed(written):
        try:
            _replace(path, raw)
        except OSError as e:
            failed.append("%s: %s" % (path.name, e))
    return failed


PLAYTEST_CHECKS = ("human", "measure")


def _ticket_plan(rid, req):
    """The tickets a complete request needs, as keyword arguments for ticket.new_ticket."""
    out_of_scope = ["- Do not use %s: %s" % (records.one_line(r["technique"]), records.one_line(r["reason"]))
                    for r in req["ruled_out"]]
    out_of_scope.append("- Anything %s does not ask for." % rid)

    def line(o):  # records owns the shape, so C25 looks for exactly what is written here
        return records.criterion_line(o["outcome"], o["check"], o["evidence"])

    # ticket.new_ticket makes a title one line; the list lines are made one line here.
    plan = [dict(title=o["outcome"], kind=o["check"], acceptance=[line(o)])
            for o in req["done_when"] if o["check"] not in PLAYTEST_CHECKS]
    playtest = [o for o in req["done_when"] if o["check"] in PLAYTEST_CHECKS]
    if playtest:
        plan.append(dict(title="Playtest: %s" % req["ask"], kind="playtest",
                         acceptance=[line(o) for o in playtest]))
    return [dict(p, request_ref=rid, out_of_scope=out_of_scope) for p in plan]


def _ticket_names(project_dir):
    try:
        return {p.name for p in (Path(project_dir) / "tickets").glob("T-*.md")}
    except OSError:
        return set()


def _create_tickets(project_dir, rid, req, path, raw):
    """Create every ticket of an approved, complete request. Returns (ids, None).

    All or nothing: when one cannot be created, every ticket this call wrote for the request
    is removed and the request file is put back as raw, the bytes it held, request.tickets_failed is emitted,
    and the return is ([], what happened).
    """
    before = _ticket_names(project_dir)
    created = []
    try:
        for kwargs in _ticket_plan(rid, req):
            created.append(ticket.new_ticket(project_dir, **kwargs))
        return created, None
    except (Exception, SystemExit) as e:  # whatever went wrong, the half-made set is undone
        error = str(e) or e.__class__.__name__
    removed, not_undone = [], []
    for name in sorted(_ticket_names(project_dir) - before):
        tpath = Path(project_dir) / "tickets" / name
        try:
            meta, _ = ticket.split_front_matter(records.read_text(tpath))
            if meta.get("request_ref") != rid:
                continue  # someone else's ticket, written meanwhile
            tpath.unlink()
            removed.append(tpath.stem)
        except OSError as e:
            not_undone.append("%s: %s" % (name, e))
    not_undone += _undo_writes([(path, raw)])
    fc.emit("request.tickets_failed", "%s: tickets could not be created: %s" % (rid, error),
            project=ticket.slug_of(project_dir), actor=fc.current_role(), status="fail",
            data={"request": rid, "error": error, "removed": removed, "not_undone": not_undone})
    done = "Removed %s." % ", ".join(removed) if removed else "No ticket had been written."
    return [], "its tickets could not be created (%s). %s%s" % (error, done, _by_hand(not_undone))


def make_tickets(project_dir, rid):
    """Make sure an approved request has a ticket for every outcome. Returns 0, or 1 when
    refused or failed.

    One ticket per sim-test or unity-test outcome, and one playtest ticket for all human
    and measure outcomes. Run on a request whose tickets are in order it creates none, so it
    is safe to repeat. Otherwise it repairs: a listed ticket whose file is gone, or that no
    longer names the request, is dropped from the request's list; a ticket that names the
    request but is not listed is added to the list; and a ticket is created for each outcome
    that none of those tickets carries, and only for those. A failure part-way puts the
    request and the tickets back as they were.
    """
    if _builder(project_dir, "tickets %s" % (rid,)):
        return 1
    if not _is_game_dir(project_dir):
        return 1
    found = _open(project_dir, rid)
    if found is None:
        return 1
    path, req, raw = found
    if req.get("status") != "approved":
        return _refuse(project_dir, rid, "%s is not an approved request; no tickets created." % rid,
                       {"status": req.get("status")})
    problems = request_schema.validate(req)
    if req.get("id") != rid:
        problems.append("'id' must match the file name %s.json" % rid)
    if problems:
        return _refuse(project_dir, rid, "%s cannot have tickets made: %s" % (rid, "; ".join(problems)),
                       {"problems": problems})
    listed = req["tickets"]
    tickets = request_schema.read_tickets(project_dir)
    gone, live = {}, []  # gone: listed ticket -> why it no longer counts; live: the texts that do
    for tid in listed:
        text = tickets.get(tid)
        if text is None:
            gone[tid] = "tickets/%s.md does not exist" % tid
        elif isinstance(text, OSError):
            # Nothing here can tell what that ticket holds, so nothing is recreated on a guess.
            _stop("%s: tickets/%s.md cannot be read (%s). Fix or delete that file and run `request.py tickets %s` "
                  "again; or approve a new request that supersedes %s." % (rid, tid, text, rid, rid))
            return 1
        elif rid not in records.request_refs(text):
            gone[tid] = "its request_ref does not name %s" % rid
        else:
            live.append(text)
    # A ticket that names this request belongs to it, listed or not: it is adopted before
    # anything is created, so a list edited by hand never gets a second ticket for an outcome.
    adopted = [tid for tid, text in tickets.items()
               if tid not in listed and isinstance(text, str) and rid in records.request_refs(text)]
    live += [tickets[tid] for tid in adopted]
    missing = request_schema.uncovered_outcomes(req, live) if live else list(req["done_when"])
    if not gone and not adopted and not missing:
        print("%s already has tickets: %s" % (rid, ", ".join(listed)))
        return 0
    kept = [tid for tid in listed if tid not in gone] + adopted
    if gone or adopted:
        try:
            _replace(path, records.request_bytes(dict(req, tickets=kept)))
        except (OSError, ValueError, RecursionError) as e:
            _stop("%s: cannot write the request: %s" % (rid, e))
            return 1
    # raw is what the request held before this call, so a failure below puts all of it back.
    created, failure = _create_tickets(project_dir, rid, dict(req, tickets=kept, done_when=missing), path, raw)
    if failure:
        _stop("%s: %s" % (rid, failure))
        sys.stderr.write(("%s is still approved and has no tickets; run `request.py tickets` again when the "
                          "cause is fixed.\n" % rid) if not listed else
                         ("%s is as it was; run `request.py tickets %s` again when the cause is fixed.\n" % (rid, rid)))
        return 1
    outcomes = [records.one_line(o["outcome"]) for o in missing]
    fc.emit("request.tickets_repaired",
            "%s: tickets repaired: created %s; no longer lists %s; added %s"
            % (rid, ", ".join(created) or "none", ", ".join(gone) or "none", ", ".join(adopted) or "none"),
            project=ticket.slug_of(project_dir), actor=fc.current_role(),
            data={"request": rid, "created": created, "adopted": adopted, "unlisted": gone, "outcomes": outcomes})
    for tid, why in gone.items():
        print("%s: %s is listed but %s" % (rid, tid, why))
    if listed or adopted:  # with no ticket at all, every outcome is missing and that needs no saying
        for outcome in outcomes:
            print("%s: no ticket carries the outcome: %s" % (rid, outcome))
    if gone:
        print("%s: removed %s from its tickets list" % (rid, ", ".join(gone)))
    if adopted:
        print("%s: added %s to its tickets list" % (rid, ", ".join(adopted)))
    if created:
        print("%s: created %s" % (rid, ", ".join(created)))
    return 0


def _draft_only(project_dir, rid, req, doing, done):
    """None when the record is a draft that is its file's own; otherwise the C25 refusal (1).

    doing and done name the command in a message: "be rejected", "rejected".
    """
    status = req.get("status")
    if status != "draft":
        why = "it is approved; to replace it, approve a new request that supersedes it" \
            if status == "approved" else \
            "its status is %s and only a draft can be %s" % (json.dumps(status), done)
        return _refuse(project_dir, rid, "%s cannot %s: %s" % (rid, doing, why), {"status": status})
    if req.get("id") != rid:
        why = "'id' must match the file name %s.json" % rid
        return _refuse(project_dir, rid, "%s cannot %s: %s" % (rid, doing, why), {"problems": [why]})
    return None


def refresh_facts(project_dir, rid):
    """Read the project facts again into a draft. Returns 0, or 1 when refused or failed.

    Prints each fact that changed, old and new. When the choice already recorded does not
    fit the new facts it says so: the draft is then up to date but not ready to approve.
    """
    if _builder(project_dir, "refresh-facts %s" % (rid,)):
        return 1
    if not _is_game_dir(project_dir):
        return 1
    found = _open(project_dir, rid)
    if found is None:
        return 1
    path, req, _ = found
    refused = _draft_only(project_dir, rid, req, "have its facts refreshed", "refreshed")
    if refused is not None:
        return refused
    facts, problems = project_facts.gather(project_dir)
    if problems:
        for p in problems:
            _stop(p)
        return 1
    recorded = req.get("facts")
    if isinstance(recorded, dict):
        changed = {k: {"old": recorded.get(k), "new": facts.get(k)}
                   for k in sorted(set(facts) | set(recorded)) if not _same(recorded.get(k), facts.get(k))}
    else:  # not a set of facts at all: every fact is new
        changed = {k: {"old": None, "new": v} for k, v in sorted(facts.items())}
    want = {"name": facts["engine"], "editor_version": facts["editor_version"]}
    engine = req.get("engine")
    new_engine = dict(engine if isinstance(engine, dict) else {}, **want)
    data = {"request": rid, "changed": changed}
    if not _same(engine, new_engine):
        data["engine"] = {"old": engine, "new": new_engine}
    if not changed and "engine" not in data:
        print("%s: facts are already what the project says" % rid)
        return 0
    new = dict(req, facts=facts, engine=new_engine)
    try:
        _replace(path, records.request_bytes(new))
    except (OSError, ValueError, RecursionError) as e:
        _stop("%s was not refreshed: cannot write the request: %s" % (rid, e))
        return 1
    misfit = request_schema.fit_problems(new)
    if misfit:
        data["misfit"] = misfit
    fc.emit("request.facts_refreshed", "%s: facts refreshed: %s" % (rid, ", ".join(list(changed) + (
        ["engine"] if "engine" in data else [])) or "facts"),
        project=ticket.slug_of(project_dir), actor=fc.current_role(), data=data)

    def show(value):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)

    for fact, change in changed.items():
        print("%s: %s: %s -> %s" % (rid, fact, show(change["old"]), show(change["new"])))
    if "engine" in data:
        print("%s: engine: %s -> %s" % (rid, show(engine), show(new_engine)))
    print("%s: facts refreshed" % rid)
    for m in misfit:
        print("%s: the recorded choice no longer fits: %s" % (rid, m))
    if misfit:
        print("%s: choose again before approving; `check %s` says what is left" % (rid, rid))
    return 0


def reject(project_dir, rid, expect=None):
    """Return 0 when rejected, 1 when refused. Only a draft can be rejected. `expect`: the --expect above."""
    if _builder(project_dir, "reject %s" % (rid,)):
        return 1
    if not _is_game_dir(project_dir):
        return 1
    found = _open(project_dir, rid)
    if found is None:
        return 1
    path, req, _ = found
    refused = _draft_only(project_dir, rid, req, "be rejected", "rejected")
    if refused is None:
        refused = _not_as_read(project_dir, rid, req, expect, "rejected")
    if refused is not None:
        return refused
    try:
        _replace(path, records.request_bytes(dict(req, status="rejected")))
    except (OSError, ValueError, RecursionError) as e:
        _stop("%s was not rejected: cannot write the request: %s" % (rid, e))
        return 1
    fc.emit("request.rejected", "%s rejected" % rid, project=ticket.slug_of(project_dir),
            actor=fc.current_role(), data={"request": rid})
    print("%s: rejected" % rid)
    return 0


def _not_a_draft(status):
    """Why a request with this status cannot be approved."""
    return "it is already approved" if status == "approved" else \
        "its status is %s and only a draft can be approved" % json.dumps(status)


def check(project_dir, rid=None):
    """With no id: the game's requests against the contract. With an id: can it be approved.

    No id: prints every problem check C25 reports (request_schema.contract_problems, the
    same list) and returns 1 when there is one. Each draft then gets a DRAFT line saying
    whether it is ready to approve; those never change the result. A clean run ends with
    `requests ok`.

    An id: that one request is tested the way `approve` will test it. Returns 1 with
    PROBLEM lines when it cannot be approved, 0 with `<id>: ready to approve` when it can.
    """
    if not _is_game_dir(project_dir):
        return 1
    if rid is not None:
        found = _open(project_dir, rid)
        if found is None:
            return 1
        req = found[1]
        if req.get("status") != "draft":
            print("PROBLEM %s: cannot be approved: %s" % (rid, _not_a_draft(req.get("status"))))
            return 1
        problems = approval_problems(project_dir, rid, req)[0]
        for p in problems:
            print("PROBLEM %s: %s" % (rid, p))
        if not problems:
            print("%s: ready to approve" % rid)
        return 1 if problems else 0
    problems = request_schema.contract_problems(project_dir)[1]
    for p in problems:
        print("PROBLEM %s" % p)
    requests, _ = request_schema.load_all(project_dir)
    for rid, req in sorted(requests.items()):
        if req.get("status") != "draft":
            continue
        n = len(approval_problems(project_dir, rid, req)[0])
        print("DRAFT %s: %s" % (rid, "ready to approve" if not n else
                                "not ready to approve (%d thing%s missing); run check %s for details"
                                % (n, "" if n == 1 else "s", rid)))
    if not problems:
        print("requests ok")
    return 1 if problems else 0


def list_requests(project_dir):
    """Print one line per request, or `no requests yet`. Returns 1 when a request file has a problem."""
    if not _is_game_dir(project_dir):
        return 1
    requests, problems = request_schema.load_all(project_dir)
    for rid, req in sorted(requests.items()):
        print("%s  %-10s %-12s %s" % (rid, req.get("status", "?"), req.get("topic") or "-", req.get("ask", "")))
    for p in problems:
        sys.stderr.write("PROBLEM %s\n" % p)
    if not requests and not problems:
        print("no requests yet")
    return 1 if problems else 0


def topics(project_dir):
    """Print the catalog topics for this game's engine, with the words that lead to each."""
    if not _is_game_dir(project_dir):
        return 1
    engine = project_facts.gather(project_dir)[0].get("engine")
    if not catalog_schema._slug(engine):  # the catalog's own rule for a folder name
        _stop("cannot tell which engine this game uses: game.json must state 'engine'")
        return 1
    try:
        paths = sorted((catalog_schema.CATALOG_ROOT / engine).glob("*.json"), key=lambda p: p.name)
    except OSError:
        paths = []
    if not paths:
        _stop("the catalog has no topics for engine '%s'" % engine)
        return 1
    rc = 0
    for path in paths:
        topic = catalog_schema.load_topic(engine, path.stem)
        if topic is None:
            sys.stderr.write("PROBLEM catalog topic %s/%s cannot be read\n" % (engine, path.name))
            rc = 1
            continue
        names = topic.get("plain_names")
        names = [n for n in names if isinstance(n, str)] if isinstance(names, list) else []
        print("%s: %s" % (path.stem, ", ".join(names)))
    return rc


def facts(project_dir):
    if not _is_game_dir(project_dir):
        return 1
    return project_facts.main([project_dir])


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # a console that cannot show a character must not raise
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass
    ap = argparse.ArgumentParser(description="Request tool (C25).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("facts", "topics", "list"):
        sub.add_parser(name).add_argument("--project-dir", required=True)
    c = sub.add_parser("check")
    c.add_argument("--project-dir", required=True)
    c.add_argument("request", nargs="?", help="test this one request the way approve will")
    n = sub.add_parser("new")
    n.add_argument("--project-dir", required=True)
    n.add_argument("--ask", required=True)
    n.add_argument("--part", default=None, help="the game map part this request works on, for example core-loop")
    for name in ("approve", "reject", "tickets", "refresh-facts"):
        p = sub.add_parser(name)
        p.add_argument("--project-dir", required=True)
        p.add_argument("request")
        if name in ("approve", "reject"):
            p.add_argument("--expect", metavar="FINGERPRINT", help="decide only when the record still says what was read")
    a = ap.parse_args(argv)
    if a.cmd == "facts":
        return facts(a.project_dir)
    if a.cmd == "topics":
        return topics(a.project_dir)
    if a.cmd == "new":
        rid = new_request(a.project_dir, a.ask, a.part)
        if rid is None:
            return 1
        print(rid)
        return 0
    if a.cmd == "check":
        return check(a.project_dir, a.request)
    if a.cmd == "list":
        return list_requests(a.project_dir)
    change = {"approve": approve, "reject": reject, "refresh-facts": refresh_facts, "tickets": make_tickets}[a.cmd]
    more = [a.expect] if a.cmd in ("approve", "reject") else []
    try:
        with ticket.request_held(a.project_dir, a.request):
            return change(a.project_dir, a.request, *more)
    except records.Busy as e:
        _stop("%s was not changed: %s" % (a.request, e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
