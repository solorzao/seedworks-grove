"""A game with several places: each is a file of its own, and a new one changes nothing of the others (Assets/Sim/Places.cs, godot_run.py picture --along).

Controls: C9 (determinism), C21 (a tape is what happened). Principle: P4 (small steps, several at once).
One small game is built and played for real, without Godot. That two of its places land one after the other is in test_a_worktree.py.
Python stdlib only.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import godot_run  # noqa: E402

GAME = """using System.Collections.Generic;
namespace Game.Sim
{
    public sealed class Stroll : ISimulation, IPlaces
    {
        public Places Places { get; } = new Places();
        public int X;
        public void Start(Rng rng) { Places.Start(rng); X = 100; }
        public void Step(IReadOnlyList<Command> commands, Rng rng)
        {
            if (Places.Step(commands, rng)) { if (Places.Arrived) X = Places.Way > 0 ? 100 : 900; return; }
            foreach (Command command in commands) if (command.Action == "x") X += 3 * command.Value;
            ((Room)Places.Here).Look(X);
            if (X > 900) { X = 900; Places.Go(1); }
            if (X < 100) { X = 100; Places.Go(-1); }
        }
        public string Validate() { return Places.Validate(); }
        public void Write(StateWriter w) { w.Int("x", X); Places.Write(w); }
    }

    public abstract class Room : Place
    {
        private int _coin;
        private bool _has;
        public override int Wide { get { return 960; } }
        public override bool Done { get { return _has; } }
        public override void Start(Rng rng) { _coin = rng.NextRange(200, 800); }
        public virtual void Look(int x) { _has |= x > _coin && x < _coin + 20; }
        public override void Write(StateWriter w) { w.Int("coin", _coin); w.Bool("has", _has); }
    }

    public sealed class Cellar : Room { public override int Number { get { return 1; } } public override string Name { get { return "The cellar"; } } }
    public sealed class Attic : Room { public override int Number { get { return 5; } } public override string Name { get { return "The attic"; } } }
}
"""
STUCK = """namespace Game.Sim
{
    public sealed class Hall : Room
    {
        public override int Number { get { return 3; } }
        public override string Name { get { return "The hall"; } }
        public override void Look(int x) { }
    }
}
"""
HOUSE = """namespace Game.Sim
{
    public sealed class Shed : Room
    {
        public override int Number { get { return 2; } }
        public override string Name { get { return "The shed"; } }
        public override bool Apart { get { return true; } }
    }
}
"""
MEASURE = """using System.Collections.Generic;
using Game.Sim;
namespace SimTests
{
    public static class Measure
    {
        public static IEnumerable<KeyValuePair<string, long>> Counters(ISimulation game) { yield return new KeyValuePair<string, long>("x", ((Stroll)game).X); }
        public static void StandIn(ISimulation game, int tick, Rng chance, List<Command> doing) { Leave(game, 1, doing); }
        public static void Leave(ISimulation game, int way, List<Command> doing) { doing.Add(new Command(1, "x", way)); }
        public static void Script(Tape tape, Rng chance) { for (int t = 0; t < tape.Ticks; t++) tape.Add(t, new Command(1, "x", chance.NextRange(-1, 1))); }
    }
}
"""
TESTS = """using System;
using System.Collections.Generic;
using static SimTests.EveryGame;
namespace SimTests
{
    public static class Tests
    {
        public static readonly KeyValuePair<string, Action>[] All = { T("something", () => { }) };
    }
}
"""


@unittest.skipUnless(shutil.which("dotnet"), "no dotnet")
class RealPlaces(unittest.TestCase):
    def setUp(self):
        self.game = Path(tempfile.mkdtemp()) / "game"
        self.addCleanup(shutil.rmtree, self.game.parent, True)
        shutil.copytree(godot_run.TEMPLATE, self.game, ignore=godot_run.LEFT_OUT)
        shutil.rmtree(self.game / "Assets/Sim/Pong")
        factory = self.game / "Assets/Sim/GameFactory.cs"
        text = factory.read_text(encoding="utf-8").replace("using Game.Sim.Pong;\n", "").replace("new PongGame(tuning)", "new Stroll()").replace(
            "PongGame.TuningDefaults()", "new KeyValuePair<string, int>[0]").replace("(string[])PongGame.CounterNames.Clone()", 'new[] { "x" }')
        for name, text in ((factory, text), ("Assets/Sim/Stroll.cs", GAME), ("SimTests/Measure.cs", MEASURE), ("SimTests/Tests.cs", TESTS), ("game.json", "{}")):
            (self.game / name).write_text(text, encoding="utf-8")

    def build(self):
        made = self.game.parent / "made"
        ran = subprocess.run(["dotnet", "build", "SimTests/SimTests.csproj", "-nologo", "-v:q", "-nodeReuse:false", "-p:UseSharedCompilation=false", "--artifacts-path", made],
                             cwd=self.game, capture_output=True, text=True)
        self.assertEqual(ran.returncode, 0, ran.stdout)

    def play(self, *words):
        ran = subprocess.run(["dotnet", str(self.game.parent / "made/bin/SimTests/debug/SimTests.dll"), *words], cwd=self.game, capture_output=True, text=True, encoding="utf-8")
        return ran.stdout + ran.stderr

    def hash(self, tape):
        return re.search("STATE_HASH=(.*)", self.play("--replay=tests/tapes/%s.json" % tape))[1]

    def test_a_new_place_is_found_and_played_by_itself_and_changes_no_recorded_game(self):
        self.build()
        said = self.play()
        self.assertIn("PASS  Places: in each of them the stand-in comes to its end", said)
        self.assertRegex(said, 'no recorded game stays in "The (attic|cellar)"')
        for name, place in (("sample", ()), ("cellar", ("--place=1",)), ("attic", ("--place=5",))):
            self.play("--record-sample=tests/tapes/%s.json" % name, *place)
        before = {name: self.hash(name) for name in ("sample", "cellar", "attic")}
        self.assertEqual(json.loads((self.game / "tests/tapes/attic.json").read_text(encoding="utf-8"))["commands"][0], [0, 1, "place", 5])
        self.assertIn("PASS  Places: each has a recorded game", self.play())
        attic = self.game / "tests/tapes/attic.json"  # one that stops before anything was done there holds none of its rules
        whole = attic.read_text(encoding="utf-8")
        attic.write_text(json.dumps({**json.loads(whole), "ticks": 1, "commands": [[0, 1, "place", 5]]}), encoding="utf-8")
        self.assertIn('no recorded game stays in "The attic" until it is done', self.play())
        attic.write_text(whole, encoding="utf-8")
        self.assertIn("there is no place with the number 4", self.play("--record-sample=tests/tapes/none.json", "--place=4"))

        (self.game / "Assets/Sim/Hall.cs").write_text(STUCK, encoding="utf-8")  # between the two, and nobody can finish it
        self.build()
        self.assertEqual(before, {name: self.hash(name) for name in before})
        said = self.play()
        self.assertRegex(said, r'the stand-in does not come to the end of "The hall" in ten minutes\. It has stood still since tick \d{2,3}, at x 900, and still presses `x 1`\. '
                               r"When a person gets on from there, the fault is in SimTests/Measure\.cs, which is QA's: hand it back\. It is left like this:")
        self.assertIn('no recorded game stays in "The hall" until it is done. One is made by: dotnet run --project SimTests -- --record-sample=tests/tapes/hall.json --place=3', said)

    def test_a_house_is_no_station_on_the_way_and_leads_back_to_its_door(self):
        self.build()
        for name, place in (("sample", ()), ("attic", ("--place=5",))):
            self.play("--record-sample=tests/tapes/%s.json" % name, *place)
        before = {name: self.hash(name) for name in ("sample", "attic")}
        (self.game / "Assets/Sim/Shed.cs").write_text(HOUSE, encoding="utf-8")
        game = self.game / "Assets/Sim/Stroll.cs"
        text = game.read_text(encoding="utf-8")
        inside = text.replace("X = Places.Way > 0 ? 100 : 900;", "X = Places.Door ?? (Places.Way > 0 ? 100 : 900);").replace(
            "            ((Room)", '            foreach (Command command in commands) if (command.Action == "again") Places.Into(2, X);\n            ((Room)')
        self.assertEqual(inside.count("Places.Door") + inside.count("Places.Into"), 2)
        game.write_text(inside, encoding="utf-8")
        self.build()
        self.assertEqual(before, {name: self.hash(name) for name in before})  # a recorded game that never went in
        self.assertIn("PASS  Places: in each of them the stand-in comes to its end", self.play())

    def test_a_stand_in_that_presses_no_key_any_more_is_named_and_not_the_game(self):
        """Two builders moved the lights of their game to sixty other places because of one."""
        rests = MEASURE.replace("Leave(game, 1, doing); }", "if (((Stroll)game).X < 150) Leave(game, 1, doing); }")
        self.assertNotEqual(rests, MEASURE)
        (self.game / "SimTests/Measure.cs").write_text(rests, encoding="utf-8")
        self.build()
        self.assertRegex(self.play(), r'the stand-in does not come to the end of "The cellar" in ten minutes\. It has pressed no key since tick 17, at x 151\. '
                                      r"Then the fault is most likely in SimTests/Measure\.cs, which is QA's: hand it back\.")


class Along(unittest.TestCase):
    """What the command says of what Godot has found. That it finds it was seen with a real game."""
    def setUp(self):
        self.game = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.game, True)
        self.said, self.out = [], ""
        for name, now in (("_game", lambda game: self.game), ("_godot", lambda: "godot"), ("_with_tape", lambda game: {}), ("_its_own_copy", lambda path: None),
                          ("_screen", lambda: []), ("prepare", lambda *words, **more: None), ("run", self.run_godot)):
            patch = mock.patch.object(godot_run, name, now)
            patch.start()
            self.addCleanup(patch.stop)

    def run_godot(self, cmd, folder, limit, listen, also=None):
        listen("tape: seed 1, 90 ticks")
        self.tape = json.loads(Path(also["STUDIO_TAPE"]).read_text(encoding="utf-8"))
        file = next(word.partition("=")[2] for word in map(str, cmd) if word.startswith("--picture="))
        if "@ rows" in self.out:
            Path(file).write_bytes(b"a picture")
        return godot_run.Ran(0, "Godot Engine v4.8.stable.mono.official.abc - https://godotengine.org\n" + self.out, "", 1)

    def test_a_place_is_asked_for_by_its_number_and_keeps_a_picture_of_its_own(self):
        self.out = "@ wide 3400\n@ rows 2\n"
        godot_run.along(self.game, place=2, report=self.said.append)
        self.assertEqual((self.game / ".studio/along-2.png").read_bytes(), b"a picture")
        self.assertEqual(self.tape["commands"], [[0, 1, "place", 2]])
        self.assertIn("3400 units from the left end to the right one, in 2 rows", self.said[-1])

    def test_where_there_is_nothing_to_go_along_it_says_what_shows_the_game(self):
        for self.out, why in (("@ wide 960\n", "one picture shows all of it"), ("@ wide 0\n", "does not say how wide")):
            with self.assertRaises(godot_run.Problem) as no:
                godot_run.along(self.game, report=self.said.append)
            self.assertIn(why, str(no.exception))
            self.assertIn("--played", str(no.exception))


if __name__ == "__main__":
    unittest.main()
