"""The room for models on the page: what the page is told of them, the files that it gets, and what a click there writes down (C16, C19).
No Godot: the pictures here are pretended ones, as tools/models.py lays them beside a game.
"""
import base64
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "dashboard"))
sys.path.insert(0, str(REPO / "hooks"))
sys.path.insert(0, str(REPO / "tests"))

from test_m_dashboard import RouteBase  # noqa: E402
from test_p_page_run import PageCase  # noqa: E402
import server  # noqa: E402
import shell_words  # noqa: E402
import studio_view  # noqa: E402
import wish  # noqa: E402

SHEET = b"RIFF\x10\x00\x00\x00WEBPVP8 pretended"
SOUND = b"RIFF\x10\x00\x00\x00WAVEfmt pretended"
TURN = {"steps": 24, "across": 6, "wide": 480, "high": 480}
POSES = {"names": ["stands", "walks"], "across": 2, "wide": 360, "high": 480}
PIN = {"step": 5, "x": 0.43, "y": 0.2, "says": "A smaller hat"}
PICTURE = "data:image/webp;base64," + base64.b64encode(SHEET).decode()


def model(mid, **more):
    return dict({"id": mid, "name": mid.capitalize(), "kind": "people", "from": "Assets/Game/A.cs:3", "count": 1, "size": "1.5 m tall", "turn": TURN, "poses": POSES, "sound": None,
                 "print": "p1"}, **more)


class Room:
    """A game with two models, one of them with two versions."""
    def lay(self, *models):
        self.top = self.game / ".studio" / "models"
        for where in ("hanne", "hanne/1a", "hanne/1b", "hop"):
            (self.top / where).mkdir(parents=True, exist_ok=True)
        (self.top / "hanne" / "turn.webp").write_bytes(SHEET)
        (self.top / "hanne" / "1a" / "turn.webp").write_bytes(SHEET + b"a")
        (self.top / "hop" / "sound.wav").write_bytes(SOUND)
        for name, says in (("1a", "A smaller hat"), ("1b", "No hat")):
            (self.top / "hanne" / name / "version.json").write_text(json.dumps({"says": says, "from": "", "ticket": "T-0001"}), encoding="utf-8")
        self.say({"made": "2027-01-01T10:00:00Z", "of": "x", "models": list(models) or [
            model("hanne"), model("hop", kind="sounds", turn=None, poses=None, sound={"seconds": 0.4})]})

    def say(self, whole):
        (self.top / "models.json").write_text(json.dumps(whole), encoding="utf-8")


class TestWhatThePageIsTold(Room, RouteBase):
    def models(self):
        view = json.loads(self.ask("GET", "/api/studio")[2])
        return view["games"][0]["models"]

    def test_a_game_that_nobody_has_looked_at_has_an_empty_room_and_not_none(self):
        self.assertEqual(self.models(), {"made": "", "making": False, "models": []})

    def test_each_model_stands_there_with_its_versions(self):
        self.lay()
        got = self.models()
        self.assertEqual([(m["id"], m["name"], m["kind"], m["versions"], m["state"], m["taken"]) for m in got["models"]],
                         [("hanne", "Hanne", "people", ["1a", "1b"], "", ""), ("hop", "Hop", "sounds", [], "", "")])
        whole = json.loads(self.ask("GET", "/api/models?project=demo")[2])
        self.assertEqual([v["says"] for v in whole["models"][0]["versions"]], ["A smaller hat", "No hat"])
        self.assertEqual(whole["models"][0]["versions"][0]["turn"], TURN)

    def test_it_is_asked_from_their_words_until_the_studio_is_at_it_and_then_they_choose(self):
        self.lay()
        state = lambda: {m["id"]: m["state"] for m in self.models()["models"]}["hanne"]
        with mock.patch.object(wish.fc, "not_the_person", lambda *a, **k: ""):
            wid = wish.make("demo", "A smaller hat", "model", "", "model hanne")
        self.assertEqual(state(), "asked")
        self.emit("wish.taken", actor="system", data={"wish": wid, "answer": "They are being made."})
        self.assertEqual(state(), "")
        ticket = lambda stage: (self.game / "tickets" / "T-0001.md").write_text("---\nid: T-0001\ntitle: New versions\nstage: %s\nkind: look\n---\n" % stage, encoding="utf-8")
        ticket("building")
        self.emit("model.begun", ticket="T-0001", actor="system", data={"model": "hanne", "round": 1, "said": wid, "from": ""})
        self.assertEqual(state(), "making")
        self.emit("model.taken", ticket="T-0001", actor="human", data={"model": "hanne", "version": "1b"})
        self.assertEqual([m["taken"] for m in self.models()["models"]], ["1b", ""])
        ticket("done")
        self.assertEqual(state(), "")
        asked = [{"project": "demo", "state": "open", "fields": [{"choices": [{"model": "hanne/1a"}, {"id": "none"}]}]}]
        self.assertEqual([m["state"] for m in studio_view._models(self.game, "demo", asked, [], [], [])["models"]], ["choose", ""])

    def test_what_is_damaged_there_takes_nothing_else_with_it(self):
        self.lay()
        for broken in ("[", "[]", '{"models": 3}', json.dumps({"made": 7, "models": [7, {"id": "../x", "kind": "people"}, model("hanne", turn={"steps": 0}, poses=[], sound=5, kind="people")]})):
            (self.top / "models.json").write_text(broken, encoding="utf-8")
            self.assertEqual([m["id"] for m in self.models()["models"]], ["hanne"] if "hanne" in broken else [], broken[:30])
        self.assertIsNone(json.loads(self.ask("GET", "/api/models?project=demo")[2])["models"][0]["turn"], "nobody can divide by it")


class TestTheFiles(Room, RouteBase):
    def test_a_file_of_a_model_comes_and_no_other_one(self):
        self.lay()
        (self.top / "hanne" / "secret.webp").write_bytes(SHEET)
        at = "/api/model?project=demo&"
        for query, got in (("id=hanne&version=&what=turn", (200, "image/webp", SHEET)), ("id=hanne&version=1a&what=turn", (200, "image/webp", SHEET + b"a")), ("id=hop&what=sound", (200, "audio/wav", SOUND))):
            status, headers, raw = self.ask("GET", at + query)
            self.assertEqual((status, headers["Content-Type"], raw), got)
        for query in ("id=hanne&what=secret", "id=hanne&what=poses", "id=..&what=turn", "id=hanne/1a&what=turn", "id=hanne&version=../hop&what=sound", "id=hanne&version=1c&what=turn", "id=hop&what=turn", ""):
            self.assertEqual(self.ask("GET", at + query)[0], 404, query)


class TestWhatTheySay(Room, RouteBase):
    def say_it(self, headers=None, **more):
        status, _, raw = self.ask("POST", "/api/wish", dict({"project": "demo", "kind": "model", "about": "model hanne/1a", "text": "He looks too young.", "pins": [PIN], "picture": PICTURE}, **more), headers)
        return status, json.loads(raw)

    def notes(self):
        return sorted(f.name for f in self.top.glob("*/notes/*"))

    def test_their_words_hold_what_they_said_of_each_pin_and_the_picture_lies_beside_the_model(self):
        self.lay()
        status, said = self.say_it(pins=[PIN, {"pose": "walks", "x": 1, "y": 0, "says": " Longer steps "}])
        self.assertEqual(status, 200, said)
        made = wish.everything()[said["wish"]]
        self.assertEqual((made["kind"], made["about"], made["text"]), ("model", "model hanne/1a", "He looks too young.\nPin 1: A smaller hat\nPin 2: Longer steps"))
        self.assertEqual(self.notes(), [said["wish"] + ".webp"])
        self.assertEqual((self.top / "hanne" / "notes" / (said["wish"] + ".webp")).read_bytes(), SHEET)

    def test_a_pin_alone_says_enough(self):
        self.lay()
        status, said = self.say_it(text="", picture="")
        self.assertEqual((status, wish.everything()[said["wish"]]["text"], self.notes()), (200, "Pin 1: A smaller hat", []))

    def test_what_is_no_picture_no_pin_or_no_model_is_not_written_down(self):
        self.lay()
        large = "data:image/webp;base64," + base64.b64encode(SHEET + b"x" * server.MAX_SEEN).decode()
        for more in ({"picture": "data:text/html;base64,PGI+"}, {"picture": "data:image/png;base64," + PICTURE.split(",")[1]}, {"picture": "https://example.com/a.png"}, {"picture": large}, {"picture": 5},
                     {"pins": [dict(PIN, x=1.2)]}, {"pins": [dict(PIN, x=True)]}, {"pins": [dict(PIN, step="5")]}, {"pins": [dict(PIN, says=" ")]}, {"pins": [PIN] * 13}, {"pins": "x"},
                     {"text": "", "pins": [], "picture": ""}, {"about": "model nobody"}, {"about": "model hanne/9z"}, {"about": ""}, {"project": "studio"}):
            self.assertIn(self.say_it(**more)[0], (400, 409), str(more)[:80])
        self.assertEqual((wish.everything(), self.notes()), ({}, []))

    def test_only_the_page_can_say_it(self):
        self.lay()
        self.assertEqual(self.say_it({"Origin": None})[0], 403)
        for route in ("models", "story"):
            self.assertTrue(shell_words.API.search("curl -X POST http://127.0.0.1:8788/api/%s -d {}" % route), route)
        self.assertEqual(wish.everything(), {})


class TestMakingThePictures(Room, RouteBase):
    def setUp(self):
        super().setUp()
        self.said = self.game / "said.log"
        self.started = []
        self.proc = mock.Mock()
        mocks = [mock.patch.object(server, "_start_apart", lambda args, name: (self.started.append(args), (self.proc, self.said))[1]), mock.patch.object(server, "_write_down"),
                 mock.patch.object(server, "_until_closed"), mock.patch.object(server, "_models", None)]
        for one in mocks:
            one.start()
            self.addCleanup(one.stop)

    def look(self):
        return self.ask("POST", "/api/models", {"project": "demo"})[0]

    def room(self):
        return json.loads(self.ask("GET", "/api/studio")[2])["games"][0]["models"]

    def test_one_click_makes_them_once_and_the_page_says_so_meanwhile(self):
        self.assertEqual((self.look(), self.look()), (200, 409))
        self.assertEqual(self.started, [["models.py", "show", str(self.game)]])
        self.assertTrue(self.room()["making"])

    def test_when_they_could_not_be_made_the_page_has_the_reason(self):
        self.look()
        self.said.write_text("Opening\nPROBLEM: the game does not build\n", encoding="utf-8")
        server._models["until"] = "2027-01-01T10:00:00Z"
        self.assertEqual((self.room()["making"], self.room()["trouble"]), (False, "PROBLEM: the game does not build"))
        self.lay()
        self.said.write_text("The pictures show the game as it is: x\n", encoding="utf-8")
        self.assertEqual(self.room()["trouble"], "")

    def test_pictures_that_somebody_else_makes_are_being_made_as_well(self):
        self.lay()
        self.assertFalse(self.room()["making"])
        with studio_view.models.records.locked(self.top / "models.json"):
            self.assertTrue(self.room()["making"])

    def test_a_game_that_is_not_there_has_none(self):
        self.assertEqual([self.ask("POST", "/api/models", {"project": p})[0] for p in ("nobody", "studio", "../x", 3)], [404, 400, 400, 400])
        self.assertEqual(self.started, [])


class TestThePage(Room, PageCase):
    def room(self, state="", **more):
        view = self.studio()
        view["games"][0]["models"] = dict({"made": "2027-01-01T10:00:00Z", "making": False, "models": [
            {"id": "hanne", "name": "Hanne", "kind": "people", "count": 1, "print": "p1", "versions": ["1a"], "taken": "", "state": state}]}, **more)
        return view

    KNOWN = "const has1 = partsOf('demo'); Object.assign(has1, { sign: 'x', asking: true, models: [%s] }); faceOf = () => el('span', 'face');" % json.dumps(
        dict(model("hanne"), versions=[{"id": "1a", "says": "A smaller hat", "turn": TURN}]))

    def test_before_there_are_pictures_there_is_one_button(self):
        code = "const d = drawn('models'); return [said(d), !!find(d, 'models/look')];"
        (empty, button), (making, none) = self.ask([self.room(made="", models=[]), self.room(made="", making=True, models=[])], code)
        self.assertIn("Look at what it is made of", empty)
        self.assertIn("They come here by themselves.", making)
        self.assertEqual((button, none), (True, False))

    def test_a_model_says_on_the_shelf_how_it_stands(self):
        got = self.ask([self.room(state) for state in ("", "asked", "making", "choose", "constructor")], self.KNOWN + "return said([find(drawn('models'), 'model/hanne')]);")
        self.assertEqual(got, ["Hanne", "HanneAsked", "HanneIn work", "HanneChoose", "Hanne"])

    def test_a_tile_without_a_picture_says_whether_it_is_being_made(self):
        """Some shelves said "No picture" and others nothing, for those had not come into sight yet."""
        bare = [dict(model("cat", kind="animals"), turn=None, poses=None, versions=[]), dict(model("sea", kind="sounds"), turn=None, poses=None, versions=[])]
        view = [{"id": m["id"], "name": m["name"], "kind": m["kind"], "count": 1, "print": "p1", "versions": [], "taken": "", "state": ""} for m in bare]
        code = ("globalThis.IntersectionObserver = class { observe() {} unobserve() {} }; Object.assign(partsOf('demo'), { sign: 'x', asking: true, models: %s });"
                "const d = drawn('models'); return [said([find(d, 'model/cat')]), said([find(d, 'model/sea')])];" % json.dumps(bare))
        self.assertEqual(self.ask([self.room(making=making, models=view) for making in (False, True)], code), [["No picture yetCat", "No sound yetSea"], ["Being madeCat", "Being madeSea"]])
        self.assertIn('m && (hasFace(m) ? "there" : v.making ? "making" : "none")]', self.page, "and the tile is drawn anew when that changes")

    def test_why_nothing_was_found_comes_from_the_tool(self):
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp) / ".studio/models"
            top.mkdir(parents=True)
            for models_, why in (([], "It paints with plain shapes."), ([model("hanne")], None)):
                (top / "models.json").write_text(json.dumps({"made": "2027-01-01T10:00:00Z", "why": "It paints with plain shapes.", "models": models_}), encoding="utf-8")
                self.assertEqual(studio_view._models(Path(tmp), "demo", [], [], [], []).get("why"), why)

    def test_a_game_in_which_nothing_was_found_says_so(self):
        (words, its_own) = self.ask([self.room(models=[]), self.room(models=[], why="It paints with plain shapes.")], "return said(drawn('models'));")
        self.assertIn("It paints with plain shapes. What should look different you can tell the studio", its_own, "the tool knows why: tools/models.py")
        self.assertIn("This game draws its whole picture at once, so there is no single person, thing or sound in it to show here.", words)
        self.assertIn("in your own words", words)

    def test_the_words_in_the_field_of_a_pin_fit_into_it_on_a_phone(self):
        short, = re.findall(r'input\.placeholder = "([^"]+)";', self.page.split("\nfunction pinning(")[1].split("\n}\n")[0])
        self.assertLessEqual(len(short), 20, "200 pixels are all there is")

    def test_its_words_are_kept_for_each_version_and_a_pin_without_words_is_not_sent(self):
        self.assertIn('key = (version) => "model/" + slug + "/" + m.id + "/" + version;', self.page)
        self.assertIn('const keepIt = () => { keepNote(its.key(), now.words || now.pins.length ? JSON.stringify({ ...now, of: its.of }) : "");', self.page)
        send = self.page.split("  const sendAll = async () => {")[1].split("\n  };\n")[0]
        self.assertLess(send.index("if (!pins.ready()) return;"), send.index("return say("))

    def test_to_take_an_older_one_is_a_wish_and_decides_nothing(self):
        bench = self.page.split("\nfunction benchOf(")[1].split("\n}\n")[0]
        self.assertEqual(re.findall(r'send\("(/api/\w+)", \{ ([^}]*)', bench)[0], ("/api/models", "project: slug, id: m.id, name "))  # what they call it: no decision either
        self.assertEqual(bench.count('send("/api/'), 2)
        self.assertIn('send("/api/wish", { project: slug, kind: "model"', bench)

    def test_the_sides_have_names_for_somebody_who_cannot_see_them(self):
        code = "return [0, 3, 6, 12, 18, 23].map((n) => sideName(n, 24)).concat(sideName('walks', 24), versionName(''), versionName('2b'));"
        self.assertEqual(self.ask([self.room()], code)[0], ["from the front", "from the front, a little turned", "from one side", "from the back", "from the other side", "from the front", "walks",
                                                           "In the game", "The second"])


if __name__ == "__main__":
    unittest.main()
