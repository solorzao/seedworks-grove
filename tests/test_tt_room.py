"""What was left to mend in the room for models and in the pins (C16, C19), each with the promise that holds now. No Godot: its pictures are pretended ones."""
import json
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "dashboard"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import on_the_page  # noqa: E402
from test_m_dashboard import RouteBase  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
import test_qr_room  # noqa: E402
import test_qr_rounds  # noqa: E402
import test_qr_shelf  # noqa: E402
import test_qx_pins  # noqa: E402
import factory_common as fc  # noqa: E402
import godot_run  # noqa: E402
import models  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import studio_view  # noqa: E402
import ticket  # noqa: E402
import versions  # noqa: E402
import wish  # noqa: E402
import worktree as wt  # noqa: E402


def one(mid, name, kind="things", place="Assets/Game/View.cs:1", **more):
    return dict({"id": mid, "name": name, "kind": kind, "count": 1, "from": place}, **more)


class TestWhatItIsCalled(test_qr_room.Case):
    def named(self, *some, code=""):
        (self.game / "Assets/Game/View.cs").write_text(code, encoding="utf-8")
        return models._told_apart(list(some), self.game)

    def test_five_houses_of_one_line_are_all_called_house(self):
        some = [one("houses", "Houses", kinds=5), *(one("houses-%d" % n, "Houses %d" % n, like="houses") for n in range(2, 6))]
        self.assertEqual(self.named(*some), ["House", "House 2", "House 3", "House 4", "House 5"])

    def test_two_cats_are_told_apart_by_their_colour(self):
        cats = [one("cat", "Cat", "animals", tint="3b3a40"), one("cat-2", "Cat 2", "animals", tint="f4efe6"), one("dog", "Dog", "animals", tint="8a5a34")]
        self.assertEqual(self.named(*cats), ["Black cat", "White cat", "Dog"])
        cats[0]["tint"] = "f6f3ee"
        self.assertEqual(self.named(*cats), ["Cat", "Cat 2", "Dog"], "two white ones have their numbers")
        self.assertEqual([models.colour(code) for code in ("d23b2f", "e08a3a", "8a5a34", "6f9a55", "36567a", "808285")], ["red", "orange", "brown", "green", "blue", "grey"])

    def test_a_drawing_whose_name_says_only_where_it_is_has_what_its_file_says(self):
        self.assertEqual(self.named(one("far", "Far", "drawings", "Assets/Art/far-mill.svg"), one("fox", "Fox", "drawings", "Assets/Art/fox-body.svg")), ["Far mill", "Fox"])

    def test_the_lantern_on_a_post_of_the_kit_is_a_street_lamp(self):
        self.assertEqual(self.named(one("post", "Post"), code="_space.Post(_space.At(1, 2)); // his lantern\n"), ["Street lamp"])
        self.assertEqual(self.named(one("post", "Post"), code="Fence(_post);\n"), ["Post"], "what the game itself calls so stays so")


class TestTheList(test_qr_room.Case):
    def test_when_only_the_names_are_new_the_list_is_old_and_no_picture_is(self):
        hanne = {**test_qr_room.HANNE, "turn": test_qr_room.TURN, "print": "a"}
        self.made(hanne)
        of, kit = models.print_of(self.game), models._kit(self.game)
        newer = self.root / "models.py"
        newer.write_text("# other names", encoding="utf-8")
        with mock.patch.object(models, "_print_of", side_effect=lambda folder, names, was=models._print_of: was(folder, names) + ("newer" if "models.py" in names else "")):
            self.assertFalse(models.up_to_date(self.game), "Look again helps")
            self.assertNotEqual(models.print_of(self.game), of)
            self.assertEqual(models._kit(self.game), kit)
            self.made(hanne)
            self.assertEqual(self.had, {"hanne": "a"}, "and Godot is told that her picture is there")

    def test_it_says_that_there_are_more_than_it_shows(self):
        its = {"models": [dict(test_qr_room.HANNE)], "more": 7}
        self.assertIn("7 more things", "\n".join(models.told(its)))
        self.assertNotIn("more things", "\n".join(models.told(dict(its, more=0))))

    def test_a_copy_plays_the_long_recording_of_its_game_while_the_rules_are_the_same(self):
        """In a ticket's copy 32 things were found and in the game 35: git keeps no played round, so what came late was missing."""
        copy = self.root / "games/.worktrees/owl-T-0003/games/owl"
        shutil.copytree(self.game, copy)
        its = self.game / godot_run.ROUND
        its.parent.mkdir(parents=True, exist_ok=True)
        its.write_text('{"ticks": 9000}', encoding="utf-8")
        short = '{"ticks": 60}'
        with mock.patch.object(fc, "own_game", lambda folder: self.game if folder == copy else None), \
                mock.patch.object(godot_run, "_round", side_effect=lambda game, work, *a: ((work / "short.json").write_text(short, encoding="utf-8") and work / "short.json", 0, 0)):
            self.assertEqual(models._recording(copy, self.root, print), its)
            (copy / "Assets/Sim/World.cs").write_text("// other rules", encoding="utf-8")
            self.assertEqual(models._recording(copy, self.root, print), self.root / "short.json", "a recording of other rules tells of another game")


class TestTheyTakeOne(test_qr_rounds.Rounds):
    def shelf(self):
        folder = self.game / ".studio/models"
        (folder / "models.json").write_text(json.dumps({"made": "x", "of": "x", "why": "", "models": [test_qr_shelf.model("hanne")]}), encoding="utf-8")
        view = on_the_page(studio_view.build)
        return next(m for g in view["games"] for m in (g["models"] or studio_view._models(self.game, "pong", [], [], None, view["game"]["pong"]["tickets"]["list"]))["models"])

    def lands(self, tid):
        self.move(tid, "qa")
        self.yes("verify", tid, role="qa")
        self.yes("land", tid)

    def test_the_card_says_at_the_choice_itself_that_the_new_ones_are_kept(self):
        self.two()
        qid = self.asked()
        leave = question.everything()[qid]["fields"][0]["choices"][-1]
        self.assertEqual(leave["means"], "The new versions are kept")

    def test_the_one_in_the_game_is_known_also_when_another_was_taken_later(self):
        self.two()
        self.click(self.asked(), "v1b")
        self.assertEqual(self.shelf()["there"], "", "it is on its way")
        self.lands("T-0003")
        self.assertEqual(self.shelf()["there"], "1b")
        self.click(self.asked("1a"), "v1a")
        now = self.shelf()
        self.assertEqual((now["taken"], now["there"]), ("1a", "1b"))
        self.lands(self.now()["ticket"])
        self.assertEqual(self.shelf()["there"], "1a")
        self.refuses("ask", self.game, "hanne", "1a", says="in the game already")

    def test_one_that_does_not_fit_any_more_is_not_promised_as_it_was_seen(self):
        self.two()
        qid = self.asked()
        with mock.patch.object(versions, "_lay", lambda *a: False):
            self.click(qid, "v1a")
        its = question.everything()[qid]
        self.assertEqual((its["state"], its["outcome"]), ("closed", versions.ONCE_MORE))
        now = self.shelf()
        self.assertEqual((now["taken"], now["anew"]), ("1a", True))

    def test_one_that_fits_goes_in_as_they_saw_it(self):
        self.two()
        qid = self.asked()
        self.click(qid, "v1a")
        self.assertIn("like this", question.everything()[qid]["outcome"])
        self.assertFalse(self.shelf()["anew"])


class TestANameOfTheirOwn(test_qr_rounds.Rounds):
    def setUp(self):
        super().setUp()
        folder = self.game / ".studio/models"
        folder.mkdir(parents=True)
        (folder / "models.json").write_text(json.dumps({"made": "x", "models": [test_qr_shelf.model("hanne")]}), encoding="utf-8")

    def test_the_studio_uses_it_everywhere_until_they_take_it_back(self):
        old = versions.name_of(self.game, "hanne")
        on_the_page(lambda: versions.name_it(self.game, "hanne", " The  lighthouse keeper "))
        self.assertEqual((versions.name_of(self.game, "hanne"), studio_view.models_of(self.game)["models"][0]["name"]), ("The lighthouse keeper",) * 2)
        self.begun()
        self.assertIn("New versions of The lighthouse keeper", records.read_text(self.game / "tickets/T-0003.md"))
        on_the_page(lambda: versions.name_it(self.game, "hanne", ""))
        self.assertEqual(versions.name_of(self.game, "hanne"), old)

    def test_no_agent_gives_a_name_and_none_is_given_to_what_is_not_there(self):
        for role in ("builder", "designer"):
            with mock.patch.dict(os.environ, {"STUDIO_ROLE": role}), self.assertRaises(wt.Blocked):
                versions.name_it(self.game, "hanne", "Mine")
        fc.emit("model.named", "x", project="pong", actor="system", data={"model": "hanne", "name": "Mine"})
        self.assertEqual(versions.named("pong"), {})
        with self.assertRaises(versions.Refused):
            on_the_page(lambda: versions.name_it(self.game, "nobody", "Mine"))


class TestTheRoutes(test_qx_pins.Pictures, RouteBase):
    def test_what_they_pointed_at_can_be_seen_again_and_nothing_else_can(self):
        self.lay()
        made = self.shown()
        self.assertEqual([w["seen"] for w in studio_view.build()["wishes"]], [True])
        status, headers, raw = self.ask("GET", "/api/pointed?project=demo&wish=" + made["id"])
        self.assertEqual((status, raw), (200, test_qr_shelf.SHEET))
        for asked in ("project=demo&wish=W-000000", "project=other&wish=" + made["id"], "project=demo&wish=../look", "project=demo", ""):
            self.assertEqual(self.ask("GET", "/api/pointed?" + asked)[0], 404, asked)

    def test_a_name_comes_by_a_click_and_a_wrong_one_is_refused(self):
        (self.game / ".studio/models").mkdir(parents=True)
        (self.game / ".studio/models/models.json").write_text(json.dumps({"made": "x", "models": [test_qr_shelf.model("hanne")]}), encoding="utf-8")
        status, _, _ = self.ask("POST", "/api/models", {"project": "demo", "id": "hanne", "name": "Grandmother"})
        self.assertEqual((status, versions.named("demo")), (200, {"hanne": "Grandmother"}))
        status, _, raw = self.ask("POST", "/api/models", {"project": "demo", "id": "gone", "name": "Grandmother"})
        self.assertEqual((status, json.loads(raw)["reason"]), (409, "This is not there any more. Look at what the game is made of once more."))
        for wrong in ({"id": "../x"}, {"id": 3}, {"name": 3}, {"name": "x" * 300}):
            self.assertEqual(self.ask("POST", "/api/models", dict({"project": "demo", "id": "hanne", "name": "x"}, **wrong))[0], 400, wrong)


class TestWhoeverBuildsSeesIt(test_qx_pins.Pictures, RouteBase):
    """No agent had to hand the picture on, so perhaps nobody did, and "Pin 2: brighter" says nothing without it."""
    def body(self, tid):
        return records.read_text(self.game / "tickets" / (tid + ".md"))

    def test_a_ticket_that_names_their_wish_shows_the_picture_and_says_what_the_numbers_mean(self):
        self.lay()
        made = self.shown()
        tid = on_the_page(lambda: ticket.new_ticket(self.game, "The moon is too small", acceptance=["- [ ] %s is answered" % made["id"]], out_of_scope=["- All else"]))
        for its in (".studio/pointed/%s.webp" % made["id"], "  > Pin 1: A bigger moon", "the game as it is now, at tick 812", "Each number stands beside the spot", "QA"):
            self.assertIn(its, self.body(tid))

    def test_one_of_a_request_in_their_words_has_it_although_nobody_named_the_wish(self):
        self.lay()
        made = self.shown()
        req = {"id": "R-0001", "ask": "A bigger moon"}
        lines = on_the_page(lambda: ticket._pointed_at(self.game, [], req))
        self.assertIn("  > Pin 1: A bigger moon", lines)
        self.assertEqual(on_the_page(lambda: ticket._pointed_at(self.game, ["Another thing"], {"id": "R-0002", "ask": "A faster fox please"})), [])
        self.assertIn(made["id"], "\n".join(lines))

    def test_a_ticket_without_wishes_is_as_it_was_and_c1_still_asks_what_is_wanted(self):
        self.lay()
        made = self.shown()
        tid = on_the_page(lambda: ticket.new_ticket(self.game, "For %s" % made["id"]))
        before, _, evidence = self.body(tid).partition("## Evidence")
        self.assertNotIn("pointed", before)
        self.assertIn("pointed/%s.webp" % made["id"], evidence)
        self.assertNotIn("pointed", self.body(on_the_page(lambda: ticket.new_ticket(self.game, "Something else"))))


if __name__ == "__main__":
    unittest.main()
