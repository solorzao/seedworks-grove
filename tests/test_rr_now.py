"""Whoever looks in sees what is there now: the newest picture of each piece that is being made, the game as it is, and what comes next and when (C16, P5)."""
import json
import os
import shutil
import struct
import subprocess
import sys
import unittest
import zlib
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from test_a_worktree import Repos, write  # noqa: E402
from test_m_album import reel  # noqa: E402
from test_m_studio_view import ViewBase  # noqa: E402
from test_p_page_run import RUN, PageCase  # noqa: E402
import album  # noqa: E402
import godot_run  # noqa: E402
import question  # noqa: E402
import studio_view  # noqa: E402
import ticket  # noqa: E402
import whats_next  # noqa: E402
import worktree  # noqa: E402

WIDE, HIGH = 64, 36
LOOK_ANEW = worktree.look_anew  # no landing of Repos starts it


def png(point, kind=2):
    """A whole PNG in which each row is packed as it is: point(x, y) gives the bytes of a point."""
    rows = b"".join(b"\0" + b"".join(bytes(point(x, y)) for x in range(WIDE)) for y in range(HIGH))

    def chunk(name, held):
        return struct.pack(">I", len(held)) + name + held + struct.pack(">I", zlib.crc32(name + held))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", WIDE, HIGH, 8, kind, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def painted(n=0):
    """A picture with something to see in it, another one for each number."""
    return png(lambda x, y: (200, 120, 40) if (x // 8 + y // 6 + n) % 2 else (20, 60, 30 + n))


BLACK, FLAT = png(lambda x, y: (0, 0, 0)), png(lambda x, y: (90, 140, 200))
DIM = png(lambda x, y: (x // 16, y // 16, 4))  # as of a place without a lamp


def lay(file, held, at):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(held)
    os.utime(file, (at, at))


class Pieces(ViewBase):
    def piece(self, title, stage="building", kind="code"):
        tid = ticket.new_ticket(self.game, title, kind=kind, acceptance=["- [ ] a"], out_of_scope=["- b"])
        self.stands(tid, stage)
        copy = self.copy(tid, elsewhere=True)
        copy.mkdir(parents=True)
        (copy / "game.json").write_text("{}", encoding="utf-8")
        return tid, copy

    def stands(self, tid, stage, more=""):
        path = self.game / "tickets" / (tid + ".md")
        head, _, rest = path.read_text(encoding="utf-8").partition("stage: ")
        path.write_text(head + more + "stage: " + stage + "\n" + rest.split("\n", 1)[1], encoding="utf-8")

    def went(self, tid, *stages):
        for came, to in zip(stages, stages[1:]):
            self.emit("ticket.moved", ticket=tid, data={"from": came, "to": to})

    def its(self, key="making"):
        return self.build()["games"][0][key]


class WhatIsBeingMadeIsSeen(Pieces):
    """Nine pictures of a new forest lay on the disk for 95 minutes, and the page showed the village of two hours before."""

    def test_the_newest_picture_is_shown_whichever_it_is(self):
        tid, copy = self.piece("The forest")
        self.assertEqual(self.its()[0]["at"], "")
        lay(copy / godot_run.WALKED, painted(2), 1000)  # all marks together, as old as the game that it shows
        for name, held in (("01-gate", painted()), ("02-deer", png(lambda x, y: (x * y % 251, x * 7 % 256, y * 13 % 256))), ("03-path", painted(1))):
            lay(copy / ".studio/walk" / (name + ".png"), held, 1100)
        self.assertEqual(studio_view.seen_in(copy), (copy / ".studio/walk/02-deer.png", "1970-01-01T00:16:40.000000Z"), "of one walk the picture with the most in it")
        self.assertEqual([(one["at"][11:19], one["film"]) for one in self.its()], [("00:16:40", None)])
        lay(copy / godot_run.LOOK, painted(3), 2000)
        lay(copy / godot_run.FILM, reel(b"reel"), 2000)
        self.assertEqual([(one["at"][11:19], one["film"]["moments"]) for one in self.its()], [("00:33:20", 34)])
        lay(copy / godot_run.KEPT / "abc" / "120.png", painted(4), 3000)  # one that had too little time for all of them
        self.assertEqual([(one["at"][11:19], one["film"]) for one in self.its()], [("00:50:00", None)], "that film shows an older one")
        self.assertEqual(studio_view.copy_in_hand(self.game, tid), copy)

    def test_a_picture_that_shows_nothing_or_is_half_written_is_never_shown(self):
        _, copy = self.piece("The forest")
        lay(copy / godot_run.LOOK, painted(), 1000)
        good = copy / godot_run.LOOK, "1970-01-01T00:16:40.000000Z"
        for name, held in (("black", BLACK), ("one colour", FLAT), ("dim", DIM), ("half", painted(1)[:-9]), ("nothing", b""), ("words", b"<html>")):
            lay(copy / ".studio/walk/01-deer.png", held, 2000)
            with self.subTest(name):
                self.assertEqual(studio_view.seen_in(copy), good)
                lay(copy / godot_run.LOOK, held, 3000)
                self.assertIsNone(studio_view.seen_in(copy))
                self.assertEqual(self.its()[0]["at"], "")
                lay(copy / godot_run.LOOK, painted(), 1000)
        lay(copy / ".studio/walk/01-deer.png", painted(1), 2000)  # now it is whole
        self.assertEqual(studio_view.seen_in(copy)[0].name, "01-deer.png")

    def test_the_spot_where_a_walk_could_not_go_on_is_no_picture_of_the_piece(self):
        _, copy = self.piece("The evening")
        lay(copy / ".studio/walk/01-it-stopped-here.png", painted(), 2000)
        self.assertIsNone(studio_view.seen_in(copy))
        lay(copy / ".studio/walk/01-the-door.png", painted(), 2000)
        self.assertEqual(studio_view.seen_in(copy)[0].name, "01-the-door.png")

    def test_a_bright_picture_and_a_night_with_a_lamp_in_it_are_not_called_empty(self):
        night = png(lambda x, y: (255, 220, 120) if 30 < x < 36 and 10 < y < 20 else (2, 3, 9))
        for name, held, empty in (("painted", painted(), False), ("night", night, False), ("black", BLACK, True), ("flat", FLAT, True), ("dim", DIM, True),
                                  ("black with glass", png(lambda x, y: (0, 0, 0, 255), 6), True), ("a film", reel(b"reel"), False), ("none", b"", False)):
            lay(self.tmp / "one.png", held, 1000)
            self.assertEqual(godot_run.blank(self.tmp / "one.png"), empty, name)
        self.assertFalse(godot_run.blank(self.tmp / "none.png"))

    def test_a_piece_that_has_stopped_stands_there_with_its_picture_and_the_reason(self):
        tid, copy = self.piece("The first ride", "blocked")
        self.assertEqual(self.its(), [], "nobody has begun with it, so nothing is built")
        self.went(tid, "ready", "building", "blocked")
        lay(copy / ".studio/walk/01-cab.png", painted(), 1000)
        one, = self.its()
        self.assertEqual((one["id"], one["stage"], one["at"][11:19], one["stopped"]), (tid, "blocked", "00:16:40", "other"))
        self.emit("control.blocked", ticket=tid, control="C14", data={"used": 150})
        self.assertEqual(self.its()[0]["stopped"], "steps")
        question.ask("demo", {"title": "More work?", "about": ["demo " + tid], "then": "x", "fields": [{"id": "x", "label": "Say it", "choices": [{"id": "y", "label": "Yes"}, {"id": "n", "label": "No"}]}]})
        self.assertEqual(self.its()[0]["stopped"], "asked")
        self.stands(tid, "building")
        self.assertEqual(self.its()[0]["stopped"], "")
        self.stands(tid, "blocked", "given_up: yes\n")
        self.assertEqual((self.its(), studio_view.copy_in_hand(self.game, tid)), ([], None))

    def test_it_says_how_long_the_studio_has_been_at_it(self):
        """Only while it was at work, as in what the last pieces took."""
        now = [["2026-01-01T10:00:00.000000Z", "2026-01-01T11:00:00.000000Z"], ["2026-01-01T20:00:00.000000Z", "2026-01-01T20:30:00.000000Z"]]
        self.assertEqual(studio_view._worked_on(now, "2026-01-01T10:45:00.000000Z", "2026-01-02T10:00:00.000000Z"), 45)
        self.assertIsNone(studio_view._worked_on(now, "2026-01-01T09:00:00.000000Z", "2026-01-02T10:00:00.000000Z"), "begun before anything is known")
        self.assertIsNone(studio_view._worked_on([], "2026-01-01T09:00:00.000000Z", "2026-01-02T10:00:00.000000Z"))


class TheLargePicture(Pieces):
    def test_what_went_into_the_game_last_stands_first_although_its_picture_is_older(self):
        """A film from before the last two pieces lay on top for two and a half hours, under the name of the older one."""
        gold, more, song = (self.piece(title, "done")[0] for title in ("The real look (1 of 2)", "The real look (2 of 2)", "One melody"))
        for tid, at in ((more, 1000), (gold, 1500)):
            lay(self.tmp / "made" / godot_run.LOOK, painted(at % 7), at)
            lay(self.tmp / "made" / ".studio/look.webp", b"RIFF\x0a\0\0\0WEBPsmall%d" % (at // 500), at)
            album.keep(self.game, tid, self.tmp / "made")
        lay(self.game / godot_run.LOOK, painted(1500 % 7), 1500)
        for tid in (gold, more, song):
            self.emit("ticket.landed", ticket=tid)
        with mock.patch.object(studio_view, "_built", return_value=True):
            shown = self.its("album")
        self.assertEqual([(one["id"], one["what"], one.get("behind")) for one in shown], [(more, "The real look (2 of 2)", 2), ("now", "The real look (1 of 2)", 2)])

    def test_a_new_picture_of_the_game_shows_all_that_is_in_it(self):
        first, _ = self.piece("The village", "done")
        self.emit("ticket.landed", ticket=first)
        lay(self.game / godot_run.LOOK, painted(), 4102444800)  # long after it
        with mock.patch.object(studio_view, "_built", return_value=True):
            self.assertEqual([(one["id"], one["what"], one["behind"]) for one in self.its("album")], [("now", "", 0)])

    def test_a_new_one_with_nothing_to_see_on_it_does_not_hide_the_last_good_one(self):
        """Nobody looks at the picture that is made after a landing, before it stands on the page."""
        village, song = (self.piece(title, "done")[0] for title in ("The village", "One melody"))
        lay(self.tmp / "made" / godot_run.LOOK, painted(), 1000)
        lay(self.tmp / "made" / ".studio/look.webp", b"RIFF\x0a\0\0\0WEBPsmall1", 1000)
        album.keep(self.game, village, self.tmp / "made")
        for tid in (village, song):
            self.emit("ticket.landed", ticket=tid)
        lay(self.game / godot_run.LOOK, BLACK, 4102444800)
        with mock.patch.object(studio_view, "_built", return_value=True):
            self.assertEqual(([(one["id"], one["behind"]) for one in self.its("album")], self.its("picture")), ([(village, 1)], ""))


class ALandingLooksAtTheGame(Repos):
    """Three of five pieces came into the fox's game without a picture of it, and nobody made one."""

    def lands(self, tid, at=None, held=None, *words):
        copy = self.built(tid, {"Assets/Game/New%s.cs" % tid[-1]: "class New { }\n"})
        if at:
            lay(copy / godot_run.LOOK, held or painted(), at)
        with mock.patch.object(worktree, "look_anew") as anew, mock.patch.dict(os.environ, {"STUDIO_ROLE": "qa"}):
            self.yes("land", tid, *words)
        return [call[0][0].resolve() for call in anew.call_args_list]

    def test_it_begins_when_no_picture_of_the_game_came_along_or_one_that_another_piece_is_not_in(self):
        game, soon = [self.game.resolve()], 4102444800
        self.assertEqual(self.lands("T-0001"), game, "there is none")
        self.assertEqual(self.lands("T-0002", 1000), game, "the other one has landed since")
        self.assertTrue((self.game / godot_run.LOOK).is_file(), "until the new one is there it is the best there is")

    def test_it_does_not_begin_when_the_picture_shows_all_of_it(self):
        self.lands("T-0001")
        self.assertEqual(self.lands("T-0002", 4102444800), [])

    def test_a_black_picture_is_none(self):
        self.assertEqual(self.lands("T-0001", 4102444800, BLACK), [self.game.resolve()])
        self.assertFalse((self.game / godot_run.LOOK).exists())

    def test_it_does_not_begin_where_there_is_no_godot(self):
        with mock.patch.dict(os.environ, GODOT_BIN="none"):
            self.assertEqual(self.lands("T-0001", None, None, "--without-godot"), [])

    def test_nobody_waits_for_it_and_a_game_that_draws_nothing_is_left_alone(self):
        write(self.game, {"Assets/Game/View.cs": "class View { }\n"})
        with mock.patch.object(subprocess, "Popen") as popen, mock.patch.dict(os.environ, CLAUDECODE="1"):
            LOOK_ANEW(self.game)
            self.assertEqual(popen.call_args[0][0][1:], [str(Path(godot_run.__file__).resolve()), "picture", str(self.game), "--played"])
            self.assertNotIn("CLAUDECODE", popen.call_args[1]["env"])
            popen.return_value.wait.assert_not_called()
            popen.reset_mock()
            shutil.rmtree(self.game / "Assets" / "Game")
            LOOK_ANEW(self.game)
            popen.assert_not_called()


class WhatComesNext(unittest.TestCase):
    def test_the_next_one_has_its_name_and_the_others_are_counted(self):
        """For over four hours the list said "Build 6 pieces, one after the other or side by side"."""
        for titles, said in (
                (["W, A, S and D hop just as the arrow keys do."] + ["b"] * 5, '"W, A, S and D hop just as the arrow keys do" and five more'), (["The old mill"], 'the piece "The old mill"'),
                (["The old mill: turn the great sails, and light the third lamp"] + ["b"] * 5, '"The old mill" and five more'), (["First: the whole game"], 'the piece "First: the whole game"'),
                (["Fix 20261225T112334Z: the frog falls in"], 'the piece "Fix: the frog falls in"'),
                (["The game gets its real look (2 of 2)", "b"], '"The game gets its real look (2 of 2)" and one more'), (["a."] + ["b"] * 13, '"a" and 13 more'),
                (['The board "Space: ..." covers nothing, and more'], 'the piece "The board "Space: ..." covers nothing"'), ([" . ", "b"], "one without a name and one more"),
                (["Playtest: The story goes on"], 'the piece "The story goes on"'), (["At 12:30 the train leaves"], 'the piece "At 12:30 the train leaves"')):
            self.assertEqual(whats_next._named([{"title": title} for title in titles]), said)


class WhatThePageSays(PageCase):
    ONE = {"id": "T-0002", "what": "The mill: its sails, and its lamp (1 of 2)", "stage": "building", "since": RUN["at"], "moved": RUN["at"], "back": "", "at": "", "film": None, "same": False,
           "minutes": 10, "stopped": ""}

    def ahead(self, made, took, next_=(), run=None, more=()):
        view = self.studio(dict(state="working", **(run or {})), next=[dict(key=kind, kind=kind, project="demo", title="Demo", ids=[], text=text) for kind, text in next_])
        view["games"][0].update(making=[dict(self.ONE, **one) for one in made], took=took)
        return self.ask([view], "return said(drawn('ahead'));")[0]

    def test_it_says_when_there_is_something_new_to_play_as_far_as_the_last_pieces_tell_it(self):
        new, build = "There should be something new to play in ", [("build", 'Build "The lake" and two more')]
        for made, took, next_, said in (
                ([dict(minutes=10)], [39, 40, 63, 90, 206], build, new + "about an hour, if it goes like the last pieces of this game."),
                ([dict(minutes=60)], [39, 40, 63, 90, 206], build, new + "a few minutes, if"),
                ([dict(minutes=202)], [39, 40, 63, 90, 206], build, "What is being made takes longer than most pieces of this game, so nobody can say when there is something new to play."),
                ([dict(minutes=202), dict(id="T-0003", minutes=20)], [63], build, new + "about half an hour, if"),
                ([dict(minutes=10)], [], build, "The first piece of a game can take an hour or two."),
                ([dict(minutes=None)], [63], build, "A piece of this game takes about an hour."),
                ([], [63], build, "A piece of this game takes about an hour, so there should be something new to play about that long after the next one is begun."),
                ([dict(stage="blocked", stopped="asked")], [63], [], "There is nothing new to play until \u201cThe mill: its sails, and its lamp (1 of 2)\u201d can go on.")):
            with self.subTest(made=made, took=took):
                self.assertIn(said, self.ahead(made, took, next_))
        self.assertNotIn("to play", self.ahead([], [63], [("drafts", "Draw it")]))
        self.assertNotIn("new to play", self.ahead([dict(minutes=10)], [63], build, dict(paused=RUN["at"])), "nobody knows when it goes on")

    def test_a_piece_that_takes_long_says_so_itself(self):
        self.assertIn("this one takes longer than most", self.ahead([dict(minutes=100)], [39, 40, 63]))
        for took in ([39, 40, 63], []):
            self.assertNotIn("longer than most", self.ahead([dict(minutes=40)], took))

    def test_what_the_studio_does_for_itself_is_not_told_as_what_comes_next(self):
        words = self.ahead([], [63], [("save", "Save what you have decided"), ("newer", "Read the rules of the newer studio"), ("build", 'Build "The lake"')])
        self.assertIn('Build "The lake"', words)
        self.assertNotIn("Save what", words)
        self.assertNotIn("Read the rules", words)

    def test_a_piece_that_has_stopped_is_not_told_as_being_made(self):
        for why, said in (("asked", "it waits for your answer"), ("steps", "it needs more work than a piece may take"), ("other", "something is in its way")):
            words = self.ahead([dict(stage="blocked", stopped=why)], [63])
            self.assertNotIn("Being made now", words)
            self.assertRegex(words, r"Stuck, and not in your game yet:The mill: its sails, and its lamp \(1 of 2\).*" + said)

    def test_the_pictures_have_short_names_and_say_of_when_they_are(self):
        """A name ends where it has said something whole, for the picture shows the rest: "First" and "W" said nothing. The list of what comes next has the same names."""
        names = {"The real look, golden: it glows (1 of 2)": "The real look, golden", "The old mill: turn the great sails, and light the third lamp": "The old mill", "A longer evening, in which the lanterns light up one after the other": "A longer evening",
                 "First: the whole game, from the first trip to the next try": "First: the whole game", "First: the rain and the wind": "First: the rain and the wind", "W, A, S and D hop just as the arrow keys do.": "W, A, S and D hop just as the arrow keys do",
                 "Jory has cold, bare hands and cannot find his gloves": "Jory has cold, bare hands and cannot find his gloves", "Three wrecks end the round, show how many came home, and Enter starts again": "Three wrecks end the round, show how many came home\u2026",
                 'The board "Space: ..." covers nothing, and more': 'The board "Space: ..." covers nothing', "At 12:30 the train leaves": "At 12:30 the train leaves", "Fix 20261225T112334Z: the frog falls in": "Fix: the frog falls in"}
        self.assertEqual(self.ask([self.studio(dict(state="working"))], "return %s.map(underPicture);" % json.dumps(list(names)))[0], list(names.values()))
        for title, name in names.items():
            if len(name) < 50 and "(1 of 2)" not in title:
                self.assertEqual(whats_next._named([{"title": title}]), 'the piece "%s"' % name)
        now = {"id": "now", "what": "The real look, golden: it glows (1 of 2)", "sketch": False, "ts": RUN["at"], "at": RUN["at"], "film": None}
        views, half = [], "new Date(Date.now() - 18e5).toISOString()"
        for made, shot in (([], dict(behind=0)), ([], dict(behind=2)), ([dict(stopped="steps", stage="blocked")], {}), ([{}], dict(what="", behind=0)), ([], dict(what="", behind=1))):
            views.append(self.studio(dict(state="working")))
            views[-1]["games"][0].update(built=True, picture=RUN["at"], album=[dict(now, **shot)], making=[dict(self.ONE, at="x", **one) for one in made])
        fresh, older, stopped, made, nameless = self.ask(views, "for (const one of studio.games[0].making) one.at = %s; return said(drawn('show'));" % half)
        self.assertIn("The real look, golden ", fresh)
        self.assertNotIn("it glows", fresh)
        self.assertNotIn("of 2)", fresh + older + stopped + made)
        self.assertNotIn("went into the game after", fresh)
        self.assertRegex(older, r"The real look, golden This is how it looked .*, and 2 pieces went into the game after that\.")
        self.assertIn(": not in your game yet", stopped)
        self.assertIn("The mill Built as far as you see here, and not in your game yet: it needs more work than a piece may take.", stopped)
        self.assertIn(": being made now, not checked yet", made)
        self.assertIn("Picture: about half an hour ago", made)
        self.assertIn("The game as it is now", made)
        self.assertNotIn("as it is now", nameless)

    def test_nobody_is_told_that_they_can_play_for_the_first_time_after_they_have(self):
        """They had played it at 10:22, and in another browser the page said so two hours later."""
        view = self.studio(dict(state="working"))
        view["games"][0].update(built=False, picture="", sketch={"ticket": "T-0001", "state": "there", "since": RUN["at"], "at": RUN["at"], "film": None})
        played = json.loads(json.dumps(view))
        played["wishes"] = [{"kind": "played", "project": "demo", "about": "T-0001"}]
        other = json.loads(json.dumps(view))
        other["wishes"] = [{"kind": "played", "project": "demo", "about": "T-0009"}, {"kind": "wish", "project": "demo", "about": "T-0001"}]
        for one, told in ((view, True), (played, False), (other, True)):
            self.assertEqual(self.ask([one], "return !!sketchWords();")[0], told)


if __name__ == "__main__":
    unittest.main()
