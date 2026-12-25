"""Tests for tools/ticket.py: the ticket contract (C1)."""
import contextlib
import io
import unittest
from unittest import mock

from studio_case import Base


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


if __name__ == "__main__":
    unittest.main()
