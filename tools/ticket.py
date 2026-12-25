"""Create, move and list tickets inside a game repo.

Controls: C1 Ticket contract (enforced here), C25 Request contract (a ticket may only
link to an approved request), C27 Experiment contract (the ticket that applies an experiment's
winner names the experiment), C3 Spec change control (the builder role may not change a
request, so it may not link a ticket to one), C16 Event log (ticket.created/moved).
Principles: P1 Spec before code, P4 small steps, P5 evidence.

  python tools/ticket.py new  --project-dir <game> --title "..." [--spec-ref "spec.md#3.2"]
                            [--request-ref R-0001] [--kind code|sim-test|godot-test|playtest]
                            [--part core-loop]
  python tools/ticket.py move --project-dir <game> T-0001 <stage>
  python tools/ticket.py list [--project-dir <game>]

C1: a ticket cannot move to `ready` unless its "Acceptance criteria" and
"Out of scope" sections both contain real text (HTML comments and blank lines
do not count). A refusal exits 1 and emits control.blocked.

C25: `--request-ref` must look like R-0001 and name an approved request in the game's
requests/ directory. The new ticket id is then appended to that request's `tickets`
list. Anything else is refused before a ticket is written, and emits control.blocked.

C3: linking a ticket writes to the request's file, and hooks/protect_tests.py keeps the
builder role out of requests/. The same rule holds here, so running this tool is not a way
round the hook: with STUDIO_ROLE=builder, `--request-ref` is refused (control.blocked, C3)
before any file is touched.

A linked ticket and its request change together or not at all: the request is replaced in
one step, and if that fails the new ticket is removed and the tool stops with a message.
Commands that change one request take turns (`request_held`), so tickets linked to it at the
same moment all land on its list.

A ticket id on the command line names a file, so `move` accepts only an id of the form the
tool hands out (T-0001; see tools/records.py) and refuses anything else before touching a
file. `move` changes the `stage` line in the ticket's front matter and nothing else.

A title and a spec ref are written as one line: every run of whitespace, line breaks
included, becomes a single space, so neither can add a front-matter line. Braces in them
are kept as typed.

When `--request-ref` is given and the studio's templates/docs/ticket.md has no request_ref
line, the line is added to the new ticket's front matter, so a linked ticket always says
which request it came from.

`--kind` says how the ticket is verified: `code` (the default), `sim-test`, `godot-test` or
`playtest`. tools/request.py creates a request's tickets with their kind, acceptance
criteria and out of scope already written.

C27: a fifth kind, `tuning`, is the ticket that applies the winner of an experiment. Only
tools/experiment.py creates it, when the human decides (`new_ticket(..., kind="tuning",
experiment_ref="E-0001")`): the command line offers neither the kind nor the reference, and
`new_ticket` refuses the kind without an experiment. Its front matter has one more line,
`experiment_ref: E-0001`. Every other ticket has no such line: the template's line is left
out when there is no experiment.

C28: `--part` labels the ticket with one part of the game map (catalog/game-map.json), written
as a last front-matter line, `part: core-loop`. A ticket with no part has no such line. A
ticket made from a request (`--request-ref`) always carries that request's part and needs no
`--part`; a different one is refused. On the command line a part that is not on the map is
refused before a ticket is written.
"""
import argparse
import contextlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalog_schema  # noqa: E402
import factory_common as fc  # noqa: E402
import records  # noqa: E402
from records import section_text, split_front_matter  # noqa: E402,F401  (the parsers have one home)

STAGES = ("backlog", "ready", "building", "review", "qa", "done", "blocked")
FINISHED_STAGES = ("done",)  # work that is over: nothing moves such a ticket on its own
REQUIRED_SECTIONS = ("Acceptance criteria", "Out of scope")
KINDS = ("code", "sim-test", "godot-test", "playtest", "tuning")
EXPERIMENT_KIND = "tuning"  # applies an experiment's winner: never without an experiment_ref
CLI_KINDS = tuple(kind for kind in KINDS if kind != EXPERIMENT_KIND)  # what `new --kind` offers
_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}|\{(\w+)\}")
_FIELDS = ("id", "title", "stage", "spec_ref", "request_ref", "kind")  # front matter, in order
# The template's optional line, as it stands before any placeholder is filled in.
_EXPERIMENT_LINE = re.compile(r"^experiment_ref:[ \t]*(?:\{\{experiment_ref\}\}|\{experiment_ref\})[ \t]*\r?\n", re.M)
# The same for the game map label: a ticket with no part has no `part:` line.
_PART_LINE = re.compile(r"^part:[ \t]*(?:\{\{part\}\}|\{part\})[ \t]*\r?\n", re.M)

BUILTIN_TEMPLATE = """---
id: {id}
title: {title}
stage: {stage}
spec_ref: {spec_ref}
request_ref: {request_ref}
experiment_ref: {experiment_ref}
kind: {kind}
part: {part}
---

# {id}: {title}

## Acceptance criteria
<!-- Observable, testable statements. One per line, each a checkbox. -->

## Out of scope
<!-- What this ticket must NOT do. -->

## Evidence
<!-- Filled in at handoff: check output, test names, replay hashes. -->
"""


def game_info(project_dir):
    try:
        game = json.loads((Path(project_dir) / "game.json").read_text(encoding="utf-8-sig"))  # as C7 reads it
    except (OSError, ValueError, RecursionError):
        return {}
    return game if isinstance(game, dict) else {}


def slug_of(project_dir):
    """The game's slug for the event log. Never raises on a malformed game.json."""
    slug = game_info(project_dir).get("slug")
    if isinstance(slug, str) and slug:
        return slug
    try:
        return fc.project_slug(project_dir)
    except (AttributeError, TypeError):  # game.json holds something that is not an object
        return "studio"


def refuse_builder(project_dir, what, data=None):
    """C3 for the tools that write under requests/.

    Returns None when the current role may go on. For the builder it emits control.blocked
    and returns the message to show; `what` names the command that was tried. When
    STUDIO_ROLE names no role (and so is held to the builder's rules) the message says so
    and lists the roles there are (factory_common.role_note).
    """
    if fc.current_role() != "builder":
        return None
    msg = ("C3 spec change control (P1): role 'builder' may not edit requests/ (%s). Escalate to "
           "tech-lead or the human; do not change the request." % what)
    fc.emit("control.blocked", msg, project=slug_of(project_dir), actor="builder", control="C3",
            status="blocked", data=dict(data or {}, command=what))
    return "BLOCKED [C3] %s%s" % (msg, fc.role_note())


def fill_section(text, name, lines):
    """Insert lines under '## name', after its guidance comment if it has one.

    When the text has no such heading, the heading and the lines are added at the end.
    """
    block = "\n".join(lines) + "\n"
    pattern = r"(^##[ \t]+%s[ \t]*\r?\n(?:<!--.*?-->[ \t]*\r?\n)?)" % re.escape(name)
    out, n = re.subn(pattern, lambda m: m.group(1) + block, text, count=1, flags=re.M | re.S)
    if n:
        return out
    return "%s\n## %s\n%s" % (text if text.endswith("\n") else text + "\n", name, block)


def next_id(tickets_dir):
    nums = [int(m.group(1)) for p in tickets_dir.glob("T-*.md")
            for m in [re.match(r"T-(\d+)\.md$", p.name)] if m]
    return "T-%04d" % (max(nums, default=0) + 1)


@contextlib.contextmanager
def request_held(project_dir, rid):
    """Hold a request's lock while a command reads the request, changes it and writes it.

    Two commands on one request then take turns, and the second sees what the first did: the
    ticket it put on the list, or the yes or no it recorded. Raises records.Busy when the lock
    cannot be had. Nothing is locked for the builder, who may not change a request, or when
    there is no such request: the command itself then says so, and no file is touched.
    """
    path = Path(project_dir) / "requests" / ("%s.json" % rid)
    if fc.current_role() == "builder" or not records.is_request_id(rid) or not path.is_file():
        yield
    else:
        with records.locked(path):
            yield


def _approved_request(project_dir, request_ref):
    """Return (path, request) for an approved request, or refuse under C25.

    A refusal emits control.blocked and exits with the message, before anything is written.
    """
    def refuse(why):
        msg = "C25 request contract (P1): %s" % why
        slug = slug_of(project_dir)
        fc.emit("control.blocked", msg, project=slug, actor=fc.current_role(), control="C25",
                status="blocked", data={"request_ref": request_ref})
        raise SystemExit("BLOCKED [C25] %s" % msg)

    if not records.is_request_id(request_ref):
        refuse("%r is not a request id. Use the form R-0001." % (request_ref,))
    path = Path(project_dir) / "requests" / (request_ref + ".json")
    req = records.read_json(path)[0]
    if not isinstance(req, dict) or req.get("status") != "approved":
        refuse("%s is not an approved request. Approve it with tools/request.py first." % request_ref)
    if req.get("id") != request_ref:
        refuse("%s holds request id %r, not %s." % (path.name, req.get("id"), request_ref))
    if not isinstance(req.get("tickets", []), list):
        refuse("the tickets field of %s is not a list." % request_ref)
    return path, req


def _request_part(request_ref, req, part):
    """The part a ticket made from this request carries: the request's own, or "" when it has none.

    `part` is what the caller asked for. A ticket never carries a different part from its
    request, so anything but "" or the request's own part stops here, before a file is written.
    """
    theirs = req.get("part")
    if theirs is not None and not catalog_schema._slug(theirs):
        raise SystemExit("The ticket was not created: the part of %s is %r, which is not a part id. "
                         "Fix the request first." % (request_ref, theirs))
    theirs = theirs or ""
    if part not in ("", theirs):
        raise SystemExit("The ticket was not created: %s %s, and a ticket made from a request carries that "
                         "request's part. Leave --part out."
                         % (request_ref, "is labelled part %s" % theirs if theirs else "has no part"))
    return theirs


def new_ticket(project_dir, title, spec_ref="", request_ref="", kind="code", acceptance=None,
               out_of_scope=None, experiment_ref="", part=""):
    """Write a new backlog ticket and return its id.

    acceptance and out_of_scope are lists of lines for those two sections; a ticket given
    both already meets C1. title and spec_ref are written as one line each, and braces in
    them are never treated as placeholders. experiment_ref, an id like E-0001, is written as
    its own front-matter line; without one the ticket has no such line. part, a game map
    part id like core-loop, is written as the last front-matter line, and likewise left out
    when there is none; a ticket made from a request takes the request's part. Only the form
    of the part is checked here, never the map.
    """
    project_dir = Path(project_dir)
    title, spec_ref = records.one_line(title), records.one_line(spec_ref)
    if request_ref:
        refused = refuse_builder(project_dir, "ticket.py new --request-ref %s" % (request_ref,),
                                 {"request_ref": request_ref})
        if refused:
            raise SystemExit(refused)
    if kind not in KINDS:
        raise SystemExit("%r is not a ticket kind. Use one of: %s" % (kind, ", ".join(KINDS)))
    if experiment_ref != "" and not records.is_experiment_id(experiment_ref):
        raise SystemExit("%r is not an experiment id. Use the form E-0001." % (experiment_ref,))
    if kind == EXPERIMENT_KIND and not experiment_ref:
        raise SystemExit("A tuning ticket applies the winner of an experiment, so it needs an experiment_ref; "
                         "`experiment.py decide` creates it.")
    if part != "" and not catalog_schema._slug(part):
        # The wording of map_schema._NOT_AN_ID; that module imports this one, so it is written out.
        raise SystemExit("The ticket was not created: %r is not a part id; a part id looks like core-loop."
                         % (part,))
    linked = _approved_request(project_dir, request_ref) if request_ref else None
    if linked:
        part = _request_part(request_ref, linked[1], part)
    tdir = project_dir / "tickets"
    template = fc.studio_root() / "templates" / "docs" / "ticket.md"
    try:
        blank = template.read_text(encoding="utf-8")
    except OSError:
        blank = BUILTIN_TEMPLATE
    for _ in range(20):  # another command may take the id between choosing it and writing it
        text, tid = blank, next_id(tdir)
        tpath = tdir / (tid + ".md")
        values = {"id": tid, "title": title, "stage": "backlog", "spec_ref": spec_ref,
                  "request_ref": request_ref, "kind": kind, "experiment_ref": experiment_ref,
                  "part": part}
        if not experiment_ref:
            # Before anything is filled in, so no title or spec ref can be taken for the line.
            text = _EXPERIMENT_LINE.sub("", text, count=1)
        if not part:
            text = _PART_LINE.sub("", text, count=1)
        # One pass over the template: what a placeholder becomes is never read again, so a
        # brace in the title or the spec ref stays a brace.
        text = _PLACEHOLDER.sub(lambda m: values.get(m.group(1) or m.group(2), m.group(0)), text)
        if acceptance:
            text = fill_section(text, "Acceptance criteria", acceptance)
        if out_of_scope:
            text = fill_section(text, "Out of scope", out_of_scope)
        if request_ref and records.request_refs(text) != [request_ref]:
            # The studio's template has no usable request_ref line. A linked ticket without
            # one fails C25, so the line is put there rather than left to the template.
            fixed = records.set_front_matter(text, "request_ref", request_ref)
            if fixed is None:  # no front matter at all: give the ticket one
                fixed = "---\n%s---\n\n%s" % ("".join("%s: %s\n" % (k, values[k]) for k in _FIELDS), text)
            text = fixed
        if experiment_ref and split_front_matter(text)[0].get("experiment_ref") != experiment_ref:
            # The same for a template without an experiment_ref line: C27 reads the link there.
            fixed = records.set_front_matter(text, "experiment_ref", experiment_ref)
            if fixed is None:
                fixed = "---\n%s---\n\n%s" % ("".join(
                    "%s: %s\n" % (k, values[k]) for k in _FIELDS + ("experiment_ref",)), text)
            text = fixed
        if part and split_front_matter(text)[0].get("part") != part:
            # The same for a template without a part line: C28 and the game map read the label there.
            fixed = records.set_front_matter(text, "part", part)
            if fixed is None:
                fixed = "---\n%s---\n\n%s" % ("".join("%s: %s\n" % (k, values[k]) for k in _FIELDS + ("part",)), text)
            text = fixed
        try:
            tdir.mkdir(parents=True, exist_ok=True)
            records.write_new(tpath, text.encode("utf-8"))
            break
        except (OSError, ValueError) as e:  # ValueError: half a character in the title, which no file can hold
            if not (isinstance(e, FileExistsError) and tdir.is_dir()):
                raise SystemExit("STOP the ticket was not created: cannot write in %s: %s" % (tdir, e))
    else:
        raise SystemExit("STOP the ticket was not created: could not find a free ticket id in %s" % tdir)
    if linked:
        path, req = linked
        req["tickets"] = req.get("tickets", []) + [tid]
        try:
            records.write_atomic(path, records.request_bytes(req))
        except (OSError, ValueError, RecursionError) as e:
            why = "cannot write %s: %s" % (path.name, getattr(e, "strerror", None) or e)
            try:  # the ticket and the link go together: without the link there is no ticket
                tpath.unlink()
            except OSError as left:
                raise SystemExit("STOP %s was not linked: %s. tickets/%s could not be removed (%s); delete it "
                                 "by hand." % (tid, why, tpath.name, left))
            raise SystemExit("STOP %s was not created: %s. Nothing was changed." % (tid, why))
    slug = slug_of(project_dir)
    data = {"title": title, "spec_ref": spec_ref, "request_ref": request_ref, "kind": kind}
    if experiment_ref:
        data["experiment_ref"] = experiment_ref
    if part:
        data["part"] = part
    fc.emit("ticket.created", "%s: %s" % (tid, title), project=slug, actor=fc.current_role(),
            ticket=tid, data=data)
    return tid


def c1_problems(body):
    return [s for s in REQUIRED_SECTIONS if not section_text(body, s)]


def move_ticket(project_dir, tid, stage, reason=None):
    """Return 0 on success, 1 on refusal/error. A refusal changes nothing.

    reason, when given, is recorded in the ticket.moved event: tools/request.py gives one
    when it blocks the tickets of a superseded request.
    """
    if not records.is_ticket_id(tid):  # the id names a file: nothing else may reach the file system
        sys.stderr.write("%r is not a ticket id. Use the form T-0001.\n" % (tid,))
        return 1
    if stage not in STAGES:
        sys.stderr.write("Unknown stage '%s'. Use one of: %s\n" % (stage, ", ".join(STAGES)))
        return 1
    path = Path(project_dir) / "tickets" / (tid + ".md")
    if not path.is_file():
        sys.stderr.write("No such ticket: %s\n" % path)
        return 1
    try:
        text = records.read_text(path, errors="strict")
    except (OSError, UnicodeDecodeError) as e:
        sys.stderr.write("%s cannot be read, so it was not moved: %s\n" % (tid, e))
        return 1
    new_text = records.set_front_matter(text, "stage", stage)
    if new_text is None:
        sys.stderr.write("%s has no front matter, so its stage cannot be set. Its first line must be ---, "
                         "with a closing --- line after the fields.\n" % tid)
        return 1
    meta, body = split_front_matter(text)
    old = meta.get("stage", "backlog")
    slug = slug_of(project_dir)
    if stage == "ready":
        missing = c1_problems(body)
        if missing:
            msg = ("C1 ticket contract (P1): %s cannot move to ready; empty section(s): %s. "
                   "Write them first." % (tid, ", ".join(missing)))
            fc.emit("control.blocked", msg, project=slug, actor=fc.current_role(), ticket=tid,
                    control="C1", status="blocked", data={"missing": missing, "to": stage})
            sys.stderr.write("BLOCKED [C1] %s\n" % msg)
            return 1
    try:
        records.write_atomic(path, new_text.encode("utf-8"), own_temp=True)
    except OSError as e:
        sys.stderr.write("%s was not moved: cannot write %s: %s\n" % (tid, path, e))
        return 1
    title = meta.get("title", "")
    data = {"title": title, "from": old, "to": stage}
    if reason:
        data["reason"] = reason
    fc.emit("ticket.moved", "%s: %s -> %s" % (tid, old, stage), project=slug,
            actor=fc.current_role(), ticket=tid, data=data)
    print("%s: %s -> %s" % (tid, old, stage))
    return 0


def list_tickets(project_dir):
    tdir = Path(project_dir) / "tickets"
    for p in sorted(tdir.glob("T-*.md")):
        meta, _ = split_front_matter(records.read_text(p))
        print("%s  %-9s %s" % (meta.get("id", p.stem), meta.get("stage", "?"), meta.get("title", "")))


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # a console that cannot show a character must not raise
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError, OSError):
            pass
    ap = argparse.ArgumentParser(description="Ticket tool (C1).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new")
    n.add_argument("--project-dir", required=True)
    n.add_argument("--title", required=True)
    n.add_argument("--spec-ref", default="")
    n.add_argument("--request-ref", default="")
    n.add_argument("--kind", default="code", choices=CLI_KINDS)
    n.add_argument("--part", default="", help="the game map part this ticket works on, for example core-loop")
    m = sub.add_parser("move")
    m.add_argument("--project-dir", required=True)
    m.add_argument("ticket")
    m.add_argument("stage")
    ls = sub.add_parser("list")
    ls.add_argument("--project-dir", default=".")
    a = ap.parse_args(argv)
    if a.cmd == "new":
        if a.part:
            import map_schema  # here, not at the top: map_schema imports this module
            problem = map_schema.label_problem(a.part)
            if problem:
                raise SystemExit("The ticket was not created: %s." % problem)
        try:
            with request_held(a.project_dir, a.request_ref):
                print(new_ticket(a.project_dir, a.title, a.spec_ref, a.request_ref, kind=a.kind, part=a.part))
        except records.Busy as e:
            raise SystemExit("STOP the ticket was not created: %s" % e)
        return 0
    if a.cmd == "move":
        return move_ticket(a.project_dir, a.ticket, a.stage)
    list_tickets(a.project_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
