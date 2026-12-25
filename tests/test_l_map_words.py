"""Words that must stay in step with the code for the game map (C28).

No test can judge whether a skill reads well; a fresh agent does that. These
tests catch the cheap failures: a command the tool does not have, a part id that is not on
the map, a heading an agent is told to fill that the template lacks, a control the registry
does not list. Nothing here writes a file or needs Godot or dotnet.

Some of the files are not here yet. A test that reads one is skipped until it comes, and then
runs by itself (waits_for). Once the studio is whole (WHOLE), no test is skipped any more: a
missing file is a failure then, and so is a check that a run without --controls leaves out.
"""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "walk-the-map" / "SKILL.md"
EXAMPLE = SKILL.parent / "examples" / "falling-blocks-first-map.md"
COMMAND = ROOT / ".claude" / "commands" / "map.md"
TOOLS = ROOT / "tools"
MAP = ROOT / "catalog" / "game-map.json"

sys.path.insert(0, str(TOOLS))
import checks  # noqa: E402
import map_schema  # noqa: E402


def read(path):
    return path.read_text(encoding="utf-8")


def subcommands(text, tool="game_map"):
    """Every subcommand the text quotes as `python tools/<tool>.py <sub> ...`."""
    return set(re.findall(r"python tools/%s\.py ([a-z][a-z-]*)" % tool, text))


def accepts(tool, sub, option=None):
    """True when `python tools/<tool>.py <sub> --help` exits 0 (and lists the option)."""
    r = subprocess.run([sys.executable, str(TOOLS / (tool + ".py")), sub, "--help"],
                       capture_output=True, text=True)
    return r.returncode == 0 and (option is None or option in r.stdout)


def flat(path):
    """A file's words with one blank between them, wherever its lines end."""
    return " ".join(read(path).split())


def part_ids():
    return {p["id"] for p in json.loads(read(MAP))["parts"]}


REGISTRY = ROOT / "CONTROLS.md"
# The list of all controls comes with the last part of the studio. It is what tells whether the studio is whole, and not
# checks.DEFAULT: then C28 could drop out of the default run, and these tests would only fall silent.
WHOLE = REGISTRY.is_file()


def waits_for(*paths):
    """Skip a test while a file it reads is still to come."""
    missing = ", ".join(p.relative_to(ROOT).as_posix() for p in paths if not p.is_file())
    return unittest.skipIf(missing and not WHOLE, "not here yet: " + missing)


class SkillAndCommandTests(unittest.TestCase):
    def test_skill_front_matter(self):
        text = read(SKILL)
        self.assertTrue(text.startswith("---\nname: walk-the-map\ndescription: Use when "), text[:80])
        description = text.split("\n")[2]
        self.assertTrue(description.endswith("Also when `/map` is run."), description)

    def test_command_names_the_skill_and_the_rule(self):
        text = read(COMMAND)
        self.assertIn("(C28, C16; P6)", text.split("\n")[1])
        self.assertIn("argument-hint:", text.split("\n")[2])
        self.assertIn("$ARGUMENTS", text)
        self.assertIn("`walk-the-map` skill", text)
        self.assertIn("never decide for them and never infer a mark", text)
        self.assertIn("wait for a plain yes", text)
        self.assertIn("a question that offered more than one answer", text)
        self.assertIn("`/map` shows the map again at any time", text)

    def test_the_skill_uses_every_command_a_person_needs(self):
        self.assertLessEqual({"show", "mark", "done", "reopen"}, subcommands(read(SKILL)))

    def test_every_quoted_command_is_one_the_tool_has(self):
        for path in (SKILL, EXAMPLE, COMMAND):
            for sub in sorted(subcommands(read(path))):
                with self.subTest(file=path.name, sub=sub):
                    self.assertTrue(accepts("game_map", sub), "game_map.py has no '%s'" % sub)

    def test_mark_lines_use_the_tools_three_words(self):
        marks = re.findall(r"python tools/game_map\.py mark --project-dir \S+ \S+ ([^\s`]+)([^`\n]*)",
                           read(SKILL) + read(EXAMPLE))
        self.assertTrue(marks)
        for word, rest in marks:
            with self.subTest(word=word):
                self.assertIn(word, ("needed", "not-needed", "later"))
                self.assertEqual("--reason" in rest, word == "not-needed")

    def test_the_example_names_only_parts_on_the_map(self):
        text = read(EXAMPLE)
        used = set(re.findall(r"game_map\.py (?:mark|done|reopen) --project-dir \S+ ([a-z0-9-]+)", text))
        used |= set(re.findall(r"--part ([a-z0-9-]+)", text))
        self.assertTrue(used)
        self.assertEqual(used - part_ids(), set())
        for phrase in ("Eighteen parts are still undecided", "Type /map at any time",
                       "games/block-drop/docs/concept.md"):
            self.assertIn(phrase, text)

    def test_the_example_keeps_the_skills_own_rules(self):
        text, titles = read(EXAMPLE), {p["id"]: p["title"] for p in map_schema.load_map()["parts"]}
        # a part is named by its exact title, every time
        for loose in ("The idea waits", "Controls are recorded", "about the controls", "controls now show"):
            with self.subTest(loose=loose):
                self.assertNotIn(loose, text)
        said = " ".join(text.split())
        for pid in ("idea", "controls"):
            self.assertIn("**%s** " % titles[pid], said)
        # the last message of a stop ends with the suggested next part and /map
        last = " ".join(text.split("## What the tool wrote")[0].split("**Skill:**")[-1].split())
        self.assertTrue(last.endswith("Next on the map is **%s**. Type /map at any time to see the map and carry on."
                                      % titles["idea"]), last)

    def test_an_unfinished_request_can_be_carried_on_or_set_aside(self):
        text = " ".join(read(SKILL).split())
        self.assertIn("On their no, ask one question:", text)
        self.assertIn("On a plain yes, reject the draft", text)  # never on anything less than the person's yes
        self.assertIn("On anything else change nothing", text)
        self.assertIn("`python tools/request.py reject --project-dir <game> <that request's id>`", text)
        self.assertIn("This is how unfinished work is set aside.", text)
        self.assertTrue(accepts("request", "reject"))

    def test_the_skill_says_where_open_work_is_named(self):
        text = " ".join(read(SKILL).split())
        self.assertIn("also for a part still `decide later` or `not needed`", text)
        self.assertIn("named after `; open:` on that part's line", text)
        self.assertNotIn("request for a part shows as `in progress`", text)

    def test_there_is_one_rule_for_the_persons_documents(self):
        """They are written into when the person says so, and then with nothing but what they said or saw. In the cloud
        they cannot open them, so "paste it in yourself" alone leads nowhere there."""
        named = [p for p in map_schema.load_map()["parts"] if re.search(r"docs/[a-z-]+\.md", p["enough"])]
        self.assertGreater(len(named), 3)
        for part in named:
            with self.subTest(part=part["id"]):
                self.assertRegex(part["enough"], r'That file is yours: (paste|put) (it|them|the list|the sentence) in '
                                 r'yourself, or say "write it in" and the studio puts in exactly what (it showed you|you said)\.')
        self.assertNotRegex(read(MAP), r"studio (writes|adds to|keeps|starts)\b|keeps it in docs/|kept in docs/|"
                            r"does not write in")
        skill = flat(SKILL)
        for said in ("Never write there of your own accord. Write there only when they have said so",
                     "then only what they said, unedited, or a text exactly as you showed it to them.",
                     "The designer asks questions and writes nothing into their files."):
            with self.subTest(said=said):
                self.assertIn(said, skill)
        for never in ("nobody in the studio writes", "The designer writes nothing.", "never say that the studio will"):
            with self.subTest(never=never):
                self.assertNotIn(never, skill)

    def test_an_answer_is_written_down_with_its_question(self):
        skill = flat(SKILL)
        self.assertIn("give every question back with their answer under it", skill)
        self.assertIn("put its question above each answer, as a line like the hints that stand in the file", skill)
        asked = re.search(r"`<!-- ([^`]+\?) -->`", skill).group(1)
        self.assertIn(asked, [q for p in map_schema.load_map()["parts"] for q in p["starter_questions"]])
        # and `done` is not offered as if all were there
        self.assertIn("Hold it against the part's `enough`, one piece after the other.", skill)
        self.assertIn("name what is missing", skill)

    def test_a_cloud_session_offers_only_what_works_there(self):
        skill = flat(SKILL)
        for said in ("**In a cloud session** (`CLAUDE_CODE_REMOTE` is `true`)",
                     "Say 'I will type them' or 'ask me'", "In a cloud session the second way does not exist",
                     "tells you how to start it on your own computer",
                     "In a cloud session ask whether you may push it, once at the end: what is not pushed is lost with "
                     "the machine."):
            with self.subTest(said=said):
                self.assertIn(said, skill)

    def test_a_new_game_can_be_played_and_the_skill_says_what_it_is(self):
        """It was said that there is nothing to start yet, and /playtest opened a Pong."""
        skill = flat(SKILL)
        self.assertIn("A new game starts from its first day, but it is a small Pong then", skill)
        self.assertNotIn("nothing to start", skill)
        self.assertTrue((ROOT / "templates" / "godot-game" / "Assets" / "Sim" / "Pong").is_dir())

    def test_nothing_is_called_saved_before_git_has_it(self):
        skill, example = flat(SKILL), read(EXAMPLE)
        self.assertIn("`git add <game>/game-map.json log/events.jsonl`", skill)
        self.assertIn("Only then say that it is saved.", skill)
        self.assertIn("At the end of each stage, save what was recorded", skill)  # there the person may leave
        self.assertIn("Save the marks first", skill)  # /build makes no copy of a game with a change that is not in git
        for text in (skill, example):
            self.assertNotIn("nothing is lost", text)
        self.assertIn("git add games/block-drop/game-map.json log/events.jsonl\ngit commit -m ", example)
        self.assertLess(example.index("git commit"), example.index(" is saved"))

    def test_the_skill_says_how_to_hand_the_persons_words_to_a_shell(self):
        skill = flat(SKILL)
        for said in ("put their words in single quotes, and write an apostrophe in them as `'\\''`",
                     "write an apostrophe as `''`", 'a backslash in front of each double quote (`\\"`)',
                     "`--reason='-boring'`", "Words that begin with `/` get a blank in front",
                     "Hold that line against their words."):
            with self.subTest(said=said):
                self.assertIn(said, skill)

    def test_a_damaged_file_is_put_right_in_the_conversation(self):
        """Not by the person, who may never have opened such a file, and not by an agent: the guard stops it (C28)."""
        skill = flat(SKILL)
        for said in ("**A damaged file.** You put it right, here in the conversation and on the person's word.",
                     "This is the one time that you write in `game-map.json` by hand",
                     "change that and nothing else", "`git checkout --ours -- <file>`", "`git show :3:<file>`",
                     "`git log --oneline -- <file>`", "`git checkout <version> -- <file>`",
                     "record it again on their yes"):
            with self.subTest(said=said):
                self.assertIn(said, skill)
        for never in ("Never edit the file for them", "not yours to repair by hand", "the person deletes this entry"):
            with self.subTest(never=never):
                self.assertNotIn(never, skill)

    def test_the_mark_rule_is_spelled_out(self):
        text = read(SKILL)
        self.assertIn("## A mark is the person's, never yours", text)
        for phrase in ('"start that"', '"just pick for me"', "silence", "written in a file",
                       "**Say it back first.**", 'Ask: "Is that right?"',
                       "a question that offered more than one answer",
                       "Say 'write first' or 'record it'", "Say 'write them in' or 'I will write it'",
                       "## After a mark, a walk or a stop", "what is wrong with it?",
                       "gate decision recorded: approve", "once in a conversation"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_house_style(self):
        for path in (SKILL, EXAMPLE, COMMAND):
            text = read(path)
            with self.subTest(file=path.name):
                self.assertNotIn("\u2014", text, "no em dashes")
                self.assertIsNone(re.search(r"(?<!game-)map\.json", text),
                                  "the game's file is game-map.json")


class MapTextTests(unittest.TestCase):
    """What the map tells the person about computers and packages, held to what Godot 4.8 and this studio can do."""

    def setUp(self):
        self.map = map_schema.load_map()
        self.parts = {p["id"]: p for p in self.map["parts"]}

    def sentences(self):
        """(where, sentence) for every text of the map."""
        def texts(value, where):
            if isinstance(value, str):
                yield where, value
            elif isinstance(value, dict):
                for key, inner in value.items():
                    yield from texts(inner, "%s/%s" % (where, value.get("id", key) if key == "id" else key))
            elif isinstance(value, list):
                for inner in value:
                    name = inner.get("id", "") if isinstance(inner, dict) else ""
                    yield from texts(inner, "%s/%s" % (where, name) if name else where)
        for where, text in texts(self.map, "map"):
            for sentence in re.split(r"(?<=[.?!:])\s+", text):
                yield where, sentence

    def test_games_are_for_windows_mac_and_linux(self):
        """A game in C# cannot be exported for the web in Godot 4.8, and on phones C# is an experiment."""
        for words in ("Windows, Mac and Linux each need their own.",):
            self.assertIn(words, self.map["words"]["build"])
        self.assertIn("the studio makes games for Windows, Mac and Linux computers only",
                      next(s for s in self.map["stages"] if s["id"] == "release")["leaves_out"])
        size, build = self.parts["size-and-platform"], self.parts["installable-build"]
        self.assertIn("the kind of computer it runs on, which is Windows, Mac or Linux. The studio makes no games for "
                      "phones, tablets or web pages.", size["what"])
        for part in (size, build):
            self.assertEqual(len([q for q in part["starter_questions"] if "Windows, Mac or Linux?" in q]), 1, part["id"])
        for where, sentence in self.sentences():
            if re.search(r"\b(phones?|tablets?|browser)\b", sentence):
                with self.subTest(where=where, sentence=sentence):
                    self.assertRegex(sentence, r"makes no games for|cannot make a game for|is not among them")

    def test_each_kind_of_computer_needs_a_build_of_its_own(self):
        build = self.parts["installable-build"]
        self.assertIn("One build fits one kind of computer", build["what"])
        self.assertIn("all of this holds for each of them", build["enough"])
        # and it is what changes with the kind of computer: the game itself hardly does
        self.assertIn("each further kind needs a build of its own at the end", self.parts["size-and-platform"]["why"])
        self.assertNotIn("almost everything", self.parts["size-and-platform"]["why"])

    def test_the_names_of_the_free_programs_go_with_the_game(self):
        """Godot and .NET ask for it: Engine.GetLicenseText() and Engine.GetCopyrightInfo() know Godot's part of the text."""
        build = self.parts["installable-build"]
        self.assertIn("Their rules ask for a text with their names and conditions beside each copy.", build["what"])
        self.assertIn("The text about the free programs can be read in the credits or in a file beside the game.",
                      build["enough"])

    def test_the_map_says_that_the_studio_cannot_make_a_package_as_long_as_that_is_so(self):
        """When a tool exports a game one day, this sentence has to go, and not sooner."""
        exporting = [p.name for p in sorted(TOOLS.glob("*.py")) if re.search(r"--export-(release|debug|pack)", read(p))]
        said = "The studio cannot make this package yet: that has to be added to the studio before this part can be finished."
        self.assertEqual(said in self.parts["installable-build"]["what"], not exporting, exporting)
        self.assertIn("Where the map says that the studio cannot do something yet", flat(SKILL))
        for where, sentence in self.sentences():  # and nothing else promises what no tool and no rule here does
            with self.subTest(where=where, sentence=sentence):
                self.assertNotRegex(sentence, r"studio (puts it there|does the measuring|keeps flashes)|"
                                    r"we write down|we will time")


GATE = ROOT / ".claude" / "commands" / "gate.md"
NEW_GAME = ROOT / ".claude" / "commands" / "new-game.md"
BRIEF = ROOT / "templates" / "docs" / "gate-brief.md"
AGENTS = ROOT / ".claude" / "agents"
PRODUCER, TECH_LEAD, QA = (AGENTS / (name + ".md") for name in ("producer", "tech-lead", "qa"))
REFINE = ROOT / ".claude" / "skills" / "refine-request" / "SKILL.md"
BRIEF_COMMAND = "python tools/game_map.py brief --project-dir <game> --gate <gate>"
BRIEF_HEADING = "## Game map: the parts for this stage"


class WiringTests(unittest.TestCase):
    @waits_for(GATE)
    def test_gate_walks_the_map_before_the_brief_is_written(self):
        text = read(GATE)
        walk, producer = text.index("`walk-the-map` skill"), text.index("`producer` subagent")
        self.assertLess(walk, producer, "the walk needs the human, so it comes before the brief")
        self.assertIn(BRIEF_COMMAND, text)
        self.assertIn("Never decide for them and never infer approval.", text)
        self.assertIn("none of them blocks the decision", text)
        self.assertIn("in all four stages", text)
        self.assertIn("only about the parts of that gate's own stage", text)
        skill = read(SKILL)
        for name in ("Asking which parts the game needs", "Marking a part done"):
            with self.subTest(section=name):
                self.assertIn('section "%s"' % name, text)
                self.assertIn("\n## %s\n" % name, skill)
        self.assertIn('Under the heading "%s"' % BRIEF_HEADING[3:], text)

    @waits_for(GATE, PRODUCER)
    def test_the_gate_lines_arrive_from_powershell_too(self):
        """PowerShell 5.1 strips the inner quotes of --data '{"gate":...}', no gate.decided is written, and the map goes on
        saying that the stage waits. `--set gate=<gate>` has none to lose. With --data the file has to say how to write it."""
        for path in (GATE, PRODUCER):
            with self.subTest(file=path.name):
                text = read(path)
                lines = re.findall(r"`(python tools/studio_events\.py emit --type gate\.[^`]+)`", text)
                self.assertTrue(lines)
                for line in lines:
                    self.assertRegex(line, r"""--set gate=<gate>|--data '\{"gate":"<gate>\"""")
                    self.assertRegex(line, r"--type gate\.requested|--set decision=|\"decision\":")
                if any("--data" in line for line in lines):
                    self.assertIn("written for the Bash tool", text)
                    self.assertIn("""`--data '{\\"gate\\":\\"<gate>\\"}'`""", text)

    def test_the_brief_template_has_the_heading_the_producer_fills(self):
        headings = [line for line in read(BRIEF).split("\n") if line.startswith("## ")]
        at = headings.index(BRIEF_HEADING)
        self.assertEqual(headings[at - 1], "## Checks status")
        self.assertEqual(headings[at + 1], "## Known issues")
        self.assertIn(BRIEF_COMMAND, read(BRIEF))

    @waits_for(PRODUCER)
    def test_the_producer_reads_the_map_from_the_tool_and_never_marks(self):
        text = read(PRODUCER)
        self.assertIn("python tools/game_map.py show --project-dir <game>", text)
        self.assertIn(BRIEF_COMMAND, text)
        self.assertIn(BRIEF_HEADING[3:], text)
        self.assertIn("never mark a part", text)

    @waits_for(NEW_GAME)
    def test_new_game_points_at_the_map(self):
        text = read(NEW_GAME)
        self.assertIn("`game-map.json`", text)
        self.assertIn("`/map`", text)

    @waits_for(REFINE)
    def test_refine_request_carries_the_part(self):
        text = read(REFINE)
        self.assertIn("## The part of the game map", text)
        self.assertIn('--ask "<their exact words>" --part <part id>', text)
        self.assertIn("never its id", text)
        self.assertLess(text.index("## The part of the game map"), text.index("## Resuming"))
        self.assertIn("add `--part <part id>` to the same command", text)
        self.assertIn("| `part` | written by `new --part`", text)
        self.assertIn("is not on the game map (catalog/game-map.json)", text)
        self.assertIn("The person never types a part's id.", text)
        flat = " ".join(text.split())
        self.assertIn('If it is still "decide later", as every part of a new game is, open the draft and say once',
                      flat)
        self.assertNotIn("how the map knows that work on a part is in progress", flat)

    @waits_for(TOOLS / "request.py")
    def test_the_tools_take_the_part_option_the_files_quote(self):
        self.assertTrue(accepts("request", "new", "--part"))
        self.assertTrue(accepts("ticket", "new", "--part"))

    @waits_for(TECH_LEAD, QA)
    def test_tech_lead_and_qa_keep_the_label_and_never_mark(self):
        lead, qa = read(TECH_LEAD), read(QA)
        self.assertIn("Do not pass `--part` with `--request-ref`", lead)
        for text in (lead, qa):
            self.assertIn("--part <part id>", text)
            self.assertIn("`game-map.json`", text)
            self.assertIn("C28", text)
            self.assertIn("Never mark a part", text)
            self.assertIn("makes check C28 fail until the human reopens the part", text)

    def test_the_builders_refusal_is_explained_for_a_whole_session_too(self):
        """With STUDIO_ROLE set in the terminal the person's own conversation meets the line that was written for an agent."""
        row = next(line for line in read(SKILL).splitlines() if line.startswith("| `BLOCKED [C3]"))
        self.assertIn("the builder ran this command, or this whole session is held to the builder's rules because "
                      "`STUDIO_ROLE` is set, to `builder` or to a word that is no role", row)
        self.assertIn("a session started without `STUDIO_ROLE` can", row)

    @waits_for(ROOT / "hooks" / "shell_guard.py")
    def test_the_guards_own_refusal_is_quoted_as_the_guard_says_it(self):
        said = "only the person says which parts a game needs and which of them are done"
        self.assertIn("`BLOCKED [C28] ... %s. ...`" % said, read(SKILL))
        self.assertIn('"C28 map contract (P6): %s"' % said, read(ROOT / "hooks" / "shell_guard.py"))

    def test_every_map_command_in_these_files_is_one_the_tool_has(self):
        files = [p for p in (GATE, NEW_GAME, BRIEF, REFINE) if p.is_file()] + sorted(AGENTS.glob("*.md"))
        for path in files:
            for sub in sorted(subcommands(read(path))):
                with self.subTest(file=path.name, sub=sub):
                    self.assertTrue(accepts("game_map", sub), "game_map.py has no '%s'" % sub)


LAYOUT = ROOT / "docs" / "layout.md"


class DocsTests(unittest.TestCase):
    @waits_for(REGISTRY)
    def test_every_check_has_an_on_row_in_the_registry(self):
        text = read(REGISTRY)
        for cid in checks.NAMES:
            with self.subTest(control=cid):
                self.assertRegex(text, r"(?m)^\| %s \|.*\| ON \|" % cid)

    @waits_for(REGISTRY)
    def test_a_run_without_a_list_does_every_check(self):
        """A map with open work on a done part passed every run of the studio's own, while CONTROLS.md calls C28 ON."""
        self.assertEqual(checks.DEFAULT, tuple(checks.NAMES))

    def test_c28_is_one_of_the_checks(self):
        self.assertEqual(checks.NAMES.get("C28"), "map contract")

    @waits_for(REGISTRY)
    def test_readme_shows_the_map_to_a_newcomer(self):
        text = read(ROOT / "README.md")
        for words in ("/map", "python tools/game_map.py show --project-dir", "`catalog/game-map.json`",
                      "`<game>/game-map.json`", "(%s)" % ", ".join(checks.NAMES)):
            with self.subTest(words=words):
                self.assertIn(words, text)

    @waits_for(REGISTRY)
    def test_the_layout_lists_the_files_the_events_and_the_check(self):
        text = read(LAYOUT)
        for words in ("game_map.py", "map_schema.py", "catalog/game-map.json", "<game>/game-map.json",
                      "map.md", "walk-the-map/", "`map.created`", "`map.marked`", "`map.done`",
                      "`map.reopened`", "--controls %s" % ",".join(checks.NAMES), "C28 map contract"):
            with self.subTest(words=words):
                self.assertIn(words, text)

    @waits_for(REGISTRY)
    def test_the_games_own_readme_lists_the_check_and_the_command(self):
        text = read(ROOT / "templates" / "godot-game" / "README.md")
        self.assertIn("C28 map contract", text)
        self.assertIn("/map", text)
        self.assertIn("rename it to the part's new id (the short word in brackets", text)
        self.assertNotIn("the part's new name", text)

    @waits_for(REGISTRY)
    def test_the_layout_says_both_writers_of_map_created(self):
        text = " ".join(read(LAYOUT).split())
        self.assertIn("`map.created` (written by new_game.py after `project.created`, or by the first mark in a "
                      "game that has no `game-map.json`)", text)


if __name__ == "__main__":
    unittest.main()
