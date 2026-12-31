"""Tests for tools/studio_events.py and the files behind it (C16, C19, P5, P6). Uses temp dirs only."""
import contextlib
import io
import json
import multiprocessing
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from studio_case import of_a_session

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import factory_common as fc  # noqa: E402
import studio_events as se  # noqa: E402


def _worker(path, n, tag):
    os.environ["STUDIO_EVENTS"] = path
    for i in range(n):
        se.emit("note", "x" * 300 + " %s-%d" % (tag, i), actor="builder",
                data={"tag": tag, "i": i, "pad": "y" * 500})


def ev(type, project="p", actor=None, ticket=None, control=None,
       status="info", data=None, ts="2026-01-01T00:00:00Z", summary="s"):
    actor = actor or ("human" if type == "gate.decided" else "builder")
    return {"ts": ts, "project": project, "actor": actor, "type": type,
            "ticket": ticket, "control": control, "status": status,
            "summary": summary, "data": data or {}}


class EnvCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        clean = mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if not of_a_session(k)}, clear=True)
        clean.start()
        self.addCleanup(clean.stop)
        os.environ["STUDIO_ROOT"] = self.tmp.name

    def cli(self, *argv):
        """(exit code, stdout, stderr) of the command line, without a program of its own."""
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = se._cli(list(argv))
        return code, out.getvalue(), err.getvalue()


class TestEmitRead(EnvCase):
    def test_round_trip_and_default_path(self):
        e = se.emit("note", "héllo ✓", project="g", actor="qa", ticket="T-0001",
                    control="C8", status="pass", data={"a": 1})
        p = Path(self.tmp.name) / "log" / "events.jsonl"
        self.assertTrue(p.is_file())
        got = se.read_events()
        self.assertEqual(got, [e])
        self.assertEqual(got[0]["summary"], "héllo ✓")
        for k in ("ts", "project", "actor", "type", "ticket", "control", "status", "summary", "data"):
            self.assertIn(k, got[0])
        self.assertTrue(got[0]["ts"].endswith("Z"))

    def test_events_override(self):
        p = Path(self.tmp.name) / "sub" / "x.jsonl"
        os.environ["STUDIO_EVENTS"] = str(p)
        se.emit("note", "a")
        self.assertTrue(p.is_file())

    def test_root_walk_up(self):
        os.environ.pop("STUDIO_ROOT")
        root = Path(self.tmp.name).resolve()
        (root / "studio.json").write_text("{}", encoding="utf-8")
        deep = root / "a" / "b"
        deep.mkdir(parents=True)
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(deep)
        self.assertEqual(se.find_root().resolve(), root)

    def test_a_tool_started_outside_the_studio_writes_to_the_studios_log(self):
        """`python <studio>/tools/checks.py .` in the game's own folder: the line went into a .studio folder there, which nobody reads."""
        for name in ("STUDIO_ROOT", "STUDIO_EVENTS", "STUDIO_TRACE"):
            os.environ.pop(name, None)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.tmp.name)
        self.assertEqual((se.find_root(), se.log_path(), se.trace_path()), (fc.studio_root(), fc.events_path(), fc.trace_path()))
        self.assertEqual(se.find_root(), Path(se.__file__).resolve().parent.parent)

    def test_corrupt_and_blank_lines(self):
        p = Path(self.tmp.name) / "e.jsonl"
        good = json.dumps(ev("note"))
        p.write_bytes(("\n" + good + "\n{bad json\n\n[1,2]\n\xff\xfe\n".encode("latin-1").decode("latin-1") + good + "\n").encode("latin-1", "replace"))
        self.assertEqual(len(se.read_events(p)), 2)
        self.assertEqual(se.read_log(p), (se.read_events(p), 3))  # an empty line held nothing

    def test_a_byte_order_mark_does_not_hide_the_first_event(self):
        path = Path(self.tmp.name) / "marked.jsonl"
        path.write_text(json.dumps(ev("note", summary="a")) + "\n" + json.dumps(ev("note", summary="b")) + "\n", encoding="utf-8-sig")
        os.environ["STUDIO_EVENTS"] = str(path)
        self.assertEqual((len(se.read_log(path)[0]), se.read_log(path)[1], len(fc.read_events_raw())), (2, 0, 2))

    def test_an_event_after_a_torn_line_is_not_lost(self):
        path = Path(self.tmp.name) / "torn.jsonl"
        os.environ["STUDIO_EVENTS"] = str(path)
        se.emit("note", "before")
        whole = path.read_bytes()
        torn = b'{"ts": "2030-01-01T00:00:00Z", "type": "no'
        path.write_bytes(whole + torn)  # a writer was stopped in the middle of its line, or the disk was full
        se.emit("gate.decided", "the person said yes", actor="human")
        se.emit("note", "after")
        self.assertEqual([e["summary"] for e in se.read_events(path)], ["before", "the person said yes", "after"])
        lines = path.read_bytes().split(b"\n")
        self.assertEqual((lines[1], lines[-1], len(lines)), (torn, b"", 5))  # nothing is taken away, and no empty line comes in

    def test_a_log_that_ends_well_gets_no_empty_line(self):
        path = Path(self.tmp.name) / "whole.jsonl"
        path.write_bytes(b"")  # an empty log is whole too
        os.environ["STUDIO_EVENTS"] = str(path)
        for i in range(3):
            se.emit("note", "line %d" % i)
        self.assertNotIn(b"\n\n", path.read_bytes())
        self.assertFalse(path.read_bytes().startswith(b"\n"))

    def test_a_log_that_another_program_has_open_for_a_moment_still_gets_its_line(self):
        # Windows refuses to open a file that another program reads without sharing it (WinError 32).
        os.environ["STUDIO_EVENTS"] = str(Path(self.tmp.name) / "held.jsonl")
        real, refused = fc._open_append, []

        def twice_refused(path):
            if len(refused) < 2:
                refused.append(path)
                raise PermissionError(13, "The process cannot access the file")
            return real(path)

        with mock.patch.object(fc, "_open_append", twice_refused), mock.patch.object(fc.time, "sleep"):
            se.emit("gate.decided", "the person said yes", actor="human")
        self.assertEqual([e["summary"] for e in se.read_events()], ["the person said yes"])
        with mock.patch.object(fc, "_open_append", side_effect=PermissionError(13, "held")), \
                mock.patch.object(fc.time, "sleep"), self.assertRaises(PermissionError):
            se.emit("note", "a refusal that lasts is still said")

    def test_missing_file(self):
        self.assertEqual(se.read_events(Path(self.tmp.name) / "none.jsonl"), [])

    def test_concurrent_appends(self):
        path = str(Path(self.tmp.name) / "c.jsonl")
        procs = [multiprocessing.Process(target=_worker, args=(path, 60, "p%d" % i)) for i in range(6)]
        for p in procs:
            p.start()
        for p in procs:
            p.join(60)
            self.assertEqual(p.exitcode, 0)
        raw = Path(path).read_bytes().split(b"\n")
        self.assertEqual(raw[-1], b"")
        lines = [l for l in raw if l]
        self.assertEqual(len(lines), 360)
        for l in lines:
            json.loads(l.decode("utf-8"))
        seen = {(e["data"]["tag"], e["data"]["i"]) for e in se.read_events(path)}
        self.assertEqual(len(seen), 360)

    def test_cli(self):
        env = dict(os.environ)
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "studio_events.py"), "emit",
                            "--type", "ticket.created", "--summary", "x", "--project", "g",
                            "--ticket", "T-0001", "--data", '{"title": "Hello"}'],
                           env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "studio_events.py"), "state"],
                           env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        st = json.loads(r.stdout)
        self.assertEqual(st["projects"]["g"]["tickets"]["T-0001"]["title"], "Hello")
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "studio_events.py"), "emit",
                            "--type", "note", "--summary", "x", "--data", "nope"],
                           env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(r.returncode, 0)

    def test_data_can_be_given_without_quotes(self):
        """Windows PowerShell 5.1 takes the double quotes out of --data '{"gate":"slice"}', and the event was refused."""
        def data(*given):
            code, said, why = self.cli("emit", "--type", "gate.requested", "--summary", "s", "--project", "p", *given)
            return json.loads(said)["data"] if code == 0 else (code, why)
        self.assertEqual(data("--set", "gate=slice"), {"gate": "slice"})
        self.assertEqual(data("--set", "gate=slice", "--set", "note=a=b, 2", "--set=empty="), {"gate": "slice", "note": "a=b, 2", "empty": ""})
        self.assertEqual(data("--data", '{"gate": "concept", "n": 1}', "--set", "gate=slice"), {"gate": "slice", "n": 1})
        for odd in ("gate", "=slice", " =slice", ""):
            with self.subTest(odd):
                self.assertEqual(data("--set", odd), (2, "--set takes a name and a value, as in --set gate=concept, and not %r\n" % odd))

    def test_a_gate_is_asked_for_under_a_slug_or_not_at_all(self):
        """The dashboard takes no decision for another name, so such a gate would wait there for ever."""
        def ask(*project, kind="gate.requested"):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as said:
                return se._cli(["emit", "--type", kind, "--summary", "s", "--data", '{"gate": "slice", "decision": "reject"}', *project]), said.getvalue()
        for project in (["--project", "Block Drop"], ["--project", ""], ["--project", "studio"], []):
            code, said = ask(*project)
            self.assertEqual(code, 2, project)
            self.assertIn("a gate needs --project <slug>", said)
        for project in (["--project", ""], ["--project", "studio"], []):  # a decision nobody would count: the gate goes on waiting
            code, said = ask(*project, kind="gate.decided")
            self.assertEqual(code, 2, project)
            self.assertIn("a gate needs --project <slug>", said)
        self.assertEqual(se.read_events(), [])
        self.assertEqual(ask("--project", "not-listed")[0], 0)  # a game studio.json does not list may still be asked about
        self.assertEqual(ask("--project", "Block Drop", kind="gate.decided")[0], 0)  # the way out for one an old log holds

    def test_a_gate_event_that_nothing_would_read_is_refused(self):
        """A gate asked for as "Slice" waits nowhere, and one decided with "approved" goes on waiting. Both were said to be written."""
        for kind, data, why in (("gate.requested", '{"gate": "Slice"}', "one of: concept, slice, milestone, release"),
                                ("gate.requested", None, "must name the gate"), ("gate.decided", '{"decision": "approve"}', "must name the gate"),
                                ("gate.decided", '{"gate": "slice"}', "must name the decision"),
                                ("gate.decided", '{"gate": "slice", "decision": "approved"}', "one of: approve, reject, kill")):
            with self.subTest(kind=kind, data=data), contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertEqual(se._cli(["emit", "--type", kind, "--summary", "s", "--project", "p"] + (["--data", data] if data else [])), 2)
                self.assertIn(why, said.getvalue())
        self.assertEqual(se.read_events(), [])


    def test_a_game_is_begun_by_new_game_alone(self):
        """The line that says so drops all that was approved before it. Written by hand to fill a gap in the log, it did just that."""
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(se._cli(["emit", "--type", "project.created", "--summary", "s", "--project", "p"]), 2)
        self.assertIn("Only tools/new_game.py writes it", said.getvalue())
        self.assertIn("with a time (ts) before that of the game's other lines, in %s" % se.log_path(), said.getvalue())
        self.assertEqual(se.read_events(), [])

    def test_nobody_makes_up_what_the_person_said(self):
        """A question, its answer and a wish are nowhere but in the log. A line that `emit` had written would count as the person's."""
        for kind in ("question.asked", "question.answered", "question.left_out", "question.closed", "wish.made", "wish.taken"):
            with self.subTest(kind), contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertEqual(se._cli(["emit", "--type", kind, "--actor", "human", "--summary", "s", "--project", "p"]), 2)
                self.assertIn("Only tools/%s.py writes" % kind.split(".")[0], said.getvalue())
        self.assertEqual(se.read_events(), [])

    def test_what_can_be_measured_again_goes_to_the_trace(self):
        """In the cloud the machine is thrown away: what a person decided is kept in git, and a list of tool calls is not."""
        traced = ("tool.used", "agent.started", "agent.stopped", "check.run", "control.blocked")
        self.assertEqual(se.TRACE_TYPES, traced)
        for emit in (se.emit, fc.emit):  # a tool goes through the one, a hook through the other
            with self.subTest(emit.__module__):
                emit("gate.decided", "yes", project="p", actor="human")
                for kind in traced:
                    emit(kind, kind, project="p")
                emit("ticket.moved", "T-0001: ready -> building", project="p", ticket="T-0001")
                self.assertEqual([e["type"] for e in se.read_events(se.log_path())], ["gate.decided", "ticket.moved"])
                self.assertEqual([e["type"] for e in se.read_events(se.trace_path())], list(traced))
                both = ["gate.decided", *traced, "ticket.moved"]
                self.assertEqual([e["type"] for e in se.read_events()], both)
                self.assertEqual([e["type"] for e in fc.read_events_raw()], both)
                self.assertEqual([e["type"] for e in se.read_log(tool_calls=False)[0]], [t for t in both if t != "tool.used"])
                for path in (se.log_path(), se.trace_path(), se.trace_path().with_name("kept.jsonl")):
                    path.unlink()

    def test_that_a_budget_was_used_up_is_kept(self):
        """The calls themselves are in the trace. On the next machine a ticket would begin with a whole new cap (C14)."""
        se.emit("budget.exceeded", "T-0001 has used 150 tool calls", project="p", ticket="T-0001", data={"cap": 150, "used": 150})
        self.assertEqual([e["data"] for e in se.read_events(se.log_path())], [{"cap": 150, "used": 150}])
        self.assertFalse(se.trace_path().exists())

    def test_only_the_tool_calls_since_a_time(self):
        """The page looks every three seconds, and needs the last hours alone as a sign that an agent is alive."""
        path = Path(self.tmp.name) / "calls.jsonl"
        path.write_text("".join(json.dumps(ev(t, ts="2026-01-01T0%d:00:00.000000Z" % h)) + "\n" for h, t in
                                ((1, "note"), (2, "tool.used"), (3, "tool.used"), (4, "tool.used"))), encoding="utf-8")
        def hours(tool_calls):
            return [e["ts"][12] for e in se.read_log(path, tool_calls=tool_calls)[0]]
        self.assertEqual((hours(True), hours(False), hours("2026-01-01T03:00:00.000000Z")), (["1", "2", "3", "4"], ["1"], ["1", "3", "4"]))

    def test_one_file_for_everything_when_only_the_log_is_named(self):
        os.environ["STUDIO_EVENTS"] = str(Path(self.tmp.name) / "one.jsonl")
        se.emit("tool.used", "Edit")
        se.emit("note", "n")
        self.assertEqual([e["type"] for e in se.read_events()], ["tool.used", "note"])
        self.assertEqual(len(fc.read_events_raw()), 2)
        os.environ["STUDIO_TRACE"] = str(Path(self.tmp.name) / "two.jsonl")
        se.emit("tool.used", "Write")
        self.assertEqual([e["summary"] for e in se.read_events(se.trace_path())], ["Write"])
        self.assertEqual([e["summary"] for e in se.read_events()], ["Edit", "n", "Write"])

    def test_one_file_that_is_named_in_two_ways_is_read_once(self):
        """Every count was double then, and so was the budget."""
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.tmp.name)
        os.environ.update(STUDIO_EVENTS="one.jsonl", STUDIO_TRACE=os.path.join(self.tmp.name, "x", "..", "one.jsonl"))
        se.emit("bug.reported", "b", project="p")
        se.emit("tool.used", "Edit", project="p")
        self.assertEqual((len(se.read_events()), len(fc.read_events_raw()), se.state(se.read_events())["projects"]["p"]["open_bugs"]), (2, 2, 1))

    def test_whoever_reads_the_log_reads_the_same_lines(self):
        """A decision with one byte in Windows' code page counted for the map of the game and not for the page."""
        log = se.log_path()
        log.parent.mkdir()
        odd = json.dumps(ev("gate.decided", summary="gut so, f\u00fcr jetzt", data={"gate": "concept", "decision": "approve"}), ensure_ascii=False)
        log.write_bytes(odd.encode("cp1252") + b"\n\xef\xbb\xbf" + json.dumps(ev("note", summary="b")).encode() + b"\n[1]\n\"x\"\n{\"ts\": \n")
        self.assertEqual(se.read_events(), fc.read_events_raw())
        self.assertEqual(([e["summary"] for e in se.read_events()], se.read_log()[1]), (["gut so, f\ufffdr jetzt", "b"], 3))
        self.assertEqual(se.state(se.read_events())["projects"]["p"]["gates"]["concept"], "approved")

    def test_a_write_that_stops_half_way_is_ended(self):
        real = os.write
        with mock.patch.object(fc.os, "write", lambda fd, data: real(fd, bytes(data[:7]))):
            se.emit("note", "a whole line")
        self.assertEqual([e["summary"] for e in se.read_events()], ["a whole line"])

    def test_who_writes_to_the_log_shuts_nobody_out(self):
        """On Windows a program can hold a file for itself alone. Git could not put the log aside then, and nobody read it."""
        path = Path(self.tmp.name) / "open.jsonl"
        fd = fc._open_append(path)
        try:
            os.write(fd, b"{}\n")
            self.assertEqual(path.read_bytes(), b"{}\n")
            other = fc._open_append(path)
            os.write(other, b"[]\n")
            os.close(other)
            path.rename(path.with_name("moved.jsonl"))
        finally:
            os.close(fd)

    def test_half_a_character_does_not_keep_an_event_out_of_the_log(self):
        """A text that was cut in the middle of an emoji. The block of a guard was not written down, and nobody was told."""
        e = se.emit("control.blocked", "smile \ud83d.cs", project="p", data={"path": "a\udc80"})
        for line in (fc.emit("note", "cut \ud83d", project="p"), e):
            self.assertIsNone(fc.not_written(line))
        self.assertEqual([x["summary"] for x in se.read_events()], ["smile \\ud83d.cs", "cut \\ud83d"])
        self.assertEqual(se.read_events()[0], e)
        self.assertEqual(self.cli("state")[0], 0)

    def test_lines_that_git_put_one_behind_the_other_are_read_in_the_order_of_time(self):
        """Two sessions wrote at the same time, and a merge keeps the lines of both: all of one, then all of the other."""
        def line(at, kind, **more):
            return dict({"ts": at, "project": "p", "actor": "human", "type": kind, "ticket": None, "summary": at, "data": {}}, **more)
        here = [line("2026-12-25T10:00:00.000001Z", "gate.requested", data={"gate": "slice"}),
                line("2026-12-25T12:00:00.000000Z", "gate.requested", data={"gate": "slice"})]
        there = [line("2026-12-25T11:00:00.000000Z", "gate.decided", data={"gate": "slice", "decision": "reject"}), {"type": "note", "summary": "no time"}]
        log = se.log_path()
        log.parent.mkdir(parents=True)
        for order in (here + there, there + here):
            with self.subTest(first=order[0]["summary"]):
                log.write_text("".join(json.dumps(e) + "\n" for e in order), encoding="utf-8")
                want = [here[0]["summary"], there[0]["summary"], "no time", here[1]["summary"]]
                self.assertEqual([e["summary"] for e in se.read_events()], want)
                self.assertEqual([e["summary"] for e in fc.read_events_raw()], want)
                self.assertEqual(se.state(se.read_events())["projects"]["p"]["gates"]["slice"], "waiting")

    def test_what_cannot_be_written_is_said(self):
        """`ticket.py` said that a ticket was moved, and the log did not know of it."""
        os.environ["STUDIO_EVENTS"] = os.path.join(self.tmp.name, "taken")
        os.mkdir(os.environ["STUDIO_EVENTS"])
        event = fc.emit("ticket.moved", "T-0001: ready -> building", project="p", ticket="T-0001")
        self.assertEqual((event["type"], event["ticket"]), ("ticket.moved", "T-0001"))
        self.assertTrue(fc.not_written(event).startswith("%s could not be written: " % os.environ["STUDIO_EVENTS"]), fc.not_written(event))
        with self.assertRaises(OSError):
            se.emit("note", "n")
        code, out, err = self.cli("emit", "--type", "note", "--summary", "n")
        self.assertEqual((code, out), (1, ""))
        self.assertTrue(err.startswith("STOP this was not recorded: %s could not be written: " % os.environ["STUDIO_EVENTS"]), err)
        del os.environ["STUDIO_EVENTS"]
        self.assertIsNone(fc.not_written(fc.emit("note", "n")))
        self.assertIsNone(fc.not_written({"type": "note"}))

    def test_a_sign_that_the_console_lacks_does_not_make_an_event_happen_twice(self):
        """Windows gives a pipe the code page 1252. The tool ended with an error after it had written, so it was run again."""
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        tool = [sys.executable, str(ROOT / "tools" / "studio_events.py")]
        ran = subprocess.run(tool + ["emit", "--type", "bug.reported", "--project", "p", "--summary", "f\u00e4llt: speed \u2192 0"], env=env, capture_output=True)
        self.assertEqual((ran.returncode, ran.stderr), (0, b""))
        self.assertEqual(json.loads(ran.stdout.decode("utf-8"))["summary"], "f\u00e4llt: speed \u2192 0")
        ran = subprocess.run(tool + ["state"], env=env, capture_output=True)
        self.assertEqual(json.loads(ran.stdout.decode("utf-8"))["projects"]["p"]["open_bugs"], 1)

    def test_a_folder_that_is_gone_stops_no_event(self):
        """An agent stands in a ticket's copy that was taken away when the ticket landed."""
        del os.environ["STUDIO_ROOT"]
        os.environ["STUDIO_EVENTS"] = os.path.join(self.tmp.name, "one.jsonl")
        with mock.patch("os.getcwd", side_effect=FileNotFoundError(2, "gone")), mock.patch.object(Path, "cwd", side_effect=FileNotFoundError(2, "gone")):
            self.assertEqual(se.find_root(), ROOT)
            self.assertEqual(self.cli("emit", "--type", "bug.fixed", "--summary", "s", "--project", "p")[0], 0)
            self.assertEqual(self.cli("state")[0], 0)

    def test_the_ticket_that_a_session_is_for_stands_in_its_events(self):
        os.environ["STUDIO_TICKET"] = "T-0001"
        for more, want in (((), "T-0001"), (("--ticket", "T-0002"), "T-0002"), (("--ticket", ""), "")):
            self.assertEqual(json.loads(self.cli("emit", "--type", "bug.reported", "--summary", "s", "--project", "p", *more)[1])["ticket"], want)
        self.assertIsNone(json.loads(self.cli("emit", "--type", "gate.requested", "--summary", "s", "--project", "p", "--data", '{"gate": "slice"}')[1])["ticket"])

    def test_an_agent_cannot_write_in_the_persons_name(self):
        def actor(*role):
            with mock.patch.object(sys, "argv", ["studio_events.py", *role, "emit", "--type", "note", "--summary", "s", "--actor", "human"]), \
                    contextlib.redirect_stdout(io.StringIO()):
                # `--as` is taken out when factory_common is loaded; the tool is a program of its own, so here it is loaded again
                fc._take_as()
                self.assertEqual(se._cli(), 0)
            os.environ.pop("STUDIO_ROLE", None)
            os.environ.pop("STUDIO_TICKET", None)
            return se.read_events()[-1]["actor"]
        self.assertEqual([actor(), actor("--as", "qa"), actor("--as", "system"), actor("--as", "builder/T-0001")],
                         ["human", "qa", "system", "builder"])

    def test_a_program_of_an_agents_own_decides_nothing_in_the_persons_name(self):
        """It need not start the tool to write an event. The shell guard puts the agent's name in front of the program."""
        said = dict(project="p", actor="human", data={"gate": "slice", "decision": "approve"})
        with mock.patch.dict(os.environ, STUDIO_ROLE="qa"):
            self.assertEqual(fc.emit("gate.decided", "approved", **said)["actor"], "qa")
        self.assertEqual(se.state(se.read_events())["projects"]["p"]["gates"]["slice"], "none")
        self.assertEqual(fc.emit("gate.decided", "approved", **said)["actor"], "human")
        self.assertEqual(se.state(se.read_events())["projects"]["p"]["gates"]["slice"], "approved")


class TestTime(EnvCase):
    """The log is read in the order of time, so a new line stands behind everything that its writer could know."""

    def at(self, clock):
        """The clock of this computer from now on."""
        for running in getattr(self, "clocks", []):
            running.stop()
        self.clocks = [mock.patch.object(fc, "_now", lambda: clock)]
        self.clocks[0].start()

    def tearDown(self):
        self.at("")
        self.clocks[0].stop()

    def gate(self):
        return se.state(se.read_events())["projects"]["p"]["gates"]["slice"]

    def test_a_clock_that_was_put_back_does_not_undo_what_happened(self):
        self.at("2026-12-25T10:10:00.000000Z")
        se.emit("gate.requested", "slice?", project="p", data={"gate": "slice"})
        self.at("2026-12-25T10:00:00.000000Z")
        self.assertEqual(se.emit("gate.decided", "yes", project="p", actor="human", data={"gate": "slice", "decision": "approve"})["ts"],
                         "2026-12-25T10:10:00.000001Z")
        self.assertEqual(self.gate(), "approved")
        self.assertEqual(fc.emit("tool.used", "Edit", project="p")["ts"], "2026-12-25T10:10:00.000002Z")  # in the other file
        self.assertEqual(se.emit("note", "n", project="p")["ts"], "2026-12-25T10:10:00.000003Z")
        self.at("2026-12-25T10:20:00.000000Z")
        self.assertEqual(se.emit("note", "n", project="p")["ts"], "2026-12-25T10:20:00.000000Z")

    def test_a_clock_that_moves_in_steps_leaves_the_lines_in_order(self):
        """Before Python 3.13 it moves every 15.6 milliseconds on Windows."""
        self.at("2026-12-25T10:00:00.015625Z")
        kinds = ["gate.decided", *se.TRACE_TYPES, "ticket.moved", "note"]
        for kind in kinds:
            se.emit(kind, kind, project="p")
        self.assertEqual([e["type"] for e in se.read_events()], kinds)

    def test_a_line_from_another_computer_need_not_stand_at_the_end(self):
        """After a merge the lines of one computer stand behind those of the other, and the last one is not the latest."""
        se.log_path().parent.mkdir()
        se.log_path().write_text("".join(json.dumps(ev("gate.requested", data={"gate": "slice"}, ts=ts)) + "\n" for ts in (
            "2026-12-25T10:00:00.000000Z", "2026-12-25T10:09:00.000000Z", "2026-12-25T10:01:00.000000Z")), encoding="utf-8")
        self.at("2026-12-25T10:05:00.000000Z")
        se.emit("gate.decided", "yes", project="p", actor="human", data={"gate": "slice", "decision": "approve"})
        self.assertEqual(self.gate(), "approved")

    def test_a_time_that_is_none_decides_nothing(self):
        se.log_path().parent.mkdir()
        lines = [ev("note", summary="a", ts="2026-12-25T10:00:00.000000Z")] + [ev("note", summary=str(ts), ts=ts) for ts in (
            None, 7, [], "soon", "9", "2026-12-25")] + [ev("note", summary="b", ts="2026-12-25T09:00:00.000000Z")]
        se.log_path().write_text("".join(json.dumps(e) + "\n" for e in lines), encoding="utf-8")
        want = ["b", "a", "None", "7", "[]", "soon", "9", "2026-12-25"]  # each stays behind the line that it stood behind
        self.assertEqual(([e["summary"] for e in se.read_events()], [e["summary"] for e in fc.read_events_raw()]), (want, want))
        self.at("2026-12-25T11:00:00.000000Z")
        self.assertEqual(se.emit("note", "n")["ts"], "2026-12-25T11:00:00.000000Z")
        with se.log_path().open("a", encoding="utf-8") as fh:  # written by hand; there is nothing after it
            fh.write(json.dumps(ev("note", ts="9999-12-31T23:59:59.999999Z")) + "\n")
        self.assertEqual(se.emit("note", "n")["ts"], "2026-12-25T11:00:00.000000Z")

    def test_the_end_of_a_long_trace_is_enough(self):
        trace = se.trace_path()
        trace.parent.mkdir()
        line = json.dumps(ev("tool.used", summary="x" * 1000, ts="2026-12-25T10:%02d:00.000000Z"))
        trace.write_text("".join(line % (n // 20) + "\n" for n in range(1200)), encoding="utf-8")
        self.at("2026-12-25T10:00:00.000000Z")
        with mock.patch.object(fc, "_event_in", side_effect=AssertionError("a line was parsed")):  # it would be done at every call
            self.assertEqual(fc._time_after(max(map(fc._time_of_line, fc._lines(trace, fc._TRACE_END)))), "2026-12-25T10:59:00.000001Z")
        self.assertLess(len(fc._lines(trace, fc._TRACE_END)), 300)
        self.assertEqual(se.emit("note", "n")["ts"], "2026-12-25T10:59:00.000001Z")


class TestSecondCopy(EnvCase):
    """Every line of the kept log lies in .studio/kept.jsonl as well, which git does not touch."""

    def setUp(self):
        super().setUp()
        self.log, self.copy = se.log_path(), se.log_path().parent.parent / ".studio" / "kept.jsonl"

    def summaries(self, path=None):
        return [e["summary"] for e in se.read_events(path)]

    def test_a_line_that_is_in_one_of_the_two_is_read_and_one_that_is_in_both_once(self):
        for text in ("a", "b", "c"):
            se.emit("note", text)
        self.assertEqual(self.log.read_bytes(), self.copy.read_bytes())
        lines = self.log.read_bytes().splitlines(True)
        self.log.write_bytes(lines[0] + lines[2] + lines[0])
        self.copy.write_bytes(lines[1] + lines[2])
        self.assertEqual((self.summaries(), [e["summary"] for e in fc.read_events_raw()], se.read_log()[1]), (["a", "b", "c"], ["a", "b", "c"], 0))
        se.emit("tool.used", "Edit")
        self.assertEqual(len(self.log.read_bytes().splitlines()), 3)  # what goes to the trace puts nothing back
        se.emit("note", "d")
        self.assertEqual(self.log.read_bytes().splitlines(True)[3:], [lines[1], self.copy.read_bytes().splitlines(True)[-1]])
        self.assertEqual((self.summaries(), len(self.copy.read_bytes().splitlines())), (["a", "b", "c", "Edit", "d"], 3))

    def test_whoever_wants_a_line_gone_takes_it_out_of_both(self):
        for text in ("a", "b"):
            se.emit("note", text)
        for path in (self.log, self.copy):
            path.write_bytes(path.read_bytes().splitlines(True)[1])
        se.emit("note", "c")
        self.assertEqual((self.summaries(), self.summaries(self.log)), (["b", "c"], ["b", "c"]))
        self.assertIn("take it out of both", " ".join(se.__doc__.split()))

    def test_the_path_decides_whether_there_is_one(self):
        """The dashboard's server hands the studio's own log to its tools as STUDIO_EVENTS, and there the person's clicks arrive."""
        os.environ.update(STUDIO_EVENTS=str(self.log), STUDIO_TRACE=str(self.copy.with_name("trace.jsonl")))
        se.emit("gate.decided", "clicked", actor="human")
        self.assertEqual(self.summaries(self.copy), ["clicked"])
        os.environ.update(STUDIO_EVENTS=str(self.log.with_name("other.jsonl")))
        se.emit("note", "elsewhere")
        self.assertEqual((self.summaries(self.copy), self.summaries()), (["clicked"], ["elsewhere"]))

    def test_nothing_is_put_back_from_a_look_that_failed(self):
        """For a moment another program may hold the log. All its lines would have been written a second time."""
        for text in ("a", "b"):
            se.emit("note", text)
        real = open

        def held(path, *how, **more):
            if Path(path) == self.log:
                raise PermissionError(13, "held")
            return real(path, *how, **more)
        with mock.patch("builtins.open", held), mock.patch.object(fc.time, "sleep"):
            se.emit("note", "c")
        self.assertEqual(self.summaries(self.log), ["a", "b", "c"])

    def test_a_long_log_gets_back_only_what_is_missing(self):
        """STUDIO_EVENTS alone makes one file of log and trace. Only the end of that was looked at, so all before it seemed to be missing."""
        os.environ.update(STUDIO_EVENTS=str(self.log))
        with mock.patch.object(fc, "_TRACE_END", 300):
            for n in range(9):
                se.emit("note", str(n))
        self.assertEqual([len(path.read_bytes().splitlines()) for path in (self.log, self.copy)], [9, 9])

    def test_a_copy_that_cannot_be_written_stops_nothing(self):
        se.emit("note", "a")
        self.copy.unlink()
        self.copy.mkdir()
        self.assertIsNone(fc.not_written(fc.emit("note", "b")))
        self.assertEqual([e["summary"] for e in fc.read_events_raw()], ["a", "b"])

    def test_a_log_that_is_gone_for_a_moment_ends_nobody(self):
        """Git takes the old file away before it puts the new one there."""
        se.emit("note", "a")
        self.log.unlink()
        self.copy.unlink()
        with mock.patch.object(Path, "is_file", return_value=True):
            self.assertEqual((se.read_log(), fc.read_events_raw()), (([], 0), []))


class TestWithGit(EnvCase):
    """The kept log lies in git. These tests ask git itself, and so they hold .gitattributes and .gitignore too."""

    def setUp(self):
        super().setUp()
        self.here = Path(self.tmp.name) / "pc"
        self.here.mkdir()
        for name in (".gitattributes", ".gitignore"):
            (self.here / name).write_bytes((ROOT / name).read_bytes())
        (self.here / "studio.json").write_text("{}\n", encoding="utf-8", newline="\n")
        self.git("init", "-q", "-b", "main")
        self.commit("start")
        self.go(self.here)

    def git(self, *words, fine=True):
        ran = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t.t", "-c", "commit.gpgsign=false", *words], cwd=self.here, capture_output=True,
                             encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")})
        if fine:
            self.assertEqual(ran.returncode, 0, (words, ran.stdout, ran.stderr))
        return ran

    def commit(self, text):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", text)

    def go(self, folder):
        """The computer on which everything happens from now on."""
        self.here = folder
        os.environ["STUDIO_ROOT"] = str(folder)

    def test_what_a_person_decided_outlives_every_git_command(self):
        se.emit("note", "asked", project="p")
        self.commit("log")
        for words in (["stash", "-q"], ["checkout", "-q", "--", "."], ["restore", "."], ["reset", "-q", "--hard"], ["checkout", "-q", "-f", "main"]):
            with self.subTest(git=words):
                said = "yes, after git " + " ".join(words)
                se.emit("gate.decided", said, project="p", actor="human", data={"gate": "slice", "decision": "approve"})
                self.git(*words)
                self.assertNotIn(said, se.log_path().read_text(encoding="utf-8"))  # git has taken it away
                self.assertEqual(se.state(se.read_events())["projects"]["p"]["gates"]["slice"], "approved")
                self.assertIn(said, [e["summary"] for e in fc.read_events_raw()])
                se.emit("gate.requested", "again", project="p", data={"gate": "slice"})  # and with the next line it goes back, to be committed
                self.assertEqual(se.log_path().read_text(encoding="utf-8").count(said), 1)
                self.commit("log")
        self.assertEqual(len(se.log_path().read_bytes().splitlines()), len(se.read_events()))

    def test_two_computers_write_and_each_reads_what_happened_once(self):
        """After "Squash and merge" the same branch goes on, and git writes lines twice. One fix then closed two bugs."""
        pc, cloud = self.here, Path(self.tmp.name) / "cloud"
        for n in (1, 2):
            se.emit("bug.reported", "crash-%d" % n, project="p")
        self.commit("two bugs")
        self.git("clone", "-q", str(pc), str(cloud))
        self.go(cloud)
        se.emit("note", "written in the cloud", project="p")
        self.commit("cloud")
        self.go(pc)
        self.git("switch", "-q", "-c", "one")
        se.emit("bug.fixed", "crash-1 fixed", project="p")
        self.commit("fix")
        for words in (["switch", "-q", "main"], ["pull", "-q", "--no-rebase", "--no-edit", str(cloud), "main"], ["merge", "-q", "--squash", "one"]):
            self.git(*words)  # both have written at the end of the file, and git asks nobody
        self.commit("pull request 1")
        self.git("switch", "-q", "one")
        se.emit("note", "the branch goes on", project="p")
        self.commit("more")
        self.git("merge", "-q", "--no-edit", "main")
        (pc / ".studio" / "kept.jsonl").unlink()  # as on a computer that has written none of these lines
        lines = se.log_path().read_bytes().splitlines()
        self.assertGreater(len(lines), len(set(lines)))  # git did write one twice
        events = se.read_events()
        self.assertEqual(sorted(e["summary"] for e in events), ["crash-1", "crash-1 fixed", "crash-2", "the branch goes on", "written in the cloud"])
        self.assertEqual(se.state(events)["projects"]["p"]["open_bugs"], 1)
        self.assertEqual(events, sorted(events, key=lambda e: e["ts"]))

    def test_the_kept_log_is_in_git_and_the_rest_is_not(self):
        for path, ignored in (("log/events.jsonl", 1), (".studio/trace.jsonl", 0), (".studio/kept.jsonl", 0), (".studio/agents/a1", 0), (".studio/sessions/s1", 0)):
            self.assertEqual(self.git("check-ignore", "-q", path, fine=False).returncode, ignored, path)
        self.assertIn("merge: union", self.git("check-attr", "merge", "--", "log/events.jsonl").stdout)

    def test_two_studios_write_into_the_playbook_and_git_asks_nobody(self):
        """Each puts what it has learned at the top. A line with which both new entries end is there only once after that: git takes it for
        the same one. test_n_documents.py finds such an entry by its form."""
        def write(*lessons):
            (self.here / "PLAYBOOK.md").write_text("## Entries\n\n" + "\n\n".join(lessons) + "\n", encoding="utf-8", newline="\n")
            self.commit("a lesson")
        form = "### 2026-12-26 %s\n- Project / ticket: studio, none\n- What happened: %s\n- Control(s) affected: %s"
        old, ours, theirs = (form % (name, name, control) for name, control in (("old", "C1"), ("ours", "C8"), ("theirs", "C19")))
        write(old)
        self.git("switch", "-q", "-c", "theirs")
        write(theirs, old)
        self.git("switch", "-q", "main")
        write(ours, old)
        self.git("merge", "-q", "--no-edit", "theirs")
        there = (self.here / "PLAYBOOK.md").read_text(encoding="utf-8")
        self.assertEqual([there.count(lesson) for lesson in (old, ours, theirs)], [1, 1, 1], there)
        self.assertEqual(there.count("### "), 3)


class TestOnlyThePerson(EnvCase):
    """Only the person decides at a gate (C19), and the tool holds that too."""
    DECIDE = ("emit", "--type", "gate.decided", "--summary", "concept approved", "--project", "p", "--data", '{"gate": "concept", "decision": "approve"}')

    def gate(self):
        return se.state(se.read_events())["projects"].get("p", {"gates": {"concept": "none"}})["gates"]["concept"]

    def test_the_person_decides_in_a_terminal_and_in_a_session_with_guards(self):
        self.assertEqual(self.cli(*self.DECIDE)[0], 0)
        self.assertEqual((self.gate(), se.read_events()[-1]["actor"]), ("approved", "human"))  # whatever --actor says or does not say
        os.environ.update(CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s1")
        fc.note_guards("s1")
        self.assertEqual(self.cli(*self.DECIDE, "--actor", "system")[0], 0)
        self.assertEqual([e["actor"] for e in se.read_events()], ["human", "human"])

    def test_an_agent_is_refused_and_so_is_everybody_where_the_guards_do_not_run(self):
        for env in [{"STUDIO_ROLE": role} for role in fc.ACTORS if role != "human"] + [{"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "s2"}]:
            with self.subTest(env), mock.patch.dict(os.environ, env):
                code, out, err = self.cli(*self.DECIDE, "--actor", "human")
                self.assertEqual((code, out), (1, ""))
                self.assertTrue(err.startswith("BLOCKED [C19] C19 human gates (P6): The decision at the gate concept of p is for the person alone, and "), err)
                blocked = se.read_events()[-1]
                self.assertEqual((blocked["type"], blocked["control"], blocked["project"], blocked["actor"]),
                                 ("control.blocked", "C19", "p", env.get("STUDIO_ROLE", "human")))
        self.assertEqual(self.gate(), "none")

    def test_a_decision_that_is_not_the_persons_opens_no_gate(self):
        for actor in fc.ACTORS[:-2] + ("system", None, "Human"):
            se.emit("gate.decided", "s", project="p", actor=actor, data={"gate": "concept", "decision": "approve"})
        self.assertEqual(self.gate(), "none")


class TestState(unittest.TestCase):
    def test_empty(self):
        s = se.state([])
        self.assertEqual(s["projects"], {})
        self.assertEqual(s["waiting_on_human"], [])
        self.assertEqual(s["agents"], {})
        self.assertEqual(s["recent"], [])
        self.assertEqual(set(s["metrics"]), {"tickets_done", "checks_pass", "checks_fail",
                                             "controls_blocked", "bugs_reported", "bugs_fixed"})

    def test_a_game_made_again_under_the_same_name_starts_from_nothing(self):
        """The log knows a game by its short name alone. An approval was given to the game that was there then."""
        old = [ev("project.created", ts="a"), ev("gate.decided", data={"gate": "concept", "decision": "approve"}, ts="b"),
               ev("gate.requested", data={"gate": "slice"}, ts="c"), ev("ticket.created", ticket="T-0001", ts="d"),
               ev("bug.reported", ts="e"), ev("check.run", control="C7", status="pass", ts="f")]
        other = [dict(e, project="q") for e in old]
        s = se.state(old + other + [ev("project.created", ts="g")])
        self.assertEqual(s["projects"]["p"], {"tickets": {}, "gates": dict.fromkeys(se.GATES, "none"), "checks": {}, "open_bugs": 0,
                                              "last_event": "g"})
        self.assertEqual([(w["project"], w["gate"]) for w in s["waiting_on_human"]], [("q", "slice")])
        self.assertEqual(s["projects"]["q"]["gates"]["concept"], "approved")
        # nor is anybody still at work on the old one
        begun = [ev("agent.started", actor="builder", ticket="T-0001"), ev("agent.started", actor="qa", project="q"), ev("project.created")]
        self.assertEqual(list(se.state(begun)["agents"]), ["qa"])
        self.assertEqual(sorted(se.state(begun + [ev("agent.started", actor="builder")])["agents"]), ["builder", "qa"])

    def test_ticket_stage(self):
        s = se.state([
            ev("ticket.created", ticket="T-0001", data={"title": "Paddle"}, ts="t1"),
            ev("ticket.created", ticket="T-0002", data={"title": "Ball"}, ts="t1"),
            ev("ticket.moved", ticket="T-0001", data={"from": "backlog", "to": "ready"}, ts="t2"),
            ev("ticket.moved", ticket="T-0001", data={"from": "ready", "to": "done"}, actor="qa", ts="t3"),
        ])
        t = s["projects"]["p"]["tickets"]
        self.assertEqual(t["T-0001"]["stage"], "done")
        self.assertEqual(t["T-0001"]["title"], "Paddle")
        self.assertEqual(t["T-0001"]["actor"], "qa")
        self.assertEqual(t["T-0001"]["updated"], "t3")
        self.assertEqual(t["T-0002"]["stage"], "backlog")
        self.assertEqual(s["metrics"]["tickets_done"], 1)

    def test_tickets_that_were_taken_back_at_once_are_not_shown(self):
        """The tickets of a request, or of an experiment's pick, are made together with it or not at all. Those that were written before the fault stood on the board."""
        made = [ev("ticket.created", ticket=tid) for tid in ("T-0001", "T-0002", "T-0003")]
        for removed, left in ((["T-0002", "T-0003", "T-0009"], ["T-0001"]), ([], ["T-0001", "T-0002", "T-0003"]),
                              ("T-0001", ["T-0001", "T-0002", "T-0003"]), ([["T-0001"], None], ["T-0001", "T-0002", "T-0003"])):
            for kind in ("request.tickets_failed", "experiment.ticket_failed"):
                with self.subTest(removed=removed, kind=kind):
                    self.assertEqual(sorted(se.state(made + [ev(kind, data={"removed": removed})])["projects"]["p"]["tickets"]), left)

    def test_gates(self):
        s = se.state([
            ev("gate.requested", data={"gate": "concept"}, ts="a", status="waiting"),
            ev("gate.requested", data={"gate": "slice"}, ts="b", status="waiting"),
            ev("gate.requested", data={"gate": "milestone"}, ts="c"),
            ev("gate.requested", data={"gate": "release"}, ts="d"),
            ev("gate.decided", data={"gate": "concept", "decision": "approve"}, ts="e"),
            ev("gate.decided", data={"gate": "milestone", "decision": "reject"}, ts="f"),
            ev("gate.decided", data={"gate": "release", "decision": "kill"}, ts="g"),
        ])
        g = s["projects"]["p"]["gates"]
        self.assertEqual(g, {"concept": "approved", "slice": "waiting",
                             "milestone": "rejected", "release": "killed"})
        self.assertEqual([w["gate"] for w in s["waiting_on_human"]], ["slice"])
        self.assertEqual(s["waiting_on_human"][0]["project"], "p")

    def test_gate_rerequest_after_reject(self):
        s = se.state([
            ev("gate.requested", data={"gate": "slice"}),
            ev("gate.decided", data={"gate": "slice", "decision": "reject"}),
            ev("gate.requested", data={"gate": "slice"}),
        ])
        self.assertEqual(s["projects"]["p"]["gates"]["slice"], "waiting")
        self.assertEqual(len(s["waiting_on_human"]), 1)

    def test_checks_latest_per_control(self):
        s = se.state([
            ev("check.run", control="C9", status="fail", ts="1", summary="bad"),
            ev("check.run", control="C8", status="pass", ts="2"),
            ev("check.run", control="C9", status="pass", ts="3", summary="good"),
            ev("check.run", project="q", control="C9", status="fail", ts="4"),
        ])
        c = s["projects"]["p"]["checks"]
        self.assertEqual(c["C9"], {"status": "pass", "ts": "3", "summary": "good"})
        self.assertEqual(c["C8"]["status"], "pass")
        self.assertEqual(s["projects"]["q"]["checks"]["C9"]["status"], "fail")
        self.assertEqual(s["metrics"]["checks_pass"], 2)
        self.assertEqual(s["metrics"]["checks_fail"], 2)

    def test_bugs_floor(self):
        s = se.state([ev("bug.fixed"), ev("bug.reported"), ev("bug.reported"), ev("bug.fixed")])
        self.assertEqual(s["projects"]["p"]["open_bugs"], 1)
        self.assertEqual(s["metrics"]["bugs_reported"], 2)
        self.assertEqual(s["metrics"]["bugs_fixed"], 2)
        s = se.state([ev("bug.fixed")])
        self.assertEqual(s["projects"]["p"]["open_bugs"], 0)

    def test_agents(self):
        s = se.state([
            ev("agent.started", actor="builder", ticket="T-1", summary="go", ts="1"),
            ev("agent.started", actor="qa", ts="2"),
            ev("agent.stopped", actor="builder", ts="3", summary="done"),
        ])
        self.assertEqual(s["agents"]["builder"]["status"], "idle")
        self.assertEqual(s["agents"]["builder"]["summary"], "done")
        self.assertEqual(s["agents"]["qa"]["status"], "working")
        self.assertEqual(s["agents"]["qa"]["project"], "p")
        self.assertEqual(set(s["agents"]["builder"]), {"project", "ticket", "status", "summary", "ts"})

    def test_a_role_is_idle_when_all_its_agents_have_stopped(self):
        """/build starts the builders of several tickets in one message."""
        def at(kind, who, actor="builder", **more):
            return ev(kind, actor=actor, data={"agent_id": who}, ts=who, **more)
        two = [at("agent.started", "b1", ticket="T-0001"), at("agent.started", "b2", ticket="T-0002"), at("agent.stopped", "b2", ticket="T-0002")]
        self.assertEqual(se.state(two)["agents"]["builder"], {"project": "p", "ticket": "T-0001", "status": "working", "summary": "s", "ts": "b1"})
        self.assertEqual(se.state(two + [at("agent.stopped", "b1", ticket="T-0001")])["agents"]["builder"]["status"], "idle")
        # one that is none of the studio's began as nobody, and is the builder by the time it stops
        turned = [at("agent.started", "g", "system"), at("agent.stopped", "g", ticket="T-0001")]
        self.assertEqual({role: a["status"] for role, a in se.state(turned)["agents"].items()}, {"system": "idle", "builder": "idle"})
        self.assertEqual(se.state(two + turned)["agents"]["builder"]["status"], "working")

    def test_the_gate_that_waits_longest_comes_first(self):
        waits = [ev("gate.requested", project=slug, data={"gate": "slice"}, ts=ts) for slug, ts in (("b", "2"), ("c", "3"), ("a", "1"))]
        self.assertEqual([w["project"] for w in se.state(waits)["waiting_on_human"]], ["a", "b", "c"])

    def test_a_ticket_first_heard_of_when_it_moves_has_its_title(self):
        moved = ev("ticket.moved", ticket="T-0007", summary="T-0007: backlog -> ready", data={"title": "Pause key", "from": "backlog", "to": "ready"})
        self.assertEqual(se.state([moved])["projects"]["p"]["tickets"]["T-0007"]["title"], "Pause key")

    def test_metrics_blocked_and_last_event(self):
        s = se.state([ev("control.blocked", control="C5", ts="9"), ev("note", ts="10")])
        self.assertEqual(s["metrics"]["controls_blocked"], 1)
        self.assertEqual(s["projects"]["p"]["last_event"], "10")

    def test_recent(self):
        events = [ev("note", ts=str(i), summary=str(i)) for i in range(60)]
        s = se.state(events)
        self.assertEqual(len(s["recent"]), 50)
        self.assertEqual(s["recent"][0]["summary"], "59")
        self.assertEqual(s["recent"][-1]["summary"], "10")

    def test_tolerates_odd_events(self):
        s = se.state([{"type": "ticket.moved"}, {"type": "gate.decided", "data": "x"}, {}])
        self.assertIn("projects", s)
        odd = [ev(kind, actor=actor, data={"agent_id": who}, ts=ts) for kind in ("agent.started", "agent.stopped", "check.run", "ticket.moved")
               for actor in ("builder", None) for who in ([], {}, 7, "a") for ts in (None, 3, "2026-01-01")]
        self.assertEqual(se.state(odd)["agents"]["builder"]["status"], "idle")


class TestStateOfAStudio(EnvCase):
    """What the board takes from the studio round about the log: the tickets' files, and how far its trace goes back."""

    def setUp(self):
        super().setUp()
        self.game = Path(self.tmp.name) / "games" / "pong"
        (self.game / "tickets").mkdir(parents=True)
        (Path(self.tmp.name) / "studio.json").write_text('{"projects": [{"slug": "p", "path": "games/pong"}, 7, {"slug": "q"}]}', encoding="utf-8")

    def ticket(self, name, text):
        (self.game / "tickets" / name).write_text(text, encoding="utf-8")

    def test_a_tickets_file_says_what_it_is_called_and_where_it_stands(self):
        """Two computers both made a T-0002, and one of the two was given another number by hand when they came together."""
        self.ticket("T-0002.md", "---\nid: T-0002\ntitle: Slower ball\nstage: blocked\n---\n")
        self.ticket("T-0003.md", "---\nid: T-0003\ntitle: Sound for the paddle\nstage: done\n---\n")
        self.ticket("T-0004.md", "no front matter")
        self.ticket("T-0005.md", "---\ntitle:\n---\n")
        self.ticket("T-x.md", "---\ntitle: no ticket\n---\n")
        told = [ev("ticket.created", ticket="T-0002", data={"title": "Slower ball"}, ts="1"), ev("ticket.moved", ticket="T-0002", data={"to": "blocked"}, ts="2"),
                ev("ticket.created", ticket="T-0002", data={"title": "Sound for the paddle"}, ts="3"),
                ev("ticket.created", ticket="T-0004", data={"title": "Pause"}, ts="4"), ev("ticket.created", ticket="T-0009", data={"title": "Gone"}, ts="5")]
        s = se.state(told + [dict(told[0], project="q"), dict(told[0], project="elsewhere")])
        self.assertEqual({tid: (t["title"], t["stage"], t["updated"]) for tid, t in s["projects"]["p"]["tickets"].items()}, {
            "T-0002": ("Slower ball", "blocked", "3"), "T-0003": ("Sound for the paddle", "done", None), "T-0004": ("Pause", "backlog", "4"),
            "T-0005": ("", "backlog", None)}, "T-0009 has no file: it was taken away, or never kept")
        self.assertEqual([s["projects"][slug]["tickets"]["T-0002"]["title"] for slug in ("q", "elsewhere")], ["Slower ball"] * 2)
        self.assertEqual(s["metrics"]["tickets_done"], 1)

    def test_a_ticket_that_was_given_up_is_told_from_one_that_waits_for_an_answer(self):
        """The producer flags what is blocked. The person has said already that they do not want this one."""
        for tid, more in (("T-0001", ""), ("T-0002", "given_up: yes\n"), ("T-0003", "given_up: no\n")):
            self.ticket(tid + ".md", "---\ntitle: x\nstage: blocked\n%s---\n" % more)
        told = se.state([ev("ticket.moved", ticket="T-0001", data={"to": "blocked"})])["projects"]["p"]["tickets"]
        self.assertEqual({tid: t.get("given_up") for tid, t in told.items()}, {"T-0001": None, "T-0002": True, "T-0003": None})

    def test_one_event_is_judged_without_a_look_at_the_files(self):
        """The page asks for the gates of a game in this way, for every decision there is."""
        with mock.patch.object(fc, "load_studio_json", side_effect=AssertionError("studio.json was read")):
            se.state([ev("gate.decided", data={"gate": "slice", "decision": "approve"})])


if __name__ == "__main__":
    unittest.main()
