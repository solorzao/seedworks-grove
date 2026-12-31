"""Tests for `tools/drafts.py show`: which pictures it takes, what it says of them, and that Godot draws them beside each other (C7)."""
import contextlib
import io
import os
import struct
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio_case import GODOT  # noqa: E402
from test_t_drafts import DraftsBase, svg  # noqa: E402
import drafts  # noqa: E402
import factory_common  # noqa: E402
import godot_run  # noqa: E402


class SetTests(DraftsBase):
    def test_three_letters_are_a_set_and_the_newest_counts(self):
        self.assertEqual([drafts.set_of(n) for n in (0, 1, 8, 9)], [["a", "b", "c"], ["d", "e", "f"], ["y", "z", "aa"], ["ab", "ac", "ad"]])
        self.assertEqual(drafts.newest(self.game), (-1, []))
        for name in "abc":
            self.draw(name)
        self.assertEqual(drafts.newest(self.game), (0, ["a", "b", "c"]))
        self.draw("e")
        self.draw("Notes")  # no name of a picture
        self.assertEqual(drafts.newest(self.game), (1, ["e"]))
        for name in ("aa", "z"):
            self.draw(name)
        self.assertEqual(drafts.newest(self.game), (8, ["z", "aa"]))


class ShowTests(DraftsBase):
    def show(self, *names):
        """What it says when Godot draws whatever it is given."""
        self.drawn = []

        def run(cmd, *_):
            made = cmd[cmd.index("--") + 1]
            self.drawn = [Path(file).name for file in cmd[cmd.index("--") + 2:]]
            made.write_bytes(b"png")
            return mock.Mock(out="", err="")
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(godot_run, "binary", return_value="godot"), mock.patch.object(godot_run, "run", run), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = drafts.main(["show", str(self.game), *names])
        return code, out.getvalue(), err.getvalue()

    def test_without_names_it_takes_the_newest_set(self):
        for name in "abcdef":
            self.draw(name)
        code, said, wrong = self.show()
        self.assertEqual((code, self.drawn, wrong), (0, ["d.svg", "e.svg", "f.svg"], ""))
        self.assertIn(str(Path(".studio") / "drafts.png"), said)
        self.assertEqual((self.game / ".studio" / "drafts.png").read_bytes(), b"png")
        self.show("b")
        self.assertEqual(self.drawn, ["b.svg"])

    def test_a_game_from_before_is_told_what_it_lacks_to_draw_them(self):
        self.draw("a")
        self.assertIn("python tools/new_game.py art %s" % factory_common.typed(self.game), self.show()[1])
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": "designer"}):  # not its to do
            self.assertNotIn("new_game.py", self.show()[1])
        (self.game / "Assets" / "Game").mkdir(parents=True)
        (self.game / "Assets" / "Game" / "Art.cs").write_text("// it can", encoding="utf-8")
        self.assertNotIn("new_game.py", self.show()[1])

    def test_what_may_not_be_shown_is_named_and_not_drawn(self):
        self.draw("a")
        self.draw("b", svg("<script/>"))
        code, _, wrong = self.show("a", "b", "c", "../a")
        self.assertEqual((code, self.drawn), (1, ["a.svg"]))
        for said in ("b.svg: <script> may not stand in it", "c.svg: it is not there", "../a.svg: it is not there"):
            self.assertIn("PROBLEM: " + said, wrong)

    def test_what_godot_leaves_out_without_a_word_is_said(self):
        for inside, said in (('<filter id="f"><feDropShadow dx="1"/></filter>', "<feDropShadow>"), ("<svg/>", "<svg>"), ('<rect fill="#ff000080"/>', "#ff000080"),
                             ("<style>.a{fill:var(--c)}</style>", "var(--c)"), ("<style>g .a{fill:red}</style>", 'the style "g .a"'),
                             ("<style>#a{fill:red}</style>", 'the style "#a"'), ('<g style="transform: scale(2)"/>', "a transform in a style")):
            self.draw("a", svg(inside))
            code, _, wrong = self.show()
            self.assertEqual((code, self.drawn, wrong.count("Godot leaves out")), (1, ["a.svg"], 1), wrong)
            self.assertIn(said, wrong)
        self.draw("a", svg('<style>.a, rect.b, text { fill: #ff0000 } .c{fill:url(#g)}</style><g transform="scale(2)" style="opacity:.5">'
                           '<rect fill="rgba(1,2,3,.5)"/></g><filter id="f"><feGaussianBlur stdDeviation="3"/></filter>'))
        self.assertEqual(self.show()[0], 0)

    def test_without_pictures_or_without_godot_it_says_so(self):
        self.assertIn("there is no picture in docs/drafts yet", self.show()[2])
        self.draw("a")
        with mock.patch.object(godot_run, "binary", return_value=None):
            self.assertEqual(drafts.show(self.game), (None, [godot_run.NO_GODOT]))

    @unittest.skipUnless(GODOT, "there is no Godot here")
    def test_godot_draws_them_beside_each_other(self):
        for name in "ab":
            self.draw(name)
        self.draw("c", svg("<rect"))
        ran = subprocess.run([sys.executable, str(Path(drafts.__file__)), "--as", "designer", "show", str(self.game)],
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual((ran.returncode, ran.stderr.count("PROBLEM")), (1, 1), ran.stderr)
        self.assertIn("c.svg: it cannot be read as XML", ran.stderr)
        self.assertEqual(struct.unpack(">II", (self.game / ".studio" / "drafts.png").read_bytes()[16:24]), (1288, 360))


if __name__ == "__main__":
    unittest.main()
