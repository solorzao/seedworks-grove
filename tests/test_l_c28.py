"""Tests for check C28 (map contract): map_schema.contract_problems and check_c28 in tools/checks.py.

Controls: C28. Nothing here needs Godot. Only WholeRunTests needs dotnet.
Every test works on a temp game directory, a temp catalog and a temp STUDIO_ROOT / STUDIO_EVENTS,
so the template, the real catalog and the real event log are not touched. The tests that read the
real catalog on purpose say so.
"""
import contextlib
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
import map_schema as ms  # noqa: E402

STAGES = ("concept", "slice", "milestone", "release")
PARTS = ("idea", "controls", "real-look", "known-problems")  # one per stage, in map order
STUDIO = "catalog/game-map.json: "
GAME = "game-map.json: "
NOT_A_PART = "part 'warp-drive' is not on the game map (catalog/game-map.json)"
UNKNOWN = GAME + ("part 'warp-drive': is not a part of the studio map; once the person says so, delete this entry, "
                  "or rename it to the part's new id (python tools/game_map.py affected lists every one)")
NO_REASON = GAME + "part 'real-look': 'reason' must say why the part is not needed"
UNREAD = "; until it can be read, nobody can tell which part it is about and whether its work is open"
NO_FRONT = "tickets/T-0001.md: it does not begin with a line ---, its fields and a second line ---" + UNREAD
NO_GUIDE = STUDIO + "part 'real-look': guide 'lighting' has no topic file catalog/godot/lighting.json"
EVERY = ("--controls", ",".join(checks.NAMES))  # a run without --controls does checks.DEFAULT, which may be shorter


def done_open(part, stage, names):
    return (GAME + "part '%s' is marked done for %s, but work labelled with it is still open (%s); finish that "
            "work or have the person reopen the part: python tools/game_map.py reopen --project-dir <game> %s"
            % (part, stage, names, part))


def done_early(part, own, stage):
    return (GAME + "part '%s' belongs to the %s stage, so it cannot be done for the %s stage; have the person mark "
            "it done again or reopen it: python tools/game_map.py done --project-dir <game> %s, or python "
            "tools/game_map.py reopen --project-dir <game> %s" % (part, own, stage, part, part))


def studio_map(**over):
    """A small valid studio map: four stages, one part in each, one guide."""
    def part(pid, stage, guides=()):
        return {"id": pid, "stage": stage, "title": pid.replace("-", " ").capitalize(), "what": "What it is.",
                "why": "Why it matters.", "enough": "Enough for now.",
                "starter_questions": ["One?", "Two?", "Three?"], "guides": list(guides),
                "often_not_needed_when": "The game has no use for it."}
    return dict({"version": 1, "words": {"core loop": "What the player does over and over."},
                 "stages": [{"id": s, "title": s.capitalize(), "leaves_out": "The rest waits for a later stage."}
                            for s in STAGES],
                 "parts": [part("idea", "concept"), part("controls", "slice"),
                           part("real-look", "milestone", ["lighting"]), part("known-problems", "release")]}, **over)


def mark(needed="later", reason="", done=None):
    return {"needed": needed, "reason": reason, "done": done}


class GameCase(unittest.TestCase):
    """A bare temp game and a temp catalog, with helpers to write the two map files, tickets and requests."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.catalog = self.tmp / "catalog"
        (self.catalog / "godot").mkdir(parents=True)
        (self.catalog / "godot" / "lighting.json").write_text(json.dumps({"topic": "lighting"}), encoding="utf-8")
        self.studio(studio_map())
        self.game = self.tmp / "game"
        for folder in ("tickets", "requests"):
            (self.game / folder).mkdir(parents=True)
        (self.game / "game.json").write_text(json.dumps({"slug": "demo", "engine": "godot"}), encoding="utf-8")

    def studio(self, value):
        (self.catalog / "game-map.json").write_text(value if isinstance(value, str) else json.dumps(value),
                                                    encoding="utf-8")

    def marks(self, raw=None, **parts):
        """Write the game's game-map.json: every part 'later' unless given (idea=mark('yes')), or raw text."""
        entries = {pid: mark() for pid in PARTS}
        entries.update({name.replace("_", "-"): value for name, value in parts.items()})
        text = raw if raw is not None else json.dumps({"map_version": 1, "parts": entries})
        (self.game / "game-map.json").write_text(text, encoding="utf-8")

    def ticket(self, tid, part=None, stage="building", request_ref=""):
        line = "" if part is None else "part: %s\n" % part
        (self.game / "tickets" / (tid + ".md")).write_text(
            "---\nid: %s\ntitle: t\nstage: %s\nspec_ref: \nrequest_ref: %s\nkind: code\n%s---\n\n# %s\n\n"
            "## Acceptance criteria\n- [ ] it works\n\n## Out of scope\n- the rest\n"
            % (tid, stage, request_ref, line, tid), encoding="utf-8")

    def request(self, rid, part=None, status="draft", tickets=()):
        req = {"id": rid, "status": status, "ask": "make it better", "tickets": list(tickets)}
        if part is not None:
            req["part"] = part
        (self.game / "requests" / (rid + ".json")).write_text(json.dumps(req), encoding="utf-8")

    def result(self):
        return ms.contract_problems(self.game, self.catalog)

    def problems(self):
        return self.result()[0]


class ContractTests(GameCase):
    """One test per rule of C28."""

    def test_a_game_with_no_map_file_passes_and_says_so(self):
        self.assertEqual(self.result(), ([], "no game map"))

    def test_a_new_game_passes_with_every_part_to_decide(self):
        self.marks()
        self.assertEqual(self.result(), ([], "4 parts (4 to decide); 0 marked done"))

    def test_the_detail_counts_the_marks(self):
        self.marks(idea=mark("yes", done={"stage": "concept", "seq": 1}), controls=mark("yes"),
                   real_look=mark("no", "Placeholder art is the look"))
        self.assertEqual(self.result(), ([], "4 parts (2 needed, 1 not needed, 1 to decide); 1 marked done"))

    def test_a_part_the_game_file_lacks_reads_as_decide_later(self):
        (self.game / "game-map.json").write_text(
            json.dumps({"map_version": 1, "parts": {"idea": mark("yes")}}), encoding="utf-8")
        self.assertEqual(self.result(), ([], "4 parts (1 needed, 3 to decide); 0 marked done"))

    def test_unfinished_and_undecided_parts_never_fail(self):
        self.marks(controls=mark("yes"))
        self.ticket("T-0001", "controls", "building")
        self.request("R-0001", "controls", "draft")
        self.ticket("T-0002", "idea", "backlog")  # labelled with a part nobody has decided on
        self.assertEqual(self.problems(), [])

    def test_a_part_the_studio_map_does_not_have(self):
        self.marks(warp_drive=mark("yes"))
        self.assertEqual(self.result(), ([UNKNOWN], ""))

    def test_not_needed_without_a_reason(self):
        self.marks(real_look=mark("no", ""))
        self.assertEqual(self.problems(), [NO_REASON])
        self.marks(real_look=mark("no", "   "))
        self.assertEqual(self.problems(), [NO_REASON])

    def test_done_while_a_labelled_ticket_is_open(self):
        self.marks(controls=mark("yes", done={"stage": "slice", "seq": 3}))
        for stage in ("backlog", "ready", "building", "review", "qa", "blocked"):
            with self.subTest(stage=stage):
                self.ticket("T-0001", "controls", stage)
                self.assertEqual(self.problems(), [done_open("controls", "slice", "T-0001")])
        self.ticket("T-0001", "controls", "done")
        self.assertEqual(self.problems(), [])

    def test_done_while_a_labelled_request_is_open(self):
        self.marks(controls=mark("yes", done={"stage": "slice", "seq": 3}))
        self.request("R-0001", "controls", "draft")
        self.assertEqual(self.problems(), [done_open("controls", "slice", "R-0001")])
        self.request("R-0001", "controls", "approved")  # approved with no tickets is open work
        self.assertEqual(self.problems(), [done_open("controls", "slice", "R-0001")])
        for status in ("rejected", "superseded"):  # not counted
            with self.subTest(status=status):
                self.request("R-0001", "controls", status)
                self.assertEqual(self.problems(), [])

    def test_an_approved_request_is_judged_by_its_tickets(self):
        self.marks(controls=mark("yes", done={"stage": "slice", "seq": 3}))
        self.request("R-0001", "controls", "approved", ["T-0001"])
        self.ticket("T-0001", "controls", "review", "R-0001")
        (problem,) = self.problems()
        self.assertTrue(problem.startswith(GAME + "part 'controls' is marked done for slice"), problem)
        self.assertIn("T-0001", problem)
        self.ticket("T-0001", "controls", "done", "R-0001")
        self.assertEqual(self.problems(), [])

    def test_a_done_mark_for_a_stage_before_the_parts_own(self):
        # What `done --stage` refuses under C28: a hand edit, or the studio map moved the part later.
        self.marks(controls=mark("yes", done={"stage": "concept", "seq": 3}))
        self.assertEqual(self.result(), ([done_early("controls", "slice", "concept")], ""))
        self.marks(known_problems=mark("yes", done={"stage": "milestone", "seq": 1}))
        self.assertEqual(self.problems(), [done_early("known-problems", "release", "milestone")])
        for stage in ("slice", "milestone", "release"):  # its own stage, or a later one, is a sound mark
            with self.subTest(stage=stage):
                self.marks(controls=mark("yes", done={"stage": stage, "seq": 3}))
                self.assertEqual(self.problems(), [])
        self.marks(controls=mark("yes", done={"stage": "concept", "seq": 3}))
        self.ticket("T-0001", "controls")
        self.assertEqual(self.problems(), [done_early("controls", "slice", "concept"),
                                           done_open("controls", "concept", "T-0001")])

    def test_a_ticket_or_a_request_that_nobody_can_read(self):
        """It may be open work on any part. Passing over it, the check called a map sound with a part done too early."""
        self.marks(controls=mark("yes", done={"stage": "slice", "seq": 3}))
        self.ticket("T-0001", "controls", "building")
        path = self.game / "tickets" / "T-0001.md"
        path.write_text("\n" + path.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(self.result(), ([NO_FRONT], ""))
        whole = (self.game / "game-map.json").read_bytes()
        (self.game / "game-map.json").unlink()  # no part is marked done, so there is nothing that the file could prove wrong
        self.assertEqual(self.result(), ([], "no game map"))
        (self.game / "game-map.json").write_bytes(whole)
        path.unlink()
        self.request("R-0001", "controls")
        path = self.game / "requests" / "R-0001.json"
        path.write_text("<<<<<<< HEAD\n" + path.read_text(encoding="utf-8"), encoding="utf-8")
        (problem,) = self.problems()
        self.assertTrue(problem.startswith("requests/R-0001.json: not valid JSON: git could not put two versions"), problem)
        self.assertTrue(problem.endswith(UNREAD), problem)

    def test_a_ticket_with_two_versions_of_its_stage_holds_a_done_part_open(self):
        self.marks(controls=mark("yes", done={"stage": "slice", "seq": 3}))
        self.ticket("T-0001", "controls", "done")
        path = self.game / "tickets" / "T-0001.md"
        path.write_text(path.read_text(encoding="utf-8").replace(
            "stage: done\n", "<<<<<<< HEAD\nstage: building\n=======\nstage: done\n>>>>>>> other\n"), encoding="utf-8")
        open_work, unread = self.problems()
        self.assertEqual(open_work, done_open("controls", "slice", "T-0001"))
        self.assertTrue(unread.startswith("tickets/T-0001.md: git could not put two versions"), unread)

    def test_open_work_on_another_part_does_not_touch_a_done_mark(self):
        self.marks(idea=mark("yes", done={"stage": "concept", "seq": 1}), controls=mark("yes"))
        self.ticket("T-0001", "controls", "building")
        self.ticket("T-0002", None, "building")  # no label
        self.assertEqual(self.problems(), [])

    def test_a_label_that_is_not_a_part(self):
        self.marks()
        self.request("R-0002", "warp-drive", "rejected")  # every record, whatever its status
        self.ticket("T-0004", "warp-drive", "done")
        self.assertEqual(self.problems(), ["R-0002.json: " + NOT_A_PART, "T-0004: " + NOT_A_PART])

    def test_a_label_that_is_not_a_part_id(self):
        self.marks()
        self.ticket("T-0004", "Warp Drive")
        self.assertEqual(self.problems(), ["T-0004: 'Warp Drive' is not a part id; a part id looks like core-loop"])

    def test_a_label_is_held_to_the_map_even_with_no_game_file(self):
        self.ticket("T-0004", "warp-drive")
        self.assertEqual(self.result(), (["T-0004: " + NOT_A_PART], ""))

    def test_problems_come_in_order_game_file_then_done_marks_then_unread_files_then_labels(self):
        self.marks(idea=mark("yes", done={"stage": "concept", "seq": 1}),
                   controls=mark("yes", done={"stage": "slice", "seq": 2}))
        (self.game / "tickets" / "T-0001.md").write_text("", encoding="utf-8")
        self.ticket("T-0002", "idea")
        self.ticket("T-0003", "warp-drive")
        self.ticket("T-0004", "controls")
        self.assertEqual(self.problems(), [done_open("idea", "concept", "T-0002"),
                                           done_open("controls", "slice", "T-0004"), NO_FRONT, "T-0003: " + NOT_A_PART])

    def test_a_broken_game_file_is_reported_and_its_done_marks_are_not_judged(self):
        self.marks(controls=mark("yes", done={"stage": "slice", "seq": 2}), warp_drive=mark("yes"))
        self.ticket("T-0001", "controls")
        self.assertEqual(self.problems(), [UNKNOWN])

    def test_a_game_file_of_any_shape_is_a_problem_and_never_raises(self):
        for name, raw in (("list", "[]"), ("broken", "{"), ("null", "null"), ("string", '"x"'), ("number", "5"),
                          ("empty", ""), ("parts is a list", '{"map_version": 1, "parts": []}'),
                          ("an entry is text", '{"map_version": 1, "parts": {"idea": "yes"}}'),
                          ("done is text", '{"map_version": 1, "parts": {"idea": {"needed": "yes", "reason": "", '
                                           '"done": "yes"}}}'),
                          ("deeply nested", "[" * 200000)):
            with self.subTest(shape=name):
                self.marks(raw)
                problems, detail = self.result()
                self.assertTrue(problems)
                self.assertEqual(detail, "")
                for problem in problems:
                    self.assertTrue(problem.startswith(GAME), problem)

    def test_an_invalid_studio_map_is_the_only_thing_reported(self):
        self.marks(warp_drive=mark("yes"))
        self.ticket("T-0004", "warp-drive")
        for name, raw in (("broken", "{"), ("list", "[]"), ("no parts", json.dumps(studio_map(parts=[]))),
                          ("unknown key", json.dumps(studio_map(giude="x")))):
            with self.subTest(studio=name):
                self.studio(raw)
                problems, detail = self.result()
                self.assertTrue(problems)
                self.assertEqual(detail, "")
                for problem in problems:
                    self.assertTrue(problem.startswith(STUDIO), problem)

    def test_a_studio_with_no_map_file_fails(self):
        (self.catalog / "game-map.json").unlink()
        problems, detail = self.result()
        self.assertEqual((problems, detail), (["catalog/game-map.json is missing"], ""))

    def test_a_guide_that_is_not_a_catalog_topic(self):
        (self.catalog / "godot" / "lighting.json").unlink()
        self.assertEqual(self.result(), ([NO_GUIDE], ""))

    def test_guides_are_not_judged_when_the_game_states_no_engine(self):
        (self.catalog / "godot" / "lighting.json").unlink()
        for raw in ('{"slug": "demo"}', '{"slug": "demo", "engine": "../godot"}', "[]", "{"):
            with self.subTest(game_json=raw):
                (self.game / "game.json").write_text(raw, encoding="utf-8")
                self.assertEqual(self.result(), ([], "no game map"))
        (self.game / "game.json").unlink()
        self.assertEqual(self.result(), ([], "no game map"))

    def test_the_real_catalog_is_valid_and_the_template_has_no_game_map(self):
        """Reads the real catalog/game-map.json: a typo there fails every game's check run."""
        self.assertFalse((TEMPLATE / "game-map.json").exists())
        self.assertEqual(ms.contract_problems(TEMPLATE), ([], "no game map"))


class CheckC28Tests(GameCase):
    """check_c28: the problems and the detail are the schema's."""

    def c28(self):
        return checks.check_c28(checks.Runner(self.game), self.catalog)

    def test_pass_details(self):
        self.assertEqual(self.c28(), ("pass", "no game map"))
        self.marks()
        self.assertEqual(self.c28(), ("pass", "4 parts (4 to decide); 0 marked done"))

    def test_fail_joins_the_problems(self):
        self.marks(real_look=mark("no", ""))
        self.ticket("T-0004", "warp-drive")
        self.assertEqual(self.c28(), ("fail", NO_REASON + " | T-0004: " + NOT_A_PART))

    def test_fail_shows_six_problems_and_counts_the_rest(self):
        for n in range(1, 9):
            self.ticket("T-000%d" % n, "warp-drive")
        status, detail = self.c28()
        self.assertEqual(status, "fail")
        self.assertEqual(detail.count(" | "), 5)
        self.assertTrue(detail.endswith("T-0006: " + NOT_A_PART + " (+2 more)"), detail)

    def test_never_skipped_without_dotnet(self):
        runner = checks.Runner(self.game)
        runner.dotnet = None
        self.assertEqual(checks.check_c28(runner, self.catalog)[0], "pass")
        self.ticket("T-0004", "warp-drive")
        self.assertEqual(checks.check_c28(runner, self.catalog)[0], "fail")

    def test_without_a_catalog_root_it_reads_the_real_catalog(self):
        self.assertEqual(checks.check_c28(checks.Runner(self.game)), ("pass", "no game map"))


class MainTests(unittest.TestCase):
    """main() with every check patched out: the control list, the dispatch, the table, the events."""

    def setUp(self):
        self.emitted = []
        self.ran = []
        patches = [mock.patch.object(checks, "make_emitter", lambda slug: lambda *a: self.emitted.append(a))]
        for cid in checks.NAMES:
            patches.append(mock.patch.object(checks, "check_" + cid.lower(), self.fake(cid)))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def fake(self, cid):
        def check(r, *args):
            self.ran.append((cid, args))
            return "pass", "ok"
        return check

    def main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = checks.main([str(TEMPLATE), *args])
        return code, out.getvalue(), err.getvalue()

    def test_names(self):
        """The one place the whole list is written out. Change it when a control is added."""
        self.assertEqual(list(checks.NAMES), ["C7", "C8", "C9", "C25", "C27", "C28"])
        self.assertEqual(checks.NAMES["C28"], "map contract")

    def test_every_check_runs_in_order(self):
        code, out, _ = self.main(*EVERY)
        self.assertEqual(code, 0)
        self.assertEqual([c for c, _ in self.ran], list(checks.NAMES))
        self.assertTrue(out.rstrip().endswith("RESULT: PASS"))

    def test_default_is_the_three_fast_checks_or_every_check(self):
        """C28 joins the default run together with C25 and C27, never one of them alone. Once the studio is whole it is
        in: tests/test_l_map_words.py holds that."""
        code, out, _ = self.main()
        self.assertEqual(code, 0)
        self.assertEqual([c for c, _ in self.ran], list(checks.DEFAULT))
        self.assertIn(checks.DEFAULT, (("C7", "C8", "C9"), tuple(checks.NAMES)))
        self.assertTrue(out.rstrip().endswith("RESULT: PASS"))

    def test_c28_alone_runs_only_c28(self):
        for value in ("C28", "c28", " c28 ,"):
            self.ran.clear()
            code, out, _ = self.main("--controls", value)
            self.assertEqual(code, 0, value)
            self.assertEqual(self.ran, [("C28", ())], value)
            self.assertRegex(out, r"C28\s+map contract\s+PASS\s+ok")

    def test_each_id_runs_its_own_check(self):
        for cid in checks.NAMES:
            self.ran.clear()
            self.assertEqual(self.main("--controls", cid)[0], 0)
            self.assertEqual([c for c, _ in self.ran], [cid])

    def test_an_id_with_no_check_wired_is_a_fail_not_another_check(self):
        with mock.patch.dict(checks.NAMES, {"C99": "ghost"}):
            code, out, _ = self.main("--controls", "C99")
        self.assertEqual(code, 1)
        self.assertEqual(self.ran, [])
        self.assertRegex(out, r"C99\s+ghost\s+FAIL\s+checker error: ValueError: no check is wired for C99")
        self.assertTrue(out.rstrip().endswith("RESULT: FAIL (C99)"))

    def test_table_has_a_row_for_c28_under_the_same_columns(self):
        _, out, _ = self.main(*EVERY)
        lines = out.splitlines()
        self.assertEqual(len(lines), len(checks.NAMES) + 2, out)
        at = lines[0].index("STATUS")
        self.assertEqual(at, len("ID   ") + len("experiment contract") + 1)  # still the longest name
        self.assertEqual(lines[-2][:at], "C28".ljust(5) + "map contract".ljust(at - 6) + " ")
        self.assertEqual(lines[-2][at:], "PASS     ok")

    def test_c28_result_is_emitted(self):
        self.main("--controls", "C28")
        self.assertEqual([e[:3] for e in self.emitted], [("C28", "pass", "ok")])
        self.assertEqual(self.emitted[0][3]["game_dir"], str(TEMPLATE.resolve()))

    def test_failing_c28_fails_the_run(self):
        with mock.patch.object(checks, "check_c28", lambda r: ("fail", "T-0004: bad")):
            code, out, _ = self.main(*EVERY)
        self.assertEqual(code, 1)
        self.assertRegex(out, r"C28\s+map contract\s+FAIL\s+T-0004: bad")
        self.assertTrue(out.rstrip().endswith("RESULT: FAIL (C28)"))
        self.assertEqual(self.emitted[-1][:2], ("C28", "fail"))

    def test_c28_that_raises_is_a_fail(self):
        def boom(r):
            raise RuntimeError("kaput")
        with mock.patch.object(checks, "check_c28", boom):
            code, out, _ = self.main("--controls", "C28")
        self.assertEqual(code, 1)
        self.assertRegex(out, r"C28\s+map contract\s+FAIL\s+checker error: RuntimeError: kaput")

    def test_usage_errors_know_about_c28(self):
        code, out, err = self.main("--controls", ",")
        self.assertEqual(code, 2)
        self.assertIn("C7, C8, C9, C25, C27, C28", err)
        code, out, err = self.main("--controls", "C28,C29")
        self.assertEqual(code, 2)
        self.assertIn("C29", err)
        self.assertNotIn("C28", err)
        code, out, err = self.main("--controls", "C28", "--godot")
        self.assertEqual(code, 2)
        self.assertNotIn("RESULT", out)
        self.assertEqual(self.ran, [])

    def test_help_and_docstring_name_every_control(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            checks.main(["--help"])
        text = " ".join(out.getvalue().split())
        self.assertIn("default " + ",".join(checks.DEFAULT), text)
        self.assertIn("C7, C8, C9, C25, C27, C28", text)
        doc = checks.__doc__
        self.assertIn("[--controls %s]" % ",".join(checks.DEFAULT), doc)
        self.assertIn("C28 (map contract)", doc)
        self.assertIn("\nC28 the studio's game map", doc)


class EmitterTests(unittest.TestCase):
    """What a C28 run writes to the event log (C16)."""

    def test_c28_event(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        log = tmp / "events.jsonl"
        with mock.patch.dict(os.environ, {"STUDIO_EVENTS": str(log), "STUDIO_ROOT": str(tmp)}):
            emit = checks.make_emitter("demo")
            emit("C28", "pass", "no game map", {})
            emit("C28", "fail", "T-0004: bad", {})
        events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(e["type"], e["control"], e["status"]) for e in events],
                         [("check.run", "C28", "pass"), ("check.run", "C28", "fail")])
        self.assertEqual(events[0]["summary"], "C28 map contract pass: no game map")
        self.assertEqual(events[1]["summary"], "C28 map contract fail: T-0004: bad")


class TemplateCopyCase(unittest.TestCase):
    """Runs checks.py as a real process on a temp copy of the template, against the real catalog."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.game = self.tmp / "game"
        shutil.copytree(TEMPLATE, self.game, ignore=shutil.ignore_patterns("bin", "obj"))
        self.events = self.tmp / "events.jsonl"
        self.env = dict(os.environ, STUDIO_ROOT=str(self.tmp), STUDIO_EVENTS=str(self.events),
                        DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
        self.env.pop("GODOT_BIN", None)

    def run_checks(self, *extra, env=None):
        return subprocess.run([sys.executable, str(CHECKS), str(self.game), *extra], env=env or self.env,
                              capture_output=True, text=True, timeout=900)

    def c28_events(self):
        events = [json.loads(line) for line in self.events.read_text(encoding="utf-8").splitlines() if line.strip()]
        return [e for e in events if e.get("type") == "check.run" and e.get("control") == "C28"]


class RunTests(TemplateCopyCase):
    """C28 alone, run for real; needs no dotnet."""

    def test_template_passes_c28_and_says_no_game_map(self):
        p = self.run_checks("--controls", "C28")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C28\s+map contract\s+PASS\s+no game map\n")
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: PASS")
        runs = self.c28_events()
        self.assertEqual(len(runs), 1)
        self.assertEqual((runs[0]["status"], runs[0]["summary"]), ("pass", "C28 map contract pass: no game map"))

    def test_c28_runs_without_dotnet(self):
        env = dict(self.env, PATH=str(self.tmp / "nothing-here"), PATHEXT=".EXE")
        p = self.run_checks("--controls", "C28", env=env)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: PASS")
        p = self.run_checks("--controls", "C9,C28", env=env)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertRegex(p.stdout, r"C28\s+map contract\s+PASS")
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: INCOMPLETE (skipped: C9)")

    def test_c28_fails_on_a_part_the_map_does_not_have(self):
        (self.game / "game-map.json").write_text(
            json.dumps({"map_version": 1, "parts": {"warp-drive": mark("yes")}}), encoding="utf-8")
        p = self.run_checks("--controls", "C28")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("FAIL     " + UNKNOWN, p.stdout)
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: FAIL (C28)")
        self.assertEqual(self.c28_events()[-1]["status"], "fail")

    def test_a_key_out_of_the_game_file_cannot_break_the_table(self):
        fake = "a\nC28  map contract        PASS     ok\nRESULT: PASS"
        (self.game / "game-map.json").write_text(json.dumps({
            "map_version": 1, "zz\nRESULT: PASS": 1, "k" * 2000000: 1,
            "parts": {"idea": dict(mark(), **{"k\nRESULT: PASS": 2}), fake: mark(), "e\u001b[2J": mark()}}),
            encoding="utf-8")
        p = self.run_checks("--controls", "C28")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        lines = p.stdout.splitlines()
        self.assertEqual(len(lines), 3, p.stdout[:2000])  # the header, the one C28 row, the result
        self.assertRegex(lines[1], r"^C28\s+map contract\s+FAIL\s+game-map\.json: unknown key ")
        self.assertIn("unknown key 'zz\\nRESULT: PASS'", lines[1])
        self.assertIn("part 'idea': unknown key 'k\\nRESULT: PASS'", lines[1])
        self.assertIn("part %r: a part id must be" % fake, lines[1])
        self.assertNotIn("\x1b", p.stdout)
        self.assertEqual(lines[2], "RESULT: FAIL (C28)")
        self.assertLess(self.events.stat().st_size, 5000)

    def test_a_label_out_of_a_record_cannot_break_the_table(self):
        (self.game / "requests").mkdir(exist_ok=True)
        (self.game / "tickets").mkdir(exist_ok=True)
        (self.game / "requests" / "R-0001.json").write_text(
            json.dumps({"id": "R-0001", "status": "draft", "part": "a" * 5000}), encoding="utf-8")
        (self.game / "tickets" / "T-0001.md").write_text(
            "---\nid: T-0001\ntitle: t\nstage: backlog\nspec_ref: \nrequest_ref: \nkind: code\npart: %s\n---\n"
            % ("B" * 3000), encoding="utf-8")
        p = self.run_checks("--controls", "C28")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        lines = p.stdout.splitlines()
        self.assertEqual(len(lines), 3, p.stdout[:2000])
        self.assertLess(len(lines[1]), 400)
        self.assertIn("R-0001.json: part %r (5000 characters) is not on the game map (catalog/game-map.json)"
                      % ("a" * 60 + "...",), lines[1])
        self.assertIn("T-0001: %r (3000 characters) is not a part id; a part id looks like core-loop"
                      % ("B" * 60 + "...",), lines[1])
        self.assertLess(self.events.stat().st_size, 5000)

    def test_c28_fails_on_a_label_that_is_not_a_part(self):
        (self.game / "tickets").mkdir(exist_ok=True)
        (self.game / "tickets" / "T-0001.md").write_text(
            "---\nid: T-0001\ntitle: t\nstage: backlog\nspec_ref: \nrequest_ref: \nkind: code\npart: warp-drive\n---\n",
            encoding="utf-8")
        p = self.run_checks("--controls", "C28")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("T-0001: " + NOT_A_PART, p.stdout)


@unittest.skipUnless(shutil.which("dotnet"), "dotnet is not installed")
class WholeRunTests(TemplateCopyCase):
    """The whole control list, run for real."""

    def test_a_run_of_every_check_ends_with_c28(self):
        p = self.run_checks(*EVERY)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        rows = [line.split()[0] for line in p.stdout.splitlines()[1:-1]]
        self.assertEqual(rows, list(checks.NAMES))
        self.assertRegex(p.stdout, r"(?m)^C28\s+map contract\s+PASS\s+no game map$")
        self.assertEqual(p.stdout.rstrip().splitlines()[-1], "RESULT: PASS")


if __name__ == "__main__":
    unittest.main()
