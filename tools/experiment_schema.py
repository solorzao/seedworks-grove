"""The required shape of an experiment record: <game>/experiments/E-0001.json.

Controls: C27 (experiment contract: enforced by checks.py and tools/experiment.py).
Principles: P1 (a written contract before anything runs), P3 (machine-checked, not trusted),
P6 (humans judge what machines can't: the human approves the plan and picks the winner).

An experiment answers "which values are right?". Its record holds the question, the game's
values when it was opened (`baseline`), up to six variants that each change some of them,
what stays fixed for every run (seeds and game steps), what is measured, the results table,
the shortlist that is played, the decision, and the ticket that applies a winner.

A draft may still have no variants and no measures; `ready_problems` says what is missing
before it can be approved. From `approved` on a record must have both.

An abandoned record is history. It is judged only for what is needed to read it (its id, its
status, its question, and that it holds no decision, no ticket and nothing applied): its plan
may be faulty, which is often why it was abandoned, and a fault nobody may repair must not
stand in the way of anything. A decided experiment that was abandoned before it was applied
keeps what was decided as `abandoned_decision`: {choice, reason, ticket}.

A run in which the second counter of a ratio stayed 0 has no ratio: a rally that never ended has no
hits per point. It is no part of that average, and the row of the results says how many such runs there
were, by measure, in `left_out`. The names that the game no longer had when a pick was applied once more
stand in `applied.dropped`; `applied.values` then holds the rest.

`contract_problems` is everything check C27 holds a game to: each record, the digests that
pin an approved plan and its results table, the request a record answers, the tickets that
apply a winner and what they say, the game's tuning file against the experiment that was
applied last, and the sample tape against the tuning file.

`plan_digest` and `rows_digest` are those pins. tools/experiment.py writes them (`approved_plan`
at approve; `results.plan` and `results.digest` at run) and `contract_problems` holds a record
to them, so a plan or a table edited by hand afterwards fails the check. They catch an
accidental or careless edit. They are not a signature: anyone who can edit the record can
work the digests out again and write them in.

Experiment records are written by a person or an agent, so nothing here raises on a wrong
shape: the validators return problems and the loaders return a safe value.

Python stdlib only.
"""
import hashlib
import json
import math
import re
from pathlib import Path

import records
import request_schema
from ticket import STAGES, _as_typed  # the stages a ticket may be in, and how a path is typed: tools/ticket.py

STATUSES = ("draft", "approved", "ran", "decided", "abandoned")
KINDS = {"ratio": 2, "gap": 2, "value": 1}  # kind of measure: how many counters it reads
DEFAULT_LIMITS = {"variants": 6, "shortlist": 3}
# where each limit lives in studio.json, under "budgets"
BUDGET_KEYS = {"variants": "experiment_variants", "shortlist": "experiment_shortlist"}
MAX_SEEDS = 50
MIN_TICKS, MAX_TICKS = 60, 216000
INT_MIN, INT_MAX = -2 ** 31, 2 ** 31 - 1  # the rules code holds each value and each seed in a 32-bit int
CURRENT = "current"  # the results row for the baseline; never a variant id
NO_CHOICE = "none"   # the decision that keeps the current values

TUNING_FILE = "Assets/tuning.json"  # the game's own values; only `experiment.py apply` writes it
SAMPLE_TAPE = "tests/tapes/sample.json"  # `apply` records it again with the values it wrote
EXPECTED = "tests/expected.json"  # and puts the tape's new hash there
DONE_STAGE = "done"  # the ticket stage that says the work is over (tools/ticket.py)
PARKED_STAGES = ("blocked", "backlog")  # where the ticket of an abandoned experiment may stay
CHECKS_PASS = "python tools/checks.py ends in RESULT: PASS"  # the last acceptance line of every apply ticket
PLAN_FIELDS = ("baseline", "variants", "fixed", "measures")  # what the human approves
PINNED_STATUSES = ("approved", "ran", "decided")  # a record in one of these is held to its pins

NAME = re.compile(r"[a-z0-9_]+")
VARIANT_ID = re.compile(r"[a-z]")

_NEEDS_VARIANT = "'variants' needs at least one variant"
_NEEDS_MEASURE = "'measures' needs at least one measure"
_TUNING_BACK = "; restore %s from version control, or delete it when no experiment was applied" % TUNING_FILE


def command(game_dir, words, tool="experiment.py"):
    """A command of the studio as it can be copied and typed where this one was started, the game's folder in it.

    words is the command and what follows the folder: "apply E-0001" gives `python tools/experiment.py apply
    --project-dir games/pong E-0001`.
    """
    name, _, rest = words.partition(" ")
    return " ".join(["python", _as_typed(Path(__file__).resolve().parent / tool), name, "--project-dir",
                     _as_typed(Path(game_dir).resolve())] + ([rest] if rest else []))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _one_line(value):
    """Text on one line: no line break of any kind, and no control character (below 0x20, or 0x7f)."""
    return (_text(value) and not any(ord(c) < 0x20 or ord(c) == 0x7f for c in value)
            and len(value.strip().splitlines()) == 1)


def _whole(value):
    """A whole number. True and False are not numbers here, though Python counts them as int."""
    return isinstance(value, int) and not isinstance(value, bool)


def _name(value):
    return isinstance(value, str) and NAME.fullmatch(value) is not None


def _int32(value):
    """A whole number the rules code can hold: it keeps each value and each seed in a 32-bit int."""
    return _whole(value) and INT_MIN <= value <= INT_MAX


def _number(value):
    # math.isfinite is for floats only: it raises OverflowError on a whole number too big for one
    return _whole(value) or (isinstance(value, float) and math.isfinite(value))


def _same_values(got, want):
    """True when got is exactly the name-to-whole-number object want (1.0 and True are not 1)."""
    return (isinstance(got, dict) and set(got) == set(want)
            and all(_whole(got[name]) and got[name] == want[name] for name in want))


def _limit(limits, key):
    """One limit out of limits: a whole number of at least 1, else the default."""
    value = limits.get(key) if isinstance(limits, dict) else None
    return value if _whole(value) and value >= 1 else DEFAULT_LIMITS[key]


def _baseline_problems(baseline):
    if not isinstance(baseline, dict) or not baseline:
        return ["'baseline' must be a non-empty object of name to whole number"]
    problems = []
    for name in sorted(baseline, key=str):
        if not _name(name):
            problems.append("'baseline': name '%s' must be lowercase letters, digits and underscore" % (name,))
        elif not _int32(baseline[name]):
            problems.append("'baseline': '%s' must be a whole number from %d to %d" % (name, INT_MIN, INT_MAX))
    return problems


def _counters_ok(counters):
    return (isinstance(counters, list) and bool(counters) and all(_name(c) for c in counters)
            and len(set(counters)) == len(counters))


def _variant_problems(variants, baseline):
    """Return (problems, ids): ids are the well-formed, distinct variant ids, in order.

    baseline is None when the record's own baseline is broken; what can only be judged
    against it is then left out, so one fault gives one message.
    """
    problems, ids, fulls = [], [], {}
    for i, variant in enumerate(variants):
        if not isinstance(variant, dict):
            problems.append("variants[%d] must be {id, values, tests}" % i)
            continue
        vid, label = variant.get("id"), "variants[%d]" % i
        if not (isinstance(vid, str) and VARIANT_ID.fullmatch(vid)):
            problems.append("%s: 'id' must be a single lowercase letter, a to z" % label)
            vid = None
        elif vid in ids:
            problems.append("%s: id '%s' is used twice" % (label, vid))
            vid = None
        else:
            ids.append(vid)
            label = "variant %s" % vid
        values = variant.get("values")
        if not isinstance(values, dict) or not values:
            problems.append("%s: 'values' must be a non-empty object of name to whole number" % label)
        else:
            found = []
            for name in sorted(values, key=str):
                if baseline is not None and name not in baseline:
                    found.append("%s: '%s' is not one of this game's values" % (label, name))
                elif not _int32(values[name]):
                    found.append("%s: '%s' must be a whole number from %d to %d" % (label, name, INT_MIN, INT_MAX))
            problems += found
            if not found and baseline is not None:
                if all(values[name] == baseline[name] for name in values):
                    problems.append("%s changes nothing" % label)
                else:
                    full = dict(baseline, **values)
                    twin = next((other for other in ids if other in fulls and fulls[other] == full), None)
                    if twin is not None:
                        problems.append("%s is the same as variant %s" % (label, twin))
                    elif vid is not None:
                        fulls[vid] = full
        if not _one_line(variant.get("tests")):
            problems.append("%s: 'tests' must be a non-empty single line" % label)
    return problems, ids


def _fixed_problems(fixed):
    if not isinstance(fixed, dict):
        return ["'fixed' must be {seeds, ticks}"]
    problems = []
    seeds = fixed.get("seeds")
    if not (isinstance(seeds, list) and seeds and len(seeds) <= MAX_SEEDS and all(_int32(s) for s in seeds)
            and len(set(seeds)) == len(seeds)):
        problems.append("'fixed.seeds' must be a non-empty list of distinct whole numbers from %d to %d, %d at most"
                        % (INT_MIN, INT_MAX, MAX_SEEDS))
    ticks = fixed.get("ticks")
    if not (_whole(ticks) and MIN_TICKS <= ticks <= MAX_TICKS):
        problems.append("'fixed.ticks' must be a whole number from %d to %d" % (MIN_TICKS, MAX_TICKS))
    return problems


def _measure_problems(measures, counters):
    """Return (problems, names). counters is None when the record's own counters are broken."""
    problems, names = [], []
    for i, measure in enumerate(measures):
        if not isinstance(measure, dict):
            problems.append("measures[%d] must be {name, kind, of}" % i)
            continue
        name, label = measure.get("name"), "measures[%d]" % i
        if not _name(name):
            problems.append("%s: 'name' must be lowercase letters, digits and underscore" % label)
        elif name in names:
            problems.append("%s: name '%s' is used twice" % (label, name))
        else:
            names.append(name)
            label = "measure %s" % name
        kind = measure.get("kind")
        if not isinstance(kind, str) or kind not in KINDS:
            problems.append("%s: 'kind' must be one of: %s" % (label, ", ".join(KINDS)))
            continue
        of, n = measure.get("of"), KINDS[kind]
        if not (isinstance(of, list) and len(of) == n and all(isinstance(c, str) for c in of)):
            problems.append("%s: 'of' must be %d counter name%s for kind %s" % (label, n, "" if n == 1 else "s", kind))
        elif len(set(of)) != n:
            problems.append("%s: 'of' must name %d different counters" % (label, n))
        elif counters is not None:
            problems += ["%s: '%s' is not one of this game's counters" % (label, c) for c in of if c not in counters]
    return problems, names


def _results_problems(exp, ids, measure_names):
    """Problems with the results table of a record whose baseline, variants and measures are sound."""
    results = exp.get("results")
    rows = results.get("rows") if isinstance(results, dict) else None
    if not isinstance(rows, list):
        return ["'results' must be {rows: [...]}"]
    want = [CURRENT] + ids
    if [row.get("variant") if isinstance(row, dict) else None for row in rows] != want:
        return ["'results.rows' must be one row each for: %s (in that order)" % ", ".join(want)]
    problems, ratios = [], {m["name"] for m in exp["measures"] if m["kind"] == "ratio"}
    for row in rows:
        variant = row["variant"]
        if not _same_values(row.get("values"), full_values(exp, variant)):
            problems.append("results row %s: 'values' must be the baseline with that variant's values over it" % variant)
        got = row.get("measures")
        missing = [name for name in measure_names if not (isinstance(got, dict) and _number(got.get(name)))]
        if missing:
            problems.append("results row %s: 'measures' must hold a number for every measure; not so for: %s"
                            % (variant, ", ".join(missing)))
        left_out = row.get("left_out")
        if left_out is not None and not (isinstance(left_out, dict) and set(left_out) <= ratios
                                         and all(_whole(n) and n >= 1 for n in left_out.values())):
            problems.append("results row %s: 'left_out' must be an object of ratio measure to number of runs" % variant)
    return problems


def validate(exp, limits=None):
    """Return a list of problems with a parsed experiment record; empty means valid.

    limits is {"variants": n, "shortlist": n}, as `limits_from` gives it; a limit that is
    missing or not a whole number of at least 1 is the default. The limits hold while the
    status is draft, approved or ran: a budget lowered later does not make a decided or
    abandoned record wrong.

    An abandoned record is judged for its id, its status, its question, and that `decision`,
    `ticket` and `applied` are null. Nothing else in it is looked at: not the variants, the
    measures, what is fixed, the shortlist, the results, the baseline, the counters or the
    request_ref. The plan may be faulty, and no command changes an abandoned record.
    """
    if not isinstance(exp, dict):
        return ["experiment must be a JSON object"]
    problems = []
    status = exp.get("status") if isinstance(exp.get("status"), str) else None
    if not records.is_experiment_id(exp.get("id")):
        problems.append("'id' must look like E-0001")
    if status not in STATUSES:
        problems.append("'status' must be one of: " + ", ".join(STATUSES))
    if not _one_line(exp.get("question")):
        problems.append("'question' must be a non-empty single line")
    if status == "abandoned":
        problems += ["'%s' must be null while the status is abandoned" % field
                     for field in ("decision", "ticket") if exp.get(field) is not None]
        if exp.get("applied") is not None:
            problems.append("'applied' must be null unless the experiment is decided for a variant")
        return problems
    if exp.get("request_ref") is not None and not records.is_request_id(exp.get("request_ref")):
        problems.append("'request_ref' must be null or a request id like R-0001")
    started = status in ("approved", "ran", "decided")  # past the draft: the plan must be complete
    capped = status in ("draft", "approved", "ran")  # the limits do not reach back into history

    found = _baseline_problems(exp.get("baseline"))
    problems += found
    baseline = None if found else exp["baseline"]
    counters = exp.get("counters")
    if not _counters_ok(counters):
        problems.append("'counters' must be a non-empty list of distinct names (lowercase letters, digits and "
                        "underscore)")
        counters = None
    sound = baseline is not None and counters is not None  # may results be held to the plan?

    variants, ids = exp.get("variants"), []
    if not isinstance(variants, list):
        found = ["'variants' must be a list of {id, values, tests}"]
    else:
        found, ids = _variant_problems(variants, baseline)
        if started and not variants:
            found.append(_NEEDS_VARIANT)
        cap = _limit(limits, "variants")
        if capped and len(variants) > cap:
            found.append("%d variants at most; this has %d (the limit is budgets.%s in studio.json)"
                         % (cap, len(variants), BUDGET_KEYS["variants"]))
    problems += found
    sound = sound and not found

    problems += _fixed_problems(exp.get("fixed"))

    measures, measure_names = exp.get("measures"), []
    if not isinstance(measures, list):
        found = ["'measures' must be a list of {name, kind, of}"]
    else:
        found, measure_names = _measure_problems(measures, counters)
        if started and not measures:
            found.append(_NEEDS_MEASURE)
    problems += found
    sound = sound and not found

    shortlist = exp.get("shortlist")
    if not (isinstance(shortlist, list) and all(isinstance(s, str) and s in ids for s in shortlist)
            and len(set(shortlist)) == len(shortlist)):
        problems.append("'shortlist' must be a list of distinct variant ids of this experiment")
        shortlist = []
    elif capped:
        cap = _limit(limits, "shortlist")
        if len(shortlist) > cap:
            problems.append("%d shortlisted at most; this has %d (the limit is budgets.%s in studio.json)"
                            % (cap, len(shortlist), BUDGET_KEYS["shortlist"]))

    # What each status allows. chosen is the variant decided for; None when there is none.
    chosen, judge_applied = None, True
    if status in ("draft", "approved"):
        problems += ["'%s' must be null while the status is %s" % (field, status)
                     for field in ("results", "decision", "ticket") if exp.get(field) is not None]
        if shortlist:
            problems.append("'shortlist' must be empty while the status is %s" % status)
    if sound and status in ("ran", "decided"):
        problems += _results_problems(exp, ids, measure_names)
    if status == "ran":
        problems += ["'%s' must be null while the status is %s" % (field, status)
                     for field in ("decision", "ticket") if exp.get(field) is not None]
    if status == "decided":
        decision = exp.get("decision")
        if not isinstance(decision, dict):
            problems.append("'decision' must be {choice, reason}")
            judge_applied = False
        else:
            choice = decision.get("choice")
            if isinstance(choice, str) and choice == NO_CHOICE:
                if exp.get("ticket") is not None:
                    problems.append("'ticket' must be null when the choice is 'none'")
            elif isinstance(choice, str) and choice in shortlist:
                chosen = choice
                if not records.is_ticket_id(exp.get("ticket")):
                    problems.append("'ticket' must be a ticket id like T-0001 when a variant is chosen")
            else:
                problems.append("'decision.choice' must be 'none' or a shortlisted variant id")
                judge_applied = False
            if not _text(decision.get("reason")):
                problems.append("'decision.reason' must be non-empty")

    applied = exp.get("applied")
    if applied is not None and judge_applied:
        if chosen is None:
            problems.append("'applied' must be null unless the experiment is decided for a variant")
        elif not isinstance(applied, dict):
            problems.append("'applied' must be {ticket, values, seq}")
        else:
            ticket = exp.get("ticket")
            if records.is_ticket_id(ticket) and not (isinstance(applied.get("ticket"), str)
                                                     and applied.get("ticket") == ticket):
                problems.append("'applied.ticket' must be the experiment's ticket, %s" % ticket)
            dropped = applied.get("dropped", [])  # what the game no longer had when it was applied once more
            if not (isinstance(dropped, list) and all(_name(name) for name in dropped)
                    and len(set(dropped)) == len(dropped)):
                problems.append("'applied.dropped' must be a list of distinct names")
            elif sound and not _same_values(applied.get("values"), {
                    name: value for name, value in full_values(exp, chosen).items() if name not in dropped}):
                problems.append("'applied.values' must be variant %s's full values%s"
                                % (chosen, ", without those in 'applied.dropped'" if dropped else ""))
            if not (_whole(applied.get("seq")) and applied.get("seq") >= 1):
                problems.append("'applied.seq' must be a whole number, 1 or more")
    return problems


def ready_problems(exp, limits=None):
    """Everything that stops a draft being approved; empty means ready.

    That is every problem `validate` reports, and a plan with nothing to run or nothing to
    measure. Whether the record is a draft at all is the caller's question.
    """
    problems = validate(exp, limits)
    if isinstance(exp, dict):
        for field, message in (("variants", _NEEDS_VARIANT), ("measures", _NEEDS_MEASURE)):
            if exp.get(field) == [] and message not in problems:
                problems.append(message)
    return problems


def full_values(exp, variant_id):
    """Every value of the game under one variant: the baseline with the variant's values over it.

    Only call this on a record that passed `validate`. Nothing is checked here, so on any
    other record what comes back is not to be trusted: it can hold values that are not
    whole numbers or names that are not this game's.

    "current" is the baseline itself. Names come back sorted. None when the record has no
    such variant or is not shaped well enough to say.
    """
    baseline = exp.get("baseline") if isinstance(exp, dict) else None
    if not isinstance(baseline, dict) or not isinstance(variant_id, str):
        return None
    values = None
    if variant_id == CURRENT:
        values = {}
    elif isinstance(exp.get("variants"), list):
        values = next((v.get("values") for v in exp["variants"]
                       if isinstance(v, dict) and isinstance(v.get("id"), str) and v.get("id") == variant_id), None)
    if not isinstance(values, dict):
        return None
    full = dict(baseline)
    full.update(values)
    return dict(sorted(full.items(), key=lambda item: str(item[0])))


def criteria(exp, variant_id):
    """What the ticket that applies a variant must say: one acceptance criterion per line.

    A line for each value the variant changes, sorted by name ("paddle_speed is 900 (was
    1200)"), then the line about the checks. `decide` writes these into the ticket, and
    `apply` and check C27 look for them there. Only call this on a record that passed
    `validate`, for one of its variants.
    """
    baseline = exp["baseline"]
    values = next(v["values"] for v in exp["variants"] if v["id"] == variant_id)
    return ["%s is %d (was %d)" % (name, values[name], baseline[name])
            for name in sorted(values) if values[name] != baseline[name]] + [CHECKS_PASS]


def describes(ticket_text, exp, variant_id):
    """True when the ticket's acceptance criteria hold every line `criteria` gives for this variant.

    Lines may have been ticked and others added; none of the tool's may be missing or reworded.
    """
    have = records.criteria(ticket_text)
    return all(line in have for line in criteria(exp, variant_id))


def missing_request(game_dir, request_ref):
    """True when request_ref names no request of the game: no file requests/<id>.json.

    What is not a request id names none. Whether the request is a good one is C25's question.
    """
    path = request_schema.path_for(game_dir, request_ref)
    try:
        return path is None or not path.is_file()
    except (OSError, ValueError):
        return True


def _digest(value):
    """sha256 of a JSON value written one way only: sorted keys, no spaces. None when it cannot be written."""
    try:
        text = json.dumps(value, sort_keys=True, separators=(",", ":"))
    except (TypeError, ValueError, RecursionError):
        return None
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def plan_digest(exp):
    """The digest of what the human approves: the baseline, the variants, what is fixed and what is measured.

    `approve` stores it as `approved_plan` and `run` stores it again as `results.plan`. How
    the record is laid out in its file does not change it. None when exp is not an object
    or cannot be written as JSON.
    """
    if not isinstance(exp, dict):
        return None
    return _digest({field: exp.get(field) for field in PLAN_FIELDS})


def rows_digest(rows):
    """The digest of a results table's rows; `run` stores it as `results.digest`. None when it cannot be written."""
    return _digest(rows)


def pin_problems(exp):
    """Why a record is no longer what was approved and run: a list of one message, or empty.

    Only call this on a record that passed `validate`. A record that is approved, ran or
    decided must hold the digest of its own plan as `approved_plan`; one that ran or is
    decided must also hold that digest as `results.plan` and the digest of its rows as
    `results.digest`. A draft has no pins yet and an abandoned record is history: neither
    is judged. One fault gives one message: a changed plan is all that is said about a
    record whose table then cannot match either.
    """
    status = exp.get("status")
    if status not in PINNED_STATUSES:
        return []
    plan, pinned = plan_digest(exp), exp.get("approved_plan")
    if plan is None or not isinstance(pinned, str) or pinned != plan:
        return ["the plan was changed after it was approved"]
    if status == "approved":
        return []
    results = exp.get("results")
    results = results if isinstance(results, dict) else {}
    if not (isinstance(results.get("plan"), str) and results["plan"] == pinned):
        return ["the results table no longer matches the approved plan"]
    rows = rows_digest(results.get("rows"))
    if rows is None or not (isinstance(results.get("digest"), str) and results["digest"] == rows):
        return ["the results table was edited by hand"]
    return []


def _applies(game_dir):
    """(id, `applied`) of every experiment whose pick was put into the game, the last one last.

    A record that cannot be read, or whose `applied` holds no whole number as its seq, is
    passed over.
    """
    return sorted(((eid, exp["applied"]) for eid, exp in load_all(game_dir).items()
                   if isinstance(exp, dict) and isinstance(exp.get("applied"), dict) and _whole(exp["applied"].get("seq"))),
                  key=lambda found: found[1]["seq"])


def next_seq(game_dir):
    """The `applied.seq` the next apply writes: 1 more than the highest among the game's experiments, 1 for the first."""
    return max([applied["seq"] for _, applied in _applies(game_dir)] + [0]) + 1


def last_applied(game_dir):
    """The values the last apply noted in its record, {} when there was none: what the tuning file rightly holds.

    Only call this while every record that is not abandoned is sound (`open_problems`).
    """
    applies = _applies(game_dir)
    return applies[-1][1]["values"] if applies else {}


def last_applied_id(game_dir):
    """The experiment that was applied last, None when there was none. As `last_applied`, for sound records only."""
    applies = _applies(game_dir)
    return applies[-1][0] if applies else None


def limits_from(studio):
    """The experiment limits in a parsed studio.json: {"variants": n, "shortlist": n}.

    They are budgets.experiment_variants and budgets.experiment_shortlist. One that is
    missing or is not a whole number of at least 1 is the default, never "no limit": a
    broken studio.json must not lift it. Nothing is converted: 4.0, "4" and true are not
    whole numbers here, and 0 or less is no limit to work under.
    """
    budgets = studio.get("budgets") if isinstance(studio, dict) else None
    limits = {}
    for key, name in BUDGET_KEYS.items():
        value = budgets.get(name) if isinstance(budgets, dict) else None
        limits[key] = _limit({key: value}, key)
    return limits


def path_for(game_dir, eid):
    """The file for an experiment id, or None when eid is not an id like E-0001.

    The id comes from a record, a ticket or a command line, so anything that is not exactly
    an id is refused: it cannot name a file outside <game>/experiments/.
    """
    if not records.is_experiment_id(eid):
        return None
    return Path(game_dir) / "experiments" / ("%s.json" % eid)


def load_all(game_dir):
    """Read every experiments/E-0001.json: {id: the record, or a string saying why not}.

    The id is the file name, and only a file named as an experiment id is an experiment;
    "E-0001 copy.json" or "E-1.json" is not read. A leading byte-order mark is allowed. A
    file that cannot be read, is not JSON, or is not a JSON object gives the reason as a
    string in place of the record. Nothing is validated here.
    """
    try:
        paths = sorted((Path(game_dir) / "experiments").glob("E-*.json"), key=lambda p: p.name)
    except OSError:
        paths = []
    experiments = {}
    for path in paths:
        if not records.is_experiment_id(path.stem):
            continue
        value, _, error = records.read_json(path)
        if error is not None:
            experiments[path.stem] = ("cannot read: %s" if isinstance(error, OSError) else "not valid JSON: %s") % error
        elif not isinstance(value, dict):
            experiments[path.stem] = "experiment must be a JSON object"
        else:
            experiments[path.stem] = value
    return experiments


def _counted(n, noun):
    return "%d %s%s" % (n, noun, "" if n == 1 else "s")


def record_faults(eid, exp, limits=None):
    """Everything wrong with one parsed record of experiments/<eid>.json, on its own; empty when sound.

    Its shape, its id against the file name, and then its pins: see `validate` and `pin_problems`.
    """
    found = validate(exp, limits)
    # an id that is no id at all is already in found; one fault gives one message
    if records.is_experiment_id(exp.get("id")) and exp.get("id") != eid:
        found.append("'id' must match the file name")
    return found or pin_problems(exp)  # the pins are judged on a record whose shape is right, and say one thing


MISNAMED = "%s: file name must look like E-0001.json"


def misnamed(game_dir):
    """The names in experiments/ that begin like a record and are none: "E-3.json", "E-0001 copy.json".

    `load_all` does not read these files, and a record nobody reads must not look fine.
    """
    try:
        names = sorted(p.name for p in (Path(game_dir) / "experiments").glob("E-*.json"))
    except OSError:
        return []
    return [name for name in names if not records.is_experiment_id(name[:-len(".json")])]


def columns(exp):
    """The columns of a sound record's results: (each value any variant changes, each measure), by name."""
    baseline = exp["baseline"]
    changed = sorted({name for v in exp["variants"] for name, value in v["values"].items() if value != baseline[name]})
    return changed, [m["name"] for m in exp["measures"]]


def _record_problems(game_dir, limits, open_only=False):
    """Return (problems, sound, known): sound is {id: record} for each record with nothing wrong
    with it, known is every experiment id that has a file.

    With open_only the problems of an abandoned record are left out of the list (it is still
    not in sound): see `open_problems`.

    A file in experiments/ named E-<something>.json that is not an experiment id is
    reported: `load_all` does not read it, and a record nobody reads must not look fine.
    """
    experiments = load_all(game_dir)
    problems, sound = [], {}
    for name in sorted(misnamed(game_dir) + [eid + ".json" for eid in experiments]):
        eid = name[:-len(".json")]
        if eid not in experiments:
            problems.append(MISNAMED % name)
            continue
        exp = experiments[eid]
        if not isinstance(exp, dict):
            problems.append("%s: %s" % (eid, exp))
            continue
        found = record_faults(eid, exp, limits)
        if not (open_only and isinstance(exp.get("status"), str) and exp.get("status") == "abandoned"):
            problems += ["%s: %s" % (eid, p) for p in found]
        if not found:
            sound[eid] = exp
    return problems, sound, set(experiments)


def _link_problems(game_dir, sound, known):
    """Problems between experiments, the requests they answer and the tickets that apply them.

    sound is the records with nothing wrong with them; known is every experiment id that
    has a file. A record that is broken is its own problem and its links are not judged.
    A ticket names its experiment the way tools/ticket.py reads it: the `experiment_ref`
    line of its front matter, the last one when it is written twice; its stage is read the
    same way, and is backlog when there is no such line. The stage is compared trimmed and
    whatever its case, and on a ticket that names an experiment it must be one of
    tools/ticket.py's stages. An abandoned record is held to nothing here; a ticket that
    names one must be in blocked or backlog. Tickets are found by
    request_schema.read_tickets, so C25 and C27 agree on what a ticket file is.
    """
    tickets = request_schema.read_tickets(game_dir)
    meta_of = {tid: None if isinstance(text, OSError) else records.split_front_matter(text)[0]
               for tid, text in tickets.items()}
    ref_of = {tid: None if meta is None else (meta.get("experiment_ref") or "") for tid, meta in meta_of.items()}
    problems, reported = [], set()  # reported: tickets already named in a message from their experiment's side
    for eid, exp in sound.items():
        if exp.get("status") == "abandoned":
            continue  # history: nothing can put its request back, and nothing in it is repaired
        if exp.get("request_ref") is not None and missing_request(game_dir, exp.get("request_ref")):
            problems.append("%s: request_ref %s does not exist" % (eid, exp.get("request_ref")))
        tid = exp.get("ticket")
        if exp.get("status") != "decided" or tid is None:
            continue
        if tid not in ref_of:
            problems.append("%s: its ticket %s does not exist; %s" % (eid, tid, (
                "restore tickets/%s.md from version control" % tid if exp.get("applied") is not None else
                "`%s` makes it again" % command(game_dir, "apply %s" % eid))))
        elif ref_of[tid] is not None and ref_of[tid] != eid:
            problems.append("%s: its ticket %s has %s" % (eid, tid, (
                "experiment_ref %s, not %s" % (ref_of[tid], eid) if ref_of[tid] else
                "no experiment_ref; it must name %s" % eid)))
            reported.add(tid)
        elif ref_of[tid] is not None and not describes(tickets[tid], exp, exp["decision"]["choice"]):
            # No pin holds the decision or the ticket: the two are held to each other instead.
            problems.append("%s: its ticket %s does not describe variant %s; the decision or the ticket was "
                            "changed after it was made: put that file back from version control"
                            % (eid, tid, exp["decision"]["choice"]))
    for tid, ref in ref_of.items():
        if ref is None:
            problems.append("%s: cannot read: %s" % (tid, tickets[tid]))
        elif not ref or tid in reported:
            continue
        elif not records.is_experiment_id(ref):
            problems.append("%s: experiment_ref '%s' must look like E-0001" % (tid, ref))
        elif ref not in known:
            problems.append("%s: experiment_ref %s does not exist; %s" % (tid, ref, _not_its_ticket(tid)))
        elif ref in sound:
            exp = sound[ref]
            # The stage as written, trimmed, whatever its case: "Done " says done as much as "done" does.
            written = meta_of[tid].get("stage", "backlog")
            stage = written.lower()
            if exp.get("status") == "abandoned":
                # Its ticket has nothing left to apply: it waits where no one will build it.
                if stage not in STAGES:
                    problems.append(_unknown_stage(tid, written))
                elif stage not in PARKED_STAGES:
                    problems.append("%s: names %s, which was abandoned; move it to blocked" % (tid, ref))
            elif exp.get("status") != "decided":
                # A `decide` that was killed leaves its ticket here. The next one uses it, or takes it away.
                problems.append("%s: experiment_ref %s, but %s is not decided (its status is %s); %s%s"
                                % (tid, ref, ref, exp.get("status"),
                                   "decide it, or " if exp.get("status") == "ran" else "", _not_its_ticket(tid)))
            elif exp.get("ticket") is None:
                problems.append("%s: experiment_ref %s, but %s was decided for none and has no ticket; %s"
                                % (tid, ref, ref, _not_its_ticket(tid)))
            elif exp.get("ticket") != tid:
                problems.append("%s: experiment_ref %s, but %s's ticket is %s; %s"
                                % (tid, ref, ref, exp.get("ticket"), _not_its_ticket(tid)))
            elif stage not in STAGES:
                # A stage nobody knows could be read as finished: the done rule must not be spelt round.
                problems.append(_unknown_stage(tid, written))
            elif stage == DONE_STAGE and exp.get("applied") is None and _done_here(game_dir, tid):
                # Done says the winner is in the game, and only `apply` puts it there.
                problems.append("%s: is done, but %s was never applied; move %s back to building (`%s`) and run `%s`, "
                                "or abandon %s if its values are out of date"
                                % (tid, ref, tid, command(game_dir, "move %s building" % tid, "ticket.py"),
                                   command(game_dir, "apply %s" % ref), ref))
    return problems


def _done_here(game_dir, tid):
    """False when the ticket's own file in this folder names another stage than done.

    In a ticket's copy of the game each stage is the one of the game's own folder (request_schema.read_tickets). A pick may
    have gone in there since the copy was made. In the copy the record and its ticket lie as they were committed: both say
    that it is not in yet, and `worktree.py update` or the landing brings it.
    """
    try:
        text = records.read_text(Path(game_dir) / "tickets" / (tid + ".md"))
    except OSError:
        return True
    return records.split_front_matter(text)[0].get("stage", "backlog").lower() == DONE_STAGE


def _not_its_ticket(tid):
    return "correct the experiment_ref line in tickets/%s.md or delete that file" % tid


def _unknown_stage(tid, written):
    return "%s: stage '%s' is not one of: %s" % (tid, written, ", ".join(STAGES))


def read_tuning(game_dir):
    """The game's tuning file: (values, problems).

    values is None when there is no file, and also when it cannot be used: problems then
    says why, each starting with `tuning.json`. A usable file is a flat JSON object of
    name to whole number, the same names and numbers a record's baseline may hold.
    """
    values, _, error = records.read_json(Path(game_dir) / TUNING_FILE)
    if isinstance(error, FileNotFoundError):
        return None, []
    if isinstance(error, OSError):
        return None, ["tuning.json: cannot read: %s" % error]
    if error is not None:
        return None, ["tuning.json: not valid JSON: %s%s" % (error, _TUNING_BACK)]
    if not isinstance(values, dict):
        return None, ["tuning.json: must be a JSON object of name to whole number%s" % _TUNING_BACK]
    problems = []
    for name in sorted(values):
        if not _name(name):
            problems.append("tuning.json: name '%s' must be lowercase letters, digits and underscore%s" % (name, _TUNING_BACK))
        elif not _int32(values[name]):
            problems.append("tuning.json: '%s' must be a whole number from %d to %d%s" % (name, INT_MIN, INT_MAX, _TUNING_BACK))
    return (None, problems) if problems else (values, [])


def half_applied(exp, tuning):
    """True when the tuning file holds this sound experiment's pick and its record does not say that it was applied.

    `apply` writes the file first and the record last, and the game runs twice in between. So an `apply` of it is at
    work, or was killed before it could put the file back. tuning is the file's values, None with no usable file.
    """
    return (tuning is not None and exp["status"] == "decided" and exp.get("applied") is None
            and tuning == full_values(exp, exp["decision"]["choice"]))


def _given_up(exp, tuning):
    """True when the tuning file holds what was decided for in this abandoned experiment. Nothing in its plan is sure to be sound."""
    was = exp.get("abandoned_decision")
    return exp["status"] == "abandoned" and isinstance(was, dict) and tuning == full_values(exp, was.get("choice"))


def values_changed(exp, tuning):
    """True when the game's values are no longer the ones a sound record was opened with, as far as the files say.

    tuning is the tuning file's values, None with no usable file. experiment.py then refuses to
    approve, run, decide for a variant or apply that experiment (its `_stale`). `apply` writes
    every value into the tuning file, so another experiment's pick always shows here. A default
    changed in the code does not: only the game itself can say its defaults, and nothing is
    started here. An experiment's own pick, in the file and not yet in its record, is no change (`half_applied`).
    """
    if half_applied(exp, tuning):
        return False
    return any(exp["baseline"].get(name) != value for name, value in (tuning or {}).items())


def _tuning_problems(game_dir, tuning, sound):
    """Return (problems, the experiment the tuning file matches; None when there is none).

    tuning is the file's values, None when the game has no tuning file. `apply` numbers
    each apply (`applied.seq`), so the file is right when it is exactly the
    `applied.values` of the experiment with the highest number: the one applied last. Two
    experiments with the same number leave no telling which that is; the file is then not
    judged. A file that holds a pick which is not noted as applied (`half_applied`) is not
    to be deleted or put back: another `apply` finishes it, and `abandon` takes it out again.
    Every message says what helps, in the order in which it has to be done.
    """
    applied = {eid: exp["applied"] for eid, exp in sound.items() if exp.get("applied") is not None}
    by_seq = {}
    for eid, entry in applied.items():
        by_seq.setdefault(entry["seq"], []).append(eid)
    problems = ["%s: 'applied.seq' is %d for each; `experiment.py apply` gives every apply its own number, so "
                "restore these records from version control" % (", ".join(eids), seq)
                for seq, eids in sorted(by_seq.items()) if len(eids) > 1]
    if problems:
        return problems, None
    if tuning is None:
        if not applied:
            return [], None
        return ["tuning.json is missing, but %s %s applied; restore %s from version control"
                % (", ".join(applied), "is" if len(applied) == 1 else "are", TUNING_FILE)], None
    last = by_seq[max(by_seq)][0] if applied else None
    if last and _same_values(tuning, applied[last]["values"]):
        return [], last
    for eid, exp in sorted(sound.items()):
        if half_applied(exp, tuning):
            return ["tuning.json holds %s's pick, but %s is not noted as applied: its apply was cut off or is still at "
                    "work; run `%s` again" % (eid, eid, command(game_dir, "apply %s" % eid))], None
    given_up = next((eid for eid, exp in sorted(sound.items()) if _given_up(exp, tuning)), None)
    if last is None:
        # Without the file the game is on its defaults. A tape that carries values was then recorded with others.
        tape = "" if not _sample_problems(game_dir, None) else (
            "; %s was recorded with changed values too: restore it and %s from version control" % (SAMPLE_TAPE, EXPECTED))
        if given_up:
            return ["tuning.json holds %s's pick, but %s was abandoned; delete the file to go back to the defaults%s"
                    % (given_up, given_up, tape)], None
        return ["tuning.json was not written by an experiment; note its values and delete the file: the game is then on "
                "its defaults, and /experiment can try those values as a version%s" % tape], None
    if given_up:
        return ["tuning.json holds %s's pick, but %s was abandoned; restore %s, %s and %s from version control"
                % (given_up, given_up, TUNING_FILE, SAMPLE_TAPE, EXPECTED)], None
    values = applied[last]["values"]
    names = sorted(name for name in set(tuning) | set(values)
                   if name not in tuning or name not in values or tuning[name] != values[name])
    shown = ", ".join(names[:4]) + (", +%d more" % (len(names) - 4) if len(names) > 4 else "")
    # Only names are missing: so it also looks when `apply` was cut off while it left out what the game no longer has.
    again = "" if any(name in tuning for name in names) else (
        ". When the game no longer has %s, run `%s` instead"
        % ("that number" if len(names) == 1 else "those numbers", command(game_dir, "apply %s" % last)))
    return ["tuning.json differs from %s's applied values (%s); only `experiment.py apply` writes this file, so "
            "restore it from version control%s" % (last, shown, again)], None


def _sample_problems(game_dir, tuning):
    """Problems with the sample tape against the game's values. tuning is the tuning file's values, None with no file.

    `apply` records tests/tapes/sample.json again with the values it writes, and a tape
    carries the values it was recorded with as its "tuning" object. So with a tuning file
    the tape carries exactly its values, and without one it carries none: no "tuning" key,
    or an empty one. A tuning file that names no value is like none. A game with no sample
    tape is not judged here, and neither, on the default values, is a tape that cannot be
    read: whether a tape replays is C9's question. Nothing is run. The message gives both
    remedies: record the tape again (with --tuning when the game has a tuning file, without
    it on the default values) and update tests/expected.json, or restore both files from
    version control.
    """
    tape, _, error = records.read_json(Path(game_dir) / SAMPLE_TAPE)
    if isinstance(error, FileNotFoundError):
        return []
    readable = error is None and isinstance(tape, dict)
    if not tuning:
        ok = not readable or "tuning" not in tape or (isinstance(tape["tuning"], dict) and not tape["tuning"])
    else:
        ok = readable and _same_values(tape.get("tuning"), tuning)
    if ok:
        return []
    # The two ways to a right tape: record it again as the game's README says (Adding a mechanic), or go back.
    record = "`dotnet run --project SimTests -- --record-sample=%s" % SAMPLE_TAPE
    record += "` (without --tuning: the game is on its default values)" if not tuning else " --tuning=%s`" % TUNING_FILE
    return ["%s was not recorded with the game's values; record it again in the game's folder with %s and update %s, or "
            "restore both from version control" % (SAMPLE_TAPE, record, EXPECTED)]


def record_problems(game_dir, limits=None):
    """What check C27 reports about the game's experiment records themselves; empty when every one is sound.

    That is the first two rules of `contract_problems`: a file that is not named as an
    experiment id, cannot be read or fails `validate`, and a record that is no longer what
    was approved and run. Each problem starts with the record's id (or its file name) and
    a colon. `experiment.py apply` asks this before it gives an apply its number.
    """
    return _record_problems(game_dir, limits)[0]


def link_problems(game_dir, limits=None):
    """What check C27 reports between the sound records, the requests they answer and the tickets that apply them.

    That is the third and the fourth rule of `contract_problems`: a pick whose ticket is gone,
    say, or is done while the pick was never applied.
    """
    _, sound, known = _record_problems(game_dir, limits)
    return _link_problems(game_dir, sound, known)


def open_problems(game_dir, limits=None):
    """`record_problems` without those of abandoned records: what stands in the way of `new` and `apply`.

    A record that is not abandoned and is broken can be fixed, or abandoned. An abandoned
    record cannot be changed by any command, so a fault in one never stops another
    experiment; check C27 still reports it.
    """
    return _record_problems(game_dir, limits, open_only=True)[0]


def tuning_problems(game_dir, limits=None, read=None):
    """Why the game's tuning file is not what an experiment left there; empty when it is, or there is rightly none.

    These are check C27's rules about the file: it is a flat object of name to whole
    number and exactly the `applied.values` of the experiment applied last, and it is
    there when an experiment is applied. `experiment.py new` asks this before it takes the
    game's values as a baseline. While a record is broken C27 does not hold the file
    against the applied experiments; here a file that is there then cannot be told to be
    an experiment's, and the answer names the first broken record. A file that is missing
    is still reported when a sound record is applied: a broken record must not make the
    defaults look like the game's values. An abandoned record's faults do not count
    (`open_problems`). `read` is what `read_tuning` said, for a caller that has asked it already.
    """
    tuning, found = read or read_tuning(game_dir)
    if found:
        return found
    broken, sound, _ = _record_problems(game_dir, limits, open_only=True)
    if broken and tuning is not None:
        return ["tuning.json cannot be held to the experiment applied last while a record is broken (%s)" % broken[0]]
    return _tuning_problems(game_dir, tuning, sound)[0]


def contract_problems(game_dir, limits=None):
    """Everything check C27 reports for a game: (problems, detail).

    tools/checks.py (C27) reports exactly this list, so nothing else can disagree with it
    about whether a game's experiments are in order. Each problem starts with the record,
    ticket or file it is about. detail is the passing summary, for example "2 experiments
    valid (1 decided, 1 draft); tuning matches E-0001" or "no experiments; default
    values"; it is "" when there are problems. limits is as `validate` takes it.

    The rules, in the order they are reported:
    - every experiments/E-*.json is named as an experiment id, can be read, passes
      `validate` and holds the id its file name says (an abandoned record is judged only
      for what is needed to read it, and is held to none of the rules below);
    - a record that is approved, ran or decided is still what was approved and run: its
      plan has the digest in `approved_plan`, and once it has run its table is that plan's
      (`results.plan`) and has not been edited (`results.digest`); see `pin_problems`;
    - a record's `request_ref`, when it has one, names a request that is there:
      requests/R-0001.json;
    - an experiment decided for a variant has a ticket that exists, whose experiment_ref
      names it, and whose acceptance criteria still hold every line `decide` wrote for
      that variant (`describes`); a ticket's experiment_ref names an experiment that
      exists, is decided, and has that ticket as its own; such a ticket is in a stage
      tools/ticket.py knows, and not in stage done while its experiment was never applied;
      a ticket that names an abandoned experiment is in blocked or backlog;
    - no two applied experiments have the same `applied.seq`;
    - Assets/tuning.json, when there is one, is a flat object of name to
      whole number, and is exactly the `applied.values` of the experiment applied last
      (the highest `applied.seq`); when an experiment is applied the file is there; a file
      that holds a pick whose record does not say `applied` is named as an apply cut off,
      and one that holds the pick of an abandoned experiment as that. Whether the game
      still has every number the file names only the game can say: C8 and C9 start it;
    - tests/tapes/sample.json, when there is one, was recorded with the game's values: it
      carries the tuning file's values as its "tuning" object, and none when the game has
      no tuning file. The tape is read, never replayed: this check starts nothing.

    The digests catch a record edited by accident or carelessly. They are not a signature:
    whoever can edit a record can work them out again. The decision and the ticket carry
    no digest at all, which is why they are held to each other.

    One fault gives one message. A broken record is reported and its links are not judged;
    and while any record is broken, or the tuning file itself is malformed, the file is not
    held against the applied experiments: the broken record may be the one that wrote it.
    The sample tape is held to the tuning file unless the file is itself a problem.
    Nothing is written and nothing raises.
    """
    problems, sound, known = _record_problems(game_dir, limits)
    records_ok = not problems
    problems += _link_problems(game_dir, sound, known)
    tuning, found = read_tuning(game_dir)
    problems += found
    match, tuning_ok = None, not found
    if records_ok and not found:
        found, match = _tuning_problems(game_dir, tuning, sound)
        problems += found
        tuning_ok = not found
    if tuning_ok:
        problems += _sample_problems(game_dir, tuning)
    if problems:
        return problems, ""
    if sound:
        statuses = [exp["status"] for exp in sound.values()]
        part = "%s valid (%s)" % (_counted(len(sound), "experiment"),
                                  ", ".join("%d %s" % (statuses.count(s), s) for s in sorted(set(statuses))))
    else:
        part = "no experiments"
    return [], "%s; %s" % (part, "tuning matches %s" % match if match else "default values")
