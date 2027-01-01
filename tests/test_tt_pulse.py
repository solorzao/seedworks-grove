"""Tests for how a game runs, as somebody saw it who wanted to refute it (tools/pulse.py, tools/older.py; C11, C25)."""
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from test_a_worktree import write  # noqa: E402
from test_older import KIT, Older, member, text  # noqa: E402
import older  # noqa: E402

FACTORY, EVERY = "Assets/Sim/GameFactory.cs", "Assets/Tests/EveryGame.cs"
MAKES = "public static ISimulation %s(Tuning tuning)"


def factory(line, *more, head="using Game.Sim.Pong;\n"):
    return text("GameFactory", member("Create", line, kind=MAKES), *more, head=head)


class AGameOfYesterdayTests(Older):
    """It gets what every new game has, and builds."""

    def brings(self, older_one, newer_one):
        for files in (older_one, newer_one):
            write(self.root / KIT, files)
            self.keep("A studio")

    def test_the_file_that_names_the_game_stays_the_games(self):
        its = factory("return new FrogGame();", head="using System;\n")
        self.brings({FACTORY: factory("return new NoGame();", head="")}, {FACTORY: factory("return new PongGame(tuning); // <- replace with your game")})
        write(self.game, {FACTORY: its})
        told = older.lay(self.game)
        self.assertEqual(self.read(FACTORY), its, "the game's own lines are mixed with those of Pong, which it does not have")
        self.assertEqual(told["marks"], ["Assets/Game/InputSource.cs"])

    def test_it_gets_what_it_has_to_say_now_and_did_not_then(self):
        asks = member("Names", "return PongGame.Names; // <- replace with your game", kind="public static string[] %s()")
        self.brings({FACTORY: factory("return new PongGame();")}, {FACTORY: factory("return new PongGame();", asks)})
        write(self.game, {FACTORY: factory("return new FrogGame();")})
        older.lay(self.game)
        self.assertIn("Names()", self.read(FACTORY))

    def test_a_general_test_that_the_game_has_changed_is_the_newest_and_is_named(self):
        def tests(*lines):
            return text("BootTest", member("TheWindowOpens", *lines, kind="private async Task %s()"), member("TheEnd", "ItIsOver();", kind="private async Task %s()"))
        self.brings({EVERY: tests("await Seconds(1);", "ThisHolds();")}, {EVERY: tests("await Seconds(20);", "AndThisHoldsNow();", "AndThisDoesAsWell();")})
        its = tests("await Seconds(3);", "ThisHolds();")
        write(self.game, {EVERY: its, "SimTests/EveryGame.cs": self.read("SimTests/EveryGame.cs", self.root / KIT)})
        told = older.lay(self.game)
        self.assertNotIn("<<<<<<<", self.read(EVERY))
        self.assertIn("await Seconds(20);", self.read(EVERY))
        self.assertEqual(told["tests"], ["`%s`: TheWindowOpens" % EVERY])

    def test_what_a_view_of_then_calls_is_still_in_the_kit(self):
        kit = "\n".join(file.read_text(encoding="utf-8") for file in (REPO / KIT / "Assets/Game/Kit").glob("*.cs"))
        self.assertIn("public Mesh Tuft(Color grass, Color? flower = null)", kit, "The Keeper's Island strews tufts, and would not build any more")


if __name__ == "__main__":
    unittest.main()
