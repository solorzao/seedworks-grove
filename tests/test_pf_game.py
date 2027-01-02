"""What a game measures of itself: the sums, the lines that it writes, and the board that F1 shows (Assets/Game/Pulse.cs)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import godot_run  # noqa: E402
import older  # noqa: E402
import program  # noqa: E402

TEMPLATE = REPO / "templates/godot-game"
GAME = TEMPLATE / "Assets/Game"
PLAN = REPO / "docs/plans/2027-01-01-how-a-game-runs.md"
PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework></PropertyGroup>
</Project>
"""
# Made-up frames go through the very code of the game
PROGRAM = """
double[] frames = { 16.0, 17.0, 90.0, 16.5, 16.2 }, cpu = { 3.0, 9.0, 2.0, 2.5, 4.0 }, gpu = { 5.0, 5.2, 30.0, 4.8, 5.1 };
Pulse.Second one = Pulse.Sum(frames, cpu, gpu, 5, 250.0, true);
one.At = 12; one.Tick = 720; one.Where = "The \\"old\\" harbour";
Console.WriteLine(one.Json());
Console.WriteLine(Pulse.Sum(new[] { 20.0, 20.0, 7.0 }, new[] { 1.0, 1.0, 9.0 }, new[] { 40.0, 40.0, 1.0 }, 2, 40.0, true).Json());
Pulse.Second none = Pulse.Sum(frames, cpu, gpu, 5, 250.0, false);
none.Idle = none.Last = true;
Console.WriteLine(none.Json());
Console.WriteLine(Pulse.Sum(frames, cpu, gpu, 0, 0.0, false).Json());
Console.WriteLine(Pulse.Percent(1.0, 1.0, 4) + " " + Pulse.Percent(0.5, 2.0, 1) + " " + Pulse.Percent(9.0, 1.0, 4));
Console.WriteLine(Pulse.Many(12) + "|" + Pulse.Many(1204) + "|" + Pulse.Many(48711) + "|" + Pulse.Many(1230000));
Console.WriteLine(Pulse.IsCard("NVIDIA GeForce RTX 3060", false) + " " + Pulse.IsCard("llvmpipe (LLVM 20.1.2, 256 bits)", false) + " "
    + Pulse.IsCard("Microsoft Basic Render Driver", false) + " " + Pulse.IsCard("something", true) + " " + Pulse.IsCard("", false));
"""
NUMBERS = ["at", "tick", "fps", "slow", "cpu_ms", "gpu_ms", "rules_ms", "cpu", "gpu", "memory", "graphics", "draws", "triangles", "nodes", "lost", "resources", "objects",
           "garbage", "fresh"]


def a_part(text, begins):
    """A member of the class, from its first line to the brace that closes it."""
    begins = "^        " + re.escape(begins)
    return (re.search(r"(?m)%s.*\}$" % begins, text) or re.search(r"(?ms)%s.*?^        \}$" % begins, text))[0]


@unittest.skipUnless(shutil.which("dotnet"), "there is no .NET here")
class TheSums(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, True)
        pulse = (GAME / "Pulse.cs").read_text(encoding="utf-8")
        parts = [a_part(pulse, one) for one in ("public struct Second", "public static Second Sum(", "private static double Middle(", "public static double Percent(",
                                                "public static string Many(", "public static bool IsCard(")]
        (folder / "sums.csproj").write_text(PROJECT, encoding="utf-8")
        shutil.copy(TEMPLATE / "Assets/Sim/Tuning.cs", folder)
        for name in ("Tape.cs", "Command.cs", "World.cs", "Rng.cs", "ISimulation.cs", "StateWriter.cs", "GameFactory.cs", "Numbers.cs", "Pong/PongGame.cs"):
            if (TEMPLATE / "Assets/Sim" / name).is_file():
                shutil.copy(TEMPLATE / "Assets/Sim" / name, folder)
        (folder / "Program.cs").write_text("using System;\nusing System.Globalization;\nusing Game.Sim;\n" + PROGRAM + "\nstatic class Pulse\n{\n" + "\n".join(parts) + "\n}\n",
                                           encoding="utf-8")
        done = subprocess.run(["dotnet", "run", "--project", str(folder / "sums.csproj")], capture_output=True, text=True, encoding="utf-8", timeout=900)
        if done.returncode:
            raise AssertionError(done.stdout + done.stderr)
        cls.said = done.stdout.splitlines()[-7:]  # before them .NET may have warned of something in this page

    def test_a_second_has_its_average_its_slowest_frame_and_the_middle_one_of_what_a_frame_takes(self):
        one = json.loads(self.said[0])
        self.assertEqual((one["fps"], one["slow"], one["cpu_ms"], one["gpu_ms"]), (20.0, 90.0, 3.0, 5.1))
        self.assertEqual((one["at"], one["tick"], one["where"]), (12, 720, 'The "old" harbour'))
        self.assertEqual([name for name in one], [*NUMBERS, "where"])

    def test_the_graphics_card_is_at_work_for_as_long_as_all_frames_of_the_second_take_it_and_never_longer(self):
        self.assertEqual(json.loads(self.said[0])["gpu"], 10.2)
        two = json.loads(self.said[1])
        self.assertEqual((two["gpu"], two["slow"], two["fps"]), (100.0, 20.0, 50.0), "the third frame is left from an earlier second")

    def test_without_a_graphics_card_nobody_is_told_how_much_it_works(self):
        none = json.loads(self.said[2])
        self.assertEqual((none["gpu"], none["idle"], none["last"]), (None, True, True))
        self.assertEqual(self.said[6], "True False False False False")

    def test_a_second_without_a_frame_is_no_fault(self):
        self.assertEqual(json.loads(self.said[3])["fps"], 0.0)

    def test_the_processor_is_told_as_the_task_manager_tells_it(self):
        self.assertEqual(self.said[4], "25 25 100", "one of four cores is a quarter, and nothing is more than all")

    def test_large_numbers_are_as_short_as_one_reads_them(self):
        self.assertEqual(self.said[5], "12|1,204|48,000|1.2 million")


class TheKey(unittest.TestCase):
    def test_f1_is_the_same_key_wherever_it_is_named_and_no_other_part_has_it(self):
        source = (GAME / "InputSource.cs").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"Key\.F1\b", source)), 1)
        others = [path.name for path in GAME.rglob("*.cs") if path.name != "InputSource.cs" and re.search(r"Key\.F1\b", path.read_text(encoding="utf-8"))]
        self.assertEqual(others, [])
        own = re.search(r"Own =\s*\{(.*?)\};", (GAME / "Frame.cs").read_text(encoding="utf-8"), re.S)[1]
        self.assertEqual([f"{key}: {does}" for key, does in re.findall(r'\("(.*?)", "(.*?)"\)', own)], list(program.FRAMES_KEYS))
        self.assertIn("F1: how the game runs", program.FRAMES_KEYS)
        self.assertIn("The key F1 shows and hides that board", PLAN.read_text(encoding="utf-8"))
        self.assertIn("F1", (TEMPLATE / "README.md").read_text(encoding="utf-8"))

    def test_an_older_game_is_offered_it(self):
        self.assertIn("Assets/Game/Pulse.cs", [one[0] for one in older.OFFERS])

    def test_a_finished_program_writes_nothing(self):
        self.assertIn('_file = OS.HasFeature("template") ? "" :', (GAME / "Pulse.cs").read_text(encoding="utf-8"))


@unittest.skipUnless(godot_run.binary() and shutil.which("dotnet"), "there is no Godot here")
class ARealGame(unittest.TestCase):
    """Twenty frames a second at most. With --fixed-fps Godot would not hold them back, and all ninety would be over in one second."""
    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, True)
        godot, made = godot_run.binary(), folder / "game"
        wrong = godot_run.prepare(godot, TEMPLATE, made)
        if wrong:
            raise AssertionError(wrong)

        def run(name, more, rate="20", frames="90"):
            began = time.monotonic()
            subprocess.run([str(godot), "--headless", "--path", str(made), "--max-fps", rate, "--quit-after", frames], capture_output=True, timeout=600,
                           env={**os.environ, **godot_run._apart(folder / name), **more})
            return time.monotonic() - began
        cls.file = folder / "how it runs.jsonl"
        cls.took = run("one", {"STUDIO_PULSE": str(cls.file)})
        cls.before = {path.name for path in folder.rglob("*")}
        run("two", {"STUDIO_PULSE": ""})
        cls.after = {path.name for path in folder.rglob("*")}
        cls.tape = json.loads((folder / "how it runs.tape.json").read_text(encoding="utf-8"))
        cls.raw = cls.file.read_bytes()
        cls.first, *cls.lines = [json.loads(line) for line in cls.raw.decode("utf-8").splitlines()]
        slow = folder / "one picture a second.jsonl"
        run("three", {"STUDIO_PULSE": str(slow)}, "1", "9")
        cls.slow = [json.loads(line) for line in slow.read_text(encoding="utf-8").splitlines()][1:]

    def test_the_first_line_says_where_it_ran(self):
        self.assertEqual(list(self.first), ["pulse", "computer", "cores", "card", "real_card", "window", "screen", "sync", "debug", "opened"])
        self.assertEqual((self.first["pulse"], self.first["cores"], self.first["real_card"], self.first["debug"]), (1, os.cpu_count(), False, True))
        self.assertTrue(0 < self.first["opened"] < self.took, self.first)

    def test_every_second_has_a_whole_line_and_the_last_one_says_so(self):
        self.assertTrue(self.raw.endswith(b"}\n"))
        self.assertGreater(len(self.lines), 2)
        self.assertEqual([name for name in self.lines[0] if name != "idle"], NUMBERS)
        seconds = [one["at"] for one in self.lines]
        self.assertEqual(seconds, sorted(seconds))
        self.assertEqual([bool(one.get("last")) for one in self.lines], [False] * (len(self.lines) - 1) + [True])

    def test_a_game_that_closes_just_when_a_second_is_over_has_its_last_line_too(self):
        """Each picture ends a second of its own there, so mostly nothing is left to be counted when the window closes. One that comes a hair
        too early is counted in the last line; without one that line says that it tells nothing."""
        self.assertGreater(len(self.slow), 2, self.slow)
        self.assertEqual([bool(one.get("last")) for one in self.slow], [False] * (len(self.slow) - 1) + [True])
        self.assertTrue(self.slow[-1]["fps"] > 0 or self.slow[-1].get("idle"), self.slow[-1])

    def test_frames_are_told_by_the_clock_and_not_by_what_godot_calls_a_frame(self):
        for one in self.lines[1:-1]:
            self.assertLess(one["fps"], 21, one)
            self.assertGreater(one["slow"], 45, one)

    def test_the_computer_has_been_asked_and_no_card_is_made_up(self):
        for one in self.lines:
            self.assertTrue(20 < one["memory"] < 4000 and 0 <= one["cpu"] <= 100, one)
            self.assertIsNone(one["gpu"])
        self.assertGreater(self.lines[-1]["tick"], self.lines[0]["tick"])
        self.assertTrue(any(one["rules_ms"] > 0 for one in self.lines))

    def test_the_recording_of_the_slowest_second_lies_beside_it(self):
        slowest = min(one["fps"] for one in self.lines if not one.get("idle"))
        self.assertGreaterEqual(self.tape["ticks"], min(one["tick"] for one in self.lines if one["fps"] == slowest))

    def test_who_does_not_ask_gets_no_file(self):
        self.assertEqual([name for name in self.after - self.before if name.endswith(".jsonl")], [])


if __name__ == "__main__":
    unittest.main()
