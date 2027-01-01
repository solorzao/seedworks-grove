"""Tests for tools/demo_studio.py: the pretend studio (C16). Temp dirs only."""
import contextlib
import datetime
import io
import json
import os
import shlex
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import demo_studio  # noqa: E402
import godot_run  # noqa: E402
import question  # noqa: E402
import running  # noqa: E402
import studio_events  # noqa: E402
import studio_view  # noqa: E402
import wish  # noqa: E402


class TestDemoStudio(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.tmp = Path(holder.name).resolve()
        self.real = self.tmp / "real.jsonl"  # stands for the log of the person who runs it
        patch = mock.patch.dict(os.environ, STUDIO_EVENTS=str(self.real), STUDIO_ROLE="builder", STUDIO_PROJECT="mine",
                                CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="abc")
        patch.start()
        self.addCleanup(patch.stop)
        for key in ("STUDIO_ROOT", "STUDIO_TRACE"):
            os.environ.pop(key, None)
        self.before = dict(os.environ)

    def make(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(demo_studio.main(["--out", str(self.tmp / "demo"), *args]), 0)
        self.assertEqual(dict(os.environ), self.before)
        self.assertFalse(self.real.exists(), "the real log was written")
        return out.getvalue()

    def look(self, what=studio_view.build):
        root = self.tmp / "demo"
        with mock.patch.dict(os.environ, STUDIO_ROOT=str(root), STUDIO_EVENTS=str(root / "log" / "events.jsonl"),
                             STUDIO_TRACE=str(root / ".studio" / "trace.jsonl")):
            return what()

    def test_the_full_studio_shows_every_state(self):
        self.assertIn(str(self.tmp / "demo" / ".studio" / "trace.jsonl"), self.make())
        got = self.look()
        self.assertEqual(got["studio"]["problems"], [])
        self.assertEqual([(g["slug"], g["stage_now"]) for g in got["games"]],
                         [("block-drop", "slice"), ("rally", "concept"), ("bee-before-rain", "concept"), ("kite-post", "concept"), ("lantern-maze", "slice")])
        game = got["game"]["block-drop"]
        self.assertEqual({r["status"] for r in game["requests"]["list"]}, {"draft", "approved", "rejected", "superseded"})
        self.assertTrue(all(game["tickets"]["by_stage"].values()), game["tickets"]["by_stage"])
        self.assertEqual([(e["status"], e["problem"]) for e in game["experiments"]["list"]],
                         [("draft", ""), ("ran", ""), ("abandoned", ""), ("decided", "")])
        self.assertEqual([r["verdict"] for r in game["checks"]["runs"]], ["INCOMPLETE", "FAIL", "PASS"])
        self.assertIn("One round.", game["gates"]["stages"]["slice"]["brief"])
        self.assertEqual({role: agent["status"] for role, agent in got["agents"].items()},
                         {"builder": "working", "qa": "working", "tech-lead": "idle"})
        self.assertEqual([(w["role"], w["project"], w["ticket"], w["summary"], w["quiet"]) for w in got["working"]],
                         [("qa", "block-drop", "T-0008", "Read World.cs", True), ("builder", "block-drop", "T-0005", "Edit World.cs", False),
                          ("builder", "block-drop", "T-0006", "Edit Pieces.cs", False), ("builder", "kite-post", "T-0001", "Write World.cs", False)])
        self.assertEqual([t["stage"] for t in game["tickets"]["list"] if t["id"] in ("T-0005", "T-0006", "T-0008")],
                         ["building", "building", "qa"])
        self.assertEqual(game["checks"]["bugs"], 1)
        self.assertTrue(got["game"]["lantern-maze"]["map"]["problems"])

    def test_there_is_a_question_and_a_wish_in_every_state(self):
        self.make()
        asked, wishes = (list(self.look(tool.everything).values()) for tool in (question, wish))
        self.assertEqual([(q["project"], q["state"]) for q in asked],
                         [("block-drop", "closed"), ("block-drop", "answered"), ("block-drop", "open"), ("rally", "open"), ("rally", "open")])
        self.assertTrue(asked[0]["outcome"])
        self.assertEqual(question.pictures(asked[4]), ["docs/drafts/a.svg", "docs/drafts/b.svg", "docs/drafts/c.svg"])
        for q in asked[2:4]:
            self.assertEqual(len(q["fields"]), question.MOST_QUESTIONS, "as full as a card can be, for that is how it is looked at")
        game = self.tmp / "demo" / "games" / "block-drop"
        self.assertEqual(asked[2]["show"], ["docs/concept.md", "tickets/T-0011.md"])
        self.assertTrue(all(question.shown_file(game, name) for name in asked[2]["show"]))
        self.assertEqual([(w["project"], w["kind"], w["state"]) for w in wishes],
                         [("studio", "new-game", "taken"), ("block-drop", "wish", "taken"), ("block-drop", "played", "taken"), ("block-drop", "wish", "waits"),
                          ("studio", "new-game", "waits")])
        self.assertTrue(all(w["answer"] for w in wishes[:3]))

    def test_one_open_form_has_a_suggestion_wherever_an_answer_is_needed(self):
        self.make()
        opened = [q["fields"] for q in self.look(question.everything).values() if q["state"] == question.OPEN]
        self.assertTrue(any(len(some) > 2 and all(f["suggest"] or not f["must"] for f in some) for some in opened))

    def test_the_first_questions_go_onto_the_pages_and_show_the_wish_that_began_the_game(self):
        self.make()
        first = list(self.look(question.everything).values())[3]
        idea, loop = first["fields"][:2]
        self.assertEqual((idea["into"], loop["into"]), ("docs/concept.md#Hook", "docs/concept.md#Core loop"))
        self.assertEqual([c["text"] for c in idea["choices"]], [demo_studio.RALLY, ""])
        self.assertGreater(len(demo_studio.RALLY), question.MOST["label"])
        self.assertEqual([(f["gate"], f["suggest"]) for f in first["fields"] if f["gate"]], [("concept", "yes")], "and carry the first decision")

    def test_the_page_gets_all_that_the_contract_brings(self):
        """docs/plans/2026-12-31-the-studio-works-by-itself.md, what tools/studio_view.py gives in addition."""
        self.make()
        got = self.look()
        self.assertEqual([(w["kind"], w["game"]) for w in got["waiting"]],
                         [("gate", "block-drop"), ("question", "block-drop"), ("question", "rally"), ("question", "rally"), *[("request", "block-drop")] * 3,
                          ("trial", "block-drop"), ("experiment", "block-drop")])
        self.assertEqual([len(q["shown"]) for q in got["questions"]], [0, 0, 2, 0, 0])
        self.assertEqual([w["state"] for w in got["wishes"]], ["waits", "waits", "taken", "taken", "taken"])
        self.assertEqual([bool(g["picture"]) for g in got["games"]], [True, False, False, False, False])
        bee, kite = got["games"][2], got["games"][3]
        self.assertEqual((bee["sketch"]["state"], bool(bee["sketch"]["at"]), bee["sketch"]["film"]["moments"]), ("there", True, 42))
        self.assertEqual((kite["sketch"]["state"], kite["chosen"]["name"]), ("making", "a"))
        self.assertLess(studio_view._ago(datetime.timedelta(minutes=30)), kite["sketch"]["since"])  # after that the page says that it takes long
        draft = got["game"]["block-drop"]["experiments"]["list"][0]
        self.assertEqual((draft["id"], draft["ready"], len(draft["versions"])), ("E-0004", True, 2))
        self.assertEqual(got["run"]["state"], "working")

    def test_the_run_stands_as_it_was_asked_for(self):
        """And it is still at work a quarter of an hour later. Its rest is over in a minute: no bell waits that could renew its sign."""
        real = running.age
        for kind in demo_studio.RUNS:
            later = 0 if kind in ("resting", "held") else 1000
            with self.subTest(kind), mock.patch.object(running, "age", lambda ts: real(ts) + later):
                demo_studio.make(self.tmp / kind, empty=True, run=kind)
                with mock.patch.object(running, "home", lambda: self.tmp / kind / ".studio"):
                    got = running.status()
                self.assertEqual((got["state"], bool(got["paused"]), bool(got["why"])),
                                 ("resting" if kind == "held" else kind, kind == "held", kind in ("asking", "failed")))

    def test_the_picture_of_the_game_can_be_opened(self):
        self.make()
        raw = (self.tmp / "demo" / "games" / "block-drop" / ".studio" / "look.png").read_bytes()
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
        wide, high = struct.unpack(">II", raw[16:24])
        size = struct.unpack(">I", raw[33:37])[0]
        self.assertEqual(len(zlib.decompress(raw[41:41 + size])), high * (1 + 3 * wide))
        film = self.tmp / "demo" / "games" / "block-drop" / godot_run.FILM
        its, sheet = godot_run.film_in(film), struct.unpack(">II", film.read_bytes()[16:24])
        self.assertEqual(sheet, (wide * its["across"], high * -(-its["moments"] // its["across"])), "each moment is as large as the picture")

    def test_what_it_prints_starts_the_page_on_it(self):
        """Without these three settings the server would show the real studio, and decide there. PowerShell takes them on a line of their
        own. In sh they stand before the program, and the folder may be called whatever a folder can be called."""
        self.assertNotEqual(demo_studio.PORT, 8788, "8788 is the real dashboard's")
        server, said = REPO / "dashboard" / "server.py", {}
        for name, folder in (("nt", "my games"), ("posix", "Ada's $HOME games")):
            root = self.tmp / folder / "demo"
            where = {"STUDIO_ROOT": root, "STUDIO_EVENTS": root / "log" / "events.jsonl", "STUDIO_TRACE": root / ".studio" / "trace.jsonl"}
            out = io.StringIO()
            with mock.patch.object(demo_studio, "make", return_value=tuple(where.values())[1:]), mock.patch.object(os, "name", name), \
                    contextlib.redirect_stdout(out):
                demo_studio.main(["--out", str(root)])
            said[name] = out.getvalue().split("\n")[1:]
            self.assertEqual("PowerShell" in said[name][0], name == "nt")
            if name == "nt":
                self.assertEqual(said[name][1:], ["  " + "; ".join('$env:%s = "%s"' % pair for pair in where.items()),
                                                  '  python "%s" --port %d' % (server, demo_studio.PORT), ""])
        line, start = said["posix"][1], "python %s --port %d" % (shlex.quote(str(server)), demo_studio.PORT)
        self.assertTrue(line.endswith(" " + start), line)
        if os.name != "nt":
            ran = subprocess.run(["sh", "-c", line.replace(start, "env")], capture_output=True, encoding="utf-8", check=True)
            self.assertLessEqual({"%s=%s" % pair for pair in where.items()}, set(ran.stdout.split("\n")))

    def test_the_two_logs_are_in_order_and_end_now(self):
        now = datetime.datetime(2026, 1, 3, 12, tzinfo=datetime.timezone.utc)
        kept, trace = (studio_events.read_events(path) for path in demo_studio.make(self.tmp / "demo", now=now))
        self.assertEqual({e["type"] for e in trace}, {"agent.started", "agent.stopped", "check.run", "tool.used"})
        self.assertEqual({e["type"] for e in kept} & set(studio_events.TRACE_TYPES), set())
        times = [[e["ts"] for e in log] for log in (kept, trace)]
        self.assertEqual(times, [sorted(log) for log in times])
        self.assertEqual((min(sum(times, [])), max(sum(times, []))), ("2026-01-01T14:00:00.000000Z", "2026-01-03T12:00:00.000000Z"))
        # a check that was run between two gates is still between them: the times go through both files
        both = [e["type"] for e in studio_events.in_order(kept, trace) if e["project"] == "block-drop"]
        self.assertLess(both.index("gate.decided"), both.index("check.run"))
        self.assertLess(both.index("check.run"), len(both) - 1 - both[::-1].index("gate.requested"))

    def test_nothing_happened_twice(self):
        """The log has a second copy (.studio/kept.jsonl). With the times that its lines had at first, each event was there twice,
        a game was made again after its own history, and all of that seemed to be from a log that nobody had saved."""
        log, _ = demo_studio.make(self.tmp / "demo")
        self.assertEqual((self.tmp / "demo" / ".studio" / "kept.jsonl").read_bytes(), log.read_bytes())
        made = [e["project"] for e in self.look()["recent"] if e["type"] == "project.created"]
        self.assertEqual(sorted(made), sorted(set(made)))

    def test_its_tools_do_not_hear_who_runs_it(self):
        """They refuse a person's decision to an agent, and to Claude Code where the studio's guards do not run."""
        real, heard = demo_studio.request_tool.approve, []

        def approve(*args, **kwargs):
            heard.append(sorted(k for k in os.environ if k.startswith("STUDIO_") or k in demo_studio.SESSION))
            return real(*args, **kwargs)
        os.environ["CODEX_CI"] = self.before["CODEX_CI"] = "1"  # nor do they when another maker's agent runs it
        with mock.patch.object(demo_studio.request_tool, "approve", approve):
            self.make()
        self.assertEqual(heard, [["STUDIO_EVENTS", "STUDIO_ROOT", "STUDIO_TRACE"]] * 2)

    def test_the_empty_studio(self):
        self.make("--empty")
        self.assertEqual(self.look()["games"], [])

    def test_a_byte_order_mark_in_the_real_studio_json_does_not_stop_it(self):
        (self.tmp / "studio.json").write_bytes(b"\xef\xbb\xbf" + (REPO / "studio.json").read_bytes())
        with mock.patch.object(demo_studio, "REPO", self.tmp):
            self.make("--empty")
        self.assertEqual(self.look()["studio"]["problems"], [])

    def test_the_hostile_game(self):
        self.make("--hostile")
        got = self.look()
        self.assertEqual(got["games"][-1]["title"], demo_studio.HOSTILE)
        self.assertLessEqual({"gate", "request", "experiment"}, {w["kind"] for w in got["waiting"] if w["game"] == "awkward"})
        said = lambda things: [(one["state"], one["title"]) for one in things.values() if one["project"] == "awkward"]  # noqa: E731
        self.assertEqual(said(self.look(question.everything)), [("open", demo_studio.HOSTILE), ("closed", demo_studio.LONG[:200])])
        self.assertEqual([state for state, _ in said(self.look(wish.everything))], ["taken", "waits"])

    def test_a_folder_with_something_in_it_is_refused(self):
        (self.tmp / "demo").mkdir()
        (self.tmp / "demo" / "mine.txt").write_text("keep", encoding="utf-8")
        with self.assertRaises(SystemExit) as stop:
            demo_studio.main(["--out", str(self.tmp / "demo")])
        self.assertIn("must be a new or empty folder", str(stop.exception))
        self.assertEqual([p.name for p in (self.tmp / "demo").iterdir()], ["mine.txt"])

    def test_the_real_studio_json_stays_as_it_is(self):
        before = (REPO / "studio.json").read_bytes()
        self.make()
        self.assertEqual((REPO / "studio.json").read_bytes(), before)
        made = json.loads((self.tmp / "demo" / "studio.json").read_text(encoding="utf-8"))
        projects = made["projects"]
        self.assertEqual(made["name"], "A pretend studio")  # the page shows it, so nobody waits there for a real game
        self.assertEqual([p["path"] for p in projects], ["games/block-drop", "games/rally", "games/bee-before-rain", "games/kite-post", "games/lantern-maze"])  # as new_game.py lists one of the studio's own


if __name__ == "__main__":
    unittest.main()
