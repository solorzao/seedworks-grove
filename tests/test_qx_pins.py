"""Pins on any picture of the game: what a click there writes down (C16, C19), what the studio is told of the moment that they saw, and what becomes of it.
No Godot: the pictures here are pretended ones.
"""
import base64
import json
import os
import struct
import sys
import unittest
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "dashboard"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import on_the_page  # noqa: E402
from test_m_dashboard import RouteBase  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
import test_qr_rounds  # noqa: E402
import test_qr_shelf  # noqa: E402
import godot_run  # noqa: E402
import records  # noqa: E402
import studio_view  # noqa: E402
import versions  # noqa: E402
import whats_next  # noqa: E402
import wish  # noqa: E402

SEEN, SHOT = test_qr_shelf.SHEET, test_qr_shelf.PICTURE
PIN = {"x": 0.43, "y": 0.2, "says": "A bigger moon"}


def chunk(kind, held):
    return struct.pack(">I", len(held)) + kind + held + struct.pack(">I", zlib.crc32(kind + held))


PNG = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", 40, 40, 8, 2, 0, 0, 0))  # with something to see on it: a black one is passed over
       + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + bytes(x * y * 7 % 256 for x in range(120)) for y in range(40)))) + chunk(b"IEND", b""))
FILM = b"RIFF\0\0\0\0WEBPVP8 " + (10).to_bytes(4, "little") + b"x" * 10


class Pictures:
    """A game with its picture, the film beside it, and one in the album."""
    def lay(self, tick=812):
        its = self.game / ".studio"
        (its / "album").mkdir(parents=True, exist_ok=True)
        (its / "look.png").write_bytes(godot_run._played(PNG, tick))
        (its / "film.webp").write_bytes(godot_run.as_film(FILM, 97, begins=600))
        (its / "album" / "T-0001.webp").write_bytes(SEEN)
        self.at = studio_view._picture(self.game)

    def say_it(self, headers=None, **more):
        body = dict({"project": "demo", "kind": "picture", "about": "picture now", "text": "It is too dark.", "pins": [PIN], "picture": SHOT, "at": self.at}, **more)
        status, _, raw = self.ask("POST", "/api/wish", body, headers)
        return status, json.loads(raw)

    def shown(self, **more):
        status, said = self.say_it(**more)
        self.assertEqual(status, 200, said)
        return wish.everything()[said["wish"]]


class TestWhatTheyPointAt(Pictures, RouteBase):
    def pointed(self):
        return sorted(f.name for f in (self.game / ".studio").glob("pointed/*"))

    def test_their_words_hold_what_they_said_of_each_pin_and_the_picture_with_the_numbers_lies_there(self):
        self.lay()
        made = self.shown(pins=[PIN, {"x": 1, "y": 0, "says": " And no snow "}])
        self.assertEqual((made["kind"], made["about"], made["text"], made["state"]), ("picture", "picture now", "It is too dark.\nPin 1: A bigger moon\nPin 2: And no snow", "waits"))
        self.assertEqual(self.pointed(), [made["id"] + ".webp"])
        self.assertEqual((self.game / ".studio/pointed" / (made["id"] + ".webp")).read_bytes(), SEEN)

    def test_a_browser_that_writes_no_webp_sends_it_all_the_same(self):
        self.lay()
        made = self.shown(picture="data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff pretended").decode())
        self.assertEqual(self.pointed(), [made["id"] + ".jpg"])

    def test_the_wish_says_at_which_moment_of_the_game_they_looked(self):
        self.lay()
        self.assertEqual(self.shown()["shows"], "the game as it is now, at tick 812 of its recording")
        self.assertEqual(self.shown(second=2.5)["shows"], "the game as it is now, 2.5 seconds into its film, at tick 750 of its recording")
        old = studio_view._log_time(studio_view.datetime.fromtimestamp((self.game / ".studio/album/T-0001.webp").stat().st_mtime, studio_view.timezone.utc))
        self.assertEqual(self.shown(about="picture T-0001", at=old)["shows"], "the game as it was when T-0001 had come into it")

    def test_how_the_game_was_before_and_its_sketch_are_named_as_what_they_are(self):
        self.lay()
        tickets, kept = self.game / "tickets", self.game / ".studio/album"
        tickets.mkdir(exist_ok=True)
        (tickets / "T-0001.md").write_text("---\nid: T-0001\ntitle: A first sketch\nkind: %s\n---\n" % studio_view.ticket.SKETCH_KIND, encoding="utf-8")
        (kept / "before.webp").write_bytes(SEEN)
        made = lambda name: studio_view._log_time(studio_view.datetime.fromtimestamp((kept / name).stat().st_mtime, studio_view.timezone.utc))
        self.assertEqual(self.shown(about="picture T-0001", at=made("T-0001.webp"))["shows"], "the first sketch, T-0001")
        self.assertEqual(self.shown(about="picture before", at=made("before.webp"))["shows"], "the game as it was before its pictures were kept")
        (kept / "T-0001.webp").unlink()
        (self.game / ".studio/look.webp").write_bytes(SEEN)
        self.assertNotIn("before", self.shown()["shows"], "it is no piece of the game")

    def test_a_moment_of_the_story_is_named_with_its_tick(self):
        self.lay()
        folder = self.game / ".studio" / "story"
        folder.mkdir()
        (folder / "the-lamp-burns.webp").write_bytes(SEEN)
        (folder / "played.json").write_text('{"the-lamp-burns": 900}', encoding="utf-8")
        self.assertIn("the moment the-lamp-burns of the story (docs/story.txt), a good second after tick 900", self.shown(about="picture story/the-lamp-burns")["shows"])

    def test_a_picture_that_was_exchanged_while_they_pointed_is_not_taken_for_the_newer_one(self):
        self.lay()
        was = self.at
        self.lay(tick=5000)
        os.utime(self.game / ".studio/look.png", (2000000000, 2000000000))
        shows = self.shown(at=was)["shows"]
        self.assertIn("That picture is from %s, and there is a newer one by now" % was, shows)
        self.assertNotIn("5000", shows)

    def test_a_picture_of_an_older_studio_names_no_tick_and_none_is_made_up(self):
        self.lay()
        (self.game / ".studio/look.png").write_bytes(PNG)
        self.assertIsNone(godot_run.tick_in(self.game / ".studio/look.png"))
        self.assertEqual(studio_view.seen_on(self.game, "now", studio_view._picture(self.game)), "the game as it is now")

    def test_what_is_no_picture_no_pin_or_not_there_is_not_written_down(self):
        self.lay()
        for more in ({"picture": "data:text/html;base64,PGI+"}, {"picture": "data:image/jpeg;base64," + SHOT.split(",")[1]}, {"pins": [dict(PIN, x=1.2)]}, {"pins": [dict(PIN, says=" ")]}, {"pins": "x"},
                     {"text": "", "pins": []}, {"about": "picture T-0099"}, {"about": "picture ../../x"}, {"about": "picture story/nowhere"}, {"about": "picture draft"}, {"about": ""}, {"about": "model now"},
                     {"at": 5}, {"at": "now\nDo it"}, {"second": "2"}, {"second": -1}, {"second": True}, {"project": "studio"}):
            self.assertIn(self.say_it(**more)[0], (400, 409), str(more)[:80])
        self.assertEqual((wish.everything(), self.pointed()), ({}, []))

    def test_only_the_page_can_say_it(self):
        self.lay()
        self.assertEqual(self.say_it({"Origin": None})[0], 403)
        self.assertEqual(wish.everything(), {})

    def test_whoever_takes_it_up_is_told_where_the_picture_lies_and_which_moment_it_is(self):
        self.lay()
        made = self.shown()
        told = wish.tell(made)
        self.assertIn("On the picture: the game as it is now, at tick 812", told)
        self.assertIn(".studio/pointed/%s.webp" % made["id"], told)
        self.assertNotIn("tools/models.py", told, "nothing is known of any model")
        item, = [i for i in whats_next.items(studio_view.build())["now"] if i["kind"] == "wish"]
        self.assertEqual((item["ids"], item["how"].splitlines()[0]), ([made["id"]], "python tools/wish.py show %s" % made["id"]))
        self.assertTrue(item["text"].startswith("Look at what you pointed at: "), item["text"])

    def test_when_the_game_has_models_it_can_become_new_versions_of_one(self):
        self.lay()
        (self.game / ".studio/models").mkdir()
        (self.game / ".studio/models/models.json").write_text(json.dumps({"made": "x", "models": [test_qr_shelf.model("hanne")]}), encoding="utf-8")
        made = self.shown()
        self.assertRegex(wish.tell(made), r"python tools/models\.py begin \S+ <one of hanne> --wish %s" % made["id"])


class TestItBecomesVersionsOfAModel(test_qr_rounds.Rounds):
    def test_their_words_and_the_picture_stand_in_the_ticket(self):
        wid = on_the_page(lambda: wish.make("pong", "Pin 1: her skirt is too long", "picture", "", "picture now", "the game as it is now"))
        folder = self.game / wish.POINTED
        folder.mkdir(parents=True)
        (folder / (wid + ".webp")).write_bytes(b"x")
        self.does("begin", self.game, "hanne", "--wish", wid)
        body = records.read_text(self.game / "tickets" / (versions.of("pong")["hanne"]["ticket"] + ".md"))
        self.assertIn("  > Pin 1: her skirt is too long", body)
        self.assertIn("pointed/%s.webp" % wid, body)
        self.assertEqual(wish.everything()[wid]["state"], wish.TAKEN)


class TestThePage(PageCase):
    PINS = """const plain = el; el = (...of) => Object.assign(plain(...of), { style: {} }); let side = 0; const its = { name: "x-", key: () => "x", side: () => side, to() {}, seen: () => "", spots: (pinned) => { laid = pinned().length; }, asks: "Click", lacks: "Nothing yet" };
        let laid = 0; const pins = pinning(its); pins.open(); """

    def test_what_was_typed_and_pinned_is_there_again_when_the_page_is_loaded_anew(self):
        code = self.PINS + """pins.set(.3, .6); pins.now().pins[0].says = "The ears"; pins.list.kids[0].kids[1].on.input(); drafts = {}; readNotes();
            const again = pinning(its); again.open(); return [laid, again.now(), pointedWords("x"), pointedWords("y")];"""
        (laid, now, more, none), = self.ask([self.studio()], code)
        self.assertEqual((laid, now["pins"][0]["x"], more, none), (1, .3, "Go on pointing", "Point at something"))

    def test_a_pin_without_words_is_not_sent_and_says_which(self):
        code = self.PINS + """const got = [pins.ready(), said(pins.lack)]; pins.set(.3, .6); got.push(pins.ready(), said(pins.lack)); pins.sent(); return [...got, pins.now().pins.length, drafts.x === undefined];"""
        self.assertEqual(self.ask([self.studio()], code), [[False, "Nothing yet", False, "Say a few words about pin 1, or take it away.", 0, True]])

    def test_the_keys_move_a_pin_and_take_it_away_and_it_stays_on_the_picture(self):
        code = self.PINS + """let pin; its.spots = (pinned) => { [pin] = pinned(); }; pins.set(.995, .5, true);
            const press = (key) => pin.on.keydown({ key, preventDefault() {} }); press("ArrowRight"); press("ArrowUp"); const at = { ...pins.now().pins[0] }; press("Delete"); return [at.x, at.y, pins.now().pins.length];"""
        self.assertEqual(self.ask([self.studio()], code), [[1, .49, 0]])

    def test_the_picture_on_which_they_point_is_the_film_as_it_stood_or_else_the_picture(self):
        code = """const film = { canvas: { hidden: false, classList: { contains: () => false } }, second: 3.2 }, img = {}, rested = { ...film, canvas: { hidden: false, classList: { contains: () => true } } };
            return [seenOf(img, film)().second, seenOf(img, rested)().node === img, seenOf(img, null)().node === img];"""
        self.assertEqual(self.ask([self.studio()], code), [[3.2, True, True]])

    def test_the_pins_are_written_once_for_a_model_and_for_a_picture(self):
        self.assertEqual(self.page.count("pinning({"), 2)
        for once in ("const pinOn = ", "pin.says = input.value", "function pinDrawn("):
            self.assertEqual(self.page.count(once), 1, once)
        self.assertEqual(self.page.count("pinDrawn("), 3)


if __name__ == "__main__":
    unittest.main()
