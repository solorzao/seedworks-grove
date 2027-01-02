"""Tests for tools/ticket.py: the ticket contract (C1), who may move a ticket (C12), its number, its folder and what the log says."""
import concurrent.futures
import contextlib
import io
import json
import os
import subprocess
import sys
import threading
import unittest
from unittest import mock

from studio_case import REPO, Base

import factory_common as fc
import records
import request_schema
import ticket as ticket_tool

FILLED = {"acceptance": ["- [ ] The ball bounces off the wall."], "out_of_scope": ["- Sound."]}


class TicketTests(Base):
    def test_c1_blocks_ready_when_sections_empty(self):
        import ticket
        tid = ticket.new_ticket(self.game, "Move paddle", "spec.md#2.1")
        self.assertEqual(tid, "T-0001")
        self.assertEqual(ticket.move_ticket(self.game, tid, "ready"), 1)
        self.assertIn("stage: backlog", (self.game / "tickets" / "T-0001.md").read_text(encoding="utf-8"))
        blocked = [e for e in self.log() if e["type"] == "control.blocked"]
        self.assertEqual(blocked[0]["control"], "C1")
        self.assertEqual(blocked[0]["ticket"], "T-0001")

    def test_c1_allows_ready_when_filled(self):
        import ticket
        tid = ticket.new_ticket(self.game, "Move paddle")
        p = self.game / "tickets" / (tid + ".md")
        text = p.read_text(encoding="utf-8")
        text = text.replace("## Acceptance criteria\n", "## Acceptance criteria\n- [ ] paddle moves 1 unit per tick\n")
        text = text.replace("## Out of scope\n", "## Out of scope\n- AI opponent\n")
        p.write_text(text, encoding="utf-8")
        self.assertEqual(ticket.move_ticket(self.game, tid, "ready"), 0)
        self.assertIn("stage: ready", p.read_text(encoding="utf-8"))
        moved = [e for e in self.log() if e["type"] == "ticket.moved"][0]
        self.assertEqual((moved["data"]["from"], moved["data"]["to"], moved["data"]["title"]),
                         ("backlog", "ready", "Move paddle"))
        created = [e for e in self.log() if e["type"] == "ticket.created"][0]
        self.assertEqual(created["data"]["title"], "Move paddle")

    def test_one_empty_section_still_blocks(self):
        import ticket
        tid = ticket.new_ticket(self.game, "X")
        p = self.game / "tickets" / (tid + ".md")
        p.write_text(p.read_text(encoding="utf-8").replace(
            "## Acceptance criteria\n", "## Acceptance criteria\n- [ ] something\n"), encoding="utf-8")
        self.assertEqual(ticket.move_ticket(self.game, tid, "ready"), 1)

    def test_ids_increment_and_other_stages_free(self):
        import ticket
        ticket.new_ticket(self.game, "A")
        self.assertEqual(ticket.new_ticket(self.game, "B"), "T-0002")
        self.assertEqual(ticket.move_ticket(self.game, "T-0001", "blocked"), 0)
        self.assertEqual(ticket.move_ticket(self.game, "T-0001", "nonsense"), 1)

    def test_an_id_that_is_taken_meanwhile_is_passed_over_and_its_ticket_stays(self):
        import ticket
        first = self.game / "tickets" / (ticket.new_ticket(self.game, "first") + ".md")
        before = first.read_bytes()
        real, answers = ticket.next_id, iter(["T-0001"])  # chosen before another command wrote T-0001
        with mock.patch.object(ticket, "next_id", lambda d: next(answers, None) or real(d)):
            self.assertEqual(ticket.new_ticket(self.game, "second"), "T-0002")
        text = (self.game / "tickets" / "T-0002.md").read_text(encoding="utf-8")
        self.assertIn("id: T-0002\ntitle: second\n", text)
        self.assertIn("# T-0002: second\n", text)
        with mock.patch.object(ticket, "next_id", return_value="T-0001"):
            with self.assertRaises(SystemExit) as stop:
                ticket.new_ticket(self.game, "third")
        self.assertIn("could not find a free ticket id", str(stop.exception))
        self.assertEqual(first.read_bytes(), before)
        self.assertEqual([e["ticket"] for e in self.log()], ["T-0001", "T-0002"])

    def test_a_ticket_that_cannot_be_written_leaves_no_file(self):
        import ticket
        with self.assertRaises(SystemExit) as stop:
            ticket.new_ticket(self.game, "half a character \ud83d")
        self.assertIn("STOP the ticket was not created: cannot write in ", str(stop.exception))
        self.assertEqual((list((self.game / "tickets").iterdir()), self.log()), ([], []))
        self.assertEqual(ticket.new_ticket(self.game, "a whole one"), "T-0001")

    def test_a_move_that_cannot_be_written_leaves_the_ticket_as_it_was(self):
        import ticket
        path = self.game / "tickets" / (ticket.new_ticket(self.game, "X") + ".md")
        before, err = path.read_bytes(), io.StringIO()
        with mock.patch("os.replace", side_effect=OSError("disk full")), contextlib.redirect_stderr(err):
            self.assertEqual(ticket.move_ticket(self.game, "T-0001", "blocked"), 1)
        self.assertTrue(err.getvalue().startswith("T-0001 was not moved: cannot write "), err.getvalue())
        self.assertEqual((path.read_bytes(), [p.name for p in path.parent.iterdir()]), (before, ["T-0001.md"]))


class ToolCase(Base):
    def setUp(self):
        super().setUp()
        self.path = self.game / "tickets" / "T-0001.md"

    def run_tool(self, *argv, project=None, **env):
        """(exit code, stdout, stderr) of the command line, for whom these variables name."""
        argv = [str(a) for a in argv]
        if "--project-dir" not in argv:
            argv[1:1] = ["--project-dir", str(project or self.game)]
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            try:
                code = ticket_tool.main(argv)
            except SystemExit as stop:
                code = 0 if stop.code in (0, None) else 1
                err.write("" if isinstance(stop.code, int) else str(stop.code))
        return code, out.getvalue(), err.getvalue()

    def move(self, stage, tid="T-0001", **env):
        return self.run_tool("move", tid, stage, **env)

    def body(self, acceptance, out_of_scope):
        self.path.write_text("---\nid: T-0001\ntitle: X\nstage: backlog\n---\n\n# T-0001: X\n\n%s\n%s\n## Evidence\n" % (
            acceptance, out_of_scope), encoding="utf-8", newline="\n")

    def stage(self):
        return records.split_front_matter(records.read_text(self.path))[0]["stage"]


class ContractTests(ToolCase):
    """C1: before anybody works on a ticket it says what is wanted, and what is not."""

    def test_no_stage_is_a_way_round_it(self):
        ticket_tool.new_ticket(self.game, "Move paddle")
        for before in ("backlog", "blocked"):
            self.assertEqual(self.move(before)[0], 0)
            for stage in ("ready", "building", "review", "qa", "done"):
                with self.subTest(before=before, stage=stage):
                    code, out, err = self.move(stage)
                    self.assertEqual((code, out, self.stage()), (1, "", before))
                    self.assertIn("BLOCKED [C1] C1 ticket contract (P1): T-0001 cannot move to %s; empty section(s): Acceptance criteria, Out of scope." % stage, err)
                    self.assertEqual(self.log()[-1]["data"], {"missing": ["Acceptance criteria", "Out of scope"], "to": stage})
        self.assertEqual([e["type"] for e in self.log()].count("ticket.moved"), 1)  # to blocked, and to nothing else

    def test_each_of_the_two_sections_is_asked_for(self):
        said = "- it bounces\n"
        for name, sections in (("Acceptance criteria", ("## Acceptance criteria\n", "## Out of scope\n" + said)),
                               ("Out of scope", ("## Acceptance criteria\n" + said, "## Out of scope\n"))):
            with self.subTest(name):
                self.body(*sections)
                self.assertIn("empty section(s): %s. Write them first.\n" % name, self.move("ready")[2])
        self.body("## Acceptance criteria\n" + said, "## Out of scope\n" + said)
        self.assertEqual(self.move("ready")[0], 0)

    def test_what_says_nothing_is_no_text(self):
        """An empty checkbox is the likeliest form of an empty section, for the template asks for checkboxes."""
        for empty in ("", "- [ ]", "- [ ] \n- [ ]\n-", "- [x]", "* [X]\n1. [ ]\n2)", "---", "***\n_ _ _", "### Must", "  ## \n#", "\u200b", "- [ ] \u200b\ufeff\u2060", "\u3164",
                      "\u00a0", "> ", "...", "- [ ] ?", "<!-- one\n- [ ] two -->", "<!-- a --> <!-- b -->", "| | |"):
            with self.subTest(empty):
                self.assertEqual(ticket_tool.c1_problems("## Acceptance criteria\n%s\n## Out of scope\n%s\n" % (empty, empty)), list(ticket_tool.REQUIRED_SECTIONS))

    def test_a_comment_that_nobody_closed_goes_on(self):
        for body in ("## Acceptance criteria\n<!-- one per line\n- [ ] it bounces\n\n## Out of scope\n- sound\n",
                     "<!--\n## Acceptance criteria\n- it bounces\n## Out of scope\n- sound\n-->\n"):
            self.assertEqual(ticket_tool.c1_problems(body), list(ticket_tool.REQUIRED_SECTIONS))
        self.body("## Acceptance criteria\n<!-- one per line\n- it bounces\n", "## Out of scope\n- sound\n")
        self.assertIn("A comment is not closed", self.move("ready")[2])

    def test_whoever_writes_it_down_gets_through(self):
        for full in ("- [ ] it bounces", "it bounces", "- [ ]it bounces", "1. it bounces", "- [x] 9:16", "### Must\n- it bounces", "\u7403\u304c\u8df3\u306d\u308b", "* 3 rallies",
                     "- <!-- how --> it bounces", "<!-- one per line -->\n- [ ] it bounces", "> it bounces", "- - [ ] it bounces", "**it bounces**", "- [ ] 2.5"):
            for eol in ("\n", "\r\n"):
                with self.subTest(full, eol=eol):
                    body = "## OUT OF SCOPE\n%s\n\n## Acceptance criteria  \n%s\n" % (full, full)
                    self.assertEqual(ticket_tool.c1_problems(body.replace("\n", eol)), [])

    def test_the_refusal_says_what_stands_in_the_way(self):
        said, other = "- it bounces\n", "## Out of scope\n- sound\n"
        for text, hint in (("## Acceptance criteria:\n" + said, "The heading must read exactly `## Acceptance criteria`; here it reads `## Acceptance criteria:`."),
                           ("**Acceptance criteria**\n" + said, "here it reads `**Acceptance criteria**`."), ("### Acceptance criteria\n" + said, "`### Acceptance criteria`."),
                           ("# Acceptance criteria (draft)\n" + said, "`# Acceptance criteria (draft)`."), ("Acceptance criteria:\n" + said, "`Acceptance criteria:`."),
                           ("## Acceptance criteria\n\n## acceptance criteria\n" + said, "stands there 2 times, and only the first one counts."),
                           ("## Acceptance criteria\n\n## Acceptance Criteria:\n" + said, "`## Acceptance Criteria:`."), (said, "The heading `## Acceptance criteria` is missing.")):
            with self.subTest(text):
                self.body(text, other)
                err = self.move("ready")[2]
                self.assertIn("empty section(s): Acceptance criteria. Write them first. ", err)
                self.assertIn(hint + "\n", err)
        self.body("## Acceptance criteria\n<!-- acceptance criteria -->\n", other)
        self.assertTrue(self.move("ready")[2].endswith("Write them first.\n"))


class MoveTests(ToolCase):
    def setUp(self):
        super().setUp()
        ticket_tool.new_ticket(self.game, "Move paddle", **FILLED)

    def test_the_builder_hands_its_ticket_on_and_does_not_finish_it(self):
        for stage in ticket_tool.STAGES:
            with self.subTest(stage):
                self.assertEqual(self.move("qa")[0], 0)
                code, out, err = self.move(stage, STUDIO_ROLE="builder")
                if stage in ("building", "review", "blocked"):
                    self.assertEqual((code, out, self.stage()), (0, "T-0001: qa -> %s\n" % stage, stage))
                else:
                    self.assertEqual((code, out, self.stage()), (1, "", "qa"))
                    self.assertIn("BLOCKED [C12] C12 worktree isolation (P4, P2): role 'builder' moves its ticket to building, review or blocked and not to %s." % stage, err)
                    e = self.log()[-1]
                    self.assertEqual((e["type"], e["control"], e["actor"], e["ticket"], e["project"], e["data"]), ("control.blocked", "C12", "builder", "T-0001", "demo", {"to": stage}))
        for role in ("qa", "reviewer", "tech-lead", "human", "system"):
            self.move("qa")
            self.assertEqual(self.move("done", STUDIO_ROLE=role)[0], 0, role)
        self.assertIn("STUDIO_ROLE is set to 'bulder', which names no role", self.move("done", STUDIO_ROLE="bulder")[2])

    def test_where_the_guards_do_not_run_nobody_says_that_a_ticket_is_good(self):
        """An agent's command says there that the person asks. In a terminal of their own the person moves a ticket anywhere."""
        without = {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "s1"}
        for stage in ticket_tool.STAGES:
            with self.subTest(stage):
                self.assertEqual(self.move("review")[0], 0)
                code, _, err = self.move(stage, **without)
                self.assertEqual((code, self.stage()), (1, "review") if stage in ("qa", "done") else (0, stage))
                self.assertEqual("BLOCKED [C12] C12 worktree isolation (P4, P2): role 'builder' moves its ticket" in err, bool(code), err)
                self.assertEqual("Nobody can tell here whether an agent asks or the person, so the builder's rules hold: the studio's guards" in err, bool(code))
        fc.note_guards("s1")
        self.assertEqual([self.move(stage, **without)[0] for stage in ("qa", "done")], [0, 0])

    def test_a_builder_makes_no_ticket(self):
        """Another builder made four of them for work that it had found on its way, and nobody had asked for it."""
        there, new = sorted((self.game / "tickets").iterdir()), ("new", "--project-dir", str(self.game), "--title", "A better sky")
        with mock.patch.dict(os.environ, STUDIO_ROLE="builder"), self.assertRaises(SystemExit) as stop:
            ticket_tool.main(list(new))
        self.assertIn("BLOCKED [C3] C3 spec change control (P1): role 'builder' makes no tickets (ticket.py new).", str(stop.exception))
        self.assertEqual([(e["type"], e["control"], e["actor"]) for e in self.log()][-1], ("control.blocked", "C3", "builder"))
        self.assertEqual(sorted((self.game / "tickets").iterdir()), there)

    def test_a_builder_leaves_the_tickets_of_others_alone(self):
        code, _, err = self.move("building", STUDIO_ROLE="builder", STUDIO_TICKET="T-0002")
        self.assertEqual((code, self.stage()), (1, "backlog"))
        self.assertIn("BLOCKED [C12] C12 worktree isolation (P4): this builder is at work on T-0002, so it leaves T-0001 alone.", err)
        self.assertEqual([self.move("building", STUDIO_ROLE="builder", STUDIO_TICKET="T-0001")[0], self.move("qa", STUDIO_ROLE="qa", STUDIO_TICKET="T-0002")[0]], [0, 0])

    def test_two_moves_at_the_same_moment_take_turns(self):
        """The ticket said blocked and the log, and with it the board, said review."""
        begin = threading.Barrier(2)

        def move(stage):
            for _ in range(12):
                begin.wait()
                ticket_tool.move_ticket(self.game, "T-0001", stage)
        with mock.patch("builtins.print"), concurrent.futures.ThreadPoolExecutor(2) as pool:
            list(pool.map(move, ("review", "blocked")))
        moved = [(e["data"]["from"], e["data"]["to"]) for e in self.log() if e["type"] == "ticket.moved"]
        self.assertEqual(moved[-1][1], self.stage())
        self.assertEqual([was for was, _ in moved[1:]], [now for _, now in moved[:-1]])

    def test_a_ticket_that_another_command_holds_is_not_moved(self):
        with records.locked(self.path), mock.patch.object(records, "LOCK_WAIT", 0.05):
            with self.assertRaises(records.Busy), records.locked(self.path):
                self.fail("two commands held the lock of one file")
            code, _, err = self.move("ready")
        self.assertEqual((code, err), (1, "T-0001 was not moved: another command is changing T-0001.md; nothing was written, so run this one again\n"))
        self.assertEqual([p.name for p in self.path.parent.iterdir()], ["T-0001.md"])

    def test_only_the_stage_changes(self):
        for mark, eol in (("", "\n"), ("\ufeff", "\r\n")):
            text = (mark + "---\nid: T-0001\nstages: many\ntitle: a: b \u2192\nstage: backlog\nstage_note: backlog\n---\nstage: backlog\n## Acceptance criteria\n- a\n"
                    "## Out of scope\n- b\u0301\t\n\n\n").replace("\n", eol).encode("utf-8")
            self.path.write_bytes(text)
            with self.subTest(eol=eol):
                self.assertEqual(self.move("ready")[0], 0)
                self.assertEqual(self.path.read_bytes(), text.replace(b"\nstage: backlog", b"\nstage: ready", 1).removeprefix(b"\xef\xbb\xbf"))

    def test_the_great_moment_of_the_plan_is_asked_for_until_a_ticket_has_it(self):
        """It stood in the plan as a sentence among others, and was the dullest picture of the game."""
        (self.game / "docs").mkdir(exist_ok=True)
        write = lambda name, text: (self.game / "docs" / name).write_text(text, encoding="utf-8")  # noqa: E731
        ready = lambda: (self.move("backlog"), self.move("ready"))[1][1]  # noqa: E731
        write("design.md", "## Story\n<!-- how it begins -->\n")
        write("spec.md", "### 3.3 The one picture\n<!-- such as\nThe great moment: the valley plays. -->\n")
        self.assertNotIn("NOTE", ready(), "a game without a story has none")
        write("design.md", "## Story\nThe last ride.\n")
        self.assertIn('docs/spec.md has no line "The great moment: ..." yet', ready())
        write("spec.md", "- **The great moment**: the valley plays for him, in the light of their lanterns.\n")
        self.assertIn('stands in no ticket: "the valley plays for him, in the light of their lanterns."', ready())
        ticket_tool.new_ticket(self.game, "The end", acceptance=["- [ ] The great moment: its own camera."], out_of_scope=["- x"])
        self.assertNotIn("NOTE", ready())

    def test_under_each_picture_stands_what_to_look_for_in_the_great_moment(self):
        import godot_run
        out = []
        godot_run._ask_for_the_moment(self.game, True, out.append)
        self.assertEqual(out, [], "a game without one is not asked")
        (self.game / "docs").mkdir(exist_ok=True)
        (self.game / "docs" / "spec.md").write_text("The great moment: the valley plays for him.\n", encoding="utf-8")
        godot_run._ask_for_the_moment(self.game, True, out.append)
        (self.game / "docs" / "spec.md").write_text("### The great moment: the valley plays.\n", encoding="utf-8")
        self.assertEqual(godot_run.records.great_moment(self.game), "the valley plays.", "a headline is a line too")
        self.assertRegex(out[0], "great moment: the valley plays for him. .*its own camera, its own light, everybody in it.*this picture and the film: `--ticks`.*`mark film`")

    def test_a_ticket_that_is_there_already_is_not_moved(self):
        self.move("blocked")
        told = len(self.log())
        self.assertEqual(self.move("blocked"), (0, "T-0001: is in stage blocked already\n", ""))
        self.assertEqual(len(self.log()), told)

    def give_up(self, stage="blocked", tid="T-0001", **env):
        return self.run_tool("move", tid, stage, "--given-up", **env)

    def test_the_person_gives_a_ticket_up(self):
        """Only its copy was taken away. It stayed in work for ever: /build took it up again, and the map counted it."""
        ticket_tool.new_ticket(self.game, "Sound", **FILLED)
        for tid, title, before in (("T-0001", "Move paddle", "building"), ("T-0002", "Sound", "blocked")):
            with self.subTest(before):
                self.move(before, tid)
                path = self.path.with_name(tid + ".md")
                was, told, written, write = path.read_bytes(), len(self.log()), [], records.write_atomic
                with mock.patch.object(records, "write_atomic", lambda to, *more, **how: (written.append(to), write(to, *more, **how))):
                    self.assertEqual(self.give_up(tid=tid), (0, "%s: %s -> blocked (given up)\n" % (tid, before), ""))
                self.assertEqual(written, [path])  # cut off between two of them, it would wait for the person's answer
                self.assertEqual(path.read_bytes(), was.replace(b"\nstage: %s\n" % before.encode(), b"\nstage: blocked\n", 1).replace(
                    b"\nkind: code\n---\n", b"\nkind: code\ngiven_up: yes\n---\n", 1))
                e = self.log()[told]
                self.assertEqual((e["type"], e["actor"], e["ticket"], e["summary"], e["data"]), (
                    "ticket.moved", "human", tid, "%s: %s -> blocked (given up)" % (tid, before),
                    {"title": title, "from": before, "to": "blocked", "given_up": True}))
                self.assertIn("%s  blocked   %s (given up)\n" % (tid, title), self.run_tool("list")[1])
                self.assertEqual((self.give_up(tid=tid), len(self.log())), ((0, "%s: is given up already\n" % tid, ""), told + 1))

    def test_the_person_takes_it_up_again(self):
        """An agent does not: tests/test_vv_first.py, TooLateTests."""
        for stage in ticket_tool.STAGES:
            with self.subTest(stage):
                self.assertEqual(self.give_up()[0], 0)
                self.assertEqual(self.move(stage), (0, "T-0001: blocked -> %s (not given up any more)\n" % stage, ""))
                self.assertEqual(records.split_front_matter(records.read_text(self.path))[0]["given_up"], "no")
                size = {"promises": 1, "words": 6} if stage == "ready" else {}  # how much it promises (test_vv_first.py)
                self.assertEqual(self.log()[-1]["data"], dict({"title": "Move paddle", "from": "blocked", "to": stage}, **size))
                self.assertEqual(self.run_tool("list")[1], "T-0001  %-9s Move paddle%s\n" % (stage, " (1 promise in 6 words)" if stage in ("backlog", "ready") else ""))
                self.assertEqual(self.move("review" if stage != "review" else "qa")[1].count("given up"), 0)
        self.assertEqual(self.path.read_text(encoding="utf-8").count("given_up"), 1)

    def test_only_the_person_gives_a_ticket_up(self):
        said = "BLOCKED [C12] C12 worktree isolation (P6): Giving up T-0001 is for the person alone, and "
        where = (" A ticket is given up in the conversation, in a terminal of the person's own, or with --answer Q-... when they have answered a "
                 "question about it on the dashboard.")
        self.move("building")
        before = self.path.read_bytes()
        for role in fc.ACTORS:
            if role != "human":
                with self.subTest(role):
                    code, out, err = self.give_up(STUDIO_ROLE=role)
                    self.assertEqual((code, out, self.path.read_bytes()), (1, "", before))
                    self.assertTrue(err.startswith(said + "here the role '%s' asks. Say what you advise and why" % role), err)
                    self.assertTrue(err.endswith(where + "\n"), err)
                    e = self.log()[-1]
                    self.assertEqual((e["type"], e["control"], e["actor"], e["ticket"], e["project"]), ("control.blocked", "C12", role, "T-0001", "demo"))
        ran = subprocess.run([sys.executable, str(REPO / "tools" / "ticket.py"), "--as", "builder/T-0001", "move", "--project-dir", str(self.game),
                              "T-0001", "blocked", "--given-up"], capture_output=True, text=True, env=self.env)  # as the shell guard writes it
        self.assertEqual((ran.returncode, "here the role 'builder' asks" in ran.stderr), (1, True), ran.stderr)
        code, _, err = self.give_up(CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s1")
        self.assertEqual((code, self.path.read_bytes()), (1, before))
        self.assertTrue(err.startswith(said + "nobody can tell here whether the person asks or an agent: "), err)

    def test_what_cannot_be_given_up(self):
        there = ticket_tool.fc.typed(self.game.resolve())
        for stage in ticket_tool.STAGES:
            if stage != "blocked":
                code, out, err = self.give_up(stage)
                self.assertEqual((code, out, self.stage(), err), (1, "", "backlog", (
                    "T-0001 was not moved: --given-up goes with the stage blocked and with no other. To give the ticket up:  "
                    "python tools/ticket.py move --project-dir %s T-0001 blocked --given-up\n" % there)))
        self.move("done")
        self.assertEqual(ticket_tool.new_ticket(self.game, "The pick", kind="tuning", experiment_ref="E-0007", **FILLED), "T-0002")
        before, told = [p.read_bytes() for p in sorted(self.path.parent.iterdir())], len(self.log())
        said = (1, "", "T-0001 was not given up: it is done. When what it brought into the game is not wanted any more, that is a new wish: "
                       "/request.\n")
        self.assertEqual(self.give_up(), said)
        self.path.write_bytes(before[0].replace(b"stage: done", b"stage:  Done "))  # by hand, and the map takes it for done too
        self.assertEqual(self.give_up(), said)
        self.path.write_bytes(before[0])
        code, out, err = self.give_up(tid="T-0002")
        self.assertEqual((code, out), (1, ""))
        self.assertTrue(err.startswith("T-0002 was not given up: it puts the pick of an experiment into the game. "), err)
        self.assertTrue(err.endswith('  python tools/experiment.py abandon --project-dir %s E-0007 --reason "..."\n' % there), err)
        experiment = self.game / "experiments" / "E-0007.json"
        experiment.parent.mkdir()
        experiment.write_text(json.dumps({"id": "E-0007", "status": "decided", "applied": {"ticket": "T-0002"}}), encoding="utf-8")
        self.assertEqual(self.give_up(tid="T-0002"), (1, "", "T-0002 was not given up: the pick of E-0007 is in the game. When it is not "
                                                             "wanted any more, that is a new question: /experiment.\n"))
        self.assertEqual(([p.read_bytes() for p in sorted(self.path.parent.iterdir())], len(self.log())), (before, told))
        experiment.write_text(json.dumps({"id": "E-0007", "status": "abandoned", "applied": None}), encoding="utf-8")
        self.assertEqual(self.give_up(tid="T-0002"), (0, "T-0002: backlog -> blocked (given up)\n", ""))  # before, nobody could any more

    def test_a_refusal_says_what_to_do(self):
        code, _, err = self.move("ready", tid="T-0044")
        self.assertEqual(code, 1)
        self.assertIn("No such ticket: ", err)
        self.assertIn("python tools/ticket.py list --project-dir %s\n" % ticket_tool.fc.typed(self.game.resolve()), err)
        self.path.write_bytes(self.path.read_bytes().replace(b"Move paddle", b"Schl\xe4ger"))
        code, _, err = self.move("ready")
        self.assertEqual(code, 1)
        self.assertIn("is not saved as UTF-8 (byte ", err)
        self.assertIn("Save it as UTF-8 and move it again.", err)
        for odd in ("../../x", "T-1", "t-0001", ""):
            self.assertIn("%r is not a ticket id. Use the form T-0001." % odd, self.move("ready", tid=odd)[2])


class LogTests(ToolCase):
    def test_who_did_it_and_for_which_game_stands_in_the_log_that_is_kept(self):
        del os.environ["STUDIO_EVENTS"]
        for n, (role, named) in enumerate((("human", ()), ("qa", ("--as", "qa/T-0009")), ("reviewer", ()))):
            env = {k: v for k, v in os.environ.items()}
            env.update({"STUDIO_ROLE": role} if role == "reviewer" else {})
            tid = "T-000%d" % (n + 1)
            for words in (["new", "--project-dir", str(self.game), "--title", "Sound"], ["move", "--project-dir", str(self.game), tid, "blocked"]):
                ran = subprocess.run([sys.executable, str(REPO / "tools" / "ticket.py"), *named, *words], capture_output=True, text=True, env=env)
                self.assertEqual(ran.returncode, 0, ran.stderr)
        events = [json.loads(line) for line in (self.root / "log" / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(e["type"], e["actor"], e["project"], e["ticket"]) for e in events], [
            (kind, role, "demo", tid) for role, tid in (("human", "T-0001"), ("qa", "T-0002"), ("reviewer", "T-0003")) for kind in ("ticket.created", "ticket.moved")])
        self.assertEqual((events[0]["summary"], events[0]["data"]["title"], events[1]["summary"]), ("T-0001: Sound", "Sound", "T-0001: backlog -> blocked"))
        self.assertFalse((self.root / ".studio" / "trace.jsonl").exists())

    def test_a_log_that_cannot_be_written_is_said_and_stops_nothing(self):
        self.events.mkdir()
        code, out, err = self.run_tool("new", "--title", "Pause key")
        self.assertEqual((code, out), (0, "T-0001\n"))
        self.assertRegex(err, r"^NOTE T-0001 was created, but the event log has no line about it: .*events.jsonl could not be written: .*\n$")
        code, out, err = self.move("blocked")
        self.assertEqual((code, out, self.stage()), (0, "T-0001: backlog -> blocked\n", "blocked"))
        self.assertRegex(err, r"^NOTE T-0001 was moved, but the event log has no line about it: ")

    def test_a_title_that_the_console_lacks_stops_nothing(self):
        title = "Schl\u00e4ger \u2192 \U0001f3d3"
        ran = subprocess.run([sys.executable, str(REPO / "tools" / "ticket.py"), "new", "--project-dir", str(self.game), "--title", title], capture_output=True, env=self.env)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        ran = subprocess.run([sys.executable, str(REPO / "tools" / "ticket.py"), "list", "--project-dir", str(self.game)], capture_output=True,
                             env=dict(self.env, PYTHONIOENCODING="cp1252"))
        self.assertEqual((ran.returncode, ran.stdout.decode("utf-8").rstrip()), (0, "T-0001  backlog   " + title), ran.stderr)


class NumberTests(ToolCase):
    """A number is given out once: a budget, a branch and the log go by it."""

    def new(self, title="A"):
        return ticket_tool.new_ticket(self.game, title)

    def test_the_number_of_a_ticket_that_was_deleted_is_not_given_out_again(self):
        self.new(), self.new()
        (self.game / "tickets" / "T-0002.md").unlink()
        self.assertEqual(self.new(), "T-0003")
        for path in (self.game / "tickets").iterdir():
            path.unlink()
        self.assertEqual(self.new(), "T-0004")

    def test_what_the_log_says_of_others_does_not_count(self):
        fc.emit("ticket.created", "s", project="other", ticket="T-0050")
        fc.emit("ticket.created", "an older game with this name", project="demo", ticket="T-0040")
        fc.emit("project.created", "made again", project="demo")
        fc.emit("tool.used", "a command that only named it", project="demo", ticket="T-0030")
        fc.emit("ticket.moved", "s", project="demo", ticket="T-20")
        self.assertEqual(self.new(), "T-0001")
        fc.emit("ticket.moved", "s", project="demo", ticket="T-0010")
        self.assertEqual(self.new(), "T-0011")

    def test_the_copies_of_its_tickets_count(self):
        copies = self.game.parent / ".worktrees"
        for name, inside in (("demo-T-0003", "games/demo"), ("other-T-0060", "games/other")):
            (copies / name / inside / "tickets").mkdir(parents=True)
            (copies / name / inside / "game.json").write_text("{}", encoding="utf-8")
        self.assertEqual(self.new(), "T-0004")
        # a game with a repository of its own is the copy itself; in the studio it lies in games/<name>
        self.assertEqual(self.game.parent.name, "g")
        (copies / "demo-T-0003" / "g" / "demo" / "tickets").mkdir(parents=True)
        (copies / "demo-T-0003" / "g" / "demo" / "game.json").write_text("{}", encoding="utf-8")
        (copies / "demo-T-0003" / "g" / "demo" / "tickets" / "T-0007.md").write_text("", encoding="utf-8")
        self.assertEqual(self.new(), "T-0008")

    def test_many_at_the_same_moment_get_a_number_each(self):
        begin = threading.Barrier(10)
        with concurrent.futures.ThreadPoolExecutor(10) as pool:
            given = list(pool.map(lambda n: begin.wait() is None or self.new("t%d" % n), range(10)))
        self.assertEqual(sorted(given), ["T-%04d" % n for n in range(1, 11)])

    def test_one_that_cannot_be_read_hides_none_of_the_others(self):
        for title in ("Slower ball", "Sound", "Colours"):
            self.assertEqual(self.run_tool("new", "--title", title)[0], 0)
        damaged = self.game / "tickets" / "T-0002.md"
        damaged.unlink()
        damaged.mkdir()  # as good as any file that is held, or whose disk is broken
        code, out, err = self.run_tool("list")
        lines = out.splitlines()
        self.assertEqual((code, err, lines[0], lines[2]), (0, "", "T-0001  backlog   Slower ball", "T-0003  backlog   Colours"))
        self.assertRegex(lines[1], r"\AT-0002  \?         cannot be read: \w")

    def test_a_number_that_two_computers_gave_out_is_named_until_both_tickets_are_there(self):
        self.new("Slower ball")
        self.assertEqual(self.run_tool("list")[1], "T-0001  backlog   Slower ball\n")
        fc.emit("ticket.created", "T-0001: Sound", project="demo", ticket="T-0001", data={"title": "Sound"})
        self.assertEqual(self.run_tool("list")[1], 'T-0001  backlog   Slower ball\nNOTE T-0001 was made 2 times, on different computers '
                         'or after its file was deleted. No ticket here is called "Sound". If that work is still wanted, make a new '
                         'ticket for it.\n')
        self.new("Sound")
        self.assertEqual(self.run_tool("list")[1], "T-0001  backlog   Slower ball\nT-0002  backlog   Sound\n")


class FolderTests(ToolCase):
    """A ticket lies in the game's own folder. Anywhere else nobody finds it, and the log would tell of another T-0001."""

    def setUp(self):
        super().setUp()
        self.pong = self.root / "games" / "pong"
        self.copy = self.root / "games" / ".worktrees" / "pong-T-0001" / "games" / "pong"
        for folder in (self.pong, self.copy):
            (folder / "docs").mkdir(parents=True)
            (folder / "tickets").mkdir()
            (folder / "game.json").write_text('{"slug": "pong"}', encoding="utf-8")
            (folder / "tickets" / "T-0001.md").write_text("---\nid: T-0001\nstage: backlog\n---\n", encoding="utf-8")
        (self.root / "studio.json").write_text(json.dumps({"projects": [{"slug": "pong", "path": "games/pong"}, {"slug": "demo", "path": str(self.game)}]}), encoding="utf-8")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)

    def refused(self, project):
        before = {p: p.read_bytes() for p in self.tmp.rglob("T-*.md")}
        said = set()
        for words, start in ((("new", "--title", "x"), "STOP the ticket was not created: "), (("move", "T-0001", "blocked"), "STOP T-0001 was not moved: "), (("list",), "STOP ")):
            code, out, err = self.run_tool(*words, project=project)
            self.assertEqual((code, out), (1, ""))
            self.assertTrue(err.startswith(start), err)
            said.add(err.strip()[len(start):])
        self.assertEqual({p: p.read_bytes() for p in self.tmp.rglob("T-*.md")}, before)
        self.assertEqual((len(said), self.log()), (1, []))
        return said.pop()

    def test_a_slip_of_the_finger_names_the_games_there_are(self):
        for project in ("games/pnog", ".", "games"):
            with self.subTest(project):
                said = self.refused(project)
                self.assertIn("holds no game.json, so it is no game's folder. The games of this studio are: games/pong, %s." % ticket_tool.fc.typed(self.game.resolve()), said)
        self.assertFalse((self.root / "games" / "pnog").exists() or (self.root / "tickets").exists())
        (self.root / "studio.json").write_text("{}", encoding="utf-8")
        self.assertIn("This studio has no game yet.", self.refused("games/pnog"))
        self.assertRegex(self.refused("games/\0"), "cannot be a game's folder|holds no game.json")  # Python says it on Linux, and not on Windows

    def test_a_game_whose_name_cannot_be_read_gets_no_ticket(self):
        """Its events went into the log for a project "studio"."""
        for text, *why in (('{"slug": "pong"', "Expecting ',' delimiter: line 1 column 16 (char 15)"), ("[1]", "it holds no { ... }"),
                           ("[" * 100000, "recursion", "Stack overflow"),  # Python 3.14 says the second
                           ("", "Expecting value: line 1 column 1 (char 0)")):
            with self.subTest(text[:20]):
                (self.pong / "game.json").write_text(text, encoding="utf-8")
                said = self.refused("games/pong")
                self.assertTrue(any(words in said for words in why), said)
                self.assertTrue(said.startswith("the game.json of games/pong cannot be read ("), said)
                self.assertTrue(said.endswith("Put it in order first; git has it as it was last saved."), said)

    def test_a_folder_inside_a_game_names_the_games_own(self):
        for project in ("games/pong/docs", "games/pong/SimTests/deep", "games/pong/game.json"):
            self.assertTrue(self.refused(project).endswith("holds no game.json. The game's own folder is games/pong."))
        os.chdir(self.pong / "docs")
        self.assertIn("The game's own folder is %s." % ticket_tool.fc.typed(self.pong.resolve()), self.refused("."))

    def test_the_tickets_of_a_copy_have_the_stages_of_the_games_own_folder(self):
        """They lie in the copy as they were committed. Its checks failed over a ticket that was done long ago (C25, C27, C28)."""
        def write(folder, **stages):
            (folder / "tickets").mkdir(parents=True, exist_ok=True)
            for tid, stage in stages.items():
                (folder / "tickets" / (tid.replace("_", "-") + ".md")).write_text("---\nid: x\nstage: %s\n---\n\n%s\n" % (stage, folder), encoding="utf-8")

        def stages(folder):
            return {tid: records.split_front_matter(text)[0].get("stage") for tid, text in request_schema.read_tickets(folder).items()}
        landing = self.copy.parent.parent / ".studio" / "landing" / "games" / "pong"
        write(self.pong, T_0001="building", T_0002="done", T_0004="done", T_0006="building")
        write(self.copy, T_0001="ready", T_0002="review", T_0003="ready", T_0006="done")  # T-0006 was opened again since
        write(landing, T_0001="done", T_0002="review")  # what tools/worktree.py lays down for the checks of a landing stays as it is
        (self.pong / "tickets" / "T-0005.md").write_text("no front matter\n", encoding="utf-8")
        (self.copy / "tickets" / "T-0005.md").write_text("---\nstage: qa\n---\n", encoding="utf-8")
        self.assertEqual(stages(self.copy), {"T-0001": "building", "T-0002": "done", "T-0003": "ready", "T-0005": "qa", "T-0006": "done"})
        self.assertIn(str(self.copy), request_schema.read_tickets(self.copy)["T-0002"])  # all else is the copy's own
        self.assertEqual(stages(landing), {"T-0001": "done", "T-0002": "review"})
        self.assertEqual(stages(self.pong), {"T-0001": "building", "T-0002": "done", "T-0004": "done", "T-0005": None, "T-0006": "building"})

    def test_a_ticket_that_was_given_up_is_given_up_in_a_copy_too(self):
        """C28 goes by it: the copy's map can have a part marked done that a ticket would hold open."""
        def write(folder, tid, stage, given_up=None):
            line = "" if given_up is None else "given_up: %s\n" % given_up
            (folder / "tickets" / (tid + ".md")).write_text("---\nid: x\nstage: %s\n%s---\n" % (stage, line), encoding="utf-8")
        write(self.pong, "T-0002", "blocked", "yes")
        write(self.copy, "T-0002", "building")
        write(self.pong, "T-0003", "building", "no")  # taken up again since
        write(self.copy, "T-0003", "blocked", "yes")
        write(self.pong, "T-0004", "qa", "no")
        write(self.copy, "T-0004", "building", "no")
        read = {tid: records.split_front_matter(text)[0] for tid, text in request_schema.read_tickets(self.copy).items()}
        self.assertEqual({tid: (meta["stage"], meta.get("given_up")) for tid, meta in read.items()},
                         {"T-0001": ("backlog", None), "T-0002": ("blocked", "yes"), "T-0003": ("blocked", "yes"), "T-0004": ("qa", "no")})

    def test_a_tickets_copy_names_the_real_folder(self):
        os.chdir(self.copy.parent.parent)
        real = ticket_tool.fc.typed(self.pong.resolve())
        self.assertIn(self.root.resolve().as_posix(), real)  # games/pong alone would lead into the copy again
        for project in ("games/pong", ".", str(self.copy), "games/pong/tickets"):
            with self.subTest(project):
                self.assertTrue(self.refused(project).endswith("lies in the copy of T-0001, and a ticket is kept in the game's own folder: %s." % real))
        # a game with a repository of its own, whose folder is not called as the game is: studio.json knows it
        (self.game / "game.json").write_text('{"slug": "Demo"}', encoding="utf-8")
        own = self.game.parent / ".worktrees" / "Demo-T-0001"
        own.mkdir(parents=True)
        self.assertIn("in the game's own folder: %s." % ticket_tool.fc.typed(self.game.resolve()), self.refused(own))
        own = self.game.parent / ".worktrees" / "nobody-T-0001"
        own.mkdir(parents=True)
        self.assertTrue(self.refused(own).endswith("and a ticket is kept in the game's own folder."))


if __name__ == "__main__":
    unittest.main()
