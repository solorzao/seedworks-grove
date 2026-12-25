"""The builder cannot write any file named game-map.json.

Controls: C3 spec change control (hooks/protect_tests.py). Principles: P1 spec before code,
P3 enforce don't ask.

A game's game-map.json holds the person's decisions about which parts the game needs and which
are done. tools/game_map.py writes it on the person's own word; the builder never does. These
tests hold that in place for every way Windows lets the same file be named.

Known limit, pinned below on purpose: the hook blocks the builder only. The other agent roles
are not blocked here. hooks/shell_guard.py keeps every agent from the commands of tools/game_map.py
that record what the person decided.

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
import map_schema

OTHER_ROLES = ("qa", "tech-lead", "human", "producer", "designer", "reviewer")
MESSAGE = ("BLOCKED [C3] C3 spec change control (P1, P3): role 'builder' may not edit game-map.json (game-map.json). "
           "In a game it holds the person's decisions about which parts the game needs and which are done, and they "
           "change only on the person's own word, through `python tools/game_map.py`. In the studio's catalog it is "
           "the list of parts itself. If something in it looks wrong, stop and escalate to tech-lead or the human.\n")


def short_name(path):
    """The 8.3 name Windows gave an existing path, or None where there is none."""
    if os.name != "nt":
        return None
    import ctypes
    buf = ctypes.create_unicode_buffer(1024)
    if not ctypes.windll.kernel32.GetShortPathNameW(str(path), buf, len(buf)):
        return None
    return buf.value if buf.value.lower() != str(path).lower() else None


class MapFileBase(hook_tests.JudgeBase):
    def setUp(self):
        super().setUp()
        self.map = self.game / "game-map.json"
        self.studio_map = self.root / "catalog" / "game-map.json"


class BuilderMapFileTests(MapFileBase):
    """C3: a file named game-map.json, in any folder, is not the builder's to write."""

    def test_the_games_map_file_in_every_spelling(self):
        self.assert_blocked(self.map, "C3")
        for how, path in self.spellings(self.map).items():
            with self.subTest(how=how):
                self.assert_blocked(path, "C3")

    def test_any_folder(self):
        for path in (self.game / "Assets" / "Game" / "game-map.json",
                     self.game / "Assets" / "game-map.json",
                     self.game / "Assets" / "Sim" / "Deep" / "er" / "game-map.json",
                     self.game / "bugs" / "20261225T101500Z" / "game-map.json",
                     self.game / "experiments" / "game-map.json", self.game / "tests" / "game-map.json",
                     self.root / "game-map.json", self.tmp / "nowhere" / "not-made-yet" / "game-map.json"):
            with self.subTest(path=str(path)):
                self.assert_blocked(path, "C3")

    def test_the_studios_own_map_in_the_catalog(self):
        self.assert_blocked(self.studio_map, "C3")
        self.assertIn("may not edit game-map.json", self.judge(self.studio_map).stderr)
        self.assert_allowed(self.studio_map, "human")

    def test_names_read_the_way_windows_reads_them(self):
        folder = str(self.game) + os.sep
        for name in ("GAME-MAP.JSON", "Game-Map.Json", "game-map.json.", "game-map.json ", "game-map.json. . ",
                     "game-map.json::$DATA", "game-map.json:notes", "game-map.JSON .", "game-map.json\t",
                     "game-map.json\n"):
            with self.subTest(name=name):
                self.assert_blocked(folder + name, "C3")
        self.assert_blocked(" " + folder + "game-map.json", "C3")
        self.assert_blocked("\ufeff" + folder + "game-map.json", "C3")
        self.assert_blocked("\ufeff \ufeff" + folder + "game-map.json \ufeff", "C3")

    def test_relative_paths_use_the_cwd(self):
        self.assert_blocked("game-map.json", "C3", cwd=self.game)
        self.assert_blocked("../../Game-Map.Json.", "C3", cwd=self.game / "Assets" / "Game")
        self.assert_blocked("Assets/../game-map.json", "C3", cwd=self.game)
        self.assert_blocked("demo/game-map.json", "C3", cwd=self.game.parent)

    @unittest.skipUnless(os.name == "nt", "8.3 names are a Windows spelling")
    def test_the_short_name_of_an_existing_file(self):
        self.map.write_text("{}", encoding="utf-8")
        short = short_name(self.map)
        if short is None:
            self.skipTest("this volume keeps no 8.3 names")
        self.assert_blocked(short, "C3")
        self.assert_blocked(os.path.join(str(self.map.parent), os.path.basename(short)), "C3")

    def test_the_message_names_c3_and_says_how_the_file_changes(self):
        r = self.judge(self.map)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(r.stderr, MESSAGE)
        self.assertNotIn("experiment.py", r.stderr)
        self.assertNotIn("belong to the human", r.stderr)

    def test_the_older_name_rules_keep_their_own_messages(self):
        for path in (self.game / "game.json", self.root / "studio.json"):
            r = self.judge(path)
            self.assertIn("belong to the human", r.stderr)
            self.assertNotIn("game_map.py", r.stderr)
        r = self.judge(self.game / "Assets" / "tuning.json")
        self.assertIn("python tools/experiment.py apply", r.stderr)
        self.assertNotIn("game_map.py", r.stderr)

    def test_similar_names_are_allowed(self):
        """map.json is level or tile data, and that is the builder's to write."""
        for rel in ("map.json", "Assets/map.json", "Assets/Game/Data/map.json",
                    "Assets/levels.json", "Assets/Game/GameMap.cs", "Assets/Game/game-map.cs",
                    "Assets/Game/game-map.json.txt", "Assets/Game/game-map.json.bak", "Assets/Game/game-map.jsonx",
                    "Assets/Game/xgame-map.json", "Assets/Game/my-game-map.json", "Assets/Game/game_map.json",
                    "Assets/Game/gamemap.json", "Assets/Game/game-map", "Assets/Game/game-map.json/Loader.cs",
                    "Assets/Game/notes.txt:game-map.json"):
            with self.subTest(rel=rel):
                self.assert_allowed(self.game / rel)

    def test_other_roles_are_not_blocked_by_the_hook(self):
        """The stated limit: only the builder is held here."""
        for role in OTHER_ROLES:
            with self.subTest(role=role):
                self.assert_allowed(self.map, role)
                self.assert_allowed(self.game / "Assets" / "Game" / "game-map.json", role)

    def test_the_role_is_read_without_regard_to_case_or_spaces(self):
        for role in ("Builder", "BUILDER", " builder\t"):
            with self.subTest(role=role):
                self.assertEqual(self.judge(self.map, role).returncode, 2)

    def test_a_role_that_names_no_role_is_held_to_the_builders_rule(self):
        for role in ("bulder", "nobody", "tech lead", "qa,builder"):
            with self.subTest(role=role):
                self.events.unlink(missing_ok=True)
                r = self.judge(self.map, role)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("BLOCKED [C3]", r.stderr)
                self.assertIn("which names no role", r.stderr)
                (event,) = self.log()
                self.assertEqual((event["type"], event["control"], event["actor"]), ("control.blocked", "C3", "builder"))
                self.assertEqual(event["data"]["studio_role"], role)
        for role in ("", " "):  # not set, or empty: the human
            self.assert_allowed(self.map, role)

    def test_a_game_kept_under_a_claude_worktree(self):
        tree = self.tmp / ".claude" / "worktrees" / "w"
        (tree / "Assets" / "Game").mkdir(parents=True)
        (tree / "game.json").write_text((self.game / "game.json").read_text(encoding="utf-8"), encoding="utf-8")
        self.assert_blocked(tree / "game-map.json", "C3")
        self.assert_allowed(tree / "Assets" / "Game" / "GameMap.cs")

    def test_every_path_field_is_judged(self):
        fine = str(self.game / "Assets" / "Game" / "X.cs")
        for tool_input in ({"file_path": fine, "notebook_path": str(self.map)},
                           {"notebook_path": str(self.map), "file_path": fine},
                           {"file_path": 5, "notebook_path": str(self.map)}, {"notebook_path": str(self.map)}):
            payload = {"hook_event_name": "PreToolUse", "tool_name": "NotebookEdit", "tool_input": tool_input,
                       "cwd": str(self.game)}
            with self.subTest(tool_input=tool_input):
                r = self.hook("protect_tests.py", payload, STUDIO_ROLE="builder")
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("BLOCKED [C3]", r.stderr)
                self.assertEqual(self.hook("protect_tests.py", payload, STUDIO_ROLE="qa").returncode, 0)

    def test_the_hook_and_the_tool_name_the_same_file(self):
        mod = hook_tests.load_hook("protect_tests")
        self.assertEqual(mod.MAP_FILE, map_schema.MAP_FILE.lower())
        self.assertEqual(mod.MAP_FILE, "game-map.json")


class MapRuleFailClosedTests(MapFileBase):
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
        return (self.map, self.game / "Assets" / "Game" / "game-map.json", self.studio_map)

    def test_event_emission_raising_still_blocks(self):
        for boom in (RuntimeError("boom"), OSError("disk"), SystemExit(0)):
            with mock.patch.object(fc, "emit", side_effect=boom):
                for path in self.targets():
                    with self.subTest(raised=type(boom).__name__, path=str(path)):
                        code, err = self.run_main(path)
                        self.assertEqual(code, 2)
                        self.assertIn("BLOCKED [C3]", err.getvalue())
        self.assertEqual(self.log(), [])

    def test_stderr_raising_still_blocks_and_still_records(self):
        class Broken(io.StringIO):
            def write(self, _text):
                raise OSError("closed pipe")
        for path in self.targets():
            with self.subTest(path=str(path)):
                self.events.unlink(missing_ok=True)
                code, _ = self.run_main(path, stderr=Broken())
                self.assertEqual(code, 2)
                self.assertEqual(self.log()[-1]["control"], "C3")

    def test_helpers_raising_still_blocks(self):
        with mock.patch.object(fc, "find_game_root", side_effect=RuntimeError("boom")), \
                mock.patch.object(fc, "current_role", side_effect=RuntimeError("boom")), \
                mock.patch.object(fc, "project_slug", side_effect=RuntimeError("boom")):
            for path in self.targets():
                with self.subTest(path=str(path)):
                    self.assertEqual(self.run_main(path)[0], 2)
                    self.assertEqual(self.run_main(path, "qa")[0], 0)
            self.assertEqual(self.run_main(self.game / "Assets" / "Game" / "GameMap.cs")[0], 0)

    def test_a_path_that_cannot_be_judged_is_blocked_for_the_builder(self):
        for name in ("decide", "judge", "names"):
            with self.subTest(patched=name), mock.patch.object(self.mod, name, side_effect=RuntimeError("boom")):
                code, err = self.run_main(self.map)
                self.assertEqual(code, 2)
                self.assertIn("BLOCKED [C5] C5/C3 test and spec protection", err.getvalue())
                self.assertEqual(self.run_main(self.map, "qa")[0], 0)

    def test_a_malformed_game_json_does_not_lift_the_rule(self):
        for name, raw in hook_tests.MALFORMED.items():
            with self.subTest(game_json=name):
                self.break_game_json(raw)
                r = self.judge(self.map)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("BLOCKED [C3]", r.stderr)
                self.assertEqual(self.judge(self.map, "qa").returncode, 0)

    def test_without_factory_common(self):
        def run(path, role="builder"):
            return subprocess.run([sys.executable, str(self.script)],
                                  input=json.dumps({"tool_input": {"file_path": str(path)}, "cwd": str(self.game)}),
                                  capture_output=True, text=True, env=dict(self.env, STUDIO_ROLE=role))
        for path in self.targets()[:2]:  # the lonely copy has no studio of its own, so only the name rule can fire
            with self.subTest(path=str(path)):
                r = run(path)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("BLOCKED [C3]", r.stderr)
                for role, code in (("qa", 0), ("bu ilder", 2), ("nobody", 2), ("QA ", 0), ("", 0), (" ", 0)):
                    self.assertEqual(run(path, role).returncode, code, role)
        self.assertEqual(run(self.game / "Assets" / "Game" / "GameMap.cs").returncode, 0)


if __name__ == "__main__":
    unittest.main()
