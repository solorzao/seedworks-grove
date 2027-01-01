"""Tests for the dashboard's two new routes, GET /api/studio and POST /api/request (C16, C25).
A real server on a free port, temp dirs only.
"""
import http.client
import json
import os
import re
import socket
import sys
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "dashboard"))
sys.path.insert(0, str(REPO / "tests"))

from test_m_studio_view import DEEP, ViewBase  # noqa: E402
import factory_common  # noqa: E402
import records  # noqa: E402
import request as request_tool  # noqa: E402
import server  # noqa: E402
import studio_view  # noqa: E402


class RouteBase(ViewBase):
    def setUp(self):
        super().setUp()
        self.srv = server.make_server("127.0.0.1", 0)
        threading.Thread(target=self.srv.serve_forever, args=(0.01,), daemon=True).start()  # shutdown() waits until it looks again

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def ask(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=60)
        data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        # as a browser does it: with a click it names the page. None: it is left out
        named = {"Origin": "http://127.0.0.1:%d" % self.srv.server_address[1]} if method == "POST" else {}
        conn.request(method, path, body=data, headers={k: v for k, v in dict(named, **(headers or {})).items() if v is not None})
        got = conn.getresponse()
        raw = got.read()
        conn.close()
        return got.status, got.headers, raw

    def decide(self, rid, decision="approve", project="demo", seen=None, reason="", **headers):
        """seen: what the page has for the request as it is now, when it is not given."""
        if seen is None:
            seen = records.fingerprint(self.read(rid)) if self.path(rid).is_file() else "0" * 64
        status, _, raw = self.ask("POST", "/api/request", {"project": project, "request": rid, "decision": decision, "reason": reason, "seen": seen}, headers)
        return status, json.loads(raw)


class TestStudioRoute(RouteBase):
    def test_it_answers_with_the_whole_studio(self):
        status, headers, raw = self.ask("GET", "/api/studio")
        self.assertEqual((status, headers["Cache-Control"], headers["X-Frame-Options"]), (200, "no-cache, no-store", "DENY"))
        got = json.loads(raw)
        self.assertEqual((got.pop("current"), got.pop("page")), (True, str((server.STATIC / "index.html").stat().st_mtime_ns)))
        view = json.loads(json.dumps(studio_view.build()))
        for game in got["games"]:  # how it runs is measured while somebody plays, and only the server looks there
            self.assertEqual(set(game.pop("pulse", {})), {"sign", "live", "itself"} if game["built"] else set())
            if game["styles"]:  # and whether its pictures are being drawn just now
                self.assertEqual([game["styles"].pop(key) for key in ("making", "trouble")], [False, ""])
        self.assertEqual({key: got[key] for key in view}, view)  # the server has more to say than that: tests/test_b_server.py

    def test_it_says_when_the_studio_was_updated(self):
        """git writes the files anew, and the server goes on with what it read at its start. A tool that it does not run on is not its matter."""
        self.assertLessEqual({"server.py", "studio_view.py", "studio_events.py", "factory_common.py", "records.py", "ticket.py"}, {f.name for f in server.RUNS_ON})
        self.assertNotIn("demo_studio.py", {f.name for f in server.RUNS_ON})
        told = lambda: [json.loads(self.ask("GET", "/api/studio")[2])[key] for key in ("current", "page")]
        tool, static = self.root / "tool.py", self.root / "static"
        static.mkdir()
        for file in (tool, static / "index.html"):
            file.write_text("as it was", encoding="utf-8")
        with mock.patch.dict(server.RUNS_ON, {tool: server._written(tool)}), mock.patch.object(server, "STATIC", static):
            before = told()
            then = 10 ** 18  # a whole second: Windows keeps no finer part than 100 nanoseconds
            os.utime(static / "index.html", ns=(then, then))
            self.assertEqual((before[0], told()), (True, [True, str(then)]))
            self.assertNotEqual(before[1], str(then))
            os.utime(tool, ns=(then, then))
            self.assertEqual(told()[0], False)
            tool.unlink()
            self.assertEqual(told()[0], False)

    def test_half_a_character_does_not_stop_the_answer(self):
        self.set_game_json(title="half \ud83d")
        status, _, raw = self.ask("GET", "/api/studio")
        self.assertEqual((status, json.loads(raw)["games"][0]["title"]), (200, "half \ud83d"))

    def test_another_host_or_website_is_refused(self):
        for headers in ({"Host": "evil.example"}, {"Host": "localhost.evil.example"}, {"Origin": "http://evil.example"},
                        {"Origin": "http://localhost:3000"}):
            self.assertEqual(self.ask("GET", "/api/studio", headers=headers)[0], 403, headers)
        self.assertEqual(self.ask("GET", "/")[1]["X-Frame-Options"], "DENY")  # nor may it show the page inside its own
        here = "localhost:%d" % self.srv.server_address[1]  # the other name a person may type
        self.assertEqual(self.ask("GET", "/api/studio", headers={"Host": here, "Origin": "http://" + here})[0], 200)

    def test_every_answer_says_that_no_other_page_may_show_it(self):
        for method, path, status in (("GET", "/", 200), ("GET", "/nope", 404), ("POST", "/nope", 404), ("PUT", "/", 501),
                                     ("OPTIONS", "/api/gate", 501)):  # the library writes these two by itself
            got, headers, _ = self.ask(method, path)
            said = [headers.get_all(name) for name in ("X-Frame-Options", "X-Content-Type-Options")]
            self.assertEqual((got, said), (status, [["DENY"], ["nosniff"]]), method + " " + path)

    def test_a_studio_that_cannot_be_read_is_a_json_answer(self):
        with mock.patch.object(studio_view, "build", side_effect=RuntimeError("boom")):
            status, _, raw = self.ask("GET", "/api/studio")
        self.assertEqual((status, json.loads(raw)), (500, {"error": "the studio could not be read: RuntimeError: boom"}))
        with mock.patch.object(studio_view, "build", return_value={"n": float("nan")}):  # which is no JSON for a browser
            self.assertEqual(self.ask("GET", "/api/studio")[0], 500)

    def test_every_get_is_answered_and_the_window_stays_quiet(self):
        """A name longer than a file's may be, and a line in which the game is a list, broke the answer off, with a page of
        Python in the person's window."""
        self.events.write_text(json.dumps({"ts": "2026-12-21T00:00:00Z", "project": ["demo"], "actor": "human", "type": "note"}) + "\n",
                               encoding="utf-8")
        with mock.patch.object(server.ThreadingHTTPServer, "handle_error") as said:  # what writes into the window
            for path, status in (("/" + "a" * 5000, 404), ("/api/state", 200), ("/api/events", 200)):
                self.assertEqual(self.ask("GET", path)[0], status, path[:20])
            for line in (b"GET http://[ HTTP/1.0", b"POST http://[ HTTP/1.0"):  # no address at all
                with socket.create_connection(("127.0.0.1", self.srv.server_address[1]), timeout=60) as plain:
                    plain.sendall(line + b"\r\nHost: localhost\r\n\r\n")
                    self.assertIn(b" 404 ", plain.recv(100).split(b"\r\n")[0], line)
            with mock.patch.object(server.studio_events, "state", side_effect=RuntimeError("boom")):
                status, _, raw = self.ask("GET", "/api/state")
        self.assertEqual((status, json.loads(raw)), (500, {"error": "the server had a problem: RuntimeError: boom"}))
        self.assertEqual(said.call_count, 0)

    def test_a_page_from_somewhere_else_makes_the_server_read_nothing(self):
        """An image with the address of a route was enough. Another port of this computer is "same-site" to a browser."""
        routes = ("/api/studio", "/api/state", "/api/events")
        with mock.patch.object(server.studio_events, "read_log", wraps=server.studio_events.read_log) as read:
            for site in ("cross-site", "same-site", "anything"):
                self.assertEqual([self.ask("GET", path, headers={"Sec-Fetch-Site": site})[0] for path in routes], [403] * 3, site)
            self.assertEqual(read.call_count, 0)
            for headers in ({"Sec-Fetch-Site": "same-origin"}, {"Sec-Fetch-Site": "none"}, {}):  # the page, an address typed in, a program
                self.assertEqual([self.ask("GET", path, headers=headers)[0] for path in routes], [200] * 3, headers)
            self.assertEqual(read.call_count, 1)  # and all three have the one reading
        self.assertEqual(self.ask("GET", "/", headers={"Sec-Fetch-Site": "cross-site"})[0], 200)  # a link to the page opens it

    def test_the_other_two_routes_leave_out_the_old_tool_calls_too(self):
        """They are nearly the whole trace: with 200 MB of it each answer took a gigabyte of memory."""
        for ts, summary in (("2020-01-01T00:00:00Z", "long ago"), ("2999-01-01T00:00:00Z", "of late")):
            with open(self.events, "a", encoding="utf-8") as log:
                log.write(json.dumps({"ts": ts, "project": "demo", "actor": "builder", "type": "tool.used", "summary": summary}) + "\n")
        for path, field in (("/api/events", "events"), ("/api/state", "recent")):
            self.assertEqual([e["summary"] for e in json.loads(self.ask("GET", path)[2])[field]], ["of late"])

    def test_a_page_that_went_away_leaves_nothing_in_the_window(self):
        with mock.patch.object(server.ThreadingHTTPServer, "handle_error") as said:
            for error in (ConnectionAbortedError(), ConnectionResetError(), RuntimeError("boom")):
                try:
                    raise error
                except Exception:
                    self.srv.handle_error(None, ("127.0.0.1", 50000))
        self.assertEqual(said.call_count, 1)  # only the real one


class TestRequestRoute(RouteBase):
    def test_approve_does_what_the_tool_does_as_the_person(self):
        rid = self.new()
        self.fill(rid)
        self.assertEqual(self.decide(rid), (200, {"ok": True, "lines": ["R-0001: approved", "R-0001: created T-0001, T-0002"]}))
        self.assertEqual((self.read(rid)["status"], self.ticket_files()), ("approved", ["T-0001.md", "T-0002.md"]))
        said = self.events_of("request.approved")
        self.assertEqual([(e["project"], e["actor"]) for e in said], [("demo", "human")])

    def test_the_tool_hears_of_the_log_files_that_were_named_to_the_server(self):
        """The usual ones it finds as the server does."""
        for named in ({}, {"STUDIO_EVENTS": "a.jsonl"}, {"STUDIO_EVENTS": "a.jsonl", "STUDIO_TRACE": "b.jsonl"}):
            with mock.patch.dict(os.environ), mock.patch.object(server.subprocess, "Popen", side_effect=OSError("not now")) as popen:
                del os.environ["STUDIO_EVENTS"]
                os.environ.update(named)
                self.assertEqual(self.decide("R-0001")[0], 500)
            env = popen.call_args.kwargs["env"]
            self.assertEqual({k: v for k, v in env.items() if k.startswith("STUDIO_")},
                             {"STUDIO_ROOT": str(self.root), **{k: str(Path(v).resolve()) for k, v in named.items()}})

    def test_the_tool_writes_to_the_same_two_logs_as_the_server(self):
        """One log is kept in git and the other is not. With STUDIO_EVENTS alone the tool would put everything into the first."""
        rid = self.new()
        self.fill(rid)
        with mock.patch.dict(os.environ):
            del os.environ["STUDIO_EVENTS"]  # as the server is started for real: nothing names the two files
            self.assertEqual([self.decide(rid)[0] for _ in range(2)], [200, 409])
            kept, trace = self.root / "log" / "events.jsonl", self.root / ".studio" / "trace.jsonl"
            self.assertEqual((server.studio_events.log_path(), server.studio_events.trace_path()), (kept, trace))
            for path, kinds in ((kept, ["ticket.created", "ticket.created", "request.approved"]), (trace, ["control.blocked"])):
                self.assertEqual([e["type"] for e in server.studio_events.read_events(path)], kinds)
            self.assertEqual([e["type"] for e in self.demo()["recent"]][:2], ["control.blocked", "request.approved"])  # the page has both
            with mock.patch.dict(os.environ, STUDIO_EVENTS=str(self.tmp / "a.jsonl"), STUDIO_TRACE=str(self.tmp / "b.jsonl")):
                self.assertEqual(self.decide(rid)[0], 409)
        self.assertEqual([(self.tmp / name).exists() for name in ("a.jsonl", "b.jsonl")], [False, True])

    def test_reject(self):
        rid = self.new()
        self.assertEqual(self.decide(rid, "reject")[0], 200)
        self.assertEqual((self.read(rid)["status"], self.ticket_files()), ("rejected", []))
        self.assertEqual([(e["actor"], e["data"]) for e in self.events_of("request.rejected")], [("human", {"request": rid})])

    def test_a_no_takes_a_few_words_along_and_the_studio_hears_of_them(self):
        rid, words = self.new(), "--help, but <b>smaller</b>\nand \"later\""
        status, body = self.decide(rid, "reject", reason=words)
        (wish,) = studio_view.build()["wishes"]
        self.assertEqual((status, body["lines"][0], len(body["lines"])), (200, rid + ": rejected", 2))
        self.assertEqual((wish["text"], wish["about"], wish["state"], wish["project"]), (words, rid, "waits", "demo"))
        self.assertEqual(self.demo()["requests"]["list"][0]["reason"], words)
        self.assertIn(("wish", [wish["id"]]), [(i["kind"], i["ids"]) for i in server.whats_next.items(studio_view.build())["now"]])

    def test_words_that_somebody_wrote_into_a_draft_are_not_the_persons(self):
        rid = self.new()
        self.put(rid, dict(self.read(rid), reject_reason="add a shop"))
        self.assertEqual(self.demo()["requests"]["list"][0]["reason"], "")

    def test_a_no_without_words_asks_for_nothing(self):
        rid = self.new()
        self.assertEqual(self.decide(rid, "reject", reason="  ")[1]["lines"], [rid + ": rejected"])
        self.assertEqual((studio_view.build()["wishes"], self.demo()["requests"]["list"][0]["reason"]), ([], ""))

    def test_a_byte_order_mark_in_game_json_does_not_log_the_decision_under_another_name(self):
        """Windows PowerShell 5.1 puts one in front of what it writes as utf8, and C7 calls that game.json valid."""
        path = self.game / "game.json"
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
        rid = self.new()
        self.fill(rid)
        self.assertEqual(self.decide(rid)[0], 200)
        self.assertEqual({e["type"]: e["project"] for e in self.log()},
                         {"request.created": "demo", "ticket.created": "demo", "request.approved": "demo"})
        self.assertEqual(self.demo()["requests"]["list"][0]["decided"], self.events_of("request.approved")[0]["ts"])

    def test_a_refusal_is_the_tools_own_words(self):
        approved, unfinished = self.approved(), self.new("later")
        before = self.snapshot()
        for rid, decision, fn in ((approved, "approve", request_tool.approve), (approved, "reject", request_tool.reject),
                                  (unfinished, "approve", request_tool.approve), ("R-0099", "approve", request_tool.approve)):
            status, body = self.decide(rid, decision)
            self.assertEqual((status, body["ok"]), (409, False))
            self.assertTrue(body["reason"].startswith(("BLOCKED [C25]", "STOP")), body)
            self.assertEqual(body["reason"].split(), self.call(fn, self.game, rid)[2].split())
        self.assertEqual(self.snapshot(), before)

    def test_two_clicks_at_once_make_one_set_of_tickets(self):
        rid = self.new()
        self.fill(rid)
        got = []
        clicks = [threading.Thread(target=lambda: got.append(self.decide(rid)[0])) for _ in range(2)]
        for click in clicks:
            click.start()
        for click in clicks:
            click.join()
        self.assertEqual((sorted(got), self.ticket_files()), ([200, 409], ["T-0001.md", "T-0002.md"]))

    def test_a_click_counts_only_for_the_request_as_it_was_shown(self):
        rid = self.new()
        self.fill(rid)
        shown = self.demo()["requests"]["list"][0]["seen"]
        self.fill(rid, goal="Something else, written after the page was read.")
        before = self.snapshot()
        for decision in ("approve", "reject"):
            status, body = self.decide(rid, decision, seen=shown)
            self.assertEqual((status, body["ok"]), (409, False))
            self.assertIn("it changed after it was read", body["reason"])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.decide(rid, seen=self.demo()["requests"]["list"][0]["seen"])[0], 200)

    def test_a_body_that_does_not_fit(self):
        good = {"project": "demo", "request": "R-0001", "decision": "approve"}
        for change, error in (({"project": "../x"}, "invalid project"), ({"project": 5}, "invalid project"),
                              ({"project": "studio"}, "invalid project"), ({"request": "R-1/.."}, "invalid request"),
                              ({"request": ["R-0001"]}, "invalid request"), ({"request": "--help"}, "invalid request"),
                              ({"decision": "kill"}, "invalid decision"), ({"decision": ["approve"]}, "invalid decision"),
                              ({"seen": ""}, "invalid seen"), ({"seen": "--help"}, "invalid seen"), ({"seen": 5}, "invalid seen"),
                              *(({"decision": "reject", "reason": r}, "invalid reason") for r in (None, 5, ["a"], "a\0b", "\ud83d", "x" * (studio_view.MAX_NOTE + 1))),
                              ({}, "invalid seen")):  # a click says what it was made on
            status, _, raw = self.ask("POST", "/api/request", dict(good, **change))
            self.assertEqual((status, json.loads(raw)), (400, {"error": error}), change)
        self.assertEqual(self.ask("POST", "/api/request", b"{")[0], 400)
        self.assertEqual(self.ask("POST", "/api/request", b"[]")[0], 400)
        self.assertEqual(self.log(), [])

    def test_a_game_that_is_not_listed(self):
        self.assertEqual(self.decide("R-0001", project="other"), (404, {"error": "no such game"}))

    def test_another_page_cannot_decide(self):
        rid = self.new()
        self.fill(rid)
        port = self.srv.server_address[1]
        for origin in ("http://evil.example", "http://localhost:3000", "http://127.0.0.1", "https://127.0.0.1:%d" % port, "null", ""):
            self.assertEqual(self.decide(rid, Origin=origin)[0], 403, origin)
        self.assertEqual(self.read(rid)["status"], "draft")
        self.assertEqual(self.decide(rid, Origin="http://127.0.0.1:%d" % port)[0], 200)  # the page itself

    def test_one_broken_game_does_not_stop_a_decision_in_another(self):
        deep = self.tmp / "deep"
        deep.mkdir()
        (deep / "game.json").write_text(DEEP, encoding="utf-8")
        self.list_games({"slug": "deep", "path": str(deep)}, {"slug": "demo", "path": str(self.game)})
        rid = self.new()
        self.fill(rid)
        self.assertEqual(self.decide(rid)[0], 200)

    def test_an_unforeseen_error_is_still_an_answer(self):
        with mock.patch.object(studio_view, "game_dir", side_effect=RuntimeError("boom \ud83d")):
            self.assertEqual(self.decide("R-0001"), (500, {"error": "the server had a problem: RuntimeError: boom \ud83d"}))

    def test_a_slow_tool_is_left_to_finish_and_the_next_click_waits_for_it(self):
        rid = self.new()
        self.fill(rid)
        with mock.patch.object(server, "TOOL_WAIT", 0.01):
            self.assertEqual(self.decide(rid)[0], 504)
            self.assertTrue(server._deciding.locked(), "the next decision was let in before the tool had finished")
        self.assertEqual(self.decide(rid)[0], 409)  # it waited, and the first one had been approved
        self.assertEqual(self.ticket_files(), ["T-0001.md", "T-0002.md"])

    def test_a_decision_that_never_ends_blocks_the_next_one_politely(self):
        with server._deciding, mock.patch.object(server, "TOOL_WAIT", 0.01):
            self.assertEqual(self.decide("R-0001")[0], 503)

    def test_a_tool_that_cannot_be_started_does_not_shut_out_the_next_decision(self):
        with mock.patch.object(server, "_deciding", threading.Lock()) as lock, \
                mock.patch.object(server.subprocess, "Popen", side_effect=OSError("no room")):
            self.assertEqual(self.decide("R-0001"), (500, {"error": "tools/request.py could not be started: no room"}))
            self.assertFalse(lock.locked())

    def test_the_tool_runs_apart_from_the_servers_window(self):
        with mock.patch.object(server.subprocess, "Popen", wraps=server.subprocess.Popen) as started:
            self.assertEqual(self.decide("R-0099")[0], 409)
        how = started.call_args.kwargs  # or Ctrl-C in that window would stop the tool half way
        if os.name == "nt":
            self.assertEqual(how["creationflags"], server.subprocess.CREATE_NO_WINDOW)
        else:
            self.assertTrue(how["start_new_session"])

    def test_a_tool_that_breaks_is_not_called_a_refusal(self):
        with mock.patch.object(server, "TOOLS", self.tmp):
            status, body = self.decide("R-0001")
        self.assertEqual(status, 500)
        self.assertIn("tools/request.py stopped with an error", body["error"])


class TestGateRoute(RouteBase):
    def test_the_log_keeps_whose_decision_it_was_and_the_note(self):
        for decision, word in (("approve", "approved"), ("reject", "rejected"), ("kill", "killed")):
            said = {"gate": "slice", "decision": decision, "note": "Too slow."}
            self.gate("slice")
            self.assertEqual(self.ask("POST", "/api/gate", dict(said, project="demo", seen=self.build()["waiting"][0]["seen"]))[0], 200)
            self.assertEqual({k: self.log()[-1][k] for k in ("type", "project", "actor", "ticket", "summary", "data")},
                             {"type": "gate.decided", "project": "demo", "actor": "human", "ticket": None,
                              "summary": "Human %s: slice gate (Too slow.)" % word, "data": said})

    def test_a_long_note_arrives_whole_and_is_handed_on_whole(self):
        """A decision cannot be taken back or added to. JSON writes one of these signs as twelve, the most there is."""
        note = "\U0001f438" * 5000
        self.gate("slice")
        click = {"project": "demo", "gate": "slice", "decision": "reject", "seen": self.build()["waiting"][0]["seen"]}
        status, _, raw = self.ask("POST", "/api/gate", dict(click, note=note + "!"))
        self.assertEqual((status, json.loads(raw), len(self.log())), (400, {"error": "invalid note"}, 1))
        self.assertEqual(self.ask("POST", "/api/gate", dict(click, note=note))[0], 200)
        self.assertEqual(self.log()[-1]["data"]["note"], note)
        self.assertEqual(json.loads(self.ask("GET", "/api/events")[2])["events"][0]["data"]["note"], note)
        got = json.loads(self.ask("GET", "/api/studio")[2])
        self.assertEqual([got["game"]["demo"]["gates"]["stages"]["slice"]["note"], got["recent"][0]["facts"]["note"]], [note] * 2)

    def test_the_page_lets_nobody_type_more_than_a_note_may_have(self):
        """What is typed beyond it would be refused with the click."""
        page, layout = (REPO.joinpath(*path).read_text(encoding="utf-8") for path in (("dashboard", "static", "index.html"), ("docs", "layout.md")))
        self.assertLessEqual(int(re.search(r"\bnote\.maxLength = (\d+);", page).group(1)), studio_view.MAX_NOTE)
        self.assertIn("with a note of at most {:,} characters".format(studio_view.MAX_NOTE), layout)

    def test_a_click_counts_only_for_the_gate_as_it_was_shown(self):
        def click(seen, decision="approve"):
            status, _, raw = self.ask("POST", "/api/gate", {"project": "demo", "gate": "concept", "decision": decision, "seen": seen})
            return status, json.loads(raw)
        self.gate("concept")
        brief = self.game / "docs" / "gates" / "concept-brief.md"
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text("It is ready.", encoding="utf-8")
        shown = self.build()["waiting"][0]["seen"]
        brief.write_text("It is not ready.", encoding="utf-8")
        before = self.log()
        for decision in ("approve", "reject", "kill"):
            self.assertEqual(click(shown, decision), (409, {"ok": False, "reason": server.GATE_CHANGED}))
        self.assertEqual(self.log(), before)
        shown = self.build()["waiting"][0]["seen"]
        got = []
        clicks = [threading.Thread(target=lambda d=d: got.append((click(shown, d)))) for d in ("approve", "reject")]
        for one in clicks:
            one.start()
        for one in clicks:
            one.join()
        # two at the same instant, from two windows, say: one counts, and the other hears that it does not
        self.assertEqual(sorted(status for status, _ in got), [200, 409])
        self.assertIn({"ok": False, "reason": server.GATE_GONE}, [body for _, body in got])
        self.assertEqual(len(self.events_of("gate.decided")), 1)

    def test_a_second_server_on_the_same_studio_waits_for_its_turn(self):
        """Two of them on two ports: "approve" on one and "stop the game" on the other at the same moment both counted."""
        self.gate("concept")
        shown, got = self.build()["waiting"][0]["seen"], []

        def click():
            got.append(self.ask("POST", "/api/gate", {"project": "demo", "gate": "concept", "decision": "approve", "seen": shown}))
        one = threading.Thread(target=click)
        with server._one_gate_at_a_time():  # as the other server has it while it decides
            one.start()
            one.join(0.4)
            self.assertEqual(got, [])
            self.gate("concept", "kill")
        one.join()
        self.assertEqual([(status, json.loads(raw)) for status, _, raw in got], [(409, {"ok": False, "reason": server.GATE_GONE})])
        self.assertEqual([e["data"]["decision"] for e in self.events_of("gate.decided")], ["kill"])
        self.assertEqual([p.name for p in self.events.parent.glob("*.lock")], [])
        with server._one_gate_at_a_time(), mock.patch.object(records, "LOCK_WAIT", 0.05):
            click()
        self.assertEqual(got[-1][0], 503)  # it waited for nothing, and says so

    def test_the_turn_at_a_gate_lies_where_git_passes_over_it(self):
        del os.environ["STUDIO_EVENTS"]
        with server._one_gate_at_a_time():
            self.assertEqual([str(p.relative_to(self.root)) for p in self.root.rglob("*.lock")], [os.path.join(".studio", "gates.lock")])

    def test_a_gate_that_a_clock_ahead_asked_for_is_decided_with_one_click(self):
        """The decision has a time after that of the question, whatever the clock says. By the clock's it would not count."""
        ahead = (datetime.now(timezone.utc) + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        with mock.patch.object(server.factory_common, "_now", return_value=ahead):
            self.gate("concept")
        body = {"project": "demo", "gate": "concept", "decision": "approve", "seen": self.build()["waiting"][0]["seen"]}
        self.assertEqual([self.ask("POST", "/api/gate", body)[0] for _ in range(2)], [200, 409])
        got = self.build()
        self.assertEqual((got["waiting"], got["games"][0]["stage_now"]), ([], "slice"))

    def test_a_gate_that_is_shown_by_something_else_is_refused(self):
        self.gate("concept")
        for more in [{"seen": seen} for seen in ("", "--help", 5, ["a"], "0" * 63, "G" * 64, None)] + [{}]:
            status, _, raw = self.ask("POST", "/api/gate", dict({"project": "demo", "gate": "concept", "decision": "approve"}, **more))
            self.assertEqual((status, json.loads(raw)), (400, {"error": "invalid seen"}), more)
        self.assertEqual(self.events_of("gate.decided"), [])

    def test_a_gate_that_nobody_asked_for_is_not_decided(self):
        status, _, raw = self.ask("POST", "/api/gate", {"project": "demo", "gate": "concept", "decision": "approve", "seen": "0" * 64})
        self.assertEqual((status, json.loads(raw), self.log()), (409, {"ok": False, "reason": server.GATE_GONE}, []))

    def test_half_a_character_in_a_note_is_refused_and_not_logged(self):
        status, _, raw = self.ask("POST", "/api/gate", {"project": "demo", "gate": "slice", "decision": "approve", "note": "\ud83d"})
        self.assertEqual((status, json.loads(raw)), (400, {"error": "invalid note"}))
        self.assertEqual(self.log(), [])

    def test_a_decision_that_is_none_of_the_words_is_refused_and_not_logged(self):
        for decision in ("maybe", None, ["approve"], {"approve": 1}):
            status, _, raw = self.ask("POST", "/api/gate", {"project": "demo", "gate": "slice", "decision": decision})
            self.assertEqual((status, json.loads(raw)), (400, {"error": "invalid decision"}), decision)
        self.assertEqual(self.log(), [])


class TestPort(RouteBase):
    def test_a_port_in_use_is_refused_in_plain_words(self):
        port = self.srv.server_address[1]
        with self.assertRaises(OSError):
            server.make_server("127.0.0.1", port)
        with self.assertRaises(SystemExit) as stop:
            server.main(["--port", str(port)])
        self.assertIn("Port %d cannot be used" % port, str(stop.exception))

    def test_a_port_that_there_is_not_is_refused_in_plain_words(self):
        for port in ("65536", "99999", "-5"):
            with self.assertRaises(SystemExit) as stop:
                server.main(["--port", port])
            self.assertRegex(str(stop.exception), r"^Port %s cannot be used: [^\n]+\.$" % port)

    def test_it_opens_its_port_without_asking_the_network_what_this_computer_is_called(self):
        """On a Mac the page was not there after half a minute, for the answer had not come."""
        with mock.patch.object(socket, "getfqdn", side_effect=AssertionError("it asked")):
            server.make_server("127.0.0.1", 0).server_close()

    def test_an_address_that_it_would_not_answer_is_refused_at_the_start(self):
        """It said "Dashboard on http://192.0.2.2:8788/", and nothing ever came from there: it answers this computer alone."""
        with mock.patch.object(server, "make_server", side_effect=OSError("in use")) as made:
            for host in ("192.0.2.2", "", "::1", "127.0.0.2", "my-pc"):
                with self.assertRaises(SystemExit) as stop:
                    server.main(["--host", host])
                self.assertIn("--host %s cannot be used" % host, str(stop.exception))
                self.assertIn("open http://127.0.0.1:8788/", str(stop.exception))
            self.assertEqual(made.call_count, 0)
            for host in ("127.0.0.1", "localhost", "0.0.0.0"):
                self.assertRaises(SystemExit, server.main, ["--host", host])
                self.assertEqual(made.call_args.args, (host, 8788))

    def test_a_server_for_every_address_still_names_one_that_can_be_opened(self):
        with mock.patch.object(server, "make_server") as made:  # Windows opens no 0.0.0.0, and the server does not answer to that name
            made.return_value.server_address = ("0.0.0.0", 8788)
            _, started, _ = self.call(server.main, ["--host", "0.0.0.0"])
            made.side_effect = OSError("in use")
            with self.assertRaises(SystemExit) as stop:
                server.main(["--host", "0.0.0.0"])
        self.assertEqual(made.call_args.args, ("0.0.0.0", 8788))  # only the words change
        for said in (started, str(stop.exception)):
            self.assertIn(" http://127.0.0.1:8788/", said)
        self.assertIn("Leave this window open while you use the page.", started)  # a command typed there gets no answer

    def test_a_click_is_the_persons_whoever_started_the_server(self):
        started = dict(STUDIO_ROLE="builder", STUDIO_PROJECT="other", STUDIO_TICKET="T-0009", CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="abc")
        with mock.patch.dict(os.environ, started), mock.patch.object(server, "make_server"):
            self.call(server.main, [])
            self.assertEqual([name for name in started if name in os.environ], [])
            self.assertIsNone(factory_common.not_the_person("The approval"))

    def test_wherever_it_is_started_it_logs_beside_its_games_and_answers_this_computer_only(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("STUDIO_")}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(Path, "cwd", return_value=self.tmp), \
                mock.patch.object(server, "make_server", side_effect=OSError) as made:
            self.assertRaises(SystemExit, server.main, [])
            self.assertEqual((server.studio_events.log_path(), server.studio_events.trace_path()),
                             (REPO / "log" / "events.jsonl", REPO / ".studio" / "trace.jsonl"))
        self.assertEqual(made.call_args.args, ("127.0.0.1", 8788))

    def test_it_starts_again_on_its_port_right_after_it_was_stopped(self):
        """The person presses Ctrl-C and starts it once more, with a page still open that asks every few seconds."""
        port = self.srv.server_address[1]
        self.assertEqual(self.ask("GET", "/")[0], 200)
        self.srv.shutdown()
        self.srv.server_close()
        self.srv = server.make_server("127.0.0.1", port)
        threading.Thread(target=self.srv.serve_forever, args=(0.01,), daemon=True).start()
        self.assertEqual(self.ask("GET", "/")[0], 200)

    @unittest.skipUnless(os.name == "nt", "only Windows lets two such servers share a port")
    def test_a_server_for_every_address_does_not_start_beside_this_one(self):
        other = server.Server(("0.0.0.0", self.srv.server_address[1]), server.Handler, bind_and_activate=False)
        self.addCleanup(other.server_close)
        self.assertRaises(OSError, other.server_bind)

    def test_another_computer_is_not_answered_whatever_its_host_line_says(self):
        self.assertEqual([self.srv.verify_request(None, (who, 50000)) for who in ("127.0.0.1", "192.168.1.9")], [True, False])


if __name__ == "__main__":
    unittest.main()
