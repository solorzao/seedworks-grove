"""Tests for the letters of a game: the shelf of fonts, and how one gets into a picture, a sketch and a game (tools/letters.py; C3, C7)."""
import contextlib
import io
import re
import struct
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import GODOT  # noqa: E402
from test_a_worktree import Repos, write  # noqa: E402
from test_t_drafts import DraftsBase, svg  # noqa: E402
from test_u_sketch import Sketches  # noqa: E402
import drafts  # noqa: E402
import letters  # noqa: E402

WEST = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;!?'\"()-+/%&äöüÄÖÜßéèêëàâçñøåæœØÅÆŒáíóúÁÉÍÓÚÑ¿¡ãõôîïûùìò–„“”‘’"
MIDDLE = "ąćęłńśźżĄĆĘŁŃŚŹŻčďěňřšťůžČĎĚŇŘŠŤŮŽőűŐŰ"
ART = 'GetManifestResourceStream("Art/words.ttf")'
HEAD = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540" font-family="%s">'


class Font:
    """What stands in a .ttf: {letter: how wide it is}."""
    def __init__(self, data):
        def read(form, at):
            return struct.unpack_from(">" + form, data, at)
        assert data[:4] == b"\0\1\0\0"
        self.tables = {data[at:at + 4].decode(): read("2I", at + 8) for at in range(12, 12 + 16 * read("H", 4)[0], 16)}
        cmap, glyphs = self.tables["cmap"][0], {}
        for n in range(read("H", cmap + 2)[0]):
            at = cmap + read("2HI", cmap + 4 + 8 * n)[2]
            if read("H", at)[0] != 4:
                continue
            count = read("H", at + 6)[0] // 2
            ends, begins, deltas = (read("%dH" % count, at + 14 + more) for more in (0, 2 * count + 2, 4 * count + 2))
            offsets = at + 16 + 6 * count
            for i, far in enumerate(read("%dH" % count, offsets)):
                for code in range(begins[i], min(ends[i], 0xFFFE) + 1):
                    glyph = code if not far else read("H", offsets + 2 * i + far + 2 * (code - begins[i]))[0]
                    glyphs[chr(code)] = (glyph + deltas[i]) & 0xFFFF if glyph or not far else 0
        many, self.glyphs = read("H", self.tables["hhea"][0] + 34)[0], {one: glyph for one, glyph in glyphs.items() if glyph}
        self.wide = {one: read("H", self.tables["hmtx"][0] + 4 * min(glyph, many - 1))[0] for one, glyph in self.glyphs.items()}
        at, size = self.tables.get("GSUB", (0, 0))
        self.evens = b"tnum" in data[at:at + size]
        self.tall = read("h", self.tables["OS/2"][0] + 88)[0] / read("H", self.tables["head"][0] + 18)[0]  # its capitals, as a part of its size


class ShelfTests(unittest.TestCase):
    def test_each_font_opens_has_the_letters_that_it_promises_and_its_licence_beside_it(self):
        files = {path.name for path in letters.SHELF.iterdir()}
        self.assertEqual(files, {name + ending for name in letters.shelf() for ending in (".ttf", ".txt")})
        self.assertLess(sum(path.stat().st_size for path in letters.SHELF.iterdir()), 1024 * 1024)
        for name, its in letters.shelf().items():
            with self.subTest(name):
                font = Font((letters.SHELF / (name + ".ttf")).read_bytes())
                self.assertEqual([one for one in WEST if one not in font.glyphs], [])
                self.assertEqual(its["middle"], all(one in font.glyphs for one in MIDDLE))
                self.assertTrue(0.66 < font.tall < 0.73, "the same size is as large in each: in a small one F9 reads like F8. %.2f" % font.tall)
                self.assertEqual(its["even"], font.evens or len({font.wide[one] for one in "0123456789"}) == 1)
                licence = (letters.SHELF / (name + ".txt")).read_text(encoding="utf-8")
                self.assertRegex(licence, r"^Copyright ")
                self.assertIn("SIL OPEN FONT LICENSE Version 1.1", licence)
                self.assertIn("THE FONT SOFTWARE IS PROVIDED \"AS IS\"", licence)


class PictureTests(DraftsBase):
    def test_each_font_is_called_as_it_calls_itself_for_a_test_may_know_it_by_that(self):
        for name in letters.shelf():
            data = (letters.SHELF / (name + ".ttf")).read_bytes()
            at = Font(data).tables["name"][0]
            many, texts = struct.unpack_from(">2H", data, at + 2)
            said = [struct.unpack_from(">6H", data, at + 6 + 12 * n) for n in range(many)]
            self.assertIn(letters.family(name), [data[at + texts + where:at + texts + where + long].decode("utf-16-be") for which, _, _, what, long, where in said if which == 3 and what in (1, 16)])

    def test_the_browser_gets_the_letters_with_the_picture_and_the_file_stays(self):
        plain = svg().encode("utf-8")
        self.assertEqual(letters.dressed(plain), plain)
        data = ("<?xml version='1.0'?>" + svg('<text font-family="system-ui">1</text>', HEAD % "'Storybook', serif")).encode("utf-8")
        self.assertEqual(letters.named(data), "storybook")
        shown = letters.dressed(data).decode("utf-8")
        self.assertRegex(shown, r'font-family="\'Storybook\', serif"><style>@font-face\{font-family:"storybook";[^}]*data:font/ttf;base64,AAEA')
        self.assertIn('text,tspan{font-family:"storybook",sans-serif!important', shown)

    def test_a_picture_that_names_no_font_of_the_shelf_is_told_which_there_are(self):
        self.draw("a", svg(head=HEAD % "storybok"))
        self.draw("b", svg(head=HEAD % "system-ui, sans-serif"))
        wrong = drafts.show(self.game)[1]
        self.assertEqual(len([one for one in wrong if "no font of the studio" in one]), 1, wrong)
        self.assertIn('a.svg: no font of the studio is called "storybok". These are:\n  round ', "\n".join(wrong))

    def test_words_become_shapes_that_lie_where_the_words_lay(self):
        inside = ('<style>.small{font-size:20px;fill:#ff0000}</style><g font-size="30" text-anchor="middle" paint-order="stroke" stroke="#000000">'
                  '<text x="480" y="44" transform="rotate(5)">Oh!  The <tspan dx="4" fill="#00ff00">light</tspan> is</text></g>'
                  '<text class="small" x="9" y="2em">a &lt; b<tspan x="9" dy="1em">c</tspan></text><text/>')
        shapes, lines = letters.drawn(svg(inside).encode("utf-8"))
        self.assertEqual(lines, [
            {"x": 480.0, "y": 44.0, "anchor": "middle", "runs": [{"at": 0, "words": "Oh! The ", "size": 30.0, "dx": 0.0, "dy": 0.0},
                                                                 {"at": 1, "words": "light", "size": 30.0, "dx": 4.0, "dy": 0.0},
                                                                 {"at": 2, "words": " is", "size": 30.0, "dx": 0.0, "dy": 0.0}]},
            {"x": 9.0, "y": 40.0, "anchor": "start", "runs": [{"at": 3, "words": "a < b", "size": 20.0, "dx": 0.0, "dy": 0.0}]},
            {"x": 9.0, "y": 40.0, "anchor": "start", "runs": [{"at": 4, "words": "c", "size": 20.0, "dx": 0.0, "dy": 20.0}]}])
        said = shapes.decode("utf-8")
        self.assertNotIn("<text", said)
        self.assertIn('<g transform="rotate(5)"><path d="@0@" /><path stroke="none" d="@0@" /><path fill="#00ff00" d="@1@" />', said)
        self.assertIn('<path fill="#ff0000" d="@3@" />', said)

    @unittest.skipUnless(GODOT, "there is no Godot here")
    def test_godot_opens_every_font_and_writes_with_it(self):
        names = list(letters.shelf())
        for at, name in zip("abcdefghij", names):
            self.draw(at, svg('<text x="480" y="300" font-size="200" text-anchor="middle" fill="#ffffff">Aöł</text>', HEAD % name))
        made, wrong = drafts.show(self.game, "abcdefghij"[:len(names)])
        self.assertEqual(wrong, [])
        with_words = made.stat().st_size
        for at in "abcdefghij":
            self.draw(at)
        self.assertGreater(with_words, 2 * drafts.show(self.game, "abcdefghij"[:len(names)])[0].stat().st_size)


def told(do, *words):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        do(*words)
    return out.getvalue()


class GameTests(Sketches, DraftsBase):
    def a_game(self, folder, project='<Project>\n  <!-- Art/words.ttf -->\n</Project>\n', art=ART):
        write(folder, {"Game.csproj": project, "Assets/Game/Art.cs": art, "Assets/ORIGINS.txt": "Assets/Art: drawn by the studio for this game\n"})
        return folder

    def test_a_game_gets_the_font_its_licence_and_who_made_it_once(self):
        game = self.a_game(self.game)
        self.assertEqual([letters.lay(game, "round"), letters.lay(game, "round"), letters.lay(game, "none such")], [True, False, False])
        self.assertEqual((game / letters.FONT).read_bytes(), (letters.SHELF / "round.ttf").read_bytes())
        self.assertIn("SIL OPEN FONT LICENSE", (game / letters.LICENCE).read_text(encoding="utf-8"))
        self.assertTrue(letters.lay(game, "space"))  # they have chosen another picture
        said = (game / letters.ORIGINS).read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(said), 2, said)
        self.assertRegex(said[0], r"^Assets/Art/words\.ttf: the font Oxanium SemiBold, https://\S+, SIL Open Font License 1\.1\.")
        self.assertEqual(said[1], "Assets/Art: drawn by the studio for this game")
        (game / letters.FONT).write_bytes(b"a font that somebody has brought")
        self.assertFalse(letters.lay(game, "round"))

    def test_what_lies_beside_the_pictures_and_is_none_is_not_drawn_by_the_test_of_every_game(self):
        """The boot test called the letters of the fox's game a broken picture, and a finished piece of it stood still for that."""
        held = (REPO / "templates/godot-game/Assets/Tests/EveryGame.cs").read_text(encoding="utf-8")
        others = re.findall(r'LogicalName="(Art/[^"%]+)"', (REPO / "templates/godot-game/Game.csproj").read_text(encoding="utf-8"))
        self.assertIn("Art/words.ttf", others)
        for name in others:
            self.assertIn(f'name != "{name}"', held)

    def test_an_older_game_gets_the_line_in_its_project_and_one_that_could_not_read_it_gets_nothing(self):
        game = self.a_game(self.game, "<Project>\r\n</Project>\r\n")
        self.assertTrue(letters.lay(game, "round"))
        self.assertEqual((game / "Game.csproj").read_bytes().decode(), "<Project>\r\n  <ItemGroup>\r\n%s\r\n  </ItemGroup>\r\n\r\n</Project>\r\n" % letters.LINE)
        self.assertIn(letters.LINE, (REPO / "templates/godot-game/Game.csproj").read_text(encoding="utf-8").splitlines())
        self.assertIn(ART, (REPO / "templates/godot-game/Assets/Game/Art.cs").read_text(encoding="utf-8"))
        old = self.a_game(self.root / "old", art="class Art { }")
        before = sorted(old.rglob("*"))
        self.assertFalse(letters.lay(old, "round"))
        self.assertEqual(sorted(old.rglob("*")), before)

    def test_the_sketch_gets_the_letters_of_the_chosen_picture_when_its_builder_asks_for_it(self):
        self.draw("a", svg(head=HEAD % "soft"))
        self.look("The picture: docs/drafts/a.svg")
        self.assertNotIn("letters", told(drafts.tell_chosen, self.game, 0))
        copy = self.a_game(self.copy(self.ticket(1, stage="building")))
        said = told(drafts.tell_chosen, self.game, 0)
        self.assertIn("Its letters, soft, are in the copy now (Assets/Art/words.ttf)", said)
        self.assertTrue((copy / letters.FONT).is_file())
        self.assertFalse((self.game / letters.FONT).exists())
        self.assertNotIn("letters", told(drafts.tell_chosen, self.game, 0))


class CopyTests(Repos):
    def test_the_copy_of_a_ticket_begins_with_the_letters_of_the_chosen_picture(self):
        write(self.game, {"docs/direction.md": "# Direction\n\n## Look\n\nThe picture: docs/drafts/a.svg\n", "docs/drafts/a.svg": svg(head=HEAD % "round"),
                          "Game.csproj": "<Project>\n</Project>\n", "Assets/Game/Art.cs": ART})
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        self.assertEqual((copy / letters.FONT).read_bytes(), (letters.SHELF / "round.ttf").read_bytes())
        self.assertEqual("", self.git("status", "--porcelain", at=copy))
        said = self.git("log", "-1", "--format=%B", at=copy)
        self.assertIn("The letters of the chosen picture", said)
        self.assertIn("Studio-Role: system", said)
        self.assertFalse((self.game / letters.FONT).exists())


if __name__ == "__main__":
    unittest.main()
