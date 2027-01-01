"""What was left to mend in the room for models and in the pins (C16, C19), each with the promise that holds now. No Godot: its pictures are pretended ones."""
import json
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "dashboard"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import on_the_page  # noqa: E402
from test_m_dashboard import RouteBase  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
import test_qr_room  # noqa: E402
import test_qr_rounds  # noqa: E402
import test_qr_shelf  # noqa: E402
import test_qx_models  # noqa: E402
import test_qx_pins  # noqa: E402
import factory_common as fc  # noqa: E402
import godot_run  # noqa: E402
import models  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import studio_view  # noqa: E402
import ticket  # noqa: E402
import versions  # noqa: E402
import wish  # noqa: E402
import worktree as wt  # noqa: E402


def one(mid, name, kind="things", place="Assets/Game/View.cs:1", **more):
    return dict({"id": mid, "name": name, "kind": kind, "count": 1, "from": place}, **more)


class TestWhatItIsCalled(test_qr_room.Case):
    def named(self, *some, code=""):
        (self.game / "Assets/Game/View.cs").write_text(code, encoding="utf-8")
        return models._told_apart(list(some), self.game)

    def test_five_houses_of_one_line_are_all_called_house(self):
        some = [one("houses", "Houses", kinds=5), *(one("houses-%d" % n, "Houses %d" % n, like="houses") for n in range(2, 6))]
        self.assertEqual(self.named(*some), ["House", "House 2", "House 3", "House 4", "House 5"])

    def test_two_cats_are_told_apart_by_their_colour(self):
        cats = [one("cat", "Cat", "animals", tint="3b3a40"), one("cat-2", "Cat 2", "animals", tint="f4efe6"), one("dog", "Dog", "animals", tint="8a5a34")]
        self.assertEqual(self.named(*cats), ["Black cat", "White cat", "Dog"])
        cats[0]["tint"] = "f6f3ee"
        self.assertEqual(self.named(*cats), ["Cat", "Cat 2", "Dog"], "two white ones have their numbers")
        self.assertEqual([models.colour(code) for code in ("d23b2f", "e08a3a", "8a5a34", "6f9a55", "36567a", "808285")], ["red", "orange", "brown", "green", "blue", "grey"])

    def test_a_drawing_whose_name_says_only_where_it_is_has_what_its_file_says(self):
        self.assertEqual(self.named(one("far", "Far", "drawings", "Assets/Art/far-mill.svg"), one("fox", "Fox", "drawings", "Assets/Art/fox-body.svg")), ["Far mill", "Fox"])

    def test_the_lantern_on_a_post_of_the_kit_is_a_street_lamp(self):
        self.assertEqual(self.named(one("post", "Post"), code="_space.Post(_space.At(1, 2)); // his lantern\n"), ["Street lamp"])
        self.assertEqual(self.named(one("post", "Post"), code="Fence(_post);\n"), ["Post"], "what the game itself calls so stays so")


class TestTheList(test_qr_room.Case):
    def test_why_there_is_nothing_reaches_the_page(self):
        self.made()
        why = models.read(self.game)["why"]
        self.assertTrue(why)
        self.assertEqual(studio_view.models_of(self.game)["why"], why)

    def test_when_only_the_names_are_new_the_list_is_old_and_no_picture_is(self):
        hanne = {**test_qr_room.HANNE, "turn": test_qr_room.TURN, "print": "a"}
        self.made(hanne)
        of, kit = models.print_of(self.game), models._kit(self.game)
        newer = self.root / "models.py"
        newer.write_text("# other names", encoding="utf-8")
        with mock.patch.object(models, "_print_of", side_effect=lambda folder, names, was=models._print_of: was(folder, names) + ("newer" if "models.py" in names else "")):
            self.assertFalse(models.up_to_date(self.game), "Look again helps")
            self.assertNotEqual(models.print_of(self.game), of)
            self.assertEqual(models._kit(self.game), kit)
            self.made(hanne)
            self.assertEqual(self.had, {"hanne": "a"}, "and Godot is told that her picture is there")

    def test_it_says_that_there_are_more_than_it_shows(self):
        its = {"models": [dict(test_qr_room.HANNE)], "more": 7}
        self.assertIn("7 more things", "\n".join(models.told(its)))
        self.assertNotIn("more things", "\n".join(models.told(dict(its, more=0))))

    def test_a_copy_plays_the_long_recording_of_its_game_while_the_rules_are_the_same(self):
        """In a ticket's copy 32 things were found and in the game 35: git keeps no played round, so what came late was missing."""
        copy = self.root / "games/.worktrees/owl-T-0003/games/owl"
        shutil.copytree(self.game, copy)
        its = self.game / godot_run.ROUND
        its.parent.mkdir(parents=True, exist_ok=True)
        its.write_text('{"ticks": 9000}', encoding="utf-8")
        short = '{"ticks": 60}'
        with mock.patch.object(fc, "own_game", lambda folder: self.game if folder == copy else None), \
                mock.patch.object(godot_run, "_round", side_effect=lambda game, work, *a: ((work / "short.json").write_text(short, encoding="utf-8") and work / "short.json", 0, 0)):
            self.assertEqual(models._recording(copy, self.root, print), its)
            (copy / "Assets/Sim/World.cs").write_text("// other rules", encoding="utf-8")
            self.assertEqual(models._recording(copy, self.root, print), self.root / "short.json", "a recording of other rules tells of another game")


class TestTheyTakeOne(test_qr_rounds.Rounds):
    def shelf(self):
        folder = self.game / ".studio/models"
        (folder / "models.json").write_text(json.dumps({"made": "x", "of": "x", "why": "", "models": [test_qr_shelf.model("hanne")]}), encoding="utf-8")
        view = on_the_page(studio_view.build)
        return next(m for g in view["games"] for m in (g["models"] or studio_view._models(self.game, "pong", [], [], None, view["game"]["pong"]["tickets"]["list"]))["models"])

    def lands(self, tid):
        self.move(tid, "qa")
        self.yes("verify", tid, role="qa")
        self.yes("land", tid)

    def test_the_card_says_at_the_choice_itself_that_the_new_ones_are_kept(self):
        self.two()
        qid = self.asked()
        leave = question.everything()[qid]["fields"][0]["choices"][-1]
        self.assertEqual(leave["means"], "The new versions are kept")

    def test_the_one_in_the_game_is_known_also_when_another_was_taken_later(self):
        self.two()
        self.click(self.asked(), "v1b")
        self.assertEqual(self.shelf()["there"], "", "it is on its way")
        self.lands("T-0003")
        self.assertEqual(self.shelf()["there"], "1b")
        self.click(self.asked("1a"), "v1a")
        now = self.shelf()
        self.assertEqual((now["taken"], now["there"]), ("1a", "1b"))
        self.lands(self.now()["ticket"])
        self.assertEqual(self.shelf()["there"], "1a")
        self.refuses("ask", self.game, "hanne", "1a", says="in the game already")

    def test_one_that_does_not_fit_any_more_is_not_promised_as_it_was_seen(self):
        self.two()
        qid = self.asked()
        with mock.patch.object(versions, "_lay", lambda *a: False):
            self.click(qid, "v1a")
        its = question.everything()[qid]
        self.assertEqual((its["state"], its["outcome"]), ("closed", versions.ONCE_MORE))
        now = self.shelf()
        self.assertEqual((now["taken"], now["anew"]), ("1a", True))

    def test_one_that_fits_goes_in_as_they_saw_it(self):
        self.two()
        qid = self.asked()
        self.click(qid, "v1a")
        self.assertIn("like this", question.everything()[qid]["outcome"])
        self.assertFalse(self.shelf()["anew"])


class TestANameOfTheirOwn(test_qr_rounds.Rounds):
    def setUp(self):
        super().setUp()
        folder = self.game / ".studio/models"
        folder.mkdir(parents=True)
        (folder / "models.json").write_text(json.dumps({"made": "x", "models": [test_qr_shelf.model("hanne")]}), encoding="utf-8")

    def test_the_studio_uses_it_everywhere_until_they_take_it_back(self):
        old = versions.name_of(self.game, "hanne")
        on_the_page(lambda: versions.name_it(self.game, "hanne", " The  lighthouse keeper "))
        self.assertEqual((versions.name_of(self.game, "hanne"), studio_view.models_of(self.game)["models"][0]["name"]), ("The lighthouse keeper",) * 2)
        self.begun()
        self.assertIn("New versions of The lighthouse keeper", records.read_text(self.game / "tickets/T-0003.md"))
        on_the_page(lambda: versions.name_it(self.game, "hanne", ""))
        self.assertEqual(versions.name_of(self.game, "hanne"), old)

    def test_the_ticket_of_one_of_five_houses_says_which_one_and_that_the_others_stay(self):
        folder = self.game / ".studio/models"
        houses = [dict(test_qr_shelf.model("house" + ("-%d" % n if n > 1 else "")), like="house" if n > 1 else "", kinds=5 if n == 1 else 1) for n in range(1, 6)]
        (folder / "models.json").write_text(json.dumps({"made": "x", "models": [test_qr_shelf.model("hanne"), *houses]}), encoding="utf-8")
        (folder / "house-3").mkdir()
        (folder / "house-3/turn.webp").write_bytes(b"x")
        self.does("begin", self.game, "house-3", "--wish", self.says(about="model house-3"))
        text = records.read_text(self.game / "tickets/T-0003.md")
        self.assertIn("makes 5 different ones, and this is number 3 of them", text)
        self.assertIn(".studio/models/house-3/turn.webp` shows it. Only this one changes", text)
        self.does("begin", self.game, "hanne", "--wish", self.says())
        self.assertNotIn("different ones", records.read_text(self.game / "tickets/T-0004.md"))

    def test_no_agent_gives_a_name_and_none_is_given_to_what_is_not_there(self):
        for role in ("builder", "designer"):
            with mock.patch.dict(os.environ, {"STUDIO_ROLE": role}), self.assertRaises(wt.Blocked):
                versions.name_it(self.game, "hanne", "Mine")
        fc.emit("model.named", "x", project="pong", actor="system", data={"model": "hanne", "name": "Mine"})
        self.assertEqual(versions.named("pong"), {})
        with self.assertRaises(versions.Refused):
            on_the_page(lambda: versions.name_it(self.game, "nobody", "Mine"))


PINNING = """const plain = el; el = (...of) => Object.assign(plain(...of), { style: {}, setPointerCapture() {}, setSelectionRange() {}, blur() {}, focus() {} });
    const its = { name: "x-", key: () => "x", side: () => 0, to() {}, seen: () => "", spots: (pinned) => { laid = pinned(); for (const pin of laid) pin.parentNode = box; }, asks: "Click", lacks: "Nothing yet" };
    let laid = []; const box = { getBoundingClientRect: () => ({ width: 200, height: 100 }) }, pins = pinning(its); pins.open(); """


class TestThePins(PageCase):
    def does(self, code, **more):
        return self.ask([self.studio(**more)], PINNING + code)[0]

    def test_a_pin_goes_where_it_is_dragged_and_no_further_than_the_edge(self):
        code = """pins.set(.5, .5); const [pin] = laid, { pointerdown, pointermove, pointerup } = pin.on, now = () => { const { x, y } = pins.now().pins[0]; return [x, y]; }, at = (x, y) => ({ button: 0, pointerId: 1, clientX: x, clientY: y });
            pointerdown(at(100, 50)); pointermove(at(103, 50)); const still = now(); pointermove(at(60, 60)); const moved = now(); pointerup(at(60, 60));
            let stopped = false; pin.on.click({ stopImmediatePropagation() { stopped = true; } }); const kept = JSON.parse(drafts.x).pins[0];
            pointerdown(at(60, 60)); pointermove(at(-900, 900)); pointerup(at(-900, 900)); return [still, moved, [kept.x, kept.y], stopped, now()];"""
        still, moved, kept, stopped, last = self.does(code)
        self.assertEqual(still, [.5, .5], "a hand that shakes moves nothing")
        self.assertEqual([round(n, 6) for n in moved + kept], [.3, .6, .3, .6])
        self.assertTrue(stopped, "the end of a move is no click")
        self.assertEqual(last, [0, 1])

    def test_a_second_click_on_a_pin_goes_on_after_the_words_that_stand_there(self):
        code = """pins.set(.5, .5); const input = pins.list.kids[0].kids[1], says = (words) => { input.value = words; input.on.input(); }; globalThis.document = { querySelectorAll: () => [input], querySelector: () => input }; input.dataset.key = "x-pin-says/0";
            says("a bigger house"); laid[0].on.click({}); const open = input.value; input.on.blur(); const left = [input.value, pins.now().pins[0].says];
            laid[0].on.click({}); says(input.value + "and a red door"); input.on.blur(); return [open, left, JSON.parse(drafts.x).pins[0].says];"""
        self.assertEqual(self.does(code), ["a bigger house, ", ["a bigger house", "a bigger house"], "a bigger house, and a red door"])

    def test_the_number_of_a_pin_at_the_edge_is_whole_on_the_picture_that_is_sent(self):
        code = """const at = (x, y, ...more) => { const rounds = [], on = new Proxy({ canvas: { width: 1280, height: 720 } }, { get: (o, k) => k === "canvas" ? o[k] : k === "arc" ? (x, y, r) => rounds.push([x, y, r]) : () => {}, set: () => true });
                pinDrawn(on, x, y, 0, ...more); return rounds; };
            return [[0, 0], [1280, 720], [0, 720], [1280, 0], [640, 20]].map(([x, y]) => at(x, y)).concat([at(300, 34, 300, 700, 34)]);"""
        *whole, strip = self.does(code)
        for rounds in whole:
            x, y, r = max(rounds, key=lambda one: one[2])
            self.assertTrue(r <= x <= 1280 - r and r <= y <= 720 - r, rounds)
        x, y, r = max(strip, key=lambda one: one[2])
        self.assertTrue(x - r >= 300 and y - r >= 34, "and it does not stand on the picture beside it or on the line above")

    def test_take_it_all_away_takes_the_pins_the_words_and_the_picture_of_then(self):
        code = """const made = el; el = (...of) => { const node = made(...of); if (of[0] === "canvas") Object.assign(node, { getContext: () => any, getBoundingClientRect: () => ({ left: 0, top: 0, width: 100, height: 100 }) }); return node; };
            let shown = []; openPanel = (from, title, sub, ...nodes) => { shown = nodes; }; asPicture = () => "data:picture";
            localStorage.removeItem = function (k) { delete this.kept[k]; };
            const key = pointKey("demo", "now"), stored = () => Object.keys(localStorage.kept).filter((k) => k.startsWith(PINNED));
            await pointAt(el("button"), "demo", { which: "now", at: "a", name: "The game", seen: () => ({ node: { naturalWidth: 10, naturalHeight: 10 } }) });
            find(shown, "point/picture").on.click({ clientX: 30, clientY: 60 }); const says = find(shown, "point-pin-says/0"); says.value = "brighter"; says.on.input();
            const before = [!!drafts[key], stored().length, find(shown, "point/away").hidden]; find(shown, "point/away").on.click({});
            return [before, [!!drafts[key], find(shown, "point-pin-says/0")], sent.length];"""
        before, after, sent = self.does(code)
        self.assertEqual((before, after, sent), ([True, 1, False], [False, None], 0))


class TestTheRoom(PageCase):
    """The page with five houses that one line of the game makes."""
    room, shelf = test_qx_models.TestTheShelf.room, test_qx_models.TestTheShelf.shelf

    def houses(self, **more):
        view = self.room(["buildings"] * 5 + ["things"])
        for n, one in enumerate(self.all[:5]):
            one.update(name="House %d" % (n + 1) if n else "House", like="m0" if n else "", kinds=1 if n else 5)
        view["games"][0]["models"].update(more)
        return view

    def test_five_houses_are_one_tile_that_says_so(self):
        ids, words, _ = self.shelf(self.houses())
        self.assertEqual(ids, ["m0", "m5"])
        self.assertIn("5 kinds", words)

    def test_a_house_that_waits_for_a_choice_is_seen_on_the_tile_of_all(self):
        view = self.houses()
        self.all[3]["state"] = "choose"
        ids, words, _ = self.shelf(view)
        self.assertEqual(ids, ["m0", "m5"])
        self.assertIn("Choose", words)

    def test_each_of_them_can_be_taken_in_hand_and_it_says_how_many_there_are(self):
        code = ("globalThis.document = any; globalThis.Image = class { decode() { return Promise.reject(); } }; const plain = el; el = (...of) => { const node = Object.assign(plain(...of), { style: any, blur() {} }); return Object.defineProperty(node, 'children', { get: () => node.kids }); }; faceOf = () => el('span'); figure = heard = () => el('div'); takeInHand = (slug, id) => { taken.push(id); }; const taken = [], all = %s; Object.assign(partsOf('demo'), { sign: 'x', models: all });"
                "const b = benchOf('demo', all[2], ''); for (let n = 0; n < 5; n++) { const one = find([b], 'kind/m' + n); if (one) one.on.click({}); } return [said([b]), taken];")
        self.houses()
        for many, words in ((5, "There are 5 different ones"), (9, "There are 9 different ones in the game, and these are 5 of them")):
            self.all[0]["kinds"] = many
            said, taken = self.ask([self.studio()], code % json.dumps([dict(m, turn=test_qr_room.TURN, poses=None, sound=None, size="") for m in self.all]))[0]
            self.assertIn(words, said)
            self.assertEqual(taken, ["m0", "m1", "m3", "m4"], "the one in hand is there")

    def test_after_a_new_name_the_field_closes_and_who_uses_the_keys_stays_at_the_model(self):
        code = ("globalThis.document = any; globalThis.Image = class { decode() { return Promise.reject(); } }; const plain = el; el = (...of) => { const node = Object.assign(plain(...of), { style: any, blur() {}, setAttribute() {} }); return Object.defineProperty(node, 'children', { get: () => node.kids }); }; faceOf = () => el('span'); figure = heard = () => el('div'); const all = %s, at = []; Object.assign(partsOf('demo'), { sign: 'x', models: all });"
                "sayIn = () => {}; focusOn = (node) => { at.push(((node || {}).dataset || {}).key); return false; }; send = (route, body, how) => how.done({});"
                "const b = benchOf('demo', all[2], ''), input = find([b], 'bench/name'), naming = () => b.kids.find((k) => k.cls === 'naming'); find([b], 'bench/rename').on.click({}); const open = naming().hidden; input.value = 'The smithy';"
                "find([b], 'bench/name-save').on.click({}); return [open, naming().hidden, at.at(-1)];")
        self.houses()
        self.assertEqual(self.ask([self.studio()], code % json.dumps([dict(m, turn=test_qr_room.TURN, poses=None, sound=None, size="") for m in self.all]))[0], [False, True, "bench/rename"])

    def test_a_row_of_kinds_makes_a_phone_s_page_no_wider(self):
        self.assertRegex(self.page, r"\.kinds button \{[^}]*position: relative", "the unseen name in each stands out of the row that scrolls")

    def test_what_has_no_picture_is_said(self):
        self.assertIn("12 more small things", self.shelf(self.houses(more=12))[1])
        self.assertNotIn("more small", self.shelf(self.houses(more=0))[1])

    def test_words_about_what_has_gone_from_the_game_are_there_and_can_be_sent_or_thrown_away(self):
        draft = "drafts['model/demo/gone/'] = JSON.stringify({ of: 'Windmill', words: 'taller', pins: [{ side: 0, x: .5, y: .5, says: 'red sails' }] });"
        _, words, _ = self.shelf(self.houses(), draft)
        for its in ("You had begun to say something about Windmill", "taller", "red sails"):
            self.assertIn(its, words)
        self.assertNotIn("had begun", self.shelf(self.houses(), draft.replace("gone", "m1"))[1])
        code = draft + "const b = leftOver('demo', 'model/demo/gone/'); await find([b], 'left/%s/model/demo/gone/').on.click({}); return [sent, Object.keys(drafts)];"
        ((route, body),), left = self.ask([self.studio()], "globalThis.document = any; " + code % "send")[0]
        self.assertEqual((route, body["project"], left), ("/api/wish", "demo", []))
        self.assertIn("About Windmill, which is not in the game any more:\ntaller\nred sails", body["text"])
        self.assertEqual(self.ask([self.studio()], "globalThis.document = any; " + code % "gone")[0], [[], []])

    def test_a_picture_that_did_not_come_is_asked_for_once_more_by_a_click_and_then_it_takes_pins(self):
        code = test_qx_models.TestAPictureThatIsNotThere.FIGURE + """const find_ = () => find([node], "again/demo/hanne/"), none = hold.kids.find((k) => k.tag === "p"), before = [asked, none.hidden, !!find_()];
            const on = { clearRect() {}, drawImage() {}, getImageData: () => ({ data: [1, 1, 1, 255] }) }; hold.kids[0].kids[0].getContext = () => on; sheetOf = async () => { asked++; return {}; }; hold.focus = () => {};
            await find_().on.click({}); await null; await null; await null; hold.on.keydown({ key: "Enter", target: hold, preventDefault() {} }); return [before, asked, none.hidden, spots.length];"""
        before, asked, hidden, spots = self.ask([self.studio()], code)[0]
        self.assertEqual((before, asked, hidden, spots), ([1, False, True], 2, True, 1))

    def test_a_pin_comes_with_the_click_so_no_finger_presses_what_moves_under_it(self):
        code = test_qx_models.TestAPictureThatIsNotThere.FIGURE + """const none = hold.kids.find((k) => k.tag === "p"), at = (x) => ({ button: 0, pointerId: 1, clientX: x, clientY: 50, target: hold }); none.hidden = true; none.contains = () => false;
            hold.setPointerCapture = () => {}; find([node], "again/demo/hanne/").contains = () => false; hold.kids[0].kids[0].getBoundingClientRect = () => ({ left: 0, top: 0, width: 100, height: 100 }); hold.clientWidth = 100;
            const { pointerdown, pointermove, pointerup, click } = hold.on; pointerdown(at(50)); pointerup(at(50)); const before = spots.length; click(at(50)); const after = spots.slice();
            pointerdown(at(50)); pointermove(at(90)); pointerup(at(90)); click(at(90)); return [before, after, spots.length];"""
        self.assertEqual(self.ask([self.studio()], code)[0], [0, [[.5, .5]], 1], "the end of a turn is no click")

    def test_why_there_is_nothing_to_see_is_what_the_tool_said(self):
        view = self.room([])
        view["games"][0]["models"]["why"] = "It paints everything with plain shapes."
        self.assertIn("It paints everything with plain shapes.", self.shelf(view)[1])


class TestWhereTheyAreHeard(PageCase):
    def test_on_a_phone_the_way_to_tell_the_studio_something_is_there_whether_it_runs_or_not(self):
        runs = [self.studio(), self.studio({"state": "resting"})]
        self.assertEqual(self.ask(runs, "return !!find([skyDo()].flat(Infinity).filter(Boolean), 'sky/tell');"), [True, True])
        self.assertIn(".to-tell", self.page.split("@media (min-width: 941px)")[1][:400], "where it stands beside everything no button leads there")

    def test_what_they_pointed_at_stands_small_beside_their_words_and_large_after_a_click(self):
        code = """el = ((was) => (...of) => Object.assign(was(...of), { remove() {} }))(el); let large = null; showPlaces = (places, n) => { large = [places[n].label, places[n].means]; };
            const b = whatTheySaw({ id: "W-1a2b3c", project: "demo", text: "Pin 1: brighter" }); b.on.click({}); return [b.kids[0].src, large];"""
        self.assertEqual(self.ask([self.studio()], code), [["/api/pointed?project=demo&wish=W-1a2b3c", ["What you pointed at", "Pin 1: brighter"]]])

    def test_each_pin_of_what_they_have_sent_stands_on_a_line_of_its_own(self):
        self.assertRegex(self.page, r"#tell li p\.clamp \{[^}]*white-space: pre-line")


class TestTheRoutes(test_qx_pins.Pictures, RouteBase):
    def test_what_they_pointed_at_can_be_seen_again_and_nothing_else_can(self):
        self.lay()
        made = self.shown()
        self.assertEqual([w["seen"] for w in studio_view.build()["wishes"]], [True])
        status, headers, raw = self.ask("GET", "/api/pointed?project=demo&wish=" + made["id"])
        self.assertEqual((status, raw), (200, test_qr_shelf.SHEET))
        for asked in ("project=demo&wish=W-000000", "project=other&wish=" + made["id"], "project=demo&wish=../look", "project=demo", ""):
            self.assertEqual(self.ask("GET", "/api/pointed?" + asked)[0], 404, asked)

    def test_a_name_comes_by_a_click_and_a_wrong_one_is_refused(self):
        (self.game / ".studio/models").mkdir(parents=True)
        (self.game / ".studio/models/models.json").write_text(json.dumps({"made": "x", "models": [test_qr_shelf.model("hanne")]}), encoding="utf-8")
        status, _, _ = self.ask("POST", "/api/models", {"project": "demo", "id": "hanne", "name": "Grandmother"})
        self.assertEqual((status, versions.named("demo")), (200, {"hanne": "Grandmother"}))
        status, _, raw = self.ask("POST", "/api/models", {"project": "demo", "id": "gone", "name": "Grandmother"})
        self.assertEqual((status, json.loads(raw)["reason"]), (409, "This is not there any more. Look at what the game is made of once more."))
        for wrong in ({"id": "../x"}, {"id": 3}, {"name": 3}, {"name": "x" * 300}):
            self.assertEqual(self.ask("POST", "/api/models", dict({"project": "demo", "id": "hanne", "name": "x"}, **wrong))[0], 400, wrong)


class TestWhoeverBuildsSeesIt(test_qx_pins.Pictures, RouteBase):
    """No agent had to hand the picture on, so perhaps nobody did, and "Pin 2: brighter" says nothing without it."""
    def body(self, tid):
        return records.read_text(self.game / "tickets" / (tid + ".md"))

    def test_a_ticket_that_names_their_wish_shows_the_picture_and_says_what_the_numbers_mean(self):
        self.lay()
        made = self.shown()
        tid = on_the_page(lambda: ticket.new_ticket(self.game, "The moon is too small", acceptance=["- [ ] %s is answered" % made["id"]], out_of_scope=["- All else"]))
        for its in (".studio/pointed/%s.webp" % made["id"], "  > Pin 1: A bigger moon", "the game as it is now, at tick 812", "Each number stands beside the spot", "QA"):
            self.assertIn(its, self.body(tid))

    def test_one_of_a_request_in_their_words_has_it_although_nobody_named_the_wish(self):
        self.lay()
        made = self.shown()
        req = {"id": "R-0001", "ask": "A bigger moon"}
        lines = on_the_page(lambda: ticket._pointed_at(self.game, [], req))
        self.assertIn("  > Pin 1: A bigger moon", lines)
        self.assertEqual(on_the_page(lambda: ticket._pointed_at(self.game, ["Another thing"], {"id": "R-0002", "ask": "A faster fox please"})), [])
        self.assertIn(made["id"], "\n".join(lines))

    def test_a_ticket_without_wishes_is_as_it_was_and_c1_still_asks_what_is_wanted(self):
        self.lay()
        made = self.shown()
        tid = on_the_page(lambda: ticket.new_ticket(self.game, "For %s" % made["id"]))
        before, _, evidence = self.body(tid).partition("## Evidence")
        self.assertNotIn("pointed", before)
        self.assertIn("pointed/%s.webp" % made["id"], evidence)
        self.assertNotIn("pointed", self.body(on_the_page(lambda: ticket.new_ticket(self.game, "Something else"))))

    def test_builder_and_qa_are_told_to_open_it_and_qa_judges_each_number(self):
        for page, its in (("builder", "before all else"), ("qa", "say for each number")):
            said = next(line for line in (REPO / ".claude/agents" / (page + ".md")).read_text(encoding="utf-8").splitlines() if ".studio/pointed/" in line)
            self.assertIn(its, said)


if __name__ == "__main__":
    unittest.main()
