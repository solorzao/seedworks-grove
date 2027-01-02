"""The first piece of a game is small, and every piece after it too: what one ticket may promise (C1, P4), how that is counted, which ways round it there
are, and who tells the person when one cannot be cut."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import unittest
from unittest import mock

from studio_case import REPO, Base

import factory_common as fc
import grow
import test_p_page_cards as cards
import test_p_whats_next
import test_vv_flow
import older
import records
import request
import sketch
import ticket as ticket_tool
import weight
import whats_next
import wish

MOST, WORDS = ticket_tool.MOST_PROMISES, ticket_tool.MOST_WORDS
WHY = "The walk, the lamps and the fog are one rule, and each half alone stops the evening."


def promises(n, words=5):
    """n promises of so many words each."""
    return ["- [ ] " + " ".join(["The", "lamp", *["burns"] * (words - 2)]) for _ in range(n)]


class ToolCase(Base):
    def run_tool(self, *argv, **env):
        """(exit code, stdout, stderr) of the command line, for whom these variables name."""
        argv = [str(a) for a in argv]
        argv[1:1] = ["--project-dir", str(self.game)]
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            try:
                code = ticket_tool.main(argv)
            except SystemExit as stop:
                code = 0 if stop.code in (0, None) else 1
                err.write("" if isinstance(stop.code, int) else str(stop.code))
        return code, out.getvalue(), err.getvalue()

    def piece(self, lines, **more):
        return ticket_tool.new_ticket(self.game, "A piece", acceptance=lines, out_of_scope=["- Sound."], **more)

    def path(self, tid="T-0001"):
        return self.game / "tickets" / (tid + ".md")

    def meta(self, tid="T-0001"):
        return records.split_front_matter(records.read_text(self.path(tid)))[0]

    def write(self, lines, tid="T-0001", under="## Acceptance criteria"):
        """These lines behind what stands under a heading."""
        self.path(tid).write_text(ticket_tool.fill_section(records.read_text(self.path(tid)), under[3:], lines), encoding="utf-8", newline="\n")


class SizeTests(unittest.TestCase):
    """What counts, and what does not."""

    def size(self, wanted, rest="", before=""):
        return ticket_tool.size_of("\n# T-0001: A long title that counts for nothing\n%s\n## Acceptance criteria\n<!-- One per line. -->\n%s\n\n## Out of scope\n"
                                   "- Everything else that one could think of\n\n## Evidence\n- a\n- b\n%s" % (before, wanted, rest))

    def test_each_line_with_a_mark_is_a_promise_at_whatever_depth(self):
        for wanted, size in (("- [ ] The fox walks.", (1, 3)), ("- [ ] The fox walks.\n- [x] It jumps.", (2, 5)), ("* The fox walks.\n1. It jumps.\n2) It digs.", (3, 7)),
                             ("- [ ] The fox\n  walks far\n  - at night\n  - at noon", (3, 8)), ("", (0, 0)), ("-\n- [ ]\n***", (0, 0))):
            with self.subTest(wanted):
                self.assertEqual(self.size(wanted), size)

    def test_a_paragraph_without_a_mark_is_one_too(self):
        self.assertEqual(self.size("The fox walks.\nAnd it jumps.\n\nIt digs."), (2, 8))
        self.assertEqual(self.size("All of these hold:\n\n- it walks\n- it jumps"), (2, 8), "what only leads to a list promises nothing")
        self.assertEqual(self.size("All of these hold:\n\nit walks"), (2, 6))

    def test_words_count_wherever_they_stand(self):
        """Else what is too much for the list would only move under another heading, or in front of the first."""
        self.assertEqual(self.size("- [ ] It walks.", "\n## Notes\n- Built after that one\n- `Assets/Sim/Fox.cs`\n"), (1, 7))
        self.assertEqual(self.size("- [ ] It walks.", before="\nAlso it jumps and digs.\n"), (1, 7))
        self.assertEqual(self.size("- [ ] It walks.\n\n### And more\nIt jumps."), (2, 6))

    def test_a_writing_without_spaces_has_words_as_well(self):
        self.assertEqual(self.size("- [ ] キツネは夜の村を歩いてランプに火をともす。")[0], 1)
        self.assertGreater(self.size("- [ ] キツネは夜の村を歩いてランプに火をともす。")[1], 6)

    def test_a_long_line_counts_once_for_each_forty_words(self):
        """"It looks like the picture" had 75 words and nine things in it, and one more line would still have been allowed (pass1)."""
        for words, counted in ((1, 1), (40, 1), (41, 2), (80, 2), (81, 3)):
            with self.subTest(words):
                self.assertEqual(self.size("- [ ] " + "word " * words), (counted, words))
        self.assertEqual(self.size("- [ ] %s\n      %s\n- [ ] It digs." % ("word " * 30, "more " * 11)), (3, 43), "it goes on in the next line")
        self.assertEqual(self.size("- [ ] %s\n\n  %s" % ("word " * 30, "more " * 11)), (2, 41), "and behind an empty one")
        self.assertEqual(self.size("%sholds:\n- it walks" % ("word " * 60)), (1, 63), "what only leads to a list promises nothing, however long")

    def test_the_pieces_of_a_game_that_came_soon_fit_and_the_ones_that_took_hours_do_not(self):
        fits = lambda n, words: ticket_tool._fits((n, words))  # noqa: E731
        self.assertTrue(fits(MOST, WORDS) and fits(9, 325) and fits(4, 107))
        self.assertFalse(fits(MOST + 1, 100) or fits(3, WORDS + 1) or fits(23, 735) or fits(21, 702) or fits(15, 681))


class LimitTests(ToolCase):
    """C1: `ready` takes no piece that promises too much, and says what to do."""

    def test_a_piece_that_is_small_enough_goes_on_and_the_log_says_its_size(self):
        self.piece(promises(MOST, 40))
        self.assertEqual(self.run_tool("move", "T-0001", "ready"), (0, "T-0001: backlog -> ready\n", ""))
        self.assertEqual(self.log()[-1]["data"], {"title": "A piece", "from": "backlog", "to": "ready", "promises": MOST, "words": 400})

    def test_one_that_is_too_large_is_refused_in_plain_words(self):
        for tid, lines, size in (("T-0001", promises(MOST + 13), (23, 115)), ("T-0002", promises(11, 40), (11, 440)), ("T-0003", promises(3, 150), (12, 450))):
            with self.subTest(size):
                self.piece(lines)
                before = self.path(tid).read_bytes()
                code, out, err = self.run_tool("move", tid, "ready")
                self.assertEqual((code, out, self.path(tid).read_bytes()), (1, "", before))
                self.assertTrue(err.startswith("BLOCKED [C1] C1 ticket contract (P4): %s is too large for one piece: it promises %d things in %d words, and there is room for "
                                               "%d in %d. That is work for at least %d pieces" % (tid, *size, MOST, WORDS, 3 if size[0] == 23 else 2)), err)
                for said in ("the tech lead's to decide", "leaves the game whole", "python tools/ticket.py new --project-dir %s --title" % fc.typed(self.game),
                             "python tools/ticket.py move --project-dir %s %s ready --whole" % (fc.typed(self.game), tid), "## Notes", "A line counts once for each 40 words"):
                    self.assertIn(said, err)
                e = self.log()[-1]
                self.assertEqual((e["type"], e["control"], e["ticket"], e["data"]), ("control.blocked", "C1", tid, {"promises": size[0], "words": size[1], "to": "ready"}))
                self.assertNotIn("\n", e["summary"])

    def test_no_stage_is_a_way_round_it(self):
        self.piece(promises(MOST + 1))
        for before in ("backlog", "blocked"):
            self.assertEqual(self.run_tool("move", "T-0001", before)[0], 0)
            for stage in ("ready", "building", "review", "qa", "done"):
                with self.subTest(before=before, stage=stage):
                    code, _, err = self.run_tool("move", "T-0001", stage)
                    self.assertEqual((code, self.meta()["stage"]), (1, before), err)
                    self.assertIn("too large for one piece", err)

    def test_what_goes_on_later_is_counted_once_more(self):
        """The person's words after playing the sketch went into the ticket that was in `ready` already: so the first pieces got their 23 promises."""
        self.piece(promises(8))
        self.run_tool("move", "T-0001", "ready")
        self.assertEqual(self.run_tool("move", "T-0001", "ready"), (0, "T-0001: is in stage ready already\n", ""))
        self.write(promises(7))
        for stage in ("building", "ready"):
            code, _, err = self.run_tool("move", "T-0001", stage)
            self.assertEqual((code, self.meta()["stage"]), (1, "ready"))
            self.assertIn("T-0001 is too large for one piece, for it has grown since it went to ready: it promises 15 things", err)
        self.assertIn("(15 promises in 75 words: too much for one piece)", self.run_tool("list")[1])

    def test_the_list_says_the_size_of_each_that_waits(self):
        """Two who cut a plan asked the code for it: the page tells them where the middle lies, and no tool told them where they stand."""
        self.piece(promises(6))
        self.piece(promises(30), kind="playtest")
        self.piece([])
        self.assertEqual(self.run_tool("list")[1], "T-0001  backlog   A piece (6 promises in 30 words)\nT-0002  backlog   A piece\nT-0003  backlog   A piece\n")
        for stage in ("ready", "building"):
            self.run_tool("move", "T-0001", stage)
        self.assertIn("T-0001  building  A piece\n", self.run_tool("list")[1], "its builder has it in front of them")

    def test_a_stage_that_was_only_written_by_hand_has_never_been_counted(self):
        self.piece(promises(MOST + 1))
        self.path().write_text(records.set_front_matter(records.read_text(self.path()), "stage", "ready"), encoding="utf-8", newline="\n")
        self.assertEqual(self.run_tool("move", "T-0001", "building")[0], 1)


class UnderWayTests(ToolCase):
    """Nobody is stuck after the studio was brought up to date."""

    def before(self, *stages):
        """A large ticket that an older studio has moved, which wrote no numbers."""
        tid, was = self.piece(promises(23, 30)), "backlog"
        for stage in stages:
            fc.emit("ticket.moved", "%s: %s -> %s" % (tid, was, stage), project="demo", ticket=tid, data={"title": "A piece", "from": was, "to": stage})
            self.path(tid).write_text(records.set_front_matter(records.read_text(self.path(tid)), "stage", stage), encoding="utf-8", newline="\n")
            was = stage
        return tid

    def test_what_was_ready_already_goes_on(self):
        for stages in (["ready"], ["ready", "building"], ["ready", "building", "review", "qa"], ["ready", "blocked"], ["ready", "building", "blocked"]):
            with self.subTest(stages):
                tid = self.before(*stages)
                if stages[-1] == "blocked":  # one that never had a copy goes back to ready
                    self.assertEqual(self.run_tool("move", tid, "ready")[0], 0)
                self.assertEqual(self.run_tool("move", tid, "ready" if stages[-1] in ("review", "qa") else "building")[0], 0)
                self.assertEqual(self.run_tool("move", tid, "building")[0], 0)

    def test_what_waited_in_the_backlog_is_counted(self):
        for stages in ([], ["blocked"]):
            with self.subTest(stages):
                self.assertEqual(self.run_tool("move", self.before(*stages), "ready")[0], 1)

    def test_one_that_the_log_does_not_know_is_left_alone(self):
        tid = self.before("ready")
        self.events.unlink()
        self.assertEqual(self.run_tool("move", tid, "building")[0], 0)

    def test_work_that_was_begun_may_grow(self):
        """What a builder, QA or the person have found out meanwhile belongs into the ticket that is being built."""
        tid = self.piece(promises(9))
        for stage in ("ready", "building"):
            self.assertEqual(self.run_tool("move", tid, stage)[0], 0)
        self.write(promises(9))
        for stage in ("blocked", "building", "ready", "building"):
            self.assertEqual(self.run_tool("move", tid, stage)[0], 0, stage)


class WholeTests(ToolCase):
    """What cannot be cut goes on with a reason that the person reads."""

    def test_the_reason_stands_in_the_ticket_and_in_the_log(self):
        self.piece(promises(MOST + 1))
        self.assertEqual(self.run_tool("move", "T-0001", "ready", "--whole", WHY + "\n"), (0, "T-0001: backlog -> ready\n", ""))
        self.assertEqual((self.meta()["whole"], self.meta()["stage"]), (WHY, "ready"))
        self.assertEqual(self.log()[-1]["data"]["whole"], WHY)
        self.assertEqual(self.run_tool("move", "T-0001", "building")[0], 0)
        self.assertNotIn("whole", self.log()[-1]["data"])

    def test_one_in_ready_that_has_grown_gets_it_too(self):
        self.piece(promises(MOST))
        self.run_tool("move", "T-0001", "ready")
        self.write(promises(1))
        self.assertEqual(self.run_tool("move", "T-0001", "ready", "--whole", WHY), (0, "T-0001: ready -> ready\n", ""))
        self.assertEqual(self.run_tool("move", "T-0001", "building")[0], 0)

    def test_it_is_a_sentence_and_goes_with_ready_alone(self):
        self.piece(promises(MOST + 1))
        for stage, why in (("ready", "It is whole."), ("ready", ""), ("ready", "- - - - - - -"), ("ready", "because " * 41), ("building", WHY), ("blocked", WHY)):
            with self.subTest(stage=stage, why=why[:20]):
                code, out, err = self.run_tool("move", "T-0001", stage, "--whole", why)
                self.assertEqual((code, out, self.meta().get("whole")), (1, "", None))
                self.assertIn("T-0001 was not moved: --whole ", err)

    def test_it_is_the_tech_leads_word(self):
        """A piece that the person's words beside their yes had made too large was waved through by the conversation that builds, with the reason that the page calls none."""
        self.piece(promises(MOST + 1))
        before = self.path().read_bytes()
        for role, said in ((None, "is the tech lead's to say. Start the `tech-lead` agent"), ("qa", "is the tech lead's to say"), ("builder", "BLOCKED [C12]")):
            with self.subTest(role):
                code, _, err = self.run_tool("move", "T-0001", "ready", "--whole", WHY, CLAUDECODE="1", **({"STUDIO_ROLE": role} if role else {}))
                self.assertEqual((code, self.path().read_bytes()), (1, before))
                self.assertIn(said, err)
        self.assertIn("words: too much for one piece)", self.run_tool("list")[1])
        self.assertEqual(self.run_tool("move", "T-0001", "ready", "--whole", WHY, CLAUDECODE="1", STUDIO_ROLE="tech-lead")[0], 0)
        self.assertEqual(self.meta()["whole"], WHY)
        self.assertIn("words, whole: %s)" % WHY, self.run_tool("list")[1], "the page says to cut what the list calls too large")

    def test_nobody_reads_a_reason_for_what_is_small(self):
        self.piece(promises(MOST + 1))
        self.run_tool("move", "T-0001", "ready", "--whole", WHY)
        text = records.read_text(self.path())
        self.path().write_text(text.replace(promises(1)[0] + "\n", "", 1), encoding="utf-8", newline="\n")
        self.assertEqual(self.run_tool("move", "T-0001", "ready")[0], 0)
        self.assertNotIn("whole", self.meta())
        self.piece(promises(2))
        code, out, _ = self.run_tool("move", "T-0002", "ready", "--whole", WHY)
        self.assertEqual((code, "whole" in self.meta("T-0002")), (0, False))
        self.assertIn("NOTE It is small enough", out)


class WrittenByToolsTests(ToolCase):
    """A limit that a tool's own ticket breaks would stop a studio that works by itself."""

    def plan(self, *outcomes):
        wanted = [{"outcome": "word " * words, "check": "sim-test", "evidence": "a test"} for words in outcomes]
        return request._ticket_plan("R-0001", {"goal": "The bounce shows", "ruled_out": [], "done_when": wanted})

    def test_what_is_left_over_goes_on_however_much_it_is(self):
        """The conversation lands the piece, and nobody types `--whole` there: the tool gives the reason itself."""
        self.piece(promises(2))
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):
            there = ticket_tool.leave_over(self.game, "T-0001", ["Lamp %d is too bright" % n for n in range(MOST + 2)])
        self.assertEqual((self.meta(there)["stage"], self.meta(there)["whole"][:26]), ("ready", "These are the small things"))

    def test_a_request_becomes_tickets_that_leave_the_tech_lead_room(self):
        for outcomes, shared in (([40] * 3, [3]), ([40] * 4, [2, 2]), ([40] * 5, [3, 2]), ([100] * 3, [2, 1]), ([200] * 2, [1, 1]), ([500], [1]), ([], [])):
            with self.subTest(outcomes):
                plan = self.plan(*outcomes)
                self.assertEqual([len(one["acceptance"]) for one in plan], shared)
                self.assertEqual([one["title"].endswith(" of %d)" % len(shared)) for one in plan], [len(shared) > 1] * len(shared))
        for one in self.plan(*[40] * 6):
            self.assertLessEqual(ticket_tool.size_of("## Acceptance criteria\n%s" % "\n".join(one["acceptance"]))[1], WORDS - 150)

    def test_what_every_new_game_has_is_one_ticket(self):
        """Its copy is laid by the request's number, and a second ticket would be laid with the same things once more (tools/older.py)."""
        seen = [offer[3] for offer in older.OFFERS]
        half = -(-len(seen) // 2)
        self.assertEqual(len(self.plan(*[sum(len(one.split()) for one in some) + 10 for some in (seen[:half], seen[half:])], 30)), 1)

    def test_make_the_game_lighter_goes_to_ready_by_itself_however_much_is_too_heavy(self):
        found = [{"what": what, "now": 123456, "may": 1234, "before": 12345, "where": "the market square of the harbour", "tick": 1234, "piece": "T-0012", "by": "studio",
                  "since": "T-0011", "grows": {"rounds": 6, "minutes": 9, "memory": 40, "nodes": 400}} for what in weight.SAYS]
        with mock.patch.object(weight, "due", lambda game: found), mock.patch.object(weight, "_where_it_grows", lambda one: "word " * 50):
            tid = weight.mend(self.game)
        self.assertEqual(self.meta(tid)["stage"], "ready")
        self.assertIn(self.log()[-1]["data"]["promises"], (MOST - 1, MOST))
        named = list([e for e in self.log() if e["type"] == "pulse.mending"][0]["data"]["numbers"])
        self.assertEqual(named, [one["what"] for one in found][:len(named)], "the others are not named, so they come next")
        self.assertGreaterEqual(len(named), MOST // 2)

    def test_kinds_that_nobody_builds_from_a_list_have_no_limit(self):
        for kind in ticket_tool.NOT_BUILT:
            with self.subTest(kind):
                tid = self.piece(promises(30), kind=kind, **({"experiment_ref": "E-0001"} if kind == "tuning" else {}))
                self.assertEqual(self.run_tool("move", tid, "ready")[0], 0)

    def test_what_the_person_wrote_beside_a_picture_counts_for_nothing(self):
        text = "\n".join("%d. This lamp is too small, and I want to see it from the door" % n for n in range(1, 31))
        wid = wish.make("demo", text)
        seen = self.root / ".studio" / "pointed" / (wid + ".png")
        with mock.patch.object(wish, "seen_by_them", lambda game, one: seen):
            tid = self.piece(["- [ ] The lamps are as the person says in %s" % wid, *promises(MOST - 1)])
            self.assertIn("  > 30. This lamp", records.read_text(self.path(tid)))
            self.assertEqual(self.run_tool("move", tid, "ready")[0], 0)
            self.assertEqual(self.log()[-1]["data"]["promises"], MOST)
            self.write(["  > A quotation that the person has never written"], tid)
            self.assertEqual(self.run_tool("move", tid, "ready")[0], 1)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class GoneTests(ToolCase):
    """The sketch was made and played, and its copy is not on this computer. `show` said that there is none, and two plans were cut without a look at it."""

    def git(self, *words):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=", *words], cwd=self.game.parent, check=True, capture_output=True, text=True).stdout.strip()

    def shown(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(sketch.show(self.game), 0)
        return out.getvalue()

    def played(self, commit):
        tid = self.piece(["- [ ] It is whole"], kind=ticket_tool.SKETCH_KIND)
        self.path(tid).write_text(records.set_front_matter(records.read_text(self.path(tid)), "stage", "done"), encoding="utf-8", newline="\n")
        fc.emit("ticket.saved", "saved", project="demo", ticket=tid, data={"commit": commit})

    def test_it_says_how_its_files_are_read(self):
        self.assertEqual(self.shown(), "There is no sketch of this game.\n")
        self.git("init", "-q")
        for name, text in (("Assets/Sim/Sketch.cs", "// the rules"), ("Assets/Game/SketchView.cs", "// the view"), ("Assets/ABOUT.txt", "Keys")):
            (self.game / name).parent.mkdir(parents=True, exist_ok=True)
            (self.game / name).write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "a sketch to play")
        self.played(self.git("rev-parse", "HEAD"))
        for its_own in (True, False):  # a game with a repository of its own, and one that lies in the studio's
            with self.subTest(its_own=its_own), mock.patch.object(fc, "studio_root", lambda start=None: self.root if its_own else self.game.parent):
                said = self.shown().splitlines()
                self.assertEqual(said[0], "T-0001, the sketch, was made and played, and its copy is not here. These print its files as they were last saved:")
                self.assertEqual([line.rpartition("/")[2] for line in said[1:-1]], ["Sketch.cs", "SketchView.cs", "ABOUT.txt"], "only what it has")
                self.assertEqual([" -C " in line for line in said[1:-1]], [its_own] * 3)
                self.assertEqual([self.git(*line.split()[1:]) for line in said[1:-1]], ["// the rules", "// the view", "Keys"], "each line does what it says")

    def test_when_git_does_not_have_it_either_it_says_what_may_bring_it(self):
        for commit in ("0" * 40, "--all", None):
            with self.subTest(commit):
                self.played(commit)
                said = self.shown()
                self.assertIn("its copy is not here. When another computer has carried it to GitHub, this brings it:  python tools/carry.py fetch --project-dir", said)
                self.assertNotIn("git show", said)
                self.assertNotIn("There is no sketch", said)


class TooLateTests(test_vv_flow.Beside):
    """Several agents are at work on a piece at once. What one of them does can come too late, and then it undid what was decided meanwhile (C12, P6)."""
    PROMISES, handed_over, says = (getattr(test_vv_flow.LeftOverTests, name) for name in ("PROMISES", "handed_over", "says"))

    def moves(self, stage, role=None, *more):
        """(exit code, what was said) of `ticket.py move` of T-0001 by whoever has this role."""
        said = io.StringIO()
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": role} if role else {}), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            return ticket_tool.main(["move", "--project-dir", str(self.game), "T-0001", stage, *more]), said.getvalue()

    def meta(self):
        return records.split_front_matter(records.read_text(self.game / "tickets" / "T-0001.md"))[0]

    def sent_back_and_mended(self):
        """The reviewer says no while qa still looks. The builder mends that and hands it over again."""
        copy = self.handed_over()
        self.assertEqual(self.says("reviewer", "review verdict: changes requested", findings="the ball is blue and not red")[0], 0)
        self.assertEqual(self.moves("building", "builder")[0], 0)
        test_vv_flow.write(copy, {"Assets/Sim/Rules.cs": "class Rules { int red; }\n"})
        self.yes("save", "T-0001", "-m", "T-0001: the ball is red", role="builder")

    def test_what_they_have_given_up_stays_given_up_while_agents_are_at_it(self):
        """The builder's next move took it back, or that of qa, without a word, and the piece that the person did not want landed."""
        self.sent_back_and_mended()
        self.move("T-0001", "blocked", give_up=True)
        before = (self.game / "tickets" / "T-0001.md").read_bytes()
        for role, stage in (("builder", "building"), ("builder", "review"), ("builder", "blocked"), ("qa", "building"), ("qa", "qa"), ("tech-lead", "ready"), ("reviewer", "done")):
            with self.subTest(role=role, stage=stage):
                code, said = self.moves(stage, role)
                self.assertEqual((code, (self.game / "tickets" / "T-0001.md").read_bytes()), (1, before), said)
                self.assertIn("BLOCKED [C12] C12 worktree isolation (P6): the person has given T-0001 up, so nothing of it goes on. End your work now", said)
                last = fc.read_log()[0][-1]
                self.assertEqual((last["type"], last["control"], last["actor"], last["ticket"]), ("control.blocked", "C12", role, "T-0001"))
        self.no("verify", "T-0001", role="qa")
        self.no("land", "T-0001")
        self.assertEqual(self.moves("building"), (0, "T-0001: blocked -> building (not given up any more)\n"), "they want it after all, and say so")
        self.assertEqual(self.moves("review", "builder")[0], 0)

    def test_what_was_landing_at_that_moment_is_in_the_game(self):
        """`finish` says so: else the ticket would stay open for ever, with its work in the game."""
        self.handed_over()
        self.move("T-0001", "blocked", give_up=True)
        with mock.patch.object(fc, "not_the_person", return_value="the studio works by itself"):
            self.assertEqual(self.moves("review")[0], 1)
            self.assertEqual(self.moves("done")[0], 0)

    def test_a_no_about_an_older_save_does_not_send_the_mended_piece_back(self):
        """qa was in a long command meanwhile. Its no counted for what was there by then, and cost a whole round for a point that was mended."""
        self.sent_back_and_mended()
        self.assertEqual(self.says("qa", "QA verdict: no", findings="the lamp never goes out")[0], 0, "while it is being mended, its builder hears of it")
        test_vv_flow.write(self.copy_of("T-0001"), {"Assets/Sim/Lamp.cs": "class Lamp { }\n"})
        self.yes("save", "T-0001", "-m", "T-0001: the lamp goes out", role="builder")
        self.assertEqual(self.moves("review", "builder")[0], 0)
        for what, (code, said) in (("the note", self.says("qa", "QA verdict: no", findings="the ball is blue", small="none")), ("the move", self.moves("building", "qa"))):
            with self.subTest(what):
                self.assertEqual((code, "it was handed over again since you looked at it" in said), (1, True), said)
                self.assertIn("python tools/worktree.py points --project-dir", said)
        self.assertEqual(self.meta()["stage"], "review")
        self.assertNotIn("T-0001", whats_next._unmended("pong"), "nobody is sent to mend it")
        self.assertEqual(self.moves("qa", "qa")[0], 0)
        self.assertEqual(self.says("qa", "QA verdict: no", findings="the ball is blue at night", small="none")[0], 0, "it looks at this one, and its point holds")
        self.assertEqual(self.moves("building", "qa")[0], 0)


class WhoIsNamedTests(test_p_whats_next.NextBase):
    """The list of what goes on sends nobody to work that a tool refuses, and ends whoever is at work for nothing."""

    def test_who_is_at_work_on_what_was_given_up_is_ended(self):
        self.ticket("T-0001", "blocked", given_up=True)
        self.ticket("T-0002", "blocked")
        view = self.view()
        view["studio"].update(unsaved=1, taken_out=0)
        view["working"] = [{"project": "demo", "role": role, "ticket": tid, "quiet": False, "since": ""} for role, tid in (("builder", "T-0001"), ("qa", "T-0001"), ("builder", "T-0002"))]
        how = whats_next.items(view)["now"][0]["how"]
        self.assertIn(". They have given T-0001 up: end the builder agent that is at work on it. They have given T-0001 up: end the qa agent that is at work on it", how)
        self.assertNotIn("T-0002", how)

    def test_one_that_has_grown_too_large_goes_to_the_tech_lead(self):
        """It was named to be built. Its copy and perhaps its tests were made, and then the move to `building` refused it."""
        self.slice()
        for n in (1, 2):
            tid = ticket_tool.new_ticket(self.game, "Piece %d" % n, acceptance=promises(MOST), out_of_scope=["- Sound."])
            self.assertEqual(self.call(ticket_tool.move_ticket, self.game, tid, "ready")[0], 0)
        path = self.game / "tickets" / "T-0001.md"
        path.write_text(ticket_tool.fill_section(records.read_text(path), "Acceptance criteria", promises(MOST + 3)), encoding="utf-8", newline="\n")

        def named():
            return {one["kind"]: one["ids"] for one in self.items()["now"] if one["kind"] in ("build", "sort")}
        self.assertEqual(named(), {"build": ["T-0002"], "sort": ["T-0001"]})
        self.assertEqual(self.one("sort")["text"], 'Cut the piece "Piece 1" into smaller ones')
        self.assertIn("The tech-lead agent, in the background, for T-0001 of ", self.one("sort")["how"])
        self.assertEqual(self.call(ticket_tool.move_ticket, self.game, "T-0001", "ready", whole=WHY)[0], 0)
        self.assertEqual(named(), {"build": ["T-0001", "T-0002"]}, "the tech lead has said why it stays whole")


class CardTests(unittest.TestCase):
    """The plan's card stays one look, with a dozen small pieces as with three, and says why one of them is large."""

    def run_page(self, steps):
        """The page that test_p_page_cards.py plays, with the tickets that `steps` gives it."""
        known = cards.FAKE.replace("stateOf = () => ({ tickets: { list: [] } })", "stateOf = () => ({ tickets: { list: tickets } })")
        self.assertNotEqual(known, cards.FAKE)
        with mock.patch.object(cards, "FAKE", known):
            return cards.TestCards.run_page(self, steps)

    def card(self, pieces, whole=""):
        shown = [{"name": "docs/spec.md", "text": "# The rules\nOne."}] + [{"name": "tickets/T-%04d.md" % n, "text": "# T-%04d: Piece %d\nIt hops." % (n, n)} for n in range(2, 2 + pieces)]
        its = [{"id": "T-%04d" % n, "title": "Piece %d" % n, "whole": whole if n == 3 else ""} for n in range(2, 2 + pieces)]
        folds, words = self.run_page("const tickets = %s;\n" % json.dumps(its) + """ask({ about: ["frog plan"], shown: %s, fields: [{ ...FIELDS[0], id: "plan", choices: [{ id: "yes", label: "Yes", means: "" }] }] });
            const box = draw(questionStop(studio.waiting[0])).querySelectorAll(".texts")[0], top = (e) => e.kids[0].children.filter((k) => k.tag === "details");
            say(top(box).map((d) => d.kids[0].textContent)); say(box.textContent);""" % json.dumps(shown))
        return folds, words

    def test_a_dozen_pieces_are_the_first_one_and_one_line(self):
        folds, words = self.card(12, WHY)
        self.assertEqual(folds, ["The rules", "Piece 2", "The 11 pieces after it"])
        self.assertIn("What comes first", words)
        self.assertTrue(words.endswith("\u201cPiece 3\u201d is a large piece: " + WHY), words[-200:])

    def test_two_pieces_stand_as_they_did(self):
        folds, words = self.card(2)
        self.assertEqual(folds, ["The rules", "Piece 2", "Piece 3"])
        self.assertNotIn("large", words)


class BesideTests(unittest.TestCase):
    """While the first piece is being built two small ones can be begun on it, and not only a line of them (tools/whats_next.py, tools/worktree.py)."""

    def ahead(self, *behind, tested=("T-0002",)):
        """What the list says while T-0002 is built, and `behind` were begun on it or on each other: (the ticket, the one it was begun on)."""
        its = {tid: {"id": tid, "kind": "code", "stage": "building", "given_up": False} for tid in ("T-0002", "T-0003", "T-0004")}
        here = [its["T-0002"], *(its[tid] for tid, _ in behind)]
        return whats_next._tests_ahead(here, {tid: (its[on], False) for tid, on in behind}, set(tested)) % {"place": "games/frog"}

    def test_the_second_one_begins_on_the_first_piece_too(self):
        self.assertIn("One that has to wait for T-0002 gets its copy and its tests now: python tools/worktree.py create --project-dir games/frog <its id> --after T-0002", self.ahead())
        self.assertNotIn("beside", self.ahead())
        one = self.ahead(("T-0003", "T-0002"))
        self.assertEqual(one, ". One whose `## Files` are its own, beside what was begun on T-0002 already, gets its copy and its tests now: "
                              "python tools/worktree.py create --project-dir games/frog <its id> --after T-0002")
        both = self.ahead(("T-0003", "T-0002"), tested=("T-0002", "T-0003"))
        self.assertTrue(both.startswith(one) and both.endswith(". One that has to wait for T-0003 gets its copy and its tests now: python tools/worktree.py create "
                                                               "--project-dir games/frog <its id> --after T-0003"), both)

    def test_no_more_than_three_go_on_together_and_what_has_no_tests_yet_waits(self):
        every = ("T-0002", "T-0003", "T-0004")
        self.assertEqual(self.ahead(("T-0003", "T-0002"), ("T-0004", "T-0002"), tested=every), "", "two on the first")
        self.assertEqual(self.ahead(("T-0003", "T-0002"), ("T-0004", "T-0003"), tested=every), "", "a line of three")
        self.assertEqual(self.ahead(tested=()), "")


class GrownTests(unittest.TestCase):
    """The first piece is as small as its ticket says: nobody is told to build all that the spec has beyond it."""

    def test_the_builder_and_those_who_judge_go_by_the_ticket(self):
        told = " ".join(grow.for_ticket("Frog", "T-0001", [], [], []))
        self.assertIn("builder: what this ticket promises and the sketch has not", told)
        self.assertIn("What the spec has beyond the ticket other tickets bring", told)
        pages = {name: (REPO / (".claude/agents/%s.md" % name)).read_text(encoding="utf-8") for name in ("builder", "reviewer", "qa")}
        self.assertIn("What is left is what lies between it and the ticket. What the spec has beyond that other tickets bring", pages["builder"])
        self.assertIn("What the spec says and no line of the ticket promises is none: another ticket brings it", pages["reviewer"])
        self.assertIn("none for what the spec has beyond them", pages["qa"])


class PageTests(unittest.TestCase):
    """Who cuts the plan learns the limit before the tool refuses anything, and the page says the same numbers."""
    LEAD = (REPO / ".claude/agents/tech-lead.md").read_text(encoding="utf-8")

    def test_the_page_names_the_limit_of_the_tool_and_lies_below_it(self):
        cut = self.LEAD.split("\n## How the game is cut into pieces\n")[1].split("\n## ")[0]
        self.assertIn("The move to `ready` refuses more than %d promises or %d words" % (MOST, WORDS), cut)
        self.assertIn("five to nine promises in 150 to 350 words", cut)
        self.assertTrue(9 < MOST and 350 < WORDS)
        for piece in ("Its Acceptance criteria, ten at most", "`python tools/ticket.py list --project-dir <game>` says the size of each: look there after every change", "what was not beautiful yet against the tickets", "It leaves the game whole", "## Files", "## Notes", "in the order in which the person would like to see them",
                      "Nothing gets lost to make a ticket smaller", '`--whole "<why, in a sentence>"` behind `ready`'):
            self.assertIn(piece, cut)


if __name__ == "__main__":
    unittest.main()
