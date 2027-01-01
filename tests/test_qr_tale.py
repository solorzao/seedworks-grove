"""The story of a game as a line with branches: how it is read, what is noticed in it, and how one thing in it changes (tools/story.py)."""
import contextlib
import io
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio_case import REPO, Base, a_run, answered, on_the_page  # noqa: E402
sys.path.insert(0, str(REPO / "dashboard"))
import question  # noqa: E402
import story  # noqa: E402

TALE = """The Wrong Note

A band that has quarrelled for thirty years.

# The vineyards

## The last ride
Anton gives the lad the brake.
Who: Anton
Feels: quiet, 1
Asks: Why does he want nobody to notice?

## Five get on
You show each of them a seat.
Who: Hanne, Bruno
Feels: funny, 2
+ Who sits beside whom
### Two begin to talk
They tell what they have kept for long.
Who: Hanne
Feels: tender, 2
+ What is in the parcels
### One parcel hums
It gives a long low note.
Who: Bruno
Feels: curious, 2

# The forest

## The quarrel breaks out
Two of them have jumped up.
Who: Bruno
Feels: angry, 4
> Stop at the halt
### The forester heard it
She heard the note out here.
Who: Hanne
Feels: curious, 3
> Whistle, and drive on
### He lets go of the whistle
All fall silent.
Who: Anton
Feels: tense, 3
? Look behind the shed
### The old poster
The five of them, young.
Feels: tender, 2

## He takes off his cap
The great moment.
The note was his whistle.
Who: Anton, Hanne, Bruno
Feels: solemn, 5
Answers: Why does he want nobody to notice?

## Thursdays
The end.
On Thursdays he whistles in the right place.
Who: Anton
Feels: glad, 3
"""


def small(*moments):
    """A story of these moments, each with what stands below its name."""
    return "A tale\n\n" + "\n".join("## %s\nIt happens.\n%s\n" % (name, more) for name, more in moments)


def says(text):
    return [one["says"] for one in story.notices(story.read(text))]


def lines(text):
    """(the lines that only the new one has, those that only the old one has), when all the others stand in their order."""
    import difflib
    found = [line for line in difflib.ndiff(TALE.splitlines(), text.splitlines()) if line[0] in "+-"]
    return [line[2:] for line in found if line[0] == "+"], [line[2:] for line in found if line[0] == "-"]


class Reading(unittest.TestCase):
    def test_a_story_lies_on_a_line_that_parts_and_comes_together_again(self):
        found = story.read(TALE)
        self.assertEqual(found["wrong"], [])
        at = {one["id"]: (one["x"], one["y"]) for one in found["moments"]}
        self.assertEqual([at[one] for one in ("the-last-ride", "five-get-on", "two-begin-to-talk", "one-parcel-hums", "the-quarrel-breaks-out")], [(0, 0), (1, 0), (2, -0.5), (2, 0.5), (3, 0)])
        self.assertGreater(at["the-old-poster"][1], at["he-lets-go-of-the-whistle"][1])
        goes = {(one["from"], one["to"], one["kind"]) for one in found["lines"]}
        self.assertLessEqual({("the-quarrel-breaks-out", "the-forester-heard-it", "one"), ("the-forester-heard-it", "he-takes-off-his-cap", "next"),
                              ("the-quarrel-breaks-out", "the-old-poster", "beside"), ("five-get-on", "one-parcel-hums", "all")}, goes)
        self.assertEqual([(one["name"], one["from"], one["to"]) for one in found["places"]], [("The vineyards", 0, 2), ("The forest", 3, 6)])
        self.assertEqual(found["threads"], [{"asks": "Why does he want nobody to notice?", "from": "the-last-ride", "to": "he-takes-off-his-cap"}])

    def test_no_two_moments_lie_on_the_same_spot(self):
        spots = [(one["x"], one["y"]) for one in story.read(TALE)["moments"]]
        self.assertEqual(len(spots), len(set(spots)))

    def test_what_one_can_miss_on_a_way_of_its_own_has_a_place_too(self):
        found = story.read(small(("One", "> Left\n### A\nx\n?? Look\n#### B\nx\n> Right\n### C\nx\n? Listen\n### D\nx"), ("Two", "")))
        spots = [(one["x"], one["y"]) for one in found["moments"]]
        self.assertEqual((found["wrong"], len(set(spots))), ([], 6))

    def test_what_one_can_miss_in_a_place_lies_in_that_place(self):
        found = story.read("T\n# Hill\n## One\nx\n? Look\n### Fox\nx\n### Owl\nx\n# Tower\n## Two\nx\n")
        self.assertEqual([(one["name"], one["from"], one["to"]) for one in found["places"]], [("Hill", 0, 2), ("Tower", 3, 3)])

    def test_a_moment_in_other_letters_has_a_name_in_an_address_too(self):
        self.assertEqual([story.id_of(name) for name in ("He takes off his cap", "Über den Fluss", "...")], ["he-takes-off-his-cap", "uber-den-fluss", ""])
        self.assertRegex(story.id_of("雪が降る"), "^moment-[0-9a-f]{8}$")

    def test_each_mistake_is_named_with_its_line_and_with_how_it_has_to_be(self):
        begin = "A tale\n\n## One\nIt happens.\n"
        for more, line, how in (
                ("Feels: happy, 3", 5, "such as `Feels: tense, 3`"), ("Feels: tense 3", 5, "then a comma"), ("Feels: tense, 9", 5, "from 1 to 5"),
                ("Feels: sad, 1\nFeels: glad, 2", 6, "twice"), ("Mood: tense, 3", 5, "`Feels:` that you mean"), ("Characters: Anton", 5, "`Who:` that you mean"),
                ("Question: Who is it?", 5, "`Asks:` that you mean"), ("Who:", 5, "nothing behind"), ("Who: Anton; Hanne", 5, "`Who: Anton, Hanne`"),
                ("Piece: 3", 5, "`Piece: T-0003`"), ("Picture: docs/drafts/place-2.svg", 5, "`Picture: place-2`"), ("Then: Nowhere", 3, "no moment is called so"),
                ("**Great moment**", 5, "`The great moment.`"), ("End", 5, "`The end.`"), ("- Stop at the halt", 5, "a way begins with >, + or ?"),
                ("<!-- later -->", 5, "plain sentences"), ("> Stop\n### Two\nx", 3, "only one way"), ("> Stop\n+ Go\n", 3, "in two manners"), (">\n> Go\n", 5, "what leads there"),
                (">> Stop\n", 5, "under a moment with ###"), ("### Two\n", 5, "a way has to stand above it"), ("#### Two\n", 5, "has 4 signs #"),
                ("> Stop\n> Go\nAnd then?", 7, "stands above the ways"), ("> Stop\n> Go\nWho: Anton", 7, "stands above the ways"), ("## one\n", 5, "two moments are called"), ("##", 5, "a name is missing"),
                ("The great moment.\n## Two\nThe great moment.", 6, "one great moment"), ("The end.\nThen: One", 3, "both end"),
                ("Who: Hanne\n## Two\nx\nWho: hanne", 6, "the same everywhere"), ("Who: Hanne\n## Two\nx\nWho: Hanne and Bruno", 6, "`Who: Hanne, Bruno`")):
            with self.subTest(more):
                found = story.read(begin + more + "\n")["wrong"]
                self.assertEqual([(row, how in said) for row, said in found], [(line, True)], found)

    def test_what_stands_below_a_moment_with_a_mistake_is_not_taken_for_another_ones(self):
        found = story.read(small(("One", "Who: Anton"), ("One", "Who: Hanne\nFeels: sad, 2\n> Left\n### A\nx\n> Right")))
        self.assertEqual(([row for row, _ in found["wrong"]], found["moments"][0]["who"]), ([7], ["Anton"]))

    def test_a_file_that_begins_in_another_way_says_so(self):
        self.assertEqual([row for row, _ in story.read("# The Wrong Note\n\n## One\nx\n")["wrong"]], [1])
        self.assertIn("there is no moment in it", story.read("The Wrong Note\n\nIt is about a band.\n")["wrong"][0][1])
        self.assertIn("under no moment", story.read("A tale\nWho: Anton\n## One\nx\n")["wrong"][0][1])

    def test_a_question_is_the_same_one_without_its_mark(self):
        found = story.read(small(("One", "Asks: Who is it?"), ("Two", "Answers: who is it")))
        self.assertEqual([one["to"] for one in found["threads"]], ["two"])


class Noticing(unittest.TestCase):
    def test_a_good_story_is_silent(self):
        self.assertEqual(says(TALE), [])

    def test_what_is_worth_a_look_is_said_with_the_names(self):
        for text, said in (
                (TALE.replace("Answers: Why does he want nobody to notice?\n", ""), "This question is never answered: Why does he want nobody to notice?"),
                (TALE.replace("Asks: Why does he want nobody to notice?\n", ""), '"He takes off his cap" answers a question that nobody has asked before: Why does he want nobody to notice?'),
                (TALE.replace("Feels: solemn, 5", "Feels: solemn, 4"), 'The great moment, "He takes off his cap", is no stronger than what comes before it: "The quarrel breaks out".'),
                (TALE.replace("The great moment.\n", ""), "No moment is the great one yet, the one that all the others lead to."),
                (TALE.replace("Two of them have jumped up.\n", "Two of them have jumped up.\nWho: The miller\n"), "The miller is seen once and never again."),
                (TALE.replace("All fall silent.\n", ""), 'Nothing says yet what happens in "He lets go of the whistle".'),
                (TALE.replace("All fall silent.\n", "The end.\nAll fall silent.\n"), "One can play to the end without hearing the answer to this: Why does he want nobody to notice?"),
                (small(("One", "> Left\n> Right"), ("Two", "")), 'Whatever one does at "One", it goes on the same way.'),
                (small(("One", "Then: Three"), ("Two", ""), ("Three", "")), 'One cannot get to "Two".'),
                (small(("One", "Answers: Who is it?"), ("Two", "Asks: Who is it?")), 'The answer comes before the question, in "One": Who is it?'),
                (small(("One", "> Left\n### A\nx\nAsks: Who is it?\n> Right\n### B\nx\nAnswers: Who is it?"), ("Two", "")), 'Who comes by "A" never hears the answer to this: Who is it?'),
                (small(*(("M%d" % n, "Feels: quiet, 2") for n in range(4))), 'From "M0" to "M3" nothing gets stronger.')):
            with self.subTest(said):
                self.assertEqual([one for one in says(text) if one == said], [said], says(text))

    def test_an_answer_on_one_of_the_ways_that_one_goes_all_is_heard(self):
        self.assertEqual(says(small(("One", "+ Left\n### A\nx\nAsks: Who is it?\n+ Right\n### B\nx\nAnswers: Who is it?"), ("Two", ""))), [])

    def test_a_long_wait_between_two_moments_is_named(self):
        found = story.read(TALE)
        for one, minute in zip(found["moments"], (0.1, 4.2)):
            one["minute"] = minute
        self.assertEqual(story.notices(found)[0]["says"], 'Four minutes pass between "The last ride" and "Five get on", and nothing new happens.')

    def test_a_story_that_goes_in_a_circle_comes_to_an_end(self):
        self.assertEqual(says(small(("One", "Asks: Who?"), ("Two", "> Back\n### Again\nx\nThen: One\n> On\n### On\nx\nAnswers: Who?"))), [])

    def test_a_long_story_with_many_choices_is_read_at_once(self):
        """The page asks for it every few seconds."""
        began = time.monotonic()
        found = says(small(("Begin", "Asks: Who?"), *(("M%d" % n, "> Left\n### A%d\nx\n> Right\n### B%d\nx" % (n, n)) for n in range(60)), ("Late", "Answers: Who?")))
        self.assertNotIn("One can play to the end without hearing the answer to this: Who?", found)
        self.assertLess(time.monotonic() - began, 2)

    def test_it_says_seven_things_at_most(self):
        self.assertEqual(len(says(small(*(("M%d" % n, "Asks: Why %d?" % n) for n in range(20))))), 7)


class Changing(unittest.TestCase):
    def refused(self, what, text=TALE):
        with self.assertRaises(story.Refused) as caught:
            story.changed(text, what)
        return str(caught.exception)

    def test_only_the_words_of_this_moment_change(self):
        text = story.changed(TALE, {"do": "say", "moment": "the-last-ride", "text": "Anton gives her\nthe brake.", "feels": "sad", "strong": 2})
        self.assertEqual(lines(text), (["Anton gives her the brake.", "Feels: sad, 2"], ["Anton gives the lad the brake.", "Feels: quiet, 1"]))

    def test_a_new_name_is_followed_by_all_that_lead_to_it(self):
        text = TALE.replace("All fall silent.\n", "All fall silent.\nThen: Thursdays\n")
        new = story.changed(text, {"do": "say", "moment": "thursdays", "name": "Every Thursday"})
        self.assertIn("All fall silent.\nThen: Every Thursday\n", new)
        self.assertEqual(new.replace("Every Thursday", "Thursdays"), text)

    def test_what_is_added_and_taken_out_again_leaves_the_file_sign_by_sign(self):
        for text in (TALE, TALE.replace("\n", "\r\n"), TALE.rstrip("\n"), "\ufeff" + TALE, TALE.replace("Anton gives", "  Anton   gives")):
            for one in story.read(text)["moments"]:
                for what in ({"do": "after"}, {"do": "way", "says": "Jump off"}):
                    if what["do"] == "way" and (one["end"] or one["id"] in ("five-get-on", "the-quarrel-breaks-out")):
                        continue  # nothing leads on from an end, and where the line parts already, the new way stays when it is empty
                    with self.subTest(what, moment=one["id"]):
                        new = story.changed(text, dict(what, moment=one["id"], name="A new one", text="It happens."))
                        self.assertIn("a-new-one", [it["id"] for it in story.read(new)["moments"]])
                        self.assertEqual(story.changed(new, {"do": "out", "moment": "a-new-one"}), text)

    def test_earlier_and_later_undo_each_other_and_the_end_stays_the_end(self):
        for one in story.read(TALE)["moments"]:
            for there, back in (("earlier", "later"), ("later", "earlier")):
                with contextlib.suppress(story.Refused):
                    self.assertEqual(story.changed(story.changed(TALE, {"do": there, "moment": one["id"]}), {"do": back, "moment": one["id"]}), TALE)
        found = story.read(story.changed(TALE, {"do": "earlier", "moment": "thursdays"}))
        self.assertEqual([one["name"] for one in found["moments"] if one["end"]], ["He takes off his cap"])
        self.assertEqual(self.refused({"do": "earlier", "moment": "the-last-ride"}), "No moment comes before this one on its way.")

    def test_a_line_that_did_not_part_keeps_its_way_beside_the_new_one(self):
        new = story.changed(TALE, {"do": "way", "moment": "the-last-ride", "says": "Take the brake back", "name": "Anton laughs", "text": "He knew it."})
        self.assertEqual(lines(new), (["> Simply go on", "> Take the brake back", "### Anton laughs", "He knew it."], []))
        new = story.changed(TALE, {"do": "way", "moment": "five-get-on", "says": "Look out", "name": "Snow"})
        self.assertEqual(lines(new), (["+ Look out", "### Snow"], []))  # there one goes all of them

    def test_a_moment_goes_with_its_ways_and_the_line_closes(self):
        found = story.read(story.changed(TALE, {"do": "out", "moment": "the-quarrel-breaks-out"}))
        self.assertEqual([one["name"] for one in found["moments"]], ["The last ride", "Five get on", "Two begin to talk", "One parcel hums", "He takes off his cap", "Thursdays"])
        self.assertIn({"from": "one-parcel-hums", "to": "he-takes-off-his-cap", "kind": "next", "says": ""}, found["lines"])

    def test_a_way_whose_only_moment_is_taken_out_goes_straight_on(self):
        text = story.changed(TALE, {"do": "out", "moment": "the-forester-heard-it"})
        self.assertIn({"from": "the-quarrel-breaks-out", "to": "he-takes-off-his-cap", "kind": "one", "says": "Stop at the halt"}, story.read(text)["lines"])
        text = story.changed(text, {"do": "out", "moment": "he-lets-go-of-the-whistle"})
        self.assertNotIn("\n> ", text)  # nothing is left to choose
        self.assertNotIn("\n? ", story.changed(TALE, {"do": "out", "moment": "the-old-poster"}))

    def test_what_led_to_a_moment_that_is_gone_leads_to_what_came_behind_it(self):
        text = TALE.replace("All fall silent.\n", "All fall silent.\nThen: He takes off his cap\n")
        self.assertIn("All fall silent.\nThen: Thursdays\n", story.changed(text, {"do": "out", "moment": "he-takes-off-his-cap"}))

    def test_the_story_still_ends_when_its_last_moment_is_taken_out_or_gets_one_behind_it(self):
        self.assertEqual([one["name"] for one in story.read(story.changed(TALE, {"do": "out", "moment": "thursdays"}))["moments"] if one["end"]], ["He takes off his cap"])
        found = story.read(story.changed(TALE, {"do": "after", "moment": "thursdays", "name": "The picture"}))
        self.assertEqual(([one["name"] for one in found["moments"] if one["end"]], found["lines"][-1]["to"]), (["The picture"], "the-picture"))

    def test_the_question_of_a_moment_that_is_taken_out_is_noticed_and_forbids_nothing(self):
        self.assertIn('"He takes off his cap" answers a question that nobody has asked before: Why does he want nobody to notice?', says(story.changed(TALE, {"do": "out", "moment": "the-last-ride"})))

    def test_what_cannot_be_is_refused_with_a_sentence_for_the_person(self):
        for what, said in (({"do": "after", "moment": "thursdays", "name": "five get on!"}, 'There is already a moment called "Five get on"'), ({"do": "say", "moment": "thursdays", "name": " "}, "A moment needs a name."),
                           ({"do": "say", "moment": "gone", "text": "x"}, "not in the story any more"), ({"do": "burn", "moment": "thursdays"}, "does not know this change"), ({"do": "say", "moment": ["x"]}, "not in the story"),
                           ({"do": "way", "moment": "five-get-on", "name": "Snow"}, "Say what one does"), ({"do": "way", "moment": "thursdays", "says": "Go", "name": "X"}, "The story ends there"),
                           ({"do": "say", "moment": "thursdays", "feels": "odd"}, "How it feels is one of"), ({"do": "say", "moment": "thursdays", "strong": 7}, "from 1 to 5"),
                           ({"do": "say", "moment": "thursdays", "text": "Who: is he?"}, 'Begin what happens with a word of its own: "Who:"'), ({"do": "say", "moment": "thursdays", "text": "# Snow"}, 'word of its own'),
                           ({"do": "say", "moment": "thursdays", "text": "x" * 3000}, "Make it shorter"), ({"do": "say", "moment": "thursdays", "text": "\ud83d"}, "cannot be written down")):
            with self.subTest(what):
                self.assertIn(said, self.refused(what))
        self.assertIn("Nothing would be left", self.refused({"do": "out", "moment": "one"}, small(("One", ""))))
        self.assertIn("has to be mended first", self.refused({"do": "out", "moment": "one"}, small(("One", "Feels: odd"), ("Two", ""))))


class Comparing(unittest.TestCase):
    def test_what_is_new_changed_moved_and_gone(self):
        def marks(*whats):
            text = TALE
            for what in whats:
                text = story.changed(text, what)
            return story.differs(story.read(TALE), story.read(text))
        self.assertEqual(marks(), {})
        self.assertEqual(marks({"do": "after", "moment": "the-last-ride", "name": "Snow"}), {"snow": "new"})
        self.assertEqual(marks({"do": "say", "moment": "thursdays", "name": "Every Thursday"}), {"every-thursday": "changed"})
        self.assertEqual(marks({"do": "out", "moment": "the-old-poster"}), {"the-old-poster": "gone", "the-quarrel-breaks-out": "changed"})
        self.assertEqual(list(marks({"do": "later", "moment": "the-last-ride"}).values()), ["moved"])

    def test_what_the_studio_fills_in_is_no_change_of_the_story(self):
        self.assertEqual(story.differs(story.read(TALE), story.read(TALE.replace("All fall silent.\n", "All fall silent.\nPiece: T-0003\nReached: stage = 3\n"))), {})

    def test_who_asks_about_a_way_and_who_takes_it_know_it_by_the_same_name(self):
        for name in ("story-1a", "story-12b", "story-120c", "story-1234a", "story-0a", "story-1", "story-1ab", "story-a", "place-1a"):
            self.assertEqual(bool(story.DRAFT.fullmatch(name)), bool(question.WAY.fullmatch("docs/drafts/%s.txt" % name)), name)


class InAStudio(Base):
    def setUp(self):
        super().setUp()
        (self.root / "studio.json").write_text(json.dumps({"projects": [{"slug": "demo", "path": str(self.game)}]}), encoding="utf-8")
        self.file = self.game / "docs" / "story.txt"
        self.file.write_bytes(TALE.encode("utf-8"))
        (self.game / "docs" / "drafts").mkdir()
        self.draft = self.game / "docs" / "drafts" / "story-1a.txt"
        self.draft.write_bytes(story.changed(TALE, {"do": "out", "moment": "the-old-poster"}).encode("utf-8"))

    def run_tool(self, *args, **env):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = story.main([args[0], str(self.game), *args[1:]])
        return code, out.getvalue(), err.getvalue()

    def types(self):
        return [one["type"] for one in self.log()]

    def test_a_change_of_the_persons_stands_in_the_file_and_in_the_log_as_theirs(self):
        sign = story.of(self.game)["sign"]
        story.change(self.game, {"do": "say", "moment": "thursdays", "text": "He sleeps.", "project": "x"}, sign)
        self.assertIn("The end.\nHe sleeps.\n", self.file.read_text(encoding="utf-8"))
        last = self.log()[-1]
        self.assertEqual((last["type"], last["actor"], last["project"], last["data"]["moment"]), ("story.changed", "human", "demo", "Thursdays"))
        self.assertEqual((last["data"]["before"], last["data"]["after"]), ("Thursdays. On Thursdays he whistles in the right place. (glad, 3)", "Thursdays. He sleeps. (glad, 3)"))
        self.assertEqual(last["data"]["what"], {"do": "say", "moment": "thursdays", "text": "He sleeps."})
        with self.assertRaisesRegex(story.Refused, "has changed since you saw it"):
            story.change(self.game, {"do": "out", "moment": "thursdays"}, sign)

    def test_to_keep_what_is_there_is_no_change(self):
        self.assertIsNone(story.change(self.game, {"do": "say", "moment": "thursdays", "name": "Thursdays", "feels": "glad", "strong": "3"}))
        self.assertEqual((self.types(), self.file.read_bytes()), ([], TALE.encode("utf-8")))

    def test_each_kind_of_change_says_before_and_after(self):
        for what, before, after in (({"do": "after", "moment": "thursdays", "name": "Snow", "text": "It falls."}, "", "Snow. It falls."),
                                    ({"do": "way", "moment": "the-last-ride", "says": "Wait", "name": "Dawn"}, "", "Dawn."), ({"do": "way", "moment": "the-last-ride", "says": "Sleep"}, "", "Sleep"),
                                    ({"do": "out", "moment": "snow"}, "Snow. It falls.", ""), ({"do": "later", "moment": "the-last-ride"}, "the first on its way", 'after "Five get on"')):
            said = story.change(self.game, what)
            self.assertEqual((said["before"], said["after"]), (before, after))

    def test_no_agent_changes_the_story_or_takes_a_way(self):
        for role in ("designer", "tech-lead", "builder", "qa", "system"):
            with mock.patch.dict(os.environ, STUDIO_ROLE=role):
                for do in (lambda: story.change(self.game, {"do": "out", "moment": "thursdays"}), lambda: story.take(self.game, "story-1a")):
                    with self.assertRaises(story.NotThePerson):
                        do()
        self.assertEqual((self.file.read_bytes(), set(self.types())), (TALE.encode("utf-8"), {"control.blocked"}))

    def test_a_studio_that_works_by_itself_needs_the_persons_answer(self):
        with a_run():
            with self.assertRaises(story.NotThePerson):
                story.change(self.game, {"do": "out", "moment": "the-old-poster"})
            with self.assertRaises(story.NotThePerson):
                story.change(self.game, {"do": "out", "moment": "the-old-poster"}, answer=answered("demo", "demo first-minute"))
            story.change(self.game, {"do": "out", "moment": "the-old-poster"}, answer=answered("demo", "demo story"))
        self.assertNotIn("The old poster", self.file.read_text(encoding="utf-8"))

    def test_an_answer_about_something_else_takes_no_way(self):
        """Also when they wrote something into the form: only the click on this way is their yes to it."""
        with a_run():
            with self.assertRaises(story.NotThePerson):
                story.take(self.game, "story-1a", answer=answered("demo", "demo story-1a"))
        self.assertEqual(self.file.read_bytes(), TALE.encode("utf-8"))

    def test_a_way_that_is_taken_keeps_what_the_studio_has_filled_in_since(self):
        (self.game / "tickets" / "T-0003.md").write_text("---\nid: T-0003\nstage: done\n---\n", encoding="utf-8")
        story.add(self.game, "Thursdays", piece="T-0003", reached="stage = 3")
        said = on_the_page(lambda: story.take(self.game, "story-1a"))
        text = self.file.read_text(encoding="utf-8")
        self.assertEqual((said["differs"], "Piece: T-0003" in text, "Reached: stage = 3" in text), ({"the-old-poster": "gone", "the-quarrel-breaks-out": "changed"}, True, True))
        self.assertEqual(self.types(), ["story.drawn", "story.taken"])
        self.assertIsNone(story.take(self.game, "story-1a"))

    def test_a_way_that_cannot_be_read_is_not_taken(self):
        self.draft.write_text(TALE.replace("glad, 3", "glad three"), encoding="utf-8")
        for name in ("story-1a", "story-9z", "../story", "a"):
            with self.assertRaises(story.Refused):
                story.take(self.game, name)
        self.assertEqual(self.file.read_bytes(), TALE.encode("utf-8"))

    def test_what_could_not_be_written_down_did_not_happen(self):
        with mock.patch("story.fc.not_written", return_value="the disk is full"), self.assertRaises(story.Refused):
            story.change(self.game, {"do": "out", "moment": "thursdays"})
        self.assertEqual(self.file.read_bytes(), TALE.encode("utf-8"))

    def test_the_studio_fills_in_only_what_there_is(self):
        (self.game / "Assets" / "Talk.txt").write_text("## The last day\nAnton: Go.\n", encoding="utf-8")
        for args, said in ((("add", "Nobody", "--reached", "x = 1"), "There is no moment"), (("add", "Thursdays", "--piece", "T-0009"), "There is no ticket"),
                           (("add", "Thursdays", "--talk", "Nothing"), "It has: The last day."), (("add", "Thursdays", "--picture", "place-7"), "no drawing"), (("add", "Thursdays"), "Say what")):
            code, _, err = self.run_tool(*args)
            self.assertEqual((code, said in err), (1, True), err)
        self.assertEqual(self.run_tool("add", "the last ride", "--talk", "The last day", "--reached", "stage = 1", STUDIO_ROLE="qa")[0], 0)
        self.assertEqual(story.seen(self.game)["moments"][0]["said"], [{"name": "The last day", "lines": [{"who": "Anton", "how": "", "says": "Go."}]}])
        self.assertEqual((self.log()[-1]["type"], self.log()[-1]["actor"]), ("story.drawn", "qa"))

    def test_check_names_what_is_wrong_and_show_tells_the_story(self):
        code, out, _ = self.run_tool("show", "story-1a")
        self.assertEqual((code, "CHANGED The quarrel breaks out" in out, "Gone: The old poster" in out), (0, True, True), out)
        self.assertEqual(self.run_tool("check")[0], 0)
        self.file.write_text(TALE.replace("glad, 3", "glad three"), encoding="utf-8")
        code, out, _ = self.run_tool("check")
        self.assertEqual(code, 1)
        self.assertRegex(out, r"^docs/story\.txt line \d+: how it feels is one of")
        self.file.write_bytes(TALE.encode("utf-16"))
        self.assertIn("not saved as UTF-8", self.run_tool("check")[1])

    def test_the_page_gets_a_draft_with_its_marks_and_no_other_file(self):
        import server
        say = lambda query: server.Handler._read(mock.Mock(_story=lambda *a: server.Handler._story(None, *a)), server.urlsplit("/api/story?" + query))  # noqa: E731
        code, raw = say("project=demo&draft=story-1a")
        found = json.loads(raw)
        self.assertEqual((code, {one["id"]: one["mark"] for one in found["moments"] if one["mark"]}), (200, {"the-quarrel-breaks-out": "changed", "the-old-poster": "gone"}))
        spots = [(one["x"], one["y"]) for one in found["moments"]]
        self.assertEqual((len(spots), found["size"]["across"] > max(x for x, _ in spots), found["sign"]), (len(set(spots)), True, story.sign_of(self.draft.read_text(encoding="utf-8"))))
        for query in ("project=demo", "project=demo&draft=../story", "project=other&draft=story-1a", "project=demo&draft=story-1b"):
            self.assertEqual(say(query)[0], 404, query)

    def test_the_tech_lead_writes_the_story_until_it_is_the_persons(self):
        def may(role, **env):
            return self.hook("protect_tests.py", {"tool_name": "Edit", "tool_input": {"file_path": str(self.file)}, "cwd": str(self.root)}, STUDIO_ROLE=role, **env).returncode == 0
        self.assertEqual([may(role) for role in ("tech-lead", "designer", "builder", "qa", "producer", "reviewer")], [True] + [False] * 5)
        story.change(self.game, {"do": "out", "moment": "thursdays"})
        self.assertFalse(may("tech-lead"))
        self.file.write_text("A tale\n<<<<<<< HEAD\n", encoding="utf-8")
        self.assertTrue(may("tech-lead"))  # what cannot be read has to be mended by somebody
        self.assertTrue(may(""))  # the conversation, with the person there

    def test_a_command_in_a_shell_writes_it_no_more_than_an_edit_does(self):
        def may(role):
            return [self.hook("shell_guard.py", {"tool_name": "Bash", "tool_input": {"command": command % {"story": self.file.as_posix(), "draft": self.draft.as_posix()}}, "cwd": str(self.root)},
                              STUDIO_ROLE=role).returncode == 0 for command in ("echo x > '%(story)s'", "cp '%(draft)s' '%(story)s'", "rm '%(story)s'", "cat '%(story)s'")]
        self.assertEqual((may("tech-lead"), may("designer")), ([True] * 4, [False] * 3 + [True]))
        story.change(self.game, {"do": "out", "moment": "the-old-poster"})
        self.assertEqual(may("tech-lead"), [False] * 3 + [True])

    def test_after_the_yes_to_the_plan_only_the_tool_writes_it(self):
        self.assertIsNone(story.may_write(self.game))
        with mock.patch("whats_next.has_yes", return_value=True):
            self.assertIn("yes to the plan", story.may_write(self.game))
            self.file.unlink()
            self.assertIsNone(story.may_write(self.game))  # a game that began before there was such a file

    def test_the_checks_of_a_game_name_a_story_that_cannot_be_read(self):
        self.assertEqual(story.faults(self.game), [])
        self.file.write_text(TALE.replace("glad, 3", "glad three"), encoding="utf-8")
        import checks
        runner = mock.Mock(game=self.game, dotnet=None)
        (self.game / "Assets" / "Sim" / "A.cs").write_text("namespace A { }\n", encoding="utf-8")
        status, detail = checks.check_c7(runner)
        self.assertEqual((status, "docs/story.txt, which the tech-lead mends: line" in detail), ("fail", True), detail)


if __name__ == "__main__":
    unittest.main()
