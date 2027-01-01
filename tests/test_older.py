"""Tests for what a game gets that began before every new game had it (tools/older.py; C25, C12)."""
import contextlib
import io
import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from test_a_worktree import Repos, write  # noqa: E402
import older  # noqa: E402
import request  # noqa: E402
import request_schema  # noqa: E402
import studio_view  # noqa: E402
import styles  # noqa: E402
import ticket  # noqa: E402

KIT = "templates/godot-game/"


def text(name, *members, head="using System;\n"):
    """A file with one class, as the template writes them."""
    return head + "\nnamespace Game.Runtime\n{\n    public class %s\n    {\n%s    }\n}\n" % (name, "\n".join(members))


def member(name, *lines, kind="public void %s()"):
    return "        %s\n        {\n%s        }\n" % (kind % name, "".join("            %s\n" % line for line in lines))


READY = member("Ready", "MakeTheRunner();", "", "MakeTheViewOfPong();", "", "MakeTheOverlay();")
NEWER_READY = member("Ready", "MakeTheRunner();", "ReadTheSettings();", "", "MakeTheViewOfPong();", "", "MakeTheOverlay();")
OLD = {
    "Assets/Sim/Pong/PongGame.cs": "namespace Game.Sim.Pong { public sealed class PongGame { } }\n",
    "Assets/Game/PongView.cs": "namespace Game.Runtime { public sealed partial class PongView { } }\n",
    "Assets/Game/Boot.cs": text("Boot", READY),
    "Assets/Game/InputSource.cs": text("InputSource", member("Poll", "AskForTheKeyUp();", "AskForTheKeyDown();"), member("IsDown", "LookAtTheKeyboard();")),
    "Assets/Game/Runner.cs": text("Runner", member("Step", "StepTheWorldOnce();")),
    "SimTests/Tests.cs": text("Tests", '        All =\n        {\n            T("the same", SameHash),\n            T("a goal", PongScores),\n        };\n',
                              member("SameHash", "PlayTheTapeTwice();", kind="private static void %s()"),
                              member("PongScores", "LetTheBallGoOut();", kind="private static void %s()")),
    "tests/expected.json": '{"sample.json": "aaa"}\n',
}
NEW = {
    "Assets/Game/Boot.cs": text("Boot", NEWER_READY),
    "Assets/Game/InputSource.cs": text("InputSource", member("Poll", "AskForTheKeyUpOrTheStick();", "AskForTheKeyDownOrTheStick();"),
                                       member("IsDown", "LookAtTheKeyboard();", "LookAtTheJoypad();")),
    "Assets/Game/Runner.cs": text("Runner", member("Step", "StepTheWorldOnce();", "StandStillWhilePaused();")),
    "Assets/Game/Frame.cs": "// the pause\n", "Assets/Game/Frame.cs.uid": "uid://frame\n",
    "Assets/Game/Kit/Tune.cs": "// the tune\n", "Assets/Game/Best.cs": "// the best\n",
    "SimTests/EveryGame.cs": text("EveryGame", member("SameHash", "PlayTheTapeTwice();", "AndOnceMore();", kind="private static void %s()")),
    "SimTests/Tests.cs": text("Tests", '        All =\n        {\n            T("a goal", PongScores),\n        };\n',
                              member("PongScores", "LetTheBallGoOut();", kind="private static void %s()")),
    "tests/expected.json": '{"sample.json": "bbb"}\n',
}
FROG = {  # made from the old template, with rules, a view and tests of its own
    "Assets/Sim/Frog/FrogGame.cs": "namespace Game.Sim.Frog { public sealed class FrogGame { } }\n",
    "Assets/Game/FrogView.cs": "namespace Game.Runtime { public sealed partial class FrogView { } }\n",
    "Assets/Game/Boot.cs": text("Boot", READY.replace("PongView", "FrogView").replace("ViewOfPong", "ViewOfTheFrog")),
    "Assets/Game/InputSource.cs": text("InputSource", member("Poll", "HopForEachPressOfAKey();"), member("IsDown", "LookAtTheKeyboard();"),
                                       member("Hops", "RememberThePresses();")),
    "Assets/Game/Runner.cs": OLD["Assets/Game/Runner.cs"],
    "SimTests/Tests.cs": text("Tests", '        All =\n        {\n            T("the same", SameHash),\n            T("a fall", FrogFalls),\n        };\n',
                              member("SameHash", "PlayTheTapeThreeTimes();", kind="private static void %s()"),
                              member("FrogFalls", "HopIntoTheWater();", kind="private static void %s()"),
                              head="using System;\nusing System.IO;\n"),
    "tests/expected.json": '{"sample.json": "ccc"}\n',
}
GODOTS = ("project.godot", "Game.csproj", "Assets/Scenes/Boot.tscn")  # a request is written with what these say
TICKET = "---\nid: %s\ntitle: A hop\nstage: %s\nkind: %s\n%s---\n# A hop\n\n## Acceptance criteria\n- [ ] it hops (sim-test)\n\n" \
    "## Out of scope\n- the rest\n\n## Evidence\n<!-- Filled at handoff. -->\n"


class Older(Repos):
    """A studio whose template had OLD once and has NEW now, and the game pong, which is a frog game made from OLD."""

    def setUp(self):
        super().setUp()
        for name in ("catalog", "templates/docs"):
            if (REPO / name).is_dir():
                shutil.copytree(REPO / name, self.root / name, dirs_exist_ok=True)
        write(self.root / KIT, OLD)
        self.keep("An older studio")
        write(self.root / KIT, NEW)
        self.keep("A newer studio")
        shutil.rmtree(self.game)
        write(self.game, dict(FROG, **{"game.json": json.dumps({"slug": "pong", "title": "The Frog", "engine": "godot"}),
                                       **{name: (REPO / older.TEMPLATE / name).read_text(encoding="utf-8") for name in GODOTS},
                                       "tickets/T-0001.md": TICKET % ("T-0001", "done", "code", "")}))
        self.keep("The frog")

    def keep(self, what):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", what)

    def read(self, name, game=None):
        return ((game or self.game) / name).read_text(encoding="utf-8")

    def quietly(self, do, *words, **more):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            got = do(*words, **more)
        return got, said.getvalue()

    def ask(self):
        return self.quietly(older.ask, self.game)[0]


class LayTests(Older):
    def test_what_is_missing_comes_in_and_what_an_older_studio_had_becomes_the_newest(self):
        told = older.lay(self.game)
        self.assertEqual(["Assets/Game/Best.cs", "Assets/Game/Frame.cs", "Assets/Game/Frame.cs.uid", "Assets/Game/Kit/Tune.cs", "SimTests/EveryGame.cs"], told["new"])
        self.assertEqual(["Assets/Game/Runner.cs"], told["newer"])
        self.assertEqual(NEW["Assets/Game/Runner.cs"], self.read("Assets/Game/Runner.cs"))

    def test_changes_at_different_places_are_brought_together_without_marks(self):
        self.assertIn("Assets/Game/Boot.cs", older.lay(self.game)["together"])
        now = self.read("Assets/Game/Boot.cs")
        for line in ("ReadTheSettings();", "MakeTheViewOfTheFrog();"):
            self.assertIn(line, now)
        self.assertNotIn("<<<<<<<", now)

    def test_what_both_have_changed_stands_there_twice_as_a_whole_and_the_rest_is_brought_together(self):
        self.assertEqual(["Assets/Game/InputSource.cs"], older.lay(self.game)["marks"])
        now = self.read("Assets/Game/InputSource.cs")
        first, second = now.split("<<<<<<< this game\n")[1].split(">>>>>>> every new game")[0].split("=======\n")
        self.assertEqual(member("Poll", "HopForEachPressOfAKey();"), first)
        self.assertEqual(member("Poll", "AskForTheKeyUpOrTheStick();", "AskForTheKeyDownOrTheStick();"), second)
        self.assertEqual(1, now.count("RememberThePresses();"))
        self.assertEqual(1, now.count("LookAtTheJoypad();"))

    def test_the_rules_and_the_recorded_games_stay_and_nothing_of_pong_comes(self):
        before = {p: p.read_bytes() for folder in ("tests", "Assets/Sim") for p in (self.game / folder).rglob("*") if p.is_file()}
        older.lay(self.game)
        self.assertEqual(before, {p: p.read_bytes() for folder in ("tests", "Assets/Sim") for p in (self.game / folder).rglob("*") if p.is_file()})
        self.assertFalse((self.game / "Assets/Game/PongView.cs").exists())

    def test_the_general_tests_go_to_their_own_file_and_the_games_tests_stay_as_they_are(self):
        told = older.lay(self.game)
        now = self.read("SimTests/Tests.cs")
        self.assertNotIn("SameHash", now)
        self.assertIn('T("a fall", FrogFalls)', now)
        self.assertIn(member("FrogFalls", "HopIntoTheWater();", kind="private static void %s()"), now)
        self.assertNotIn("PongScores", now)
        self.assertIn("using System.IO;", now)
        self.assertNotIn("<<<<<<<", now)
        self.assertEqual(["`SimTests/Tests.cs`: SameHash"], told["tests"])

    def test_a_class_that_the_game_has_put_beside_the_files_own_stays_whole(self):
        its = "    public sealed class Hand\n    {\n        public void Poll()\n        {\n            ThisIsTheHandOfTheGame();\n        }\n    }\n"
        write(self.game, {"Assets/Game/Boot.cs": FROG["Assets/Game/Boot.cs"].replace("namespace Game.Runtime\n{\n", "namespace Game.Runtime\n{\n" + its + "\n")})
        older.lay(self.game)
        now = self.read("Assets/Game/Boot.cs")
        self.assertIn(its, now)
        self.assertIn("ReadTheSettings();", now)

    def test_what_the_games_tests_had_found_at_the_start_they_look_for_themselves_now(self):
        start = member("Start", "LOAD", "ListenToTheLog();", "LetAFrameGoBy();", "FindTheRunner();", "_view = Only<PongView>(game);", kind="private void %s()")
        write(self.root / KIT, {"Assets/Tests/BootTest.cs": text("BootTest", "        private PongView _view;\n", start.replace("LOAD", "LoadTheSceneOfTheGame();"), member("Play", "HoldTheKeyDown();"))})
        self.keep("The start is in every game's own file")
        write(self.root / KIT, {"Assets/Tests/EveryGame.cs": text("BootTest", start.replace("            _view = Only<PongView>(game);\n", "").replace("LOAD", "LoadTheSceneOfAnyGame();")),
                                "Assets/Tests/BootTest.cs": text("BootTest", member("Play", "HoldTheKeyDown();"))})
        self.keep("And in a file that all games have")
        write(self.game, {"Assets/Tests/BootTest.cs": text("BootTest", "        private FrogView _view;\n", (start.replace("LOAD", "LoadTheSceneOfTheGame();")).replace("PongView", "FrogView"),
                                                           member("Play", "HoldTheKeyDown();"), member("FrogHops", "Look(_view);"))})
        older.lay(self.game)
        now = self.read("Assets/Tests/BootTest.cs")
        self.assertIn("        private FrogView _view => Only<FrogView>(CurrentScene);\n", now)
        self.assertNotIn("LoadTheScene", now)

    def test_the_project_gets_the_two_lines_without_which_a_game_wears_no_look_and_builds_a_drafted_scene_into_itself(self):
        now = (REPO / older.TEMPLATE / "Game.csproj").read_text(encoding="utf-8")
        new = [line for line in now.splitlines(True) if "docs/**" in line or "STYLE" in line]
        self.assertEqual(2, len(new), "the scene in docs/ and the look that was chosen")
        before, its = now, "    <NoWarn>CS0649</NoWarn>\n  </PropertyGroup>\n"
        for line in new:
            before = before.replace(line, "")
        write(self.root / KIT, {"Game.csproj": before})
        self.keep("Before there were looks")
        write(self.root / KIT, {"Game.csproj": now})
        self.keep("With looks")
        for what, had in (("as the studio had it", before), ("with a line of its own", before.replace("  </PropertyGroup>\n", its, 1))):
            write(self.game, {"Game.csproj": had})
            told = older.lay(self.game)
            self.assertNotIn("Game.csproj", told["marks"] + told["own"], what)
            self.assertEqual([], [line for line in new if line not in self.read("Game.csproj")], what)
            self.assertTrue(styles._leaves_it_out(self.game), what)
        self.assertIn(its, self.read("Game.csproj"))

    KITS = {name: "// %s\n" % word for name, word, *_ in older.ONCE}
    SAYS = text("FrogView", member("Live", "_space.Follow(her, _turn, far, Mathf.Max(2.4f, OverTheCrest(her, far)));", "_space.Follow(her, _turn);"),
                member("Dark", "using Godot.Collections.Array arrays = model.Mesh().SurfaceGetArrays(0);", "made.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, arrays);"))
    TALKS = text("Tests", member("SameHash", "List<(string Who, string Says)> lines = Talk.Moments[0].Lines;", kind="private static void %s()"))

    def test_what_the_game_says_to_the_kit_as_it_was_once_is_named_line_by_line_for_the_one_who_changes_it(self):
        write(self.root / KIT, self.KITS)
        write(self.game, {"Assets/Game/FrogView.cs": self.SAYS, "SimTests/Frogs.cs": self.TALKS})
        told = older.lay(self.game)
        self.assertEqual(["`Assets/Game/FrogView.cs`, line 9", "`Assets/Game/FrogView.cs`, line 16", "`SimTests/Frogs.cs`, line 9"], [one.partition(":")[0] for one in told["once"]])
        for word, one in zip(("Follow", "SurfaceGetFormat(0)", "Talk.Line"), told["once"]):
            self.assertIn(word, one)
        said = older.for_ticket(told, True, lambda name: "qa" if name.startswith("SimTests/") else "builder", "0" * 40)
        self.assertEqual(["builder", "builder", "qa"], [line.split("The ")[-1].split(" ")[0] for line in said if line.startswith("- `") and "line " in line])

    def test_a_game_whose_kit_has_it_since_long_is_told_nothing_of_it(self):
        write(self.root / KIT, self.KITS)
        write(self.game, {**self.KITS, "Assets/Game/FrogView.cs": self.SAYS, "SimTests/Frogs.cs": self.TALKS})
        self.assertEqual([], older.lay(self.game)["once"])

    def test_every_word_by_which_the_newest_kit_is_known_stands_in_it(self):
        for name, word, *_ in older.ONCE:
            self.assertIn(word, (REPO / older.TEMPLATE / name).read_text(encoding="utf-8"), name)

    def test_what_the_game_has_thrown_away_stays_away(self):
        write(self.game, {"Assets/Game/Best.cs": "// the best\n"})
        self.keep("It had this once")
        (self.game / "Assets/Game/Best.cs").unlink()
        self.keep("And does not want it")
        self.assertNotIn("Assets/Game/Best.cs", older.lay(self.game)["new"])
        self.assertFalse((self.game / "Assets/Game/Best.cs").exists())
        self.assertNotIn("the best score that is kept", [offer[2] for offer in older.lacks(self.game)])

    def test_a_file_like_none_that_a_studio_ever_had_stays_the_games_and_is_named(self):
        its = "// all of this file was written for the frog alone\n"
        write(self.game, {"Assets/Game/Runner.cs": its})
        self.assertEqual(["Assets/Game/Runner.cs"], older.lay(self.game)["own"])
        self.assertEqual(its, self.read("Assets/Game/Runner.cs"))

    def test_what_a_game_had_put_into_the_runner_is_named_for_it_is_not_in_the_newest_one(self):
        runner = member("Main", "PlayTheTape();", kind="public static void %s()")
        write(self.root / KIT, {"SimTests/Program.cs": text("Program", runner)})
        self.keep("The runner as it was")
        write(self.root / KIT, {"SimTests/Program.cs": text("Program", runner.replace("PlayTheTape", "PlayAnyTape"))})
        self.keep("The runner as it is")
        write(self.game, {"SimTests/Program.cs": text("Program", runner, member("TheWholeRound", "HopToTheOtherSide();", kind="public static void %s()"))})
        told = older.lay(self.game)
        self.assertNotIn("TheWholeRound", self.read("SimTests/Program.cs"))
        self.assertIn("`SimTests/Program.cs`: TheWholeRound", told["tests"])

    def test_a_second_time_there_is_nothing_left_to_do(self):
        older.lay(self.game)
        write(self.game, {"Assets/Game/InputSource.cs": NEW["Assets/Game/InputSource.cs"]})
        self.keep("Solved")
        self.assertEqual([], [name for key in ("new", "newer", "marks", "own") for name in older.lay(self.game)[key]])
        self.assertEqual([], older.lacks(self.game))


class AskTests(Older):
    def test_the_request_says_what_is_missing_and_is_ready_for_the_persons_yes(self):
        rid = self.ask()
        req = request_schema.load_all(self.game)[0][rid]
        self.assertEqual("The Frog began before every game had these things: a pause with settings, a gamepad, a tune of its own and the best score that is kept. "
                         "Shall it get them? The rules and the look stay as they are.", req["ask"])
        self.assertEqual([], request.approval_problems(self.game, rid, req)[0])
        self.assertTrue(older.is_offer(req))

    def test_what_the_person_reads_names_no_file_and_says_what_it_costs(self):
        with mock.patch.object(older, "lacks", lambda game: list(older.OFFERS)):
            rid = self.ask()
        req = request_schema.load_all(self.game)[0][rid]
        self.assertNotRegex(json.dumps([req[key] for key in ("ask", "goal", "answers", "choice", "ruled_out", "done_when")]), r"\w/\w|\.(?:cs|json|txt|py)\b|hash")
        self.assertIn("costs you nothing", req["choice"]["reason"])
        self.assertIn("a long game that goes on where you closed it", req["ask"])

    def test_a_game_that_has_all_but_the_looks_is_offered_these_and_reads_that_its_own_look_stays_until_another_one_is_chosen(self):
        write(self.root / KIT, {older.LOOKS: "// every look\n"})
        write(self.game, {name: NEW[name] for name in ("Assets/Game/Frame.cs", "Assets/Game/InputSource.cs", "Assets/Game/Kit/Tune.cs", "Assets/Game/Best.cs")})
        rid = self.ask()
        req = request_schema.load_all(self.game)[0][rid]
        self.assertEqual("The Frog began before every game had these things: a look of your choice (from pixel art to as real as it gets). "
                         "Shall it get them? Its rules stay, and its look until you choose another.", req["ask"])
        self.assertEqual([older.LOOKS], req["gives"])
        self.assertIn("waits for your choice", req["ruled_out"][0]["reason"])
        self.assertEqual([], request.approval_problems(self.game, rid, req)[0])

    def test_a_yes_makes_one_ticket(self):
        rid = self.ask()
        self.assertEqual(0, self.quietly(request.approve, self.game, rid)[0])
        self.assertEqual(1, len(request_schema.load_all(self.game)[0][rid]["tickets"]))
        self.assertEqual([], older.to_offer(self.game))

    def test_a_no_is_asked_again_only_when_there_is_something_newer_still(self):
        rid = self.ask()
        self.assertEqual([], older.to_offer(self.game))
        self.assertEqual(0, self.quietly(request.reject, self.game, rid)[0])
        self.assertEqual([], older.to_offer(self.game))
        self.assertIsNone(self.ask())
        self.assertEqual(4, len(older.to_offer(self.game, again=True)), "they want it after all")
        write(self.root / KIT, {"Assets/Game/Save.cs": "// going on\n"})
        with mock.patch.object(older, "OFFERS", (*older.OFFERS, ("Assets/Game/Save.cs", "", "going on where one was", "it goes on"))):
            self.assertEqual(["going on where one was"], [offer[2] for offer in older.to_offer(self.game)])

    def test_the_page_knows_that_the_studio_asks_this(self):
        self.ask()
        found = request_schema.load_all(self.game)
        self.assertEqual([True], [r["offer"] for r in studio_view._requests(self.game, *found[:2], {}, [])["list"]])

    def test_every_line_of_the_offers_is_true_of_the_template(self):
        for name, word, *_ in older.OFFERS:
            self.assertIn(word, (REPO / older.TEMPLATE / name).read_text(encoding="utf-8"), name)


class CopyTests(Older):
    def yes(self):
        rid = self.ask()
        self.quietly(request.approve, self.game, rid)
        tid = request_schema.load_all(self.game)[0][rid]["tickets"][0]
        self.quietly(ticket.main, ["move", "--project-dir", str(self.game), tid, "ready"])
        self.keep("Yes")
        return tid, self.root / "games/.worktrees" / ("pong-" + tid) / "games/pong"

    def test_the_copy_of_its_ticket_begins_with_it_and_the_ticket_says_what_is_left(self):
        tid, copy = self.yes()
        code, said = self.tool("create", tid)
        self.assertEqual(0, code, said)
        self.assertEqual("// the pause\n", self.read("Assets/Game/Frame.cs", copy))
        self.assertIn("Studio-Role: system", self.git("log", "-1", "--format=%B", at=copy))
        self.assertEqual("", self.git("status", "--porcelain", at=copy))
        self.assertFalse((self.game / "Assets/Game/Frame.cs").exists())
        evidence = self.read("tickets/%s.md" % tid, copy).split("## Evidence")[1]
        self.assertIn("`Assets/Game/InputSource.cs` has places between `<<<<<<< this game` and `>>>>>>> every new game`, for the builder", evidence)
        self.assertIn("SameHash", evidence)
        self.assertEqual(["system"], [e["data"]["role"] for e in self.log() if e["type"] == "ticket.saved"])

    def test_any_other_ticket_of_a_game_with_rules_of_its_own_begins_with_the_game_alone(self):
        write(self.game, {"tickets/T-0002.md": TICKET % ("T-0002", "ready", "code", "")})
        self.keep("One more")
        self.assertEqual(0, self.tool("create", "T-0002")[0])
        self.assertFalse((self.root / "games/.worktrees/pong-T-0002/games/pong/Assets/Game/Frame.cs").exists())

    def test_it_begins_from_the_whole_game_and_not_from_another_ticket(self):
        tid, _ = self.yes()
        write(self.game, {"tickets/T-0009.md": TICKET % ("T-0009", "building", "code", "")})
        self.keep("Another one")
        code, said = self.tool("create", tid, "--after", "T-0009")
        self.assertEqual(1, code)
        self.assertIn("is laid into the whole game", said)

    def test_the_first_real_piece_of_a_game_gets_it_without_a_question(self):
        shutil.rmtree(self.game)
        write(self.game, dict(OLD, **{"game.json": '{"slug": "pong"}', "tickets/T-0001.md": TICKET % ("T-0001", "done", "sketch", ""),
                                      "tickets/T-0002.md": TICKET % ("T-0002", "ready", "code", ""), "tickets/T-0003.md": TICKET % ("T-0003", "ready", "code", "")}))
        self.keep("Only a sketch until now")
        self.assertEqual(0, self.tool("create", "T-0002")[0])
        copy = self.root / "games/.worktrees/pong-T-0002/games/pong"
        self.assertEqual(NEW["Assets/Game/InputSource.cs"], self.read("Assets/Game/InputSource.cs", copy))
        self.assertNotIn("qa, first", self.read("tickets/T-0002.md", copy))
        self.quietly(ticket.main, ["move", "--project-dir", str(self.game), "T-0002", "building"])
        self.keep("It is being built")
        self.assertEqual(0, self.tool("create", "T-0003")[0])
        self.assertFalse((self.root / "games/.worktrees/pong-T-0003/games/pong/Assets/Game/Frame.cs").exists())


if __name__ == "__main__":
    unittest.main()
