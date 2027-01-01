"""Tests for dashboard/server.py (C16, C19, C27): what it answers, and every way in which the person tells the studio something.
Temp dirs only, no Godot and no browser: both are played by a few lines of Python."""
import contextlib
import http.client
import io
import json
import os
import re
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from unittest import mock
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "dashboard"))
sys.path.insert(0, str(ROOT / "tests"))
from test_m_dashboard import RouteBase  # noqa: E402
import factory_common  # noqa: E402
import godot_run  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import running  # noqa: E402
import studio_events as se  # noqa: E402
import server  # noqa: E402
import studio_view  # noqa: E402
import ticket  # noqa: E402
import whats_next  # noqa: E402
import wish  # noqa: E402

END = b"IEND\xaeB`\x82"  # with it a picture is whole


class ServerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.log = Path(cls.tmp.name) / "events.jsonl"
        cls.saved = {k: os.environ.pop(k) for k in ("STUDIO_EVENTS", "STUDIO_TRACE") if k in os.environ}
        os.environ["STUDIO_EVENTS"] = str(cls.log)  # alone, it is one file for everything
        cls.srv = server.make_server("127.0.0.1", 0)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        os.environ.pop("STUDIO_EVENTS", None)
        os.environ.update(cls.saved)
        cls.tmp.cleanup()

    def setUp(self):
        if self.log.exists():
            self.log.unlink()

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Origin": "http://127.0.0.1:%d" % self.port} if method == "POST" and "Host" not in (headers or {}) else {}
        h.update(headers or {})
        data = None
        if body is not None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
            h.setdefault("Content-Type", "application/json")
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        out = (r.status, dict(r.getheaders()), r.read())
        c.close()
        return out

    def raw_get(self, path):
        # send the path untouched (http.client does not normalise it)
        return self.req("GET", path)


class TestGet(ServerCase):
    def test_index(self):
        st, h, b = self.req("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("text/html", h["Content-Type"])
        self.assertIn(b"<title>Seedworks Grove</title>", b)
        self.assertEqual(self.req("GET", "/index.html")[0], 200)

    def test_state_empty_and_nocache(self):
        st, h, b = self.req("GET", "/api/state")
        self.assertEqual(st, 200)
        self.assertIn("no-cache", h["Cache-Control"])
        s = json.loads(b)
        self.assertEqual(s["projects"], {})

    def test_state_of_a_game_on_its_way(self):
        se.emit("project.created", "made", project="pong-zero")
        se.emit("gate.requested", "need", project="pong-zero", status="waiting", data={"gate": "concept"})
        se.emit("gate.decided", "yes", project="pong-zero", actor="human", data={"gate": "concept", "decision": "approve"})
        se.emit("check.run", "C9 fail", project="pong-zero", control="C9", status="fail")
        se.emit("check.run", "C9 pass", project="pong-zero", control="C9", status="pass")
        se.emit("control.blocked", "no", project="pong-zero", actor="builder", control="C2", status="blocked")
        se.emit("agent.started", "at work", project="pong-zero", actor="builder", data={"agent_id": "a1"})
        se.emit("gate.requested", "need", project="pong-zero", status="waiting", data={"gate": "slice"})
        s = json.loads(self.req("GET", "/api/state")[2])
        p = s["projects"]["pong-zero"]
        self.assertEqual(p["gates"]["concept"], "approved")
        self.assertEqual(p["gates"]["slice"], "waiting")
        self.assertEqual(p["checks"]["C9"]["status"], "pass")
        self.assertEqual(p["open_bugs"], 0)
        self.assertEqual(s["metrics"]["controls_blocked"], 1)
        self.assertEqual(s["metrics"]["checks_fail"], 1)
        self.assertEqual(len(s["waiting_on_human"]), 1)
        self.assertTrue(s["agents"])

    def test_events_limit(self):
        for i in range(5):
            se.emit("note", "n%d" % i)
        ev = json.loads(self.req("GET", "/api/events?limit=2")[2])["events"]
        self.assertEqual([e["summary"] for e in ev], ["n4", "n3"])
        self.assertEqual(self.req("GET", "/api/events?limit=abc")[0], 400)

    def test_traversal_rejected(self):
        for p in ("/../server.py", "/..%2fserver.py", "/%2e%2e/server.py",
                  "/static/../../server.py", "/..\\server.py", "/%00", "/../../PRINCIPLES.md"):
            st, _, b = self.raw_get(p)
            self.assertNotEqual(st, 200, p)
            self.assertNotIn(b"make_server", b)
        self.assertEqual(self.req("GET", "/nope.txt")[0], 404)

    def test_bad_host_rejected(self):
        st, _, _ = self.req("GET", "/api/state", headers={"Host": "evil.example.com"})
        self.assertEqual(st, 403)


class TestPost(ServerCase):
    GOOD = {"project": "pong-zero", "gate": "slice", "decision": "approve", "note": "ok"}

    def good(self, **more):
        """The gate is asked for, and the click brings back what it was shown with."""
        se.emit("gate.requested", "need", project="pong-zero", status="waiting", data={"gate": "slice"})
        shown = json.loads(self.req("GET", "/api/studio")[2])["waiting"]
        return dict(self.GOOD, seen=next(w["seen"] for w in shown if w["kind"] == "gate"), **more)

    def test_good_decision(self):
        st, _, b = self.req("POST", "/api/gate", self.good())
        self.assertEqual(st, 200)
        ev = se.read_events()[-1]
        self.assertEqual(ev["type"], "gate.decided")
        self.assertEqual(ev["actor"], "human")
        self.assertEqual(ev["project"], "pong-zero")
        self.assertEqual(ev["data"]["gate"], "slice")
        self.assertEqual(ev["data"]["decision"], "approve")
        s = json.loads(self.req("GET", "/api/state")[2])
        self.assertEqual(s["projects"]["pong-zero"]["gates"]["slice"], "approved")
        self.assertEqual(s["waiting_on_human"], [])

    def test_all_decisions(self):
        for d, want in (("reject", "rejected"), ("kill", "killed")):
            self.assertEqual(self.req("POST", "/api/gate", dict(self.good(), decision=d))[0], 200)
            s = se.state(se.read_events())
            self.assertEqual(s["projects"]["pong-zero"]["gates"]["slice"], want)

    def test_validation(self):
        bad = [dict(self.GOOD, decision="maybe"), dict(self.GOOD, gate="alpha"),
               dict(self.GOOD, project=""), dict(self.GOOD, project="../x"),
               dict(self.GOOD, project=5), dict(self.GOOD, note=5),
               {"gate": "slice", "decision": "approve"}, [1, 2],
               self.GOOD]  # it does not say what the person had read, and nobody asked for this gate
        for b in bad:
            self.assertEqual(self.req("POST", "/api/gate", b)[0], 400, b)
        self.assertEqual(self.req("POST", "/api/gate", b"{not json")[0], 400)
        self.assertEqual(self.req("POST", "/api/gate", b"")[0], 400)
        self.assertEqual(se.read_events(), [])

    def test_origin_rejected(self):
        good = self.good()
        st, _, _ = self.req("POST", "/api/gate", good, headers={"Origin": "http://evil.example.com"})
        self.assertEqual(st, 403)
        st, _, _ = self.req("POST", "/api/gate", good, headers={"Host": "evil.example.com"})
        self.assertEqual(st, 403)
        self.assertEqual(len(se.read_events()), 1)
        st, _, _ = self.req("POST", "/api/gate", good, headers={"Origin": "http://127.0.0.1:%d" % self.port})
        self.assertEqual(st, 200)
        self.assertEqual(len(se.read_events()), 2)

    def test_unknown_post_route(self):
        self.assertEqual(self.req("POST", "/api/other", self.GOOD)[0], 404)


class TestRefusedPostReadsTheBody(unittest.TestCase):
    """A POST that is refused before its body is used still reads it, then closes.

    Answering while the client is still sending makes Windows reset the connection, and the
    client then sees ConnectionAbortedError where the answer should be.
    """
    BODY = json.dumps(TestPost.GOOD).encode("utf-8")

    def post(self, path, length=None, body=None):
        body = self.BODY if body is None else body
        h = server.Handler.__new__(server.Handler)
        h.command, h.path, h.request_version, h.requestline = "POST", path, "HTTP/1.1", "POST %s HTTP/1.1" % path
        h.close_connection = False
        h.headers = {"Host": "127.0.0.1:8788", "Origin": "http://127.0.0.1:8788", "Content-Length": str(len(body)) if length is None else length}
        h.rfile, h.wfile = io.BytesIO(body), io.BytesIO()
        h.do_POST()
        status = int(h.wfile.getvalue().split(b" ", 2)[1])
        return status, h.rfile.tell(), h.close_connection

    def test_an_unknown_route_is_answered_after_the_body_is_read(self):
        self.assertEqual(self.post("/api/other"), (404, len(self.BODY), True))

    def test_a_body_much_too_large_is_not_read_and_the_connection_is_closed(self):
        big = b"x" * (2 * server.MAX_ANSWER + 1)
        self.assertEqual(self.post("/api/gate", body=big), (400, 0, True))
        self.assertEqual(self.post("/api/other", body=big), (404, 0, True))

    def test_one_that_is_a_little_too_large_is_read_first(self):
        """Windows cuts a connection in which something is left unread, and the page would say that the server is gone."""
        for route, most in (("/api/gate", server.MAX_BODY), ("/api/answer", server.MAX_ANSWER)):
            self.assertEqual(self.post(route, body=b"x" * (most + 1)), (400, most + 1, True))

    def test_a_content_length_that_is_no_number_closes_the_connection(self):
        self.assertEqual(self.post("/api/gate", length="many"), (400, 0, True))
        self.assertEqual(self.post("/api/gate", length="0", body=b""), (400, 0, True))

    def test_a_body_that_is_used_is_read_once(self):
        with tempfile.TemporaryDirectory() as d, \
                unittest.mock.patch.dict(os.environ, {"STUDIO_EVENTS": str(Path(d) / "events.jsonl")}):
            se.emit("gate.requested", "need", project="pong-zero", status="waiting", data={"gate": "slice"})
            seen = next(w["seen"] for w in server.studio_view.build()["waiting"] if w["kind"] == "gate")
            body = json.dumps(dict(TestPost.GOOD, seen=seen)).encode("utf-8")
            # fewer bytes than it said: whoever sent it was cut off, and nothing is decided by what came
            self.assertEqual(self.post("/api/gate", length=str(len(body) + 1), body=body), (400, len(body), True))
            self.assertEqual([e["type"] for e in se.read_events()], ["gate.requested"])
            self.assertEqual(self.post("/api/gate", body=body), (200, len(body), False))
            self.assertEqual(self.post("/api/gate", body=b"{not json")[:2], (400, 9))


class TestStartedByAnAgent(unittest.TestCase):
    def test_a_click_stays_the_persons_and_the_cloud_is_no_place_to_click(self):
        """Any agent may start the page for the person, not only Claude Code. In the cloud nobody but that computer gets to its address."""
        for cloud in ("true", ""):
            said = io.StringIO()
            with unittest.mock.patch.dict(os.environ, dict.fromkeys(factory_common.OTHER_AGENTS, "1"), CLAUDE_CODE_REMOTE=cloud), \
                    unittest.mock.patch.object(server, "make_server"), contextlib.redirect_stdout(said):
                self.assertIsNotNone(factory_common.not_the_person("The approval"))
                server.main([])
                self.assertIsNone(factory_common.not_the_person("The approval"))
            self.assertEqual("Only this computer in the cloud can open that address: show the person a picture" in said.getvalue(), bool(cloud))


class TellBase(RouteBase):
    NOTHING = "0" * 64

    def tell(self, route, body, **headers):
        status, _, raw = self.ask("POST", "/api/" + route, body, headers)
        return status, json.loads(raw)

    def studio(self):
        return json.loads(self.ask("GET", "/api/studio")[2])

    def until(self, true, what):
        ends = time.monotonic() + 10
        while not true():
            self.assertLess(time.monotonic(), ends, what)
            time.sleep(0.01)

    def tools(self, **scripts):
        """Other tools in the place of the studio's: a name, and what the program does."""
        folder = self.tmp / "tools"
        folder.mkdir(exist_ok=True)
        for name, text in scripts.items():
            (folder / (name + ".py")).write_text("import sys, time, pathlib\nhere = pathlib.Path(__file__).parent\n" + text, encoding="utf-8")
        patched = mock.patch.object(server, "TOOLS", folder)
        patched.start()
        self.addCleanup(patched.stop)
        return folder


class TestEveryRoute(TellBase):
    GOOD = {"answer": {"question": "Q-000000", "answers": {}, "seen": TellBase.NOTHING}, "wish": {"project": "demo", "text": "Faster frogs"},
            "experiment": {"project": "demo", "experiment": "E-0001", "decision": "decide", "choice": "a", "reason": "r",
                           "seen": TellBase.NOTHING},
            "run": {"do": "pause"}, "play": {"project": "demo", "variant": ""}, "pulse": {"project": "demo", "for": "laptop"}, "story": {"project": "demo", "sign": "0" * 64, "do": "out", "moment": "the-storm"}}

    def test_no_other_page_and_no_other_name_of_this_computer_gets_in(self):
        with mock.patch.object(server, "_start", side_effect=AssertionError("a tool was started")):
            for route, body in self.GOOD.items():
                for headers in ({"Origin": "http://evil.example"}, {"Origin": "http://localhost:3000"}, {"Origin": "null"}, {"Host": "evil.example"},
                                {"Sec-Fetch-Site": "cross-site"}):
                    self.assertEqual(self.tell(route, body, **headers)[0], 403, (route, headers))
                most = server.MAX_ANSWER if route == "answer" else server.MAX_BODY
                for raw in (b"{", b"[]", b"", b" " * (most + 1)):
                    self.assertEqual(self.tell(route, raw)[0], 400, route)
        self.assertEqual((self.log(), running.paused()), ([], ""))

    def test_what_comes_from_no_page_is_no_click(self):
        """curl, or a script that a conversation wrote for itself in a hurry."""
        with mock.patch.object(server, "_start", side_effect=AssertionError("a tool was started")):
            for route, body in dict(self.GOOD, gate={}, request={}).items():
                self.assertEqual(self.tell(route, body, Origin=None), (403, {
                    "error": "only the person decides, with a click on the page, and this came from no page"}), route)
        self.assertEqual((self.log(), running.paused()), ([], ""))

    def test_a_body_that_does_not_fit_is_named_and_does_nothing(self):
        wrong = {"answer": {"question": (None, 5, "Q-1", "--help"), "answers": (None, [], "yes"), "seen": (None, "", "--help", 5)},
                 "wish": {"project": (5, None, "../x", ["demo"]), "text": (None, 5, ["a"]), "kind": (5, None, {}),
                          "title": (5, None), "about": (5, None)},
                 "experiment": {"project": (None, 5, "../x", "studio", "--help"), "experiment": (None, 5, "E-1", "--help", "E-0001/.."),
                                "decision": (None, "apply", "run", ["decide"]), "choice": (None, 5, "ab", "", "--help", ["a"]),
                                "reason": (None, 5, "", "  ", "a\0b", "\ud83d", "x" * (studio_view.MAX_NOTE + 1)), "seen": (None, "", "--help", 5)},
                 "run": {"do": (None, "begin", "end", ["pause"])},
                 "story": {"project": (None, 5, "../x", "studio"), "sign": (None, 5, "", ["x"]), "do": (None, 5), "moment": (None, 5, "a\0b"), "name": (5, "\ud83d"), "text": (5,), "says": (["a"],)},
                 "pulse": {"project": (None, 5, "../x", "studio"), "for": (None, 5, "phone", ["laptop"])},
                 "play": {"project": (None, 5, "../x", "studio"),
                          "variant": (None, 5, "a", "E-0001", "E-0001/a b", "--help", "E-0001/..", ["E-0001/a"]),
                          "sketch": (None, 1, "yes", [])}}
        with mock.patch.object(server, "_start", side_effect=AssertionError("a tool was started")):
            for route, fields in wrong.items():
                for name, values in fields.items():
                    for value in values:
                        got = self.tell(route, dict(self.GOOD[route], **{name: value}))
                        self.assertEqual(got, (400, {"error": "invalid " + name}), (route, value))
            self.assertEqual(self.tell("play", {"project": "demo", "sketch": True, "variant": "E-0001/a"}), (400, {"error": "invalid sketch"}))
            for route in ("wish", "experiment", "play", "story", "pulse"):
                self.assertEqual(self.tell(route, dict(self.GOOD[route], project="other")), (404, {"error": "no such game"}))
        self.assertEqual((self.log(), running.paused()), ([], ""))


class TestAnswerAndWish(TellBase):
    def asked(self):
        qid = question.ask("demo", {"title": "Shall it be built?", "then": "Build it.", "fields": [
            {"id": "ok", "label": "Is it right?", "choices": [{"id": "yes", "label": "Yes"}, {"id": "no", "label": "No"}], "words": "may"}]})
        return qid, question.everything()[qid]["seen"]

    def test_an_answer_is_the_persons_and_counts_once(self):
        qid, seen = self.asked()
        body = {"question": qid, "answers": {"ok": {"choice": "yes", "words": "<b>Go</b>"}}, "seen": seen}
        self.assertEqual(self.tell("answer", body), (200, {"ok": True}))
        self.assertEqual(question.everything()[qid]["answers"], body["answers"])
        self.assertEqual(self.log()[-1]["actor"], "human")
        status, got = self.tell("answer", body)
        self.assertEqual((status, got["ok"], "is answered already" in got["reason"]), (409, False, True))
        self.assertEqual(len(self.events_of("question.answered")), 1)

    def test_one_click_is_the_answer_to_the_first_form_and_the_first_decision(self):
        (self.game / "docs").mkdir(exist_ok=True)
        (self.game / "docs" / "concept.md").write_text("# It\n\n## Hook\nA frog.\n\n## Core loop\nHop.\n", encoding="utf-8")
        qid = question.ask("demo", {"title": "What is it?", "then": "Go on.", "fields": [{"id": "begin", "label": "Shall it begin?", "gate": "concept", "choices": [
            {"id": "yes", "label": "Yes", "decides": "approve"}, {"id": "no", "label": "Not yet"}]}]}, self.game)
        asked = next(q for q in self.studio()["questions"] if q["id"] == qid)
        self.assertEqual(([c["decides"] for c in asked["fields"][0]["choices"]], asked["fields"][0]["help"]), (["approve", ""], question.DECIDES % "Yes"))
        body = {"question": qid, "answers": {"begin": {"choice": "yes", "words": ""}}, "seen": asked["seen"]}
        self.assertEqual(self.tell("answer", body, Origin=None)[0], 403)
        self.assertEqual(self.tell("answer", dict(body, seen=self.NOTHING))[0], 409)
        self.assertEqual(self.events_of("gate.decided"), [])
        self.assertEqual(self.tell("answer", body), (200, {"ok": True}))
        self.assertEqual(self.tell("answer", body)[0], 409)
        self.assertEqual([(e["type"], e["actor"]) for e in self.log()[-2:]], [("gate.decided", "human"), ("question.answered", "human")])
        self.assertEqual(self.studio()["game"]["demo"]["stage_now"], "slice")

    def test_a_click_that_did_all_there_was_to_do_brings_back_what_became_of_it(self):
        tid = ticket.new_ticket(self.game, "Play it", kind="playtest", acceptance=["- it is clear"], out_of_scope=["- the rest"])
        qid = question.ask("demo", {"title": "Is it clear?", "then": "Nothing.", "fields": [{"id": "ok", "label": "Is it clear?", "choices": [
            {"id": "yes", "label": "Yes", "decides": ["done " + tid], "outcome": "It is done."}, {"id": "no", "label": "Not yet"}]}]}, self.game)
        seen = next(q["seen"] for q in self.studio()["questions"] if q["id"] == qid)
        body = {"question": qid, "answers": {"ok": {"choice": "yes", "words": ""}}, "seen": seen}
        self.assertEqual(self.tell("answer", body, Origin=None)[0], 403)
        self.assertEqual(self.events_of("ticket.moved"), [])
        self.assertEqual(self.tell("answer", body), (200, {"ok": True, "outcome": "It is done."}))
        self.assertEqual([e["actor"] for e in self.events_of("ticket.moved")], ["human"])

    def test_an_answer_counts_only_for_the_question_as_it_was_read(self):
        qid, seen = self.asked()
        for body, why in (({"seen": self.NOTHING, "answers": {"ok": {"choice": "yes"}}}, "says something else by now"),
                          ({"seen": seen, "answers": {}}, "Is it right?: choose one"),
                          ({"seen": seen, "answers": {"ok": {"choice": "maybe"}}}, "does not fit this question"),
                          ({"seen": seen, "answers": {"ok": ["yes"]}}, "does not fit this question")):
            status, got = self.tell("answer", dict(body, question=qid))
            self.assertEqual((status, got["ok"]), (409, False))
            self.assertIn(why, got["reason"])
        self.assertEqual(question.everything()[qid]["state"], question.OPEN)
        self.assertEqual(self.tell("answer", {"question": "Q-000000", "answers": {}, "seen": seen})[0], 409)

    def test_the_longest_answer_there_can_be_is_taken(self):
        with mock.patch.object(question, "MOST_QUESTIONS", question.MOST_FIELDS):  # one from before there was a limit
            qid = question.ask("demo", {"title": "Tell me everything", "then": "Read it.", "fields": [
                {"id": "f%d" % i, "label": "Part %d" % i} for i in range(question.MOST_FIELDS)]})
        answers = {"f%d" % i: {"choice": "", "words": "\U0001f438" * question.MOST["words"]} for i in range(question.MOST_FIELDS)}
        self.assertEqual(self.tell("answer", {"question": qid, "answers": answers, "seen": question.everything()[qid]["seen"]}), (200, {"ok": True}))
        self.assertEqual(question.everything()[qid]["answers"], answers)

    def test_an_answer_waits_for_its_turn_and_says_so_when_it_does_not_come(self):
        qid, seen = self.asked()
        with question._turn(), mock.patch.object(records, "LOCK_WAIT", 0.05):
            status, got = self.tell("answer", {"question": qid, "answers": {"ok": {"choice": "yes"}}, "seen": seen})
        self.assertEqual((status, got["ok"], "Do the same once more" in got["reason"]), (409, False, True))

    def test_a_wish_is_written_down_in_the_persons_own_words(self):
        for project, more, whose in (("", {}, "studio"), ("studio", {"kind": "new-game", "title": "Frog"}, "studio"),
                                     ("demo", {"kind": "played", "about": "E-0001/a"}, "demo")):
            status, got = self.tell("wish", dict(more, project=project, text="Mehr Frösche!\n<b>"))
            self.assertEqual((status, got["ok"]), (200, True))
            one = wish.everything()[got["wish"]]
            self.assertEqual((one["project"], one["text"]), (whose, "Mehr Frösche!\n<b>"))
            self.assertEqual({k: one[k] for k in more}, more)
            self.assertEqual(self.log()[-1]["actor"], "human")
        for wrong in ({"text": " "}, {"text": "x" * 5001}, {"kind": "order"}, {"about": "../x"}, {"title": "a\nb"}, {"text": "\ud83d"}):
            status, got = self.tell("wish", dict({"project": "", "text": "x"}, **wrong))
            self.assertEqual((status, got["ok"]), (409, False), wrong)
        self.assertEqual(len(self.log()), 3)


class TestHoldTheStudio(TellBase):
    def test_the_person_holds_the_studio_and_lets_it_go_on(self):
        status, got = self.tell("run", {"do": "pause"})
        self.assertEqual((status, got), (200, {"ok": True, "paused": running.paused()}))
        self.assertTrue(got["paused"])
        self.assertEqual((self.tell("run", {"do": "go-on"}), running.paused()), ((200, {"ok": True, "paused": ""}), ""))


class TestExperimentRoute(TellBase):
    def click(self, decision, eid="E-0001", seen=None, **more):
        if seen is None:
            seen = records.fingerprint(json.loads((self.game / "experiments" / (eid + ".json")).read_text(encoding="utf-8")))
        return self.tell("experiment", dict(more, project="demo", experiment=eid, decision=decision, seen=seen))

    def status(self):
        return json.loads((self.game / "experiments" / "E-0001.json").read_text(encoding="utf-8"))["status"]

    def test_the_person_picks_and_gives_up_and_the_log_has_it_as_theirs(self):
        self.experiment("E-0001", "ran", shortlist=["a"])
        self.assertEqual(self.click("decide", choice="none", reason="--as qa; $(rm) \"as it was\"")[0], 200)
        self.assertEqual(self.status(), "decided")
        event = self.events_of("experiment.decided")[-1]
        self.assertEqual((event["actor"], event["data"]["choice"], event["data"]["reason"]), ("human", "none", "--as qa; $(rm) \"as it was\""))
        self.assertEqual(self.click("abandon", reason="No longer needed")[0], 200)
        self.assertEqual((self.status(), self.events_of("experiment.abandoned")[-1]["actor"]), ("abandoned", "human"))
        status, got = self.click("abandon", reason="Once more")
        self.assertEqual((status, got["ok"]), (409, False))
        self.assertIn("already abandoned", got["reason"])

    def test_a_click_counts_only_for_the_experiment_as_it_was_shown(self):
        self.experiment("E-0001", "draft")
        for decision, more in (("approve", {}), ("decide", {"choice": "none", "reason": "r"}), ("abandon", {"reason": "r"})):
            status, got = self.click(decision, seen=self.NOTHING, **more)
            self.assertEqual((status, got["ok"]), (409, False))
            self.assertIn("it says something else since it was read", got["reason"])
        self.assertEqual(self.status(), "draft")

    def test_each_decision_hands_the_tool_what_it_needs_and_nothing_else(self):
        self.tools(experiment="print('|'.join(sys.argv[1:]))")
        for decision, given in (("approve", ""), ("decide", "a|--reason=why|"), ("abandon", "--reason=why|")):
            self.assertEqual(self.click(decision, seen=self.NOTHING, choice="a", reason="why" if given else ""), (200, {
                "ok": True, "lines": ["%s|--project-dir|%s|E-0001|%s--expect|%s" % (decision, self.game, given, self.NOTHING)]}))

    def test_a_version_that_the_game_refuses_is_a_no_and_no_breakdown(self):
        self.tools(experiment="sys.exit('PROBLEM E-0001: variant b: too fast')")
        self.assertEqual(self.click("approve", seen=self.NOTHING), (409, {"ok": False, "reason": (
            "Nothing was decided. The game does not take what this experiment wants to try: variant b: too fast")}))

    def test_a_pick_that_does_not_fit_the_game_any_more_is_refused_with_a_way_out(self):
        """The tool tells the person to abandon it, and the card of a pick has no button for that."""
        self.tools(experiment="sys.exit('BLOCKED [C27] E-0001 cannot be decided: the game\\'s values changed after it was opened: speed is 3 now. %s')"
                   % server.experiment._ABANDON)
        status, got = self.click("decide", seen=self.NOTHING, choice="a", reason="It is calm")
        self.assertEqual((status, got["reason"]), (409, server.OLD_NUMBERS))
        self.assertIn("Keep it as it is", got["reason"])

    def test_a_tool_that_takes_long_is_never_stopped_and_the_same_click_once_more_brings_what_it_said(self):
        folder = self.tools(experiment="""
with open(here / "starts", "a") as f: f.write("x")
while not (here / "go").exists(): time.sleep(0.01)
sys.exit("STOP the game does not build")""")
        with mock.patch.object(server, "TOOL_WAIT", 0.05):
            for _ in range(2):  # the second one finds the first at work, and starts nothing
                status, got = self.click("approve", seen=self.NOTHING)
                self.assertEqual((status, got["ok"], got["reason"]), (504, False, server.STILL_ASKED))
            self.assertEqual(self.click("abandon", seen=self.NOTHING, reason="r")[0], 503)
        (folder / "go").touch()
        self.assertEqual(self.click("approve", seen=self.NOTHING), (409, {"ok": False, "reason": "STOP the game does not build" + server.LATE}))
        self.assertEqual((folder / "starts").read_text(), "x")
        self.assertEqual(self.click("approve", seen=self.NOTHING)[1]["reason"], "STOP the game does not build")  # after that the tool is asked again
        self.assertEqual((folder / "starts").read_text(), "xx")


    def test_the_wait_for_ones_turn_and_for_the_tool_is_one_wait(self):
        """The page gives up after 75 seconds, and says then that nobody answered."""
        folder = self.tools(experiment="while not (here / 'go').exists(): time.sleep(0.01)")
        lock = server._deciding
        after = mock.Mock(wraps=lock)
        after.acquire.side_effect = lambda timeout: (time.sleep(0.4), lock.acquire())[1]  # so long another decision was at work
        with mock.patch.object(server, "TOOL_WAIT", 0.5), mock.patch.object(server, "_deciding", after), mock.patch.object(
                server.subprocess.Popen, "communicate", autospec=True, side_effect=server.subprocess.Popen.communicate) as waited:
            self.assertEqual(self.click("approve", seen=self.NOTHING)[0], 504)
        (folder / "go").touch()
        self.until(lambda: not server._deciding.locked(), "the tool's end")
        self.assertLess(waited.call_args_list[0].kwargs["timeout"], 0.2)


class TestTheGamesWindow(TellBase):
    GAME = """
(here / "given").write_text("|".join(sys.argv[1:]))
def until(name):
    while not (here / name).exists(): time.sleep(0.01)
print("Preparing the game.", flush=True)
until("ready")
print("Opening the window. Close it when you are done.", flush=True)
until("close")
print("PROBLEM: the game printed errors: <b>", file=sys.stderr)
sys.exit(1)"""

    def setUp(self):
        super().setUp()
        for patched in (mock.patch.object(server, "_window", None), mock.patch.object(server, "_program", None), mock.patch.object(server, "screen", return_value=True)):
            patched.start()
            self.addCleanup(patched.stop)

    def play(self, variant=""):
        return self.tell("play", {"project": "demo", "variant": variant})

    def stands(self, state):
        self.until(lambda: self.studio()["playing"]["state"] == state, state)
        return self.studio()["playing"]

    def bundle(self, name):
        (self.game / "bugs" / name).mkdir(parents=True)
        (self.game / "bugs" / name / "meta.json").write_text("{}")

    def test_the_page_follows_the_window_from_the_click_to_the_end(self):
        folder = self.tools(godot_run=self.GAME)
        try:
            self.follow(folder)
        finally:
            for name in ("ready", "close"):  # the program ends, whatever came of it
                (folder / name).touch()
            self.stands("closed")

    def follow(self, folder):
        self.bundle("old")
        self.assertIsNone(self.studio()["playing"])
        self.assertEqual(self.play(), (200, {"ok": True}))
        now = self.stands("starting")
        self.assertEqual({k: now[k] for k in ("project", "variant", "until", "said", "bundles")},
                         {"project": "demo", "variant": "", "until": "", "said": [], "bundles": 0})
        self.assertEqual(self.play(), (409, {"ok": False, "reason": server.ONE_WINDOW}))
        (folder / "ready").touch()
        self.stands("open")
        self.assertEqual(self.play(), (409, {"ok": False, "reason": server.ONE_WINDOW}))
        self.bundle("new")
        self.assertEqual(self.studio()["playing"]["bundles"], 1)
        (folder / "close").touch()
        now = self.stands("closed")
        self.assertEqual((now["said"], now["bundles"], now["since"] <= now["until"]), (["PROBLEM: the game printed errors: <b>"], 1, True))
        self.assertEqual((folder / "given").read_text(), "play|%s" % self.game)
        self.assertEqual(self.play()[0], 200)  # the next one may open now

    def test_a_new_server_goes_on_with_the_window_that_is_open(self):
        folder = self.tools(godot_run=self.GAME)
        try:
            self.bundle("old")
            self.assertEqual(self.play()[0], 200)
            (folder / "ready").touch()
            since = self.stands("open")["since"]
            server._window = None
            server._take_up()
            self.assertEqual((self.stands("open")["since"], self.play()), (since, (409, {"ok": False, "reason": server.ONE_WINDOW})))
            self.bundle("new")
        finally:
            for name in ("ready", "close"):
                (folder / name).touch()
        now = self.stands("closed")
        self.assertEqual((now["project"], now["bundles"], now["said"]), ("demo", 1, ["PROBLEM: the game printed errors: <b>"]))

    def test_a_window_that_was_closed_while_no_server_ran_is_asked_about_and_an_old_one_is_not(self):
        self.tools(godot_run="print('Opening the window.')")
        self.assertEqual(self.play()[0], 200)
        said = server._window["said"]
        self.stands("closed")
        ended = time.time() - 3600
        os.utime(said, (ended, ended))
        server._take_up()
        now = self.studio()["playing"]
        self.assertEqual(now["state"], "closed")
        self.assertAlmostEqual(server.running.age(now["until"]), 3600, delta=60)
        os.utime(said, (1, 1))
        server._take_up()
        self.assertIsNone(self.studio()["playing"])
        for text in ("", "[]", '{"said": "x"}', '{"project": {}, "variant": "", "since": "", "said": "%s", "game": "", "before": []}' % said.name):
            (server.running.home() / "play.json").write_text(text)
            server._take_up()
            self.assertIsNone(self.studio()["playing"], text)

    def test_the_first_sketch_is_played_from_its_copy_and_the_page_knows_which_window_it_was(self):
        with mock.patch.object(server.sketch, "of", return_value=None), mock.patch.object(server, "_start", side_effect=AssertionError):
            self.assertEqual(self.tell("play", {"project": "demo", "sketch": True}), (409, {"ok": False, "reason": server.NO_SKETCH}))
        folder, copy = self.tools(godot_run="(here / 'given').write_text('|'.join(sys.argv[1:]))\nprint('Opening the window.')"), self.tmp / "copy"
        with mock.patch.object(server.sketch, "of", return_value={"ticket": "T-0001", "copy": copy, "done": ""}) as asked:
            self.assertEqual(self.tell("play", {"project": "demo", "sketch": True}), (200, {"ok": True}))
        asked.assert_called_with(self.game)
        now = self.stands("closed")
        self.assertEqual((now["project"], now["variant"], now["sketch"]), ("demo", "", True))
        self.assertEqual((folder / "given").read_text(), "play|%s" % copy)
        self.assertEqual(self.play()[0], 200)
        self.assertIs(self.stands("closed")["sketch"], False)

    def test_the_tool_still_says_the_words_that_tell_an_open_window(self):
        tool = Path(godot_run.__file__).read_text(encoding="utf-8")
        self.assertIn('report("%s' % server.OPENED, tool)
        self.assertIn('report(f"The game was open for {seconds:.{0 if seconds >= 10 else 1}f} seconds.")', tool)

    def test_a_game_that_does_not_start_says_why(self):
        for script, said in (("sys.exit('PROBLEM: there is no Godot')", "PROBLEM: there is no Godot"),
                             ("print('Opening the window.\\nThe game was open for 0.2 seconds.')\nsys.exit('PROBLEM: the game crashed')",
                              "PROBLEM: the game crashed"),  # nobody is asked how it was
                             ("raise ValueError('boom')", "PROBLEM: the game could not be started: ValueError: boom")):
            self.tools(godot_run=script)
            self.assertEqual(self.play()[0], 200)
            self.assertEqual(self.stands("failed")["said"], [said])

    def test_a_version_is_played_with_its_own_values(self):
        asked = ["play-file", "--project-dir", str(self.game), "E-0001", "a"]
        folder = self.tools(godot_run="(here / 'given').write_text('|'.join(sys.argv[1:]))\n"
                                      "print('Opening the window.\\ntuning: E-0001/a {}')",
                            experiment="print(here / 'E-0001-a.json')\nassert sys.argv[1:] == %r" % asked)
        self.assertEqual(self.play("E-0001/a")[0], 200)
        self.assertEqual(self.stands("closed")["variant"], "E-0001/a")
        self.assertEqual((folder / "given").read_text(), "play|%s|--tuning|%s|--variant|E-0001/a" % (self.game, folder / "E-0001-a.json"))

    def test_nobody_is_asked_how_values_were_that_the_game_did_not_play(self):
        """Its window is dark then, with the reason in it, for as long as the person leaves it open."""
        own = "this game's tuning file cannot be used (not playing): bad JSON"  # the tool finds nothing wrong with that one
        never = "PROBLEM: the game never said that it plays E-0001/a"
        for variant, line, said in (("", "tuning: " + own, ["PROBLEM: " + own]),
                                    ("E-0001/a", "tuning: NOT E-0001/a (not playing): bad JSON",
                                     ["PROBLEM: NOT E-0001/a (not playing): bad JSON", never]),
                                    ("E-0001/a", "tuning:  (defaults)", [never])):
            self.tools(experiment="print('E-0001-a.json')", godot_run="print(%r)%s" % (
                "Opening the window.\n%s\nThe game was open for 12 seconds.\n%s" % (line, line), "\nsys.exit(%r)" % never if variant else ""))
            self.assertEqual(self.play(variant)[0], 200)
            self.assertEqual(self.stands("failed")["said"], said)

    def test_a_version_that_nobody_may_play_yet_opens_no_window(self):
        self.experiment("E-0001", "ran")
        status, got = self.play("E-0001/a")
        self.assertEqual((status, got["ok"], self.studio()["playing"]), (409, False, None))
        self.assertIn("not on the shortlist", got["reason"])

    def test_the_window_stays_when_the_server_ends(self):
        with mock.patch.object(server.subprocess, "Popen", side_effect=OSError("no room")) as started:
            self.assertEqual(self.play()[0], 500)
        how = started.call_args.kwargs
        self.assertTrue(how["creationflags"] if os.name == "nt" else how["start_new_session"])
        self.assertIsNone(self.studio()["playing"])

    def test_without_a_screen_nothing_is_opened(self):
        with mock.patch.object(server, "screen", return_value=False), mock.patch.object(server, "_start", side_effect=AssertionError):
            self.assertEqual(self.play(), (409, {"ok": False, "reason": server.NO_SCREEN}))
            self.assertIs(self.studio()["screen"], False)
        self.assertIs(self.studio()["screen"], True)


class TestItOutlivesTheServer(unittest.TestCase):
    """The page's server is a command that Claude Code has started in the background, and with the conversation Claude Code ends it
    together with everything below it."""
    # in the place of the tool: it makes a copy, opens a "window" that lives until the file `close` is there, and clears the copy away
    TOOL = """import pathlib, subprocess, sys
here = pathlib.Path(__file__).parent
(here / "copy").mkdir()
subprocess.run([sys.executable, "-c", "import pathlib, sys, time\\nhere, ends = pathlib.Path(sys.argv[1]), time.time() + 60\\n"
                "while not (here / 'close').exists() and time.time() < ends:\\n    (here / 'alive').write_text(str(time.time())); time.sleep(0.02)", str(here)])
(here / "copy").rmdir()
"""
    # the server, at the click on "Play the game"
    SERVER = """import pathlib, sys, time
sys.path.insert(0, sys.argv[1])
import server
here = pathlib.Path(sys.argv[2])
server.TOOLS, server.screen = here, lambda: True
sys.stdin.readline()
print(server.play("demo", here, ""), flush=True)
time.sleep(60)
"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.here = Path(tmp.name)
        self.addCleanup(self.close)
        (self.here / "godot_run.py").write_text(self.TOOL, encoding="utf-8")
        self.server = subprocess.Popen([sys.executable, "-c", self.SERVER, str(ROOT / "dashboard"), str(self.here)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       text=True, env=dict(os.environ, STUDIO_ROOT=str(self.here)), start_new_session=os.name != "nt")
        self.addCleanup(self.server.communicate)
        self.addCleanup(self.server.kill)

    def until(self, true, what):
        ends = time.monotonic() + 30
        while not true():
            self.assertLess(time.monotonic(), ends, what)
            time.sleep(0.02)

    def close(self):
        (self.here / "close").touch()
        self.until(lambda: not (self.here / "copy").exists() or not self.lives(), "nothing is left running")

    def lives(self):
        """Does the window still write? Read twice, for on Windows a file can be locked, or empty, for a moment."""
        def last():
            try:
                return (self.here / "alive").read_text()
            except OSError:
                return ""
        before, ends = last(), time.monotonic() + 1
        while time.monotonic() < ends:
            if last() not in ("", before):
                return True
            time.sleep(0.05)
        return False

    def press(self):
        self.server.stdin.write("\n")
        self.server.stdin.flush()
        self.assertEqual(self.server.stdout.readline().strip(), "(200, {'ok': True})")
        self.until(self.lives, "the window opens")

    def end_with_all_below(self):
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(self.server.pid), "/T", "/F"], capture_output=True, check=True)
        else:
            parents = [line.split() for line in subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True, check=True).stdout.splitlines()]
            below = [str(self.server.pid)]
            for one in below:
                below += [pid for pid, parent in parents if parent == one]
            os.killpg(self.server.pid, signal.SIGKILL)
            for pid in below[1:]:
                with contextlib.suppress(ProcessLookupError):
                    os.kill(int(pid), signal.SIGKILL)
        self.server.wait(30)

    def stays_and_is_tidied_up(self):
        self.assertTrue(self.lives(), "the window closed with the server")
        (self.here / "close").touch()
        self.until(lambda: not (self.here / "copy").exists(), "the copy of the game is cleared away")
        self.assertFalse(self.lives())

    def test_the_window_stays_when_the_server_is_ended_with_everything_below_it(self):
        self.press()
        self.end_with_all_below()
        self.stays_and_is_tidied_up()

    def job(self, limits):
        """Put the server into a job of Windows. Returns what closes it."""
        import ctypes
        windows = ctypes.WinDLL("kernel32", use_last_error=True)
        windows.CreateJobObjectW.restype = ctypes.c_void_p
        job, rules = ctypes.c_void_p(windows.CreateJobObjectW(None, None)), struct.pack("<qqI", 0, 0, limits).ljust(144, b"\0")
        self.assertTrue(windows.SetInformationJobObject(job, 9, rules, len(rules)), ctypes.get_last_error())  # 9: JobObjectExtendedLimitInformation
        self.assertTrue(windows.AssignProcessToJobObject(job, ctypes.c_void_p(int(self.server._handle))), ctypes.get_last_error())
        return lambda: windows.CloseHandle(job)

    KILL_ON_CLOSE, BREAKAWAY_OK = 0x2000, 0x800

    @unittest.skipUnless(os.name == "nt", "only Windows has jobs")
    def test_the_window_stays_when_the_job_of_the_server_is_closed(self):
        close = self.job(self.KILL_ON_CLOSE | self.BREAKAWAY_OK)
        self.press()
        close()
        self.server.wait(30)
        self.stays_and_is_tidied_up()

    @unittest.skipUnless(os.name == "nt", "only Windows has jobs")
    def test_the_window_opens_also_where_the_job_lets_nobody_out(self):
        self.addCleanup(self.job(self.KILL_ON_CLOSE))
        self.press()
        self.end_with_all_below()
        self.stays_and_is_tidied_up()


class TestTheProgram(TellBase):
    """A finished program to give away, made with a click."""

    def setUp(self):
        super().setUp()
        for patched in (mock.patch.object(server, "_program", None), mock.patch.object(server, "_window", None)):
            patched.start()
            self.addCleanup(patched.stop)

    def make(self, project="demo"):
        return self.tell("program", {"project": project})

    def stands(self, state):
        self.until(lambda: self.studio()["program"]["state"] == state, state)
        return self.studio()["program"]

    def test_the_page_follows_it_from_the_click_to_the_file(self):
        folder = self.tools(program="""
(here / "given").write_text("|".join(sys.argv[1:]))
print("Preparing the game.", flush=True)
while not (here / "go").exists(): time.sleep(0.01)
(here / "demo.txt").write_text("Demo for Linux.\\nNobody has started it.\\nMade from: 0a1b2c3\\n")
print("The program:", here / "demo.zip")""")
        self.assertIsNone(self.studio()["program"])
        try:
            self.assertEqual(self.make(), (200, {"ok": True}))
            self.assertEqual({k: v for k, v in self.stands("making").items() if k != "since"},
                             {"project": "demo", "state": "making", "until": "", "said": [], "file": ""})
            self.assertEqual(self.make(), (409, {"ok": False, "reason": server.ONE_PROGRAM}))
        finally:
            (folder / "go").touch()
        now = self.stands("made")
        self.assertEqual((now["said"], now["file"]), (["Demo for Linux.", "Nobody has started it."], str(folder / "demo.zip")))
        self.assertEqual((folder / "given").read_text(), "make|%s" % self.game)
        self.assertIn('print(f"{text}%s{to}"' % server.MADE, (Path(server.__file__).parents[1] / "tools" / "program.py").read_text(encoding="utf-8"))

    def test_what_an_earlier_server_has_begun_is_not_taken_for_this_one(self):
        folder = self.tools(program="""
print("Preparing the game.", flush=True)
while not (here / "go").exists(): time.sleep(0.01)
print("The program: first.zip")""")
        try:
            self.assertEqual(self.make()[0], 200)
            self.stands("making")
            self.until(lambda: "Preparing" in server._program["said"].read_text(), "the first one is at work")
            first = server._program
            with mock.patch.object(server, "_program", None):  # a new server, and the first program is still being made
                (folder / "program.py").write_text("import sys\nprint('Preparing the game.', flush=True)\nsys.exit('PROBLEM: no')")
                self.assertEqual(self.make()[0], 200)
                self.stands("failed")
                (folder / "go").touch()
                self.until(lambda: first["until"], "the first one ends")
                now = self.studio()["program"]
                self.assertEqual((now["state"], now["said"], now["file"]), ("failed", ["PROBLEM: no"], ""))
        finally:
            (folder / "go").touch()
            self.until(lambda: first["until"], "nothing is left running")

    def test_a_new_server_goes_on_with_the_program_that_is_being_made(self):
        folder = self.tools(program="while not (here / 'go').exists(): time.sleep(0.01)\nprint('The program:', here / 'demo.zip')")
        try:
            self.assertEqual(self.make()[0], 200)
            server._program = None
            server._take_up()
            self.assertEqual((self.stands("making")["project"], self.make()), ("demo", (409, {"ok": False, "reason": server.ONE_PROGRAM})))
        finally:
            (folder / "go").touch()
        self.assertEqual(self.stands("made")["file"], str(folder / "demo.zip"))

    def test_what_is_missing_is_said(self):
        for script, said in (("sys.exit('PROBLEM: a part of Godot is still missing')", "PROBLEM: a part of Godot is still missing"),
                             ("raise ValueError('boom')", "PROBLEM: no program was made: ValueError: boom")):
            self.tools(program=script)
            self.assertEqual(self.make()[0], 200)
            self.assertEqual(self.stands("failed")["said"], [said])

    def test_only_a_game_of_the_studio(self):
        with mock.patch.object(server, "_start", side_effect=AssertionError):
            self.assertEqual([self.make(name)[0] for name in ("other", "studio", "../demo", None)], [404, 400, 400, 400])


class TestScreen(unittest.TestCase):
    def test_the_cloud_has_no_screen_and_a_linux_only_with_a_display(self):
        for platform, env, want in (("win32", {}, True), ("darwin", {}, True), ("linux", {}, False), ("linux", {"DISPLAY": ":0"}, True),
                                    ("linux", {"WAYLAND_DISPLAY": "w"}, True), ("linux", {"DISPLAY": ":0", "CLAUDE_CODE_REMOTE": "true"}, False),
                                    ("win32", {"CLAUDE_CODE_REMOTE": "true"}, False)):
            with mock.patch.object(server.sys, "platform", platform), mock.patch.dict(os.environ, env):
                for name in {"DISPLAY", "WAYLAND_DISPLAY", "CLAUDE_CODE_REMOTE"} - set(env):
                    os.environ.pop(name, None)
                self.assertIs(server.screen(), want, (platform, env))


class TestWhatThePageGets(TellBase):
    def test_what_comes_next_is_told_without_what_is_for_the_conversation(self):
        item = {"key": "build demo T-0001", "kind": "build", "project": "demo", "title": "Demo", "ids": ["T-0001"], "text": "It is ready."}
        with mock.patch.object(whats_next, "items", return_value={"now": [dict(item, how="secret")], "waits": []}):
            self.assertEqual(self.studio()["next"], [item])

    def test_a_list_that_cannot_be_made_leaves_the_page_everything_else(self):
        with mock.patch.object(whats_next, "items", side_effect=RuntimeError("boom")):
            got = self.studio()
        self.assertEqual((got["next"], got["games"][0]["slug"]), ([], "demo"))

    def test_the_page_can_say_that_the_server_is_older_than_the_new_tools(self):
        self.assertLessEqual({"question.py", "wish.py", "running.py", "whats_next.py"}, {f.name for f in server.RUNS_ON})

    def test_a_picture_of_how_it_may_look_is_given_out_only_when_it_is_sound_and_can_do_nothing(self):
        sound = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540"><rect width="9" height="9"/></svg>'
        folder = self.game / "docs" / "drafts"
        folder.mkdir(parents=True)
        (folder / "a.svg").write_bytes(sound)
        (folder / "b.svg").write_bytes(sound.replace(b"<rect", b"<script/><rect"))
        (self.game / "docs" / "c.svg").write_bytes(sound)
        status, headers, raw = self.ask("GET", "/api/draft?project=demo&name=a&at=1")
        self.assertEqual((status, headers["Content-Type"], raw), (200, "image/svg+xml; charset=utf-8", sound))
        self.assertEqual((headers["Content-Security-Policy"], headers["X-Content-Type-Options"]),
                         ("default-src 'none'; style-src 'unsafe-inline'; font-src data:; sandbox", "nosniff"))
        (folder / "d.svg").write_bytes(sound.replace(b"<svg ", b'<svg font-family="round" ', 1))
        self.assertIn(b"@font-face", self.ask("GET", "/api/draft?project=demo&name=d")[2])  # the letters come along with the picture
        for query in ("", "?project=demo", "?project=demo&name=b", "?project=demo&name=c", "?project=demo&name=../c", "?project=demo&name=a.svg",
                      "?project=demo&name=a%00", "?project=other&name=a", "?project=../demo&name=a"):
            self.assertEqual(self.ask("GET", "/api/draft" + query)[0], 404, query)
        self.assertEqual(self.ask("GET", "/api/draft?project=demo&name=a", headers={"Sec-Fetch-Site": "cross-site"})[0], 403)

    def test_the_picture_is_that_of_a_listed_game_and_no_other_file(self):
        look, film, old = (self.game / ".studio" / name for name in ("look.png", "film.webp", "film.png"))
        self.assertEqual(self.ask("GET", "/api/picture?project=demo")[0], 404)
        look.parent.mkdir(exist_ok=True)
        look.write_bytes(b"\x89PNG\r\n\x1a\npicture")
        status, headers, raw = self.ask("GET", "/api/picture?project=demo")
        self.assertEqual((status, headers["Content-Type"], raw), (200, "image/png", b"\x89PNG\r\n\x1a\npicture"))
        self.assertEqual(self.ask("GET", "/api/picture?project=demo&film=1")[0], 404)
        its = server.godot_run.as_film(b"\x89PNG\r\n\x1a\n" + b"x" * 60, 9)  # an older studio left it, and a small copy beside it
        old.write_bytes(its)
        film.write_bytes(b"RIFF\0\0\0\0WEBPsmall")
        self.assertEqual(self.ask("GET", "/api/picture?project=demo&film=1")[2], its)
        old.unlink()
        film.write_bytes(b"RIFF\0\0\0\0WEBPfilm")
        status, headers, raw = self.ask("GET", "/api/picture?project=demo&film=1")
        self.assertEqual((status, headers["Content-Type"], raw), (200, "image/webp", b"RIFF\0\0\0\0WEBPfilm"))
        self.assertEqual(self.ask("GET", "/api/picture?project=demo&film=../../game.json")[2], b"\x89PNG\r\n\x1a\npicture")
        film.write_bytes(b"<svg>no film of ours</svg>")
        self.assertEqual(self.ask("GET", "/api/picture?project=demo&film=1")[0], 404)
        for query in ("", "?project=", "?project=other", "?project=../demo", "?project=%s" % quote(str(self.game)), "?project=demo%00",
                      "?project=demo/../demo"):
            self.assertEqual(self.ask("GET", "/api/picture" + query)[0], 404, query)
        self.assertEqual(self.ask("GET", "/api/picture?project=demo", headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.ask("GET", "/api/picture?project=demo&sketch=1")[0], 404)  # that of the game is not that of its sketch
        copy = self.tmp / "copy"
        (copy / ".studio").mkdir(parents=True)
        for name in (look.name, film.name):
            (copy / ".studio" / name).write_bytes(b"\x89PNG\r\n\x1a\nsketch " + name[:4].encode())
        with mock.patch.object(server.sketch, "of", return_value={"ticket": "T-0001", "copy": copy, "done": ""}):
            self.assertEqual([self.ask("GET", "/api/picture?project=demo&sketch=1" + more)[2][8:] for more in ("", "&film=1")], [b"sketch look", b"sketch film"])
            self.assertEqual(self.ask("GET", "/api/picture?project=demo&piece=T-0001&film=1")[2][8:], b"sketch film")  # it is in the album, and still lies in its copy
            self.assertEqual(self.ask("GET", "/api/picture?project=demo&piece=T-0002")[0], 404)
            self.assertEqual(self.ask("GET", "/api/picture?project=other&sketch=1")[0], 404)
        pages = self.game / ".studio" / "album"
        pages.mkdir()
        (pages / "T-0002.webp").write_bytes(b"RIFF\0\0\0\0WEBPone")
        self.assertEqual(self.ask("GET", "/api/picture?project=demo&piece=T-0002&film=1")[0], 404)
        (pages / "T-0002.film-34-10-10.webp").write_bytes(b"RIFF\0\0\0\0WEBPreel")
        for more, held in (("", b"one"), ("&film=1", b"reel")):  # a piece of its album
            status, headers, raw = self.ask("GET", "/api/picture?project=demo&piece=T-0002" + more)
            self.assertEqual((status, headers["Content-Type"], raw[12:]), (200, "image/webp", held))
        for piece in ("T-0003", "../look", "T-0002.webp", "%2e%2e/look.png", "before"):
            self.assertEqual(self.ask("GET", "/api/picture?project=demo&piece=%s" % piece)[0], 404, piece)
        self.assertEqual(self.ask("GET", "/api/picture?project=other&piece=T-0002")[0], 404)
        tickets, made = self.game / "tickets", self.game.parent / ".worktrees" / "demo-T-0007" / "demo"
        tickets.mkdir(exist_ok=True)
        (made / ".studio").mkdir(parents=True)
        (made / "game.json").write_text("{}", encoding="utf-8")
        (made / ".studio" / "look.png").write_bytes(b"\x89PNG\r\n\x1a\nmaking look" + END)
        (made / ".studio" / "film.webp").write_bytes(b"RIFF\0\0\0\0WEBPmaking film")
        for stage, kind, given in (("building", "code", 200), ("review", "code", 200), ("qa", "code", 200), ("blocked", "code", 200), ("done", "code", 404), ("ready", "code", 404), ("building", "sketch", 404)):
            (tickets / "T-0007.md").write_text("---\nid: T-0007\nstage: %s\nkind: %s\n---\n" % (stage, kind), encoding="utf-8")
            self.assertEqual(self.ask("GET", "/api/picture?project=demo&making=T-0007")[0], given, (stage, kind))
        (tickets / "T-0007.md").write_text("---\nid: T-0007\nstage: qa\nkind: code\n---\n", encoding="utf-8")
        for more, held in (("", b"\nmaking look" + END), ("&film=1", b"WEBPmaking film")):
            self.assertTrue(self.ask("GET", "/api/picture?project=demo&making=T-0007" + more)[2].endswith(held), more)
        (made / ".studio" / "walk").mkdir()
        (made / ".studio" / "walk" / "01-deer.png").write_bytes(b"\x89PNG\r\n\x1a\na walk" + END)  # the newest one of it, whichever that is
        os.utime(made / ".studio" / "look.png", (1000, 1000))
        self.assertEqual(self.ask("GET", "/api/picture?project=demo&making=T-0007")[2], b"\x89PNG\r\n\x1a\na walk" + END)
        for tid in ("T-0008", "../demo", "T-0007/..", "%2e%2e", "demo-T-0007"):
            self.assertEqual(self.ask("GET", "/api/picture?project=demo&making=" + tid)[0], 404, tid)
        self.assertEqual(self.ask("GET", "/api/picture?project=other&making=T-0007")[0], 404)
        look.write_bytes(b"<svg>no picture of ours</svg>")
        self.assertEqual(self.ask("GET", "/api/picture?project=demo")[0], 404)
        look.unlink()
        secret = self.tmp / "secret.png"
        secret.write_bytes(b"\x89PNG\r\n\x1a\nsecret")
        try:
            look.symlink_to(secret)
        except OSError:
            return  # Windows lets not everybody make a link
        self.assertEqual(self.ask("GET", "/api/picture?project=demo")[0], 404)


class TestOpen(TellBase):
    def setUp(self):
        super().setUp()
        self.port = self.srv.server_address[1]
        for patched in (mock.patch.object(server, "screen", return_value=True), mock.patch.object(server.webbrowser, "open", return_value=True)):
            self.opened = patched.start()  # the browser is the last
            self.addCleanup(patched.stop)

    def test_the_page_opens_once_the_server_listens(self):
        with mock.patch.object(server, "make_server") as made:
            made.return_value.server_address = ("127.0.0.1", 8788)
            self.call(server.main, [])
            self.assertEqual(self.opened.call_count, 0)
            self.call(server.main, ["--open"])
            self.until(lambda: self.opened.called, "the browser")
            self.opened.assert_called_once_with("http://127.0.0.1:8788/")

    def test_a_dashboard_of_this_studio_that_runs_already_is_opened_and_followed_when_it_ends(self):
        mine = mock.Mock(server_address=("127.0.0.1", self.port))
        with mock.patch.object(server, "make_server", side_effect=[OSError("in use"), OSError("in use"), mine]), mock.patch.object(server.time, "sleep"):
            _, said, _ = self.call(server.main, ["--open", "--port", str(self.port)])
        mine.serve_forever.assert_called_once_with()
        self.assertIn("running already, on http://127.0.0.1:%d/  It opens in your browser now." % self.port, said)
        self.opened.assert_called_once_with("http://127.0.0.1:%d/" % self.port)

        self.assertIn("This one waits, and takes its place when it ends.", said)

    def test_one_that_waits_is_no_new_old_dashboard_after_an_update_and_ends_quietly_in_a_terminal(self):
        there = {"side_effect": [OSError("in use"), mock.Mock(server_address=("127.0.0.1", self.port))]}

        def update(_):
            server.RUNS_ON[Path(server.__file__)] = 1
        with mock.patch.object(server, "make_server", **there) as made, mock.patch.dict(server.RUNS_ON), \
                mock.patch.object(server, "_runs_there", return_value=True), mock.patch.object(server.time, "sleep", side_effect=update), \
                self.assertRaises(SystemExit) as stop:
            server.main(["--open", "--port", str(self.port)])
        self.assertIn("The studio was updated meanwhile", str(stop.exception))
        self.assertEqual(made.call_count, 2)
        with mock.patch.object(server.time, "sleep", side_effect=KeyboardInterrupt):
            self.call(server.main, ["--open", "--port", str(self.port)])

    def test_after_an_update_the_new_dashboard_runs_beside_the_old_one(self):
        """The old one goes on with what it read at its start. `--open` opened that one, and the run had a page that knew nothing of it."""
        with mock.patch.dict(server.RUNS_ON, {Path(server.__file__): 1}), mock.patch.object(server.Server, "serve_forever"):
            _, said, _ = self.call(server.main, ["--open", "--port", str(self.port)])
        self.assertIn("old dashboard is still running on http://127.0.0.1:%d/  Close that page: this is the new one." % self.port, said)
        new = re.search(r"Dashboard on (http://127\.0\.0\.1:(\d+)/)", said)
        self.assertGreater(int(new[2]), self.port)
        self.until(lambda: self.opened.called, "the browser")
        self.opened.assert_called_once_with(new[1])

    def test_another_studio_or_another_program_on_the_port_is_not_opened(self):
        real = studio_view.build()
        for there in (*({"studio": dict(real["studio"], **{name: "elsewhere"})} for name in ("trace", "folder")), {}, {"studio": 5}):
            with mock.patch.object(studio_view, "build", return_value=there), self.assertRaises(SystemExit) as stop:
                server.main(["--open", "--port", str(self.port)])
            self.assertIn("Port %d cannot be used" % self.port, str(stop.exception))
        self.assertFalse(self.opened.called)


if __name__ == "__main__":
    unittest.main()
