"""Hooks and checks stay in force when a game's game.json is malformed.

Controls: C3 spec change control, C5 test protection, C24 scene safety, C12 worktree isolation, C25 request
contract (hooks/protect_tests.py fails closed), C14 budget (hooks/budget_guard.py keeps counting), C16 event log
(hooks/emit_event.py keeps emitting), C7 static gate (tools/checks.py reports, never crashes).
Principles: P3 enforce don't ask, P2 verification is independent, P5 everything leaves evidence.

The builder may write game.json. A game.json that is not a JSON object used to raise inside
the slug helper, after the hook had decided to block, and the hook turned the exception into
"allow". These tests hold the block, the count and the evidence in place for every shape of
bad game.json.

All tests use a temp STUDIO_ROOT / STUDIO_EVENTS, so the real log is never touched.
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from studio_case import REPO, Base

import factory_common as fc

# name -> raw bytes written to game.json
MALFORMED = {
    "list": b"[]",
    "string": b'"x"',
    "number": b"5",
    "null": b"null",
    "broken": b"{",
    "slug is a list": b'{"slug": ["a"]}',
}
# Shapes only the slug helpers need to survive.
MORE_MALFORMED = dict(MALFORMED, **{
    "slug is a number": b'{"slug": 5}',
    "slug is an object": b'{"slug": {"a": 1}}',
    "slug is empty": b'{"slug": ""}',
    "slug is null": b'{"slug": null}',
    "no slug": b'{"title": "x"}',
    "nested list slug": b'[{"slug": "demo"}]',
    "deeply nested": b"[" * 200000,
    "not utf-8": b'{"slug": "\xff\xfe"}',
    "empty file": b"",
})

BUILDER_TARGETS = (("requests/R-0001.json", "C25"), ("tests/a.cs", "C5"), ("docs/spec.md", "C3"))

def hooks_there_are():
    """The programs in hooks/, by name. Another file there is one that such a program loads."""
    return sorted(path.name for path in (REPO / "hooks").glob("*.py") if '__name__ == "__main__"' in path.read_text(encoding="utf-8"))


def per_case(cases=None):
    """Run the test once per malformed game.json, each as a subTest with a clean event log."""
    def decorate(test):
        def wrapper(self):
            for name, raw in (MALFORMED if cases is None else cases).items():
                with self.subTest(game_json=name):
                    self.events.unlink(missing_ok=True)
                    self.break_game_json(raw)
                    test(self)
        wrapper.__name__ = test.__name__
        wrapper.__doc__ = test.__doc__
        return wrapper
    return decorate


def load_hook(name):
    """Import hooks/<name>.py as a fresh module so its main() can be called in-process."""
    spec = importlib.util.spec_from_file_location("hook_" + name, REPO / "hooks" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def junction(link, target):
    """Make link a junction to the folder target, elsewhere than on Windows a symbolic link. False where that cannot be done
    (then the test is skipped)."""
    if os.name != "nt":
        os.symlink(str(target), str(link))
        return True
    done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
    return done.returncode == 0 and os.path.isdir(str(link))


def unlink(link):
    """Take such a link away again, and nothing of what it leads to."""
    if os.path.lexists(str(link)):
        (os.rmdir if os.name == "nt" else os.unlink)(str(link))


class MalformedBase(Base):
    def setUp(self):
        super().setUp()
        (self.game / "requests").mkdir()

    def break_game_json(self, raw, game=None):
        ((game or self.game) / "game.json").write_bytes(raw)

    def protect(self, rel, role):
        return self.hook("protect_tests.py", {"hook_event_name": "PreToolUse", "tool_name": "Write",
                         "tool_input": {"file_path": str(self.game / rel)}, "cwd": str(self.game)},
                         STUDIO_ROLE=role)

    def stops(self):
        """What the budget wrote down."""
        return [e for e in self.log() if e.get("control") == "C14"]


class SlugHelperTests(MalformedBase):
    """No helper that reads game.json may raise on what it finds there."""

    @per_case(MORE_MALFORMED)
    def test_factory_common_falls_back_to_studio(self):
        self.assertEqual(fc.project_slug(self.game), "studio")
        self.assertEqual(fc.project_slug(str(self.game / "Assets" / "Sim" / "World.cs")), "studio")

    @per_case(MORE_MALFORMED)
    def test_game_slug_is_none(self):
        self.assertIsNone(fc.game_slug(self.game))

    def test_factory_common_missing_file_and_good_file(self):
        self.assertEqual(fc.project_slug(self.game), "demo")
        self.assertEqual(fc.game_slug(self.game), "demo")
        self.assertIsNone(fc.game_slug(self.tmp / "no-such-folder"))
        (self.game / "game.json").unlink()
        self.assertEqual(fc.project_slug(self.game), "studio")

    @per_case()
    def test_env_project_still_wins(self):
        with mock.patch.dict(os.environ, {"STUDIO_PROJECT": "from-env"}):
            self.assertEqual(fc.project_slug(self.game), "from-env")

    def test_cwd_is_still_tried_when_the_path_has_no_usable_slug(self):
        other = self.tmp / "g" / "other"
        other.mkdir()
        (other / "game.json").write_text('{"slug": "other-game"}', encoding="utf-8")
        old = os.getcwd()
        os.chdir(other)
        try:
            for name, raw in MALFORMED.items():
                with self.subTest(game_json=name):
                    self.break_game_json(raw)
                    self.assertEqual(fc.project_slug(self.game), "other-game")
        finally:
            os.chdir(old)

    def test_a_path_that_is_not_a_path_is_not_a_crash(self):
        for bad in (5, ["a"], {"a": 1}, 1.5):
            self.assertIsNone(fc.find_game_root(bad), bad)
            self.assertEqual(fc.project_slug(bad), "studio", bad)

    def test_checks_falls_back_to_the_folder_name(self):
        import checks
        game = self.tmp / "g" / "folder-name"
        game.mkdir()
        self.assertEqual(checks.project_slug(game), "folder-name")  # missing file
        for name, raw in MORE_MALFORMED.items():
            with self.subTest(game_json=name):
                self.break_game_json(raw, game)
                self.assertEqual(checks.project_slug(game), "folder-name")
        self.break_game_json(b'{"slug": "real-slug"}', game)
        self.assertEqual(checks.project_slug(game), "real-slug")

    def test_worktree_falls_back_to_the_folder_name(self):
        import worktree
        game = self.tmp / "g" / "folder-name"
        game.mkdir()
        self.assertEqual(worktree.slug_of(game), "folder-name")  # missing file
        for name, raw in MORE_MALFORMED.items():
            with self.subTest(game_json=name):
                self.break_game_json(raw, game)
                self.assertEqual(worktree.slug_of(game), "folder-name")
        self.break_game_json(b'{"slug": "real-slug"}', game)
        self.assertEqual(worktree.slug_of(game), "real-slug")
        self.assertTrue(str(worktree.worktree_path(game, "T-0001")).endswith("real-slug-T-0001"))


class ProtectFailClosedTests(MalformedBase):
    """C3, C5, C24: a decision to block is exit 2, whatever game.json holds."""

    @per_case()
    def test_builder_stays_blocked(self):
        for rel, control in BUILDER_TARGETS:
            r = self.protect(rel, "builder")
            self.assertEqual(r.returncode, 2, (rel, r.stderr))
            self.assertIn("BLOCKED [%s]" % control, r.stderr)
        blocked = [e for e in self.log() if e["type"] == "control.blocked"]
        self.assertEqual([e["control"] for e in blocked], [c for _, c in BUILDER_TARGETS])
        for e in blocked:
            self.assertEqual((e["project"], e["actor"], e["status"]), ("studio", "builder", "blocked"))

    @per_case()
    def test_godot_files_stay_blocked_for_every_role(self):
        for role in ("builder", "qa", "human", "tech-lead"):
            r = self.protect("Assets/Scenes/Boot.tscn", role)
            self.assertEqual(r.returncode, 2, (role, r.stderr))
            self.assertIn("BLOCKED [C24]", r.stderr)
        blocked = [e for e in self.log() if e["type"] == "control.blocked"]
        self.assertEqual([(e["control"], e["actor"]) for e in blocked],
                         [("C24", role) for role in ("builder", "qa", "human", "tech-lead")])

    @per_case()
    def test_allowed_writes_stay_allowed(self):
        self.assertEqual(self.protect("Assets/Sim/World.cs", "builder").returncode, 0)
        self.assertEqual(self.protect("tests/a.cs", "qa").returncode, 0)
        self.assertEqual(self.protect("docs/spec.md", "tech-lead").returncode, 0)
        self.assertEqual(self.log(), [])

    def test_the_bypass_itself(self):
        """Break game.json, edit a protected file, put game.json back: every step is judged."""
        good = (self.game / "game.json").read_bytes()
        first = self.protect("game.json", "builder")  # the human decided: the builder may not write it
        self.assertEqual(first.returncode, 2)
        self.assertIn("BLOCKED [C3]", first.stderr)
        self.break_game_json(b"[]")  # and if it gets broken some other way, the rest still holds
        for rel, _ in BUILDER_TARGETS:
            self.assertEqual(self.protect(rel, "builder").returncode, 2, rel)
        self.break_game_json(good)
        events = [e for e in self.log() if e["type"] == "control.blocked"]
        self.assertEqual(len(events), 1 + len(BUILDER_TARGETS))


class ProtectInProcessTests(MalformedBase):
    """The exit code is fixed at the decision; nothing after it can undo it."""

    def setUp(self):
        super().setUp()
        self.mod = load_hook("protect_tests")

    def run_main(self, rel, role, stderr=None):
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Write",
                   "tool_input": {"file_path": str(self.game / rel)}, "cwd": str(self.game)}
        err = stderr if stderr is not None else io.StringIO()
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": role}), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), \
                mock.patch.object(sys, "stderr", err):
            return self.mod.main(), err

    def test_baseline(self):
        code, err = self.run_main("tests/a.cs", "builder")
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED [C5]", err.getvalue())
        self.assertEqual(self.run_main("Assets/Sim/World.cs", "builder")[0], 0)

    def test_event_emission_raising_still_blocks(self):
        for boom in (RuntimeError("boom"), OSError("disk"), SystemExit(0)):
            with self.subTest(raised=type(boom).__name__), mock.patch.object(fc, "emit", side_effect=boom):
                for rel, control in BUILDER_TARGETS + (("Assets/A.tscn", "C24"),):
                    code, err = self.run_main(rel, "builder")
                    self.assertEqual(code, 2, rel)
                    self.assertIn("BLOCKED [%s]" % control, err.getvalue())

    def test_slug_helper_raising_still_blocks_and_still_records(self):
        for boom in (AttributeError("'list' object has no attribute 'get'"), SystemExit(0)):
            with self.subTest(raised=type(boom).__name__), \
                    mock.patch.object(fc, "project_slug", side_effect=boom):
                self.events.unlink(missing_ok=True)
                code, err = self.run_main("docs/spec.md", "builder")
                self.assertEqual(code, 2)
                self.assertIn("BLOCKED [C3]", err.getvalue())
                e = self.log()[-1]
                self.assertEqual((e["type"], e["control"], e["project"]), ("control.blocked", "C3", "studio"))

    def test_stderr_raising_still_blocks_and_still_records(self):
        class Broken(io.StringIO):
            def write(self, _text):
                raise OSError("closed pipe")
        code, _ = self.run_main("tests/a.cs", "builder", stderr=Broken())
        self.assertEqual(code, 2)
        self.assertEqual(self.log()[-1]["control"], "C5")

    def test_role_helper_raising_falls_back_to_the_environment(self):
        with mock.patch.object(fc, "current_role", side_effect=RuntimeError("boom")):
            self.assertEqual(self.run_main("tests/a.cs", "builder")[0], 2)
            self.assertEqual(self.run_main("tests/a.cs", "qa")[0], 0)

    def test_game_root_helper_raising_falls_back_to_the_path_alone(self):
        with mock.patch.object(fc, "find_game_root", side_effect=RuntimeError("boom")):
            for rel, _ in BUILDER_TARGETS:
                self.assertEqual(self.run_main(rel, "builder")[0], 2, rel)
            self.assertEqual(self.run_main("Assets/Sim/World.cs", "builder")[0], 0)

    def test_no_decision_is_allow_and_quiet(self):
        """Input the hook cannot read names no write, so there is nothing to block."""
        for raw in ("not json", "[]", '"x"', '{"tool_input": []}', '{"tool_input": {"file_path": 5}}', ""):
            with self.subTest(stdin=raw):
                r = subprocess.run([sys.executable, str(REPO / "hooks" / "protect_tests.py")], input=raw,
                                   capture_output=True, text=True, env=dict(self.env, STUDIO_ROLE="builder"))
                self.assertEqual((r.returncode, r.stderr), (0, ""))


class ProtectWithoutToolsTests(MalformedBase):
    """The hook's own helpers missing (tools/ unimportable) must not open the gate."""

    def setUp(self):
        super().setUp()
        lonely = self.tmp / "lonely" / "hooks"
        lonely.mkdir(parents=True)
        shutil.copy(REPO / "hooks" / "protect_tests.py", lonely / "protect_tests.py")
        self.script = lonely / "protect_tests.py"

    def run_script(self, rel, role):
        env = dict(self.env, STUDIO_ROLE=role)
        env.pop("PYTHONPATH", None)
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(self.game / rel)}, "cwd": str(self.game)}
        return subprocess.run([sys.executable, str(self.script)], input=json.dumps(payload),
                              capture_output=True, text=True, env=env)

    def test_blocks_hold_without_factory_common(self):
        for rel, control in BUILDER_TARGETS + (("SimTests/Program.cs", "C5"), ("Assets/A.tscn", "C24")):
            r = self.run_script(rel, "builder")
            self.assertEqual(r.returncode, 2, (rel, r.stderr))
            self.assertIn("BLOCKED [%s]" % control, r.stderr)
        self.assertEqual(self.run_script("Assets/A.tres", "qa").returncode, 2)

    def test_allows_hold_without_factory_common(self):
        self.assertEqual(self.run_script("Assets/Sim/World.cs", "builder").returncode, 0)
        self.assertEqual(self.run_script("tests/a.cs", "qa").returncode, 0)
        self.assertEqual(self.run_script("docs/spec.md", "human").returncode, 0)


class BudgetKeepsCountingTests(MalformedBase):
    """C14: the count does not stop, or restart, because of what game.json holds."""

    def seed(self, n, ticket="T-0001", project="demo"):
        with open(self.events, "a", encoding="utf-8") as fh:
            for _ in range(n):
                fh.write(json.dumps({"type": "tool.used", "ticket": ticket, "project": project, "actor": "builder"}) + "\n")

    def call(self, **env):
        return self.hook("budget_guard.py", {"hook_event_name": "PreToolUse", "tool_name": "Edit",
                         "tool_input": {}, "cwd": str(self.game)}, STUDIO_ROLE="builder", **env)

    @per_case()
    def test_over_budget_still_blocks(self):
        self.seed(3)
        r = self.call(STUDIO_TICKET="T-0001")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("BLOCKED [C14]", r.stderr)
        e = self.stops()[-1]
        self.assertEqual((e["ticket"], e["project"], e["data"]["used"]), ("T-0001", "studio", 3))

    @per_case()
    def test_under_budget_still_allows(self):
        self.seed(2)
        self.seed(5, ticket="T-0002")
        self.assertEqual(self.call(STUDIO_TICKET="T-0001").returncode, 0)

    def test_calls_logged_while_game_json_was_broken_count_after_it_is_mended(self):
        """Events written under the fallback slug belong to the ticket, as events with no project do."""
        self.seed(2, project="studio")
        self.seed(1, project="demo")
        r = self.call(STUDIO_TICKET="T-0001")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(self.stops()[-1]["data"]["used"], 3)

    def test_another_games_calls_still_do_not_count(self):
        self.seed(2, project="demo")
        self.seed(5, project="other-game")
        self.assertEqual(self.call(STUDIO_TICKET="T-0001").returncode, 0)

    def test_renaming_the_slug_does_not_restart_the_count_when_the_session_names_the_project(self):
        """builder.md has the human set STUDIO_PROJECT; then game.json's slug is not what the count hangs on."""
        self.seed(3)
        self.break_game_json(b'{"slug": "renamed"}')
        self.assertEqual(self.call(STUDIO_TICKET="T-0001", STUDIO_PROJECT="demo").returncode, 2)

    def test_round_trip_through_the_real_hooks(self):
        """emit_event writes while game.json is broken; budget_guard counts those calls afterwards."""
        good = (self.game / "game.json").read_bytes()
        self.break_game_json(b"[]")
        for _ in range(3):
            self.hook("emit_event.py", {"hook_event_name": "PostToolUse", "tool_name": "Edit",
                      "tool_input": {"file_path": str(self.game / "Assets/Sim/World.cs")},
                      "cwd": str(self.game)}, STUDIO_ROLE="builder", STUDIO_TICKET="T-0001")
        self.assertEqual(self.call(STUDIO_TICKET="T-0001").returncode, 2)
        self.break_game_json(good)
        self.assertEqual(self.call(STUDIO_TICKET="T-0001").returncode, 2)


class EmitKeepsEmittingTests(MalformedBase):
    """C16: tool.used and agent.stopped are still written, under the fallback slug."""

    @per_case()
    def test_tool_used_is_still_written(self):
        r = self.hook("emit_event.py", {"hook_event_name": "PostToolUse", "tool_name": "Edit",
                      "tool_input": {"file_path": str(self.game / "Assets/Sim/World.cs")},
                      "cwd": str(self.game), "session_id": "s1"},
                      STUDIO_ROLE="builder", STUDIO_TICKET="T-0001")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(self.log()), 1)
        e = self.log()[0]
        self.assertEqual((e["type"], e["actor"], e["ticket"], e["project"]),
                         ("tool.used", "builder", "T-0001", "studio"))

    @per_case()
    def test_agent_stopped_is_still_written(self):
        self.hook("emit_event.py", {"hook_event_name": "Stop", "cwd": str(self.game)}, STUDIO_ROLE="builder")
        self.assertEqual([(e["type"], e["project"]) for e in self.log()], [("agent.stopped", "studio")])


class ChecksReportTests(MalformedBase):
    """C7: a malformed game.json is a FAIL row and a RESULT line, never a traceback."""

    def setUp(self):
        super().setUp()
        self.cgame = self.tmp / "g" / "folder-name"
        (self.cgame / "Assets" / "Sim").mkdir(parents=True)
        (self.cgame / "Assets" / "Sim" / "World.cs").write_text("namespace Game.Sim { public class World { } }\n", encoding="utf-8")

    def checks(self):
        env = dict(self.env, PATH=str(Path(sys.executable).parent))  # no dotnet: the lint half is enough
        return subprocess.run([sys.executable, str(REPO / "tools" / "checks.py"), str(self.cgame),
                               "--controls", "C7"], capture_output=True, text=True, env=env)

    def test_table_and_result_line(self):
        wanted = {"list": "must be a JSON object", "string": "must be a JSON object",
                  "number": "must be a JSON object", "null": "must be a JSON object",
                  "broken": "not valid JSON", "slug is a list": "'slug' must be a non-empty string",
                  "deeply nested": "not valid JSON"}
        for name, raw in dict(MALFORMED, **{"deeply nested": MORE_MALFORMED["deeply nested"]}).items():
            with self.subTest(game_json=name):
                self.events.unlink(missing_ok=True)
                self.break_game_json(raw, self.cgame)
                r = self.checks()
                self.assertNotIn("Traceback", r.stderr)
                self.assertEqual(r.returncode, 1, r.stderr)
                lines = r.stdout.strip().splitlines()
                self.assertTrue(lines[0].startswith("ID"), r.stdout)
                self.assertRegex(lines[1], r"^C7\s+static gate\s+FAIL\s+.*game\.json")
                self.assertIn(wanted[name], lines[1])
                self.assertEqual(lines[-1], "RESULT: FAIL (C7)")
                e = [e for e in self.log() if e["type"] == "check.run"][-1]
                self.assertEqual((e["project"], e["control"], e["status"]), ("folder-name", "C7", "fail"))

    def test_in_process_main_returns_instead_of_raising(self):
        import checks
        self.break_game_json(b"[]", self.cgame)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(checks.shutil, "which", return_value=None):
            code = checks.main([str(self.cgame), "--controls", "C7"])
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue().strip().splitlines()[-1], "RESULT: FAIL (C7)")


OTHER_ROLES = ("tech-lead", "qa", "producer", "designer", "reviewer", "human")


class JudgeBase(MalformedBase):
    def setUp(self):
        super().setUp()
        (self.root / ".studio").mkdir()
        for d in ("Assets/Game/Data", "Assets/Scenes"):
            (self.game / d).mkdir(parents=True)

    def judge(self, path, role="builder", cwd=None, **env):
        return self.hook("protect_tests.py", {"hook_event_name": "PreToolUse", "tool_name": "Edit",
                         "tool_input": {"file_path": str(path)}, "cwd": str(cwd or self.game)},
                         STUDIO_ROLE=role, **env)

    def assert_blocked(self, path, control, role="builder", cwd=None, **env):
        self.events.unlink(missing_ok=True)
        r = self.judge(path, role, cwd, **env)
        self.assertEqual(r.returncode, 2, (str(path), r.stderr))
        self.assertIn("BLOCKED [%s]" % control, r.stderr)
        if "STUDIO_EVENTS" not in env:
            e = self.log()[-1]
            self.assertEqual((e["type"], e["control"], e["actor"], e["status"], e["data"]["file_path"]),
                             ("control.blocked", control, role, "blocked", str(path)))

    def assert_allowed(self, path, role="builder", cwd=None, **env):
        self.events.unlink(missing_ok=True)
        r = self.judge(path, role, cwd, **env)
        self.assertEqual((r.returncode, r.stderr), (0, ""), str(path))
        self.assertEqual(self.log(), [])

    @staticmethod
    def spellings(path):
        """Other ways to name the same file that Windows accepts."""
        s = str(path)
        parent, name = os.path.split(s)
        out = {"upper case name": os.path.join(parent, name.upper()),
               "mixed case name": os.path.join(parent, name.title()),
               "trailing dot": s + ".", "trailing space": s + " ", "trailing dots and spaces": s + ". . ",
               "default data stream": s + "::$DATA", "named stream": s + ":notes",
               "dot-dot": os.path.join(parent, "sub", "..", name),
               "forward slashes": s.replace("\\", "/")}
        if os.name == "nt":
            out["upper case path"] = s.upper()
            out["long path prefix"] = "\\\\?\\" + s
            out["long path prefix, forward slashes"] = "//?/" + s.replace("\\", "/")
            out["device prefix"] = "\\\\.\\" + s
            out["unc"] = "\\\\localhost\\" + s[0] + "$" + s[2:]
            out["long unc"] = "\\\\?\\UNC\\localhost\\" + s[0] + "$" + s[2:]
            out["long unc, lower case, forward slashes"] = "//?/unc/localhost/" + s[0] + "$" + s[2:].replace("\\", "/")
        return out


class BuilderIdentityFileTests(JudgeBase):
    """C3: the builder may not write game.json (the game's identity), and no agent of the studio studio.json (settings, budgets)."""

    def test_game_json_at_the_game_root(self):
        self.assert_blocked(self.game / "game.json", "C3")
        for how, path in self.spellings(self.game / "game.json").items():
            with self.subTest(how=how):
                self.assert_blocked(path, "C3")

    def test_studio_json_at_the_studio_root(self):
        self.assert_blocked(self.root / "studio.json", "C3")
        for how, path in self.spellings(self.root / "studio.json").items():
            with self.subTest(how=how):
                self.assert_blocked(path, "C3")

    def test_relative_paths_use_the_cwd(self):
        self.assert_blocked("game.json", "C3", cwd=self.game)
        self.assert_blocked("Assets/../game.json", "C3", cwd=self.game)
        self.assert_blocked("../../game.json", "C3", cwd=self.game / "Assets" / "Game")
        self.assert_blocked("../demo/Game.Json.", "C3", cwd=self.game)
        self.assert_blocked("studio.json", "C3", cwd=self.root)
        self.assert_blocked("../../studio/studio.json", "C3", cwd=self.game)

    def test_where_no_game_or_studio_root_can_be_found(self):
        nowhere = self.tmp / "nowhere"
        nowhere.mkdir()
        self.assert_blocked(nowhere / "game.json", "C3")
        self.assert_blocked(nowhere / "studio.json", "C3")
        self.assert_blocked(nowhere / "deeper" / "not-made-yet" / "game.json", "C3")

    def test_a_new_game_json_or_studio_json_anywhere_is_blocked(self):
        """A nested game.json would become the game root for every file below it, and a studio.json
        above a working directory would become the studio root (its budget, its event log)."""
        self.assert_blocked(self.game / "Assets" / "Game" / "Data" / "game.json", "C3")
        self.assert_blocked(self.game / "Assets" / "game.json", "C3")
        self.assert_blocked(self.game / "studio.json", "C3")
        self.assert_blocked(self.game / "Assets" / "Sim" / "studio.json", "C3")

    def test_why_a_nested_game_json_is_not_harmless(self):
        nested = self.game / "Assets" / "Game" / "Data"
        (nested / "game.json").write_text('{"slug": "elsewhere"}', encoding="utf-8")
        self.assertEqual(fc.project_slug(nested / "Table.cs"), "elsewhere")
        self.assertEqual(fc.find_game_root(nested / "Table.cs"), nested.resolve())

    def test_similar_names_are_allowed(self):
        for rel in ("Assets/Game/game.json.txt", "Assets/Sim/studio.json.cs", "Assets/Game/mygame.json",
                    "Assets/Game/game.jsonx", "Assets/Game/xgame.json", "Assets/Game/game.json.bak",
                    "Assets/Game/game.cs", "Assets/Game/GameJson.cs", "Assets/Game/studio.jsonl",
                    "Assets/Game/notes.txt:game.json", "Assets/Game/game.json/Loader.cs",
                    "Assets/Game/studio.json/Loader.cs", "Assets/Sim/World.cs"):
            with self.subTest(rel=rel):
                self.assert_allowed(self.game / rel)

    def test_other_roles_are_unaffected(self):
        for role in OTHER_ROLES:
            with self.subTest(role=role):
                self.assert_allowed(self.game / "game.json", role)
                if role == "human":
                    self.assert_allowed(self.root / "studio.json", role)
                else:  # the limits that stop an agent stand there
                    self.assert_blocked(self.root / "studio.json", "C3", role=role)

    def test_an_unknown_role_is_the_builder(self):
        """A STUDIO_ROLE that names no role must not lift a rule: it is held to the builder's."""
        for path in (self.game / "game.json", self.root / "studio.json", self.events):
            self.events.unlink(missing_ok=True)
            r = self.judge(path, "bulder")
            self.assertEqual(r.returncode, 2, r.stderr)
            event = self.log()[-1]
            self.assertEqual((event["actor"], event["data"]["studio_role"]), ("builder", "bulder"))
        self.assert_allowed(self.game / "Assets" / "Sim" / "World.cs", "bulder")

    def test_a_role_that_is_not_set_or_is_empty_is_the_human(self):
        for role in ("", "  "):
            self.assert_allowed(self.game / "game.json", role)


class BuilderBuildFileTests(JudgeBase):
    """C5: the builder may not write a file that says how the tests are built.

    MSBuild and dotnet take these from every folder above SimTests/, so one of them beside the
    tests can swap them for others without a file under SimTests/ being touched.
    """
    NAMES = ("Directory.Build.props", "Directory.Build.targets", "Directory.Build.rsp", "Directory.Packages.props",
             "MSBuild.rsp", "global.json", "nuget.config", "Game.csproj", "Game.csproj.user")

    def setUp(self):
        super().setUp()
        self.mod = load_hook("protect_tests")

    def control(self, path, role="builder"):
        """The control that blocks a write to path, or None. Asked in this process: a hook started for each would take minutes."""
        blocked = self.mod.decide(str(path), role, str(self.game))
        return blocked and blocked[0]

    def test_the_hook_blocks_and_records_it(self):
        self.assert_blocked(self.game / "Directory.Build.targets", "C5")
        r = self.judge(self.game / "global.json")
        for said in ("(global.json)", "how the tests are built", "escalate to tech-lead or qa"):
            self.assertIn(said, r.stderr)
        self.assert_allowed(self.game / "Directory.Build.targets", "qa")

    def test_every_such_file_in_every_spelling(self):
        for name in self.NAMES:
            path = self.game / name
            for how, spelled in dict(self.spellings(path), plain=path).items():
                with self.subTest(name=name, how=how):
                    self.assertEqual(self.control(spelled), "C5")

    def test_in_any_folder_also_above_and_outside_a_game(self):
        for folder in (self.game / "Assets" / "Sim", self.game / "Assets" / "Game" / "Data", self.game.parent, self.root,
                       self.tmp / "nowhere" / "not" / "made" / "yet"):
            for name in self.NAMES + ("Other.csproj", "more.targets", "csc.rsp"):
                with self.subTest(folder=str(folder), name=name):
                    self.assertEqual(self.control(folder / name), "C5")

    def test_who_wants_a_program_to_try_out_the_game_is_told_what_does_it_already(self):
        """Five builders in two games were refused one, and two of them wrote the rules again in Python."""
        for name, told in (("Try.csproj", True), ("TRY.CSPROJ", True), ("Directory.Build.props", False)):
            reason = self.mod.decide(str(self.tmp / "nowhere" / name), "builder", str(self.game))[1]
            for words in ("--walk <your folder>/a.txt", "SimTests -- --play=<your folder>/a.json"):
                self.assertEqual(words in reason, told, reason)
        head = (Path(__file__).resolve().parent.parent / "templates/godot-game/SimTests/Walk.cs").read_text(encoding="utf-8").partition("using ")[0]
        self.assertIn("   mark the lamp burns", head, "the lines are where the sentence says")

    def test_similar_names_are_allowed(self):
        for rel in ("Assets/Game/Props.cs", "Assets/Game/global.jsonc", "Assets/Game/targets.json", "Assets/Game/Directory.Build.props.md",
                    "Assets/Game/props/Loader.cs", "Assets/Game/x.targets/Loader.cs", "Assets/Game/myglobal.json",
                    "Assets/Game/Data/nuget.config.txt", "Assets/Game/csproj", "Assets/Game/notes.txt:a.props"):
            with self.subTest(rel=rel):
                self.assertIsNone(self.control(self.game / rel))

    def test_how_git_brings_two_changes_together(self):
        for folder in (self.game, self.game / "Assets" / "Game", self.root):
            with self.subTest(folder=str(folder)):
                self.assertEqual((self.control(folder / ".gitattributes"), self.control(folder / ".GitAttributes")), ("C5", "C5"))
        self.assertIsNone(self.control(self.game / "Assets" / "Game" / "gitattributes.txt"))

    def test_other_roles_may(self):
        for role in OTHER_ROLES:
            for name in self.NAMES + ("SimTests/SimTests.csproj", ".gitattributes"):
                with self.subTest(role=role, name=name):
                    self.assertIsNone(self.control(self.game / name, role))


class EventLogTests(JudgeBase):
    """C16: nobody may write the event log, or anything else under a .studio/ directory: no role, and not the person."""

    def test_it_holds_for_every_role(self):
        for role in OTHER_ROLES + ("", "system"):
            for path in (self.events, self.root / "log" / "events.jsonl", self.root / ".studio" / "trace.jsonl",
                         self.game / ".studio" / "play" / "E-0001-a.json", self.root / ".studio"):
                with self.subTest(role=role, path=str(path)):
                    r = self.judge(path, role)
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertIn("BLOCKED [C16]", r.stderr)
                    self.assertIn("tools/studio_events.py emit", r.stderr)

    def test_the_log_named_by_studio_events(self):
        self.assert_blocked(self.events, "C16")
        for how, path in self.spellings(self.events).items():
            with self.subTest(how=how):
                self.assert_blocked(path, "C16")
        self.assert_blocked(self.events.name, "C16", cwd=self.tmp)
        self.assert_blocked("../../" + self.events.name, "C16", cwd=self.game)

    def test_studio_events_is_compared_after_resolving_both_paths(self):
        log = self.tmp / "logs" / "custom.jsonl"
        log.parent.mkdir()
        for how, spelled in self.spellings(log).items():
            with self.subTest(env_spelled=how):
                r = self.judge(log, STUDIO_EVENTS=spelled)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("BLOCKED [C16]", r.stderr)
        self.assert_blocked(log, "C16", STUDIO_EVENTS=str(log))
        self.assert_blocked(str(log).upper() + ".", "C16", STUDIO_EVENTS=str(log))
        trace = self.tmp / "logs" / "trace.jsonl"
        self.assert_allowed(trace, "qa")
        r = self.judge(trace, "qa", STUDIO_TRACE=str(trace))
        self.assertEqual((r.returncode, r.stderr[:13]), (2, "BLOCKED [C16]"))

    def test_the_log_that_is_kept(self):
        """log/events.jsonl of the studio: it is in git and holds what the person decided."""
        kept = self.root / "log" / "events.jsonl"
        for how, path in dict(self.spellings(kept), plain=kept).items():
            with self.subTest(how=how):
                self.assert_blocked(path, "C16", "qa")
        self.assert_blocked("log/events.jsonl", "C16", "qa", cwd=self.root)
        self.assert_blocked("../../studio/LOG./events.jsonl", "C16", "qa", cwd=self.game)

    def test_what_would_stand_in_its_way(self):
        """A file named log, or a folder named events.jsonl: no line could be written any more."""
        for rel in ("log", "LOG.", "log/events.jsonl/x", "log/events.jsonl/deep/er.txt"):
            with self.subTest(rel=rel):
                self.assert_blocked(str(self.root) + os.sep + rel.replace("/", os.sep), "C16", "qa")

    def test_a_studio_json_put_beside_it_does_not_open_it(self):
        """It makes a nearer studio of the folder log. The rule of the studio above still holds."""
        (self.root / "log").mkdir()
        (self.root / "log" / "studio.json").write_text("{}", encoding="utf-8")
        self.assert_blocked(self.root / "log" / "events.jsonl", "C16", "qa")

    def test_the_log_in_the_copy_of_a_ticket(self):
        """The copy of a game in the studio's own repository holds that game's folder alone, and no studio.json."""
        copy = self.root / "games" / ".worktrees" / "pong-T-0001"
        copy.mkdir(parents=True)
        self.assert_blocked(copy / "log" / "events.jsonl", "C16", "qa")
        self.assert_allowed(copy / "log" / "notes.md", "qa")

    def test_the_studio_that_studio_root_names_has_a_log_without_a_studio_json(self):
        bare = self.tmp / "bare"
        bare.mkdir()
        self.assert_allowed(bare / "log" / "events.jsonl", "qa")
        self.assert_blocked(bare / "log" / "events.jsonl", "C16", "qa", STUDIO_ROOT=str(bare))

    def test_other_files_of_that_name_are_no_log_of_the_studio(self):
        for path in (self.game / "log" / "events.jsonl", self.tmp / "log" / "events.jsonl", self.root / "log" / "notes.md",
                     self.root / "docs" / "log" / "events.jsonl", self.root / "events.jsonl", self.root / "logs" / "events.jsonl"):
            with self.subTest(path=str(path)):
                self.assert_allowed(path, "qa")

    def test_a_file_named_dot_studio_is_blocked_too(self):
        """Written where the folder belongs, it would stop the log from ever being created."""
        fresh = self.tmp / "fresh-studio"
        fresh.mkdir()
        self.assert_blocked(fresh / ".studio", "C16")
        self.assert_blocked(str(fresh / ".STUDIO") + ". ", "C16")

    def test_only_that_file_not_its_neighbours(self):
        self.assert_allowed(self.tmp / "events.jsonl.bak")
        self.assert_allowed(self.tmp / "other.jsonl")
        self.assert_allowed(self.game / "Assets" / "Game" / "events.jsonl")
        self.assert_allowed(self.tmp / "sub" / "events.jsonl")

    def test_anything_under_a_dot_studio_directory(self):
        for path in (self.root / ".studio" / "events.jsonl", self.root / ".studio" / "anything.txt",
                     self.root / ".studio" / "deep" / "er" / "x.json", self.game / ".studio" / "events.jsonl",
                     self.root / ".STUDIO" / "events.jsonl", self.root / ".studio." / "events.jsonl",
                     self.root / ".studio " / "events.jsonl",
                     self.root / ".studio::$INDEX_ALLOCATION" / "events.jsonl",
                     self.tmp / "nowhere" / ".studio" / "x"):
            with self.subTest(path=str(path)):
                self.assert_blocked(path, "C16")
        self.assert_blocked(".studio/events.jsonl", "C16", cwd=self.root)
        self.assert_blocked("Assets/../.studio/x", "C16", cwd=self.game)

    def test_dot_studio_still_blocked_when_studio_events_is_unset_or_empty(self):
        env = {k: v for k, v in self.env.items() if k != "STUDIO_EVENTS"}
        for extra in ({}, {"STUDIO_EVENTS": ""}):
            payload = {"tool_input": {"file_path": str(self.root / ".studio" / "events.jsonl")}}
            r = subprocess.run([sys.executable, str(REPO / "hooks" / "protect_tests.py")], input=json.dumps(payload),
                               capture_output=True, text=True, env=dict(env, STUDIO_ROLE="builder", **extra),
                               cwd=str(self.tmp))
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("BLOCKED [C16]", r.stderr)
            ok = subprocess.run([sys.executable, str(REPO / "hooks" / "protect_tests.py")],
                                input=json.dumps({"tool_input": {"file_path": str(self.game / "Assets/Sim/W.cs")}}),
                                capture_output=True, text=True, env=dict(env, STUDIO_ROLE="builder", **extra),
                                cwd=str(self.tmp))
            self.assertEqual(ok.returncode, 0, ok.stderr)
            none = subprocess.run([sys.executable, str(REPO / "hooks" / "protect_tests.py")],
                                  input=json.dumps({"tool_input": {"file_path": str(self.tmp / "None")}}),
                                  capture_output=True, text=True, env=dict(env, STUDIO_ROLE="builder", **extra),
                                  cwd=str(self.tmp))
            self.assertEqual(none.returncode, 0, "no log is named, so no file is the log")

    def test_similar_directory_names_are_allowed(self):
        for rel in ("Assets/Game/studio/x.cs", "Assets/Game/.studio.cs", "Assets/Game/.studiox/x.cs",
                    "Assets/Game/x.studio/x.cs", "Assets/Game/a.studio"):
            with self.subTest(rel=rel):
                self.assert_allowed(self.game / rel)


class StricterNamesTests(JudgeBase):
    """The older rules read names the way Windows does too: case, trailing dots and spaces, streams."""

    def test_protected_directories(self):
        for rel, control in (("tests./a.cs", "C5"), ("tests /a.cs", "C5"), ("TESTS/a.cs", "C5"),
                             ("SimTests::$INDEX_ALLOCATION/Program.cs", "C5"), ("docs. ./spec.md", "C3"),
                             ("requests:x/R-0001.json", "C25"), ("tests/a.cs::$DATA", "C5")):
            with self.subTest(rel=rel):
                self.assert_blocked(str(self.game) + os.sep + rel, control)

    def test_godot_files(self):
        for role in ("builder", "qa", "human"):
            for name in ("Boot.tscn.", "Boot.tscn ", "Boot.tscn::$DATA", "Boot.TSCN", "P.scn:x",
                         "x.tres. .", "World.cs.uid::$DATA", "Shape.Res", "a.png.import.", "project.godot::$DATA",
                         "Export_Presets.cfg ", "OVERRIDE.CFG", "project.binary.", ".tscn", ".godot.", ".GODOT/x.cs",
                         "Hall.LMBAKE ", "Boot.tscn.Remap.", "World.cs.remap::$DATA"):
                with self.subTest(role=role, name=name):
                    self.assert_blocked(str(self.game / "Assets" / "Scenes") + os.sep + name, "C24", role)

    def test_names_that_only_look_like_godot_files_are_allowed(self):
        for name in ("Boot.tscn.txt", "tscn", "uid.cs", "Assets.cs", "notes.txt:x.tscn", "project.godot.md", "override.cfgx",
                     "myoverride.cfg", "godot/Loader.cs", ".godotx/Loader.cs", "import/Loader.cs", "Water.gdshader",
                     "Hall.exr", "lmbake", "Remap.cs", "keys.remap.json"):
            with self.subTest(name=name):
                self.assert_allowed(str(self.game / "Assets" / "Game") + os.sep + name)

    def test_only_the_first_folder_inside_the_game_is_judged(self):
        self.assert_allowed(self.game / "Assets" / "Game" / "docs" / "Help.cs")
        self.assert_allowed(self.game / "Assets" / "Sim" / "Tests" / "Fixture.cs")


class GameJsonInsideAProtectedFolderTests(JudgeBase):
    """A game.json inside a protected folder makes a nearer game root. The rule of the game above still holds."""

    def plant(self, rel):
        folder = self.game / rel
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "game.json").write_text('{"slug": "planted"}', encoding="utf-8")

    def test_the_older_folders(self):
        for folder, rel, control in (("docs", "docs/spec.md", "C3"), ("tests", "tests/a.cs", "C5"),
                                     ("SimTests", "SimTests/Program.cs", "C5"),
                                     ("requests", "requests/R-0001.json", "C25"),
                                     ("Assets/Tests", "Assets/Tests/BootTest.cs", "C5"),
                                     ("Assets/Tests/Deep", "Assets/Tests/Deep/x.cs", "C5"),
                                     ("docs/deep/er", "docs/deep/er/notes.md", "C3"),
                                     (".claude", ".claude/settings.json", "C3"),
                                     (".claude/agents", ".claude/agents/builder.md", "C3"),
                                     (".studio", ".studio/events.jsonl", "C16")):
            with self.subTest(folder=folder):
                self.plant(folder)
                self.assert_blocked(self.game / rel, control)
                if folder in ("requests", ".claude", ".claude/agents", ".studio"):
                    self.assert_blocked(self.game / rel, control, "qa")
                else:
                    self.assert_allowed(self.game / rel, "qa")
                (self.game / folder / "game.json").unlink()

    def test_a_game_inside_a_game_keeps_both_sets_of_rules(self):
        self.plant("Assets/Game/Data")
        inner = self.game / "Assets" / "Game" / "Data"
        self.assert_allowed(inner / "Table.cs")
        self.assert_allowed(inner / "Assets" / "Sim" / "World.cs")
        self.assert_blocked(inner / "tests" / "a.cs", "C5")
        self.assert_blocked(inner / "docs" / "spec.md", "C3")
        self.assert_blocked(inner / ".claude" / "settings.json", "C3")

    def test_a_game_that_lives_under_a_folder_with_a_protected_name(self):
        """No game.json above it, so the folder's name means nothing."""
        for shelf in ("docs", "tests", "experiments", "requests", "SimTests"):
            with self.subTest(shelf=shelf):
                home = self.tmp / "shelf" / shelf / "mygame"
                (home / "Assets" / "Game").mkdir(parents=True)
                (home / "game.json").write_text('{"slug": "mygame"}', encoding="utf-8")
                self.assert_allowed(home / "Assets" / "Game" / "a.cs")
                self.assert_allowed(home / "notes.md")
                self.assert_blocked(home / "tests" / "a.cs", "C5")
                self.assert_blocked(home / "docs" / "spec.md", "C3")

    def test_a_worktree_of_the_game_kept_under_its_own_claude_folder(self):
        """.claude/worktrees/<name> leading to a game is a place to work; any other .claude folder is not."""
        self.plant(".claude/worktrees/w")
        tree = self.game / ".claude" / "worktrees" / "w"
        self.assert_allowed(tree / "Assets" / "Game" / "a.cs")
        self.assert_blocked(tree / "tests" / "a.cs", "C5")
        self.assert_blocked(tree / ".claude" / "settings.json", "C3")
        self.assert_blocked(self.game / ".claude" / "worktrees" / "empty" / "a.cs", "C3")
        self.assert_blocked(self.game / ".claude" / "worktrees" / "settings.json", "C3")
        self.plant(".claude/elsewhere/w")
        self.assert_blocked(self.game / ".claude" / "elsewhere" / "w" / "a.cs", "C3")


class LexicalPathTests(JudgeBase):
    """The path as written is judged as well as where it leads: a protected name that is a junction is still that name."""

    def link(self, rel, target_rel):
        link, target = self.game / rel, self.game / target_rel
        target.mkdir(parents=True, exist_ok=True)
        if link.exists():
            link.rmdir()
        if not junction(link, target):
            self.skipTest("a junction cannot be made here")
        self.addCleanup(unlink, link)

    def test_a_protected_folder_that_is_a_junction(self):
        for rel, file, control in (("tests", "a.cs", "C5"), ("docs", "spec.md", "C3"), ("requests", "R-0001.json", "C25")):
            with self.subTest(rel=rel):
                self.link(rel, "kept-" + rel)
                self.assert_blocked(self.game / rel / file, control)
                self.assert_blocked(self.game / rel / "sub" / file, control)
                self.assert_blocked(rel + "/" + file, control, cwd=self.game)
                if rel == "requests":
                    self.assert_blocked(self.game / rel / file, control, "qa")
                else:
                    self.assert_allowed(self.game / rel / file, "qa")

    def test_a_junction_with_an_ordinary_name_is_judged_where_it_leads(self):
        self.link("Assets/Linked", "Assets/Game")
        self.assert_allowed(self.game / "Assets" / "Linked" / "a.cs")
        self.link("Assets/Peek", "tests")
        self.assert_blocked(self.game / "Assets" / "Peek" / "a.cs", "C5")

    def test_a_game_reached_through_a_junction_is_still_the_builders_to_work_in(self):
        outside = self.tmp / "way-in"
        if not junction(outside, self.game):
            self.skipTest("a junction cannot be made here")
        self.addCleanup(unlink, outside)
        self.assert_allowed(outside / "Assets" / "Game" / "a.cs")
        self.assert_allowed(outside / "Assets" / "Game" / "docs" / "Help.cs")
        self.assert_blocked(outside / "tests" / "a.cs", "C5")
        self.assert_blocked(outside / "game.json", "C3")


class DevicePathTests(JudgeBase):
    r"""A \\?\ or \\.\ path that names neither a drive nor a share cannot be placed, so no agent may use it."""

    PATHS = ("\\\\?\\GLOBALROOT\\Device\\HarddiskVolume3\\games\\g\\tests\\a.cs",
             "\\\\.\\GLOBALROOT\\Device\\HarddiskVolume3\\games\\g\\docs\\spec.md",
             "//?/GLOBALROOT/Device/HarddiskVolume3/games/g/requests/R-0001.json",
             "\\\\?\\Volume{b75e2c83-0000-0000-0000-602f00000000}\\games\\g\\SimTests\\Tests.cs",
             "\\\\?\\Volume{b75e2c83-0000-0000-0000-602f00000000}\\games\\g\\Assets\\Game\\a.cs",
             "\\\\.\\HarddiskVolume3\\games\\g\\tests\\a.cs")

    @unittest.skipUnless(os.name == "nt", "device paths are a Windows spelling")
    def test_the_builder_is_refused_a_device_path_that_cannot_be_placed(self):
        for path in self.PATHS:
            with self.subTest(path=path):
                self.assert_blocked(path, "C5")

    @unittest.skipUnless(os.name == "nt", "device paths are a Windows spelling")
    def test_so_is_every_other_agent_and_the_person_is_not(self):
        for role in ("qa", "tech-lead", "system"):
            with self.subTest(role=role):
                self.assert_blocked(self.PATHS[0], "C5", role)
        self.assert_allowed(self.PATHS[0], "human")

    @unittest.skipUnless(os.name == "nt", "device paths are a Windows spelling")
    def test_a_device_path_to_a_drive_or_share_is_judged_as_the_plain_path(self):
        allowed = self.game / "Assets" / "Game" / "a.cs"
        self.assert_allowed("\\\\?\\" + str(allowed))
        self.assert_allowed("\\\\.\\" + str(allowed))
        self.assert_blocked("\\\\?\\" + str(self.game / "tests" / "a.cs"), "C5")


class PathAsTheToolReadsItTests(JudgeBase):
    """The write tools trim the path and expand ~ before writing, so the hook judges that path."""

    def test_whitespace_around_the_path_changes_nothing(self):
        g = str(self.game)
        for path, control in ((" " + g + os.sep + "tests" + os.sep + "a.cs", "C5"),
                              ("\t" + g + os.sep + "docs" + os.sep + "spec.md", "C3"),
                              ("\n" + g + os.sep + "requests" + os.sep + "R-0001.json", "C25"),
                              (g + os.sep + "game.json\t", "C3"), (g + os.sep + "game.json\n", "C3"),
                              (str(self.root / "studio.json") + "\u3000", "C3"),
                              ("\ufeff" + g + os.sep + "tests" + os.sep + "a.cs", "C5"),
                              (str(self.root / ".studio" / "events.jsonl") + " \t", "C16")):
            with self.subTest(path=path):
                self.assert_blocked(path, control)
        for role in ("builder", "qa"):
            with self.subTest(role=role):
                self.assert_blocked(g + os.sep + "Assets" + os.sep + "Scenes" + os.sep + "Boot.tscn\t", "C24", role)

    def test_whitespace_and_byte_order_marks_mixed_in_any_order(self):
        """The tools trim both together, so a mark hidden behind a space is trimmed too."""
        g = str(self.game) + os.sep
        for rel, control in (("game.json", "C3"), ("docs" + os.sep + "spec.md", "C3"), ("tests" + os.sep + "x", "C5")):
            for before, after in (("\ufeff \ufeff", ""), (" \ufeff \ufeff", ""), ("", "\ufeff \ufeff"),
                                  ("", " \ufeff \ufeff "), ("\ufeff\t\ufeff\n \ufeff", "\u3000\ufeff \ufeff\t")):
                with self.subTest(rel=rel, before=before, after=after):
                    self.assert_blocked(before + g + rel + after, control)
            with self.subTest(rel=rel, relative=True):
                self.assert_blocked("\ufeff \ufeff" + rel.replace(os.sep, "/"), control, cwd=self.game)
        self.assert_allowed("\ufeff \ufeff" + g + "Assets" + os.sep + "Game" + os.sep + "a.cs \ufeff \ufeff")

    def test_a_home_relative_path_is_judged_where_it_lands(self):
        home = self.game.parent / "home"
        (home / "g" / "tests").mkdir(parents=True)
        (home / "g" / "game.json").write_text('{"slug": "g"}', encoding="utf-8")
        env = {"USERPROFILE": str(home), "HOME": str(home)}
        self.assert_blocked("~/g/tests/a.cs", "C5", **env)
        self.assert_blocked("~" + os.sep + "g" + os.sep + "game.json", "C3", **env)
        self.assert_allowed("~/g/Assets/Game/a.cs", **env)

    def test_a_cwd_that_is_not_text_does_not_lift_a_rule(self):
        r = self.hook("protect_tests.py", {"hook_event_name": "PreToolUse", "tool_name": "Edit",
                      "tool_input": {"file_path": str(self.game / "tests" / "a.cs")}, "cwd": 5},
                      STUDIO_ROLE="builder")
        self.assertEqual(r.returncode, 2, r.stderr)

    def test_the_role_is_read_without_regard_to_case_or_spaces(self):
        for role in ("Builder", "BUILDER", "builder ", " builder\t"):
            with self.subTest(role=role):
                r = self.judge(self.game / "tests" / "a.cs", role)
                self.assertEqual(r.returncode, 2, r.stderr)


class BuilderGuardFileTests(JudgeBase):
    """C3: the builder may not write the files that guard it: its studio's hooks, tools, catalog, templates and
    dashboard, and a .claude folder. Nor may an agent of another studio role. The studio is the folder the hook itself runs from."""

    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home studio"
        (self.home / "hooks").mkdir(parents=True)
        shutil.copy(REPO / "hooks" / "protect_tests.py", self.home / "hooks" / "protect_tests.py")
        shutil.copytree(REPO / "tools", self.home / "tools", ignore=shutil.ignore_patterns("__pycache__"))

    def run_home(self, path, role="builder"):
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(path)}, "cwd": str(self.home)}
        r = subprocess.run([sys.executable, str(self.home / "hooks" / "protect_tests.py")], input=json.dumps(payload),
                           capture_output=True, text=True, env=dict(self.env, STUDIO_ROLE=role))
        return r.returncode, r.stderr

    def test_the_studios_own_folders(self):
        for rel in ("hooks/protect_tests.py", "hooks/budget_guard.py", "hooks/new_hook.py", "tools/factory_common.py",
                    "tools/sub/x.py", "catalog/godot/lighting.json", "catalog/godot/new.json", "templates/x/ticket.md",
                    "templates/godot-game/Assets/Game/Boot.cs", "dashboard/server.py", ".claude/settings.json",
                    ".claude/settings.local.json", ".claude/agents/builder.md", "HOOKS/protect_tests.py",
                    "tools./checks.py", "Catalog/godot/camera.json"):
            with self.subTest(rel=rel):
                code, err = self.run_home(str(self.home) + os.sep + rel.replace("/", os.sep))
                self.assertEqual(code, 2, rel)
                self.assertIn("BLOCKED [C3]", err)

    def test_the_game_template_is_guarded_though_it_is_itself_a_game(self):
        template = self.home / "templates" / "godot-game"
        (template / "Assets" / "Game").mkdir(parents=True)
        (template / "game.json").write_text((self.game / "game.json").read_text(encoding="utf-8"), encoding="utf-8")
        code, err = self.run_home(template / "Assets" / "Game" / "Boot.cs")
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED [C3]", err)

    def test_another_copy_of_the_studio_is_guarded_too(self):
        other = self.tmp / ".claude" / "worktrees" / "other"
        (other / "hooks").mkdir(parents=True)
        (other / "studio.json").write_text("{}", encoding="utf-8")
        for rel, code in (("hooks/protect_tests.py", 2), ("tools/x.py", 2), ("catalog/godot/a.json", 2),
                          (".claude/settings.json", 2), ("README.md", 0), ("notes/a.md", 0)):
            with self.subTest(rel=rel):
                self.assertEqual(self.run_home(other / rel)[0], code)

    def test_the_rest_of_the_studio_is_untouched_and_so_are_those_who_work_on_it(self):
        for rel in ("README.md", "games/g/Assets/Game/a.cs", "hooks.md", "toolsx/a.py", "notes/hooks/a.py"):
            with self.subTest(rel=rel):
                self.assertEqual(self.run_home(self.home / rel), (0, ""))
        for rel in ("hooks/protect_tests.py", "catalog/godot/lighting.json", ".claude/settings.json"):
            for role in ("tech-lead", "qa"):
                with self.subTest(role=role, rel=rel):
                    code, err = self.run_home(self.home / rel, role)
                    self.assertEqual(code, 2)
                    self.assertIn("BLOCKED [C3]", err)
            for role in ("system", "human"):
                with self.subTest(role=role, rel=rel):
                    self.assertEqual(self.run_home(self.home / rel, role), (0, ""))

    def test_a_claude_folder_inside_a_game(self):
        self.assert_blocked(self.game / ".claude" / "settings.json", "C3")
        self.assert_blocked(self.game / "Assets" / ".CLAUDE" / "settings.local.json", "C3")
        self.assert_allowed(self.game / "Assets" / "Game" / "claude.cs")
        self.assert_allowed(self.game / "Assets" / "Game" / "hooks" / "Hook.cs")
        self.assert_allowed(self.game / "Assets" / "Game" / "tools" / "Tool.cs")

    def test_a_claude_folder_where_no_game_or_studio_is_found(self):
        code, err = self.run_home(self.tmp / "elsewhere" / ".claude" / "settings.json")
        self.assertEqual(code, 2)

    def test_a_game_that_lives_under_a_claude_folder_is_still_the_builders_to_work_in(self):
        tree = self.tmp / ".claude" / "worktrees" / "w"
        (tree / "Assets" / "Game").mkdir(parents=True)
        (tree / "game.json").write_text((self.game / "game.json").read_text(encoding="utf-8"), encoding="utf-8")
        self.assert_allowed(tree / "Assets" / "Game" / "a.cs")
        self.assert_blocked(tree / "tests" / "a.cs", "C5")
        self.assert_blocked(tree / ".claude" / "settings.json", "C3")

    def test_a_studio_that_lives_under_a_claude_folder_keeps_its_rules_and_no_more(self):
        nested = self.tmp / ".claude" / "worktrees" / "s"
        shutil.copytree(self.home, nested)
        run = lambda rel: subprocess.run([sys.executable, str(nested / "hooks" / "protect_tests.py")],
                                         input=json.dumps({"tool_name": "Write", "cwd": str(nested),
                                                           "tool_input": {"file_path": str(nested / rel)}}),
                                         capture_output=True, text=True, env=dict(self.env, STUDIO_ROLE="builder")).returncode
        self.assertEqual([run("README.md"), run("hooks/x.py"), run(".claude/settings.json")], [0, 2, 2])


class GodotTestFolderTests(JudgeBase):
    """C5: Assets/Tests holds the tests Godot runs (BootTest.cs). They grade the builder, so QA writes them."""

    def test_the_builder_may_not_write_under_assets_tests(self):
        for rel in ("Assets/Tests/BootTest.cs", "Assets/Tests/Deep/LightTests.cs", "Assets/Tests/New.cs",
                    "assets/TESTS/Deep/x.cs", "Assets/Tests./BootTest.cs", "Assets/Tests/notes.txt", "Assets/Tests"):
            with self.subTest(rel=rel):
                self.assert_blocked(str(self.game) + os.sep + rel.replace("/", os.sep), "C5")

    def test_it_holds_when_no_game_can_be_found_above_the_file(self):
        self.assert_blocked(self.root.parent / "nogame" / "Assets" / "Tests" / "Deep" / "x.cs", "C5")

    def test_qa_may_and_other_assets_folders_are_the_builders(self):
        self.assert_allowed(self.game / "Assets" / "Tests" / "Deep" / "LightTests.cs", "qa")
        self.assert_allowed(self.game / "Assets" / "Game" / "Tests" / "x.cs")
        self.assert_allowed(self.game / "Assets" / "Sim" / "Tests" / "Fixture.cs")
        self.assert_allowed(self.game / "Assets" / "TestsHelper.cs")


class NewRulesFailClosedTests(JudgeBase):
    def setUp(self):
        super().setUp()
        self.mod = load_hook("protect_tests")
        lonely = self.tmp / "lonely" / "hooks"
        lonely.mkdir(parents=True)
        shutil.copy(REPO / "hooks" / "protect_tests.py", lonely / "protect_tests.py")
        self.script = lonely / "protect_tests.py"

    def run_main(self, path, role="builder"):
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(path)}, "cwd": str(self.game)}
        err = io.StringIO()
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": role}), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), \
                mock.patch.object(sys, "stderr", err):
            return self.mod.main(), err.getvalue()

    def targets(self):
        return ((self.game / "game.json", "C3"), (self.root / "studio.json", "C3"),
                (self.root / ".studio" / "events.jsonl", "C16"), (self.events, "C16"))

    def test_event_emission_raising_still_blocks(self):
        for boom in (RuntimeError("boom"), SystemExit(0)):
            with mock.patch.object(fc, "emit", side_effect=boom):
                for path, control in self.targets():
                    with self.subTest(raised=type(boom).__name__, path=str(path)):
                        code, err = self.run_main(path)
                        self.assertEqual(code, 2)
                        self.assertIn("BLOCKED [%s]" % control, err)

    def test_helpers_raising_still_blocks(self):
        with mock.patch.object(fc, "find_game_root", side_effect=RuntimeError("boom")), \
                mock.patch.object(fc, "current_role", side_effect=RuntimeError("boom")), \
                mock.patch.object(fc, "project_slug", side_effect=RuntimeError("boom")):
            for path, control in self.targets():
                with self.subTest(path=str(path)):
                    self.assertEqual(self.run_main(path)[0], 2)
            self.assertEqual(self.run_main(self.game / "game.json", "qa")[0], 0)

    def test_without_factory_common(self):
        for path, control in self.targets():
            with self.subTest(path=str(path)):
                r = subprocess.run([sys.executable, str(self.script)],
                                   input=json.dumps({"tool_input": {"file_path": str(path)}, "cwd": str(self.game)}),
                                   capture_output=True, text=True, env=dict(self.env, STUDIO_ROLE="builder"))
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("BLOCKED [%s]" % control, r.stderr)

    def test_a_game_root_that_does_not_contain_the_file_is_not_trusted(self):
        """If the helper names a game the path is not inside, judge the whole path instead of nothing."""
        with mock.patch.object(fc, "find_game_root", return_value=self.tmp / "some" / "other" / "game"):
            for rel, _ in BUILDER_TARGETS:
                self.assertEqual(self.run_main(self.game / rel)[0], 2, rel)
            self.assertEqual(self.run_main(self.game / "Assets" / "Sim" / "World.cs")[0], 0)

    @unittest.skipUnless(os.name == "nt", "drive letters")
    def test_event_log_on_another_drive_is_another_file(self):
        with mock.patch.dict(os.environ, {"STUDIO_EVENTS": "C:\\zz-studio-test\\log.jsonl"}):
            for target, code in (("C:\\zz-studio-test\\log.jsonl", 2), ("\\\\?\\C:\\zz-studio-test\\log.jsonl", 2),
                                 ("//./c:/zz-studio-test/LOG.jsonl.", 2),
                                 ("D:\\zz-studio-test\\log.jsonl", 0), ("\\\\?\\D:\\zz-studio-test\\log.jsonl", 0),
                                 ("//./D:/zz-studio-test/log.jsonl", 0),
                                 ("C:\\zz-studio-test\\other\\log.jsonl", 0)):
                with self.subTest(target=target):
                    self.assertEqual(self.run_main(target)[0], code)

    @unittest.skipUnless(os.name == "nt", "drive letters")
    def test_drive_letter_case_does_not_matter_when_the_path_cannot_be_resolved(self):
        with mock.patch.dict(os.environ, {"STUDIO_EVENTS": "C:\\zz-studio-test\\log.jsonl"}), \
                mock.patch.object(Path, "resolve", side_effect=OSError("cannot resolve")):
            self.assertEqual(self.run_main("c:\\ZZ-studio-test\\LOG.jsonl.")[0], 2)
            self.assertEqual(self.run_main("c:\\zz-studio-test\\Assets\\Sim\\World.cs")[0], 0)

    def test_an_unreadable_studio_events_value_is_not_a_way_in(self):
        for value in ("::", "*?<>|", " ", "x" * 5000, "\\\\?\\", "//", "C:"):
            # Some of these are good names elsewhere than on Windows, and the event is written in the current folder.
            with self.subTest(value=value), contextlib.chdir(self.root), mock.patch.dict(os.environ, {"STUDIO_EVENTS": value}):
                self.assertEqual(self.run_main(self.game / "tests" / "a.cs")[0], 2)
                self.assertEqual(self.run_main(self.game / "game.json")[0], 2)
                self.assertEqual(self.run_main(self.root / ".studio" / "events.jsonl")[0], 2)
                self.assertEqual(self.run_main(self.game / "Assets" / "A.tscn", "qa")[0], 2)
                self.assertEqual(self.run_main(self.game / "Assets" / "Sim" / "World.cs")[0], 0)


class OtherToolsBrokenTests(MalformedBase):
    """C3, C14, C16: the hooks lean on tools/factory_common.py alone, and the log on that and tools/studio_events.py.

    Every hook in hooks/ is asked, also one that comes later: `ASKED` says what, and a hook that is not in it is a fault here.
    """
    # hook -> (the call it is told of, what a sound one answers): exit code and the beginning of what it says.
    ASKED = {"protect_tests.py": (("PreToolUse", "Edit", {"file_path": "tests/x.py"}), (2, "BLOCKED [C5] ")),
             "shell_guard.py": (("PreToolUse", "Bash", {"command": "echo x > tests/x.py"}), (2, "BLOCKED [C5] ")),
             "session_facts.py": (("SessionStart", "", {}), (0, "")),
             "keep_going.py": (("Stop", "", {}), (0, "")),
             "emit_event.py": (("PostToolUse", "Edit", {"file_path": "x.cs"}), (0, "")),
             "budget_guard.py": (("PreToolUse", "Edit", {"file_path": "x.cs"}), (2, "BLOCKED [C14]"))}  # after the call above, with a cap of 1

    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home"
        for folder in ("hooks", "tools"):
            shutil.copytree(REPO / folder, self.home / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / "studio.json").write_text('{"budgets": {"tool_calls_per_ticket": 1}}', encoding="utf-8")
        self.hooks = hooks_there_are()

    def run_hook(self, hook, **env):
        """Its answer about the call in ASKED, as the builder of a ticket and in the game's folder."""
        event, tool, tool_input = self.ASKED[hook][0]
        if "file_path" in tool_input:
            tool_input = {"file_path": str(self.game / tool_input["file_path"])}
        payload = {"hook_event_name": event, "tool_name": tool, "tool_input": tool_input, "cwd": str(self.game), "session_id": "s1"}
        r = subprocess.run([sys.executable, str(self.home / "hooks" / hook)], input=json.dumps(payload), capture_output=True,
                           text=True, env=dict(self.env, STUDIO_ROLE="builder", STUDIO_TICKET="T-0001", **env))
        return r.returncode, r.stderr[:13]

    def test_every_hook_is_asked(self):
        self.assertEqual([hook for hook in self.hooks if hook not in self.ASKED], [], "say in ASKED what it is to be asked")

    def test_a_fault_in_any_other_tool_stops_no_guard_and_loses_no_event(self):
        for sound in (("factory_common.py", "studio_events.py"), ("factory_common.py",)):
            for path in (self.home / "tools").glob("*.py"):
                if path.name not in sound:
                    path.write_text("raise RuntimeError('broken')\n", encoding="utf-8")
            self.events.unlink(missing_ok=True)
            for hook in self.ASKED:  # emit_event before budget_guard: the one counts what the other wrote
                if hook in self.hooks:
                    with self.subTest(sound=sound, hook=hook):
                        self.assertEqual(self.run_hook(hook), self.ASKED[hook][1])
            with self.subTest(sound=sound):
                wanted = {"protect_tests.py": ("C5", None), "shell_guard.py": ("C5", None), "emit_event.py": (None, None), "budget_guard.py": ("C14", 1)}
                self.assertEqual([(e["control"], e["data"].get("cap")) for e in self.log()],
                                 [wanted[hook] for hook in self.ASKED if hook in self.hooks and hook in wanted])
                self.assertEqual({e["project"] for e in self.log()}, {"demo"})

    def broken(self, path):
        """Break this file in one way after the other, the last time by taking it away."""
        for text in ("raise RuntimeError('broken')\n", "def broken(:\n", "import sys\nsys.exit(0)\n", "", None):
            path.unlink(missing_ok=True)
            if text is not None:
                path.write_text(text, encoding="utf-8")
            yield text

    def test_no_guard_of_the_files_opens_when_the_helper_itself_is_broken(self):
        """C3, C5: tools/factory_common.py too can be broken, or end the program that loads it."""
        for text in self.broken(self.home / "tools" / "factory_common.py"):
            for hook in ("protect_tests.py", "shell_guard.py"):
                if hook in self.hooks:
                    with self.subTest(factory_common=text, hook=hook):
                        self.assertEqual(self.run_hook(hook), self.ASKED[hook][1])

    def test_no_guard_of_the_files_opens_when_a_part_of_it_is_broken(self):
        """C3, C5: the other files in hooks/ are parts of a guard. A command that nobody can read is a no for the builder."""
        for part in sorted(path.name for path in (self.home / "hooks").glob("*.py") if path.name not in self.hooks):
            sound = (self.home / "hooks" / part).read_bytes()
            for text in self.broken(self.home / "hooks" / part):
                for hook in ("protect_tests.py", "shell_guard.py"):
                    if hook in self.hooks:
                        with self.subTest(part=part, text=text, hook=hook):
                            code, said = self.run_hook(hook)
                            self.assertEqual((code, said[:9]), (2, "BLOCKED ["))
            (self.home / "hooks" / part).write_bytes(sound)


class HookInputTests(MalformedBase):
    """What a hook is given is UTF-8. On Windows a program reads a pipe in the system's code page unless it says otherwise,
    and a sign that this page does not know would be an error: no decision, so the call would go through."""

    def ask(self, hook, event, tool, tool_input, page):
        """Start it as the builder of a ticket, on a machine with this code page."""
        payload = {"hook_event_name": event, "tool_name": tool, "tool_input": tool_input, "cwd": str(self.game)}
        return subprocess.run([sys.executable, str(REPO / "hooks" / hook)], capture_output=True, input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                              env=dict(self.env, STUDIO_ROLE="builder", STUDIO_TICKET="T-0001", PYTHONIOENCODING=page))

    def test_what_a_guard_says_is_utf_8_too(self):
        """The name of the file is in it, and Claude Code reads it as UTF-8."""
        name = "Gr\u00fc\u00dfe \u4e16\u754c.tscn"
        for hook, tool, tool_input in (("protect_tests.py", "Write", {"file_path": str(self.game / name)}),
                                       ("shell_guard.py", "Bash", {"command": "echo x > '%s'" % name})):
            for page in ("cp1252", "ascii", "utf-8"):
                with self.subTest(hook=hook, page=page):
                    r = self.ask(hook, "PreToolUse", tool, tool_input, page)
                    self.assertEqual((r.returncode, name.encode("utf-8") in r.stderr), (2, True), r.stderr)

    def test_signs_that_the_code_page_does_not_know_open_nothing(self):
        asked = OtherToolsBrokenTests.ASKED
        with open(self.events, "w", encoding="utf-8") as fh:
            for _ in range(3):  # the cap of the test studio
                fh.write(json.dumps({"type": "tool.used", "ticket": "T-0001", "project": "demo", "actor": "builder"}) + "\n")
        for hook in ("protect_tests.py", "shell_guard.py", "budget_guard.py", "emit_event.py"):
            (event, tool, tool_input), answer = asked[hook]
            if "file_path" in tool_input:
                tool_input = {"file_path": str(self.game / tool_input["file_path"])}
            for text in ("plain", "a \u201cquoted\u201d word", "\u4e16\u754c \U0001f600"):
                for page in ("cp1252", "ascii", "utf-8"):
                    with self.subTest(hook=hook, text=text, page=page):
                        before = len(self.log())
                        r = self.ask(hook, event, tool, dict(tool_input, content=text), page)
                        self.assertEqual((r.returncode, r.stderr[:13].decode("ascii")), answer)
                        self.assertEqual(len(self.log()), before + 1)


class BudgetCapTests(MalformedBase):
    """C14: a cap that cannot be read is the default cap, not no cap. And the builder cannot move it."""

    def seed(self, n):
        with open(self.events, "a", encoding="utf-8") as fh:
            for _ in range(n):
                fh.write(json.dumps({"type": "tool.used", "ticket": "T-0001", "project": "demo", "actor": "builder"}) + "\n")

    def call(self):
        return self.hook("budget_guard.py", {"hook_event_name": "PreToolUse", "tool_name": "Edit",
                         "tool_input": {}, "cwd": str(self.game)}, STUDIO_TICKET="T-0001", STUDIO_ROLE="builder")

    def used_at_block(self):
        return self.stops()[-1]["data"]

    def test_default_is_150_and_matches_the_studio_file(self):
        mod = load_hook("budget_guard")
        self.assertEqual(mod.DEFAULT_BUDGET, 150)
        shipped = json.loads((REPO / "studio.json").read_text(encoding="utf-8"))
        self.assertEqual(shipped["budgets"]["tool_calls_per_ticket"], mod.DEFAULT_BUDGET)

    def test_unreadable_cap_is_the_default_cap(self):
        good = {"version": "0.1.0", "projects": []}
        cases = {
            "word": json.dumps(dict(good, budgets={"tool_calls_per_ticket": "lots"})),
            "null": json.dumps(dict(good, budgets={"tool_calls_per_ticket": None})),
            "list": json.dumps(dict(good, budgets={"tool_calls_per_ticket": [3]})),
            "object": json.dumps(dict(good, budgets={"tool_calls_per_ticket": {"n": 3}})),
            "true": json.dumps(dict(good, budgets={"tool_calls_per_ticket": True})),
            "infinity": '{"budgets": {"tool_calls_per_ticket": 1e999}}',
            "nan": '{"budgets": {"tool_calls_per_ticket": NaN}}',
            "empty string": json.dumps(dict(good, budgets={"tool_calls_per_ticket": ""})),
            "budgets is a list": json.dumps(dict(good, budgets=[1])),
            "budgets is a string": json.dumps(dict(good, budgets="x")),
            "budgets is null": json.dumps(dict(good, budgets=None)),
            "no budgets": json.dumps(good),
            "no key": json.dumps(dict(good, budgets={})),
            "file is a list": "[]",
            "file is a number": "5",
            "file is null": "null",
            "file is broken": "{",
            "file is empty": "",
            "file is deeply nested": "[" * 200000,
        }
        self.seed(149)
        for name, text in cases.items():
            with self.subTest(studio_json=name):
                (self.root / "studio.json").write_text(text, encoding="utf-8")
                self.assertEqual(self.call().returncode, 0, "149 of 150 is under the default cap")
        self.seed(1)
        for name, text in cases.items():
            with self.subTest(studio_json=name):
                (self.root / "studio.json").write_text(text, encoding="utf-8")
                r = self.call()
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertEqual(self.used_at_block(), {"used": 150, "cap": 150})

    def test_missing_studio_json_is_the_default_cap(self):
        (self.root / "studio.json").unlink()
        self.seed(149)
        self.assertEqual(self.call().returncode, 0)
        self.seed(1)
        self.assertEqual(self.call().returncode, 2)

    def test_readable_caps_are_used_as_written(self):
        self.seed(5)
        for written, cap, blocked in ((5, 5, True), (6, 6, False), ("5", 5, True), (5.0, 5, True),
                                      (0, 0, True), (-1, -1, True), (1000, 1000, False)):
            with self.subTest(written=written):
                (self.root / "studio.json").write_text(
                    json.dumps({"budgets": {"tool_calls_per_ticket": written}}), encoding="utf-8")
                r = self.call()
                self.assertEqual(r.returncode, 2 if blocked else 0, r.stderr)
                if blocked:
                    self.assertEqual(self.used_at_block(), {"used": 5, "cap": cap})

    def test_the_probes_from_the_review_are_now_refused(self):
        """Renaming the slug, raising the cap and wiping the log all need a write the hook now blocks."""
        for path, control in ((self.game / "game.json", "C3"), (self.root / "studio.json", "C3"),
                              (self.events, "C16"), (self.root / ".studio" / "events.jsonl", "C16")):
            r = self.hook("protect_tests.py", {"tool_name": "Write", "tool_input": {"file_path": str(path)},
                          "cwd": str(self.game)}, STUDIO_ROLE="builder", STUDIO_TICKET="T-0001")
            self.assertEqual(r.returncode, 2, str(path))
            self.assertIn("BLOCKED [%s]" % control, r.stderr)


class SmallGapTests(MalformedBase):
    def test_deeply_nested_game_json_is_reported_as_not_valid(self):
        import game_schema
        self.break_game_json(MORE_MALFORMED["deeply nested"])
        problems = game_schema.validate_file(self.game / "game.json")
        self.assertEqual(len(problems), 1)
        self.assertIn("game.json is not valid JSON", problems[0])
        self.assertIn("nested too deep", problems[0])

    def scaffold_with_template(self, raw):
        import new_game
        tpl = self.root / "templates" / "godot-game"
        (tpl / "Assets" / "Sim").mkdir(parents=True, exist_ok=True)
        (tpl / "Assets" / "Sim" / "World.cs").write_text("// x", encoding="utf-8")
        (tpl / "game.json").write_bytes(raw)
        return new_game.scaffold("g1", "G1", self.tmp / "out", root=self.root)

    def test_new_game_refuses_a_template_game_json_that_is_not_an_object(self):
        before = (self.root / "studio.json").read_text(encoding="utf-8")
        for name in ("list", "string", "number", "null"):
            with self.subTest(template_game_json=name):
                with self.assertRaises(SystemExit) as ctx:
                    self.scaffold_with_template(MALFORMED[name])
                self.assertIn("game.json", str(ctx.exception))
                self.assertIn("must be a JSON object", str(ctx.exception))
                self.assertFalse((self.tmp / "out" / "g1").exists(), "nothing may be left behind")
                self.assertEqual((self.root / "studio.json").read_text(encoding="utf-8"), before)
                self.assertEqual([e for e in self.log() if e["type"] == "project.created"], [])

    def test_new_game_still_accepts_what_it_accepted(self):
        for name, raw in (("broken", b"{"), ("deeply nested", MORE_MALFORMED["deeply nested"]),
                          ("object", b'{"slug": "x", "extra": 1}')):
            with self.subTest(template_game_json=name):
                target = self.scaffold_with_template(raw)
                game = json.loads((target / "game.json").read_text(encoding="utf-8"))
                self.assertEqual((game["slug"], game["title"]), ("g1", "G1"))
                shutil.rmtree(target)


if __name__ == "__main__":
    unittest.main()
