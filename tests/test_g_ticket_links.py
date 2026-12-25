"""Tests for linking tickets to requests (C25), protecting requests/ (C3) and
scaffolding requests/ in new games.

Covers tools/ticket.py (--request-ref), hooks/protect_tests.py and the
templates/godot-game/requests placeholder. Uses the temp-dir Base of studio_case,
so the real event log is never touched.
"""
import json
import shutil
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

import request_schema  # noqa: E402
from studio_case import Base  # noqa: E402


def request(rid="R-0001", status="approved", **extra):
    req = {"id": rid, "status": status, "ask": "better lighting", "tickets": []}
    req.update(extra)
    return req


class TicketLinkTests(Base):
    def setUp(self):
        super().setUp()
        self.rdir = self.game / "requests"
        self.rdir.mkdir()

    def put(self, name, req, agreed=True):
        """Write a request. An approved one holds what `request.py approve` leaves in it, unless nobody has agreed."""
        if agreed and isinstance(req, dict) and req.get("status") == "approved":
            req = dict(req, approved_content=request_schema.content_digest(req))
        text = req if isinstance(req, str) else json.dumps(req)
        (self.rdir / name).write_text(text, encoding="utf-8")

    def get(self, name="R-0001.json"):
        return json.loads((self.rdir / name).read_text(encoding="utf-8"))

    def ticket_files(self):
        return sorted(p.name for p in (self.game / "tickets").glob("T-*.md"))

    def assert_refused(self, ref, **kw):
        import ticket
        before = self.ticket_files()
        with self.assertRaises(SystemExit) as cm:
            ticket.new_ticket(self.game, "x", request_ref=ref, **kw)
        self.assertIn("C25", str(cm.exception), ref)
        self.assertEqual(self.ticket_files(), before, "refused ref %r still made a ticket" % ref)

    def test_ticket_links_to_an_approved_request(self):
        import ticket
        self.put("R-0001.json", request())
        tid = ticket.new_ticket(self.game, "Add two lights", request_ref="R-0001")
        text = (self.game / "tickets" / (tid + ".md")).read_text(encoding="utf-8")
        meta, _ = ticket.split_front_matter(text)
        self.assertEqual(meta["request_ref"], "R-0001")
        self.assertEqual(self.get()["tickets"], [tid])
        created = [e for e in self.log() if e["type"] == "ticket.created"][-1]
        self.assertEqual(created["data"]["request_ref"], "R-0001")

    def test_second_ticket_appends_and_keeps_other_fields(self):
        import ticket
        self.put("R-0001.json", request(ask="b\u00e4ttre ljus", extra_field={"keep": 1}))
        a = ticket.new_ticket(self.game, "A", request_ref="R-0001")
        b = ticket.new_ticket(self.game, "B", request_ref="R-0001")
        req = self.get()
        self.assertEqual(req["tickets"], [a, b])
        self.assertEqual((req["ask"], req["extra_field"], req["status"], req["id"]),
                         ("b\u00e4ttre ljus", {"keep": 1}, "approved", "R-0001"))
        raw = (self.rdir / "R-0001.json").read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"\n"))

    def test_request_without_tickets_key_gets_one(self):
        import ticket
        req = request()
        del req["tickets"]
        self.put("R-0001.json", req)
        tid = ticket.new_ticket(self.game, "A", request_ref="R-0001")
        self.assertEqual(self.get()["tickets"], [tid])

    def test_unapproved_missing_or_broken_request_is_refused(self):
        self.put("R-0002.json", request("R-0002", status="draft"))
        self.put("R-0003.json", "{not json")
        self.put("R-0004.json", json.dumps(["approved"]))
        self.put("R-0005.json", request("R-0005", status="Approved"))
        for ref in ("R-0002", "R-0003", "R-0004", "R-0005", "R-0009"):
            self.assert_refused(ref)
        self.assertEqual(self.get("R-0002.json")["tickets"], [])
        self.assertFalse((self.rdir / "R-0009.json").exists())

    def test_an_approval_that_nobody_gave_makes_no_ticket(self):
        """The status can be written by hand. Only the check said so, when the ticket had been made and perhaps built."""
        self.put("R-0001.json", request(), agreed=False)
        self.assert_refused("R-0001")
        self.put("R-0001.json", dict(request(), approved_content=request_schema.content_digest(request(ask="louder"))), agreed=False)
        self.assert_refused("R-0001")
        self.assertEqual(self.get()["tickets"], [])

    def test_request_file_whose_id_differs_is_refused(self):
        self.put("R-0001.json", request("R-0007"))
        self.assert_refused("R-0001")
        self.assertEqual(self.get()["tickets"], [])

    def test_request_whose_tickets_is_not_a_list_is_refused(self):
        self.put("R-0001.json", request(tickets="T-0001"))
        self.assert_refused("R-0001")
        self.assertEqual(self.get()["tickets"], "T-0001")

    def test_malformed_request_ref_is_refused(self):
        # For each bad value, plant an approved request exactly where that value would
        # resolve, carrying that value as its id. Then only the format rule stands
        # between the value and a link being written.
        self.put("R-0001.json", request())
        (self.rdir / "sub").mkdir()
        outside = self.tmp / "elsewhere" / "R-0001"
        outside.parent.mkdir()
        bad = ("../R-0001", "sub/R-0001", "sub\\R-0001", "./R-0001", "../../R-0001", str(outside),
               "r-0002", "R-1", "R-00001", "R-0001.json", " R-0001", "R-0001 ", "R-0001\n",
               "R0001", "T-0001", "R-000a", "R-0001x", "xR-0001", "R-\u0660\u0660\u0660\u0661")
        planted = []
        for ref in bad:
            target = self.rdir / (ref + ".json")
            try:
                target.write_text(json.dumps(request(ref)), encoding="utf-8")
                planted.append(target)
            except (OSError, ValueError):
                pass  # the file system will not hold this name; the ref must still be refused
        self.assertGreaterEqual(len(planted), 10)
        for ref in bad:
            self.assert_refused(ref)
        for target in planted + [self.rdir / "R-0001.json"]:
            self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["tickets"], [], str(target))

    def test_ticket_without_request_ref_touches_no_request(self):
        import ticket
        self.put("R-0001.json", request())
        before = (self.rdir / "R-0001.json").read_bytes()
        tid = ticket.new_ticket(self.game, "No request", "spec.md#1")
        self.assertEqual(tid, "T-0001")
        text = (self.game / "tickets" / (tid + ".md")).read_text(encoding="utf-8")
        meta, body = ticket.split_front_matter(text)
        self.assertEqual((meta["id"], meta["title"], meta["stage"], meta["spec_ref"], meta["request_ref"]),
                         ("T-0001", "No request", "backlog", "spec.md#1", ""))
        self.assertNotIn("{", text.split("---")[1])
        self.assertIn("## Acceptance criteria", body)
        self.assertEqual((self.rdir / "R-0001.json").read_bytes(), before)
        shutil.rmtree(self.rdir)
        self.assertEqual(ticket.new_ticket(self.game, "Still no request"), "T-0002")
        self.assertFalse(self.rdir.exists())

    def test_builtin_template_carries_request_ref(self):
        import ticket
        shutil.rmtree(self.root / "templates" / "docs")
        self.put("R-0001.json", request())
        linked = ticket.new_ticket(self.game, "A", request_ref="R-0001")
        plain = ticket.new_ticket(self.game, "B")
        for tid, want in ((linked, "R-0001"), (plain, "")):
            text = (self.game / "tickets" / (tid + ".md")).read_text(encoding="utf-8")
            meta, _ = ticket.split_front_matter(text)
            self.assertEqual(meta["request_ref"], want)
            self.assertNotIn("{", text)

    def test_cli_request_ref(self):
        import contextlib
        import io
        import ticket
        self.put("R-0001.json", request())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = ticket.main(["new", "--project-dir", str(self.game), "--title", "Lights",
                              "--request-ref", "R-0001"])
        self.assertEqual((rc, out.getvalue().strip()), (0, "T-0001"))
        self.assertEqual(self.get()["tickets"], ["T-0001"])
        with self.assertRaises(SystemExit) as cm:
            ticket.main(["new", "--project-dir", str(self.game), "--title", "x",
                         "--request-ref", "../R-0001"])
        self.assertIn("C25", str(cm.exception))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ticket.main(["new", "--project-dir", str(self.game), "--title", "Plain"]), 0)
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0002.md"])
        self.assertEqual(self.get()["tickets"], ["T-0001"])

    def test_linked_ticket_still_obeys_c1(self):
        import ticket
        self.put("R-0001.json", request())
        tid = ticket.new_ticket(self.game, "A", request_ref="R-0001")
        self.assertEqual(ticket.move_ticket(self.game, tid, "ready"), 1)
        self.assertEqual(ticket.move_ticket(self.game, tid, "blocked"), 0)
        meta, _ = ticket.split_front_matter(
            (self.game / "tickets" / (tid + ".md")).read_text(encoding="utf-8"))
        self.assertEqual((meta["stage"], meta["request_ref"]), ("blocked", "R-0001"))


class TicketIdTests(Base):
    """D: a ticket id from the command line names a file, so only a real id is accepted."""

    BAD = ("../docs/spec", "..\\docs\\spec", "docs/spec", "T-1", "T-00001", "t-0001", "T-0001.md", " T-0001",
           "T-0001\n", "T-000\u0661", "T-01000", "R-0001", "", ".", "..")

    def run_move(self, *argv):
        import contextlib
        import io
        import ticket
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = ticket.main(["move", "--project-dir", str(self.game), *argv])
        return rc, out.getvalue(), err.getvalue()

    def test_move_refuses_anything_that_is_not_a_ticket_id(self):
        import os
        spec = self.game / "docs" / "spec.md"
        spec.write_text("# Spec\nstage: draft\n---\nmore\n", encoding="utf-8")
        planted = []
        for bad in self.BAD:  # a file sits where each bad id would resolve
            try:
                target = self.game / "tickets" / (bad + ".md")
                if not target.exists():
                    target.write_text("---\nid: x\nstage: backlog\n---\n", encoding="utf-8")
                    planted.append(target)
            except (OSError, ValueError):
                pass
        before = {t: t.read_bytes() for t in planted + [spec]}
        os.environ["STUDIO_ROLE"] = "builder"
        for bad in self.BAD:
            rc, out, err = self.run_move(bad, "blocked")
            self.assertEqual((rc, out), (1, ""), bad)
            self.assertEqual(err, "%r is not a ticket id. Use the form T-0001.\n" % bad)
        self.assertEqual({t: t.read_bytes() for t in before}, before)
        self.assertEqual(self.log(), [])

    def test_ticket_ids_have_one_definition(self):
        import records
        import request_schema
        import ticket
        for good in ("T-0001", "T-0000", "T-9999", "T-10000", "T-123456"):
            self.assertTrue(records.is_ticket_id(good), good)
            self.assertEqual(request_schema.validate({"id": "R-0001", "status": "draft", "ask": "x",
                                                      "tickets": [good]}), [], good)
        for bad in self.BAD + (None, 5, ["T-0001"]):
            self.assertFalse(records.is_ticket_id(bad), bad)
        # every id the tool hands out is one the rule accepts, past T-9999 too
        (self.game / "tickets" / "T-9999.md").write_text("---\nid: T-9999\nstage: backlog\n---\n", encoding="utf-8")
        tid = ticket.new_ticket(self.game, "Past four digits")
        self.assertEqual(tid, "T-10000")
        self.assertTrue(records.is_ticket_id(tid))
        self.assertEqual(self.run_move(tid, "blocked")[0], 0)
        self.assertEqual(ticket.new_ticket(self.game, "Next"), "T-10001")

    def test_move_sets_the_stage_in_the_front_matter_only(self):
        import ticket
        path = self.game / "tickets" / "T-0001.md"
        path.write_text("---\nid: T-0001\ntitle: t\n---\n\n# T-0001\nstage: body text\n", encoding="utf-8")
        self.assertEqual(self.run_move("T-0001", "blocked")[0], 0)
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text, "---\nid: T-0001\ntitle: t\nstage: blocked\n---\n\n# T-0001\nstage: body text\n")
        self.assertEqual(ticket.split_front_matter(text)[0]["stage"], "blocked")
        # two stage lines: the one that counted is the one that changes
        path.write_text("---\nstage: ready\nid: T-0001\nstage : qa\n---\nbody\nstage: x\n", encoding="utf-8")
        rc, out, err = self.run_move("T-0001", "blocked")
        self.assertEqual((rc, out), (0, "T-0001: qa -> blocked\n"))
        self.assertEqual(path.read_text(encoding="utf-8"), "---\nstage: blocked\nid: T-0001\n---\nbody\nstage: x\n")

    def test_move_refuses_a_ticket_without_front_matter(self):
        path = self.game / "tickets" / "T-0001.md"
        for text in ("# T-0001\nstage: backlog\n", "", "---\nid: T-0001\nstage: backlog\n"):
            path.write_text(text, encoding="utf-8")
            rc, out, err = self.run_move("T-0001", "blocked")
            self.assertEqual((rc, out), (1, ""), text)
            self.assertIn("T-0001 has no front matter, so its stage cannot be set", err)
            self.assertEqual(path.read_text(encoding="utf-8"), text)
        self.assertEqual(self.log(), [])

    def test_move_that_cannot_read_the_ticket_says_so(self):
        path = self.game / "tickets" / "T-0001.md"
        path.write_bytes(b"---\nid: T-0001\ntitle: \xff\xfe\nstage: backlog\n---\n")
        before = path.read_bytes()
        rc, out, err = self.run_move("T-0001", "blocked")
        self.assertEqual((rc, out), (1, ""))
        self.assertIn("T-0001 cannot be read", err)
        self.assertEqual(path.read_bytes(), before)


class HostileTextTests(TicketLinkTests):
    """E: free text cannot add front-matter lines, and braces in it are never expanded."""

    BREAKS = ("\n", "\r\n", "\r", "\t", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029", "\n\n \t")

    def read_ticket(self, tid):
        import ticket
        text = (self.game / "tickets" / (tid + ".md")).read_text(encoding="utf-8")
        return ticket.split_front_matter(text)[0], text

    def test_a_title_cannot_add_a_request_ref(self):
        import records
        import request_schema
        import ticket
        self.put("R-0001.json", request())
        before = (self.rdir / "R-0001.json").read_bytes()
        for use_builtin in (False, True):
            if use_builtin:
                shutil.rmtree(self.root / "templates" / "docs")
            for brk in self.BREAKS:
                tid = ticket.new_ticket(self.game, "t%srequest_ref: R-0001%sstage: done" % (brk, brk))
                meta, text = self.read_ticket(tid)
                self.assertEqual((meta["title"], meta["request_ref"], meta["stage"]),
                                 ("t request_ref: R-0001 stage: done", "", "backlog"), repr(brk))
                self.assertEqual(records.request_refs(text), [], repr(brk))
                self.assertEqual(len(text.split("\n---\n")[0].splitlines()), 7, repr(brk))
        self.assertEqual((self.rdir / "R-0001.json").read_bytes(), before)
        self.assertEqual([p for p in request_schema.validate_game(self.game) if "T-" in p], [])
        created = [e for e in self.log() if e["type"] == "ticket.created"]
        self.assertEqual({e["data"]["title"] for e in created}, {"t request_ref: R-0001 stage: done"})
        self.assertEqual({e["summary"].split(": ", 1)[1] for e in created}, {"t request_ref: R-0001 stage: done"})

    def test_a_spec_ref_cannot_add_lines(self):
        import ticket
        tid = ticket.new_ticket(self.game, "t", "spec.md#1\nrequest_ref: R-0001\r\nstage: done")
        meta, text = self.read_ticket(tid)
        self.assertEqual((meta["spec_ref"], meta["request_ref"], meta["stage"]),
                         ("spec.md#1 request_ref: R-0001 stage: done", "", "backlog"))
        created = [e for e in self.log() if e["type"] == "ticket.created"][-1]
        self.assertEqual(created["data"]["spec_ref"], "spec.md#1 request_ref: R-0001 stage: done")

    def test_cli_title_cannot_add_a_request_ref(self):
        import contextlib
        import io
        import ticket
        with contextlib.redirect_stdout(io.StringIO()):
            ticket.main(["new", "--project-dir", str(self.game), "--title", "t\nrequest_ref: R-0001",
                         "--spec-ref", "a\nkind: playtest"])
        meta, _ = self.read_ticket("T-0001")
        self.assertEqual((meta["title"], meta["request_ref"], meta["kind"], meta["spec_ref"]),
                         ("t request_ref: R-0001", "", "code", "a kind: playtest"))

    def test_braces_in_text_are_not_expanded(self):
        import ticket
        title = "make {kind} {{stage}} better {id} {{title}} {spec_ref} {request_ref} {nope} {{"
        for use_builtin in (False, True):
            if use_builtin:
                shutil.rmtree(self.root / "templates" / "docs")
            tid = ticket.new_ticket(self.game, title, "{title} {{id}}", kind="playtest",
                                    acceptance=["- [ ] {stage} {{kind}}"], out_of_scope=["- {id}"])
            meta, text = self.read_ticket(tid)
            self.assertEqual((meta["title"], meta["spec_ref"], meta["stage"], meta["kind"], meta["id"]),
                             (title, "{title} {{id}}", "backlog", "playtest", tid))
            self.assertIn("\n# %s: %s\n" % (tid, title), text)
            self.assertIn("\n- [ ] {stage} {{kind}}\n", text)
            self.assertIn("\n- {id}\n", text)


class LinkWriteTests(TicketLinkTests):
    """B: a linked ticket and its request change together or not at all."""

    def assert_nothing_changed(self, before, events):
        self.assertEqual(self.ticket_files(), [])
        self.assertEqual({p.name: p.read_bytes() for p in self.rdir.iterdir()}, before)
        self.assertEqual(self.log(), events)

    def test_failed_request_write_removes_the_new_ticket(self):
        import ticket
        from unittest import mock
        self.put("R-0001.json", request())
        before, events = {p.name: p.read_bytes() for p in self.rdir.iterdir()}, self.log()
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(SystemExit) as cm:
                ticket.new_ticket(self.game, "A", request_ref="R-0001")
        self.assertEqual(str(cm.exception),
                         "STOP T-0001 was not created: cannot write R-0001.json: disk full. Nothing was changed.")
        self.assert_nothing_changed(before, events)
        # nothing is left in the way: the same call then works and takes the same id
        self.assertEqual(ticket.new_ticket(self.game, "A", request_ref="R-0001"), "T-0001")
        self.assertEqual(self.get()["tickets"], ["T-0001"])

    def test_the_refusal_gives_the_systems_reason_without_its_long_paths(self):
        import ticket
        from unittest import mock
        self.put("R-0001.json", request())
        denied = PermissionError(13, "Access is denied", str(self.rdir / "R-0001.json.tmp"), 5,
                                 str(self.rdir / "R-0001.json"))
        with mock.patch("os.replace", side_effect=denied):
            with self.assertRaises(SystemExit) as cm:
                ticket.new_ticket(self.game, "A", request_ref="R-0001")
        self.assertEqual(str(cm.exception),
                         "STOP T-0001 was not created: cannot write R-0001.json: Access is denied. Nothing was changed.")

    def test_a_ticket_that_cannot_be_removed_is_named(self):
        import ticket
        from unittest import mock
        self.put("R-0001.json", request())
        real_unlink = Path.unlink

        def unlink(path, *args, **kw):
            if path.name == "T-0001.md":
                raise OSError("file in use")
            return real_unlink(path, *args, **kw)

        with mock.patch("os.replace", side_effect=OSError("disk full")), mock.patch.object(Path, "unlink", unlink):
            with self.assertRaises(SystemExit) as cm:
                ticket.new_ticket(self.game, "A", request_ref="R-0001")
        self.assertEqual(str(cm.exception),
                         "STOP T-0001 was not linked: cannot write R-0001.json: disk full. tickets/T-0001.md could "
                         "not be removed (file in use); delete it by hand.")
        self.assertEqual(self.get()["tickets"], [])
        self.assertEqual([e for e in self.log() if e["type"] == "ticket.created"], [])

    def test_the_request_is_written_through_a_temp_file(self):
        import ticket
        from unittest import mock
        self.put("R-0001.json", request())
        seen = []
        real = Path.write_bytes

        def write_bytes(path, data):
            seen.append(path.name)
            return real(path, data)

        with mock.patch.object(Path, "write_bytes", write_bytes):
            ticket.new_ticket(self.game, "A", request_ref="R-0001")
        self.assertEqual(seen, ["R-0001.json.tmp"])
        self.assertEqual(sorted(p.name for p in self.rdir.iterdir()), ["R-0001.json"])
        self.assertEqual(self.get()["tickets"], ["T-0001"])

    def test_a_linked_ticket_waits_for_the_command_that_is_changing_its_request(self):
        import contextlib
        import io
        import os
        import records
        import ticket
        from unittest import mock
        self.put("R-0001.json", request())
        before, events = {p.name: p.read_bytes() for p in self.rdir.iterdir()}, self.log()
        argv = ["new", "--project-dir", str(self.game), "--title", "A", "--request-ref", "R-0001"]
        with records.locked(self.rdir / "R-0001.json"), mock.patch.object(records, "LOCK_WAIT", 0.1):
            with self.assertRaises(SystemExit) as cm:
                ticket.main(argv)
        self.assertEqual(str(cm.exception), "STOP the ticket was not created: another command is changing R-0001.json; "
                                            "nothing was written, so run this one again")
        self.assert_nothing_changed(before, events)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ticket.main(argv), 0)
        self.assertEqual((self.get()["tickets"], [p.name for p in self.rdir.iterdir()]), (["T-0001"], ["R-0001.json"]))
        os.environ["STUDIO_ROLE"] = "builder"  # who may not change a request, so no file is touched, the lock file included
        with mock.patch.object(records, "locked", side_effect=AssertionError("the builder took the lock")):
            with self.assertRaises(SystemExit) as cm:
                ticket.main(argv)
        self.assertIn("BLOCKED [C3]", str(cm.exception))

    @unittest.skipUnless(sys.platform == "win32", "a read-only file can still be replaced on POSIX")
    def test_read_only_request_file_from_the_command_line(self):
        import os
        import stat
        import subprocess
        self.put("R-0001.json", request())
        target = self.rdir / "R-0001.json"
        before, events = {p.name: p.read_bytes() for p in self.rdir.iterdir()}, self.log()
        os.chmod(target, stat.S_IREAD)
        self.addCleanup(os.chmod, target, stat.S_IWRITE | stat.S_IREAD)
        r = subprocess.run([sys.executable, str(REPO / "tools" / "ticket.py"), "new", "--project-dir", str(self.game),
                            "--title", "A", "--request-ref", "R-0001"], capture_output=True, text=True, env=self.env)
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("STOP T-0001 was not created: cannot write R-0001.json: ", r.stderr)
        self.assertIn("Nothing was changed.", r.stderr)
        self.assert_nothing_changed(before, events)


class FrontMatterTests(TicketLinkTests):
    """L: one front-matter parser for the ticket tool and the request contract, a BOM is not
    a blank title, and a template without a request_ref line still gives a linked ticket."""

    TEXTS = (
        "---\nid: T-0001\nrequest_ref: R-0001\n---\n",
        "---\nid: T-0001\nrequest_ref : R-0001\n---\n",
        "---\nid: T-0001\n  request_ref  :   R-0001  \n---\n",
        "---\r\nid: T-0001\r\nrequest_ref: R-0001\r\n---\r\n",
        "---\nid: T-0001\nrequest_ref: R-0001\n---",
        "\ufeff---\nid: T-0001\nrequest_ref: R-0001\n---\n",
        "---\nid: T-0001\nrequest_ref:\n---\n",
        "---\nid: T-0001\n---- not the end\nrequest_ref: R-0001\n---\nrequest_ref: R-0002\n",
        "---\nid: T-0001\n---\nrequest_ref: R-0001\n",
        "---\ntitle: a\u2028request_ref: R-0001\n---\n",
        "---\ntitle: a\x0crequest_ref: R-0001\n---\n",
        "---\nspec_ref: request_ref: R-0001\n---\n",
        "# no front matter\nrequest_ref: R-0001\n",
        "--- \nrequest_ref: R-0001\n---\n",
        "---\nrequest_ref: R-0001\n--- \nid: x\n",
        "",
    )

    def test_the_ticket_tool_and_the_request_contract_read_a_ticket_the_same_way(self):
        import records
        import request_schema
        import ticket
        self.assertIs(ticket.split_front_matter, records.split_front_matter)
        seen = []
        for text in self.TEXTS:
            meta = ticket.split_front_matter(text)[0]
            want = [meta["request_ref"]] if meta.get("request_ref") else []
            self.assertEqual(records.request_refs(text), want, repr(text))
            seen.append(want)
            # and the contract check reads the file the same way
            (self.game / "tickets" / "T-0001.md").write_text(text, encoding="utf-8", newline="")
            self.assertEqual(request_schema.validate_game(self.game),
                             ["T-0001: request_ref R-0001 does not exist; correct the request_ref line in "
                              "tickets/T-0001.md or delete that file"] if want else [], repr(text))
        self.assertEqual(seen, [["R-0001"]] * 6 + [[], ["R-0001"]] + [[]] * 8)

    def test_a_space_before_the_colon_is_still_a_request_ref(self):
        import request_schema
        (self.game / "tickets" / "T-0001.md").write_text("---\nid: T-0001\nrequest_ref : R-0005\n---\n",
                                                         encoding="utf-8")
        self.assertEqual(request_schema.validate_game(self.game),
                         ["T-0001: request_ref R-0005 does not exist; correct the request_ref line in "
                          "tickets/T-0001.md or delete that file"])

    def test_two_request_refs_are_both_seen(self):
        import records
        self.assertEqual(records.request_refs("---\nrequest_ref: R-0001\nrequest_ref : R-0002\nrequest_ref:\n---\n"),
                         ["R-0001", "R-0002"])

    def test_only_a_line_that_is_exactly_three_dashes_closes_the_front_matter(self):
        import ticket
        meta, body = ticket.split_front_matter("---\ntitle: t\n---- dashes\nstage: qa\n---\nbody\n")
        self.assertEqual((meta, body), ({"title": "t", "stage": "qa"}, "body\n"))

    def test_list_and_move_read_a_ticket_that_starts_with_a_bom(self):
        import contextlib
        import io
        import ticket
        path = self.game / "tickets" / "T-0001.md"
        path.write_bytes(b"\xef\xbb\xbf---\nid: T-0001\ntitle: Lights\nstage: backlog\n---\n")
        (self.game / "tickets" / "T-0002.md").write_bytes(b"---\nid: T-0002\ntitle: \xff\xfe\nstage: qa\n---\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ticket.list_tickets(self.game)
        lines = out.getvalue().splitlines()
        self.assertEqual(lines[0], "T-0001  backlog   Lights")
        self.assertTrue(lines[1].startswith("T-0002  qa        "), lines)
        with contextlib.redirect_stdout(io.StringIO()) as moved:
            self.assertEqual(ticket.move_ticket(self.game, "T-0001", "blocked"), 0)
        self.assertEqual(moved.getvalue(), "T-0001: backlog -> blocked\n")
        self.assertEqual(ticket.split_front_matter(path.read_text(encoding="utf-8-sig"))[0]["stage"], "blocked")
        self.assertEqual([e["data"]["title"] for e in self.log() if e["type"] == "ticket.moved"], ["Lights"])
        # the tool writes plain UTF-8: the moved ticket no longer starts with a byte-order mark
        self.assertEqual(path.read_bytes(), b"---\nid: T-0001\ntitle: Lights\nstage: blocked\n---\n")

    def test_a_placeholder_the_tool_does_not_know_is_left_as_it_is(self):
        import ticket
        self.template("---\nid: {{id}}\ntitle: {{title}}\nstage: {stage}\nowner: {{owner}}\n---\n\n"
                      "# {id}: {title}\n\nAsk {reviewer} or {{lead}}; {not a name} and {} stay too.\n")
        tid = ticket.new_ticket(self.game, "Lights")
        self.assertEqual((self.game / "tickets" / (tid + ".md")).read_text(encoding="utf-8"),
                         "---\nid: T-0001\ntitle: Lights\nstage: backlog\nowner: {{owner}}\n---\n\n"
                         "# T-0001: Lights\n\nAsk {reviewer} or {{lead}}; {not a name} and {} stay too.\n")

    def template(self, text):
        (self.root / "templates" / "docs" / "ticket.md").write_text(text, encoding="utf-8")

    def test_a_template_without_a_request_ref_line_still_gives_a_linked_ticket(self):
        import records
        import request_schema
        import ticket
        body = "\n# {{id}}: {{title}}\n\n## Acceptance criteria\n\n## Out of scope\n"
        templates = (
            "---\nid: {{id}}\ntitle: {{title}}\nstage: {{stage}}\nkind: {{kind}}\n---\n" + body,
            "---\nid: {{id}}\ntitle: {{title}}\nstage: {{stage}}\nrequest_ref: {{request}}\n---\n" + body,
            "---\nid: {{id}}\nrequest_ref: R-0099\ntitle: {{title}}\nstage: {{stage}}\nrequest_ref:\n---\n" + body,
            body,
        )
        self.put("R-0001.json", request())
        for n, template in enumerate(templates, 1):
            self.template(template)
            tid = ticket.new_ticket(self.game, "Lights", request_ref="R-0001", kind="godot-test")
            text = (self.game / "tickets" / (tid + ".md")).read_text(encoding="utf-8")
            meta, rest = ticket.split_front_matter(text)
            self.assertEqual(records.request_refs(text), ["R-0001"], template)
            self.assertEqual((meta["id"], meta["title"], meta["stage"]), (tid, "Lights", "backlog"), template)
            self.assertIn("# %s: Lights" % tid, rest)
            self.assertEqual(self.get()["tickets"][-1], tid)
            self.assertEqual(len(self.get()["tickets"]), n)
            self.assertEqual([p for p in request_schema.validate_game(self.game) if "T-" in p], [], template)
            self.assertEqual(ticket.move_ticket(self.game, tid, "blocked"), 0)
        self.assertEqual(meta["kind"], "godot-test")  # the template with no front matter gets a whole one

    def test_a_ticket_with_no_request_is_written_as_the_template_says(self):
        import ticket
        template = "---\nid: {{id}}\ntitle: {{title}}\nstage: {{stage}}\n---\n\n# {{title}}\n"
        self.template(template)
        tid = ticket.new_ticket(self.game, "Plain")
        self.assertEqual((self.game / "tickets" / (tid + ".md")).read_text(encoding="utf-8"),
                         "---\nid: T-0001\ntitle: Plain\nstage: backlog\n---\n\n# Plain\n")

class ProtectRequestsTests(Base):
    def call(self, rel, role, tool="Write", absolute=None):
        path = absolute or str(self.game / rel)
        return self.hook("protect_tests.py", {"hook_event_name": "PreToolUse", "tool_name": tool,
                         "tool_input": {"file_path": path}, "cwd": str(self.game)},
                         STUDIO_ROLE=role)

    def test_builder_blocked_in_requests(self):
        for rel in ("requests/R-0001.json", "requests/sub/notes.md", "Requests/R-0002.json"):
            r = self.call(rel, "builder")
            self.assertEqual(r.returncode, 2, rel)
            self.assertIn("BLOCKED [C25]", r.stderr, rel)
            self.assertIn("requests/", r.stderr, rel)
        blocked = [e for e in self.log() if e["type"] == "control.blocked"]
        self.assertEqual([e["control"] for e in blocked], ["C25", "C25", "C25"])
        self.assertEqual(blocked[0]["actor"], "builder")

    def test_every_edit_tool_is_blocked(self):
        for tool in ("Write", "Edit", "MultiEdit"):
            self.assertEqual(self.call("requests/R-0001.json", "builder", tool=tool).returncode, 2, tool)

    def test_relative_path_resolves_against_cwd(self):
        r = self.hook("protect_tests.py", {"tool_name": "Edit", "cwd": str(self.game),
                      "tool_input": {"file_path": "requests/R-0001.json"}}, STUDIO_ROLE="builder")
        self.assertEqual(r.returncode, 2)
        r = self.hook("protect_tests.py", {"tool_name": "Edit", "cwd": str(self.game / "Assets"),
                      "tool_input": {"file_path": "../requests/R-0001.json"}}, STUDIO_ROLE="builder")
        self.assertEqual(r.returncode, 2)

    def test_only_the_person_may_edit_requests(self):
        for role in ("tech-lead", "human", "qa", "producer"):
            self.assertEqual(self.call("requests/R-0001.json", role).returncode, 0 if role == "human" else 2, role)

    def test_similar_names_are_not_blocked(self):
        for rel in ("requests-old/R-0001.json", "myrequests/R-0001.json", "requests_backup/x.json",
                    "requests.json", "Assets/Sim/requests/Queue.cs", "Assets/Requests.cs",
                    "tickets/requests/T-0001.md"):
            r = self.call(rel, "builder")
            self.assertEqual((r.returncode, r.stderr), (0, ""), rel)
        self.assertEqual([e for e in self.log() if e["type"] == "control.blocked"], [])

    def test_outside_a_game_root(self):
        loose = self.tmp / "loose"
        r = self.call(None, "builder", absolute=str(loose / "requests" / "R-0001.json"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("BLOCKED [C25]", r.stderr)
        for name in ("requests-old", "myrequests"):
            r = self.call(None, "builder", absolute=str(loose / name / "R-0001.json"))
            self.assertEqual(r.returncode, 0, name)

    def test_tests_and_docs_keep_their_controls(self):
        for rel, ctl in (("tests/a.cs", "C5"), ("SimTests/Program.cs", "C5"), ("docs/spec.md", "C3")):
            r = self.call(rel, "builder")
            self.assertEqual(r.returncode, 2, rel)
            self.assertIn("BLOCKED [%s]" % ctl, r.stderr, rel)


@unittest.skipUnless((REPO / "tools" / "new_game.py").is_file(), "not here yet: tools/new_game.py")
class ScaffoldRequestsTests(Base):
    def test_template_ships_a_requests_placeholder(self):
        placeholder = REPO / "templates" / "godot-game" / "requests" / ".gdignore"
        self.assertTrue(placeholder.is_file())
        self.assertEqual(placeholder.read_bytes(), b"")

    def test_scaffold_from_template_has_requests_dir(self):
        import new_game
        tpl = self.root / "templates" / "godot-game"
        tpl.mkdir(parents=True)
        shutil.copytree(REPO / "templates" / "godot-game" / "requests", tpl / "requests")
        (tpl / "game.json").write_text(json.dumps({"slug": "x", "title": "x"}), encoding="utf-8")
        target = new_game.scaffold("g1", "G1", self.tmp / "out", root=self.root)
        self.assertTrue((target / "requests").is_dir())
        self.assertTrue((target / "requests" / ".gdignore").is_file())
        self.assertEqual(list((target / "requests").glob("R-*.json")), [])


if __name__ == "__main__":
    unittest.main()
