"""How a game runs, as the studio measures it: tools/pulse.py. What starts Godot stands in a class of its own."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio_case import GODOT, REPO, Base  # noqa: E402
from test_a_worktree import Repos  # noqa: E402
import factory_common  # noqa: E402
import godot_run  # noqa: E402
import pulse  # noqa: E402
import records  # noqa: E402
import running  # noqa: E402

FIRST = {"pulse": 1, "computer": "A computer", "cores": 8, "card": "A card", "real_card": True, "window": [1920, 1080], "sync": True, "opened": 3.2}


def second(at, **its):
    return {"at": at, "tick": at * 60, "fps": 60.0, "slow": 17.0, "cpu_ms": 3.0, "gpu_ms": 5.0, "rules_ms": 0.4, "cpu": 11, "gpu": 30, "memory": 300, "graphics": 120,
            "draws": 200, "triangles": 50000, "nodes": 210, "garbage": 4, **its}


def line(piece, by="studio", **its):
    return {"at": "2027-01-01T10:00:00.000000Z", "by": by, "piece": piece, "computer": "A computer", "card": "A card", "real_card": True, "seconds": 20, "fps": 300, "low": 200, "cpu_ms": 2.0,
            "gpu_ms": 3.0, "cpu": 10, "gpu": 18, "memory": 300, "graphics": 120, "draws": 200, "triangles": 50000, "disk": {"game": 14.0}, "worst": {"tick": 600, "fps": 250}, **its}


class TestPutTogether(unittest.TestCase):
    def read(self, *rows, first=FIRST, more=""):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "pulse.jsonl"
            file.write_text("".join(json.dumps(row) + "\n" for row in (first, *rows)) + more, encoding="utf-8")
            return pulse.read(file)

    def test_a_second_in_which_nobody_looked_counts_for_nothing(self):
        made = self.read(*(second(n) for n in range(1, 11)), *(second(n, fps=2.0, idle=True) for n in range(11, 30)))
        self.assertEqual((made["seconds"], made["fps"], made["worst"]["fps"]), (9, 60, 60))

    def test_what_was_only_there_for_one_second_is_not_the_most(self):
        made = self.read(*(second(n, draws={5: 9000, 7: 800, 8: 700}.get(n, 200)) for n in range(1, 11)))
        self.assertEqual(made["draws"], 700)

    def test_the_slowest_moment_says_where_and_when(self):
        made = self.read(*(second(n, **({"fps": 21.0, "where": "The harbour"} if n == 6 else {})) for n in range(1, 11)))
        self.assertEqual(made["worst"], {"tick": 360, "fps": 21.0, "where": "The harbour", "draws": 200})

    def test_one_that_does_not_wait_for_the_screen_tells_its_share_for_sixty_pictures(self):
        made = self.read(*(second(n, fps=300.0, gpu=90, cpu=50) for n in range(1, 11)), first={**FIRST, "sync": False})
        self.assertEqual((made["fps"], made["gpu"], made["cpu"]), (300, 18, 10))

    def test_a_line_that_is_half_written_and_a_file_with_nothing_in_it_are_no_trouble(self):
        self.assertEqual(self.read(second(1), second(2), more='{"at": 3, "fp')["seconds"], 2)
        self.assertIsNone(self.read())
        self.assertIsNone(pulse.read("/nowhere/at/all"))

    def test_what_came_before_the_moment_does_not_count(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "pulse.jsonl"
            file.write_text("".join(json.dumps(row) + "\n" for row in (FIRST, *(second(n, draws=999 if n < 10 else 200) for n in range(1, 21)))), encoding="utf-8")
            made = pulse.read(file, 9 * 60)
        self.assertEqual((made["draws"], made["seconds"]), (200, 10))

    def test_what_was_not_measured_is_no_zero(self):
        made = self.read(*(second(n, gpu=None, gpu_ms=None) for n in range(1, 11)))
        self.assertEqual((made["gpu"], made["gpu_ms"]), (None, None))


class TestTheCard(Base):
    def setUp(self):
        super().setUp()
        self.game = self.tmp / "games" / "fox"
        (self.game / "tickets").mkdir(parents=True)
        (self.game / ".studio").mkdir()
        for n, name in enumerate(("The bridge", "The harbour"), 1):
            (self.game / f"tickets/T-000{n}.md").write_text(f"---\nid: T-000{n}\ntitle: {name}\n---\n", encoding="utf-8")

    def card(self, *lines):
        (self.game / pulse.RECORD).write_text("".join(json.dumps(one) + "\n" for one in lines), encoding="utf-8")
        return pulse.card(self.game)

    def test_a_game_that_nobody_has_measured_says_so(self):
        card = pulse.card(self.game)
        self.assertIn("Nobody has measured", card["sentence"])
        self.assertEqual((card["tone"], card["studio"], card["trend"]["fps"]), ("", None, []))

    def test_without_a_graphics_card_nobody_says_how_fast_it_is(self):
        card = self.card(line("T-0001", fps=6, real_card=False, gpu=None))
        self.assertEqual([card["numbers"][n]["value"] for n in ("fps", "cpu", "gpu")], [None] * 3)
        self.assertEqual((card["tone"], card["trend"]["fps"], card["trend"]["draws"][0]["value"]), ("", [], 200))

    def test_a_busy_computer_makes_no_game_slow(self):
        card = self.card(line("T-0001"), line("T-0002", fps=12, busy=True))
        self.assertEqual((card["numbers"]["fps"]["value"], [one["piece"] for one in card["trend"]["fps"]]), (None, ["T-0001"]))
        self.assertNotIn("low", card["sentence"])

    def test_what_a_person_felt_goes_before_what_the_studio_found_out(self):
        card = self.card(line("T-0001", by="play", fps=59.9), line("T-0001"))
        self.assertEqual((card["from"], card["numbers"]["fps"]["value"]), ("play", 59.9))
        card = self.card(line("T-0001", by="play", fps=59.9), line("T-0002"))
        self.assertEqual(card["from"], "studio")

    def test_it_says_with_which_piece_a_game_became_heavier(self):
        card = self.card(line("T-0001"), line("T-0002", draws=900, disk={"game": 15.0}))
        self.assertEqual([(one["number"], one["was"], one["now"], one["name"]) for one in card["heavier"]], [("draws", 200, 900, "The harbour")])
        self.assertEqual(self.card(line("T-0001", draws=10), line("T-0002", draws=40))["heavier"], [])

    def test_a_record_that_somebody_has_spoilt_breaks_no_page(self):
        (self.game / pulse.RECORD).write_text('[]\nnonsense\n{"by": "play"}\n{"by": "studio", "fps": "fast", "disk": 3}\n', encoding="utf-8")
        self.assertEqual(pulse.card(self.game)["tone"], "")


class TestTheDisk(Base):
    def test_what_lies_around_is_no_part_of_the_game(self):
        game = self.tmp / "games" / "fox"
        for name, size in (("Assets/Art/a.png", 300_000), ("Assets/tune.ogg", 200_000), ("Assets/Sim/World.cs", 100_000), ("Assets/Talk.txt", 100_000), (".studio/prepared/x", 5_000_000),
                           (".godot/imported/a", 1_000_000), ("../.worktrees/fox-T-0002/games/fox/a.png", 2_000_000), ("../.worktrees/foxes-T-0002/a.png", 9_000_000)):
            (game / name).parent.mkdir(parents=True, exist_ok=True)
            (game / name).write_bytes(b"x" * size)
        its = pulse.weigh(game)
        self.assertEqual(its, {"game": 0.7, "pictures": 0.3, "sounds": 0.2, "words": 0.1, "code": 0.1, "rest": 0.0, "work": 8.0})


class TestTheRecord(Base):
    def setUp(self):
        super().setUp()
        self.game = self.tmp / "games" / "fox"
        self.game.mkdir(parents=True)

    def test_the_newest_two_hundred_stay_and_the_log_hears_of_each(self):
        made = {name: value for name, value in line(None).items() if name not in ("at", "by", "piece", "disk")}
        (self.game / ".studio").mkdir()
        (self.game / pulse.RECORD).write_text((json.dumps(line("T-0001")) + "\n") * pulse.KEPT, encoding="utf-8")
        pulse.keep(self.game, made, "play", "T-0009")
        kept = pulse.all_of(self.game)
        self.assertEqual((len(kept), kept[-1]["piece"], kept[-1]["by"]), (pulse.KEPT, "T-0009", "play"))
        event = factory_common.read_log()[0][-1]
        self.assertEqual((event["type"], event["ticket"], event["data"]["draws"]), ("pulse.measured", "T-0009", 200))

    def test_an_agent_reads_what_grew_with_which_piece(self):
        (self.game / ".studio").mkdir()
        (self.game / pulse.RECORD).write_text("".join(json.dumps(one) + "\n" for one in (line("T-0001"), line("T-0002", draws=900, real_card=False))), encoding="utf-8")
        said = "\n".join(pulse.told(self.game))
        self.assertIn("Heavier since T-0002", said)
        self.assertIn("900 draws in one frame, and 200 before", said)
        self.assertIn("nobody can say", said)
        self.assertNotIn("Pictures a second", said)
        self.assertIn("the same on every computer: 900 draws, 50,000 triangles", said)
        (self.game / pulse.RECORD).write_text(json.dumps(line("T-0003", draws=None, triangles=None)) + "\n", encoding="utf-8")
        self.assertIn("did not come to the end of the recording", "\n".join(pulse.told(self.game)))

    def test_what_others_took_is_what_the_game_did_not(self):
        self.assertEqual(pulse._others((100.0, 1000.0), (160.0, 1100.0), 20), 40)
        self.assertEqual(pulse._others((100.0, 1000.0), (110.0, 1100.0), 20), 0)
        self.assertIsNone(pulse._others(None, (1.0, 2.0), 20))

    def test_the_clock_of_this_computer_sees_that_somebody_works(self):
        def just_now():  # a Mac that is asked often within a second gives the same numbers again until the second is over
            last, until = pulse._clock(os.getpid()), time.monotonic() + 10
            while (its := pulse._clock(os.getpid()))[1] <= last[1] and time.monotonic() < until:
                pass
            return its
        one, worked, began = just_now(), time.process_time(), time.monotonic()
        while time.process_time() < worked + 0.4:  # a busy computer takes longer for it
            pass
        other = just_now()
        took, worked = time.monotonic() - began, time.process_time() - worked
        share = (other[2] - one[2]) / (other[1] - one[1])
        self.assertAlmostEqual(worked, share * os.cpu_count() * took, delta=0.15, msg="%s of %s processors in %s seconds" % (share, os.cpu_count(), took))
        self.assertAlmostEqual(pulse._others(one, other, 0) - 100 * share, pulse._others(one, other), delta=3)
        if isinstance(one[0], dict):
            self.assertRegex(pulse.busiest(one, other), "(?i)python", "a Mac says who it was")

    def test_a_program_that_is_gone_or_that_nobody_named_took_nobody_knows_what(self):
        def gone():  # Windows knows it for as long as somebody here still does
            with subprocess.Popen([sys.executable, "-c", ""]) as ran:
                return ran.pid
        for of in (None, gone()):
            self.assertIsNone(pulse._clock(of)[2])
        for one, other in (((1.0, 2.0, None), (2.0, 4.0, 3.0)), ((1.0, 2.0), (2.0, 4.0)), ((1.0, 2.0, 1.0), (2.0, 4.0, None))):
            self.assertEqual({"others": None}, pulse.beside(one, other))

    def test_what_others_do_for_the_game_on_a_mac_is_no_work_of_others(self):
        """There a program of the system makes ready what the card draws with, and the system itself works for the card."""
        def clock(said, all_, seconds):
            return {**pulse._programs(said), pulse.ALL: all_}, seconds
        one = clock("""    1   0:05.93 /sbin/launchd
  143  12:05.93 /System/Library/Frameworks/CoreServices.framework/Support/mds_stores
 2210   1:10.00 /Users/x/My games/Godot_mono.app/Contents/MacOS/Godot
 2213   0:31,20 /System/Library/Frameworks/Metal.framework/XPCServices/MTLCompilerService.xpc/Contents/MacOS/MTLCompilerService
 2300 1:00:01.00 /usr/local/bin/dotnet
 PID TIME
""", 5000.0, 9000.0)
        other = clock("""    1   0:05.93 /sbin/launchd
  143  12:06.03 /System/Library/Frameworks/CoreServices.framework/Support/mds_stores
 2210   1:11.20 /Users/x/My games/Godot_mono.app/Contents/MacOS/Godot
 2213   0:32,20 /System/Library/Frameworks/Metal.framework/XPCServices/MTLCompilerService.xpc/Contents/MacOS/MTLCompilerService
 2400   0:00.20 /bin/ps
""", 5002.9, 9003.0)  # another program has come, and one has gone: what that one worked before was not in these three seconds
        self.assertEqual({"others": 10}, pulse.beside(one, other, [40.0], brief=True))
        self.assertEqual({"others": 23}, pulse.beside(one, other, [40.0]), "in a longer time what nobody stands for can be the work of one that has gone")
        self.assertEqual({"others": 27, "busy": True}, pulse.beside(one, other, [36.0]))
        self.assertEqual("Godot 40 %, MTLCompilerService 33 %, the system itself 13 %, ps 7 %, mds_stores 3 %", pulse.busiest(one, other))
        for one, other in (((1.0, 2.0), (2.0, 4.0)), (None, None), (None, other), (one, one)):
            self.assertEqual("", pulse.busiest(one, other))


class TestOneAfterTheOther(Base):
    def setUp(self):
        super().setUp()
        self.game = self.tmp / "games" / "fox"
        self.game.mkdir(parents=True)
        for name in ("Game.csproj", "project.godot"):
            (self.game / name).write_text("", encoding="utf-8")
        self.timed = []
        ran = mock.patch.object(godot_run, "run", side_effect=self.ready)
        ran.start()
        self.addCleanup(ran.stop)

    def ready(self, cmd, *_, **__):
        into = Path(cmd[cmd.index("--into") + 1])
        (into / "ready.json").write_text('{"tick": 100, "ticks": 2000, "by": "the stand-in", "most": {"draws": 5, "triangles": 9}}', encoding="utf-8")
        (into / "tape.json").write_text("{}", encoding="utf-8")
        return godot_run.Ran(0, "Looked", "")

    def take(self, *comes):
        comes = list(comes)

        def timed(*_):
            self.timed.append(running.somebody_plays())
            return comes.pop(0)
        made = {name: value for name, value in line(None).items() if name not in ("at", "by", "piece", "disk")}
        comes = [one and made for one in comes]
        with mock.patch.object(pulse, "_timed", side_effect=timed), mock.patch.object(pulse.time, "sleep", lambda _: self.closed.set()):
            return pulse.take(self.game, piece="T-0001", report=lambda _: None)

    def test_it_waits_while_somebody_plays_and_begins_anew_when_they_came_in_between(self):
        self.closed, open_ = threading.Event(), threading.Event()

        def window():
            with running.plays():
                open_.set()
                self.closed.wait(20)
        playing = threading.Thread(target=window)
        playing.start()
        self.assertTrue(open_.wait(20))
        self.assertTrue(running.somebody_plays())
        self.assertEqual(self.take(None, True)["by"], "studio")
        playing.join(20)
        self.assertEqual(self.timed, [False, False])
        self.assertFalse(running.somebody_plays())
        self.assertTrue((self.game / pulse.TAPE).is_file())

    def test_two_things_behind_a_landing_do_not_go_at_once(self):
        with running.in_line(), mock.patch.object(pulse, "WAITS", 0):
            with self.assertRaisesRegex(godot_run.Problem, "took too long"):
                self.take(True)
        self.assertEqual((self.timed, pulse.all_of(self.game)), ([], []))

    def test_what_waited_so_long_that_another_piece_came_leaves_it_to_that_one(self):
        for piece in ("T-0001", "T-0002"):
            factory_common.emit("ticket.landed", "it is in the game", project=factory_common.game_slug(self.game), ticket=piece)
        self.assertIsNone(self.take(True))
        self.assertEqual((self.timed, pulse.all_of(self.game)), ([], []))

    def test_a_game_in_its_window_says_that_somebody_plays(self):
        seen = []
        with mock.patch.object(godot_run, "run", side_effect=lambda *_, **__: seen.append(running.somebody_plays()) or godot_run.Ran(0, "", "", 60.0)), \
                mock.patch.object(godot_run, "_godot", return_value="godot"), mock.patch.object(godot_run, "prepare", return_value=None), \
                mock.patch.object(godot_run, "_commit", return_value="unknown"):
            godot_run.play(self.game, report=lambda _: None)
        self.assertEqual(seen, [True])


class TestTheLanding(Repos):
    def test_the_landing_begins_it_and_does_not_fail_with_it(self):
        self.built("T-0001")
        with mock.patch.object(pulse, "after", side_effect=OSError) as after:
            self.yes("land", "T-0001")
        self.assertEqual([(call[0][0].resolve(), call[0][1]) for call in after.call_args_list], [(self.game.resolve(), "T-0001")])

    def test_it_begins_only_where_something_can_play_and_waits_for_nothing(self):
        for name, begins in (("project.godot", False), ("SimTests/Measure.cs", True)):
            (self.game / name).parent.mkdir(exist_ok=True)
            (self.game / name).write_text("", encoding="utf-8")
            with self.subTest(name), mock.patch.object(pulse.subprocess, "Popen") as popen, mock.patch.object(factory_common, "godot_bin", return_value="godot"):
                self.assertEqual((pulse.after(self.game, "T-0001"), popen.called), (begins, begins))
        self.assertEqual(popen.call_args[0][0][1:], [str(Path(pulse.__file__).resolve()), "take", str(self.game.resolve()), "--piece", "T-0001"])


@unittest.skipUnless(GODOT and shutil.which("dotnet"), "no Godot or no dotnet")
class GodotTests(Base):
    def test_a_game_with_more_to_draw_says_so_and_the_same_one_says_the_same(self):
        game = self.tmp / "games" / "pong"
        shutil.copytree(REPO / "templates" / "godot-game", game, ignore=godot_run.LEFT_OUT)
        godot_run.setup(game)
        into = self.tmp / "tape.json"
        with mock.patch.object(pulse, "time_to_look", return_value=False):  # tests/test_uu_leak.py plays over and over
            one = pulse.take(game, 5, "T-0001", lambda _: None)
        self.assertGreater(one["draws"], 0)
        self.assertGreater(one["seconds"], 0)
        self.assertEqual(pulse.ready(game, into, lambda _: None)["most"], {"draws": one["draws"], "triangles": one["triangles"]})
        boot = game / "Assets/Game/Boot.cs"
        text = boot.read_text(encoding="utf-8")
        more = "for (int i = 0; i < 200; i++) { Polygon2D tree = new Polygon2D(); tree.Polygon = new[] { new Vector2(i, 0f), new Vector2(i + 9f, 0f), new Vector2(i, 9f) }; AddChild(tree); }"
        text, times = re.subn(r"(?m)^( *)(GC\.Collect\(\);)", r"\1%s \2" % more, text, count=1)
        self.assertEqual(times, 1)
        boot.write_text(text, encoding="utf-8")
        self.assertGreaterEqual(pulse.ready(game, into, lambda _: None)["most"]["draws"], one["draws"] + 190)


if __name__ == "__main__":
    unittest.main()
