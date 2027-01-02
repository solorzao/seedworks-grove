"""Tests for the computer that does not fall asleep while the studio works by itself (C19): tools/awake.py, `running.py awake` and the page."""
import contextlib
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from studio_case import REPO, Base, a_run, on_the_page
from test_b_server import TellBase, server
from test_p_page_run import PageCase, RUN
import awake
import factory_common as fc
import running
import studio_events
import studio_view

sys.path.insert(0, str(REPO / "hooks"))
import keep_going  # noqa: E402

WINDOWS, MAC = os.name == "nt", sys.platform == "darwin"


class Pretended:
    """A system that says yes, or no."""
    def __init__(self, yes=True):
        self.yes, self.on, self.by = yes, False, set()

    def hold(self):
        self.by.add(threading.get_ident())
        self.on = self.yes
        return self.yes

    def let_go(self):
        self.by.add(threading.get_ident())
        self.on = False


def status(state="working", **more):
    return dict({"state": state, "at": fc._now(), "paused": "", "gone": False, "stuck": False, "until": ""}, **more)


class RealTests(unittest.TestCase):
    """What the system of this computer says. On GitHub's Windows and Mac that is the real yes."""
    def ours(self):
        said = subprocess.run(["ps", "-A", "-o", "ppid=,command="], capture_output=True, text=True).stdout.splitlines()
        return [line for line in said if line.split()[:1] == [str(os.getpid())] and ("caffeinate" in line or "inhibit" in line)]

    def test_the_system_says_yes_or_the_studio_says_that_it_cannot_and_nothing_is_left_behind(self):
        hold = awake.Hold()
        self.addCleanup(hold.let_go)
        try:
            yes = hold.hold()
            if WINDOWS:
                import ctypes
                ask = ctypes.WinDLL("kernel32").SetThreadExecutionState
                ask.argtypes, ask.restype = [ctypes.c_uint], ctypes.c_uint
                self.assertTrue(yes)
                self.assertEqual(ask(0x80000001), 0x80000001, "so it stood for this thread")
                hold.let_go()
                self.assertEqual(ask(0x80000000), 0x80000000, "and it is taken back")
                return
            if MAC:
                self.assertTrue(yes)
            self.assertEqual(len(self.ours()), int(yes))
            if yes:
                self.assertTrue(hold.hold(), "asked again it is the same program")
                self.assertEqual(len(self.ours()), 1)
        finally:
            hold.let_go()
        if not WINDOWS:
            self.assertEqual(self.ours(), [])

    @unittest.skipIf(WINDOWS, "there it is the thread's, and goes with it")
    def test_what_holds_ends_with_a_program_that_is_ended_hard(self):
        code = "import awake, time; h = awake.Hold(); print(h.hold() and h.program.pid, flush=True); time.sleep(60)"
        fake = "" if MAC else "awake._inhibitors = lambda: [awake.HERE]; "  # the same pipe, where no system says yes
        proc = subprocess.Popen([sys.executable, "-c", code.replace("h = ", fake + "h = ")], cwd=REPO / "tools", stdout=subprocess.PIPE, text=True)
        self.addCleanup(proc.stdout.close)
        pid = int(proc.stdout.readline())
        os.kill(pid, 0)
        proc.kill()
        proc.wait()
        ends = time.monotonic() + 10
        while time.monotonic() < ends:
            state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
            if not state or state.startswith("Z"):
                return
            time.sleep(0.05)
        os.kill(pid, 9)
        self.fail("it goes on without the studio")

    def test_a_computer_says_whether_it_runs_on_battery_and_how_long_it_has_slept(self):
        self.assertIn(awake.on_battery(), (True, False))
        before, after = awake.asleep_so_far(), awake.asleep_so_far()
        self.assertIsInstance(before, float)
        self.assertGreater(before, -1)
        self.assertLess(abs(after - before), 1)

    def test_a_linux_computer_runs_on_battery_when_nothing_else_feeds_it(self):
        import tempfile
        mouse = {"type": "Battery", "scope": "Device", "status": "Discharging"}
        for supplies, says in (({}, False), ({"m": mouse}, False), ({"B": {"type": "Battery", "status": "Discharging"}, "AC": {"type": "Mains", "online": "0"}}, True),
                               ({"B": {"type": "Battery", "status": "Discharging"}, "AC": {"type": "Mains", "online": "1"}}, False), ({"B": {"type": "Battery", "status": "Full"}}, False)):
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(awake, "SUPPLIES", Path(folder)), mock.patch.object(awake.os, "name", "posix"), \
                    mock.patch.object(awake.sys, "platform", "linux"):
                for name, files in supplies.items():
                    os.mkdir(os.path.join(folder, name))
                    for file, text in files.items():
                        with open(os.path.join(folder, name, file), "w", encoding="ascii") as out:
                            out.write(text + "\n")
                self.assertIs(awake.on_battery(), says, supplies)


@unittest.skipIf(WINDOWS or MAC, "there nobody has to be tried")
class HoldTests(unittest.TestCase):
    def test_who_is_asked_hangs_on_the_desktop_and_a_linux_inside_of_windows_asks_nobody(self):
        for release, desktop, asked in (("6.1", "ubuntu:GNOME", ["gnome-session-inhibit", "systemd-inhibit", "systemd-inhibit"]), ("6.1", "KDE", ["systemd-inhibit"] * 2),
                                        ("5.15.1-microsoft-standard-WSL2", "", [])):
            with mock.patch.object(awake.platform, "release", return_value=release), mock.patch.dict(os.environ, XDG_CURRENT_DESKTOP=desktop):
                self.assertEqual([command[0] for command in awake._inhibitors()], asked)

    def test_the_first_one_that_works_holds_and_one_that_is_missing_or_refused_is_passed_over(self):
        hold = awake.Hold()
        self.addCleanup(hold.let_go)
        with mock.patch.object(awake, "_inhibitors", lambda: [["no-such-program"], ["false"], awake.HERE]):
            self.assertTrue(hold.hold())
            self.assertEqual(hold.program.args, awake.HERE)
            hold.program.kill()
            hold.program.wait()
            self.assertTrue(hold.hold(), "one that somebody has ended is started again")
        hold.let_go()
        with mock.patch.object(awake, "_inhibitors", lambda: [["no-such-program"], ["false"]]):
            self.assertFalse(hold.hold())
        self.assertIsNone(hold.program)


class GoesOnTests(unittest.TestCase):
    def says(self, run, stands, more=False):
        return awake.goes_on(dict({"session": "s", "state": stands["state"]}, **run), stands, lambda: more)

    def test_nothing_is_held_without_a_run_or_while_the_person_holds_it(self):
        for stands in (status("none"), status("ended"), status(paused=fc._now()), status("silent", gone=True)):
            self.assertIsNone(self.says({}, stands, True), stands)

    def test_it_goes_on_at_work_and_while_it_waits_for_its_limit_and_while_a_question_in_the_window_ends_by_itself(self):
        for run, stands in (({}, status()), ({"failing": running.later(-5 * 3600)}, status("failed")), ({}, status("asking", until=fc._now()))):
            self.assertIs(self.says(run, stands), True, stands)
        for run, stands in (({"failing": running.later(-7 * 3600)}, status("failed")), ({}, status("failed")), ({}, status("silent")), ({}, status("asking", at=running.later(-3600)))):
            self.assertIs(self.says(run, stands), False, stands)

    def test_at_rest_it_hangs_on_what_is_left_and_on_who_is_at_work(self):
        self.assertIs(self.says({}, status("resting"), True), True)
        self.assertIs(self.says({}, status("resting")), False, "only the person can go on")
        self.assertIs(self.says({}, status("resting", stuck=True), True), False)
        for ago, goes in ((60, True), (2 * 3600, False)):
            self.assertIs(self.says({"at": running.later(-ago), "helpers": 1}, status("resting")), goes)
        asks = {"was": "resting", "asked": [{"agent": "a1"}]}
        self.assertIs(self.says(asks, status("asking")), False, "an agent asks, and its bell alone says that it is there")


class KeeperTests(Base):
    def setUp(self):
        super().setUp()
        self.now, self.goes, self.how, self.battery, self.slept = 0, True, "on", False, 0.0
        self.system = Pretended()
        self.keeper = awake.Keeper(lambda: self.goes, lambda: self.how, self.system, lambda: self.now)
        for name, say in (("on_battery", lambda: self.battery), ("asleep_so_far", lambda: self.slept)):
            patched = mock.patch.object(awake, name, say)
            patched.start()
            self.addCleanup(patched.stop)

    def look(self, **now):
        for name, value in now.items():
            setattr(self, name, value)
        self.keeper.look()
        self.assertEqual(self.system.on, self.keeper.state == "holds")
        return self.keeper.state

    def test_it_holds_while_the_studio_goes_on_and_an_hour_after_that(self):
        self.assertEqual(self.look(goes=False), "", "nothing has gone on yet")
        self.assertEqual(self.look(goes=True), "holds")
        self.assertEqual(self.look(goes=False, now=3000), "holds")
        self.assertEqual(self.look(now=4000), "")
        self.assertEqual(self.look(goes=True), "holds")
        self.assertEqual(self.look(goes=None), "", "held or ended, it lets go at once")
        self.assertEqual(self.look(goes=False), "")

    def test_on_battery_it_lets_go_unless_they_want_it_there_too(self):
        self.look()
        self.assertEqual(self.look(battery=True), "battery")
        self.assertEqual(self.look(how="on-battery"), "holds")
        self.assertEqual(self.look(how="on"), "battery")
        self.assertEqual(self.look(battery=False), "holds")

    def test_who_wants_none_of_it_gets_none_and_a_system_that_refuses_is_named(self):
        self.look()
        self.assertEqual(self.look(how="off", battery=True), "off")
        self.system.yes = False
        self.assertEqual(self.look(how="on", battery=False), "cannot")

    def test_the_thread_that_holds_is_the_one_that_lets_go_and_it_hears_of_a_change_at_once(self):
        def until(state):
            ends = time.monotonic() + 5
            while self.keeper.state != state:
                self.assertLess(time.monotonic(), ends)
                time.sleep(0.005)
        self.keeper.start()
        until("holds")
        self.how = "off"
        self.keeper.again.set()
        until("off")
        self.goes, self.how = True, "on"
        self.keeper.again.set()
        until("holds")
        self.keeper.goes = mock.Mock(side_effect=ValueError("half a file"))
        self.keeper.again.set()
        self.keeper.end()
        self.assertEqual((self.keeper.is_alive(), self.system.on, self.keeper.state, self.system.by), (False, False, "", {self.keeper.ident}))

    def test_it_lets_go_when_nobody_can_tell_any_more_how_the_studio_stands(self):
        self.look()
        self.keeper.goes, looks = mock.Mock(side_effect=ValueError("a broken file")), []
        self.keeper.again = mock.Mock(wait=lambda _: looks.append(self.system.on), clear=lambda: setattr(self.keeper, "over", len(looks) == awake.WRONG))
        self.keeper.held.let_go = mock.Mock(side_effect=self.system.let_go)
        self.keeper.run()
        self.assertEqual(looks, [True] * (awake.WRONG - 1) + [False], "one that is only half written changes nothing")

    def test_a_sleep_is_noted_only_when_the_clocks_say_so_and_the_studio_lost_time_by_it(self):
        with a_run():
            self.look()
            self.look(now=9999)
            self.assertIsNone(awake.last_sleep(running.read()), "a gap alone may be a clock that was set")
            self.look(slept=100.0)
            self.assertIsNone(awake.last_sleep(running.read()), "a nap")
            with mock.patch.object(fc, "_now", return_value="2027-01-01T01:12:00.000000Z"):
                self.look()
            with mock.patch.object(fc, "_now", return_value="2027-01-01T07:40:00.000000Z"):
                self.look(slept=23000.0)
            slept = {"from": "2027-01-01T01:12:00.000000Z", "to": "2027-01-01T07:40:00.000000Z"}
            self.assertEqual(awake.last_sleep(running.read()), slept)
            self.look(goes=None)
            self.look(goes=True, slept=50000.0)
            self.assertEqual(awake.last_sleep(running.read()), slept, "the person held it, and nothing was lost")
            self.assertTrue(running.mine())
        self.assertIsNone(awake.last_sleep({"asleep": {"from": "x", "to": 3}}))

    def test_a_sleep_makes_no_run_where_there_is_none(self):
        self.look()
        self.look(slept=23000.0)
        self.assertFalse(running.run_file().exists())


class HookTests(Base):
    def test_the_hook_that_waits_for_the_limit_holds_and_lets_go(self):
        system, seen = Pretended(), []

        def sleeps(_):
            ends = time.monotonic() + 5
            while not system.on and time.monotonic() < ends:
                time.sleep(0.005)
            seen.append(system.on)
            running.note(state="ended")
        real = awake.Keeper
        with a_run(), mock.patch.object(awake, "on_battery", return_value=False), mock.patch.object(awake, "Keeper", lambda goes: real(goes, hold=system)):
            now = fc._now()
            running.note(state=running.FAILED, at=now, failing=now)
            with mock.patch.object(keep_going, "time", mock.Mock(sleep=sleeps)), keep_going.awake(running):
                self.assertIsNone(keep_going.wait(running, "run-1", now, 3600))
        self.assertEqual((seen, system.on), ([True], False))

    def test_it_waits_all_the_same_when_that_goes_wrong(self):
        with mock.patch.object(awake, "Keeper", side_effect=OSError), keep_going.awake(running):
            pass


class TheirsTests(Base):
    def switched(self):
        return [(e["actor"], e["control"], e["data"]) for e in fc.read_log()[0] if e["type"] == "awake.set"]

    def call(self, main, words):
        import io
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(words)
            except SystemExit as e:
                code = e.code
        return code or 0, out.getvalue(), err.getvalue()

    def test_only_the_person_sets_it(self):
        def tries(why):
            for how in running.AWAKE:
                code, _, err = self.call(running.main, ["awake", how])
                self.assertEqual((code, err[:13], self.switched()), (1, "BLOCKED [C19]", []), why)
        for role in ("system", "designer", "tech-lead", "builder", "qa", "producer", "reviewer"):
            with mock.patch.dict(os.environ, STUDIO_ROLE=role):
                tries(role)
        with a_run():
            tries("the conversation of a run")
        for actor in ("human", "qa"):
            self.assertEqual(self.call(studio_events._cli, ["emit", "--type", "awake.set", "--actor", actor, "--summary", "x", "--data", '{"how": "off"}'])[0], 2)
        fc.emit("awake.set", "x", actor="qa", data={"how": "off"})
        for how in ("never", ["off"], None):
            fc.emit("awake.set", "x", actor="human", data={"how": how})
        self.assertEqual(running.awake(), "on")

    def test_it_is_on_until_they_say_otherwise_and_their_word_stands_in_the_log(self):
        self.assertEqual(running.awake(), "on")
        self.assertEqual(self.call(running.main, ["awake", "on"]), (0, "From now on this computer does not fall asleep while the studio works, unless it runs on battery.\n", ""))
        self.assertEqual(self.switched(), [], "so it was")
        for how in ("off", "off", "on-battery"):
            self.assertEqual(self.call(running.main, ["awake", how])[0], 0)
            self.assertEqual(running.awake(), how)
        self.assertEqual(self.switched(), [("human", "C19", {"how": how}) for how in ("off", "on-battery")])
        self.assertTrue(all(studio_view._decided(e) for e in fc.read_log()[0] if e["type"] == "awake.set"), "it waits to be saved")


class ServerTests(TellBase):
    def test_the_button_sets_it_and_only_from_the_page(self):
        for headers in ({"Origin": None}, {"Origin": "http://evil.example"}):
            self.assertEqual((self.tell("run", {"do": "awake-off"}, **headers)[0], running.awake()), (403, "on"))
        for how in ("off", "on-battery", "on"):
            self.assertEqual((self.tell("run", {"do": "awake-" + how}), running.awake()), ((200, {"ok": True}), how))
        self.assertEqual(self.tell("run", {"do": "awake-never"})[0], 400)

    def test_the_page_gets_how_it_stands_and_claims_nothing_that_nobody_holds(self):
        self.assertEqual(self.studio()["awake"], {"how": "on", "state": "", "asleep": None})
        with mock.patch.object(server, "_keeper", mock.Mock(state="cannot")):
            self.assertEqual(self.studio()["awake"]["state"], "cannot")

    def test_the_server_knows_whether_the_studio_goes_on(self):
        self.assertIsNone(server._goes_on())
        with a_run():
            self.assertIs(server._goes_on(), True)
            running.note(state=running.RESTING, bell={"at": fc._now(), "pid": 1})
            with mock.patch.object(server, "_next", return_value=[]), mock.patch.object(studio_view, "build", return_value={"working": [{"quiet": True}]}):
                self.assertIs(server._goes_on(), False)
            with mock.patch.object(server, "_next", return_value=[]), mock.patch.object(studio_view, "build", return_value={"working": [{"quiet": False}]}):
                self.assertIs(server._goes_on(), True)
            on_the_page(running.pause)
            self.assertIsNone(server._goes_on())


class PageTests(PageCase):
    def awake(self, how="on", state="", asleep=None, run=(), **more):
        return self.studio(dict(run), awake={"how": how, "state": state, "asleep": asleep}, plans={"at_once": False, "begun": []}, **more)

    def test_while_the_studio_works_the_page_says_how_it_stands_and_leads_to_the_switch(self):
        cases = (("on", "holds", "This computer does not fall asleep by itself meanwhile."), ("on", "battery", "This computer runs on battery, so it may fall asleep, and the studio with it."),
                 ("on", "cannot", "The studio cannot keep this computer awake"), ("off", "off", "This computer is not kept awake"), ("on", "", None), ("on", "off", None))
        for (how, state, says), (words, leads) in zip(cases, self.ask([self.awake(how, state) for how, state, _ in cases],
                                                                     "const d = drawn('ahead'); return [said(d), !!find(d, 'ahead/awake')];")):
            with self.subTest(how=how, state=state):
                self.assertEqual(leads, says is not None)
                self.assertIn(says or "", words)
                self.assertEqual("computer" in words, says is not None)

    def test_the_switch_stands_beside_that_for_plans_and_says_what_is_so(self):
        code = "sent.length = 0; const d = drawn('plans'), b = find(d, 'awake/battery'); find(d, 'awake/set').on.click({ detail: 0 }); if (b) b.on.click({ detail: 0 }); return [said(d), sent.map(([route, body]) => body.do)];"
        on, off, battery, always, cannot, before = self.ask([self.awake(state="holds"), self.awake("off"), self.awake(state="battery"), self.awake("on-battery", "holds"),
                                                             self.awake(state="cannot"), self.awake()], code)
        self.assertIn("Keep this computer awake", on[0])
        self.assertIn("this computer does not fall asleep, unless it runs on battery", on[0])
        self.assertIn("may fall asleep while the studio works", off[0])
        self.assertIn("Now it runs on battery, so it may", battery[0])
        self.assertIn("does not fall asleep, also on battery", always[0])
        for said in (cannot, before):  # before a run nobody has asked the system yet
            self.assertNotIn("does not fall asleep", said[0])
        self.assertIn("asks this computer not to fall asleep, unless it runs on battery", before[0])
        self.assertIn("six hours", before[0])
        self.assertEqual([said[1] for said in (on, off, battery, always, cannot)], [["awake-off"], ["awake-on"], ["awake-off", "awake-on-battery"], ["awake-off", "awake-on"], ["awake-off"]])
        old = self.studio({}, plans={"at_once": False, "begun": []})
        self.assertNotIn("computer", self.ask([old], "return said(drawn('plans')) + said(drawn('ahead'));")[0], "an older server knows nothing of it")

    def test_in_the_morning_it_says_when_the_computer_slept_and_only_what_is_new(self):
        code = "since = '2026-12-31T%s:00:00.000Z'; came = '2026-12-31T08:00:00.000Z'; firstLook = false; return said([awayWords()].flat(Infinity).filter(Boolean));"
        view = self.awake(asleep={"from": "2026-12-31T01:12:00.000000Z", "to": "2026-12-31T07:40:00.000000Z"}, run=dict(RUN, state="working"), news=[])
        # The page names the day in its own words, and the year as soon as it is another one.
        self.assertRegex(self.ask([view], code % "00")[0], r"This computer was asleep from .{0,24}\b\d\d?:12( AM| PM)? to (.{0,24}, )?\d\d?:40( AM| PM)?, and the studio with it\.")
        later = json.loads(json.dumps(view))
        later["awake"]["asleep"].update({"from": "2026-12-30T01:00:00.000000Z", "to": "2026-12-30T02:00:00.000000Z"})
        self.assertNotIn("asleep", self.ask([later], code % "00")[0])


if __name__ == "__main__":
    unittest.main()
