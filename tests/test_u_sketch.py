"""Tests for the first sketch of a game: its ticket, its copy, the stand-ins that try it (tools/sketch.py; C1, C12)."""
import contextlib
import functools
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "tests"))

from studio_case import Base, a_run, on_the_page  # noqa: E402
from test_a_worktree import Repos, write  # noqa: E402
from test_rr_now import BLACK, LOOK_ANEW, painted  # noqa: E402
import drafts  # noqa: E402
import factory_common as fc  # noqa: E402
import godot_names  # noqa: E402
import godot_run  # noqa: E402
import letters  # noqa: E402
import question  # noqa: E402
import records  # noqa: E402
import running  # noqa: E402
import sketch  # noqa: E402
import studio_events  # noqa: E402
import studio_view  # noqa: E402
import ticket  # noqa: E402
import wish  # noqa: E402
import worktree  # noqa: E402

CONCEPT = "# Concept\n\n## Hook\n%s\n\n## Core loop\nFly and gather.\n"
KIT = {"AWAY.txt": "Assets/Game/View.cs\r\n\r\nAssets/Tests\r\nAssets/not-there.cs\r\n",
       "Assets/Sim/World.cs": "class World { }  // of the sketch\n"}
# The smallest rules that the runner can play: each hand is done after a number of ticks of its own, and the clumsy one loses.
RULES = {name: (REPO / "templates/godot-game/Assets/Sim" / name).read_text(encoding="utf-8") for name in (
    "Command.cs", "ISimulation.cs", "Rng.cs", "StateWriter.cs", "Tape.cs", "Tuning.cs", "World.cs")}
RULES["GameFactory.cs"] = """namespace Game.Sim { public static class GameFactory {
    public static World CreateWorld(int seed) { return new World(seed, new Dot()); }
    public static World CreateWorld(int seed, Tuning tuning) { return CreateWorld(seed); } } }"""
RULES["Dot.cs"] = """using System.Collections.Generic;
namespace Game.Sim { public sealed class Dot : ISimulation {
    public int Went, Tired; public bool Over; public int Rounds;
    public void Start(Rng rng) { }
    public void Step(IReadOnlyList<Command> commands, Rng rng) {
        System.Console.WriteLine("heard by nobody"); System.Console.Write("and in the way");
        foreach (Command c in commands) { if (c.Action == "again" && Over) { Went = Tired = 0; Over = false; Rounds++; return; } if (c.Action == "go") Went++; }
        if (!Over) { Tired++; Over = Went >= 60 || Tired >= 200; } }
    public void Write(StateWriter w) { w.Int("went", Went); }
    public string Validate() { return null; } } }"""
RULES["StandIn.cs"] = """using System.Collections.Generic;
namespace Game.Sim { public static class StandIn {
    public static void Play(ISimulation game, int tick, int hand, Rng chance, List<Command> doing) {
        if (tick == 7 && System.Environment.GetEnvironmentVariable("DOT_STOPS") != null)
            throw new System.Exception("no way");
        if (System.Environment.GetEnvironmentVariable("DOT_CHEATS") != null && tick == 20) ((Dot)game).Went += 5;
        while (System.Environment.GetEnvironmentVariable("DOT_HANGS") != null) { }
        if (tick % (hand == 0 ? 6 : 3 - hand) == 0) doing.Add(new Command(1, "go", 1)); }
    public static bool Over(ISimulation game) { return ((Dot)game).Over; }
    public static bool Won(ISimulation game) { return ((Dot)game).Went >= 60; }
    public static int Points(ISimulation game) { return ((Dot)game).Went; } } }"""


WHOLE = "\x89PNG\r\n\x1a\n and IEND\xaeB`\x82".encode("latin-1")


def pictures(copy, **its):
    """Lay what a picture of the game leaves in the copy: pictures(copy, look=WHOLE, film=...)."""
    (copy / ".studio").mkdir(exist_ok=True)
    for name, raw in its.items():
        (copy / ".studio" / (name + (".webp" if name == "film" else ".png"))).write_bytes(raw)


def said_by(do, *words):
    """(exit code, all that was printed) of a tool."""
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        code = do(list(map(str, words)))
    return code, said.getvalue()


class Sketches(Base):
    def ticket(self, number, kind="sketch", stage="ready"):
        tid = "T-%04d" % number
        (self.game / "tickets" / (tid + ".md")).write_text("---\nid: %s\ntitle: x\nstage: %s\nkind: %s\n---\n" % (tid, stage, kind), encoding="utf-8")
        return tid

    def copy(self, tid, inside=""):
        copy = self.game.parent / ".worktrees" / ("demo-" + tid) / inside
        copy.mkdir(parents=True)
        (copy / "game.json").write_text('{"slug": "demo"}', encoding="utf-8")
        return copy


class WhichTests(Sketches):
    def test_the_sketch_of_a_game_is_the_newest_that_is_done_and_whose_copy_is_there(self):
        self.assertIsNone(sketch.of(self.game))
        self.ticket(1, stage="done"), self.ticket(2, stage="done"), self.ticket(3, stage="done"), self.ticket(4, "code", "done")
        first, second = self.copy("T-0001"), self.copy("T-0002", "g/demo")
        self.copy("T-0004")
        self.assertEqual({"ticket": "T-0002", "copy": second, "done": ""}, sketch.of(self.game))
        shutil.rmtree(second)
        self.assertEqual(first, sketch.of(self.game)["copy"])
        self.ticket(1, stage="building")
        self.assertIsNone(sketch.of(self.game))

    def test_one_is_being_made_from_ready_to_review(self):
        for stage, there in (("backlog", False), ("ready", True), ("building", True), ("review", True), ("done", False), ("blocked", False)):
            self.ticket(1, stage=stage)
            self.assertEqual({"ticket": "T-0001", "stage": stage, "since": ""} if there else None, sketch.making(self.game), stage)
        self.ticket(1, "code", "building")
        self.assertIsNone(sketch.making(self.game))

    def test_an_older_recording_goes_also_when_a_program_has_it_open_for_a_moment(self):
        write(self.game, {"Assets/Sim/World.cs": "", sketch.ROUND: "{}"})
        unlink, refused = Path.unlink, [PermissionError(13, "in use")]

        def once(path, *words, **more):
            if path.name == "round.json" and refused:
                raise refused.pop()
            return unlink(path, *words, **more)
        with mock.patch.object(Path, "unlink", once), mock.patch.object(sketch, "_built", side_effect=sketch.Wrong("not today")):
            self.assertEqual((1, "PROBLEM: not today\n"), said_by(sketch.main, "try", self.game))
        self.assertFalse((self.game / sketch.ROUND).exists())

    def test_a_recording_that_goes_another_way_goes_also_when_a_program_looks_at_it(self):
        write(self.game, {"Assets/Sim/World.cs": ""})
        unlink, refused = Path.unlink, [PermissionError(13, "in use")]
        said = "".join("round %d 60 %d 1\n" % (hand, hand > 0) for hand in (0, 1, 2)) + "replay no\n"

        def played(*_, **__):
            write(self.game, {sketch.ROUND: "{}"})
            return mock.Mock(out=said, err="", code=0)

        def once(path, *words, **more):
            if path.name == "round.json" and path.exists() and refused:
                raise refused.pop()
            return unlink(path, *words, **more)
        with mock.patch.object(Path, "unlink", once), mock.patch.object(sketch, "_built"), mock.patch.object(sketch.godot_run, "run", played):
            code, words = said_by(sketch.main, "try", self.game)
        self.assertEqual((1, [], False), (code, refused, (self.game / sketch.ROUND).exists()))
        self.assertIn("goes another way", words)

    def test_the_command_line_makes_no_ticket_of_this_kind(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            ticket.main(["new", "--project-dir", str(self.game), "--title", "x", "--kind", "sketch"])
        self.assertEqual([], list((self.game / "tickets").iterdir()))


class TicketTests(Sketches):
    def setUp(self):
        super().setUp()
        (self.game / "docs" / "concept.md").write_text(CONCEPT % "A bee before the rain", encoding="utf-8")

    def new(self):
        return said_by(sketch.main, "new", "--project-dir", self.game)

    def refused(self, *words):
        before = sorted(self.game.rglob("*"))
        code, said = self.new()
        self.assertEqual((1, before), (code, sorted(self.game.rglob("*"))), said)
        for word in words:
            self.assertIn(word, said)

    def test_new_writes_a_ticket_that_is_ready_and_says_what_is_wanted(self):
        code, said = self.new()
        self.assertEqual(0, code, said)
        meta, body = records.split_front_matter(records.read_text(self.game / "tickets" / "T-0001.md"))
        self.assertEqual(("sketch", "ready", "A first sketch to play"), (meta["kind"], meta["stage"], meta["title"]))
        self.assertEqual([], ticket.c1_problems(body))
        self.assertIn("worktree.py create", said)
        self.assertEqual("T-0001", sketch.making(self.game)["ticket"])
        self.assertTrue(sketch.making(self.game)["since"])

    def form(self, age, **words):
        """The first questions about the game, asked so many seconds ago."""
        long_ago = (datetime.now(timezone.utc) - timedelta(seconds=age)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        (self.root / "studio.json").write_text(json.dumps({"projects": [{"slug": "demo", "path": str(self.game), "title": "Demo"}]}), encoding="utf-8")
        with mock.patch.object(fc, "_now", lambda: long_ago):
            shutil.copytree(REPO / "templates" / "docs", self.game / "docs", dirs_exist_ok=True)
            yours = {"id": "yours", "label": "Your own words", "wish": wish.make("studio", "a bee that goes home\nbefore the <rain>", "new-game")}
            return question.ask("demo", {"title": "What is it? %d" % age, "about": ["demo concept"], "then": "write it down", "fields": [
                {"id": "hook", "label": "What is the game?", "into": "docs/concept.md#Hook", "suggest": "yours", "words": "may",
                 "choices": [yours, {"id": "other", "label": "A wasp"}]},
                {"id": "loop", "label": "What does one do?", "into": "docs/concept.md#Core loop", "suggest": "fly", "words": "may", "choices": [
                    {"id": "fly", "label": "Fly and gather"}, {"id": "sting", "label": "Sting a bear"}]},
                {"id": "sign", "label": "When is it no fun?", "into": "docs/kill-criteria.md#Fun test", "suggest": "x", "choices": [
                    {"id": "x", "label": "I yawn"}, {"id": "y", "label": "I sleep"}]}]},
                self.game)

    def test_nobody_answers_the_first_form_and_after_five_minutes_the_idea_alone_will_do(self):
        self.form(sketch.WAITED - 20)
        self.refused("docs/concept.md does not say yet")
        pages, age = {p: p.read_bytes() for p in (self.game / "docs").rglob("*") if p.is_file()}, running.age
        with mock.patch.object(running, "age", lambda ts: age(ts) + 40):
            code, said = self.new()
        self.assertEqual(0, code, said)
        self.assertEqual(pages, {p: p.read_bytes() for p in (self.game / "docs").rglob("*") if p.is_file()}, "nothing of it is theirs")
        self.assertEqual({question.OPEN}, {q["state"] for q in question.everything().values()})
        self.assertTrue(sketch.made_alone(question.everything().values(), self.game, "T-0001"))

    def test_whoever_builds_it_hears_what_they_have_answered_since(self):
        """They come home while the sketch is being made from the idea alone. Its builder asks for the chosen picture once more before the drawing."""
        qid = self.form(sketch.WAITED + 20)
        self.assertEqual(0, self.new()[0])
        before = said_by(drafts.main, "chosen", self.game)[1]
        self.assertNotIn("have answered", before)
        on_the_page(lambda: question.answer(qid, {"hook": {"choice": "yours"}, "loop": {"choice": "sting", "words": "With a hat on"}, "sign": {"choice": "x"}}))
        said = said_by(drafts.main, "chosen", self.game)[1]
        self.assertTrue(said.startswith(before), said)
        self.assertIn("Since this was begun they have answered what their game is.", said)
        for theirs in ("Sting a bear", "With a hat on"):
            self.assertIn("\n| ", said[:said.index(theirs)])
        question.write(qid)  # also when the pages hold it already
        self.assertIn("Sting a bear", said_by(drafts.main, "chosen", self.game)[1])
        with mock.patch.object(sketch, "making", lambda game: None):
            self.assertEqual(before, said_by(drafts.main, "chosen", self.game)[1], "nobody builds it any more")

    def test_an_answer_that_nobody_has_written_down_yet_goes_first(self):
        qid = self.form(sketch.WAITED + 20)
        on_the_page(lambda: question.answer(qid, {"hook": {"choice": "yours"}, "loop": {"choice": "sting"}, "sign": {"choice": "x"}}))
        self.refused("docs/concept.md does not say yet")
        self.assertIn("Sting a bear", said_by(sketch.main, "idea", "--project-dir", self.game)[1])
        question.write(qid)
        self.assertEqual(0, self.new()[0])
        self.assertFalse(sketch.made_alone(question.everything().values(), self.game, "T-0001"), "it was made with their answers")

    def test_what_they_have_answered_goes_before_what_is_suggested_for_the_rest(self):
        qid = self.form(sketch.WAITED + 20)
        on_the_page(lambda: question.answer(qid, {"hook": {"choice": "other"}, "loop": {"words": "I don't know"}, "sign": {"choice": "x"}}))
        question.write(qid, ["loop"])
        question.close(qid, "done")
        question.ask("demo", {"title": "One thing more", "about": ["demo core-loop"], "then": "write it down", "fields": [
            {"id": "loop", "label": "What does one do?", "into": "docs/concept.md#Core loop", "suggest": "fly", "words": "may", "choices": [
                {"id": "fly", "label": "Fly and gather"}, {"id": "sting", "label": "Sting a bear"}]}]}, self.game)
        said = said_by(sketch.main, "idea", "--project-dir", self.game)[1]
        self.assertLess(said.index("A wasp"), said.index("- What does one do? Fly and gather"))
        for wrong in ("Nobody has answered", sketch.ALONE):
            self.assertNotIn(wrong, said)

    def test_who_makes_something_of_the_idea_gets_their_words_and_what_is_suggested_and_says_what_it_has_assumed(self):
        self.form(sketch.WAITED + 20)
        code, said = said_by(sketch.main, "idea", "--project-dir", self.game)
        self.assertEqual(0, code)
        for piece in ("| a bee that goes home\n| before the <rain>", "- What does one do? Fly and gather", "what you have assumed", sketch.ALONE):
            self.assertIn(piece, said)
        for other in ("Sting a bear", "I yawn", "Your own words\n"):
            self.assertNotIn(other, said)

    def test_only_one_is_made_at_a_time_and_another_one_when_that_is_done(self):
        self.ticket(1, stage="building")
        self.refused("T-0001 is being made already")
        self.ticket(1, stage="done")
        self.assertEqual(0, self.new()[0])

    def test_two_at_once_write_one_ticket(self):
        real, others = ticket.new_ticket, []

        def meanwhile(*words, **more):
            if not others:
                others.append(None)
                others[0] = self.new()
            return real(*words, **more)
        with mock.patch.object(ticket, "new_ticket", meanwhile), mock.patch.object(records, "LOCK_WAIT", 0):
            self.assertEqual(0, self.new()[0])
        self.assertEqual((1, ["T-0001.md"]), (others[0][0], [p.name for p in (self.game / "tickets").iterdir()]), others)

    def test_there_is_none_before_the_pages_say_what_the_game_is(self):
        (self.game / "docs" / "concept.md").write_text(CONCEPT % "<!-- One sentence. -->", encoding="utf-8")
        self.refused("docs/concept.md does not say yet")
        (self.game / "docs" / "concept.md").unlink()
        self.refused("docs/concept.md does not say yet")

    def test_there_is_none_once_the_game_itself_was_begun(self):
        for stage in ("building", "review", "qa", "done"):
            self.ticket(1, "code", stage)
            self.refused("T-0001 was begun already")
        self.ticket(1, "code", "ready")
        self.assertEqual(0, self.new()[0])

    def test_the_builder_begins_none(self):
        with mock.patch.dict(os.environ, STUDIO_ROLE="builder"), self.assertRaisesRegex(SystemExit, "C3"):
            self.new()

    def test_a_studio_that_works_by_itself_builds_a_sketch_before_the_yes_to_the_plan_and_nothing_else(self):
        self.new()
        self.ticket(2, "code")
        (self.game / "tickets" / "T-0002.md").write_text((self.game / "tickets" / "T-0001.md").read_text(encoding="utf-8").replace(
            "T-0001", "T-0002").replace("kind: sketch", "kind: code"), encoding="utf-8")
        with a_run():
            self.assertEqual(0, said_by(ticket.main, "move", "--project-dir", self.game, "T-0001", "building")[0])
            code, said = said_by(ticket.main, "move", "--project-dir", self.game, "T-0002", "building")
        self.assertEqual((1, True), (code, "C19" in said), said)


class CopyTests(Repos):
    def setUp(self):
        super().setUp()
        write(self.root / "templates" / "sketch", KIT)
        write(self.game, {"docs/concept.md": CONCEPT % "A bee before the rain"})
        self.commit()
        self.assertEqual(0, said_by(sketch.main, "new", "--project-dir", self.game)[0])
        self.commit()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")

    def made(self, more=()):
        self.yes("create", "T-0003")
        copy = self.copy_of("T-0003")
        write(copy, {"Assets/Game/SketchView.cs": "class SketchView { }\n", **dict(more)})
        self.move("T-0003", "building")
        self.yes("save", "T-0003", "-m", "The view", role="builder")
        self.move("T-0003", "review")
        return copy

    def done(self):
        return said_by(ticket.main, "move", "--project-dir", self.game, "T-0003", "done")

    def test_the_copy_of_a_sketch_begins_as_the_small_game_and_that_is_saved_by_the_studio(self):
        self.yes("create", "T-0003")
        copy = self.copy_of("T-0003")
        self.assertIn("of the sketch", (copy / "Assets/Sim/World.cs").read_text(encoding="utf-8"))
        for gone in ("Assets/Game/View.cs", "Assets/Game/View.cs.uid", "Assets/Tests"):
            self.assertFalse((copy / gone).exists(), gone)
        self.assertTrue((copy / "Assets/ball.png").is_file())
        self.assertEqual("", self.git("status", "--porcelain", at=copy))
        self.assertIn("Studio-Role: system", self.git("log", "-1", "--format=%B", at=copy))
        write(copy, {"Assets/Game/SketchView.cs": "class SketchView { }\n"})
        self.assertIn("1 file:", self.yes("save", "T-0003", "-m", "The view", role="builder"))

    def test_the_small_game_shows_what_its_page_asks_for(self):
        """Its builder reads this view and nothing else, and writes as it is written there."""
        view, rules = ((REPO / "templates/sketch/Assets" / name).read_text(encoding="utf-8") for name in ("Game/SketchView.cs", "Sim/Sketch.cs"))
        for shown in ("Frame.Wear(new Color(", "Sounds.Sing(", "_best = Best.Take(g.Points)", '"Best " + Best.Score'):
            self.assertIn(shown, view)
        self.assertNotRegex(rules, r'"best"|\bBest\s*[,;=]', "one best score, kept in one place")

    def test_a_game_that_began_before_there_were_pictures_can_draw_them_in_its_sketch(self):
        project = "<Project Sdk=\"Godot.NET.Sdk/4.8.0\">\n</Project>\n"
        write(self.root / "templates" / "godot-game", {name: (REPO / "templates/godot-game" / name).read_text(encoding="utf-8") for name in (
            "Game.csproj", "Assets/ORIGINS.txt", "Assets/Game/Art.cs", "Assets/Game/Art.cs.uid", "Assets/Sim/Talk.cs", "Assets/Sim/Talk.cs.uid")})
        write(self.root / "templates" / "godot-game", {"Assets/Game/View.cs": "goes away\n", "Assets/Game/Boot.cs": "of the template\n",
                                                       "Assets/Game/Kit/Words.cs": "of the template\n", "Assets/Game/Kit/Words.cs.uid": "uid://a\n"})
        write(self.game, {"Game.csproj": project, "Assets/Game/Boot.cs": "an older one\n", "Assets/Game/Kit/Words.cs": "an older one\n",
                          "Assets/Game/Mine.cs": "its own\n"})
        self.commit()
        self.yes("create", "T-0003")
        copy = self.copy_of("T-0003")
        self.assertTrue((copy / "Assets/Game/Art.cs").is_file(), "the helpers of a sketch draw with it")
        its = (copy / "Game.csproj").read_text(encoding="utf-8")
        self.assertIn("Assets/Art/*.svg", its)
        self.assertTrue((copy / "Assets/Sim/Talk.cs").is_file() and its.count('LogicalName="Text/Talk"') == 1 and its.rstrip().endswith("</Project>"), its)
        self.assertEqual(1, its.count('LogicalName="Art/words.ttf"'), its)
        its = {name: (copy / "Assets/Game" / name).read_text(encoding="utf-8") for name in ("Boot.cs", "Kit/Words.cs", "Kit/Words.cs.uid", "Mine.cs")}
        self.assertEqual({"Boot.cs": "of the template\n", "Kit/Words.cs": "of the template\n", "Kit/Words.cs.uid": "uid://a\n", "Mine.cs": "its own\n"}, its)
        self.assertEqual("an older one\n", (self.game / "Assets/Game/Boot.cs").read_text(encoding="utf-8"), "the game itself stays as it is")
        self.assertFalse((copy / "Assets/Game/View.cs").exists(), "what AWAY.txt names comes back from the template")
        self.assertEqual("", self.git("status", "--porcelain", at=copy))
        self.assertEqual((project, False), ((self.game / "Game.csproj").read_text(encoding="utf-8"), (self.game / "Assets/Game/Art.cs").exists()))
        self.assertTrue(letters.lay(copy, "round"))  # as `drafts.py chosen` does for its builder, who may not change Game.csproj
        self.yes("save", "T-0003", "-m", "The letters of the picture", role="builder")

    def test_the_copy_of_any_other_ticket_is_the_game_as_it_is(self):
        self.yes("create", "T-0001")
        self.assertTrue((self.copy_of("T-0001") / "Assets/Tests/BootTest.cs").is_file())
        self.assertFalse((self.copy_of("T-0001") / "Assets/Game/Kit").exists())

    def test_when_nothing_can_be_laid_over_it_no_half_copy_stays(self):
        away = self.root / "templates/sketch/AWAY.txt"
        for path in ("../blocks", "Assets/../../blocks/game.json", str(self.root / "studio.json"), "C:/x", "Assets\\Game", "."):
            write(away.parent, {"AWAY.txt": path})
            self.no("create", "T-0003", says="which is no path in the game")
            self.assertFalse(self.copy_of("T-0003").exists(), path)
        away.unlink()
        self.no("create", "T-0003", says="could not be laid over it")
        shutil.rmtree(away.parent)
        self.no("create", "T-0003", says="is not there")
        self.assertEqual("", self.git("branch", "--list", "ticket/*"))
        write(away.parent, KIT)
        self.yes("create", "T-0003")

    def test_a_program_that_has_a_file_open_for_half_a_second_does_not_stop_it(self):
        """On Windows, such as one that looks for viruses in what git has just written. World.cs is written over and not taken away."""
        rmtree, unlink, copy2, met = shutil.rmtree, Path.unlink, shutil.copy2, {}

        def held(real, at, *words, **more):
            path = Path(words[at])
            if ".worktrees" in str(path) and path.name in ("Tests", "View.cs", "World.cs") and time.monotonic() < met.setdefault(path.name, time.monotonic() + 0.5):
                if not more.get("ignore_errors"):
                    raise PermissionError(13, "in use")
                return None
            return real(*words, **more)
        with mock.patch.object(shutil, "rmtree", functools.partial(held, rmtree, 0)), \
                mock.patch.object(shutil, "copy2", functools.partial(held, copy2, 1)), \
                mock.patch.object(Path, "unlink", lambda path, *a, **b: held(unlink, 0, path, *a, **b)):
            self.yes("create", "T-0003")
        self.assertEqual({"Tests", "View.cs", "World.cs"}, set(met))
        for gone in ("Assets/Game/View.cs", "Assets/Tests"):
            self.assertFalse((self.copy_of("T-0003") / gone).exists(), gone)
        self.assertIn("of the sketch", (self.copy_of("T-0003") / "Assets/Sim/World.cs").read_text(encoding="utf-8"))

    def test_it_is_done_when_all_is_saved_and_a_picture_of_it_is_there_and_nobody_waits_for_its_film(self):
        """A film takes longer than the whole sketch where no graphics card draws it, and nobody needs it to play."""
        copy = self.made()
        code, said = self.done()
        self.assertEqual((1, True), (code, "no picture of it is there" in said), said)
        pictures(copy, look=WHOLE)
        write(copy, {"Assets/Game/New.cs": "x\n"})
        code, said = self.done()
        self.assertEqual((1, True), (code, "is saved" in said), said)
        self.yes("save", "T-0003", "-m", "More")
        later = (copy / ".studio/look.png").stat().st_mtime + 60
        os.utime(copy / "Assets/Game/New.cs", (later, later))
        code, said = self.done()
        self.assertEqual((1, True, True), (code, "Assets/Game/New.cs was changed after its picture" in said, "sketch.py try" in said), said)
        os.utime(copy / ".studio/look.png", (later, later))  # whoever has seen it as it is needs no other proof
        with mock.patch.dict(os.environ, STUDIO_ROLE="builder"):
            self.assertIn("BLOCKED [C12]", self.done()[1])
        self.assertIsNone(sketch.of(self.game))
        self.assertEqual(0, self.done()[0])
        there = sketch.of(self.game)
        self.assertEqual(("T-0003", copy), (there["ticket"], there["copy"]))
        self.assertTrue(there["done"])
        self.assertIn("T-0003 is there to be played: ", said_by(sketch.main, "show", "--project-dir", self.game)[1])
        self.assertEqual([], studio_view._sketch(self.game, [])["numbers"])
        write(copy, {".studio/tried.json": '{"numbers": [{"name": "speed", "words": "How fast the dot runs", "was": 5200, "now": 6000}]}'})
        self.assertIn("- speed: 6000, and not 5200 (How fast the dot runs)", said_by(sketch.main, "show", "--project-dir", self.game)[1])
        self.assertEqual([6000], [n["now"] for n in studio_view._sketch(self.game, [])["numbers"]])

    def stands(self, copy, name, later):
        """This file of the copy was written so many seconds after its picture."""
        at = (copy / ".studio/look.png").stat().st_mtime + later
        (copy / name).parent.mkdir(parents=True, exist_ok=True)
        (copy / name).touch()
        os.utime(copy / name, (at, at))

    def test_one_that_was_changed_after_its_picture_is_played_at_once_and_a_new_one_is_made_behind_it(self):
        """Without a graphics card the new picture of one that had been mended took ten minutes, and the person could not play it meanwhile. That it builds and can
        be played to its end is known without one."""
        copy = self.made({"Assets/Game/Words.cs": "class Words { }\n"})  # that one stays as it is
        pictures(copy, look=painted(), film=WHOLE)

        def asked():
            code, said = self.done()
            self.assertEqual((1, True), (code, "was changed after its picture" in said), said)
            worktree.look_anew.assert_not_called()
            return ["dotnet build" in said, "sketch.py try" in said]
        self.stands(copy, "Assets/Game/SketchView.cs", 60)
        self.stands(copy, "Assets/Sim/World.cs", 50)
        self.assertEqual([True, True], asked(), "nobody knows whether it builds, or whether one comes to its end")
        self.stands(copy, godot_names.BUILT, 40)
        self.assertEqual([True, True], asked(), "that was built before the last change")
        self.stands(copy, godot_names.BUILT, 61)
        self.assertEqual([False, True], asked())
        self.stands(copy, sketch.ROUND, 49)
        self.assertEqual([False, True], asked(), "they have played other rules")
        self.stands(copy, sketch.ROUND, 51)
        code, said = self.done()
        self.assertEqual((0, True, True), (code, "from before its last change" in said, "nobody waits for it" in said), said)
        worktree.look_anew.assert_called_once_with(copy)
        its = studio_view._sketch(self.game, [])
        self.assertEqual((True, True), (its["older"], its["at"] < its["since"]), "the page says from when its picture is")
        soon = time.time() + 60
        os.utime(copy / ".studio/look.png", (soon, soon))
        self.assertNotIn("older", studio_view._sketch(self.game, []), "the new one is there")

    def test_no_new_picture_is_promised_on_a_computer_without_godot(self):
        copy = self.made()
        pictures(copy, look=painted())
        for name, later in (("Assets/Game/SketchView.cs", 60), (godot_names.BUILT, 61), (sketch.ROUND, 61)):
            self.stands(copy, name, later)
        with mock.patch.dict(os.environ, GODOT_BIN="none"):
            code, said = self.done()
        self.assertEqual((0, True, False), (code, "from before its last change" in said, "nobody waits for it" in said), said)
        worktree.look_anew.assert_not_called()

    def test_a_copy_that_was_laid_out_later_than_its_picture_was_not_changed_by_that(self):
        """On a second computer all files are as new as their way there (tools/carry.py), and the picture keeps its time."""
        copy = self.made()
        pictures(copy, look=painted())
        for path in (copy / "Assets").rglob("*"):
            self.stands(copy, path.relative_to(copy), 60) if path.is_file() else None
        code, said = self.done()
        self.assertEqual((1, False, True), (code, "was changed after its picture" in said, "dotnet build" in said), said)
        for name in (godot_names.BUILT, sketch.ROUND):
            self.stands(copy, name, 61)
        self.assertEqual(0, self.done()[0])
        self.assertNotIn("older", studio_view._sketch(self.game, []))
        worktree.look_anew.assert_called_once_with(copy)

    def test_one_moment_of_a_picture_that_never_came_to_its_end_is_enough_and_an_empty_picture_is_none(self):
        copy = self.made()
        pictures(copy, look=BLACK)
        code, said = self.done()
        self.assertEqual((1, True), (code, "there is nothing to see on" in said), said)
        write(copy / godot_run.KEPT / "abc", {"1.png": ""})
        (copy / godot_run.KEPT / "abc/400.png").write_bytes(painted())
        self.assertEqual(0, self.done()[0])
        self.assertEqual(painted(), (copy / ".studio/look.png").read_bytes(), "the page shows that one")
        worktree.look_anew.assert_called_once_with(copy)

    def test_the_new_picture_of_a_sketch_shows_the_round_that_its_stand_in_has_played(self):
        copy = self.made()
        write(copy, {"Assets/Sim/Sketch.cs": "class Sketch { }\n"})
        with mock.patch.object(fc, "on_its_own") as begun:
            LOOK_ANEW(copy)
        self.assertEqual(["picture", str(copy), "--tape", str(copy / sketch.ROUND)], [str(word) for word in begun.call_args[0][0][1:]])

    def test_a_picture_or_a_film_that_was_cut_off_in_the_middle_never_counts(self):
        copy = self.made()
        for its in (dict(look=WHOLE[:-4], film=WHOLE), dict(look=WHOLE, film=WHOLE[:-4]), dict(look=b"", film=WHOLE)):
            pictures(copy, **its)
            code, said = self.done()
            self.assertEqual((1, True), (code, "was cut off in the middle" in said), said)
        pictures(copy, film=WHOLE, look=WHOLE)
        self.assertEqual(0, self.done()[0])

    def test_what_its_builder_had_to_choose_is_read_line_by_line_and_comes_to_the_page(self):
        copy = self.made()
        self.assertEqual([], sketch.assumed(copy))
        write(copy, {sketch.ASSUMED: "\ufeff- A round  ends after a minute.\r\n\r\n* The mouse <b>steers</b>.\n" + "More.\n" * 9})
        self.assertEqual(["A round ends after a minute.", "The mouse <b>steers</b>.", "More.", "More.", "More."], sketch.assumed(copy))
        self.assertEqual([], studio_view._sketch(self.game, [])["assumed"], "while it is made nobody can play it")
        pictures(copy, look=WHOLE)
        self.yes("save", "T-0003", "-m", "More")
        self.assertEqual(0, self.done()[0])
        self.assertEqual("A round ends after a minute.", studio_view._sketch(self.game, [])["assumed"][0])
        order = (REPO / ".claude/skills/build/sketch.md").read_text(encoding="utf-8")
        self.assertIn("`<copy>/%s`" % sketch.ASSUMED, order)
        self.assertLess(len(order), 6000)

    def test_it_never_lands_and_no_ticket_begins_on_it(self):
        self.made()
        for words in (("update", "T-0003"), ("verify", "T-0003"), ("land", "T-0003"), ("create", "T-0001", "--after", "T-0003")):
            self.no(*words, says="never lands")
        self.assertIn("never lands", self.yes("list"))

    def test_remove_takes_the_copy_of_one_that_is_done_and_leaves_its_branch(self):
        copy = self.made()
        self.no("remove", "T-0003", says="Not landed")
        pictures(copy, look=WHOLE, film=WHOLE)
        self.assertEqual(0, self.done()[0])
        self.yes("remove", "T-0003")
        self.assertFalse(copy.exists())
        self.assertIn("ticket/pong-T-0003", self.git("branch", "--list", "ticket/*"))
        self.assertIsNone(sketch.of(self.game))
        self.assertTrue((self.game / ".studio/album/T-0003.png").is_file(), "its picture stays, the first one of the game")

    def test_a_copy_that_is_made_again_goes_on_from_its_branch_and_nothing_is_laid_over_it(self):
        copy = self.made()
        write(copy, {"Assets/Sim/World.cs": "class World { }  // the bee\n"})
        self.move("T-0003", "building")
        self.yes("save", "T-0003", "-m", "The rules", role="builder")
        self.yes("remove", "T-0003", "--force")
        self.yes("create", "T-0003")
        self.assertIn("the bee", (copy / "Assets/Sim/World.cs").read_text(encoding="utf-8"))


class NumberTests(unittest.TestCase):
    ROUNDS = {0: [(600, False, 10), (720, True, 30)], 1: [(600, True, 30)] * 2, 2: [(540, True, 50)] * 2}

    def test_the_table_says_for_each_hand_how_many_ended_how_long_they_took_who_won_and_with_what(self):
        rows = [line.split() for line in sketch.table(self.ROUNDS).splitlines()]
        self.assertEqual(["clumsy", "2/2", "10.0", "12.0", "12.0", "1/2", "10", "30", "30"], rows[1])
        self.assertEqual(["good", "2/2", "9.0", "9.0", "9.0", "2/2", "50", "50", "50"], rows[3])
        self.assertEqual(["fair", "0/1", "-", "0/1", "-"], sketch.table({1: [(None, True, 3)]}).splitlines()[1].split())

    def test_what_is_odd_is_said_and_a_sound_game_gets_no_word(self):
        self.assertEqual([], sketch.odd(self.ROUNDS))
        for rounds, words in (({0: [(9, True, 5)], 1: [(9, True, 5)], 2: [(9, True, 6)]}, "Nobody ever loses"),
                              ({0: [(9, False, 5)], 1: [(9, False, 5)], 2: [(9, False, 6)]}, "Nobody ever wins"),
                              ({0: [(9, False, 5)], 1: [(9, True, 5)], 2: [(9, False, 5)]}, "skill does not count"),
                              ({0: [(9, False, 5)], 1: [(None, True, 5)], 2: [(9, True, 5)]}, "1 of 3 rounds had no end")):
            self.assertEqual([True], [words in one for one in sketch.odd(rounds)], rounds)

    def test_skill_counts_when_it_brings_points_or_wins(self):
        """In the breakfast race the good one had 55 points and the clumsy one 13, but won 16 rounds and not 17, and it was sent back twice."""
        for clumsy, good in (([(9, True, 13)] * 17 + [(9, False, 6)] * 3, [(9, True, 55)] * 16 + [(9, False, 4)] * 4),
                             ([(9, True, 5), (9, False, 5)], [(9, True, 5)] * 2)):
            self.assertEqual([], sketch.odd({0: clumsy, 1: [(9, True, 30)], 2: good}))
        said = sketch.odd({0: [(9, True, 13)] * 20, 1: [(9, True, 30)], 2: [(9, False, 14)] * 20})
        self.assertEqual([True], ["does not do better" in one for one in said], "one point more does not make up for twenty rounds")


class BusyTests(unittest.TestCase):
    def test_on_a_full_computer_the_rules_get_the_time_they_need_and_the_agent_waits_for_them(self):
        """Seven minutes were needed there. After three each try gave up, and the next one was no quicker."""
        order = (REPO / ".claude/skills/build/sketch.md").read_text(encoding="utf-8")
        waits = re.search(r"`python tools/sketch.py try <copy>` \(`timeout: (\d+)`\)", order)
        self.assertLess(7 * 60, sketch.BUILD_LIMIT)
        self.assertLessEqual(sketch.BUILD_LIMIT + sketch.PLAY_LIMIT, int(waits[1]) // 1000 if waits else 120)


@unittest.skipUnless(shutil.which("dotnet"), "dotnet is not installed")
class TryTests(Base):
    def tried(self):
        return [(e["project"], e["ticket"]) for e in studio_events.read_events() if e["type"] == "ticket.tried"]

    def test_the_stand_ins_play_a_round_is_recorded_and_what_is_wrong_is_said(self):
        """One test, for the build takes seconds."""
        game = self.tmp / "own games; 100% (1)" / ".worktrees" / "dot-T-0001" / "dot"  # each of these signs means something to the one who builds
        write(game, {"game.json": '{"slug": "dot"}', sketch.ASSUMED: "It is night.\n", **{"Assets/Sim/" + name: text for name, text in RULES.items()}})
        code, said = said_by(sketch.main, "try", game)
        self.assertEqual(0, code, said)
        self.assertEqual([["clumsy", "20/20", "3.3", "3.3", "3.3", "0/20"], ["fair", "20/20", "2.0", "2.0", "2.0", "20/20"], ["good", "20/20", "1.0", "1.0", "1.0", "20/20"]],
                         [line.split()[:6] for line in said.splitlines()[1:4]])
        self.assertNotIn("LOOK AT THIS", said)
        self.assertEqual([("dot", "T-0001")], self.tried(), "the plan can be begun now")
        self.assertEqual(["Assets", "game.json"], sorted(p.name for p in game.iterdir() if p.name != ".studio"))
        tape = records.read_json(game / ".studio" / "round.json")[0]
        again = [row[0] for row in tape["commands"] if row[2] == "again"]
        self.assertEqual((1, 1), (tape["seed"], len(again)))
        self.assertTrue(119 + 100 < again[0] < tape["ticks"] - 60, (again, tape["ticks"]))

        (game / sketch.ASSUMED).unlink()
        with mock.patch.object(sketch, "BUILD_LIMIT", 0):  # nothing is built when no rule has changed
            code, said = said_by(sketch.main, "try", game)
            self.assertEqual((0, True), (code, "Assets/ASSUMED.txt is not there yet" in said), "the plan that is begun now would have to guess")
            with mock.patch.dict(os.environ, DOT_STOPS="1"):
                code, said = said_by(sketch.main, "try", game)
        self.assertRegex(said, r"clumsy stand-in \(round 1, tick 7\): Exception: no way\n  Assets/Sim/StandIn.cs line 5")
        self.assertEqual((1, False), (code, (game / ".studio" / "round.json").exists()))
        for how, limit, words in (("DOT_CHEATS", sketch.PLAY_LIMIT, "played again from its recording, goes another way"),
                                  ("DOT_HANGS", 1, "it was round 1 of the clumsy one")):
            with mock.patch.dict(os.environ, {how: "1"}), mock.patch.object(sketch, "PLAY_LIMIT", limit):
                code, said = said_by(sketch.main, "try", game)
            self.assertEqual((1, True, False), (code, words in said, (game / ".studio" / "round.json").exists()), said)
        self.assertEqual(2, len(self.tried()), "rules that stop with an error do not stand")

    def test_the_best_score_of_a_sketch_is_not_that_of_the_real_game(self):
        """Both have one title, and so one folder of the person's. The sketch counts in another way, and nobody could ever beat its 900 points."""
        project = (REPO / "templates/godot-game/SimTests/SimTests.csproj").read_text(encoding="utf-8")
        frame = re.search(r"<TargetFramework>.*?</TargetFramework>", project)[0]
        write(self.tmp / "best", {
            "Best.cs": (REPO / "templates/godot-game/Assets/Game/Best.cs").read_text(encoding="utf-8"),
            "Best.csproj": '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>%s</PropertyGroup></Project>' % frame,
            "Main.cs": """namespace Game.Runtime { class SketchView { } static class Sounds { public static bool Silent = false; } static class Settings { public static string Folder = "the person's";
    public static string Read(string name) { return ""; }
    public static void Write(string name, string text) { System.Console.Write(name + " " + text.Trim()); } }
    static class Program { static void Main() { Best.Take(900); } } }"""})
        ran = subprocess.run(["dotnet", "run", "--project", str(self.tmp / "best")], capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.assertEqual(("best-of-the-sketch.txt 900", 0), (ran.stdout, ran.returncode), ran.stderr)
        # the boot test of every game (KeepsTheBest) holds that the real one is in best.txt

    def test_the_compilers_words_are_short(self):
        rules = (self.game / "Assets" / "Sim").resolve()
        said = "\n".join(2 * ["%s(%d,5): error CS1002: ; expected [%s]" % (rules / "Bee.cs", n, self.tmp / "Runner.csproj") for n in range(12)])
        lines = sketch._errors(said, rules).splitlines()
        self.assertEqual(("  Assets/Sim/Bee.cs line 0: CS1002: ; expected", "  and 4 more", 9), (lines[0], lines[-1], len(lines)))
        said = "%s(43,79): error CS0117: 'StandIn' does not contain a definition for 'Points' [x]" % (sketch.RUNNER / "Runner.cs")
        self.assertRegex(sketch._errors(said, rules), r"^Assets/Sim/StandIn.cs has to hold this(.|\n)*\n  CS0117: 'StandIn' does not contain a definition for 'Points'$")


if __name__ == "__main__":
    unittest.main()
