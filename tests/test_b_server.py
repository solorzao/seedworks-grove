"""Tests for dashboard/server.py (C16, C19). Temp dirs only."""
import contextlib
import http.client
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "dashboard"))
import factory_common  # noqa: E402
import studio_events as se  # noqa: E402
import server  # noqa: E402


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
        h = dict(headers or {})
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
        h.headers = {"Host": "127.0.0.1:8788", "Content-Length": str(len(body)) if length is None else length}
        h.rfile, h.wfile = io.BytesIO(body), io.BytesIO()
        h.do_POST()
        status = int(h.wfile.getvalue().split(b" ", 2)[1])
        return status, h.rfile.tell(), h.close_connection

    def test_an_unknown_route_is_answered_after_the_body_is_read(self):
        self.assertEqual(self.post("/api/other"), (404, len(self.BODY), True))

    def test_a_body_too_large_is_not_read_and_the_connection_is_closed(self):
        big = b"x" * (server.MAX_BODY + 1)
        self.assertEqual(self.post("/api/gate", body=big), (400, 0, True))
        self.assertEqual(self.post("/api/other", body=big), (404, 0, True))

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


if __name__ == "__main__":
    unittest.main()
