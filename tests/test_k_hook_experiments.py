"""No agent writes a game's experiments/ folder or its tuning.json by hand, nobody at all writes the values
that are played in .studio/play/, and a STUDIO_ROLE that names no role is the builder.

Controls: C27 experiment contract, C16 event log (hooks/protect_tests.py). Principles: P6 humans judge what
machines can't, P3 enforce don't ask.

An experiment's records say which values won, and tuning.json holds the values the game plays
with. The person decides that, and tools/experiment.py, run by QA or the tech lead, writes both.
These tests hold that in place for every way Windows lets the same file be named.

All tests use a temp STUDIO_ROOT / STUDIO_EVENTS, so the real log is never touched.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from studio_case import REPO

import test_j_hook_failclosed as hook_tests  # (helpers only; its test classes stay there)
import factory_common as fc

OTHER_AGENTS = ("qa", "tech-lead", "producer", "designer", "reviewer", "system")


def short_name(path):
    """The 8.3 name Windows gave an existing path, or None where there is none."""
    if os.name != "nt":
        return None
    import ctypes
    buf = ctypes.create_unicode_buffer(1024)
    if not ctypes.windll.kernel32.GetShortPathNameW(str(path), buf, len(buf)):
        return None
    return buf.value if buf.value.lower() != str(path).lower() else None


class ExperimentBase(hook_tests.JudgeBase):
    def setUp(self):
        super().setUp()
        (self.game / "experiments").mkdir()
        self.record = self.game / "experiments" / "E-0001.json"
        self.tuning = self.game / "Assets" / "tuning.json"


class TuningFileTests(ExperimentBase):
    """C27: a file named tuning.json, in any folder, is not the builder's to write, and in a game it is no agent's."""

    def test_the_games_tuning_file_in_every_spelling(self):
        self.assert_blocked(self.tuning, "C27")
        for how, path in self.spellings(self.tuning).items():
            with self.subTest(how=how):
                self.assert_blocked(path, "C27")

    def test_any_folder(self):
        for path in (self.game / "tuning.json", self.game / "Assets" / "Game" / "tuning.json",
                     self.game / "Assets" / "Sim" / "Deep" / "er" / "tuning.json",
                     self.game / "bugs" / "20261225T101500Z" / "tuning.json", self.root / "tuning.json",
                     self.tmp / "nowhere" / "not-made-yet" / "tuning.json"):
            with self.subTest(path=str(path)):
                self.assert_blocked(path, "C27")

    def test_names_read_the_way_windows_reads_them(self):
        folder = str(self.tuning.parent) + os.sep
        for name in ("TUNING.JSON", "Tuning.Json", "tuning.json.", "tuning.json ", "tuning.json. . ",
                     "tuning.json::$DATA", "tuning.json:notes", "tuning.JSON .", "tuning.json\t", "tuning.json\n"):
            with self.subTest(name=name):
                self.assert_blocked(folder + name, "C27")
        self.assert_blocked(" " + folder + "tuning.json", "C27")
        self.assert_blocked("\ufeff" + folder + "tuning.json", "C27")

    def test_relative_paths_use_the_cwd(self):
        self.assert_blocked("tuning.json", "C27", cwd=self.tuning.parent)
        self.assert_blocked("Assets/tuning.json", "C27", cwd=self.game)
        self.assert_blocked("../Tuning.Json.", "C27", cwd=self.game / "Assets" / "Game")
        self.assert_blocked("Assets/Game/../tuning.json", "C27", cwd=self.game)

    @unittest.skipUnless(os.name == "nt", "8.3 names are a Windows spelling")
    def test_the_short_name_of_an_existing_file(self):
        self.tuning.write_text("{}", encoding="utf-8")
        short = short_name(self.tuning)
        if short is None:
            self.skipTest("this volume keeps no 8.3 names")
        self.assert_blocked(short, "C27")
        self.assert_blocked(os.path.join(str(self.tuning.parent), os.path.basename(short)), "C27")

    def test_the_message_names_c27_and_says_who_decides(self):
        r = self.judge(self.tuning)
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stderr.startswith("BLOCKED [C27] C27 experiment contract"), r.stderr)
        self.assertIn("tuning.json", r.stderr)
        self.assertIn("`python tools/experiment.py apply --project-dir <game> E-0001`", r.stderr)
        self.assertIn("role 'builder'", r.stderr)
        self.assertTrue(r.stderr.endswith("the person decides.\n"), r.stderr)

    def test_the_older_identity_files_keep_their_own_message(self):
        for path in (self.game / "game.json", self.root / "studio.json"):
            r = self.judge(path)
            self.assertEqual(r.returncode, 2)
            self.assertIn("BLOCKED [C3]", r.stderr)
            self.assertNotIn("experiment.py", r.stderr)
            self.assertIn("belong to the human", r.stderr)

    def test_similar_names_are_allowed(self):
        for rel in ("Assets/Game/TuningSource.cs", "Assets/Sim/Tuning.cs", "Assets/Game/tuning.json.txt",
                    "Assets/Game/tuning.jsonx", "Assets/Game/xtuning.json", "Assets/Game/tuning.json.bak",
                    "Assets/Game/tuning.cs", "Assets/Game/TuningJson.cs", "Assets/Game/my-tuning.json",
                    "Assets/Game/notes.txt:tuning.json", "Assets/Game/tuning.json/Loader.cs",
                    "Assets/levels.json", "Assets/Game/tuning"):
            with self.subTest(rel=rel):
                self.assert_allowed(self.game / rel)

    def test_no_other_agent_may_write_it_and_the_person_may(self):
        for role in OTHER_AGENTS:
            with self.subTest(role=role):
                self.assert_blocked(self.tuning, "C27", role)
                self.assert_blocked(self.game / "tuning.json", "C27", role)
        self.assert_allowed(self.tuning, "human")

    def test_the_role_is_read_without_regard_to_case_or_spaces(self):
        for role in ("Builder", "BUILDER", " builder\t"):
            with self.subTest(role=role):
                self.assertEqual(self.judge(self.tuning, role).returncode, 2)


class ExperimentsFolderTests(ExperimentBase):
    """C27: a game's experiments/ folder holds the record of what was tried and what won."""

    def test_a_record_in_every_spelling(self):
        self.assert_blocked(self.record, "C27")
        for how, path in self.spellings(self.record).items():
            with self.subTest(how=how):
                self.assert_blocked(path, "C27")

    def test_anything_under_the_folder(self):
        for rel in ("experiments/E-0001.json", "experiments/E-0002.json", "experiments/new.txt",
                    "experiments/E-0001/a.json", "experiments/E-0001/tapes/deep/er/x.json",
                    "experiments/Loader.cs", "experiments/README.md", "experiments"):
            with self.subTest(rel=rel):
                self.assert_blocked(self.game / rel, "C27")

    def test_the_folder_name_read_the_way_windows_reads_it(self):
        for rel in ("EXPERIMENTS/E-0001.json", "Experiments/E-0001.json", "experiments./E-0001.json",
                    "experiments /E-0001.json", "experiments. ./E-0001.json",
                    "experiments::$INDEX_ALLOCATION/E-0001.json", "experiments:x/E-0001.json",
                    "experiments/E-0001.json::$DATA", "experiments/sub/../E-0001.json"):
            with self.subTest(rel=rel):
                self.assert_blocked(str(self.game) + os.sep + rel.replace("/", os.sep), "C27")

    def test_relative_paths_use_the_cwd(self):
        self.assert_blocked("experiments/E-0001.json", "C27", cwd=self.game)
        self.assert_blocked("E-0001.json", "C27", cwd=self.game / "experiments")
        self.assert_blocked("../../experiments/E-0001.json", "C27", cwd=self.game / "Assets" / "Game")
        self.assert_blocked("Assets/../EXPERIMENTS./E-0001.json", "C27", cwd=self.game)

    @unittest.skipUnless(os.name == "nt", "8.3 names are a Windows spelling")
    def test_the_short_name_of_the_folder(self):
        self.record.write_text("{}", encoding="utf-8")
        short = short_name(self.game / "experiments")
        if short is None:
            self.skipTest("this volume keeps no 8.3 names")
        self.assert_blocked(os.path.join(short, "E-0001.json"), "C27")
        self.assert_blocked(os.path.join(short, "E-0009.json"), "C27")

    def test_the_message_names_c27_and_says_who_decides(self):
        r = self.judge(self.record)
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stderr.startswith("BLOCKED [C27] C27 experiment contract"), r.stderr)
        self.assertIn("experiments/", r.stderr)
        self.assertIn("`python tools/experiment.py apply --project-dir <game> E-0001`", r.stderr)
        self.assertIn("role 'builder'", r.stderr)
        self.assertTrue(r.stderr.endswith("the person decides.\n"), r.stderr)

    def test_the_older_folders_keep_their_controls(self):
        for rel, control in hook_tests.BUILDER_TARGETS + (("SimTests/Program.cs", "C5"),):
            with self.subTest(rel=rel):
                self.assert_blocked(self.game / rel, control)

    def test_only_the_first_folder_inside_the_game_is_judged(self):
        for rel in ("Assets/Game/experiments/X.cs", "Assets/Sim/Experiments/Trial.cs",
                    "Assets/experiments/a.cs", "Assets/Game/TuningSource.cs"):
            with self.subTest(rel=rel):
                self.assert_allowed(self.game / rel)

    def test_similar_names_are_allowed(self):
        for rel in ("experiments.md", "experiment/a.json", "experimentsx/a.json", "xexperiments/a.json",
                    "my.experiments/a.json", "Assets/Game/Experiments.cs", "Assets/Game/experiments"):
            with self.subTest(rel=rel):
                self.assert_allowed(self.game / rel)

    def test_where_no_game_can_be_found_the_whole_path_is_judged(self):
        self.assert_blocked(self.tmp / "nogame" / "experiments" / "E-0001.json", "C27")
        self.assert_blocked(self.tmp / "nogame" / "deeper" / "Experiments." / "x" / "a.json", "C27")

    def test_no_other_agent_may_write_there_and_the_person_may(self):
        for role in OTHER_AGENTS:
            with self.subTest(role=role):
                self.assert_blocked(self.record, "C27", role)
                self.assert_blocked(self.game / "experiments" / "E-0001" / "tapes" / "a.json", "C27", role)
        self.assert_allowed(self.record, "human")

    def test_a_game_kept_under_a_claude_folder(self):
        tree = self.tmp / ".claude" / "worktrees" / "w"
        (tree / "Assets" / "Game").mkdir(parents=True)
        (tree / "game.json").write_text((self.game / "game.json").read_text(encoding="utf-8"), encoding="utf-8")
        self.assert_blocked(tree / "experiments" / "E-0001.json", "C27")
        self.assert_blocked(tree / "Assets" / "tuning.json", "C27")
        self.assert_allowed(tree / "Assets" / "Game" / "experiments" / "X.cs")
        self.assert_allowed(tree / "Assets" / "Game" / "TuningSource.cs")


class PlayFileTests(ExperimentBase):
    """C16: the game's .studio/play/ holds the values a person plays when variants are tried. tools/experiment.py writes them,
    and nobody else: whoever plays must play what the experiment says."""

    def setUp(self):
        super().setUp()
        (self.game / ".studio" / "play").mkdir(parents=True)
        self.play = self.game / ".studio" / "play" / "E-0001-a.json"

    def test_the_play_file_in_every_spelling(self):
        for role in ("builder", "qa", "human"):
            self.assert_blocked(self.play, "C16", role)
        for how, path in self.spellings(self.play).items():
            with self.subTest(how=how):
                self.assert_blocked(path, "C16", "qa")

    def test_anything_under_the_folder(self):
        for rel in (".studio/play/E-0002-c.json", ".studio/play/notes.txt", ".studio/play/deep/er/x.json", ".studio/play",
                    ".studio/play/tuning.json", ".studio/play/game-map.json"):
            with self.subTest(rel=rel):
                self.assert_blocked(self.game / rel, "C16")
                self.assert_blocked(self.game / rel, "C16", "qa")

    def test_the_folder_name_read_the_way_windows_reads_it(self):
        for rel in (".STUDIO/play/E-0001-a.json", ".Studio/PLAY/E-0001-a.json", ".studio./play/E-0001-a.json",
                    ".studio /play/E-0001-a.json", ".studio. ./play/E-0001-a.json", ".studio::$INDEX_ALLOCATION/play/E-0001-a.json",
                    ".studio:x/play/E-0001-a.json", ".studio/play/E-0001-a.json::$DATA", ".studio/play/sub/../E-0001-a.json"):
            with self.subTest(rel=rel):
                self.assert_blocked(str(self.game) + os.sep + rel.replace("/", os.sep), "C16")
        self.assert_blocked(" " + str(self.play), "C16")
        self.assert_blocked("\ufeff" + str(self.play) + " \ufeff", "C16")

    def test_relative_paths_use_the_cwd(self):
        self.assert_blocked(".studio/play/E-0001-a.json", "C16", cwd=self.game)
        self.assert_blocked("E-0001-a.json", "C16", cwd=self.game / ".studio" / "play")
        self.assert_blocked("../../.studio./play/E-0001-a.json", "C16", cwd=self.game / "Assets" / "Game")

    @unittest.skipUnless(os.name == "nt", "8.3 names are a Windows spelling")
    def test_the_short_name_of_the_folder(self):
        self.play.write_text("{}", encoding="utf-8")
        short = short_name(self.game / ".studio")
        if short is None:
            self.skipTest("this volume keeps no 8.3 names")
        self.assert_blocked(os.path.join(short, "play", "E-0001-a.json"), "C16")

    def test_a_folder_that_is_a_junction(self):
        kept = self.game / "kept"
        kept.mkdir()
        link = self.game / ".studio"
        shutil.rmtree(link)
        if not hook_tests.junction(link, kept):
            self.skipTest("a junction cannot be made here")
        self.addCleanup(hook_tests.unlink, link)
        self.assert_blocked(self.play, "C16")
        self.assert_blocked(self.play, "C16", "qa")

    def test_the_message_names_c16_and_says_who_writes_it(self):
        r = self.judge(self.play)
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stderr.startswith("BLOCKED [C16] C16 event log"), r.stderr)
        self.assertIn(".studio/ (E-0001-a.json)", r.stderr)
        self.assertIn("the factory's tools write it", r.stderr)
        self.assertNotIn("tuning.json", r.stderr)

    def test_a_game_json_inside_it_does_not_open_it(self):
        (self.play.parent / "game.json").write_text("{}", encoding="utf-8")
        for role in ("builder", "qa"):
            self.assert_blocked(self.play, "C16", role)
            self.assert_blocked(self.play.parent / "sub" / "x.json", "C16", role)

    def test_similar_names_are_allowed(self):
        for rel in ("Assets/Game/StudioPlay.cs", "Assets/Game/play/A.cs", "Assets/Game/studio/play/A.cs", "play/a.json",
                    "studio/play/a.json", ".studios/play/a.json", "Assets/Game/notes.txt:.studio"):
            with self.subTest(rel=rel):
                self.assert_allowed(self.game / rel)


class UnknownRoleTests(ExperimentBase):
    """A STUDIO_ROLE that names no role is the builder: a misspelt role must not lift a rule."""

    UNKNOWN = ("bu ilder", "nobody", "bulder", "Builder2", "tech lead", "qa,builder", "0", "human being")

    def targets(self):
        return ((self.record, "C27"), (self.tuning, "C27"), (self.game / "docs" / "spec.md", "C3"),
                (self.game / "tests" / "a.cs", "C5"), (self.game / "game.json", "C3"))

    def test_an_unknown_role_is_held_to_the_builders_rules(self):
        for role in self.UNKNOWN:
            for path, control in self.targets():
                with self.subTest(role=role, path=str(path)):
                    self.events.unlink(missing_ok=True)
                    r = self.judge(path, role)
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertIn("BLOCKED [%s]" % control, r.stderr)
                    (event,) = self.log()
                    self.assertEqual((event["type"], event["control"], event["actor"]),
                                     ("control.blocked", control, "builder"))
                    self.assertEqual(event["data"]["studio_role"], role)
                    self.assertEqual(event["data"]["file_path"], str(path))

    def test_an_unknown_role_may_still_do_what_the_builder_may(self):
        for role in self.UNKNOWN:
            with self.subTest(role=role):
                self.assert_allowed(self.game / "Assets" / "Game" / "TuningSource.cs", role)

    def test_a_known_role_is_known_whatever_its_case_and_the_spaces_round_it(self):
        for role in ("QA ", " qa", "Qa\t", "TECH-LEAD", " Human ", "Producer", "SYSTEM"):
            for path, control in self.targets():
                with self.subTest(role=role, path=str(path)):
                    if control == "C27" and role != " Human ":  # what no agent may, and the block says who it was
                        self.events.unlink(missing_ok=True)
                        self.assertEqual(self.judge(path, role).returncode, 2)
                        (event,) = self.log()
                        self.assertEqual((event["control"], event["actor"], "studio_role" in event["data"]), ("C27", role.strip().lower(), False))
                    else:
                        self.assert_allowed(path, role)

    def test_a_role_that_is_not_set_or_is_empty_is_the_human(self):
        for role in ("", " ", "\t "):
            for path, _ in self.targets():
                with self.subTest(role=role, path=str(path)):
                    self.assert_allowed(path, role)
        env = dict(self.env)
        env.pop("STUDIO_ROLE", None)
        r = subprocess.run([sys.executable, str(REPO / "hooks" / "protect_tests.py")],
                           input=json.dumps({"tool_input": {"file_path": str(self.record)}, "cwd": str(self.game)}),
                           capture_output=True, text=True, env=env)
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_a_block_of_the_real_builder_carries_no_raw_role(self):
        for role in ("builder", " Builder "):
            self.events.unlink(missing_ok=True)
            self.assertEqual(self.judge(self.record, role).returncode, 2)
            self.assertNotIn("studio_role", self.log()[-1]["data"])
        self.events.unlink(missing_ok=True)
        self.assertEqual(self.judge(self.game / "Assets" / "Scenes" / "Boot.tscn", "qa").returncode, 2)
        self.assertNotIn("studio_role", self.log()[-1]["data"])

    def test_the_helper(self):
        for raw, role, unknown in (("bu ilder", "builder", "bu ilder"), ("nobody", "builder", "nobody"),
                                   ("QA ", "qa", None), ("", "human", None), ("  ", "human", None),
                                   ("builder", "builder", None), ("system", "system", None),
                                   (" Tech-Lead\n", "tech-lead", None)):
            with self.subTest(raw=raw), mock.patch.dict(os.environ, {"STUDIO_ROLE": raw}):
                self.assertEqual((fc.current_role(), fc.unknown_role()), (role, unknown))
        os.environ.pop("STUDIO_ROLE", None)
        self.assertEqual((fc.current_role(), fc.unknown_role()), ("human", None))

    def test_the_hook_knows_the_same_roles_when_it_reads_the_role_itself(self):
        mod = hook_tests.load_hook("protect_tests")
        self.assertEqual(tuple(mod.KNOWN_ROLES), tuple(fc.ACTORS))
        with mock.patch.object(fc, "current_role", side_effect=RuntimeError("boom")):
            for raw, role in (("bu ilder", "builder"), ("nobody", "builder"), ("QA ", "qa"), ("", "human"),
                              (" ", "human"), ("Builder ", "builder")):
                with self.subTest(raw=raw), mock.patch.dict(os.environ, {"STUDIO_ROLE": raw}):
                    self.assertEqual(mod.current_role(), role)

    def test_the_budget_event_names_the_unknown_role_too(self):
        for n in range(3):  # the cap of the test studio
            fc.emit("tool.used", "Edit", project="demo", actor="builder", ticket="T-0001")
        r = self.hook("budget_guard.py", {"hook_event_name": "PreToolUse", "tool_name": "Edit", "cwd": str(self.game)},
                      STUDIO_ROLE="nobody", STUDIO_TICKET="T-0001")
        self.assertEqual(r.returncode, 2, r.stderr)
        event = self.log()[-1]
        self.assertEqual((event["type"], event["actor"], event["data"]["studio_role"]),
                         ("budget.exceeded", "builder", "nobody"))


class ReviewFindingsTests(ExperimentBase):
    """Ways round the two rules that a review found: each is exit 2."""

    def test_whitespace_and_byte_order_marks_mixed_in_any_order(self):
        record = str(self.record)
        for path in ("\ufeff \ufeff" + record, " \ufeff \ufeff" + record, str(self.tuning) + "\ufeff \ufeff",
                     "\ufeff\t\ufeff\n \ufeff" + record + "\u3000\ufeff \ufeff\t",
                     " \ufeff " + str(self.tuning) + " \ufeff \ufeff "):
            with self.subTest(path=path):
                self.assert_blocked(path, "C27")
        self.assert_blocked("\ufeff \ufeffexperiments/E-0001.json", "C27", cwd=self.game)
        self.assert_blocked("Assets/tuning.json\ufeff \ufeff", "C27", cwd=self.game)
        self.assert_allowed("\ufeff \ufeff" + str(self.game / "Assets" / "Game" / "TuningSource.cs") + "\ufeff \ufeff")
        self.assert_allowed("\ufeff \ufeff" + record, "human")

    def plant(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "game.json").write_text('{"slug": "planted"}', encoding="utf-8")

    def test_a_game_json_inside_experiments_does_not_lift_the_rule(self):
        self.plant(self.game / "experiments")
        self.assert_blocked(self.record, "C27")
        self.assert_blocked("experiments/E-0001.json", "C27", cwd=self.game)
        self.assert_blocked("E-0001.json", "C27", cwd=self.game / "experiments")
        self.assert_blocked(self.record, "C27", "qa")
        self.assert_allowed(self.record, "human")
        r = self.judge(self.record)
        self.assertIn("may not edit experiments/", r.stderr)

    def test_nor_one_deeper_inside_it(self):
        copy = self.game / "experiments" / "E-0002" / "copy"
        self.plant(copy)
        self.assert_blocked(copy / "a.json", "C27")
        self.assert_blocked(copy / "Assets" / "Game" / "a.cs", "C27")
        self.plant(self.game / "experiments" / "E-0002")
        self.plant(self.game / "experiments")
        self.assert_blocked(copy / "a.json", "C27")
        self.assert_blocked(copy / "a.json", "C27", "tech-lead")
        self.assert_allowed(copy / "a.json", "human")

    def test_a_game_that_lives_under_a_folder_named_experiments(self):
        """No game.json above it: its source is the builder's, its own experiments/ is not."""
        home = self.tmp / "shelf" / "experiments" / "mygame"
        (home / "Assets" / "Game").mkdir(parents=True)
        (home / "game.json").write_text('{"slug": "mygame"}', encoding="utf-8")
        self.assert_allowed(home / "Assets" / "Game" / "a.cs")
        self.assert_allowed(home / "Assets" / "Game" / "TuningSource.cs")
        self.assert_blocked(home / "experiments" / "E-0001.json", "C27")
        self.assert_blocked(home / "Assets" / "tuning.json", "C27")

    def test_an_experiments_folder_that_is_a_junction(self):
        kept = self.game / "trials"
        kept.mkdir()
        (self.game / "experiments").rmdir()
        if not hook_tests.junction(self.game / "experiments", kept):
            self.skipTest("a junction cannot be made here")
        self.addCleanup(hook_tests.unlink, self.game / "experiments")
        self.assert_blocked(self.record, "C27")
        self.assert_blocked(self.game / "experiments" / "E-0001" / "a.json", "C27")
        self.assert_blocked("experiments/E-0001.json", "C27", cwd=self.game)
        self.assert_blocked("../../experiments/E-0001.json", "C27", cwd=self.game / "Assets" / "Game")
        self.assert_blocked(self.record, "C27", "qa")
        self.assert_allowed(self.record, "human")
        self.assert_allowed(kept / "E-0001.json")  # by its own name the folder is not protected

    def both(self, tool_input, role="builder"):
        self.events.unlink(missing_ok=True)
        return self.hook("protect_tests.py", {"hook_event_name": "PreToolUse", "tool_name": "NotebookEdit",
                         "tool_input": tool_input, "cwd": str(self.game)}, STUDIO_ROLE=role)

    def test_every_path_field_is_judged(self):
        fine = str(self.game / "Assets" / "Game" / "X.cs")
        for name, tool_input in (
                ("file_path fine, notebook_path not", {"file_path": fine, "notebook_path": str(self.record)}),
                ("notebook_path fine, file_path not", {"file_path": str(self.record), "notebook_path": fine}),
                ("notebook_path first", {"notebook_path": str(self.tuning), "file_path": fine}),
                ("file_path is not text", {"file_path": 5, "notebook_path": str(self.record)}),
                ("file_path is empty", {"file_path": "", "notebook_path": str(self.record)}),
                ("notebook_path alone", {"notebook_path": str(self.record)})):
            with self.subTest(case=name):
                r = self.both(tool_input)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("BLOCKED [C27]", r.stderr)
                blocked = self.log()
                self.assertEqual(len(blocked), 1)
                self.assertIn(blocked[0]["data"]["file_path"], (str(self.record), str(self.tuning)))
                self.assertEqual([self.both(tool_input, role).returncode for role in ("qa", "human")], [2, 0])
        r = self.both({"file_path": fine, "notebook_path": str(self.game / "Assets" / "Game" / "Y.ipynb")})
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        r = self.both({"file_path": fine, "notebook_path": str(self.game / "Assets" / "Scenes" / "Boot.tscn")}, "qa")
        self.assertEqual(r.returncode, 2)
        self.assertIn("BLOCKED [C24]", r.stderr)

    def test_the_older_folders_message_names_them(self):
        r = self.judge(self.game / "docs" / "spec.md")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("experiment.py", r.stderr)
        far = self.judge(self.tmp / "nogame" / "tests" / "experiments" / "a.json")
        self.assertEqual(far.returncode, 2)
        self.assertIn("experiments/", far.stderr)


class ExperimentRulesFailClosedTests(ExperimentBase):
    """A block is exit 2 whatever happens to the reason, the event or the hook's helpers."""

    def setUp(self):
        super().setUp()
        self.mod = hook_tests.load_hook("protect_tests")
        lonely = self.tmp / "lonely" / "hooks"
        lonely.mkdir(parents=True)
        shutil.copy(REPO / "hooks" / "protect_tests.py", lonely / "protect_tests.py")
        self.script = lonely / "protect_tests.py"

    def run_main(self, path, role="builder", stderr=None):
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(path)}, "cwd": str(self.game)}
        err = stderr if stderr is not None else io.StringIO()
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": role}), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), \
                mock.patch.object(sys, "stderr", err):
            return self.mod.main(), err

    def targets(self):
        return (self.record, self.game / "experiments" / "E-0001" / "tapes" / "a.json", self.tuning,
                self.game / "tuning.json")

    def test_a_path_that_cannot_be_judged_is_blocked_for_every_agent(self):
        fine = self.game / "Assets" / "Game" / "TuningSource.cs"
        for name in ("decide", "judge", "located", "names"):
            for boom in (RuntimeError("boom"), OSError("disk"), RecursionError("deep")):
                with self.subTest(patched=name, raised=type(boom).__name__), \
                        mock.patch.object(self.mod, name, side_effect=boom):
                    for path in self.targets() + (fine,):
                        self.events.unlink(missing_ok=True)
                        for role in ("builder", " Builder ", "nobody"):
                            code, err = self.run_main(path, role)
                            self.assertEqual(code, 2, (str(path), role))
                            self.assertIn("BLOCKED [C5] C5/C3 test and spec protection", err.getvalue())
                            self.assertIn("could not be judged (%s)" % type(boom).__name__, err.getvalue())
                        events = self.log()
                        self.assertEqual([(e["type"], e["control"], e["actor"], e["status"]) for e in events],
                                         [("control.blocked", "C5", "builder", "blocked")] * 3)
                        self.assertEqual(events[0]["data"]["file_path"], str(path))
                        for role, code in (("qa", 2), ("system", 2), ("human", 0), ("", 0)):
                            self.assertEqual(self.run_main(path, role)[0], code, (str(path), role))

    def test_one_path_that_cannot_be_judged_blocks_though_the_other_is_fine(self):
        fine = str(self.game / "Assets" / "Game" / "X.cs")
        real = self.mod.decide

        def decide(path_str, role, cwd, of_a_ticket):
            if path_str.endswith("Odd.ipynb"):
                raise RuntimeError("boom")
            return real(path_str, role, cwd, of_a_ticket)
        for tool_input in ({"file_path": fine, "notebook_path": str(self.game / "Assets" / "Game" / "Odd.ipynb")},
                           {"file_path": str(self.game / "Assets" / "Game" / "Odd.ipynb"), "notebook_path": fine}):
            payload = {"tool_name": "NotebookEdit", "tool_input": tool_input, "cwd": str(self.game)}
            for role, want in (("builder", 2), ("qa", 2), ("human", 0)):
                with mock.patch.object(self.mod, "decide", side_effect=decide), \
                        mock.patch.dict(os.environ, {"STUDIO_ROLE": role}), \
                        mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), \
                        mock.patch.object(sys, "stderr", io.StringIO()):
                    self.assertEqual(self.mod.main(), want, (tool_input, role))

    def test_event_emission_raising_still_blocks(self):
        for boom in (RuntimeError("boom"), OSError("disk"), SystemExit(0)):
            with mock.patch.object(fc, "emit", side_effect=boom):
                for path in self.targets():
                    with self.subTest(raised=type(boom).__name__, path=str(path)):
                        code, err = self.run_main(path)
                        self.assertEqual(code, 2)
                        self.assertIn("BLOCKED [C27]", err.getvalue())
        self.assertEqual(self.log(), [])

    def test_an_event_log_that_cannot_be_written_still_blocks(self):
        """The log's place is taken by a folder, so the real writer fails on its own."""
        in_the_way = self.tmp / "taken"
        (in_the_way / "events.jsonl").mkdir(parents=True)
        for path in self.targets():
            with self.subTest(path=str(path)):
                r = self.judge(path, STUDIO_EVENTS=str(in_the_way / "events.jsonl"))
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("BLOCKED [C27]", r.stderr)
        self.assertEqual(self.judge(self.game / "Assets" / "Game" / "TuningSource.cs",
                                    STUDIO_EVENTS=str(in_the_way / "events.jsonl")).returncode, 0)

    def test_stderr_raising_still_blocks_and_still_records(self):
        class Broken(io.StringIO):
            def write(self, _text):
                raise OSError("closed pipe")
        for path in self.targets():
            with self.subTest(path=str(path)):
                self.events.unlink(missing_ok=True)
                code, _ = self.run_main(path, stderr=Broken())
                self.assertEqual(code, 2)
                self.assertEqual(self.log()[-1]["control"], "C27")

    def test_helpers_raising_still_blocks(self):
        with mock.patch.object(fc, "find_game_root", side_effect=RuntimeError("boom")), \
                mock.patch.object(fc, "current_role", side_effect=RuntimeError("boom")), \
                mock.patch.object(fc, "project_slug", side_effect=RuntimeError("boom")):
            for path in self.targets():
                with self.subTest(path=str(path)):
                    self.assertEqual([self.run_main(path, role)[0] for role in ("builder", "qa", "human")], [2, 2, 0])
            self.assertEqual(self.run_main(self.game / "Assets" / "Game" / "TuningSource.cs")[0], 0)

    def test_a_game_root_that_does_not_contain_the_file_is_not_trusted(self):
        with mock.patch.object(fc, "find_game_root", return_value=self.tmp / "some" / "other" / "game"):
            for path in self.targets():
                with self.subTest(path=str(path)):
                    self.assertEqual(self.run_main(path)[0], 2)

    def test_a_malformed_game_json_does_not_lift_the_rules(self):
        for name, raw in hook_tests.MALFORMED.items():
            with self.subTest(game_json=name):
                self.break_game_json(raw)
                for path in self.targets():
                    r = self.judge(path)
                    self.assertEqual(r.returncode, 2, (str(path), r.stderr))
                    self.assertIn("BLOCKED [C27]", r.stderr)
                self.assertEqual([self.judge(self.record, role).returncode for role in ("qa", "human")], [2, 0])

    def test_without_factory_common(self):
        def run(path, role="builder"):
            return subprocess.run([sys.executable, str(self.script)],
                                  input=json.dumps({"tool_input": {"file_path": str(path)}, "cwd": str(self.game)}),
                                  capture_output=True, text=True, env=dict(self.env, STUDIO_ROLE=role))
        for path in self.targets():
            with self.subTest(path=str(path)):
                r = run(path)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("BLOCKED [C27]", r.stderr)
                for role, code in (("qa", 2), ("QA ", 2), ("bu ilder", 2), ("nobody", 2), ("human", 0), ("", 0), (" ", 0)):
                    self.assertEqual(run(path, role).returncode, code, role)
        self.assertEqual(run(self.game / "Assets" / "Game" / "TuningSource.cs").returncode, 0)


class UnknownRoleMessageTests(ExperimentBase):
    """A role that names no role is told so: the block says what STUDIO_ROLE holds and which roles there are."""
    ROLES = "designer, tech-lead, builder, qa, producer, reviewer, human, system"

    def note(self, shown):
        return ("STUDIO_ROLE is set to %s, which names no role, so this session is held to the builder's rules. "
                "Known roles: %s.\n" % (shown, self.ROLES))

    def test_the_block_message_names_the_value(self):
        for raw, shown in (("tech_lead", "'tech_lead'"), ('"qa"', "'\"qa\"'"), ("bu ilder", "'bu ilder'"),
                           ("x" * 60, "'%s'" % ("x" * 40)), ("qa\tlead", "'qa\\tlead'"), ("caf\u00e9", "'caf\\xe9'")):
            for path, control in ((self.game / "tests" / "a.cs", "C5"), (self.record, "C27"), (self.tuning, "C27")):
                with self.subTest(raw=raw, path=str(path)):
                    r = self.judge(path, raw)
                    self.assertEqual(r.returncode, 2)
                    self.assertTrue(r.stderr.startswith("BLOCKED [%s] " % control), r.stderr)
                    self.assertIn("role 'builder' may not", r.stderr)
                    self.assertTrue(r.stderr.endswith(" " + self.note(shown)), r.stderr)
                    self.assertEqual(r.stderr.count("\n"), 1)

    def test_a_known_role_and_the_real_builder_get_no_such_line(self):
        for role in ("builder", " Builder "):
            r = self.judge(self.record, role)
            self.assertEqual(r.returncode, 2)
            self.assertNotIn("STUDIO_ROLE", r.stderr)
        r = self.judge(self.game / "Assets" / "Scenes" / "Boot.tscn", "qa")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("STUDIO_ROLE", r.stderr)

    def test_the_event_keeps_its_summary_and_the_raw_role(self):
        self.events.unlink(missing_ok=True)
        self.assertEqual(self.judge(self.record, "tech_lead").returncode, 2)
        (event,) = self.log()
        self.assertNotIn("STUDIO_ROLE", event["summary"])
        self.assertEqual(event["data"]["studio_role"], "tech_lead")

    def test_the_hook_says_it_without_the_tools(self):
        mod = hook_tests.load_hook("protect_tests")
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": "tech_lead"}):
            self.assertEqual(mod.role_note(), " " + self.note("'tech_lead'").rstrip("\n"))
            self.assertEqual(mod.role_note(), fc.role_note())
        for raw in ("qa", "", " ", "Builder "):
            with mock.patch.dict(os.environ, {"STUDIO_ROLE": raw}):
                self.assertEqual((mod.role_note(), fc.role_note()), ("", ""))
        os.environ.pop("STUDIO_ROLE", None)
        self.assertEqual((mod.role_note(), fc.role_note()), ("", ""))
        src = (REPO / "hooks" / "protect_tests.py").read_text(encoding="utf-8")
        body = src[src.index("def role_note"):src.index("def ", src.index("def role_note") + 5)]
        self.assertNotIn("import", body)  # its own copy: a block must not wait on the tools
        self.assertNotIn("fc.", body)

    def test_a_path_nobody_could_judge_says_it_too(self):
        mod = hook_tests.load_hook("protect_tests")
        err = io.StringIO()
        payload = json.dumps({"tool_input": {"file_path": str(self.record)}, "cwd": str(self.game)})
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": "bulder"}), mock.patch.object(sys, "stdin", io.StringIO(payload)), \
                mock.patch.object(sys, "stderr", err), mock.patch.object(mod, "decide", side_effect=RuntimeError("x")):
            self.assertEqual(mod.main(), 2)
        self.assertIn("the path could not be judged (RuntimeError)", err.getvalue())
        self.assertTrue(err.getvalue().endswith(" " + self.note("'bulder'")), err.getvalue())


if __name__ == "__main__":
    unittest.main()
