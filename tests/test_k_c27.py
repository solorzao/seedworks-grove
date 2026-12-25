"""Tests for check C27 (experiment contract): experiment_schema.contract_problems and
check_c27 in tools/checks.py, and for the smoke run of C8 using the game's own tuning file.

Controls: C27, C8. Nothing here needs Godot. Only RealRunTests needs dotnet.
Every test works on a temp game directory and a temp STUDIO_ROOT / STUDIO_EVENTS, so
neither the template nor the real event log is touched.
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "tools" / "checks.py"
TEMPLATE = ROOT / "templates" / "godot-game"

sys.path.insert(0, str(ROOT / "tools"))
import checks  # noqa: E402
import experiment_schema as es  # noqa: E402

LIMITS = {"variants": 6, "shortlist": 3}
BASELINE = {"ai_dead_zone": 1500, "ball_max_speed": 2200, "ball_speed_per_hit": 60,
            "ball_start_speed": 1000, "paddle_speed": 1200}
MEASURES = {"hits_per_point": 4.25, "score_gap": 2}
WINNER = dict(BASELINE, ball_speed_per_hit=30)  # variant a's full values
NOT_WRITTEN = ("tuning.json was not written by an experiment; note its values and delete the file: the game is then on "
               "its defaults, and /experiment can try those values as a version")
TAPE_TOO = ("; tests/tapes/sample.json was recorded with changed values too: restore it and tests/expected.json from "
            "version control")  # added when the tape carries values as well: without the file it is C27's next message
MALFORMED = "; restore Assets/tuning.json from version control, or delete it when no experiment was applied"
RESTORE = "; only `experiment.py apply` writes this file, so restore it from version control"
PLAN_CHANGED = "the plan was changed after it was approved"
NOT_THIS_PLANS = "the results table no longer matches the approved plan"
BY_HAND = "the results table was edited by hand"
IDS = tuple(checks.NAMES)  # every control, in the order in which they run
# C25, C27 and C28 run by default once everything they judge is in the studio. The tests of a run without arguments wait
# for those files, and never for checks.DEFAULT: that is what they hold, so the ids stand here in full.
BY_DEFAULT = ("C7", "C8", "C9", "C25", "C27", "C28")
AWAITED = [rel for rel in ("catalog/game-map.json", "tools/request.py") if not (ROOT / rel).is_file()]
once_all_is_here = unittest.skipIf(AWAITED, "not here yet: " + ", ".join(AWAITED))
LINE_A = "ball_speed_per_hit is 30 (was 60)"   # what `decide` writes into the ticket for variant a
LINE_B = "paddle_speed is 900 (was 1200)"      # and for variant b
LINE_PASS = "python tools/checks.py ends in RESULT: PASS"
LINES = (LINE_A, LINE_B, LINE_PASS)
SAMPLE = "tests/tapes/sample.json"
NOT_RECORDED = ("tests/tapes/sample.json was not recorded with the game's values; record it again in the game's folder "
                "with `dotnet run --project SimTests -- --record-sample=tests/tapes/sample.json "
                "--tuning=Assets/tuning.json` and update tests/expected.json, or restore both from "
                "version control")
NOT_RECORDED_DEFAULTS = ("tests/tapes/sample.json was not recorded with the game's values; record it again in the game's "
                         "folder with `dotnet run --project SimTests -- --record-sample=tests/tapes/sample.json` (without "
                         "--tuning: the game is on its default values) and update tests/expected.json, or restore "
                         "both from version control")
STAGES = "backlog, ready, building, review, qa, done, blocked"


def draft(eid="E-0001", **over):
    exp = {
        "id": eid, "status": "draft", "question": "rallies end too fast", "request_ref": None,
        "baseline": dict(BASELINE), "counters": ["points", "score1", "score2", "total_hits"],
        "variants": [
            {"id": "a", "values": {"ball_speed_per_hit": 30}, "tests": "Slower build-up: do rallies last longer?"},
            {"id": "b", "values": {"paddle_speed": 900}, "tests": "Slower paddles: are points shorter?"},
        ],
        "fixed": {"seeds": [1, 2, 3], "ticks": 3600},
        "measures": [{"name": "hits_per_point", "kind": "ratio", "of": ["total_hits", "points"]},
                     {"name": "score_gap", "kind": "gap", "of": ["score1", "score2"]}],
        "results": None, "shortlist": [], "decision": None, "ticket": None, "applied": None,
    }
    exp.update(over)
    return exp


def digest(value):
    """What the tool pins: sha256 of the value as JSON with sorted keys and no spaces."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def pin(exp):
    """Pin the record as `approve` and `run` do: the plan's digest, and with a table the table's too."""
    exp["approved_plan"] = digest({key: exp[key] for key in ("baseline", "variants", "fixed", "measures")})
    if isinstance(exp.get("results"), dict):
        exp["results"] = dict(exp["results"], plan=exp["approved_plan"], digest=digest(exp["results"]["rows"]))
    return exp


def approved(eid="E-0001", **over):
    return pin(draft(eid, **dict({"status": "approved"}, **over)))


def ran(eid="E-0001", **over):
    """A record that ran, pinned as the tool pins it. The table is the plan's own unless `results` is given."""
    exp = draft(eid, **dict({"status": "ran", "shortlist": ["a", "b"]}, **over))
    if "results" not in over:
        exp["results"] = {"rows": [
            {"variant": v, "values": dict(exp["baseline"], **changed), "measures": dict(MEASURES)}
            for v, changed in [("current", {})] + [(v["id"], v["values"]) for v in exp["variants"]]]}
    return pin(exp)


def decided(eid="E-0001", ticket="T-0003", choice="a", **over):
    return ran(eid, **dict({"status": "decided", "decision": {"choice": choice, "reason": "Rallies felt right."},
                            "ticket": ticket}, **over))


def decided_none(eid="E-0001"):
    return decided(eid, ticket=None, choice="none")


def applied(eid="E-0001", ticket="T-0003", choice="a", seq=1, **over):
    exp = decided(eid, ticket, choice, **over)
    values = dict(exp["baseline"], **{v["id"]: v["values"] for v in exp["variants"]}[choice])
    exp["applied"] = {"ticket": ticket, "values": values, "seq": seq}
    return exp


class GameCase(unittest.TestCase):
    """A bare temp game directory with helpers to write experiments, tickets and the tuning file."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()  # TEMP can hold a short name on Windows: RUNNER~1
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game = self.tmp / "game"
        (self.game / "experiments").mkdir(parents=True)
        (self.game / "tickets").mkdir()
        self.tuning_path = self.game / "Assets" / "tuning.json"

    def put(self, exp, name=None):
        text = exp if isinstance(exp, str) else json.dumps(exp)
        (self.game / "experiments" / (name or exp["id"] + ".json")).write_text(text, encoding="utf-8")

    def ticket(self, tid, ref=None, stage="building", lines=LINES):
        """A ticket file. Its acceptance criteria are every line `decide` writes for variant a or b."""
        line = "" if ref is None else "experiment_ref: %s\n" % ref
        (self.game / "tickets" / (tid + ".md")).write_text(
            "---\nid: %s\ntitle: t\nstage: %s\nspec_ref: \nrequest_ref: \n%skind: tuning\n---\n\n# %s\n\n"
            "## Acceptance criteria\n%s\n## Out of scope\n- the rest\n"
            % (tid, stage, line, tid, "".join("- [ ] %s\n" % text for text in lines)), encoding="utf-8")

    def sample(self, tape):
        path = self.game / SAMPLE
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(tape if isinstance(tape, str) else json.dumps(tape), encoding="utf-8")

    def request(self, rid, text="{}"):
        (self.game / "requests").mkdir(exist_ok=True)
        (self.game / "requests" / (rid + ".json")).write_text(text, encoding="utf-8")

    def tuning(self, values):
        self.tuning_path.parent.mkdir(parents=True, exist_ok=True)
        self.tuning_path.write_text(values if isinstance(values, str) else json.dumps(values), encoding="utf-8")

    def applied_game(self):
        """One applied experiment with its ticket and the tuning file it wrote: everything agrees."""
        self.put(applied())
        self.ticket("T-0003", "E-0001")
        self.tuning(WINNER)

    def result(self, limits=LIMITS):
        return es.contract_problems(self.game, limits)

    def problems(self, limits=LIMITS):
        return self.result(limits)[0]

    def detail(self):
        problems, detail = self.result()
        self.assertEqual(problems, [])
        return detail

    def typed(self, words, tool="experiment.py"):
        """The command that a message names: one that can be typed as it stands. What that is, CommandTests holds."""
        return "`%s`" % es.command(self.game, words, tool)

    def not_its_ticket(self, tid):
        return "correct the experiment_ref line in tickets/%s.md or delete that file" % tid


class CommandTests(GameCase):
    """A command inside a message works as it is printed: the studio's folder is where it is typed, the game is named."""

    def command_from(self, folder, game, words="apply E-0001", tool="experiment.py"):
        """The command as a studio in self.tmp names it to somebody who works in `folder`."""
        here = os.getcwd()
        os.chdir(folder)
        try:
            with mock.patch.object(es, "__file__", str(self.tmp / "tools" / "experiment_schema.py")):
                return es.command(game, words, tool)
        finally:
            os.chdir(here)

    def test_a_game_inside_the_studio_is_named_the_short_way(self):
        game = self.tmp / "games" / "ping"
        game.mkdir(parents=True)
        for given in (game, str(game), "games/ping", self.tmp / "games" / "x" / ".." / "ping"):
            self.assertEqual(self.command_from(self.tmp, given),
                             "python tools/experiment.py apply --project-dir games/ping E-0001", given)
        self.assertEqual(self.command_from(self.tmp, game, "move T-0003 building", "ticket.py"),
                         "python tools/ticket.py move --project-dir games/ping T-0003 building")
        self.assertEqual(self.command_from(self.tmp, game, 'abandon E-0001 --reason "..."'),
                         'python tools/experiment.py abandon --project-dir games/ping E-0001 --reason "..."')

    def test_a_folder_with_a_blank_stands_in_quotes(self):
        game = self.tmp / "my games" / "ping"
        game.mkdir(parents=True)
        self.assertEqual(self.command_from(self.tmp, game),
                         'python tools/experiment.py apply --project-dir "my games/ping" E-0001')

    def test_from_another_folder_both_are_named_whole(self):
        """The game's own folder, say: the tool is not in there, and a command that begins with tools/ would find nothing."""
        self.assertEqual(self.command_from(self.game, self.game), "python %s apply --project-dir . E-0001"
                         % (self.tmp / "tools" / "experiment.py").as_posix())
        self.assertEqual(self.command_from(self.game / "tickets", self.game), "python %s apply --project-dir %s E-0001"
                         % ((self.tmp / "tools" / "experiment.py").as_posix(), self.game.as_posix()))

    def test_every_command_in_a_message_can_be_split_as_a_shell_splits_it(self):
        """Taken from the messages themselves, and given to the tools' own parsers: each names a game and an id."""
        import shlex
        game = self.game
        self.game = self.tmp / "a game"
        game.rename(self.game)
        self.tuning_path = self.game / "Assets" / "tuning.json"
        self.put(decided())
        said = self.problems()  # its ticket is not there
        self.ticket("T-0003", "E-0001", stage="done")
        said += self.problems()
        self.ticket("T-0003", "E-0001")
        self.tuning(WINNER)
        said += self.problems()  # cut off
        found = [c for text in said for c in text.split("`")[1::2]]
        split = [shlex.split(c) for c in found]
        self.assertEqual([[c[0], Path(c[1]).name, c[2], c[3], Path(c[4]).resolve(), c[5:]] for c in split], [
            ["python", "experiment.py", "apply", "--project-dir", self.game.resolve(), ["E-0001"]],
            ["python", "ticket.py", "move", "--project-dir", self.game.resolve(), ["T-0003", "building"]],
            ["python", "experiment.py", "apply", "--project-dir", self.game.resolve(), ["E-0001"]],
            ["python", "experiment.py", "apply", "--project-dir", self.game.resolve(), ["E-0001"]]])
        for c in split:
            self.assertEqual(Path(c[1]).resolve(), ROOT / "tools" / Path(c[1]).name)


class PassTests(GameCase):
    def test_no_experiments_folder_at_all(self):
        shutil.rmtree(self.game / "experiments")
        shutil.rmtree(self.game / "tickets")
        self.assertEqual(self.result(), ([], "no experiments; default values"))

    def test_no_experiments(self):
        self.assertEqual(self.result(), ([], "no experiments; default values"))

    def test_game_dir_may_be_a_string_and_limits_may_be_left_out(self):
        self.put(draft())
        self.assertEqual(es.contract_problems(str(self.game)), ([], "1 experiment valid (1 draft); default values"))

    def test_decided_and_applied_with_a_draft(self):
        self.applied_game()
        self.put(draft("E-0002"))
        self.assertEqual(self.result(), ([], "2 experiments valid (1 decided, 1 draft); tuning matches E-0001"))

    def test_every_status_is_counted(self):
        self.put(draft("E-0001"))
        self.put(approved("E-0002"))
        self.put(ran("E-0003"))
        self.put(decided_none("E-0004"))
        self.put(draft("E-0005", status="abandoned"))
        self.put(draft("E-0006"))
        self.assertEqual(self.detail(), "6 experiments valid (1 abandoned, 1 approved, 1 decided, 2 draft, 1 ran); "
                                        "default values")

    def test_decided_but_not_yet_applied_runs_on_the_defaults(self):
        self.put(decided())
        self.ticket("T-0003", "E-0001")
        self.assertEqual(self.detail(), "1 experiment valid (1 decided); default values")

    def test_tickets_that_name_no_experiment_are_not_looked_at(self):
        self.ticket("T-0001")
        self.ticket("T-0002", "")
        (self.game / "tickets" / "T-0009.md").write_text("no front matter\nexperiment_ref: E-0042\n", encoding="utf-8")
        self.assertEqual(self.problems(), [])

    def test_other_files_in_experiments_are_not_records(self):
        self.put("notes", "README.md")
        self.put("{}", "plan.json")
        self.assertEqual(self.result(), ([], "no experiments; default values"))

    def test_a_tuning_file_with_a_byte_order_mark_and_other_layout_still_matches(self):
        self.applied_game()
        self.tuning("\ufeff" + json.dumps(dict(reversed(list(WINNER.items()))), indent=4))
        self.assertEqual(self.detail(), "1 experiment valid (1 decided); tuning matches E-0001")


class RecordTests(GameCase):
    def test_a_record_that_fails_validate(self):
        self.put(draft(question=""))
        self.put(draft("E-0002", fixed={"seeds": [1], "ticks": 1}))
        self.assertEqual(self.result(), (["E-0001: 'question' must be a non-empty single line",
                                          "E-0002: 'fixed.ticks' must be a whole number from 60 to 216000"], ""))

    def test_records_are_held_to_the_limits_given(self):
        self.put(draft())
        self.assertEqual(self.problems({"variants": 1, "shortlist": 3}),
                         ["E-0001: 1 variants at most; this has 2 (the limit is budgets.experiment_variants in "
                          "studio.json)"])
        self.assertEqual(self.problems({"variants": 2, "shortlist": 3}), [])
        self.assertEqual(self.problems(None), [])

    def test_a_record_that_is_not_json(self):
        self.put("{nope", "E-0001.json")
        problems = self.problems()
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("E-0001: not valid JSON: "), problems)

    def test_a_record_that_is_not_an_object(self):
        self.put("[]", "E-0001.json")
        self.assertEqual(self.problems(), ["E-0001: experiment must be a JSON object"])

    def test_a_record_that_cannot_be_read(self):
        (self.game / "experiments" / "E-0001.json").mkdir()
        problems = self.problems()
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("E-0001: cannot read: "), problems)

    def test_an_id_that_does_not_match_the_file_name(self):
        self.put(draft("E-0001"))
        self.put(draft("E-0001"), "E-0002.json")
        self.assertEqual(self.problems(), ["E-0002: 'id' must match the file name"])

    def test_an_id_that_is_no_id_at_all_gives_one_message(self):
        self.put(draft("nope"), "E-0001.json")
        self.assertEqual(self.problems(), ["E-0001: 'id' must look like E-0001"])

    def test_a_file_name_that_is_not_an_experiment_id_is_reported(self):
        self.put(draft())
        for name in ("E-1.json", "E-0001 copy.json", "E-00001.json", "E-.json", "E-abcd.json"):
            self.put(draft(), name)
            self.assertEqual(self.problems(), ["%s: file name must look like E-0001.json" % name], name)
            (self.game / "experiments" / name).unlink()
        self.assertEqual(self.problems(), [])

    def test_problems_come_in_file_name_order(self):
        self.put("[]", "E-0003.json")
        self.put(draft(), "E-0001 copy.json")
        self.put(draft(question=""))
        self.assertEqual(self.problems(), ["E-0001 copy.json: file name must look like E-0001.json",
                                          "E-0001: 'question' must be a non-empty single line",
                                          "E-0003: experiment must be a JSON object"])


class TicketLinkTests(GameCase):
    def test_a_decided_experiment_whose_ticket_does_not_exist(self):
        """Nothing but `apply` can give a pick a ticket again. When the pick is in the game its ticket is only history."""
        self.put(decided())
        self.assertEqual(self.problems(), ["E-0001: its ticket T-0003 does not exist; %s makes it again"
                                          % self.typed("apply E-0001")])
        self.put(applied())
        self.tuning(WINNER)
        self.assertEqual(self.problems(), ["E-0001: its ticket T-0003 does not exist; restore tickets/T-0003.md from "
                                          "version control"])

    def test_a_decided_experiment_whose_ticket_names_no_experiment(self):
        self.put(decided())
        for ref in (None, ""):
            self.ticket("T-0003", ref)
            self.assertEqual(self.problems(), ["E-0001: its ticket T-0003 has no experiment_ref; it must name E-0001"])

    def test_a_decided_experiment_whose_ticket_names_another_experiment(self):
        self.put(decided())
        self.put(decided("E-0002", ticket="T-0005"))
        self.ticket("T-0003", "E-0002")
        self.ticket("T-0005", "E-0002")
        self.assertEqual(self.problems(), ["E-0001: its ticket T-0003 has experiment_ref E-0002, not E-0001"])

    def test_the_last_experiment_ref_line_is_the_one_that_counts(self):
        # ticket.py and `experiment.py apply` read front matter the same way: a key written twice keeps its last value
        self.put(decided())
        (self.game / "tickets" / "T-0003.md").write_text(
            "---\nid: T-0003\nexperiment_ref: E-0001\nexperiment_ref: E-0002\n---\n", encoding="utf-8")
        self.assertEqual(self.problems(), ["E-0001: its ticket T-0003 has experiment_ref E-0002, not E-0001"])

    def test_an_experiment_decided_for_none_needs_no_ticket(self):
        self.put(decided_none())
        self.assertEqual(self.problems(), [])

    def test_an_experiment_that_is_not_decided_is_not_held_to_a_ticket(self):
        self.put(ran())
        self.assertEqual(self.problems(), [])

    def test_a_ticket_that_cannot_be_read(self):
        self.put(decided())
        (self.game / "tickets" / "T-0003.md").mkdir()
        problems = self.problems()
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("T-0003: cannot read: "), problems)

    def test_a_ticket_whose_experiment_ref_is_not_an_id(self):
        for ref in ("E-1", "R-0001", "E-0001, E-0002", "e-0001"):
            self.ticket("T-0001", ref)
            self.assertEqual(self.problems(), ["T-0001: experiment_ref '%s' must look like E-0001" % ref])

    def test_a_ticket_whose_experiment_does_not_exist(self):
        self.ticket("T-0001", "E-0042")
        self.assertEqual(self.problems(), ["T-0001: experiment_ref E-0042 does not exist; correct the experiment_ref "
                                          "line in tickets/T-0001.md or delete that file"])

    def test_a_ticket_whose_experiment_is_not_decided(self):
        """A `decide` that was killed leaves its ticket: the next one uses it, or takes it away (`decide none`)."""
        self.ticket("T-0001", "E-0001")
        for exp, status, first in ((draft(), "draft", ""), (approved(), "approved", ""), (ran(), "ran", "decide it, or ")):
            self.put(exp)
            self.assertEqual(self.problems(), ["T-0001: experiment_ref E-0001, but E-0001 is not decided (its status "
                                              "is %s); %s%s" % (status, first, self.not_its_ticket("T-0001"))])

    def test_a_ticket_that_names_an_experiment_with_another_ticket(self):
        self.put(decided())
        self.ticket("T-0003", "E-0001")
        self.ticket("T-0004", "E-0001")
        self.assertEqual(self.problems(), ["T-0004: experiment_ref E-0001, but E-0001's ticket is T-0003; "
                                          + self.not_its_ticket("T-0004")])

    def test_a_ticket_that_names_an_experiment_decided_for_none(self):
        self.put(decided_none())
        self.ticket("T-0004", "E-0001")
        self.assertEqual(self.problems(), ["T-0004: experiment_ref E-0001, but E-0001 was decided for none and has "
                                          "no ticket; " + self.not_its_ticket("T-0004")])

    def test_a_broken_record_is_reported_once_and_its_links_are_not_judged(self):
        self.put(decided(question=""))
        self.ticket("T-0004", "E-0001")
        self.assertEqual(self.problems(), ["E-0001: 'question' must be a non-empty single line"])
        self.put("{nope", "E-0001.json")
        self.assertEqual(len(self.problems()), 1)

    def test_only_files_named_as_ticket_ids_are_tickets(self):
        self.put(decided())
        self.ticket("T-0003", "E-0001")
        self.ticket("T-0003 copy", "E-0042")
        self.ticket("T-3", "E-0042")
        self.assertEqual(self.problems(), [])


class DoneTicketTests(GameCase):
    """A ticket that is done says the winner is in the game: its experiment must have been applied."""

    def never(self, tid="T-0003", eid="E-0001"):
        return ("%s: is done, but %s was never applied; move %s back to building (%s) and run %s, or abandon %s if its "
                "values are out of date" % (tid, eid, tid, GameCase.typed(self, "move %s building" % tid, "ticket.py"),
                                            GameCase.typed(self, "apply %s" % eid), eid))

    def test_a_done_ticket_whose_experiment_was_never_applied(self):
        self.put(decided())
        self.ticket("T-0003", "E-0001", stage="done")
        self.assertEqual(self.problems(), [self.never()])

    def test_every_other_stage_may_wait_for_the_apply(self):
        self.put(decided())
        for stage in ("backlog", "ready", "building", "review", "qa", "blocked"):
            self.ticket("T-0003", "E-0001", stage=stage)
            self.assertEqual(self.problems(), [], stage)

    def test_a_done_ticket_whose_experiment_was_applied_passes(self):
        self.applied_game()
        self.ticket("T-0003", "E-0001", stage="done")
        self.assertEqual(self.result(), ([], "1 experiment valid (1 decided); tuning matches E-0001"))

    def test_the_stage_is_read_as_the_ticket_tool_reads_it(self):
        self.put(decided())
        path = self.game / "tickets" / "T-0003.md"
        self.ticket("T-0003", "E-0001")
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("stage: building\n", "stage: building\nstage:   done  \n"), encoding="utf-8")
        self.assertEqual(self.problems(), [self.never()])  # written twice: the last one counts
        path.write_text(text.replace("stage: building\n", "stage: done\nstage: qa\n"), encoding="utf-8")
        self.assertEqual(self.problems(), [])
        path.write_text(text.replace("stage: building\n", ""), encoding="utf-8")  # no stage line is backlog
        self.assertEqual(self.problems(), [])
        path.write_text(text + "\nstage: done\n", encoding="utf-8")  # a line of the body is not the stage
        self.assertEqual(self.problems(), [])

    def test_the_stage_is_compared_trimmed_and_whatever_its_case(self):
        self.put(decided())
        for stage in ("Done", "DONE", " done ", "dOnE\t"):
            self.ticket("T-0003", "E-0001", stage=stage)
            self.assertEqual(self.problems(), [self.never()], stage)
        for stage in ("Building", "QA", "Blocked "):
            self.ticket("T-0003", "E-0001", stage=stage)
            self.assertEqual(self.problems(), [], stage)

    def test_a_stage_the_ticket_tool_does_not_know(self):
        import ticket as ticket_tool
        self.assertEqual(", ".join(ticket_tool.STAGES), STAGES)
        self.assertEqual(tuple(es.STAGES), tuple(ticket_tool.STAGES))
        for exp in (decided(), applied()):
            self.put(exp)
            self.tuning(WINNER) if exp["applied"] else None
            for stage in ("done.", "closed", "finished", "do ne", "", "done, really"):
                self.ticket("T-0003", "E-0001", stage=stage)
                self.assertEqual(self.problems(), ["T-0003: stage '%s' is not one of: %s" % (stage.strip(), STAGES)], stage)
        self.ticket("T-0003", "E-0001")
        self.assertEqual(self.problems(), [])

    def test_a_copy_that_is_older_than_the_pick_is_sound(self):
        """While one ticket is built in its copy, a pick goes into the game. The builder's checks failed over that: of a
        copy's tickets request_schema.read_tickets gives the stage that they have in the game's own folder."""
        self.put(decided())
        self.ticket("T-0003", "E-0001", stage="building")
        read = es.request_schema.read_tickets
        with mock.patch.object(es.request_schema, "read_tickets", lambda folder: {
                tid: text.replace("stage: building", "stage: done") for tid, text in read(folder).items()}):
            self.assertEqual(self.problems(), [])
            self.ticket("T-0003", "E-0001", stage="Done ")  # it says so in the copy too: then the record has to know it
            self.assertEqual(self.problems(), [self.never()])
        self.assertEqual(self.problems(), [self.never()])

    def test_the_same_with_the_folders_of_a_real_copy(self):
        own, copy = self.tmp / "games" / "pong", self.tmp / "games" / ".worktrees" / "pong-T-0009" / "games" / "pong"
        for folder, exp, stage in ((own, applied(), "done"), (copy, decided(), "building")):
            self.game = folder
            (folder / "experiments").mkdir(parents=True)
            (folder / "tickets").mkdir()
            (folder / "game.json").write_text('{"slug": "pong"}', encoding="utf-8")
            self.put(exp)
            self.ticket("T-0003", "E-0001", stage=stage)
        self.tuning_path = own / "Assets" / "tuning.json"
        self.tuning(WINNER)
        with mock.patch.dict(os.environ, {"STUDIO_ROOT": str(self.tmp)}):
            self.assertEqual(es.contract_problems(own, LIMITS), ([], "1 experiment valid (1 decided); tuning matches E-0001"))
            self.assertEqual(es.contract_problems(copy, LIMITS), ([], "1 experiment valid (1 decided); default values"))

    def test_a_ticket_that_names_no_experiment_may_have_any_stage(self):
        self.put(decided())
        self.ticket("T-0003", "E-0001")
        self.ticket("T-0009", stage="closed")
        self.assertEqual(self.problems(), [])

    def test_each_done_ticket_is_named_for_its_own_experiment(self):
        self.put(decided())
        self.put(decided("E-0002", ticket="T-0005", choice="b"))
        self.ticket("T-0003", "E-0001", stage="done")
        self.ticket("T-0005", "E-0002", stage="done")
        self.assertEqual(self.problems(), [self.never(), self.never("T-0005", "E-0002")])

    def test_a_done_ticket_that_is_not_its_experiments_own_is_one_message(self):
        self.put(decided())
        self.ticket("T-0003", "E-0001")
        self.ticket("T-0004", "E-0001", stage="done")
        self.assertEqual(self.problems(), ["T-0004: experiment_ref E-0001, but E-0001's ticket is T-0003; "
                                          + self.not_its_ticket("T-0004")])

    def test_a_done_ticket_of_no_experiment_is_not_looked_at(self):
        self.ticket("T-0001", stage="done")
        self.assertEqual(self.problems(), [])

    def test_the_check_reports_it(self):
        self.put(decided())
        self.ticket("T-0003", "E-0001", stage="done")
        with mock.patch.dict(os.environ, {"STUDIO_ROOT": str(self.tmp)}):
            self.assertEqual(checks.check_c27(checks.Runner(self.game)), ("fail", self.never()))


class AbandonedTests(GameCase):
    """An abandoned record is history: C27 reads it and holds it to nothing else."""
    AFTER = {"status": "abandoned", "decision": None, "ticket": None, "abandon_reason": "its values are out of date",
             "abandoned_decision": {"choice": "a", "reason": "Rallies felt right.", "ticket": "T-0003"}}

    def moved(self, tid="T-0003", eid="E-0001"):
        return "%s: names %s, which was abandoned; move it to blocked" % (tid, eid)

    def test_a_faulty_plan_that_was_abandoned_passes(self):
        nothing = [{"id": "a", "values": {"paddle_speed": 1200}, "tests": "changes nothing"}]
        self.put(draft(variants=nothing))
        self.assertEqual(self.problems(), ["E-0001: variant a changes nothing"])
        self.assertEqual(es.record_problems(self.game, LIMITS), ["E-0001: variant a changes nothing"])
        self.put(draft(variants=nothing, status="abandoned", abandon_reason="needs code, not a number"))
        self.assertEqual(self.result(), ([], "1 experiment valid (1 abandoned); default values"))
        self.assertEqual(es.record_problems(self.game, LIMITS), [])
        self.put(draft(variants=[{"id": "a", "values": {"ball_spin": 5}, "tests": "spin"}], measures="x", fixed=None,
                       status="abandoned"))
        self.assertEqual(self.problems(), [])

    def test_it_is_not_held_to_its_request_or_its_pins(self):
        self.put(draft(status="abandoned", request_ref="R-0009"))
        gone = ran("E-0002", status="abandoned", request_ref="R-0009")
        gone["approved_plan"], gone["fixed"] = "0" * 64, {"seeds": [9], "ticks": 600}
        self.put(gone)
        self.assertEqual(self.result(), ([], "2 experiments valid (2 abandoned); default values"))
        self.put(draft("E-0003", request_ref="R-0009"))  # one that is not abandoned still is
        self.assertEqual(self.problems(), ["E-0003: request_ref R-0009 does not exist"])

    def test_what_is_needed_to_read_it_is_still_judged(self):
        self.put(draft(status="abandoned", question=""))
        self.put(draft("E-0009", status="abandoned"), "E-0002.json")
        self.put(decided("E-0003", status="abandoned"))
        self.assertEqual(self.problems(), ["E-0001: 'question' must be a non-empty single line",
                                          "E-0002: 'id' must match the file name",
                                          "E-0003: 'decision' must be null while the status is abandoned",
                                          "E-0003: 'ticket' must be null while the status is abandoned"])

    def test_the_ticket_of_an_abandoned_experiment_is_parked(self):
        self.put(decided(**self.AFTER))
        for stage in ("blocked", "backlog", "Blocked", " BACKLOG "):
            self.ticket("T-0003", "E-0001", stage=stage)
            self.assertEqual(self.result(), ([], "1 experiment valid (1 abandoned); default values"), stage)
        path = self.game / "tickets" / "T-0003.md"
        path.write_text(path.read_text(encoding="utf-8").replace("stage:  BACKLOG \n", ""), encoding="utf-8")
        self.assertEqual(self.problems(), [])  # no stage line is backlog
        for stage in ("ready", "building", "review", "qa", "done", "Done"):
            self.ticket("T-0003", "E-0001", stage=stage)
            self.assertEqual(self.problems(), [self.moved()], stage)
        self.ticket("T-0003", "E-0001", stage="parked")
        self.assertEqual(self.problems(), ["T-0003: stage 'parked' is not one of: " + STAGES])

    def test_any_ticket_that_names_it(self):
        self.put(draft(status="abandoned"))  # abandoned as a draft: it never had a ticket
        self.ticket("T-0001", "E-0001")
        self.ticket("T-0002", "E-0001", stage="blocked")
        self.assertEqual(self.problems(), [self.moved("T-0001")])

    def test_the_tuning_file_is_not_held_to_it(self):
        self.applied_game()
        self.put(decided("E-0002", **dict(self.AFTER, abandoned_decision={
            "choice": "b", "reason": "r", "ticket": "T-0004"})))
        self.ticket("T-0004", "E-0002", stage="blocked")
        self.assertEqual(self.result(), ([], "2 experiments valid (1 abandoned, 1 decided); tuning matches E-0001"))

    def test_a_broken_abandoned_record_stops_neither_new_nor_apply(self):
        self.put(draft(status="abandoned", question=""))
        self.put(draft("E-0002", question=""))
        self.put("{nope", "E-0003.json")
        self.put(draft("E-0004"), "E-4.json")
        every = es.record_problems(self.game, LIMITS)
        self.assertEqual(len(every), 4)
        self.assertEqual(es.open_problems(self.game, LIMITS), every[1:])
        self.assertEqual(es.open_problems(self.game), every[1:])


class TicketTextTests(GameCase):
    """The ticket of an experiment decided for a variant still says what that variant changes."""

    def other(self, variant="a", tid="T-0003", eid="E-0001"):
        return ("%s: its ticket %s does not describe variant %s; the decision or the ticket was changed after it "
                "was made: put that file back from version control" % (eid, tid, variant))

    def test_the_lines_decide_writes(self):
        exp = decided()
        self.assertEqual(es.criteria(exp, "a"), [LINE_A, LINE_PASS])
        self.assertEqual(es.criteria(exp, "b"), [LINE_B, LINE_PASS])
        both = draft(variants=[{"id": "c", "tests": "t", "values": {"paddle_speed": 1200, "ball_start_speed": 900,
                                                                    "ai_dead_zone": -5}}])
        self.assertEqual(es.criteria(both, "c"), ["ai_dead_zone is -5 (was 1500)", "ball_start_speed is 900 (was 1000)",
                                                  LINE_PASS])  # sorted by name; a value that stays is not a line

    def test_describes(self):
        exp = decided()
        text = "---\nid: T-0003\n---\n\n## Acceptance criteria\n%s\n## Out of scope\n%s"
        for body, want in (("- [ ] %s\n- [ ] %s\n" % (LINE_A, LINE_PASS), True),
                           ("- [x] %s\n* %s\n1. something added\n" % (LINE_A, LINE_PASS), True),
                           ("- [ ] %s\n" % LINE_A, False),
                           ("- [ ] %s\n- [ ] %s\n" % (LINE_B, LINE_PASS), False),
                           ("- [ ] ball_speed_per_hit is 31 (was 60)\n- [ ] %s\n" % LINE_PASS, False),
                           ("- [ ] %s and more\n- [ ] %s\n" % (LINE_A, LINE_PASS), False),
                           ("<!-- - [ ] %s -->\n- [ ] %s\n" % (LINE_A, LINE_PASS), False),
                           ("", False)):
            with self.subTest(body=body):
                self.assertIs(es.describes(text % (body, "- x\n"), exp, "a"), want)
        self.assertIs(es.describes(text % ("", "- [ ] %s\n- [ ] %s\n" % (LINE_A, LINE_PASS)), exp, "a"), False)
        self.assertIs(es.describes("no front matter, no sections", exp, "a"), False)

    def test_a_ticket_as_decide_writes_it_passes(self):
        self.put(decided())
        self.ticket("T-0003", "E-0001", lines=(LINE_A, LINE_PASS))
        self.assertEqual(self.problems(), [])

    def test_a_ticket_that_was_ticked_and_added_to_passes(self):
        self.put(decided())
        self.ticket("T-0003", "E-0001", lines=("something first", LINE_A, LINE_PASS, "and something after"))
        path = self.game / "tickets" / "T-0003.md"
        path.write_text(path.read_text(encoding="utf-8").replace("- [ ] " + LINE_A, "- [x] " + LINE_A), encoding="utf-8")
        self.assertEqual(self.problems(), [])

    def test_a_ticket_whose_lines_are_another_variants(self):
        self.put(decided())
        self.ticket("T-0003", "E-0001", lines=(LINE_B, LINE_PASS))
        self.assertEqual(self.problems(), [self.other()])

    def test_a_decision_changed_to_another_shortlisted_variant(self):
        exp = decided()
        exp["decision"]["choice"] = "b"  # no pin holds the decision; the ticket still says a
        self.put(exp)
        self.ticket("T-0003", "E-0001", lines=(LINE_A, LINE_PASS))
        self.assertEqual(self.problems(), [self.other("b")])

    def test_a_line_removed_or_reworded(self):
        self.put(decided())
        for lines in ((LINE_A,), (LINE_PASS,), (), ("ball_speed_per_hit is 45 (was 60)", LINE_PASS),
                      ("ball_speed_per_hit is 30", LINE_PASS), (LINE_A + ".", LINE_PASS)):
            self.ticket("T-0003", "E-0001", lines=lines)
            self.assertEqual(self.problems(), [self.other()], lines)

    def test_an_applied_experiment_is_held_to_it_too(self):
        self.applied_game()
        self.ticket("T-0003", "E-0001", stage="done", lines=(LINE_B, LINE_PASS))
        self.assertEqual(self.problems(), [self.other()])

    def test_one_fault_gives_one_message(self):
        self.put(decided())
        self.ticket("T-0003", "E-0002", lines=())  # names another experiment: that is the fault
        self.put(decided("E-0002", ticket="T-0005", choice="b"))
        self.ticket("T-0005", "E-0002")
        self.assertEqual(self.problems(), ["E-0001: its ticket T-0003 has experiment_ref E-0002, not E-0001"])
        (self.game / "tickets" / "T-0003.md").unlink()
        self.assertEqual(self.problems(), ["E-0001: its ticket T-0003 does not exist; %s makes it again"
                                          % self.typed("apply E-0001")])

    def test_decided_for_none_and_not_decided_have_no_ticket_to_hold(self):
        self.put(decided_none())
        self.put(ran("E-0002"))
        self.assertEqual(self.problems(), [])

    def test_a_done_ticket_that_describes_nothing_and_was_never_applied_is_two_faults(self):
        self.put(decided())
        self.ticket("T-0003", "E-0001", stage="done", lines=())
        self.assertEqual(self.problems(), [self.other(), DoneTicketTests.never(self)])


class SampleTapeTests(GameCase):
    """The sample tape is recorded by `apply` with the game's values: it carries the tuning file's values."""

    def test_no_tape_is_not_this_checks_business(self):
        self.assertEqual(self.problems(), [])
        self.applied_game()
        self.assertEqual(self.problems(), [])

    def test_a_tape_recorded_with_the_games_values_passes(self):
        self.applied_game()
        self.sample({"seed": 12345, "ticks": 600, "commands": [], "tuning": WINNER})
        self.assertEqual(self.result(), ([], "1 experiment valid (1 decided); tuning matches E-0001"))
        self.sample("\ufeff" + json.dumps({"tuning": dict(reversed(list(WINNER.items()))), "seed": 1}, indent=4))
        self.assertEqual(self.problems(), [])

    def test_a_tape_without_the_values_or_with_others(self):
        self.applied_game()
        for tape in ({"seed": 12345, "commands": []}, {"seed": 1, "tuning": {}}, {"seed": 1, "tuning": BASELINE},
                     {"seed": 1, "tuning": dict(WINNER, paddle_speed=1201)}, {"seed": 1, "tuning": dict(WINNER, extra=1)},
                     {"seed": 1, "tuning": {k: v for k, v in WINNER.items() if k != "paddle_speed"}},
                     {"seed": 1, "tuning": dict(WINNER, paddle_speed=1200.0)},
                     {"seed": 1, "tuning": dict(WINNER, paddle_speed="1200")}, {"seed": 1, "tuning": None},
                     {"seed": 1, "tuning": [WINNER]}, {"seed": 1, "Tuning": WINNER}, [], "{nope", "", "null"):
            with self.subTest(tape=tape):
                self.sample(tape)
                self.assertEqual(self.problems(), [NOT_RECORDED])

    def test_a_tape_that_cannot_be_read(self):
        self.applied_game()
        (self.game / SAMPLE).mkdir(parents=True)
        self.assertEqual(self.problems(), [NOT_RECORDED])

    def test_on_the_default_values_the_tape_carries_none(self):
        for tape in ({"seed": 12345, "commands": []}, {"seed": 1, "tuning": {}}):
            self.sample(tape)
            self.assertEqual(self.result(), ([], "no experiments; default values"))
        for tape in ({"seed": 1, "tuning": WINNER}, {"seed": 1, "tuning": {"paddle_speed": 900}},
                     {"seed": 1, "tuning": None}, {"seed": 1, "tuning": []}, {"seed": 1, "tuning": 0}):
            with self.subTest(tape=tape):
                self.sample(tape)
                self.assertEqual(self.problems(), [NOT_RECORDED_DEFAULTS])

    def test_on_the_default_values_a_tape_nobody_can_read_is_another_checks_business(self):
        for tape in ("{nope", "[]", "", "5"):
            self.sample(tape)
            self.assertEqual(self.problems(), [], tape)

    def test_decided_but_not_applied_is_still_the_default_values(self):
        self.put(decided())
        self.ticket("T-0003", "E-0001")
        self.sample({"seed": 1})
        self.assertEqual(self.problems(), [])
        self.sample({"seed": 1, "tuning": WINNER})
        self.assertEqual(self.problems(), [NOT_RECORDED_DEFAULTS])

    def test_a_tuning_file_that_is_itself_wrong_is_one_message(self):
        self.sample({"seed": 1})
        self.tuning(WINNER)  # no experiment wrote it
        self.assertEqual(self.problems(), [NOT_WRITTEN])
        self.tuning("[]")
        self.assertEqual(self.problems(), ["tuning.json: must be a JSON object of name to whole number" + MALFORMED])
        self.applied_game()
        self.tuning(BASELINE)
        self.assertEqual(len(self.problems()), 1)
        self.tuning_path.unlink()  # applied, and the file is gone
        self.assertEqual(len(self.problems()), 1)

    def test_the_tape_is_judged_while_a_record_is_broken(self):
        self.applied_game()
        self.put(draft("E-0002", question=""))
        self.sample({"seed": 1})
        self.assertEqual(self.problems(), ["E-0002: 'question' must be a non-empty single line", NOT_RECORDED])

    @unittest.skipUnless((TEMPLATE / "README.md").is_file(), "the template has no README.md")
    def test_the_games_readme_names_the_same_command(self):
        readme = (TEMPLATE / "README.md").read_text(encoding="utf-8")
        self.assertIn("`dotnet run --project SimTests -- --record-sample=tests/tapes/sample.json`", readme)
        self.assertIn("add `--tuning=Assets/tuning.json` to that command", readme)

    def test_the_message_names_a_command_the_game_has_and_both_remedies(self):
        program = (TEMPLATE / "SimTests" / "Program.cs").read_text(encoding="utf-8")
        for flag in ('"--record-sample"', '"--tuning"'):
            self.assertIn(flag, program)
        for message in (NOT_RECORDED, NOT_RECORDED_DEFAULTS):
            self.assertIn("`dotnet run --project SimTests -- --record-sample=%s" % SAMPLE, message)
            self.assertIn("update tests/expected.json, or restore both from version control", message)
            self.assertNotIn("`experiment.py apply` records it", message)
        self.assertIn(" --tuning=%s`" % es.TUNING_FILE, NOT_RECORDED)
        self.assertIn("sample.json` (without --tuning", NOT_RECORDED_DEFAULTS)

    def test_the_check_reports_it_without_dotnet(self):
        self.applied_game()
        self.sample({"seed": 1})
        runner = checks.Runner(self.game)
        runner.dotnet = None
        with mock.patch.dict(os.environ, {"STUDIO_ROOT": str(self.tmp)}), \
                mock.patch.object(subprocess, "run", side_effect=AssertionError("C27 starts nothing")):
            self.assertEqual(checks.check_c27(runner), ("fail", NOT_RECORDED))


class RequestRefTests(GameCase):
    """An experiment that says which request it answers names a request that is there."""

    def test_a_request_that_does_not_exist(self):
        self.put(draft("E-0003", request_ref="R-0009"))
        self.assertEqual(self.problems(), ["E-0003: request_ref R-0009 does not exist"])
        (self.game / "requests").mkdir()
        self.request("R-0001")
        self.assertEqual(self.problems(), ["E-0003: request_ref R-0009 does not exist"])

    def test_a_request_that_exists(self):
        self.put(draft("E-0003", request_ref="R-0009"))
        self.request("R-0009")
        self.assertEqual(self.result(), ([], "1 experiment valid (1 draft); default values"))

    def test_only_the_file_named_as_that_id_counts(self):
        self.put(draft("E-0003", request_ref="R-0009"))
        for name in ("R-0009 copy", "R-9", "r-0009.json", "R-0009.txt"):
            self.request(name)
        (self.game / "requests" / "R-0009.json").unlink(missing_ok=True)  # where names differ by case only
        (self.game / "requests" / "R-0009.json").mkdir()  # a folder is no request
        self.assertEqual(self.problems(), ["E-0003: request_ref R-0009 does not exist"])

    def test_every_status_is_held_to_it(self):
        self.put(approved("E-0001", request_ref="R-0002"))
        self.put(ran("E-0002", request_ref="R-0002"))
        self.put(decided_none("E-0003"))
        self.put(dict(decided_none("E-0004"), request_ref="R-0002"))
        self.assertEqual(self.problems(), ["%s: request_ref R-0002 does not exist" % eid
                                          for eid in ("E-0001", "E-0002", "E-0004")])
        self.request("R-0002")
        self.assertEqual(self.problems(), [])

    def test_no_request_ref_asks_for_nothing(self):
        self.put(draft())
        self.assertEqual(self.problems(), [])

    def test_a_request_ref_that_is_no_id_is_the_records_own_fault(self):
        self.put(draft(request_ref="../x"))
        self.assertEqual(self.problems(), ["E-0001: 'request_ref' must be null or a request id like R-0001"])

    def test_missing_request(self):
        self.assertIs(es.missing_request(self.game, "R-0001"), True)
        self.request("R-0001")
        self.assertIs(es.missing_request(self.game, "R-0001"), False)
        self.assertIs(es.missing_request(str(self.game), "R-0001"), False)
        for ref in ("R-1", "../requests/R-0001", None, 5, "R-0001.json", ""):
            self.assertIs(es.missing_request(self.game, ref), True, ref)


class TuningTests(GameCase):
    def test_tuning_that_is_not_json(self):
        self.applied_game()
        self.tuning("{nope")
        problems = self.problems()
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("tuning.json: not valid JSON: "), problems)
        self.assertTrue(problems[0].endswith(MALFORMED), problems)

    def test_tuning_that_cannot_be_read(self):
        self.tuning_path.mkdir(parents=True)
        problems = self.problems()
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("tuning.json: cannot read: "), problems)

    def test_tuning_that_is_not_an_object(self):
        self.applied_game()
        for text in ("[]", "3", "null", '"x"', "[{\"paddle_speed\": 1}]"):
            self.tuning(text)
            self.assertEqual(self.problems(), ["tuning.json: must be a JSON object of name to whole number" + MALFORMED],
                             text)

    def test_tuning_whose_values_are_not_whole_numbers(self):
        self.applied_game()
        for value in (30.0, "30", True, None, [30], {"x": 30}, 2 ** 31, -2 ** 31 - 1, 10 ** 400):
            self.tuning(dict(WINNER, ball_speed_per_hit=value))
            self.assertEqual(self.problems(), ["tuning.json: 'ball_speed_per_hit' must be a whole number from "
                                              "-2147483648 to 2147483647" + MALFORMED], repr(value)[:40])

    def test_tuning_with_a_name_that_is_no_name(self):
        self.applied_game()
        self.tuning(dict(WINNER, **{"Paddle Speed": 1}))
        self.assertEqual(self.problems(), ["tuning.json: name 'Paddle Speed' must be lowercase letters, digits and "
                                          "underscore" + MALFORMED])

    def test_a_malformed_tuning_file_is_reported_even_with_no_experiments(self):
        self.tuning("[]")
        self.assertEqual(self.problems(), ["tuning.json: must be a JSON object of name to whole number" + MALFORMED])

    def test_tuning_that_no_experiment_wrote(self):
        self.tuning(WINNER)
        self.assertEqual(self.problems(), [NOT_WRITTEN])
        self.put(draft())
        self.put(decided("E-0002", choice="b"))  # decided for other values, and not applied
        self.ticket("T-0003", "E-0002")
        self.assertEqual(self.problems(), [NOT_WRITTEN])
        self.put(decided_none("E-0003"))
        self.tuning(BASELINE)
        self.assertEqual(self.problems(), [NOT_WRITTEN])

    def test_the_advice_about_a_file_of_unknown_origin_ends_in_a_sound_game(self):
        """Before, it named /experiment, which refuses to begin on such a file: the two sent each other round."""
        self.tuning(WINNER)
        self.sample({"seed": 1})
        self.assertEqual(self.problems(), [NOT_WRITTEN])  # the tape is right for the defaults: it needs nothing
        self.tuning_path.unlink()
        self.assertEqual(self.problems(), [])
        self.tuning(WINNER)
        self.sample({"seed": 1, "tuning": WINNER})  # and here it was recorded with those values
        self.assertEqual(self.problems(), [NOT_WRITTEN + TAPE_TOO])
        self.tuning_path.unlink()
        self.assertEqual(self.problems(), [NOT_RECORDED_DEFAULTS])
        self.sample({"seed": 1})  # what "restore it" does
        self.assertEqual(self.problems(), [])

    def cut_off(self, eid):
        return ("tuning.json holds %s's pick, but %s is not noted as applied: its apply was cut off or is still at work; "
                "run %s again" % (eid, eid, self.typed("apply " + eid)))

    def test_the_pick_of_an_abandoned_experiment_is_said_to_be_that(self):
        """Given up by a tool that did not take the pick out again. "Not written by an experiment" was not true."""
        given_up = "tuning.json holds E-0001's pick, but E-0001 was abandoned; "
        self.put(decided(**AbandonedTests.AFTER))
        self.tuning(WINNER)
        self.assertEqual(self.problems(), [given_up + "delete the file to go back to the defaults"])
        self.sample({"seed": 1, "tuning": WINNER})
        self.assertEqual(self.problems(), [given_up + "delete the file to go back to the defaults" + TAPE_TOO])
        self.tuning(dict(WINNER, paddle_speed=1))  # other values are nobody's
        self.assertEqual(self.problems(), [NOT_WRITTEN + TAPE_TOO])
        self.sample({"seed": 1})
        for was in (None, "a", {}, {"choice": None}, {"choice": "z"}, {"choice": ["a"]}):  # no command reads these any more
            self.put(decided(**dict(AbandonedTests.AFTER, abandoned_decision=was)))
            self.tuning(WINNER)
            self.assertEqual(self.problems(), [NOT_WRITTEN], was)
        self.put(dict(decided(**AbandonedTests.AFTER), baseline="x", variants=5))
        self.assertEqual(self.problems(), [NOT_WRITTEN])
        # with an earlier pick in the game there is a file to go back to
        self.put(applied("E-0002", "T-0004", "b"))
        self.ticket("T-0004", "E-0002")
        self.put(decided(**AbandonedTests.AFTER))
        self.assertEqual(self.problems(), [given_up + "restore Assets/tuning.json, tests/tapes/sample.json and "
                                           "tests/expected.json from version control"])

    def test_a_pick_that_is_in_the_file_and_not_in_its_record(self):
        """`apply` writes the file first and the record last. "Delete the file" would be wrong advice in between."""
        self.put(draft())
        self.put(decided("E-0002"))
        self.ticket("T-0003", "E-0002")
        self.tuning(WINNER)
        self.assertEqual(self.problems(), [self.cut_off("E-0002")])
        self.assertEqual(es.tuning_problems(self.game, LIMITS), [self.cut_off("E-0002")])

    def test_a_later_pick_that_is_in_the_file_and_not_in_its_record(self):
        self.applied_game()
        after = {"baseline": dict(WINNER), "variants": [{"id": "b", "values": {"paddle_speed": 900}, "tests": "Slower paddles"}],
                 "shortlist": ["b"]}
        self.put(decided("E-0002", "T-0004", "b", **after))
        self.ticket("T-0004", "E-0002")
        self.assertEqual(self.detail(), "2 experiments valid (2 decided); tuning matches E-0001")
        self.tuning(dict(WINNER, paddle_speed=900))
        self.assertEqual(self.problems(), [self.cut_off("E-0002")])
        self.put(applied("E-0002", "T-0004", "b", seq=2, **after))
        self.assertEqual(self.detail(), "2 experiments valid (2 decided); tuning matches E-0002")

    def test_an_empty_tuning_file_was_not_written_by_an_experiment_either(self):
        self.tuning({})
        self.assertEqual(self.problems(), [NOT_WRITTEN])
        self.sample({"seed": 1})  # SimTests writes no "tuning" into a tape that was recorded with an empty file
        self.assertEqual(self.problems(), [NOT_WRITTEN])

    def test_tuning_that_differs_from_the_applied_values(self):
        self.applied_game()
        self.tuning(dict(WINNER, ball_speed_per_hit=45))
        self.assertEqual(self.problems(), ["tuning.json differs from E-0001's applied values (ball_speed_per_hit)"
                                          + RESTORE])

    def test_tuning_with_a_name_missing_or_added(self):
        self.applied_game()
        less = dict(WINNER)
        del less["ai_dead_zone"]
        self.tuning(dict(less, paddle_speed=1, zeta=3))
        self.assertEqual(self.problems(), ["tuning.json differs from E-0001's applied values (ai_dead_zone, "
                                          "paddle_speed, zeta)" + RESTORE])
        self.tuning({})
        self.assertEqual(self.problems(), ["tuning.json differs from E-0001's applied values (ai_dead_zone, "
                                          "ball_max_speed, ball_speed_per_hit, ball_start_speed, +1 more)" + RESTORE
                                          + self.gone("those numbers")])

    def gone(self, what):
        return ". When the game no longer has %s, run %s instead" % (what, self.typed("apply E-0001"))

    def test_a_name_that_is_only_missing_may_be_one_the_game_lost(self):
        """An `apply` that was killed while it left such a number out looks the same: the message names both ways."""
        self.applied_game()
        self.tuning({name: value for name, value in WINNER.items() if name != "ai_dead_zone"})
        self.assertEqual(self.problems(), ["tuning.json differs from E-0001's applied values (ai_dead_zone)" + RESTORE
                                          + self.gone("that number")])

    def test_values_that_the_game_lost_are_left_out_of_an_applied_pick(self):
        """What `experiment.py apply` writes when it is given once more: see ApplyAgainTests in test_k_experiment_tool.py."""
        less = {name: value for name, value in WINNER.items() if name != "ai_dead_zone"}
        exp = applied()
        exp["applied"] = dict(exp["applied"], values=less, dropped=["ai_dead_zone"])
        self.put(exp)
        self.ticket("T-0003", "E-0001", stage="done")
        self.tuning(less)
        self.sample({"seed": 1, "tuning": less})
        self.assertEqual(self.detail(), "1 experiment valid (1 decided); tuning matches E-0001")
        self.tuning(WINNER)  # as it was before: the game would refuse it
        self.assertEqual(self.problems(), ["tuning.json differs from E-0001's applied values (ai_dead_zone)" + RESTORE])
        exp["applied"]["dropped"] = []  # and nobody may take a value out without saying so
        self.put(exp)
        self.assertEqual(self.problems()[0], "E-0001: 'applied.values' must be variant a's full values")

    def second_applied(self, seq=2):
        """E-0002, opened from the values E-0001 left and applied after it: paddle_speed 900 over them."""
        self.put(applied("E-0002", "T-0004", "b", seq=seq, baseline=dict(WINNER),
                         variants=[{"id": "b", "values": {"paddle_speed": 900}, "tests": "Slower paddles"}],
                         shortlist=["b"]))
        self.ticket("T-0004", "E-0002")

    def test_two_applied_in_turn_pass_and_the_detail_names_the_last_one(self):
        self.applied_game()
        self.second_applied()
        self.tuning(dict(WINNER, paddle_speed=900))
        self.assertEqual(self.detail(), "2 experiments valid (2 decided); tuning matches E-0002")

    def test_tuning_put_back_to_an_earlier_experiments_values_fails(self):
        self.applied_game()
        self.second_applied()
        self.tuning(WINNER)  # exactly what E-0001 applied, and no longer what the game was left with
        self.assertEqual(self.problems(), ["tuning.json differs from E-0002's applied values (paddle_speed)" + RESTORE])

    def test_the_last_applied_is_the_highest_seq_not_the_highest_id(self):
        self.put(applied(seq=2))
        self.ticket("T-0003", "E-0001")
        self.put(applied("E-0002", "T-0004", "b", seq=1))
        self.ticket("T-0004", "E-0002")
        self.tuning(WINNER)
        self.assertEqual(self.detail(), "2 experiments valid (2 decided); tuning matches E-0001")
        self.tuning(dict(BASELINE, paddle_speed=900))
        self.assertEqual(self.problems(), ["tuning.json differs from E-0001's applied values (ball_speed_per_hit, "
                                          "paddle_speed)" + RESTORE])

    def test_two_experiments_applied_with_the_same_values_name_only_the_last(self):
        self.applied_game()
        self.put(applied("E-0002", "T-0004", seq=7))
        self.ticket("T-0004", "E-0002")
        self.assertEqual(self.detail(), "2 experiments valid (2 decided); tuning matches E-0002")

    def test_two_applied_with_the_same_seq_is_a_problem_naming_both(self):
        self.applied_game()
        self.second_applied(seq=1)
        same = ("E-0001, E-0002: 'applied.seq' is 1 for each; `experiment.py apply` gives every apply its own "
                "number, so restore these records from version control")
        for tuning in (WINNER, dict(WINNER, paddle_speed=900), BASELINE):
            self.tuning(tuning)
            self.assertEqual(self.problems(), [same])  # no telling which was last, so the file is not judged
        self.tuning_path.unlink()
        self.assertEqual(self.problems(), [same])
        self.put(applied("E-0003", "T-0005", seq=2))
        self.ticket("T-0005", "E-0003")
        self.put(applied("E-0004", "T-0006", seq=2))
        self.ticket("T-0006", "E-0004")
        self.assertEqual(self.problems(), [same, same.replace("E-0001, E-0002", "E-0003, E-0004").replace("is 1", "is 2")])

    def test_applied_but_the_tuning_file_is_missing(self):
        self.applied_game()
        self.tuning_path.unlink()
        self.assertEqual(self.problems(), ["tuning.json is missing, but E-0001 is applied; restore "
                                          "Assets/tuning.json from version control"])
        self.put(applied("E-0002", "T-0004", "b", seq=2))
        self.ticket("T-0004", "E-0002")
        self.assertEqual(self.problems(), ["tuning.json is missing, but E-0001, E-0002 are applied; restore "
                                          "Assets/tuning.json from version control"])

    def test_a_broken_record_is_one_message_and_tuning_is_not_judged_against_the_rest(self):
        # The broken record may be the one that was applied: saying "delete the file" would be wrong advice.
        self.applied_game()
        self.put("{nope", "E-0001.json")
        self.assertEqual(len(self.problems()), 1)
        self.put(draft(), "E-0001 copy.json")
        self.put(applied())
        self.tuning_path.unlink()
        self.assertEqual(self.problems(), ["E-0001 copy.json: file name must look like E-0001.json"])

    def test_tuning_problems_while_a_record_is_broken(self):
        """What `experiment.py new` asks: a broken record never hides that the game's values are not a baseline."""
        self.applied_game()
        self.put("{nope", "E-0002.json")
        (found,) = es.tuning_problems(self.game, LIMITS)
        self.assertTrue(found.startswith("tuning.json cannot be held to the experiment applied last while a record is "
                                         "broken (E-0002: not valid JSON: "), found)
        self.tuning_path.unlink()  # before: no problem at all, and `new` took the defaults for a baseline
        self.assertEqual(es.tuning_problems(self.game, LIMITS), [
            "tuning.json is missing, but E-0001 is applied; restore Assets/tuning.json from version "
            "control"])
        self.put(draft("E-0002", status="abandoned", question=""))  # broken, but abandoned: it is not in the way
        self.tuning(WINNER)
        self.assertEqual(es.tuning_problems(self.game, LIMITS), [])
        self.tuning(BASELINE)
        self.assertEqual(len(es.tuning_problems(self.game, LIMITS)), 1)

    def test_tuning_problems_with_no_file_and_nothing_applied(self):
        self.put("{nope", "E-0002.json")
        self.assertEqual(es.tuning_problems(self.game, LIMITS), [])

    def test_a_malformed_tuning_file_is_one_message(self):
        self.applied_game()
        self.tuning("[]")
        self.assertEqual(len(self.problems()), 1)

    def test_nothing_is_written(self):
        self.applied_game()
        before = sorted((str(p), p.read_bytes()) for p in self.game.rglob("*") if p.is_file())
        self.problems()
        self.assertEqual(sorted((str(p), p.read_bytes()) for p in self.game.rglob("*") if p.is_file()), before)


class PinTests(GameCase):
    """A plan or a table edited by hand after the tool pinned it is caught by the check itself."""

    def edited(self, exp, **over):
        exp = dict(exp, **over)
        self.assertEqual(es.validate(exp, LIMITS), [], "the edit must leave a valid record")
        self.put(exp)
        return self.problems()

    def test_records_pinned_as_the_tool_pins_them_pass(self):
        for n, exp in enumerate((approved("E-0001"), ran("E-0002"), decided_none("E-0003")), 1):
            self.put(exp)
            self.assertEqual(len(exp["approved_plan"]), 64)
        self.assertEqual(self.problems(), [])
        self.assertEqual(es.plan_digest(ran()), ran()["approved_plan"])
        self.assertEqual(es.rows_digest(ran()["results"]["rows"]), ran()["results"]["digest"])

    def test_a_plan_changed_after_it_was_approved(self):
        more = draft()["variants"] + [{"id": "c", "values": {"paddle_speed": 5000}, "tests": "nobody saw this one"}]
        for make in (approved, ran, decided_none):
            for over in (dict(variants=more), dict(baseline=dict(BASELINE, ai_dead_zone=1400)),
                         dict(fixed={"seeds": [1, 2, 3], "ticks": 3601}),
                         dict(measures=draft()["measures"] + [{"name": "p", "kind": "value", "of": ["points"]}]),
                         dict(approved_plan="0" * 64), dict(approved_plan=None), dict(approved_plan=5)):
                with self.subTest(status=make()["status"], over=sorted(over)):
                    exp = make()
                    if exp["status"] != "approved" and ("variants" in over or "baseline" in over or "measures" in over):
                        continue  # the table would no longer fit the record: that is validate's to say
                    self.assertEqual(self.edited(exp, **over), ["E-0001: " + PLAN_CHANGED])
            unpinned = make()
            del unpinned["approved_plan"]  # approved before the tool pinned plans, or the line was deleted
            self.put(unpinned)
            self.assertEqual(self.problems(), ["E-0001: " + PLAN_CHANGED])

    def test_a_table_that_is_not_the_approved_plans(self):
        for make in (ran, decided_none):
            for plan in ("0" * 64, None, 5):
                exp = make()
                self.assertEqual(self.edited(exp, results=dict(exp["results"], plan=plan)), ["E-0001: " + NOT_THIS_PLANS])
            exp = make()
            del exp["results"]["plan"]
            self.put(exp)
            self.assertEqual(self.problems(), ["E-0001: " + NOT_THIS_PLANS])

    def test_a_number_in_the_table_edited_by_hand(self):
        for make in (ran, decided_none):
            exp = make()
            rows = json.loads(json.dumps(exp["results"]["rows"]))
            rows[1]["measures"]["hits_per_point"] = 9.75  # variant a now looks better than it played
            self.assertEqual(self.edited(exp, results=dict(exp["results"], rows=rows)), ["E-0001: " + BY_HAND])
            for bad in ("f" * 64, None, 5):
                self.assertEqual(self.edited(exp, results=dict(exp["results"], digest=bad)), ["E-0001: " + BY_HAND])
            exp = make()
            del exp["results"]["digest"]
            self.put(exp)
            self.assertEqual(self.problems(), ["E-0001: " + BY_HAND])

    def test_one_fault_gives_one_message(self):
        exp = ran()
        rows = json.loads(json.dumps(exp["results"]["rows"]))
        rows[1]["measures"]["hits_per_point"] = 9.75
        self.assertEqual(self.edited(exp, fixed={"seeds": [9], "ticks": 600}, results={"rows": rows}),
                         ["E-0001: " + PLAN_CHANGED])
        self.assertEqual(self.edited(exp, results={"rows": rows}), ["E-0001: " + NOT_THIS_PLANS])

    def test_a_draft_and_an_abandoned_record_are_not_judged(self):
        self.put(draft(approved_plan="0" * 64))
        self.put(draft("E-0002", status="abandoned"))
        gone = ran("E-0003", status="abandoned")
        gone["approved_plan"] = "0" * 64
        gone["results"] = {"rows": gone["results"]["rows"]}
        self.put(gone)
        self.assertEqual(self.problems(), [])

    def test_a_record_that_fails_validate_is_not_held_to_its_pins(self):
        exp = ran(question="")
        del exp["approved_plan"]
        self.put(exp)
        self.assertEqual(self.problems(), ["E-0001: 'question' must be a non-empty single line"])
        self.put(dict(exp, question="q"), "E-0002.json")  # its id says E-0001
        self.assertEqual(self.problems()[1:], ["E-0002: 'id' must match the file name"])

    def test_an_edited_record_is_one_message_and_its_ticket_and_the_tuning_file_are_not_judged(self):
        self.applied_game()
        exp = applied()
        self.put(dict(exp, results=dict(exp["results"], digest="0" * 64)))
        (self.game / "tickets" / "T-0003.md").unlink()
        self.tuning(BASELINE)
        self.assertEqual(self.problems(), ["E-0001: " + BY_HAND])

    def test_validate_knows_nothing_of_the_pins(self):
        exp = decided_none()
        for junk in (None, 5, "0" * 64, [], {}):
            self.assertEqual(es.validate(dict(exp, approved_plan=junk, results=dict(exp["results"], plan=junk, digest=junk)),
                                         LIMITS), [])


class CheckC27Tests(GameCase):
    """check_c27: the limits come from studio.json; the detail is the schema's."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ, {"STUDIO_ROOT": str(self.tmp)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def c27(self):
        return checks.check_c27(checks.Runner(self.game))

    def test_pass_details(self):
        self.assertEqual(self.c27(), ("pass", "no experiments; default values"))
        self.applied_game()
        self.put(draft("E-0002"))
        self.assertEqual(self.c27(), ("pass", "2 experiments valid (1 decided, 1 draft); tuning matches E-0001"))

    def test_a_hand_edit_fails_the_check(self):
        exp = ran()
        exp["results"]["rows"][1]["measures"]["hits_per_point"] = 9.75
        self.put(exp)
        self.assertEqual(self.c27(), ("fail", "E-0001: " + BY_HAND))
        self.put(dict(approved(), fixed={"seeds": [1], "ticks": 600}))  # approved with three seeds
        self.assertEqual(self.c27(), ("fail", "E-0001: " + PLAN_CHANGED))

    def test_the_tuning_file_is_held_to_the_experiment_applied_last(self):
        self.applied_game()
        self.put(applied("E-0002", "T-0004", "b", seq=2))
        self.ticket("T-0004", "E-0002")
        self.assertEqual(self.c27(), ("fail", "tuning.json differs from E-0002's applied values (ball_speed_per_hit, "
                                              "paddle_speed)" + RESTORE))
        self.tuning(dict(BASELINE, paddle_speed=900))
        self.assertEqual(self.c27(), ("pass", "2 experiments valid (2 decided); tuning matches E-0002"))

    def test_fail_joins_the_problems(self):
        self.put(draft(question=""))
        self.tuning("[]")
        self.assertEqual(self.c27(), ("fail", "E-0001: 'question' must be a non-empty single line | "
                                              "tuning.json: must be a JSON object of name to whole number" + MALFORMED))

    def test_fail_shows_six_problems_and_counts_the_rest(self):
        for n in range(1, 9):
            self.put("[]", "E-000%d.json" % n)
        status, detail = self.c27()
        self.assertEqual(status, "fail")
        self.assertEqual(detail.count(" | "), 5)
        self.assertTrue(detail.endswith("E-0006: experiment must be a JSON object (+2 more)"), detail)

    def test_limits_come_from_studio_json(self):
        self.put(draft())
        self.assertEqual(self.c27()[0], "pass")  # no studio.json: the defaults
        (self.tmp / "studio.json").write_text(json.dumps({"budgets": {"experiment_variants": 1}}), encoding="utf-8")
        self.assertEqual(self.c27(), ("fail", "E-0001: 1 variants at most; this has 2 (the limit is "
                                              "budgets.experiment_variants in studio.json)"))
        (self.tmp / "studio.json").write_text("{nope", encoding="utf-8")
        self.assertEqual(self.c27()[0], "pass")  # unreadable: the defaults, never "no limit"
        self.put(draft(variants=[{"id": "abcdefg"[i], "values": {"paddle_speed": 100 + i}, "tests": "t"}
                                 for i in range(7)]))
        self.assertEqual(self.c27()[0], "fail")

    def test_never_skipped_without_dotnet(self):
        runner = checks.Runner(self.game)
        runner.dotnet = None
        self.assertEqual(checks.check_c27(runner)[0], "pass")
        self.tuning(WINNER)
        self.assertEqual(checks.check_c27(runner), ("fail", NOT_WRITTEN))


def stub_runner(game):
    """A Runner whose build and SimTests are canned, so the checks' own logic runs without dotnet."""
    r = checks.Runner(game)
    r.dotnet = "dotnet"
    r.build = lambda: (True, "")
    r.calls = []

    def simtests(*args):
        r.calls.append(args)
        if any(a.startswith("--replay=") for a in args):
            return subprocess.CompletedProcess(args, 0, "STATE_HASH=abc123\n", "")
        if "--smoke" in args:
            return subprocess.CompletedProcess(args, 0, "SMOKE OK ticks=600 seed=1 hash=ab\n", "")
        return subprocess.CompletedProcess(args, 0, "  PASS  a\nALL 15 TESTS PASSED\n", "")

    r.simtests = simtests
    return r


class TuningAwareChecksTests(GameCase):
    """C8's smoke run plays the game's own values; C9's replays never get --tuning."""

    def test_smoke_without_a_tuning_file_is_as_before(self):
        r = stub_runner(self.game)
        self.assertEqual(checks.check_c8(r, False), ("pass", "all 15 tests passed; smoke 600 ticks ok; not started in Godot"))
        self.assertEqual(r.calls, [(), ("--smoke", "--ticks=600")])

    def test_smoke_uses_the_games_tuning_file_and_says_so(self):
        self.tuning(WINNER)
        r = stub_runner(self.game)
        self.assertEqual(checks.check_c8(r, False), ("pass", "all 15 tests passed; smoke 600 ticks ok (game tuning); not started in Godot"))
        self.assertEqual(r.calls, [(), ("--smoke", "--ticks=600", "--tuning=%s" % self.tuning_path)])
        self.assertTrue(Path(r.calls[1][2].split("=", 1)[1]).is_absolute())

    def test_a_folder_named_tuning_json_is_not_a_tuning_file(self):
        self.tuning_path.mkdir(parents=True)
        r = stub_runner(self.game)
        self.assertEqual(checks.check_c8(r, False)[1], "all 15 tests passed; smoke 600 ticks ok; not started in Godot")
        self.assertEqual(r.calls[1], ("--smoke", "--ticks=600"))

    def test_skipped_godot_tier_still_says_game_tuning(self):
        self.tuning(WINNER)
        with mock.patch.dict(os.environ):
            os.environ.pop("GODOT_BIN", None)
            status, detail = checks.check_c8(stub_runner(self.game), True)
        self.assertEqual(status, "skipped")
        self.assertIn("smoke 600 ticks ok (game tuning). Godot tier skipped", detail)

    def test_replays_are_never_given_tuning(self):
        # the runner refuses --tuning with --replay: a tape carries the tuning it was recorded with
        self.tuning(WINNER)
        tapes = self.game / "tests" / "tapes"
        tapes.mkdir(parents=True)
        (tapes / "sample.json").write_text("{}", encoding="utf-8")
        (self.game / "tests" / "expected.json").write_text(json.dumps({"sample.json": "abc123"}), encoding="utf-8")
        r = stub_runner(self.game)
        self.assertEqual(checks.check_c9(r)[0], "pass")
        self.assertEqual(r.calls, [("--replay=%s" % (tapes / "sample.json"),)] * 2)


CHECK_C27 = checks.check_c27  # MainTests puts others in the place of every check


class MainTests(unittest.TestCase):
    """main() with every check patched out: the control list, the table, the events."""

    def setUp(self):
        self.emitted = []
        self.ran = []
        patches = [mock.patch.object(checks, "make_emitter", lambda slug: lambda *a: self.emitted.append(a))]
        for cid in IDS:
            patches.append(mock.patch.object(checks, "check_" + cid.lower(), self.fake(cid)))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def fake(self, cid):
        def check(r, *args):
            self.ran.append((cid, args))
            return "pass", "ok"
        return check

    def main(self, *args, game=TEMPLATE):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = checks.main([str(game), *args])
        return code, out.getvalue(), err.getvalue()

    def test_names(self):
        self.assertEqual(list(checks.NAMES)[:5], ["C7", "C8", "C9", "C25", "C27"])
        self.assertEqual(checks.NAMES["C27"], "experiment contract")

    def test_every_check_runs_in_order(self):
        code, out, _ = self.main("--controls", ",".join(IDS))
        self.assertEqual(code, 0)
        self.assertEqual([c for c, _ in self.ran], list(IDS))
        self.assertTrue(out.rstrip().endswith("RESULT: PASS"))

    @once_all_is_here
    def test_a_run_without_arguments_runs_every_check(self):
        """QA calls a tuning ticket done after such a run: a check that falls out of it says nothing any more."""
        code, out, _ = self.main()
        self.assertEqual((code, [c for c, _ in self.ran]), (0, list(BY_DEFAULT)))
        self.assertTrue(out.rstrip().endswith("RESULT: PASS"))

    @once_all_is_here
    def test_a_tuning_file_written_by_hand_fails_a_run_without_arguments(self):
        game = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, game, True)
        (game / "Assets" / "Sim").mkdir(parents=True)
        (game / "Assets" / "tuning.json").write_text(json.dumps({"paddle_speed": 900}), encoding="utf-8")
        with mock.patch.object(checks, "check_c27", CHECK_C27):  # the real one; the others pass as before
            code, out, _ = self.main(game=game)
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"C27\s+experiment contract\s+FAIL\s+tuning.json was not written by an experiment; ")
        self.assertTrue(out.rstrip().endswith("RESULT: FAIL (C27)"), out)

    def test_c27_alone_runs_only_c27(self):
        for value in ("C27", "c27", " c27 ,"):
            self.ran.clear()
            code, out, _ = self.main("--controls", value)
            self.assertEqual(code, 0, value)
            self.assertEqual(self.ran, [("C27", ())], value)
            self.assertRegex(out, r"C27\s+experiment contract\s+PASS\s+ok")

    def test_each_id_still_runs_its_own_check(self):
        for cid in IDS:
            self.ran.clear()
            self.assertEqual(self.main("--controls", cid)[0], 0)
            self.assertEqual([c for c, _ in self.ran], [cid])

    def test_table_columns_line_up_under_the_longest_name(self):
        _, out, _ = self.main("--controls", ",".join(IDS))
        lines = out.splitlines()
        self.assertEqual(len(lines), len(IDS) + 2, out)
        at = lines[0].index("STATUS")
        self.assertEqual(at, len("ID   ") + len("experiment contract") + 1)
        for line, cid in zip(lines[1:-1], IDS):
            self.assertEqual(line[:at], cid.ljust(5) + checks.NAMES[cid].ljust(at - 6) + " ", line)
            self.assertEqual(line[at:], "PASS     ok", line)

    def test_c27_result_is_emitted(self):
        self.main("--controls", "C27")
        self.assertEqual([e[:3] for e in self.emitted], [("C27", "pass", "ok")])
        self.assertEqual(self.emitted[0][3]["game_dir"], str(TEMPLATE.resolve()))

    def test_failing_c27_fails_the_run(self):
        with mock.patch.object(checks, "check_c27", lambda r: ("fail", "E-0001: bad")):
            code, out, _ = self.main("--controls", ",".join(IDS))
        self.assertEqual(code, 1)
        self.assertRegex(out, r"C27\s+experiment contract\s+FAIL\s+E-0001: bad")
        self.assertTrue(out.rstrip().endswith("RESULT: FAIL (C27)"))
        self.assertIn(("C27", "fail"), [e[:2] for e in self.emitted])

    @once_all_is_here
    def test_failing_c27_fails_a_run_without_arguments(self):
        with mock.patch.object(checks, "check_c27", lambda r: ("fail", "E-0001: bad")):
            code, out, _ = self.main()
        self.assertEqual(code, 1)
        self.assertTrue(out.rstrip().endswith("RESULT: FAIL (C27)"))
        self.assertIn(("C27", "fail"), [e[:2] for e in self.emitted])

    def test_c27_that_raises_is_a_fail(self):
        def boom(r):
            raise RuntimeError("kaput")
        with mock.patch.object(checks, "check_c27", boom):
            code, out, _ = self.main("--controls", "C27")
        self.assertEqual(code, 1)
        self.assertRegex(out, r"C27\s+experiment contract\s+FAIL\s+checker error: RuntimeError: kaput")

    def test_usage_errors_know_about_c27(self):
        code, out, err = self.main("--controls", ",")
        self.assertEqual(code, 2)
        self.assertIn("C7, C8, C9, C25, C27", err)
        code, out, err = self.main("--controls", "C27,C26")
        self.assertEqual(code, 2)
        self.assertIn("C26", err)
        self.assertNotIn("C27", err)
        code, out, err = self.main("--controls", "C27", "--godot")
        self.assertEqual(code, 2)
        self.assertNotIn("RESULT", out)
        self.assertEqual(self.ran, [])

    def test_help_and_docstring_name_every_control(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            checks.main(["--help"])
        text = " ".join(out.getvalue().split())
        self.assertIn("subset of %s; default %s" % (",".join(IDS), ",".join(checks.DEFAULT)), text)
        self.assertIn("C7, C8, C9, C25, C27", text)
        doc = checks.__doc__
        self.assertIn("[--controls %s]" % ",".join(checks.DEFAULT), doc)
        self.assertIn("C27 (experiment contract)", doc)
        self.assertIn("\nC27 every experiments/E-*.json validated", doc)

    @once_all_is_here
    def test_help_and_docstring_say_that_c27_runs_by_default(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            checks.main(["--help"])
        self.assertIn("default C7,C8,C9,C25,C27,C28", " ".join(out.getvalue().split()))
        self.assertIn("[--controls C7,C8,C9,C25,C27,C28]", checks.__doc__)


class UnprintableDetailTests(GameCase):
    """A detail the console or the event log cannot hold is written with escapes: a check never dies printing."""

    def run_checks(self, **env):
        (self.game / "Assets" / "Sim").mkdir(parents=True, exist_ok=True)
        log = self.tmp / "events.jsonl"
        full = {k: v for k, v in os.environ.items() if not k.startswith(("STUDIO_", "PYTHON"))}
        full.update(STUDIO_EVENTS=str(log), STUDIO_ROOT=str(self.tmp), **env)
        r = subprocess.run([sys.executable, str(CHECKS), str(self.game), "--controls", "C27"], capture_output=True, env=full)
        events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
        log.unlink(missing_ok=True)
        return r, events

    def test_a_lone_surrogate_in_a_tuning_name(self):
        self.tuning('{"\\ud800": 1}')
        said = "tuning.json: name '\\ud800' must be lowercase letters, digits and underscore" + MALFORMED
        self.assertEqual(self.problems(), [said.replace("\\ud800", "\ud800")])  # the rule itself never raised
        for env in ({}, {"PYTHONIOENCODING": "utf-8"}, {"PYTHONIOENCODING": "ascii"}, {"PYTHONUTF8": "1"}):
            with self.subTest(env=env):
                r, events = self.run_checks(**env)
                out = r.stdout.decode("ascii")
                self.assertEqual((r.returncode, r.stderr), (1, b""), out)
                self.assertRegex(out, r"C27\s+experiment contract\s+FAIL\s+" + said.replace("\\", "\\\\").replace(".", "\\."))
                self.assertTrue(out.rstrip().endswith("RESULT: FAIL (C27)"), out)
                (event,) = events  # and the run is still in the log
                self.assertEqual((event["type"], event["control"], event["status"]), ("check.run", "C27", "fail"))
                self.assertEqual(event["summary"], "C27 experiment contract fail: " + said)

    def test_a_character_that_the_consoles_own_letters_do_not_have(self):
        """Everything the studio prints is UTF-8, whatever the console says: who reads it knows what to expect."""
        self.put(draft(question="\u4e2d\u6587 rallies"), "E-0001.json")
        self.put("{nope", "E-0002.json")
        (self.game / "tickets" / "T-0001.md").write_text("---\nid: T-0001\nexperiment_ref: \u4e2d\n---\n", encoding="utf-8")
        r, events = self.run_checks(PYTHONIOENCODING="cp1252")
        self.assertEqual((r.returncode, r.stderr), (1, b""))
        said = "T-0001: experiment_ref '\u4e2d' must look like E-0001"
        self.assertIn(said, r.stdout.decode("utf-8"))
        self.assertIn(said, events[0]["summary"])

    def test_text_that_can_be_shown_is_untouched(self):
        self.assertEqual(checks.printable("caf\u00e9 \u4e2d E-0001: ok"), "caf\u00e9 \u4e2d E-0001: ok")
        self.assertEqual(checks.printable("a\ud800b\udfff"), "a\\ud800b\\udfff")
        self.assertEqual(checks.printable(""), "")


class EmitterTests(unittest.TestCase):
    """What a C27 run writes to the event log (C16)."""

    def test_c27_event(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        log = tmp / "events.jsonl"
        with mock.patch.dict(os.environ, {"STUDIO_EVENTS": str(log), "STUDIO_ROOT": str(tmp)}):
            emit = checks.make_emitter("demo")
            emit("C27", "pass", "no experiments; default values", {})
            emit("C27", "fail", "E-0001: bad", {})
        events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(e["type"], e["control"], e["status"]) for e in events],
                         [("check.run", "C27", "pass"), ("check.run", "C27", "fail")])
        self.assertEqual(events[0]["summary"], "C27 experiment contract pass: no experiments; default values")
        self.assertEqual(events[1]["summary"], "C27 experiment contract fail: E-0001: bad")


class TemplateCopyCase(unittest.TestCase):
    """Runs checks.py as a real process on a temp copy of the template."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game = self.tmp / "game"
        shutil.copytree(TEMPLATE, self.game, ignore=shutil.ignore_patterns("bin", "obj", ".godot", ".studio"))
        self.events = self.tmp / "events.jsonl"
        self.env = dict(os.environ, STUDIO_ROOT=str(self.tmp), STUDIO_EVENTS=str(self.events),
                        DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
        self.env.pop("GODOT_BIN", None)

    def run_checks(self, *extra, env=None):
        return subprocess.run([sys.executable, str(CHECKS), str(self.game), *extra], env=env or self.env,
                              capture_output=True, text=True, timeout=900)

    def c27_events(self):
        events = [json.loads(line) for line in self.events.read_text(encoding="utf-8").splitlines() if line.strip()]
        return [e for e in events if e.get("type") == "check.run" and e.get("control") == "C27"]


class RunTests(TemplateCopyCase):
    """C27 alone, run for real; needs no dotnet."""

    def test_template_passes_c27_on_the_default_values(self):
        p = self.run_checks("--controls", "C27")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C27\s+experiment contract\s+PASS\s+no experiments; default values\n")
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: PASS")
        runs = self.c27_events()
        self.assertEqual(len(runs), 1)
        self.assertEqual((runs[0]["status"], runs[0]["summary"]),
                         ("pass", "C27 experiment contract pass: no experiments; default values"))

    def test_the_template_ships_no_tuning_file(self):
        self.assertFalse((TEMPLATE / "Assets" / "tuning.json").exists())

    def test_c27_runs_without_dotnet(self):
        env = dict(self.env, PATH=str(self.tmp / "nothing-here"), PATHEXT=".EXE")
        p = self.run_checks("--controls", "C27", env=env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: PASS")
        p = self.run_checks("--controls", "C9,C27", env=env)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C27\s+experiment contract\s+PASS")
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: INCOMPLETE (skipped: C9)")

    def test_c27_fails_on_a_hand_written_tuning_file(self):
        path = self.game / "Assets" / "tuning.json"
        path.write_text(json.dumps({"paddle_speed": 900}), encoding="utf-8")
        p = self.run_checks("--controls", "C27")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("FAIL     " + NOT_WRITTEN, p.stdout)
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: FAIL (C27)")
        self.assertEqual(self.c27_events()[-1]["status"], "fail")

    def test_c27_holds_records_to_the_limits_in_studio_json(self):
        (self.game / "experiments").mkdir(exist_ok=True)
        (self.game / "experiments" / "E-0001.json").write_text(json.dumps(draft()), encoding="utf-8")
        self.assertEqual(self.run_checks("--controls", "C27").returncode, 0)
        (self.tmp / "studio.json").write_text(json.dumps({"budgets": {"experiment_variants": 1}}), encoding="utf-8")
        p = self.run_checks("--controls", "C27")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("E-0001: 1 variants at most; this has 2", p.stdout)


@unittest.skipUnless(shutil.which("dotnet"), "dotnet is not installed")
class RealRunTests(TemplateCopyCase):
    """The game's real runner: C27 beside the checks that build the game, and a smoke run on an applied experiment's
    values."""

    def test_a_run_with_the_checks_that_build_the_game(self):
        ids = ["C7", "C8", "C9", "C27"]
        self.passes(ids, self.run_checks("--controls", ",".join(ids)))

    @once_all_is_here
    def test_a_run_without_arguments_includes_c27(self):
        self.passes(list(BY_DEFAULT), self.run_checks())

    def passes(self, ids, p):
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rows = [line.split()[0] for line in p.stdout.splitlines()[1:-1]]
        self.assertEqual(rows, ids)
        self.assertRegex(p.stdout, r"(?m)^C8\s+boot smoke\s+PASS\s+.*smoke 600 ticks ok; not started in Godot$")
        self.assertRegex(p.stdout, r"(?m)^C27\s+experiment contract\s+PASS\s+no experiments; default values$")
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: PASS")

    def test_smoke_runs_on_the_values_an_experiment_applied(self):
        said = subprocess.run(["dotnet", "run", "--project", "SimTests", "--", "--tuning-defaults"], cwd=str(self.game),
                              env=self.env, capture_output=True, text=True, timeout=600)
        self.assertEqual(said.returncode, 0, said.stdout + said.stderr)
        game = json.loads([line for line in said.stdout.splitlines() if line.startswith("{")][-1])
        defaults = game["defaults"]
        name = "ball_speed_per_hit" if "ball_speed_per_hit" in defaults else sorted(defaults)[0]
        winner = dict(defaults, **{name: defaults[name] // 2})
        exp = draft(baseline=defaults, counters=game["counters"], measures=[
            {"name": "m", "kind": "value", "of": [game["counters"][0]]}],
            variants=[{"id": "a", "values": {name: winner[name]}, "tests": "t"}])
        exp.update(status="decided", shortlist=["a"], decision={"choice": "a", "reason": "r"}, ticket="T-0001",
                   applied={"ticket": "T-0001", "values": winner, "seq": 1},
                   results={"rows": [{"variant": "current", "values": defaults, "measures": {"m": 1}},
                                     {"variant": "a", "values": winner, "measures": {"m": 2}}]})
        pin(exp)
        (self.game / "experiments").mkdir(exist_ok=True)
        (self.game / "experiments" / "E-0001.json").write_text(json.dumps(exp), encoding="utf-8")
        (self.game / "tickets").mkdir(exist_ok=True)
        (self.game / "tickets" / "T-0001.md").write_text(
            "---\nid: T-0001\ntitle: t\nstage: building\nexperiment_ref: E-0001\nkind: tuning\n---\n\n"
            "## Acceptance criteria\n%s" % "".join("- [ ] %s\n" % line for line in es.criteria(exp, "a")),
            encoding="utf-8")
        tuning = self.game / "Assets" / "tuning.json"
        tuning.write_text(json.dumps(winner), encoding="utf-8")
        # as `apply` does: the sample tape is recorded again with the values, and its new hash is the expected one
        for args in (["--record-sample=%s" % (self.game / SAMPLE), "--tuning=%s" % tuning],
                     ["--replay=%s" % (self.game / SAMPLE)]):
            said = subprocess.run(["dotnet", "run", "--no-build", "--project", "SimTests", "--"] + args,
                                  cwd=str(self.game), env=self.env, capture_output=True, text=True, timeout=600)
            self.assertEqual(said.returncode, 0, said.stdout + said.stderr)
        state_hash = [line for line in said.stdout.splitlines() if line.startswith("STATE_HASH=")][-1].split("=")[1]
        (self.game / "tests" / "expected.json").write_text(json.dumps({"sample.json": state_hash}), encoding="utf-8")
        self.assertEqual(json.loads((self.game / SAMPLE).read_text(encoding="utf-8-sig"))["tuning"], winner)
        p = self.run_checks("--controls", "C8,C27")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"(?m)^C8\s+boot smoke\s+PASS\s+.*smoke 600 ticks ok \(game tuning\); not started in Godot$")
        self.assertRegex(p.stdout, r"(?m)^C27\s+experiment contract\s+PASS\s+1 experiment valid \(1 decided\); "
                                   r"tuning matches E-0001$")
        # a tuning file the runner cannot use fails the smoke run rather than falling back to the defaults
        tuning.write_text(json.dumps(dict(winner, no_such_value=1)), encoding="utf-8")
        p = self.run_checks("--controls", "C8")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C8\s+boot smoke\s+FAIL")


if __name__ == "__main__":
    unittest.main()
