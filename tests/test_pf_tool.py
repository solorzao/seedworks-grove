"""How a game runs, as the studio measures it: tools/pulse.py. What starts Godot stands in a class of its own."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from studio_case import REPO, Base  # noqa: F401

sys.path.insert(0, str(REPO / "tools"))
import pulse  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
