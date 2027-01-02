"""The first piece of a game lands sooner: a test that a builder calls wrong is looked at beside the builder, and both save in one copy (C12, C5).

The copies are real git repositories (test_a_worktree.Repos), and who is at work is what the hooks would have written into the trace.
"""
import contextlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import test_a_worktree
import test_p_page_run
import test_p_whats_next
from studio_case import REPO, on_the_page, remove_tree
from test_a_worktree import write

import factory_common as fc
import godot_run
import protect_tests
import pulse
import records
import request_schema
import studio_events
import studio_view
import tests_first
import ticket
import whats_next
import worktree

WRONG = "T-0001: a test is wrong"


class Beside(test_a_worktree.Repos):
    """A copy in which the builder and qa can be at work at once."""

    def at_work(self, role, tid="T-0001", who=None, project="pong"):
        """An agent in this role begins, and its first call names the ticket, as hooks/emit_event.py writes it."""
        data = {"agent_id": who or role + "-1", "agent_type": role, "session_id": "s1"}
        fc.emit("agent.started", role + " started", project="studio", actor=role, data=dict(data, hook_event="SubagentStart"))
        fc.emit("tool.used", "Bash", project=project, actor=role, ticket=tid, data=dict(data, tool_name="Bash"))

    def wrote(self, role, *names, tid="T-0001", who=None):
        """A call of this agent has written these files of the game in the ticket's copy, as hooks/emit_event.py notes it."""
        fc.emit("tool.used", "Bash", project="pong", actor=role, ticket=tid, data={"agent_id": who or role + "-1", "agent_type": role, "session_id": "s1", "tool_name": "Bash",
                                                                                   "wrote": ["pong-%s/games/pong/%s" % (tid, name) for name in names]})

    def qa_writes(self, files):
        write(self.copy_of("T-0001"), files)
        self.wrote("qa", *files)

    def ends(self, role, who=None):
        fc.emit("agent.stopped", role + " done", project="pong", actor=role, data={"agent_id": who or role + "-1", "agent_type": role, "session_id": "s1"})

    def in_the_copy(self, tid="T-0001"):
        """{file of the game: two letters} of what is not saved there."""
        said = self.git("status", "--porcelain", "--untracked-files=all", at=self.copy_of(tid))
        return {line[2:].strip().replace("games/pong/", ""): line[:2].strip() for line in said.splitlines()}

    def of_the_save(self, name="HEAD", tid="T-0001"):
        """The files of a commit in the copy, and the role that git has for it."""
        copy = self.copy_of(tid)
        return sorted(n.replace("games/pong/", "") for n in self.git("show", "--name-only", "--format=", name, at=copy).splitlines()), \
            self.git("show", "-s", "--format=%(trailers:key=Studio-Role,valueonly)", name, at=copy).strip()

    def made_once(self, name, make):
        """The studio as make() leaves it. A copy and its saves take many programs of git, so the first test of a class that wants it makes it, and the
        others get a copy of the folder. git keeps in two files where a copy lies and where its repository is."""
        kept, whose = self.seed / name, self.seed / (name + ".txt")
        if not whose.exists():
            make()
            shutil.copytree(self.root, kept)
            whose.write_text(self.root.as_posix(), encoding="utf-8")
            return
        remove_tree(self.root)
        shutil.copytree(kept, self.root)
        for path in [*(self.root / ".git" / "worktrees").glob("*/gitdir"), *(self.root / "games" / ".worktrees").glob("*/.git")]:
            said, was = path.read_text(encoding="utf-8"), whose.read_text(encoding="utf-8")
            self.assertIn(was, said)
            path.unlink()  # git hides its file in a copy on Windows, and a hidden file can be deleted there but not written over
            path.write_bytes(said.replace(was, self.root.as_posix()).encode("utf-8"))

    def begun(self, both=True):
        """The tests of T-0001 are saved, and its builder is at work."""
        def make():
            self.yes("create", "T-0001")
            self.move("T-0001", "building")
            write(self.copy_of("T-0001"), {"SimTests/FirstTests.cs": "class FirstTests { }\n"})
            self.yes("save", "T-0001", "-m", "T-0001: tests that fail", role="qa")
        self.made_once("begun", make)
        self.at_work("builder")
        if both:
            self.at_work("qa")
        return self.copy_of("T-0001")

    def evidence(self, line, tid="T-0001"):
        """Somebody writes one more line into the Evidence of the ticket in the copy."""
        path = self.copy_of(tid) / "tickets" / (tid + ".md")
        path.write_bytes(path.read_bytes() + (line + "\n").encode("utf-8"))


class SaveTests(Beside):
    MINE = {"Assets/Sim/Rules.cs": "class Rules { }\n", "Assets/Sim/Rules.cs.uid": "uid://rules\n", "Assets/ball.png": "\0another ball\0"}
    TESTS = {"SimTests/FirstTests.cs": "class FirstTests { int better; }\n", "Assets/Tests/FirstTest.cs": "class FirstTest { }\n",
             "Assets/Tests/FirstTest.cs.uid": "uid://first\n", "tests/expected.json": '{"a": "b"}\n'}

    def test_qa_saves_its_tests_while_the_builder_is_in_the_middle_of_a_file(self):
        copy = self.begun()
        write(copy, self.MINE)
        self.qa_writes(self.TESTS)
        said = self.yes("save", "T-0001", "-m", "T-0001: the test is mended", role="qa")
        self.assertEqual(self.of_the_save(), (sorted(self.TESTS), "qa"))
        self.assertEqual(self.in_the_copy(), {"Assets/Sim/Rules.cs": "??", "Assets/Sim/Rules.cs.uid": "??", "Assets/ball.png": "M"})
        self.assertIn("Not in this save, and left as they are, for the builder is at work in this copy too and saves them:\n", said)
        for name in self.MINE:
            self.assertIn("  %s\n" % name, said)
            self.assertEqual((copy / name).read_bytes(), self.MINE[name].encode("utf-8"), "nothing of it was touched")
        self.assertEqual(self.kept("ticket.saved")[-1]["data"]["beside"], "builder")
        said = self.yes("save", "T-0001", "-m", "T-0001: the rules are green", role="builder")
        self.assertEqual((self.of_the_save(), self.in_the_copy()), ((sorted(self.MINE), "builder"), {}))
        self.assertNotIn("Not in this save", said)
        self.assertNotIn("beside", self.kept("ticket.saved")[-1]["data"])

    def test_the_builder_saves_its_code_while_qa_is_in_the_middle_of_a_test(self):
        copy = self.begun()
        write(copy, self.MINE)
        self.qa_writes(self.TESTS)
        said = self.yes("save", "T-0001", "-m", "T-0001: the rules are green", role="builder")
        self.assertEqual(self.of_the_save(), (sorted(self.MINE), "builder"))
        self.assertEqual(sorted(self.in_the_copy()), sorted(self.TESTS))
        self.assertIn("for qa is at work in this copy too and saves them:\n", said)
        self.yes("save", "T-0001", "-m", "T-0001: the test is mended", role="qa")
        self.assertEqual((self.of_the_save(), self.in_the_copy()), ((sorted(self.TESTS), "qa"), {}))

    def test_alone_in_a_copy_everything_is_as_it_was(self):
        """Without another one at work a test that the builder's own program has written ends here (C5), and qa saves all that somebody left behind."""
        copy = self.begun(both=False)
        write(copy, {**self.MINE, "SimTests/FirstTests.cs": "class FirstTests { int weaker; }\n"})
        self.assertIn("SimTests/FirstTests.cs", self.no("save", "T-0001", "-m", "x", role="builder", says="BLOCKED [C5]"))
        self.ends("builder")
        self.yes("save", "T-0001", "-m", "T-0001: not finished", role="qa")
        self.assertEqual((self.of_the_save()[0], self.in_the_copy()), (sorted([*self.MINE, "SimTests/FirstTests.cs"]), {}))

    def test_who_is_at_another_ticket_or_has_ended_or_is_a_reader_is_not_beside_it(self):
        self.begun(both=False)
        place = worktree.find_place(str(self.game))
        def there(role):
            return worktree.beside(place._replace(role=role), "T-0001")
        self.assertEqual([there(role) for role in ("builder", "qa", "human", "reviewer")], ["", "builder", "", ""])
        self.at_work("qa", "T-0002", "qa-2")
        self.at_work("reviewer", "T-0001")
        self.at_work("qa", "T-0001", "qa-3", project="blocks")
        self.assertEqual(there("builder"), "")
        self.at_work("qa", "T-0001")
        self.assertEqual(there("builder"), "qa")
        self.ends("qa")
        self.assertEqual(there("builder"), "")

    def test_who_is_silent_for_long_is_still_there_but_not_for_ever(self):
        """A command can take longer than a quarter of an hour, and its agent's files would then come into somebody else's save."""
        self.begun()
        place = worktree.find_place(str(self.game))
        for minutes, other in ((50, "builder"), (70, "")):
            with mock.patch.object(studio_view, "_ago", lambda span, late=timedelta(minutes=minutes): studio_view._log_time(datetime.now(timezone.utc) + late - span)):
                self.assertEqual(worktree.beside(place._replace(role="qa"), "T-0001"), other)

    def test_a_test_that_was_changed_before_qa_came_is_refused_as_ever(self):
        """Else a builder's program could change it, and with qa there it would look like qa's (C5)."""
        copy = self.begun(both=False)
        write(copy, {**self.MINE, "SimTests/FirstTests.cs": "class FirstTests { int weaker; }\n", "Assets/Tests/Old.cs": "class Old { }\n"})
        for name in ("SimTests/FirstTests.cs", "Assets/Tests/Old.cs"):
            os.utime(str(copy / name), (time.time() - 60,) * 2)
        self.at_work("qa")
        self.qa_writes({"SimTests/Other.cs": "class Other { }\n"})
        said = self.no("save", "T-0001", "-m", "x", role="builder", says="BLOCKED [C5]")
        self.assertIn("SimTests/FirstTests.cs", said)
        self.assertIn("Assets/Tests/Old.cs", said)
        self.assertNotIn("SimTests/Other.cs", said)
        self.assertEqual(sorted(self.in_the_copy()), sorted([*self.MINE, "SimTests/FirstTests.cs", "Assets/Tests/Old.cs", "SimTests/Other.cs"]))

    def test_the_evidence_goes_whole_with_whoever_saves_first(self):
        """Both write there, and no line of it is lost, whichever of them comes first."""
        copy, ticket = self.begun(), "tickets/T-0001.md"
        for first, second, its in (("builder", "qa", self.TESTS), ("qa", "builder", self.MINE)):
            self.qa_writes({name: text + "//%s\n" % first for name, text in its.items() if not name.endswith("png")})
            self.evidence("builder: the test asks for the wrong sum (%s first)" % first)
            self.evidence("qa: it does, and is mended (%s first)" % first)
            self.yes("save", "T-0001", "-m", "T-0001: what was said", role=first)
            self.assertEqual(self.of_the_save(), ([ticket], first))
            self.assertNotIn(ticket, self.in_the_copy())
            self.yes("save", "T-0001", "-m", "T-0001: the rest", role=second)
            self.assertNotIn(ticket, self.of_the_save()[0])
            self.assertEqual(self.in_the_copy(), {})
        said = (copy / ticket).read_text(encoding="utf-8")
        for first in ("builder", "qa"):
            self.assertEqual([said.count("%s (%s first)" % (words, first)) for words in ("the wrong sum", "and is mended")], [1, 1])

    def test_what_qa_changes_in_the_ticket_above_its_evidence_waits_for_qa(self):
        """The builder may not save that (C3), and it is not held up by it either."""
        copy = self.begun()
        self.change(copy, "tickets/T-0001.md", "- [ ] it does", "- [x] it does")
        write(copy, self.MINE)
        said = self.yes("save", "T-0001", "-m", "T-0001: the rules are green", role="builder")
        self.assertEqual(self.of_the_save()[0], sorted(self.MINE))
        self.assertIn("  tickets/T-0001.md\n", said)
        self.assertEqual(self.in_the_copy(), {"tickets/T-0001.md": "M"})

    def test_when_both_save_at_the_same_moment_each_gets_its_own_and_nothing_is_lost(self):
        copy = self.begun()
        write(copy, self.MINE)
        self.qa_writes(self.TESTS)
        self.evidence("builder: one line")
        self.evidence("qa: another")
        said, real, met = {}, worktree._taken, threading.Barrier(2, timeout=60)
        place = worktree.find_place(str(self.game))

        def taken(copy_, mine):
            time.sleep(0.2)  # long enough for the other one to stand at the lock
            return real(copy_, mine)

        def saves(role):
            met.wait()
            try:
                said[role] = worktree.save(place._replace(role=role), "T-0001", ["T-0001: by %s" % role])
            except worktree.Stop as e:
                said[role] = str(e)
        both = [threading.Thread(target=saves, args=(role,)) for role in ("builder", "qa")]
        self.forget()
        with mock.patch.object(worktree, "_taken", taken), contextlib.redirect_stdout(io.StringIO()):
            for one in both:
                one.start()
            for one in both:
                one.join()
        self.assertEqual(said, {"builder": 0, "qa": 0})
        self.assertEqual(self.in_the_copy(), {})
        by = {self.of_the_save(name)[1]: self.of_the_save(name)[0] for name in ("HEAD", "HEAD~1")}
        both = "tickets/T-0001.md"
        self.assertEqual({role: [one for one in files if one != both] for role, files in by.items()}, {"builder": sorted(self.MINE), "qa": sorted(self.TESTS)})
        self.assertEqual(sum(both in files for files in by.values()), 1)


class WhoseHandTests(Beside):
    """While both are at work in one copy, a save goes by who wrote a file (C5): a test is qa's when a call of its own has written it."""
    WEAKER = {"SimTests/FirstTests.cs": "class FirstTests { int weaker; }\n"}
    BETTER = {"Assets/Tests/BoatTest.cs": "class BoatTest { }\n", "Assets/Tests/BoatTest.cs.uid": "uid://boat\n"}

    def test_a_test_that_the_builders_program_changes_while_qa_is_there_is_refused_to_both(self):
        copy = self.begun()
        write(copy, {**SaveTests.MINE, **self.WEAKER})  # such as a program that gives a class another name in every file
        self.qa_writes(self.BETTER)
        said = self.no("save", "T-0001", "-m", "T-0001: the rules are green", role="builder", says="BLOCKED [C5]")
        self.assertIn("SimTests/FirstTests.cs", said)
        self.assertNotIn("BoatTest", said)
        said = self.no("save", "T-0001", "-m", "T-0001: the test of the boat in FirstTests.cs", role="qa", says="BLOCKED [C5]")
        self.assertIn("these tests have changed since a call of yours wrote them last, or none ever did:\n  SimTests/FirstTests.cs\n", said)
        self.assertNotIn("BoatTest", said)
        self.assertEqual([(e["control"], e["actor"], e["data"]["files"]) for e in self.trace() if e["type"] == "control.blocked"][-2:], [
            ("C5", "builder", ["SimTests/FirstTests.cs"]), ("C5", "qa", ["SimTests/FirstTests.cs"])])
        # what it says helps: the one line shows the change, and the other takes it back
        self.assertIn("int weaker", self.typed(said.split("open):  ")[1].split("\n")[0]))
        self.yes("save", "T-0001", "-m", "T-0001: the test of the boat", "-m", "looked at: SimTests/FirstTests.cs", role="qa")
        self.assertEqual(self.of_the_save()[0], sorted({**self.BETTER, **self.WEAKER}))
        self.assertIn("looked at: SimTests/FirstTests.cs", self.git("show", "-s", "--format=%B", at=copy), "and so it stands there for good who answers for it")
        self.yes("save", "T-0001", "-m", "T-0001: the rules are green", role="builder")
        self.assertEqual((self.of_the_save(), self.in_the_copy()), ((sorted(SaveTests.MINE), "builder"), {}))

    def test_what_changes_after_qa_wrote_it_is_shown_to_qa_and_never_taken_from_it(self):
        copy = self.begun()
        self.qa_writes({**self.WEAKER, **self.BETTER})
        later = time.time() + 60
        os.utime(str(copy / "SimTests/FirstTests.cs"), (later, later))
        write(copy, SaveTests.MINE)
        self.yes("save", "T-0001", "-m", "T-0001: the rules are green", "--put-back", role="builder")
        self.assertEqual((copy / "SimTests/FirstTests.cs").read_text(encoding="utf-8"), self.WEAKER["SimTests/FirstTests.cs"])
        said = self.no("save", "T-0001", "-m", "T-0001: the boat", role="qa", says="BLOCKED [C5]")
        self.assertEqual(("FirstTests.cs" in said, "BoatTest.cs" in said), (True, False))
        self.qa_writes(self.WEAKER)
        self.yes("save", "T-0001", "-m", "T-0001: the boat", role="qa")
        self.assertEqual(self.in_the_copy(), {})

    def test_what_another_qa_agent_wrote_before_is_qas_too(self):
        """One that was cut off leaves tests behind that are not saved yet. What the hooks have noted outlives it, and a compaction too."""
        self.begun()
        self.qa_writes(self.BETTER)
        self.ends("qa")
        self.at_work("qa", who="qa-2")
        self.yes("save", "T-0001", "-m", "T-0001: the boat", role="qa")
        self.assertEqual(self.of_the_save()[0], sorted(self.BETTER))

    def test_a_test_that_is_gone_is_qas_only_when_qa_took_it_away(self):
        """Once qa wrote anything beside it, the time of the folder said nothing any more, and the builder's save went through."""
        copy = self.begun(both=False)
        (copy / "SimTests/FirstTests.cs").unlink()
        self.at_work("qa")
        self.qa_writes({"SimTests/Other.cs": "class Other { }\n"})
        write(copy, SaveTests.MINE)
        self.assertIn("SimTests/FirstTests.cs", self.no("save", "T-0001", "-m", "x", role="builder", says="BLOCKED [C5]"))
        self.assertIn("SimTests/FirstTests.cs", self.no("save", "T-0001", "-m", "x", role="qa", says="BLOCKED [C5]"))
        self.wrote("qa", "SimTests/First*.cs")  # `rm SimTests/First*.cs`
        self.yes("save", "T-0001", "-m", "T-0001: the rules are green", role="builder")
        self.assertEqual((self.of_the_save(), self.in_the_copy()), ((sorted(SaveTests.MINE), "builder"), {"SimTests/FirstTests.cs": "D", "SimTests/Other.cs": "??"}))
        self.yes("save", "T-0001", "-m", "T-0001: one for two", role="qa")
        self.assertEqual(self.in_the_copy(), {})

    def test_the_hook_notes_what_a_call_has_written_in_a_copy(self):
        copy, trace = self.begun(), Path(fc.trace_path())

        def after(event="PostToolUse", **call):
            more = {"tool_calls": [dict(call, tool_response="refused")]} if event == "PostToolBatch" else call
            subprocess.run([sys.executable, str(REPO / "hooks" / "emit_event.py")], check=True, env=dict(os.environ, STUDIO_ROOT=str(self.root), CLAUDE_PROJECT_DIR=str(self.root)), cwd=str(self.root),
                           input=json.dumps({"hook_event_name": event, "session_id": "s1", "agent_id": "qa-1", "agent_type": "qa", "cwd": str(self.root), **more}).encode("utf-8"))
            return json.loads(trace.read_text(encoding="utf-8").splitlines()[-1])["data"].get("wrote")
        where = shlex.quote((copy / "SimTests").as_posix())
        for asked, wanted in (
                ({"tool_name": "Write", "tool_input": {"file_path": str(copy / "SimTests" / "A.cs"), "content": "x"}}, ["A.cs"]),
                ({"tool_name": "Bash", "tool_input": {"command": "cat > %s/B.cs <<'E'\nclass B { }\nE\nrm %s/Old.cs" % (where, where)}}, ["B.cs", "Old.cs"]),
                ({"tool_name": "Bash", "tool_input": {"command": "sed -i s/a/b/ %s/T*.cs %s/New*.cs" % (where, where)}}, ["Tests.cs", "T*.cs", "New*.cs"]),
                ({"tool_name": "Bash", "tool_input": {"command": "cd %s && git checkout HEAD -- FirstTests.cs && python3 - <<'E'\nfrom pathlib import Path\nPath('Bell.cs').write_text('x')\nE" % where}},
                 ["FirstTests.cs", "Bell.cs"]),
                ({"tool_name": "Bash", "tool_input": {"command": "cat %s/B.cs" % where}}, None),
                ({"event": "PostToolUseFailure", "tool_name": "Bash", "tool_input": {"command": "echo x > %s/C.cs; false" % where}}, ["C.cs"]),
                ({"event": "PostToolUseFailure", "tool_name": "Edit", "tool_input": {"file_path": str(copy / "SimTests" / "A.cs"), "old_string": "y", "new_string": "z"}}, None),
                ({"event": "PostToolBatch", "tool_name": "Bash", "tool_use_id": "refused-1", "tool_input": {"command": "echo x > %s/D.cs" % where}}, None)):
            with self.subTest(asked):
                self.assertEqual(after(**asked), wanted and ["pong-T-0001/games/pong/SimTests/" + name for name in wanted])
        wrote = studio_view.written("pong-T-0001", "qa")
        self.assertEqual([bool(wrote("games/pong/SimTests/" + name)) for name in ("A.cs", "NewOnes.cs", "x.json")] + [bool(studio_view.written("pong-T-0002", "qa")("games/pong/SimTests/A.cs"))],
                         [True, True, False, False])

    def test_qa_writes_no_code_of_the_game_in_the_copy_of_a_ticket(self):
        """The builder's next save would take it in, and then qa could say yes to its own code."""
        copy = self.begun()
        aside = Path(tempfile.mkdtemp(prefix="aside"))
        self.addCleanup(remove_tree, aside)
        for name, role, control in (("Assets/Sim/Rules.cs", "qa", "C5"), ("Assets/Game/View.cs", "qa", "C5"), ("SimTests/FirstTests.cs", "qa", None), ("Assets/Tests/New.cs", "qa", None),
                                    ("tests/expected.json", "qa", None), ("tickets/T-0001.md", "qa", None), ("Assets/Sim/Rules.cs", "builder", None), ("Assets/Sim/Rules.cs", "human", None)):
            with self.subTest(name, role=role):
                said = protect_tests.decide(str(copy / name), role, str(self.root), "T-0001" if role == "builder" else False)
                self.assertEqual(said and said[0], control)
        self.assertIsNone(protect_tests.decide(str(aside / "Assets" / "Sim" / "Rules.cs"), "qa", str(self.root)), "outside of the studio it may try what it likes")
        write(copy, {".godot/mono/a.dll": "x", "SimTests/bin/b.dll": "x", "SimTests/obj/c.json": "x", "Assets/Sim/World.cs": "class World { int half; }\n", "SimTests/Tests.cs": "x\n"})
        for command, code in (("sed -i s/a/b/ %s/Assets/Sim/World.cs", 2), ("git -C %s checkout -- Assets/Sim/World.cs", 2), ("rm -rf %s/.godot/mono", 0), ("cd %s && rm -rf SimTests/bin SimTests/obj", 0),
                              ("echo x > %s/SimTests/Old.cs", 0), ("git -C %s checkout -- SimTests/Tests.cs", 0)):
            with self.subTest(command):
                ran = subprocess.run([sys.executable, str(REPO / "hooks" / "shell_guard.py")], cwd=str(self.root), env=dict(os.environ, CLAUDE_PROJECT_DIR=str(self.root)), capture_output=True, input=json.dumps({
                    "hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command % shlex.quote(copy.as_posix())}, "session_id": "s1", "agent_id": "qa-1",
                    "agent_type": "qa", "cwd": str(self.root)}).encode("utf-8"))
                self.assertEqual(ran.returncode, code, ran.stderr.decode("utf-8", "replace")[:600])


class OddSaveTests(Beside):
    """The rarer things that can happen while both are at work in one copy."""
    MINE, TESTS = SaveTests.MINE, SaveTests.TESTS

    def test_while_something_is_brought_in_nobody_saves_what_the_other_one_has_written(self):
        """What comes in goes into one save with all that is there, so the other one's work would come into it, or be put back."""
        self.yes("create", "T-0002")
        self.yes("create", "T-0001")
        self.change(self.copy_of("T-0002"), "Assets/Game/View.cs", "View", "Seen")
        self.built("T-0002", {"Assets/Game/Two.cs": "x\n"})
        self.yes("land", "T-0002")
        self.move("T-0001", "building")
        copy = self.copy_of("T-0001")
        self.change(copy, "Assets/Game/View.cs", "View", "Shown")
        self.yes("save", "T-0001", "-m", "T-0001: mine", role="builder")
        self.tool("update", "T-0001", role="builder")
        self.assertIn("<<<<<<<", (copy / "Assets/Game/View.cs").read_text(encoding="utf-8"))
        write(copy, {"Assets/Game/View.cs": "class Both { }\n"})
        self.at_work("builder")
        self.at_work("qa")
        self.qa_writes({"SimTests/Other.cs": "class Other { }\n"})
        for more in ((), ("--put-back",)):
            said = self.no("save", "T-0001", "-m", "T-0001: both", *more, role="builder", says="qa is at work there too and has not saved these yet:\n  SimTests/Other.cs\n")
            self.assertIn("as soon as that one has ended", said)
            self.assertTrue((copy / "SimTests/Other.cs").exists())
        (copy / "SimTests/Other.cs").unlink()
        self.yes("save", "T-0001", "-m", "T-0001: both", role="builder")
        self.assertEqual(self.in_the_copy(), {})

    def test_what_a_command_that_was_cut_off_has_left_in_gits_index_is_in_no_wrong_save(self):
        copy = self.begun()
        write(copy, self.MINE)
        self.qa_writes(self.TESTS)
        self.git("add", "-A", at=copy)  # as `save` does first, and then somebody closes the window
        self.yes("save", "T-0001", "-m", "T-0001: the test is mended", role="qa")
        self.assertEqual(self.of_the_save(), (sorted(self.TESTS), "qa"))
        self.assertEqual(sorted(self.in_the_copy()), sorted(self.MINE))

    def test_a_file_that_the_other_one_holds_open_is_not_even_opened(self):
        """On Windows git cannot read a file that a program is just writing, and then the whole save would fail."""
        copy = self.begun()
        write(copy, self.MINE)
        self.qa_writes(self.TESTS)
        asked, real = [], worktree.git

        def git(folder, *words, given="", **more):
            if words[0] == "add":
                asked.append((words, given))
            return real(folder, *words, given=given, **more)
        with mock.patch.object(worktree, "git", git):
            self.yes("save", "T-0001", "-m", "T-0001: the test is mended", role="qa")
        self.assertTrue(asked)
        for words, given in asked:
            self.assertIn("--pathspec-from-file=-", words)
            self.assertEqual(sorted(given.split("\0")), sorted("games/pong/" + name for name in self.TESTS))

    def test_one_that_took_a_file_away_says_so_in_its_own_save(self):
        copy = self.begun()
        (copy / "Assets/Game/View.cs").unlink()
        (copy / "SimTests/FirstTests.cs").unlink()
        self.wrote("qa", "SimTests/FirstTests.cs")
        self.yes("save", "T-0001", "-m", "T-0001: without it", role="qa")
        self.assertEqual((self.of_the_save()[0], self.in_the_copy()), (["SimTests/FirstTests.cs"], {"Assets/Game/View.cs": "D"}))

    def test_nothing_of_ones_own_is_no_save_and_says_what_is_the_other_ones(self):
        copy = self.begun()
        write(copy, self.MINE)
        before = self.git("rev-parse", "HEAD", at=copy)
        said = self.yes("save", "T-0001", "-m", "T-0001: nothing", role="qa")
        self.assertEqual(self.git("rev-parse", "HEAD", at=copy), before)
        self.assertIn("There is nothing of yours to save", said)
        self.assertIn("  Assets/Sim/Rules.cs\n", said)

    def test_what_the_builder_may_not_write_stays_refused_beside_qa(self):
        """What is neither's, such as a file outside of the game, goes into no save (C12), and holds qa not up."""
        copy = self.begun()
        write(copy.parent, {"blocks/Assets/Sim/World.cs": "class World { }\n"})
        write(copy, self.MINE)
        self.qa_writes(self.TESTS)
        self.no("save", "T-0001", "-m", "x", role="builder", says="BLOCKED [C12]")
        self.yes("save", "T-0001", "-m", "T-0001: the test is mended", role="qa")
        self.assertEqual(self.of_the_save()[0], sorted(self.TESTS))

    def test_to_put_back_what_one_may_not_change_leaves_the_others_work_alone(self):
        copy = self.begun()
        write(copy.parent, {"blocks/Assets/Sim/World.cs": "class World { }\n"})
        write(copy, self.MINE)
        self.qa_writes(self.TESTS)
        self.yes("save", "T-0001", "-m", "T-0001: the rules are green", "--put-back", role="builder")
        self.assertEqual(self.of_the_save()[0], sorted(self.MINE))
        self.assertEqual(sorted(self.in_the_copy()), sorted(self.TESTS))
        self.assertFalse((copy.parent / "blocks").exists())

    def test_while_the_builder_goes_on_nobody_can_say_yes(self):
        """A yes is for one commit, and that is what lands."""
        copy = self.begun()
        write(copy, self.MINE)
        self.yes("save", "T-0001", "-m", "T-0001: built", role="builder")
        self.move("T-0001", "qa")
        self.move("T-0001", "building")
        self.assertIn("is in stage building", self.no("verify", "T-0001", role="qa", says="nothing to say yes to yet"))
        write(copy, {"Assets/Sim/Rules.cs": "class Rules { int more; }\n"})
        self.move("T-0001", "qa")
        self.no("verify", "T-0001", role="qa", says="not everything in the copy of T-0001 is saved")

    def test_the_builder_hears_at_its_next_save_what_qa_has_saved(self):
        copy = self.begun(both=False)
        write(copy, {"Assets/Sim/Rules.cs": "class Rules { }\n"})
        self.assertNotIn("NOTE qa has saved", self.yes("save", "T-0001", "-m", WRONG, role="builder"), "the first tests it knows")
        self.at_work("qa")
        self.qa_writes(self.TESTS)
        self.yes("save", "T-0001", "-m", "T-0001: the test is mended", role="qa")
        write(copy, self.MINE)
        said = self.yes("save", "T-0001", "-m", "T-0001: the rules are green", role="builder")
        self.assertRegex(said, r'NOTE qa has saved here since you saved last, so run the tests once more\. .*\n  [0-9a-f]{7} "T-0001: the test is mended": .*SimTests/FirstTests\.cs')
        write(copy, {"Assets/Sim/Rules.cs": "class Rules { int more; }\n"})
        self.assertNotIn("NOTE qa has saved", self.yes("save", "T-0001", "-m", "T-0001: more", role="builder"))


class SaidWrongTests(Beside):
    """What the log says of a test that a builder has called wrong."""

    def wrong(self):
        return {tid: event["data"]["message"] for tid, event in worktree.said_wrong(worktree.kept_events(worktree.find_place(str(self.game)))).items()}

    def test_it_is_open_until_qa_has_saved_or_the_ticket_is_handed_over(self):
        copy = self.begun(both=False)
        self.assertEqual(self.wrong(), {})
        write(copy, {"Assets/Sim/Rules.cs": "class Rules { }\n"})
        self.yes("save", "T-0001", "-m", WRONG, role="builder")
        self.assertEqual(self.wrong(), {"T-0001": WRONG})
        write(copy, {"Assets/Sim/Rules.cs": "class Rules { int more; }\n"})
        self.yes("save", "T-0001", "-m", "T-0001: the view", role="builder")
        self.move("T-0001", "blocked")
        self.assertEqual(self.wrong(), {"T-0001": WRONG}, "nobody has looked at it yet")
        self.qa_writes({"SimTests/FirstTests.cs": "class FirstTests { int better; }\n"})
        self.yes("save", "T-0001", "-m", "T-0001: the test is mended", role="qa")
        self.assertEqual(self.wrong(), {})
        write(copy, {"Assets/Sim/Rules.cs": "class Rules { int still; }\n"})
        self.move("T-0001", "building")
        self.yes("save", "T-0001", "-m", WRONG, role="builder")
        self.assertEqual(self.wrong(), {"T-0001": WRONG}, "another one")
        self.move("T-0001", "review")
        self.assertEqual(self.wrong(), {})


class NoTests(Beside):
    """The first no begins the mending at once, whoever is still looking."""
    FOUND, SEEN = "1. Assets/Sim/Rules.cs:1 the lamp never goes out. 2. nobody hears the horn", "the boat sinks twice"

    def handed_over(self):
        """The builder has handed T-0001 over, and the reviewer and qa look at it. Returns the copy."""
        def make():
            write(self.begun(both=False), SaveTests.MINE)
            self.yes("save", "T-0001", "-m", "T-0001: built", role="builder")
            self.move("T-0001", "review")
            self.ends("builder")
            self.move("T-0001", "qa")
        self.made_once("handed over", make)
        self.at_work("qa")
        return self.copy_of("T-0001")

    def says_no(self, role, found, **more):
        fc.emit("note", "QA verdict: no" if role == "qa" else "review verdict: changes requested", project="pong", actor=role, ticket="T-0001", data={"findings": found, **more})

    def points(self, role="builder"):
        return self.yes("points", "T-0001", role=role)

    def hands_over(self):
        """(exit code, what was said) of the builder's `ticket.py move T-0001 review`."""
        said = io.StringIO()
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": "builder"}), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            return ticket.move_ticket(self.game, "T-0001", "review"), said.getvalue()

    def test_whoever_mends_and_whoever_looks_again_gets_the_points_and_what_has_changed(self):
        copy = self.handed_over()
        self.assertIn("Nobody has said no to T-0001 since its copy was made", self.points())
        looked = self.git("rev-parse", "HEAD", at=copy)
        self.says_no("reviewer", self.FOUND, commit=looked)
        said = self.points()
        self.assertIn("as it was saved in %s. What was said against it, word for word:\n1. reviewer: %s\n" % (looked[:7], self.FOUND), said)
        self.assertIn("qa has not said how far it had come", said)
        self.assertIn("Nothing has changed since.", said)
        self.says_no("qa", self.SEEN, open="the pictures, and the walk to the mill")
        self.move("T-0001", "building")
        self.at_work("builder", who="builder-2")
        write(copy, {"Assets/Sim/Rules.cs": "class Rules { int mended; }\n"})
        self.qa_writes({"SimTests/FirstTests.cs": "class FirstTests { int boat; }\n"})
        self.yes("save", "T-0001", "-m", "T-0001: a test for the boat", role="qa")
        self.yes("save", "T-0001", "-m", "T-0001: mended", role="builder")
        said = self.points("reviewer")
        self.assertIn("\n2. qa: %s\n" % self.SEEN, said)
        self.assertIn("What qa had not looked at yet, so it does now: the pictures, and the walk to the mill\n", said)
        self.assertIn("\n  Assets/Sim/Rules.cs (the builder)\n  SimTests/FirstTests.cs (qa)\n", said)
        seen = self.typed(said.split("To see it:  ")[1].strip())
        self.assertEqual(("int mended" in seen, "int boat" in seen, "ball.png" in seen), (True, True, False))

    def test_the_points_are_those_of_the_last_look_alone(self):
        copy = self.handed_over()
        self.says_no("reviewer", self.FOUND)
        self.move("T-0001", "building")
        write(copy, {"Assets/Sim/Rules.cs": "class Rules { int mended; }\n"})
        self.ends("qa")
        self.yes("save", "T-0001", "-m", "T-0001: mended", role="builder")
        self.move("T-0001", "review")
        self.says_no("reviewer", "the horn is heard too late")
        said = self.points("qa")
        self.assertIn("1. reviewer: the horn is heard too late\n", said)
        self.assertNotIn("the lamp never goes out", said)
        fc.emit("note", "review verdict: approve, but too weak: the test of the horn", project="pong", actor="reviewer", ticket="T-0001")
        self.assertEqual(self.points("qa"), said, "that is no no")

    def test_a_reviewer_begins_where_one_has_given_a_verdict_last(self):
        """qa's no can come before any reviewer has said a word. The next one was then told to read only what was mended, and nobody had read the rest."""
        copy = self.handed_over()

        def mended(n):
            self.move("T-0001", "building")
            write(copy, {"Assets/Sim/Rules.cs": "class Rules { int mended%d; }\n" % n})
            self.yes("save", "T-0001", "-m", "T-0001: mended", role="builder")
            self.move("T-0001", "review")
            return self.git("rev-parse", "HEAD", at=copy)[:7]
        first = self.git("rev-parse", "HEAD", at=copy)[:7]
        self.ends("qa")
        self.says_no("qa", self.SEEN)
        second = mended(1)
        said = self.points("reviewer")
        self.assertIn("1. qa: %s\n" % self.SEEN, said)
        self.assertIn("No verdict of a reviewer names a save of it yet, so a reviewer reads all of it.", said)
        self.assertNotIn("To see it", said)
        self.assertIn("To see it:  git diff %s %s -- " % (first, second), self.points("qa"), "qa goes on where it was")
        # the reviewer says no to the second, and qa to that one too, but only when the third is handed over already
        self.says_no("reviewer", self.FOUND, commit=second)
        third = mended(2)
        self.says_no("qa", "the horn is heard too late")
        said = self.points("reviewer")
        self.assertIn("1. qa: the horn is heard too late\n", said)
        self.assertIn("This was said before that, and who said it has not looked since whether it is mended:\n  reviewer: %s\n" % self.FOUND, said)
        self.assertNotIn(self.SEEN, said, "qa has looked again since")
        self.assertNotIn(self.FOUND, self.points(), "the builder has mended that already, or it would not have handed it over")
        self.assertIn("A reviewer has read it as it was saved in %s, so a reviewer looks at all that has changed since then." % second, said)
        self.assertIn("To see it:  git diff %s %s -- " % (second, third), said)
        # a verdict about an older save that comes last is no verdict about the newer one
        fc.emit("note", "review verdict: approve", project="pong", actor="reviewer", ticket="T-0001", data={"commit": third})
        fc.emit("note", "review verdict: approve", project="pong", actor="reviewer", ticket="T-0001", data={"commit": first})
        said = self.points("reviewer")
        self.assertIn("Nothing has changed since.", said)
        self.assertNotIn(self.FOUND, said)

    def test_a_builder_hears_of_a_further_point_and_hands_over_only_what_was_checked_with_it(self):
        copy = self.handed_over()
        self.says_no("reviewer", self.FOUND)
        self.move("T-0001", "building")
        code, said = self.hands_over()
        self.assertEqual(code, 1, "nothing was mended")
        self.assertIn(self.FOUND, said)
        self.ends("qa")
        write(copy, {"Assets/Sim/Rules.cs": "class Rules { int mended; }\n"})
        said = self.yes("save", "T-0001", "-m", "T-0001: mended", role="builder")
        self.assertIn("NOTE this was said against the ticket since you saved last", said)
        self.assertIn("reviewer: " + self.FOUND, said)
        self.says_no("qa", self.SEEN)
        code, said = self.hands_over()
        self.assertEqual((code, "qa: " + self.SEEN in said, "Is it mended already, say there by what" in said), (1, True, True))
        self.evidence("The boat sinks once now, by the line in Rules.cs")
        self.yes("save", "T-0001", "-m", "T-0001: what became of the boat", role="builder")
        write(copy, {"SimTests/FirstTests.cs": "class FirstTests { int boat; }\n"})
        self.yes("save", "T-0001", "-m", "T-0001: a test for the boat", role="qa")
        code, said = self.hands_over()
        self.assertEqual((code, "saved by qa: " in said, "run the checks once more" in said), (1, True, True))
        self.evidence("RESULT: PASS")
        self.yes("save", "T-0001", "-m", "T-0001: checked with it", role="builder")
        self.assertEqual(self.hands_over()[0], 0)

    def test_the_checks_of_a_yes_end_as_soon_as_somebody_has_sent_the_ticket_back(self):
        """They take many minutes, and who waits for them cannot hear of the no meanwhile."""
        self.handed_over()
        begun = []

        def sends_back():
            while not self.seen() and not over.wait(0.2):  # until the checks have begun
                pass
            begun.append(time.monotonic())
            self.move("T-0001", "building")
        over, other = threading.Event(), threading.Thread(target=sends_back)
        with mock.patch.dict(os.environ, {"FAKE_DO": "import time; time.sleep(300)"}):
            other.start()
            code, said = self.tool("verify", "T-0001", role="qa")
        over.set()
        other.join()
        self.assertEqual(code, 1)
        self.assertIn("it was sent back while the checks ran, so they were ended", said)
        self.assertIn("worktree.py points --project-dir games/pong T-0001", said)
        self.assertLess(time.monotonic() - begun[0], 200)
        self.assertEqual(self.kept("ticket.verified"), [])
        self.assertFalse((self.copy_of("T-0001").parent.parent / ".studio" / "landing").exists())

    def a_game(self):
        """The games of these tests lack what Godot needs, and nothing here starts it."""
        return mock.patch.object(godot_run, "_game", lambda folder, *_: Path(folder).resolve())

    def test_nobody_weighs_what_was_refused_already(self):
        copy = self.handed_over()

        def weighs(role, where=copy):
            with mock.patch.dict(os.environ, {"STUDIO_ROLE": role}):
                no = pulse._no_to_it(where)
                return no and no()
        self.assertEqual([weighs(role) for role in ("qa", "reviewer", "builder")], [False, False, None])
        self.says_no("reviewer", self.FOUND)
        self.assertEqual([weighs(role) for role in ("qa", "reviewer", "builder")], [True, True, None], "a builder measures what it mends")
        self.assertIsNone(weighs("qa", self.game), "what is in the game is weighed whatever becomes of a ticket")
        with self.a_game(), mock.patch.dict(os.environ, {"STUDIO_ROLE": "qa"}), mock.patch.object(godot_run, "run", side_effect=AssertionError("nothing is started")):
            with self.assertRaisesRegex(godot_run.Problem, "said no to this ticket already"):
                pulse.take(copy, 5)
        self.move("T-0001", "building")
        self.move("T-0001", "review")
        self.assertIs(weighs("qa"), False, "it was handed over again")

    def test_a_no_ends_a_weighing_that_has_begun(self):
        """In a trial qa weighed a piece for 22 minutes that two reviewers had sent back."""
        copy = self.handed_over()

        def run(cmd, cwd, limit, *more, stop=None, **how):
            later.start()
            stop.wait(60)
            return godot_run.Ran(None, "", "", 1.0)
        later = threading.Timer(0.5, self.says_no, ("reviewer", self.FOUND))
        with self.a_game(), mock.patch.dict(os.environ, {"STUDIO_ROLE": "qa"}), mock.patch.object(godot_run, "run", run):
            with self.assertRaisesRegex(godot_run.Problem, "said no to this ticket already"):
                pulse.take(copy, 5, report=lambda _: None)


class LeftOverTests(Beside):
    """What is small holds a piece back once. In a trial the person waited seven hours for one that they could have played after three."""
    PROMISES = ["the sun sinks while one plays, and its colour goes with the hour", "the key that one can press stands beside each door,\n  also right behind a door", "Greta hands over a loaf"]
    SMALL = "1. The sun keeps its colour all evening (Assets/Game/View.cs:2) 2. Greta's loaf is as large as a cart (spec 2.1)"
    FAR = ["The sun keeps its colour all evening (Assets/Game/View.cs:2)", "Greta's loaf is as large as a cart (spec 2.1)"]

    def says(self, role, summary, **data):
        """(exit code, what was said) of the line with which somebody says a verdict on T-0001."""
        said = io.StringIO()
        words = ["emit", "--type", "note", "--actor", role, "--project", "pong", "--ticket", "T-0001", "--summary", summary]
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": role}), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            return studio_events._cli([*words, *(one for key, value in data.items() for one in ("--set", "%s=%s" % (key, value)))]), said.getvalue()

    def handed_over(self, looks=1):
        """The copy of T-0001, which was handed over so many times, each but the last followed by a no."""
        def make():
            self.commit_in_game({"tickets/T-0001.md": test_a_worktree.TICKET.replace("- [ ] it does what the title says", "%s") % (
                "T-0001", "The evening", "ready", "T-0001", "\n".join("- [%s] %s" % ("x" if "loaf" in one else " ", one) for one in self.PROMISES))})
            self.commit_in_game({"studio.json": '{"projects": [{"slug": "pong", "path": "games/pong"}]}\n'}, game=self.root)
            copy = self.begun(both=False)
            for n in range(looks):
                if n:
                    self.assertEqual(self.says("reviewer", "review verdict: changes requested", findings="the lamp never goes out", small="1. The glass of the lamp is dull")[0], 0)
                    self.move("T-0001", "building")
                write(copy, {"Assets/Sim/Rules.cs": "class Rules { int look%d; }\n" % n})
                self.yes("save", "T-0001", "-m", "T-0001: built", role="builder")
                self.move("T-0001", "review")
            self.ends("builder")
            self.move("T-0001", "qa")
        self.made_once("handed over %d" % looks, make)
        return self.copy_of("T-0001")

    def test_at_the_first_look_all_of_it_is_mended(self):
        self.handed_over()
        code, said = self.says("reviewer", "review verdict: approve", small=self.SMALL)
        self.assertEqual(code, 1)
        self.assertIn("would be lost: this is the first look at it, so all that is found is mended", said)
        self.assertEqual(self.says("qa", "QA verdict: no", small=self.SMALL)[0], 0, "it is a no as ever")
        self.assertIn("1. qa: " + " ".join(self.FAR), self.yes("points", "T-0001", role="builder"))
        self.assertIn("this is the first look at it", self.no("verify", "T-0001", "--small", self.SMALL, "--unkept", "1", role="qa"))
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": "qa"}):
            self.move("T-0001", "building")

    def test_a_later_no_that_has_only_small_points_is_answered_with_the_line_for_the_yes(self):
        self.handed_over(2)
        before = len(self.kept())
        code, said = self.says("qa", "QA verdict: no", small=self.SMALL)
        self.assertEqual((code, len(self.kept())), (1, before), "nothing of it is in the log")
        for words in ("From the second look on only this sends a piece back: the game does not start or it hangs, a check is red, the great moment does not come",
                      '\n  python tools/worktree.py verify --project-dir games/pong T-0001 --small "%s" --unkept ' % self.SMALL,
                      "              2. the key that one can press stands beside each door, also right behind a door\n", "Write no test for a small one"):
            self.assertIn(words, said)
        self.assertIn("with --summary \"review verdict: approve\"", self.says("reviewer", "review verdict: changes requested", small=self.SMALL)[1])
        self.assertEqual(self.says("qa", "QA verdict: no", findings="the loaf is too large")[0], 1, "it has to say of each point which it is")
        said = io.StringIO()
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": "qa"}), contextlib.redirect_stderr(said):
            self.assertEqual(ticket.move_ticket(self.game, "T-0001", "building"), 1)
        self.assertIn("nobody has said since what has to be right in it before somebody plays", said.getvalue())
        self.assertEqual(self.says("qa", "QA verdict: no", findings="one cannot get through the door", small="none")[0], 0)
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": "qa"}):
            self.move("T-0001", "building")

    def test_what_is_small_waits_while_the_rest_is_mended(self):
        self.handed_over(2)
        self.assertEqual(self.says("qa", "QA verdict: no", findings="one cannot get through the door", small=self.SMALL, unkept="1, 3")[0], 0)
        self.assertEqual(self.kept("note")[-1]["data"]["unkept"], [self.PROMISES[0], self.PROMISES[2]], "the words, for the numbers may be others later")
        said = self.yes("points", "T-0001", role="builder")
        self.assertIn("word for word:\n1. qa: one cannot get through the door\nThese are noted, and come in a piece of their own", said)
        self.assertIn("\n  %s\n  %s\n" % tuple(self.FAR), said)
        self.assertNotIn("The glass of the lamp", said, "that one was mended after the first look")

    def test_the_points_of_both_land_in_one_piece_and_the_ticket_says_what_it_lacks(self):
        self.handed_over(2)
        code, said = self.says("reviewer", "review verdict: approve", small="1. Beside Greta's table one sees no basket (spec 2.4)", unkept="none")
        self.assertEqual(code, 0, said)
        self.yes("verify", "T-0001", "--small", self.SMALL, "--unkept", "1,2", role="qa")
        with mock.patch.object(worktree, "note", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):  # its window was closed in the middle of it
            self.tool("land", "T-0001")
        said = self.yes("land", "T-0001")
        self.assertIn("T-0003 holds what was left over in it, and is ready: it is built next, and the person plays meanwhile.", said)
        self.assertEqual(sorted(path.stem for path in (self.game / "tickets").glob("T-*.md")), ["T-0001", "T-0002", "T-0003"], "and not a second one")
        self.assertEqual(self.git("status", "--porcelain"), "", "the new piece is saved with the landing")
        fields, body = records.split_front_matter((self.game / "tickets/T-0003.md").read_text(encoding="utf-8"))
        self.assertEqual([fields[name] for name in ("title", "stage", "left_of", "kind")], ["What was left over in The evening", "ready", "T-0001", "code"])
        self.assertEqual(records.section_text(body, "Acceptance criteria").splitlines(), [*("- [ ] %s\n- [ ] %s" % tuple(self.PROMISES[:2])).splitlines(), "- [ ] This is mended: Beside Greta's table one sees no basket (spec 2.4)",
                                                                                         *("- [ ] This is mended: " + one for one in self.FAR)])
        was = (self.game / "tickets/T-0001.md").read_text(encoding="utf-8")
        self.assertEqual(ticket.promises_of(was), [self.PROMISES[2]])
        self.assertEqual(records.section_text(records.split_front_matter(was)[1], "Still to come").splitlines()[:2], ["This is not in the game yet, and T-0003 brings it:", "- [ ] " + self.PROMISES[0]])
        self.assertEqual(ticket.left_in((self.game / "tickets/T-0003.md").read_text(encoding="utf-8")), [
            "Beside Greta's table one sees no basket", "The sun keeps its colour all evening", "Greta's loaf is as large as a cart"])
        landed = self.kept("ticket.landed")[-1]
        self.assertEqual((landed["data"]["left"], landed["summary"].split(")")[1]), ("T-0003", ", but for what was left over: T-0003"))

    def test_a_landing_that_was_cut_off_just_before_its_commit_saves_the_new_piece_too(self):
        self.handed_over(2)
        self.assertEqual(self.says("reviewer", "review verdict: approve", small=self.SMALL, unkept="none")[0], 0)
        self.yes("verify", "T-0001", role="qa")
        with mock.patch.object(worktree, "_commit_the_end", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.tool("land", "T-0001")
        self.yes("land", "T-0001")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertIn("left_of: T-0001", self.git("show", "HEAD:games/pong/tickets/T-0003.md"))

    def test_such_a_piece_leaves_nothing_over_itself_and_a_ticket_one_at_a_time(self):
        made = {"type": "ticket.created", "ticket": "T-0003", "data": {"left_of": "T-0001"}}
        self.assertEqual(worktree.all_hold([made], "T-0003"), "it is itself what was left over in T-0001")
        self.assertEqual(worktree.all_hold([made], "T-0001"), "T-0003 still waits, with what was left over in it before")
        self.assertEqual(worktree.all_hold([made, {"type": "ticket.moved", "ticket": "T-0003", "data": {"to": "done"}}], "T-0001"), "")

    def test_what_the_person_could_not_read_and_what_is_not_small_is_refused(self):
        self.handed_over(2)
        for words, unkept, why in (("1. Assets/Game/View.cs is wrong", "none", "the person reads this on their page"), (self.SMALL, None, "nobody has said which promises"),
                                   (self.SMALL, "7", "unkept takes the numbers"), (self.SMALL, "1,2,3", "none of its promises would be kept")):
            with self.subTest(why):
                self.assertIn(why, self.no("verify", "T-0001", "--small", words, *(["--unkept", unkept] if unkept else []), role="qa"))

    def test_the_points_of_a_text(self):
        for text, its in {"1. the loaf is 2. 5 m long 2. the glass": ["the loaf is", "5 m long 2. the glass"], "the loaf; the glass": ["the loaf; the glass"], "none": [], "": [], None: [],
                          "1) a, 2) b; 3) c": ["a", "b", "c"]}.items():
            self.assertEqual(worktree.points_in(text), its)


class ThreeAtOnceTests(test_p_whats_next.NextBase):
    """Each piece in work has agents and a Godot of its own on somebody's computer, so no more than three go on at once, also for a conversation that has nothing but
    the list: after a first piece has landed it named all seven others in one line."""

    def test_the_list_names_only_as_many_as_may_begin(self):
        self.slice()
        self.ticket("T-0001", "done")
        for n in range(2, 9):
            self.ticket("T-%04d" % n, "ready", title="Piece %d" % n)

        def builds():
            return [tid for one in self.items()["now"] if one["kind"] == "build" for tid in one["ids"]]
        got = self.one("build")
        self.assertEqual((got["ids"], got["text"]), (["T-0002", "T-0003", "T-0004"], 'Build "Piece 2" and two more'))
        self.assertIn(". No more than three pieces go on at once. 4 more are ready, and this list names the next one when one has landed", got["how"])
        for n, stage, rest in ((2, "building", 2), (3, "review", 1), (4, "qa", 0)):
            self.ticket("T-%04d" % n, stage, title="Piece %d" % n)
            self.assertEqual(builds(), ["T-%04d" % one for one in range(n + 1, n + 1 + rest)], stage)
        self.ticket("T-0003", "blocked", title="Piece 3")  # it waits for somebody, and holds no place
        self.assertEqual(builds(), ["T-0005"])
        self.emit("ticket.copied", ticket="T-0007", data={"goes_on": False})
        self.emit("ticket.saved", ticket="T-0007", actor="qa", data={"commit": "1" * 40, "message": "T-0007: tests that fail"})
        self.assertEqual(builds(), ["T-0007"], "what has its tests already goes before what has nothing")
        there = self.game.parent / ".worktrees"
        self.addCleanup(shutil.rmtree, there, True)
        write(there, {"demo-T-0008/demo/game.json": "{}"})
        self.assertEqual(builds(), ["T-0007", "T-0008"], "what has a copy has begun: it is gone on with, and takes the place of one that has none")


class FourthTests(test_a_worktree.Repos):
    def test_a_fourth_piece_gets_its_copy_when_one_has_landed(self):
        plain = (self.game / "tickets/T-0001.md").read_text(encoding="utf-8")
        for n, kind in ((6, "code"), (7, "code"), (8, "code"), (9, "code"), (10, "look")):
            text = plain.replace("T-0001", "T-%04d" % n)
            self.assertNotEqual(records.set_front_matter(text, "kind", kind) or "", "")
            write(self.game, {"tickets/T-%04d.md" % n: records.set_front_matter(records.set_front_matter(text, "kind", kind), "stage", "ready")})
        self.git("add", "-A")
        self.git("commit", "-qm", "four pieces, and a model")
        for tid in ("T-0006", "T-0007", "T-0008"):
            self.yes("create", tid)
        self.move("T-0006", "building")
        said = self.no("create", "T-0009", says="T-0009 gets no copy yet: T-0006, T-0007, T-0008 are in work, and no more than three pieces go on at the same time")
        self.assertIn("create --project-dir games/pong T-0009", said)
        self.assertFalse(self.copy_of("T-0009").exists())
        self.yes("create", "T-0010")  # new versions of a model wait for the person, and hold nobody up
        self.move("T-0006", "blocked")
        self.yes("create", "T-0009")


class LeftOverNextTests(test_p_whats_next.NextBase):
    """It is built before all others, and keeps nobody from playing what is there."""
    FAR = "The loaf is as large as a cart (spec 2.1)"

    def test_it_comes_first_and_the_person_is_asked_to_play_meanwhile(self):
        self.slice()
        for tid, stage, title, kind in (("T-0001", "done", "The evening", "code"), ("T-0002", "ready", "The night", "code"), ("T-0004", "ready", "Playtest: The evening", "playtest")):
            self.ticket(tid, stage, title=title, kind=kind)
        self.assertEqual(ticket.new_ticket(self.game, "What was left over in The evening", acceptance=["- [ ] it goes dark", "- [ ] This is mended: " + self.FAR], out_of_scope=["- the rest"],
                                           left_of="T-0001"), "T-0005")
        self.assertEqual(ticket.move_ticket(self.game, "T-0005", "ready"), 0)
        builds = [one for one in self.items()["now"] if one["kind"] == "build"]
        self.assertEqual([one["ids"] for one in builds], [["T-0005"], ["T-0002"]])
        self.assertEqual(builds[0]["text"], 'Put right what was left over in "The evening": The loaf is as large as a cart')
        self.assertNotIn("play", [one["kind"] for one in self.items()["now"]], "the night is still to be built")
        self.ticket("T-0002", "done", title="The night")
        self.assertEqual(self.one("play")["ids"], ["T-0004"])

    def test_the_request_lists_it_too_and_a_second_call_changes_nothing(self):
        rid = self.approved()
        path = self.game / "tickets/T-0001.md"
        wanted = ticket.promises_of(path.read_text(encoding="utf-8"))[0]  # a line of what the person has said yes to
        path.write_text(path.read_text(encoding="utf-8").replace("## Out of scope", "- [x] and the rest is as before\n\n## Out of scope", 1), encoding="utf-8")
        before = ticket.promises_of(path.read_text(encoding="utf-8"))
        self.assertEqual(ticket.leave_over(self.game, "T-0001", [self.FAR], [wanted]), "T-0003")
        then = {one.name: one.read_bytes() for one in (self.game / "tickets").iterdir()}
        self.assertEqual(ticket.leave_over(self.game, "T-0001", [self.FAR], [wanted]), "T-0003")
        self.assertEqual({one.name: one.read_bytes() for one in (self.game / "tickets").iterdir()}, then)
        self.assertEqual(ticket.promises_of(then["T-0003.md"].decode("utf-8")), [wanted, "This is mended: " + self.FAR])
        self.assertEqual(ticket.promises_of(path.read_text(encoding="utf-8")), [one for one in before if one != wanted])
        self.assertEqual(json.loads((self.game / "requests" / (rid + ".json")).read_text(encoding="utf-8"))["tickets"], ["T-0001", "T-0002", "T-0003"])
        self.assertEqual(request_schema.validate_game(self.game), [], "C25: what was asked for stands in one of its tickets, word for word")


class TestsFirstTests(unittest.TestCase):
    """Before the builder begins the tests do not build, so nobody could run them, and what was wrong in them came out an hour later. All of it is
    read in one go here, for that takes some seconds."""
    FILES = {
        "SimTests/SimTests.csproj": "<Project />\n",
        "Assets/Sim/World.cs": "namespace Game.Sim { public sealed class World { public int Here { get { return 0; } } public void Step(int by) { } } }\n",
        "SimTests/EveryGame.cs": "namespace SimTests { public static class EveryGame { public static void Check(bool yes, string why) { if (!yes) throw new System.Exception(why); } } }\n",
        "Assets/Tests/LampTest.cs": """using Godot;
public partial class LampTest : Node
{
    private static readonly StringName Lamp = "Lamp";
    private bool Is(Node node) { return node.Name == Lamp; }
    private Node Found() { return GetNode("Lamp"); }
    private bool Pressed() { return Input.IsActionPressed(Lamp); }
}
"""}
    PIP = """using Game.Sim;
namespace SimTests
{
    public sealed class %s
    {
        public World W = new World();
        public int Here { get { return W.Here; } }
        public void Into(int place)
        {
            string by = place == 0 ? "door" : "mill";
            if (Here == place) return;
            if (%s) Into(0);
            if (Here == place) return;
            W.Step(by.Length);
        }
        public void Down(int n) { if (n == 0) return; Down(n - 1); }
    }
}
"""
    BODIES = {"Asks": """Lamp lamp = w.LampAt(3, "mill");
Check(w.Minute > 30, "");
if (w.Night) w.Step(1, true);
int lit = Lamps.Count(w);
bool on = w.Set[0];
if (w.Where("mill", out int x, out int y)) w.Step(x + y);
string said = "it is " + w.Places.Here.Number;""",
              "Helper": 'Chek(true, "");', "Text": "string s = 3;", "OfText": 'int n = "lamp".Lit();', "NoSharp": "int x = ;", "Number": 'Check(3, "");', "Twofold": "w.Lit(3);\nif (w.Lit > 2) w.Step(1);"}

    @classmethod
    def setUpClass(cls):
        if not shutil.which("dotnet"):
            raise unittest.SkipTest("dotnet is not here")
        at = Path(tempfile.mkdtemp(prefix="studio-test-"))
        cls.addClassCleanup(shutil.rmtree, at, True)
        game = at / "Grüne Spiele" / "pong"
        write(game, {**cls.FILES, "SimTests/Pip.cs": cls.PIP % ("Pip", "Here != 0 && Here != place"), "SimTests/Pop.cs": cls.PIP % ("Pop", "place != 0 && Here != 0"), **{
            "SimTests/%s.cs" % name: "using System.Linq; using Game.Sim; using static SimTests.EveryGame;\nnamespace SimTests { public static class %s { static void Burns() { World w = new World();\n%s\n} } }\n" % (
                name, body) for name, body in cls.BODIES.items()}})
        cls.game, before = game, sorted(at.rglob("*"))
        with mock.patch.dict(os.environ, {"LC_ALL": "de_DE.UTF-8", "LANG": "de_DE.UTF-8"}):  # a computer in German, and the compiler's library would answer in it
            cls.asks, cls.wrong = tests_first.look(game)
        cls.left = [path for path in at.rglob("*") if path not in before and ".studio" not in path.parts]

    def of(self, name):
        """What is wrong in one of the files."""
        return [line[len(name) + 1:] for line in self.wrong if line.startswith(name + ":")]

    def test_what_the_builder_has_to_write_is_listed_with_its_form_and_is_no_fault(self):
        self.assertEqual(self.of("SimTests/Asks.cs"), [])
        its = {name: int(at[0].split(":")[1]) for name, at in self.asks.items() if at[0].startswith("SimTests/Asks.cs")}
        self.assertEqual(its, {
            "Lamp": 3, "World.LampAt(int, string)": 3, "World.Minute gives int": 4, "World.Night gives bool": 5, "World.Step, as in w.Step(1, true)": 5, "Lamps.Count(World) gives int": 6,
            "World.Set[int] gives bool": 7, "World.Where(string, out int, out int) gives bool": 8, "World.Places.Here.Number": 9})

    def test_what_no_builder_can_mend_is_wrong(self):
        for name, words in {"Helper": "'Chek' does not exist", "Text": "'int' to 'string'", "OfText": "'Lit'", "NoSharp": "CS1525", "Number": "'int' to 'bool'"}.items():
            with self.subTest(name):
                its = self.of("SimTests/%s.cs" % name)
                self.assertEqual(len(its), 1, its)
                self.assertRegex(its[0], "^3  .*" + words)
        self.assertEqual(self.of("SimTests/Twofold.cs"), ["4  World.Lit is read here as a value and called in SimTests/Twofold.cs:3. No code can be both: take one of the two."])

    def test_a_helper_that_calls_itself_for_ever_is_found(self):
        """In a trial all tests of the first piece went through such a one. Its builder found it after 47 minutes, and waited 67 for the answer."""
        self.assertEqual(self.of("SimTests/Pip.cs"), ["12  Pip.Into calls itself here for ever: all that leads to this line holds again in Into(0). Say what ends it."])
        self.assertEqual(self.of("SimTests/Pop.cs"), [], "the way out of a place is through its door, and that one is no place")

    def test_a_name_of_godots_that_is_made_while_a_test_runs_is_found(self):
        if not fc.godot_bin():
            self.skipTest("Godot is not here")
        self.assertEqual([line.split(" makes one of")[0] for line in self.of("Assets/Tests/LampTest.cs")], ["5  node.Name", '6  "Lamp"'])

    def test_in_a_macs_app_it_is_found_too_and_else_somebody_says_that_these_were_not_read(self):
        """There what a game is built against does not lie beside the program, and Assets/Tests was left out without a word."""
        at = Path(tempfile.mkdtemp(prefix="studio-test-"))
        self.addCleanup(shutil.rmtree, at, True)
        app = at.resolve() / "Godot_mono.app" / "Contents"
        write(app, {"MacOS/Godot": "x", "Resources/GodotSharp/Api/Debug/GodotSharp.dll": "x"})
        with mock.patch.object(godot_run, "_godot", return_value=str(app / "MacOS" / "Godot")):
            self.assertEqual(tests_first._sharp(), app / "Resources" / "GodotSharp" / "Api" / "Debug" / "GodotSharp.dll")
        for found, wanted in ((app, False), (None, True)):
            said = io.StringIO()
            with mock.patch.object(tests_first, "look", return_value=({}, [])), mock.patch.object(tests_first, "_sharp", return_value=found), contextlib.redirect_stdout(said):
                self.assertEqual(tests_first.main([str(self.game)]), 0)
            self.assertEqual("Nobody has looked through Assets/Tests/" in said.getvalue(), wanted)

    def test_the_next_look_takes_the_program_of_this_one(self):
        with mock.patch.object(tests_first, "_build_reader", side_effect=AssertionError("it was built again")):
            _, wrong = tests_first.look(self.game, godot=False)
        self.assertEqual(wrong, [one for one in self.wrong if one.startswith("SimTests/")])

    def test_it_writes_nothing_and_says_when_it_cannot_look(self):
        self.assertEqual(self.left, [])
        with self.assertRaisesRegex(godot_run.Problem, "no SimTests/SimTests.csproj"):
            tests_first.look(tempfile.gettempdir())
        said = io.StringIO()
        with mock.patch.object(tests_first, "look", side_effect=godot_run.Problem("it is raining")), contextlib.redirect_stderr(said):
            self.assertEqual(tests_first.main(["x"]), 2)
        self.assertEqual(said.getvalue(), "PROBLEM: it is raining\n")


class LeftOverPageTests(test_p_page_run.PageCase):
    """What a piece came into the game without stands where the person plays it: nothing of that is hushed up, and nobody has to tell the studio of it."""

    def test_the_page_says_it_beside_the_button_and_in_its_list(self):
        for path in (self.game / "tickets").glob("T-*.md"):
            path.unlink()
        for tid, stage, kind, more in (("T-0001", "done", "code", ""), ("T-0002", "ready", "playtest", ""), ("T-0003", "ready", "code", "left_of: T-0001\n")):
            write(self.game, {"tickets/%s.md" % tid: "---\nid: %s\ntitle: The evening\nstage: %s\nkind: %s\n%s---\n\n# it\n\n## Acceptance criteria\n"
                              "- [ ] it goes dark\n- [ ] This is mended: The loaf is too large (spec 2.1)\n- [ ] This is mended: No bread in the basket.\n" % (tid, stage, kind, more)})
        got = self.ask([self.studio({"state": "working"})], """const say = (x) => x ? x.textContent : null, left = stateOf("demo").tickets.list.map((t) => t.left.length);
            return [left, say(knownAlready("demo")), toPlay("demo").map((t) => t.id), howFar({ stage: "building", since: "", left: ["The loaf is too large"] }, []),
              TELL["ticket.landed"]({ project: "demo", ticket: "T-0001", summary: "" }, { title: "The evening", left: "T-0003" }), TELL["ticket.landed"]({ project: "demo", ticket: "T-0001", summary: "" }, { title: "The evening" })];""")[0]
        self.assertEqual(got, [[0, 0, 2], "Known already, and put right next: The loaf is too large; No bread in the basket.", ["T-0002"], "it puts right: The loaf is too large",
                               "\u201cThe evening\u201d is in the game now. What is small and still missing in it comes next", "\u201cThe evening\u201d is in the game now"])
        for line in ('play ? knownAlready(slug) : null,', 'q.play === "game" ? [playRow(w.game, "", "Play the game"), knownAlready(w.game)]'):
            self.assertIn(line, self.page)


class KeptReaderTests(unittest.TestCase):
    """The program that reads the tests was built anew at each look: ten seconds, and minutes on a computer where others are at work."""

    def setUp(self):
        self.studio = Path(tempfile.mkdtemp(prefix="studio-test-"))
        self.addCleanup(shutil.rmtree, self.studio, True)
        self.game = self.studio / "games/pong"
        self.copies = [self.studio / "games/.worktrees" / ("pong-T-000%d" % n) / "games/pong" for n in (1, 2)]
        for one in [self.game, *self.copies]:
            write(one, {"game.json": '{"slug": "pong"}\n'})
        self.built = []
        for patch in (mock.patch.dict(os.environ, {"STUDIO_ROOT": str(self.studio)}), mock.patch.object(tests_first, "_build_reader", self.build),
                      mock.patch.object(godot_run, "dotnet_here", lambda folder: ["this .NET"])):
            patch.start()
            self.addCleanup(patch.stop)

    def build(self, dotnet):
        """In place of .NET: the program and what belongs to it, in a folder that is gone when Python ends."""
        folder = self.studio / ("built %d" % len(self.built))
        write(folder, {"tests_first.dll": "program %d" % len(self.built), "de/words.dll": "words"})
        self.built.append(folder / "tests_first.dll")
        return self.built[-1]

    def read(self, game):
        """What program a look would start, and with what beside it."""
        program = tests_first._reader("dotnet", game.resolve())
        return program.read_text(encoding="utf-8"), (program.parent / "de/words.dll").read_text(encoding="utf-8")

    def test_it_is_built_once_for_a_game_and_all_its_copies(self):
        self.assertEqual([self.read(one) for one in (self.copies[0], self.copies[1], self.game, self.copies[0])], [("program 0", "words")] * 4)
        self.assertEqual(len(self.built), 1)
        self.assertEqual(sorted(path.name for path in (self.game / ".studio/prepared").iterdir() if path.is_dir()), ["tests"])
        self.assertFalse((self.copies[0] / ".studio").exists(), "a copy goes with its ticket")

    def test_another_dotnet_or_half_a_program_brings_a_new_one(self):
        self.read(self.game)
        with mock.patch.object(godot_run, "dotnet_here", lambda folder: ["the next .NET"]):
            self.assertEqual(self.read(self.game)[0], "program 1")
        (self.game / ".studio/prepared/tests/made/de/words.dll").unlink()
        with mock.patch.object(godot_run, "dotnet_here", lambda folder: ["the next .NET"]):
            self.assertEqual(self.read(self.game), ("program 2", "words"))

    def test_where_nothing_can_be_kept_it_is_built_as_before(self):
        write(self.game, {".studio": "a file and no folder"})
        self.assertEqual([self.read(self.copies[0])[0], self.read(self.copies[0])[0]], ["program 0", "program 1"])


class SavedFirstTests(Beside):
    """`save` looks through the tests by itself when qa saves, for a rule that stands in a page alone is forgotten."""

    def saves(self, found, *more, role="qa", words="T-0001: tests that fail"):
        """(exit code, what was said, whether anybody has looked) of a save, where a look finds this."""
        look = mock.Mock(side_effect=found) if isinstance(found, Exception) else mock.Mock(return_value=found)
        with mock.patch.object(tests_first, "look", look):
            code, said = self.tool("save", "T-0001", "-m", words, *more, role=role)
        return code, said, look.called

    def setUp(self):
        super().setUp()
        self.copy = self.begun(both=False)
        self.qa_writes({"SimTests/SimTests.csproj": "<Project />\n", "SimTests/FirstTests.cs": "class FirstTests { int boat; }\n"})

    def test_what_no_builder_can_mend_is_not_saved_and_what_he_has_to_write_is_said(self):
        was = self.git("rev-parse", "HEAD", at=self.copy)
        code, said, _ = self.saves(({"World.Minute gives int": ["SimTests/FirstTests.cs:3"]}, ["SimTests/Pip.cs:12  Pip.Into calls itself here for ever"]))
        self.assertEqual((code, self.git("rev-parse", "HEAD", at=self.copy)), (1, was))
        self.assertIn("no builder can mend it:\n  SimTests/Pip.cs:12  Pip.Into calls itself here for ever", said)
        self.assertIn("the test is right", said)
        code, said, _ = self.saves(({"World.Minute gives int": ["SimTests/FirstTests.cs:3"]}, []))
        self.assertEqual(code, 0, said)
        self.assertIn("The tests ask this of the builder:\n  World.Minute gives int   (SimTests/FirstTests.cs:3)", said)

    def test_qa_can_say_that_it_is_right_all_the_same_and_nothing_else_holds_it_up(self):
        code, said, _ = self.saves(({}, ["SimTests/Pip.cs:12  odd"]), words="T-0001: tests that fail. What is said of Pip: the test is right")
        self.assertEqual((code, "NOTE" in said and "SimTests/Pip.cs:12  odd" in said), (0, True), said)
        self.qa_writes({"SimTests/FirstTests.cs": "class FirstTests { int ship; }\n"})
        code, said, _ = self.saves(godot_run.Problem("dotnet is not here"))
        self.assertEqual((code, "nobody has looked through the tests: dotnet is not here" in said), (0, True), said)

    def test_only_what_qa_saves_before_the_handover_is_looked_at(self):
        self.assertTrue(self.saves(({}, []))[2])
        self.assertFalse(self.saves(({}, []))[2], "nothing of the tests has changed since")
        write(self.copy, {"Assets/Sim/Rules.cs": "class Rules { int more; }\n"})
        self.assertFalse(self.saves(({}, []), role="builder", words="T-0001: built")[2])
        self.move("T-0001", "review")
        self.move("T-0001", "qa")
        self.qa_writes({"SimTests/FirstTests.cs": "class FirstTests { int ferry; }\n"})
        self.assertFalse(self.saves(({}, []))[2], "verify runs them all a moment later")


class ItemTests(test_p_whats_next.NextBase):
    """What the list says of a test that a builder thinks is wrong, and for what the bell rings."""
    ONE, TWO = "wrong-test demo T-0001 1111111", "wrong-test demo T-0001 2222222"

    def setUp(self):
        super().setUp()
        self.slice()
        self.ticket("T-0001", "building")
        self.emit("ticket.copied", ticket="T-0001", data={"goes_on": False})
        self.emit("ticket.saved", ticket="T-0001", actor="qa", data={"commit": "0" * 40, "message": "T-0001: tests that fail"})
        self.agent("builder")

    def now(self):
        return [key for key in super().now() if key != "parts demo slice"]  # that question stands beside all of this

    def agent(self, role, tid="T-0001", who=None):
        data = {"agent_id": who or role, "agent_type": role, "session_id": "s"}
        self.emit("agent.started", project="studio", actor=role, data=dict(data, hook_event="SubagentStart"))
        if tid:
            self.emit("tool.used", "Bash", ticket=tid, actor=role, data=dict(data, tool_name="Bash"))

    def ends(self, who):
        self.emit("agent.stopped", actor="builder" if who == "second" else who, data={"agent_id": who, "session_id": "s"})

    def says_so(self, commit="1", tid="T-0001"):
        self.emit("ticket.saved", ticket=tid, actor="builder", data={"commit": commit * 40, "message": "%s: a test is wrong" % tid})

    def test_it_is_looked_at_while_the_builder_goes_on(self):
        self.assertEqual(self.now(), [])
        self.says_so()
        self.assertEqual(self.now(), [self.ONE], "its builder is at work, so nothing else is to be done about that piece")
        got = self.one("wrong-test")
        self.assertEqual(got["text"], 'Look at a test of the piece "Jump" that seems to ask for the wrong thing')
        for words in ("The qa agent, in the background", "T-0001", '"When a builder says that a test is wrong" in its page', "The builder goes on there meanwhile, so send it nothing"):
            self.assertIn(words, got["how"])
        for page, heading in (("agents/qa.md", "## When a builder says that a test is wrong"), ("agents/builder.md", '-m "T-####: a test is wrong"'),
                              ("skills/build/SKILL.md", "`a test is wrong`: at once a `qa` agent in the background beside it"), ("skills/run-studio/SKILL.md", "**wrong-test**: ")):
            self.assertIn(heading, (test_p_whats_next.REPO / ".claude" / page).read_text(encoding="utf-8"), page)

    def test_it_is_not_named_while_a_qa_agent_is_at_that_ticket_nor_once_qa_has_saved(self):
        self.says_so()
        self.agent("qa", "T-0002", "another")
        self.assertEqual(self.now(), [self.ONE], "that one writes the tests of the next piece")
        self.agent("qa", "")
        self.assertEqual(self.now(), [], "it has not said yet at which one it is")
        with mock.patch.object(whats_next, "BEGINS", 0):
            self.assertEqual(self.now(), [self.ONE])
        self.emit("tool.used", "Bash", ticket="T-0001", actor="qa", data={"agent_id": "qa", "agent_type": "qa", "session_id": "s", "tool_name": "Bash"})
        with mock.patch.object(whats_next, "BEGINS", 0):
            self.assertEqual(self.now(), [])
        self.ends("qa")
        self.assertEqual(self.now(), [self.ONE], "it was cut off before it could say anything")
        self.emit("ticket.saved", ticket="T-0001", actor="qa", data={"commit": "a" * 40, "message": "T-0001: the test is right"})
        self.assertEqual(self.now(), [])

    def test_a_no_brings_a_builder_at_once_also_while_qa_still_looks(self):
        """In a trial the reviewers had said no after 2 minutes, and the builder heard of it after 44."""
        self.emit("ticket.saved", ticket="T-0001", actor="builder", data={"commit": "3" * 40, "message": "T-0001: built"})
        self.emit("ticket.moved", ticket="T-0001", actor="builder", data={"from": "building", "to": "review"})
        self.ends("builder")
        self.ticket("T-0001", "qa")
        self.agent("qa")
        self.agent("reviewer")
        self.assertEqual(self.now(), [])
        self.emit("note", "review verdict: changes requested", ticket="T-0001", actor="reviewer", data={"findings": "the lamp never goes out"})
        self.ends("reviewer")
        self.assertEqual(self.now(), ["carry-on demo T-0001"])
        got = self.one("carry-on")
        self.assertEqual(got["text"], 'Mend the piece "Jump", for a look at it has found something')
        for words in ('"At a no": a fresh builder agent now, in the background', "python tools/worktree.py points --project-dir", "Whoever still looks at the ticket goes on beside it"):
            self.assertIn(words, got["how"])
        self.agent("builder", "", "second")
        self.assertEqual(self.now(), [], "it has begun, and has not said yet with what")
        with mock.patch.object(whats_next, "BEGINS", 0):
            self.emit("tool.used", "Bash", ticket="T-0001", actor="builder", data={"agent_id": "second", "agent_type": "builder", "session_id": "s", "tool_name": "Bash"})
            self.assertEqual(self.now(), [])
            self.ends("second")
            self.assertEqual(self.now(), ["carry-on demo T-0001"], "it was cut off before it could save anything")
            self.emit("ticket.saved", ticket="T-0001", actor="builder", data={"commit": "4" * 40, "message": "T-0001: mended"})
            self.assertEqual(self.now(), [], "qa is still at it, and what comes then the builder has begun")
            self.ends("qa")
            self.assertEqual(self.one("carry-on")["text"], 'Go on with the piece "Jump"')

    def test_the_same_save_is_new_only_once_and_the_next_one_is_new(self):
        self.says_so()
        seen = self.items()["now"]
        keys = [i["key"] for i in seen]
        self.assertEqual(whats_next.new_among(seen, keys), [])
        self.emit("ticket.saved", ticket="T-0001", actor="builder", data={"commit": "3" * 40, "message": "T-0001: the view"})
        self.assertEqual(self.now(), [self.ONE])
        self.emit("ticket.saved", ticket="T-0001", actor="qa", data={"commit": "a" * 40, "message": "T-0001: the test is mended"})
        self.says_so("2")
        self.assertEqual([i["key"] for i in whats_next.new_among(self.items()["now"], keys)], [self.TWO])

    def test_in_blocked_it_waits_for_qa_and_not_for_the_person(self):
        self.says_so()
        self.emit("ticket.moved", ticket="T-0001", actor="builder", data={"from": "building", "to": "blocked"})
        self.ticket("T-0001", "blocked")
        self.ends("builder")
        self.assertEqual(self.now(), [self.ONE])
        self.assertIn('Then /build, "At a no"', self.one("wrong-test")["how"])
        with mock.patch.object(whats_next, "_steps", return_value="used up"):  # then qa could do nothing either
            self.assertEqual(self.now(), ["blocked demo T-0001"])
        self.emit("ticket.saved", ticket="T-0001", actor="qa", data={"commit": "a" * 40, "message": "T-0001: the test is right"})
        self.assertEqual(self.now(), ["blocked demo T-0001"])
        self.ticket("T-0001", "blocked", given_up=True)
        self.says_so("2")
        self.assertNotIn(self.TWO, self.now())


class BellTests(test_p_whats_next.RunBase):
    def test_it_rings_at_the_next_look_and_not_twice_for_the_same_save(self):
        on_the_page(self.slice)
        self.ticket("T-0001", "building")
        self.emit("ticket.copied", ticket="T-0001", data={"goes_on": False})
        self.emit("tool.used", "Bash", ticket="T-0001", actor="builder", data={"agent_id": "b", "session_id": test_p_whats_next.ME, "tool_name": "Bash"})
        self.run_is(helpers=1, left=[i["key"] for i in self.items()["now"]])
        self.at[61] = lambda: self.emit("ticket.saved", ticket="T-0001", actor="builder", data={"commit": "1" * 40, "message": "T-0001: a test is wrong"})
        said, after = self.bell()
        self.assertTrue(61 <= after <= 61 + 2 * whats_next.LOOK, said)
        self.assertIn('Look at a test of the piece "Jump"', said)
        self.run_is(helpers=1, left=[i["key"] for i in self.items()["now"]])
        self.assertEqual(self.bell(minutes=5)[1], 300, "it was named, and left lying")


if __name__ == "__main__":
    unittest.main()
