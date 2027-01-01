"""Open, check, approve, run, shortlist, decide, apply and abandon experiments inside a game repo.

Controls: C27 Experiment contract (enforced here), C3 Spec change control (the builder role
may not create or change an experiment, or apply one), C16 Event log (experiment.created,
experiment.approved, experiment.refused, experiment.mended, experiment.ran, experiment.decided,
experiment.ticket_failed, experiment.applied, experiment.abandoned).
Principles: P1 a written plan before anything runs, P3 enforce don't ask, P5 evidence,
P6 humans decide (the human approves the plan and picks the winner).

  python tools/experiment.py new       --project-dir <game> --ask "rallies end too fast" [--request-ref R-0001]
  python tools/experiment.py check     --project-dir <game> [E-0001]
  python tools/experiment.py approve   --project-dir <game> E-0001 [--expect <fingerprint>]
  python tools/experiment.py run       --project-dir <game> E-0001
  python tools/experiment.py shortlist --project-dir <game> E-0001 a c
  python tools/experiment.py play-file --project-dir <game> E-0001 a
  python tools/experiment.py decide    --project-dir <game> E-0001 a --reason "..." [--expect <fingerprint>]
  python tools/experiment.py decide    --project-dir <game> E-0001 none --reason "..."
  python tools/experiment.py apply     --project-dir <game> E-0001
  python tools/experiment.py abandon   --project-dir <game> E-0001 --reason "..." [--expect <fingerprint>] [--answer <Q-id>]
  python tools/experiment.py tried     --project-dir <game> yes|no [--expect <fingerprint>]
  python tools/experiment.py list      --project-dir <game>

An experiment answers "which values are right?". Its record is experiments/E-0001.json; the
shape and every rule about it are tools/experiment_schema.py, and this tool asks that module
rather than repeating a rule.

`new` asks the game's headless runner for its tunable values and counters and writes a draft
holding the person's question, the game's values as they are now (`baseline`: the defaults
with Assets/tuning.json over them when that file exists) and the counters.
A tuning file that check C27 would not pass (edited by hand, not written by an experiment, or
left behind by an `apply` that was cut off) stops it: a hand edit never becomes a baseline.
So does a record that is broken and not abandoned, whether the game has a tuning file or not
(`STOP E-0006 must be fixed or abandoned before a new experiment can be opened: ...`; for one
that cannot be abandoned the line names what helps instead). So does a game that has no
number to change, or counts nothing. `--request-ref R-0001` records the request the
experiment answers; the request must be in the game's requests/ folder, and `approve` and C27
hold a record to that too. While a pick was decided and is not in the game yet, `new` prints
a second line, `note: ...`: as soon as that pick goes in, the new experiment can be decided
no more.

The run-experiment skill fills in the variants and the measures. Before `approve` approves, it
asks the game for its values as they are now (a draft whose baseline they no longer are is
refused, see below), then starts the game once with the current values and once with each
variant's (one seed, 60 steps): a set of values the game refuses is a
`PROBLEM E-0001: variant b: ...` line, exit 1, and the record stays a draft. What the game or its
values refused is written down (experiment.refused), or the page would offer the same yes for ever:
the plan is not ready any more until it was changed, or until `check` finds that the game takes it
(experiment.mended). It then stores
`approved_plan`, a digest of the baseline, the variants, what is fixed and what is measured
(experiment_schema.plan_digest).

`approve`, `decide` and `abandon` record what the person decided, and the tool holds to that
before any file is touched (factory_common.not_the_person): under C27 it refuses every agent,
and everybody in a session of Claude Code where the studio's guards do not run, because
nobody can tell an agent from the person there. `--expect` says which version of the
record was read (records.fingerprint): when it says something else by now, nothing is decided.
The dashboard always sends it.

`run` plays the current values and every variant over the record's fixed seeds and game
steps (`dotnet run --project SimTests -- --measure`), averages each measure over the seeds,
writes the table into the record and prints it. A run in which the second counter of a ratio
stayed 0 has no such ratio (nobody scored, so nobody knows how long the rally would have
been): it is left out of that average. The row then holds `left_out`, how many runs each
average lacks, a line below the table says the same, and a ratio that no run had is shown as
`-`. `run` may be repeated: the same record gives the same table, and a rerun clears the
shortlist. A failure of any row writes nothing. It
runs the plan that was approved and no other: a record whose plan no longer has the digest
in `approved_plan` is refused. With the table it stores `results.plan`, that digest again,
and `results.digest`, the digest of the rows (experiment_schema.rows_digest). Check C27
holds a record to the same three digests, so a hand edit also fails `check` and checks.py.
The digests catch an accidental or careless edit. They are not a signature: anyone who can
edit the record can work them out again.

`shortlist` names the variants a person will play; `play-file` writes one shortlisted
variant's full values to .studio/play/ (outside version control) for /playtest. It prints the
path, and on a second line the command that plays the game with them. Both are refused once
another experiment's pick went in: nobody is asked to play what can no longer be picked.

`decide` records the human's pick. One that is out of date does not count, and is written down as well (experiment.refused).
For a variant it first creates one ticket of kind
`tuning` that names the experiment, then writes the decision; if the record cannot be
written, or the command is interrupted, the ticket is removed (and
experiment.ticket_failed says so), so there is never one without the other. A ticket an
earlier `decide` left behind when it was killed outright is used instead of creating a
second one, when it describes the same variant. `decide ... none` keeps the current values
and creates no ticket; one that a killed `decide` left behind is removed, when it is still in
backlog and still says word for word what a variant changes.

`apply` is how the pick reaches the game, and the only thing that writes the tuning file. It
needs the experiment's ticket to be in building, review or qa, and to still describe the
variant that was decided for (every acceptance line `decide` wrote must be there; the lines
are experiment_schema.criteria, and C27 looks for them too). It needs every other experiment
record of the game to be readable and sound, because it numbers this apply from all of
them; an abandoned record is never in the way (experiment_schema.open_problems). It writes
Assets/tuning.json with the winner's full values, records
tests/tapes/sample.json again with those values and puts its new hash in tests/expected.json,
then notes `applied` in the record: the ticket, the values, and `seq`, the number of this
apply among all the game's applies (1 for the first, then one more than the highest there
is). C27 holds the tuning file to the experiment with the highest `seq`, so a file put back
to an earlier winner's values is caught. Before that last step it looks at the ticket once
more: one that was stopped while the game ran stops the apply too. If any step fails or the
command is interrupted, the three files and the record are put back as they were. An `apply`
that is killed outright (its
window closed, its process ended) can put nothing back: the pick is then in the tuning file and
its record does not say so. The next `apply` of it finishes the job, since every step can be
done twice, and C27 and `new` say to run it. The builder may never touch those files (C5),
which is why this is a tool's job. When the ticket's file was deleted, `apply` creates the
ticket again, writes its id into the record, and then holds it to the same stage rule.

A ticket may take a number out of the game, or give it another name. The game then refuses
the tuning file that still names it. `apply` of the pick that is in the game, given once
more, leaves such a number out of the file and of the record's `applied.values`, notes it in
`applied.dropped` and records the tape again. It asks for no stage, and it works in the
ticket's copy too, where the checks have to pass first. It changes nothing else.

`shortlist`, `play-file`, `decide` and `apply` work on the table that was run from the
approved plan: a plan changed after approval, results that are another plan's, or a table
whose rows were edited by hand are each refused.

An experiment's baseline is the game's values when it was opened. `approve`, `run`, `decide`
for a variant and `apply` ask the game for its values as they are now, and refuse when they
are no longer the baseline (another experiment was applied meanwhile), naming each value
that differs: the plan and the table would compare against a game that no longer exists, and
applying would quietly undo the other experiment's winner. `shortlist` and `play-file` see
the same in the tuning file, without starting the game. When C27 finds that file itself
wrong, the line says to put it right first: then the values may be the old ones again.

`tried` is the person's word about numbers that they have found themselves: in the game's window they have moved sliders and said
"Keep these for my game", and the window wrote them into .studio/tried.json (TRIED; the game's Assets/Game/Trying.cs). That file decides
nothing, whoever wrote it. `yes` makes an experiment of them, whose question is their trying and whose one variant, a, is what they have found.
It goes the whole way at once, through the same functions: new, approve, run, shortlist, decide. So nothing that the game refuses gets in, and
what is left is the ticket that brings the pick into the game, as after every pick. When something on the way is refused, the experiment is
abandoned. `no` leaves the game as it is. Both take the file away. `numbers_found(folder)` reads it, for the page and for tools/sketch.py: in
the copy of a sketch nobody decides anything about it, for the real game begins with them. What they find there once the real game is being
built is asked about too, as soon as its first piece is in the game (`numbers_for`).

`abandon` gives an experiment up, with a reason. A studio that works by itself names with
`--answer` the question on the dashboard in whose answer the person said so. It works on a draft, an approved or a ran
experiment, and on a decided one that was never applied (one whose values went out of date,
say). An applied experiment cannot be abandoned: what is in the game stands. For a decided
experiment it keeps what was decided as `abandoned_decision` ({choice, reason, ticket}),
sets `decision` and `ticket` to null, and gives the apply ticket up with tools/ticket.py's
own move, which prints its own line (`T-0005: building -> blocked (given up)`). A ticket
that is done is left where it is, and one that is missing or not this experiment's is
passed over; each case is said on its own line. When an `apply` that was
killed left the pick in the game, the game gets the values back that it had before, with its
sample tape recorded again: all of that and the record, or nothing. An abandoned record is
never a dead end: check C27 reads it and judges nothing of its plan, and it stops neither
`new` nor `apply`. Abandon is refused when the record would still not be readable as an
abandoned one (its id or its question is wrong): that is corrected in the file first.

Commands on one experiment take turns: each of `approve`, `run`, `shortlist`, `play-file`,
`decide`, `apply` and `abandon` holds the record's lock from its read to its last write, and
`apply` holds one for the game's values too, because two winners cannot go in at the same
moment (`abandon` of a decided experiment as well). A second command waits up to ten seconds
and then starts from what the first one wrote, or says that another command is at work and
changes nothing (`E-0001 was not changed: another command is changing E-0001.json; ...`). A
long `run` is waited out by running the second one again. The other commands wait in the same
way for the lock of the game's values, and hold it for the moment in which they read them: a
pick that is on its way in is in the file before it is in its record, and may yet be put back.

Ctrl-C ends a command with one STOP line and exit 1. The line says whether the command had
written its record by then.

A command that starts the game more than once builds it once: only its first runner call
builds, the rest are `dotnet run --no-build`.

`check` with no id reports exactly what check C27 reports, experiment_schema.contract_problems:
the records, their pins, the tickets that apply them and the tuning file (exit 1 only for
those problems). It adds one DRAFT line per draft, which never changes the exit code. `check E-0001` tests that one
record the way `approve` will. It starts the game only for a plan that was refused before.

`list` prints a line for each experiment: its status, its question, and where a pick is
(`applied`, or `not in the game yet` with its ticket). When two computers have both opened an
E-0002, it names the one that is missing here (ticket.note_made_twice).

Every command first needs --project-dir to be a game's folder: a directory with a game.json.
In a ticket's copy of the game (games/.worktrees/...) `check` and `list` work, and the `apply`
that leaves a lost number out. Every other command stops there: what it would write goes when
the copy goes, and the next experiment in the game would get the same id.

C3: with STUDIO_ROLE=builder every command that writes is refused (exit 1, control.blocked
with C3) before any file is touched or the runner is started. A STUDIO_ROLE that names no
role at all is taken for the builder (factory_common.current_role), and the refusal then ends
by saying what STUDIO_ROLE holds and which roles there are (factory_common.role_note).
`check` and `list` change no record and are open to every role.

Records are written by a person or an agent, so nothing here raises on a missing, unreadable
or malformed file: every refusal is a message on stderr and exit 1, and a refusal writes
nothing. A command that a message names can be typed as it stands there, in the folder in
which this tool was started. Every event records the role that ran the command (STUDIO_ROLE).

Python stdlib only.
"""
import argparse
import contextlib
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalog_schema  # noqa: E402
import experiment_schema  # noqa: E402
import factory_common as fc  # noqa: E402
import godot_run  # noqa: E402
import map_schema  # noqa: E402
import records  # noqa: E402
import request_schema  # noqa: E402
import ticket  # noqa: E402

LAST_NUMBER = 9999
DEFAULT_SEEDS = list(range(1, 21))
DEFAULT_TICKS = 18000  # five minutes at 60 steps a second. A run of one minute often ends in the middle of its longest rally
SAMPLE_TAPE = experiment_schema.SAMPLE_TAPE
EXPECTED = experiment_schema.EXPECTED
APPLY_STAGES = ("building", "review", "qa")  # the apply ticket is being worked on
# The commands that record what the person decided (P6), and how a refusal of one begins.
TRIED = ".studio/tried.json"  # in the game, or in the copy of its sketch. Keep in step with Trying.cs, which writes it
TRIED_ASK = "You tried other numbers while you played"
TRIED_MOST = 65536  # bytes
DECISIONS = {"approve": "The approval of", "decide": "The decision on", "abandon": "Giving up"}
STOPPED = "stopped with Ctrl-C"
RUNNER_TIMEOUT = 600  # seconds for one call of the game's runner
NO_BUILD = "--no-build"  # first argument of `runner`: dotnet's own option, not the game's
SHOWN = 120  # characters of a runner line repeated in a message
_BUILT = {}  # a game's folder -> the folder `runner` last built its SimTests in, for the runs that reuse that build

_NO_DOTNET = "dotnet was not found; an experiment needs it to %s"
_GAME_REFUSED = "ERROR: ArgumentException: "  # how the runner starts the line when the game refuses a value
_ABANDON = "Abandon it and open a new experiment from the current values."
_ABANDON_DECIDED = "Abandon it (%s) and open a new experiment from the current values."
_FROM_GIT = "put it back from version control, or delete it when it was never saved there"
_REPLAN = "put it back as it was approved, or abandon it and open a new experiment"
_MEASURE_FIELD = re.compile(r"([a-z0-9_]+)=(-?[0-9]+)")
_STATE_HASH = re.compile(r"^STATE_HASH=([0-9a-f]+)\r?$", re.M)


# --------------------------------------------------------------------------- the game's runner
def runner(game, *args):
    """Run the game's headless runner: `dotnet run --project SimTests -- <args>` in the game.

    It builds SimTests first, from its own project file alone and in a new folder, as
    tools/checks.py does. A first argument of `--no-build` is not for the game: the run reuses
    the build an earlier call made (see `_game`).

    Returns the finished process (returncode, stdout, stderr), or None when dotnet is not
    installed. Never raises: a runner that cannot be started or does not finish is a failed
    result that says why on stderr. Tests replace this function with a fake.
    """
    dotnet = shutil.which("dotnet")
    if dotnet is None:
        return None
    build = args[:1] != (NO_BUILD,) or str(game) not in _BUILT
    if args[:1] == (NO_BUILD,):
        args = args[1:]

    def start(cmd):
        try:
            return godot_run.completed(cmd, game, RUNNER_TIMEOUT)
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(cmd, 1, "", "the runner did not finish in %d seconds" % RUNNER_TIMEOUT)
        except (OSError, ValueError) as e:
            return subprocess.CompletedProcess(cmd, 1, "", "the runner could not be started: %s" % e)

    if build:
        try:
            _BUILT[str(game)] = fc.build_folder()
        except OSError as e:
            return subprocess.CompletedProcess(args, 1, "", "the runner could not be started: %s" % e)
        built = start([dotnet, "build", "SimTests", "-nologo", "-v:q", "--artifacts-path", _BUILT[str(game)]]
                      + list(fc.DOTNET_BUILD_ALONE))
        if built.returncode != 0:  # the compiler's errors are on stdout; a dotnet that has no SDK says so on stderr
            said = [line.strip() for line in ((built.stdout or "") + "\n" + (built.stderr or "")).splitlines()
                    if "error" in line.lower() or re.search(r"\bSDKs? (?:was|were) ", line)]
            return subprocess.CompletedProcess(built.args, built.returncode, built.stdout, (
                "the game's SimTests do not build: %s" % said[0] if said else
                built.stderr or "the game's SimTests do not build: dotnet gave no reason"))
    return start([dotnet, "run", NO_BUILD, "--artifacts-path", _BUILT[str(game)]] + list(fc.DOTNET_RUN_ALONE)
                 + ["--project", "SimTests", "--"] + list(args))


def _game(project_dir):
    """The runner for one command: its first call builds the game's SimTests, the rest reuse that build.

    A build takes seconds and a command may start the game many times. A call that failed is
    not counted as a build, so the next one builds again.
    """
    if _shared:  # `tried` gives many commands at once
        return _shared[0]
    built = []

    def call(*args):
        result = runner(project_dir, *((NO_BUILD,) + args if built else args))
        if result is not None and result.returncode == 0 and not built:
            built.append(True)
        return result
    return call


_shared = []  # the `_game` of `tried`, while it goes its way


def _last_line(result):
    """The last thing a failed runner said: stderr when it said anything there, else stdout."""
    for text in (result.stderr, result.stdout):
        lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
        if lines:
            return lines[-1]
    return "the runner printed nothing (exit code %s)" % result.returncode


def _game_said(result):
    """What the game said when it refused: the last line, without the runner's own start of it."""
    line = _last_line(result)
    return line[len(_GAME_REFUSED):] if line.startswith(_GAME_REFUSED) and len(line) > len(_GAME_REFUSED) else line


def _shown(line):
    """A line of the runner's output for a message: whole, or its start when it is very long."""
    return line if len(line) <= SHOWN else line[:SHOWN] + "..."


# --------------------------------------------------------------------------- shared helpers
def _stop(message):
    sys.stderr.write("STOP %s\n" % message)


def _is_game_dir(project_dir):
    """True when project_dir is a game's folder: a directory with a game.json; otherwise says so on stderr."""
    try:
        ok = Path(project_dir).is_dir()
    except (OSError, ValueError):
        ok = False
    if not ok:
        _stop("%s is not a directory, so it cannot be a game" % (project_dir,))
        return False
    try:
        ok = (Path(project_dir) / "game.json").is_file()
    except (OSError, ValueError):
        ok = False
    if not ok:
        _stop("%s is not a game folder (no game.json)" % (project_dir,))
    return ok


def _in_a_copy(project_dir):
    """True, after a STOP line, in a ticket's copy of the game.

    A copy is thrown away one day, and an experiment that was opened in it would get the number that another one gets in
    the game. Only `apply` has something to do there, and only for a pick that is in the game already (`_apply_again`).
    """
    wrong = ticket.folder_problem(project_dir)
    if wrong:
        _stop(wrong.replace("and a ticket is kept", "and an experiment is kept"))
    return wrong is not None


def _read(path):
    """Return (experiment, bytes on disk, None), or (None, None, why it cannot be used)."""
    exp, raw, error = records.read_json(path)
    if isinstance(error, FileNotFoundError):
        return None, None, "No such experiment: %s" % path
    if isinstance(error, OSError):  # it is there, so saying it is not would send the reader the wrong way
        return None, None, "%s cannot be read: %s" % (path.stem, getattr(error, "strerror", None) or error)
    if error is not None:
        return None, None, "%s is not valid JSON: %s" % (
            path.name, request_schema.two_versions(path) or "%s; %s" % (error, _FROM_GIT))
    if not isinstance(exp, dict):
        return None, None, "%s must hold a JSON object; %s" % (path.name, _FROM_GIT)
    return exp, raw, None


def _replace(path, data):
    """Put data at path in one step, so a failed write never leaves half a file.

    Nor does an interrupted one: whatever stops it, the temp file it was writing is removed.
    """
    try:
        records.write_atomic(path, data)
    except BaseException:
        try:
            path.with_name(path.name + ".tmp").unlink()
        except OSError:
            pass
        raise


def _refuse(project_dir, eid, message, data=None):
    """A C27 refusal: control.blocked, a BLOCKED line on stderr, exit code 1."""
    msg = "C27 experiment contract (P6): %s" % message
    fc.emit("control.blocked", msg, project=ticket.slug_of(project_dir), actor=fc.current_role(),
            control="C27", status="blocked", data=dict(data or {}, experiment=eid))
    sys.stderr.write("BLOCKED [C27] %s\n" % msg)
    return 1


def _builder(project_dir, what):
    """True, after a C3 refusal, when the builder role tries a command that writes."""
    if fc.current_role() != "builder":
        return False
    what = "experiment.py %s" % what
    msg = ("C3 spec change control (P1): role 'builder' may not edit experiments/ (%s). Escalate to "
           "tech-lead or the human; do not change the experiment." % what)
    fc.emit("control.blocked", msg, project=ticket.slug_of(project_dir), actor="builder", control="C3",
            status="blocked", data={"command": what})
    sys.stderr.write("BLOCKED [C3] %s%s\n" % (msg, fc.role_note()))  # a misspelt role is told so
    return True


def _not_the_person(project_dir, eid, cmd, answer=None):
    """True, after a C27 refusal, when `cmd` cannot be recorded as the person's own decision (P6)."""
    why = fc.not_the_person("%s %s" % (DECISIONS[cmd], eid if records.is_experiment_id(eid) else "an experiment"), answer, ticket.slug_of(project_dir), eid)
    if why:
        _refuse(project_dir, eid, "%s An experiment is decided on the dashboard, in the conversation or in such a terminal." % why)
    return why is not None


def _limits():
    return experiment_schema.limits_from(fc.load_studio_json())


def _status(exp):
    """The record's status in a message: "ran" in quotes, or null and the like as JSON."""
    try:
        return json.dumps(exp.get("status"))
    except (TypeError, ValueError, RecursionError):
        return "unreadable"


def _id_problems(exp, eid):
    return [] if exp.get("id") == eid else ["'id' must match the file name %s.json" % eid]


def _begin(project_dir, eid, what, expect=None, answer=None):
    """What every command on one record starts with: the folder, who asks, the file, and whether it is still what was read.

    Returns (path, experiment, bytes on disk), or None after saying why on stderr. what is the
    command as the C3 refusal names it ("approve E-0001"); None for a command that only reads. expect: the --expect above.
    """
    if not _is_game_dir(project_dir):  # first: a folder that is no game has no roles and no records
        return None
    if what is not None:
        cmd = what.split(" ")[0]
        if (_builder(project_dir, what) or (cmd in DECISIONS and _not_the_person(project_dir, eid, cmd, answer))
                or (cmd != "apply" and _in_a_copy(project_dir))):
            return None
    path = experiment_schema.path_for(project_dir, eid)
    if path is None:
        _stop("%r is not an experiment id. Use the form E-0001." % (eid,))
        return None
    exp, raw, problem = _read(path)
    if problem:
        _stop(problem)
        return None
    return None if _read_before(project_dir, eid, exp, expect) else (path, exp, raw)


def _read_before(project_dir, eid, exp, expect):
    """True, after a C27 refusal, when the record says something else than the person has read."""
    if expect is None or expect == _fingerprint(exp):
        return False
    _refuse(project_dir, eid, "%s was not changed: it says something else since it was read. Read it again, then decide." % eid)
    return True


def _fingerprint(exp):
    try:
        return records.fingerprint(exp)
    except (TypeError, ValueError, RecursionError):
        return None


def _write(path, exp, eid, not_done):
    """Write the record. True when written; otherwise a STOP line (`E-0001 was not approved: ...`)."""
    try:
        _replace(path, records.request_bytes(exp))
    except (OSError, ValueError, RecursionError) as e:
        _stop("%s %s: cannot write the record: %s" % (eid, not_done, e))
        return False
    return True


def _cut(error):
    """What ended a command that is no ordinary failure, for its STOP line."""
    return STOPPED if isinstance(error, KeyboardInterrupt) else "stopped by %s" % error.__class__.__name__


def _count(n, noun):
    return "%d %s%s" % (n, noun, "" if n == 1 else "s")


def _variant_ids(exp):
    return [v["id"] for v in exp["variants"]]


def tuning_bytes(values):
    """A set of tuning values as the game reads them: sorted names, one per line."""
    return (json.dumps(dict(sorted(values.items())), indent=2) + "\n").encode("utf-8")


def _pin_problem(exp, replan, rerun):
    """Why a record that has run is not the one that was approved and run; None when it is.

    `approve` stores the plan's digest as `approved_plan`; `run` stores it again as
    `results.plan`, with the digest of the rows as `results.digest`. The digests are the
    schema's, and check C27 holds a record to the same three. replan and rerun say what to
    do about a changed plan and about a table that is not this plan's.
    """
    plan, results = experiment_schema.plan_digest(exp), exp.get("results")
    if plan is None or exp.get("approved_plan") != plan:
        return "the plan changed after it was approved; %s" % replan
    if not isinstance(results, dict) or results.get("plan") != plan:
        return "the results no longer match the plan; %s" % rerun
    if results.get("digest") is None or results.get("digest") != experiment_schema.rows_digest(results.get("rows")):
        return "the results table was edited by hand; %s" % rerun
    return None


# --------------------------------------------------------------------------- new
def next_id(project_dir):
    """The next free experiment id, or None when E-9999 is taken. A number that a ticket or the log still names is not free."""
    try:
        used = [p.stem for p in (Path(project_dir) / "experiments").glob("E-*.json")]
    except OSError:
        used = []
    used += [records.split_front_matter(text)[0].get("experiment_ref")
             for text in request_schema.read_tickets(project_dir).values() if isinstance(text, str)]
    number = max([int(eid[2:]) for eid in used + ticket.logged_ids(project_dir, "experiment") if records.is_experiment_id(eid)], default=0) + 1
    return "E-%04d" % number if number <= LAST_NUMBER else None


def _whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _game_values(call, purpose="read the game's values"):
    """Ask the runner what this game can tune and count. call is the command's `_game`.

    Returns (defaults, counters, None), or (None, None, why not) for the STOP line. A game may
    have nothing yet that can be tuned or counted: that is an answer too.
    """
    result = call("--tuning-defaults")
    if result is None:
        return None, None, _NO_DOTNET % purpose
    if result.returncode != 0:
        return None, None, "cannot read the game's values: %s" % _last_line(result)
    for line in (result.stdout or "").splitlines():  # a build may print lines of its own first
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            said = json.loads(line)
        except (ValueError, RecursionError):
            continue
        defaults, counters = said.get("defaults"), said.get("counters")
        if (isinstance(defaults, dict) and all(_whole(v) for v in defaults.values())
                and isinstance(counters, list) and all(isinstance(c, str) for c in counters)):
            return dict(sorted(defaults.items())), counters, None
    return None, None, ("cannot read the game's values: `--tuning-defaults` printed no line of the form "
                        "{\"defaults\": {name: whole number}, \"counters\": [names]}")


def _tuning_file_values(project_dir, defaults):
    """The game's tuning file as (values, None); ({}, None) when there is none; (None, why) when unusable.

    A ticket may take a number out of the game that an applied pick still names: `apply` wrote all of them. The game then
    refuses its own file, and the answer names the command that puts that right (`_apply_again`).
    """
    values, wrong = experiment_schema.read_tuning(project_dir)
    if wrong:
        return None, wrong[0]
    gone = sorted(set(values or {}) - set(defaults))
    if not gone:
        return values or {}, None
    wrong = experiment_schema.tuning_problems(project_dir, _limits())
    if wrong:  # no experiment left the file like this, and `apply` would not take it either
        return None, wrong[0]
    return None, ("tuning.json names %s, which the game does not have any more; run `%s` once more: it leaves that out and "
                  "keeps the other values" % (", ".join(gone), experiment_schema.command(
                      project_dir, "apply %s" % experiment_schema.last_applied_id(project_dir))))


def _values_turn(project_dir):
    """The turn at the game's own values (the tuning file, the sample tape, the number of an apply), to hold in a `with`.

    `apply` has it from its first look to its last write: it writes the tuning file first and the record last, with two
    runs of the game between, and puts the file back when a step fails. Whoever reads the game's values takes it for
    the moment of reading, never while the game runs. Raises records.Busy. A game with no experiments/ folder has no
    pick to wait for.
    """
    edir = Path(project_dir) / "experiments"
    return records.locked(edir / "tuning.json") if edir.is_dir() else contextlib.nullcontext()


def _differences(eid, was, now):
    """How the game's values `now` differ from those the experiment was opened with: one phrase for each name."""
    changed = []
    for name in sorted(set(was) | set(now)):
        if name not in was:
            changed.append("%s is %d now, was not one of this game's values when %s was opened" % (name, now[name], eid))
        elif name not in now:
            changed.append("%s is not one of this game's values now, was %d when %s was opened" % (name, was[name], eid))
        elif now[name] != was[name]:
            changed.append("%s is %d now, was %d when %s was opened" % (name, now[name], was[name], eid))
    return changed


def _changed(project_dir, eid, doing, changed, wrong, advice):
    """The refusal (1) of an experiment that was opened with other values than the game has now.

    wrong is what C27 says about the tuning file, [] when nothing is. A file that was edited by hand, or an `apply` that
    was cut off, is put right first: then the values may be the old ones again, and nothing has to be given up.
    """
    if wrong:
        advice = "First put the game's values in order, then try again: %s" % wrong[0]
    return _refuse(project_dir, eid, "%s cannot %s: the game's values changed after it was opened: %s. %s"
                   % (eid, doing, "; ".join(changed), advice), {"changed": changed})


def _stale(project_dir, eid, exp, call, doing, advice, purpose="read the game's values", applying=False):
    """None when the game's values are still the record's baseline; otherwise the refusal (1).

    An experiment compares its variants with the values the game had when it was opened, and
    applying one writes that baseline with the winner over it. Once another experiment has
    been applied the baseline is history: a table against it says nothing about the game as
    it is, and applying it would undo the other winner. doing names the command ("be run").

    `applying` is for `apply`, which has its turn at the game's values already. This experiment's own pick in the file
    is then what an earlier `apply` left there when it was killed. It is no change: what the file held before it counts.
    """
    defaults, _, problem = _game_values(call, purpose)
    wrong = []
    if problem is None:
        with contextlib.nullcontext() if applying else _values_turn(project_dir):
            shipped, problem = _tuning_file_values(project_dir, defaults)
            if problem is None:
                wrong = experiment_schema.tuning_problems(project_dir, _limits())
    if problem is not None:
        _stop(problem)
        return 1
    if applying and experiment_schema.half_applied(exp, shipped):
        shipped, wrong = experiment_schema.last_applied(project_dir), []
    changed = _differences(eid, exp["baseline"], dict(defaults, **shipped))
    return _changed(project_dir, eid, doing, changed, wrong, advice) if changed else None


def _late(project_dir, eid, exp, doing):
    """None, or the refusal (1) when the game's files already say what `decide` would say later: another pick went in since.

    For the commands before `decide`, which do not start the game: what can no longer be picked is not played either.
    """
    with _values_turn(project_dir):
        tuning = experiment_schema.read_tuning(project_dir)[0]
        wrong = experiment_schema.tuning_problems(project_dir, _limits())
    if not experiment_schema.values_changed(exp, tuning):
        return None
    changed = _differences(eid, exp["baseline"], dict(exp["baseline"], **tuning))
    return _changed(project_dir, eid, doing, changed, wrong, _ABANDON)


def _mend(project_dir, name):
    """What has to be done with a broken record that `abandon` cannot take out of the way; None when it can.

    name is how `open_problems` calls it: its id, or its file name when that is no id.
    """
    exp = experiment_schema.load_all(project_dir).get(name)
    if exp is None:  # nobody reads that file: a copy of a record, say
        return "must be deleted or given its right name"
    if not isinstance(exp, dict):  # the reason why it cannot be read
        return "must be made readable" if exp.startswith(("cannot read", "not valid JSON: git")) else \
            "must be put back from version control (or deleted, when it was never saved there)"
    if exp.get("applied") is not None:
        return "must be put back from version control"
    if exp.get("id") != name or experiment_schema.validate(dict(exp, status="abandoned", decision=None, ticket=None)):
        return "must be corrected in experiments/%s.json" % name
    return None


def new_experiment(project_dir, ask, request_ref=None):
    """Write a draft and return its id, or None when it cannot be written.

    request_ref names the request the experiment answers; it must be one of the game's.
    """
    if not _is_game_dir(project_dir):
        return None
    if _builder(project_dir, "new") or _in_a_copy(project_dir):
        return None
    if not isinstance(ask, str) or not ask.strip():
        _stop("--ask must hold the person's question")
        return None
    if request_ref is not None:
        if not records.is_request_id(request_ref):
            _stop("--request-ref must be a request id like R-0001")
            return None
        missing = _request_problems(project_dir, request_ref)
        if missing:
            _stop(missing[0])
            return None
    # A record that is broken and not abandoned is fixed or abandoned first, tuning file or not: it
    # may be the one whose values the game plays, and then nobody can say what the baseline is.
    broken = experiment_schema.open_problems(project_dir, _limits())
    if broken:
        name, _, what = broken[0].partition(": ")
        mend = _mend(project_dir, name)
        if mend is None:
            _stop("%s must be fixed or abandoned before a new experiment can be opened: %s" % (name, what))
        else:
            _stop("%s %s before a new experiment can be opened: %s" % (name, mend, what))
        return None
    question = records.one_line(ask)
    defaults, counters, problem = _game_values(_game(project_dir))
    if problem is None and not defaults:
        problem = "this game has no number yet that can be changed, so there is nothing to try out; ask for one with /request"
    elif problem is None and not counters:
        problem = "this game counts nothing yet, so nothing can be measured; ask for a counter with /request"
    if problem is None:
        try:
            with _values_turn(project_dir):
                # The baseline is the game's values, and a tuning file is the game's values only when an
                # experiment left it there: a hand edit must not become what the next experiment starts from.
                found = experiment_schema.tuning_problems(project_dir, _limits())
                shipped, problem = _tuning_file_values(project_dir, defaults)
            if found or problem:
                problem = "the game's values cannot be a baseline: %s" % (found + [problem])[0]
        except records.Busy as e:
            problem = "no experiment was opened: %s" % e
    if problem is None:
        draft = {"id": "E-0000", "status": "draft", "question": question, "request_ref": request_ref,
                 "baseline": dict(sorted(dict(defaults, **shipped).items())), "counters": counters, "variants": [],
                 "fixed": {"seeds": list(DEFAULT_SEEDS), "ticks": DEFAULT_TICKS}, "measures": [],
                 "results": None, "shortlist": [], "decision": None, "ticket": None, "applied": None}
        faults = experiment_schema.validate(draft)  # a draft is never born invalid
        if any("'question'" in fault for fault in faults):
            problem = "--ask must be plain text: a question with a control character in it cannot be recorded"
        elif faults:
            problem = "cannot read the game's values: %s" % "; ".join(faults)
    if problem is not None:
        _stop(problem)
        return None
    edir = Path(project_dir) / "experiments"
    for _ in range(5):  # another writer may take the id between choosing it and writing it
        eid = next_id(project_dir)
        if eid is None:
            _stop("E-%04d is taken, so there is no experiment id left" % LAST_NUMBER)
            return None
        draft["id"] = eid
        try:
            if not edir.is_dir():
                edir.mkdir(parents=True, exist_ok=True)
                (edir / ".gdignore").touch()  # the folder is not the game: this file keeps Godot out of it
            records.write_new(edir / (eid + ".json"), records.request_bytes(draft))
        except FileExistsError:
            if not edir.is_dir():
                _stop("%s is not a directory, so the experiment cannot be written" % edir)
                return None
            continue
        except OSError as e:
            _stop("cannot write %s: %s" % (edir / (eid + ".json"), e))
            return None
        data = {"experiment": eid, "question": question}
        if request_ref is not None:
            data["request"] = request_ref
        fc.emit("experiment.created", "%s: %s" % (eid, question), project=ticket.slug_of(project_dir),
                actor=fc.current_role(), data=data)
        return eid
    _stop("could not find a free experiment id in %s" % edir)
    return None


def _waiting_note(project_dir, eid):
    """What `new` adds while a pick was decided for and is not in the game yet, else None.

    The new experiment starts from the game without that pick. As soon as it goes in, the new one can be decided no more.
    """
    tuning, limits = experiment_schema.read_tuning(project_dir)[0], _limits()
    waiting = ["%s (%s, %s)" % (other, exp["decision"]["choice"], exp["ticket"])
               for other, exp in sorted(experiment_schema.load_all(project_dir).items())
               if isinstance(exp, dict) and exp.get("status") == "decided" and exp.get("ticket") is not None
               and exp.get("applied") is None and not experiment_schema.record_faults(other, exp, limits)
               and not experiment_schema.values_changed(exp, tuning)]  # else it can go in no more
    if not waiting:
        return None
    return ("note: decided and not in the game yet: %s. %s was opened without it and can no longer be decided once such a "
            "pick goes in. Tell the person, and ask whether that pick shall go in first and this one be opened after it."
            % (", ".join(waiting), eid))


# --------------------------------------------------------------------------- check, approve
def _not_a_draft(exp):
    """Why a record with this status cannot be approved."""
    return "it is already approved" if exp.get("status") == "approved" else \
        "its status is %s and only a draft can be approved" % _status(exp)


def _request_problems(project_dir, request_ref):
    """Why the request a record says it answers cannot be the one: it is not in the game's requests/ folder."""
    if request_ref is None or not experiment_schema.missing_request(project_dir, request_ref):
        return []
    return ["request_ref %s does not exist" % (request_ref,)]


def _approval_problems(project_dir, eid, exp, limits):
    problems = experiment_schema.ready_problems(exp, limits) + _id_problems(exp, eid)
    if not problems:  # a request_ref that is no id is already one of them
        problems = _request_problems(project_dir, exp.get("request_ref"))
    return problems


def _last_refusal(events, eid):
    """The event in which this experiment was refused last, or None when it never was, or when `check` found it mended since."""
    last = next((e for e in reversed(events) if e.get("type") in ("experiment.refused", "experiment.mended")
                 and isinstance(e.get("data"), dict) and e["data"].get("experiment") == eid and "choice" not in e["data"]), None)  # that is a pick
    return last if last and last["type"] == "experiment.refused" else None


def refusal(events, eid, exp):
    """The same, but only while the plan is still the one that was refused. events: those of the game."""
    last = _last_refusal(events, eid)
    return last if last and last["data"].get("plan") == _fingerprint(exp) else None


def _refused_before(project_dir, eid):
    slug = ticket.slug_of(project_dir)
    return _last_refusal([e for e in fc.read_log(tool_calls=False, quietly=True)[0] if e.get("project") == slug], eid)


def _game_takes(project_dir, eid, exp):
    """Would the game run this plan? What it refuses is said on stderr, and written down once for each plan."""
    said = io.StringIO()
    try:
        with contextlib.redirect_stderr(said):
            takes = _asked_game(project_dir, eid, exp)
    finally:
        sys.stderr.write(said.getvalue())
    before = None if takes else _refused_before(project_dir, eid)
    if not takes and not (before and before["data"].get("plan") == _fingerprint(exp)):
        why = records.one_line(" ".join(re.sub(r"^(PROBLEM \S+: |STOP |BLOCKED \[C27\] [^:]*: (E-\d+ cannot be approved: )?)", "", line) for line in said.getvalue().splitlines()))
        fc.emit("experiment.refused", "%s was not approved: %s" % (eid, why), project=ticket.slug_of(project_dir), actor=fc.current_role(),
                data={"experiment": eid, "plan": _fingerprint(exp), "reason": why, "changed": _ABANDON in why})
    return takes


def _asked_game(project_dir, eid, exp):
    # The game's values can change between `new` and `approve`: the human would say yes to a
    # comparison against values the game no longer has.
    call, accepts = _game(project_dir), "check that the game accepts the values"
    if _stale(project_dir, eid, exp, call, "be approved", _ABANDON, accepts) is not None:
        return False
    refused, problem = _game_refusals(call, exp)
    if problem is not None:
        _stop(problem)
        return False
    for line in refused:
        sys.stderr.write("PROBLEM %s: %s\n" % (eid, line))
    return not refused


def check(project_dir, eid=None):
    """With no id: the game's experiments against the contract. With an id: can it be approved.

    The contract is experiment_schema.contract_problems, the list check C27 reports: this
    tool has no rules of its own about it.
    """
    limits = _limits()
    if eid is not None:
        found = _begin(project_dir, eid, None)
        if found is None:
            return 1
        exp = found[1]
        if exp.get("status") != "draft":
            print("PROBLEM %s: cannot be approved: %s" % (eid, _not_a_draft(exp)))
            return 1
        problems = _approval_problems(project_dir, eid, exp, limits)
        for p in problems:
            print("PROBLEM %s: %s" % (eid, p))
        if not problems and _refused_before(project_dir, eid):  # then the shape says too little: the person would run into it again
            if not _game_takes(project_dir, eid, exp):
                return 1
            fc.emit("experiment.mended", "%s: the game takes the plan now" % eid, project=ticket.slug_of(project_dir),
                    actor=fc.current_role(), data={"experiment": eid})
        if not problems:
            print("%s: ready to approve" % eid)
        return 1 if problems else 0
    if not _is_game_dir(project_dir):
        return 1
    problems = experiment_schema.contract_problems(project_dir, limits)[0]
    for p in problems:
        print("PROBLEM %s" % p)
    for eid, exp in sorted(experiment_schema.load_all(project_dir).items()):
        if not isinstance(exp, dict) or exp.get("status") != "draft":
            continue
        n = len(_approval_problems(project_dir, eid, exp, limits))
        print("DRAFT %s: %s" % (eid, "ready to approve" if not n else "not ready to approve (%s missing); run `%s` for "
                                "details" % (_count(n, "thing"), experiment_schema.command(project_dir, "check %s" % eid))))
    if not problems:
        print("experiments ok")
    return 1 if problems else 0


def _row_label(variant):
    return variant if variant == experiment_schema.CURRENT else "variant %s" % variant


def _measure_call(call, tmp, exp, variant, seeds, ticks):
    """Start the game once with one row's full values. Returns (the values, the runner's result)."""
    values = experiment_schema.full_values(exp, variant)
    tuning = Path(tmp) / ("%s.json" % variant)
    tuning.write_bytes(tuning_bytes(values))
    return values, call("--measure", "--seeds=%s" % ",".join(str(seed) for seed in seeds), "--ticks=%d" % ticks,
                        "--tuning=%s" % tuning)


def _game_refusals(call, exp):
    """Ask the game whether it can run with the current values and with each variant's. call is the command's `_game`.

    One short run each: the first seed, the fewest steps a record may ask for. Returns
    (what the game refused, None), or (None, why it could not be asked) for the STOP line.
    The schema knows the names and that the numbers are whole; only the game knows that a
    paddle cannot have speed 0.
    """
    refused = []
    with tempfile.TemporaryDirectory(prefix="studio-experiment-", ignore_cleanup_errors=True) as tmp:
        for variant in [experiment_schema.CURRENT] + _variant_ids(exp):
            result = _measure_call(call, tmp, exp, variant, exp["fixed"]["seeds"][:1], experiment_schema.MIN_TICKS)[1]
            if result is None:
                return None, _NO_DOTNET % "check that the game accepts the values"
            if result.returncode != 0:
                refused.append("%s: %s" % (_row_label(variant), _game_said(result)))
    return refused, None


def approve(project_dir, eid, expect=None):
    """Return 0 when approved, 1 when refused. A refusal writes nothing."""
    found = _begin(project_dir, eid, "approve %s" % (eid,), expect)
    if found is None:
        return 1
    path, exp, _ = found
    if exp.get("status") != "draft":
        return _refuse(project_dir, eid, "%s cannot be approved: %s" % (eid, _not_a_draft(exp)),
                       {"status": exp.get("status")})
    problems = _approval_problems(project_dir, eid, exp, _limits())
    if problems:
        return _refuse(project_dir, eid, "%s cannot be approved: %s" % (eid, "; ".join(problems)),
                       {"problems": problems})
    if not _game_takes(project_dir, eid, exp):
        return 1
    # The digest pins what the human said yes to: `run` plays that plan and no other.
    if not _write(path, dict(exp, status="approved", approved_plan=experiment_schema.plan_digest(exp)), eid,
                  "was not approved"):
        return 1
    ids = _variant_ids(exp)
    fc.emit("experiment.approved", "%s approved: %s" % (eid, _count(len(ids), "variant")),
            project=ticket.slug_of(project_dir), actor=fc.current_role(), data={"experiment": eid, "variants": ids})
    print("%s: approved" % eid)
    return 0


# --------------------------------------------------------------------------- run
def _parse_measures(stdout, seeds, needed):
    """The counters of each seed from the runner's MEASURE lines: ({seed: {counter: n}}, None).

    Only lines that start with MEASURE are read; a build may print others. (None, why) when
    a line cannot be read or says a thing twice, a seed has no line or more than one, a line
    is for a seed that was not asked for, or a line lacks a counter a measure reads. So too
    when one begins in the middle of a line: something was printed in front of it.
    """
    by_seed = {}
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("MEASURE "):
            if "MEASURE seed=" in line:
                return None, "cannot read the line: %s" % _shown(line)
            continue
        fields = {}
        for token in line.split()[1:]:
            m = _MEASURE_FIELD.fullmatch(token)
            if m is None:
                return None, "cannot read the line: %s" % _shown(line)
            if m.group(1) in fields:
                return None, "a MEASURE line gives %s more than once: %s" % (m.group(1), _shown(line))
            try:
                fields[m.group(1)] = int(m.group(2))
            except ValueError:  # more digits than Python turns into a number
                return None, "cannot read the line: %s" % _shown(line)
        if "seed" not in fields:
            return None, "cannot read the line: %s" % _shown(line)
        seed = fields.pop("seed")
        if seed not in seeds:
            return None, "a MEASURE line for seed %d, which was not asked for" % seed
        if seed in by_seed:
            return None, "seed %d has more than one MEASURE line" % seed
        by_seed[seed] = fields
    for seed in seeds:
        if seed not in by_seed:
            return None, "no MEASURE line for seed %d" % seed
        for counter in needed:
            if counter not in by_seed[seed]:
                return None, "the MEASURE line for seed %d has no %s" % (seed, counter)
    return by_seed, None


def _measure(measure, counters):
    """One measure of one seed's counters; None for a ratio whose second counter is 0."""
    got = [counters[name] for name in measure["of"]]
    if measure["kind"] == "ratio":
        return got[0] / got[1] if got[1] else None
    if measure["kind"] == "gap":
        return abs(got[0] - got[1])
    return got[0]


def _averages(measures, by_seed, seeds):
    """Each measure averaged over the seeds and rounded to 2 places: ({name: number}, {name: seeds left out}, None).

    A run in which a ratio's second counter stayed 0 has no ratio, and is left out of its average. Counted as 0 it made the
    longest rallies the shortest: nobody scores in them. A ratio that no run has is 0, with every seed left out.

    (None, None, why) when a counter is so large that the average is no number a record can hold.
    """
    averages, left_out = {}, {}
    for measure in measures:
        try:
            each = [(seed, _measure(measure, by_seed[seed])) for seed in seeds]
            got = [value for _, value in each if value is not None]
            average = round(sum(got) / len(got), 2) if got else 0
        except OverflowError:
            average = math.inf
        if not math.isfinite(average):
            return None, None, "measure %s is too large a number to record" % measure["name"]
        averages[measure["name"]] = average
        if len(got) < len(seeds):
            left_out[measure["name"]] = [seed for seed, value in each if value is None]
    return averages, left_out, None


def _left_out_lines(measures, by_seed, variant, left_out):
    """What to say below the table about each average that some runs of this row are no part of."""
    lines = []
    for measure in measures:
        seeds = left_out.get(measure["name"])
        if seeds:
            first, second = measure["of"]
            least = min(by_seed[seed][first] for seed in seeds)
            lines.append("%s: %s leaves out %s of %s, in which %s stayed 0 (%s there: at least %d)" % (
                variant, measure["name"], "all" if len(seeds) == len(by_seed) else len(seeds),
                _count(len(by_seed), "run"), second, first, least))
    return lines


def _table(exp, rows):
    """The results as lines of text: the variant, each value any variant changes, each measure.

    A ratio that not one run has is shown as `-`: the 0 in the record is no number of hits.
    """
    changed, names = experiment_schema.columns(exp)
    cells, runs = [["variant"] + changed + names], len(exp["fixed"]["seeds"])
    for row in rows:
        cells.append([row["variant"]] + [str(row["values"][name]) for name in changed]
                     + ["-" if row.get("left_out", {}).get(name) == runs else "%.2f" % row["measures"][name]
                        for name in names])
    widths = [max(len(line[i]) for line in cells) for i in range(len(cells[0]))]
    return ["  ".join([line[0].ljust(widths[0])] + [cell.rjust(width) for cell, width in zip(line[1:], widths[1:])])
            for line in cells]


def run(project_dir, eid):
    """Play the current values and every variant, write the table. Returns 0, or 1 and nothing written."""
    found = _begin(project_dir, eid, "run %s" % (eid,))
    if found is None:
        return 1
    path, exp, _ = found
    status = exp.get("status")
    if status not in ("approved", "ran"):
        why = "its status is %s; approve it first" % _status(exp) if status == "draft" else \
            "its status is %s and only an approved experiment can be run" % _status(exp)
        return _refuse(project_dir, eid, "%s cannot be run: %s" % (eid, why), {"status": status})
    # The plan as it was approved: a rerun starts from there, whatever the last table holds.
    plan = dict(exp, status="approved", results=None, shortlist=[])
    problems = experiment_schema.validate(plan, _limits()) + _id_problems(exp, eid)
    if problems:
        return _refuse(project_dir, eid, "%s cannot be run: %s" % (eid, "; ".join(problems)), {"problems": problems})
    pinned = experiment_schema.plan_digest(exp)
    if pinned is None or exp.get("approved_plan") != pinned:
        return _refuse(project_dir, eid, "%s cannot be run: the plan changed after it was approved; %s" % (eid, _REPLAN))
    call = _game(project_dir)
    refused = _stale(project_dir, eid, exp, call, "be run", _ABANDON, "run the game")
    if refused is not None:
        return refused
    seeds, ticks, measures = exp["fixed"]["seeds"], exp["fixed"]["ticks"], exp["measures"]
    needed = sorted({name for m in measures for name in m["of"]})
    rows, notes = [], []
    with tempfile.TemporaryDirectory(prefix="studio-experiment-", ignore_cleanup_errors=True) as tmp:
        for variant in [experiment_schema.CURRENT] + _variant_ids(exp):
            label = _row_label(variant)
            values, result = _measure_call(call, tmp, exp, variant, seeds, ticks)
            if result is None:
                _stop(_NO_DOTNET % "run the game")
                return 1
            if result.returncode != 0:
                _stop("%s did not run: %s: %s" % (eid, label, _last_line(result)))
                return 1
            by_seed, problem = _parse_measures(result.stdout, seeds, needed)
            if problem is None:
                averages, left_out, problem = _averages(measures, by_seed, seeds)
            if problem:
                _stop("%s did not run: %s: %s" % (eid, label, problem))
                return 1
            row = {"variant": variant, "values": values, "measures": averages}
            if left_out:  # the record says of every average how many runs it lacks
                row["left_out"] = {name: len(which) for name, which in left_out.items()}
                notes += _left_out_lines(measures, by_seed, variant, left_out)
            rows.append(row)
    # The table is pinned to the plan it was run from, and to itself: what is shortlisted,
    # decided and applied later is this table and no edited one.
    results = {"rows": rows, "plan": pinned, "digest": experiment_schema.rows_digest(rows)}
    if not _write(path, dict(plan, status="ran", results=results), eid, "did not run"):
        return 1
    ids = _variant_ids(exp)
    summary = "%s: ran %s over %s" % (eid, _count(len(ids), "variant"), _count(len(seeds), "seed"))
    fc.emit("experiment.ran", summary, project=ticket.slug_of(project_dir), actor=fc.current_role(),
            data={"experiment": eid, "variants": ids, "seeds": len(seeds), "ticks": ticks})
    for line in _table(exp, rows) + notes:
        print(line)
    print(summary)
    return 0


# --------------------------------------------------------------------------- shortlist, play-file
def _ran_only(project_dir, eid, exp, doing, done):
    """None when the record has run, is valid and is its file's own; otherwise the C27 refusal (1).

    doing and done name the command in a message: "be decided", "decided".
    """
    status = exp.get("status")
    if status != "ran":
        if status in ("draft", "approved"):
            why = "its status is %s; run it first" % _status(exp)
        elif status == "decided" and done == "decided":
            why = "it is already decided"
        else:
            why = "its status is %s and only an experiment that has run can be %s" % (_status(exp), done)
        return _refuse(project_dir, eid, "%s cannot %s: %s" % (eid, doing, why), {"status": status})
    problems = experiment_schema.validate(exp, _limits()) + _id_problems(exp, eid)
    if problems:
        return _refuse(project_dir, eid, "%s cannot %s: %s" % (eid, doing, "; ".join(problems)), {"problems": problems})
    why = _pin_problem(exp, _REPLAN, "run it again")
    if why:
        return _refuse(project_dir, eid, "%s cannot %s: %s" % (eid, doing, why))
    return None


def shortlist(project_dir, eid, variants):
    """Replace the shortlist with these variants. Returns 0, or 1 when refused."""
    found = _begin(project_dir, eid, "shortlist %s" % (eid,))
    if found is None:
        return 1
    path, exp, _ = found
    # The record is judged with the new list in place: the schema says what a shortlist may
    # hold and how long it may be, and the list being replaced no longer matters.
    candidate = dict(exp, shortlist=list(variants))
    refused = _ran_only(project_dir, eid, candidate, "be shortlisted", "shortlisted")
    if refused is None:
        refused = _late(project_dir, eid, exp, "be shortlisted")
    if refused is not None:
        return refused
    if not _write(path, candidate, eid, "was not shortlisted"):
        return 1
    print("%s: shortlist %s" % (eid, ", ".join(variants)))
    return 0


def play_file(project_dir, eid, variant):
    """Write a shortlisted variant's full values where a playtest can read them; print the path and how to play them."""
    found = _begin(project_dir, eid, "play-file %s" % (eid,))
    if found is None:
        return 1
    exp = found[1]
    refused = _ran_only(project_dir, eid, exp, "be played", "played")
    if refused is None:
        refused = _late(project_dir, eid, exp, "be played")
    if refused is not None:
        return refused
    if variant not in exp["shortlist"]:
        return _refuse(project_dir, eid, "%s: %r is not on the shortlist; shortlist it first" % (eid, variant),
                       {"variant": variant})
    game = Path(project_dir).resolve()
    path = game / ".studio" / "play" / ("%s-%s.json" % (eid, variant))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        _replace(path, tuning_bytes(experiment_schema.full_values(exp, variant)))
    except OSError as e:
        _stop("%s: cannot write %s: %s" % (eid, path, e))
        return 1
    print(path)
    print("Play it: python %s play %s --tuning %s --variant %s/%s" % (
        fc.typed(Path(__file__).resolve().parent / "godot_run.py"), fc.typed(game), fc.typed(path), eid, variant))
    return 0


# --------------------------------------------------------------------------- decide
def _ticket_names(project_dir):
    try:
        return {p.name for p in (Path(project_dir) / "tickets").glob("T-*.md")}
    except OSError:
        return set()


def _ticket_text(project_dir, name):
    return records.read_text(Path(project_dir) / "tickets" / name)


def _remove_tickets(project_dir, eid, names):
    """Remove the named ticket files that name this experiment. Returns (removed ids, what could not be).

    The file is read first: a ticket that names another experiment, or none, is someone
    else's and stays, whatever name was asked for.
    """
    removed, left = [], []
    for name in sorted(names):
        tpath = Path(project_dir) / "tickets" / name
        try:
            meta = ticket.split_front_matter(_ticket_text(project_dir, name))[0]
            if meta.get("experiment_ref") != eid:
                continue  # someone else's ticket, written meanwhile
            tpath.unlink()
            removed.append(tpath.stem)
        except FileNotFoundError:
            continue  # not there, so there is nothing to remove
        except OSError as e:
            left.append("tickets/%s could not be removed (%s); delete it by hand." % (name, getattr(e, "strerror", None) or e))
    return removed, left


def _apply_ticket(eid, exp, variant):
    """The ticket that applies a variant, as keyword arguments for ticket.new_ticket."""
    return dict(title="Apply %s variant %s" % (eid, variant), kind="tuning", experiment_ref=eid,
                acceptance=["- [ ] " + line for line in experiment_schema.criteria(exp, variant)],
                out_of_scope=["- Any value %s variant %s does not change." % (eid, variant)])


def _request_part(project_dir, exp):
    """The game map part of the request this experiment answers, or "" when there is none.

    Never a reason to stop: no request, a request that cannot be read, or one with no usable
    part all give "", and the ticket is then written without a `part:` line.
    """
    path = request_schema.path_for(project_dir, exp.get("request_ref"))
    if path is None:
        return ""
    req = records.read_json(path)[0]
    part = req.get("part") if isinstance(req, dict) else None
    return part if catalog_schema._slug(part) else ""


def _open_tickets(project_dir, eid):
    """The unfinished tickets that name this experiment: [(id, text)], lowest id first."""
    found = []
    for name in sorted(_ticket_names(project_dir)):
        tid = name[:-len(".md")]
        if not records.is_ticket_id(tid):
            continue
        try:
            text = _ticket_text(project_dir, name)
        except OSError:
            continue
        meta = ticket.split_front_matter(text)[0]
        if meta.get("experiment_ref") == eid and meta.get("stage", "backlog") not in ticket.FINISHED_STAGES:
            found.append((tid, text))
    return found


def _clear_tickets(project_dir, eid, exp):
    """Remove the apply tickets that a killed `decide` left behind, before `none` is recorded. Returns the lines about it.

    Such a ticket names this experiment, lies in backlog and still says word for word what one of the variants changes.
    Any other one is not this tool's to delete: C27 reports it, and says what can be done.
    """
    names = [tid + ".md" for tid, text in _open_tickets(project_dir, eid)
             if ticket.split_front_matter(text)[0].get("stage", "backlog") == "backlog"
             and any(experiment_schema.describes(text, exp, variant) for variant in _variant_ids(exp))]
    removed, left = _remove_tickets(project_dir, eid, names)
    if removed or left:
        fc.emit("experiment.ticket_failed", "%s: decided for none, so the ticket that a cut off decide had left is not kept"
                % eid, project=ticket.slug_of(project_dir), actor=fc.current_role(), status="fail",
                data={"experiment": eid, "error": "an earlier decide was cut off", "removed": removed, "not_undone": left})
    return ["%s: removed %s, which a decide that was cut off had left behind" % (eid, tid) for tid in removed] + [
        "%s: %s" % (eid, line) for line in left]


def _ticket_and_record(project_dir, eid, exp, raw, variant, path, record, doing, not_done):
    """Write the record together with the ticket that applies `variant`: both, or neither.

    raw is what the record's file holds now, record(ticket id) gives the record to write;
    variant None means no ticket. doing and not_done name the command in a message: "be
    decided", "was not decided".

    An unfinished ticket that already names the experiment is what an earlier command left
    when it was killed between the two writes. It is used when it describes this variant;
    otherwise the command is refused. A second ticket is never created.

    Whatever stops the two writes, an error or Ctrl-C, the record is what it was, the ticket
    this call created is removed again, experiment.ticket_failed takes back the
    ticket.created already in the log, and what is neither is raised again.

    Returns (None, ticket id, True when it was created, the record's bytes), or
    (the exit code, None, False, None) after saying why on stderr.
    """
    def refuse(why, ids):
        return _refuse(project_dir, eid, "%s cannot %s: %s" % (eid, doing, why), {"tickets": ids, "variant": variant})

    tid, created, step, expected = None, False, "ticket", (Exception, SystemExit)
    before = _ticket_names(project_dir)
    try:
        if variant is not None:
            there = _open_tickets(project_dir, eid)
            ids = [found for found, _ in there]
            if len(there) > 1:
                return refuse("more than one unfinished ticket names %s as its experiment_ref (%s); delete all but one"
                              % (eid, ", ".join(ids)), ids), None, False, None
            if there and not experiment_schema.describes(there[0][1], exp, variant):
                return refuse("%s already names %s as its experiment_ref and does not describe variant %s; delete "
                              "tickets/%s.md" % (ids[0], eid, variant, ids[0]), ids), None, False, None
            if there:
                tid = ids[0]
            else:
                kwargs = _apply_ticket(eid, exp, variant)
                part = _request_part(project_dir, exp)
                if part:  # the work came from a part of the game map, so the ticket says which
                    kwargs["part"] = part
                tid = ticket.new_ticket(project_dir, **kwargs)
                created = True
        step, expected = "record", (OSError, ValueError, RecursionError)
        data = records.request_bytes(record(tid))
        _replace(path, data)
    except BaseException as e:
        back = ["%s could not be put back; restore it by hand." % line for line in _put_back([(path, raw)], None)]
        removed, left = _remove_tickets(project_dir, eid, _ticket_names(project_dir) - before)
        left += back  # Ctrl-C can come when the record is already written
        if not isinstance(e, expected):
            error = _cut(e)
        elif step == "ticket":
            error = "its ticket could not be created (%s)" % (str(e) or e.__class__.__name__)
        else:
            error = "cannot write the record: %s" % e
        if removed or left:
            fc.emit("experiment.ticket_failed", "%s: its ticket could not be kept: %s" % (eid, error),
                    project=ticket.slug_of(project_dir), actor=fc.current_role(), status="fail",
                    data={"experiment": eid, "error": error, "removed": removed, "not_undone": left})
        _stop("%s %s: %s.%s%s" % (eid, not_done, error, " Removed %s." % ", ".join(removed) if removed else "",
                                  "".join(" " + line for line in left)))
        if not isinstance(e, expected + (KeyboardInterrupt,)):
            raise
        return 1, None, False, None
    return None, tid, created, data


def _done_part_note(project_dir, tid):
    """What `decide` adds when its ticket is labelled with a part the person marked done, else None.

    The ticket takes the part of the experiment's request without the map being asked, and a
    done part with open work fails check C28 until the person reopens the part. The decision
    stands either way: this only says so, at the moment it happens. Never raises.
    """
    try:
        text = _ticket_text(project_dir, tid + ".md")
        part = records.split_front_matter(text)[0].get("part", "").strip()
        game_file = map_schema.read_game_map(project_dir)[0] if part else None
        entry = game_file["parts"].get(part) if game_file else None
        mark = entry.get("done") if isinstance(entry, dict) else None
        if not mark:
            return None
        return ("note: %s is labelled with the part %s, which is marked done for the %s stage. Check C28 fails "
                "while %s is open. Tell the person, and ask whether to reopen the part: %s"
                % (tid, part, mark["stage"], tid,
                   experiment_schema.command(project_dir, "reopen %s" % part, "game_map.py")))
    except Exception:
        return None


def decide(project_dir, eid, choice, reason, expect=None):
    """Record the human's pick: a shortlisted variant, or `none`. Returns 0, or 1 and nothing changed.

    A variant gets its apply ticket first; the decision and the ticket are written together
    or not at all.
    """
    found = _begin(project_dir, eid, "decide %s" % (eid,))
    if found is None:
        return 1
    path, exp, raw = found

    def came_to_nothing(why):
        """The person has picked, and nothing comes of it: the log that is kept says why, for a refusal alone goes to the trace."""
        fc.emit("experiment.refused", "%s: the pick of %s did not count: %s" % (eid, choice, why), project=ticket.slug_of(project_dir),
                actor=fc.current_role(), data={"experiment": eid, "choice": choice, "words": reason, "reason": why})
        return 1
    if _read_before(project_dir, eid, exp, expect):
        return came_to_nothing("the experiment says something else since it was read")
    refused = _ran_only(project_dir, eid, exp, "be decided", "decided")
    if refused is not None:
        return refused
    for_variant = choice != experiment_schema.NO_CHOICE
    reason = reason.strip() if isinstance(reason, str) else reason
    decided = dict(exp, status="decided", decision={"choice": choice, "reason": reason})
    # The schema judges the choice and the reason; the ticket id is not known yet, so one stands in.
    problems = experiment_schema.validate(dict(decided, ticket="T-0001" if for_variant else None), _limits())
    if problems:
        return _refuse(project_dir, eid, "%s cannot be decided: %s" % (eid, "; ".join(problems)),
                       {"problems": problems, "choice": choice})
    if for_variant:  # `none` keeps the game as it is, whatever it is; a variant is a change from the baseline
        said = io.StringIO()
        try:
            with contextlib.redirect_stderr(said):
                refused = _stale(project_dir, eid, exp, _game(project_dir), "be decided", _ABANDON)
        finally:
            sys.stderr.write(said.getvalue())
        if refused is not None:  # or the game could not be asked
            return came_to_nothing(records.one_line(re.sub(r"^(STOP |BLOCKED \[C27\] .*? cannot be decided: )", "", said.getvalue())))
    cleared = [] if for_variant else _clear_tickets(project_dir, eid, exp)
    refused, tid, created, _ = _ticket_and_record(project_dir, eid, exp, raw, choice if for_variant else None, path,
                                                  lambda tid: dict(decided, ticket=tid), "be decided", "was not decided")
    if refused is not None:
        for line in cleared:  # that much was done
            print(line)
        return refused
    fc.emit("experiment.decided", "%s: decided %s" % (eid, choice), project=ticket.slug_of(project_dir),
            actor=fc.current_role(), ticket=tid,
            data={"experiment": eid, "choice": choice, "reason": reason, "ticket": tid})
    if for_variant:
        print("%s: decided %s" % (eid, choice))
        print("%s: created %s" % (eid, tid) if created else "%s: uses %s, which was already there" % (eid, tid))
        note = _done_part_note(project_dir, tid)
        if note:
            print(note)
    else:
        print("\n".join(["%s: decided none; the current values stay" % eid] + cleared))
    return 0


# --------------------------------------------------------------------------- what the person found while playing
def numbers_found(folder):
    """What the person wants to keep of the numbers that they have tried in the window of this game, or of this sketch in its copy:
    {"numbers": [{"name", "words", "was", "now"}], "at": when, "seen": its fingerprint}. None when there is nothing, when nobody can read it, or
    when an experiment has given the game another number meanwhile than the one that they began from."""
    path = Path(folder) / TRIED
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > TRIED_MOST:
            return None
        said = json.loads(path.read_text(encoding="utf-8"))
        seen, rows = records.fingerprint(said), said["numbers"]
        numbers = [{"name": r["name"], "was": r["was"], "now": r["now"], "words": records.one_line(r["words"] + "")[:200] or r["name"].replace("_", " ")} for r in rows]
        sound = all(experiment_schema._name(n["name"]) and experiment_schema._int32(n["was"]) and experiment_schema._int32(n["now"]) and n["was"] != n["now"] for n in numbers)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None
    shipped = experiment_schema.read_tuning(folder)[0] or {}
    if not numbers or not sound or len({n["name"] for n in numbers}) < len(numbers) or any(shipped.get(n["name"], n["was"]) != n["was"] for n in numbers):
        return None
    return {"numbers": numbers, "at": said["utc"] if isinstance(said.get("utc"), str) else "", "seen": seen}


def numbers_for(game):
    """(what waits for the person's yes or no, as `numbers_found` gives it, or None; the file that it stands in): what they have found in the game,
    else what they have found in its sketch since the game was built out of it (grow.since)."""
    import grow
    import sketch
    found, path = numbers_found(game), Path(game) / TRIED
    try:
        numbers, asks = ([], False) if found else grow.since(game)
    except OSError:  # an agent writes there just now, and the page looks again in a moment
        return None, path
    if not asks or not numbers:
        return found, path
    copy = sketch.of(game)["copy"]
    return dict(numbers_found(copy) or {}, numbers=numbers), copy / TRIED


def tried(project_dir, answer, expect=None):
    """The person keeps the numbers that they have found, or not. Returns 0, or 1 and the game goes on as it was."""
    if not _is_game_dir(project_dir) or _builder(project_dir, "tried") or _in_a_copy(project_dir):
        return 1
    why = fc.not_the_person("What becomes of the numbers that were found while playing")
    if why:
        return _refuse(project_dir, None, why)
    found, path = numbers_for(project_dir)
    if found is None or expect not in (None, found["seen"]):
        return _refuse(project_dir, None, "nothing was decided: %s" % (
            "there are no numbers any more that were found while playing" if found is None else "they have found other numbers since. Read them, then decide"))
    if answer == "no":
        path.unlink()
        print("The game stays as it is.")
        return 0
    _shared[:] = [_game(project_dir)]
    eid, done = None, False
    try:
        eid = new_experiment(project_dir, TRIED_ASK)
        done = eid is not None and _keep(project_dir, eid, found["numbers"])
    finally:
        _shared.clear()
        if eid is not None and not done:
            abandon(project_dir, eid, "These numbers could not be kept")
    if not done:
        return 1
    if (numbers_for(project_dir)[0] or found)["seen"] == found["seen"]:  # that took minutes, and they may have kept others since: those are asked too
        path.unlink(missing_ok=True)
    return 0


def _keep(project_dir, eid, numbers):
    """From the draft to the pick, with what the person has found as variant a. True when it is decided."""
    path = experiment_schema.path_for(project_dir, eid)
    exp = _read(path)[0]
    other = [n["name"] for n in numbers if exp["baseline"].get(n["name"]) != n["was"]]
    if other:
        _refuse(project_dir, eid, "the game has other numbers by now than those that were played (%s). Play it again, and try from there" % ", ".join(other))
        return False
    plan = dict(exp, variants=[{"id": "a", "values": {n["name"]: n["now"] for n in numbers}, "tests": "What you found while you played"}],
                measures=[{"name": name, "kind": "value", "of": [name]} for name in exp["counters"]])
    return _write(path, plan, eid, "was not written") and not (approve(project_dir, eid) or run(project_dir, eid) or shortlist(project_dir, eid, ["a"])
                                                               or decide(project_dir, eid, "a", "It felt right while I played"))


# --------------------------------------------------------------------------- apply
def _file_bytes(path):
    """The bytes at path, or None when there is no such file. Raises OSError when it cannot be read."""
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _put_back(copies, made_dir):
    """Make each (path, bytes or None) what it was. Returns what could not be put back."""
    failed = []
    for path, raw in copies:
        try:
            if _file_bytes(path) == raw:
                continue
            if raw is None:
                path.unlink()
            else:
                _replace(path, raw)
        except OSError as e:
            failed.append("%s: %s" % (path.name, getattr(e, "strerror", None) or e))
    if made_dir is not None:
        try:
            made_dir.rmdir()  # only when it is empty again
        except OSError:
            pass
    return failed


def _change_game(project_dir, eid, path, raw, not_done, steps):
    """Change the game's values, its sample tape, the tape's hash and the record: all of it, or nothing.

    steps(tuning, sample, expected_path, expected) does it; expected is what tests/expected.json holds. It returns (the
    tape's hash, None), or (None, why it stopped). Then, and when it is interrupted, the three files and the record
    (raw is what its file holds) are put back, and a STOP line says so: `E-0001 was not applied: ...`.

    Returns the hash, or None when nothing was changed.
    """
    game = Path(project_dir).resolve()
    tuning, sample, expected_path = game / experiment_schema.TUNING_FILE, game / SAMPLE_TAPE, game / EXPECTED
    try:  # copies first: whatever happens next, these three files can be put back
        copies = [(p, _file_bytes(p)) for p in (tuning, sample, expected_path)]
    except OSError as e:
        _stop("%s %s: cannot read %s" % (eid, not_done, e))
        return None
    expected = {}
    if copies[2][1] is not None:
        try:
            expected = json.loads(copies[2][1].decode("utf-8-sig"))
        except (ValueError, RecursionError) as e:
            _stop("%s %s: %s is not valid JSON: %s" % (eid, not_done, EXPECTED, e))
            return None
        if not isinstance(expected, dict):
            _stop("%s %s: %s must be a JSON object of tape name to hash" % (eid, not_done, EXPECTED))
            return None
    made_dir = None if tuning.parent.exists() else tuning.parent

    def undo(problem):
        failed = _put_back(copies + [(path, raw)], made_dir)
        _stop("%s %s: %s. %s" % (eid, not_done, problem, (
            "This could not be put back, so restore it by hand: %s." % "; ".join(failed)) if failed else
            "tuning.json, %s and %s are as they were." % (SAMPLE_TAPE, EXPECTED)))

    try:
        digest, problem = steps(tuning, sample, expected_path, expected)
    except BaseException as e:  # Ctrl-C included: the game is never left half changed
        undo(_cut(e))
        if isinstance(e, KeyboardInterrupt):
            return None
        raise
    if problem:
        undo(problem)
        return None
    return digest


def _record_sample(call, sample, expected_path, expected, tuning):
    """Record the sample tape with the values in the file `tuning` (None: the defaults) and note its new hash.

    call is the command's `_game`. Returns (the hash, None), or (None, why it stopped).
    """
    recorded = call("--record-sample=%s" % sample, *(["--tuning=%s" % tuning] if tuning is not None else []))
    if recorded is None:
        return None, _NO_DOTNET % "record the sample tape"
    if recorded.returncode != 0:
        return None, "the sample tape could not be recorded: %s" % _last_line(recorded)
    replayed = call("--replay=%s" % sample)
    if replayed is None:
        return None, _NO_DOTNET % "replay the sample tape"
    if replayed.returncode != 0:
        return None, "the sample tape could not be replayed: %s" % _last_line(replayed)
    found = _STATE_HASH.findall(replayed.stdout or "")
    if len(found) != 1 or replayed.stdout.count("STATE_HASH=") != 1:  # the runner prints it once: a second one, also in the
        # middle of a line, is not all its own, and C9 would refuse it
        return None, "the sample tape could not be replayed: the replay printed %s STATE_HASH" % ("more than one" if found else "no")
    try:  # the same layout checks.py reads for C9: {tape file name: hash}
        _replace(expected_path, (json.dumps(dict(expected, **{sample.name: found[0]}), indent=2) + "\n")
                 .encode("utf-8"))
    except OSError as e:
        return None, "cannot write %s: %s" % (EXPECTED, getattr(e, "strerror", None) or e)
    return found[0], None


def _set_values(tuning, values):
    """Write the game's tuning file, or remove it when values is None. Returns None, or why it could not be done."""
    try:
        if values is None:
            tuning.unlink()
        else:
            tuning.parent.mkdir(parents=True, exist_ok=True)
            _replace(tuning, tuning_bytes(values))
    except OSError as e:
        return "cannot write tuning.json: %s" % (getattr(e, "strerror", None) or e)
    return None


def _set_record(path, exp):
    """Write a record as the last of several steps. Returns None, or why it could not be done."""
    try:
        _replace(path, records.request_bytes(exp))
    except (OSError, ValueError, RecursionError) as e:
        return "cannot write the record: %s" % e
    return None


def _ticket_problem(project_dir, eid, exp, variant, tid):
    """Why the pick may not go into the game with this ticket: (why, what the event says), or None when it may.

    The ticket has to be the experiment's own, to say what was decided, and to be in work.
    """
    try:
        text = _ticket_text(project_dir, tid + ".md")
    except OSError as e:
        return "its ticket %s cannot be read: %s" % (tid, getattr(e, "strerror", None) or e), {"ticket": tid}
    meta = ticket.split_front_matter(text)[0]
    if meta.get("experiment_ref") != eid:
        return "its ticket %s does not name %s as its experiment_ref" % (tid, eid), {"ticket": tid}
    if not experiment_schema.describes(text, exp, variant):
        return ("its ticket %s does not describe variant %s; the decision or the ticket was changed after it "
                "was made: put that file back from version control" % (tid, variant), {"ticket": tid, "variant": variant})
    stage = meta.get("stage", "backlog")
    if stage not in APPLY_STAGES:
        return ("its ticket %s is in %s; move %s to building first (`%s`)" % (
            tid, stage, tid, experiment_schema.command(project_dir, "move %s building" % tid, "ticket.py")),
            {"ticket": tid, "stage": stage})
    return None


def _put_in(project_dir, eid, path, exp, raw, applied, call, tid=None):
    """Write the values of `applied` into the game and `applied` into the record: all of it, or nothing.

    The tuning file comes first and the record last, so that a command that was killed in between shows: the file then
    holds values that no record notes, and the same command does the rest. tid is the ticket this is done for. It is
    looked at once more at the very end: the game runs for some seconds, and whoever stops a ticket meanwhile expects
    that its change does not arrive. Returns the sample tape's hash, or None after a STOP line.
    """
    def steps(tuning, sample, expected_path, expected):
        problem = _set_values(tuning, applied["values"])
        if problem:
            return None, problem
        digest, problem = _record_sample(call, sample, expected_path, expected, tuning)
        if problem:
            return None, problem
        if tid is None:
            return digest, _set_record(path, dict(exp, applied=applied))
        try:
            with records.locked(Path(project_dir) / "tickets" / (tid + ".md")):
                stopped = _ticket_problem(project_dir, eid, exp, exp["decision"]["choice"], tid)
                return digest, stopped[0] if stopped else _set_record(path, dict(exp, applied=applied))
        except records.Busy as e:
            return None, str(e)
    return _change_game(project_dir, eid, path, raw, "was not applied", steps)


def _apply_again(project_dir, eid, path, exp, raw):
    """`apply` of a pick that is in the game: leave out of its values what the game itself has no more.

    A ticket may remove or rename a number of the game. `apply` wrote every value of the game into the tuning file, so
    from then on the game refuses that file, and nothing else may write it. The pick keeps its ticket and its number
    (`seq`); the names that went stand in `applied.dropped`. No stage is asked for: the ticket is long done. It works in
    a ticket's copy too, because there the number goes, and there the checks have to pass before it lands.
    """
    variant, tid, applied = exp["decision"]["choice"], exp["ticket"], exp["applied"]
    already = "%s cannot be applied: it is already applied (%s)" % (eid, tid)
    if experiment_schema.last_applied_id(project_dir) != eid:
        return _refuse(project_dir, eid, already)
    call = _game(project_dir)
    defaults, _, problem = _game_values(call)
    if problem is not None:
        _stop(problem)
        return 1
    values = {name: value for name, value in applied["values"].items() if name in defaults}
    gone = sorted(set(applied["values"]) - set(values))
    if not gone or experiment_schema.read_tuning(project_dir)[0] not in (applied["values"], values):
        wrong = experiment_schema.tuning_problems(project_dir, _limits())  # edited by hand, or deleted
        if not wrong:
            return _refuse(project_dir, eid, already)
        _stop(wrong[0])
        return 1
    digest = _put_in(project_dir, eid, path, exp, raw, dict(
        applied, values=values, dropped=sorted(set(applied.get("dropped", [])) | set(gone))), call)
    if digest is None:
        return 1
    summary = "%s: applied %s (%s) once more, without what the game no longer has: %s" % (
        eid, variant, tid, ", ".join("%s (was %d)" % (name, applied["values"][name]) for name in gone))
    fc.emit("experiment.applied", summary, project=ticket.slug_of(project_dir), actor=fc.current_role(), ticket=tid,
            data={"experiment": eid, "variant": variant, "ticket": tid, "values": values, "sample_hash": digest,
                  "dropped": gone})
    print(summary)
    return 0


def apply(project_dir, eid):
    """Write the chosen variant's values into the game. Returns 0, or 1 with the game as it was."""
    found = _begin(project_dir, eid, "apply %s" % (eid,))
    if found is None:
        return 1
    path, exp, raw = found

    def refuse(why, data=None):
        return _refuse(project_dir, eid, "%s cannot be applied: %s" % (eid, why), data)

    if exp.get("status") != "decided":
        return refuse("its status is %s and only a decided experiment can be applied" % _status(exp),
                      {"status": exp.get("status")})
    problems = experiment_schema.validate(exp, _limits()) + _id_problems(exp, eid)
    if problems:
        return refuse("; ".join(problems), {"problems": problems})
    variant, tid = exp["decision"]["choice"], exp["ticket"]
    if variant == experiment_schema.NO_CHOICE:
        return refuse("it was decided for none; the current values stay")
    again = exp.get("applied") is not None
    if not again and _in_a_copy(project_dir):
        return 1
    back = "put experiments/%s.json back as it was decided" % eid  # a decided experiment cannot be run again
    why = _pin_problem(exp, back, back)
    if why:
        return refuse(why)
    # This apply's number is one more than the highest in the game's records. A record that cannot
    # be read has no number to count, so while one is broken the number could be given twice.
    # An abandoned record holds no number and no command can repair it: it is never in the way.
    others = [p for p in experiment_schema.open_problems(project_dir, _limits()) if not p.startswith(eid + ": ")]
    if others:
        name = others[0].partition(": ")[0]
        return refuse("fix the other experiment records first: %s; %s %s" % (
            others[0], name, _mend(project_dir, name) or "must be fixed or abandoned"), {"problems": others})
    if again:
        return _apply_again(project_dir, eid, path, exp, raw)
    call = _game(project_dir)
    given_up = _ABANDON_DECIDED % experiment_schema.command(project_dir, 'abandon %s --reason "..."' % eid)
    refused = _stale(project_dir, eid, exp, call, "be applied", given_up, applying=True)
    if refused is not None:
        return refused
    if not (Path(project_dir) / "tickets" / (tid + ".md")).exists():
        # A decided experiment whose ticket was deleted would be stuck: nothing else can give it one.
        missing = tid
        refused, tid, created, raw = _ticket_and_record(project_dir, eid, exp, raw, variant, path,
                                                        lambda new: dict(exp, ticket=new), "be applied", "was not applied")
        if refused is not None:
            return refused
        exp = dict(exp, ticket=tid)
        print(("%s: created %s again (%s was missing)" if created else
               "%s: uses %s, which was already there (%s was missing)") % (eid, tid, missing))
    stopped = _ticket_problem(project_dir, eid, exp, variant, tid)
    if stopped:
        return refuse(*stopped)
    values = experiment_schema.full_values(exp, variant)
    # The number of this apply among all the game's: C27 holds the tuning file to the highest.
    digest = _put_in(project_dir, eid, path, exp, raw, {
        "ticket": tid, "values": values, "seq": experiment_schema.next_seq(project_dir)}, call, tid)
    if digest is None:
        return 1
    summary = "%s: applied %s (%s)" % (eid, variant, tid)
    fc.emit("experiment.applied", summary, project=ticket.slug_of(project_dir), actor=fc.current_role(), ticket=tid,
            data={"experiment": eid, "variant": variant, "ticket": tid, "values": values, "sample_hash": digest})
    print(summary)
    return 0


# --------------------------------------------------------------------------- abandon, list
def _park_ticket(project_dir, eid, tid, answer=None):
    """Give the apply ticket of an abandoned experiment up; print what happened to it.

    tools/ticket.py moves it and prints its own line (`T-0005: building -> blocked (given up)`).
    In `blocked` alone it would hold its part of the map open for good (C28). A ticket that is
    done stays done (nothing moves finished work on its own), and one that is missing or not
    this experiment's is left alone; each case is one line.
    """
    try:
        meta = ticket.split_front_matter(_ticket_text(project_dir, tid + ".md"))[0]
    except FileNotFoundError:
        print("%s: is missing, so there is no ticket to block" % tid)
        return
    except OSError as e:
        print("%s: cannot be read (%s), so it was left as it is" % (tid, getattr(e, "strerror", None) or e))
        return
    if meta.get("experiment_ref") != eid:
        print("%s: does not name %s as its experiment_ref, so it was left as it is" % (tid, eid))
        return
    stage = meta.get("stage", "backlog").strip().lower()
    by_hand = "(%s)" % experiment_schema.command(project_dir, "move %s blocked" % tid, "ticket.py")
    if stage in ticket.FINISHED_STAGES:
        print("%s: is %s and stays there; move it to blocked %s" % (tid, stage, by_hand))
    elif ticket.move_ticket(project_dir, tid, "blocked", reason="%s was abandoned" % eid, give_up=True, answer=answer) != 0:
        print("%s: could not be moved to blocked; move it by hand %s" % (tid, by_hand))


def _half_in(project_dir, eid, exp):
    """What an `apply` of this pick that was killed left in the game: (True when its values are there, why it cannot go).

    The second is None unless nobody can tell what the values were before: another record that is broken may say so.
    """
    tuning = experiment_schema.read_tuning(project_dir)[0]
    if (tuning is None or experiment_schema.record_faults(eid, exp, _limits())
            or not experiment_schema.half_applied(exp, tuning)):
        return False, None
    others = [p for p in experiment_schema.open_problems(project_dir, _limits()) if not p.startswith(eid + ": ")]
    if others:
        return True, ("its apply was cut off, so its values are in the game, and what they were before cannot be told while "
                      "another record is broken. Put that right first: %s" % others[0])
    # Two experiments can end in the same values: those of the one applied last are rightly there.
    return tuning != experiment_schema.last_applied(project_dir), None


def _take_out(project_dir, eid, path, raw, after):
    """Give the game the values back that it had before an `apply` was cut off, and write the abandoned record `after`.

    The tuning file is written second to last. Until then it holds the pick, so a command that is killed here shows as a
    killed `apply` does, and the same command does the rest. Returns True, or False after a STOP line, with nothing changed.
    """
    before = experiment_schema.last_applied(project_dir)
    values = None if experiment_schema.last_applied_id(project_dir) is None else before
    call = _game(project_dir)

    def steps(tuning, sample, expected_path, expected):
        with tempfile.TemporaryDirectory(prefix="studio-experiment-", ignore_cleanup_errors=True) as tmp:
            old = Path(tmp) / tuning.name if before else None
            if old:
                old.write_bytes(tuning_bytes(before))
            digest, problem = _record_sample(call, sample, expected_path, expected, old)
        return digest, problem or _set_values(tuning, values) or _set_record(path, after)
    return _change_game(project_dir, eid, path, raw, "was not abandoned", steps) is not None


def abandon(project_dir, eid, reason, expect=None, answer=None):
    """Give an experiment up: before it is decided, or decided and never applied. Returns 0, or 1 when refused.

    What was decided is kept as `abandoned_decision`, `decision` and `ticket` become null,
    and the apply ticket is given up (see `_park_ticket`). When an `apply` that was
    killed left the pick in the game, the game gets its values back first (`_take_out`). If
    the record cannot be written nothing has changed.
    """
    found = _begin(project_dir, eid, "abandon %s" % (eid,), expect, answer)
    if found is None:
        return 1
    if not isinstance(reason, str) or not reason.strip():
        _stop("--reason must say why")
        return 1
    return _abandon(project_dir, eid, found, reason, answer)


def abandon_with(project_dir, rid, answer=None):
    """The person's no to a request (tools/request.py) is one to each plan that was opened for it and has no yes yet."""
    for eid, exp in sorted(experiment_schema.load_all(project_dir).items()):
        if isinstance(exp, dict) and (exp.get("status"), exp.get("request_ref")) == ("draft", rid):
            with records.locked(experiment_schema.path_for(project_dir, eid)):
                found = _begin(project_dir, eid, None)
                if found and found[1].get("status") == "draft":
                    _abandon(project_dir, eid, found, "%s, which it was opened for, was rejected" % rid, answer)


def _abandon(project_dir, eid, found, reason, answer):
    """abandon(), once it is clear that the person has said so."""
    path, exp, raw = found
    reason, status = reason.strip(), exp.get("status")

    def refuse(why, **data):
        return _refuse(project_dir, eid, "%s cannot be abandoned: %s" % (eid, why), dict(data, status=status))

    if status == "abandoned":
        return refuse("it is already abandoned")
    tid = exp.get("ticket")
    if status == "decided" and exp.get("applied") is not None:
        return refuse("it was applied (%s), and what is in the game stands" % (tid,), applied=True)
    after = dict(exp, status="abandoned", abandon_reason=reason)
    decision, kept = exp.get("decision"), None
    if decision is not None or tid is not None:  # decided, and never applied: what was decided is kept
        said = decision if isinstance(decision, dict) else {}
        kept = {"choice": said.get("choice"), "reason": said.get("reason"), "ticket": tid}
        after.update(decision=None, ticket=None, abandoned_decision=kept)
    # No command changes an abandoned record, so it must not be born with a fault C27 would report for good.
    problems = experiment_schema.validate(after, _limits()) + _id_problems(exp, eid)
    if problems:
        return refuse("%s; correct that in experiments/%s.json first" % ("; ".join(problems), eid), problems=problems)
    with _values_turn(project_dir) if status == "decided" else contextlib.nullcontext():
        taken_out, why = _half_in(project_dir, eid, exp) if status == "decided" else (False, None)
        if why:
            return refuse(why)
        if not (_take_out(project_dir, eid, path, raw, after) if taken_out else
                _write(path, after, eid, "was not abandoned")):
            return 1
    data = {"experiment": eid, "reason": reason, "was": status, **({"answer": answer} if answer else {})}
    if kept is not None:
        data.update(decision=kept, ticket=tid)
    parked = tid if records.is_ticket_id(tid) else None
    fc.emit("experiment.abandoned", "%s abandoned: %s" % (eid, records.one_line(reason)),
            project=ticket.slug_of(project_dir), actor=fc.current_role(), ticket=parked, data=data)
    print("%s: abandoned" % eid)
    if taken_out:
        print("%s: its values were in the game, because its apply was cut off; tuning.json, %s and %s are as they were before"
              % (eid, SAMPLE_TAPE, EXPECTED))
    if parked is not None:
        _park_ticket(project_dir, eid, parked, answer)
    return 0


def _where_the_pick_is(exp):
    """What `list` adds to a decided experiment: whether its pick is in the game, or still waits for its ticket."""
    decision = exp.get("decision")
    choice = decision.get("choice") if isinstance(decision, dict) else None
    if exp.get("status") != "decided" or not isinstance(choice, str):
        return ""
    if choice == experiment_schema.NO_CHOICE:
        return " (none)"
    return " (%s, %s)" % (choice, "applied" if exp.get("applied") is not None else
                          "not in the game yet: %s" % exp.get("ticket"))


def list_experiments(project_dir):
    """Print one line per experiment, or `no experiments yet`. Returns 1 when a file cannot be read."""
    if not _is_game_dir(project_dir):
        return 1
    experiments = experiment_schema.load_all(project_dir)
    bad = False
    for eid, exp in sorted(experiments.items()):
        if not isinstance(exp, dict):
            sys.stderr.write("PROBLEM %s: %s\n" % (eid, exp))
            bad = True
            continue
        status, question = exp.get("status"), exp.get("question")
        print("%s  %-10s %s%s" % (eid, status if isinstance(status, str) else "?",
                                  records.one_line(question) if isinstance(question, str) else "", _where_the_pick_is(exp)))
    if not experiments:
        print("no experiments yet")
    ticket.note_made_twice(project_dir, "experiment", "question", {
        eid: exp.get("question") if isinstance(exp, dict) else None for eid, exp in experiments.items()})
    return 1 if bad else 0


@contextlib.contextmanager
def _held(project_dir, eid, cmd, answer=None):
    """Hold a record's lock while a command reads it, starts the game and writes it, as ticket.request_held does for
    a request: the second of two commands then sees what the first one did.

    `apply` has its turn at the game's own values too (`_values_turn`), always after the record's lock. Raises
    records.Busy when a lock cannot be had. Nothing is locked for who may not give the command, or when there is no such
    record: the command itself then says so, and no file is touched.
    """
    path = experiment_schema.path_for(project_dir, eid)
    if (fc.current_role() == "builder" or (cmd in DECISIONS and fc.not_the_person(cmd, answer, ticket.slug_of(project_dir), eid))
            or path is None or not path.is_file()):
        yield
        return
    with records.locked(path), _values_turn(project_dir) if cmd == "apply" else contextlib.nullcontext():
        yield


def _open(project_dir, ask, request_ref):
    """`new` as it is typed: prints the id of the draft, and what the person has to hear with it."""
    there = set(experiment_schema.load_all(project_dir))
    try:
        eid = new_experiment(project_dir, ask, request_ref)
        if eid is None:
            return 1
        print(eid)
        note = _waiting_note(project_dir, eid)
        if note:
            print(note)
        return 0
    except KeyboardInterrupt:
        opened = sorted(set(experiment_schema.load_all(project_dir)) - there)
        _stop("%s, but %s was opened before that" % (STOPPED, ", ".join(opened)) if opened else
              "no experiment was opened: %s" % STOPPED)
        return 1


def _after_ctrl_c(project_dir, eid, raw):
    """What to say when Ctrl-C ended a command on a record that had not said so itself. raw: the record before it."""
    path = experiment_schema.path_for(project_dir, eid)
    exp, now, _ = _read(path) if path is not None else (None, None, None)
    if now is None or now == raw:
        return "%s was not changed: %s; give the same command again" % (eid, STOPPED)
    return "%s: %s, but its record was written before that: its status is %s now" % (eid, STOPPED, _status(exp))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Experiment tool (C27).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").add_argument("--project-dir", required=True)
    n = sub.add_parser("new")
    n.add_argument("--project-dir", required=True)
    n.add_argument("--ask", required=True, help="the person's question, in their words")
    n.add_argument("--request-ref", help="the request this experiment answers, like R-0001")
    c = sub.add_parser("check")
    c.add_argument("--project-dir", required=True)
    c.add_argument("experiment", nargs="?", help="test this one experiment the way approve will")
    for name in ("approve", "run", "apply"):
        p = sub.add_parser(name)
        p.add_argument("--project-dir", required=True)
        p.add_argument("experiment")
    s = sub.add_parser("shortlist")
    s.add_argument("--project-dir", required=True)
    s.add_argument("experiment")
    s.add_argument("variants", nargs="+", help="the variants a person will play")
    f = sub.add_parser("play-file")
    f.add_argument("--project-dir", required=True)
    f.add_argument("experiment")
    f.add_argument("variant")
    d = sub.add_parser("decide")
    d.add_argument("--project-dir", required=True)
    d.add_argument("experiment")
    d.add_argument("choice", help="a shortlisted variant, or none to keep the current values")
    d.add_argument("--reason", required=True)
    b = sub.add_parser("abandon")
    b.add_argument("--project-dir", required=True)
    b.add_argument("experiment")
    b.add_argument("--reason", required=True)
    b.add_argument("--answer", metavar="Q-ID", help="the question on the dashboard in whose answer the person has given it up")
    for name in DECISIONS:
        sub.choices[name].add_argument("--expect", help="which version of the record was read; for any other one nothing is decided")
    t = sub.add_parser("tried")
    t.add_argument("--project-dir", required=True)
    t.add_argument("answer", choices=("yes", "no"), help="whether the game shall get the numbers that the person has found while playing")
    t.add_argument("--expect", help="which numbers were read; for any other ones nothing is decided")
    a = ap.parse_args(argv)
    if a.cmd == "tried":
        return tried(a.project_dir, a.answer, a.expect)
    if a.cmd == "new":
        return _open(a.project_dir, a.ask, a.request_ref)
    if a.cmd in ("check", "list"):
        try:
            return check(a.project_dir, a.experiment) if a.cmd == "check" else list_experiments(a.project_dir)
        except KeyboardInterrupt:  # they only read
            _stop(STOPPED)
            return 1
    change = {"approve": approve, "run": run, "shortlist": shortlist, "play-file": play_file, "decide": decide, "apply": apply,
              "abandon": abandon}[a.cmd]
    more = {"shortlist": ["variants"], "play-file": ["variant"], "approve": ["expect"], "decide": ["choice", "reason", "expect"],
            "abandon": ["reason", "expect", "answer"]}.get(a.cmd, [])
    raw = None
    try:
        with _held(a.project_dir, a.experiment, a.cmd, getattr(a, "answer", None)):
            path = experiment_schema.path_for(a.project_dir, a.experiment)
            raw = _read(path)[1] if path is not None else None
            try:
                return change(a.project_dir, a.experiment, *[getattr(a, name) for name in more])
            except KeyboardInterrupt:  # still under the lock: what the record holds now was written here
                _stop(_after_ctrl_c(a.project_dir, a.experiment, raw))
                return 1
    except records.Busy as e:
        _stop("%s was not changed: %s" % (a.experiment, e))
        return 1
    except KeyboardInterrupt:  # while it waited for its turn
        _stop("%s was not changed: %s; give the same command again" % (a.experiment, STOPPED))
        return 1


if __name__ == "__main__":
    sys.exit(main())
