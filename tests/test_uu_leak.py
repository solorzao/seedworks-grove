"""A game that needs more and more the longer one plays it (tools/growth.py): found in what it has measured, said in plain words, and mended (C11)."""
import contextlib
import io
import json
import math
import random
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
for folder in ("tests", "dashboard", "tools"):
    sys.path.insert(0, str(REPO / folder))

from studio_case import GODOT, REPO, Base  # noqa: E402
from test_p_whats_next import NextBase  # noqa: E402
from test_pf_keep import LIGHT  # noqa: E402
from test_pf_page import PageTests, card  # noqa: E402
from test_pf_tool import TestOneAfterTheOther, second, line  # noqa: E402
import godot_run  # noqa: E402
import growth  # noqa: E402
import pulse  # noqa: E402
import records  # noqa: E402
import ticket  # noqa: E402
import weight  # noqa: E402

LEAST, THINGS = (weight.limits()["matters"][what] for what in weight.GROWTH)


def played(minutes, leak=0.0, garbage=20, clears=32, nodes=0.0, where=None, comes=None, fresh=True, sway=1.0, seed=1, **more):
    """The seconds of a made-up play. leak: MB with every minute. garbage: KB that the code throws away in a second, and C# clears away when so many MB (clears)
    lie there. where(second): the place. comes: {second: MB that are loaded then}. The first minutes of every game fill it up, and nobody has seen an even line yet."""
    chance, out, lies, most, loaded = random.Random(seed), [], 0.0, 0.0, 0.0
    for n in range(round(minutes * 60)):
        lies += garbage / 1024
        most = max(most, lies)  # what C# has cleared away stays with the program for a while
        loaded += (comes or {}).get(n, 0)
        row = {"at": n + 9, "tick": n * 60, "fps": 60.0, "garbage": garbage, "graphics": 120, "nodes": round(200 + 12 * math.sin(n / 7) + nodes * n / 60),
               "memory": round(400 + 40 * (1 - math.exp(-n / 50)) + most + loaded + leak * n / 60 + chance.gauss(0, sway))}
        if fresh:
            row["fresh"] = round(lies, 1)
        if lies >= clears:
            lies = 0.0
        out.append({**row, **({"where": where(n)} if where else {}), **more})
    return out


def grows(rows, card=False):
    return growth.of_seconds(rows, card, LEAST, THINGS)


class TestWhileSomebodyPlays(unittest.TestCase):
    def test_a_steady_leak_is_found_and_told_by_the_minute(self):
        for minutes, off in ((3, 4), (6, 2), (20, 1), (90, 1)):  # in the third minute what a game loads at the beginning is still to be seen
            with self.subTest(minutes):
                found = grows(played(minutes, leak=14))
                self.assertAlmostEqual(found["memory"], 14, delta=off)
                self.assertEqual(found["minutes"], minutes)

    def test_a_game_that_stays_as_it_is_grows_nowhere(self):
        for seed in range(40):
            for minutes, garbage, clears in ((3, 20, 32), (5, 60, 8), (12, 100, 64), (30, 400, 64), (60, 10, 6)):
                for fresh in (True, False):
                    rows = played(minutes, garbage=garbage, clears=clears, fresh=fresh, seed=seed, sway=2.5)
                    self.assertEqual(grows(rows)["memory"], 0.0, (seed, minutes, garbage, clears, fresh))

    def test_under_three_minutes_nobody_can_say_it(self):
        self.assertIsNone(grows(played(2.9, leak=60)))

    def test_one_step_and_two_are_no_growth(self):
        for comes in ({300: 90}, {260: 90, 420: 90}, {200: 500}, {599: 90}):
            self.assertEqual(grows(played(10, comes=comes))["memory"], 0.0, comes)

    def test_what_fills_up_and_is_full_then_is_no_growth(self):
        rows = played(10)
        for n, row in enumerate(rows):
            row["memory"] += round(200 * (1 - math.exp(-n / 150)))
        self.assertEqual(grows(rows)["memory"], 0.0)

    def test_what_a_new_place_brings_along_is_no_growth_and_coming_back_shows_the_truth(self):
        names = ["The harbour", "The mill", "The wood", "The lighthouse", "The market", "The bridge"]
        walk = lambda n: names[min(n // 100, 5)] if n < 600 else names[n // 100 % 2]  # noqa: E731  each of them once, and then to and fro between two
        loads = {100 * n: 40 for n in range(1, 6)}
        self.assertEqual(grows(played(20, comes=loads, where=walk))["memory"], 0.0)
        self.assertAlmostEqual(grows(played(20, leak=14, comes=loads, where=walk))["memory"], 14, delta=2.5)
        self.assertIsNone(grows(played(10, comes=loads, where=walk)), "something new came until shortly before the end")

    def test_what_goes_with_the_end_of_a_round_is_no_growth(self):
        rows = played(15)
        for n, row in enumerate(rows):
            row["memory"] += n % 300 // 6  # fifty MB in five minutes, and a new round begins without them
        self.assertEqual(grows(rows)["memory"], 0.0)

    def test_nodes_that_become_more_are_told_with_it(self):
        found = grows(played(10, leak=14, nodes=60))
        self.assertAlmostEqual(found["nodes"], 60, delta=6)
        self.assertNotIn("nodes", grows(played(10, leak=14)))

    def test_the_memory_of_a_graphics_card_counts_where_there_is_one(self):
        rows = played(10)
        for n, row in enumerate(rows):
            row["graphics"] = 120 + n // 5
        self.assertEqual(grows(rows)["memory"], 0.0)
        self.assertAlmostEqual(grows(rows, card=True)["memory"], 12, delta=2)

def over_and_over(rounds=12, ticks=7200, memory=0.0, nodes=0.0, lost=0.0, objects=0.0, fresh=(5, 9, 2), moments=6, kept=0.0, steps=()):
    """What Godot says of a recording that is played so often. What becomes more is told by the minute. steps: the rounds from which on the program takes 33 MB more."""
    out, minutes = ["Godot Engine v4.8", "tape: seed 1, %d ticks" % ticks], ticks / 3600
    for n in range(rounds):
        for m in range(moments):
            at, tick = (n + m / moments) * minutes, 1 + m * (ticks // moments + 1)
            out.append("@ holds %d %d %d %d %d %d 10 0 %d %d %d" % (
                n, tick, n * ticks + tick, 30 + round(nodes * at) + m % 3, round(lost * at), 1640 + round((nodes + lost + objects) * at) + m,
                (404 + 3 * (n > 0) + memory * n * minutes + 33 * sum(n >= one for one in steps)) * 1024, fresh[n % len(fresh)] * 1024,
                (6 + kept * n * minutes) * 1024 if n in (rounds // 3 - 1, rounds - 1) else 0))
    return "\n".join(out)


class TestPlayedOverAndOver(unittest.TestCase):
    def looked(self, said, ticks=7200):
        return growth.of_rounds(said, ticks, LEAST, THINGS)

    def test_what_every_round_leaves_behind_is_found_to_the_last_node(self):
        self.assertEqual(self.looked(over_and_over(nodes=60, objects=60, memory=15.4)),
                         {"minutes": 23.7, "rounds": 12, "memory": 15.4, "nodes": 60.0, "objects": 120.0})
        self.assertEqual(self.looked(over_and_over(lost=10))["lost"], 10.0)

    def test_a_game_that_clears_away_grows_nowhere(self):
        self.assertEqual(self.looked(over_and_over()), {"minutes": 23.7, "rounds": 12, "memory": 0.0})

    def test_rubbish_that_c_sharp_lets_lie_is_no_growth(self):
        heaps = [n * 9 for n in range(12)]  # nobody has cleared away yet, and the program takes as much more
        said = "\n".join(one.rsplit(" ", 3)[0] + " %d %d 0" % ((404 + heaps[int(one.split()[2])]) * 1024, heaps[int(one.split()[2])] * 1024)
                         for one in over_and_over().splitlines() if one.startswith("@ holds"))
        self.assertEqual(self.looked(said)["memory"], 0.0)

    def test_what_c_sharp_still_holds_after_it_has_cleared_away_is_found_also_where_the_program_takes_it_in_large_steps(self):
        self.assertEqual(self.looked(over_and_over(steps=(4, 8)))["memory"], 0.0, "nobody knows what that was")
        self.assertEqual(self.looked(over_and_over(steps=(4, 8), kept=4.2))["memory"], 4.2)
        self.assertEqual(self.looked(over_and_over(kept=1.0))["memory"], 0.0, "16 MB in 16 minutes matter to nobody")
        self.assertAlmostEqual(self.looked(over_and_over(ticks=1200, kept=12), 7200)["memory"], 2, delta=.1, msg="a slow computer, and it may have come with each new round")

    def test_a_computer_that_was_too_slow_says_nothing(self):
        self.assertIsNone(self.looked(over_and_over(rounds=7, memory=50)))
        self.assertIsNone(self.looked(over_and_over(ticks=600, memory=50), 600), "that are two minutes")
        self.assertIsNone(self.looked(""))

    def test_a_slow_computer_does_not_come_equally_far_in_each_round_and_that_is_no_growth(self):
        lines = [[line for line in over_and_over().splitlines() if line.startswith("@ holds %d " % n)] for n in range(12)]
        for more in (1, -1):  # within a round there are more and more things, or fewer and fewer, and a new round has as many as the one before
            said = []
            for n, its in enumerate(lines):
                for m, line in enumerate(its[:1 + n // 2]):  # and each goes further than the last one
                    words = line.split()
                    words[5] = str(400 + more * 60 * m)
                    said.append(" ".join(words))
            self.assertEqual(self.looked("\n".join(said)), {"minutes": 23.7, "rounds": 12, "memory": 0.0}, more)

    def test_what_each_new_round_leaves_behind_does_not_count_more_often_where_a_slow_computer_plays_only_a_piece_of_each(self):
        def pieces(a_minute=0, a_round=0):
            out, ticks = [], 0
            for n in range(12):
                for tick in range(1, (1000, 3000)[n % 2], 601):
                    out.append("@ holds %d %d %d %d 0 1640 10 0 %d 2048 0" % (n, tick, ticks + tick, 30 + a_round * n + round(a_minute * (ticks + tick) / 3600), 404 * 1024))
                ticks += (1000, 3000)[n % 2]
            return self.looked("\n".join(out))["nodes"]
        self.assertAlmostEqual(pieces(a_minute=60), 60, delta=2)
        self.assertAlmostEqual(pieces(a_round=20), 10, delta=1, msg="20 in each round, and one of two minutes each time")
        self.assertAlmostEqual(pieces(a_minute=60, a_round=20), 70, delta=4)

    def test_it_says_where_to_look(self):
        for which, words in (({"nodes": 60}, "AddChild"), ({"lost": 60}, "RemoveChild"), ({"objects": 60}, "pictures, sounds"), ({"memory": 20}, "a list that is only added to")):
            self.assertIn(words, growth.where_to_look(self.looked(over_and_over(**which))), which)


def grown(memory=0.0, nodes=0.0, by="studio", piece="T-0001", **more):
    return dict(LIGHT, at=more.pop("at", "2027-01-01T10:00:00Z"), by=by, piece=piece, grows={"minutes": 24.0, "memory": memory, **({"rounds": 12} if by == "studio" else {}),
                                                                                            **({"nodes": nodes} if nodes else {})}, **more)


class TestTooMuch(unittest.TestCase):
    def heavy(self, *lines, kind="computer"):
        return [(one["what"], one["now"]) for one in weight.too_heavy(list(lines), kind)]

    def test_every_limit_has_its_reason_and_a_larger_computer_never_gets_less(self):
        known = weight.limits()
        for what in weight.GROWTH:
            small, usual, large = (known["for"][kind]["takes"][what] for kind in weight.KINDS)
            self.assertTrue(0 < small < usual < large, what)
            self.assertTrue(what in known["why"] and what in known["matters"] and what in weight.SAYS, what)
        self.assertEqual(known["for"]["computer"]["takes"]["grows"] * growth.EVENING, 480, "a quarter of what it may take, as `why` says")

    def test_one_look_of_the_studio_is_enough(self):
        self.assertEqual(self.heavy(grown(12.3)), [("grows", 12.3)])
        self.assertEqual(self.heavy(grown(nodes=60.0)), [("piles", 60.0)])
        self.assertEqual(self.heavy(grown(3.0, nodes=10.0)), [])
        self.assertEqual(self.heavy(grown(3.0, nodes=10.0), kind="laptop"), [("grows", 3.0), ("piles", 10.0)])
        self.assertEqual(self.heavy(grown(12.3), grown(0.0)), [], "it is mended")
        self.assertEqual(self.heavy(grown(12.3), dict(LIGHT, by="studio")), [("grows", 12.3)], "nobody has looked since")

    def test_what_a_person_has_played_counts_when_it_is_so_twice(self):
        play = grown(12.0, by="play")
        self.assertEqual(self.heavy(play), [])
        self.assertEqual(self.heavy(play, play), [("grows", 12.0)])
        self.assertEqual(self.heavy(play, grown(0.0), play), [("grows", 12.0)], "the stand-in does not do all that somebody does")
        self.assertEqual(self.heavy(play, grown(0.0, by="play"), play), [])
        self.assertEqual(self.heavy(play, dict(play, computer="another")), [])
        self.assertEqual(self.heavy(play, play, grown(0.0, piece="T-0002")), [], "that was the game of before")

    def test_what_a_person_has_built_is_no_rubbish(self):
        play = grown(nodes=90.0, by="play")
        self.assertEqual(self.heavy(play, play), [])

    def test_a_line_from_before_there_was_this_says_nothing(self):
        for its in ({}, {"grows": None}, {"grows": 5}, {"grows": {"memory": None}}):
            self.assertEqual(self.heavy(dict(LIGHT, by="studio", **its)), [])


class TestTheMending(NextBase):
    def setUp(self):
        super().setUp()
        self.slice()
        self.ticket("T-0001", "done")

    def measured(self, *lines):
        file = self.game / weight.RECORD
        file.parent.mkdir(exist_ok=True)
        with file.open("a", encoding="utf-8") as out:
            for one in lines:
                out.write(json.dumps(dict(one, at=weight.fc._now())) + "\n")

    def heavy(self):
        return [i for i in self.items()["now"] if i["kind"] == "heavy"]

    def mended(self, **more):
        with contextlib.redirect_stdout(io.StringIO()):
            tid = weight.mend(self.game)
        file = self.game / "tickets" / (tid + ".md")
        text = file.read_text(encoding="utf-8")
        file.write_text(records.set_front_matter(text, "stage", "done"), encoding="utf-8")
        self.emit("ticket.moved", ticket=tid, data={"to": "done"})
        return text

    def test_it_becomes_a_piece_by_itself_that_says_where_to_look(self):
        self.measured(grown(), grown(12.3, 60.0, piece="T-0005"))
        self.assertEqual([i["key"] for i in self.heavy()], ["heavy demo grows piles"])
        self.assertIn("needs more and more the longer one plays", self.heavy()[0]["text"])
        text = self.mended()
        for known in ("title: Make the game lighter: it needs more with every minute", "take --grows", "at most 4 (it was 12, and 0 before that)", "at most 20 (it was 60, and 0 before that)", "12 times over, 24 minutes",
                      "It did not grow yet with T-0001.", "60 more nodes in the tree", "QueueFree"):
            self.assertIn(known, text)
        self.assertEqual(ticket.c1_problems(text), [])
        self.assertEqual(self.heavy(), [])

    def test_it_is_not_begun_again_when_nothing_has_changed_and_it_is_when_it_comes_back(self):
        self.measured(grown(12.3))
        self.mended()
        self.measured(grown(12.0, piece="T-0002"))
        self.assertEqual(self.heavy(), [], "it was tried")
        self.measured(grown(piece="T-0003"), grown(9.0, piece="T-0004"))
        self.assertEqual(len(self.heavy()), 1)

    def test_what_only_a_person_sees_is_not_begun_again_because_the_studio_does_not_see_it(self):
        play = grown(12.0, by="play")
        self.measured(play, grown(0.0), play)
        self.assertIn("a person played", self.mended())
        self.measured(grown(0.0, piece="T-0002"), dict(play, piece="T-0002"), dict(play, piece="T-0002"))
        self.assertEqual(self.heavy(), [])


class TestTheCard(NextBase):
    def card(self, *lines):
        (self.game / pulse.RECORD).parent.mkdir(exist_ok=True)
        (self.game / pulse.RECORD).write_text("".join(json.dumps(one) + "\n" for one in lines), encoding="utf-8")
        return pulse.card(self.game)

    def test_the_card_and_the_agents_hear_what_it_comes_to(self):
        its = self.card(dict(line("T-0001"), grows=grown(12.0, 60.0)["grows"]))
        self.assertEqual(its["grows"], {"memory": 12.0, "piles": 60.0, "minutes": 24.0, "by": "studio", "much": True, "sure": True})
        self.assertEqual((its["numbers"]["memory"]["word"], its["numbers"]["memory"]["tone"]), ("more and more", "fair"))
        self.assertIn("t needs more and more the longer one plays", its["sentence"])
        said = "\n".join(pulse.told(self.game))
        self.assertIn("The same recording 12 times over, 24 minutes of play: With every minute it needs 12 MB more of memory and 60 more nodes, after two hours 1440 MB and 7,200 nodes.", said)
        self.assertIn("TOO HEAVY: 12 MB more memory with every minute one plays, and the limit is 4", said)

    def test_what_a_person_has_seen_once_is_said_and_not_yet_sure(self):
        its = self.card(line("T-0001"), dict(line("T-0001", by="play"), grows=grown(12.0, by="play")["grows"]))
        self.assertEqual((its["grows"]["much"], its["grows"]["sure"], its["grows"]["piles"], its["beyond"]), (True, False, None, []))

    def test_a_game_that_stays_as_it_is_says_so_to_agents_and_one_that_nobody_has_looked_at_says_nothing(self):
        self.assertFalse(self.card(dict(line("T-0001"), grows=grown()["grows"]))["grows"]["much"])
        self.assertIn("It needs no more at the end than before", "\n".join(pulse.told(self.game)))
        for its in ({}, {"grows": {"memory": None}}):
            self.assertIsNone(self.card(dict(line("T-0001"), **its))["grows"])
            self.assertNotIn("minutes of play", "\n".join(pulse.told(self.game)))

    def test_a_play_of_three_minutes_leaves_it_in_the_record(self):
        file = self.tmp / "how.jsonl"
        file.write_text("".join(json.dumps(one) + "\n" for one in ({"pulse": 1, "real_card": True}, *(dict(second(n), memory=300 + n // 5, nodes=40 + n) for n in range(1, 400)))), encoding="utf-8")
        its = pulse.read(file)["grows"]
        self.assertAlmostEqual(its["memory"], 12, delta=.5)
        self.assertAlmostEqual(its["nodes"], 60, delta=2)


class TestWhenItIsTime(TestOneAfterTheOther):
    """It costs minutes, and so it is not done with each piece."""
    look = staticmethod(lambda lines: pulse.time_to_look(lines, "computer"))

    def test_when_nobody_has_looked_when_it_grew_and_after_five_pieces(self):
        plain = [dict(LIGHT, by="studio", piece="T-%04d" % n) for n in range(1, 9)]
        self.assertTrue(self.look([]))
        self.assertTrue(self.look(plain[:1]))
        self.assertFalse(self.look([grown()]))
        self.assertFalse(self.look([grown(), *plain[1:4]]))
        self.assertTrue(self.look([grown(), *plain[1:5]]), "with this one it is the fifth")
        self.assertTrue(self.look([grown(12.0), *plain[1:2]]), "was it mended?")
        self.assertTrue(self.look([grown(nodes=60.0)]))
        self.assertTrue(self.look([grown(), grown(12.0, by="play")]))
        self.assertFalse(self.look([grown(), grown(by="play")]))
        self.assertFalse(self.look([grown(1.5), *plain[1:2]]), "that little may be")
        self.assertFalse(self.look([dict(grown(), grows={"memory": None}), *plain[1:2]]), "here nobody can see it, and it is not tried each time")

    def ready(self, cmd, *_, **__):
        self.asked = "--grows" in cmd
        ran = super().ready(cmd)
        into = Path(cmd[cmd.index("--into") + 1]) / "ready.json"
        if self.asked:
            into.write_text(json.dumps({**json.loads(into.read_text(encoding="utf-8")), "grows": {"minutes": 24.0, "rounds": 12, "memory": 0.0}}), encoding="utf-8")
        return ran

    def test_what_comes_of_it_stands_in_the_line_and_the_next_one_goes_without(self):
        self.closed = mock.Mock()
        self.assertEqual(self.take(True)["grows"]["rounds"], 12)
        self.assertTrue(self.asked)
        self.assertNotIn("grows", self.take(True))
        self.assertFalse(self.asked)

    def test_a_game_that_cannot_be_begun_anew_is_measured_all_the_same(self):
        values, said = mock.Mock(ticks=7200), []
        values.verdict.return_value = "the game printed errors: nobody here can begin the round anew"
        with mock.patch.object(pulse, "_undisturbed", return_value=godot_run.Ran(1, "", "")), mock.patch.object(pulse, "_wait_for_them"), \
                mock.patch.object(pulse, "_godot_line", return_value=[]):
            self.assertEqual(pulse._over_and_over("godot", self.tmp, values, {}, said.append), {"memory": None})
        self.assertIn("nobody can say", said[0])


class ThePage(PageTests):
    GROWS = {"memory": 12.0, "piles": 60.0, "minutes": 24.0, "by": "studio", "much": True, "sure": True}

    def test_it_says_what_becomes_of_it_in_an_evening(self):
        said = self.shown(card(grows=self.GROWS, beyond=[{"number": "grows", "now": 12.0, "may": 4}]))
        self.assertRegex(said, "It needs 12.MB more with every minute one plays. After two hours that is 1[.,]4.GB.")
        self.assertIn("The studio finds out why and mends it by itself", said)
        self.assertNotIn("Play it once more", said)
        self.assertRegex(self.shown(card(grows=dict(self.GROWS, memory=4.4))), "It needs 4[.,]4 MB more with every minute one plays. After two hours that is 528.MB.")
        self.assertNotIn("undefined", said)

    def test_what_was_seen_once_is_said_with_what_comes_of_it(self):
        self.assertIn("Play it once more. If it is so again, the studio finds out why", self.shown(card(grows=dict(self.GROWS, by="play", piles=None, sure=False))))

    def test_things_that_stay_are_said_when_the_memory_hardly_grows(self):
        self.assertRegex(self.shown(card(grows=dict(self.GROWS, memory=0.0))), "60 more things stay in it that nobody needs any more. After two hours those are 7.200.")

    def test_a_game_that_stays_as_it_is_says_nothing_of_it_until_one_asks_for_the_memory(self):
        opened = "runsOpen = { slug, id: 'memory' }; return said(drawn('pulse'));"
        still = card(grows=dict(self.GROWS, memory=0.0, piles=0.0, much=False, sure=False))
        for its in (card(), card(grows=None), still):
            self.assertNotIn("every minute", self.shown(its))
        self.assertIn("With every minute one playsno more", self.shown(still, opened))
        self.assertNotIn("every minute", self.shown(card(grows=None), opened))
        self.assertRegex(self.shown(card(grows=self.GROWS), opened), "With every minute one plays12.MB moreAfter two hours1[.,]4.GB more")


@unittest.skipUnless(GODOT and shutil.which("dotnet"), "no Godot or no dotnet")
class GodotTests(Base):
    """The small game of the template, which makes a node in every second and never frees it when it is told to, and remembers 170 KB more in a list."""
    HELD = "private static readonly System.Collections.Generic.List<byte[]> Held = new System.Collections.Generic.List<byte[]>();\n\n        "
    LEAKS = """if (System.Environment.GetEnvironmentVariable("LEAKS") == "yes" && Runner.World.Tick % 60 == 1)
            {
                AddChild(new Node2D());
                for (int i = 0; i < 170; i++) Held.Add(new byte[1000]);
            }"""

    def test_a_game_that_lets_nothing_go_is_found_and_the_same_game_without_that_is_not(self):
        game = self.tmp / "games" / "pong"
        shutil.copytree(REPO / "templates" / "godot-game", game, ignore=godot_run.LEFT_OUT)
        godot_run.setup(game)
        view = game / "Assets/Game/PongView.cs"
        begins = "protected override void Live()\n        {\n"
        text = view.read_text(encoding="utf-8")
        self.assertEqual(text.count(begins), 1)
        view.write_text(text.replace(begins, self.HELD + begins + "            " + self.LEAKS + "\n"), encoding="utf-8", newline="\n")
        said = []
        with godot_run._Work() as work:
            tape = json.loads(godot_run._round(game, work, None, 1, said.append)[0].read_text(encoding="utf-8"))
            tape.update(ticks=min(1800, tape["ticks"]), commands=[one for one in tape["commands"] if one[0] <= 1800])
            (work / "tape.json").write_text(json.dumps(tape), encoding="utf-8")
            self.assertIsNone(godot_run.prepare(GODOT, game, work / "game", keep=True, tape=True, pulse=pulse._lay))
            values = godot_run._Recorded(work / "tape.json", lambda _: None)
            also = values.put_into(work / "game", work / "home")
            with mock.patch.object(pulse, "GOES_ON", 5):
                stays, leaks = (pulse._over_and_over(GODOT, work, values, {**also, "LEAKS": word}, said.append) for word in ("no", "yes"))
        if None in (stays["memory"], leaks["memory"]) and "too slow" in " ".join(said):
            self.skipTest("this computer has too much else to do: %s" % said)
        self.assertEqual(stays, {"minutes": stays["minutes"], "rounds": 12, "memory": 0.0}, said)
        self.assertAlmostEqual(leaks["nodes"], 60, delta=6, msg=said)
        self.assertTrue(any(one.endswith(" Node2D under PongView") for one in leaks["made"]), leaks)
        if leaks["minutes"] > 11 * tape["ticks"] / 3600:  # this computer came to the end of the recording in each round: else nobody knows how much comes with each of them
            self.assertAlmostEqual(leaks["memory"], 60 * 170 / 1024, delta=1.5, msg=said)


# The tests of the classes that these stand on run in their own file.
for its, of in ((TestWhenItIsTime, TestOneAfterTheOther), (ThePage, PageTests)):
    for name in [name for name in dir(of) if name.startswith("test_")]:
        setattr(its, name, None)
del its, of, NextBase, PageTests, TestOneAfterTheOther


if __name__ == "__main__":
    unittest.main()
