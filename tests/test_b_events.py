"""Tests for tools/studio_events.py (C16, P5). Uses temp dirs only."""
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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import factory_common as fc  # noqa: E402
import studio_events as se  # noqa: E402


def _worker(path, n, tag):
    os.environ["STUDIO_EVENTS"] = path
    for i in range(n):
        se.emit("note", "x" * 300 + " %s-%d" % (tag, i), actor="builder",
                data={"tag": tag, "i": i, "pad": "y" * 500})


def ev(type, project="p", actor="builder", ticket=None, control=None,
       status="info", data=None, ts="2026-01-01T00:00:00Z", summary="s"):
    return {"ts": ts, "project": project, "actor": actor, "type": type,
            "ticket": ticket, "control": control, "status": status,
            "summary": summary, "data": data or {}}


class EnvCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.saved = {k: os.environ.get(k) for k in ("STUDIO_ROOT", "STUDIO_EVENTS", "STUDIO_TRACE", "STUDIO_ROLE", "STUDIO_TICKET")}
        self.addCleanup(self._restore)
        for name in ("STUDIO_EVENTS", "STUDIO_TRACE", "STUDIO_ROLE", "STUDIO_TICKET"):
            os.environ.pop(name, None)
        os.environ["STUDIO_ROOT"] = self.tmp.name

    def _restore(self):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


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
        path.write_text(json.dumps(ev("note")) + "\n" + json.dumps(ev("note")) + "\n", encoding="utf-8-sig")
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
        real, refused = se._open_append, []

        def twice_refused(path):
            if len(refused) < 2:
                refused.append(path)
                raise PermissionError(13, "The process cannot access the file")
            return real(path)

        with mock.patch.object(se, "_open_append", twice_refused), mock.patch.object(se.time, "sleep"):
            se.emit("gate.decided", "the person said yes", actor="human")
        self.assertEqual([e["summary"] for e in se.read_events()], ["the person said yes"])
        with mock.patch.object(se, "_open_append", side_effect=PermissionError(13, "held")), \
                mock.patch.object(se.time, "sleep"), self.assertRaises(PermissionError):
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

    def test_what_can_be_measured_again_goes_to_the_trace(self):
        """In the cloud the machine is thrown away: what a person decided is kept in git, and a list of tool calls is not."""
        self.assertEqual(se.TRACE_TYPES, fc.TRACE_TYPES)
        se.emit("gate.decided", "yes", project="p", actor="human")
        for kind in se.TRACE_TYPES:
            se.emit(kind, kind, project="p")
        se.emit("ticket.moved", "T-0001: ready -> building", project="p", ticket="T-0001")
        self.assertEqual([e["type"] for e in se.read_events(se.log_path())], ["gate.decided", "ticket.moved"])
        self.assertEqual([e["type"] for e in se.read_events(se.trace_path())], list(se.TRACE_TYPES))
        both = ["gate.decided", *se.TRACE_TYPES, "ticket.moved"]
        self.assertEqual([e["type"] for e in se.read_events()], both)
        self.assertEqual([e["type"] for e in fc.read_events_raw()], both)
        self.assertEqual([e["type"] for e in se.read_log(tool_calls=False)[0]], [t for t in both if t != "tool.used"])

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


if __name__ == "__main__":
    unittest.main()
