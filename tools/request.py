"""Create, check, approve and list refined work requests inside a game repo.

Controls: C25 Request contract (enforced here), C3 Spec change control (the builder role may
not create or change a request), C16 Event log (request.created, request.approved,
request.superseded, request.rejected, request.facts_refreshed, request.tickets_repaired,
request.tickets_failed).
Principles: P1 Spec before code, P3 enforce don't ask, P6 humans decide.

  python tools/request.py facts         --project-dir <game>
  python tools/request.py topics        --project-dir <game>
  python tools/request.py new           --project-dir <game> --ask "better lighting" [--part core-loop] [--waits-for T-0004 ...]
  python tools/request.py check         --project-dir <game> [R-0001 [--fingerprint]]
  python tools/request.py refresh-facts --project-dir <game> R-0001
  python tools/request.py approve       --project-dir <game> R-0001 [--expect <fingerprint>]
  python tools/request.py reject        --project-dir <game> R-0001 [--expect <fingerprint>] [--reason ' <why, or what instead>' | --answer <Q-id>]
  python tools/request.py begin         --project-dir <game> R-0001
  python tools/request.py list          --project-dir <game>
  python tools/request.py tickets       --project-dir <game> R-0001   (run by approve; safe to repeat)

`new` writes a draft holding the person's words and the project facts. The refine-request
skill fills in the rest of the file. `approve` is run only after the human's own yes; it
refuses (exit 1, control.blocked) unless the record is a complete draft, its technique is in
the catalog, that technique fits the project facts, and the facts in the record are still
what the project says. Only a draft can be approved or rejected. Every event records the
role that ran the command (STUDIO_ROLE), so the log shows who acted. An event that does not
reach the log is said in one line; what was done counts all the same.

Only the person says yes or no (P6). `approve` and `reject` refuse every agent that asks
(`--as`, STUDIO_ROLE), and everybody inside Claude Code where the studio's guards do not run,
because nobody can tell an agent from the person there (factory_common.not_the_person).

`--reason` holds the person's own words with their no, and is never needed. They stand in the record (`reject_reason`) and in
request.rejected, and they become a wish (tools/wish.py), so that the studio hears what they want instead.
`--answer` takes its place in a studio that works by itself: the question on the dashboard in whose answer they gave it up.
With the request goes the plan of each experiment that was opened for it and has no yes yet.

`begin` needs no second yes to the person's own words. It goes where they have decided that (running.py, `wishes`), in a studio that works by
itself, and for a draft whose `ask` stands, in whole sentences, in a wish of theirs, in what they clicked or wrote in one answer, or in their
note at a gate (words_of). Everything else waits for the click: what the studio suggests itself, what takes the place of an earlier request,
and words to which they have said no once. The log says `system` began it, and out of which words. Until its tickets are done the person can
stop it with a no (`reject`): its open tickets are put aside then, and what is in the game stays.

`needs_yes` is theirs to fill in who write the request out: what of it costs money, takes something away that is there, changes what the game is,
or stores or sends something outside of the game, in one plain sentence, or "nothing". Only what says "nothing" is begun without their click,
and only when its text does not speak of money or of taking something out all the same (request_schema.needs_yes).

A click on a choice that approves a draft by its id (tools/question.py, `decides`: "approve R-0001") is the person's yes to it, whatever they have
decided about `wishes`: they read there what it asks for. It can come before the draft is written out. `begin` goes by it then, once what they wrote
beside the click stands in `answers`. Only when the draft wants something in `needs_yes` that the card did not say, its own card asks for that.

What the goal and the outcomes name and neither their words nor the game's pages do (request_schema.added) is refused by nobody. `check`, the card and
the event of the yes say it.

`--waits-for` names tickets that have to be in the game first. The draft remembers them (`waits_for`), and until they are done or given
up tools/whats_next.py does not name it.

`approve` keeps what the person said yes to in the record, as `approved_content`. A request
that says something else by now, or whose status was written by hand, is reported by C25, and
`tickets` makes nothing for it (tools/request_schema.py).

`--expect` says which version of the record was read (records.fingerprint). When the record
says something else by now, nothing is decided. The dashboard always sends it: between its
last look at the file and the person's click an agent may have written in it.
`check R-0001 --fingerprint` prints the one of a draft that is ready, so that a yes in the
conversation can be held to what was shown there.

`--part` labels the request with one part of the game map. A part that is not on the map is
refused, by `new` and again by `approve` (a draft can be edited by hand in between). A request
that supersedes another states its own part: nothing is carried over.

`check` with no id reports exactly what check C25 reports (exit 1 only for those problems)
and adds one DRAFT line per draft, which never changes the exit code: an unfinished draft is
not a fault. `check R-0001` tests that one request the way `approve` will: PROBLEM lines and
exit 1 when it cannot be approved, `R-0001: ready to approve` and exit 0 when it can.

`refresh-facts` is for a draft whose project changed after `new` (another renderer, a newer
Godot): it reads the facts again, writes them and the engine into the draft, prints
each change, and says so when the recorded choice no longer fits. Nothing else may edit the
facts, and only a draft can be refreshed. The facts are what the project says. Where
game.json says something else, check C7 fails; no request waits for that.

Approving creates the request's tickets: one for all `sim-test` and `godot-test` outcomes, more
than one only when there are more than three of them (IN_ONE_TICKET) or their words leave the tech lead no room (WORDS_IN_ONE_TICKET), and one
`playtest` ticket holding every `human` and `measure` outcome. That one is the person's own to
play, and nobody builds anything for it. So a draft without a test outcome cannot be approved.
Each ticket is born in backlog with its acceptance criteria and out of scope written, so it
already meets C1. Approval is all or nothing: if a ticket cannot be created, the tickets already
written are removed, the request is a draft again, request.tickets_failed is emitted and the exit
code is 1.

Approving a request that supersedes another also retires the old one: its tickets that are
neither done nor already blocked are moved to `blocked` through tools/ticket.py, it becomes
`superseded`, and request.superseded records which. This happens only after the
new request's tickets exist, so a failed approval leaves the old tickets where they were. A
ticket that cannot be moved is reported; it does not undo the approval. When all of this is
cut off half way (the machine goes off), `check` finds what is left, and `tickets` on the new
request does it.

`tickets` is also the repair for an approved request: it drops from the request's list any
ticket whose file is gone or no longer names the request, adds to the list any ticket that
names the request but is not listed, and creates tickets for exactly the outcomes none of
those tickets carries. Run on a request whose tickets are in order it changes nothing.

A request belongs to the game's own folder. In a ticket's copy (games/.worktrees/...) the
commands that write are refused: the copy is thrown away one day, and the number that a
request got there would be given to another one in the game. No number is given twice, also
when the file of a request is gone, as long as the log or a ticket knows it. Two computers cannot
know of each other: when both have made an R-0003, `list` names the one that is missing here.

C3: hooks/protect_tests.py keeps the builder role out of requests/. The same rule holds
here, so running this tool is not a way round the hook: with STUDIO_ROLE=builder, `new`,
`approve`, `reject`, `refresh-facts` and `tickets` are refused (exit 1, control.blocked with
C3) before any file is touched. `facts`, `topics`, `check` and `list` only read and are open
to every role.

`approve`, `reject`, `refresh-facts` and `tickets` hold the request's lock from the read to the
last write (ticket.request_held), and `approve` and `tickets` also that of the request it replaces.
Of a yes on the dashboard and a no in a terminal at the same moment the second one waits, and is
then told that the request is no longer a draft.

Request files are written by a person or an agent, so nothing here raises on a missing,
unreadable or malformed file: every refusal is a message on stderr and exit 1, and a refusal
writes nothing. What a record holds is printed as one line, without the characters that a
terminal takes for a command.

Python stdlib only.
"""
import argparse
import contextlib
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalog_schema  # noqa: E402
import experiment  # noqa: E402
import factory_common as fc  # noqa: E402
import map_schema  # noqa: E402
import project_facts  # noqa: E402
import records  # noqa: E402
import request_schema  # noqa: E402
import question  # noqa: E402
import running  # noqa: E402
import ticket  # noqa: E402
import wish  # noqa: E402

LAST_NUMBER = 9999
# Outcomes that one builder gets at once. In the trials a ticket took about 20 minutes, with 4 criteria as with 10: most of
# it is the same for each. With what the tech lead adds, three outcomes are already more criteria than any ticket had there.
IN_ONE_TICKET = 3
WORDS_IN_ONE_TICKET = ticket.MOST_WORDS - 150  # else the ticket could not get to `ready` with what the tech lead adds (C1)
STOPPED = "stopped with Ctrl-C"


def _stop(message):
    sys.stderr.write("STOP %s\n" % message)


def _shown(value):
    """Text from a record as one line for the screen, without the characters that move the cursor or change colours."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", lambda m: "\\x%02x" % ord(m.group()), records.one_line(value))


def _is_game(project_dir, writes=False):
    """True when project_dir is the folder of a game; otherwise says so on stderr.

    To read, a ticket's copy will do. But a copy is thrown away one day, and a request that was made in it would get the
    number that another one gets in the game.
    """
    wrong = ticket.folder_problem(project_dir)
    if wrong and not writes:
        try:
            folder = Path(project_dir).resolve()
            if fc.copy_of(str(folder))[1] and (folder / "game.json").is_file():
                return True
        except (OSError, ValueError, RuntimeError):  # `wrong` says it
            pass
    if wrong:
        _stop(wrong.replace("and a ticket is kept", "and a request is kept"))
    return not wrong


def _log(kind, summary, project_dir, data, status="info", actor=None):
    """Write one event. Returns "", or a line for the screen when it is not in the log: what was done stands."""
    why = fc.not_written(fc.emit(kind, summary, project=ticket.slug_of(project_dir), actor=actor or fc.current_role(),
                                 status=status, data=data))
    return "%s: this counts, but it is not in the event log: %s\n" % (data["request"], why) if why else ""


def _read(path):
    """Return (request, bytes on disk, None), or (None, None, why it cannot be used)."""
    req, raw, error = records.read_json(path)
    if isinstance(error, FileNotFoundError):
        return None, None, "No such request: %s. `request.py list` names those there are" % path
    if isinstance(error, OSError):  # it is there, so saying it is not would send the reader the wrong way
        return None, None, "%s cannot be read: %s" % (path.stem, getattr(error, "strerror", None) or error)
    if error is not None:
        return None, None, "%s is %s" % (path.name, request_schema.not_json(path, error))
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
    sys.stderr.write("BLOCKED [C25] %s\n" % _shown(msg))
    return 1


def _not_the_person(project_dir, rid, what, answer=None):
    """None when this may be recorded as the person's own decision, else the exit code of the refusal (P6)."""
    why = fc.not_the_person("%s of %s" % (what, rid), answer, ticket.slug_of(project_dir), rid)
    return _refuse(project_dir, rid, why) if why else None


def _builder(project_dir, what):
    """True, after a C3 refusal, when the builder role tries a command that writes."""
    refused = ticket.refuse_builder(project_dir, "request.py %s" % what)
    if refused:
        sys.stderr.write(refused + "\n")
    return refused is not None


def next_id(project_dir):
    """The next free request id, or None when R-9999 is taken.

    A number that was given out once is not free, although its file may be gone: a ticket still names it, or the log
    knows it. The new request would take over the work and the history of the old one.
    """
    named = [ref for text in request_schema.read_tickets(project_dir).values() if isinstance(text, str)
             for ref in records.request_refs(text)]
    used = request_schema.request_ids(project_dir) + named + ticket.logged_ids(project_dir, "request")
    number = max([int(rid[2:]) for rid in used if records.is_request_id(rid)], default=0) + 1
    return "R-%04d" % number if number <= LAST_NUMBER else None


def new_request(project_dir, ask, part=None, waits_for=()):
    """Write a draft and return its id, or None when it cannot be written.

    Refused when the ask is empty or a project fact cannot be read: a draft never holds a
    guessed fact.
    """
    if _builder(project_dir, "new"):
        return None
    if not _is_game(project_dir, writes=True):
        return None
    if not isinstance(ask, str) or not ask.strip():
        _stop("--ask must hold the person's words")
        return None
    ask = ask.strip()
    if request_schema.holds_controls(ask):
        _stop("--ask %s" % request_schema.NOT_PLAIN)
        return None
    if part is not None:
        problem = map_schema.label_problem(part)
        if problem:
            _stop("--part: %s" % problem)
            return None
    unknown = [t for t in waits_for if not (records.is_ticket_id(t) and (Path(project_dir) / "tickets" / (t + ".md")).is_file())]
    if unknown:
        _stop("--waits-for: this game has no ticket %s" % ", ".join(unknown))
        return None
    facts, problems = _facts(project_dir)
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
            "facts": facts, "answers": [], "choice": {}, "ruled_out": [], "done_when": [], "needs_yes": "", "tickets": [],
        }
        data = {"request": rid, "ask": ask}
        if part is not None:  # an unlabelled draft has no 'part' key at all
            draft["part"] = data["part"] = part
        if waits_for:
            draft["waits_for"] = list(waits_for)
        try:
            if not rdir.is_dir():
                rdir.mkdir(parents=True, exist_ok=True)
                (rdir / ".gdignore").touch()  # the folder is not the game: this file keeps Godot out of it
            records.write_new(rdir / (rid + ".json"), records.request_bytes(draft))
        except FileExistsError:
            if not rdir.is_dir():
                _stop("%s is not a directory, so the request cannot be written" % rdir)
                return None
            continue
        except (OSError, ValueError) as e:  # ValueError: half a character in the ask, which no file can hold
            _stop("cannot write %s: %s" % (rdir / (rid + ".json"), e))
            return None
        sys.stderr.write(_log("request.created", "%s: %s" % (rid, ask), project_dir, data))  # stdout holds the id alone
        return rid
    _stop("could not find a free request id in %s" % rdir)
    return None


def _same(a, b):
    """Equal as JSON: true is not 1, and key order does not matter."""
    try:
        return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    except (TypeError, ValueError, RecursionError):
        return False


def _facts(project_dir):
    """Return (facts, problems): what the project says now, and a line for each fact that cannot be read.

    game.json may say something else than the project (project_facts.drift). That stops no request: a fact is what the
    project says, and check C7 fails until the two agree.
    """
    facts, problems = project_facts.gather(project_dir)
    return facts, problems[:sum(value is None for value in facts.values())]  # the drift stands behind these


def _fact_problems(project_dir, rid, candidate):
    """Problems where the record's facts or engine are not what the project says now."""
    facts, problems = _facts(project_dir)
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
    if out:
        out[-1] += "; run `request.py refresh-facts %s`" % rid
    return out


def _replaced_by(project_dir, rid):
    """The approved request that stands at the end of the row in which each one replaced the one before, or None."""
    requests, seen = request_schema.load_all(project_dir)[0], set()
    while rid is not None and rid not in seen:
        seen.add(rid)
        rid = next((other for other, req in sorted(requests.items())
                    if req.get("supersedes") == rid and req.get("status") in ("approved", "superseded")), None)
        if rid is not None and requests[rid]["status"] == "approved":
            return rid
    return None


def approval_problems(project_dir, rid, req):
    """Return (problems, old): every reason the draft cannot be approved, and the request it
    supersedes as (path, request, bytes on disk) when it names one that can be superseded."""
    candidate = dict(req, status="approved")
    problems = request_schema.validate(candidate, approving=True)
    if candidate.get("id") != rid:
        problems.append("'id' must match the file name %s.json" % rid)
    made = request_schema.tickets_of(rid, request_schema.read_tickets(project_dir))
    if made:  # a second yes would make each of them again
        problems.append(request_schema.written_over(rid, made))
    elif candidate.get("tickets"):
        problems.append("'tickets' must be empty before approval")
    part = candidate.get("part")
    if not problems and part is not None:
        problem = map_schema.label_problem(part)
        if problem:
            problems.append(problem)
    if not problems:
        problems = request_schema.catalog_problems(candidate)
    if not problems:
        problems = _fact_problems(project_dir, rid, candidate)
    old = None
    sup = candidate.get("supersedes")
    if not problems and sup is not None:
        old_path = request_schema.path_for(project_dir, sup)
        old_req, old_raw, problem = _read(old_path)
        if problem:
            problems.append("supersedes %s, which does not exist or cannot be read" % sup)
        elif old_req.get("status") != "approved":
            by = _replaced_by(project_dir, sup) if old_req.get("status") == "superseded" else None
            problems.append("supersedes %s, which is not an approved request%s"
                            % (sup, ": %s took its place, so name that one" % by if by else ""))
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
    if _not_the_person(project_dir, rid, "The approval") or not _is_game(project_dir, writes=True):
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


def _of_this_game(project_dir):
    """The events of this game, without those of an older one that had its name."""
    slug = ticket.slug_of(project_dir)
    mine = [e for e in fc.read_log(tool_calls=False, quietly=True)[0] if e.get("project") == slug]
    return mine[max((n for n, e in enumerate(mine) if e.get("type") == "project.created"), default=0):]


TURNED = re.compile(r"\b(no|not|never|nothing|without|less|avoid|hate|remove)\b|n.t\b", re.I)


def words_of(req, events):
    """Where the person has said what this request asks for: the id of their wish or of the question they answered, or the gate of their note,
    the newest first. "" when they have not, or when it is not for the studio to begin it: see `begin` above. events: those of its game."""
    def plain(text):
        return re.sub("^(and|also) ", "", " ".join(re.findall(r"\w+", text.casefold())))

    def said(text):
        """Its sentences, each of them whole: out of "I want no dragon" nobody takes "dragon". An "and" in front may go, and a few words before a colon
        ("Two things: ..."), unless they turn round what follows ("Not these: ...")."""
        whole = [s for s in re.split(r"[.!?;\n]+", text) if plain(s)]
        rest = [tail for head, _, tail in (s.partition(":") for s in whole) if len(plain(head).split()) <= 3 and not TURNED.search(head)]
        return {plain(s) for s in whole + rest}
    ask = {plain(s) for s in re.split(r"[.!?;\n]+", req["ask"] if isinstance(req.get("ask"), str) else "")} - {""}
    if len(" ".join(ask).split()) < 2 or req.get("supersedes") is not None or "gives" in req:  # a "yes" alone names nothing
        return ""
    found = [(w["made"], w["id"], [w["text"]]) for w in wish.read(events).values()]
    for q in question.read(events).values():
        offered = "%s suggestions" % q["project"] in map(records.one_line, q["about"])  # the studio's own ideas: a click there is no word of theirs
        found.append((q["answered"], q["id"], [text for f in q["fields"] for one in [q["answers"].get(f["id"], {})] for text in [
            one.get("words", ""), *(c.get(k, "") for c in f["choices"] if c["id"] == one.get("choice") and not offered for k in ("label", "means", "text"))]]))
    for e in events:
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        if e.get("type") == "gate.decided" and e.get("actor") == "human" and isinstance(data.get("note"), str):
            found.append((e.get("ts") or "", str(data.get("gate")), [data["note"]]))
    found = [(ts, i) for ts, i, texts in sorted(found, reverse=True) if ask <= set().union(*map(said, texts))]
    no = max((e.get("ts") or "" for e in events if e.get("type") == "request.rejected" and (e.get("data") or {}).get("words") in {i for _, i in found}), default="")
    return next((i for ts, i in found if ts >= no), "")  # what they have said again after their no counts again


def agreed(req, events):
    """(the question in which the person has said yes to this very draft, what they wrote beside it and it does not hold yet), ("", "") without one.
    One that takes the place of another, or is an offer of the studio's own making, has more in it than they have read. events: those of its game."""
    if req.get("supersedes") is not None or "gives" in req or not isinstance(req.get("ask"), str):
        return "", ""
    qid, words = question.yes_to(req.get("id"), question.read(events).values(), req["ask"])
    held = " ".join([req["ask"], *(str(one.get("answer")) for one in req.get("answers") or [] if isinstance(one, dict))])
    return qid, "" if " ".join(words.split()) in " ".join(held.split()) else words


def not_held(words):
    return "they wrote this beside their yes, and it does not stand in `answers`: %s" % question.short(words)


def added(project_dir, req):
    """request_schema.added, by the pages of this game."""
    pages = []
    for name in ("concept", "design", "direction", "spec"):
        with contextlib.suppress(OSError):
            pages.append(records.read_text(Path(project_dir) / "docs" / (name + ".md"), errors="replace"))
    return request_schema.added(req, "\n".join(pages))


def begun_by(rid, events):
    """What the log says of the yes to this request when the studio began it by itself: `words` (words_of) and `added`. {} when the person has said yes."""
    last = next((e for e in reversed(events) if e.get("type") == "request.approved" and (e.get("data") or {}).get("request") == rid), {})
    return last["data"] if (last.get("data") or {}).get("words") else {}


def begin(project_dir, rid):
    """approve() for what the person has asked for in their own words, when they have decided that the studio need not ask them again, and for
    what they have said yes to in an answer, by a click on its very sentence. Returns 0, or 1 when refused: then it waits for their click as every other."""
    if _builder(project_dir, "begin %s" % (rid,)):
        return 1
    role = fc.current_role()
    if role != "human":
        return _refuse(project_dir, rid, "only the conversation that runs the studio begins a request, and here the role %r asks" % role)
    if not _is_game(project_dir, writes=True):
        return 1
    found = _open(project_dir, rid)
    if found is None:
        return 1
    path, req, raw = found
    if req.get("status") != "draft":
        return _refuse(project_dir, rid, "%s cannot be begun: %s" % (rid, _not_a_draft(req.get("status"))), {"status": req.get("status")})
    events = _of_this_game(project_dir)
    yes, lacks = agreed(req, events)
    why = not_held(lacks) if lacks else "the person holds the studio, and nothing new begins" if yes and running.paused() else "" if yes else \
        "the person has not decided that their own words need no second yes" if not running.wishes_at_once() else \
        "the studio does not work by itself just now" if running.status()["state"] not in running.ON else \
        "the person holds the studio, and nothing new begins" if running.paused() else ""
    words = "" if why else yes or words_of(req, events)
    if not words:
        return _refuse(project_dir, rid, "%s waits for the person's yes on the dashboard: %s" % (
            rid, why or "what it asks for does not stand like that in what they have said, or they have said no to it once"))
    first = request_schema.needs_yes(req, bool(yes))
    if first:
        return _refuse(project_dir, rid, "%s waits for the person's yes on the dashboard, also where their own words need no second one: %s" % (rid, first))
    return _approve(project_dir, rid, path, req, raw, words)


def _approve(project_dir, rid, path, req, raw, words=None):
    """approve(), once the record is a draft and says what was read. words: what stands in place of the click (words_of)."""
    problems, old = approval_problems(project_dir, rid, req)
    if problems:
        return _refuse(project_dir, rid, "%s cannot be approved: %s" % (rid, "; ".join(problems)),
                       {"problems": problems})
    # What was approved goes into the record in the same step as the status: C25 holds the request to it from now on.
    candidate = dict(req, status="approved", approved_content=request_schema.content_digest(req))
    try:
        approved = records.request_bytes(candidate)
        _replace(path, approved)  # ticket.py links only to an approved request
    except (OSError, ValueError, RecursionError) as e:
        _stop("%s was not approved: cannot write the request: %s" % (rid, e))
        return 1
    except KeyboardInterrupt:  # the file may hold the yes already
        _stop("%s was not approved: %s.%s" % (rid, STOPPED, _by_hand(_undo_writes([(path, raw)]))))
        return 1
    created, failure = _create_tickets(project_dir, rid, candidate, path, approved)
    if failure:
        not_undone = _undo_writes([(path, raw)])
        _stop("%s was not approved: %s%s" % (rid, failure, _by_hand(not_undone)))
        if not not_undone:
            sys.stderr.write("%s is a draft again; fix the cause and run approve again.\n" % rid)
        return 1
    choice = candidate["choice"]
    data = {"request": rid, "topic": candidate["topic"], "technique": choice["technique"],
            "tickets": created, "supersedes": old[0].stem if old is not None else None}
    if candidate.get("part") is not None:  # an unlabelled request says nothing about a part
        data["part"] = candidate["part"]
    clicked = bool(words) and agreed(req, _of_this_game(project_dir))[0] == words
    if words:
        data["words"] = words
    if clicked:
        data["agreed"] = True
    more = added(project_dir, req)
    if more:
        data["added"] = more
    how = "approved, with their yes in %s" % words if clicked else "begun at once, out of their own words" if words else "approved"
    unlogged = _log("request.approved", "%s %s: %s" % (rid, how, choice["technique"]), project_dir, data, actor="system" if words else None)
    sys.stdout.write("%s: %s\n%s: created %s\n%s" % (rid, "begun" if words else "approved", rid, ", ".join(created), unlogged))
    if old is not None:
        _retire(project_dir, old[0], old[1], rid)
    return 0


def _retire(project_dir, path, req, new_rid):
    """Block the unfinished tickets of a request that another one replaces, mark it superseded, and log it.

    Runs only once the new request is approved and has its tickets, so there is nothing
    here to undo. A ticket that cannot be moved is reported, never raised: the approval stands.
    The status is written after the tickets. So whatever stops this half way, a check finds that
    something is left, and `tickets <new_rid>` does the rest.
    """
    rid = path.stem
    reason = "%s was superseded by %s" % (rid, new_rid)
    listed, blocked, over, left = _put_aside(project_dir, rid, req, reason)
    if req.get("status") != "superseded":
        try:
            _replace(path, records.request_bytes(dict(req, status="superseded")))
        except (OSError, ValueError, RecursionError) as e:
            print("%s: superseded by %s, but its file cannot be written (%s); run `request.py tickets %s` when it can"
                  % (rid, new_rid, e, new_rid))
            return
    unlogged = _log("request.superseded", "%s superseded by %s" % (rid, new_rid), project_dir,
                    {"request": rid, "superseded_by": new_rid, "tickets": listed, "blocked": blocked,
                     "not_blocked": dict({tid: "it was already %s" % stage for tid, stage in over.items()}, **left),
                     "reason": reason})
    print("%s: superseded by %s" % (rid, new_rid))
    _say_aside(rid, blocked, over, left)
    sys.stdout.write(unlogged)


def _put_aside(project_dir, rid, req, reason):
    """Block the unfinished tickets of a request that is not wanted any more. Returns (all its tickets, those that were blocked, {one that was
    finished or blocked before: its stage}, {one that could not be moved: why})."""
    listed = req.get("tickets")
    listed = [t for t in listed if records.is_ticket_id(t)] if isinstance(listed, list) else []
    tickets = request_schema.read_tickets(project_dir)
    listed = list(dict.fromkeys(listed + request_schema.tickets_of(rid, tickets, unfinished=True)))
    blocked, over, left = [], {}, {}
    for tid in listed:
        text = tickets.get(tid)
        if text is None:
            left[tid] = "tickets/%s.md does not exist" % tid
        elif isinstance(text, OSError):
            left[tid] = "tickets/%s.md cannot be read (%s)" % (tid, text)
        elif rid not in records.request_refs(text):
            left[tid] = "its request_ref does not name %s" % rid
        elif ticket.split_front_matter(text)[0].get("stage", "backlog") in ticket.FINISHED_STAGES + ("blocked",):
            over[tid] = ticket.split_front_matter(text)[0]["stage"]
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
    return listed, blocked, over, left


def _say_aside(rid, blocked, over, left):
    if blocked:
        print("%s: blocked %s" % (rid, ", ".join(blocked)))
    for tid, stage in over.items():
        print("%s: %s was already %s" % (rid, tid, stage))
    for tid, why in left.items():
        print("%s: %s not blocked: %s" % (rid, tid, why))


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


def _ticket_plan(rid, req):
    """The tickets a complete request needs, as keyword arguments for ticket.new_ticket."""
    out_of_scope = ["- Do not use %s: %s" % (records.one_line(r["technique"]), records.one_line(r["reason"]))
                    for r in req["ruled_out"]]
    out_of_scope.append("- Anything %s does not ask for." % rid)

    def line(o):  # records owns the shape, so C25 looks for exactly what is written here
        return records.criterion_line(o["outcome"], o["check"], o["evidence"])

    goal = req["goal"]
    for mark in records.COMMENT_MARKS:  # no outcome holds one; in the title it would hide the criteria below it
        goal = goal.replace(mark, "")
    # ticket.new_ticket makes a title one line; the list lines are made one line here.
    tests = [o for o in req["done_when"] if o["check"] in catalog_schema.TESTS]
    shares = []
    for size in range(min(IN_ONE_TICKET, len(tests)), 0, -1):
        size = -(-len(tests) // -(-len(tests) // size))  # four are two and two, not three and one
        shares = [tests[at:at + size] for at in range(0, len(tests), size)]
        if all(ticket.size_of("## Acceptance criteria\n%s\n" % "\n".join(line(o) for o in some))[1] <= WORDS_IN_ONE_TICKET for some in shares):
            break
    plan, count = [], len(shares)
    for n, some in enumerate(shares, 1):
        # What the person gets, in their terms. One outcome says that itself.
        title = goal + (" (%d of %d)" % (n, count) if count > 1 else "") if len(tests) > 1 else some[0]["outcome"]
        # One outcome that needs Godot makes it a ticket that needs Godot. Which test each outcome gets stands in its line.
        plan.append(dict(title=title, kind=max((o["check"] for o in some), key=catalog_schema.TESTS.index),
                         acceptance=[line(o) for o in some]))
    playtest = [o for o in req["done_when"] if o["check"] not in catalog_schema.TESTS]
    if playtest:
        plan.append(dict(title="Playtest: %s" % goal, kind="playtest",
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
    except (Exception, SystemExit, KeyboardInterrupt) as e:  # whatever went wrong, the half-made set is undone
        error = STOPPED if isinstance(e, KeyboardInterrupt) else str(e) or e.__class__.__name__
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
    _log("request.tickets_failed", "%s: tickets could not be created: %s" % (rid, error), project_dir,
         {"request": rid, "error": error, "removed": removed, "not_undone": not_undone}, status="fail")
    done = "Removed %s." % ", ".join(removed) if removed else "No ticket had been written."
    return [], "its tickets could not be created (%s). %s%s" % (error, done, _by_hand(not_undone))


def make_tickets(project_dir, rid):
    """Make sure an approved request has a ticket for every outcome. Returns 0, or 1 when
    refused or failed.

    One ticket for the sim-test and godot-test outcomes together, up to IN_ONE_TICKET of them in WORDS_IN_ONE_TICKET, and one
    playtest ticket for all human and measure outcomes. Run on a request whose tickets are in order it creates none, so it
    is safe to repeat. Otherwise it repairs: a listed ticket whose file is gone, or that no
    longer names the request, is dropped from the request's list; a ticket that names the
    request but is not listed is added to the list; and tickets are created for the outcomes
    that none of those tickets carries, and only for those. So a request whose tickets were made when each
    outcome got one of its own keeps them. A failure part-way puts the
    request and the tickets back as they were.

    An approval may have been cut off before the request that it supersedes was retired. Then
    the rest of that is done too (_retire).
    """
    if _builder(project_dir, "tickets %s" % (rid,)):
        return 1
    if not _is_game(project_dir, writes=True):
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
    fault = request_schema.approval_fault(req)
    if fault:  # nobody said yes to what would be made here
        return _refuse(project_dir, rid, "%s cannot have tickets made: it %s" % (rid, fault), {"problems": [fault]})
    replaced = req.get("supersedes")
    with ticket.request_held(project_dir, replaced):  # that one may be written too
        failed = _make_tickets(project_dir, rid, path, req, raw)
        if not failed and replaced is not None:
            _retire_rest(project_dir, replaced, rid)
    return failed


def _retire_rest(project_dir, rid, new_rid):
    """Do what is left of retiring a request that an approved one supersedes; nothing when that is done."""
    path = request_schema.path_for(project_dir, rid)
    req, _, problem = _read(path)
    if problem is None and (req.get("status") != "superseded" or request_schema.tickets_of(
            rid, request_schema.read_tickets(project_dir), unfinished=True)):
        _retire(project_dir, path, req, new_rid)


def _make_tickets(project_dir, rid, path, req, raw):
    """make_tickets(), once the request is approved, complete and what the person said yes to."""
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
    unlogged = _log("request.tickets_repaired",
                    "%s: tickets repaired: created %s; no longer lists %s; added %s"
                    % (rid, ", ".join(created) or "none", ", ".join(gone) or "none", ", ".join(adopted) or "none"),
                    project_dir,
                    {"request": rid, "created": created, "adopted": adopted, "unlisted": gone, "outcomes": outcomes})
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
    sys.stdout.write(unlogged)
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
    if not _is_game(project_dir, writes=True):
        return 1
    found = _open(project_dir, rid)
    if found is None:
        return 1
    path, req, _ = found
    refused = _draft_only(project_dir, rid, req, "have its facts refreshed", "refreshed")
    if refused is not None:
        return refused
    facts, problems = _facts(project_dir)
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
    unlogged = _log("request.facts_refreshed", "%s: facts refreshed: %s" % (rid, ", ".join(list(changed) + (
        ["engine"] if "engine" in data else [])) or "facts"), project_dir, data)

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
    sys.stdout.write(unlogged)
    return 0


def reject(project_dir, rid, expect=None, answer=None, reason=None):
    """Return 0 when rejected, 1 when refused. Only a draft can be rejected, and one that the studio has begun by itself (`begin`). `expect`: the --expect above. answer: the question on
    the dashboard in whose answer the person has given it up. reason: what the person said with their no."""
    if _builder(project_dir, "reject %s" % (rid,)):
        return 1
    if _not_the_person(project_dir, rid, "The rejection", answer) or not _is_game(project_dir, writes=True):
        return 1
    found = _open(project_dir, rid)
    if found is None:
        return 1
    path, req, _ = found
    events = _of_this_game(project_dir)
    words = begun_by(rid, events).get("words") if req.get("status") == "approved" else ""
    begun = bool(words)
    if begun and not request_schema.tickets_of(rid, request_schema.read_tickets(project_dir), unfinished=True):
        return _refuse(project_dir, rid, "%s is built already, and stays. Say what shall be different, and the studio changes it" % rid)
    refused = None if begun else _draft_only(project_dir, rid, req, "be rejected", "rejected")
    if refused is None:
        refused = _not_as_read(project_dir, rid, req, expect, "rejected")
    if refused is not None:
        return refused
    slug, reason = ticket.slug_of(project_dir), (reason or "").strip()
    wrong = wish.problems_of(reason, about=rid) if reason else []
    if wrong:
        _stop("%s was not rejected: %s" % (rid, "; ".join(wrong)))
        return 1
    words = words or words_of(req, events)
    _, blocked, over, left = _put_aside(project_dir, rid, req, "they have stopped %s: it is not what they meant" % rid) if begun else ([], [], {}, {})
    req.pop("reject_reason", None)  # whoever wrote the draft may have put one there, and only the person says why
    try:
        _replace(path, records.request_bytes(dict(req, status="rejected", **({"reject_reason": reason} if reason else {}))))
    except (OSError, ValueError, RecursionError) as e:
        _stop("%s was not rejected: cannot write the request: %s" % (rid, e))
        return 1
    unlogged = _log("request.rejected", "%s rejected%s" % (rid, ": " + records.one_line(reason) if reason else ""), project_dir, {
        "request": rid, **({"reason": reason} if reason else {}), **({"answer": answer} if answer else {}),
        **({"words": words} if words else {}), **({"stopped": blocked} if begun else {})})
    sys.stdout.write("%s: rejected\n%s" % (rid, unlogged))
    _say_aside(rid, blocked, over, left)
    if reason:
        try:
            print("%s: what was said with it is the wish %s: %s" % (rid, wish.make(slug, reason, about=rid), _shown(reason)))
        except (wish.Refused, records.Busy, OSError) as e:  # the no stands
            print("%s: what was said with it stands in the request, but it did not become a wish: %s" % (rid, _shown(str(e))))
    try:
        experiment.abandon_with(project_dir, rid, answer)
    except (records.Busy, OSError) as e:
        print("%s: the plan of an experiment that was opened for it still waits: %s" % (rid, _shown(str(e))))
    return 0


def _not_a_draft(status):
    """Why a request with this status cannot be approved."""
    return "it is already approved" if status == "approved" else \
        "its status is %s and only a draft can be approved" % json.dumps(status)


def check(project_dir, rid=None, fingerprint=False):
    """With no id: the game's requests against the contract. With an id: can it be approved.

    No id: prints every problem check C25 reports (request_schema.contract_problems, the
    same list) and returns 1 when there is one. Each draft then gets a DRAFT line saying
    whether it is ready to approve; those never change the result. A clean run ends with
    `requests ok`.

    An id: that one request is tested the way `approve` will test it. Returns 1 with
    PROBLEM lines when it cannot be approved, 0 with `<id>: ready to approve` when it can.
    `fingerprint`: then one line more names the version that was read, for `approve --expect`.
    """
    if not _is_game(project_dir):
        return 1
    if rid is not None:
        found = _open(project_dir, rid)
        if found is None:
            return 1
        req = found[1]
        if req.get("status") != "draft":
            print("PROBLEM %s: cannot be approved: %s" % (rid, _not_a_draft(req.get("status"))))
            return 1
        lacks = agreed(req, _of_this_game(project_dir))[1]
        problems = approval_problems(project_dir, rid, req)[0] + ([not_held(lacks)] if lacks else [])
        for p in problems:
            print("PROBLEM %s: %s" % (rid, _shown(p)))
        if not problems:
            print("%s: ready to approve" % rid)
            if fingerprint:
                print("%s: fingerprint %s" % (rid, records.fingerprint(req)))
            more = added(project_dir, req)
            if more:
                print("%s: their words do not name: %s. The page tells them so beside the yes" % (rid, _shown(", ".join(more))))
        return 1 if problems else 0
    problems = request_schema.contract_problems(project_dir)[1]
    for p in problems:
        print("PROBLEM %s" % _shown(p))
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
    if not _is_game(project_dir):
        return 1
    requests, problems = request_schema.load_all(project_dir)
    for rid, req in sorted(requests.items()):
        row = [_shown(value) for value in (req.get("status", "?"), req.get("topic") or "-", req.get("ask", ""))]
        print("%s  %-10s %-12s %s" % (rid, *row))
    for p in problems:
        sys.stderr.write("PROBLEM %s\n" % _shown(p))
    if not requests and not problems:
        print("no requests yet")
    ticket.note_made_twice(project_dir, "request", "ask", {
        rid: requests[rid].get("ask") if rid in requests else None for rid in request_schema.request_ids(project_dir)})
    return 1 if problems else 0


def topics(project_dir):
    """Print the catalog topics for this game's engine, with the words that lead to each."""
    if not _is_game(project_dir):
        return 1
    facts, problems = _facts(project_dir)
    engine = facts.get("engine")
    if not catalog_schema._slug(engine):  # the catalog's own rule for a folder name
        _stop("cannot tell which engine this game uses: %s"
              % (problems[0] if engine is None else "game.json must state 'engine'"))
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
    if not _is_game(project_dir):
        return 1
    return project_facts.main([project_dir])


def main(argv=None):
    ap = argparse.ArgumentParser(description="Request tool (C25).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("facts", "topics", "list"):
        sub.add_parser(name).add_argument("--project-dir", required=True)
    c = sub.add_parser("check")
    c.add_argument("--project-dir", required=True)
    c.add_argument("request", nargs="?", help="test this one request the way approve will")
    c.add_argument("--fingerprint", action="store_true",
                   help="also name the version that was read, for approve --expect")
    n = sub.add_parser("new")
    n.add_argument("--project-dir", required=True)
    n.add_argument("--ask", required=True)
    n.add_argument("--part", default=None, help="the game map part this request works on, for example core-loop")
    n.add_argument("--waits-for", nargs="+", default=[], metavar="T-0004", help="tickets that have to be in the game before it is written out")
    for name in ("approve", "reject", "begin", "tickets", "refresh-facts"):
        p = sub.add_parser(name)
        p.add_argument("--project-dir", required=True)
        p.add_argument("request")
        if name in ("approve", "reject"):
            p.add_argument("--expect", metavar="FINGERPRINT", help="decide only when the record still says what was read")
        if name == "reject":
            own = p.add_mutually_exclusive_group()  # what they said in an answer stands there
            own.add_argument("--answer", metavar="Q-ID", help="the question on the dashboard in whose answer the person has given it up")
            own.add_argument("--reason", help="the person's own words: why not, or what they want instead")
    a = ap.parse_args(argv)
    if a.cmd == "facts":
        return facts(a.project_dir)
    if a.cmd == "topics":
        return topics(a.project_dir)
    if a.cmd == "new":
        rid = new_request(a.project_dir, a.ask, a.part, a.waits_for)
        if rid is None:
            return 1
        print(rid)
        return 0
    if a.cmd == "check":
        return check(a.project_dir, a.request, a.fingerprint)
    if a.cmd == "list":
        return list_requests(a.project_dir)
    change = {"approve": approve, "reject": reject, "begin": begin, "refresh-facts": refresh_facts, "tickets": make_tickets}[a.cmd]
    more = {"approve": [getattr(a, "expect", None)], "reject": [getattr(a, k, None) for k in ("expect", "answer", "reason")]}.get(a.cmd, [])
    try:
        with ticket.request_held(a.project_dir, a.request):
            return change(a.project_dir, a.request, *more)
    except records.Busy as e:
        said = str(e)
        if said.startswith("cannot lock"):
            said += ". Another program may have the file open: close it there and run this again"
        _stop("%s was not changed: %s" % (a.request, said))
        return 1
    except KeyboardInterrupt:
        _stop("%s: %s; `request.py check` says whether something is left to do" % (a.request, STOPPED))
        return 1


if __name__ == "__main__":
    sys.exit(main())
