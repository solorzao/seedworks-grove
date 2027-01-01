"""The album of a game (tools/album.py): one picture of each piece that went into it, and what the dashboard says of them (C16, P5)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from test_m_studio_view import ViewBase  # noqa: E402
import album  # noqa: E402
import godot_run  # noqa: E402
import studio_view  # noqa: E402
import ticket  # noqa: E402

PNG, END = b"\x89PNG\r\n\x1a\n" + b"\0" * 25, b"IEND\xaeB`\x82"
SMALL = b"RIFF\x0a\0\0\0WEBPsmall."


def reel(held):
    """A film as Godot and godot_run.py make it, as far as anything here reads it."""
    held += b"." * (len(held) % 2)
    held = held.ljust(12)  # its first ten bytes say how large it is
    return godot_run.as_film(b"RIFF\0\0\0\0WEBPVP8 " + len(held).to_bytes(4, "little") + held, 34)


def shoot(game, at, look=PNG + b"large" + END, film=None, small=True):
    """What `godot_run.py picture` leaves in a game at this second."""
    studio = Path(game) / ".studio"
    studio.mkdir(parents=True, exist_ok=True)
    for name, held in (("look.png", look), ("look.webp", look and (SMALL if small is True else small)), ("film.webp", film and reel(film)), ("film.png", None)):
        file = studio / name
        file.unlink(missing_ok=True)
        if held:
            file.write_bytes(held)
            os.utime(file, (at, at))


class TestAlbum(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.game, self.copy = (Path(folder.name).resolve() / name for name in ("game", "copy"))
        self.game.mkdir()

    def names(self):
        return sorted(p.name for p in (self.game / album.ALBUM).iterdir()) if (self.game / album.ALBUM).exists() else []

    def test_a_piece_leaves_its_small_picture_and_its_film_behind(self):
        shoot(self.copy, 1000, film=b"a long reel")
        self.assertTrue(album.keep(self.game, "T-0002", self.copy))
        self.assertEqual(self.names(), ["T-0002.film-34-10-10.webp", "T-0002.webp"])
        one = album.of(self.game)["T-0002"]
        self.assertEqual(one["film"].read_bytes(), reel(b"a long reel"), "as sharp as it was")
        self.assertEqual((one["file"].read_bytes(), one["file"].stat().st_mtime, one["moves"]), (SMALL, 1000, {"moments": 34, "across": 10, "rate": 10}))
        shoot(self.copy, 2000)  # it lands once more, and was not filmed
        self.assertTrue(album.keep(self.game, "T-0002", self.copy))
        self.assertEqual((self.names(), album.of(self.game)["T-0002"]["film"]), (["T-0002.webp"], None))

    def test_the_film_of_an_older_studio_leaves_its_small_copy_behind(self):
        shoot(self.copy, 1000)
        for name, held in (("film.png", godot_run.as_film(PNG + b"large" + END, 34)), ("film.webp", SMALL)):
            (self.copy / ".studio" / name).write_bytes(held)
            os.utime(self.copy / ".studio" / name, (1000, 1000))
        self.assertTrue(album.keep(self.game, "T-0002", self.copy))
        one = album.of(self.game)["T-0002"]
        self.assertEqual((one["film"].name, one["film"].read_bytes(), one["moves"]["moments"]), ("T-0002.film-34-10-10.webp", SMALL, 34))
        for name in ("film.webp", "film.png"):  # the half of one never comes in, and without its small copy the film itself does
            file = self.copy / ".studio" / name
            file.write_bytes(file.read_bytes()[:-3])
            os.utime(file, (1000, 1000))
            album.keep(self.game, "T-0002", self.copy)
            film = album.of(self.game)["T-0002"]["film"]
            self.assertEqual(film and film.suffix, ".png" if name == "film.webp" else None, name)

    def test_a_small_copy_of_another_moment_is_not_taken_for_it(self):
        shoot(self.copy, 1000)
        os.utime(self.copy / ".studio/look.webp", (900, 900))
        self.assertTrue(album.keep(self.game, "T-0002", self.copy))
        self.assertEqual(self.names(), ["T-0002.png"])  # the picture itself, as from an older studio

    def test_nothing_large_comes_into_it(self):
        shoot(self.copy, 1000, film=b"x" * album.MOST, small=False)
        self.assertTrue(album.keep(self.game, "T-0002", self.copy))
        self.assertEqual(self.names(), ["T-0002.png"])  # without its film
        shoot(self.copy, 1000, look=PNG + b"x" * album.MOST + END, small=False)
        self.assertFalse(album.keep(self.game, "T-0003", self.copy))
        self.assertEqual(self.names(), ["T-0002.png"])

    def test_a_piece_without_a_picture_leaves_nothing_and_stops_nothing(self):
        self.assertFalse(album.keep(self.game, "T-0002", self.copy))
        self.assertEqual((self.names(), album.of(self.game)), ([], {}))
        shoot(self.copy, 1000)
        with mock.patch.object(album.shutil, "copy2", side_effect=OSError(28, "the disk is full")):  # on Windows it copies without copyfile
            self.assertFalse(album.keep(self.game, "T-0002", self.copy))
        self.assertEqual(album.of(self.game), {})

    def test_what_is_half_written_or_no_picture_does_not_come_in_and_pushes_out_nothing(self):
        """The page showed the half of a picture for good, and a better one of the same piece was gone."""
        shoot(self.copy, 1000, film=b"a long reel")
        album.keep(self.game, "T-0002", self.copy)
        for raw in (b"", b"<html>", PNG + b"lar"):
            shoot(self.copy, 2000, look=raw, small=False)
            self.assertFalse(album.keep(self.game, "T-0002", self.copy), raw)
            self.assertEqual(self.names(), ["T-0002.film-34-10-10.webp", "T-0002.webp"])
        shoot(self.copy, 2000, film=b"a long reel")
        for name in ("look.webp", "film.webp"):
            file = self.copy / ".studio" / name
            file.write_bytes(file.read_bytes()[:-3])
            os.utime(file, (2000, 2000))
        self.assertTrue(album.keep(self.game, "T-0002", self.copy))
        self.assertEqual(self.names(), ["T-0002.png"])  # the picture itself is whole

    def test_an_album_that_leads_elsewhere_is_left_alone(self):
        """What lay there under the name of the piece was deleted."""
        shoot(self.copy, 1000)
        (self.game / ".studio").mkdir()
        mine = self.game.parent / "mine"
        mine.mkdir()
        (mine / "T-0002.txt").write_bytes(b"mine")
        try:
            (self.game / album.ALBUM).symlink_to(mine, target_is_directory=True)
        except OSError:
            self.skipTest("this computer lets nobody make a link")
        self.assertFalse(album.keep(self.game, "T-0002", self.copy))
        self.assertEqual([p.name for p in mine.iterdir()], ["T-0002.txt"])

    def test_an_older_game_begins_with_the_picture_that_it_has(self):
        shoot(self.game, 500, small=False)
        shoot(self.copy, 1000)
        album.keep(self.game, "T-0009", self.copy, before=True)
        self.assertEqual(self.names(), ["T-0009.webp", "before.png"])
        shoot(self.game, 1000)
        album.keep(self.game, "T-0010", self.copy, before=True)
        self.assertEqual(self.names(), ["T-0009.webp", "T-0010.webp", "before.png"])  # once

    def test_a_new_game_does_not_begin_with_what_lay_in_the_template(self):
        shoot(self.game, 500)
        shoot(self.copy, 1000)
        album.keep(self.game, "T-0002", self.copy, before=False)
        self.assertEqual(self.names(), ["T-0002.webp"])

    def test_a_link_and_a_stray_file_are_no_pictures_of_it(self):
        shoot(self.copy, 1000)
        album.keep(self.game, "T-0002", self.copy)
        (self.game / album.ALBUM / "notes.webp").write_bytes(SMALL)
        (self.game / album.ALBUM / "T-0004.webp.new").write_bytes(SMALL)
        try:
            (self.game / album.ALBUM / "T-0003.webp").symlink_to(self.copy / ".studio/look.webp")
        except OSError:
            pass  # Windows lets not everybody make a link
        self.assertEqual(list(album.of(self.game)), ["T-0002"])


class TestWhatThePageHears(ViewBase):
    def piece(self, title, kind="code", stage="done"):
        tid = ticket.new_ticket(self.game, title, kind=kind, acceptance=["- [ ] a"], out_of_scope=["- b"])
        path = self.game / "tickets" / (tid + ".md")
        path.write_text(path.read_text(encoding="utf-8").replace("stage: backlog", "stage: " + stage).replace("stage: ready", "stage: " + stage), encoding="utf-8")
        return tid

    def album(self):
        return [(one["id"], one["what"], one["sketch"], one["at"][11:19], bool(one["film"])) for one in self.build()["games"][0]["album"]]

    def test_the_newest_comes_first_and_the_game_as_it_is_now_has_the_name_of_its_piece(self):
        self.assertEqual(self.album(), [])
        first, wings, silent = self.piece("A first sketch to play", "sketch"), self.piece("The wings"), self.piece("The chime")
        shoot(self.copy("T-0001"), 1000, small=SMALL.replace(b"small", b"first"))
        album.keep(self.game, first, self.copy("T-0001"))
        self.emit("ticket.landed", ticket=silent)
        shoot(self.game, 2000, film=b"a long reel")
        self.assertEqual(self.album(), [("now", "", False, "00:33:20", True), (first, "A first sketch to play", True, "00:16:40", False)])  # nobody knows which piece that is
        album.keep(self.game, wings, self.game)
        self.emit("ticket.landed", ticket=wings)
        self.assertEqual(self.album(), [("now", "The wings", False, "00:33:20", True), (first, "A first sketch to play", True, "00:16:40", False)])  # of the one without a picture there is no word
        shoot(self.game, 3000)  # made once more for a gate: the page showed it twice, and the large one without the name of its piece
        self.assertEqual(self.album(), [("now", "The wings", False, "00:50:00", False), (first, "A first sketch to play", True, "00:16:40", False)])
        (self.game / ".studio/look.webp").write_bytes(SMALL.replace(b"small", b"other"))
        for name in ("look.webp", "look.png"):
            os.utime(self.game / ".studio" / name, (4102444800, 4102444800))  # long after the wings have landed
        self.assertEqual([one[:2] for one in self.album()], [("now", ""), (wings, "The wings"), (first, "A first sketch to play")])

    def making(self):
        return self.build()["games"][0]["making"]

    def test_what_is_being_made_is_told_before_it_is_checked(self):
        """The picture of the harbour lay in the copy of its ticket for 31 minutes, and the page showed the old sketch."""
        tid = self.piece("The harbour", stage="building")
        for kind, stage in (("sketch", "building"), ("playtest", "qa"), ("code", "ready"), ("code", "done")):
            self.piece("Not this one", kind, stage)
        one, = self.making()
        self.assertEqual([one[k] for k in ("id", "what", "stage", "since", "moved", "back", "at", "film", "same")], [tid, "The harbour", "building", "", "", "", "", None, False])
        copy = self.copy(tid, elsewhere=True)
        copy.mkdir(parents=True)
        (copy / "game.json").write_text("{}", encoding="utf-8")
        shoot(self.game, 1000, film=b"reel")
        shoot(copy, 2000, film=b"reel")
        self.assertEqual(self.making()[0]["at"], "")  # nothing looks different yet, and the page would show the same picture twice
        shoot(copy, 2001, film=b"more")
        self.assertEqual([(one["at"][11:19], one["film"]["moments"], one["same"]) for one in self.making()], [("00:33:21", 34, True)])
        shoot(copy, 3000, look=PNG + b"harbour" + END)
        self.assertEqual([(one["at"][11:19], one["film"], one["same"]) for one in self.making()], [("00:50:00", None, False)])
        self.assertNotIn(tid, [one[0] for one in self.album()])  # it is no piece of the game yet

    def test_it_says_since_when_a_piece_is_made_and_who_sent_it_back(self):
        """"Testing found something" came onto the page only as another number of builders."""
        tid = self.piece("The harbour", stage="building")
        steps = [("building", "done"), ("ready", "building"), ("building", "review"), ("review", "qa"), ("qa", "building")]  # the first is from before it was opened again
        for came, to in steps:
            self.emit("ticket.moved", ticket=tid, data={"from": came, "to": to})
        at = [e["ts"] for e in studio_view.sound_events() if e["type"] == "ticket.moved"]
        one, = self.making()
        self.assertEqual((one["since"], one["moved"], one["back"]), (at[1], at[4], "qa"))
        self.emit("ticket.moved", ticket=tid, data={"from": "building", "to": "blocked"})
        self.assertEqual((self.making()[0]["moved"], self.making()[0]["back"]), ("", ""))  # the log and the file say two things

    def test_it_says_how_long_the_last_pieces_took_here(self):
        """Only while the studio was at work: a night with the computer off is nobody's work."""
        def event(kind, tid, at, **data):
            return {"type": kind, "project": "demo", "ticket": tid, "ts": "2026-01-01T%s:00.000000Z" % at, "data": data}
        worked = [["2026-01-01T10:00:00.000000Z", "2026-01-01T11:00:00.000000Z"], ["2026-01-01T20:00:00.000000Z", "2026-01-01T23:00:00.000000Z"]]
        events = [event("ticket.moved", "T-0001", "09:00", to="building"), event("ticket.landed", "T-0001", "10:30"),  # begun before anything is known
                  event("ticket.moved", "T-0002", "10:10", to="building"), event("ticket.moved", "T-0002", "10:20", to="building"), event("ticket.landed", "T-0002", "10:30"),
                  event("ticket.moved", "T-0003", "10:50", to="building"), event("ticket.landed", "T-0003", "20:05"),
                  event("ticket.moved", "T-0004", "12:00", to="building"), event("ticket.landed", "T-0004", "13:00"),  # on another computer
                  event("ticket.landed", "T-0005", "20:30")]
        self.assertEqual(studio_view._took(events, worked, "demo"), [20, 15])
        self.assertEqual(studio_view._took(events, worked, "another"), [], "each game has its own pace")
        self.assertEqual(studio_view._took(events, [], "demo"), [])
        many = [e for n in range(10, 20) for e in (event("ticket.moved", "T-%04d" % n, "21:%d" % n, to="building"), event("ticket.landed", "T-%04d" % n, "21:%d" % (n + n)))]
        self.assertEqual(studio_view._took(many, worked, "demo"), [15, 16, 17, 18, 19])


if __name__ == "__main__":
    unittest.main()
