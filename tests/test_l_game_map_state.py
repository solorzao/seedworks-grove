"""Tests for one game's map file and the states worked out from it (C28): tools/map_schema.py."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import map_schema as ms  # noqa: E402
import request_schema  # noqa: E402
import ticket  # noqa: E402

STAGE_LIST = "concept, slice, milestone, release"
MEND = ("; once the person says so, delete this entry, or rename it to the part's new id "
        "(python tools/game_map.py affected lists every one)")
DONE_SHAPE = "'done' must be null or {stage: one of %s; seq: a whole number, 0 or more}" % STAGE_LIST


def part(part_id, stage):
    return {"id": part_id, "stage": stage, "title": "Title of %s" % part_id,
            "what": "What it is.", "why": "Why it matters.", "enough": "What is enough for now.",
            "starter_questions": ["First question?", "Second question?", "Third question?"],
            "guides": [], "often_not_needed_when": "Almost every game needs this."}


def studio_map():
    return {"version": 3, "words": {},
            "stages": [{"id": s, "title": "Stage %s" % s, "leaves_out": "Everything later waits."}
                       for s in ms.STAGES],
            "parts": [part("idea", "concept"), part("core-loop", "concept"), part("controls", "slice"),
                      part("menus", "milestone"), part("known-problems", "release")]}


def entry(needed="later", reason="", done=None):
    return {"needed": needed, "reason": reason, "done": done}


def game_file(**marks):
    """A game file for studio_map(); name a part with underscores to give it a mark."""
    parts = {pid: entry() for pid in ms.part_ids(studio_map())}
    for name, mark in marks.items():
        parts[name.replace("_", "-")] = mark
    return {"map_version": 3, "parts": parts}


def ticket_text(stage="backlog", part_id=None, request_ref="", extra=""):
    lines = ["---", "id: T-0001", "title: A ticket", "stage: %s" % stage, "spec_ref: ",
             "request_ref: %s" % request_ref, "kind: code"]
    if part_id is not None:
        lines.append("part: %s" % part_id)
    return "\n".join(lines) + "\n" + extra + "---\n\n# A ticket\n"


def two_versions(first, last):
    """A ticket as git leaves it when its stage was changed on two sides."""
    return ticket_text(last, "controls").replace("stage: %s\n" % last, "<<<<<<< HEAD\nstage: %s\n=======\nstage: %s\n"
                                                 ">>>>>>> other\n" % (first, last))


def request(status="draft", part_id=None, tickets=()):
    req = {"id": "R-0001", "status": status, "ask": "make it better", "tickets": list(tickets)}
    if part_id is not None:
        req["part"] = part_id
    return req


class GameFileRuleTests(unittest.TestCase):
    """One focused case per rule, each pinned to the message that rule emits."""

    def assertProblem(self, mutate, message, game_map=None):
        game = game_file()
        mutate(game)
        self.assertIn(message, ms.validate_game_map(game, game_map))

    def test_a_new_file_is_valid(self):
        self.assertEqual(ms.validate_game_map(game_file()), [])
        self.assertEqual(ms.validate_game_map(game_file(), studio_map()), [])
        self.assertEqual(ms.validate_game_map(ms.new_game_map(studio_map()), studio_map()), [])

    def test_every_kind_of_mark_is_valid(self):
        game = game_file(idea=entry("yes", done={"stage": "concept", "seq": 12}), core_loop=entry("yes"),
                         menus=entry("no", "One screen. There is nothing to choose."),
                         controls=entry("yes", done={"stage": "milestone", "seq": 0}))
        self.assertEqual(ms.validate_game_map(game, studio_map()), [])

    def test_the_file_must_be_an_object(self):
        for bad in ([], "map", 5, None, True):
            self.assertEqual(ms.validate_game_map(bad), ["game map file must be a JSON object"])

    def test_unknown_keys_are_refused(self):
        self.assertProblem(lambda g: g.update(version=3), "unknown key 'version'")
        self.assertProblem(lambda g: g["parts"]["idea"].update(note="x"), "part 'idea': unknown key 'note'")

    def test_map_version_is_a_whole_number_from_one(self):
        for bad in (0, -1, 1.0, "1", True, None):
            self.assertProblem(lambda g: g.update(map_version=bad), "'map_version' must be a whole number, 1 or more")

    def test_parts_is_an_object(self):
        for bad in ([], None, "parts", 5):
            self.assertEqual(ms.validate_game_map({"map_version": 1, "parts": bad}),
                             ["'parts' must be an object of part id -> {needed, reason, done}"])
        self.assertEqual(ms.validate_game_map({"map_version": 1, "parts": {}}), [])

    def test_a_part_id_is_a_slug(self):
        for bad in ("Core-Loop", "core_loop", "", "../idea"):
            self.assertProblem(lambda g: g["parts"].update({bad: entry()}),
                               "part '%s': a part id must be lowercase letters, digits and dashes" % bad)

    def test_a_key_or_part_id_out_of_the_file_is_shown_on_one_line(self):
        """A hand-written file can hold any string as a key. A problem shows it as its repr, so a line
        break or a terminal escape in it cannot break the checks table or fake a row of it."""
        fake = "a\nC28  map contract        PASS     ok\nRESULT: PASS"
        game = game_file()
        game["zz\nRESULT: PASS"] = 1
        game["parts"]["idea"]["k\rRESULT: PASS"] = 2
        game["parts"][fake] = entry()
        game["parts"]["e\x1b[2J"] = entry()
        problems = ms.validate_game_map(game, studio_map())
        self.assertIn("unknown key 'zz\\nRESULT: PASS'", problems)
        self.assertIn("part 'idea': unknown key 'k\\rRESULT: PASS'", problems)
        self.assertIn("part %r: a part id must be lowercase letters, digits and dashes" % fake, problems)
        self.assertIn("part 'e\\x1b[2J': a part id must be lowercase letters, digits and dashes", problems)
        for problem in problems:
            self.assertTrue(problem.isprintable(), problem)

    def test_a_very_long_key_is_cut_short(self):
        game = game_file()
        game["k" * 2000000] = 1
        game["parts"]["P" * 2000000] = entry()
        problems = ms.validate_game_map(game, studio_map())
        self.assertEqual(problems, ["unknown key '%s...' (2000000 characters)" % ("k" * 60),
                                    "part '%s...' (2000000 characters): a part id must be lowercase letters, "
                                    "digits and dashes" % ("P" * 60)])

    def test_a_studio_map_key_is_shown_the_same_way(self):
        studio = studio_map()
        studio["zz\nRESULT: PASS"] = 1
        self.assertEqual(ms.validate_map(studio), ["unknown key 'zz\\nRESULT: PASS'"])

    def test_an_entry_is_an_object(self):
        for bad in ("yes", None, 5, ["yes"]):
            self.assertProblem(lambda g: g["parts"].update(idea=bad),
                               "part 'idea': must be an object {needed, reason, done}")

    def test_needed_is_one_of_three_words(self):
        for bad in ("needed", "Yes", "", None, True, ["yes"]):
            self.assertProblem(lambda g: g["parts"]["idea"].update(needed=bad),
                               "part 'idea': 'needed' must be one of: later, yes, no")
        self.assertProblem(lambda g: g["parts"]["idea"].pop("needed"),
                           "part 'idea': 'needed' must be one of: later, yes, no")

    def test_not_needed_must_say_why(self):
        for bad in ("", "   ", "\n"):
            self.assertProblem(lambda g: g["parts"].update(menus=entry("no", bad)),
                               "part 'menus': 'reason' must say why the part is not needed")
        for bad in (None, 5, ["no menus"]):
            self.assertProblem(lambda g: g["parts"].update(menus=entry("no", bad)),
                               "part 'menus': 'reason' must be a string")
        self.assertProblem(lambda g: g["parts"]["menus"].pop("reason"), "part 'menus': 'reason' must be a string")

    def test_a_reason_belongs_only_to_not_needed(self):
        for needed in ("later", "yes"):
            self.assertProblem(lambda g: g["parts"].update(menus=entry(needed, "left over")),
                               "part 'menus': 'reason' must be empty unless 'needed' is 'no'")

    def test_done_is_null_or_a_stage_and_a_number(self):
        for bad in ("slice", True, 0, [], {}, {"stage": "slice"}, {"seq": 1}, {"stage": "vertical-slice", "seq": 1},
                    {"stage": ["slice"], "seq": 1}, {"stage": "slice", "seq": -1}, {"stage": "slice", "seq": "1"},
                    {"stage": "slice", "seq": True}, {"stage": "slice", "seq": 1.0},
                    {"stage": "slice", "seq": 1, "by": "qa"}):
            self.assertProblem(lambda g: g["parts"].update(controls=entry("yes", done=bad)),
                               "part 'controls': " + DONE_SHAPE)
        self.assertProblem(lambda g: g["parts"]["controls"].pop("done"), "part 'controls': " + DONE_SHAPE)

    def test_only_a_needed_part_can_be_done(self):
        done = {"stage": "slice", "seq": 4}
        self.assertProblem(lambda g: g["parts"].update(controls=entry("later", done=done)),
                           "part 'controls': has a done mark, but 'needed' is 'later'; only a needed part can be done")
        self.assertProblem(lambda g: g["parts"].update(controls=entry("no", "Mouse only.", done=done)),
                           "part 'controls': has a done mark, but 'needed' is 'no'; only a needed part can be done")

    def test_a_part_the_studio_map_does_not_have_is_a_problem(self):
        extra = lambda g: g["parts"].update({"boss-fight": entry("yes")})  # noqa: E731
        self.assertProblem(extra, "part 'boss-fight': is not a part of the studio map" + MEND, studio_map())
        game = game_file()
        extra(game)
        self.assertEqual(ms.validate_game_map(game), [])  # without the studio map it cannot be known

    def test_a_part_the_file_lacks_is_not_a_problem(self):
        game = game_file()
        del game["parts"]["menus"]
        self.assertEqual(ms.validate_game_map(game, studio_map()), [])

    def test_one_fault_gives_one_message(self):
        game = game_file()
        game["parts"]["boss-fight"] = "yes"
        game["parts"]["menus"] = entry("no")
        self.assertEqual(ms.validate_game_map(game, studio_map()),
                         ["part 'menus': 'reason' must say why the part is not needed",
                          "part 'boss-fight': is not a part of the studio map" + MEND])

    def test_validate_survives_wrong_shapes_everywhere(self):
        for mutate in (
            lambda g: g["parts"].update(idea={"needed": ["yes"], "reason": {"a": 1}, "done": [1]}),
            lambda g: g["parts"].update(idea={"needed": {"a": 1}, "reason": "", "done": {"stage": {"a": 1}, "seq": []}}),
            lambda g: g.update(map_version=[1], parts=[1]),
        ):
            game = game_file()
            mutate(game)
            self.assertTrue(ms.validate_game_map(game, studio_map()))


class GameFileOnDiskTests(unittest.TestCase):
    def setUp(self):
        self.game = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.game, True)

    def test_a_game_without_the_file_has_no_map_and_no_problems(self):
        self.assertEqual(ms.read_game_map(self.game, studio_map()), (None, []))
        self.assertEqual(ms.read_game_map(self.game / "no-such-game"), (None, []))

    def test_write_then_read_gives_the_same_file(self):
        game = game_file(menus=entry("no", "Un seul écran."))
        ms.write_game_map(self.game, game)
        self.assertEqual(ms.read_game_map(self.game, studio_map()), (game, []))
        raw = (self.game / "game-map.json").read_bytes()
        self.assertEqual(raw, ms.game_map_bytes(game))
        self.assertTrue(raw.endswith(b"}\n"))
        self.assertNotIn(b"\r", raw)
        self.assertIn("Un seul écran.".encode("utf-8"), raw)
        self.assertIn(b'\n  "parts": {\n    "idea": {\n      "needed": "later",', raw)
        self.assertEqual([p.name for p in self.game.iterdir()], ["game-map.json"])  # no temp file left

    def test_the_path_is_in_the_game_folder(self):
        self.assertEqual(ms.game_map_path(self.game), self.game / "game-map.json")
        self.assertEqual(ms.MAP_FILE, "game-map.json")

    def test_a_write_that_fails_raises_and_leaves_nothing(self):
        with self.assertRaises(OSError):
            ms.write_game_map(self.game / "no-such-game", game_file())

    def test_text_that_cannot_be_saved_raises_oserror_and_leaves_nothing(self):
        # Half a character (a lone surrogate) reaches a reason from a hand-written JSON escape or
        # from the command line; the rules call the file valid, so the write must fail the usual way.
        game = game_file(menus=entry("no", "x \ud83d"))
        self.assertEqual(ms.validate_game_map(game, studio_map()), [])
        with self.assertRaises(OSError) as caught:
            ms.write_game_map(self.game, game)
        self.assertNotIsInstance(caught.exception, UnicodeError)
        self.assertTrue(str(caught.exception).startswith("it holds text that cannot be saved as UTF-8: "),
                        caught.exception)
        self.assertEqual(list(self.game.iterdir()), [])

    def test_a_broken_file_is_a_problem_that_names_the_file(self):
        path = self.game / "game-map.json"
        path.write_text("{not json", encoding="utf-8")
        value, problems = ms.read_game_map(self.game)
        self.assertIsNone(value)
        self.assertTrue(len(problems) == 1 and problems[0].startswith("game-map.json: not valid JSON: "), problems)
        self.assertTrue(problems[0].endswith("; put that place right, or take the last good version from git"), problems)
        path.write_text("[" * 200000, encoding="utf-8")
        self.assertTrue(ms.read_game_map(self.game)[1][0].startswith("game-map.json: not valid JSON: "))
        path.write_text("<<<<<<< HEAD\n{}\n=======\n{}\n>>>>>>> other\n", encoding="utf-8")
        self.assertTrue(ms.read_game_map(self.game)[1][0].startswith(
            "game-map.json: not valid JSON: git could not put two versions of it together"))
        path.unlink()
        path.mkdir()  # reading a folder raises OSError
        self.assertTrue(ms.read_game_map(self.game)[1][0].startswith("game-map.json: cannot read: "))

    def test_an_invalid_file_is_not_returned(self):
        game = game_file(menus=entry("no"))
        game["parts"]["boss-fight"] = entry()
        (self.game / "game-map.json").write_text(json.dumps(game), encoding="utf-8")
        self.assertEqual(ms.read_game_map(self.game, studio_map()),
                         (None, ["game-map.json: part 'menus': 'reason' must say why the part is not needed",
                                 "game-map.json: part 'boss-fight': is not a part of the studio map" + MEND]))

    def test_a_byte_order_mark_is_allowed(self):
        (self.game / "game-map.json").write_bytes(b"\xef\xbb\xbf" + ms.game_map_bytes(game_file()))
        self.assertEqual(ms.read_game_map(self.game, studio_map()), (game_file(), []))


class NewAndSyncedTests(unittest.TestCase):
    def test_a_new_game_map_has_every_part_as_decide_later(self):
        self.assertEqual(ms.new_game_map(studio_map()), game_file())
        self.assertEqual(list(ms.new_game_map(studio_map())["parts"]), ms.part_ids(studio_map()))

    def test_synced_adds_what_the_studio_map_gained(self):
        old = game_file(controls=entry("yes", done={"stage": "slice", "seq": 9}))
        old["map_version"] = 2
        del old["parts"]["core-loop"]
        del old["parts"]["known-problems"]
        new, added = ms.synced(old, studio_map())
        self.assertEqual(added, ["core-loop", "known-problems"])
        self.assertEqual(new, game_file(controls=entry("yes", done={"stage": "slice", "seq": 9})))
        self.assertEqual(list(new["parts"]), ms.part_ids(studio_map()))
        self.assertEqual(old["map_version"], 2)  # the file passed in is not changed
        self.assertNotIn("core-loop", old["parts"])

    def test_synced_keeps_marks_and_drops_nothing(self):
        old = game_file(menus=entry("no", "One screen."))
        old["parts"] = dict([("boss-fight", entry("yes"))] + list(old["parts"].items()))
        new, added = ms.synced(old, studio_map())
        self.assertEqual(added, [])
        self.assertEqual(list(new["parts"]), ms.part_ids(studio_map()) + ["boss-fight"])
        self.assertEqual(new["parts"]["menus"], entry("no", "One screen."))
        self.assertEqual(new["parts"]["boss-fight"], entry("yes"))

    def test_synced_twice_changes_nothing_more(self):
        once, _ = ms.synced(game_file(), studio_map())
        self.assertEqual(ms.synced(once, studio_map()), (once, []))


class WorkTests(unittest.TestCase):
    """Which requests and tickets count for a part, and whether they are open."""

    def test_no_records_no_work(self):
        self.assertEqual(ms.work_by_part({}, {}), {})
        self.assertEqual(ms.work_by_part(None, None), {})

    def test_unlabelled_records_count_for_nothing(self):
        self.assertEqual(ms.work_by_part({"R-0001": request("draft")}, {"T-0001": ticket_text("building")}), {})
        self.assertEqual(ms.work_by_part({}, {"T-0001": ticket_text("building", part_id="")}), {})

    def test_a_ticket_is_open_in_every_stage_but_a_finished_one(self):
        for stage in ticket.STAGES:
            kind = "finished" if stage in ticket.FINISHED_STAGES else "open"
            other = "open" if kind == "finished" else "finished"
            self.assertEqual(ms.work_by_part({}, {"T-0001": ticket_text(stage, "controls")}),
                             {"controls": {kind: ["T-0001"], other: []}}, stage)
        self.assertIn("blocked", ticket.STAGES)
        self.assertNotIn("blocked", ticket.FINISHED_STAGES)

    def test_a_stage_is_read_trimmed_and_whatever_its_case(self):
        self.assertEqual(ms.work_by_part({}, {"T-0001": ticket_text(" Done ", "controls")}),
                         {"controls": {"open": [], "finished": ["T-0001"]}})

    def test_a_missing_or_unknown_stage_is_open(self):
        no_stage = "---\nid: T-0001\npart: controls\n---\n"
        for text in (no_stage, ticket_text("", "controls"), ticket_text("finished", "controls")):
            self.assertEqual(ms.work_by_part({}, {"T-0001": text}),
                             {"controls": {"open": ["T-0001"], "finished": []}})

    def test_a_part_line_written_twice_keeps_its_last_value(self):
        text = ticket_text("ready", "controls", extra="part: menus\n")
        self.assertEqual(list(ms.work_by_part({}, {"T-0001": text})), ["menus"])

    def test_a_draft_request_is_open_work(self):
        self.assertEqual(ms.work_by_part({"R-0001": request("draft", "controls")}, {}),
                         {"controls": {"open": ["R-0001"], "finished": []}})

    def test_an_approved_request_with_no_ticket_is_open_work(self):
        self.assertEqual(ms.work_by_part({"R-0001": request("approved", "controls")}, {}),
                         {"controls": {"open": ["R-0001"], "finished": []}})
        listed_but_gone = request("approved", "controls", tickets=["T-0001"])
        self.assertEqual(ms.work_by_part({"R-0001": listed_but_gone}, {}),
                         {"controls": {"open": ["R-0001"], "finished": []}})

    def test_an_approved_request_is_judged_by_its_tickets(self):
        requests = {"R-0001": request("approved", "controls", tickets=["T-0001", "T-0002"])}
        tickets = {"T-0001": ticket_text("done", "controls", "R-0001"),
                   "T-0002": ticket_text("qa", "controls", "R-0001")}
        self.assertEqual(ms.work_by_part(requests, tickets),
                         {"controls": {"open": ["T-0002"], "finished": ["T-0001"]}})
        tickets["T-0002"] = ticket_text("done", "controls", "R-0001")
        self.assertEqual(ms.work_by_part(requests, tickets),
                         {"controls": {"open": [], "finished": ["T-0001", "T-0002"]}})

    def test_a_ticket_with_no_label_takes_its_requests_part(self):
        requests = {"R-0001": request("approved", "controls", tickets=["T-0001"])}
        self.assertEqual(ms.work_by_part(requests, {"T-0001": ticket_text("review", None, "R-0001")}),
                         {"controls": {"open": ["T-0001"], "finished": []}})

    def test_a_tickets_own_label_wins_over_its_requests(self):
        requests = {"R-0001": request("approved", "controls", tickets=["T-0001"])}
        self.assertEqual(ms.work_by_part(requests, {"T-0001": ticket_text("review", "menus", "R-0001")}),
                         {"menus": {"open": ["T-0001"], "finished": []}})

    def test_rejected_and_superseded_requests_and_their_tickets_are_not_counted(self):
        for status in ("rejected", "superseded"):
            requests = {"R-0001": request(status, "controls", tickets=["T-0001"])}
            tickets = {"T-0001": ticket_text("blocked", "controls", "R-0001")}
            self.assertEqual(ms.work_by_part(requests, tickets), {}, status)
            self.assertEqual(ms.work_by_part(requests, {}), {}, status)

    def test_a_ticket_that_was_given_up_is_neither_open_nor_finished(self):
        """It stays blocked for ever. Its part never read "work finished", and nobody could mark it done."""
        requests = {"R-0001": request("approved", "controls", tickets=["T-0001", "T-0002"])}
        given_up = ticket_text("blocked", None, "R-0001", extra="given_up: yes\n")
        tickets = {"T-0001": ticket_text("done", None, "R-0001"), "T-0002": given_up}
        self.assertEqual(ms.work_by_part(requests, tickets), {"controls": {"open": [], "finished": ["T-0001"]}})
        states = {r["id"]: r["state"] for r in ms.rows(studio_map(), game_file(controls=entry("yes")), requests, tickets)}
        self.assertEqual(states["controls"], "work finished")
        self.assertEqual(ms.work_by_part(requests, {"T-0002": given_up}), {})  # nor is its request open for want of a ticket
        for said in ("no", ""):  # the person took it up again
            self.assertEqual(ms.work_by_part({}, {"T-0001": ticket_text("blocked", "controls", extra="given_up: %s\n" % said)}),
                             {"controls": {"open": ["T-0001"], "finished": []}}, said)

    def test_a_ticket_naming_a_request_that_is_gone_still_counts_by_its_own_label(self):
        self.assertEqual(ms.work_by_part({}, {"T-0001": ticket_text("ready", "controls", "R-0009")}),
                         {"controls": {"open": ["T-0001"], "finished": []}})

    def test_a_ticket_that_cannot_be_read_is_open_for_the_request_that_lists_it(self):
        requests = {"R-0001": request("approved", "controls", tickets=["T-0001"])}
        self.assertEqual(ms.work_by_part(requests, {"T-0001": OSError("locked")}),
                         {"controls": {"open": ["T-0001"], "finished": []}})
        self.assertEqual(ms.work_by_part({}, {"T-0001": OSError("locked")}), {})
        retired = {"R-0001": request("superseded", "controls", tickets=["T-0001"])}
        self.assertEqual(ms.work_by_part(retired, {"T-0001": OSError("locked")}), {})

    def test_a_ticket_without_front_matter_is_open_for_the_request_that_lists_it(self):
        requests = {"R-0001": request("approved", "controls", tickets=["T-0001"])}
        for text in ("", "no front matter at all", "<<<<<<< HEAD\n" + ticket_text("done", "controls", "R-0001")):
            with self.subTest(text=text):
                self.assertEqual(ms.work_by_part(requests, {"T-0001": text}),
                                 {"controls": {"open": ["T-0001"], "finished": []}})
                self.assertEqual(ms.work_by_part({}, {"T-0001": text}), {})

    def test_a_ticket_with_two_versions_in_its_front_matter_is_open(self):
        for first, last in (("building", "done"), ("done", "building")):
            for more in ("", "given_up: yes\n"):
                text = two_versions(first, last).replace("part: controls\n", "part: controls\n" + more)
                self.assertEqual(ms.work_by_part({}, {"T-0001": text}), {"controls": {"open": ["T-0001"], "finished": []}})

    def test_two_versions_of_the_text_below_the_front_matter_change_nothing(self):
        text = ticket_text("done", "controls") + "<<<<<<< HEAD\n- a\n=======\n- b\n>>>>>>> other\n"
        self.assertEqual(ms.work_by_part({}, {"T-0001": text}), {"controls": {"open": [], "finished": ["T-0001"]}})
        self.assertIsNone(ms.ticket_fault(text))

    def test_a_request_whose_status_nobody_knows_is_open_work(self):
        for status in ("odd", "Approved", "", None, ["draft"]):
            with self.subTest(status=status):
                self.assertEqual(ms.work_by_part({"R-0001": {"part": "controls", "status": status}}, {}),
                                 {"controls": {"open": ["R-0001"], "finished": []}})
        self.assertEqual(ms.work_by_part({"R-0001": {"part": "controls"}}, {}),
                         {"controls": {"open": ["R-0001"], "finished": []}})

    def test_ids_come_out_sorted_tickets_before_requests(self):
        requests = {"R-0002": request("draft", "controls"), "R-0001": request("draft", "controls")}
        tickets = {"T-0010": ticket_text("ready", "controls"), "T-0002": ticket_text("ready", "controls")}
        self.assertEqual(ms.work_by_part(requests, tickets)["controls"]["open"],
                         ["T-0002", "T-0010", "R-0001", "R-0002"])

    def test_work_never_raises_on_wrong_shapes(self):
        requests = {"R-0001": "not a record", "R-0002": {"part": 5, "status": "draft"},
                    "R-0003": {"part": ["controls"], "status": ["draft"], "tickets": "T-0001"},
                    "R-0004": {"part": {"controls": 1}, "status": {"a": 1}}, "R-0005": None}
        tickets = {"T-0001": "no front matter at all", "T-0002": "", "T-0003": OSError("locked")}
        self.assertEqual(ms.work_by_part(requests, tickets), {})

    def test_labels_lists_what_is_written_on_each_record(self):
        requests = {"R-0002": request("rejected", "no-such-part"), "R-0001": request("draft"),
                    "R-0003": request("approved", " controls ")}
        tickets = {"T-0002": ticket_text("done", "Menus!"), "T-0001": ticket_text("ready", None, "R-0003"),
                   "T-0003": OSError("locked")}
        self.assertEqual(ms.labels(requests, tickets),
                         [("R-0002", "no-such-part"), ("R-0003", "controls"), ("T-0002", "Menus!")])
        self.assertEqual(ms.labels({}, {}), [])


class UnreadTests(unittest.TestCase):
    """The request and ticket files that nobody can read: read_work names each, once, with the reason."""

    def setUp(self):
        self.game = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.game, True)
        for folder in ("requests", "tickets"):
            (self.game / folder).mkdir()

    def put(self, name, text):
        (self.game / name).write_text(text, encoding="utf-8")

    def unread(self):
        return dict(ms.read_work(self.game)[2])

    def test_a_game_with_sound_files_or_without_any_has_none(self):
        self.assertEqual(ms.read_work(self.game), ({}, {}, []))
        self.assertEqual(ms.read_work(self.game / "no-such-game"), ({}, {}, []))
        self.put("requests/R-0001.json", json.dumps(request("draft", "controls")))
        self.put("tickets/T-0001.md", ticket_text("building", "controls"))
        requests, tickets, unread = ms.read_work(self.game)
        self.assertEqual((list(requests), list(tickets), unread), (["R-0001"], ["T-0001"], []))

    def test_a_request_file_that_is_no_request(self):
        self.put("requests/R-0001.json", "{")
        self.put("requests/R-0002.json", "[]")
        self.put("requests/R-0003.json", "<<<<<<< HEAD\n{}\n=======\n{}\n>>>>>>> other\n")
        (self.game / "requests" / "R-0004.json").mkdir()  # reading a folder raises OSError
        self.put("requests/R-0005.json", json.dumps({"status": "odd"}))  # wrong, but it can be read: C25's to report
        self.put("requests/notes.json", "{")                             # no request at all: C25's to report
        found = self.unread()
        self.assertEqual(list(found), ["requests/R-000%d.json" % n for n in (1, 2, 3, 4)])
        self.assertTrue(found["requests/R-0001.json"].startswith("not valid JSON: "), found)
        self.assertIn("object", found["requests/R-0002.json"])
        self.assertIn("git could not put two versions of it together", found["requests/R-0003.json"])
        self.assertTrue(found["requests/R-0004.json"].startswith("cannot read: "), found)

    def test_a_ticket_file_that_is_no_ticket(self):
        self.put("tickets/T-0001.md", "")
        self.put("tickets/T-0002.md", "\n" + ticket_text("building", "controls"))
        self.put("tickets/T-0003.md", "<<<<<<< HEAD\n" + ticket_text("building", "controls"))
        self.put("tickets/T-0004.md", two_versions("building", "done"))
        (self.game / "tickets" / "T-0005.md").mkdir()
        self.put("tickets/T-0006.md", ticket_text("done", "controls"))
        self.put("tickets/notes.md", "")
        none = "it does not begin with a line ---, its fields and a second line ---"
        found = self.unread()
        self.assertEqual(list(found), ["tickets/T-000%d.md" % n for n in (1, 2, 3, 4, 5)])
        self.assertEqual([found["tickets/T-000%d.md" % n] for n in (1, 2)], [none, none])
        for n in (3, 4):
            self.assertTrue(found["tickets/T-000%d.md" % n].startswith("git could not put two versions of it together"), n)
        self.assertTrue(found["tickets/T-0005.md"].startswith("cannot read: "), found)

    def test_a_ticket_as_windows_or_the_studio_writes_it_can_be_read(self):
        text = ticket_text("ready", "controls")
        for sound in (text, text.replace("\n", "\r\n"), "\ufeff" + text, "---\nid: T-0001\n---"):
            self.assertIsNone(ms.ticket_fault(sound), sound)


class StateTests(unittest.TestCase):
    def test_the_six_states(self):
        done = {"stage": "slice", "seq": 3}
        for needed, mark, open_ids, finished_ids, state in (
            ("later", None, [], [], "decide later"),
            ("later", None, ["T-0001"], ["T-0002"], "decide later"),
            ("no", None, [], [], "not needed"),
            ("no", None, ["T-0001"], [], "not needed"),
            ("yes", None, [], [], "not started"),
            ("yes", None, ["T-0001"], [], "in progress"),
            ("yes", None, ["R-0001"], ["T-0002"], "in progress"),
            ("yes", None, [], ["T-0002"], "work finished"),
            ("yes", done, [], ["T-0002"], "done for this stage"),
            ("yes", done, [], [], "done for this stage"),
            ("yes", done, ["T-0001"], [], "done for this stage"),
        ):
            self.assertEqual(ms.state_of(needed, mark, open_ids, finished_ids), state)
        self.assertEqual(ms.STATES, ("decide later", "not needed", "not started", "in progress", "work finished",
                                     "done for this stage"))

    def test_rows_join_the_map_the_marks_and_the_work(self):
        game = game_file(idea=entry("yes", done={"stage": "concept", "seq": 2}), core_loop=entry("yes"),
                         controls=entry("yes"), menus=entry("no", "One screen."))
        requests = {"R-0001": request("approved", "controls", tickets=["T-0001"])}
        tickets = {"T-0001": ticket_text("building", "controls", "R-0001")}
        rows = ms.rows(studio_map(), game, requests, tickets)
        self.assertEqual([(r["id"], r["stage"], r["state"]) for r in rows],
                         [("idea", "concept", "done for this stage"), ("core-loop", "concept", "not started"),
                          ("controls", "slice", "in progress"), ("menus", "milestone", "not needed"),
                          ("known-problems", "release", "decide later")])
        self.assertEqual(rows[2], {"id": "controls", "stage": "slice", "title": "Title of controls", "needed": "yes",
                                   "reason": "", "done": None, "open": ["T-0001"], "finished": [],
                                   "state": "in progress"})
        self.assertEqual(rows[0]["done"], {"stage": "concept", "seq": 2})
        self.assertEqual(rows[3]["reason"], "One screen.")

    def test_a_game_with_no_file_reads_as_all_decide_later(self):
        rows = ms.rows(studio_map(), None, {}, {})
        self.assertEqual([r["state"] for r in rows], ["decide later"] * 5)
        self.assertEqual([r["needed"] for r in rows], ["later"] * 5)

    def test_a_part_the_file_lacks_reads_as_decide_later(self):
        game = game_file(controls=entry("yes"))
        del game["parts"]["menus"]
        states = {r["id"]: r["state"] for r in ms.rows(studio_map(), game, {}, {})}
        self.assertEqual(states["menus"], "decide later")
        self.assertEqual(states["controls"], "not started")

    def test_work_on_a_part_the_map_does_not_have_is_in_no_row(self):
        rows = ms.rows(studio_map(), game_file(), {}, {"T-0001": ticket_text("ready", "boss-fight")})
        self.assertEqual([r["open"] for r in rows], [[]] * 5)

    def test_rows_reads_the_real_loaders(self):
        game = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, game, True)
        (game / "requests").mkdir()
        (game / "tickets").mkdir()
        (game / "requests" / "R-0001.json").write_text(json.dumps(request("draft", "core-loop")), encoding="utf-8")
        (game / "tickets" / "T-0001.md").write_text(ticket_text("done", "controls"), encoding="utf-8")
        ms.write_game_map(game, game_file(core_loop=entry("yes"), controls=entry("yes")))
        found, problems = ms.read_game_map(game, studio_map())
        self.assertEqual(problems, [])
        rows = ms.rows(studio_map(), found, request_schema.load_all(game)[0], request_schema.read_tickets(game))
        self.assertEqual({r["id"]: r["state"] for r in rows if r["needed"] == "yes"},
                         {"core-loop": "in progress", "controls": "work finished"})


class NextPartTests(unittest.TestCase):
    def next_id(self, game, requests=None, tickets=None):
        row = ms.next_part(ms.rows(studio_map(), game, requests or {}, tickets or {}))
        return None if row is None else row["id"]

    def test_a_new_game_starts_at_the_first_part(self):
        self.assertEqual(self.next_id(game_file()), "idea")
        self.assertEqual(self.next_id(None), "idea")

    def test_settled_parts_are_passed_over(self):
        done = {"stage": "concept", "seq": 1}
        self.assertEqual(self.next_id(game_file(idea=entry("yes", done=done))), "core-loop")
        self.assertEqual(self.next_id(game_file(idea=entry("no", "It is a clone of Pong."))), "core-loop")

    def test_an_undecided_part_of_an_earlier_stage_comes_before_open_work_in_a_later_one(self):
        done = {"stage": "concept", "seq": 1}
        game = game_file(idea=entry("yes", done=done), controls=entry("yes"))
        self.assertEqual(self.next_id(game, tickets={"T-0001": ticket_text("building", "controls")}), "core-loop")

    def test_every_open_state_can_be_the_suggestion(self):
        done = {"stage": "concept", "seq": 1}
        game = game_file(idea=entry("yes", done=done), core_loop=entry("yes", done=done), controls=entry("yes"))
        self.assertEqual(self.next_id(game), "controls")  # not started
        self.assertEqual(self.next_id(game, tickets={"T-0001": ticket_text("qa", "controls")}), "controls")
        self.assertEqual(self.next_id(game, tickets={"T-0001": ticket_text("done", "controls")}), "controls")

    def test_the_earliest_stage_with_an_open_part_wins_whatever_comes_later(self):
        done = {"stage": "concept", "seq": 1}
        game = game_file(idea=entry("yes", done=done), core_loop=entry("yes", done=done),
                         controls=entry("no", "Mouse only."), known_problems=entry("yes"))
        self.assertEqual(self.next_id(game), "menus")

    def test_nothing_is_suggested_when_every_part_is_settled(self):
        done = {"stage": "release", "seq": 1}
        game = game_file(**{pid.replace("-", "_"): entry("yes", done=done) for pid in ms.part_ids(studio_map())})
        self.assertIsNone(self.next_id(game))
        self.assertIsNone(ms.next_part([]))

    def test_there_is_a_plain_reason_for_every_open_state(self):
        self.assertEqual(set(ms.WHY_NEXT), set(ms.OPEN_STATES))
        self.assertEqual(ms.WHY_NEXT["decide later"], "Nobody has said yet whether this game needs it.")
        self.assertEqual(ms.WHY_NEXT["not started"], "The game needs it and nothing has been started.")
        self.assertEqual(ms.WHY_NEXT["in progress"], "Work on it is still open.")
        self.assertEqual(ms.WHY_NEXT["work finished"], "The work is finished. It waits for you to say it is done.")


if __name__ == "__main__":
    unittest.main()
