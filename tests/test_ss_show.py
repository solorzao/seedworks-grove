"""Tests for tools/styles.py: what a drawing says of its views, what Godot is asked for, and that a style is taken whole or not at all (C3, C7)."""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from studio_case import GODOT  # noqa: E402
from test_t_drafts import DraftsBase, svg  # noqa: E402
import drafts  # noqa: E402
import factory_common  # noqa: E402
import godot_run  # noqa: E402
import letters  # noqa: E402
import styles  # noqa: E402

LAMPS = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540" data-lamps="300,120 640,80,60" data-near="420,200,320">'
WORDS = '<defs><linearGradient id="g"/></defs><rect width="960" height="540" fill="url(#g)"/><g transform="translate(9 9)"><text x="5" y="20">Hello</text></g>'


def raw(head=LAMPS, inside=WORDS):
    return svg(inside, head).encode("utf-8")


class CatalogTests(unittest.TestCase):
    def test_every_style_says_what_a_person_sees_and_how_one_draws_in_it(self):
        for name, one in styles.styles().items():
            with self.subTest(name):
                self.assertRegex(name, r"\A[a-z][a-z0-9]*\Z")
                self.assertEqual({"name", "says", "for", "letters", "draw"}, set(one))
                self.assertIn(one["for"], ("flat", "deep", "both"))
                self.assertTrue(one["letters"] == "" or one["letters"] in letters.shelf())
                self.assertTrue(2 <= len(one["draw"]) <= 5)
                self.assertLessEqual(len(one["says"]), 90)

    def test_only_what_the_kit_can_draw_is_offered_and_only_where_it_fits(self):
        there = styles._drawn_by_kit()
        for deep in (False, True):
            self.assertTrue(set(styles.fits(deep)) <= there)
        self.assertIn("book", styles.fits(False))
        self.assertNotIn("book", styles.fits(True))
        self.assertIn("toy", styles.fits(True))
        self.assertIn("pixel", styles.fits(False))
        with mock.patch.object(styles, "_drawn_by_kit", return_value={"book", "toy"}):
            self.assertEqual((["book"], ["toy"]), (styles.fits(False), styles.fits(True)))

    def test_every_style_of_the_kit_has_a_name_for_people(self):
        self.assertEqual(set(), styles._drawn_by_kit() - set(styles.styles()))


class ViewsTests(unittest.TestCase):
    def test_a_drawing_says_where_its_lamps_are_and_what_is_seen_from_close_by(self):
        self.assertEqual(([[300, 120, styles.SHINES], [640, 80, 60]], [420, 200, 320], []), styles.views_of(raw()))
        self.assertEqual(([], list(styles.NEAR), []), styles.views_of(raw(svg("").split("</svg>")[0])))

    def test_what_cannot_be_read_there_is_said_and_harms_no_picture(self):
        for lamps, near in (("300", "1,2,300"), ("x,y", "1,2,300"), ("2000,10", "1,2,300"), ("nan,3", "1,2,300")):
            _, _, wrong = styles.views_of(raw(LAMPS.replace("300,120 640,80,60", lamps).replace("420,200,320", near)))
            self.assertEqual(1, len(wrong), (lamps, wrong))
            self.assertIn("data-lamps", wrong[0])
        for near in ("1,2", "900,2,300", "1,500,300", "1,2,10", "a"):
            _, box, wrong = styles.views_of(raw(LAMPS.replace("420,200,320", near)))
            self.assertEqual((list(styles.NEAR), 1), (box, len(wrong)), near)

    def test_words_are_taken_out_of_the_drawing_and_lie_in_front_of_the_style(self):
        without, alone, lines = styles._apart(raw())
        self.assertNotIn("@0@", without)
        self.assertIn("<rect", without)
        self.assertIn("@0@", alone)
        self.assertNotIn("<rect", alone)
        self.assertIn("translate(9 9)", alone)  # where the group that it stands in has put it
        self.assertEqual("Hello", lines[0]["runs"][0]["words"])
        self.assertEqual(("", []), styles._apart(raw(inside="<rect/>"))[1:])

    def test_a_speech_bubble_lies_in_front_with_its_words_and_a_house_with_a_sign_does_not(self):
        bubble = '<g id="speech"><path id="tail"/><rect id="bubble"/><text x="5" y="20">Hello</text></g>'
        house = '<g id="inn">%s<text x="5" y="20">Inn</text></g>' % "".join('<rect id="part-%d"/>' % n for n in range(9))
        without, alone, _ = styles._apart(raw(inside='<rect id="sky"/>' + house + bubble))
        for name, front in (("sky", False), ("part-0", False), ("part-8", False), ("tail", True), ("bubble", True)):
            self.assertEqual((not front, front), ('id="%s"' % name in without, 'id="%s"' % name in alone), name)
        self.assertLess(alone.index("bubble"), alone.index("@1@"))
        for style, front in (("neon", True), ("pixel", False)):  # in pixel art it has to get its steps from the style
            self.assertEqual(front, 'id="bubble"' in styles.jobs(raw(inside=bubble), style, ["whole"], str)[0]["said"], style)

    def test_the_near_view_is_drawn_anew_and_not_blown_up(self):
        near = styles.jobs(raw(), "book", ["near"], lambda view: view)[0]
        self.assertIn('viewBox="420 200 320 180"', near["svg"])
        self.assertIn('viewBox="420 200 320 180"', near["said"])

    def test_only_the_evening_has_lamps(self):
        whole, evening, near = styles.jobs(raw(), "book", styles.VIEWS, lambda view: view)
        self.assertEqual(([], False, 2, True, []), (whole["lamps"], whole["evening"], len(evening["lamps"]), evening["evening"], near["lamps"]))

    def test_the_letters_are_those_of_the_style_and_else_those_of_the_drawing(self):
        own = raw(LAMPS.replace("data-near", 'font-family="storybook" data-near'))
        self.assertIn("pixels.ttf", styles.jobs(own, "pixel", ["whole"], str)[0]["words"]["font"])
        self.assertIn("storybook.ttf", styles.jobs(own, "book", ["whole"], str)[0]["words"]["font"])


def here(words, said, waited_for=False):
    """Instead of a program of its own (factory_common.on_its_own): the same, here and now, and whoever asked reads what it said."""
    with open(said, "w", encoding="utf-8") as out, contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        styles.main([str(one) for one in words[1:]])


class GameCase(DraftsBase):
    def seen(self, picture, style):
        """The pictures of this style, as if they had been drawn."""
        for n, view in enumerate(styles.VIEWS, 1):
            file = self.game / styles.MADE / ("%s-%s-%s.webp" % (picture, style, n if picture == "now" else view))
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(("%s %s %s" % (picture, style, view)).encode())

    def direction(self):
        return (self.game / "docs/direction.md").read_text(encoding="utf-8")


class ShowTests(GameCase):
    def show(self, *said):
        """What is asked of Godot, which draws whatever it is given."""
        self.asked = []

        def draw(wanted, scene=None, tell=None):
            self.asked.append((wanted, scene))
            for one in wanted:
                Path(one["to"]).parent.mkdir(parents=True, exist_ok=True)
                Path(one["to"]).write_bytes(b"webp")
                tell(Path(one["to"]))
            return []
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(styles, "draw", draw), mock.patch.object(factory_common, "on_its_own", here), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = styles.main(["show", str(self.game), *said])
        return code, out.getvalue(), err.getvalue()

    def test_all_drawings_in_all_styles_are_one_start_of_godot_and_the_rest_of_their_views_another(self):
        for name in "abc":
            self.draw(name, svg(WORDS, LAMPS))
        code, _, wrong = self.show("--in", "pixel,water")
        self.assertEqual((0, "", 2), (code, wrong, len(self.asked)))
        for (wanted, _), views in zip(self.asked, (styles.VIEWS[:1], styles.VIEWS[1:])):
            *pictures, sheet = wanted
            self.assertEqual({"%s-%s-%s.webp" % (name, style, view) for name in "abc" for style in ("pixel", "water") for view in views}, {Path(one["to"]).name for one in pictures})
            self.assertEqual([2, 2, 2], [len(row) for row in sheet["sheet"]])
            self.assertEqual(self.game.resolve() / styles.SHEET, Path(sheet["to"]))

    def test_without_styles_it_takes_every_one_that_fits(self):
        self.draw("a", svg(WORDS, LAMPS))
        self.show("a", "--views", "whole")
        self.assertEqual(styles.fits(False), [Path(one["to"]).name.split("-")[1] for one in self.asked[0][0][:-1]])

    def test_what_is_wrong_with_one_drawing_is_said_and_the_others_are_drawn(self):
        self.draw("a", "a frog")
        self.draw("b", svg(WORDS, LAMPS))
        code, _, wrong = self.show("a", "b", "c", "--in", "book")
        self.assertEqual(1, code)
        self.assertIn("a.svg: it cannot be read as XML", wrong)
        self.assertIn("c.svg: it is not there", wrong)
        self.assertEqual({"b"}, {Path(one["to"]).name[0] for one in self.asked[0][0][:-1]})

    def test_a_style_that_does_not_fit_is_said_and_not_drawn(self):
        self.draw("a", svg(WORDS, LAMPS))
        code, _, wrong = self.show("a", "--in", "toy")
        self.assertEqual((1, []), (code, self.asked))
        self.assertIn("three dimensions", wrong)

    def test_a_scene_is_built_and_each_of_its_styles_is_asked_for_with_its_views(self):
        self.draw("a")
        (self.game / styles.SCENE_FILE).write_bytes(b"class Scene")
        self.show("scene", "--in", "toy,pixel")
        wanted = [one for some, _ in self.asked for one in some if "sheet" not in one]
        self.assertEqual(({b"class Scene"}, 9), ({scene for _, scene in self.asked}, len(wanted)), "three styles from three sides, and the sheets, in one project")
        self.assertEqual({"scene-toy-near.webp", "scene-pixel-near.webp", "scene-real-near.webp"}, {Path(one["to"]).name for one in wanted if one.get("view") == "near"},
                         "what is real comes along, also when nobody has asked for it")

    def test_what_is_no_style_and_no_view_is_refused(self):
        for said in (("--in", "crayon"), ("--views", "left")):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                styles.main(["show", str(self.game), "a", *said])


class DrawTests(unittest.TestCase):
    def draw(self, code, *ends):
        """What is said of two pictures when Godot says this of them and ends so."""
        with tempfile.TemporaryDirectory() as folder:
            wanted = [{"to": str(Path(folder) / name), "style": "book"} for name in ("a-book-whole.webp", "a-book-near.webp")]
            said = ["Godot Engine v4.8.stable.mono.official - https://godotengine.org", *("@ %s %s" % (end, one["to"]) for end, one in zip(ends, wanted))]

            def run(cmd, cwd, timeout, watch, quiet, also):
                self.more = [watch(line) for line in said]
                self.assertLess(quiet, timeout)  # it ends when nothing comes any more, and not because there are many pictures
                return godot_run.Ran(code, "\n".join(said), "", 540)
            with mock.patch.object(godot_run, "binary", return_value="godot"), mock.patch.object(godot_run, "run", run), \
                    mock.patch.object(styles, "_project", lambda *_: contextlib.nullcontext(Path(folder))):
                return styles.draw(wanted)

    def test_a_picture_that_godot_cannot_draw_is_named(self):
        self.assertEqual(["a-book-near.webp: Godot cannot draw it"], self.draw(0, "made", "cannot"))

    def test_a_picture_for_which_there_was_no_time_is_not_called_faulty(self):
        late, missing = self.draw(None, "made")
        self.assertIn("within 540 seconds", late)
        self.assertIn("no time for 1 of 2 pictures: a-book-near.webp", missing)

    def test_nobody_waits_for_godot_to_close_when_all_pictures_are_there(self):
        self.assertEqual([], self.draw(None, "made", "made"))
        self.assertEqual([None, None, styles.CLOSES], self.more)


class TakeTests(GameCase):
    def setUp(self):
        super().setUp()
        self.draw("b", svg(WORDS, LAMPS))
        self.look("Like an old book.\n\nThe picture: docs/drafts/a.svg")
        self.seen("b", "water")
        kit = self.game / "Assets/Game/Kit/Style.cs"
        kit.parent.mkdir(parents=True, exist_ok=True)
        kit.write_text("class Style { }\n", encoding="utf-8")
        os.environ["STUDIO_EVENTS"] = str(self.game.parent / "events.jsonl")  # tearDown gives all of it back. A patch would end behind that, and leave this studio to later tests

    def test_taking_one_writes_the_style_the_star_and_the_line_and_keeps_the_persons_words(self):
        styles.take(self.game, "water", "b")
        self.assertEqual("water", styles.chosen(self.game))
        self.assertEqual([b"b water whole", b"b water evening", b"b water near"], [path.read_bytes() for path in styles.star(self.game)])
        look = self.direction().split("## Look")[1].split("## Sound")[0]
        for line in ("Like an old book.", "The picture: docs/drafts/b.svg", "The style: Watercolour"):
            self.assertEqual(1, look.count(line), look)
        self.assertNotIn("a.svg", look)
        self.assertEqual("b.svg", drafts.chosen(self.game).name)

    def test_another_style_takes_the_place_of_the_first(self):
        styles.take(self.game, "water", "b")
        self.seen("now", "comic")
        styles.take(self.game, "comic")
        self.assertEqual(("comic", 1), (styles.chosen(self.game), self.direction().count("The style: ")))
        self.assertIn("The style: Comic", self.direction())
        self.assertIn("The picture: docs/drafts/b.svg", self.direction())
        self.assertEqual(b"now comic whole", styles.star(self.game)[0].read_bytes())

    def test_when_one_file_cannot_be_written_nothing_is_taken(self):
        before, write = self.direction(), styles.records.write_atomic

        def refuse(path, data, *more):
            if Path(path).name == "near.webp":
                raise OSError("no room")
            write(path, data, *more)
        with mock.patch.object(styles.records, "write_atomic", refuse), self.assertRaises(ValueError):
            styles.take(self.game, "water", "b")
        self.assertEqual(("", [], before), (styles.chosen(self.game), styles.star(self.game), self.direction()))
        self.assertFalse((self.game / styles.STYLE).exists())
        self.assertFalse((self.game / styles.STAR / "whole.webp").exists())

    def test_what_nobody_has_seen_cannot_be_taken(self):
        for style, picture in (("pixel", "b"), ("water", "c"), ("crayon", "b")):
            with self.assertRaises(ValueError):
                styles.take(self.game, style, picture)
        self.assertEqual("", styles.chosen(self.game))

    def test_pixel_art_takes_its_colours_out_of_the_drawing(self):
        said = styles.says("pixel", raw(inside='<rect width="9" height="9" fill="#c9463d"/>'))
        self.assertRegex(said, r"\Apixel\npalette: ([0-9a-f]{6} ?){8,32}\npoints: \d+\n\Z")
        self.assertIn("c9463d", said)
        self.assertEqual("water\n", styles.says("water", raw()))


class SampleTests(unittest.TestCase):
    def test_the_studios_own_drawing_is_sound_and_says_what_its_views_need(self):
        data, wrong = drafts.sound(styles.SAMPLE / "kite.svg")
        self.assertEqual(([], []), (wrong, drafts.left_out(data)))
        lamps, near, amiss = styles.views_of(data)
        self.assertEqual([], amiss)
        self.assertGreater(len(lamps), 3)
        self.assertNotEqual(list(styles.NEAR), near)

    def test_every_example_that_is_there_is_light_enough_for_the_page(self):
        files = list(styles.SAMPLES.glob("*.webp"))
        self.assertEqual([], [path.name for path in files if path.stat().st_size > 70 * 1024])
        self.assertLess(sum(path.stat().st_size for path in files), 2 * 1024 * 1024)
        for name in styles.fits(True) + styles.fits(False):
            for view in styles.VIEWS:
                self.assertTrue((styles.SAMPLES / ("%s-%s.webp" % (name, view))).is_file(), "%s-%s" % (name, view))


@unittest.skipUnless(GODOT, "no Godot here")
class GodotTests(GameCase):
    def test_godot_draws_a_drawing_in_two_styles_and_the_next_time_builds_nothing(self):
        self.draw("a", svg(WORDS, LAMPS))
        made, wrong = styles.show(self.game, ["a"], ["book", "pixel"], ["whole", "evening"])
        self.assertEqual(([], 4), (wrong, len(made)))
        self.assertEqual(4, len({path.read_bytes() for path in made}))
        self.assertTrue(all(path.read_bytes()[:4] == b"RIFF" and path.stat().st_size <= styles.MOST for path in made))
        self.assertTrue((self.game / styles.SHEET).is_file())
        first = [path.read_bytes() for path in made]
        for path in made:  # what is there is not drawn anew
            path.unlink()
        with mock.patch.object(godot_run, "build", side_effect=AssertionError("it was built again")):
            made, wrong = styles.show(self.game, ["a"], ["book", "pixel"], ["whole", "evening"])
        self.assertEqual(([], first), (wrong, [path.read_bytes() for path in made]))  # the same drawing is the same picture

    def test_a_scene_is_built_once_and_looks_through_the_camera_that_is_asked_for(self):
        self.draw("a")
        (self.game / styles.SCENE_FILE).write_text(SCENE, encoding="utf-8")
        made, wrong = styles.show(self.game, ["scene"], ["toy"])
        self.assertEqual(([], 3), (wrong, len({path.read_bytes() for path in made})))
        (self.game / styles.SCENE_FILE).write_text(SCENE.replace("AddChild(_space);", "AddChild(_spaec);"), encoding="utf-8")
        with self.assertRaisesRegex(godot_run.Problem, "_spaec"):
            styles.show(self.game, ["scene"], ["toy"])


SCENE = """using Godot;
namespace Game.Runtime
{
    public sealed partial class Scene : Stage
    {
        private Space _space;
        protected override void Begin() { _space = new Space(); AddChild(_space); _space.Ball(1f, new Color("c9463d"), Vector3.Zero); }
        protected override void Live()
        {
            _space.Hour(StudioStyles.View == "evening" ? 20f : 12f);
            _space.Camera.LookAtFromPosition(new Vector3(0f, 1f, StudioStyles.View == "near" ? 3f : 8f), Vector3.Zero, Vector3.Up);
        }
        protected override void Paint() { }
        protected override void Write() { }
    }
}
"""


class BesideTests(GameCase):
    def beside(self):
        self.asked = []
        with mock.patch.object(styles, "draw", lambda wanted: self.asked.extend(wanted) or []):
            return styles.beside(self.game)

    def test_the_star_lies_above_and_the_newest_pictures_of_the_game_below(self):
        self.assertIn("no star", self.beside()[1][0])
        self.look("")
        (self.game / "Assets/Game/Kit").mkdir(parents=True, exist_ok=True)
        (self.game / "Assets/Game/Kit/Style.cs").write_text("", encoding="utf-8")
        self.draw("b", svg(WORDS, LAMPS))
        self.seen("b", "water")
        styles.take(self.game, "water", "b")
        self.assertIn("no picture of the game", self.beside()[1][0])
        (self.game / ".studio/look.png").write_bytes(b"png")
        self.assertEqual((self.game.resolve() / styles.BESIDE, []), self.beside())
        above, below = self.asked[0]["sheet"]
        self.assertEqual((["whole.webp", "evening.webp", "near.webp"], ["look.png"]), ([Path(one).name for one in above], [Path(one).name for one in below]))


class AgainTests(GameCase):
    def test_a_game_from_before_the_styles_is_told_so(self):
        made, wrong = styles.again(self.game)
        self.assertEqual(([], 1), (made, len(wrong)))
        self.assertIn("before games had styles", wrong[0])

    def test_its_moments_are_drawn_in_every_style_but_its_own(self):
        kit, tape, asked = self.game / "Assets/Game/Kit", self.game / "tape.json", []
        kit.mkdir(parents=True, exist_ok=True)
        (kit / "Style.cs").write_text("", encoding="utf-8")
        tape.write_text('{"ticks": 1000}', encoding="utf-8")

        def stills(game, wanted, also, wide, most, hears):
            asked.append((also["STUDIO_STYLE"], sorted(wanted[0][1])))
            for file in wanted[0][1].values():
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(b"webp")
            return []
        with mock.patch.object(godot_run, "stills", stills), mock.patch("models._recording", return_value=tape):
            made, wrong = styles.again(self.game)
        self.assertEqual([(name, [300, 600, 900]) for name in styles.fits(False) if name != "book"], asked)
        self.assertEqual(([], 3 * len(asked)), (wrong, len(made)))
        self.assertIn("now-pixel-3.webp", {path.name for path in made})


if __name__ == "__main__":
    unittest.main()
