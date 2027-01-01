"""The story line as the one meets it who asked for it: what was seen of a moment stays with it, and the page answers each click (tools/story.py, tools/reached.py,
dashboard/static/index.html). Controls: C3 (the story is the person's).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio_case import Base, on_the_page  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
from test_qr_ways import WaysBase  # noqa: E402
import reached  # noqa: E402
import story  # noqa: E402

LINE = """The Lamp

# The valley

## She sets out
The girl lights her lamp and goes.
+ The owl
### The owl asks
It wants to know where the light comes from.
+ The mouse
### The mouse asks
It wants to sit beside the light.

## The storm
It blows, and everybody shuts the door.
Feels: tense, 3
> Knock
### Somebody opens
It is the miller.
> Go on alone

## The light comes on
The end.
"""
WEBP = b"RIFF\x0c\0\0\0WEBPVP8 pict"


class WhatWasSeenStays(Base):
    def setUp(self):
        super().setUp()
        (self.game / story.FILE).write_text(LINE, encoding="utf-8")
        (self.game / reached.FOLDER).mkdir(parents=True)
        (self.game / reached.PLAYED).write_text(json.dumps({"she-sets-out": 0, "the-storm": 7200}), encoding="utf-8")
        (self.game / reached.MADE).write_text(json.dumps({"the-storm": "abc"}), encoding="utf-8")
        (self.game / reached.FOLDER / "the-storm.webp").write_bytes(WEBP)

    def moment(self, name):
        return next(one for one in story.seen(self.game)["moments"] if one["id"] == name)

    def test_a_moment_with_another_name_keeps_its_minute_and_its_picture(self):
        on_the_page(lambda: story.change(self.game, {"do": "say", "moment": "the-storm", "name": "The calm"}))
        calm = self.moment("the-calm")
        self.assertEqual((calm["minute"], bool(calm["shot"])), (2.0, True))
        self.assertEqual(json.loads((self.game / reached.MADE).read_text(encoding="utf-8")), {"the-calm": "abc"})
        self.assertFalse((self.game / reached.FOLDER / "the-storm.webp").exists())

    def test_so_does_one_that_is_called_otherwise_in_a_way_that_they_take(self):
        (self.game / "docs" / "drafts").mkdir()
        way = story.changed(LINE, {"do": "say", "moment": "the-storm", "name": "The great wind"})
        (self.game / "docs" / "drafts" / "story-1a.txt").write_text(way, encoding="utf-8")
        on_the_page(lambda: story.take(self.game, "story-1a"))
        self.assertEqual((self.moment("the-great-wind")["minute"], bool(self.moment("the-great-wind")["shot"])), (2.0, True))

    def test_a_moment_to_which_somebody_who_played_came_is_in_the_game_though_no_ticket_is_named(self):
        self.assertEqual((self.moment("she-sets-out")["state"], self.moment("the-light-comes-on")["state"]), ("there", "planned"))
        text = (self.game / story.FILE).read_text(encoding="utf-8").replace("Feels: tense, 3", "Feels: tense, 3\nPiece: T-0003")
        (self.game / story.FILE).write_text(text, encoding="utf-8")
        seen = story.seen(self.game, [{"id": "T-0003", "stage": "building"}])
        self.assertEqual([one["state"] for one in seen["moments"] if one["id"] == "the-storm"], ["building"])  # its ticket knows better


class ThePageAnswers(PageCase):
    def told(self, code, text=LINE, **more):
        (self.game / "docs").mkdir(exist_ok=True)
        (self.game / story.FILE).write_text(text, encoding="utf-8")
        return self.ask([self.studio(**more)], code)[0]

    def test_the_moment_stays_open_until_the_line_has_the_new_one(self):
        """The answer comes before the story that holds it, and for two seconds the page was shut and jumped."""
        got = self.told("""const g = game(), pick = sections.find((s) => s.id === "story").pick, all = [];
            redraw = () => {}; send = (route, body, more) => more.done({ ok: true, moment: "it-clears-up" });
            tale.open = "the-storm"; changeStory(g, momentOf(g.story, "the-storm"), { do: "after" }, true, "x");
            all.push(pick().open); g.story.moments.push({ ...g.story.moments[0], id: "it-clears-up" }); all.push(pick().open); return all;""")
        self.assertEqual(got, ["the-storm", "it-clears-up"])

    def test_a_wish_for_other_ways_is_answered_at_once(self):
        got = self.told("""const g = game(), m = momentOf(g.story, "the-storm"); tale.open = m.id; tale.said = SENT;
            const before = said(saidOf(g, m.id)); studio.wishes = [{ id: "W-1", kind: "story", project: "demo", state: "waits", about: "story the-storm", text: "x", made: "" }];
            return [before, saidOf(g, m.id)];""")
        self.assertIn("It is sent.", got[0])
        self.assertIsNone(got[1])  # now the wish itself stands there

    def test_the_signs_on_the_line_are_explained_and_only_those_that_are_there(self):
        code = "return signsOf(game().story).map(said);"
        self.assertEqual(self.told(code), ["here one chooses"])
        self.assertEqual(self.told(code, LINE.replace("> Knock", "? Knock").replace("> Go on alone\n", "")), ["one can miss this"])

    def test_a_way_that_is_looked_at_large_has_its_pictures(self):
        """Seen whole it was a row of dots, and smaller than on the card. Large it is laid like the story itself, and no drawing of it goes without pictures."""
        code = self.page.split("\nfunction showWay(")[1].split("\n}\n")[0]
        self.assertLess(code.index("wayBox(g, story, false, tell)"), code.index("box.place()"))
        self.assertNotIn("dots", self.page.split("\nfunction layWide(")[1].split("\n}\n")[0])

    def test_somebody_who_writes_while_the_story_changes_elsewhere_is_not_refused_for_ever(self):
        got = self.told("""const was = structuredClone(game()), m = momentOf(was.story, "the-storm"), now = game().story, all = [];
            now.sign = "new"; momentOf(now, "she-sets-out").text = "x"; all.push(signFor(was, m) === "new");
            momentOf(now, "the-storm").text = "Somebody else wrote this."; now.sign = "newer";
            const box = { replaceChildren: (...told) => all.push(said(told[0])) }; tale.moment = { querySelector: () => box };
            intoView = () => 0; send = (route, body) => { all.push(body.sign); }; changeStory(was, m, { do: "change", text: "Mine." }); changeStory(was, m, { do: "change", text: "Mine." }); return all;""")
        self.assertEqual((got[0], len(got), got[2]), (True, 3, "newer"))  # they see what it says now before their words take its place
        self.assertIn("It says now: \u201cThe storm: Somebody else wrote this.\u201d. Press once more", got[1])

    def test_who_has_kept_a_change_has_the_focus_beside_the_words_that_say_so(self):
        """It went to the picture on the line, and on most screens that was out of sight by then."""
        got = self.told("""const g = game(), m = momentOf(g.story, "the-storm"); tale.open = m.id; tale.doing = ""; tale.said = "It stands so.";
            const was = el; let roles = []; el = (...a) => { const n = was(...a), set = n.setAttribute; n.setAttribute = (k, v) => { if (k === "role") roles.push(v); set && set.call(n, k, v); }; return n; };
            const acts = actsOf(g, g.story, m); return [roles, !!find([acts], "story/shut")];""")
        self.assertEqual(got, [["status"], True])
        self.assertIn('toStation(id); focusOn(byKey("story/change"), true);', self.page)


class WhatCannotBeRead(WaysBase):
    def test_the_studio_mends_a_story_that_cannot_be_read_by_itself(self):
        """It stood on the page only, and until somebody pasted a sentence the person could change nothing in their story."""
        self.assertIsNone(self.item("mend"))
        self.line.write_text(self.line.read_text(encoding="utf-8") + "\n- a loose line\n", encoding="utf-8")
        got = self.item("mend")
        self.assertEqual("Mend what cannot be read in your story", got["text"])
        self.assertIn("a line that begins with - has no meaning here", got["how"])
