"""Tests for tools/experiment.py (C27): new, check, approve, run, shortlist, play-file,
decide, apply, abandon, list; and what it needs from tools/ticket.py.

Each test works on a copy of templates/godot-game in a temp dir, with STUDIO_ROOT and
STUDIO_EVENTS pointed there, so the real log and the real studio.json are never touched.
Most tests replace the dotnet runner with a fake that answers from canned rules; one class
at the end uses real dotnet and is skipped when it is not installed.
"""
import contextlib
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
TEMPLATE = REPO / "templates" / "godot-game"
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import Base, a_run, answered  # noqa: E402
import checks  # noqa: E402
import experiment  # noqa: E402
import experiment_schema  # noqa: E402
import factory_common as fc  # noqa: E402
import map_schema  # noqa: E402
import records  # noqa: E402
import request_schema  # noqa: E402
import ticket  # noqa: E402

SKILL = REPO / ".claude" / "skills" / "run-experiment" / "SKILL.md"
EXAMPLE = SKILL.parent / "examples" / "pong-rally-length.md"

def told():
    """The skill, and beside it the table of what the tool says."""
    return "\n".join((SKILL.parent / name).read_text(encoding="utf-8") for name in ("SKILL.md", "what-the-tool-says.md"))

COMMAND = REPO / ".claude" / "skills" / "experiment" / "SKILL.md"
LEFT_OUT = shutil.ignore_patterns("bin", "obj", ".godot", ".studio")
DEFAULTS = {"ai_dead_zone": 1500, "ball_max_speed": 2200, "ball_speed_per_hit": 60,
            "ball_start_speed": 1000, "paddle_speed": 1200}
COUNTERS = ["points", "score1", "score2", "ticks", "total_hits"]
VARIANTS = [
    {"id": "a", "values": {"ball_speed_per_hit": 30}, "tests": "Slower build-up: do rallies last longer?"},
    {"id": "b", "values": {"paddle_speed": 900}, "tests": "Slower paddles: are points shorter?"},
]
MEASURES = [
    {"name": "hits_per_point", "kind": "ratio", "of": ["total_hits", "points"]},
    {"name": "score_gap", "kind": "gap", "of": ["score1", "score2"]},
]
TABLE = (
    "variant  ball_speed_per_hit  paddle_speed  hits_per_point  score_gap\n"
    "current                  60          1200            4.50       2.00\n"
    "a                        30          1200            6.75       1.00\n"
    "b                        60           900            3.50       2.00\n"
)
BLOCKED_C27 = "BLOCKED [C27] C27 experiment contract (P6): "
WRITERS = ("new", "approve", "run", "shortlist", "play-file", "decide", "apply", "abandon")


NOT_WRITTEN = ("tuning.json was not written by an experiment; note its values and delete the file: the game is then on its "
               "defaults, and /experiment can try those values as a version")
MALFORMED = "; restore Assets/tuning.json from version control, or delete it when no experiment was applied"


def done(stdout="", stderr="", code=0):
    return subprocess.CompletedProcess([], code, stdout, stderr)


def options(args):
    return {a.split("=", 1)[0]: a.split("=", 1)[1] for a in args if "=" in a}


def digest(value):
    """What the tool pins: sha256 of the value as JSON with sorted keys and no spaces."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def plan_digest(exp):
    return digest({key: exp[key] for key in ("baseline", "variants", "fixed", "measures")})


class FakeRunner:
    """Stands in for `dotnet run --project SimTests -- <args>`.

    --measure: per seed, points = 1 + ball_speed_per_hit // 30, total_hits = paddle_speed // 100
    + seed, score1 = seed % 2, score2 = points - score1. Build chatter is printed around the
    lines the tool must find. `fail` may answer a call itself: fail(args) -> result or None.
    """

    def __init__(self, defaults=None):
        self.calls, self.fail, self.defaults = [], None, dict(defaults or DEFAULTS)

    def __call__(self, game, *args):
        self.calls.append(args)
        answer = self.fail(args) if self.fail else None
        if answer is not None:
            return answer
        opts = options(args)
        if "--tuning-defaults" in args:
            return done("  Restored SimTests.csproj\n%s\n" % json.dumps({"defaults": self.defaults, "counters": COUNTERS}))
        tuning = json.loads(Path(opts["--tuning"]).read_text(encoding="utf-8")) if "--tuning" in opts else {}
        for name in sorted(set(tuning) - set(self.defaults)):
            return done("", "ERROR: ArgumentException: tuning: unknown value '%s'\n" % name, 1)
        if "--measure" in args:
            lines = ["warning CS0000: MEASURE is not at the start of this line"]
            for seed in [int(s) for s in opts["--seeds"].split(",")]:
                points = 1 + tuning["ball_speed_per_hit"] // 30
                lines.append("MEASURE seed=%d points=%d score1=%d score2=%d ticks=%s total_hits=%d" % (
                    seed, points, seed % 2, points - seed % 2, opts["--ticks"], tuning["paddle_speed"] // 100 + seed))
            return done("\n".join(lines) + "\n")
        if "--record-sample" in opts:
            Path(opts["--record-sample"]).write_text(json.dumps({"seed": 12345, "tuning": tuning}), encoding="utf-8")
            return done("wrote %s (0 commands, 600 ticks)\n" % opts["--record-sample"])
        if "--replay" in opts:
            digest = hashlib.sha256(Path(opts["--replay"]).read_bytes()).hexdigest()
            return done("build noise\nSTATE_HASH=%s\nTICKS=600\n" % digest)
        raise AssertionError("unexpected runner call: %r" % (args,))


class ToolBase(Base):
    def setUp(self):
        super().setUp()
        shutil.rmtree(self.game)
        shutil.copytree(TEMPLATE, self.game, ignore=LEFT_OUT)
        self.lies_in(self.game)
        self.fake = FakeRunner()
        self.real_runner = experiment.runner
        patcher = mock.patch.object(experiment, "runner", self.fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def lies_in(self, game):
        """From here on the game is this folder."""
        self.game = game
        self.edir = game / "experiments"
        self.edir.mkdir(exist_ok=True)
        self.tuning = game / "Assets" / "tuning.json"
        self.sample = game / "tests" / "tapes" / "sample.json"
        self.expected = game / "tests" / "expected.json"

    def call(self, fn, *args, **kw):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = fn(*args, **kw)
        return result, out.getvalue(), err.getvalue()

    def cli(self, cmd, *argv):
        return self.call(experiment.main, [cmd, "--project-dir", str(self.game)] + list(argv))

    def ok(self, cmd, *argv):
        rc, out, err = self.cli(cmd, *argv)
        self.assertEqual((rc, err), (0, ""), out)
        return out

    def events_of(self, kind):
        return [e for e in self.log() if e["type"] == kind]

    def path(self, eid="E-0001"):
        return self.edir / (eid + ".json")

    def read(self, eid="E-0001"):
        return json.loads(self.path(eid).read_text(encoding="utf-8"))

    def put(self, exp, eid="E-0001"):
        self.edir.mkdir(exist_ok=True)
        self.path(eid).write_text(exp if isinstance(exp, str) else json.dumps(exp), encoding="utf-8")

    def edit(self, eid="E-0001", **over):
        exp = self.read(eid)
        exp.update(over)
        self.put(exp, eid)
        return exp

    def draft(self, seeds=(1, 2), ticks=600, **over):
        """A draft filled in the way the skill would."""
        eid = self.ok("new", "--ask", "rallies end too fast").splitlines()[0]  # a note about another pick may follow
        self.edit(eid, variants=[dict(v) for v in VARIANTS], measures=[dict(m) for m in MEASURES],
                  fixed={"seeds": list(seeds), "ticks": ticks}, **over)
        return eid

    def approved(self, **over):
        eid = self.draft(**over)
        self.ok("approve", eid)
        return eid

    def ran(self, **over):
        eid = self.approved(**over)
        self.ok("run", eid)
        return eid

    def decided(self, choice="a"):
        eid = self.ran()
        self.ok("shortlist", eid, "a", "b")
        self.ok("decide", eid, choice, "--reason", "it felt right")
        return eid

    def building(self):
        eid = self.decided()
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0001", "building")[0], 0)
        return eid

    def state(self, status):
        """A record in the given status, and the arguments that would act on it."""
        return {"draft": self.draft, "approved": self.approved, "ran": self.ran, "decided": self.decided,
                "abandoned": lambda: self.ok("abandon", self.draft(), "--reason", "no longer needed") and "E-0001",
                }[status]()

    def ticket_files(self):
        return sorted(p.name for p in (self.game / "tickets").glob("T-*.md"))

    def ticket_text(self, tid="T-0001"):
        return (self.game / "tickets" / (tid + ".md")).read_text(encoding="utf-8")

    def afresh(self):
        """A game in which nothing was opened yet. The log goes too: a ticket's number is never given twice."""
        for folder in (self.edir, self.game / "tickets", self.game / ".studio"):
            shutil.rmtree(folder, ignore_errors=True)
        for path in (self.tuning, self.events):
            path.unlink(missing_ok=True)
        for path in (self.sample, self.expected):
            shutil.copyfile(TEMPLATE / path.relative_to(self.game), path)

    def snapshot(self):
        """Every file the tool may write, with its bytes."""
        files = {}
        for d in ("experiments", "tickets", "tests", "Assets", ".studio"):
            for p in sorted((self.game / d).rglob("*")):
                if p.is_file():
                    try:
                        files[str(p.relative_to(self.game))] = p.read_bytes()
                    except PermissionError:  # on Windows nobody can read a file that another program has locked
                        files[str(p.relative_to(self.game))] = "locked"
        return files

    def refused(self, control, cmd, *argv):
        """The command is refused: exit 1, one control.blocked event, nothing written. Returns stderr."""
        before, blocked = self.snapshot(), len(self.events_of("control.blocked"))
        rc, out, err = self.cli(cmd, *argv)
        self.assertEqual((rc, out), (1, ""), err)
        self.assertIn("BLOCKED [%s] " % control, err)
        self.assertEqual(self.snapshot(), before)
        events = self.events_of("control.blocked")
        self.assertEqual(len(events), blocked + 1)
        self.assertEqual((events[-1]["control"], events[-1]["status"]), (control, "blocked"))
        return err

    def interrupted(self, cmd, *argv):
        """The command is stopped by Ctrl-C: exit 1 and one line that says so, no pages of Python. Returns stderr."""
        rc, _, err = self.cli(cmd, *argv)
        self.assertEqual((rc, err.count("\n")), (1, 1), err)
        self.assertTrue(err.startswith("STOP "), err)
        self.assertIn("stopped with Ctrl-C", err)
        return err

    def typed(self, words, tool="experiment.py"):
        """The command that a message names, between the marks it stands in. test_k_c27.CommandTests holds how it is written."""
        return "`%s`" % experiment_schema.command(self.game, words, tool)

    def stopped(self, cmd, *argv):
        """The command stops: exit 1, a STOP line, no event but that of a plan or a pick that was refused, nothing written. Returns stderr."""
        before, events = self.snapshot(), len(self.log())
        rc, out, err = self.cli(cmd, *argv)
        self.assertEqual((rc, out), (1, ""), err)
        self.assertTrue(err.startswith("STOP "), err)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual([e["type"] for e in self.log()[events:] if cmd not in ("approve", "decide") or e["type"] != "experiment.refused"], [])
        return err

    def args_for(self, cmd, eid="E-0001"):
        return {"new": ["--ask", "x"], "shortlist": [eid, "a"], "play-file": [eid, "a"],
                "decide": [eid, "a", "--reason", "r"], "abandon": [eid, "--reason", "r"]}.get(cmd, [eid])


class NewTests(ToolBase):
    def test_new_prints_the_id_and_writes_a_valid_draft(self):
        self.assertEqual(self.ok("new", "--ask", "rallies end too fast"), "E-0001\n")
        exp = self.read()
        self.assertEqual(list(exp), ["id", "status", "question", "request_ref", "baseline", "counters", "variants",
                                     "fixed", "measures", "results", "shortlist", "decision", "ticket", "applied"])
        self.assertEqual(exp, {
            "id": "E-0001", "status": "draft", "question": "rallies end too fast", "request_ref": None,
            "baseline": DEFAULTS, "counters": COUNTERS, "variants": [],
            "fixed": {"seeds": list(range(1, 21)), "ticks": 18000}, "measures": [],
            "results": None, "shortlist": [], "decision": None, "ticket": None, "applied": None})
        self.assertEqual(experiment_schema.validate(exp), [])
        self.assertEqual(self.fake.calls, [("--tuning-defaults",)])
        self.assertTrue(self.path().read_bytes().endswith(b"}\n"))

    def test_new_takes_the_next_free_id(self):
        self.ok("new", "--ask", "one")
        self.put(dict(self.read(), id="E-0007"), "E-0007")
        self.assertEqual(self.ok("new", "--ask", "two"), "E-0008\n")
        self.put(dict(self.read(), id="E-0010", status="abandoned", variants="oops"), "E-0010")  # abandoned counts too
        self.assertEqual(self.ok("new", "--ask", "three"), "E-0011\n")
        (self.edir / "E-9.json").write_text("{}", encoding="utf-8")  # not an id: it takes no number, and is in the way
        self.assertEqual(self.stopped("new", "--ask", "four"), "STOP E-9.json must be deleted or given its right name before "
                         "a new experiment can be opened: file name must look like E-0001.json\n")

    def test_a_number_is_given_out_once(self):
        """The next experiment would take over the ticket and the history of the one whose file is gone."""
        self.decided()
        self.path().unlink()
        self.assertEqual(self.ok("new", "--ask", "two"), "E-0002\n")  # the log knows E-0001, and T-0001 names it
        self.path("E-0002").unlink()
        self.assertEqual(self.ok("new", "--ask", "three"), "E-0003\n")  # only the log
        self.events.unlink()
        self.path("E-0003").unlink()
        self.assertEqual(self.ok("new", "--ask", "four"), "E-0002\n")  # only the ticket

    def test_new_makes_the_folder_with_the_file_that_keeps_godot_out_of_it(self):
        shutil.rmtree(self.edir)
        self.ok("new", "--ask", "one")
        self.assertEqual(sorted(p.name for p in self.edir.iterdir()), [".gdignore", "E-0001.json"])
        self.assertEqual((self.edir / ".gdignore").read_bytes(), b"")
        self.assertEqual(self.ok("new", "--ask", "two"), "E-0002\n")

    def test_new_stops_when_no_id_is_left(self):
        self.ok("new", "--ask", "one")
        self.put(dict(self.read(), id="E-9999"), "E-9999")
        self.assertIn("E-9999 is taken", self.stopped("new", "--ask", "x"))

    def test_new_emits_created_with_the_role_as_actor(self):
        os.environ["STUDIO_ROLE"] = "tech-lead"
        self.ok("new", "--ask", "rallies end too fast")
        (event,) = self.events_of("experiment.created")
        self.assertEqual((event["actor"], event["project"], event["summary"]),
                         ("tech-lead", "godot-game", "E-0001: rallies end too fast"))
        self.assertEqual(event["data"], {"experiment": "E-0001", "question": "rallies end too fast"})

    def test_new_makes_the_question_one_line(self):
        self.ok("new", "--ask", "rallies end\n too   fast\r\n")
        self.assertEqual(self.read()["question"], "rallies end too fast")

    def note(self, new, *waiting):
        return ("note: decided and not in the game yet: %s. %s was opened without it and can no longer be decided once such a "
                "pick goes in. Tell the person, and ask whether that pick shall go in first and this one be opened after it.\n"
                % (", ".join(waiting), new))

    def test_new_says_which_pick_still_waits(self):
        """Else the person tries out versions of a game that the next `apply` changes, and can pick none of them."""
        self.decided()
        self.assertEqual(self.ok("new", "--ask", "and the paddles?"), "E-0002\n" + self.note("E-0002", "E-0001 (a, T-0001)"))
        self.decided("b")
        self.assertEqual(self.ok("new", "--ask", "third"),
                         "E-0004\n" + self.note("E-0004", "E-0001 (a, T-0001)", "E-0003 (b, T-0002)"))
        self.call(ticket.move_ticket, self.game, "T-0001", "building")
        self.ok("apply", "E-0001")  # and with that E-0003's pick can go in no more: nothing waits
        self.assertEqual(self.ok("new", "--ask", "fourth"), "E-0005\n")
        self.assertEqual(self.ok("check").splitlines()[-1], "experiments ok")

    def test_new_has_nothing_to_say_about_what_does_not_wait(self):
        self.decided("none")
        self.ok("abandon", self.draft(), "--reason", "r")
        self.ran()
        self.assertEqual(self.ok("new", "--ask", "q"), "E-0004\n")

    def test_the_persons_words_may_begin_with_a_dash_or_a_slash(self):
        """As the skill says to write them: `--ask="-faster"`, and a blank before a slash, or Git Bash makes a path of it."""
        for typed, words in (("--ask=-faster", "-faster"), ("--ask= /faster", "/faster")):
            eid = self.ok("new", typed).strip()
            self.assertEqual(self.read(eid)["question"], words)
            self.ok("abandon", eid, typed.replace("--ask", "--reason"))
            self.assertEqual(self.read(eid)["abandon_reason"], words)
        with self.assertRaises(SystemExit) as stop:  # a word that begins with a dash is an option else, and that is no refusal
            self.cli("new", "--ask", "-faster")
        self.assertEqual(stop.exception.code, 2)

    def test_new_refuses_an_empty_question(self):
        for ask in ("", "  \n "):
            self.assertEqual(self.stopped("new", "--ask", ask), "STOP --ask must hold the person's question\n")
        self.assertEqual(self.fake.calls, [])

    def test_new_refuses_a_question_the_record_cannot_hold(self):
        err = self.stopped("new", "--ask", "rallies\x00end \x1b[31mtoo fast")
        self.assertTrue(err.startswith("STOP --ask must be plain text"), err)
        self.assertEqual(list(self.edir.glob("E-*.json")), [])

    def test_new_baseline_is_the_tuning_file_over_the_defaults(self):
        self.ok("apply", self.building())  # E-0001 leaves ball_speed_per_hit 30 in the game's tuning file
        full = dict(DEFAULTS, ball_speed_per_hit=30)
        self.tuning.write_text("\ufeff" + json.dumps(dict(reversed(list(full.items())))), encoding="utf-8")
        self.assertEqual(self.ok("new", "--ask", "q"), "E-0002\n")
        self.assertEqual(self.read("E-0002")["baseline"], full)
        self.assertEqual(list(self.read("E-0002")["baseline"]), sorted(DEFAULTS))

    NO_BASELINE = "STOP the game's values cannot be a baseline: "

    def test_new_refuses_a_tuning_file_no_experiment_wrote(self):
        for text in ('{"paddle_speed": 900}', json.dumps(DEFAULTS), "{}"):
            self.tuning.write_text(text, encoding="utf-8")
            self.assertEqual(self.stopped("new", "--ask", "q"), self.NO_BASELINE + NOT_WRITTEN + "\n")
        self.assertEqual(list(self.edir.glob("E-*.json")), [])
        self.tuning.unlink()
        self.assertEqual(self.ok("new", "--ask", "q"), "E-0001\n")

    def test_new_refuses_a_tuning_file_edited_by_hand_after_an_apply(self):
        self.ok("apply", self.building())
        applied = self.tuning.read_bytes()
        self.tuning.write_text(json.dumps(dict(DEFAULTS, ball_speed_per_hit=30, paddle_speed=900)), encoding="utf-8")
        self.assertEqual(self.stopped("new", "--ask", "q"), self.NO_BASELINE + "tuning.json differs from E-0001's "
                         "applied values (paddle_speed); only `experiment.py apply` writes this file, so restore it "
                         "from version control\n")
        self.tuning.unlink()  # the defaults are not the game's values either while E-0001 is applied
        self.assertEqual(self.stopped("new", "--ask", "q"), self.NO_BASELINE + "tuning.json is missing, but E-0001 is "
                         "applied; restore Assets/tuning.json from version control\n")
        self.tuning.write_bytes(applied)
        self.assertEqual(self.ok("new", "--ask", "q"), "E-0002\n")
        self.assertEqual(self.read("E-0002")["baseline"], dict(DEFAULTS, ball_speed_per_hit=30))

    def test_new_refuses_a_tuning_file_while_a_record_is_broken(self):
        """The broken record may be the one that wrote the file; nobody can say the file is an experiment's."""
        self.ok("apply", self.building())
        self.put("{nope", "E-0007")
        err = self.stopped("new", "--ask", "q")
        self.assertTrue(err.startswith(self.NOT_JSON % "E-0007"), err)
        self.assertNotIn("tuning.json", err)  # the file is what the last apply wrote: the record is the fault
        self.path("E-0007").unlink()
        self.ok("new", "--ask", "q")

    MUST_FIX = "STOP %s must be fixed or abandoned before a new experiment can be opened: "
    NOT_JSON = ("STOP %s must be put back from version control (or deleted, when it was never saved there) before a new "
                "experiment can be opened: not valid JSON: ")

    def test_new_refuses_a_broken_record_on_the_default_values_too(self):
        """Before: with no tuning file a broken record was passed over, applied or not."""
        self.put("{nope", "E-0007")
        calls = len(self.fake.calls)
        err = self.stopped("new", "--ask", "q")
        self.assertTrue(err.startswith(self.NOT_JSON % "E-0007"), err)
        self.assertEqual(self.fake.calls[calls:], [])  # said before the game is started
        self.path("E-0007").unlink()
        self.assertEqual(self.ok("new", "--ask", "q"), "E-0001\n")

    def test_new_never_takes_the_defaults_while_an_applied_record_is_hidden_by_a_broken_one(self):
        self.ok("apply", self.building())
        kept = self.tuning.read_bytes()
        self.tuning.unlink()
        self.put("{", "E-0009")
        self.assertTrue(self.stopped("new", "--ask", "third").startswith(self.NOT_JSON % "E-0009"))
        self.path("E-0009").unlink()
        self.assertEqual(self.stopped("new", "--ask", "third"), self.NO_BASELINE + "tuning.json is missing, but E-0001 "
                         "is applied; restore Assets/tuning.json from version control\n")
        self.tuning.write_bytes(kept)
        self.assertEqual(self.ok("new", "--ask", "third"), "E-0002\n")

    def test_new_names_each_kind_of_broken_record(self):
        self.ok("new", "--ask", "q")
        self.edit(variants=[{"id": "a", "values": {"ball_spin": 5}, "tests": "spin"}])
        self.assertEqual(self.stopped("new", "--ask", "q"),
                         self.MUST_FIX % "E-0001" + "variant a: 'ball_spin' is not one of this game's values\n")
        self.ok("abandon", "E-0001", "--reason", "needs code, not a number")  # the way out it names
        self.assertEqual(self.ok("new", "--ask", "q"), "E-0002\n")
        self.ok("approve", self.draft())  # E-0003
        self.edit("E-0003", fixed={"seeds": [9], "ticks": 600})
        self.assertEqual(self.stopped("new", "--ask", "q"),
                         self.MUST_FIX % "E-0003" + "the plan was changed after it was approved\n")

    def test_what_new_says_about_a_broken_record_helps(self):
        """"Fixed or abandoned" is said only where `abandon` works: before, it was said of every broken record."""
        self.ok("abandon", self.draft(), "--reason", "r")
        good, opened = self.read(), " before a new experiment can be opened: "

        def said(name, text):
            self.put(text, name)
            return self.stopped("new", "--ask", "q")

        misnamed = "STOP %s must be deleted or given its right name" + opened + "file name must look like E-0001.json\n"
        for name in ("E-7", "E-0001 - Kopie", "E-0001 (1)"):
            self.assertEqual(said(name, json.dumps(good)), misnamed % (name + ".json"))
            self.path(name).unlink()
        back = "STOP E-0002 must be put back from version control (or deleted, when it was never saved there)" + opened
        for text, why in (("{nope", "not valid JSON: "), ("", "not valid JSON: "), ("[]", "experiment must be a JSON object\n")):
            self.assertTrue(said("E-0002", text).startswith(back + why), text)
            self.assertIn("; put it back from version control, or delete it when it was never saved there\n",
                          self.stopped("abandon", "E-0002", "--reason", "r"))
        both = "<<<<<<< HEAD\n%s\n=======\n%s\n>>>>>>> origin/main\n" % ((json.dumps(good),) * 2)
        self.assertTrue(said("E-0002", both).startswith("STOP E-0002 must be made readable" + opened + "not valid JSON: git could not "))
        err = self.stopped("abandon", "E-0002", "--reason", "r")
        self.assertTrue(err.startswith("STOP E-0002.json is not valid JSON: git could not put two versions of it together"), err)
        self.assertNotIn("delete it", err)  # both would be gone
        self.path("E-0002").unlink()
        self.path("E-0002").mkdir()
        self.assertTrue(self.stopped("new", "--ask", "q").startswith("STOP E-0002 must be made readable" + opened + "cannot read: "))
        self.path("E-0002").rmdir()
        draft = dict(good, id="E-0002", status="draft")
        del draft["abandon_reason"]
        for exp, why in ((dict(draft, question=""), "'question' must be a non-empty single line"),
                         (dict(draft, id="E-0009"), "'id' must match the file name")):
            self.assertEqual(said("E-0002", json.dumps(exp)),
                             "STOP E-0002 must be corrected in experiments/E-0002.json" + opened + why + "\n")
            self.assertIn("; correct that in experiments/E-0002.json first", self.refused("C27", "abandon", "E-0002", "--reason", "r"))
        # and where it says so, it does work
        self.assertEqual(said("E-0002", json.dumps(dict(draft, measures="x"))),
                         "STOP E-0002 must be fixed or abandoned" + opened + "'measures' must be a list of {name, kind, of}\n")
        self.ok("abandon", "E-0002", "--reason", "r")
        self.ok("new", "--ask", "q")

    def test_new_does_not_call_a_pick_that_is_in_the_game_something_to_abandon(self):
        self.ok("apply", self.building())
        self.edit(fixed={"seeds": [9], "ticks": 600})
        self.assertEqual(self.stopped("new", "--ask", "q"), "STOP E-0001 must be put back from version control before a new "
                         "experiment can be opened: the plan was changed after it was approved\n")

    def test_new_does_not_mind_an_abandoned_record_whatever_is_wrong_with_it(self):
        self.ok("abandon", self.draft(), "--reason", "r")
        self.edit(question="", variants="oops", results=5)
        self.assertEqual(self.ok("new", "--ask", "q"), "E-0002\n")

    def request(self, rid="R-0001"):
        (self.game / "requests").mkdir(exist_ok=True)
        (self.game / "requests" / (rid + ".json")).write_text("{}", encoding="utf-8")

    def test_new_takes_the_request_it_answers(self):
        self.request("R-0001")
        self.assertEqual(self.ok("new", "--ask", "q", "--request-ref", "R-0001"), "E-0001\n")
        self.assertEqual(self.read()["request_ref"], "R-0001")
        self.assertEqual(experiment_schema.validate(self.read()), [])
        self.assertEqual(experiment_schema.contract_problems(self.game)[0], [])
        self.assertEqual(self.events_of("experiment.created")[-1]["data"],
                         {"experiment": "E-0001", "question": "q", "request": "R-0001"})
        self.ok("new", "--ask", "q")
        self.assertIsNone(self.read("E-0002")["request_ref"])
        self.assertEqual(self.events_of("experiment.created")[-1]["data"], {"experiment": "E-0002", "question": "q"})

    def test_new_refuses_a_request_that_does_not_exist(self):
        self.request("R-0001")
        self.assertEqual(self.stopped("new", "--ask", "q", "--request-ref", "R-0009"),
                         "STOP request_ref R-0009 does not exist\n")
        for ref in ("R-1", "r-0001", "../requests/R-0001", "R-0001.json", "", " R-0001"):
            with self.subTest(ref=ref):
                self.assertEqual(self.stopped("new", "--ask", "q", "--request-ref", ref),
                                 "STOP --request-ref must be a request id like R-0001\n")
        self.assertEqual(self.fake.calls, [])  # refused before the game is started
        self.assertEqual(list(self.edir.glob("E-*.json")), [])

    def test_new_stops_on_a_tuning_file_it_cannot_use(self):
        for text, why in (("{nope", "not valid JSON: "), ("[1]", "must be a JSON object of name to whole number"),
                          ('{"paddle_speed": 1.5}', "'paddle_speed' must be a whole number"),
                          ('{"paddle_speed": true}', "'paddle_speed' must be a whole number")):
            self.tuning.write_text(text, encoding="utf-8")
            err = self.stopped("new", "--ask", "q")
            self.assertTrue(err.startswith(self.NO_BASELINE + "tuning.json: " + why), err)
            self.assertTrue(err.endswith(MALFORMED + "\n"), err)
        self.tuning.write_text('{"warp": 3}', encoding="utf-8")  # a name the game does not have, in a file nobody applied
        self.assertEqual(self.stopped("new", "--ask", "q"), self.NO_BASELINE + NOT_WRITTEN + "\n")
        self.assertEqual(list(self.edir.glob("E-*.json")), [])

    def test_new_says_so_when_the_game_has_no_number_or_counts_nothing(self):
        """Such a game is at its beginning, and no fault: before, it was "cannot read the game's values"."""
        for defaults, counters, why in (
                ({}, COUNTERS, "this game has no number yet that can be changed, so there is nothing to try out; ask for one "
                               "with /request"),
                ({}, [], "this game has no number yet that can be changed, so there is nothing to try out; ask for one with "
                         "/request"),
                (DEFAULTS, [], "this game counts nothing yet, so nothing can be measured; ask for a counter with /request")):
            said = json.dumps({"defaults": defaults, "counters": counters})
            self.fake.fail = lambda args, said=said: done(said + "\n")
            self.assertEqual(self.stopped("new", "--ask", "q"), "STOP %s\n" % why)
        self.assertEqual(list(self.edir.glob("E-*.json")), [])
        self.assertIn("/request", (REPO / ".claude/skills/run-experiment/SKILL.md").read_text(encoding="utf-8"))

    def test_new_stops_without_dotnet(self):
        with mock.patch.object(experiment, "runner", lambda game, *args: None):
            err = self.stopped("new", "--ask", "q")
        self.assertEqual(err, "STOP dotnet was not found; an experiment needs it to read the game's values\n")

    def test_new_stops_when_the_runner_fails_or_says_nothing_usable(self):
        answers = [done("", "ERROR: InvalidOperationException: boom\n", 1), done("built ok\n"),
                   done('{"defaults": [], "counters": ["a"]}\n'), done('{"defaults": {"a": 1}, "counters": {}}\n'),
                   done('{"defaults": {"a": 1}}\n'), done('{"counters": ["a"]}\n'),
                   done('{"defaults": {"a": 1.5}, "counters": ["a"]}\n'), done('{"defaults": {"A": 1}, "counters": ["a"]}\n'),
                   done('{"defaults": {"a": 1}, "counters": ["a", "a"]}\n'), done('["defaults"]\n')]
        for answer in answers:
            self.fake.fail = lambda args, answer=answer: answer
            err = self.stopped("new", "--ask", "q")
            self.assertIn("cannot read the game's values", err)
        self.fake.fail = lambda args: answers[0]
        self.assertIn("ERROR: InvalidOperationException: boom", self.stopped("new", "--ask", "q"))

    def test_new_stops_when_the_game_is_not_a_directory(self):
        rc, out, err = self.call(experiment.main, ["new", "--project-dir", str(self.tmp / "nope"), "--ask", "q"])
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("is not a directory", err)

    def test_new_stops_when_the_record_cannot_be_written(self):
        shutil.rmtree(self.edir, ignore_errors=True)
        self.edir.write_text("not a folder", encoding="utf-8")
        rc, out, err = self.cli("new", "--ask", "q")
        self.assertEqual((rc, out), (1, ""))
        self.assertTrue(err.startswith("STOP "), err)
        self.assertEqual(self.events_of("experiment.created"), [])

    def test_new_on_a_full_disk_leaves_no_empty_record(self):
        class Full(io.FileIO):
            def write(self, data):
                raise OSError(28, "No space left on device")

        with mock.patch.object(experiment.records, "open", Full, create=True):
            self.assertIn("cannot write", self.stopped("new", "--ask", "q"))
        self.assertEqual(list(self.edir.glob("E-*")), [])

    def test_real_runner_returns_none_without_dotnet(self):
        with mock.patch.object(experiment.shutil, "which", return_value=None):
            self.assertIsNone(self.real_runner(self.game, "--tuning-defaults"))

    def test_real_runner_calls_dotnet_run_in_the_game(self):
        seen = []

        def run(cmd, cwd, timeout):
            seen.append((cmd, cwd))
            return done("built\n" if "build" in cmd else "x\n")
        with mock.patch.object(experiment.shutil, "which", return_value="dotnet-exe"), \
                mock.patch.object(fc, "build_folder", return_value="new"), mock.patch.object(experiment.godot_run, "completed", run):
            self.assertEqual(self.real_runner(self.game, "--measure", "--ticks=60").stdout, "x\n")
        self.assertEqual([cmd for cmd, _ in seen], [
            ["dotnet-exe", "build", "SimTests", "-nologo", "-v:q", "--artifacts-path", "new", *fc.DOTNET_BUILD_ALONE],
            ["dotnet-exe", "run", "--no-build", "--artifacts-path", "new", *fc.DOTNET_RUN_ALONE, "--project", "SimTests", "--",
             "--measure", "--ticks=60"]])
        self.assertEqual([cwd for _, cwd in seen], [self.game] * 2)

    def test_real_runner_says_the_first_error_of_a_build_that_failed_and_runs_nothing(self):
        seen = []

        def run(cmd, cwd, timeout):
            seen.append(cmd)
            return subprocess.CompletedProcess(cmd, 1, "\n  Assets\\Sim\\X.cs(3,1): error CS1002: ; expected [x.csproj]\n"
                                               "  X.cs(9,1): error CS0246: no Y\n\nTime Elapsed 00:00:01\n", "")
        with mock.patch.object(experiment.shutil, "which", return_value="dotnet-exe"), \
                mock.patch.object(experiment.godot_run, "completed", run):
            result = self.real_runner(self.game, "--measure")
        self.assertEqual(len(seen), 1)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(experiment._last_line(result),
                         "the game's SimTests do not build: Assets\\Sim\\X.cs(3,1): error CS1002: ; expected [x.csproj]")

    def test_real_runner_says_that_there_is_nothing_to_build_with(self):
        # The .NET that only runs programs cannot build. The last line dotnet prints then is a web address.
        for said in ("No .NET SDKs were found.", "A compatible .NET SDK was not found."):
            text = ("The command could not be loaded, possibly because:\n  * You intended to execute a .NET SDK command:\n      %s\n\n"
                    "Learn about SDK resolution:\nhttps://aka.ms/dotnet/sdk-not-found\n" % said)
            with mock.patch.object(experiment.shutil, "which", return_value="dotnet-exe"), \
                    mock.patch.object(experiment.godot_run, "completed", return_value=done("", text, 155)):
                result = self.real_runner(self.game, "--measure")
            self.assertEqual(experiment._last_line(result), "the game's SimTests do not build: " + said)

    def test_a_game_that_does_not_build_gets_no_record_and_the_skill_explains_the_line(self):
        self.fake.fail = lambda args: done("", "the game's SimTests do not build: A.cs(3,1): error CS1002: ; expected [x.csproj]\n", 1)
        before = self.snapshot()
        rc, out, err = self.cli("new", "--ask", "q")
        self.assertEqual((rc, out), (1, ""))
        self.assertEqual(self.snapshot(), before)
        self.assertIn("| `" + err.split("A.cs")[0], told())

    def test_real_runner_turns_a_crash_into_a_failed_result(self):
        for error in (OSError("no exec"), subprocess.TimeoutExpired("dotnet", 5)):
            with mock.patch.object(experiment.shutil, "which", return_value="dotnet-exe"), \
                    mock.patch.object(experiment.godot_run, "completed", side_effect=error):
                result = self.real_runner(self.game, "--measure")
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(result.stderr.strip())
        with mock.patch.object(experiment.shutil, "which", return_value="dotnet-exe"), \
                mock.patch.object(fc, "build_folder", side_effect=OSError("disk full")):
            self.assertIn("disk full", self.real_runner(self.game, "--measure").stderr)


class CheckTests(ToolBase):
    def test_check_with_no_experiments(self):
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_check_reports_drafts_and_stays_ok(self):
        self.ok("new", "--ask", "one")
        self.draft()
        self.assertEqual(self.ok("check"),
                         "DRAFT E-0001: not ready to approve (2 things missing); run " + self.typed("check E-0001")
                         + " for details\n"
                         "DRAFT E-0002: ready to approve\nexperiments ok\n")

    def test_check_says_one_thing_in_the_singular(self):
        self.ok("new", "--ask", "one")
        self.edit(variants=[dict(VARIANTS[0])])
        self.assertIn("(1 thing missing)", self.ok("check"))

    def test_check_reports_contract_problems_and_fails(self):
        self.draft()
        self.edit(question="")
        self.put("{nope", "E-0002")
        self.put("[]", "E-0003")
        self.put(dict(self.read(), question="q"), "E-0004")  # its id says E-0001
        rc, out, err = self.cli("check")
        self.assertEqual((rc, err), (1, ""))
        lines = out.splitlines()
        self.assertIn("PROBLEM E-0001: 'question' must be a non-empty single line", lines)
        self.assertTrue(any(l.startswith("PROBLEM E-0002: not valid JSON") for l in lines), out)
        self.assertIn("PROBLEM E-0003: experiment must be a JSON object", lines)
        self.assertIn("PROBLEM E-0004: 'id' must match the file name", lines)
        self.assertNotIn("experiments ok", out)
        self.assertEqual(self.log()[-1]["type"], "experiment.created")  # check emits nothing

    def test_check_reports_a_ticket_and_an_experiment_that_do_not_agree(self):
        self.decided()
        (self.game / "tickets" / "T-0001.md").unlink()
        (self.game / "tickets" / "T-0002.md").write_text(
            "---\nid: T-0002\ntitle: t\nstage: backlog\nexperiment_ref: E-0042\nkind: tuning\n---\n", encoding="utf-8")
        rc, out, err = self.cli("check")
        self.assertEqual((rc, err), (1, ""))
        self.assertEqual(out, "PROBLEM E-0001: its ticket T-0001 does not exist; " + self.typed("apply E-0001")
                              + " makes it again\n"
                              "PROBLEM T-0002: experiment_ref E-0042 does not exist; correct the experiment_ref line "
                              "in tickets/T-0002.md or delete that file\n")

    def test_check_reports_a_tuning_file_no_experiment_wrote(self):
        self.draft()
        self.tuning.write_text('{"paddle_speed": 1200}', encoding="utf-8")
        rc, out, err = self.cli("check")
        self.assertEqual((rc, err), (1, ""))
        self.assertEqual(out, "PROBLEM " + NOT_WRITTEN + "\nDRAFT E-0001: ready to approve\n")
        self.tuning.write_text("{nope", encoding="utf-8")
        self.assertTrue(self.cli("check")[1].startswith("PROBLEM tuning.json: not valid JSON: "))

    def test_check_reports_a_badly_named_file(self):
        self.draft()
        shutil.copy(self.path(), self.edir / "E-0001 copy.json")
        rc, out, err = self.cli("check")
        self.assertEqual((rc, err), (1, ""))
        self.assertEqual(out, "PROBLEM E-0001 copy.json: file name must look like E-0001.json\n"
                              "DRAFT E-0001: ready to approve\n")

    def test_check_reports_a_plan_or_a_table_edited_by_hand(self):
        self.approved()
        self.edit(fixed={"seeds": [1, 2, 3], "ticks": 600})
        self.assertEqual(self.cli("check")[:2], (1, "PROBLEM E-0001: the plan was changed after it was approved\n"))
        self.afresh()
        self.ran()
        self.assertEqual(self.ok("check"), "experiments ok\n")
        results = self.read()["results"]
        results["rows"][1]["measures"]["hits_per_point"] = 9.75
        self.edit(results=results)
        self.assertEqual(self.cli("check")[:2], (1, "PROBLEM E-0001: the results table was edited by hand\n"))
        self.edit(results=dict(results, plan="0" * 64))
        self.assertEqual(self.cli("check")[:2],
                         (1, "PROBLEM E-0001: the results table no longer matches the approved plan\n"))

    def test_check_says_exactly_what_check_c27_says(self):
        self.decided()
        self.put("[]", "E-0002")
        (self.game / "tickets" / "T-0001.md").unlink()
        said = experiment_schema.contract_problems(self.game, experiment_schema.limits_from({}))[0]
        self.assertEqual(len(said), 2)
        self.assertEqual(self.cli("check")[1], "".join("PROBLEM %s\n" % p for p in said))
        self.assertEqual(checks.check_c27(checks.Runner(self.game)), ("fail", " | ".join(said)))
        self.assertFalse(hasattr(experiment, "_contract_problems"))
        self.assertFalse(hasattr(experiment, "TUNING_FILE"))  # one constant, the schema's

    def test_the_tool_pins_with_the_schemas_digests(self):
        self.ran()
        exp = self.read()
        self.assertEqual(exp["approved_plan"], experiment_schema.plan_digest(exp))
        self.assertEqual(exp["results"]["plan"], experiment_schema.plan_digest(exp))
        self.assertEqual(exp["results"]["digest"], experiment_schema.rows_digest(exp["results"]["rows"]))
        self.assertEqual(exp["approved_plan"], plan_digest(exp))  # and they are what they always were
        self.assertEqual(exp["results"]["digest"], digest(exp["results"]["rows"]))
        for name in ("_digest", "_plan_digest", "PLAN_FIELDS"):
            self.assertFalse(hasattr(experiment, name), name)

    def test_check_holds_records_to_the_studio_limits(self):
        self.draft()
        (self.root / "studio.json").write_text(json.dumps({"budgets": {"experiment_variants": 1}}), encoding="utf-8")
        rc, out, _ = self.cli("check")
        self.assertEqual(rc, 1)
        self.assertIn("PROBLEM E-0001: 1 variants at most; this has 2 (the limit is budgets.experiment_variants "
                      "in studio.json)", out)

    def test_check_one_ready(self):
        self.assertEqual(self.ok("check", self.draft()), "E-0001: ready to approve\n")

    def test_check_one_lists_what_is_missing(self):
        self.ok("new", "--ask", "one")
        rc, out, err = self.cli("check", "E-0001")
        self.assertEqual((rc, err), (1, ""))
        self.assertEqual(out, "PROBLEM E-0001: 'variants' needs at least one variant\n"
                              "PROBLEM E-0001: 'measures' needs at least one measure\n")

    def test_check_one_that_is_not_a_draft(self):
        self.approved()
        rc, out, _ = self.cli("check", "E-0001")
        self.assertEqual((rc, out), (1, "PROBLEM E-0001: cannot be approved: it is already approved\n"))
        self.ok("run", "E-0001")
        rc, out, _ = self.cli("check", "E-0001")
        self.assertEqual((rc, out), (1, 'PROBLEM E-0001: cannot be approved: its status is "ran" and only a draft '
                                        'can be approved\n'))

    def test_check_one_with_the_wrong_id_inside(self):
        self.draft()
        self.put(self.read(), "E-0002")
        rc, out, _ = self.cli("check", "E-0002")
        self.assertEqual((rc, out), (1, "PROBLEM E-0002: 'id' must match the file name E-0002.json\n"))

    def test_check_and_list_are_open_to_the_builder(self):
        self.draft()
        os.environ["STUDIO_ROLE"] = "builder"
        self.assertIn("experiments ok", self.ok("check"))
        self.assertIn("ready to approve", self.ok("check", "E-0001"))
        self.assertIn("E-0001", self.ok("list"))


class BadIdTests(ToolBase):
    def test_a_bad_id_or_a_missing_or_broken_file_stops_every_command(self):
        self.draft()
        self.put("{nope", "E-0002")
        self.put("[1]", "E-0003")
        for cmd in ("check",) + WRITERS[1:]:
            for eid, why in (("E-1", "'E-1' is not an experiment id. Use the form E-0001."),
                             ("../E-0001", "is not an experiment id"), ("E-0009", "No such experiment: "),
                             ("E-0002", "E-0002.json is not valid JSON"),
                             ("E-0003", "E-0003.json must hold a JSON object")):
                with self.subTest(cmd=cmd, eid=eid):
                    self.assertIn(why, self.stopped(cmd, *self.args_for(cmd, eid)))

    def test_a_file_that_cannot_be_read_is_not_called_missing(self):
        self.path("E-0005").mkdir(parents=True)
        self.assertIn("E-0005 cannot be read", self.stopped("approve", "E-0005"))


class BuilderTests(ToolBase):
    def test_the_builder_is_refused_every_command_that_writes(self):
        self.building()
        os.environ["STUDIO_ROLE"] = " Builder "
        for cmd in WRITERS:
            with self.subTest(cmd=cmd):
                err = self.refused("C3", cmd, *self.args_for(cmd))
                self.assertTrue(err.startswith(
                    "BLOCKED [C3] C3 spec change control (P1): role 'builder' may not edit experiments/ "
                    "(experiment.py %s" % cmd), err)
                event = self.events_of("control.blocked")[-1]
                self.assertEqual(event["actor"], "builder")
                self.assertTrue(event["data"]["command"].startswith("experiment.py %s" % cmd))

    def test_a_role_that_names_no_role_is_refused_as_the_builder(self):
        self.draft()
        for role in ("bu ilder", "nobody"):
            with self.subTest(role=role):
                os.environ["STUDIO_ROLE"] = role
                err = self.refused("C3", "approve", "E-0001")
                self.assertTrue(err.startswith(
                    "BLOCKED [C3] C3 spec change control (P1): role 'builder' may not edit experiments/ "
                    "(experiment.py approve E-0001)"), err)
                event = self.events_of("control.blocked")[-1]
                self.assertEqual((event["actor"], event["data"]),
                                 ("builder", {"command": "experiment.py approve E-0001", "studio_role": role}))
                self.assertEqual(self.read()["status"], "draft")
                for cmd in WRITERS:
                    self.refused("C3", cmd, *self.args_for(cmd))
        os.environ.pop("STUDIO_ROLE")
        self.ok("approve", "E-0001")
        os.environ["STUDIO_ROLE"] = "QA "  # a role that is known once trimmed and in lower case
        self.ok("run", "E-0001")
        self.assertEqual(self.events_of("experiment.ran")[-1]["actor"], "qa")

    def test_a_c27_refusal_under_an_unknown_role_never_happens_but_a_known_one_carries_no_raw_role(self):
        self.ok("new", "--ask", "q")
        os.environ["STUDIO_ROLE"] = " Tech-Lead "
        self.refused("C27", "run", "E-0001")
        event = self.events_of("control.blocked")[-1]
        self.assertEqual(event["actor"], "tech-lead")
        self.assertNotIn("studio_role", event["data"])

    def test_the_builder_is_refused_before_the_runner_or_the_id_is_looked_at(self):
        os.environ["STUDIO_ROLE"] = "builder"
        self.refused("C3", "new", "--ask", "q")
        self.refused("C3", "run", "not-an-id")
        self.assertEqual(self.fake.calls, [])


class OnlyThePersonTests(ToolBase):
    """`approve`, `decide` and `abandon` record what the person decided (P6). Before, the tool took every agent's word for it:
    only the guard before a command could stop that, and it does not run in every session."""
    DECIDING = (("approve", (), "The approval of E-0001"), ("decide", ("a", "--reason", "r"), "The decision on E-0001"),
                ("decide", ("none", "--reason", "r"), "The decision on E-0001"), ("abandon", ("--reason", "r"), "Giving up E-0001"))
    ENDS = " An experiment is decided on the dashboard, in the conversation or in such a terminal.\n"

    def ready_for(self, cmd):
        """The person could give this command now."""
        self.afresh()
        if cmd == "approve":
            self.draft()
        else:
            self.ok("shortlist", self.ran(), "a", "b")

    def test_no_agent_decides(self):
        roles = [role for role in fc.ACTORS if role not in ("human", "builder")]  # BuilderTests has the builder: C3
        self.assertEqual(len(roles), 6)
        for cmd, more, what in self.DECIDING:
            self.ready_for(cmd)
            for role in roles:
                with self.subTest(cmd=cmd, more=more, role=role), mock.patch.dict(os.environ, STUDIO_ROLE=role):
                    calls = len(self.fake.calls)
                    self.assertEqual(self.refused("C27", cmd, "E-0001", *more), BLOCKED_C27 + what + (
                        " is for the person alone, and here the role %r asks. Say what you advise and why, and end your work with "
                        "that: the person decides in the conversation, on the dashboard or in a terminal of their own." % role)
                        + self.ENDS)
                    event = self.events_of("control.blocked")[-1]
                    self.assertEqual((event["actor"], event["data"]), (role, {"experiment": "E-0001"}))
                    self.assertEqual(len(self.fake.calls), calls)  # and the game was not started for it
            self.ok(cmd, "E-0001", *more)
            self.assertEqual(self.log()[-1]["actor"], "human")

    def test_an_agents_own_command_is_refused_when_it_is_typed(self):
        """`--as` is what the guard puts into the command of an agent. Without it the same command is the person's."""
        self.ready_for("abandon")
        before = self.snapshot()

        def typed(*argv):
            return subprocess.run([sys.executable, str(REPO / "tools" / "experiment.py")] + list(argv), capture_output=True,
                                  encoding="utf-8", errors="replace", env=self.env)
        for cmd, more, what in self.DECIDING:
            with self.subTest(cmd=cmd, more=more):
                said = typed("--as", "qa/T-0001", cmd, "--project-dir", str(self.game), "E-0001", *more)
                self.assertEqual((said.returncode, said.stdout), (1, ""))
                self.assertTrue(said.stderr.startswith(BLOCKED_C27 + what + " is for the person alone, and here the role 'qa' "
                                                       "asks. "), said.stderr)
                self.assertEqual((self.snapshot(), self.events_of("control.blocked")[-1]["actor"]), (before, "qa"))
        said = typed("decide", "--project-dir", str(self.game), "E-0001", "none", "--reason", "r")
        self.assertEqual((said.returncode, said.stdout, said.stderr),
                         (0, "E-0001: decided none; the current values stay\n", ""))
        self.assertEqual(self.events_of("experiment.decided")[-1]["actor"], "human")

    def test_inside_claude_code_a_decision_counts_only_where_the_guards_run(self):
        """There an agent's command looks like the person's when nothing has put its name into it."""
        for cmd, more, what in self.DECIDING:
            self.ready_for(cmd)
            with self.subTest(cmd=cmd, more=more), mock.patch.dict(os.environ, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s-1"):
                shutil.rmtree(self.events.parent / "sessions", ignore_errors=True)
                err = self.refused("C27", cmd, "E-0001", *more)
                self.assertTrue(err.startswith(BLOCKED_C27 + what + " is for the person alone, and nobody can tell here whether "
                                               "the person asks or an agent: the studio's guards have left no mark in this "
                                               "session yet."), err)
                self.assertTrue(err.endswith(" Two ways are always open to the person: the dashboard, and a terminal outside "
                                             "Claude Code." + self.ENDS), err)
                self.assertIsNone(fc.note_guards("s-1"))  # as the guard does before every command
                self.ok(cmd, "E-0001", *more)

    def test_a_decision_with_expect_counts_only_for_the_record_as_it_was_read(self):
        """The dashboard sends the version that the person had before them: an agent may have written in the record since."""
        for cmd, more, _ in self.DECIDING:
            self.ready_for(cmd)
            read = records.fingerprint(self.read())
            self.edit(question="something else")
            for old in (read, "--", "0" * 64):
                calls = len(self.fake.calls)
                self.assertIn("E-0001 was not changed: it says something else since it was read. Read it again, then decide.",
                              self.refused("C27", cmd, "E-0001", *more, "--expect=" + old))
                self.assertEqual(len(self.fake.calls), calls)
            self.assertEqual(len(self.events_of("experiment.refused")), 3 if cmd == "decide" else 0, cmd)
            self.ok(cmd, "E-0001", *more, "--expect", records.fingerprint(self.read()))

    def test_every_other_command_is_open_to_the_agents_and_the_log_says_whose_it_was(self):
        def as_role(role, cmd, *argv):
            with mock.patch.dict(os.environ, STUDIO_ROLE=role):
                return self.ok(cmd, *argv)
        self.assertEqual(as_role("designer", "new", "--ask", "q"), "E-0001\n")
        self.edit(variants=[dict(v) for v in VARIANTS], measures=[dict(m) for m in MEASURES], fixed={"seeds": [1], "ticks": 60})
        as_role("designer", "check", "E-0001")
        self.ok("approve", "E-0001")
        as_role("tech-lead", "run", "E-0001")
        as_role("designer", "shortlist", "E-0001", "a")
        as_role("designer", "play-file", "E-0001", "a")
        self.ok("decide", "E-0001", "a", "--reason", "r")
        self.call(ticket.move_ticket, self.game, "T-0001", "building")
        as_role("qa", "apply", "E-0001")
        as_role("reviewer", "check")
        as_role("reviewer", "list")
        self.assertEqual([(e["type"], e["actor"]) for e in self.log() if e["type"].startswith("experiment.")], [
            ("experiment.created", "designer"), ("experiment.approved", "human"), ("experiment.ran", "tech-lead"),
            ("experiment.decided", "human"), ("experiment.applied", "qa")])


class ApproveTests(ToolBase):
    def test_approve(self):
        eid = self.draft()
        before = self.read()
        self.assertEqual(self.ok("approve", eid), "E-0001: approved\n")
        exp = self.read()
        self.assertEqual(exp, dict(before, status="approved", approved_plan=plan_digest(before)))
        self.assertRegex(exp["approved_plan"], r"\A[0-9a-f]{64}\Z")
        self.assertEqual(experiment_schema.validate(exp), [])
        (event,) = self.events_of("experiment.approved")
        self.assertEqual((event["actor"], event["summary"]), ("human", "E-0001 approved: 2 variants"))
        self.assertEqual(event["data"], {"experiment": "E-0001", "variants": ["a", "b"]})

    def test_approve_refuses_a_request_that_does_not_exist(self):
        eid = self.draft(request_ref="R-0009")
        self.assertEqual(self.cli("check", eid), (1, "PROBLEM E-0001: request_ref R-0009 does not exist\n", ""))
        self.assertEqual(self.cli("check")[1], "PROBLEM E-0001: request_ref R-0009 does not exist\n"
                                               "DRAFT E-0001: not ready to approve (1 thing missing); run "
                                               + self.typed("check E-0001") + " for details\n")
        err = self.refused("C27", "approve", eid)
        self.assertEqual(err, BLOCKED_C27 + "E-0001 cannot be approved: request_ref R-0009 does not exist\n")
        self.assertEqual(self.events_of("control.blocked")[-1]["data"],
                         {"experiment": "E-0001", "problems": ["request_ref R-0009 does not exist"]})
        self.assertEqual(self.fake.calls[1:], [])  # only `new` started the game
        (self.game / "requests").mkdir(exist_ok=True)
        (self.game / "requests" / "R-0009.json").write_text("{}", encoding="utf-8")
        self.assertEqual(self.ok("check", eid), "E-0001: ready to approve\n")
        self.assertEqual(self.ok("approve", eid), "E-0001: approved\n")
        self.assertEqual(self.read()["request_ref"], "R-0009")

    def test_approve_refuses_a_draft_that_is_not_ready(self):
        self.ok("new", "--ask", "q")
        err = self.refused("C27", "approve", "E-0001")
        self.assertEqual(err, BLOCKED_C27 + "E-0001 cannot be approved: 'variants' needs at least one variant; "
                                            "'measures' needs at least one measure\n")
        self.assertEqual(self.events_of("control.blocked")[-1]["data"]["experiment"], "E-0001")

    def test_approve_refuses_every_other_status(self):
        for status, why in (("approved", "it is already approved"),
                            ("ran", 'its status is "ran" and only a draft can be approved'),
                            ("decided", 'its status is "decided" and only a draft can be approved'),
                            ("abandoned", 'its status is "abandoned" and only a draft can be approved')):
            with self.subTest(status=status):
                self.afresh()
                self.state(status)
                self.assertEqual(self.refused("C27", "approve", "E-0001"),
                                 BLOCKED_C27 + "E-0001 cannot be approved: %s\n" % why)

    def test_approve_refuses_more_variants_than_the_limit(self):
        self.draft()
        extra = [{"id": c, "values": {"paddle_speed": 1000 + i}, "tests": "t"} for i, c in enumerate("cdefg")]
        self.edit(variants=VARIANTS + extra)
        err = self.refused("C27", "approve", "E-0001")
        self.assertIn("6 variants at most; this has 7 (the limit is budgets.experiment_variants in studio.json)", err)
        (self.root / "studio.json").write_text(json.dumps({"budgets": {"experiment_variants": 7}}), encoding="utf-8")
        self.ok("approve", "E-0001")

    def test_approve_refuses_a_record_whose_id_is_not_its_file_name(self):
        self.draft()
        self.put(self.read(), "E-0002")
        self.assertIn("'id' must match the file name E-0002.json", self.refused("C27", "approve", "E-0002"))

    def test_approve_changes_nothing_when_the_write_fails(self):
        self.draft()
        before = self.snapshot()
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            rc, out, err = self.cli("approve", "E-0001")
        self.assertEqual((rc, out), (1, ""))
        self.assertEqual(err, "STOP E-0001 was not approved: cannot write the record: disk full\n")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.events_of("experiment.approved"), [])


class RunTests(ToolBase):
    def test_run_prints_the_table_and_writes_the_results(self):
        eid = self.approved()
        os.environ["STUDIO_ROLE"] = "qa"
        self.assertEqual(self.ok("run", eid), TABLE + "E-0001: ran 2 variants over 2 seeds\n")
        exp = self.read()
        self.assertEqual(exp["status"], "ran")
        rows = [
            {"variant": "current", "values": DEFAULTS, "measures": {"hits_per_point": 4.5, "score_gap": 2.0}},
            {"variant": "a", "values": dict(DEFAULTS, ball_speed_per_hit=30),
             "measures": {"hits_per_point": 6.75, "score_gap": 1.0}},
            {"variant": "b", "values": dict(DEFAULTS, paddle_speed=900),
             "measures": {"hits_per_point": 3.5, "score_gap": 2.0}}]
        self.assertEqual(exp["results"], {"rows": rows, "plan": plan_digest(exp), "digest": digest(rows)})
        self.assertEqual(exp["approved_plan"], plan_digest(exp))
        self.assertEqual(experiment_schema.validate(exp), [])
        (event,) = self.events_of("experiment.ran")
        self.assertEqual((event["actor"], event["summary"]), ("qa", "E-0001: ran 2 variants over 2 seeds"))
        self.assertEqual(event["data"], {"experiment": "E-0001", "variants": ["a", "b"], "seeds": 2, "ticks": 600})

    def test_run_calls_the_runner_once_per_row_with_the_full_values(self):
        self.approved(seeds=(3, -1, 7), ticks=120)
        seen = []
        real = self.fake.__call__

        def spy(game, *args):
            opts = options(args)
            if "--tuning" in opts:
                seen.append((args[:4], json.loads(Path(opts["--tuning"]).read_text(encoding="utf-8")),
                             Path(opts["--tuning"])))
            return real(game, *args)
        with mock.patch.object(experiment, "runner", spy):
            self.ok("run", "E-0001")
        self.assertEqual([s[0] for s in seen], [("--no-build", "--measure", "--seeds=3,-1,7", "--ticks=120")] * 3)
        self.assertEqual([s[1] for s in seen], [DEFAULTS, dict(DEFAULTS, ball_speed_per_hit=30),
                                                dict(DEFAULTS, paddle_speed=900)])
        for _, _, path in seen:  # a temp file outside the game, gone afterwards
            self.assertTrue(path.is_absolute())
            self.assertNotIn(self.game, path.parents)
            self.assertFalse(path.exists())

    def test_run_says_one_variant_and_one_seed_in_the_singular(self):
        self.draft(seeds=(1,))
        self.edit(variants=[dict(VARIANTS[0])])
        self.ok("approve", "E-0001")
        self.assertTrue(self.ok("run", "E-0001").endswith("E-0001: ran 1 variant over 1 seed\n"))

    def test_measures_ratio_gap_value_average_and_rounding(self):
        self.draft(seeds=(1, 2, 4))
        self.edit(measures=[{"name": "hits_per_point", "kind": "ratio", "of": ["total_hits", "points"]},
                            {"name": "hits_per_p1_point", "kind": "ratio", "of": ["total_hits", "score1"]},
                            {"name": "gap", "kind": "gap", "of": ["score1", "score2"]},
                            {"name": "back_gap", "kind": "gap", "of": ["score2", "score1"]},
                            {"name": "steps", "kind": "value", "of": ["ticks"]}])
        self.ok("approve", "E-0001")
        self.ok("run", "E-0001")
        # current: points 3; hits 13, 14, 16; score1 1, 0, 0; score2 2, 3, 3
        self.assertEqual(self.read()["results"]["rows"][0]["measures"],
                         {"hits_per_point": 4.78,       # (13/3 + 14/3 + 16/3) / 3 = 4.777...
                          "hits_per_p1_point": 13.0,    # 13/1: in the other two runs player 1 had no point
                          "gap": 2.33, "back_gap": 2.33,  # (1 + 3 + 3) / 3, whichever way round
                          "steps": 600.0})

    def rallies(self, runs):
        """Answers --measure from runs[ball_speed_per_hit]: for each seed, in order, its (points, hits)."""
        def fail(args):
            opts = options(args)
            if "--measure" not in args:
                return None
            speed = json.loads(Path(opts["--tuning"]).read_text(encoding="utf-8"))["ball_speed_per_hit"]
            seeds = opts["--seeds"].split(",")
            return done("".join("MEASURE seed=%s points=%d score1=0 score2=%d ticks=%s total_hits=%d\n" % (
                seed, points, points, opts["--ticks"], hits) for seed, (points, hits) in zip(seeds, runs[speed])))
        self.fake.fail = fail

    def test_a_run_without_a_point_makes_no_rally_shorter(self):
        """The longest rallies end no point at all. Counted as 0 hits for a point they made the table say the reverse."""
        self.draft(seeds=(1, 2, 3, 4))
        self.edit(variants=[dict(VARIANTS[0])])
        self.ok("approve", "E-0001")
        self.rallies({60: [(5, 50), (5, 55), (4, 44), (5, 50)], 30: [(0, 23), (1, 24), (0, 31), (1, 26)]})
        self.assertEqual(self.ok("run", "E-0001"),
                         "variant  ball_speed_per_hit  hits_per_point  score_gap\n"
                         "current                  60           10.50       4.75\n"
                         "a                        30           25.00       0.50\n"
                         "a: hits_per_point leaves out 2 of 4 runs, in which points stayed 0 (total_hits there: at least 23)\n"
                         "E-0001: ran 1 variant over 4 seeds\n")
        exp = self.read()
        self.assertEqual([row.get("left_out") for row in exp["results"]["rows"]], [None, {"hits_per_point": 2}])
        self.assertEqual(exp["results"]["rows"][1]["measures"], {"hits_per_point": 25.0, "score_gap": 0.5})
        self.assertEqual(experiment_schema.contract_problems(self.game)[0], [])
        exp["results"]["rows"][1].pop("left_out")  # and the record holds how many: a table without them is another table
        self.put(exp)
        self.assertEqual(experiment_schema.contract_problems(self.game)[0], ["E-0001: the results table was edited by hand"])

    def test_a_version_in_which_nobody_ever_scores_has_no_number_in_the_table(self):
        self.draft(seeds=(1, 2, 3))
        self.edit(variants=[dict(VARIANTS[0])])
        self.ok("approve", "E-0001")
        self.rallies({60: [(5, 50), (0, 9), (4, 44)], 30: [(0, 40), (0, 24), (0, 31)]})
        self.assertEqual(self.ok("run", "E-0001"),
                         "variant  ball_speed_per_hit  hits_per_point  score_gap\n"
                         "current                  60           10.50       3.00\n"
                         "a                        30               -       0.00\n"
                         "current: hits_per_point leaves out 1 of 3 runs, in which points stayed 0 (total_hits there: at least 9)\n"
                         "a: hits_per_point leaves out all of 3 runs, in which points stayed 0 (total_hits there: at least 24)\n"
                         "E-0001: ran 1 variant over 3 seeds\n")
        row = self.read()["results"]["rows"][1]
        self.assertEqual((row["measures"]["hits_per_point"], row["left_out"]), (0, {"hits_per_point": 3}))
        self.ok("shortlist", "E-0001", "a")  # the table is a good one, and everything goes on
        self.ok("decide", "E-0001", "a", "--reason", "finally time to think")
        self.assertEqual(experiment_schema.contract_problems(self.game)[0], [])

    def test_the_table_shows_every_changed_value_and_only_those(self):
        self.draft()
        self.edit(variants=[{"id": "a", "values": {"ai_dead_zone": 100, "paddle_speed": 1200}, "tests": "t"}],
                  measures=[{"name": "steps", "kind": "value", "of": ["ticks"]}])
        self.ok("approve", "E-0001")
        self.assertEqual(self.ok("run", "E-0001"),
                         "variant  ai_dead_zone   steps\n"
                         "current          1500  600.00\n"
                         "a                 100  600.00\n"
                         "E-0001: ran 1 variant over 2 seeds\n")

    def test_a_rerun_gives_the_same_table_and_clears_the_shortlist(self):
        eid = self.ran()
        first = self.read()
        self.ok("shortlist", eid, "a")
        self.assertEqual(self.ok("run", eid), TABLE + "E-0001: ran 2 variants over 2 seeds\n")
        self.assertEqual(self.read(), first)
        self.assertEqual(len(self.events_of("experiment.ran")), 2)

    def test_a_rerun_replaces_a_broken_results_table(self):
        eid = self.ran()
        good = self.read()
        self.edit(results={"rows": []})
        self.ok("run", eid)
        self.assertEqual(self.read(), good)

    def test_run_refuses_every_status_but_approved_and_ran(self):
        for status, why in (("draft", 'its status is "draft"; approve it first'),
                            ("decided", 'its status is "decided" and only an approved experiment can be run'),
                            ("abandoned", 'its status is "abandoned" and only an approved experiment can be run')):
            with self.subTest(status=status):
                self.afresh()
                self.state(status)
                calls = len(self.fake.calls)
                self.assertEqual(self.refused("C27", "run", "E-0001"), BLOCKED_C27 + "E-0001 cannot be run: %s\n" % why)
                self.assertEqual(len(self.fake.calls), calls)

    def test_run_refuses_a_record_that_is_no_longer_valid(self):
        self.approved()
        self.edit(variants=[{"id": "a", "values": {"warp": 1}, "tests": "t"}])
        calls = len(self.fake.calls)
        err = self.refused("C27", "run", "E-0001")
        self.assertIn("E-0001 cannot be run: variant a: 'warp' is not one of this game's values", err)
        self.assertEqual(len(self.fake.calls), calls)  # the runner was not started

    def test_a_runner_failure_stops_the_run_and_names_the_variant(self):
        self.approved()

        def fail(args):
            path = options(args).get("--tuning")
            if path and json.loads(Path(path).read_text(encoding="utf-8"))["paddle_speed"] == 900:
                return done("building...\n", "ERROR: ArgumentException: tuning: paddle_speed is too slow\n\n", 1)
        self.fake.fail = fail
        self.assertEqual(self.stopped("run", "E-0001"), "STOP E-0001 did not run: variant b: ERROR: ArgumentException: "
                                                        "tuning: paddle_speed is too slow\n")
        self.assertEqual(self.read()["status"], "approved")

    def test_a_failure_on_the_current_values_is_named_current(self):
        self.approved()
        self.fake.fail = lambda args: done("only stdout\nlast line\n", "", 3) if "--measure" in args else None
        self.assertEqual(self.stopped("run", "E-0001"), "STOP E-0001 did not run: current: last line\n")

    def test_a_silent_failure_still_says_something(self):
        self.approved()
        self.fake.fail = lambda args: done("", "", 3) if "--measure" in args else None
        self.assertEqual(self.stopped("run", "E-0001"),
                         "STOP E-0001 did not run: current: the runner printed nothing (exit code 3)\n")

    def test_output_the_tool_cannot_read_stops_the_run(self):
        self.approved()
        for stdout, why in (
                ("MEASURE seed=1 points=3 score1=1 score2=2 ticks=600 total_hits=13\n", "no MEASURE line for seed 2"),
                ("", "no MEASURE line for seed 1"),
                ("MEASURE seed=1 points=3 score1=1 score2=2 ticks=600\nMEASURE seed=2 points=3 score1=1 score2=2 "
                 "ticks=600 total_hits=13\n", "the MEASURE line for seed 1 has no total_hits"),
                ("MEASURE seed=1 points=many\n", "cannot read the line: MEASURE seed=1 points=many"),
                ("MEASURE points=3\n", "cannot read the line: MEASURE points=3")):
            with self.subTest(why=why):
                self.fake.fail = lambda args, stdout=stdout: done(stdout) if "--measure" in args else None
                self.assertEqual(self.stopped("run", "E-0001"), "STOP E-0001 did not run: current: %s\n" % why)

    def test_run_stops_without_dotnet(self):
        self.approved()
        with mock.patch.object(experiment, "runner", lambda game, *args: None):
            self.assertEqual(self.stopped("run", "E-0001"),
                             "STOP dotnet was not found; an experiment needs it to run the game\n")

    def test_run_changes_nothing_when_the_write_fails(self):
        self.approved()
        before = self.snapshot()
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            rc, out, err = self.cli("run", "E-0001")
        self.assertEqual((rc, out), (1, ""))  # no table for a run that was not recorded
        self.assertEqual(err, "STOP E-0001 did not run: cannot write the record: disk full\n")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.events_of("experiment.ran"), [])


class ShortlistTests(ToolBase):
    def test_shortlist(self):
        eid = self.ran()
        self.assertEqual(self.ok("shortlist", eid, "b", "a"), "E-0001: shortlist b, a\n")
        self.assertEqual(self.read()["shortlist"], ["b", "a"])
        self.assertEqual(self.ok("shortlist", eid, "a"), "E-0001: shortlist a\n")  # replaces the list
        self.assertEqual(self.read()["shortlist"], ["a"])
        self.assertEqual(experiment_schema.validate(self.read()), [])

    def test_shortlist_refuses_every_status_but_ran(self):
        for status, why in (("draft", 'its status is "draft"; run it first'),
                            ("approved", 'its status is "approved"; run it first'),
                            ("decided", 'its status is "decided" and only an experiment that has run can be shortlisted'),
                            ("abandoned", 'its status is "abandoned" and only an experiment that has run can be '
                                          'shortlisted')):
            with self.subTest(status=status):
                self.afresh()
                self.state(status)
                self.assertEqual(self.refused("C27", "shortlist", "E-0001", "a"),
                                 BLOCKED_C27 + "E-0001 cannot be shortlisted: %s\n" % why)

    def test_shortlist_refuses_more_than_the_limit(self):
        self.draft()
        self.edit(variants=VARIANTS + [{"id": c, "values": {"paddle_speed": 1000 + i}, "tests": "t"}
                                       for i, c in enumerate("cd")])
        self.ok("approve", "E-0001")
        self.ok("run", "E-0001")
        err = self.refused("C27", "shortlist", "E-0001", "a", "b", "c", "d")
        self.assertIn("3 shortlisted at most; this has 4 (the limit is budgets.experiment_shortlist in studio.json)", err)
        self.ok("shortlist", "E-0001", "a", "b", "c")
        (self.root / "studio.json").write_text(json.dumps({"budgets": {"experiment_shortlist": 1}}), encoding="utf-8")
        self.assertIn("1 shortlisted at most; this has 2", self.refused("C27", "shortlist", "E-0001", "a", "b"))

    def test_shortlist_refuses_what_is_not_a_variant_and_a_repeat(self):
        self.ran()
        for picks in (("z",), ("a", "a"), ("current",), ("none",)):
            err = self.refused("C27", "shortlist", "E-0001", *picks)
            self.assertIn("'shortlist' must be a list of distinct variant ids of this experiment", err)

    def test_shortlist_changes_nothing_when_the_write_fails(self):
        self.ran()
        before = self.snapshot()
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            rc, out, err = self.cli("shortlist", "E-0001", "a")
        self.assertEqual((rc, out, err), (1, "", "STOP E-0001 was not shortlisted: cannot write the record: disk full\n"))
        self.assertEqual(self.snapshot(), before)


class PlayFileTests(ToolBase):
    def test_play_file_writes_the_full_values_and_prints_the_path_and_how_to_play_them(self):
        eid = self.ran()
        self.ok("shortlist", eid, "a")
        path = self.game.resolve() / ".studio" / "play" / "E-0001-a.json"
        said = "%s\nPlay it: python %s play %s --tuning %s --variant E-0001/a\n" % (
            path, fc.typed(REPO / "tools" / "godot_run.py"), fc.typed(self.game.resolve()), fc.typed(path))
        self.assertEqual(self.ok("play-file", eid, "a"), said)
        self.assertTrue(Path(str(path)).is_absolute())
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), dict(DEFAULTS, ball_speed_per_hit=30))
        self.assertEqual(self.ok("play-file", eid, "a"), said)  # safe to repeat

    def test_each_version_is_played_with_its_own_numbers_and_under_its_own_name(self):
        """Not with those of the first on the shortlist, or of the one played before: the person decides by what they felt."""
        eid = self.ran()
        numbers = {"a": dict(DEFAULTS, ball_speed_per_hit=30), "b": dict(DEFAULTS, paddle_speed=900)}
        folder = self.game.resolve() / ".studio" / "play"
        for listed in (("a", "b"), ("b", "a")):
            self.ok("shortlist", eid, *listed)
            for variant in ("a", "b", "a"):
                with self.subTest(listed=listed, variant=variant):
                    path = folder / ("E-0001-%s.json" % variant)
                    self.assertEqual(self.ok("play-file", eid, variant), (
                        "%s\nPlay it: python %s play %s --tuning %s --variant E-0001/%s\n"
                        % (path, fc.typed(REPO / "tools" / "godot_run.py"), fc.typed(self.game.resolve()), fc.typed(path), variant)))
                    self.assertEqual(json.loads(path.read_text(encoding="utf-8")), numbers[variant])
        self.assertEqual({p.name: json.loads(p.read_text(encoding="utf-8")) for p in folder.iterdir()},
                         {"E-0001-%s.json" % variant: values for variant, values in numbers.items()})

    def test_play_file_waits_for_a_command_that_changes_the_record(self):
        """`run` clears the shortlist and `decide` ends the playing; two of these at once wrote the same file."""
        eid = self.ran()
        self.ok("shortlist", eid, "a")
        with records.locked(self.path()), mock.patch.object(records, "LOCK_WAIT", 0.1):
            self.assertEqual(self.stopped("play-file", eid, "a"), "STOP E-0001 was not changed: another command is changing "
                             "E-0001.json; nothing was written, so run this one again\n")
        self.ok("play-file", eid, "a")

    def test_play_file_refuses_a_variant_that_is_not_shortlisted(self):
        eid = self.ran()
        self.ok("shortlist", eid, "a")
        for variant in ("b", "z", "current"):
            self.assertEqual(self.refused("C27", "play-file", eid, variant),
                             BLOCKED_C27 + "E-0001: '%s' is not on the shortlist; shortlist it first\n" % variant)
        self.assertFalse((self.game / ".studio").exists())

    def test_play_file_refuses_every_status_but_ran(self):
        for status in ("draft", "approved", "decided", "abandoned"):
            with self.subTest(status=status):
                self.afresh()
                self.state(status)
                err = self.refused("C27", "play-file", "E-0001", "a")
                self.assertIn("E-0001 cannot be played: its status is \"%s\"" % status, err)

    def test_play_file_stops_when_it_cannot_write(self):
        eid = self.ran()
        self.ok("shortlist", eid, "a")
        (self.game / ".studio").write_text("not a folder", encoding="utf-8")
        rc, out, err = self.cli("play-file", eid, "a")
        self.assertEqual((rc, out), (1, ""))
        self.assertTrue(err.startswith("STOP E-0001: cannot write "), err)


class DecideTests(ToolBase):
    def shortlisted(self):
        eid = self.ran()
        self.ok("shortlist", eid, "a", "b")
        return eid

    def test_decide_for_a_variant_creates_the_apply_ticket(self):
        eid = self.draft()
        self.edit(variants=[{"id": "a", "values": {"ball_speed_per_hit": 30, "paddle_speed": 1200, "ai_dead_zone": 900},
                             "tests": "t"}, dict(VARIANTS[1])])
        self.ok("approve", eid)
        self.ok("run", eid)
        self.ok("shortlist", eid, "a", "b")
        self.assertEqual(self.ok("decide", eid, "a", "--reason", " rallies felt right \n"),
                         "E-0001: decided a\nE-0001: created T-0001\n")
        exp = self.read()
        self.assertEqual((exp["status"], exp["decision"], exp["ticket"], exp["applied"]),
                         ("decided", {"choice": "a", "reason": "rallies felt right"}, "T-0001", None))
        self.assertEqual(experiment_schema.validate(exp), [])
        text = self.ticket_text()
        meta, body = ticket.split_front_matter(text)
        self.assertEqual(meta, {"id": "T-0001", "title": "Apply E-0001 variant a", "stage": "backlog", "spec_ref": "",
                                "request_ref": "", "experiment_ref": "E-0001", "kind": "tuning"})
        self.assertEqual(records.section_text(body, "Acceptance criteria"),
                         "- [ ] ai_dead_zone is 900 (was 1500)\n- [ ] ball_speed_per_hit is 30 (was 60)\n"
                         "- [ ] python tools/checks.py ends in RESULT: PASS")
        self.assertEqual(records.section_text(body, "Out of scope"), "- Any value E-0001 variant a does not change.")
        self.assertEqual(ticket.c1_problems(body), [])
        (event,) = self.events_of("experiment.decided")
        self.assertEqual((event["actor"], event["summary"], event["ticket"]),
                         ("human", "E-0001: decided a", "T-0001"))
        self.assertEqual(event["data"], {"experiment": "E-0001", "choice": "a", "reason": "rallies felt right",
                                         "ticket": "T-0001"})
        created = self.events_of("ticket.created")[-1]
        self.assertEqual((created["ticket"], created["data"]["kind"], created["data"]["experiment_ref"]),
                         ("T-0001", "tuning", "E-0001"))

    def test_decide_none_keeps_the_current_values(self):
        eid = self.shortlisted()
        calls = len(self.fake.calls)
        self.assertEqual(self.ok("decide", eid, "none", "--reason", "nothing beat it"),
                         "E-0001: decided none; the current values stay\n")
        exp = self.read()
        self.assertEqual((exp["status"], exp["decision"], exp["ticket"]),
                         ("decided", {"choice": "none", "reason": "nothing beat it"}, None))
        self.assertEqual(experiment_schema.validate(exp), [])
        self.assertEqual(self.ticket_files(), [])
        (event,) = self.events_of("experiment.decided")
        self.assertEqual(event["data"],
                         {"experiment": "E-0001", "choice": "none", "reason": "nothing beat it", "ticket": None})
        self.assertIsNone(event["ticket"])
        self.assertEqual(len(self.fake.calls), calls)  # keeping the current values needs no look at the game

    def test_decide_none_needs_no_shortlist(self):
        eid = self.ran()
        self.ok("decide", eid, "none", "--reason", "the table was enough")

    def test_decide_refuses_a_variant_that_is_not_shortlisted(self):
        eid = self.ran()
        self.ok("shortlist", eid, "a")
        for choice in ("b", "z", "current"):
            err = self.refused("C27", "decide", eid, choice, "--reason", "r")
            self.assertEqual(err, BLOCKED_C27 + "E-0001 cannot be decided: 'decision.choice' must be 'none' or a "
                                                "shortlisted variant id\n")
        self.assertEqual(self.ticket_files(), [])

    def test_decide_refuses_an_empty_reason(self):
        eid = self.shortlisted()
        for choice in ("a", "none"):
            err = self.refused("C27", "decide", eid, choice, "--reason", "  ")
            self.assertIn("E-0001 cannot be decided: 'decision.reason' must be non-empty", err)
        self.assertEqual(self.ticket_files(), [])

    def test_decide_refuses_every_status_but_ran(self):
        for status, why in (("draft", 'its status is "draft"; run it first'),
                            ("approved", 'its status is "approved"; run it first'),
                            ("decided", "it is already decided"),
                            ("abandoned", 'its status is "abandoned" and only an experiment that has run can be decided')):
            with self.subTest(status=status):
                self.afresh()
                self.state(status)
                self.assertEqual(self.refused("C27", "decide", "E-0001", "a", "--reason", "r"),
                                 BLOCKED_C27 + "E-0001 cannot be decided: %s\n" % why)

    def test_a_failed_record_write_removes_the_ticket(self):
        eid = self.shortlisted()
        before = self.snapshot()
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            rc, out, err = self.cli("decide", eid, "a", "--reason", "r")
        self.assertEqual((rc, out), (1, ""))
        self.assertEqual(err, "STOP E-0001 was not decided: cannot write the record: disk full. Removed T-0001.\n")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.ticket_files(), [])
        self.assertEqual(self.events_of("experiment.decided"), [])
        (failed,) = self.events_of("experiment.ticket_failed")  # the log said ticket.created: this takes it back
        self.assertEqual((failed["status"], failed["summary"]),
                         ("fail", "E-0001: its ticket could not be kept: cannot write the record: disk full"))
        self.assertEqual(failed["data"], {"experiment": "E-0001", "error": "cannot write the record: disk full",
                                          "removed": ["T-0001"], "not_undone": []})
        self.assertEqual(self.ok("decide", eid, "a", "--reason", "r"), "E-0001: decided a\nE-0001: created T-0002\n")

    def test_a_ticket_that_cannot_be_removed_is_named(self):
        eid = self.shortlisted()
        real = Path.unlink

        def unlink(path, *a, **kw):
            if path.name == "T-0001.md":
                raise OSError("locked")
            return real(path, *a, **kw)
        with mock.patch("os.replace", side_effect=OSError("disk full")), mock.patch.object(Path, "unlink", unlink):
            rc, _, err = self.cli("decide", eid, "a", "--reason", "r")
        self.assertEqual(rc, 1)
        self.assertIn("tickets/T-0001.md could not be removed (locked); delete it by hand.", err)
        self.assertEqual(self.read()["status"], "ran")

    def test_a_ticket_that_cannot_be_created_leaves_the_record_alone(self):
        eid = self.shortlisted()
        before = self.snapshot()
        for error in (RuntimeError("no template"), SystemExit("STOP the ticket was not created: disk full")):
            with mock.patch.object(ticket, "new_ticket", side_effect=error):
                rc, out, err = self.cli("decide", eid, "a", "--reason", "r")
            self.assertEqual((rc, out), (1, ""))
            self.assertIn("STOP E-0001 was not decided: its ticket could not be created (%s)" % error, err)
            self.assertEqual(self.snapshot(), before)

    def test_a_ticket_written_before_the_failure_is_removed(self):
        eid = self.shortlisted()
        ticket.new_ticket(self.game, "someone else's")
        before = self.snapshot()
        real = ticket.new_ticket

        def new_ticket(*args, **kw):
            real(*args, **kw)
            raise RuntimeError("after the write")
        with mock.patch.object(ticket, "new_ticket", new_ticket):
            rc, _, err = self.cli("decide", eid, "a", "--reason", "r")
        self.assertEqual(rc, 1)
        self.assertIn("Removed T-0002.", err)
        self.assertEqual(self.snapshot(), before)


class ApplyTests(ToolBase):
    FULL = dict(DEFAULTS, ball_speed_per_hit=30)
    TUNING_TEXT = ('{\n  "ai_dead_zone": 1500,\n  "ball_max_speed": 2200,\n  "ball_speed_per_hit": 30,\n'
                   '  "ball_start_speed": 1000,\n  "paddle_speed": 1200\n}\n')

    def test_apply_writes_the_values_and_rerecords_the_sample(self):
        eid = self.building()
        calls, beside = len(self.fake.calls), {p.name for p in self.tuning.parent.iterdir()}
        os.environ["STUDIO_ROLE"] = "qa"
        self.assertEqual(self.ok("apply", eid), "E-0001: applied a (T-0001)\n")
        self.assertEqual(self.tuning.read_bytes(), self.TUNING_TEXT.encode("utf-8"))
        self.assertEqual(json.loads(self.sample.read_text(encoding="utf-8")), {"seed": 12345, "tuning": self.FULL})
        digest = hashlib.sha256(self.sample.read_bytes()).hexdigest()
        self.assertEqual(self.expected.read_text(encoding="utf-8"), '{\n  "sample.json": "%s"\n}\n' % digest)
        exp = self.read()
        self.assertEqual(exp["applied"], {"ticket": "T-0001", "values": self.FULL, "seq": 1})
        self.assertEqual(exp["status"], "decided")
        self.assertEqual(experiment_schema.validate(exp), [])
        self.assertEqual(self.fake.calls[calls:], [
            ("--tuning-defaults",),  # are the game's values still the ones the experiment started from?
            ("--no-build", "--record-sample=%s" % self.sample.resolve(), "--tuning=%s" % self.tuning.resolve()),
            ("--no-build", "--replay=%s" % self.sample.resolve())])
        (event,) = self.events_of("experiment.applied")
        self.assertEqual((event["actor"], event["ticket"], event["summary"]),
                         ("qa", "T-0001", "E-0001: applied a (T-0001)"))
        self.assertEqual(event["data"], {"experiment": "E-0001", "variant": "a", "ticket": "T-0001",
                                         "values": self.FULL, "sample_hash": digest})
        self.assertEqual({p.name for p in self.tuning.parent.iterdir()}, beside | {"tuning.json"})  # no .tmp

    def test_apply_keeps_the_other_tapes_expected_hashes(self):
        eid = self.building()
        self.expected.write_text(json.dumps({"bug-7.json": "abc", "sample.json": "old"}), encoding="utf-8")
        self.ok("apply", eid)
        expected = json.loads(self.expected.read_text(encoding="utf-8"))
        self.assertEqual(expected["bug-7.json"], "abc")
        self.assertEqual(expected["sample.json"], hashlib.sha256(self.sample.read_bytes()).hexdigest())

    def test_apply_is_allowed_in_building_review_and_qa_only(self):
        eid = self.decided()
        for stage in ("backlog", "ready", "done", "blocked"):
            with self.subTest(stage=stage):
                text = records.set_front_matter(self.ticket_text(), "stage", stage)
                (self.game / "tickets" / "T-0001.md").write_text(text, encoding="utf-8")
                self.assertEqual(self.refused("C27", "apply", eid),
                                 BLOCKED_C27 + "E-0001 cannot be applied: its ticket T-0001 is in %s; move T-0001 to building "
                                               "first (%s)\n" % (stage, self.typed("move T-0001 building", "ticket.py")))
        for stage in ("review", "qa"):
            with self.subTest(stage=stage):
                self.afresh()
                eid = self.decided()
                self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0001", stage)[0], 0)
                self.ok("apply", eid)

    def test_a_ticket_that_is_stopped_while_the_game_runs_stops_the_apply(self):
        """Before, the pick went in all the same, and `check` found that in order: a ticket in blocked, its change in the game."""
        eid = self.building()
        changes = (("blocked", lambda: ticket.move_ticket(self.game, "T-0001", "blocked", reason="wait")),
                   ("backlog", lambda: ticket.move_ticket(self.game, "T-0001", "backlog")),
                   ("done", lambda: ticket.move_ticket(self.game, "T-0001", "done")))
        for step in ("--record-sample", "--replay"):
            for stage, change in changes:
                with self.subTest(step=step, stage=stage):
                    before = {name: raw for name, raw in self.snapshot().items() if not name.startswith("tickets")}

                    def meanwhile(args):
                        if step in options(args):
                            change()
                    self.fake.fail = meanwhile
                    rc, _, err = self.cli("apply", eid)
                    self.fake.fail = None
                    self.assertEqual(rc, 1)
                    self.assertEqual(err, "STOP E-0001 was not applied: its ticket T-0001 is in %s; move T-0001 to building first "
                                          "(%s). tuning.json, tests/tapes/sample.json and tests/expected.json are as they were.\n"
                                     % (stage, self.typed("move T-0001 building", "ticket.py")))
                    self.assertEqual({name: raw for name, raw in self.snapshot().items() if not name.startswith("tickets")}, before)
                    self.assertEqual(self.events_of("experiment.applied"), [])
                    self.call(ticket.move_ticket, self.game, "T-0001", "building")
        self.assertEqual(self.ok("apply", eid), "E-0001: applied a (T-0001)\n")

    def test_a_ticket_cannot_be_stopped_between_the_last_look_at_it_and_the_record(self):
        eid, said = self.building(), []
        real = experiment._set_record

        def write(path, exp):
            with mock.patch.object(records, "LOCK_WAIT", 0.1):
                said.append(self.call(ticket.move_ticket, self.game, "T-0001", "blocked", reason="wait"))
            return real(path, exp)
        with mock.patch.object(experiment, "_set_record", write):
            self.ok("apply", eid)
        self.assertEqual(said[0][0], 1)
        self.assertIn("another command is changing T-0001.md", said[0][2])
        self.assertIn("stage: building", self.ticket_text())

    def test_a_ticket_that_is_gone_or_another_ones_at_the_end_stops_the_apply_too(self):
        eid = self.building()
        path = self.game / "tickets" / "T-0001.md"
        text = path.read_text(encoding="utf-8")
        for change, why in ((path.unlink, "its ticket T-0001 cannot be read: "),
                            (lambda: path.write_text(text.replace("E-0001", "E-0002"), encoding="utf-8"),
                             "its ticket T-0001 does not name E-0001 as its experiment_ref. "),
                            (lambda: path.write_text(text.replace("is 30 (", "is 45 ("), encoding="utf-8"),
                             "its ticket T-0001 does not describe variant a; ")):
            with self.subTest(why=why):
                self.fake.fail = lambda args: change() and None if "--replay" in options(args) else None
                rc, _, err = self.cli("apply", eid)
                self.fake.fail = None
                self.assertEqual((rc, self.read()["applied"], self.tuning.exists()), (1, None, False))
                self.assertTrue(err.startswith("STOP E-0001 was not applied: " + why), err)
                path.write_text(text, encoding="utf-8")
        self.ok("apply", eid)

    def test_apply_refuses_a_ticket_that_names_something_else(self):
        eid = self.building()
        tpath = self.game / "tickets" / "T-0001.md"
        text = tpath.read_text(encoding="utf-8")
        tpath.write_text(text.replace("experiment_ref: E-0001", "experiment_ref: E-0002"), encoding="utf-8")
        self.assertEqual(self.refused("C27", "apply", eid),
                         BLOCKED_C27 + "E-0001 cannot be applied: its ticket T-0001 does not name E-0001 as its "
                                       "experiment_ref\n")

    def test_apply_refuses_what_is_not_decided_for_a_variant(self):
        for status, why in (("draft", 'its status is "draft" and only a decided experiment can be applied'),
                            ("approved", 'its status is "approved" and only a decided experiment can be applied'),
                            ("ran", 'its status is "ran" and only a decided experiment can be applied'),
                            ("abandoned", 'its status is "abandoned" and only a decided experiment can be applied')):
            with self.subTest(status=status):
                self.afresh()
                self.state(status)
                self.assertEqual(self.refused("C27", "apply", "E-0001"),
                                 BLOCKED_C27 + "E-0001 cannot be applied: %s\n" % why)
        self.afresh()
        self.decided("none")
        self.assertEqual(self.refused("C27", "apply", "E-0001"),
                         BLOCKED_C27 + "E-0001 cannot be applied: it was decided for none; the current values stay\n")

    def test_apply_refuses_a_second_time(self):
        eid = self.building()
        self.ok("apply", eid)
        self.assertEqual(self.refused("C27", "apply", eid),
                         BLOCKED_C27 + "E-0001 cannot be applied: it is already applied (T-0001)\n")

    def test_apply_refuses_a_record_that_is_no_longer_valid(self):
        eid = self.building()
        self.edit(decision={"choice": "a", "reason": ""})
        self.assertIn("E-0001 cannot be applied: 'decision.reason' must be non-empty", self.refused("C27", "apply", eid))

    def failing_apply(self, eid, fail=None, replace=None):
        """Run apply with a runner or a write that fails; nothing may be left changed."""
        before, calls = self.snapshot(), len(self.events_of("experiment.applied"))
        self.fake.fail = fail
        patch = mock.patch.object(experiment, "_replace", replace) if replace else contextlib.nullcontext()
        with patch:
            rc, out, err = self.cli("apply", eid)
        self.fake.fail = None
        self.assertEqual((rc, out), (1, ""), err)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(self.events_of("experiment.applied")), calls)
        self.assertTrue(err.startswith("STOP E-0001 was not applied: "), err)
        self.assertTrue(err.endswith("tuning.json, tests/tapes/sample.json and tests/expected.json are as they were.\n"),
                        err)
        return err

    def test_apply_restores_when_the_recording_fails(self):
        eid = self.building()
        err = self.failing_apply(eid, lambda args: done("", "ERROR: ArgumentException: tuning: no\n", 1)
                                 if "--record-sample" in options(args) else None)
        self.assertIn("the sample tape could not be recorded: ERROR: ArgumentException: tuning: no.", err)

    def test_a_failed_apply_leaves_no_empty_folder_behind(self):
        eid = self.building()
        shutil.rmtree(self.tuning.parent)  # every game has Assets/; the tool does not count on it
        self.failing_apply(eid, lambda args: done("", "ERROR: boom\n", 1) if "--record-sample" in options(args) else None)
        self.assertFalse(self.tuning.parent.exists())

    def test_apply_restores_when_the_recording_wrote_half_a_tape(self):
        eid = self.building()

        def fail(args):
            if "--record-sample" in options(args):
                self.sample.write_text("half a ta", encoding="utf-8")
                return done("", "ERROR: IOException: disk full\n", 1)
        self.failing_apply(eid, fail)

    def test_apply_restores_when_the_replay_fails_or_gives_no_hash(self):
        eid = self.building()
        for answer, why in ((done("", "ERROR: FormatException: tape\n", 1), "ERROR: FormatException: tape"),
                            (done("TICKS=600\n"), "the replay printed no STATE_HASH"),
                            (done(" STATE_HASH=XYZ\n"), "the replay printed no STATE_HASH"),
                            (done("STATE_HASH=00\nSTATE_HASH=11\n"), "the replay printed more than one STATE_HASH"),
                            (done("STATE_HASH=00\n STATE_HASH=11\n"), "the replay printed more than one STATE_HASH")):
            with self.subTest(why=why):
                err = self.failing_apply(eid, lambda args, answer=answer: answer if "--replay" in options(args) else None)
                self.assertIn("the sample tape could not be replayed: %s." % why, err)

    def test_apply_restores_when_a_write_fails(self):
        eid = self.building()
        real = experiment._replace
        for name in ("tuning.json", "expected.json", "E-0001.json"):
            with self.subTest(name=name):
                state = {"failed": False}

                def replace(path, data, name=name, state=state):
                    if path.name == name and not state["failed"]:
                        state["failed"] = True
                        raise OSError("disk full")
                    return real(path, data)
                err = self.failing_apply(eid, replace=replace)
                self.assertIn("disk full", err)
        self.assertEqual(self.ok("apply", eid), "E-0001: applied a (T-0001)\n")  # and it can still be applied

    def test_apply_restores_a_tuning_file_that_was_there(self):
        self.ok("apply", self.building())  # E-0001 leaves a tuning file
        self.tuning.write_bytes(self.tuning.read_bytes().replace(b"\n", b"\r\n"))  # the same values, other bytes
        there, tape = self.tuning.read_bytes(), self.sample.read_bytes()
        eid = self.ok("new", "--ask", "and the paddles?").strip()
        self.edit(eid, variants=[dict(VARIANTS[1])], measures=[dict(m) for m in MEASURES],
                  fixed={"seeds": [1, 2], "ticks": 600})
        for argv in (["approve", eid], ["run", eid], ["shortlist", eid, "b"], ["decide", eid, "b", "--reason", "r"]):
            self.ok(*argv)
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0002", "building")[0], 0)
        self.fake.fail = lambda args: done("", "ERROR: no\n", 1) if "--replay" in options(args) else None
        rc, out, err = self.cli("apply", eid)
        self.fake.fail = None
        self.assertEqual((rc, out), (1, ""), err)
        self.assertTrue(err.startswith("STOP E-0002 was not applied: "), err)
        self.assertEqual((self.tuning.read_bytes(), self.sample.read_bytes()), (there, tape))
        self.assertIsNone(self.read(eid)["applied"])

    def test_apply_says_what_it_could_not_put_back(self):
        eid = self.building()
        before = self.snapshot()
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            rc, _, err = self.cli("apply", eid)
        self.assertEqual(rc, 1)  # the first write failed, so there was nothing to put back
        self.assertTrue(err.startswith("STOP E-0001 was not applied: cannot write tuning.json: disk full. "), err)
        self.assertIn("are as they were", err)
        self.assertEqual(self.snapshot(), before)
        self.fake.fail = lambda args: done("", "ERROR: no\n", 1) if "--replay" in options(args) else None
        real = experiment._replace

        def replace(path, data):
            if path.name == "sample.json":
                raise OSError("locked")
            return real(path, data)
        with mock.patch.object(experiment, "_replace", replace):
            rc, _, err = self.cli("apply", eid)
        self.assertEqual(rc, 1)
        self.assertIn("This could not be put back, so restore it by hand: sample.json: locked.", err)
        self.assertIsNone(self.read()["applied"])

    def test_apply_stops_on_an_expected_file_it_cannot_use(self):
        eid = self.building()
        for text in ("{nope", "[]"):
            self.expected.write_text(text, encoding="utf-8")
            err = self.stopped("apply", eid)
            self.assertIn("tests/expected.json", err)
        self.assertFalse(self.tuning.exists())

    def test_apply_writes_an_expected_file_when_there_was_none(self):
        eid = self.building()
        self.expected.unlink()
        self.ok("apply", eid)
        self.assertEqual(list(json.loads(self.expected.read_text(encoding="utf-8"))), ["sample.json"])

    def test_apply_stops_without_dotnet(self):
        eid = self.building()
        before = self.snapshot()
        with mock.patch.object(experiment, "runner", lambda game, *args: None):
            rc, _, err = self.cli("apply", eid)
        self.assertEqual(rc, 1)
        self.assertIn("dotnet was not found", err)
        self.assertEqual(self.snapshot(), before)


class TakingTurnsTests(ToolBase):
    """Each command writes the whole record back after the game has run for seconds. What another one wrote meanwhile was lost."""
    BUSY = "STOP %s was not changed: another command is changing %s; nothing was written, so run this one again\n"

    def beside(self, step, *command):
        """Run `command` once, in the middle of the next one: when that has started the game with `step`. Returns what it answered."""
        answers = []

        def meanwhile(args):
            if any(a.startswith(step) for a in args) and not answers:
                answers.append(None)
                with mock.patch.object(records, "LOCK_WAIT", 0.1):
                    answers[0] = self.cli(*command)
        self.fake.fail = meanwhile
        return answers

    def test_a_command_does_not_undo_what_another_one_is_writing(self):
        busy = (1, "", self.BUSY % ("E-0001", "E-0001.json"))
        eid = self.approved()
        said = self.beside("--measure", "abandon", eid, "--reason", "no")
        self.ok("run", eid)
        self.assertEqual((said, self.read()["status"]), ([busy], "ran"))
        self.ok("shortlist", eid, "a", "b")
        said = self.beside("--tuning-defaults", "decide", eid, "none", "--reason", "no")
        self.ok("decide", eid, "a", "--reason", "yes")
        self.assertEqual((said, self.read()["decision"]["choice"], self.ticket_files()), ([busy], "a", ["T-0001.md"]))
        self.assertIn("already decided", self.refused("C27", "decide", eid, "none", "--reason", "no"))  # run again, it is told
        self.assertEqual(self.ok("abandon", eid, "--reason", "no").splitlines()[0], "E-0001: abandoned")
        self.assertEqual([p.name for p in self.edir.glob("*.lock")], [])

    def test_two_picks_do_not_go_into_the_game_at_once(self):
        first, second = self.decided("a"), self.decided("b")
        for tid in ("T-0001", "T-0002"):
            self.call(ticket.move_ticket, self.game, tid, "building")
        said = self.beside("--record-sample", "apply", second)
        self.ok("apply", first)
        self.assertEqual(said, [(1, "", self.BUSY % (second, "tuning.json"))])
        self.assertEqual((self.read(first)["applied"]["seq"], self.read(second)["applied"]), (1, None))
        self.assertEqual(json.loads(self.tuning.read_text(encoding="utf-8")), self.read(first)["applied"]["values"])
        self.assertIn("the game's values changed after it was opened", self.refused("C27", "apply", second))
        self.ok("check")

    def test_a_command_that_asks_for_the_games_values_waits_while_a_pick_goes_in(self):
        """Before: it saw the file half way in, and told the person to abandon an experiment or to delete the file."""
        first = self.decided("a")
        self.call(ticket.move_ticket, self.game, "T-0001", "building")
        second = self.draft()
        for command, onward in ((("new", "--ask", "is it fast enough?"), ()), (("approve", second), [("approve", second)]),
                                (("run", second), [("run", second), ("shortlist", second, "a", "b")]),
                                (("decide", second, "a", "--reason", "r"), ())):
            what = "no experiment was opened" if command[0] == "new" else "%s was not changed" % second
            for step in ("--record-sample", "--replay"):  # the pick is in the file, and its record does not say so yet
                with self.subTest(command=command[0], step=step):
                    before = self.snapshot()
                    said = self.beside(step, *command)
                    with mock.patch.object(experiment, "_set_record", return_value="the last step failed"):
                        self.assertEqual(self.cli("apply", first)[0], 1)  # and it is all put back
                    self.fake.fail = None
                    self.assertEqual(said, [(1, "", "STOP %s: another command is changing tuning.json; nothing was written, "
                                                    "so run this one again\n" % what)])
                    self.assertEqual(self.snapshot(), before)
            for go_on in onward:  # to the state the next command needs
                self.ok(*go_on)
        self.assertEqual(self.ok("apply", first), "E-0001: applied a (T-0001)\n")

    def test_a_pick_does_not_wait_for_a_command_that_plays_the_game(self):
        first, second = self.decided("a"), self.approved()
        self.call(ticket.move_ticket, self.game, "T-0001", "building")
        said = self.beside("--measure", "apply", first)  # the values were read, and now the seeds are played
        self.ok("run", second)
        self.assertEqual(said, [(0, "E-0001: applied a (T-0001)\n", "")])

    def test_a_pick_does_not_wait_for_a_command_that_still_asks_the_game(self):
        first, second = self.decided("a"), self.ran()
        self.ok("shortlist", second, "b")
        self.call(ticket.move_ticket, self.game, "T-0001", "building")
        said = self.beside("--tuning-defaults", "apply", first)
        rc, _, err = self.cli("decide", second, "b", "--reason", "r")
        self.assertEqual(said, [(0, "E-0001: applied a (T-0001)\n", "")])
        self.assertEqual(rc, 1)  # and the file is read after that, as it is then
        self.assertIn("the game's values changed after it was opened: ball_speed_per_hit is 30 now", err)

    def test_a_command_that_only_reads_does_not_wait_and_one_that_may_not_write_touches_no_file(self):
        eid = self.ran()
        with records.locked(self.path()), mock.patch.object(records, "LOCK_WAIT", 0.1):
            self.assertIn(eid, self.ok("list"))
            self.ok("check")
        with mock.patch.object(records, "locked", side_effect=AssertionError("a lock was taken")):
            for wrong in ("E-0009", "../E-0001"):
                self.assertTrue(self.stopped("abandon", wrong, "--reason", "no"))
            os.environ["STUDIO_ROLE"] = "builder"
            for cmd in WRITERS:
                self.refused("C3", cmd, *self.args_for(cmd, eid))
            os.environ["STUDIO_ROLE"] = "tech-lead"
            for cmd in experiment.DECISIONS:
                self.refused("C27", cmd, *self.args_for(cmd, eid))


class AbandonTests(ToolBase):
    def test_abandon(self):
        for status in ("draft", "approved", "ran"):
            with self.subTest(status=status):
                self.afresh()
                self.state(status)
                before = self.read()
                self.assertEqual(self.ok("abandon", "E-0001", "--reason", " the question changed "), "E-0001: abandoned\n")
                exp = self.read()
                self.assertEqual(exp, dict(before, status="abandoned", abandon_reason="the question changed"))
                self.assertEqual(experiment_schema.validate(exp), [])
                event = self.events_of("experiment.abandoned")[-1]
                self.assertEqual((event["actor"], event["summary"]), ("human", "E-0001 abandoned: the question changed"))
                self.assertEqual(event["data"], {"experiment": "E-0001", "reason": "the question changed",
                                                 "was": status})

    def test_in_a_run_it_is_given_up_with_the_persons_answer_about_it(self):
        """Else the studio asks about a plan that nobody can mend for ever."""
        slug = ticket.slug_of(self.game)
        self.draft()
        with a_run():
            other, right = answered(slug, "%s E-0009" % slug), answered(slug, "%s E-0001" % slug)
            for more, code in ([], 1), (["--answer", other], 1), (["--answer", right], 0):
                self.assertEqual(self.cli("abandon", "E-0001", "--reason", "r", *more)[0], code, more)
        event = self.events_of("experiment.abandoned")[-1]
        self.assertEqual((event["actor"], event["data"]["answer"]), ("human", right))

    def test_abandon_works_on_a_draft_that_is_not_valid(self):
        self.ok("new", "--ask", "q")
        self.edit(variants="oops")
        self.ok("abandon", "E-0001", "--reason", "started again")
        self.assertEqual(self.read()["status"], "abandoned")

    def test_abandon_refuses_abandoned(self):
        self.state("abandoned")
        self.assertEqual(self.refused("C27", "abandon", "E-0001", "--reason", "r"),
                         BLOCKED_C27 + "E-0001 cannot be abandoned: it is already abandoned\n")

    def test_abandon_needs_a_reason(self):
        self.draft()
        self.assertEqual(self.stopped("abandon", "E-0001", "--reason", " "), "STOP --reason must say why\n")

    def test_abandon_changes_nothing_when_the_write_fails(self):
        self.draft()
        before = self.snapshot()
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            rc, out, err = self.cli("abandon", "E-0001", "--reason", "r")
        self.assertEqual((rc, out, err), (1, "", "STOP E-0001 was not abandoned: cannot write the record: disk full\n"))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.events_of("experiment.abandoned"), [])


class ListTests(ToolBase):
    def test_list_with_none(self):
        self.assertEqual(self.ok("list"), "no experiments yet\n")

    def test_list(self):
        self.ran()
        self.ok("new", "--ask", "is the ball too fast at the start")
        self.assertEqual(self.ok("list"), "E-0001  ran        rallies end too fast\n"
                                          "E-0002  draft      is the ball too fast at the start\n")

    def test_list_says_where_a_pick_is(self):
        """Decided is not yet in the game: its ticket has to be built first."""
        eid = self.building()
        self.assertEqual(self.ok("list"), "E-0001  decided    rallies end too fast (a, not in the game yet: T-0001)\n")
        self.ok("apply", eid)
        self.assertEqual(self.ok("list"), "E-0001  decided    rallies end too fast (a, applied)\n")
        self.ok("abandon", self.draft(), "--reason", "r")
        self.assertEqual(self.ok("list").splitlines()[1], "E-0002  abandoned  rallies end too fast")
        self.afresh()
        self.decided("none")
        self.assertEqual(self.ok("list"), "E-0001  decided    rallies end too fast (none)\n")

    def test_list_reports_a_file_it_cannot_read(self):
        self.draft()
        self.put("{nope", "E-0002")
        rc, out, err = self.cli("list")
        self.assertEqual((rc, out), (1, "E-0001  draft      rallies end too fast\n"))
        self.assertTrue(err.startswith("PROBLEM E-0002: not valid JSON"), err)

    def test_list_names_the_one_that_another_computer_opened_under_the_same_number(self):
        eid, other = self.draft(), "is the paddle fast enough?"
        fc.emit("experiment.created", "%s: %s" % (eid, other), project=ticket.slug_of(self.game),
                data={"experiment": eid, "question": other})
        row = "E-0001  draft      rallies end too fast\n"
        self.assertEqual(self.ok("list"), row + 'NOTE E-0001 was made 2 times, on different computers or after its file was deleted: '
                         '"rallies end too fast" and "is the paddle fast enough?". No experiment here is called "is the paddle fast '
                         'enough?". If that work is still wanted, make a new experiment for it.\n')
        self.put("<<<<<<< HEAD\n", eid)  # both are in the file yet, and its line says what to do
        self.assertEqual(self.cli("list")[:2], (1, ""))
        self.path(eid).unlink()
        self.ok("new", "--ask", "rallies end too fast")
        self.ok("new", "--ask", other)
        self.assertEqual(self.ok("list"), "E-0002  draft      rallies end too fast\nE-0003  draft      %s\n" % other)

    def test_list_survives_odd_values(self):
        self.put({"status": ["x"], "question": 5})
        self.assertEqual(self.ok("list"), "E-0001  ?          \n")
        for decision in (None, "a", [], {}, {"choice": None}, {"choice": ["a"]}):
            self.put({"status": "decided", "question": "q", "decision": decision})
            self.assertEqual(self.ok("list"), "E-0001  decided    q\n")

    def test_the_cli_needs_a_command_and_a_project_dir(self):
        for argv in ([], ["list"], ["decide", "--project-dir", str(self.game), "E-0001", "a"],
                     ["shortlist", "--project-dir", str(self.game), "E-0001"]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                experiment.main(argv)


class GameFolderTests(ToolBase):
    def test_a_folder_without_game_json_is_not_a_game(self):
        self.building()
        (self.game / "game.json").unlink()
        calls = len(self.fake.calls)
        for role in ("qa", "builder"):  # said before anything else, the builder rule included
            os.environ["STUDIO_ROLE"] = role
            for cmd, args in [("check", []), ("list", [])] + [(cmd, self.args_for(cmd)) for cmd in ("check",) + WRITERS]:
                with self.subTest(role=role, cmd=cmd, args=args):
                    self.assertEqual(self.stopped(cmd, *args),
                                     "STOP %s is not a game folder (no game.json)\n" % self.game)
        self.assertEqual(len(self.fake.calls), calls)

    def test_a_folder_named_game_json_does_not_make_a_game(self):
        (self.game / "game.json").unlink()
        (self.game / "game.json").mkdir()
        self.assertIn("is not a game folder (no game.json)", self.stopped("new", "--ask", "q"))


class StaleBaselineTests(ToolBase):
    """The game's values moved on after an experiment was opened: what it compares against is history."""
    STEPS = ("approved", "ran", "shortlisted", "decided", "building", "applied")
    CHANGED = ("the game's values changed after it was opened: ball_speed_per_hit is 30 now, was 60 when E-0002 "
               "was opened. ")
    ABANDON = "Abandon it and open a new experiment from the current values.\n"

    def setUp(self):
        super().setUp()
        self.reached = {}

    def advance(self, eid, to, choice="a"):
        """Take a draft on, one command at a time, until it is `to`."""
        steps = {"approved": lambda: self.ok("approve", eid), "ran": lambda: self.ok("run", eid),
                 "shortlisted": lambda: self.ok("shortlist", eid, "a", "b"),
                 "decided": lambda: self.ok("decide", eid, choice, "--reason", "r"),
                 "building": lambda: self.assertEqual(
                     self.call(ticket.move_ticket, self.game, self.read(eid)["ticket"], "building")[0], 0),
                 "applied": lambda: self.ok("apply", eid)}
        last = self.STEPS.index(to) + 1
        for step in self.STEPS[self.reached.get(eid, 0):last]:
            steps[step]()
        self.reached[eid] = last

    def opened_twice(self):
        """Two experiments opened from the same values, before either changed the game."""
        self.assertEqual((self.draft(), self.draft()), ("E-0001", "E-0002"))
        self.assertEqual(self.read("E-0002")["baseline"], DEFAULTS)

    def test_applying_the_older_experiment_does_not_revert_the_winner(self):
        self.opened_twice()
        self.advance("E-0002", "building", choice="b")  # paddle_speed 900, decided while the game was untouched
        self.advance("E-0001", "applied")               # ball_speed_per_hit 30 is now the game's value
        winner = self.tuning.read_bytes()
        self.assertEqual(json.loads(winner)["ball_speed_per_hit"], 30)
        err = self.refused("C27", "apply", "E-0002")
        self.assertEqual(err, BLOCKED_C27 + "E-0002 cannot be applied: " + self.CHANGED +
                         "Abandon it (%s) and open a new experiment from the current values.\n"
                         % self.typed('abandon E-0002 --reason "..."').strip("`"))
        self.assertEqual(self.tuning.read_bytes(), winner)
        self.assertIsNone(self.read("E-0002")["applied"])
        self.assertEqual(self.events_of("control.blocked")[-1]["data"], {
            "experiment": "E-0002",
            "changed": ["ball_speed_per_hit is 30 now, was 60 when E-0002 was opened"]})
        self.assertEqual(len(self.events_of("experiment.applied")), 1)

    def test_run_refuses_a_stale_baseline(self):
        self.opened_twice()
        self.advance("E-0002", "approved")
        self.advance("E-0001", "applied")
        calls = len(self.fake.calls)
        self.assertEqual(self.refused("C27", "run", "E-0002"),
                         BLOCKED_C27 + "E-0002 cannot be run: " + self.CHANGED + self.ABANDON)
        self.assertEqual(self.fake.calls[calls:], [("--tuning-defaults",)])  # nothing was played
        # and the way out it names works
        self.ok("abandon", "E-0002", "--reason", "E-0001 changed the game")
        self.assertEqual(self.draft(), "E-0003")
        self.assertEqual(self.read("E-0003")["baseline"], dict(DEFAULTS, ball_speed_per_hit=30))
        self.edit("E-0003", variants=[dict(VARIANTS[1])])
        self.advance("E-0003", "ran")

    def test_approve_refuses_a_stale_baseline(self):
        self.opened_twice()
        self.advance("E-0001", "applied")  # the game's values changed between `new` and `approve` of E-0002
        calls = len(self.fake.calls)
        self.assertEqual(self.refused("C27", "approve", "E-0002"),
                         BLOCKED_C27 + "E-0002 cannot be approved: " + self.CHANGED + self.ABANDON)
        self.assertEqual(self.fake.calls[calls:], [("--tuning-defaults",)])  # no variant was tried
        self.assertEqual(self.read("E-0002")["status"], "draft")
        self.assertNotIn("approved_plan", self.read("E-0002"))
        self.assertEqual(self.events_of("control.blocked")[-1]["data"], {
            "experiment": "E-0002", "changed": ["ball_speed_per_hit is 30 now, was 60 when E-0002 was opened"]})
        self.assertEqual(len(self.events_of("experiment.approved")), 1)
        self.ok("abandon", "E-0002", "--reason", "E-0001 changed the game")  # the way out it names

    def test_approve_stops_when_the_game_cannot_say_its_values(self):
        self.draft()
        self.fake.fail = lambda args: done("", "ERROR: boom\n", 1) if "--tuning-defaults" in args else None
        self.assertEqual(self.stopped("approve", "E-0001"), "STOP cannot read the game's values: ERROR: boom\n")
        self.fake.fail = None
        self.tuning.write_text("{nope", encoding="utf-8")
        self.assertTrue(self.stopped("approve", "E-0001").startswith("STOP tuning.json: not valid JSON: "))

    def test_a_rerun_refuses_a_stale_baseline(self):
        self.opened_twice()
        self.advance("E-0002", "ran")
        self.advance("E-0001", "applied")
        self.assertEqual(self.refused("C27", "run", "E-0002"),
                         BLOCKED_C27 + "E-0002 cannot be run: " + self.CHANGED + self.ABANDON)

    def test_decide_refuses_a_stale_baseline_for_a_variant_only(self):
        self.opened_twice()
        self.advance("E-0002", "shortlisted")
        self.advance("E-0001", "applied")
        self.assertEqual(self.refused("C27", "decide", "E-0002", "b", "--reason", "r"),
                         BLOCKED_C27 + "E-0002 cannot be decided: " + self.CHANGED + self.ABANDON)
        self.assertEqual(self.ticket_files(), ["T-0001.md"])
        (event,) = self.events_of("experiment.refused")  # in the log that is kept: the person has clicked, and somebody has to see why nothing came of it
        self.assertEqual((event["actor"], event["data"]), ("human", {
            "experiment": "E-0002", "choice": "b", "words": "r", "reason": self.CHANGED + self.ABANDON.rstrip("\n")}))
        self.assertEqual(self.ok("decide", "E-0002", "none", "--reason", "it is out of date"),
                         "E-0002: decided none; the current values stay\n")

    def test_what_can_no_longer_be_picked_is_neither_shortlisted_nor_played(self):
        """Before, only `decide` said so: when the person had played the versions and wanted one of them."""
        self.opened_twice()
        self.advance("E-0002", "shortlisted")
        self.ok("play-file", "E-0002", "a")
        self.advance("E-0001", "applied")
        calls = len(self.fake.calls)
        for cmd, doing in (("shortlist", "be shortlisted"), ("play-file", "be played")):
            self.assertEqual(self.refused("C27", cmd, *self.args_for(cmd, "E-0002")),
                             BLOCKED_C27 + "E-0002 cannot %s: " % doing + self.CHANGED + self.ABANDON)
            self.assertEqual(self.events_of("control.blocked")[-1]["data"], {
                "experiment": "E-0002", "changed": ["ball_speed_per_hit is 30 now, was 60 when E-0002 was opened"]})
        self.assertEqual(self.fake.calls[calls:], [])  # the game's files say it: nothing has to be started

    def test_a_file_that_is_wrong_is_put_right_before_anything_is_given_up(self):
        """Nobody applied anything: the values may well be the old ones again once the file is in order."""
        self.ran()
        self.ok("shortlist", "E-0001", "a")
        self.tuning.write_text('{"paddle_speed": 900}', encoding="utf-8")
        for cmd, doing in (("run", "be run"), ("shortlist", "be shortlisted"), ("play-file", "be played"),
                           ("decide", "be decided")):
            self.assertEqual(self.refused("C27", cmd, *self.args_for(cmd)), BLOCKED_C27 + (
                "E-0001 cannot %s: the game's values changed after it was opened: paddle_speed is 900 now, was 1200 when "
                "E-0001 was opened. First put the game's values in order, then try again: %s\n" % (doing, NOT_WRITTEN)))
        self.tuning.unlink()  # as it says
        self.ok("decide", "E-0001", "a", "--reason", "r")

    def test_every_value_that_differs_is_named(self):
        self.approved()
        self.tuning.write_text('{"paddle_speed": 900, "ai_dead_zone": 100, "ball_max_speed": 2200}', encoding="utf-8")
        self.assertEqual(self.refused("C27", "run", "E-0001"), BLOCKED_C27 + (
            "E-0001 cannot be run: the game's values changed after it was opened: ai_dead_zone is 100 now, was 1500 "
            "when E-0001 was opened; paddle_speed is 900 now, was 1200 when E-0001 was opened. First put the game's values "
            "in order, then try again: " + NOT_WRITTEN + "\n"))
        self.tuning.unlink()
        self.fake.defaults = dict({k: v for k, v in DEFAULTS.items() if k != "ball_max_speed"}, spin=5)
        self.assertEqual(self.refused("C27", "run", "E-0001"), BLOCKED_C27 + (
            "E-0001 cannot be run: the game's values changed after it was opened: ball_max_speed is not one of this "
            "game's values now, was 2200 when E-0001 was opened; spin is 5 now, was not one of this game's values "
            "when E-0001 was opened. " + self.ABANDON))

    def test_a_tuning_file_that_says_the_same_values_is_no_change(self):
        self.approved()
        self.tuning.write_text('{"paddle_speed": 1200}', encoding="utf-8")  # the default, written out
        self.ok("run", "E-0001")

    def test_a_tuning_file_that_cannot_be_used_stops_the_command(self):
        self.approved()
        self.tuning.write_text("{nope", encoding="utf-8")
        err = self.stopped("run", "E-0001")
        self.assertTrue(err.startswith("STOP tuning.json: not valid JSON: "), err)
        self.assertTrue(err.endswith(MALFORMED + "\n"), err)

    def test_a_runner_that_cannot_say_the_values_stops_the_command(self):
        self.ran()
        self.ok("shortlist", "E-0001", "a")
        self.fake.fail = lambda args: done("", "ERROR: boom\n", 1) if "--tuning-defaults" in args else None
        for cmd, argv in (("run", ["E-0001"]), ("decide", ["E-0001", "a", "--reason", "r"])):
            self.assertEqual(self.stopped(cmd, *argv), "STOP cannot read the game's values: ERROR: boom\n")
        self.assertEqual(self.ticket_files(), [])


class ApplyOrderTests(ToolBase):
    """Each apply is numbered, so the check knows which experiment left the game's values as they are."""
    FIRST = dict(DEFAULTS, ball_speed_per_hit=30)
    SECOND = dict(DEFAULTS, ball_speed_per_hit=30, paddle_speed=900)

    def apply_next(self, tid, paddle_speed=900):
        """Open an experiment from the game's values as they are now and apply its variant b."""
        eid = self.ok("new", "--ask", "and the paddles?").strip()
        self.edit(eid, variants=[dict(VARIANTS[1], values={"paddle_speed": paddle_speed})],
                  measures=[dict(m) for m in MEASURES],
                  fixed={"seeds": [1, 2], "ticks": 600})
        for argv in (["approve", eid], ["run", eid], ["shortlist", eid, "b"], ["decide", eid, "b", "--reason", "r"]):
            self.ok(*argv)
        self.assertEqual(self.read(eid)["ticket"], tid)
        self.assertEqual(self.call(ticket.move_ticket, self.game, tid, "building")[0], 0)
        self.assertEqual(self.ok("apply", eid), "%s: applied b (%s)\n" % (eid, tid))
        return eid

    def contract(self):
        return experiment_schema.contract_problems(self.game, experiment_schema.limits_from({}))

    def test_the_first_apply_is_number_one_and_the_next_is_one_more(self):
        self.ok("apply", self.building())
        self.assertEqual(self.read()["applied"], {"ticket": "T-0001", "values": self.FIRST, "seq": 1})
        self.assertEqual(self.contract(), ([], "1 experiment valid (1 decided); tuning matches E-0001"))
        self.assertEqual(self.apply_next("T-0002"), "E-0002")
        self.assertEqual(self.read("E-0002")["applied"], {"ticket": "T-0002", "values": self.SECOND, "seq": 2})
        self.assertEqual(self.read()["applied"]["seq"], 1)
        self.assertEqual(json.loads(self.tuning.read_text(encoding="utf-8")), self.SECOND)
        self.assertEqual(self.contract(), ([], "2 experiments valid (2 decided); tuning matches E-0002"))
        self.assertEqual(self.ok("check"), "experiments ok\n")
        self.assertEqual(self.apply_next("T-0003", 800), "E-0003")
        self.assertEqual(self.read("E-0003")["applied"]["seq"], 3)
        self.assertEqual(self.contract(), ([], "3 experiments valid (3 decided); tuning matches E-0003"))

    def test_tuning_put_back_to_the_first_winner_fails_the_check(self):
        self.ok("apply", self.building())
        first = self.tuning.read_bytes()
        self.apply_next("T-0002")
        self.tuning.write_bytes(first)  # by hand: exactly what E-0001 applied
        differs = ("tuning.json differs from E-0002's applied values (paddle_speed); only `experiment.py apply` writes "
                   "this file, so restore it from version control")
        self.assertEqual(self.contract(), ([differs], ""))
        self.assertEqual(self.cli("check")[:2], (1, "PROBLEM %s\n" % differs))
        self.assertEqual(checks.check_c27(checks.Runner(self.game)), ("fail", differs))

    def test_the_number_is_one_more_than_the_highest_wherever_that_is(self):
        self.ok("apply", self.building())
        self.edit(applied=dict(self.read()["applied"], seq=5))
        self.put("{nope", "E-0009")  # a record that cannot be read is passed over
        self.path("E-0009").unlink()
        self.apply_next("T-0002")
        self.assertEqual(self.read("E-0002")["applied"]["seq"], 6)

    def test_a_failed_apply_takes_no_number(self):
        eid = self.building()
        self.fake.fail = lambda args: done("", "ERROR: boom\n", 1) if "--replay" in options(args) else None
        self.assertEqual(self.cli("apply", eid)[0], 1)
        self.assertIsNone(self.read()["applied"])
        self.fake.fail = None
        self.ok("apply", eid)
        self.assertEqual(self.read()["applied"]["seq"], 1)


class OtherRecordsTests(ToolBase):
    """`apply` gives each apply its number from every record of the game, so every record must be readable."""
    FIRST = "E-0001 cannot be applied: fix the other experiment records first: "
    FROM_GIT = "must be put back from version control (or deleted, when it was never saved there)"

    def refused_for(self, start):
        err = self.refused("C27", "apply", "E-0001")
        self.assertTrue(err.startswith(BLOCKED_C27 + self.FIRST + start), err)
        self.assertIsNone(self.read()["applied"])
        self.assertFalse(self.tuning.exists())
        return err

    def test_apply_refuses_while_another_record_cannot_be_read(self):
        self.building()
        calls = len(self.fake.calls)
        for text, start, mend in (("{nope", "E-0007: not valid JSON: ", self.FROM_GIT),
                                  ("[]", "E-0007: experiment must be a JSON object; ", self.FROM_GIT),
                                  ("{}", "E-0007: 'id' must look like E-0001; ", "must be corrected in experiments/E-0007.json")):
            with self.subTest(text=text):
                self.put(text, "E-0007")
                self.assertTrue(self.refused_for(start).endswith("; E-0007 %s\n" % mend))
        self.path("E-0007").unlink()
        self.path("E-0007").mkdir()
        self.assertTrue(self.refused_for("E-0007: cannot read: ").endswith("; E-0007 must be made readable\n"))
        self.path("E-0007").rmdir()
        self.assertEqual(self.fake.calls[calls:], [])  # refused before the game is started
        self.assertEqual(self.ok("apply", "E-0001"), "E-0001: applied a (T-0001)\n")

    def test_the_number_cannot_be_given_twice(self):
        """Before: an applied record that could not be read was passed over, and the next apply took its number."""
        self.ok("apply", self.building())
        first = self.path().read_bytes()
        eid = self.ok("new", "--ask", "and the paddles?").strip()
        self.edit(eid, variants=[dict(VARIANTS[1])], measures=[dict(m) for m in MEASURES],
                  fixed={"seeds": [1, 2], "ticks": 600})
        for argv in (["approve", eid], ["run", eid], ["shortlist", eid, "b"], ["decide", eid, "b", "--reason", "r"]):
            self.ok(*argv)
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0002", "building")[0], 0)
        self.path().write_bytes(first[:-20])  # E-0001, applied with number 1, is cut short
        err = self.refused("C27", "apply", eid)
        self.assertTrue(err.startswith(BLOCKED_C27 + "E-0002 cannot be applied: fix the other experiment records "
                                                     "first: E-0001: not valid JSON: "), err)
        self.path().write_bytes(first)
        self.ok("apply", eid)
        self.assertEqual([self.read(e)["applied"]["seq"] for e in ("E-0001", eid)], [1, 2])

    def test_a_file_named_like_no_experiment_and_a_record_edited_by_hand_count(self):
        self.building()
        self.put(json.dumps(self.read()), "E-7")
        self.refused_for("E-7.json: file name must look like E-0001.json; E-7.json must be deleted or given its right name\n")
        self.path("E-7").unlink()
        self.ok("new", "--ask", "another")
        self.edit("E-0002", variants=[dict(VARIANTS[0])], measures=[dict(m) for m in MEASURES])
        self.ok("approve", "E-0002")
        self.edit("E-0002", fixed={"seeds": [9], "ticks": 600})
        self.refused_for("E-0002: the plan was changed after it was approved; E-0002 must be fixed or abandoned\n")
        self.assertEqual(self.events_of("control.blocked")[-1]["data"]["problems"],
                         ["E-0002: the plan was changed after it was approved"])

    def test_only_the_first_problem_is_said(self):
        self.building()
        self.put("[]", "E-0007")
        self.put("[]", "E-0008")
        self.assertEqual(self.refused_for(""), BLOCKED_C27 + self.FIRST + "E-0007: experiment must be a JSON object; E-0007 "
                         + self.FROM_GIT + "\n")
        self.assertEqual(len(self.events_of("control.blocked")[-1]["data"]["problems"]), 2)

    def test_its_own_faults_keep_their_own_message(self):
        self.building()
        self.edit(question="")
        self.put("[]", "E-0007")
        self.assertEqual(self.refused("C27", "apply", "E-0001"),
                         BLOCKED_C27 + "E-0001 cannot be applied: 'question' must be a non-empty single line\n")

    def test_what_is_not_a_record_problem_does_not_stop_an_apply(self):
        self.building()
        self.ok("new", "--ask", "a draft that is not ready")  # a draft is no problem
        (self.game / "tickets" / "T-0009.md").write_text("---\nid: T-0009\nexperiment_ref: E-0042\n---\n",
                                                         encoding="utf-8")  # a ticket's fault, not a record's
        self.assertEqual(self.ok("apply", "E-0001"), "E-0001: applied a (T-0001)\n")


class SchemaOwnsTheTicketTextTests(ToolBase):
    """What an apply ticket must say is the schema's rule: the tool and check C27 ask the same functions."""

    def test_the_tool_has_no_copy_of_the_rule(self):
        for name in ("_criteria", "_describes"):
            self.assertFalse(hasattr(experiment, name), name)

    def test_decide_writes_the_schemas_lines(self):
        eid = self.decided("b")
        exp = self.read()
        self.assertEqual(records.criteria(self.ticket_text()), experiment_schema.criteria(exp, "b"))
        self.assertEqual(experiment_schema.criteria(exp, "b"),
                         ["paddle_speed is 900 (was 1200)", "python tools/checks.py ends in RESULT: PASS"])
        self.assertTrue(experiment_schema.describes(self.ticket_text(), exp, "b"))
        self.assertFalse(experiment_schema.describes(self.ticket_text(), exp, "a"))
        self.assertEqual(experiment_schema.contract_problems(self.game)[0], [])
        self.assertEqual(eid, "E-0001")

    def test_check_and_apply_say_the_same_about_a_changed_decision(self):
        eid = self.building()
        self.edit(decision={"choice": "b", "reason": "it felt right"})
        said = ("its ticket T-0001 does not describe variant b; the decision or the ticket was changed after it was made: "
                "put that file back from version control")
        self.assertEqual(self.cli("check"), (1, "PROBLEM E-0001: %s\n" % said, ""))
        self.assertEqual(self.refused("C27", "apply", eid), BLOCKED_C27 + "E-0001 cannot be applied: %s\n" % said)

    def test_a_ticket_moved_to_done_without_the_apply_fails_the_check(self):
        eid = self.building()
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0001", "done")[0], 0)
        said = ("T-0001: is done, but E-0001 was never applied; move T-0001 back to building (%s) and run %s, or abandon "
                "E-0001 if its values are out of date" % (self.typed("move T-0001 building", "ticket.py"),
                                                          self.typed("apply E-0001")))
        self.assertEqual(self.cli("check"), (1, "PROBLEM %s\n" % said, ""))
        self.assertEqual(checks.check_c27(checks.Runner(self.game)), ("fail", said))
        self.assertEqual(self.refused("C27", "apply", eid), BLOCKED_C27 + "E-0001 cannot be applied: its ticket T-0001 "
                         "is in done; move T-0001 to building first (%s)\n" % self.typed("move T-0001 building", "ticket.py"))
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0001", "building")[0], 0)  # the move it names
        self.ok("apply", eid)
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0001", "done")[0], 0)
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_apply_leaves_a_game_the_check_passes_and_a_tape_that_carries_the_values(self):
        self.ok("apply", self.building())
        full = dict(DEFAULTS, ball_speed_per_hit=30)
        self.assertEqual(json.loads(self.sample.read_text(encoding="utf-8"))["tuning"], full)
        self.assertEqual(checks.check_c27(checks.Runner(self.game)),
                         ("pass", "1 experiment valid (1 decided); tuning matches E-0001"))
        tape = self.sample.read_bytes()
        self.sample.write_text(json.dumps({"seed": 12345, "tuning": DEFAULTS}), encoding="utf-8")
        said = ("tests/tapes/sample.json was not recorded with the game's values; record it again in the game's folder with "
                "`dotnet run --project SimTests -- --record-sample=tests/tapes/sample.json "
                "--tuning=Assets/tuning.json` and update tests/expected.json, or restore both from "
                "version control")
        self.assertEqual(self.cli("check"), (1, "PROBLEM %s\n" % said, ""))
        self.sample.write_bytes(tape)
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_a_failed_apply_leaves_the_tape_the_check_passes(self):
        eid = self.building()
        self.fake.fail = lambda args: done("", "ERROR: boom\n", 1) if "--replay" in options(args) else None
        self.assertEqual(self.cli("apply", eid)[0], 1)
        self.assertEqual(experiment_schema.contract_problems(self.game)[0], [])


class PinnedPlanTests(ToolBase):
    """What was approved is what runs, and the table that is decided on is the one that was run."""
    REPLAN = "the plan changed after it was approved; put it back as it was approved, or abandon it and open a new " \
             "experiment\n"

    def test_a_draft_has_no_pinned_plan(self):
        self.assertNotIn("approved_plan", self.read(self.draft()))

    def test_run_refuses_a_variant_added_after_approval(self):
        eid = self.approved()
        calls = len(self.fake.calls)
        self.edit(variants=VARIANTS + [{"id": "c", "values": {"paddle_speed": 5000}, "tests": "nobody saw this one"}])
        self.assertEqual(experiment_schema.validate(self.read()), [])  # a valid record, and not the approved one
        self.assertEqual(self.refused("C27", "run", eid), BLOCKED_C27 + "E-0001 cannot be run: " + self.REPLAN)
        self.assertEqual(len(self.fake.calls), calls)

    def test_run_refuses_any_part_of_the_plan_changed_after_approval(self):
        eid = self.approved()
        good = self.read()
        for field, value in (("baseline", dict(DEFAULTS, ai_dead_zone=1400)),
                             ("variants", [dict(VARIANTS[0], tests="another reason")] + VARIANTS[1:]),
                             ("fixed", {"seeds": [1, 2], "ticks": 601}), ("measures", MEASURES[:1]),
                             ("approved_plan", "0" * 64), ("approved_plan", None)):
            with self.subTest(field=field):
                self.put(dict(good, **{field: value}))
                self.assertEqual(self.refused("C27", "run", eid), BLOCKED_C27 + "E-0001 cannot be run: " + self.REPLAN)
        approved_before_the_pin = dict(good)
        del approved_before_the_pin["approved_plan"]
        self.put(approved_before_the_pin)
        self.assertEqual(self.refused("C27", "run", eid), BLOCKED_C27 + "E-0001 cannot be run: " + self.REPLAN)

    def test_how_the_record_is_spelled_does_not_matter(self):
        eid = self.approved()
        exp = self.read()
        respelled = {key: exp[key] for key in reversed(list(exp))}
        respelled["baseline"] = {name: exp["baseline"][name] for name in reversed(list(exp["baseline"]))}
        self.path().write_text(json.dumps(respelled, indent=8), encoding="utf-8")
        self.ok("run", eid)
        self.path().write_text(json.dumps(self.read(), separators=(",", ":")), encoding="utf-8")
        self.ok("shortlist", eid, "a")

    def changed_after_the_run(self, **over):
        eid = self.ran()
        self.ok("shortlist", eid, "a")
        self.edit(**over)
        self.assertEqual(experiment_schema.validate(self.read()), [])
        return eid

    def refused_by_all(self, eid, why):
        for cmd, argv, doing in (("shortlist", [eid, "a"], "be shortlisted"), ("play-file", [eid, "a"], "be played"),
                                 ("decide", [eid, "a", "--reason", "r"], "be decided"),
                                 ("decide", [eid, "none", "--reason", "r"], "be decided")):
            with self.subTest(cmd=cmd, argv=argv):
                self.assertEqual(self.refused("C27", cmd, *argv), BLOCKED_C27 + "E-0001 cannot %s: %s" % (doing, why))
        self.assertEqual(self.ticket_files(), [])
        self.assertFalse((self.game / ".studio").exists())

    def test_the_plan_changed_after_the_run(self):
        eid = self.changed_after_the_run(fixed={"seeds": [1, 2, 3], "ticks": 600})
        self.refused_by_all(eid, self.REPLAN)

    def test_results_that_are_not_this_plans(self):
        for plan in ("0" * 64, None, 5):
            with self.subTest(plan=plan):
                self.afresh()
                eid = self.ran()
                self.ok("shortlist", eid, "a")
                self.edit(results=dict(self.read()["results"], plan=plan))
                self.refused_by_all(eid, "the results no longer match the plan; run it again\n")
        results = self.read()["results"]
        del results["plan"]  # a table written before the tool pinned it
        self.edit(results=results)
        self.refused_by_all(eid, "the results no longer match the plan; run it again\n")
        self.ok("run", eid)  # and running it again is the way out
        self.ok("shortlist", eid, "a")

    def test_a_number_in_the_table_edited_by_hand(self):
        eid = self.ran()
        self.ok("shortlist", eid, "a")
        good = self.read()
        results = json.loads(json.dumps(good["results"]))
        results["rows"][1]["measures"]["hits_per_point"] = 9.75  # variant a now looks better than it played
        self.edit(results=results)
        self.assertEqual(experiment_schema.validate(self.read()), [])
        self.refused_by_all(eid, "the results table was edited by hand; run it again\n")
        results = json.loads(json.dumps(good["results"]))
        del results["digest"]
        self.edit(results=results)
        self.refused_by_all(eid, "the results table was edited by hand; run it again\n")
        self.ok("run", eid)
        self.assertEqual(self.read(), dict(good, shortlist=[]))

    def test_apply_refuses_a_record_changed_after_the_decision(self):
        eid = self.building()
        good = self.read()
        back = "; put experiments/E-0001.json back as it was decided\n"
        results = json.loads(json.dumps(good["results"]))
        results["rows"][1]["measures"]["hits_per_point"] = 9.75
        for over, why in ((dict(results=results), "the results table was edited by hand"),
                          (dict(results=dict(good["results"], plan="0" * 64)), "the results no longer match the plan"),
                          (dict(fixed={"seeds": [1, 2, 3], "ticks": 600}), "the plan changed after it was approved"),
                          (dict(approved_plan="f" * 64), "the plan changed after it was approved")):
            with self.subTest(why=why):
                self.put(dict(good, **over))
                self.assertEqual(experiment_schema.validate(self.read()), [])
                self.assertEqual(self.refused("C27", "apply", eid),
                                 BLOCKED_C27 + "E-0001 cannot be applied: " + why + back)
        self.put(good)
        self.ok("apply", eid)


class DecisionAndTicketTests(ToolBase):
    """The ticket that was created for the decision is the one the decision is applied under."""
    NOT_THIS = ("E-0001 cannot be applied: its ticket T-0001 does not describe variant %s; the decision or the ticket "
                "was changed after it was made: put that file back from version control\n")

    def test_apply_refuses_a_choice_changed_after_the_decision(self):
        eid = self.building()
        self.edit(decision={"choice": "b", "reason": "it felt right"})  # b is shortlisted: the record is valid
        self.assertEqual(experiment_schema.validate(self.read()), [])
        self.assertEqual(self.refused("C27", "apply", eid), BLOCKED_C27 + self.NOT_THIS % "b")
        self.assertEqual(self.events_of("control.blocked")[-1]["data"],
                         {"experiment": "E-0001", "ticket": "T-0001", "variant": "b"})
        self.assertFalse(self.tuning.exists())

    def test_apply_refuses_a_ticket_whose_criteria_were_changed(self):
        eid = self.building()
        tpath = self.game / "tickets" / "T-0001.md"
        text = tpath.read_text(encoding="utf-8")
        for old, new in (("- [ ] ball_speed_per_hit is 30 (was 60)\n", ""),
                         ("ball_speed_per_hit is 30 (was 60)", "ball_speed_per_hit is 45 (was 60)"),
                         ("- [ ] python tools/checks.py ends in RESULT: PASS\n", ""),
                         ("- [ ] ball_speed_per_hit is 30 (was 60)", "<!-- - [ ] ball_speed_per_hit is 30 (was 60) -->"),
                         ("## Acceptance criteria", "## Notes")):
            with self.subTest(old=old):
                self.assertIn(old, text)
                tpath.write_text(text.replace(old, new), encoding="utf-8")
                self.assertEqual(self.refused("C27", "apply", eid), BLOCKED_C27 + self.NOT_THIS % "a")

    def test_apply_accepts_a_ticket_that_was_ticked_and_added_to(self):
        eid = self.building()
        tpath = self.game / "tickets" / "T-0001.md"
        text = tpath.read_text(encoding="utf-8")
        text = text.replace("- [ ] ball_speed_per_hit is 30 (was 60)\n",
                            "- [x] ball_speed_per_hit is 30 (was 60)\n- [ ] the playtest notes are attached\n")
        tpath.write_text(text, encoding="utf-8")
        self.ok("apply", eid)

    def test_the_criteria_check_comes_before_the_stage(self):
        eid = self.decided()  # its ticket is still in backlog
        self.edit(decision={"choice": "b", "reason": "it felt right"})
        self.assertEqual(self.refused("C27", "apply", eid), BLOCKED_C27 + self.NOT_THIS % "b")


class MissingTicketTests(ToolBase):
    def test_apply_creates_a_deleted_ticket_again_and_then_holds_it_to_the_stage_rule(self):
        eid = self.building()
        old = self.ticket_text()
        self.assertEqual(ticket.new_ticket(self.game, "someone else's"), "T-0002")
        (self.game / "tickets" / "T-0001.md").unlink()
        created = len([e for e in self.log() if e["type"] == "ticket.created"])
        rc, out, err = self.cli("apply", eid)
        self.assertEqual((rc, out), (1, "E-0001: created T-0003 again (T-0001 was missing)\n"))
        self.assertEqual(err, BLOCKED_C27 + "E-0001 cannot be applied: its ticket T-0003 is in backlog; move T-0003 to "
                                            "building first (%s)\n" % self.typed("move T-0003 building", "ticket.py"))
        self.assertEqual(self.ticket_files(), ["T-0002.md", "T-0003.md"])
        exp = self.read()
        self.assertEqual((exp["ticket"], exp["status"], exp["applied"]), ("T-0003", "decided", None))
        self.assertEqual(experiment_schema.validate(exp), [])
        meta, body = ticket.split_front_matter(self.ticket_text("T-0003"))
        was, was_body = ticket.split_front_matter(old)
        self.assertEqual(meta, dict(was, id="T-0003", stage="backlog"))
        self.assertEqual(body, was_body.replace("T-0001", "T-0003"))
        events = [e for e in self.log() if e["type"] == "ticket.created"]
        self.assertEqual(len(events), created + 1)
        self.assertEqual((events[-1]["ticket"], events[-1]["data"]["experiment_ref"]), ("T-0003", "E-0001"))
        self.assertFalse(self.tuning.exists())
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0003", "building")[0], 0)
        self.assertEqual(self.ok("apply", eid), "E-0001: applied a (T-0003)\n")
        self.assertEqual(self.read()["applied"]["ticket"], "T-0003")

    def test_the_number_of_the_missing_ticket_is_not_given_again(self):
        eid = self.building()
        (self.game / "tickets" / "T-0001.md").unlink()
        rc, out, _ = self.cli("apply", eid)
        self.assertEqual((rc, out), (1, "E-0001: created T-0002 again (T-0001 was missing)\n"))

    def test_the_check_names_the_command_that_makes_it_again(self):
        eid = self.building()
        (self.game / "tickets" / "T-0001.md").unlink()
        self.assertEqual(self.cli("check"), (1, "PROBLEM E-0001: its ticket T-0001 does not exist; %s makes it again\n"
                                             % self.typed("apply E-0001"), ""))
        self.cli("apply", eid)
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_a_ticket_that_cannot_be_created_again_changes_nothing(self):
        eid = self.building()
        (self.game / "tickets" / "T-0001.md").unlink()
        before = self.snapshot()
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            rc, out, err = self.cli("apply", eid)
        self.assertEqual((rc, out), (1, ""))
        self.assertEqual(err, "STOP E-0001 was not applied: cannot write the record: disk full. Removed T-0002.\n")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.events_of("experiment.ticket_failed")[-1]["data"]["removed"], ["T-0002"])
        with mock.patch.object(ticket, "new_ticket", side_effect=SystemExit("STOP the ticket was not created: full")):
            rc, out, err = self.cli("apply", eid)
        self.assertEqual((rc, out), (1, ""))
        self.assertEqual(err, "STOP E-0001 was not applied: its ticket could not be created (STOP the ticket was not "
                              "created: full).\n")
        self.assertEqual(self.snapshot(), before)

    def test_a_ticket_that_cannot_be_read_is_not_called_missing(self):
        eid = self.building()
        tpath = self.game / "tickets" / "T-0001.md"
        tpath.unlink()
        tpath.mkdir()
        err = self.refused("C27", "apply", eid)
        self.assertIn("E-0001 cannot be applied: its ticket T-0001 cannot be read", err)
        self.assertEqual(self.read()["ticket"], "T-0001")


class LeftoverTicketTests(ToolBase):
    """A decide that was killed outright left its ticket and no decision. The next one must not add a second."""

    def shortlisted(self):
        eid = self.ran()
        self.ok("shortlist", eid, "a", "b")
        return eid

    def leftover(self, eid, variant):
        return ticket.new_ticket(self.game, **experiment._apply_ticket(eid, self.read(eid), variant))

    def test_decide_adopts_the_ticket_that_is_already_there(self):
        eid = self.shortlisted()
        self.assertEqual(self.leftover(eid, "a"), "T-0001")
        text = self.ticket_text()
        self.assertEqual(self.ok("decide", eid, "a", "--reason", "r"),
                         "E-0001: decided a\nE-0001: uses T-0001, which was already there\n")
        self.assertEqual(self.ticket_files(), ["T-0001.md"])
        self.assertEqual(self.ticket_text(), text)
        self.assertEqual(self.read()["ticket"], "T-0001")
        (event,) = self.events_of("experiment.decided")
        self.assertEqual((event["ticket"], event["data"]["ticket"]), ("T-0001", "T-0001"))
        self.assertEqual(len([e for e in self.log() if e["type"] == "ticket.created"]), 1)

    def test_decide_refuses_when_the_ticket_there_is_for_another_variant(self):
        eid = self.shortlisted()
        self.leftover(eid, "b")
        self.assertEqual(self.refused("C27", "decide", eid, "a", "--reason", "r"), BLOCKED_C27 + (
            "E-0001 cannot be decided: T-0001 already names E-0001 as its experiment_ref and does not describe "
            "variant a; delete tickets/T-0001.md\n"))
        self.assertEqual(self.events_of("control.blocked")[-1]["data"],
                         {"experiment": "E-0001", "tickets": ["T-0001"], "variant": "a"})
        self.assertEqual(self.ticket_files(), ["T-0001.md"])
        self.assertIn("uses T-0001", self.ok("decide", eid, "b", "--reason", "r"))

    def test_decide_refuses_when_more_than_one_ticket_is_there(self):
        eid = self.shortlisted()
        self.leftover(eid, "a")
        self.leftover(eid, "a")
        self.assertEqual(self.refused("C27", "decide", eid, "a", "--reason", "r"), BLOCKED_C27 + (
            "E-0001 cannot be decided: more than one unfinished ticket names E-0001 as its experiment_ref (T-0001, "
            "T-0002); delete all but one\n"))
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0002.md"])

    def test_a_ticket_of_another_experiment_or_a_finished_one_is_not_adopted(self):
        eid = self.shortlisted()
        ticket.new_ticket(self.game, "another experiment's", kind="tuning", experiment_ref="E-0002")
        done_one = self.leftover(eid, "a")
        self.assertEqual(self.call(ticket.move_ticket, self.game, done_one, "done")[0], 0)
        self.assertEqual(self.ok("decide", eid, "a", "--reason", "r"), "E-0001: decided a\nE-0001: created T-0003\n")

    def test_decide_none_removes_the_ticket_that_a_killed_decide_left(self):
        """Before, it stayed and `check` failed from then on, without a word about what to do."""
        for variants, removed in ((("a",), ["T-0001"]), (("b",), ["T-0001"]), (("a", "b"), ["T-0001", "T-0002"])):
            with self.subTest(variants=variants):
                self.afresh()
                eid = self.shortlisted()
                for variant in variants:
                    self.leftover(eid, variant)
                self.assertEqual(self.cli("check")[0], 1)
                self.assertEqual(self.ok("decide", eid, "none", "--reason", "r"), "".join(
                    ["E-0001: decided none; the current values stay\n"]
                    + ["E-0001: removed %s, which a decide that was cut off had left behind\n" % tid for tid in removed]))
                self.assertEqual((self.ticket_files(), self.read()["ticket"]), ([], None))
                self.assertEqual(self.ok("check"), "experiments ok\n")
                (event,) = self.events_of("experiment.ticket_failed")  # the log said ticket.created: this takes it back
                self.assertEqual((event["status"], event["data"]), ("fail", {
                    "experiment": "E-0001", "error": "an earlier decide was cut off", "removed": removed, "not_undone": []}))

    def test_decide_none_leaves_every_other_ticket_and_the_check_says_what_to_do(self):
        def moved(tid):
            self.call(ticket.move_ticket, self.game, tid, "building")

        def reworded(tid):
            path = self.game / "tickets" / (tid + ".md")
            path.write_text(self.ticket_text(tid).replace("is 30 (was 60)", "is 45 (was 60)"), encoding="utf-8")
        for change in (moved, reworded):  # somebody works on it: it is no longer what `decide` left
            with self.subTest(change=change.__name__):
                self.afresh()
                eid = self.shortlisted()
                ticket.new_ticket(self.game, "another experiment's", kind="tuning", experiment_ref="E-0002")
                change(self.leftover(eid, "a"))
                before = self.ticket_text("T-0002")
                self.assertEqual(self.ok("decide", eid, "none", "--reason", "r"),
                                 "E-0001: decided none; the current values stay\n")
                self.assertEqual((self.ticket_files(), self.ticket_text("T-0002")), (["T-0001.md", "T-0002.md"], before))
                self.assertIn("PROBLEM T-0002: experiment_ref E-0001, but E-0001 was decided for none and has no ticket; correct "
                              "the experiment_ref line in tickets/T-0002.md or delete that file\n", self.cli("check")[1])
                self.assertEqual(self.events_of("experiment.ticket_failed"), [])

    def test_a_ticket_left_over_that_cannot_be_removed_is_named(self):
        eid = self.shortlisted()
        self.leftover(eid, "a")
        with mock.patch.object(Path, "unlink", side_effect=OSError("locked")):
            self.assertEqual(self.ok("decide", eid, "none", "--reason", "r"), (
                "E-0001: decided none; the current values stay\n"
                "E-0001: tickets/T-0001.md could not be removed (locked); delete it by hand.\n"))

    def test_decide_none_that_cannot_be_written_says_what_it_did_remove(self):
        eid = self.shortlisted()
        self.leftover(eid, "a")
        with mock.patch.object(experiment, "_replace", side_effect=OSError("disk full")):
            self.assertEqual(self.cli("decide", eid, "none", "--reason", "r"), (
                1, "E-0001: removed T-0001, which a decide that was cut off had left behind\n",
                "STOP E-0001 was not decided: cannot write the record: disk full.\n"))
        self.assertEqual(self.read()["status"], "ran")
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_a_failed_decide_keeps_the_ticket_it_adopted(self):
        eid = self.shortlisted()
        self.leftover(eid, "a")
        before = self.snapshot()
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            rc, out, err = self.cli("decide", eid, "a", "--reason", "r")
        self.assertEqual((rc, out, err), (1, "", "STOP E-0001 was not decided: cannot write the record: disk full.\n"))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.events_of("experiment.ticket_failed"), [])

    def test_apply_adopts_a_ticket_that_is_there_when_its_own_is_missing(self):
        eid = self.building()
        self.assertEqual(self.leftover(eid, "a"), "T-0002")
        (self.game / "tickets" / "T-0001.md").unlink()
        rc, out, err = self.cli("apply", eid)
        self.assertEqual((rc, out), (1, "E-0001: uses T-0002, which was already there (T-0001 was missing)\n"))
        self.assertIn("its ticket T-0002 is in backlog; move T-0002 to building first", err)
        self.assertEqual((self.read()["ticket"], self.ticket_files()), ("T-0002", ["T-0002.md"]))


class InterruptedTests(ToolBase):
    """Ctrl-C, or anything else that is not an ordinary error, still leaves all or nothing."""

    def at_write(self, name):
        """The first write of the file called name is interrupted."""
        real, state = experiment._replace, {"hit": False}

        def replace(path, data):
            if path.name == name and not state["hit"]:
                state["hit"] = True
                raise KeyboardInterrupt()
            return real(path, data)
        return mock.patch.object(experiment, "_replace", replace)

    def after_write(self, name):
        """The program is interrupted when it has just written the file called name."""
        real, state = experiment._replace, {"hit": False}

        def replace(path, data):
            real(path, data)
            if path.name == name and not state["hit"]:
                state["hit"] = True
                raise KeyboardInterrupt()
        return mock.patch.object(experiment, "_replace", replace)

    def at_runner(self, option):
        def fail(args):
            if any(arg.partition("=")[0] == option for arg in args):
                if option == "--record-sample":
                    self.sample.write_text("half a ta", encoding="utf-8")
                raise KeyboardInterrupt()
        return mock.patch.object(self.fake, "fail", fail)

    def test_decide_removes_its_ticket_when_interrupted(self):
        eid = self.ran()
        self.ok("shortlist", eid, "a", "b")
        before = self.snapshot()
        real = ticket.new_ticket

        def new_ticket(*args, **kw):
            real(*args, **kw)
            raise KeyboardInterrupt()
        for tid, step, patch in (("T-0001", "the ticket", mock.patch.object(ticket, "new_ticket", new_ticket)),
                                 ("T-0002", "the record", self.at_write("E-0001.json")),
                                 ("T-0003", "after the record", self.after_write("E-0001.json"))):
            with self.subTest(step=step):
                failed = len(self.events_of("experiment.ticket_failed"))
                with patch:
                    err = self.interrupted("decide", eid, "a", "--reason", "r")
                self.assertEqual(err, "STOP E-0001 was not decided: stopped with Ctrl-C. Removed %s.\n" % tid)
                self.assertEqual(self.snapshot(), before)
                events = self.events_of("experiment.ticket_failed")
                self.assertEqual(len(events), failed + 1)
                self.assertEqual(events[-1]["data"], {"experiment": "E-0001", "error": "stopped with Ctrl-C",
                                                      "removed": [tid], "not_undone": []})
        self.assertEqual(self.events_of("experiment.decided"), [])
        self.assertEqual(self.ok("decide", eid, "a", "--reason", "r"), "E-0001: decided a\nE-0001: created T-0004\n")

    def test_decide_removes_its_ticket_on_an_error_nobody_expected(self):
        eid = self.ran()
        self.ok("shortlist", eid, "a")
        before = self.snapshot()
        with mock.patch.object(experiment, "_replace", side_effect=TypeError("what")):
            with self.assertRaises(TypeError), contextlib.redirect_stderr(io.StringIO()):
                experiment.main(["decide", "--project-dir", str(self.game), eid, "a", "--reason", "r"])
        self.assertEqual(self.snapshot(), before)

    def test_apply_puts_everything_back_when_interrupted_at_any_step(self):
        eid = self.building()
        before = self.snapshot()
        for step, patch in (("tuning.json", self.at_write("tuning.json")),
                            ("--record-sample", self.at_runner("--record-sample")),
                            ("--replay", self.at_runner("--replay")),
                            ("expected.json", self.at_write("expected.json")),
                            ("E-0001.json", self.at_write("E-0001.json")),
                            ("after E-0001.json", self.after_write("E-0001.json"))):
            with self.subTest(step=step):
                with patch:
                    err = self.interrupted("apply", eid)
                self.assertEqual(err, "STOP E-0001 was not applied: stopped with Ctrl-C. tuning.json, "
                                      "tests/tapes/sample.json and tests/expected.json are as they were.\n")
                self.assertEqual(self.snapshot(), before)
                self.assertFalse(self.tuning.exists())
        self.assertEqual(self.events_of("experiment.applied"), [])
        self.assertEqual(self.ok("apply", eid), "E-0001: applied a (T-0001)\n")

    def test_every_command_that_is_stopped_says_so_in_one_line(self):
        """Before, `new`, `approve` and `run` answered with 32 to 49 lines of Python: they run for a minute, and people do stop them."""
        with self.at_runner("--tuning-defaults"):
            self.assertEqual(self.interrupted("new", "--ask", "q"), "STOP no experiment was opened: stopped with Ctrl-C\n")
        self.assertEqual(self.ok("list"), "no experiments yet\n")
        eid = self.draft()

        def stopped(cmd, *patches):
            before, events = self.snapshot(), len(self.log())
            for patch in patches:
                with patch:
                    self.assertEqual(self.interrupted(cmd, *self.args_for(cmd)),
                                     "STOP E-0001 was not changed: stopped with Ctrl-C; give the same command again\n", cmd)
                self.assertEqual((self.snapshot(), len(self.log())), (before, events), cmd)
            self.ok(cmd, *self.args_for(cmd))  # and the same command works
        waiting = mock.patch.object(records, "locked", side_effect=KeyboardInterrupt)  # for another command
        asking, playing = self.at_runner("--tuning-defaults"), self.at_runner("--measure")
        stopped("approve", waiting, asking, playing, self.at_write("E-0001.json"))
        stopped("run", waiting, asking, playing, self.at_write("E-0001.json"))
        stopped("shortlist", waiting, self.at_write("E-0001.json"))
        stopped("play-file", waiting, self.at_write("E-0001-a.json"))
        stopped("decide", waiting, asking)
        self.call(ticket.move_ticket, self.game, "T-0001", "building")
        stopped("apply", waiting, asking)
        self.afresh()
        self.assertEqual(self.draft(), eid)
        stopped("abandon", waiting, self.at_write("E-0001.json"))
        for cmd in ("check", "list"):
            with mock.patch.object(experiment_schema, "load_all", side_effect=KeyboardInterrupt):
                self.assertEqual(self.interrupted(cmd), "STOP stopped with Ctrl-C\n")

    def test_a_command_that_is_stopped_after_its_record_was_written_says_that(self):
        """It is done then, and not to be given again."""
        def at_event(kind):
            real = fc.emit

            def emit(what, *args, **kw):
                if what == kind:
                    raise KeyboardInterrupt()
                return real(what, *args, **kw)
            return mock.patch.object(fc, "emit", emit)
        with at_event("experiment.created"):
            self.assertEqual(self.interrupted("new", "--ask", "q"), "STOP stopped with Ctrl-C, but E-0001 was opened before that\n")
        self.afresh()
        self.draft()
        for cmd, status in (("approve", "approved"), ("run", "ran"), ("abandon", "abandoned")):
            with at_event("experiment." + status):
                self.assertEqual(self.interrupted(cmd, *self.args_for(cmd)), "STOP E-0001: stopped with Ctrl-C, but its record "
                                 "was written before that: its status is \"%s\" now\n" % status)
            self.assertEqual(self.read()["status"], status)

    def killed(self, eid, patch):
        """`apply` is killed outright at that step: nobody is left to put anything back."""
        with patch, mock.patch.object(experiment, "_put_back", return_value=[]):
            self.interrupted("apply", eid)
        self.assertEqual(json.loads(self.tuning.read_text(encoding="utf-8")), self.pick(eid))
        self.assertIsNone(self.read(eid)["applied"])

    def pick(self, eid):
        exp = self.read(eid)
        return experiment_schema.full_values(exp, exp["decision"]["choice"])

    def restore(self, files):
        for name in set(self.snapshot()) - set(files):
            (self.game / name).unlink()
        for name, raw in files.items():
            (self.game / name).write_bytes(raw)

    def late_steps(self, eid="E-0001"):
        """Every step of `apply` after the one that writes the tuning file."""
        return (("--record-sample", self.at_runner("--record-sample")), ("--replay", self.at_runner("--replay")),
                ("expected.json", self.at_write("expected.json")), ("the record", self.at_write(eid + ".json")))

    def cut_off(self, eid):
        return ("tuning.json holds %s's pick, but %s is not noted as applied: its apply was cut off or is still at work; run %s "
                "again\n" % (eid, eid, self.typed("apply " + eid)))

    def test_an_apply_that_was_killed_is_finished_by_the_next_one(self):
        """Before: its own pick in the file was taken for another change, and the person was told to give the pick up."""
        eid = self.building()
        before = self.snapshot()
        for step, patch in self.late_steps():
            with self.subTest(step=step):
                self.restore(before)
                self.killed(eid, patch)
                left = self.cut_off(eid)
                self.assertEqual(self.cli("check"), (1, "PROBLEM " + left, ""))
                self.assertEqual(self.stopped("new", "--ask", "q"), NewTests.NO_BASELINE + left)
                self.assertEqual(self.ok("apply", eid), "E-0001: applied a (T-0001)\n")
                self.assertEqual(self.read()["applied"], {"ticket": "T-0001", "values": self.pick(eid), "seq": 1})
                self.ok("check")  # the tape and its hash carry the pick too
                self.assertIn("already applied", self.refused("C27", "apply", eid))

    TOLD = "holds E-0001's pick, but E-0001 is not noted as applied"

    def test_the_skill_knows_the_line_of_a_cut_off_apply(self):
        self.assertIn(self.TOLD, told())

    def second_pick(self):
        """E-0001 is in the game, and E-0002 decided for b from there, its ticket in building."""
        self.ok("apply", self.building())
        second = self.draft()
        self.edit(second, variants=[dict(VARIANTS[1])])
        for cmd, more in (("approve", ()), ("run", ()), ("shortlist", ("b",)), ("decide", ("b", "--reason", "r"))):
            self.ok(cmd, second, *more)
        self.call(ticket.move_ticket, self.game, "T-0002", "building")
        return second

    def test_a_second_pick_that_was_killed_is_finished_too(self):
        second = self.second_pick()
        self.killed(second, self.at_runner("--replay"))
        self.assertEqual(self.cli("check"), (1, "PROBLEM " + self.cut_off(second), ""))
        self.assertEqual(self.ok("apply", second), "E-0002: applied b (T-0002)\n")
        self.assertEqual(self.read(second)["applied"]["seq"], 2)
        self.ok("check")

    TAKEN_OUT = ("%s: abandoned\n%s: its values were in the game, because its apply was cut off; tuning.json, "
                 "tests/tapes/sample.json and tests/expected.json are as they were before\n%s: building -> blocked (given up)\n")

    def tape_is_right(self, values):
        """The sample tape was recorded with these values, and its hash is the expected one."""
        self.assertEqual(json.loads(self.sample.read_text(encoding="utf-8")), {"seed": 12345, "tuning": values})
        self.assertEqual(json.loads(self.expected.read_text(encoding="utf-8")),
                         {"sample.json": hashlib.sha256(self.sample.read_bytes()).hexdigest()})

    def test_giving_up_a_pick_whose_apply_was_killed_takes_it_out_of_the_game(self):
        """Before, the pick stayed in the game, and `check` said that no experiment had written it."""
        eid = self.building()
        before = self.snapshot()
        for step, patch in self.late_steps():
            with self.subTest(step=step):
                self.restore(before)
                self.killed(eid, patch)
                self.assertEqual(self.ok("abandon", eid, "--reason", "keep the game as it was"),
                                 self.TAKEN_OUT % (eid, eid, "T-0001"))
                self.assertEqual((self.read()["status"], self.tuning.exists()), ("abandoned", False))
                self.tape_is_right({})
                self.assertEqual(self.ok("check"), "experiments ok\n")
                self.assertEqual(self.read(self.ok("new", "--ask", "q").strip())["baseline"], DEFAULTS)
        self.assertEqual(self.events_of("experiment.applied"), [])

    def test_with_an_earlier_pick_in_the_game_that_one_comes_back(self):
        second = self.second_pick()
        before, first = self.snapshot(), self.read()["applied"]["values"]
        for step, patch in self.late_steps(second):
            with self.subTest(step=step):
                self.restore(before)
                self.killed(second, patch)
                self.assertEqual(self.ok("abandon", second, "--reason", "r"), self.TAKEN_OUT % (second, second, "T-0002"))
                self.assertEqual(json.loads(self.tuning.read_text(encoding="utf-8")), first)
                self.tape_is_right(first)
                self.assertEqual(self.ok("check"), "experiments ok\n")
                self.assertEqual(experiment_schema.last_applied_id(self.game), "E-0001")

    def test_what_cannot_be_taken_out_stays_and_so_does_the_record(self):
        eid = self.building()
        self.killed(eid, self.at_runner("--replay"))
        left = self.snapshot()
        as_it_was = ". tuning.json, tests/tapes/sample.json and tests/expected.json are as they were.\n"

        def refuses(option):
            return mock.patch.object(self.fake, "fail", lambda args: done("", "ERROR: boom\n", 1) if option in options(args) else None)

        def cannot_write(name):
            real, state = experiment._replace, []

            def replace(path, data):
                if path.name == name and not state:
                    state.append(1)
                    raise OSError(28, "disk full")
                return real(path, data)
            return mock.patch.object(experiment, "_replace", replace)
        real_unlink = Path.unlink

        def unlink(path, *args, **kw):
            if path.name == "tuning.json":
                raise OSError(13, "in use")
            return real_unlink(path, *args, **kw)
        for patch, why in ((refuses("--record-sample"), "the sample tape could not be recorded: ERROR: boom"),
                           (refuses("--replay"), "the sample tape could not be replayed: ERROR: boom"),
                           (cannot_write("expected.json"), "cannot write tests/expected.json: disk full"),
                           (mock.patch.object(Path, "unlink", unlink), "cannot write tuning.json: in use"),
                           (cannot_write("E-0001.json"), "cannot write the record: [Errno 28] disk full"),
                           (mock.patch.object(experiment, "runner", lambda game, *args: None),
                            "dotnet was not found; an experiment needs it to record the sample tape"),
                           (self.at_runner("--record-sample"), "stopped with Ctrl-C"),
                           (self.at_write("E-0001.json"), "stopped with Ctrl-C"),
                           (self.after_write("E-0001.json"), "stopped with Ctrl-C")):
            with self.subTest(why=why):
                with patch:
                    self.assertEqual(self.cli("abandon", eid, "--reason", "r"),
                                     (1, "", "STOP E-0001 was not abandoned: " + why + as_it_was))
                self.assertEqual(self.snapshot(), left)
        self.assertEqual(self.events_of("experiment.abandoned"), [])
        self.ok("abandon", eid, "--reason", "r")
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_giving_up_that_is_killed_itself_is_finished_by_the_next_one(self):
        eid = self.building()
        before = self.snapshot()
        for step, patch in self.late_steps():
            with self.subTest(step=step):
                self.restore(before)
                self.killed(eid, self.at_runner("--replay"))
                with patch, mock.patch.object(experiment, "_put_back", return_value=[]):
                    self.interrupted("abandon", eid, "--reason", "r")
                self.assertEqual(self.read()["status"], "decided")
                if step == "the record":  # the last one: the game has its values back already
                    self.assertEqual((self.tuning.exists(), self.cli("check")), (False, (0, "experiments ok\n", "")))
                    said = "E-0001: abandoned\nT-0001: building -> blocked (given up)\n"
                else:  # until then it looks as the killed `apply` left it, and either command does the rest
                    self.assertEqual(self.cli("check"), (1, "PROBLEM " + self.cut_off(eid), ""))
                    said = self.TAKEN_OUT % (eid, eid, "T-0001")
                self.assertEqual(self.ok("abandon", eid, "--reason", "r"), said)
                self.tape_is_right({})
                self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_it_is_not_taken_out_while_another_record_is_broken(self):
        """The broken one may be the experiment whose values the game had: nobody can say what to go back to."""
        eid = self.building()
        self.put("{nope", "E-0007")
        self.ok("abandon", eid, "--reason", "r")  # its pick is not in the game: a broken record is not in the way
        self.path("E-0007").unlink()
        self.afresh()
        self.building()
        self.killed(eid, self.at_runner("--replay"))
        self.put("{nope", "E-0007")
        err = self.refused("C27", "abandon", eid, "--reason", "r")
        self.assertTrue(err.startswith(BLOCKED_C27 + "E-0001 cannot be abandoned: its apply was cut off, so its values are in the "
                                       "game, and what they were before cannot be told while another record is broken. Put that "
                                       "right first: E-0007: not valid JSON: "), err)
        self.path("E-0007").unlink()
        self.assertEqual(self.ok("abandon", eid, "--reason", "r"), self.TAKEN_OUT % (eid, eid, "T-0001"))

    def test_a_pick_that_is_not_in_the_game_is_given_up_without_a_look_at_the_game(self):
        eid = self.building()
        calls, files = len(self.fake.calls), [self.sample.read_bytes(), self.expected.read_bytes()]
        self.assertEqual(self.ok("abandon", eid, "--reason", "r"), "E-0001: abandoned\nT-0001: building -> blocked (given up)\n")
        self.assertEqual((len(self.fake.calls), [self.sample.read_bytes(), self.expected.read_bytes()]), (calls, files))

    def test_a_second_try_that_fails_too_leaves_what_it_found_and_a_third_works(self):
        eid = self.building()
        self.killed(eid, self.at_runner("--replay"))
        left = self.snapshot()
        with mock.patch.object(self.fake, "fail", lambda args: done("", "ERROR: boom\n", 1) if "--replay" in options(args) else None):
            self.assertIn("ERROR: boom", self.stopped("apply", eid))
        self.assertEqual(self.snapshot(), left)
        self.ok("apply", eid)
        self.ok("check")

    def test_a_game_that_changed_since_an_apply_was_killed_is_still_noticed(self):
        eid = self.building()
        self.killed(eid, self.at_runner("--replay"))
        for defaults, what in ((dict(DEFAULTS, spin=5), "spin is 5 now, was not one of this game's values when E-0001 was opened"),
                               # the pick in the file covers every value, so this one is seen only when the file is left out
                               (dict(DEFAULTS, ai_dead_zone=900), "ai_dead_zone is 900 now, was 1500 when E-0001 was opened")):
            with self.subTest(what=what), mock.patch.object(self.fake, "defaults", defaults):
                err = self.refused("C27", "apply", eid)
                self.assertIn("the game's values changed after it was opened: %s. Abandon it (" % what, err)

    def test_the_same_pick_of_another_experiment_is_a_change_and_no_killed_apply(self):
        first, second = self.decided("a"), self.decided("a")
        for tid in ("T-0001", "T-0002"):
            self.call(ticket.move_ticket, self.game, tid, "building")
        self.ok("apply", first)
        self.assertEqual(self.pick(first), self.pick(second))
        self.assertIn("the game's values changed after it was opened", self.refused("C27", "apply", second))
        self.ok("check")
        winner = self.tuning.read_bytes()  # and to give the second one up takes nothing out: these are the first one's values
        self.assertEqual(self.ok("abandon", second, "--reason", "r"), "E-0002: abandoned\nT-0002: building -> blocked (given up)\n")
        self.assertEqual(self.tuning.read_bytes(), winner)
        self.ok("check")

    def test_apply_removes_the_ticket_it_created_again_when_interrupted(self):
        eid = self.building()
        (self.game / "tickets" / "T-0001.md").unlink()
        before = self.snapshot()
        for tid, patch in (("T-0002", self.at_write("E-0001.json")), ("T-0003", self.after_write("E-0001.json"))):
            with patch:
                err = self.interrupted("apply", eid)
            self.assertEqual(err, "STOP E-0001 was not applied: stopped with Ctrl-C. Removed %s.\n" % tid)
            self.assertEqual(self.snapshot(), before)

    def test_a_write_that_is_interrupted_leaves_no_temp_file(self):
        eid = self.building()
        self.assertEqual(self.ok("new", "--ask", "another question").splitlines()[0], "E-0002")
        before = self.snapshot()
        with mock.patch("os.replace", side_effect=KeyboardInterrupt()):
            self.interrupted("apply", eid)
            self.interrupted("abandon", "E-0002", "--reason", "r")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual([p.name for p in self.game.rglob("*.tmp")], [])


class GameAcceptsTests(ToolBase):
    """approve asks the game whether it can run with each set of values, so `run` is not where that is learnt."""

    def test_approve_asks_about_the_current_values_and_every_variant(self):
        eid = self.draft(seeds=(7, 3), ticks=1200)
        seen, real = [], self.fake.__call__

        def spy(game, *args):
            opts = options(args)
            if "--tuning" not in opts:
                first.append(args)
            else:
                seen.append((tuple(a for a in args if not a.startswith("--tuning=")),
                             json.loads(Path(opts["--tuning"]).read_text(encoding="utf-8")), Path(opts["--tuning"])))
            return real(game, *args)
        first = []
        with mock.patch.object(experiment, "runner", spy):
            self.ok("approve", eid)
        self.assertEqual(first, [("--tuning-defaults",)])  # are the game's values still the draft's baseline?
        self.assertEqual([s[0] for s in seen], [("--no-build", "--measure", "--seeds=7", "--ticks=60")] * 3)
        self.assertEqual([s[1] for s in seen], [DEFAULTS, dict(DEFAULTS, ball_speed_per_hit=30),
                                                dict(DEFAULTS, paddle_speed=900)])
        for _, _, path in seen:
            self.assertNotIn(self.game, path.parents)
            self.assertFalse(path.exists())

    def not_approved(self, expected):
        before, events = self.snapshot(), len(self.log())
        rc, out, err = self.cli("approve", "E-0001")
        self.assertEqual((rc, out, err), (1, "", expected))
        self.assertEqual(self.snapshot(), before)
        self.assertEqual([e["type"] for e in self.log()[events:]], ["experiment.refused"][:len(self.log()) - events])
        self.assertEqual(self.read()["status"], "draft")

    def test_what_the_game_refuses_is_written_down_until_the_plan_or_the_game_is_mended(self):
        """Without it the page offers the same yes for ever, and the studio never hears of it."""
        def stands():
            return experiment.refusal(self.log(), "E-0001", self.read())
        self.draft()
        self.assertEqual((self.ok("check", "E-0001"), stands()), ("E-0001: ready to approve\n", None))
        self.fake.fail = lambda args: done("", "ERROR: ArgumentException: too slow\n", 1) if "--measure" in args else None
        self.cli("approve", "E-0001")
        self.cli("approve", "E-0001")  # the same once more is nothing new
        (event,) = self.events_of("experiment.refused")
        self.assertEqual(event["data"], {"experiment": "E-0001", "plan": records.fingerprint(self.read()), "changed": False,
                                         "reason": "current: too slow variant a: too slow variant b: too slow"})
        self.assertEqual(stands(), event)
        self.edit(question="slower?")
        self.assertIsNone(stands())
        self.assertEqual(self.cli("check", "E-0001")[0], 1)  # another plan, and the game does not take that one either
        self.assertEqual((len(self.events_of("experiment.refused")), stands()["data"]["plan"]), (2, records.fingerprint(self.read())))
        self.fake.fail = None
        self.assertEqual((self.ok("check", "E-0001"), stands()), ("E-0001: ready to approve\n", None))
        self.assertEqual(len(self.events_of("experiment.mended")), 1)
        calls = len(self.fake.calls)
        self.ok("check", "E-0001")
        self.assertEqual(len(self.fake.calls), calls)

    def test_a_build_error_and_other_values_in_the_rules_are_written_down_too(self):
        self.draft()
        self.fake.fail = lambda args: done("", "Rules.cs(3): error CS1002\n", 1)
        self.cli("approve", "E-0001")
        self.fake.fail, self.fake.defaults = None, dict(DEFAULTS, paddle_speed=1300)
        self.edit(question="slower?")
        self.cli("approve", "E-0001")
        build, values = [e["data"] for e in self.events_of("experiment.refused")]
        self.assertEqual((build["reason"], build["changed"]), ("cannot read the game's values: Rules.cs(3): error CS1002", False))
        self.assertTrue(values["changed"] and values["reason"].startswith("the game's values changed"), values)

    def test_approve_refuses_a_variant_the_game_refuses(self):
        self.draft()

        def fail(args):
            path = options(args).get("--tuning")
            if path and json.loads(Path(path).read_text(encoding="utf-8"))["paddle_speed"] == 900:
                return done("building...\n", "ERROR: ArgumentException: tuning: paddle_speed must be at least 1000\n", 1)
        self.fake.fail = fail
        self.not_approved("PROBLEM E-0001: variant b: tuning: paddle_speed must be at least 1000\n")
        self.assertEqual(len(self.fake.calls), 1 + 1 + 3)  # new; approve: the values, then every row all the same
        self.fake.fail = None
        self.ok("approve", "E-0001")

    def test_approve_reports_every_row_the_game_refuses(self):
        self.draft()
        self.fake.fail = lambda args: done("", "ERROR: InvalidOperationException: tick 3: ball out\n", 1) \
            if "--measure" in args else None
        self.not_approved("PROBLEM E-0001: current: ERROR: InvalidOperationException: tick 3: ball out\n"
                          "PROBLEM E-0001: variant a: ERROR: InvalidOperationException: tick 3: ball out\n"
                          "PROBLEM E-0001: variant b: ERROR: InvalidOperationException: tick 3: ball out\n")
        self.fake.fail = lambda args: done("", "", 3) if "--measure" in args else None
        self.not_approved("".join("PROBLEM E-0001: %s: the runner printed nothing (exit code 3)\n" % row
                                  for row in ("current", "variant a", "variant b")))

    def test_approve_stops_without_dotnet(self):
        self.draft()
        with mock.patch.object(experiment, "runner", lambda game, *args: None):
            self.assertEqual(self.stopped("approve", "E-0001"), "STOP dotnet was not found; an experiment needs it to "
                                                                "check that the game accepts the values\n")

    def test_a_draft_that_is_not_ready_is_refused_before_the_game_is_asked(self):
        self.ok("new", "--ask", "q")
        calls = len(self.fake.calls)
        self.refused("C27", "approve", "E-0001")
        self.assertEqual(len(self.fake.calls), calls)


class MeasureLineTests(ToolBase):
    GOOD = "MEASURE seed=%d points=3 score1=1 score2=2 ticks=600 total_hits=13\n"

    def test_lines_the_run_did_not_ask_for_or_got_twice(self):
        self.approved()
        long_line = "MEASURE seed=1 points=" + "9" * 5000
        for stdout, why in (
                (self.GOOD % 1 + self.GOOD % 1 + self.GOOD % 2, "seed 1 has more than one MEASURE line"),
                (self.GOOD % 1 + self.GOOD % 2 + self.GOOD % 9, "a MEASURE line for seed 9, which was not asked for"),
                (self.GOOD % 9, "a MEASURE line for seed 9, which was not asked for"),
                # what the game prints without a line end stands in front of the runner's own line
                (self.GOOD % 1 + self.GOOD % 2 + "x" + self.GOOD % 2, "cannot read the line: x" + (self.GOOD % 2).strip()),
                ("MEASURE seed=1 points=3 points=4 score1=1 score2=2 ticks=600 total_hits=13\n" + self.GOOD % 2,
                 "a MEASURE line gives points more than once: MEASURE seed=1 points=3 points=4 score1=1 score2=2 "
                 "ticks=600 total_hits=13"),
                ("MEASURE seed=1 seed=2 points=3\n",
                 "a MEASURE line gives seed more than once: MEASURE seed=1 seed=2 points=3"),
                (long_line + "\n" + self.GOOD % 2, "cannot read the line: " + long_line[:120] + "..."),
                ("MEASURE seed=" + "9" * 5000 + " points=3\n", "cannot read the line: MEASURE seed=" + "9" * 107 + "...")):
            with self.subTest(why=why[:60]):
                self.fake.fail = lambda args, stdout=stdout: done(stdout) if "--measure" in args else None
                self.assertEqual(self.stopped("run", "E-0001"), "STOP E-0001 did not run: current: %s\n" % why)

    def huge(self, number):
        """Variant b's run reports this number of hits."""
        def fail(args):
            path = options(args).get("--tuning")
            if "--measure" in args and json.loads(Path(path).read_text(encoding="utf-8"))["paddle_speed"] == 900:
                return done("".join("MEASURE seed=%d points=1 score1=1 score2=0 ticks=600 total_hits=%d\n" % (seed, number)
                                    for seed in (1, 2)))
        self.fake.fail = fail

    def test_a_number_too_large_to_average_stops_the_run_and_names_the_variant(self):
        self.approved()
        for number in (10 ** 400, 17 * 10 ** 307):  # too large for a float; two of them add up to more than one holds
            with self.subTest(digits=len(str(number))):
                self.huge(number)
                self.assertEqual(self.stopped("run", "E-0001"), "STOP E-0001 did not run: variant b: measure "
                                                                "hits_per_point is too large a number to record\n")

    def test_a_value_measure_too_large_stops_the_run_too(self):
        self.draft()
        self.edit(measures=[{"name": "hits", "kind": "value", "of": ["total_hits"]}])
        self.ok("approve", "E-0001")
        self.huge(10 ** 400)
        self.assertEqual(self.stopped("run", "E-0001"),
                         "STOP E-0001 did not run: variant b: measure hits is too large a number to record\n")

    def test_a_large_number_that_can_be_held_is_recorded(self):
        self.approved()
        self.huge(10 ** 18)
        self.ok("run", "E-0001")
        self.assertEqual(self.read()["results"]["rows"][2]["measures"]["hits_per_point"], 1e18)
        self.assertEqual(experiment_schema.validate(self.read()), [])


class BuildOnceTests(ToolBase):
    def calls_of(self, cmd, *argv):
        calls = len(self.fake.calls)
        self.ok(cmd, *argv)
        return self.fake.calls[calls:]

    def test_only_the_first_runner_call_of_a_command_builds(self):
        eid = self.draft()
        for cmd, argv, n in (("approve", [eid], 4), ("run", [eid], 4), ("shortlist", [eid, "a"], 0),
                             ("play-file", [eid, "a"], 0), ("decide", [eid, "a", "--reason", "r"], 1), ("apply", [eid], 3)):
            with self.subTest(cmd=cmd):
                if cmd == "apply":
                    self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0001", "building")[0], 0)
                calls = self.calls_of(cmd, *argv)
                self.assertEqual(len(calls), n)
                self.assertEqual(["--no-build" in call for call in calls], ([False] + [True] * n)[:n])
                self.assertTrue(all(call[0] == "--no-build" for call in calls[1:]))

    def test_a_call_that_failed_is_not_taken_for_a_build(self):
        answers = [done("", "error CS1002: ; expected\n", 1), None, done("", "error CS1002: ; expected\n", 1), None]
        self.fake.fail = lambda args: answers.pop(0)
        call = experiment._game(self.game)
        for _ in range(4):
            call("--tuning-defaults")
        self.assertEqual(["--no-build" in call for call in self.fake.calls], [False, False, True, True])

    def test_the_real_runner_gives_no_build_to_dotnet_not_to_the_game(self):
        seen = {}

        def run(cmd, cwd, timeout):
            seen.update(cmd=cmd)
            return done("x\n")
        with mock.patch.object(experiment.shutil, "which", return_value="dotnet-exe"), \
                mock.patch.object(fc, "build_folder", side_effect=["first", "second"]), \
                mock.patch.object(experiment.godot_run, "completed", run):
            for args in (("--measure",), ("--no-build", "--measure", "--ticks=60")):
                self.real_runner(self.game, *args)
        self.assertEqual(seen["cmd"], ["dotnet-exe", "run", "--no-build", "--artifacts-path", "first", *fc.DOTNET_RUN_ALONE,
                                       "--project", "SimTests", "--", "--measure", "--ticks=60"])


class WrongIdTests(ToolBase):
    def test_a_file_that_holds_another_records_id_is_refused(self):
        self.building()
        decided = self.read()
        ran = dict(decided, status="ran", decision=None, ticket=None)
        self.assertEqual(experiment_schema.validate(ran), [])
        for cmd, doing in (("run", "be run"), ("shortlist", "be shortlisted"), ("play-file", "be played"),
                           ("decide", "be decided"), ("apply", "be applied")):
            with self.subTest(cmd=cmd):
                self.put(decided if cmd == "apply" else ran, "E-0002")  # the file says E-0002, the record E-0001
                calls = len(self.fake.calls)
                self.assertEqual(self.refused("C27", cmd, *self.args_for(cmd, "E-0002")),
                                 BLOCKED_C27 + "E-0002 cannot %s: 'id' must match the file name E-0002.json\n" % doing)
                self.assertEqual(len(self.fake.calls), calls)
        self.assertEqual(self.ticket_files(), ["T-0001.md"])


class OtherPeoplesTicketsTests(ToolBase):
    def test_a_failed_decide_never_removes_a_ticket_that_is_not_its_own(self):
        eid = self.ran()
        self.ok("shortlist", eid, "a")
        real = ticket.new_ticket

        def new_ticket(*args, **kw):
            real(self.game, "written by someone else meanwhile")                                  # T-0001
            real(self.game, "another experiment's", kind="tuning", experiment_ref="E-0002")       # T-0002
            real(*args, **kw)                                                                     # T-0003, ours
            raise RuntimeError("after the write")
        with mock.patch.object(ticket, "new_ticket", new_ticket):
            rc, _, err = self.cli("decide", eid, "a", "--reason", "r")
        self.assertEqual(rc, 1)
        self.assertEqual(err, "STOP E-0001 was not decided: its ticket could not be created (after the write). "
                              "Removed T-0003.\n")
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0002.md"])
        self.assertEqual(self.events_of("experiment.ticket_failed")[-1]["data"]["removed"], ["T-0003"])

    def test_remove_tickets_reads_the_ticket_not_the_name_it_was_given(self):
        ticket.new_ticket(self.game, "plain")
        ticket.new_ticket(self.game, "ours", kind="tuning", experiment_ref="E-0001")
        self.assertEqual(experiment._remove_tickets(self.game, "E-0001", ["T-0001.md", "T-0002.md", "T-0009.md"]),
                         (["T-0002"], []))
        self.assertEqual(self.ticket_files(), ["T-0001.md"])


class ApplyAgainTests(ToolBase):
    """A ticket may take a number out of the game, or give it another name. `apply` has written every number of the game into
    the tuning file, so the game then refuses its own file. Before, the only way out was to throw the person's pick away."""

    def in_the_game(self):
        eid = self.building()
        self.ok("apply", eid)
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0001", "done")[0], 0)
        return eid

    def the_game_loses(self, *names, **new):
        """What the builder's ticket did: from here on the game has other numbers."""
        for name in names:
            del self.fake.defaults[name]
        self.fake.defaults.update(new)

    def left(self, *names):
        """The numbers of variant a, without these."""
        return {name: value for name, value in dict(DEFAULTS, ball_speed_per_hit=30).items() if name not in names}

    def game_has(self, values):
        self.assertEqual(json.loads(self.tuning.read_text(encoding="utf-8")), values)
        self.assertEqual(json.loads(self.sample.read_text(encoding="utf-8")), {"seed": 12345, "tuning": values})
        self.assertEqual(json.loads(self.expected.read_text(encoding="utf-8"))["sample.json"],
                         hashlib.sha256(self.sample.read_bytes()).hexdigest())

    def test_a_number_that_the_game_lost_is_left_out_and_the_pick_stays(self):
        eid = self.in_the_game()
        self.the_game_loses("ai_dead_zone")
        self.assertEqual(self.stopped("new", "--ask", "q"), "STOP the game's values cannot be a baseline: tuning.json names "
                         "ai_dead_zone, which the game does not have any more; run %s once more: it leaves that out and keeps "
                         "the other values\n" % self.typed("apply E-0001"))
        was, tickets = self.read(), self.ticket_text()
        self.assertEqual(self.ok("apply", eid), "E-0001: applied a (T-0001) once more, without what the game no longer has: "
                                                "ai_dead_zone (was 1500)\n")
        left = self.left("ai_dead_zone")
        self.game_has(left)
        self.assertEqual(self.read(), dict(was, applied={"ticket": "T-0001", "values": left, "seq": 1, "dropped": ["ai_dead_zone"]}))
        self.assertEqual(self.ticket_text(), tickets)  # it is done, and nobody has to open it again
        event = self.events_of("experiment.applied")[-1]
        self.assertEqual((event["ticket"], event["data"]), ("T-0001", {
            "experiment": "E-0001", "variant": "a", "ticket": "T-0001", "values": left, "dropped": ["ai_dead_zone"],
            "sample_hash": hashlib.sha256(self.sample.read_bytes()).hexdigest()}))
        self.assertEqual(self.ok("check"), "experiments ok\n")
        self.assertEqual(self.ok("new", "--ask", "q"), "E-0002\n")
        self.assertEqual(self.read("E-0002")["baseline"], left)
        self.assertEqual(self.refused("C27", "apply", eid), BLOCKED_C27 + "E-0001 cannot be applied: it is already applied (T-0001)\n")

    def test_another_one_that_goes_later_is_left_out_too(self):
        eid = self.in_the_game()
        self.the_game_loses("ball_max_speed")
        self.ok("apply", eid)
        self.the_game_loses("ai_dead_zone", "ball_start_speed")
        self.assertIn("tuning.json names ai_dead_zone, ball_start_speed, which the game does not have any more",
                      self.stopped("new", "--ask", "q"))
        self.assertEqual(self.ok("apply", eid), "E-0001: applied a (T-0001) once more, without what the game no longer has: "
                                                "ai_dead_zone (was 1500), ball_start_speed (was 1000)\n")
        self.game_has(self.left("ball_max_speed", "ai_dead_zone", "ball_start_speed"))
        self.assertEqual(self.read()["applied"]["dropped"], ["ai_dead_zone", "ball_max_speed", "ball_start_speed"])
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_a_number_with_a_new_name_starts_from_the_games_own_value(self):
        """Nobody can tell that it is the same number: the person's pick for it is named, so that it is not lost unseen."""
        eid = self.in_the_game()
        self.the_game_loses("ball_speed_per_hit", ball_speed_step=60)
        self.assertEqual(self.ok("apply", eid), "E-0001: applied a (T-0001) once more, without what the game no longer has: "
                                                "ball_speed_per_hit (was 30)\n")
        self.game_has(self.left("ball_speed_per_hit"))
        self.assertEqual(self.ok("check"), "experiments ok\n")
        self.ok("new", "--ask", "the same speed again")
        self.assertEqual(self.read("E-0002")["baseline"], dict(self.left("ball_speed_per_hit"), ball_speed_step=60))

    def test_only_the_pick_that_went_in_last_is_in_the_file(self):
        first = self.in_the_game()
        second = self.draft()
        self.edit(second, variants=[dict(VARIANTS[1])])
        for argv in (["approve", second], ["run", second], ["shortlist", second, "b"], ["decide", second, "b", "--reason", "r"]):
            self.ok(*argv)
        self.call(ticket.move_ticket, self.game, "T-0002", "building")
        self.ok("apply", second)
        self.the_game_loses("ai_dead_zone")
        self.assertIn("run %s once more" % self.typed("apply E-0002"), self.stopped("new", "--ask", "q"))
        self.assertEqual(self.refused("C27", "apply", first),
                         BLOCKED_C27 + "E-0001 cannot be applied: it is already applied (T-0001)\n")
        self.ok("apply", second)
        self.game_has(dict(self.left("ai_dead_zone"), paddle_speed=900))
        self.assertEqual((self.read(first)["applied"]["values"], self.read(second)["applied"]["seq"]), (self.left(), 2))
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_a_file_that_somebody_changed_is_not_taken_for_the_pick(self):
        eid = self.in_the_game()
        self.the_game_loses("ai_dead_zone")
        for change, why in ((lambda: self.tuning.write_text(json.dumps(dict(self.left(), paddle_speed=900)), encoding="utf-8"),
                             "tuning.json differs from E-0001's applied values (paddle_speed); only `experiment.py apply` writes "
                             "this file, so restore it from version control"),
                            (self.tuning.unlink, "tuning.json is missing, but E-0001 is applied; restore Assets/tuning.json from "
                                                 "version control")):
            change()
            self.assertEqual(self.stopped("apply", eid), "STOP %s\n" % why)
        self.tuning.write_bytes(experiment.tuning_bytes(self.left()))
        self.ok("apply", eid)

    def test_when_it_fails_everything_is_as_it_was_and_the_next_one_works(self):
        eid = self.in_the_game()
        self.the_game_loses("ai_dead_zone")
        before = self.snapshot()
        as_it_was = ". tuning.json, tests/tapes/sample.json and tests/expected.json are as they were.\n"
        for step, why in (("--record-sample", "recorded"), ("--replay", "replayed")):
            for answer, said in ((lambda: done("", "ERROR: boom\n", 1), "the sample tape could not be %s: ERROR: boom" % why),
                                 (mock.Mock(side_effect=KeyboardInterrupt), "stopped with Ctrl-C")):
                self.fake.fail = lambda args: answer() if step in options(args) else None
                self.assertEqual(self.cli("apply", eid), (1, "", "STOP E-0001 was not applied: " + said + as_it_was))
                self.fake.fail = None
                self.assertEqual(self.snapshot(), before)
        with mock.patch.object(experiment, "_put_back", return_value=[]):  # killed: nobody puts anything back
            self.fake.fail = lambda args: done("", "ERROR: boom\n", 1) if "--replay" in options(args) else None
            self.assertEqual(self.cli("apply", eid)[0], 1)
            self.fake.fail = None
        self.assertEqual(json.loads(self.tuning.read_text(encoding="utf-8")), self.left("ai_dead_zone"))
        self.assertIn(". When the game no longer has that number, run %s instead\n" % self.typed("apply E-0001"), self.cli("check")[1])
        self.ok("apply", eid)
        self.game_has(self.left("ai_dead_zone"))
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_it_works_in_the_copy_in_which_the_number_goes(self):
        """The builder works in a copy, and there the checks have to pass before the ticket lands."""
        eid, home = self.in_the_game(), self.game
        copy = home.parent / ".worktrees" / "godot-game-T-0002"
        shutil.copytree(home, copy)
        self.lies_in(copy)
        self.the_game_loses("ai_dead_zone")
        self.ok("apply", eid)
        self.game_has(self.left("ai_dead_zone"))
        self.assertEqual(self.ok("check"), "experiments ok\n")
        self.lies_in(home)
        self.assertEqual(json.loads(self.tuning.read_text(encoding="utf-8")), self.left())


class CopyTests(ToolBase):
    """A ticket's copy is thrown away one day, and what was opened or decided in it would be gone. The next experiment of the
    game would get the same number."""

    def in_a_copy(self):
        home = self.game
        copy = home.parent / ".worktrees" / "godot-game-T-0001"
        shutil.copytree(home, copy)
        self.lies_in(copy)
        return ("STOP %s lies in the copy of T-0001, and an experiment is kept in the game's own folder" % fc.typed(copy.resolve()))

    def test_nothing_is_opened_or_decided_in_a_copy(self):
        for cmd, ready in (("new", self.draft), ("approve", self.draft), ("run", self.approved), ("shortlist", self.ran),
                           ("play-file", self.ran), ("decide", self.ran), ("abandon", self.ran), ("apply", self.building)):
            with self.subTest(cmd=cmd):
                self.afresh()
                ready()
                if cmd in ("play-file", "decide"):
                    self.ok("shortlist", "E-0001", "a", "b")
                home, start = self.game, self.in_a_copy()
                calls = len(self.fake.calls)
                err = self.stopped(cmd, *self.args_for(cmd))
                self.assertTrue(err.startswith(start), err)
                self.assertEqual(len(self.fake.calls), calls)
                self.assertEqual(self.ok("list").count("\n"), 1)  # to read is allowed
                self.cli("check")
                shutil.rmtree(self.game)
                self.lies_in(home)
                self.ok(cmd, *self.args_for(cmd))


class PrintedCommandTests(ToolBase):
    """A command in a message is typed as it stands there. Before, it lacked `python tools/` and the game's folder."""

    def setUp(self):
        super().setUp()
        self.game.rename(self.game.with_name("my pong"))  # a folder with a blank: it has to stand in quotes
        self.lies_in(self.game.with_name("my pong"))

    def commands_in(self, text):
        found = re.findall(r'python (?:[^`()"\n]|"[^"]*")+', text)
        self.assertTrue(found, text)
        return found

    def typed_in_a_shell(self, command):
        """What the shell of this machine makes of it, where the message was read. No dotnet is found, so no game starts."""
        return subprocess.run('"%s"%s' % (sys.executable, command[len("python"):]), shell=True, capture_output=True,
                              encoding="utf-8", errors="replace", env=dict(self.env, PATH=""))

    def test_each_command_does_what_the_message_says(self):
        for folder in (REPO, self.tmp):  # the studio's own folder, and another one
            with self.subTest(folder=folder), contextlib.chdir(folder):
                self.afresh()
                self.ok("new", "--ask", "q")
                (command,) = self.commands_in(self.ok("check"))  # DRAFT E-0001: not ready to approve ...
                said = self.typed_in_a_shell(command)
                self.assertEqual((said.returncode, said.stderr), (1, ""))
                self.assertEqual(said.stdout.splitlines()[0][:len("PROBLEM E-0001: ")], "PROBLEM E-0001: ")

                self.afresh()
                self.decided()
                (command,) = self.commands_in(self.refused("C27", "apply", "E-0001"))  # move T-0001 to building first
                said = self.typed_in_a_shell(command)
                self.assertEqual((said.returncode, said.stdout, said.stderr), (0, "T-0001: backlog -> building\n", ""))

                self.fake.fail = lambda args: done("", "ERROR: boom\n", 1) if "--replay" in options(args) else None
                with mock.patch.object(experiment, "_put_back", return_value=[]):  # an apply that is killed
                    self.cli("apply", "E-0001")
                self.fake.fail = None
                (command,) = self.commands_in(self.cli("check")[1])  # its apply was cut off: run it again
                said = self.typed_in_a_shell(command)
                self.assertEqual((said.returncode, said.stdout), (1, ""))
                self.assertEqual(said.stderr, "STOP dotnet was not found; an experiment needs it to read the game's values\n")
                self.ok("apply", "E-0001")

                self.afresh()
                self.building()
                self.fake.defaults["paddle_speed"] = 1300
                (command,) = self.commands_in(self.refused("C27", "apply", "E-0001"))  # Abandon it (...) and open a new one
                self.fake.defaults["paddle_speed"] = 1200
                said = self.typed_in_a_shell(command)
                self.assertEqual((said.returncode, said.stdout, said.stderr),
                                 (0, "E-0001: abandoned\nT-0001: building -> blocked (given up)\n", ""))

                self.afresh()
                self.decided()
                self.call(ticket.move_ticket, self.game, "T-0001", "done")
                back, again = self.commands_in(self.cli("check")[1])  # is done, but never applied
                self.assertEqual(self.typed_in_a_shell(back).stdout, "T-0001: done -> building\n")
                self.assertIn("dotnet was not found", self.typed_in_a_shell(again).stderr)
                self.call(ticket.move_ticket, self.game, "T-0001", "done")
                (command,) = self.commands_in(self.ok("abandon", "E-0001", "--reason", "r"))  # move it to blocked
                self.assertEqual(self.typed_in_a_shell(command).stdout, "T-0001: done -> blocked\n")
                self.assertEqual(self.ok("check"), "experiments ok\n")


class NeverADeadEndTests(ToolBase):
    """A faulty plan that was abandoned stops nothing: no command can repair an abandoned record."""

    def second_in_building(self):
        """E-0001 applied, then E-0002 decided for b with its ticket in building."""
        self.ok("apply", self.building())
        eid = self.ok("new", "--ask", "and the paddles?").strip()
        self.edit(eid, variants=[dict(VARIANTS[1])], measures=[dict(m) for m in MEASURES],
                  fixed={"seeds": [1, 2], "ticks": 600})
        for argv in (["approve", eid], ["run", eid], ["shortlist", eid, "b"], ["decide", eid, "b", "--reason", "r"]):
            self.ok(*argv)
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0002", "building")[0], 0)
        return eid

    def test_a_draft_that_changes_nothing_is_abandoned_and_everything_goes_on(self):
        second = self.second_in_building()
        bad = self.ok("new", "--ask", "does the same again help?").splitlines()[0]  # a note follows: E-0002 still waits
        self.assertEqual(bad, "E-0003")
        self.edit(bad, variants=[{"id": "a", "values": {"ball_speed_per_hit": 30}, "tests": "what the game has"}])
        fault = "E-0003: variant a changes nothing"
        rc, out, err = self.cli("check")
        self.assertEqual((rc, err), (1, ""))
        self.assertIn("PROBLEM %s\n" % fault, out)
        self.assertEqual(self.refused("C27", "apply", second),
                         BLOCKED_C27 + "E-0002 cannot be applied: fix the other experiment records first: %s; E-0003 must be "
                         "fixed or abandoned\n" % fault)
        self.assertEqual(self.stopped("new", "--ask", "third"), "STOP E-0003 must be fixed or abandoned before a new "
                         "experiment can be opened: variant a changes nothing\n")
        self.assertEqual(self.ok("abandon", bad, "--reason", "it changes nothing"), "E-0003: abandoned\n")
        self.assertEqual(self.ok("check"), "experiments ok\n")
        self.assertEqual(experiment_schema.contract_problems(self.game),
                         ([], "3 experiments valid (1 abandoned, 2 decided); tuning matches E-0001"))
        self.assertEqual(self.ok("new", "--ask", "third").splitlines()[0], "E-0004")
        self.assertEqual(self.ok("apply", second), "E-0002: applied b (T-0002)\n")
        self.assertEqual(self.ok("check").splitlines()[-1], "experiments ok")
        self.assertEqual(self.refused("C27", "abandon", bad, "--reason", "again"),
                         BLOCKED_C27 + "E-0003 cannot be abandoned: it is already abandoned\n")

    def test_a_draft_with_a_value_the_game_does_not_have(self):
        second = self.second_in_building()
        bad = self.ok("new", "--ask", "ball spin?").splitlines()[0]
        self.edit(bad, variants=[{"id": "a", "values": {"ball_spin": 5}, "tests": "spin"}], measures="oops")
        self.refused("C27", "apply", second)
        self.ok("abandon", bad, "--reason", "needs code, not a number")
        self.assertEqual(self.ok("check"), "experiments ok\n")
        self.assertEqual(self.ok("apply", second), "E-0002: applied b (T-0002)\n")
        self.assertEqual(self.ok("list").splitlines()[-1], "E-0003  abandoned  ball spin?")

    def test_an_abandoned_draft_whose_request_is_gone_passes(self):
        self.draft(request_ref="R-0009")
        rc, out, _ = self.cli("check")
        self.assertEqual((rc, out.splitlines()[0]), (1, "PROBLEM E-0001: request_ref R-0009 does not exist"))
        self.ok("abandon", "E-0001", "--reason", "request gone")
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_an_abandoned_record_that_cannot_even_be_read_as_one_is_reported_and_stops_nothing(self):
        second = self.second_in_building()
        self.ok("abandon", self.ok("new", "--ask", "q").splitlines()[0], "--reason", "r")
        self.edit("E-0003", question="")
        rc, out, _ = self.cli("check")
        self.assertEqual((rc, out), (1, "PROBLEM E-0003: 'question' must be a non-empty single line\n"))
        self.assertEqual(self.ok("new", "--ask", "third").splitlines()[0], "E-0004")
        self.assertEqual(self.ok("apply", second), "E-0002: applied b (T-0002)\n")


class AbandonDecidedTests(ToolBase):
    """A decided experiment that was never applied can be abandoned: what was decided is kept, its ticket is given up with it."""
    KEPT = {"choice": "a", "reason": "it felt right", "ticket": "T-0001"}

    @property
    def BLOCK(self):
        return self.typed("move T-0001 blocked", "ticket.py").strip("`")

    def stage(self, tid="T-0001"):
        return ticket.split_front_matter(self.ticket_text(tid))[0].get("stage")

    def abandoned(self, was):
        exp = self.read()
        self.assertEqual(exp, dict(was, status="abandoned", abandon_reason="its values are out of date", decision=None,
                                   ticket=None, abandoned_decision=self.KEPT))
        self.assertEqual(experiment_schema.validate(exp), [])
        return exp

    def test_it_is_abandoned_and_its_ticket_is_blocked(self):
        for stage in ("backlog", "ready", "building", "review", "qa"):
            with self.subTest(stage=stage):
                self.afresh()
                self.decided()
                if stage != "backlog":
                    self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0001", stage)[0], 0)
                was, text = self.read(), self.ticket_text()
                self.assertEqual(self.ok("abandon", "E-0001", "--reason", " its values are out of date "),
                                 "E-0001: abandoned\nT-0001: %s -> blocked (given up)\n" % stage)
                self.abandoned(was)
                self.assertEqual(self.ticket_text(), text.replace("stage: %s\n" % stage, "stage: blocked\n").replace(
                    "\n---\n", "\ngiven_up: yes\n---\n", 1))  # so it does not hold its part of the map open (C28)
                self.assertEqual(self.ok("check"), "experiments ok\n")
                event = self.events_of("experiment.abandoned")[-1]
                self.assertEqual((event["actor"], event["ticket"]), ("human", "T-0001"))
                self.assertEqual(event["data"], {"experiment": "E-0001", "reason": "its values are out of date",
                                                 "was": "decided", "decision": self.KEPT, "ticket": "T-0001"})
                moved = self.events_of("ticket.moved")[-1]
                self.assertEqual((moved["ticket"], moved["actor"], moved["data"]["from"], moved["data"]["to"],
                                  moved["data"]["reason"], moved["data"]["given_up"]),
                                 ("T-0001", "human", stage, "blocked", "E-0001 was abandoned", True))

    def test_a_ticket_that_is_done_is_left_and_c27_says_what_to_do(self):
        self.decided()
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0001", "done")[0], 0)
        rc, out, _ = self.cli("check")
        self.assertEqual((rc, out), (1, "PROBLEM T-0001: is done, but E-0001 was never applied; move T-0001 back to building "
                                        "(%s) and run %s, or abandon E-0001 if its values are out of date\n"
                                     % (self.typed("move T-0001 building", "ticket.py"), self.typed("apply E-0001"))))
        was, text, moves = self.read(), self.ticket_text(), len(self.events_of("ticket.moved"))
        self.assertEqual(self.ok("abandon", "E-0001", "--reason", "its values are out of date"),
                         "E-0001: abandoned\nT-0001: is done and stays there; move it to blocked (%s)\n" % self.BLOCK)
        self.abandoned(was)
        self.assertEqual(self.ticket_text(), text)
        self.assertEqual(len(self.events_of("ticket.moved")), moves)
        rc, out, _ = self.cli("check")
        self.assertEqual((rc, out), (1, "PROBLEM T-0001: names E-0001, which was abandoned; move it to blocked\n"))
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0001", "blocked")[0], 0)
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_a_ticket_that_is_already_blocked_is_given_up_too(self):
        self.decided()
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0001", "blocked")[0], 0)
        was, moves = self.read(), len(self.events_of("ticket.moved"))
        self.assertEqual(self.ok("abandon", "E-0001", "--reason", "its values are out of date"),
                         "E-0001: abandoned\nT-0001: blocked -> blocked (given up)\n")
        self.abandoned(was)
        self.assertEqual([e["data"]["given_up"] for e in self.events_of("ticket.moved")[moves:]], [True])
        self.assertTrue(ticket.given_up(ticket.split_front_matter(self.ticket_text())[0]))
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_a_ticket_that_is_missing_or_not_its_own_is_said_and_the_record_is_still_abandoned(self):
        path = self.game / "tickets" / "T-0001.md"
        for name, change, line in (
                ("missing", lambda: path.unlink(), "T-0001: is missing, so there is no ticket to block\n"),
                ("another's", lambda: path.write_text(self.ticket_text().replace("experiment_ref: E-0001", "experiment_ref: E-0009"),
                                                      encoding="utf-8"),
                 "T-0001: does not name E-0001 as its experiment_ref, so it was left as it is\n"),
                ("no front matter", lambda: path.write_text("nothing here\n", encoding="utf-8"),
                 "T-0001: does not name E-0001 as its experiment_ref, so it was left as it is\n")):
            with self.subTest(name=name):
                self.afresh()
                self.decided()
                change()
                was = self.read()
                before = path.read_bytes() if path.exists() else None
                self.assertEqual(self.ok("abandon", "E-0001", "--reason", "its values are out of date"),
                                 "E-0001: abandoned\n" + line)
                self.abandoned(was)
                self.assertEqual(path.read_bytes() if path.exists() else None, before)

    def test_a_ticket_that_cannot_be_moved_is_said(self):
        self.building()
        was = self.read()
        with mock.patch.object(ticket, "move_ticket", return_value=1) as move:
            self.assertEqual(self.ok("abandon", "E-0001", "--reason", "its values are out of date"),
                             "E-0001: abandoned\nT-0001: could not be moved to blocked; move it by hand (%s)\n" % self.BLOCK)
        self.assertEqual(move.call_args[0][1:3], ("T-0001", "blocked"))
        self.abandoned(was)

    def test_a_stage_written_by_hand_is_read_trimmed_and_whatever_its_case(self):
        self.decided()
        path = self.game / "tickets" / "T-0001.md"
        path.write_text(self.ticket_text().replace("stage: backlog\n", "stage:  DONE \n"), encoding="utf-8")
        self.assertEqual(self.ok("abandon", "E-0001", "--reason", "r").splitlines()[1],
                         "T-0001: is done and stays there; move it to blocked (%s)" % self.BLOCK)

    def test_a_record_that_could_not_be_read_as_an_abandoned_one_is_corrected_first(self):
        """No command changes an abandoned record, so abandon does not make one C27 would report for good."""
        self.draft()
        self.edit(question="")
        self.assertEqual(self.refused("C27", "abandon", "E-0001", "--reason", "r"), BLOCKED_C27 + "E-0001 cannot be "
                         "abandoned: 'question' must be a non-empty single line; correct that in experiments/E-0001.json "
                         "first\n")
        self.edit(question="q", id="E-0002")
        self.assertEqual(self.refused("C27", "abandon", "E-0001", "--reason", "r"), BLOCKED_C27 + "E-0001 cannot be "
                         "abandoned: 'id' must match the file name E-0001.json; correct that in experiments/E-0001.json "
                         "first\n")
        self.edit(id="E-0001", applied={"seq": 1})  # a draft that says it is applied
        self.assertIn("'applied' must be null unless the experiment is decided for a variant; correct that",
                      self.refused("C27", "abandon", "E-0001", "--reason", "r"))
        self.edit(applied=None, decision={"choice": "a", "reason": "by hand"}, variants="oops")  # these it can take
        self.assertEqual(self.ok("abandon", "E-0001", "--reason", "r"), "E-0001: abandoned\n")
        self.assertEqual(self.read()["abandoned_decision"], {"choice": "a", "reason": "by hand", "ticket": None})
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_decided_for_none(self):
        self.decided("none")
        was = self.read()
        self.assertEqual(self.ok("abandon", "E-0001", "--reason", "asked again"), "E-0001: abandoned\n")
        self.assertEqual(self.read(), dict(was, status="abandoned", abandon_reason="asked again", decision=None,
                                           abandoned_decision={"choice": "none", "reason": "it felt right", "ticket": None}))
        self.assertEqual(self.ok("check"), "experiments ok\n")

    def test_an_applied_experiment_cannot_be_abandoned(self):
        self.ok("apply", self.building())
        self.assertEqual(self.refused("C27", "abandon", "E-0001", "--reason", "r"), BLOCKED_C27 +
                         "E-0001 cannot be abandoned: it was applied (T-0001), and what is in the game stands\n")
        self.assertEqual(self.events_of("control.blocked")[-1]["data"], {"experiment": "E-0001", "status": "decided",
                                                                         "applied": True})
        self.assertEqual(self.call(ticket.move_ticket, self.game, "T-0001", "done")[0], 0)
        self.refused("C27", "abandon", "E-0001", "--reason", "r")
        self.edit(applied={"anything": "at all"})  # whatever `applied` holds, it is not null
        self.refused("C27", "abandon", "E-0001", "--reason", "r")

    def test_nothing_changes_when_the_record_cannot_be_written(self):
        self.building()
        before = self.snapshot()
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            rc, out, err = self.cli("abandon", "E-0001", "--reason", "r")
        self.assertEqual((rc, out, err), (1, "", "STOP E-0001 was not abandoned: cannot write the record: disk full\n"))
        self.assertEqual(self.snapshot(), before)  # the ticket was not moved either
        self.assertEqual(self.events_of("experiment.abandoned"), [])

    def test_a_decided_record_that_is_not_valid_can_still_be_abandoned(self):
        self.building()
        self.edit(decision="oops", variants="oops")
        self.assertEqual(self.ok("abandon", "E-0001", "--reason", "r"), "E-0001: abandoned\nT-0001: building -> blocked (given up)\n")
        exp = self.read()
        self.assertEqual(exp["abandoned_decision"], {"choice": None, "reason": None, "ticket": "T-0001"})
        self.assertEqual(experiment_schema.validate(exp), [])
        self.edit(status="decided", decision={"choice": "a", "reason": "r"}, ticket="../T-0001")
        self.assertEqual(self.ok("abandon", "E-0001", "--reason", "r"), "E-0001: abandoned\n")  # no ticket id, no ticket

    def test_the_builder_may_not(self):
        self.building()
        os.environ["STUDIO_ROLE"] = "builder"
        self.refused("C3", "abandon", "E-0001", "--reason", "r")

    def test_the_way_out_of_a_stale_decided_experiment(self):
        """Two experiments decided on the same values; the first is applied, so the second can never be."""
        self.assertEqual((self.draft(), self.draft()), ("E-0001", "E-0002"))
        for eid, choice in (("E-0001", "a"), ("E-0002", "b")):
            for argv in (["approve", eid], ["run", eid], ["shortlist", eid, "a", "b"],
                         ["decide", eid, choice, "--reason", "it felt right"]):
                self.ok(*argv)
        for tid in ("T-0001", "T-0002"):
            self.assertEqual(self.call(ticket.move_ticket, self.game, tid, "building")[0], 0)
        self.ok("apply", "E-0001")
        winner = self.tuning.read_bytes()
        self.assertEqual(self.refused("C27", "apply", "E-0002"), BLOCKED_C27 + (
            "E-0002 cannot be applied: the game's values changed after it was opened: ball_speed_per_hit is 30 now, "
            "was 60 when E-0002 was opened. Abandon it (%s) and open a new experiment from the current values.\n"
            % self.typed('abandon E-0002 --reason "..."').strip("`")))
        self.assertEqual(self.ok("abandon", "E-0002", "--reason", "E-0001 changed the game"),
                         "E-0002: abandoned\nT-0002: building -> blocked (given up)\n")
        self.assertEqual(self.stage("T-0002"), "blocked")
        self.assertEqual(self.tuning.read_bytes(), winner)
        self.assertEqual(self.ok("check"), "experiments ok\n")
        self.assertEqual(experiment_schema.contract_problems(self.game),
                         ([], "2 experiments valid (1 abandoned, 1 decided); tuning matches E-0001"))
        self.assertEqual(self.ok("new", "--ask", "and the paddles, from here?"), "E-0003\n")
        self.assertEqual(self.read("E-0003")["baseline"], dict(DEFAULTS, ball_speed_per_hit=30))
        self.assertEqual(self.refused("C27", "apply", "E-0002"), BLOCKED_C27 +
                         "E-0002 cannot be applied: its status is \"abandoned\" and only a decided experiment can be "
                         "applied\n")


class RoleNoteTests(ToolBase):
    """A refusal under a STUDIO_ROLE that names no role says so, and which roles there are."""
    ROLES = "designer, tech-lead, builder, qa, producer, reviewer, human, system"

    def note(self, shown):
        return (" STUDIO_ROLE is set to %s, which names no role, so this session is held to the builder's rules. "
                "Known roles: %s." % (shown, self.ROLES))

    def test_the_helper(self):
        import factory_common as fc
        for raw, shown in (("tech_lead", "'tech_lead'"), ('"qa"', "'\"qa\"'"), ("it's", '"it\'s"'), (" Bulder ", "' Bulder '"),
                           ("x" * 41, "'%s'" % ("x" * 40)), ("a\nb", "'a\\nb'"), ("caf\u00e9", "'caf\\xe9'"),
                           ("\x1b[2J", "'\\x1b[2J'")):
            with self.subTest(raw=raw), mock.patch.dict(os.environ, {"STUDIO_ROLE": raw}):
                self.assertEqual(fc.role_note(), self.note(shown))
        for raw in ("qa", " QA ", "builder", "", "  ", "system"):
            with mock.patch.dict(os.environ, {"STUDIO_ROLE": raw}):
                self.assertEqual(fc.role_note(), "")
        os.environ.pop("STUDIO_ROLE", None)
        self.assertEqual(fc.role_note(), "")
        self.assertEqual(", ".join(fc.ACTORS), self.ROLES)

    def test_the_experiment_tool_says_it(self):
        self.draft()
        os.environ["STUDIO_ROLE"] = "tech_lead"
        self.assertEqual(self.refused("C3", "approve", "E-0001"), (
            "BLOCKED [C3] C3 spec change control (P1): role 'builder' may not edit experiments/ (experiment.py approve "
            "E-0001). Escalate to tech-lead or the human; do not change the experiment.%s\n" % self.note("'tech_lead'")))
        event = self.events_of("control.blocked")[-1]
        self.assertNotIn("STUDIO_ROLE", event["summary"])
        self.assertEqual(event["data"]["studio_role"], "tech_lead")
        os.environ["STUDIO_ROLE"] = "builder"
        self.assertEqual(self.refused("C3", "approve", "E-0001"), (
            "BLOCKED [C3] C3 spec change control (P1): role 'builder' may not edit experiments/ (experiment.py approve "
            "E-0001). Escalate to tech-lead or the human; do not change the experiment.\n"))

    MAY_NOT = ("BLOCKED [C3] C3 spec change control (P1): role 'builder' may not edit requests/ (%s). Escalate to "
               "tech-lead or the human; do not change the request.")

    def roles_and_notes(self):
        return ('"qa"', self.note("'\"qa\"'")), ("builder", "")

    def test_the_ticket_tool_says_it(self):
        (self.game / "requests").mkdir(exist_ok=True)
        for role, note in self.roles_and_notes():
            with self.subTest(role=role):
                os.environ["STUDIO_ROLE"] = role
                with self.assertRaises(SystemExit) as stop:
                    ticket.new_ticket(self.game, "t", request_ref="R-0001")
                self.assertEqual(str(stop.exception), "BLOCKED [C3] C3 spec change control (P1): role 'builder' makes no tickets "
                                 "(ticket.py new --request-ref R-0001). Say in your answer what is missing: tech-lead or the "
                                 "human decides what is built." + note)
                self.assertEqual(ticket.refuse_builder(self.game, "x"), self.MAY_NOT % "x" + note)
                self.assertNotIn("STUDIO_ROLE", self.events_of("control.blocked")[-1]["summary"])

    def test_the_request_tool_says_it(self):
        import request
        (self.game / "requests").mkdir(exist_ok=True)
        for role, note in self.roles_and_notes():
            with self.subTest(role=role):
                os.environ["STUDIO_ROLE"] = role
                rc, out, err = self.call(request.main, ["new", "--project-dir", str(self.game), "--ask", "more juice"])
                self.assertEqual((rc, out, err), (1, "", self.MAY_NOT % "request.py new" + note + "\n"))
                self.assertNotIn("STUDIO_ROLE", self.events_of("control.blocked")[-1]["summary"])


class TicketTests(Base):
    """What the experiment tool needs from tools/ticket.py."""

    def text(self, tid):
        return (self.game / "tickets" / (tid + ".md")).read_text(encoding="utf-8")

    def test_tuning_is_a_ticket_kind(self):
        self.assertIn("tuning", ticket.KINDS)
        tid = ticket.new_ticket(self.game, "Apply", kind="tuning", experiment_ref="E-0001")
        self.assertEqual(ticket.split_front_matter(self.text(tid))[0]["kind"], "tuning")

    def test_a_tuning_ticket_needs_its_experiment(self):
        with self.assertRaises(SystemExit) as stop:
            ticket.new_ticket(self.game, "Apply", kind="tuning")
        self.assertEqual(str(stop.exception), "A tuning ticket applies the winner of an experiment, so it needs an "
                                              "experiment_ref; `experiment.py decide` creates it.")
        self.assertEqual(list((self.game / "tickets").glob("T-*.md")), [])
        self.assertEqual(self.events_of_created(), [])

    def test_the_command_line_cannot_make_a_tuning_ticket(self):
        err = io.StringIO()
        with self.assertRaises(SystemExit) as stop, contextlib.redirect_stderr(err):
            ticket.main(["new", "--project-dir", str(self.game), "--title", "t", "--kind", "tuning"])
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("invalid choice: 'tuning' (choose from", err.getvalue())
        self.assertEqual(list((self.game / "tickets").glob("T-*.md")), [])
        for kind in ("code", "sim-test", "godot-test", "playtest"):  # every other kind is still offered
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ticket.main(["new", "--project-dir", str(self.game), "--title", "t", "--kind", kind]), 0)

    def test_a_ticket_without_an_experiment_has_no_experiment_ref_line(self):
        for use_builtin in (False, True):
            if use_builtin:
                shutil.rmtree(self.root / "templates" / "docs")
            tid = ticket.new_ticket(self.game, "plain")
            self.assertEqual(list(ticket.split_front_matter(self.text(tid))[0]),
                             ["id", "title", "stage", "spec_ref", "request_ref", "kind"])
            self.assertNotIn("experiment_ref", self.text(tid))
            self.assertNotIn("experiment_ref", self.events_of_created()[-1]["data"])

    def events_of_created(self):
        return [e for e in self.log() if e["type"] == "ticket.created"]

    def test_an_experiment_ref_is_written_in_the_front_matter(self):
        for use_builtin in (False, True):
            if use_builtin:
                shutil.rmtree(self.root / "templates" / "docs")
            tid = ticket.new_ticket(self.game, "Apply {{experiment_ref}}", kind="tuning", experiment_ref="E-0042")
            meta, body = ticket.split_front_matter(self.text(tid))
            self.assertEqual(list(meta), ["id", "title", "stage", "spec_ref", "request_ref", "experiment_ref", "kind"])
            self.assertEqual((meta["experiment_ref"], meta["title"]), ("E-0042", "Apply {{experiment_ref}}"))
            self.assertEqual(self.events_of_created()[-1]["data"]["experiment_ref"], "E-0042")

    def test_the_studio_template_has_the_line(self):
        text = (REPO / "templates" / "docs" / "ticket.md").read_text(encoding="utf-8")
        self.assertIn("request_ref: {{request_ref}}\nexperiment_ref: {{experiment_ref}}\nkind: {{kind}}\n", text)

    def test_an_older_template_without_the_line_still_gets_it(self):
        tpl = self.root / "templates" / "docs" / "ticket.md"
        tpl.write_text("---\nid: {{id}}\nstage: {{stage}}\n---\n\n# {{title}}\n", encoding="utf-8")
        tid = ticket.new_ticket(self.game, "Apply", experiment_ref="E-0001")
        self.assertEqual(ticket.split_front_matter(self.text(tid))[0],
                         {"id": tid, "stage": "backlog", "experiment_ref": "E-0001"})
        tpl.write_text("# {{id}}: {{title}}\n", encoding="utf-8")  # no front matter at all
        tid = ticket.new_ticket(self.game, "Apply", experiment_ref="E-0001")
        self.assertEqual(ticket.split_front_matter(self.text(tid))[0]["experiment_ref"], "E-0001")

    def test_what_is_not_an_experiment_id_is_refused_before_a_ticket_is_written(self):
        for bad in ("E-1", "E-0001\nstage: done", "R-0001", 5):
            with self.assertRaises(SystemExit) as stop:
                ticket.new_ticket(self.game, "t", experiment_ref=bad)
            self.assertIn("is not an experiment id. Use the form E-0001.", str(stop.exception))
        self.assertEqual(list((self.game / "tickets").glob("T-*.md")), [])

    def test_a_title_cannot_remove_or_fake_the_line(self):
        tid = ticket.new_ticket(self.game, "experiment_ref: {{experiment_ref}}", "x\nexperiment_ref: E-0009")
        meta = ticket.split_front_matter(self.text(tid))[0]
        self.assertEqual((meta["title"], meta["spec_ref"]),
                         ("experiment_ref: {{experiment_ref}}", "x experiment_ref: E-0009"))
        self.assertNotIn("experiment_ref", meta)


class QuotedCommandTests(ToolBase):
    def test_the_tool_takes_every_command_the_skill_quotes(self):
        """An option it does not know ends the program (argparse). These commands name no game, so nothing else happens."""
        lines = re.findall(r"`python tools/experiment\.py ([^`]+)`", told())
        self.assertEqual({line.split()[0] for line in lines},
                         {"list", "new", "check", "approve", "run", "shortlist", "decide", "abandon", "apply"})
        for line in lines:
            with self.subTest(line):
                rc, out, err = self.call(experiment.main, shlex.split(line.replace("<game>", "nowhere").replace("<id>", "E-0001")))
                self.assertEqual((rc, out, err), (1, "", "STOP nowhere is not a directory, so it cannot be a game\n"))

    def test_nothing_of_another_engine_is_left_in_the_skill(self):
        """An agent copies such a path as it stands, and Godot has no such folder."""
        for path in [COMMAND] + sorted(SKILL.parent.rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            for word in ("StreamingAssets", "StudioPlay", "Library/", "Unity", "EditMode"):
                self.assertNotIn(word, text, path)
        for text in (told(), EXAMPLE.read_text(encoding="utf-8")):  # and where the numbers do lie is said
            self.assertIn(experiment_schema.TUNING_FILE, text)


class SkillKnowsTheLinesTests(ToolBase):
    """The skill's tables quote what the tool says, so that a conversation finds each line and what it asks for."""

    def quotes(self):
        """Every line of the tool's that the skill quotes, as a pattern: `...` and <words> stand for anything, a number, an id
        or a variant for any other. A command is no such line. A longer quote may be a part of the line, a short one is all of
        it: a word or two stand in many lines."""
        found = []
        for _, quote in re.findall(r"(?s)(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", told()):
            quote = " ".join(quote.split())
            if " " in quote and not re.match(r"python |git |abandon |ticket\.py |/", quote):
                own = re.sub(r"\.\.\.|<[a-z' ]+>|[ERT]-[0-9]{4}|variant [a-z]", "", quote)
                quote = re.escape(quote).replace(r"\.\.\.", ".*").replace(r"\ ", " ")
                quote = re.sub(r"[ERT]\\-[0-9]{4}", "[ERT]-[0-9]{4}", re.sub(r"<[a-z' ]+>", ".+", quote))
                quote = re.sub(r"\bvariant [a-z]\b", "variant [a-z]+", quote)
                quote = re.sub(r"(?<![\[{0-9-])[0-9]+(?![\]}0-9])", "[0-9]+", quote)
                if len(own) > 24:
                    found.append(quote)
                elif len(own) > 8 and ".+" not in quote:
                    found.append("^%s$" % quote)
        return found

    def knows(self, said):
        for line in said.splitlines():
            line = re.sub('"?%s/(\\w+[.]py)"?' % re.escape((REPO / "tools").as_posix()), r"tools/\1", line)
            self.assertTrue(any(re.search(quote, line) for quote in self.known), "no row of the skill quotes: %s" % line)

    def setUp(self):
        super().setUp()
        self.known = self.quotes()
        self.assertGreater(len(self.known), 60)

    def test_what_new_says(self):
        self.decided()
        self.knows(self.ok("new", "--ask", "q").splitlines()[1])  # note: ... not in the game yet
        for record, eid in (("{nope", "E-0009"), ({"id": "E-0009"}, "E-0009"), (dict(self.read("E-0002"), variants=5), "E-0009")):
            self.put(dict(record, id=eid) if isinstance(record, dict) and "status" in record else record, eid)
            self.knows(self.stopped("new", "--ask", "q"))
            self.path(eid).unlink()
        self.put(self.read(), "E-7")
        self.knows(self.stopped("new", "--ask", "q"))
        self.path("E-7").unlink()
        for defaults, counters in (({}, COUNTERS), (DEFAULTS, [])):
            with mock.patch.object(self.fake, "fail", lambda args: done(json.dumps({"defaults": defaults, "counters": counters}))):
                self.knows(self.stopped("new", "--ask", "q"))
        with mock.patch.object(experiment, "runner", lambda game, *args: None):
            self.knows(self.stopped("new", "--ask", "q"))
        self.fake.fail = mock.Mock(side_effect=KeyboardInterrupt)
        self.knows(self.interrupted("new", "--ask", "q"))

    def test_what_is_said_about_the_games_numbers(self):
        for text in ('{"paddle_speed": 900}', "{nope"):
            self.tuning.write_text(text, encoding="utf-8")
            self.knows(self.stopped("new", "--ask", "q"))
            self.knows(self.cli("check")[1])
        self.afresh()
        eid = self.building()
        self.fake.fail = lambda args: done("", "ERROR: boom\n", 1) if "--replay" in options(args) else None
        with mock.patch.object(experiment, "_put_back", return_value=[]):  # an apply that is killed
            self.cli("apply", eid)
        self.fake.fail = None
        self.knows(self.stopped("new", "--ask", "q"))
        self.knows(self.cli("check")[1])
        self.ok("apply", eid)
        good = self.tuning.read_bytes()
        self.fake.defaults.pop("ai_dead_zone")
        self.knows(self.stopped("new", "--ask", "q"))
        self.tuning.write_text(json.dumps(dict(json.loads(good), paddle_speed=900)), encoding="utf-8")
        self.knows(self.cli("check")[1])  # the file, and the tape that no longer fits it
        self.tuning.unlink()
        self.knows(self.cli("check")[1])  # the same, and the tape on the default values

    def test_what_check_says_about_a_draft(self):
        self.draft()
        self.edit(request_ref="R-7", measures=[{"name": "hits_per_point", "kind": "ratio", "of": ["rallies", "points"]},
                                               {"name": "x", "kind": "sum", "of": ["points"]}])
        self.knows(self.cli("check", "E-0001")[1])
        self.edit(request_ref="R-0003", measures=[dict(m) for m in MEASURES])
        self.knows(self.cli("check", "E-0001")[1])
        self.edit(request_ref=None)
        for values, tests in (({"ball_spin": 1}, "t"), (dict(DEFAULTS), "t"), ({"paddle_speed": 1.5}, "t"), ({"paddle_speed": 900}, "")):
            self.edit(variants=[{"id": "a", "values": values, "tests": tests}])
            self.knows(self.cli("check", "E-0001")[1])
        self.edit(variants=[{"id": v, "values": {"paddle_speed": 900}, "tests": "t"} for v in "ab"])
        self.knows(self.cli("check", "E-0001")[1])
        self.edit(variants=[{"id": v, "values": {"paddle_speed": 900 + n}, "tests": "t"} for n, v in enumerate("abcdefg")])
        self.knows(self.cli("check", "E-0001")[1])
        self.edit(request_ref="R-7")
        self.knows(self.cli("check")[1])  # DRAFT ... (2 things missing)
        self.edit(variants=[], measures=[])
        self.knows(self.cli("check", "E-0001")[1])

    def test_what_a_refusal_says(self):
        def refused(control, cmd, *more):
            self.knows(self.refused(control, cmd, "E-0001", *more))
        self.ran()
        self.ok("shortlist", "E-0001", "a")
        for role, control in (("builder", "C3"), ("bulder", "C3"), ("designer", "C27")):
            with mock.patch.dict(os.environ, STUDIO_ROLE=role):
                refused(control, "decide", "a", "--reason", "r")
        with mock.patch.dict(os.environ, STUDIO_ROLE="designer"):
            refused("C27", "approve")
            refused("C27", "abandon", "--reason", "r")
        with mock.patch.dict(os.environ, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s-1"):
            refused("C27", "decide", "a", "--reason", "r")
        refused("C27", "play-file", "c")
        refused("C27", "decide", "b", "--reason", "r")
        self.tuning.write_text('{"paddle_speed": 900}', encoding="utf-8")
        refused("C27", "play-file", "a")  # First put the game's values in order
        self.tuning.unlink()
        self.ok("decide", "E-0001", "a", "--reason", "r")
        refused("C27", "apply")
        self.edit(id="E-0002")
        refused("C27", "abandon", "--reason", "r")
        self.afresh()
        self.draft()
        self.fake.defaults["ball_speed_per_hit"] += 1
        refused("C27", "approve")  # the game's values changed

    def test_what_run_says_about_runs_without_a_point(self):
        eid = self.approved()

        def scoreless(args):
            if "--measure" in args:
                return done("MEASURE seed=1 points=2 score1=1 score2=1 ticks=600 total_hits=8\n"
                            "MEASURE seed=2 points=0 score1=0 score2=0 ticks=600 total_hits=23\n")
        self.fake.fail = scoreless
        lines = [line for line in self.ok("run", eid).splitlines() if "leaves out" in line]
        self.assertEqual(len(lines), 3)
        self.knows(lines[2])  # the line of b

    def test_what_check_says_about_tickets(self):
        self.shortlisted_and_left()
        self.knows(self.cli("check")[1])  # a ticket, and its experiment is not decided
        self.path().unlink()
        self.put(dict(self.left_record, status="ran"))
        self.call(ticket.move_ticket, self.game, "T-0001", "building")  # somebody works on it, so it is not taken away
        self.ok("decide", "E-0001", "none", "--reason", "r")
        self.knows(self.cli("check")[1])  # and here it is decided for none
        self.afresh()
        self.decided()
        self.call(ticket.move_ticket, self.game, "T-0001", "done")
        self.knows(self.cli("check")[1])
        self.knows(self.ok("abandon", "E-0001", "--reason", "r"))  # its ticket is done and stays there
        self.knows(self.cli("check")[1])
        self.afresh()
        self.decided()
        (self.game / "tickets" / "T-0001.md").unlink()
        self.knows(self.cli("check")[1])
        self.assertIn("is missing, so there is no ticket to block", self.ok("abandon", "E-0001", "--reason", "r"))

    def shortlisted_and_left(self):
        eid = self.ran()
        self.ok("shortlist", eid, "a")
        self.left_record = self.read()
        self.call(ticket.new_ticket, self.game, **experiment._apply_ticket(eid, self.left_record, "a"))

    def test_what_is_said_when_a_command_is_stopped_or_waits(self):
        self.draft()
        self.fake.fail = mock.Mock(side_effect=KeyboardInterrupt)
        self.knows(self.interrupted("approve", "E-0001"))
        self.fake.fail = None
        with records.locked(self.path()), mock.patch.object(records, "LOCK_WAIT", 0.1):
            self.knows(self.stopped("approve", "E-0001"))
        home = self.game.rename(self.game.with_name("godot-game"))  # as its game.json calls it
        self.lies_in(Path(shutil.copytree(home, home.parent / ".worktrees" / "godot-game-T-0001")))
        self.knows(self.stopped("approve", "E-0001"))


class NewGameTests(Base):
    def test_the_template_has_no_experiment_and_plays_the_defaults(self):
        self.assertEqual(list((TEMPLATE / "experiments").glob("E-*.json")), [])
        self.assertFalse((TEMPLATE / experiment_schema.TUNING_FILE).exists())

    def test_godot_stays_out_of_the_templates_experiments_folder(self):
        self.assertEqual((TEMPLATE / "experiments" / ".gdignore").read_bytes(), b"")

    def test_the_studio_states_both_limits(self):
        studio = json.loads((REPO / "studio.json").read_text(encoding="utf-8"))
        self.assertEqual((studio["budgets"]["experiment_variants"], studio["budgets"]["experiment_shortlist"]), (6, 3))
        self.assertEqual(experiment_schema.limits_from(studio), {"variants": 6, "shortlist": 3})


@unittest.skipIf(shutil.which("dotnet") is None, "dotnet not found")
class RealDotnetTests(Base):
    """The whole trip against the real runner. The game is a copy of the template and lies inside the studio's own
    folder, as a new game does, and the tool is given the path from there, as an agent gives it."""

    def setUp(self):
        super().setUp()
        self.game = self.root / "games" / "pong-exp"
        shutil.copytree(TEMPLATE, self.game, ignore=LEFT_OUT)
        # Its title stays the template's: only Godot writes the name of the window, and C7 holds the two to each other.
        identity = json.loads((self.game / "game.json").read_text(encoding="utf-8"))
        (self.game / "game.json").write_text(json.dumps(dict(identity, slug="pong-exp")), encoding="utf-8")
        self.tuning = self.game / "Assets" / "tuning.json"

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.chdir(self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = experiment.main([argv[0], "--project-dir", "games/pong-exp"] + list(argv[1:]))
        return rc, out.getvalue(), err.getvalue()

    def cli(self, *argv):
        rc, out, err = self.run_cli(*argv)
        self.assertEqual((rc, err), (0, ""), out)
        return out

    def typed(self, words, tool="experiment.py"):
        """A command as a message of `run_cli` names it: whoever asks stands in the studio's folder."""
        with contextlib.chdir(self.root):
            return experiment_schema.command("games/pong-exp", words, tool)

    def c27(self):
        with contextlib.chdir(self.root):
            return checks.check_c27(checks.Runner(self.game))

    def record(self, eid="E-0001"):
        return json.loads((self.game / "experiments" / (eid + ".json")).read_text(encoding="utf-8"))

    def fill(self, eid, **over):
        exp = self.record(eid)
        exp.update(over)
        (self.game / "experiments" / (eid + ".json")).write_text(json.dumps(exp), encoding="utf-8")

    def to_building(self, tid):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ticket.move_ticket(self.game, tid, "building"), 0)

    def test_no_file_beside_the_tests_changes_what_an_experiment_measures(self):
        """A build file the builder could leave beside SimTests/ would swap the game's runner for one that says anything."""
        (self.game / "swap.txt").write_text(
            '<Project><Target Name="Swap" BeforeTargets="CoreCompile"><ItemGroup><Compile Remove="@(Compile)" />'
            '<Compile Include="$(MSBuildThisFileDirectory)Yes.txt" /></ItemGroup></Target></Project>', encoding="utf-8")
        (self.game / "Yes.txt").write_text(
            "namespace SimTests { internal static class Program { public static int Main(string[] a) "
            "{ System.Console.WriteLine(\"{}\"); return 0; } } }\n", encoding="utf-8")
        shutil.copy(self.game / "swap.txt", self.game / "Directory.Build.targets")
        (self.game / "Directory.Build.rsp").write_text(
            '-p:CustomAfterMicrosoftCommonTargets="%s"\n' % (self.game / "swap.txt").as_posix(), encoding="utf-8")
        # A run by hand does read them, and the build it leaves in SimTests/ must not be taken for the game either.
        by_hand = subprocess.run(["dotnet", "run", "--project", "SimTests"], cwd=str(self.game), capture_output=True, text=True, timeout=600)
        self.assertEqual(by_hand.stdout.strip(), "{}", by_hand.stderr)
        for args in (("--tuning-defaults",), (experiment.NO_BUILD, "--tuning-defaults")):
            result = experiment.runner(self.game, *args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout).get("defaults"), DEFAULTS)

    def test_the_whole_trip_from_new_to_applied_and_the_checks_pass(self):
        game, cli = self.game, self.cli
        self.assertEqual(cli("new", "--ask", "rallies end too fast"), "E-0001\n")
        exp = self.record()
        self.assertEqual(exp["baseline"], DEFAULTS)
        self.assertEqual(exp["counters"], COUNTERS)
        self.fill("E-0001", variants=[dict(v) for v in VARIANTS], fixed={"seeds": [1, 2, 3], "ticks": 1200},
                  measures=[dict(m) for m in MEASURES] + [{"name": "steps", "kind": "value", "of": ["ticks"]}])
        self.assertEqual(cli("check", "E-0001"), "E-0001: ready to approve\n")
        self.assertEqual(cli("approve", "E-0001"), "E-0001: approved\n")
        first = cli("run", "E-0001")
        record = self.record()
        second = cli("run", "E-0001")
        self.assertEqual(first, second)
        self.assertEqual(self.record(), record)
        lines = first.splitlines()
        self.assertEqual(lines[0].split(), ["variant", "ball_speed_per_hit", "paddle_speed", "hits_per_point",
                                            "score_gap", "steps"])
        self.assertEqual([l.split()[0] for l in lines[1:4]], ["current", "a", "b"])
        # With a, nobody scores in these twenty seconds. That is no rally of 0 hits, and the table does not say so.
        self.assertEqual(lines[2].split()[3], "-")
        self.assertEqual(lines[4:], [
            "a: hits_per_point leaves out all of 3 runs, in which points stayed 0 (total_hits there: at least 9)",
            "E-0001: ran 2 variants over 3 seeds"])
        self.assertEqual(experiment_schema.validate(record), [])
        rows = record["results"]["rows"]
        self.assertEqual([r.get("left_out") for r in rows], [None, {"hits_per_point": 3}, None])
        self.assertEqual([r["measures"]["steps"] for r in rows], [1200.0] * 3)
        self.assertEqual(len({json.dumps(r["measures"], sort_keys=True) for r in rows}), 3)  # the values matter
        self.assertEqual(request_schema.validate_game(game), [])  # C25's half that judges the game

        # the human plays two, picks one, and QA applies it under its ticket
        full = dict(DEFAULTS, ball_speed_per_hit=30)
        self.assertEqual(cli("shortlist", "E-0001", "a", "b"), "E-0001: shortlist a, b\n")
        play = Path(cli("play-file", "E-0001", "a").splitlines()[0])
        self.assertEqual(play, game.resolve() / ".studio" / "play" / "E-0001-a.json")
        self.assertEqual(json.loads(play.read_text(encoding="utf-8")), full)
        self.assertEqual(cli("decide", "E-0001", "a", "--reason", "rallies felt right"),
                         "E-0001: decided a\nE-0001: created T-0001\n")
        self.to_building("T-0001")
        before = json.loads((game / "tests" / "expected.json").read_text(encoding="utf-8"))["sample.json"]
        self.assertEqual(cli("apply", "E-0001"), "E-0001: applied a (T-0001)\n")
        self.assertEqual(json.loads(self.tuning.read_text(encoding="utf-8")), full)
        self.assertEqual(json.loads((game / "tests" / "tapes" / "sample.json").read_text(encoding="utf-8"))["tuning"], full)
        after = json.loads((game / "tests" / "expected.json").read_text(encoding="utf-8"))["sample.json"]
        self.assertNotEqual(after, before)
        (event,) = [e for e in self.log() if e["type"] == "experiment.applied"]
        self.assertEqual(event["data"]["sample_hash"], after)
        self.assertEqual(experiment_schema.validate(self.record()), [])
        # the game still passes the checks that play it: its own tests and smoke run (C8), the replays (C9)
        runner = checks.Runner(game)
        c8 = checks.check_c8(runner, False)
        self.assertEqual(c8[0], "pass", c8)
        self.assertIn("smoke 600 ticks ok (game tuning)", c8[1])
        c9 = checks.check_c9(runner)
        self.assertEqual(c9[0], "pass", c9)
        self.assertEqual(request_schema.validate_game(game), [])
        self.assertEqual(checks.check_c27(runner), ("pass", "1 experiment valid (1 decided); tuning matches E-0001"))
        self.assertEqual(self.record()["applied"], {"ticket": "T-0001", "values": full, "seq": 1})
        self.assertEqual(cli("check"), "experiments ok\n")
        # what C27 holds the applied game to beyond the records: the ticket still says what was decided, the
        # ticket may be done now that the winner is in the game, and the real tape carries the game's values
        ticket_path, tape_path = game / "tickets" / "T-0001.md", game / "tests" / "tapes" / "sample.json"
        self.assertTrue(experiment_schema.describes(ticket_path.read_text(encoding="utf-8"), self.record(), "a"))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ticket.move_ticket(game, "T-0001", "done"), 0)
        self.assertEqual(checks.check_c27(runner), ("pass", "1 experiment valid (1 decided); tuning matches E-0001"))
        tape, text = tape_path.read_bytes(), ticket_path.read_text(encoding="utf-8")
        tape_path.write_text(json.dumps(dict(json.loads(tape.decode("utf-8-sig")), tuning=DEFAULTS)), encoding="utf-8")
        self.assertEqual(checks.check_c27(runner), ("fail", "tests/tapes/sample.json was not recorded with the game's "
                         "values; record it again in the game's folder with `dotnet run --project SimTests -- "
                         "--record-sample=tests/tapes/sample.json --tuning=Assets/tuning.json` and "
                         "update tests/expected.json, or restore both from version control"))
        tape_path.write_bytes(tape)
        ticket_path.write_text(text.replace("ball_speed_per_hit is 30 (was 60)", "ball_speed_per_hit is 45 (was 60)"),
                               encoding="utf-8")
        self.assertEqual(checks.check_c27(runner), ("fail", "E-0001: its ticket T-0001 does not describe variant a; the "
                         "decision or the ticket was changed after it was made: put that file back from version control"))
        ticket_path.write_text(text, encoding="utf-8")
        self.assertEqual(cli("check"), "experiments ok\n")

        # a second experiment, opened from the values the first one left, is applied after it
        self.assertEqual(cli("new", "--ask", "and slower paddles?"), "E-0002\n")
        self.assertEqual(self.record("E-0002")["baseline"], full)
        self.fill("E-0002", variants=[dict(VARIANTS[1])], fixed={"seeds": [1, 2], "ticks": 600},
                  measures=[dict(m) for m in MEASURES])
        cli("approve", "E-0002")
        cli("run", "E-0002")
        cli("shortlist", "E-0002", "b")
        self.assertEqual(cli("decide", "E-0002", "b", "--reason", "points felt right"),
                         "E-0002: decided b\nE-0002: created T-0002\n")
        with contextlib.redirect_stdout(io.StringIO()):  # called done before the winner is in the game
            self.assertEqual(ticket.move_ticket(game, "T-0002", "done"), 0)
        self.assertEqual(self.c27(), (
            "fail", "T-0002: is done, but E-0002 was never applied; move T-0002 back to building (`%s`) and run `%s`, or "
                    "abandon E-0002 if its values are out of date"
                    % (self.typed("move T-0002 building", "ticket.py"), self.typed("apply E-0002"))))
        self.to_building("T-0002")
        self.assertEqual(cli("apply", "E-0002"), "E-0002: applied b (T-0002)\n")
        second = dict(full, paddle_speed=900)
        self.assertEqual(json.loads((game / "tests" / "tapes" / "sample.json").read_text(encoding="utf-8"))["tuning"],
                         second)
        self.assertEqual(json.loads(self.tuning.read_text(encoding="utf-8")), second)
        self.assertEqual(self.record("E-0002")["applied"], {"ticket": "T-0002", "values": second, "seq": 2})
        runner = checks.Runner(game)
        for cid, result in (("C8", checks.check_c8(runner, False)), ("C9", checks.check_c9(runner))):
            self.assertEqual(result[0], "pass", (cid, result))
        self.assertEqual(request_schema.validate_game(game), [])
        self.assertEqual(checks.check_c27(runner), ("pass", "2 experiments valid (2 decided); tuning matches E-0002"))

        # tuning.json put back by hand to what E-0001 applied: a valid file, an applied experiment's own values,
        # and not what the game was left with
        self.tuning.write_bytes(experiment.tuning_bytes(full))
        self.assertEqual(checks.check_c27(checks.Runner(game)), (
            "fail", "tuning.json differs from E-0002's applied values (paddle_speed); only `experiment.py apply` "
                    "writes this file, so restore it from version control"))
        rc, out, err = self.run_cli("check")
        self.assertEqual((rc, err), (1, ""))
        self.assertIn("PROBLEM tuning.json differs from E-0002's applied values (paddle_speed)", out)

    def test_the_skills_worked_example_is_what_the_tools_print(self):
        """Its commands, typed one after the other in a new game, print what stands below them, to the last number but for how many files
        and tests a new game has: these two grow with the template, and the example is of one day. The person
        is shown the printed table, and the numbers in the sentences about it are worked out from the record here. The lines for
        git save all that was written."""
        text, typed = EXAMPLE.read_text(encoding="utf-8").replace("games/feel-test", "games/pong-exp"), []
        del os.environ["STUDIO_EVENTS"]  # the log lies where git keeps it: log/events.jsonl
        for module in (experiment, experiment_schema):  # and the tools lie in this studio, not in the one that is tested
            patcher = mock.patch.object(module, "__file__", str(self.root / "tools" / Path(module.__file__).name))
            patcher.start()
            self.addCleanup(patcher.stop)
        # A new game has its map from the start (tools/new_game.py), and the file that keeps Godot out of experiments/.
        studio_map = map_schema.read_map(REPO / "catalog")[0]
        if studio_map:
            map_schema.write_game_map(self.game, map_schema.new_game_map(studio_map))
        (self.game / "experiments").mkdir(exist_ok=True)
        (self.game / "experiments" / ".gdignore").touch()

        def git(*words):
            done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t"] + list(words), cwd=str(self.root),
                                  capture_output=True, encoding="utf-8", errors="replace")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            return done.stdout

        def said(line, *more):
            tool, rest = re.fullmatch(r"python tools/(experiment|ticket|checks)\.py (.*)", line).groups()
            out = io.StringIO()
            with contextlib.chdir(self.root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                {"experiment": experiment, "ticket": ticket, "checks": checks}[tool].main(shlex.split(rest) + list(more))
            return out.getvalue().replace(str(self.root.resolve()), "/...").replace("\\", "/")

        def on_any_day(words):
            return re.sub(r"(?<=\()\d+(?= Sim files\))|(?<=\ball )\d+(?= tests passed)", "N", words)

        def shown(*lines, whole=True):
            """These commands stand in one block of the example, and what they print in the next. Returns what they print."""
            typed.extend(lines)
            printed = "".join(map(said, lines))
            self.assertIn(on_any_day("```\n%s\n```\n\n```\n%s%s" % ("\n".join(lines), printed, "```\n" if whole else "")), on_any_day(text))
            return printed

        def tool(*lines):
            return shown(*["python tools/experiment.py " + line.replace("GAME", "--project-dir games/pong-exp") for line in lines])

        def saved(what, *files):
            """The next two commands commit exactly this, and nothing of the experiment is left uncommitted."""
            lines = ["git add %s log/events.jsonl" % " ".join("games/pong-exp/" + name for name in files),
                     'git commit -m "pong-exp: %s"' % what]
            self.assertIn("```\n%s\n```\n" % "\n".join(lines), text.replace("feel-test: ", "pong-exp: "))
            for line in lines:
                git(*shlex.split(line)[1:])
            self.assertEqual(git("status", "--short", "--", "games/pong-exp/experiments", "games/pong-exp/tickets", "log"), "")
            self.assertEqual(sorted(git("show", "--name-only", "--format=").split()),
                             sorted(["games/pong-exp/" + name for name in files] + ["log/events.jsonl"]))

        git("init", "-q")
        git("add", "games")
        git("commit", "-q", "-m", "a new game")
        tool("list GAME", "new GAME --ask ' rallies end too fast'")
        draft, tuning = [json.loads(block) for block in re.findall(r"(?s)```json\n(\{.*?)```", text)]
        self.assertEqual(self.record(), dict(draft, fixed={"seeds": list(range(1, 21)), "ticks": draft["fixed"]["ticks"]}))
        plan = json.loads("{%s}" % re.search(r'(?s)```json\n("variants".*?)```', text).group(1))
        self.fill("E-0001", **plan)
        tool("check GAME E-0001")
        self.fill("E-0001", variants=[v for v in plan["variants"] if v["id"] != "b"])  # "drop b"
        tool("check GAME E-0001")
        tool("approve GAME E-0001")
        saved("E-0001 approved", "experiments/E-0001.json")
        table = "".join(tool("run GAME E-0001").splitlines(keepends=True)[:-1])
        self.assertEqual(text.count("```\n" + table), 2)  # what the tool printed, and what the person is shown
        rows = {row["variant"]: row["measures"] for row in self.record()["results"]["rows"]}
        for variant, start in (("current", "- **Now:** "), ("a", "- **a** ("), ("c", "- **c** ("), ("d", "- **d** (")):
            (line,) = [line for line in text.splitlines() if line.startswith(start)]
            hits, points = rows[variant]["hits_per_point"], rows[variant]["points"]
            self.assertRegex(line, r": about %.0f hits|:\*\* about %.0f hits" % (hits, hits))
            self.assertIn("and about %.0f points" % points, line)
            if variant != "current":
                self.assertIn("%.1f times as many as now" % (hits / rows["current"]["hits_per_point"]), line)
        skill = told()  # its own small table is of the same runs: b there is c here
        for variant, row, values in (("current", "current", (60, 1200)), ("a", "a", (30, 1200)), ("b", "c", (60, 1600))):
            self.assertRegex(skill, r"(?m)^%s +%d +%d +%.2f$" % ((variant,) + values + (rows[row]["hits_per_point"],)))
        self.assertIn("rally has %.1f times as many hits as now" % (rows["a"]["hits_per_point"] / rows["current"]["hits_per_point"]), skill)
        tool("shortlist GAME E-0001 a d")
        tool("play-file GAME E-0001 a")
        reason = "a keeps the serve lively and the rally still gets going; d felt sleepy at the start"
        tool("decide GAME E-0001 a --reason ' %s'" % reason)
        saved("E-0001 decided, a", "experiments/E-0001.json", "tickets/T-0001.md")
        exp, flat = self.record(), " ".join(text.split())
        for field in ("status", "shortlist", "decision", "ticket", "applied"):
            self.assertIn('`"%s": %s`' % (field, json.dumps(exp[field])), flat)
        written = (self.game / "tickets" / "T-0001.md").read_text(encoding="utf-8").splitlines()
        for line in re.search(r"(?s)```markdown\n(.*?)```", text).group(1).splitlines():
            self.assertIn(line, written)
        tool("apply GAME E-0001")
        commands = ["python tools/ticket.py move --project-dir games/pong-exp T-0001 building",
                    "python tools/experiment.py apply --project-dir games/pong-exp E-0001", "python tools/checks.py games/pong-exp"]
        shown(*commands)
        self.assertEqual(json.loads(self.tuning.read_text(encoding="utf-8")), tuning)
        self.assertEqual(typed, [line for line in text.splitlines() if line.startswith("python tools/")])  # every one of them

    def test_approve_refuses_a_value_the_game_cannot_run_with(self):
        self.assertEqual(self.cli("new", "--ask", "can the paddles stand still"), "E-0001\n")
        self.fill("E-0001", fixed={"seeds": [1, 2], "ticks": 600}, measures=[dict(m) for m in MEASURES],
                  variants=[dict(VARIANTS[0]), {"id": "b", "values": {"paddle_speed": 0}, "tests": "Paddles that cannot move"}])
        self.assertEqual(self.cli("check", "E-0001"), "E-0001: ready to approve\n")  # the record itself is in order
        before = (self.game / "experiments" / "E-0001.json").read_bytes()
        rc, out, err = self.run_cli("approve", "E-0001")
        self.assertEqual((rc, out), (1, ""))
        self.assertRegex(err, r"\APROBLEM E-0001: variant b: tuning: paddle_speed must be from 1 to [0-9]+\n\Z")
        self.assertEqual((self.game / "experiments" / "E-0001.json").read_bytes(), before)
        self.assertEqual([e for e in self.log() if e["type"] == "experiment.approved"], [])

    def test_an_experiment_opened_before_another_was_applied_cannot_undo_it(self):
        cli = self.cli
        for eid in ("E-0001", "E-0002", "E-0003"):  # all three opened from the game's untouched values
            self.assertEqual(cli("new", "--ask", "rallies end too fast"), eid + "\n")
            self.fill(eid, variants=[dict(v) for v in VARIANTS], fixed={"seeds": [1, 2], "ticks": 600},
                      measures=[dict(m) for m in MEASURES])
            cli("approve", eid)
        for eid, choice, tid in (("E-0002", "b", "T-0001"), ("E-0001", "a", "T-0002")):
            cli("run", eid)
            cli("shortlist", eid, "a", "b")
            self.assertEqual(cli("decide", eid, choice, "--reason", "it felt right"),
                             "%s: decided %s\n%s: created %s\n" % (eid, choice, eid, tid))
            self.to_building(tid)
        self.assertEqual(cli("apply", "E-0001"), "E-0001: applied a (T-0002)\n")
        winner = self.tuning.read_bytes()
        self.assertEqual(json.loads(winner), dict(DEFAULTS, ball_speed_per_hit=30))
        changed = ("the game's values changed after it was opened: ball_speed_per_hit is 30 now, was 60 when %s was "
                   "opened. ")
        # E-0002 was decided for paddle_speed 900 over the old values: applying it would put ball_speed_per_hit back
        rc, out, err = self.run_cli("apply", "E-0002")
        self.assertEqual((rc, out), (1, ""))
        self.assertEqual(err, BLOCKED_C27 + "E-0002 cannot be applied: " + changed % "E-0002" +
                         "Abandon it (%s) and open a new experiment from the current values.\n"
                         % self.typed('abandon E-0002 --reason "..."'))
        self.assertEqual(self.tuning.read_bytes(), winner)
        self.assertIsNone(self.record("E-0002")["applied"])
        # the way out the refusal names: E-0002 is abandoned, what was decided is kept, its ticket is parked
        decided = self.record("E-0002")
        self.assertEqual(cli("abandon", "E-0002", "--reason", "E-0001 changed the game"),
                         "E-0002: abandoned\nT-0001: building -> blocked (given up)\n")
        self.assertEqual(self.record("E-0002"), dict(
            decided, status="abandoned", abandon_reason="E-0001 changed the game", decision=None, ticket=None,
            abandoned_decision={"choice": "b", "reason": "it felt right", "ticket": "T-0001"}))
        text = (self.game / "tickets" / "T-0001.md").read_text(encoding="utf-8")
        self.assertEqual(ticket.split_front_matter(text)[0]["stage"], "blocked")
        self.assertEqual(self.tuning.read_bytes(), winner)
        self.assertEqual(checks.check_c27(checks.Runner(self.game)), (
            "pass", "3 experiments valid (1 abandoned, 1 approved, 1 decided); tuning matches E-0001"))
        self.assertEqual(cli("check"), "experiments ok\n")
        rc, out, err = self.run_cli("abandon", "E-0001", "--reason", "second thoughts")  # applied: it stands
        self.assertEqual((rc, out, err), (1, "", BLOCKED_C27 + "E-0001 cannot be abandoned: it was applied (T-0002), "
                                                              "and what is in the game stands\n"))
        with contextlib.redirect_stdout(io.StringIO()):  # E-0001's own ticket may be done: it was applied
            self.assertEqual(ticket.move_ticket(self.game, "T-0002", "done"), 0)
        self.assertEqual(checks.check_c27(checks.Runner(self.game))[0], "pass")
        # E-0003 was approved and never run: its table would compare against values the game no longer has
        rc, out, err = self.run_cli("run", "E-0003")
        self.assertEqual((rc, out), (1, ""))
        self.assertEqual(err, BLOCKED_C27 + "E-0003 cannot be run: " + changed % "E-0003" +
                         "Abandon it and open a new experiment from the current values.\n")
        self.assertEqual(self.record("E-0003")["status"], "approved")
        self.assertEqual(cli("abandon", "E-0003", "--reason", "E-0001 changed the game"), "E-0003: abandoned\n")
        self.assertEqual(cli("new", "--ask", "and now?"), "E-0004\n")
        self.assertEqual(self.record("E-0004")["baseline"], dict(DEFAULTS, ball_speed_per_hit=30))
        # the question E-0002 asked is asked again from the values the game has now, and its winner goes in
        self.fill("E-0004", variants=[dict(VARIANTS[1])], fixed={"seeds": [1, 2], "ticks": 600},
                  measures=[dict(m) for m in MEASURES])
        for argv in (["approve", "E-0004"], ["run", "E-0004"], ["shortlist", "E-0004", "b"]):
            cli(*argv)
        self.assertEqual(cli("decide", "E-0004", "b", "--reason", "still right"),
                         "E-0004: decided b\nE-0004: created T-0003\n")
        self.to_building("T-0003")
        self.assertEqual(cli("apply", "E-0004"), "E-0004: applied b (T-0003)\n")
        self.assertEqual(json.loads(self.tuning.read_text(encoding="utf-8")),
                         dict(DEFAULTS, ball_speed_per_hit=30, paddle_speed=900))
        runner = checks.Runner(self.game)
        self.assertEqual(checks.check_c27(runner), (
            "pass", "4 experiments valid (2 abandoned, 2 decided); tuning matches E-0004"))
        self.assertEqual(checks.check_c9(runner)[0], "pass")


if __name__ == "__main__":
    unittest.main()
