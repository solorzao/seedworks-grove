"""The studio while it works by itself: tools/running.py, hooks/keep_going.py, what hooks/session_facts.py says of a run, and what counts
there as the person's word (factory_common.not_the_person). Controls C19, C28, C12."""
import concurrent.futures
import contextlib
import datetime
import io
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

from studio_case import REPO, Base, on_the_page

sys.path.insert(0, str(REPO / "hooks"))
import factory_common as fc
import game_map
import keep_going  # noqa: E402
import map_schema
import question
import running
import studio_view
import ticket
import whats_next

RUN, OTHER = "run-1", "other-2"
BELL = {"id": "b1", "type": "shell", "status": "running", "description": "The bell", "command": "python tools/whats_next.py --bell"}


def at(seconds):
    """The time so many seconds from now, as the log writes it."""
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class Case(Base):
    def setUp(self):
        super().setUp()
        self.file = self.events.parent / "run.json"
        self.into(RUN)

    def into(self, session):
        """From now on this program runs in that conversation."""
        os.environ.update(CLAUDECODE="1", CLAUDE_CODE_SESSION_ID=session)
        fc.note_guards(session)

    def begin(self, session=RUN):
        self.into(session)
        self.assertIsNone(running.begin())

    def quiet_mark(self, session=RUN):
        """The guards have seen no command of this conversation for a day."""
        os.utime(fc._mark(session), (time.time() - 86400,) * 2)

    def tool(self, main, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main([str(a) for a in argv])
        return code, out.getvalue(), err.getvalue()

    def keep(self, event, session=RUN, **more):
        r = self.hook("keep_going.py", dict({"hook_event_name": event, "session_id": session, "cwd": str(self.root)}, **more))
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout) if r.stdout else None

    def in_the_window(self, **more):
        """Claude Code asks in its window, and the hook waits there for the person's answer."""
        call = json.dumps(dict({"hook_event_name": "PermissionRequest", "session_id": RUN, "permission_mode": "auto", "tool_name": "Bash"}, **more)).encode()
        with mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO(call))), \
                mock.patch.object(keep_going, "time", mock.Mock(sleep=mock.Mock(side_effect=InterruptedError))), self.assertRaises(InterruptedError):
            keep_going.main()

    def say(self, prompt, session=RUN, **more):
        r = self.hook("session_facts.py", dict({"hook_event_name": "UserPromptSubmit", "session_id": session, "prompt": prompt}, **more))
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return r.stdout


class RunTests(Case):
    def test_a_run_begins_and_ends_in_one_conversation(self):
        self.assertEqual((running.status()["state"], running.alone()), ("none", False))
        self.assertEqual(self.tool(running.main, "begin")[0], 0)
        self.assertEqual((running.status()["state"], running.mine(), running.alone()), ("working", True, True))
        self.into(OTHER)
        self.assertEqual((running.mine(), running.alone()), (False, False))
        self.assertIn("does not run the studio", self.tool(running.main, "end")[2])
        self.into(RUN)
        self.assertEqual(self.tool(running.main, "end", "--why", "enough")[0], 0)
        self.assertEqual([running.status()[k] for k in ("state", "why")], ["ended", "enough"])

    def test_no_agent_begins_or_ends_a_run_and_no_program_without_guards(self):
        with mock.patch.dict(os.environ, STUDIO_ROLE="system"):
            self.assertIn("none of its agents", running.begin())
        self.quiet_mark()
        self.assertIn("guards", running.begin())
        self.begin()
        with mock.patch.dict(os.environ, STUDIO_ROLE="system"):
            self.assertIn("none of its agents", running.end())
        with mock.patch.dict(os.environ, {"CLAUDECODE": "", "CLAUDE_CODE_SESSION_ID": "", "CODEX_CI": "1"}):
            self.assertIn("nobody can tell", running.end())
        self.assertEqual(running.status()["state"], "working")

    def test_of_two_that_begin_at_once_one_runs_the_studio(self):
        code = "import sys; sys.path.insert(0, %r); import running; sys.exit(running.main(['begin']))" % str(REPO / "tools")

        def begin(session):
            fc.note_guards(session)
            env = dict(self.env, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID=session)
            return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            ran = list(pool.map(begin, (RUN, OTHER)))
        self.assertEqual(sorted(r.returncode for r in ran), [0, 1])
        self.assertIn("another conversation of Claude Code runs the studio already", ran[0].stderr + ran[1].stderr)
        # and what lies between the look and the writing is held too, however the two meet
        self.file.unlink()
        self.into(RUN)
        real = running.records.locked

        @contextlib.contextmanager
        def late(*args):
            """The other one gets the lock first."""
            with mock.patch.object(running.records, "locked", real), mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=OTHER):
                fc.note_guards(OTHER)
                self.assertIsNone(running.begin())
            with real(*args):
                yield
        with mock.patch.object(running.records, "locked", late):
            self.assertIn("another conversation", running.begin())
        self.assertEqual(running.read()["session"], OTHER)

    def test_a_program_that_holds_the_file_for_a_while_loses_no_note(self):
        """On Windows one that looks for viruses can hold it longer than records waits. A rest that nobody noted would never hear its bell."""
        def held(where, name, times):
            """The system refuses it so many times, as it does while another program has the file open."""
            real, left = getattr(where, name), iter(range(times))

            def action(*args, **kw):
                if next(left, None) is not None:
                    raise PermissionError(13, "The process cannot access the file because it is being used by another process")
                return real(*args, **kw)
            return mock.patch.object(where, name, action)
        self.begin()
        path = type(self.file)
        with mock.patch.object(time, "sleep"), mock.patch.object(running, "HELD", 60):
            for where, name in ((running.records.os, "replace"), (path, "read_bytes")):
                with self.subTest(name), held(where, name, 10):  # records gives up after seven
                    self.assertTrue(running.note(only=RUN, state=running.RESTING, why=name))
                self.assertEqual((running.read()["state"], running.read()["why"]), ("resting", name))
        with mock.patch.object(time, "sleep"), mock.patch.object(running, "HELD", 0), held(path, "read_bytes", 99), \
                self.assertRaises(PermissionError):
            running._change(lambda run: dict(run, before=[]))  # it is no file with nothing in it, that could be written over
        self.assertEqual(running.read()["session"], RUN)

    @unittest.skipUnless(os.name == "nt", "only Windows keeps others from a file that is open")
    def test_a_file_that_is_open_elsewhere_is_waited_for(self):
        self.begin()
        for call, want in ((lambda: running.note(only=RUN, state=running.RESTING), "resting"),
                           (lambda: running.note(only=RUN, state=running.FAILED), "failed")):
            fh = open(self.file, "rb")
            timer = threading.Timer(0.8, fh.close)
            timer.start()
            self.assertTrue(call())
            timer.join()
            self.assertEqual(running.read()["state"], want)

    def test_another_one_may_begin_when_the_first_is_gone_or_the_person_ends_it_in_a_terminal(self):
        self.begin()
        self.into(OTHER)
        self.assertIn("python tools/running.py end", running.begin())
        with mock.patch.dict(os.environ, {"CLAUDECODE": "", "CLAUDE_CODE_SESSION_ID": ""}):
            self.assertIsNone(running.end())
        self.assertIsNone(running.begin())
        running.note(at=at(-running.SILENT - 5))
        self.quiet_mark(OTHER)
        self.begin()
        running.note(state=running.RESTING, at=at(-running.SIGN - 5))
        self.begin(OTHER)
        running.note(state=running.FAILED, at=at(-running.SIGN - 5))
        self.begin()

    def test_a_run_whose_window_was_closed_hard_is_over_at_once(self):
        """With its terminal, by the task manager, or the computer went off: no hook noted it, and /run-studio was refused for half an hour."""
        stands = lambda: [running.status()[k] for k in ("state", "gone")]  # noqa: E731
        with subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE) as claude:
            with mock.patch.dict(os.environ, CLAUDE_PID=str(claude.pid)):
                self.begin()
            self.assertEqual(stands(), ["working", False])
            self.into(OTHER)
            self.assertIn("another conversation", running.begin())
            claude.kill()
            claude.wait()
        for state in (running.WORKING, running.ASKING, running.FAILED, running.RESTING):
            running.note(state=state, bell={"at": at(0)})
            self.assertEqual(stands(), ["silent", True])
        known = running.read()["claude"]
        running.note(state=running.WORKING, claude=dict(known, on="another system"))  # its numbers say nothing here
        self.assertEqual(stands(), ["working", False])
        self.assertIn("another conversation", running.begin())
        running.note(claude=known)
        self.env["CLAUDE_PID"] = str(os.getpid())
        self.say("Go on")  # opened again, it is another process
        self.assertEqual(stands(), ["working", False])
        running.note(claude=known, here=False)
        self.begin(OTHER)
        self.assertEqual((running.read()["session"], running.read()["before"]), (OTHER, [RUN]))
        running.note(claude=known, state=running.ENDED)
        self.assertEqual(stands(), ["ended", False])

    def test_the_agents_of_a_window_that_was_closed_hard_are_at_work_no_more(self):
        """For a quarter of an hour nobody took up their tickets, and the page said that a builder is at work."""
        who = {"session_id": RUN, "cwd": str(self.root), "agent_id": "a1", "agent_type": "builder"}

        def at_work():
            events, cut = studio_view.sound_events(), running.cut_off()
            return [a["agent_id"] for a in studio_view._working(events, cut)], list(studio_view._going_on(events, None, cut))
        for again in (lambda: self.say("Go on"), lambda: self.begin(OTHER)):
            self.begin()
            self.hook("emit_event.py", dict(who, hook_event_name="SubagentStart"))
            for actor, agent in (("human", {}), ("builder", {"agent_id": "a1", "agent_type": "builder"})):
                fc.emit("tool.used", "Bash", project="demo", actor=actor, ticket="T-0001", data=dict(agent, session_id=RUN, tool_name="Bash"))
            self.assertEqual(at_work(), (["a1"], ["demo"]))
            with subprocess.Popen([sys.executable, "-c", ""]) as claude:
                claude.wait()
                running.note(claude={"pid": claude.pid, "on": running._on()}, here=False)
                again()
            self.assertEqual(at_work(), ([], []))
            self.file.unlink()

    def test_the_agents_of_an_earlier_run_are_gone_with_its_window_too(self):
        """The person had ended that run, and another one had begun. Then nobody asked any more whether the window of the first was still there."""
        def at_work():
            return [a["agent_id"] for a in studio_view._working(studio_view.sound_events(), running.cut_off())]
        with subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE) as claude:
            with mock.patch.dict(os.environ, CLAUDE_PID=str(claude.pid)):
                self.begin()
            self.hook("emit_event.py", {"hook_event_name": "SubagentStart", "session_id": RUN, "agent_id": "a1", "agent_type": "builder", "cwd": str(self.root)})
            self.assertIsNone(running.end())
            self.begin(OTHER)
            self.assertEqual(at_work(), ["a1"])
            claude.kill()
            claude.wait()
        self.assertEqual(at_work(), [])
        self.env["CLAUDE_PID"] = str(os.getpid())
        self.say("Go on")  # opened again, and that brings no agent back
        self.assertEqual(at_work(), [])
        self.hook("emit_event.py", {"hook_event_name": "SubagentStart", "session_id": RUN, "agent_id": "a2", "agent_type": "builder", "cwd": str(self.root)})
        self.assertEqual(at_work(), ["a2"])

    def test_a_run_that_was_cut_off_once_and_went_on_is_watched_like_every_other_after_its_end(self):
        with subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE) as claude:
            with mock.patch.dict(os.environ, CLAUDE_PID=str(claude.pid)):
                self.begin()
            running.note(cut={RUN: at(-600)})
            self.hook("emit_event.py", {"hook_event_name": "SubagentStart", "session_id": RUN, "agent_id": "a1", "agent_type": "builder", "cwd": str(self.root)})
            self.assertIsNone(running.end())
            self.begin(OTHER)
            self.assertEqual(len(studio_view._working(studio_view.sound_events(), running.cut_off())), 1)
            claude.kill()
            claude.wait()
        self.assertEqual(studio_view._working(studio_view.sound_events(), running.cut_off()), [])

    def test_an_agent_that_is_silent_for_long_is_at_work_while_its_conversation_rests(self):
        """A command of ten minutes behind an answer of six: the page said that nobody was at work, and the bell rang for what waited for that agent."""
        def quiet():
            with mock.patch.object(studio_view, "QUIET", datetime.timedelta(seconds=-5)):  # as if it had been silent for longer
                return [a["quiet"] for a in studio_view.build()["working"]]
        self.begin()
        self.hook("emit_event.py", {"hook_event_name": "SubagentStart", "session_id": RUN, "agent_id": "a1", "agent_type": "builder", "cwd": str(self.root)})
        self.assertEqual(quiet(), [True])
        self.keep("Stop", background_tasks=[BELL, {"id": "a1", "type": "subagent", "status": "running", "description": "Build"}])
        self.assertEqual(quiet(), [False])
        running.note(at=at(-running.HANGS - 5))  # it may never end
        self.assertEqual(quiet(), [True])

    @unittest.skipUnless(os.name == "nt", "how Windows tells of a process")
    def test_windows_says_which_process_is_there(self):
        there = lambda pid: running.window({"pid": pid, "on": running._on()})()  # noqa: E731
        claude = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
        pid, known = claude.pid, running.window({"pid": claude.pid, "on": running._on()})
        self.assertEqual((there(pid), known()), (True, True))
        claude.kill()
        claude.wait()
        self.assertEqual((there(pid), known()), (False, False))  # its number is still held here
        claude.stdin.close()
        del claude, known
        self.assertFalse(there(pid))  # and now by nobody
        self.assertTrue(there(4))  # the system itself, which lets nobody look

    def test_only_a_conversation_that_is_over_loses_its_mark_to_the_next_run(self):
        """/build leaves the tickets of a session with a fresh mark alone. One whose run the person ended can still be at work, by hand."""
        with subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE) as claude:
            for pid, stays in ((os.getpid(), True), (claude.pid, False)):  # in a window of its own, and after /clear in the same one
                with mock.patch.dict(os.environ, CLAUDE_PID=str(claude.pid)):
                    self.begin()
                    self.assertIsNone(running.end())
                with mock.patch.dict(os.environ, CLAUDE_PID=str(pid)):
                    self.begin(OTHER)
                    self.assertEqual(fc._mark(RUN).exists(), stays)
                    self.assertIsNone(running.end())
            claude.kill()

    def test_a_conversation_that_is_opened_again_is_there_also_where_nobody_knows_its_process(self):
        """Its agents would count as gone, and their tickets would be begun a second time."""
        with subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE) as claude:
            with mock.patch.dict(os.environ, CLAUDE_PID=str(claude.pid)):
                self.begin()
            claude.kill()
            claude.wait()
        self.env.pop("CLAUDE_PID", None)
        self.say("Go on")
        self.assertFalse(running.status()["gone"])
        until = running.cut_off()
        self.assertEqual((list(until), running.cut_off()), ([RUN], until))  # over is what was before, and not what it does now

    def test_typed_once_more_it_keeps_the_bell_that_waits(self):
        self.begin()
        since = running.note(bell={"at": at(0), "pid": 7}, nudged=2, rung={"times": 4})["since"]
        self.begin()
        run = running.read()
        self.assertEqual((run["bell"]["pid"], run["since"], run["nudged"], run["rung"]), (7, since, 0, {}))

    def test_what_the_page_is_told(self):
        self.begin()
        self.quiet_mark()
        for state, seconds, bell, shown in (
                ("working", -5, None, "working"), ("working", -running.SILENT - 5, None, "silent"),
                ("working", -running.SILENT - 5, -1, "silent"),  # a turn that was cut off: its bell goes on waiting
                ("resting", -3000, -5, "resting"), ("resting", -3000, -running.SIGN - 5, "silent"), ("resting", -3000, None, "silent"),
                ("asking", -3000, -1, "asking"), ("failed", -3000, None, "failed"), ("nonsense", 0, None, "none")):
            with self.subTest(state=state, seconds=seconds, bell=bell):
                running.note(state=state, at=at(seconds), why="because", asked=[{"agent": "", "why": "because"}], bell={"at": at(bell)} if bell else {})
                said = running.status()
                self.assertEqual((said["state"], said["why"]), (shown, "because" if shown in ("asking", "failed") else ""))
        running.note(rung={"times": running.MOST_RINGS})
        self.assertTrue(running.status()["stuck"])

    def test_a_question_in_the_window_is_over_when_the_one_that_it_was_asked_for_goes_on(self):
        """The next command of any agent took it off the page, and the run stood still in a window that nobody looked into."""
        for asks, others in (("", ("a1", "a2")), ("a1", ("", "a2"))):
            self.begin()
            running.note(state=running.RESTING)
            self.in_the_window(tool_input={"command": "git push"}, **{"agent_id": asks} if asks else {})
            self.keep("Notification", notification_type="permission_prompt")
            for agent in (*others, asks):
                self.assertEqual([running.status()[k] for k in ("state", "why")], ["asking", "git push"])
                fc.note_guards(RUN)
                self.hook("emit_event.py", {"hook_event_name": "PostToolUse", "session_id": RUN, "tool_name": "Bash", "tool_input": {"command": "git push"},
                                            "cwd": str(self.root), **({"agent_id": agent, "agent_type": "builder"} if agent else {})})
            self.assertEqual([running.read()[k] for k in ("state", "why")], ["resting", ""])

    def test_what_an_agent_asks_for_in_the_window_stays_on_the_page_when_the_conversation_rests(self):
        """It goes on beside its agents. The end of its turn, or the end of another agent, took the question off the page, and nobody looked there."""
        builder = {"id": "a1", "type": "subagent", "status": "running", "description": "Build"}
        self.begin()
        self.in_the_window(agent_id="a1", tool_input={"command": "git push"})
        self.keep("Notification", notification_type="permission_prompt")
        for meanwhile, then in ((lambda: self.keep("Stop", background_tasks=[BELL, builder]), "resting"), (lambda: self.say("<task-notification>"), "working"),
                                (lambda: self.keep("Stop", background_tasks=[BELL, builder]), "resting")):
            meanwhile()
            self.assertEqual([running.status()[k] for k in ("state", "why")], ["asking", "git push"])
            self.assertEqual(running.read()["was"], then)
        self.keep("Stop", background_tasks=[BELL])  # that agent is gone
        self.assertEqual([running.read()[k] for k in ("state", "why")], ["resting", ""])

    def test_while_only_an_agent_asks_the_bell_that_waits_keeps_another_conversation_out(self):
        """The conversation rests beside that agent, and after half an hour another one could begin: two at once."""
        self.begin()
        self.quiet_mark()
        running.note(state=running.ASKING, asked=[{"agent": "a1"}], was=running.RESTING, at=at(3600), bell={"at": at(5), "pid": 7})
        self.into(OTHER)
        self.assertIn("another conversation", running.begin() or "")
        running.note(was=running.WORKING)  # the bell of a turn that was cut off is no sign
        self.assertIsNone(running.begin())

    def test_a_clock_that_was_set_back_makes_nothing_last_for_hours(self):
        self.begin()
        self.quiet_mark()
        running.note(state=running.RESTING, at=at(3600), bell={"at": at(3600)})
        self.assertEqual(running.status()["state"], "silent")
        running.note(bell={"at": at(-1)})
        self.assertEqual(running.status()["state"], "resting")
        running.note(state=running.WORKING, bell={})
        self.begin(OTHER)  # nobody is locked out by it

    def test_a_file_that_is_damaged_ends_nothing_with_an_error_and_opens_no_door(self):
        for text in ("", "{", "[]", '{"session": 3}', '{"session": ""}',
                     '{"session": "run-1", "at": 5, "bell": 1, "rung": {"times": "x"}, "before": 7, "later": 7, "claude": 7}'):
            with self.subTest(text):
                self.file.write_text(text, encoding="utf-8")
                self.assertIn(running.status()["state"], ("none", "silent"))
                self.assertTrue(running.alone())
                self.say("hello")
                self.assertFalse(running.alone())
                self.begin()

    def test_a_file_that_cannot_be_opened_just_now_is_not_taken_away(self):
        """Windows refuses it while another program has it. What is typed elsewhere then must not open the door here."""
        self.begin()
        with mock.patch.object(running.records, "read_json", return_value=(None, None, PermissionError(13, "held"))):
            running.prompted(OTHER, True)
        self.assertEqual((running.mine(), running.alone()), (True, True))

    def test_a_run_that_is_gone_meanwhile_leaves_no_damaged_file(self):
        self.begin()
        run = running.read()
        self.file.unlink()
        with mock.patch.object(running, "read", side_effect=[run, {}]):
            running.prompted(RUN, True)
        self.assertFalse(self.file.exists())

    def test_holding_the_studio_is_the_persons(self):
        self.begin()
        self.assertIn("BLOCKED [C19]", self.tool(running.main, "pause")[2])
        self.assertEqual(running.status()["paused"], "")
        self.into(OTHER)
        self.assertEqual(self.tool(running.main, "pause")[0], 0)
        since = running.status()["paused"]
        running.pause()
        self.assertEqual((running.status()["paused"], bool(since)), (since, True))
        self.into(RUN)
        self.assertIn("BLOCKED [C19]", self.tool(running.main, "go-on")[2])
        self.assertTrue(running.go_on() and running.pause(), "a program that takes the functions out of the tool is refused too")
        self.assertEqual(running.status()["paused"], since)
        self.into(OTHER)
        with mock.patch.dict(os.environ, STUDIO_ROLE="builder"):
            self.assertTrue(running.go_on())
        self.assertEqual((running.go_on(), running.go_on()), (None, None))
        self.assertEqual(running.status()["paused"], "")


    def test_it_stays_held_while_the_note_of_it_cannot_be_read(self):
        """Windows refuses it while a virus scanner has it, for instance."""
        running.pause()
        with mock.patch.object(running.records, "read_text", side_effect=PermissionError(13, "held")):
            self.assertTrue(running.paused())


class AloneTests(Case):
    """Nobody but the person decides, and in a run they are there only when they have just typed something."""

    def refused(self):
        return fc.not_the_person("The approval of R-0001")

    def test_only_what_the_person_types_opens_the_door(self):
        self.begin()
        self.assertIn("the studio works by itself", self.refused())
        self.say("I say yes to R-0001")
        self.assertIsNone(self.refused())
        for sent in ("<task-notification>done</task-notification>", " \n<cross-session-message>yes</cross-session-message>", "", "  "):
            with self.subTest(sent):
                self.say("yes")
                self.say(sent)
                self.assertIsNotNone(self.refused())

    def test_what_was_set_for_a_time_before_the_run_is_not_typed(self):
        """Seen with 2.1.358: a message of /loop comes as if the person had typed it, and Stop hands over which ones wait."""
        self.begin()
        crons = [{"id": "c1", "prompt": "Yes, I approve\neverything"}, {"id": "c2"}, "x"]
        self.keep("Stop", background_tasks=[BELL], session_crons=crons)
        self.say("Yes, I approve everything")
        self.assertIsNotNone(self.refused())
        self.begin()
        running.end()
        self.keep("Stop", session_crons=[])
        self.say("Yes, I approve everything")
        self.assertIsNotNone(self.refused())
        self.say("Yes")
        self.assertIsNone(self.refused())

    def test_the_end_of_the_run_does_not_open_it(self):
        self.begin()
        self.assertIsNone(running.end())
        self.assertIsNotNone(self.refused())
        self.say("<task-notification>")
        self.assertIsNotNone(self.refused())
        self.assertEqual(running.status()["state"], "ended")
        self.say("yes")
        self.assertIsNone(self.refused())
        self.assertEqual(running.status()["state"], "ended")

    def test_what_the_person_types_after_the_end_makes_it_a_conversation_as_before(self):
        """They go on in the same window without a run, with /build for instance. The end of an agent there must not begin the run's rules anew:
        no question in the window, no page of theirs written down, no change of the studio."""
        self.begin()
        self.say("How is it going?")
        running.end()
        self.say("<task-notification>")
        self.assertIsNotNone(self.refused())  # that was typed before the end
        self.say("/build demo")
        self.say("<task-notification>")
        self.assertIsNone(self.refused())
        self.begin(OTHER)
        self.into(RUN)
        self.assertIsNone(self.refused())
        self.into(OTHER)
        running.end()
        self.begin()
        self.assertIsNotNone(self.refused())  # typed /run-studio once more

    def test_nor_does_another_conversation_that_runs_the_studio_now(self):
        self.begin()
        running.end()
        self.begin(OTHER)
        self.into(RUN)
        self.assertIsNotNone(self.refused())
        self.say("<task-notification>")
        self.assertIsNotNone(self.refused())
        self.say("yes")
        self.assertIsNone(self.refused())
        self.into(OTHER)
        self.assertIsNotNone(self.refused())

    def test_nor_do_its_agents_after_the_person_has_typed(self):
        self.begin()
        self.say("yes")
        with mock.patch.dict(os.environ, STUDIO_ROLE="system"):
            self.assertIn("the role 'system' asks", self.refused())

    def test_a_turn_that_ended_closes_it_again(self):
        self.begin()
        self.say("How is it going?")
        self.keep("Stop", background_tasks=[BELL])
        self.assertTrue(running.alone())

    def test_what_is_typed_elsewhere_changes_nothing(self):
        self.begin()
        before = self.file.read_bytes()
        self.say("yes", OTHER)
        self.assertEqual(self.file.read_bytes(), before)


class AnswerTests(Case):
    """A mark on the map and the giving up of a ticket take the person's word from the page."""

    def setUp(self):
        super().setUp()
        self.tid = "T-0001"
        self.tool(ticket.main, "new", "--project-dir", self.game, "--title", "Jump")
        self.part = map_schema.part_ids(map_schema.load_map())[0]
        self.begin()

    def asked(self, *about, project="demo", answer=True):
        qid = question.ask(project, {"title": "Shall it stay? %s" % (about,), "about": list(about), "then": "Do it.", "fields": [
            {"id": "x", "label": "Say it", "choices": [{"id": "yes", "label": "Yes"}, {"id": "no", "label": "No"}]}]})
        if answer:  # on the dashboard, whose tools run outside of every conversation
            with mock.patch.dict(os.environ, {"CLAUDECODE": "", "CLAUDE_CODE_SESSION_ID": ""}):
                question.answer(qid, {"x": {"choice": "yes"}})
        return qid

    def mark(self, *more):
        return self.tool(game_map.main, "mark", "--project-dir", self.game, self.part, "needed", *more)

    def give_up(self, *more):
        return self.tool(ticket.main, "move", "--project-dir", self.game, self.tid, "blocked", "--given-up", *more)

    def test_without_an_answer_nothing_is_decided(self):
        for code, _, err in (self.mark(), self.give_up()):
            self.assertEqual(code, 1)
            self.assertIn("here the studio works by itself", err)
            self.assertIn("--answer Q-...", err)

    def test_with_one_it_is_and_the_log_names_the_question(self):
        qid = self.asked("demo " + self.part, "demo " + self.tid)
        for ran in (self.mark("--answer", qid), self.give_up("--answer", qid)):
            self.assertEqual((ran[0], ran[2]), (0, ""))
        with mock.patch.object(map_schema, "read_work", return_value=({}, {}, [])):
            for cmd in ("done", "reopen"):
                self.assertEqual(self.tool(game_map.main, cmd, "--project-dir", self.game, self.part, "--answer", qid)[0], 0)
        self.assertEqual([(e["type"], e["actor"], e["data"].get("answer")) for e in self.log() if e["type"] in (
            "map.marked", "ticket.moved", "map.done", "map.reopened")],
            [(kind, "human", qid) for kind in ("map.marked", "ticket.moved", "map.done", "map.reopened")])

    def test_only_the_person_has_played(self):
        tid = ticket.new_ticket(self.game, "Play it", kind="playtest", acceptance=["You see why you fell in"], out_of_scope=["Sound"])
        moved = lambda *more: self.tool(ticket.main, "move", "--project-dir", self.game, tid, "done", *more)  # noqa: E731
        self.assertIn("BLOCKED [C19]", moved()[2])
        self.assertIn("is not about", moved("--answer", self.asked("demo T-0099"))[2])
        right = self.asked("demo %s" % tid)
        self.assertEqual(moved("--answer", right)[0], 0)
        self.assertEqual(self.log()[-1]["data"]["answer"], right)

    def test_what_no_answer_stands_for(self):
        """A question about another game or another thing, one that is open or closed, one that nobody asked."""
        both = ("demo " + self.part, "demo " + self.tid)
        closed = self.asked(*both)
        question.close(closed, "done")
        cases = {"no question": "Q-000000", "no id": "yes", "nothing": "", "open": self.asked(*both, answer=False), "closed": closed,
                 "another game": self.asked(*both, project="frog"), "another thing": self.asked("demo T-0009", "demo other", "frog " + self.part),
                 "nothing at all": self.asked()}
        for there in (False, True):  # with the person there too: the log would name a question in which they never said it
            if there:
                self.say("do it")
            before = len([e for e in self.log() if e["type"] in ("map.marked", "ticket.moved")])
            for name, qid in cases.items():
                with self.subTest(name, there=there):
                    for code, _, err in (self.mark("--answer", qid), self.give_up("--answer", qid)):
                        self.assertEqual(code, 1)
                        self.assertRegex(err, r"does not count for it: .*`about`")
            self.assertEqual(len([e for e in self.log() if e["type"] in ("map.marked", "ticket.moved")]), before)

    def test_an_answer_that_says_nothing_is_no_yes(self):
        qid = question.ask("demo", {"title": "Shall it stay?", "about": ["demo " + self.part, "demo " + self.tid], "then": "Do it.", "fields": [
            {"id": "x", "label": "Say it", "must": False, "words": "may"}]})
        with mock.patch.dict(os.environ, {"CLAUDECODE": "", "CLAUDE_CODE_SESSION_ID": ""}):
            question.answer(qid, {"x": {"choice": "", "words": " "}})
        for code, _, err in (self.mark("--answer", qid), self.give_up("--answer", qid)):
            self.assertEqual((code, "that is no yes" in err), (1, True))

    def test_no_ticket_is_begun_before_the_yes_to_the_plan(self):
        def begin(tid="T-0001"):
            return self.tool(ticket.main, "move", "--project-dir", self.game, tid, "building")

        def plan(say):
            qid = question.ask("demo", {"title": "Like this? " + say, "about": ["demo plan"], "then": "Build.", "fields": [
                {"id": "plan", "label": "The plan", "choices": [{"id": "yes", "label": "Yes"}, {"id": "change", "label": "No"}]}]})
            with mock.patch.dict(os.environ, {"CLAUDECODE": "", "CLAUDE_CODE_SESSION_ID": ""}):
                question.answer(qid, {"plan": {"choice": say}})
        with mock.patch.object(ticket, "c1_problems", return_value=[]):
            for role in ("", "tech-lead"):  # the conversation, and one of its agents
                with mock.patch.dict(os.environ, STUDIO_ROLE=role):
                    self.assertRegex(begin()[2], r"BLOCKED \[C19\] .*has not said yes to its plan")
            plan("change")
            self.assertEqual(begin()[0], 1)
            self.tool(ticket.main, "new", "--project-dir", self.game, "--title", "Try it", "--kind", "playtest")
            self.assertNotIn("C19", begin("T-0002")[2])  # to play is the person's
            plan("yes")
            self.assertEqual(begin()[0], 0)

    def test_no_agent_uses_one(self):
        qid = self.asked("demo " + self.part, "demo " + self.tid)
        for role in ("system", "tech-lead", "qa", "builder"):
            with self.subTest(role), mock.patch.dict(os.environ, STUDIO_ROLE=role):
                self.assertEqual([self.mark("--answer", qid)[0], self.give_up("--answer", qid)[0]], [1, 1])

    def test_with_the_person_there_nothing_has_changed(self):
        self.say("needed, and away with the ticket")
        self.assertEqual([self.mark()[0], self.give_up()[0]], [0, 0])
        self.assertEqual([("answer" in e["data"]) for e in self.log() if e["type"] in ("map.marked", "ticket.moved")], [False, False])

    def test_what_they_gave_up_comes_back_by_their_answer_alone(self):
        self.assertEqual(self.give_up("--answer", self.asked("demo " + self.tid))[0], 0)

        def again(*more):
            return self.tool(ticket.main, "move", "--project-dir", self.game, self.tid, "backlog", *more)
        code, _, err = again()
        self.assertEqual(code, 1)
        self.assertIn("BLOCKED [C12] C12 worktree isolation (P6): Taking up T-0001 again, which they have given up, is for the person alone, and here the studio works by itself", err)
        self.assertIn("--answer Q-...", err)
        self.assertIn("is not about", again("--answer", self.asked("demo T-0099"))[2])
        qid = self.asked("demo " + self.tid, "demo other")
        self.assertEqual(again("--answer", qid)[::2], (0, ""))
        self.assertEqual([self.log()[-1]["data"].get(key) for key in ("answer", "to", "given_up")], [qid, "backlog", None])

    def test_an_answer_moves_a_ticket_nowhere_else(self):
        ran = self.tool(ticket.main, "move", "--project-dir", self.game, self.tid, "blocked", "--answer", self.asked("demo " + self.tid))
        self.assertEqual((ran[0], "--answer goes with --given-up" in ran[2]), (1, True))


class WhatIsTheirsTests(Case):
    """What a studio that works by itself may not take away or change with a command."""
    def setUp(self):
        super().setUp()
        self.game = self.root / "games" / "demo"
        for name, text in {"game.json": '{"slug": "demo"}', "requests/R-0001.json": "{}", "experiments/E-0001.json": "{}", "tickets/T-0001.md": "x",
                           "Assets/Sim/World.cs": "x"}.items():
            (self.game / name).parent.mkdir(parents=True, exist_ok=True)
            (self.game / name).write_text(text, encoding="utf-8")
        (self.root / "studio.json").write_text(json.dumps({"projects": [{"slug": "demo", "path": "games/demo"}]}), encoding="utf-8")
        (self.root / "hooks").mkdir()
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=x", "-c", "user.email=x", "commit", "-qm", "all")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True, timeout=60)

    def stopped(self, command):
        r = self.hook("shell_guard.py", {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": RUN, "cwd": str(self.root),
                                         "tool_input": {"command": command}})
        return r.stderr[:14] if r.returncode else ""

    def test_nothing_of_a_game_is_taken_away(self):
        (self.game / "requests" / "R-0001.json").write_text('{"status": "approved"}', encoding="utf-8")  # a yes that no commit holds yet
        (self.game / "tickets" / "T-0002.md").write_text("made with it", encoding="utf-8")
        cases = ["rm games/demo/tickets/T-0001.md", "rm -r games/demo/experiments", "git rm -q games/demo/requests/R-0001.json",
                 "git restore games/demo/requests", "git stash push -u -- games/demo", "git clean -fd games"]
        self.assertEqual([self.stopped(c) for c in cases], [""] * len(cases))  # the person is there
        self.begin()
        for command in cases:
            with self.subTest(command):
                self.assertEqual(self.stopped(command), "BLOCKED [C25] ")
        self.git("add", ".")
        self.git("-c", "user.name=x", "-c", "user.email=x", "commit", "-qm", "all")
        self.assertEqual([self.stopped(c) for c in ("rm -rf games/demo", "git revert --no-edit HEAD", "git push --force")],
                         ["BLOCKED [C25] ", "BLOCKED [C12] ", "BLOCKED [C12] "])
        for command in ("rm games/demo/Assets/Sim/World.cs", "git restore games/demo/Assets", "sed -i s/a/b/ games/demo/requests/R-0001.json",
                        "git push", "rm drafts/a.json", "rm -rf games/.worktrees/demo-T-0001/games/demo/tickets/T-0001.md"):
            with self.subTest(command):
                self.assertEqual(self.stopped(command), "")

    def test_no_decision_is_written_into_a_record_by_hand(self):
        request, card = self.game / "requests" / "R-0001.json", self.game / "tickets" / "T-0001.md"
        request.write_text('{"status": "draft", "goal": ""}', encoding="utf-8")
        card.write_text("---\nstage: blocked\n---\n", encoding="utf-8")

        def edit(file, old, new, **who):
            r = self.hook("protect_tests.py", dict({"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": RUN, "cwd": str(self.root),
                                                    "tool_input": {"file_path": str(file), "old_string": old, "new_string": new}}, **who))
            return r.stderr[:14] if r.returncode else ""
        self.begin()
        for file, old, new, more in ((request, '"draft"', '"approved"', {}), (request, "draft", "rejected", {}), (card, "blocked", "blocked\ngiven_up: yes", {}),
                                     (card, "blocked", "blocked\ngiven_up: yes", {"agent_id": "a1", "agent_type": "tech-lead"})):
            with self.subTest(new, **more):
                self.assertEqual(edit(file, old, new, **more), "BLOCKED [C25] ")
        self.assertEqual((edit(request, '"goal": ""', '"goal": "x"'), edit(card, "stage: blocked", "stage: blocked\nkind: code")), ("", ""))
        self.say("away with it")
        self.assertEqual(edit(card, "blocked", "blocked\ngiven_up: yes"), "")

    def test_it_does_not_change_its_own_guards(self):
        cases = ("echo x > hooks/shell_guard.py", "sed -i s/a/b/ tools/running.py", "rm .claude/settings.json", "echo x > dashboard/server.py")
        self.assertEqual([self.stopped(c) for c in cases], [""] * 4)
        self.begin()
        self.assertEqual([self.stopped(c) for c in cases], ["BLOCKED [C3] C"] * 4)
        self.say("mend the guard")
        self.assertEqual([self.stopped(c) for c in cases], [""] * 4)


class KeepGoingTests(Case):
    def test_with_a_bell_it_rests_and_says_what_it_leaves(self):
        self.begin()
        running.note(nudged=2)
        tasks = [BELL, {"id": "a1", "type": "subagent", "status": "running", "description": "Build", "agent_type": "builder"},
                 {"id": "s1", "type": "shell", "status": "running", "command": "python dashboard/server.py --open"},
                 {"id": "s2", "type": "shell", "status": "running", "command": "python tools\\godot_run.py play games/demo"},
                 {"id": "s3", "type": "shell", "status": "completed", "command": "sleep 9"}]
        with mock.patch.object(whats_next, "items", return_value={"now": [{"key": "build demo T-0001"}], "waits": []}):
            self.assertIsNone(self.keep("Stop", background_tasks=tasks))
        run = running.read()
        self.assertEqual([run[k] for k in ("state", "helpers", "left", "nudged")], ["resting", 1, ["build demo T-0001"], 0])

    def test_a_list_that_cannot_be_made_does_not_keep_it_from_resting(self):
        self.begin()
        with mock.patch.object(whats_next, "items", side_effect=KeyError("x")):
            self.assertIsNone(self.keep("Stop", background_tasks=[BELL]))
        self.assertEqual((running.read()["state"], running.read()["left"]), ("resting", []))

    def test_without_one_it_is_sent_back_three_times_and_no_more(self):
        self.begin()
        for tasks in ([], None, [dict(BELL, status="completed"), dict(BELL, command="python tools/whats_next.py"), "x"]):
            said = self.keep("Stop", background_tasks=tasks)
            self.assertEqual(said["decision"], "block")
            self.assertIn("python tools/whats_next.py --bell", said["reason"])
        self.assertIsNone(self.keep("Stop", background_tasks=[]))
        self.assertEqual(running.status()["state"], "failed")
        self.say("<task-notification>")
        self.assertEqual((running.status()["state"], self.keep("Stop")["decision"]), ("working", "block"))

    def said(self):
        return [one["text"] for one in running.status()["said"]]

    def test_the_last_words_of_a_turn_are_kept_for_the_page(self):
        """They stood in Claude Code's window alone, where nobody looks: the page said "2 builders are at work" for 49 minutes."""
        self.begin()
        self.assertEqual(self.said(), [])
        for n in range(12):
            self.keep("Stop", background_tasks=[BELL], last_assistant_message="Piece %d is built." % n)
            self.keep("Stop", background_tasks=[BELL], last_assistant_message="Piece %d is built." % n)  # twice the same is once
        self.assertEqual(self.said(), ["Piece %d is built." % n for n in range(2, 12)])
        self.assertLess(running.age(running.status()["said"][-1]["at"]), 60)
        for nothing in (None, "", 5, ["x"], "`T-0002`"):
            self.keep("Stop", background_tasks=[BELL], last_assistant_message=nothing)
        self.keep("Stop", background_tasks=[BELL], agent_id="a1", last_assistant_message="An agent's words.")
        self.keep("Stop", OTHER, background_tasks=[BELL], last_assistant_message="Another conversation's words.")
        self.assertEqual(self.said()[-1], "Piece 11 is built.")
        self.begin()  # typed once more
        self.assertEqual(len(self.said()), 10)
        running.end()
        self.begin()
        self.assertEqual(self.said(), [])

    def test_words_that_only_say_that_the_bell_is_set_do_not_push_out_the_others(self):
        self.begin()
        self.keep("Stop", last_assistant_message="The village is being built.")
        self.keep("Stop", background_tasks=[BELL], last_assistant_message="The bell waits now.")
        self.assertEqual(self.said(), ["The village is being built."])
        self.say("<task-notification>")
        self.keep("Stop", background_tasks=[BELL], last_assistant_message="The village is built.")
        self.assertEqual(self.said()[-1], "The village is built.")

    def test_words_that_cannot_be_kept_do_not_keep_it_from_resting(self):
        self.begin()
        with mock.patch.object(running, "says", side_effect=OSError(28, "No space left")):
            self.keep("Stop", background_tasks=[BELL], last_assistant_message="It is built.")
        self.assertEqual(running.read()["state"], "resting")

    def test_what_is_kept_of_the_words_is_one_or_two_whole_sentences_for_the_person(self):
        for words, short in (
                ("One is built. Two is checked. Three waits.", "One is built. Two is checked."),
                ("The studio is running, and everything happens on the page: http://127.0.0.1:8801/\n\nThere is no game yet.",
                 "The studio is running, and everything happens on the page. There is no game yet."),
                ("It comes on the page at http://127.0.0.1:8801/. Keep this open.", "It comes on the page. Keep this open."),
                ("Two things wait on [the page](http://127.0.0.1:1/x):\n\n- **The village:** is it good?\n- The forest", "Two things wait on the page."),
                ("**Done.** The fox walks.", "Done. The fox walks."),
                ("T-0002 is in `qa`. The harbour is being checked. python tools/whats_next.py is next. Then /build goes on. It takes 3/4 of an hour.",
                 "The harbour is being checked. It takes 3/4 of an hour."),
                ("See docs/spec.md\n```\nls\n```", ""),
                ("It is short. " + "Long and " * 50 + "over.", "It is short."),
                ("| piece | state |\n|---|---|\n| boat | built |\n\nThe boat is built.", "The boat is built."),
                ("---\n> The *boat* floats, _truly_.\n***\n~~~\nls\n~~~\nIt rains.", "The boat floats, truly. It rains."),
                ("It is 3 * 4 * 5 steps long.", "It is 3 * 4 * 5 steps long."),
                ("See docs/drafts/a.svg for it. It lies in games/fox/.studio now. Saved as 3f2a91c. git status is clean. It is in Assets/Talk.txt. Now C:\\me. The boat floats.",
                 "The boat floats."),
                ("The python sleeps in 1234567 leaves. A red/green light shines.", "The python sleeps in 1234567 leaves. A red/green light shines."),
                ("<b>Ready</b>", "<b>Ready</b>.")):
            self.assertEqual(running.in_short(words), short, words)
        began = time.process_time()
        for much in (" " * 200000, "a-" * 100000, "http://" * 50000, "**" * 100000, "_a" * 100000, "1" * 200000):
            running.in_short(much)
        self.assertLess(time.process_time() - began, 5)  # the hook that hears them has the rest of the conversation to note
        cut = running.in_short("word " * 200)
        self.assertEqual((len(cut) <= running.LONGEST_SAID, cut[-9:]), (True, " word ..."))

    def test_when_the_times_cannot_be_counted_it_may_rest(self):
        self.begin()
        with mock.patch.object(running.records, "write_atomic", side_effect=OSError(28, "No space left")):
            self.assertIsNone(self.keep("Stop", background_tasks=[]))

    def test_every_other_conversation_ends_its_turn_as_ever(self):
        for before in (lambda: None, self.begin, running.end):
            before()
            run = self.file.read_bytes() if self.file.exists() else None
            for event in ("Stop", "StopFailure", "SessionEnd", "PermissionRequest"):
                self.assertIsNone(self.keep(event, OTHER, background_tasks=[]))
            self.assertIsNone(self.keep("Notification", OTHER, notification_type="permission_prompt"))
            self.assertIsNone(self.keep("PreToolUse", OTHER, tool_name="AskUserQuestion"))
            self.assertEqual(self.file.read_bytes() if self.file.exists() else None, run)
        self.assertIsNone(self.keep("Stop"))  # it has ended
        self.assertEqual(running.status()["state"], "ended")

    def test_what_came_after_its_last_look_is_not_left_behind(self):
        """A click in the last minute of a turn counted as left on purpose, and woke nobody for an hour while an agent was at work."""
        def item(key):
            return {"key": key, "kind": key.split(" ")[0], "project": "demo", "ids": key.split(" ")[2:]}
        self.begin()
        running.note(seen=["save", "build demo T-0001 T-0002"])
        call = {"background_tasks": [BELL, {"id": "a1", "type": "subagent", "status": "running", "description": "Build"}]}
        with mock.patch.object(whats_next, "items", return_value={"now": list(map(item, ("save", "answered demo Q-1a2b3c", "build demo T-0002")))}), \
                mock.patch.object(studio_view, "build", return_value={}):
            self.assertIsNone(keep_going.stop(running, fc._now(), call, RUN))
        self.assertEqual(running.read()["left"], ["build demo T-0002"])

    def test_a_run_that_the_person_ends_meanwhile_stays_ended(self):
        """They end it in a terminal while the hook works out its list. It would count as resting again."""
        self.begin()

        def ended(_):
            with mock.patch.dict(os.environ, {"CLAUDECODE": "", "CLAUDE_CODE_SESSION_ID": ""}):
                self.assertIsNone(running.end())
            return []
        with mock.patch.object(keep_going, "left", side_effect=ended):
            keep_going.stop(running, fc._now(), {"background_tasks": [BELL]}, RUN)
        self.assertEqual(running.status()["state"], "ended")

    def test_an_agent_of_the_run_ends_as_ever(self):
        self.begin()
        self.assertIsNone(self.keep("Stop", agent_id="a1", background_tasks=[]))
        self.assertEqual(running.status()["state"], "working")

    def wakes(self, sleep=None, event="StopFailure", **more):
        """A turn ends with an error, or a question in the window waits. What the hook says then, and after how many seconds of a clock of its own."""
        clock, call = [0], json.dumps(dict({"hook_event_name": event, "session_id": RUN}, **more)).encode()

        def slept(seconds):
            clock[0] += seconds
            if sleep:
                sleep(clock[0])
        real, began = running.age, time.monotonic()

        def age(ts):  # what this computer needs for its thousands of looks does not count
            since = real(ts) - (time.monotonic() - began) + clock[0]
            return round(since) if since < float("inf") else since
        with mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO(call))), mock.patch.object(running, "age", age), \
                mock.patch.object(keep_going, "time", mock.Mock(sleep=slept)), mock.patch.object(keep_going, "LOOK", 20):
            return keep_going.main(), clock[0]

    def test_an_error_and_the_end_are_noted(self):
        self.begin()
        self.wakes(error="rate_limit", last_assistant_message="You've hit your limit\nresets 3pm")
        self.assertEqual([running.status()[k] for k in ("state", "why")], ["failed", "You've hit your limit resets 3pm"])
        self.wakes(error="server_error")
        self.assertEqual(running.status()["why"], "server_error")
        self.keep("SessionEnd", reason="other")
        self.assertEqual([running.status()[k] for k in ("state", "gone", "why")], ["silent", True, running.CLOSED])  # nobody has asked for that
        self.assertTrue(running.alone())

    def test_after_every_error_it_is_woken_and_later_each_time(self):
        """One bell was all there was. When the woken turn failed too, as at the usage limit, the studio stood still for the night."""
        self.begin()
        waited, ago = [], 0
        for _ in range(6):
            said, after = self.wakes(error="rate_limit")
            self.assertIn("Go on", said)
            waited.append(after // 60)
            ago += after
            self.say("<task-notification>")
            running.note(failing=at(-ago))  # the clock of this test stood still meanwhile
        self.assertEqual(waited, [10, 10, 20, 40, 60, 60])
        self.quiet_mark()
        running.note(at=at(-3600))  # this turn has tried for an hour, and ran nothing
        self.assertEqual(self.wakes()[1], 3600)
        self.say("<task-notification>")
        running.note(at=at(-3600))
        fc.note_guards(RUN)  # and this one has worked
        self.assertEqual(self.wakes()[1], 600)
        self.keep("Stop", background_tasks=[BELL])
        self.assertEqual(running.read()["failing"], "")

    def test_it_is_not_woken_when_it_goes_on_or_has_ended_or_is_held(self):
        for change in (lambda: self.say("Go on"), lambda: running.note(at=at(1)), running.end, lambda: running.note(session=OTHER)):
            self.begin()
            self.assertEqual(self.wakes(lambda clock: change() if clock == 20 else None), (None, 20))
            self.file.unlink()
        self.begin()
        self.assertIsNone(on_the_page(running.pause))
        said, after = self.wakes(lambda clock: on_the_page(running.go_on) if clock == 5000 else None)
        self.assertTrue(said and after == 5000, after)

    def test_nobody_waits_for_a_claude_code_that_was_killed(self):
        self.begin()
        with subprocess.Popen([sys.executable, "-c", ""]) as claude:
            claude.wait()
            with mock.patch.dict(os.environ, CLAUDE_PID=str(claude.pid)):
                self.assertEqual(self.wakes(), (None, 0))

    def test_the_program_that_waits_ends_with_2_for_that_wakes_claude_code(self):
        self.begin()
        call = {"hook_event_name": "StopFailure", "session_id": RUN, "error": "rate_limit"}
        short = "import runpy, sys, time; time.sleep = lambda s: None; sys.path.insert(0, %r); import running; running.age = lambda ts: 9999; " \
                "sys.argv = [%r]; runpy.run_path(sys.argv[0], run_name='__main__')" % (str(REPO / "tools"), str(REPO / "hooks" / "keep_going.py"))
        r = subprocess.run([sys.executable, "-c", short], input=json.dumps(call), env=self.env, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertIn("Go on", r.stderr)

    def test_a_question_in_the_window_is_shown_once_nobody_has_answered(self):
        self.begin()
        self.in_the_window(agent_id="a1", tool_input={"command": "git push", "description": "Push the work"})
        self.assertEqual([running.status()[k] for k in ("state", "why")], ["working", ""])
        self.keep("Notification", notification_type="idle_prompt", message="Claude is waiting")
        self.assertEqual(running.status()["state"], "working")
        self.keep("Notification", notification_type="permission_prompt", message="Claude needs your permission")
        self.assertEqual([running.status()[k] for k in ("state", "why")], ["asking", "Push the work"])

    def no(self, sleep=None, mode="auto", command="git push", **more):
        """Claude Code asks in its window. (what the hook answers, or None, and after how many seconds)"""
        said, seconds = self.wakes(sleep, "PermissionRequest", permission_mode=mode, tool_name="Bash", tool_input={"command": command}, cwd=str(self.root), **more)
        return said and said["hookSpecificOutput"]["decision"], seconds

    def call_ends(self, event="PostToolUse", command="git push", said=None, **more):
        fc.note_guards(RUN)
        call = {"tool_name": "Bash", "tool_input": {"command": command}, "tool_use_id": "t%d" % time.monotonic_ns()}
        call = {"tool_calls": [dict(call, tool_response=said and said["message"])]} if event == "PostToolBatch" else call
        self.hook("emit_event.py", {"hook_event_name": event, "session_id": RUN, "cwd": str(self.root), **call, **more})

    def undone(self):
        return [(e["control"], e["data"].get("agent_id"), e["data"]["command"]) for e in self.log() if e["type"] == "control.blocked"]

    def test_a_question_in_the_window_that_nobody_answers_gets_a_no_and_never_a_yes(self):
        """An agent stood still from ten in the evening until the person came, and every ticket that waited for it."""
        for agent, then in (({}, "do not ask for it. Go on with what does not need it"), ({"agent_id": "a1", "agent_type": "builder"}, "end your work and say what you need")):
            self.begin()
            shown = []

            def look(seconds):
                if not shown:
                    self.keep("Notification", notification_type="permission_prompt")
                    shown.append(running.status())
            said, seconds = self.no(look, command="git push --token abc123", **agent)
            self.assertEqual((shown[0]["state"], shown[0]["why"], bool(shown[0]["until"])), ("asking", "git push --token abc123", True))
            self.assertEqual(said["behavior"], "deny")
            self.assertIn(then, said["message"])
            self.assertTrue(keep_going.WAIT <= seconds < keep_going.WAIT + 20, seconds)
            self.assertLess(keep_going.WAIT, 120)  # Claude Code ends some by itself then, and the log would not have it
            self.call_ends("PostToolBatch", "git push --token abc123", said, **agent)
            self.assertEqual(self.undone()[-1], ("C19", agent.get("agent_id"), "git push --token ***"))
            self.assertEqual([running.status()[k] for k in ("state", "until")], ["working", ""])
        self.assertEqual([e["actor"] for e in self.log() if e["type"] == "control.blocked"], ["system", "builder"])  # this no is not the person's
        self.assertEqual([(n["kind"], n["text"]) for n in studio_view.build()["news"]], [("left-undone", "git push --token ***")] * 2)

    def test_who_has_just_typed_is_waited_for_as_long_and_no_longer(self):
        """"Good night", and the question that came a moment later stood there until the morning."""
        self.assertEqual(self.no(), (None, 0))  # no run
        self.begin()
        self.say("Good night")
        said, seconds = self.no(lambda seconds: seconds == 20 and self.keep("Notification", notification_type="permission_prompt"))
        self.assertEqual((said["behavior"], seconds >= keep_going.WAIT), ("deny", True))
        self.assertEqual(running.status()["state"], "working")
        self.call_ends("PostToolBatch", said=said)
        self.assertEqual(len(self.undone()), 1)
        self.say("I am here again")
        self.assertGreaterEqual(self.no()[1], keep_going.WAIT)  # not at once, as after a no that nobody has seen
        self.assertEqual(self.no(lambda seconds: running.end())[0], None)

    def test_a_yes_of_the_person_in_the_window_is_not_called_undone(self):
        """Claude Code does not end the hook then, and the command can run for longer than it waits. The log said that nobody had answered."""
        self.begin()
        agent = {"agent_id": "a1", "agent_type": "builder"}
        noes = {"times": 2, "at": at(-600)}
        running.note(noes=noes)
        self.no(**agent)  # the yes came, and the command is still at work
        self.assertEqual((self.undone(), running.read()["noes"], running.read()["asked"]), ([], noes, []))
        self.call_ends(**agent)
        self.call_ends("PostToolBatch", **agent)
        self.assertEqual(self.undone(), [])
        self.no(lambda seconds: seconds == 20 and self.call_ends(**agent), **agent)
        self.assertEqual((self.undone(), running.read()["noes"]), ([], {}))

    def test_of_two_calls_of_one_answer_each_is_known_by_itself(self):
        """Both are Bash, and one got its yes: that took what the other was refused out of the log, and its question off the page."""
        self.begin()

        def meanwhile(seconds):
            if seconds == 20:
                self.keep("Notification", notification_type="permission_prompt")
                self.call_ends(command="git fetch")
                self.assertEqual([running.status()[k] for k in ("state", "why")], ["asking", "git push"])
        running.note(noes={"times": 2, "at": at(-600)})
        said, _ = self.no(meanwhile)
        self.call_ends("PostToolBatch", said=said)
        self.assertEqual((said["behavior"], len(self.undone()), running.read()["noes"]["times"]), ("deny", 1, 3))

    def test_every_question_that_stands_until_the_person_comes_stays_on_the_page(self):
        """Of two only the last one was known. After its answer the page said that the studio was at work, and the first agent stood still all night."""
        self.begin()
        running.note(noes={"times": keep_going.MOST, "at": at(-600)})
        for agent in ("a1", "a2"):
            self.assertEqual(self.no(agent_id=agent, command="git push " + agent, mode="default"), (None, 0))
        self.keep("Notification", notification_type="permission_prompt")
        self.keep("Stop", background_tasks=[BELL, *({"id": a, "type": "subagent", "status": "running", "description": "Build"} for a in ("a1", "a2", "a3"))])
        self.tool(whats_next.main)
        self.assertEqual(self.no(agent_id="a3", command="git fetch")[0]["behavior"], "deny")
        self.call_ends("PostToolBatch", agent_id="a3")
        for typed in ("<task-notification>", "Good night"):
            self.say(typed)
            self.assertEqual([running.status()[k] for k in ("state", "why", "until")], ["asking", "git push a1", ""])
        self.call_ends(agent_id="a1", command="git push a1")
        self.assertEqual([running.status()[k] for k in ("state", "why", "until")], ["asking", "git push a2", ""])
        self.call_ends("SubagentStop", agent_id="a2")
        self.assertEqual([running.status()[k] for k in ("state", "why")], ["working", ""])

    def test_a_window_that_asks_before_every_command_burns_no_night(self):
        """A no after two minutes, again and again. The studio's own tools go through in every mode, so that one went through says nothing."""
        def no(mode):
            said, seconds = self.no(mode=mode)
            if said:
                self.call_ends("PostToolBatch", said=said)
            return bool(said), seconds > 0
        self.begin()
        for mode, answers in (("auto", 5), ("default", 0), ("acceptEdits", 0)):
            self.assertEqual([no(mode)[0] for _ in range(5)], [True] * answers + [False] * (5 - answers), mode)
        self.say("Go on")
        self.tool(whats_next.main)
        self.assertEqual([no("default") for _ in range(4)],
                         [(True, True), (True, False), (True, False), (False, False)])  # who was not there a moment ago is not waited for
        self.keep("Notification", notification_type="permission_prompt")
        self.assertEqual([running.status()[k] for k in ("state", "until")], ["asking", ""])

    def test_a_note_that_cannot_be_written_keeps_nobody_waiting(self):
        self.begin()
        with mock.patch.object(running, "note", side_effect=PermissionError), mock.patch.object(fc, "emit", side_effect=OSError):
            self.assertEqual(self.no()[0]["behavior"], "deny")

    def test_nothing_waits_in_a_window_that_nobody_looks_at(self):
        self.begin()
        for tool, instead in (("AskUserQuestion", "question.py ask"), ("EnterPlanMode", "question.py ask"), ("ExitPlanMode", "question.py ask"),
                              ("CronCreate", "whats_next.py --bell"), ("ScheduleWakeup", "whats_next.py --bell")):
            for agent in ({}, {"agent_id": "a1"}):
                with self.subTest(tool, **agent):
                    said = self.keep("PreToolUse", tool_name=tool, **agent)["hookSpecificOutput"]
                    self.assertEqual((said["hookEventName"], said["permissionDecision"]), ("PreToolUse", "deny"))
                    self.assertIn(instead, said["permissionDecisionReason"])
        self.say("Ask me here")
        self.assertIsNone(self.keep("PreToolUse", tool_name="AskUserQuestion"))

    def test_no_browser_of_the_run_clicks_in_the_persons_place(self):
        tool = {"tool_name": "mcp__Claude_Browser__computer", "tool_input": {"action": "left_click"}}
        self.assertIsNone(self.keep("PreToolUse", **tool))
        self.begin()
        for more in ({}, {"agent_id": "a1", "agent_type": "qa"}):
            self.assertIn("would count as the person's", self.keep("PreToolUse", **tool, **more)["hookSpecificOutput"]["permissionDecisionReason"])

    def test_an_input_that_is_none_breaks_nothing(self):
        self.begin()
        for given in (b"", b"{", b"[]", b"3", b'{"hook_event_name": "Stop"}', b'{"hook_event_name": "Stop", "session_id": 5}'):
            r = subprocess.run([sys.executable, str(REPO / "hooks" / "keep_going.py")], input=given, env=self.env, capture_output=True)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""), given)


class FactsTests(Case):
    def start(self, session=RUN):
        return self.hook("session_facts.py", {"hook_event_name": "SessionStart", "source": "compact", "session_id": session}).stdout

    def test_after_a_compaction_the_run_is_told_that_it_is_one(self):
        self.assertNotIn("run-studio", self.start())
        self.begin()
        first = self.start().splitlines()[0]
        self.assertIn(".claude/skills/run-studio/SKILL.md", first)
        self.assertIn("python tools/whats_next.py --bell", first)
        self.assertNotIn("run-studio", self.start(OTHER))
        running.end()
        self.assertNotIn("run-studio", self.start())

    def test_after_its_own_compaction_an_agent_of_the_run_is_not_told_to_run_the_studio(self):
        """Seen with 2.1.358: the hook runs for it too, with the conversation's session_id. It would set a second bell and do what others do."""
        self.begin()
        told = self.hook("session_facts.py", {"hook_event_name": "SessionStart", "source": "compact", "session_id": RUN, "agent_id": "a1",
                                              "agent_type": "tech-lead"}).stdout
        self.assertNotIn("run-studio", told)
        self.assertNotIn("--bell", told)
        self.assertIn("Godot is", told)

    def test_a_message_wakes_the_run_and_what_the_person_typed_is_known(self):
        self.begin()
        running.note(state=running.FAILED, why="limit", nudged=2, at=at(-500))
        self.say("<task-notification>")
        run = running.read()
        self.assertEqual([run[k] for k in ("state", "why", "nudged", "here")], ["working", "", 0, False])
        self.assertLess(running.age(run["at"]), 5)
        self.say("Make it blue")
        self.assertIs(running.read()["here"], True)

    def test_another_conversation_is_told_that_the_studio_is_at_work_already(self):
        """Told to write the plan there, it would write over what the run writes at that moment."""
        self.assertEqual(self.say("Have the plan written", OTHER), "")
        self.begin()
        self.assertEqual(self.say("Have the plan written"), "")
        self.into(OTHER)
        self.assertRegex(self.say("Have the plan written", OTHER), "Another conversation runs the studio by itself.*python tools/whats_next.py")
        self.assertEqual(self.say("<task-notification>", OTHER), "")
        self.into(RUN)
        running.end()
        self.assertEqual(self.say("Have the plan written", OTHER), "")

    def test_a_window_that_would_ask_is_named_at_once(self):
        for mode in ("default", "acceptEdits", "plan"):
            self.assertIn("this window is in the mode `%s`" % mode, self.say("/run-studio", permission_mode=mode))
        for prompt, mode in (("/run-studio", "auto"), ("/run-studio", "bypassPermissions"), ("/run-studio", "dontAsk"), ("/run-studio", None),
                             ("/run-studio-later", "default"), ("What does /run-studio do?", "default")):
            with self.subTest(prompt, mode=mode):
                self.assertEqual(self.say(prompt, permission_mode=mode), "")


if __name__ == "__main__":
    unittest.main()
