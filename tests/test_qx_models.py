"""The room for models, seen by somebody who has just asked for it (C16, C19): what a second look at it found, each with the promise that holds now.
No Godot: the pictures here are pretended ones.
"""
import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from test_p_page_run import PageCase  # noqa: E402
import models  # noqa: E402
import question  # noqa: E402
import test_qr_rounds  # noqa: E402

TURN = {"steps": 24, "across": 6, "wide": 480, "high": 480}


class TestTheShelf(PageCase):
    """With 37 models the shelf pushed everything below it away, on a phone for five screens."""
    def room(self, kinds, **states):
        view = self.studio()
        self.all = [{"id": "m%d" % i, "name": "M%d" % i, "kind": kind, "count": 1, "print": "p", "versions": [], "taken": "", "state": states.get("m%d" % i, "")} for i, kind in enumerate(kinds)]
        view["games"][0]["models"] = {"made": "2027-01-01T10:00:00Z", "making": False, "models": self.all}
        return view

    def shelf(self, view, before="", wide=770):
        code = ("globalThis.document = new Proxy({}, { get: (_, k) => k === 'getElementById' ? () => ({ parentElement: { clientWidth: %d } }) : any }); Object.assign(partsOf('demo'), { sign: 'x', asking: true, models: %s }); faceOf = () => el('span', 'face'); benchOf = () => Object.assign(el('li', 'in-hand'), { say() {} }); %s"
                "const d = drawn('models'), all = %s; return [all.filter((m) => find(d, 'model/' + m.id)).map((m) => m.id), said(d), !!find(d, 'all/models/demo')];"
                % (wide, json.dumps([dict(m, turn=TURN, poses=None, sound=None, versions=[]) for m in self.all]), before, json.dumps(self.all)))
        return self.ask([view], code)[0]

    KINDS = ["people"] * 3 + ["things"] * 30 + ["animals"] * 3 + ["sounds"]

    def test_two_rows_are_shown_people_and_animals_first_and_a_button_for_the_rest(self):
        ids, words, button = self.shelf(self.room(self.KINDS))
        self.assertEqual((len(ids), set(ids) >= {"m0", "m1", "m2", "m33", "m34", "m35"}, button), (12, True, True))
        self.assertIn("Show all 37", words)
        self.assertIn("More things and sounds", words)
        self.assertEqual(len(self.shelf(self.room(self.KINDS), wide=362)[0]), 6, "on a phone three stand beside each other")

    def test_once_it_was_opened_it_stays_open_and_has_its_headings(self):
        ids, words, _ = self.shelf(self.room(self.KINDS), "opened.add('models/demo');")
        self.assertIn("m36", ids)
        self.assertIn("Show fewer", words)
        self.assertIn("Show all 30 things", words, "a game with two hundred things is still folded then")

    def test_what_waits_for_a_choice_or_is_in_ones_hand_is_never_folded_away(self):
        ids, _, _ = self.shelf(self.room(self.KINDS, m30="choose"), "inHand = { slug: 'demo', id: 'm36' };")
        self.assertEqual(len(ids), 14)
        self.assertLessEqual({"m30", "m36"}, set(ids))

    def test_a_small_game_needs_no_button(self):
        ids, words, button = self.shelf(self.room(["people", "animals", "sounds"]))
        self.assertEqual((len(ids), button), (3, False))
        self.assertIn("Animals", words)


class TestAPictureThatIsNotThere(PageCase):
    FIGURE = ("const plain = el; el = (...a) => Object.assign(plain(...a), { style: {} }); let asked = 0; sheetOf = async () => { asked++; return null; }; Object.assign(partsOf('demo'), { models: [] });"
              "const turn = turner(24), spots = [], m = { id: 'hanne', poses: null, turn: %s }, node = figure('demo', m, '', turn, 'Hanne', (...at) => spots.push(at)); await null; await null; await null; const hold = node.kids[0];"
              % json.dumps(TURN))

    def test_it_says_so_is_asked_for_once_and_takes_no_pins(self):
        """A broken sheet was a black square that one could pin, and a missing one was asked for anew with each side that it turned to."""
        code = self.FIGURE + ("for (let n = 0; n < 24; n++) { turn.to(n); await null; } hold.on.keydown({ key: 'Enter', preventDefault() {} });"
                              "const none = hold.kids.find((k) => k.tag === 'p'); return [asked, said([none]), none.hidden, spots.length];")
        self.assertEqual(self.ask([self.studio()], code)[0], [1, "Its picture cannot be shown. Try again", False, 0])

    def test_half_a_file_is_a_picture_that_is_not_there(self):
        draw = self.page.split("\nfunction figure(")[1].split("\n}\n")[0]
        self.assertIn("if (!ground[3]) { lost.add(what); return draw(); }", draw)

    def test_a_pin_at_the_very_edge_is_seen_whole(self):
        self.assertIn('"clamp(16px, " + at * 100 + "%, calc(100% - 16px))"', self.page)

    def test_when_the_open_one_has_gone_from_the_game_the_page_says_so(self):
        view = self.studio()
        view["games"][0]["models"] = {"made": "2027-01-01T10:00:00Z", "making": False, "models": []}
        code = "Object.assign(partsOf('demo'), { sign: 'x', asking: true, models: [] }); inHand = { slug: 'demo', id: 'hanne' }; bench = { named: 'Hanne' }; drawn('models'); return inHand;"
        self.assertIsNone(self.ask([view], code)[0])
        pick = self.page.split('section("models", () => {')[1].split("\n}, (d) => {")[0]
        self.assertIn('bench.named + " is not in your game any more.', pick)


class TestWhatTheyAreCalled(unittest.TestCase):
    def test_a_thing_is_called_what_one_sees_and_not_who_sits_there(self):
        """The well stood on the shelf as "Cat on the well", and there was no cat."""
        for code, name in (("Cat on the well", "Well"), ("Fox by the stump", "Stump"), ("Close lamp", "Lamp"), ("Nets", "Nets"), ("Lamp room", "Lamp room"), ("Snow in front", "Snow in front"), ("Rebuild site", "Rebuild site")):
            self.assertEqual(models.called(code, "things"), name)
        self.assertEqual([models.called("Cat on the well", kind) for kind in ("animals", "drawings")], ["Cat on the well"] * 2)

    def test_one_of_many_is_named_as_one(self):
        for many, one in (("Houses", "House"), ("Bushes", "Bush"), ("Berries", "Berry"), ("Boxes", "Box"), ("Grass", "Grass"), ("Cactus", "Cactus"), ("Vines", "Vine"), ("Tree", "Tree"), ("Leaves", "Leaves")):
            self.assertEqual((models.called(many, "things", 5), models.called(many, "things")), (one, many))

    def test_drawings_of_one_name_are_told_apart_by_what_their_files_say(self):
        """A game had "Bell" twice, "Far" twice and "Forest" three times."""
        def names(*files):
            return models._told_apart([{"id": name.lower() + ("-%d" % n if n else ""), "name": name, "kind": "drawings", "count": 1, "from": "Assets/Art/%s.svg" % file} for n, (name, file) in enumerate(files)])
        self.assertEqual(names(("Bell", "bell"), ("Bell", "bell-gold-r"), ("Bell", "bell-gold-l"), ("Far", "far-mill"), ("Far", "far-lake")), ["Bell", "Bell, gold", "Bell, gold 2", "Far mill", "Far lake"])

    def test_things_of_one_name_have_numbers_without_a_gap(self):
        said = [{"id": "fox-by-the-stump", "name": "Fox by the stump", "kind": "things", "count": 1, "from": ""}, {"id": "stump-2", "name": "Stump 2", "kind": "things", "count": 1, "from": ""},
                {"id": "sound-softly-1", "name": "Softly 1", "kind": "sounds", "count": 1, "from": ""}]
        self.assertEqual(models._told_apart(said), ["Stump", "Stump 2", "Softly 1"])


class TestWhatTheCardSays(test_qr_rounds.Rounds):
    def test_to_leave_it_as_it_is_says_once_and_plainly_what_becomes_of_the_new_ones(self):
        """Below it stood: With "Leave Hanne as it is now" the studio gives up "New versions of Hanne"."""
        self.two()
        qid = self.asked()
        field = question.everything()[qid]["fields"][0]
        self.assertNotIn("gives up", json.dumps(field))
        self.assertIn("The new versions are kept, and you can take one later.", field["choices"][-1]["outcome"])

    def test_what_is_in_the_game_is_offered_to_nobody_and_an_older_one_is_not_called_new(self):
        """After 1b had landed the card showed it beside the game, which looked the same, and said that nothing of it was in there yet."""
        self.two()
        self.click(self.asked(), "v1b")
        self.move("T-0003", "qa")
        self.yes("verify", "T-0003", role="qa")
        self.yes("land", "T-0003")
        self.refuses("ask", self.game, "hanne", "1b", says="hanne/1b is in the game already")
        qid = self.asked()
        asked = question.everything()[qid]
        self.assertEqual([c["model"] for c in asked["fields"][0]["choices"]], ["hanne/1a", ""])
        self.assertIn("Here is a version, made from what you said.", asked["text"])
        self.assertEqual(asked["fields"][0]["choices"][0]["label"], "The other one")

    def test_once_it_has_landed_the_room_shows_it_as_the_one_in_the_game(self):
        """The room showed the old Hanne as "In the game" until somebody let all pictures be made anew."""
        self.two()
        top = self.game / ".studio/models"
        (top / "models.json").write_text(json.dumps({"made": "x", "of": "x", "why": "", "models": ["damaged", {"id": "hanne", "name": "Hanne", "kind": "people", "count": 1, "turn": {"steps": 1}, "print": "p"}]}), encoding="utf-8")
        (top / "hanne/turn.webp").write_bytes(b"old")
        self.click(self.asked(), "v1b")
        self.assertEqual((top / "hanne/turn.webp").read_bytes(), b"old")
        self.move("T-0003", "qa")
        self.yes("verify", "T-0003", role="qa")
        self.yes("land", "T-0003")
        self.assertEqual((top / "hanne/turn.webp").read_bytes(), (top / "hanne/1b/turn.webp").read_bytes())
        _, one = json.loads((top / "models.json").read_text(encoding="utf-8"))["models"]
        self.assertEqual((one["turn"], one["print"]), ({"steps": 24}, "T-0003-1b"), "the page asks for a picture anew when its print is another one")


if __name__ == "__main__":
    unittest.main()
