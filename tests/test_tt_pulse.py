"""Tests for how a game runs, as somebody saw it who wanted to refute it (tools/pulse.py, tools/older.py; C11, C25)."""
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from test_a_worktree import write  # noqa: E402
from test_older import KIT, Older, member, text  # noqa: E402
from test_pf_keep import rows  # noqa: E402
from test_pf_page import RAN, card, second  # noqa: E402
import test_pf_page  # noqa: E402
import older  # noqa: E402
import pulse  # noqa: E402
import running  # noqa: E402
import weight  # noqa: E402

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
        self.assertRegex(kit, r"(public|internal) Mesh Tuft\(Color grass, Color\? flower = null\)", "The Keeper's Island strews tufts, and would not build any more")


class WhatIsNoticedTests(unittest.TestCase):
    def test_a_picture_of_forty_megabytes_is_noticed_and_a_piece_with_a_tune_is_not(self):
        for much, found in ((26, []), (60, ["disk"])):
            lines = rows({}, {"disk": {"game": much}})
            self.assertEqual([one["what"] for one in weight.heavier(lines)], found)
            self.assertEqual([one["number"] for one in pulse.grown(lines)], found, "the page says the same")

    def test_a_computer_too_slow_to_see_all_of_a_heavy_game_still_says_that_it_is_too_heavy(self):
        none = REPO / "no such game"
        self.assertEqual(pulse.what_is_sure(none, 2400, 2600000, whole=False), {"draws": None, "triangles": 2600000})
        self.assertEqual(pulse.what_is_sure(none, 2400, 5, whole=True), {"draws": 2400, "triangles": 5})

    def test_too_much_is_said_also_where_nobody_knows_how_fast_it_is_and_slow_is_not(self):
        for real_card in (False, True):
            said, tone = pulse._sentence(None, {"real_card": real_card}, [{"number": "draws"}])
            self.assertIn("It takes more than it should. Nobody can say here how fast it runs", said)
            self.assertEqual(tone, "fair")

    def test_a_word_is_never_good_for_what_is_too_much(self):
        for kind in weight.KINDS:
            may = weight.limits()["for"][kind]["takes"]
            for what in ("memory", "disk"):
                self.assertNotEqual(pulse._said(what, may[what] + 1, kind)["tone"], "good", (kind, what))


class WhatThePersonPlaysTests(test_pf_page.WhatThePersonPlaysTests):
    """While the studio builds beside them."""

    def test_a_game_is_not_called_slow_because_the_studio_worked_meanwhile(self):
        lines = [RAN, *(second(n, fps=21, slow=90, cpu=10) for n in range(1, 20))]
        with mock.patch.object(pulse, "_clock", side_effect=[(0, 0), (90, 100)]):
            self.assertTrue(self.play(*lines)[-1]["busy"])
        self.assertNotIn("slow", pulse.card(self.game)["sentence"].lower())
        with mock.patch.object(pulse, "_clock", side_effect=[(0, 0), (20, 100)]):
            self.assertNotIn("busy", self.play(*lines)[-1])
        self.assertIn("Too slow on this computer.", pulse.card(self.game)["sentence"])

    def test_two_games_are_open_and_the_first_is_closed_so_somebody_still_plays(self):
        first, second_window = running.plays(), running.plays()
        first.__enter__()
        second_window.__enter__()
        first.__exit__(None, None, None)
        self.assertTrue(running.somebody_plays(), "the studio would measure now, and take the computer from who plays")
        second_window.__exit__(None, None, None)
        self.assertFalse(running.somebody_plays())


class TheCardTests(test_pf_page.PageTests):
    def none(self, **more):
        its = card(**{"from": ""}, play=None, tone="", worst=None, computer={"name": "A computer", "card": "llvmpipe", "real_card": False}, **more)
        its["studio"].update(real_card=False, fps=6)
        return its

    def test_what_nobody_could_count_is_not_called_little(self):
        its = self.none()
        its["studio"].update(draws=None, triangles=None)
        self.assertNotIn("What it draws", self.shown(its))

    def test_it_names_what_is_too_much_and_who_does_something_about_it(self):
        its = self.none(beyond=[{"number": "triangles", "now": 5200000, "may": 2500000}])
        its["studio"].update(draws=300, triangles=5200000)
        said = self.shown(its)
        self.assertNotIn("300 things", said, "those are few, and not what is too much")
        self.assertRegex(said, "mends it by itself.*More than is good for an ordinary computer: 5[.,]2 million small faces in one picture .at most 2[.,]5 million")

    def test_who_reads_that_it_is_slow_reads_what_happens_now(self):
        its = card(tone="poor", sentence="Too slow on this computer.")
        its["play"]["fps"] = 20
        self.assertIn("Play it once more.", self.shown(its))
        self.assertIn("The studio finds out why", self.shown(dict(its, beyond=[{"number": "fps", "now": 20, "may": 60}])))
        self.assertNotIn("Play it once more.", self.shown(card()))

    def test_a_game_that_cannot_measure_itself_promises_no_numbers_while_it_is_played(self):
        playing = {"project": "demo", "variant": "", "sketch": False, "state": "open", "since": "2026-12-31T09:00:00.000000Z", "until": "", "said": [], "bundles": 0}
        for itself in (True, False):
            view = self.view(playing=playing)
            view["games"][0]["pulse"]["itself"] = itself
            with mock.patch.object(self, "view", return_value=view):
                said = self.shown(card())
            self.assertEqual("Its numbers come here" in said, itself)
            self.assertEqual("begun before games could show their numbers" in said, not itself)
            self.assertNotIn("could not be played", said)

    def test_ten_seconds_are_not_called_a_minute(self):
        its = card()
        its["play"]["seconds"] = 10
        self.assertIn("You played for a moment", self.shown(its))


# The tests of the classes that these stand on run in their own file.
for its, of in ((WhatThePersonPlaysTests, test_pf_page.WhatThePersonPlaysTests), (TheCardTests, test_pf_page.PageTests)):
    for name in [name for name in dir(of) if name.startswith("test_")]:
        setattr(its, name, None)
del its, of


if __name__ == "__main__":
    unittest.main()
