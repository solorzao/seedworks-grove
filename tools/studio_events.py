#!/usr/bin/env python3
"""Studio event log: emit, read and derive board state.

Implements control C16 (event log) and principle P5 (Everything leaves evidence).

Append-only JSONL files under the studio root:

  log/events.jsonl      what was decided and done: games, tickets, gates, requests, experiments,
                        bugs, a ticket's budget that was used up. Kept in git, because in the
                        cloud the machine is thrown away.
  .studio/kept.jsonl    every line of the first that was written on this machine, once more. Git
                        does not know it, and git can take a line out of the first that is not
                        committed: `git stash`, `git checkout -- .`, `git reset --hard`. Such a
                        line is still read here, and it goes back into the first with the next
                        event. Whoever wants a line gone has to take it out of both.
  .studio/trace.jsonl   what can be measured again: tool calls, checks, blocks, who is at work
                        (TRACE_TYPES). Not kept.

STUDIO_EVENTS and STUDIO_TRACE name other files; STUDIO_EVENTS alone is one file for
everything. Only the studio's own log/events.jsonl has the second copy. Studio root: env
STUDIO_ROOT, else walk up from cwd to a directory containing studio.json, else the studio this
file belongs to. A second working folder of Claude Code's (.claude/worktrees/<name>) has a log
of its own, which git brings home with its branch, and uses the .studio/ of the studio it
belongs to.

Whoever reads the log gets the files as one, in the order of time and not of the lines: two
machines may have written to the kept file at the same time, and git puts the lines of one
behind those of the other (.gitattributes: merge=union). It may also write a line a second
time, when a branch goes on after its pull request was squashed: what stands in the kept log
twice, byte for byte, happened once. A new event gets a time that is later than that of every
line there is, also when a clock went wrong. So the order is that of what happened.

Each event is written as ONE os.write() on an append-only file descriptor so
that several processes can append concurrently without losing or interleaving
lines: O_APPEND on POSIX, a FILE_APPEND_DATA handle on Windows (see _open_append
in factory_common.py, where the files are written and read; plain O_APPEND is not
atomic there).

CLI:
  python tools/studio_events.py emit --type T --summary S [--project --actor
        --ticket --control --status --set KEY=VALUE ... --data JSON]
  python tools/studio_events.py state
  python tools/studio_events.py fault "<one sentence for the person: what is put aside>" --why "<what went wrong, and where>"
        [--about "<slug> T-0001" ...]

`fault` is for what is wrong in the studio itself, in its programs, limits or settings, and stops a piece of a game. Nobody is asked
about it: the page shows the sentence, calmly, and the piece waits (`--about`) until the studio is newer than the line (`faults`).

--set gate=concept puts one text into the event's data, and may stand there several times. It
does what --data '{"gate": "concept"}' does and needs no quotes: Windows PowerShell 5.1 takes
the double quotes out of an argument.

When STUDIO_ROLE says who is asking, or the `--as` that a hook puts into an agent's command,
that is the actor, whatever --actor says: an agent cannot write in another's name. And only the
person decides at a gate (C19): `emit --type gate.decided` is refused when an agent asks, and
where nobody can tell an agent from the person. What qa and the reviewer say of a ticket is a `note`, and from
the second look on it says which of its points keep somebody from playing (tools/worktree.py `wrong_verdict`). A no of qa's about an older save than the
one that is handed over is not written down. A question to the person, their answer and their
wishes stand nowhere but in this log, so only tools/question.py and tools/wish.py write them, and tools/running.py whether
the studio waits for their yes to a plan.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common  # noqa: E402  it writes and reads the files, and takes `--as` out of the arguments

ROLES = ["designer", "tech-lead", "builder", "qa", "producer", "reviewer"]
GATES = ["concept", "slice", "milestone", "release"]
STAGES = ["backlog", "ready", "building", "review", "qa", "done", "blocked"]
DECISIONS = {"approve": "approved", "reject": "rejected", "kill": "killed"}
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")  # what a route of the dashboard accepts as a game
TRACE_TYPES = factory_common.TRACE_TYPES  # the events that go to the trace


def find_root():
    """The studio's folder: as STUDIO_ROOT has it, else as factory_common.studio_root finds it."""
    env = os.environ.get("STUDIO_ROOT")
    return Path(env) if env else factory_common.studio_root()


def log_path():
    env = os.environ.get("STUDIO_EVENTS")
    if env:
        return Path(env)
    return find_root() / "log" / "events.jsonl"


def trace_path():
    env = os.environ.get("STUDIO_TRACE") or os.environ.get("STUDIO_EVENTS")
    if env:
        return Path(env)
    return factory_common._dot_studio(find_root()) / "trace.jsonl"


in_order = factory_common.in_order
read_log = factory_common.read_log


def emit(type, summary, *, project="studio", actor="system", ticket=None,
         control=None, status="info", data=None):
    """Append one event and return it as it stands in the log. Raises OSError when it cannot be written."""
    return factory_common.write_event({
        "ts": None,
        "project": project,
        "actor": actor,
        "type": type,
        "ticket": ticket,
        "control": control,
        "status": status,
        "summary": summary,
        "data": data if data is not None else {},
    })


def _version():
    """The print of this studio's programs and of its news. Another one belongs to a newer studio, also when it came without the page's button."""
    home, said = factory_common.TOOLS_DIR.parent, hashlib.sha256()
    for file in sorted([home / "NEWS.md", *home.glob("tools/*.*"), *home.glob("hooks/*.py")], key=lambda one: (one.parent.name, one.name)):
        try:
            said.update(file.read_bytes())
        except OSError:  # a folder, or gone at this moment
            pass
    return said.hexdigest()[:12]


def faults(events):
    """(what is put aside because of the studio itself, the same of which a newer studio has come since), each a list of {"ts", "text", "about"}."""
    found, now = [], None  # the page asks every few seconds, and mostly there is no fault
    for e in events:
        if e.get("type") == "studio.updated":
            found = [dict(one, over=True) for one in found]
        elif e.get("type") == "studio.fault" and _text(_data(e).get("aside")):
            about, now = _data(e).get("about"), now or _version()
            found.append({"ts": _text(e.get("ts")) or "", "text": _data(e)["aside"], "over": _data(e).get("studio") != now,
                          "about": [one for one in about if isinstance(one, str)] if isinstance(about, list) else []})
    still, over = ([{k: one[k] for k in ("ts", "text", "about")} for one in found if one["over"] == is_over] for is_over in (False, True))
    return still, over


def fault(aside, why, about=()):
    """Write down what is put aside because something is wrong in the studio itself. Returns why not, or None."""
    from question import Refused, _home, innards  # here: it imports this file
    aside, why = " ".join(aside.split()), why.strip()
    role = factory_common.current_role()
    if role != "human":
        return "only the conversation writes a fault down, and here the role %r asks. Say it in your answer" % role
    if not aside or len(aside) > 300 or not why:
        return "it needs one sentence for the person, of at most 300 characters, and --why"
    named = innards(aside) or next(iter(re.findall(r"\b[TREQW]-[0-9a-f]{4,6}\b", aside)), "")
    if named:
        return "the person reads the sentence, and %s is nothing to them. Say there what of their game waits, and the rest in --why" % named
    wrong = [one for one in about if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63} [A-Za-z0-9-]{1,60}", one)]
    if wrong:
        return "--about is a game and what waits in it, such as \"frog T-0001\", and not %r" % wrong[0]
    games = {one.partition(" ")[0] for one in about}
    for game in sorted(games):
        try:
            _home(game)
        except Refused as e:
            return str(e)
    if any((one["text"], one["about"]) == (aside, list(about)) for one in faults(read_events())[0]):
        return "this stands there already. Go on with something else"
    emit("studio.fault", aside, project=games.pop() if len(games) == 1 else "studio", status="blocked",
         data={"aside": aside, "why": why, "about": list(about), "studio": _version()})
    return None


def read_events(path=None):
    return read_log(path)[0]


def _data(e):
    d = e.get("data")
    return d if isinstance(d, dict) else {}


def _text(value):
    return value if isinstance(value, str) and value else None


def _tickets_as_filed(slug, tickets):
    """Put into a game's tickets what their files say, for a game that studio.json lists.

    A file is renamed, merged, put back or taken away without an event. Two computers that both made a T-0002 leave a log
    with one ticket of that name, and the file of the second has another number by now. A ticket without a file is none.
    """
    import records  # here: a fault in that file must not stop an event from being written
    from ticket import given_up
    listed = factory_common.load_studio_json().get("projects")
    folder = next((p["path"] for p in (listed if isinstance(listed, list) else ())
                   if isinstance(p, dict) and p.get("slug") == slug and isinstance(p.get("path"), str)), None)
    home = find_root() / folder / "tickets" if folder else None
    if home is None or not home.is_dir():
        return
    for gone in [tid for tid in tickets if not (records.is_ticket_id(tid) and (home / (tid + ".md")).exists())]:
        del tickets[gone]
    for path in sorted(home.glob("T-*.md")):
        if not records.is_ticket_id(path.stem):
            continue
        try:
            said = records.split_front_matter(records.read_text(path))[0]
        except OSError:
            continue
        ticket = tickets.setdefault(path.stem, {"title": "", "stage": "backlog", "actor": None, "updated": None})
        ticket["title"] = said.get("title") or ticket["title"]
        ticket["stage"] = said.get("stage") or ticket["stage"]
        if given_up(said):  # else it would look like one that waits for the person's answer
            ticket["given_up"] = True


def state(events):
    """The board that the events give.

    A ticket's title and stage are those of its file, where there is one. An agent's role is idle when all agents of that
    role have stopped. "incomplete" names the games of which this computer has not seen everything (_not_known_here).
    """
    projects = {}
    waiting = {}  # (project, gate) -> entry
    agents = {}  # role -> entry, as it stopped last
    working = {}  # agent_id, or the role when there is none -> (role, entry), for who has not stopped yet
    metrics = {"tickets_done": 0, "checks_pass": 0, "checks_fail": 0,
               "controls_blocked": 0, "bugs_reported": 0, "bugs_fixed": 0}

    def proj(slug):
        if slug not in projects:
            projects[slug] = {
                "tickets": {},
                "gates": {g: "none" for g in GATES},
                "checks": {},
                "open_bugs": 0,
                "last_event": None,
            }
        return projects[slug]

    for e in events:
        t = e.get("type")
        slug = e.get("project") or "studio"
        ts = e.get("ts")
        actor = e.get("actor")
        d = _data(e)
        # "studio" pseudo-project only gets a board entry if it is a real one
        # (i.e. has anything beyond agent/info noise); keep it simple: skip it
        # for project views, but still count metrics and agents.
        is_project = slug != "studio"
        if t == "project.created" and is_project:  # made again under a name that was in use: nothing of the old game counts
            projects.pop(slug, None)
            for key in [k for k in waiting if k[0] == slug]:
                del waiting[key]
            agents = {role: agent for role, agent in agents.items() if agent["project"] != slug}
            working = {who: agent for who, agent in working.items() if agent[1]["project"] != slug}
        p = proj(slug) if is_project else None
        if p is not None:
            p["last_event"] = ts

        if t == "ticket.created" and p is not None and e.get("ticket"):
            p["tickets"][e["ticket"]] = {
                "title": d.get("title") or e.get("summary") or "",
                "stage": "backlog", "actor": actor, "updated": ts}
        elif t == "ticket.moved" and p is not None and e.get("ticket"):
            tk = p["tickets"].setdefault(e["ticket"], {"title": d.get("title") or e.get("summary") or ""})
            tk["stage"] = d.get("to") or tk.get("stage", "backlog")
            tk["actor"] = actor
            tk["updated"] = ts
        elif t in ("request.tickets_failed", "experiment.ticket_failed") and p is not None:  # written, and taken back at once
            for tid in d["removed"] if isinstance(d.get("removed"), list) else ():
                p["tickets"].pop(tid if isinstance(tid, str) else None, None)
        elif t == "gate.requested" and p is not None:
            g = d.get("gate")
            if g in GATES:
                p["gates"][g] = "waiting"
                waiting[(slug, g)] = {"project": slug, "gate": g, "ts": ts,
                                      "summary": e.get("summary", "")}
        elif t == "gate.decided" and p is not None and actor == "human":  # nobody else decides (C19)
            g = d.get("gate")
            if g in GATES and d.get("decision") in DECISIONS:
                p["gates"][g] = DECISIONS[d["decision"]]
                waiting.pop((slug, g), None)
        elif t == "check.run":
            c = e.get("control")
            if p is not None and c:
                p["checks"][c] = {"status": e.get("status"), "ts": ts,
                                  "summary": e.get("summary", "")}
            if e.get("status") == "pass":
                metrics["checks_pass"] += 1
            elif e.get("status") == "fail":
                metrics["checks_fail"] += 1
        elif t == "control.blocked":
            metrics["controls_blocked"] += 1
        elif t == "bug.reported":
            metrics["bugs_reported"] += 1
            if p is not None:
                p["open_bugs"] += 1
        elif t == "bug.fixed":
            metrics["bugs_fixed"] += 1
            if p is not None:
                p["open_bugs"] = max(0, p["open_bugs"] - 1)
        elif t in ("agent.started", "agent.stopped") and actor:
            said = {
                "project": slug, "ticket": e.get("ticket"),
                "status": "working" if t == "agent.started" else "idle",
                "summary": e.get("summary", ""), "ts": ts}
            who = _text(d.get("agent_id")) or actor
            begun_as = working.pop(who, (actor, None))[0]
            if t == "agent.started":
                working[who] = (actor, said)
            else:  # one that is none of the studio's may have become the builder meanwhile
                agents.update({begun_as: said, actor: said})

    agents.update(working.values())
    for slug, p in projects.items():
        if p["tickets"]:
            _tickets_as_filed(slug, p["tickets"])
    metrics["tickets_done"] = sum(
        1 for p in projects.values() for tk in p["tickets"].values()
        if tk.get("stage") == "done")
    waiting_list = sorted(waiting.values(), key=lambda w: w["ts"] or "")
    return {
        "projects": projects,
        "waiting_on_human": waiting_list,
        "agents": agents,
        "metrics": metrics,
        "recent": list(reversed(events[-50:])),
    }


def _cli(argv=None):
    ap = argparse.ArgumentParser(description="Studio event log (C16)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    em = sub.add_parser("emit")
    em.add_argument("--type", required=True)
    em.add_argument("--summary", required=True)
    em.add_argument("--project", default="studio")
    em.add_argument("--actor", default="system")
    em.add_argument("--ticket")
    em.add_argument("--control")
    em.add_argument("--status", default="info")
    em.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="one text of the event's data: --set gate=concept")
    em.add_argument("--data", default=None, help="JSON object")
    sub.add_parser("state")
    fa = sub.add_parser("fault")
    fa.add_argument("aside")
    fa.add_argument("--why", required=True)
    fa.add_argument("--about", action="append", default=[])
    args = ap.parse_args(argv)
    if args.cmd == "fault":
        try:
            wrong = fault(args.aside, args.why, args.about)
        except OSError as e:
            wrong = "%s could not be written: %s" % (log_path(), e.strerror or e)
        print("STOP nothing was written down: " + wrong if wrong else "Written down. The page shows it, and nobody has to answer. Go on with something else.",
              file=sys.stderr if wrong else sys.stdout)
        return 1 if wrong else 0
    if args.cmd == "emit":
        if args.type == "project.created":
            print("Only tools/new_game.py writes it. With it a game begins anew: nothing that was approved, asked for or "
                  "checked under the name %r before it counts any more. If the log lacks the line of a game, it can only be "
                  "put in by hand, with a time (ts) before that of the game's other lines, in %s"
                  % (args.project, log_path()), file=sys.stderr)
            return 2
        writes = {"question": "question", "wish": "wish", "plans": "running", "wishes": "running", "awake": "running", "story": "story",
                  "model": "versions", "style": "styles", "photos": "running", "numbers": "running", "calls": "running", "quiet": "running",
                  "pulse": "pulse" if args.type == "pulse.measured" else "weight"}.get(args.type.partition(".")[0])
        if writes and "." in args.type:  # they are records here, and no notes: one that was made up would count
            print("Only tools/%s.py writes %s, and `emit` never does" % (writes, args.type), file=sys.stderr)
            return 2
        if args.type == "studio.fault":
            print("Write it with: python tools/studio_events.py fault \"...\" --why \"...\"", file=sys.stderr)
            return 2
        if args.type == "ticket.verified":  # a landing goes by it, and leaves out the checks that it names
            print("Only `python tools/worktree.py verify` writes it, when the checks have passed", file=sys.stderr)
            return 2
        if args.type == "ticket.more_steps":  # the guard of the limit goes by it (C14)
            print("Only `python tools/ticket.py more-steps` writes it, when the person has said so", file=sys.stderr)
            return 2
        no_game = args.project in ("", "studio")
        if (args.type == "gate.requested" and (no_game or not SLUG_RE.match(args.project))
                or args.type == "gate.decided" and no_game):
            print("a gate needs --project <slug>, the game's slug in studio.json. %r is not one, so %s"
                  % (args.project, "nobody could decide this gate on the dashboard" if args.type == "gate.requested"
                     else "this would decide no gate"), file=sys.stderr)
            return 2
        data = None
        if args.data:
            try:
                data = json.loads(args.data)
            except ValueError as ex:
                print("invalid --data JSON: %s" % ex, file=sys.stderr)
                return 2
            if not isinstance(data, dict):
                print("--data must be a JSON object", file=sys.stderr)
                return 2
        for one in args.set:
            key, sign, value = one.partition("=")
            if not sign or not key.strip():
                print("--set takes a name and a value, as in --set gate=concept, and not %r" % one, file=sys.stderr)
                return 2
            data = dict(data or {}, **{key.strip(): value})
        said = data or {}
        if args.type in ("gate.requested", "gate.decided") and said.get("gate") not in GATES:
            print("--set gate=<gate> must name the gate, one of: %s. Nothing would read this event" % ", ".join(GATES), file=sys.stderr)
            return 2
        if args.type == "gate.decided" and said.get("decision") not in list(DECISIONS):
            print("--set decision=<decision> must name the decision, one of: %s. Without it the gate would go on waiting" % ", ".join(DECISIONS),
                  file=sys.stderr)
            return 2
        role, actor, ticket = factory_common.current_role(), args.actor, args.ticket
        if args.type == "gate.decided":
            refused = factory_common.not_the_person("The decision at the gate %s of %s" % (said["gate"], args.project))
            if refused:
                factory_common.emit("control.blocked", "C19 human gates (P6): " + refused, project=args.project, actor=role,
                                    control="C19", status="blocked",
                                    data={"gate": said["gate"], "decision": said["decision"]})
                print("BLOCKED [C19] C19 human gates (P6): %s" % refused, file=sys.stderr)
                return 1
            actor = "human"
        elif role != "human":
            actor = role
        if ticket is None and not args.type.startswith("gate."):  # the hook names it behind `--as`, or the session has one
            ticket = factory_common._as_ticket(os.environ.get("STUDIO_TICKET"))
        if args.type == "note" and ticket and actor in ("qa", "reviewer"):
            import worktree  # here: it imports this file
            wrong = worktree.wrong_verdict(args.project, ticket, actor, args.summary, said)
            if wrong:
                print("STOP this was not written down: " + wrong, file=sys.stderr)
                return 1
        try:
            ev = emit(args.type, args.summary, project=args.project, actor=actor, ticket=ticket, control=args.control,
                      status=args.status, data=data)
        except OSError as e:
            print("STOP this was not recorded: %s could not be written: %s" % (
                trace_path() if args.type in TRACE_TYPES else log_path(), e.strerror or e), file=sys.stderr)
            return 1
        print(json.dumps(ev, ensure_ascii=False))
    else:
        print(json.dumps(state(read_events()), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
