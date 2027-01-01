"""The computer does not fall asleep while the studio works by itself (tools/running.py, `awake`).

Controls: C19 (whether it does that is the person's to say). Principles: P6 (the person decides).

A computer as it comes out of the box goes to sleep after about half an hour without a key pressed, and the studio with it. So a program
that lives through a run asks the system to stay awake: the dashboard's server, and while the conversation waits for its next try after an
error, such as the usage limit, the hook that waits with it (hooks/keep_going.py), for then nobody starts the server again when it ends.

Only the sleep for want of a key is held off. The screen may go dark, and closing the lid or "Sleep" in the menu do what they always do.
No setting is changed: when the program ends, or is ended hard, the system itself takes back what it was asked for.
  Windows    SetThreadExecutionState. It holds for the thread that asks, so the thread that looks is the one that holds
  Mac        caffeinate, which ends with the program that it is told of
  Linux      an inhibitor of GNOME's or systemd's, which lasts as long as a program that reads from us. Without either the page says so
On battery it holds nothing unless they say so: an empty laptop in the morning is worse than one that slept.

What can go on without the person: see `goes_on`. When only they can go on it holds for WAITS more, so an answer from the phone
still reaches the studio, and then lets go: a night costs electricity. Who answers on the page sits at this computer, and it is awake.

Python stdlib only.
"""
import contextlib
import os
import platform
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_common as fc  # noqa: E402
import records  # noqa: E402
import running  # noqa: E402

LOOK = 30            # seconds from one look to the next
WAITS = 3600         # seconds that it still holds when only the person can go on
LIMIT = 6 * 3600     # seconds that it holds while every turn ends with an error: a usage limit of five hours is over by then
WRONG = 4            # looks that go wrong one after the other, and then it lets go
SLEPT = 300          # seconds of sleep that are worth a word
SUPPLIES = Path("/sys/class/power_supply")
WHY = "The studio works by itself"
HERE = ["sh", "-c", "echo; exec cat"]  # it is started only when the system has said yes, says so with a line, and ends when we do


def _inhibitors():
    """What can hold off the sleep here, the best first: programs that do so until they, or what stands at their end, are over.
    GNOME goes to sleep by its own clock and asks nobody but its own list. A lock of systemd's that is not weak also stops "Sleep" in the
    menu from version 257 on, and an older one does not know the weak one."""
    if sys.platform == "darwin":
        return [["caffeinate", "-i", "-w", str(os.getpid())]]
    if "microsoft" in platform.release().lower():
        return []  # a Linux inside of Windows (WSL): its own lock holds nothing, for it is Windows that goes to sleep
    gnome = [["gnome-session-inhibit", "--inhibit", "suspend", "--reason", WHY, *HERE]] if "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper() else []
    return gnome + [["systemd-inhibit", "--what=idle:sleep", "--mode=" + mode, "--who=Seedworks Grove", "--why=" + WHY, *HERE] for mode in ("block-weak", "block")]


class Hold:
    """Asks the system to stay awake, and takes that back. On Windows both by one and the same thread."""
    def __init__(self):
        self.program = None

    def hold(self):
        """Returns whether the system has said yes."""
        if os.name == "nt":
            return self._windows(0x80000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        if self.program and self.program.poll() is None:
            return True
        self.let_go()
        for command in _inhibitors():
            with contextlib.suppress(OSError):  # there is no such program
                self.program = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
                if self._yes():
                    return True
                self.let_go()
        return False

    def _yes(self):
        if sys.platform != "darwin":
            return self.program.stdout.read(1) != b""
        try:
            self.program.wait(1)  # caffeinate says nothing. It is never refused, and ends at once only when it was started wrongly
        except subprocess.TimeoutExpired:
            return True
        return False

    def let_go(self):
        if os.name == "nt":
            self._windows(0x80000000)
        elif self.program:
            program, self.program = self.program, None
            program.stdin.close()  # `cat` ends by it
            program.terminate()
            program.wait()
            program.stdout.close()

    def _windows(self, state):
        import ctypes
        ask = ctypes.WinDLL("kernel32").SetThreadExecutionState
        ask.argtypes, ask.restype = [ctypes.c_uint], ctypes.c_uint
        return ask(state) != 0


def on_battery():
    """No where nobody can tell: most computers have none."""
    try:
        if os.name == "nt":
            import ctypes
            status = (ctypes.c_ubyte * 12)()  # SYSTEM_POWER_STATUS. Its first byte: 0 on battery, 1 plugged in, 255 not known
            return bool(ctypes.WinDLL("kernel32").GetSystemPowerStatus(status)) and status[0] == 0
        if sys.platform == "darwin":
            return "'Battery Power'" in subprocess.run(["pmset", "-g", "batt"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10).stdout
        batteries = []
        for one in SUPPLIES.glob("*"):
            kind, scope, online, status = (_word(one / name) for name in ("type", "scope", "online", "status"))
            if online == "1" and kind != "Battery":
                return False
            if kind == "Battery" and scope != "Device":  # that one is a mouse's
                batteries.append(status)
        return "Discharging" in batteries
    except (OSError, subprocess.SubprocessError):
        return False


def _word(file):
    try:
        return file.read_text(encoding="ascii", errors="replace").strip()
    except OSError:
        return ""


def asleep_so_far():
    """Seconds that this computer has slept since it was started, None where nobody can tell. Each system has a clock that stands still while it
    sleeps, and one that does not. So nothing is guessed from a gap: it may be a clock that was set, or a program that was held up."""
    try:
        if os.name == "nt":
            import ctypes
            kernel32, awake = ctypes.WinDLL("kernel32"), ctypes.c_ulonglong()
            kernel32.GetTickCount64.restype = ctypes.c_ulonglong
            return kernel32.GetTickCount64() / 1e3 - awake.value / 1e7 if kernel32.QueryUnbiasedInterruptTime(ctypes.byref(awake)) else None
        if sys.platform == "darwin":
            return time.clock_gettime(time.CLOCK_MONOTONIC_RAW) - time.clock_gettime(time.CLOCK_UPTIME_RAW)
        return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)
    except (OSError, AttributeError):
        return None


def goes_on(run, status, more):
    """Can the studio go on without the person just now? None when nothing will, whatever they do on the page: no run, or held, or Claude Code is
    gone. status: running.status(). more(): is there something on the list, or an agent at work? Only asked while the conversation rests."""
    state = status["state"]
    if state in ("none", running.ENDED) or status["paused"] or status["gone"]:
        return None
    if state == running.FAILED:  # it tries again by itself (hooks/keep_going.py)
        return 0 <= running.age(run.get("failing")) < LIMIT
    if state == "silent":
        return False
    if state == running.ASKING and status["until"]:
        return True  # the answer is no in a moment, and then it does without
    if running.rests(run):
        return bool(run.get("helpers") and running.knows_of(run)) or not status["stuck"] and more()
    return running.age(status["at"]) < running.SILENT


class Keeper(threading.Thread):
    """Looks now and then whether the computer has to stay awake, and sees to it, until end().

    goes(): as `goes_on`. how(): the person's word (running.awake).
    state: "holds", "battery" (it would, but runs on battery), "cannot" (this system did not take it), "off" (they want none of it),
    or "" while there is nothing to hold for.
    """
    def __init__(self, goes, how=running.awake, hold=None, clock=time.monotonic):
        super().__init__(daemon=True)
        self.goes, self.how, self.held, self.clock = goes, how, hold or Hold(), clock
        self.state, self.last, self.seen = "", None, None
        self.over, self.again = False, threading.Event()

    def look(self):
        goes = self.goes()
        now = self.clock()
        self.last = None if goes is None else now if goes else self.last
        wanted = self.last is not None and now - self.last < WAITS
        self._slept(wanted)
        how = self.how() if wanted else ""
        state = "" if not wanted else "off" if how == "off" else "battery" if how != "on-battery" and on_battery() else "holds"
        if state != "holds":
            self.held.let_go()
        elif not self.held.hold():
            state = "cannot"
        self.state = state

    def _slept(self, wanted):
        """Note it when the computer slept since the last look, and the studio would have gone on meanwhile."""
        slept, at, before = asleep_so_far(), fc._now(), self.seen
        if before and before[2] and None not in (slept, before[0]) and slept - before[0] > SLEPT:
            who = running.read().get("session")
            with contextlib.suppress(OSError):
                who and running.note(only=who, asleep={"from": before[1], "to": at})
        self.seen = slept, at, wanted

    def run(self):
        wrong = 0
        try:
            while not self.over:
                try:
                    self.look()
                    wrong = 0
                except Exception:  # noqa: BLE001  (a file that is half written, or held by another program: the next look finds it whole)
                    wrong += 1
                if wrong >= WRONG:  # nobody can tell any more whether the studio goes on, or whether they still want it
                    self.held.let_go()
                    self.state = ""
                self.again.wait(LOOK)
                self.again.clear()
        finally:
            self.held.let_go()
            self.state = ""

    def end(self):
        self.over = True
        self.again.set()
        self.join(5)


def last_sleep(run):
    """{"from", "to"} of the last sleep that the studio lost time by, or None."""
    one = run.get("asleep")
    return {k: one[k] for k in ("from", "to")} if isinstance(one, dict) and all(running.age(one.get(k)) < float("inf") for k in ("from", "to")) else None
