"""Tests for the pictures of how a game may look: what may stand in one, and which one was chosen (tools/drafts.py; C3, C7)."""
import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import Base, on_the_page  # noqa: E402
import drafts  # noqa: E402
import question  # noqa: E402

HEAD = '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 960 540">'


def svg(inside='<rect width="960" height="540" fill="#123"/>', head=HEAD):
    return head + inside + "</svg>"


class DraftsBase(Base):
    def draw(self, name="a", text=None):
        file = self.game / "docs" / "drafts" / (name + ".svg")
        file.parent.mkdir(exist_ok=True)
        file.write_bytes((svg() if text is None else text).encode("utf-8"))
        return file

    def look(self, under):
        (self.game / "docs" / "direction.md").write_text(
            "# Creative direction\n\n## Look\n%s\n\n## Sound\nThe picture: docs/drafts/c.svg\n" % under, encoding="utf-8")


class SoundTests(DraftsBase):
    def test_a_drawing_that_holds_everything_itself_is_sound(self):
        for inside in ("", '<defs><linearGradient id="g"/></defs><rect fill="url(#g)"/><use href="#g"/><use xlink:href="#g"/>',
                       '<style>.a { fill: url("#g") }</style><text font-family="system-ui">4 of 9</text>', "<title>A frog</title>"):
            self.assertEqual([], drafts.problems(self.draw(text=svg(inside))), inside)
        self.assertEqual([], drafts.problems(self.draw(text='<?xml version="1.0" encoding="UTF-8"?>\n' + svg())))

    def test_what_runs_or_comes_from_elsewhere_is_named(self):
        for inside in ("<script>1</script>", "<foreignObject/>", '<image href="#a"/>', '<filter><feImage href="#a"/></filter>',
                       '<rect onclick="x()"/>', '<rect ONLOAD="x()"/>', '<a href="https://example.com"><rect/></a>', '<use xlink:href="b.svg#x"/>',
                       '<use href="data:image/svg+xml,x"/>', '<rect fill="url(b.svg#g)"/>', "<rect fill=\"URL( 'http://example.com' )\"/>",
                       '<rect style="fill: url(//example.com/x)"/>', '<style>@import "x.css";</style>', "<style>@IMPORT url(#a);</style>",
                       '<style>.a { fill: u\\72l(x.svg) }</style>', "<style>.a { fill: url(/* # */x.svg) }</style>",
                       '<style>.a { content: "/*"; fill: url(//example.com/x); quotes: "*/" }</style>',
                       '<style>.a { background: image-set("x.png" 1x) }</style>', '<a><set attributeName="href" to="x.svg"/></a>', '<body xmlns="http://www.w3.org/1999/xhtml"/>'):
            self.assertEqual(1, len(drafts.problems(self.draw(text=svg(inside)))), inside)

    def test_what_is_no_such_drawing_at_all_is_named(self):
        for text in ("", "a frog", svg()[:-3], "<!DOCTYPE svg>" + svg(), '<!DOCTYPE svg [<!ENTITY a "b">]>' + svg("&a;"),
                     '<?xml-stylesheet href="x.css"?>' + svg(), '<?xml version="1.0" encoding="utf-16"?>' + svg(),
                     svg(head='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'), svg(head='<svg xmlns="http://www.w3.org/2000/svg">'),
                     svg("<!-- %s -->" % ("x" * drafts.MOST_BYTES))):
            self.assertEqual(1, len(drafts.problems(self.draw(text=text))), text[:80])
        self.assertEqual(3, len(drafts.problems(self.draw(text="<html/>"))))
        self.assertEqual(1, len(drafts.problems(self.game / "docs" / "drafts" / "z.svg")))
        latin = self.draw()
        latin.write_bytes(svg("<title>é</title>").encode("latin-1"))
        self.assertEqual(["it is not saved as UTF-8"], drafts.problems(latin))


    def test_a_small_file_that_draws_the_same_thing_a_million_times_is_refused(self):
        def nested(levels):
            return svg('<rect id="g0" width="9" height="9"/>' + "".join('<g id="g%d">%s</g>' % (n, '<use href="#g%d"/>' % (n - 1) * 10) for n in range(1, levels + 1)))
        self.assertEqual([], drafts.problems(self.draw(text=nested(3))))
        self.assertIn("draws more than", drafts.problems(self.draw(text=nested(6)))[0])
        self.assertIn("draws more than", drafts.problems(self.draw(text=svg('<g id="a"><use href="#a"/></g>')))[0])
        self.assertEqual([], drafts.problems(self.draw(text=svg('<path d="M1 1h9"/>' * 10000))))
        self.assertEqual([], drafts.problems(self.draw(text=svg("<g>" * 9000 + '<use href="#z"/>' + "</g>" * 9000))))

    def test_a_filter_counts_for_the_shapes_that_it_is_on_and_however_it_is_written(self):
        """500 blurs in one style took a browser over 40 seconds, and a <style> for every <rect> 22. Twelve shapes with a shadow took one."""
        soft, rect = '<filter id="Soft"><feGaussianBlur stdDeviation="4"/></filter>', '<rect class="sky" width="9" height="9"/>'
        shadow = '<filter id="s"><feGaussianBlur stdDeviation="4"/><feOffset dx="4"/><feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter>'

        def styled(sheet):
            return svg(soft + "<style>%s</style>" % sheet + rect * 100)
        for text in (svg(shadow + '<rect filter="url(#s)"/>' * 12), svg('<rect filter="none"/>' * 100), styled(".sky { fill: red } .glow, g.sky { filter: url(#Soft) }")):
            self.assertEqual([], drafts.problems(self.draw(text=text)))
        for text in (svg('<rect style="filter: %s"/>' % ("blur(4px) " * 100)), svg('<rect filter="%s"/>' % ("blur(4px) " * 100)), styled("rect { filter: url(#Soft) }"),
                     styled("g, * { filter: url(#Soft) }"), styled("@media all { svg > .sky { filter: blur(4px) } }"), styled(".sky { filter: blur(4px); b { fill: red } }"),
                     styled("@keyframes k { 0% { filter: blur(4px) } } .sky { animation: k 1s }")):
            self.assertEqual(1, len(drafts.problems(self.draw(text=text))), text[:300])

    def test_a_picture_whose_filters_hold_up_the_browser_is_refused_with_what_to_do_instead(self):
        """A hundred blurs took a browser 5 seconds, and one large feMorphology more than 20."""
        def blurred(shapes, steps=1, how='filter="url(#soft)"', more=""):
            return svg('<filter id="soft">%s</filter>%s' % ('<feGaussianBlur stdDeviation="4"/>' * steps, more) + ('<circle r="9" %s/>' % how) * shapes)
        for text in (blurred(30), blurred(6, steps=5), blurred(0) + "", svg('<circle r="9"/>' * 300)):
            self.assertEqual([], drafts.problems(self.draw(text=text)))
        for text in (blurred(100), blurred(20, steps=5), blurred(100, how='style="filter:blur(4px)"'), blurred(100, how='class="soft"', more="<style>.soft{filter:url(#soft)}</style>")):
            said, = drafts.problems(self.draw(text=text))
            self.assertIn("put one filter on a group in place of one on each shape", said)
        for name in ("feMorphology", "feTurbulence", "feDiffuseLighting", "feSpecularLighting"):
            said, = drafts.problems(self.draw(text=svg('<filter id="f"><%s/></filter>' % name)))
            self.assertRegex(said, r"\A<%s> may not stand in it, for it can hold up the browser: draw " % name)


class ChosenTests(DraftsBase):
    def test_the_last_line_under_look_says_which_one_was_chosen(self):
        a, b = self.draw("a"), self.draw("b")
        self.draw("c")
        self.assertIsNone(drafts.chosen(self.game))  # there is no such page yet
        for under, there in (("Paper cut-outs\n\nThe picture: docs/drafts/a.svg", a), ("The picture: docs/drafts/a.svg\nThe picture: docs/drafts/b.svg", b),
                             ("Bright.", None), ("I like The picture: docs/drafts/a.svg", None), ("<!-- The picture: docs/drafts/a.svg -->", None),
                             ("The picture: docs/drafts/d.svg", None), ("The picture: docs/drafts/../a.svg", None)):
            self.look(under)
            self.assertEqual(there, drafts.chosen(self.game), under)

    def says(self, *more, game=None):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = drafts.main(["chosen", str(game or self.game), *more])
        return code, said.getvalue()

    def ask(self):
        (self.root / "studio.json").write_text(json.dumps({"projects": [{"slug": "demo", "path": str(self.game)}]}), encoding="utf-8")
        return question.ask("demo", {"title": "How shall it look?", "about": ["demo look"], "then": "Write it.", "fields": [{
            "id": "look", "label": "The look", "suggest": "b", "words": "may", "into": "docs/direction.md#Look", "choices": [
                *({"id": n, "label": "Picture " + n, "picture": "docs/drafts/%s.svg" % n} for n in "abc"), {"id": "none", "label": "None of these"}]}]}, self.game)

    def test_a_click_counts_before_anybody_has_written_it_on_the_page(self):
        self.look("")
        self.assertEqual((1, True), (self.says()[0], "none was suggested" in self.says()[1]))
        for name in "abc":
            self.draw(name)
        qid = self.ask()
        code, said = self.says()
        self.assertEqual((0, True, True), (code, "has not chosen a picture yet" in said, said.endswith("the studio suggested: %s\n" % drafts.factory_common.typed(
            drafts.file_of(self.game, "b")))), said)
        clicks = [lambda _: None, lambda _: on_the_page(lambda: question.answer(qid, {"look": {"choice": "c"}}))]
        with mock.patch.object(drafts.time, "sleep", side_effect=lambda _: clicks.pop(0)(_)):
            code, said = self.says("--wait", "60")
        self.assertEqual((0, True, []), (code, said.startswith("The person has chosen this picture: ") and "c.svg" in said, clicks), said)
        copy = self.game.parent / ".worktrees" / "demo-T-0001"
        copy.mkdir(parents=True)
        (copy / "game.json").write_text('{"slug": "demo"}', encoding="utf-8")
        self.assertEqual(said, self.says(game=copy)[1])
        self.assertEqual(said, self.says(game="demo")[1], "its bare name will do")

    def test_none_of_them_is_said_and_the_page_counts_where_no_question_was_asked(self):
        for name in "abc":
            self.draw(name)
        self.look("The picture: docs/drafts/a.svg")
        self.assertIn("a.svg", self.says()[1])
        self.look("")
        qid = self.ask()
        on_the_page(lambda: question.answer(qid, {"look": {"choice": "none"}}))
        self.assertRegex(self.says()[1], r"wants none of the pictures.* suggested: .*b\.svg")

    def test_their_own_words_about_the_look_come_along_and_count_more(self):
        for name in "abc":
            self.draw(name)
        self.look("")
        qid = self.ask()
        self.assertNotIn("counts more", self.says()[1])
        on_the_page(lambda: question.answer(qid, {"look": {"choice": "a", "words": "No rain.\nAnd a red boat"}}))
        said = self.says()[1]  # before anybody has written it on the page
        self.assertIn("a.svg\nWhat they have said about the look counts more than the picture:\n| No rain.\n| And a red boat\n", said)
        with contextlib.redirect_stdout(io.StringIO()):
            question.write(qid)
        said = self.says()[1]  # and after it, once
        self.assertIn("| Picture a\n", said)
        self.assertEqual(1, said.count("And a red boat"), said)
        self.look("Bright, and nothing that blinks")
        self.assertEqual(1, self.says()[1].count("| Bright, and nothing that blinks\n"))

    def test_only_a_file_of_the_folder_for_them_has_a_name(self):
        a = self.draw("a")
        self.assertEqual(a, drafts.file_of(self.game, "a"))
        for name in ("b", "A", "abc", "../a", "a.svg", "", None):
            self.assertIsNone(drafts.file_of(self.game, name), name)
        if os.name != "nt":
            (self.game / "secret.svg").write_text(svg(), encoding="utf-8")
            (a.parent / "e.svg").symlink_to(self.game / "secret.svg")
            self.assertIsNone(drafts.file_of(self.game, "e"))


if __name__ == "__main__":
    unittest.main()
