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


if __name__ == "__main__":
    unittest.main()
