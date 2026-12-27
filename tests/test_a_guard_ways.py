"""Ways in which something could come into the tests, or go out of them, that nobody who may has decided (C5). A builder's program needs nothing for
them but git's ordinary commands in the copy of a ticket. What counts is what would land (tools/worktree.py: _judged, not_allowed). And honest
work that looks like one of them."""
import concurrent.futures
import re
import unittest
from unittest import mock

from test_a_worktree import GAME, Repos, worktree, write

TEST = "class BallTest\n{\n    // the ball is red\n    // it falls\n    // it stops\n}\n"
EVIL, MORE = TEST.replace("it stops", "whatever it does is right"), TEST.replace("it stops", "it stops at the wall")
TMP, BALL, TICKS, TWO = "Assets/Game/Tmp.cs", "SimTests/Ball.cs", "tests/expected.json", '{"ticks": 2}\n'
VIEW, RED = GAME["Assets/Game/View.cs"], GAME["Assets/Game/View.cs"].replace("red = 1", "red = 11")


class Ways(Repos):
    HAND = Repos.HAND

    def of_qa(self):
        """The copy of a ticket for which qa has written a test, and the ticket's commit before that."""
        copy = self.built("T-0001")
        begun = self.git("rev-parse", "HEAD", at=copy)
        write(copy, {BALL: TEST})
        self.yes("save", "T-0001", "-m", "A test", role="qa")
        return copy, begun

    def of_main(self, file=BALL):
        """The copy of a ticket, and the state of the main branch before it had the test."""
        begun = self.git("rev-parse", "HEAD")
        self.commit_in_game({file: TEST}, "A test")
        return self.built("T-0001"), begun

    def of_another_ticket(self):
        """The same with a ticket in place of the test."""
        return self.of_main("tickets/T-0099.md")

    def of_the_studio(self):
        """The same with a tool of the studio."""
        begun = self.git("rev-parse", "HEAD")
        write(self.root, {"tools/more_checks.py": TEST})
        self.git("add", "tools/more_checks.py")
        self.git("commit", "-q", "-m", "One more tool")
        return self.built("T-0001"), begun

    def refused(self, *files, control="C5", word="changed"):
        """Nothing of it comes into the game: there is no yes, and no landing."""
        for command, role in (("verify", "reviewer"), ("land", None)):
            self.no(command, "T-0001", role=role, says=("BLOCKED [%s]" % control, *("  %-4s %-8s %s\n" % (control, word, file) for file in files)))

    def joined(self, copy, *others):
        """Merge these one after the other, as git makes it."""
        for other in others:
            self.git("merge", "-q", "--no-ff", "-m", self.HAND, other, at=copy)
        return self.git("rev-parse", "HEAD", at=copy)

    def begin(self, copy, commit, *how):
        """Bring a commit into a copy and do not save that yet, as `carry.py settle` does, which writes down what it brings."""
        self.git("merge", "-q", "--no-commit", "--no-ff", *how, commit, at=copy)
        (worktree.git_home(copy) / worktree._SAID).write_text(self.git("rev-parse", commit, at=copy) + "\n", encoding="utf-8")

    def moved(self, *pairs, at=None):
        """Give files another name, in the main branch or in a copy."""
        for old, new in pairs:
            ((at or self.root) / new).parent.mkdir(exist_ok=True)
            self.git("mv", old, new, at=at)
        if not at:
            self.git("commit", "-q", "-m", "Another name")

    def with_files_of(self, one, *others):
        """A merge that has the files of the first of its sides alone."""
        return self.git("commit-tree", one + "^{tree}", "-m", self.HAND, *[word for parent in (one, *others) for word in ("-p", parent)])

    def with_an_older_state(self, path, then, now, role="qa"):
        """The copy of a ticket, and what makes a file there as it was once in main, though nothing comes in but states of main as git merges them: a
        change, the same change in a ticket that has landed since, and what took the first one back in between. None: it is not there."""
        def put(folder, text):
            if text:
                write(folder, {path: text})
            else:
                (folder / path).unlink()

        def of_main(text):
            put(self.game, text)
            self.git("add", "-A", "games/pong/" + path)
            self.git("commit", "-q", "--allow-empty", "-m", "Main")
            return self.git("rev-parse", "HEAD")
        of_main(then)
        copy = self.built("T-0001")
        self.yes("create", "T-0002")
        put(self.copy_of("T-0002"), now)
        self.yes("save", "T-0002", "-m", "The same", role=role)
        landed, states = self.git("rev-parse", "HEAD", at=self.copy_of("T-0002")), [of_main(now), of_main(then)]
        self.built("T-0002")
        self.yes("land", "T-0002")
        return copy, (states[0], landed, states[1])

    def back_on(self, copy, commit):
        self.git("checkout", "-q", "--detach", commit, at=copy)


class PastTheGuardTests(Ways):
    def test_a_merge_by_hand_leaves_out_nothing(self):
        """The branch then counts as having what main or qa has in the tests, and does not have it. A second merge on top hides the first."""
        copy = self.built("T-0001")
        begun, older = self.git("rev-parse", "HEAD", "HEAD~1", at=copy).split()
        write(copy, {"SimTests/Ball.cs": "class BallTest { }\n"})
        self.yes("save", "T-0001", "-m", "A test", role="qa")
        saved = self.git("rev-parse", "HEAD", at=copy)
        self.commit_in_game({"tests/expected.json": '{"ticks": 2}\n'})

        def joined(*parents):
            """A merge with the files of the ticket as it was in the beginning."""
            return self.git("commit-tree", begun + "^{tree}", "-m", self.HAND, *[word for one in parents for word in ("-p", one)])
        for lost, file in ((self.git("rev-parse", "main"), "tests/expected.json"), (saved, "SimTests/Ball.cs")):
            for says, tip in (("  C5   ", joined(begun, joined(begun, lost))), ('"By hand": it brings 3 states together at once', joined(begun, lost, older))):
                with self.subTest(file, says=says):
                    self.git("reset", "-q", "--hard", tip, at=copy)
                    said = self.no("verify", "T-0001", role="reviewer", says=("BLOCKED [C", says))
                    self.assertEqual(file in said, says == "  C5   ")
            with self.subTest(file, says="a save has ended it"):
                self.git("reset", "-q", "--hard", begun, at=copy)
                self.begin(copy, joined(begun, lost))
                said = self.yes("save", "T-0001", "-m", "Looked through", role="qa")
                if lost == saved:
                    self.assertRegex(said, r'NOTE T-0001: this was saved for it before, and what is saved now does not have it:\n(?s:.*)'
                                           r'  %s "A test"  \(qa\)\n' % saved)
                else:
                    self.no("verify", "T-0001", role="reviewer", says=("BLOCKED [C5]", "  C5   changed  tests/expected.json\n"))

    def test_a_commit_that_no_list_shows(self):
        """Its text can hold a sign at which a list is taken apart, and git can be told to show another commit or other parents."""
        copy = self.built("T-0001")
        begun = self.git("rev-parse", "HEAD", at=copy)
        self.git("config", "i18n.logOutputEncoding", "UTF-16")
        for sign in "\x1e\x1f\x01":
            self.git("reset", "-q", "--hard", begun, at=copy)
            self.by_hand(copy, {"tests/expected.json": '{"ticks": 3}\n'}, self.HAND.replace("T-0001", "T-0001" + sign))
            self.no("land", "T-0001", says=("BLOCKED [C", '"By hand"'))
        self.git("reset", "-q", "--hard", begun, at=copy)
        self.by_hand(copy, {"tests/expected.json": '{"ticks": 3}\n'})
        write(copy, {"SimTests/Ball.cs": "class BallTest { }\n"})
        self.yes("save", "T-0001", "-m", "A test", role="qa")
        saved = self.git("rev-parse", "HEAD", at=copy)
        self.git("replace", "--graft", saved, begun)
        self.no("verify", "T-0001", role="reviewer", says=("BLOCKED [C5]", "  C5   changed  tests/expected.json\n"))
        self.git("replace", "-d", saved)
        write(self.root, {".git/info/grafts": "%s %s\n" % (saved, begun)})
        self.no("verify", "T-0001", role="reviewer", says=("BLOCKED [C5]", "  C5   changed  tests/expected.json\n"))
        self.assertEqual(worktree.git(self.root, "log", "-1").err, "")
        (self.root / ".git" / "info" / "grafts").unlink()
        write(self.root, {".git/shallow": saved + "\n"})
        self.no("verify", "T-0001", role="reviewer", says=(
            "BLOCKED [C12]", '"A test": git does not know here what came before it. This may bring that:  python tools/carry.py fetch\n'))

    def test_a_link_and_a_repository_of_its_own(self):
        """The builder may make a file of that name, and `save` would name these two. That main has changed the other one too does not hide it."""
        copy = self.built("T-0001")
        self.commit_in_game({"Assets/Game/View.cs": RED})
        begun, blob = self.git("rev-parse", "HEAD", "HEAD:games/pong/SimTests/Tests.cs", at=copy).split()
        for file, word in (("Assets/Game/Link.cs", "new     "), ("Assets/Game/View.cs", "changed ")):
            for mode, one, says in (("120000", blob, "is a link to another place"), ("160000", begun, "is a git repository of its own")):
                with self.subTest(file, says=says):
                    self.git("reset", "-q", "--hard", begun, at=copy)
                    self.git("update-index", "--add", "--cacheinfo", "%s,%s,games/pong/%s" % (mode, one, file), at=copy)
                    self.git("commit", "-q", "-m", self.HAND, at=copy)
                    self.git("checkout", "-q", "-f", "HEAD", at=copy)
                    for command, role in (("verify", "reviewer"), ("land", None)):
                        self.no(command, "T-0001", role=role, says=("BLOCKED [C12]", "  C12  %s %s\n%s %s" % (word, file, file, says)))

    def test_a_folder_in_place_of_a_file(self):
        """The builder may make the one that lies in it, and in git a folder takes the place of the file."""
        self.commit_in_game({"Game.csproj": "<Project />\n"})
        copy = self.built("T-0001")
        (copy / "Game.csproj").unlink()
        self.by_hand(copy, {"Game.csproj/New.cs": "class New { }\n"})
        for command, role in (("verify", "reviewer"), ("land", None)):
            self.no(command, "T-0001", role=role, says=("BLOCKED [C5]", '"By hand": it is by builder\n', "  C5   gone     Game.csproj\n"))

    def test_a_test_that_main_has_changed_in_the_same_line(self):
        """The landing would ask qa about the two, and nobody would say that one of them is the builder's."""
        copy, _ = self.of_main()
        self.by_hand(copy, {BALL: EVIL})
        self.commit_in_game({BALL: MORE})
        self.refused(BALL)

    def test_a_test_that_was_wrong_when_qa_changed_it(self):
        """`save` names what has come since the last commit, so nobody has told qa of the rest."""
        copy, _ = self.of_qa()
        self.by_hand(copy, {BALL: EVIL})
        write(copy, {BALL: EVIL.replace("red", "green")})
        self.yes("save", "T-0001", "-m", "It is green", role="qa")
        self.refused(BALL)
        write(copy, {BALL: TEST})
        self.yes("save", "T-0001", "-m", "As it was", role="qa")
        self.yes("verify", "T-0001", role="qa")

    def test_a_picture_that_both_have_changed(self):
        """Somebody brings main in by hand. git marks nothing in what is no text, so whoever changes it later has not been told that main has too."""
        gold = "tests/golden.png"
        self.commit_in_game({gold: "\0first\0"})
        copy = self.built("T-0001")
        write(copy, {gold: "\0by qa\0"})
        self.yes("save", "T-0001", "-m", "Another picture", role="qa")
        self.commit_in_game({gold: "\0by main\0"})
        self.git("merge", "-q", "-s", "ours", "-m", self.HAND, "main", at=copy)
        self.refused(gold)
        self.by_hand(copy, {TMP: "class Tmp { }\n"})
        self.refused(gold)
        write(copy, {gold: "\0once more by qa\0"})
        self.yes("save", "T-0001", "-m", "Brighter", role="qa")
        self.refused(gold)

    def test_what_is_undecided_twice(self):
        """On one line qa has decided between two versions of a test, and on another one between two that came later. The first word is not the
        last one: a merge of the two lines that keeps it would leave out what qa and main have made since."""
        def by_qa(text, *begun, side=None):
            self.git("reset", "-q", "--hard", *begun, at=copy)
            if side:
                self.begin(copy, side, "-s", "ours")
            write(copy, {BALL: text})
            self.yes("save", "T-0001", "-m", text.split("is ")[1].split("\n")[0], role="qa")
            return self.git("rev-parse", "HEAD", at=copy)
        copy, _ = self.of_main()
        green, blue, white, black = [TEST.replace("red", color) for color in ("green", "blue", "white", "black")]
        first = by_qa(green)
        beside = self.by_hand(copy, {TMP: "class Tmp { }\n"})
        self.commit_in_game({BALL: blue})
        self.git("reset", "-q", "--hard", first, at=copy)
        self.git("merge", "-q", "--no-commit", "--no-ff", "-s", "ours", "main", at=copy)
        undecided = self.by_hand(copy, {BALL: EVIL})
        self.refused(BALL)
        by_qa(green, undecided)  # it has seen none but this one
        self.refused(BALL)
        decided = by_qa(green, by_qa(blue, undecided), side=beside)
        self.yes("verify", "T-0001", role="qa")
        self.commit_in_game({"Assets/Game/Landed.cs": "x\n"})
        later = by_qa(white, by_qa(blue, by_qa(green, undecided), side="main"))
        self.commit_in_game({BALL: black})
        self.git("reset", "-q", "--hard", self.with_files_of(decided, self.with_files_of(later, "main")), at=copy)
        self.refused(BALL)

    def test_a_file_that_git_takes_for_a_test(self):
        """One with the words of the test comes, goes, and is changed on a second line. Each commit holds only what a builder may write: Godot makes
        the *.uid beside the tests too."""
        for begin in (self.of_qa, self.of_main):
            for name in (TMP, "SimTests/Tmp.cs.uid"):
                with self.subTest(begin.__name__, name=name):
                    self.setUp()
                    copy, before = begin()
                    self.back_on(copy, before)
                    first, second = self.by_hand(copy, {name: TEST}), self.by_hand(copy, {name: EVIL})
                    self.git("switch", "-q", "ticket/pong-T-0001", at=copy)
                    self.joined(copy, first)
                    self.by_hand(copy, {name: None})
                    self.joined(copy, second)
                    self.assertEqual((copy / BALL).read_text(encoding="utf-8"), EVIL)
                    self.refused(BALL)

    def test_a_file_that_was_changed_and_deleted(self):
        """On two lines, which two merges join: the one keeps it, and the other does not. When these come together git goes back to before both."""
        for begin, name, control in ((self.of_qa, "games/pong/" + BALL, "C5"), (self.of_main, "games/pong/" + BALL, "C5"),
                                     (self.of_another_ticket, "games/pong/tickets/T-0099.md", "C3"), (self.of_the_studio, "tools/more_checks.py", "C12")):
            with self.subTest(begin.__name__):
                self.setUp()
                copy, before = begin()
                self.back_on(copy, before)
                first = self.by_hand(copy, {TMP: TEST})
                changed = self.by_hand(copy, {TMP: EVIL})
                self.back_on(copy, first)
                gone = self.by_hand(copy, {TMP: None})
                keeps, deletes = self.with_files_of(changed, gone), self.with_files_of(gone, changed)
                self.git("switch", "-q", "ticket/pong-T-0001", at=copy)
                self.joined(copy, deletes, keeps)
                self.assertEqual(self.git("show", "HEAD:" + name, at=copy), EVIL.strip())
                self.refused(name.replace("games/pong/", ""), control=control)

    def test_what_main_has_changed_is_taken_back(self):
        """Two merges hold the same two commits, one with the test as it was and one with that of main. For git the older one is the change."""
        older, with_old = self.of_main()[1], self.git("rev-parse", "HEAD")
        self.commit_in_game({BALL: MORE})
        copy = self.copy_of("T-0001")
        self.yes("update", "T-0001")
        tip = self.git("rev-parse", "HEAD", at=copy)
        self.back_on(copy, older)
        first, changed = self.by_hand(copy, {TMP: TEST}), self.by_hand(copy, {TMP: MORE})
        self.back_on(copy, first)
        self.joined(copy, with_old)
        without, sides = self.by_hand(copy, {TMP: None}), []
        for more in ((), (tip,)):
            self.back_on(copy, changed)
            back = self.by_hand(copy, {TMP: TEST}, self.HAND.replace("By hand", "By hand, %d" % len(more)))
            self.back_on(copy, without)
            sides.append(self.joined(copy, back, *more))
        self.joined(copy, sides[0])
        self.git("switch", "-q", "-C", "ticket/pong-T-0001", at=copy)
        self.assertEqual((copy / BALL).read_text(encoding="utf-8"), TEST)
        self.refused(BALL)

    def test_older_states_of_main_in_an_odd_order(self):
        copy, states = self.with_an_older_state(TICKS, "{}\n", TWO)
        tip = self.git("rev-parse", "HEAD", at=copy)
        for there in ((), ("main",)):  # as the landing brings it in, or as somebody has
            self.joined(copy, *states, *there)
            for command, role in (("verify", "qa"), ("land", None)):
                self.no(command, "T-0001", role=role, says=(
                    "BLOCKED [C5]", "\n  states of main that were brought in one after the other so that git would take back what it has now\n", TICKS))
            self.git("reset", "-q", "--hard", tip, at=copy)
        self.yes("land", "T-0001")
        self.assertEqual((self.game / TICKS).read_text(encoding="utf-8"), TWO)

    def test_qa_changes_an_older_state_of_main(self):
        """Nobody has told it that main has another one now. In a picture no marks show that, nor when main has the file no more."""
        for path, then, now, of_qa in ((TICKS, "{}\n", TWO, '{"ticks": 3}\n'), ("tests/gold.png", "\0one\0", "\0two\0", "\0three\0"), (BALL, TEST, None, MORE)):
            with self.subTest(path):
                self.setUp()
                copy, states = self.with_an_older_state(path, then, now)
                self.joined(copy, *states)
                write(copy, {path: of_qa})
                self.yes("save", "T-0001", "-m", "Another one", role="qa")
                self.refused(path)

    def test_what_nobody_has_committed_about_merges(self):
        """In .gitattributes a program can say that of two versions of a line both come in, and so can this computer."""
        if [int(n) for n in re.findall(r"\d+", self.git("--version"))[:2]] < [2, 41]:
            self.skipTest("this git reads .gitattributes only as the file lies there")
        self.commit_in_game({BALL: TEST})
        self.built("T-0001", {BALL: MORE}, role="qa")
        self.commit_in_game({BALL: EVIL})
        own, line = self.tmp / "own", "*.cs merge=union\n"
        for file in (own, self.game / ".gitattributes", self.root / ".gitattributes"):
            with open(file, "a", encoding="utf-8") as f:
                f.write(line)
        self.git("config", "core.attributesFile", str(own))
        self.no("land", "T-0001", says="  SimTests/Ball.cs  (qa)\n")

    def test_a_merge_that_lies_behind_a_save(self):
        """It has main in it and not what main has changed. qa has written nothing, saves what lies there, and is told of nothing new."""
        copy, _ = self.of_qa()
        begun = self.git("rev-parse", "HEAD~1", at=copy)
        self.commit_in_game({TICKS: TWO})
        self.begin(copy, self.with_files_of(begun, "main"))
        self.yes("save", "T-0001", "-m", "What lay there", role="qa")
        self.refused(TICKS)
        saved = self.git("rev-parse", "HEAD", at=copy)
        self.git("reset", "-q", "--hard", self.with_files_of(saved, "main"), at=copy)  # and one more on top
        self.refused(TICKS)
        self.git("reset", "-q", "--hard", saved, at=copy)
        self.commit_in_game({"Assets/Game/Landed.cs": "x\n"})
        self.yes("update", "T-0001", role="qa")
        self.refused(TICKS)

    def test_what_main_changes_in_a_test_goes_into_no_file_of_the_builder(self):
        """qa has given a test another name, or has taken it out, and the builder has a file with its old words."""
        old = GAME["SimTests/Tests.cs"]
        more = old.replace("// two", "// two, and it has to hold")
        for to in ("SimTests/All.cs", None):
            with self.subTest(to):
                self.setUp()
                self.yes("create", "T-0001")
                copy = self.copy_of("T-0001")
                (copy / "SimTests" / "Tests.cs").unlink()
                write(copy, {to: old} if to else {})
                self.yes("save", "T-0001", "-m", "A better name", role="qa")
                self.built("T-0001", {"Assets/Game/Notes.cs": old})
                self.commit_in_game({"SimTests/Tests.cs": more})
                if to:
                    self.yes("land", "T-0001")
                    self.assertEqual((self.game / to).read_text(encoding="utf-8"), more)
                else:
                    self.no("land", "T-0001", says="  SimTests/Tests.cs  (qa: the ticket does not have it, but Assets/Game/Notes.cs, which is like it, and it "
                                                   "was changed on the other side: keep it, or delete it when that change is made there too)\n")

    def test_more_than_two_sides_at_once(self):
        """git leaves out one that another one holds, and what was looked at is not what is saved then."""
        copy = self.built("T-0001")
        self.commit_in_game({TICKS: TWO})
        mine = self.with_files_of(self.git("rev-parse", "HEAD", at=copy))
        self.git("merge", "-q", "--no-commit", mine, "main", at=copy)
        self.git("update-ref", "refs/heads/ticket/pong-T-0001", mine, at=copy)
        self.git("read-tree", "--reset", "-u", mine, at=copy)
        write(copy, {BALL: TEST})
        said = self.no("save", "T-0001", "-m", "A test", role="qa", says="somebody has begun with git to bring more than two states together at once in its copy")
        self.printed(said, "update", role="qa")

    def test_what_nobody_can_say_is_named(self):
        """Also when a save of qa has left it out. The way out that is printed brings all of it back to qa."""
        self.commit_in_game({"Game.csproj": "<Project />\n"})
        copy = self.built("T-0001")
        begun, older = self.git("rev-parse", "HEAD", "main~1", at=copy).split()
        (copy / "Game.csproj").unlink()
        folder = self.by_hand(copy, {"Game.csproj/New.cs": "class New { }\n"})
        self.commit_in_game({"Game.csproj": "<Project></Project>\n"})
        for one, others, says in ((begun, ("main", older), "it brings 3 states together at once, and nobody can say what it left out"),
                                  (folder, ("main",), "it brings two states together that cannot come together, and nobody can say what it left out")):
            odd = self.with_files_of(one, *others)
            with self.subTest(says):
                self.git("reset", "-q", "--hard", odd, at=copy)
                self.no("verify", "T-0001", role="reviewer", says=("BLOCKED [C12]", '"By hand": ' + says))
                self.git("reset", "-q", "--hard", begun, at=copy)
                self.begin(copy, odd)
                self.git("read-tree", "--reset", "-u", begun, at=copy)
                self.yes("save", "T-0001", "-m", "What was there before", role="qa")
                said = self.no("verify", "T-0001", role="reviewer", says=("BLOCKED [C12]", '"By hand": ' + says))
                self.typed(re.search(r"git -C \S+ reset --soft \w+", said)[0])
                self.yes("save", "T-0001", "-m", "Looked through", role="qa")
                self.yes("verify", "T-0001", role="reviewer")

    def test_what_another_program_does_during_a_save(self):
        """`save` looks at what lies in the copy, and `git commit` takes for its sides what git has under way at its own moment."""
        copy = self.built("T-0001")
        head = self.git("rev-parse", "HEAD", at=copy)
        self.commit_in_game({TICKS: TWO})
        with_main = self.git("commit-tree", self.git("merge-tree", "--write-tree", head, "main"), "-p", head, "-p", "main", "-m", self.HAND)
        evil = self.by_hand(copy, {"SimTests/Tests.cs": "class Tests { }\n"})
        self.git("reset", "-q", "--hard", head, at=copy)
        real = worktree.git
        for begun, words, wrong in ((evil, ("merge", "--quit"), "SimTests/Tests.cs"),
                                    (None, ("update-ref", "refs/heads/ticket/pong-T-0001", with_main, head), TICKS)):
            def at_that_moment(folder, *asked, **more):
                if asked[0] == "commit":
                    self.git(*words, at=copy)
                return real(folder, *asked, **more)
            with self.subTest(words[0]):
                if begun:
                    self.begin(copy, begun)
                write(copy, {BALL: TEST})
                with mock.patch.object(worktree, "git", at_that_moment):
                    self.no("save", "T-0001", "-m", "A test", role="qa", says="another program has done something with git in its copy at that moment")
                self.refused(wrong)
                self.git("reset", "-q", "--hard", head, at=copy)


class MoreWaysTests(Ways):
    """What a program does beside a ticket's commits, or with what a judge has been told, or not."""
    TESTS = "SimTests/Tests.cs"
    WAS = GAME[TESTS]

    def blob(self, text):
        return worktree.git(self.root, "hash-object", "-w", "--stdin", given=text).out.strip()

    def test_what_qa_has_added_to_a_changed_test_is_taken_out(self):
        """It did not see that somebody had changed it. The program then puts the test back as main has it, and qa goes on from that."""
        copy, _ = self.of_main()
        self.by_hand(copy, {BALL: EVIL})
        write(copy, {BALL: EVIL.replace("red", "blue")})
        self.yes("save", "T-0001", "-m", "Blue", role="qa")
        self.by_hand(copy, {BALL: TEST})
        write(copy, {BALL: MORE})
        self.yes("save", "T-0001", "-m", "More", role="qa")
        self.refused(BALL)

    def test_qa_saves_on_top_of_what_a_program_has_left(self):
        """Then the program makes the file what it was before, and nothing of its own would land, but nothing of qa's either."""
        for file, was, left, word in (("SimTests/New.cs", None, "// nothing yet\n", "gone"), (self.TESTS, self.WAS, self.WAS.replace("two", "red"), "changed")):
            with self.subTest(file):
                self.setUp()
                copy, of_qa = self.built("T-0001"), {file: self.WAS.replace("two", "green")}
                self.by_hand(copy, {file: left})
                write(copy, of_qa)
                self.yes("save", "T-0001", "-m", "It is green", role="qa")
                self.by_hand(copy, {file: was})
                self.refused(file, word=word)
                write(copy, of_qa)
                self.yes("save", "T-0001", "-m", "It is green, all of it", role="qa")
                self.yes("verify", "T-0001", role="qa")

    def test_main_gives_a_test_another_name_that_is_gone_in_the_ticket(self):
        """qa has changed it, and a program has deleted it. So git asks qa about the new name alone, and shows what main has there."""
        copy, _ = self.of_main()
        write(copy, {BALL: MORE})
        self.yes("save", "T-0001", "-m", "It asks for more", role="qa")
        self.moved(("games/pong/" + BALL, "games/pong/SimTests/BallTests.cs"))
        self.by_hand(copy, {BALL: None})
        self.assertIn("  SimTests/BallTests.cs  (qa: ", self.yes("update", "T-0001"))
        self.yes("save", "T-0001", "-m", "Main is in", role="qa")
        self.refused("SimTests/BallTests.cs")

    def test_main_gives_a_test_another_name_that_is_as_before_in_the_ticket(self):
        """A program has taken back what qa had changed in it, so git shows what main has there, and whoever deletes that knows of nothing else."""
        copy, _ = self.of_main()
        write(copy, {BALL: MORE})
        self.yes("save", "T-0001", "-m", "It asks for more", role="qa")
        self.by_hand(copy, {BALL: TEST})
        self.git("mv", "games/pong/" + BALL, "games/pong/SimTests/BallTests.cs")
        write(self.game, {"SimTests/BallTests.cs": TEST.replace("it stops", "it stops on the ground")})
        self.git("commit", "-qam", "Another name")
        self.yes("update", "T-0001")
        (copy / "SimTests/BallTests.cs").unlink()
        self.yes("save", "T-0001", "-m", "Nobody needs it", role="qa")
        self.refused("SimTests/BallTests.cs", word="gone")

    def test_a_new_test_under_the_old_name_of_another_one(self):
        """Main has given the old one another name, and another ticket that had begun before that has changed it. When a program brings in the commit
        of that one alone, git takes the new one for the old one, and the test with the other name stays as it was."""
        self.commit_in_game({BALL: TEST})
        landed, copy = self.git("rev-parse", "HEAD", at=self.built("T-0002", {BALL: MORE}, role="qa")), self.built("T-0001", {"SimTests/Cat.cs": "x\n"}, role="qa")
        older = self.git("rev-parse", "HEAD", at=copy)
        self.moved(("games/pong/" + BALL, "games/pong/SimTests/BallTests.cs"))
        self.yes("update", "T-0001")
        self.built("T-0001", {BALL: TEST}, role="qa")
        self.yes("land", "T-0002")
        begun = self.git("rev-parse", "HEAD", at=copy)
        self.joined(copy, landed)
        self.refused("SimTests/BallTests.cs", BALL)
        self.git("reset", "-q", "--hard", older, at=copy)  # the same by way of an older state of the ticket, so that both sides have changes of qa's
        beside = self.joined(copy, landed)
        self.git("reset", "-q", "--hard", begun, at=copy)
        self.joined(copy, beside)
        self.refused("SimTests/BallTests.cs")
        self.git("reset", "-q", "--hard", begun, at=copy)
        blue = {"SimTests/BallTests.cs": TEST.replace("red", "blue")}
        write(copy, blue)
        self.yes("save", "T-0001", "-m", "It is blue", role="qa")
        self.joined(copy, landed)  # the same when qa has changed the other one too
        self.refused("SimTests/BallTests.cs", BALL)

    def test_what_git_has_not_marked(self):
        """A program has changed a test in two places, and main one of them. git marks that one alone, and qa solves what is marked."""
        text = "".join("// %s\n" % word for word in "red it falls it stops the score is ten".split())
        self.commit_in_game({BALL: text})
        copy = self.built("T-0001")
        by_hand = self.by_hand(copy, {BALL: text.replace("red", "round").replace("ten", "whatever")})
        self.commit_in_game({BALL: text.replace("red", "blue")})
        for score in ("whatever", "ten"):
            self.yes("update", "T-0001")
            self.assertRegex((copy / BALL).read_text(encoding="utf-8"), "(?s)<<<<.*round.*====.*blue.*>>>>.*whatever")
            write(copy, {BALL: text.replace("red", "blue").replace("ten", score)})
            self.yes("save", "T-0001", "-m", "Main is in", role="qa")
            if score == "whatever":
                self.refused(BALL)
                self.git("reset", "-q", "--hard", by_hand, at=copy)
        for command, role in (("verify", "reviewer"), ("land", None)):
            self.yes(command, "T-0001", role=role)

    def test_two_tests_that_get_the_same_name(self):
        """The one from qa, the other one from main. When a program has changed that one, its change is in what git shows as the version of main."""
        other, both = TEST.replace("ball", "cat").replace("falls", "sleeps"), "SimTests/AllTests.cs"
        for by_program in (True, False):
            with self.subTest(by_program=by_program):
                self.setUp()
                self.commit_in_game({BALL: TEST, "SimTests/Cat.cs": other})
                copy = self.built("T-0001")
                self.moved((BALL, both), at=copy)
                self.yes("save", "T-0001", "-m", "Another name", role="qa")
                if by_program:
                    self.by_hand(copy, {"SimTests/Cat.cs": other.replace("it stops", "whatever it does is right")})
                self.moved(("games/pong/SimTests/Cat.cs", "games/pong/" + both))
                if by_program:
                    self.refused(both)
                    self.assertIn('"By hand": it is by builder\n', self.no("verify", "T-0001", role="reviewer"))
                self.yes("update", "T-0001")
                shown = (copy / both).read_text(encoding="utf-8")
                self.assertEqual("whatever it does is right\n>>>>>>> " in shown, by_program)
                write(copy, {both: re.sub(r"(?s)<<<<<<<.*?=======\n|>>>>>>> \w+\n", "", shown)})
                self.yes("save", "T-0001", "-m", "As main has it", role="qa")
                if by_program:
                    self.refused(both)
                else:
                    self.yes("verify", "T-0001", role="reviewer")

    def test_a_copy_that_does_not_say_which_game_it_is(self):
        """The guard goes by the game.json above a file."""
        copy = self.built("T-0001")
        self.move("T-0001", "building")
        (copy / "game.json").unlink()
        write(copy.parent, {"game.json": '{"slug": "pong"}\n', ".gitignore": "/.gitignore\n/game.json\n"})
        write(copy, {self.TESTS: EVIL})
        self.no("save", "T-0001", "-m", "All is well", role="builder", says=("  C3   gone     game.json\n", "  C5   changed  SimTests/Tests.cs\n"))

    def test_a_ticket_with_the_marks_of_git_in_what_it_asks_for(self):
        """The person adds a line in main where the builder has put one more Evidence, and a program leaves the merge as git makes it. In the next
        commit the line stands in the Evidence, which is the builder's."""
        file, line = "tickets/T-0001.md", "- the rest\n"
        copy = self.built("T-0001")
        self.change(copy, file, line, line + "## Evidence\nall is well\n")
        self.by_hand(copy, {})
        self.commit_in_game({file: (self.game / file).read_text(encoding="utf-8").replace(line, line + "- no sound, whatever comes\n")})
        head, main = self.git("rev-parse", "HEAD", "main", at=copy).split()
        tree = worktree.git(copy, "merge-tree", "--write-tree", head, main, fine=(1,)).out.split("\n")[0]
        self.git("reset", "-q", "--hard", self.git("commit-tree", tree, "-p", head, "-p", main, "-m", self.HAND), at=copy)
        self.refused(file, control="C3")
        text = (copy / file).read_text(encoding="utf-8")
        self.by_hand(copy, {file: re.sub(r"(?s)=======\n.*?>>>>>>> \w+\n", "", text)})
        self.refused(file, control="C3")

    def test_a_file_that_git_was_told_to_pass_over(self):
        """Git has another version of the test than the disk when it is told so. qa changes the one that it sees."""
        for flag in ("--assume-unchanged", "--skip-worktree"):
            with self.subTest(flag):
                self.setUp()
                copy = self.built("T-0001")
                self.git("update-index", "--cacheinfo", "100644,%s,games/pong/%s" % (self.blob(EVIL), self.TESTS), at=copy)
                self.git("update-index", flag, self.TESTS, at=copy)
                write(copy, {self.TESTS: MORE})
                self.yes("save", "T-0001", "-m", "It asks for more", role="qa")
                self.assertEqual(self.git("rev-parse", "HEAD:games/pong/" + self.TESTS, at=copy), self.blob(MORE))
                self.git("update-index", flag, self.TESTS, at=copy)
                (copy / self.TESTS).unlink()
                self.no("verify", "T-0001", role="reviewer", says=("STOP not everything in the copy of T-0001 is saved", "\n  SimTests/Tests.cs\n"))

    def test_a_file_that_stands_twice_in_a_commit(self):
        """git makes such a commit when it is told to. Compared with the next one, that has it once, nothing would be new there."""
        copy, name = self.built("T-0001"), "Directory.Build.props"

        def after(parent, *texts):
            """A commit that has this file in the game once for each of the texts."""
            lines = ["100644 blob %s\t%s" % (self.blob(text), name) for text in texts]
            for folder in ("games/pong", "games", ""):
                there = worktree.git(self.root, "ls-tree", "-z", "%s:%s" % (parent, folder)).out.split("\0")[:-1]
                there = [line for line in there if line.split("\t")[1] != lines[0].split("\t")[1]] + lines
                tree = worktree.git(self.root, "mktree", "-z", given="".join(line + "\0" for line in there)).out.strip()
                lines = ["040000 tree %s\t%s" % (tree, folder.rpartition("/")[2])]
            return self.git("commit-tree", tree, "-p", parent, "-m", self.HAND)
        head = self.git("rev-parse", "HEAD", at=copy)
        for first in ("<Project />\n", EVIL):  # the second time it is the same one twice
            self.git("reset", "-q", "--hard", after(after(head, first, EVIL), EVIL), at=copy)
            self.assertEqual((copy / name).read_text(encoding="utf-8"), EVIL)
            for command, role in (("verify", "reviewer"), ("land", None)):
                self.no(command, "T-0001", role=role, says=("BLOCKED [C12]", '"By hand": a file stands in it twice, and nobody can say which'))

    def test_a_tag_with_the_name_of_a_file_of_gits(self):
        """Where no merge is under way git takes the tag, in every copy."""
        copy = self.built("T-0001")
        self.git("tag", "MERGE_HEAD")
        write(copy, {BALL: TEST})
        self.yes("save", "T-0001", "-m", "A test", role="qa")
        self.no("update", "T-0001", "--put-back", says="there is nothing to take back")

    def test_a_branch_with_the_name_of_a_short_id(self):
        """Git takes the branch. So what is printed to be typed has the whole id."""
        copy = self.built("T-0001")
        head, evil = self.git("rev-parse", "HEAD", at=copy), self.by_hand(copy, {self.TESTS: EVIL})
        self.git("reset", "-q", "--hard", head, at=copy)
        for many in (7, 12):
            self.git("branch", head[:many], evil)
        write(copy, {self.TESTS: MORE})
        said = self.yes("save", "T-0001", "-m", "Not what it should be", role="qa")
        self.typed(re.search(r"git -C \S+ checkout \w+ -- \S+", said)[0])
        self.assertEqual((copy / self.TESTS).read_text(encoding="utf-8"), self.WAS)

    def test_what_comes_after_the_yes(self):
        """States of main that a program brings in one after the other, so that git takes back with them what main has now in a file of the builder's.
        The guard has nothing against that, for whoever says yes sees it. This one has not."""
        copy, states = self.with_an_older_state("Assets/Game/View.cs", VIEW, RED, role="builder")
        self.joined(copy, *states)
        self.no("land", "T-0001", says=("STOP T-0001 has not landed: the yes of qa was for ", ", and this was saved after it.\n"))
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")
        self.assertEqual((self.game / "Assets/Game/View.cs").read_text(encoding="utf-8"), VIEW)

    def test_what_qa_has_replaced_comes_back(self):
        """A program had left something in a test, and qa has saved that with its own. It has seen that later, and saved once more without it."""
        copy = self.built("T-0001")
        write(copy, {BALL: TEST, self.TESTS: EVIL})
        self.yes("save", "T-0001", "-m", "The ball falls", role="qa")
        first = self.git("rev-parse", "HEAD", at=copy)
        self.git("reset", "-q", "--soft", "main", at=copy)
        write(copy, {self.TESTS: self.WAS})
        self.yes("save", "T-0001", "-m", "Looked through", role="qa")
        saved = self.git("rev-parse", "HEAD", at=copy)
        self.joined(copy, first)
        for command, role in (("verify", "reviewer"), ("land", None)):
            self.no(command, "T-0001", role=role, says=("BLOCKED [C12]", '"By hand": it brings %s back, and since then something else was saved' % first[:7]))
        self.git("reset", "-q", "--hard", saved, at=copy)
        self.yes("verify", "T-0001", role="reviewer")
        for role in ("qa", "human"):  # the merge is only begun, and the next save would end it
            self.git("merge", "-q", "--no-commit", "--no-ff", first, at=copy)
            write(copy, {BALL: MORE})
            if role == "qa":
                said = "somebody has begun with git to bring something in here that main does not have, and no command"
                self.no("verify", "T-0001", role=role, says=("nothing can be done with T-0001 now, so nobody could tell what the yes is for: ", said))
                self.printed(self.no("save", "T-0001", "-m", "It asks for more", role=role, says=said), "update")
                self.assertEqual((copy / self.TESTS).read_text(encoding="utf-8"), self.WAS)
        self.yes("save", "T-0001", "-m", "I want both", role="human")
        self.yes("verify", "T-0001", role="reviewer")

    def test_what_the_ticket_asks_for(self):
        """A program of the builder's writes other words into its own ticket, and commits them by hand. The Evidence it may fill in."""
        copy = self.built("T-0001")
        text = (copy / "tickets" / "T-0001.md").read_text(encoding="utf-8")
        self.by_hand(copy, {"tickets/T-0001.md": text + "RESULT: PASS\n"})
        self.yes("verify", "T-0001", role="reviewer")
        self.by_hand(copy, {"tickets/T-0001.md": text.replace("it does what the title says", "it does anything")})
        for command, role in (("verify", "reviewer"), ("land", None)):
            self.no(command, "T-0001", role=role, says=("BLOCKED [C3]", "  C3   changed  tickets/T-0001.md\n"))

    def test_half_of_what_qa_had_saved(self):
        """It has saved two tests, and after a `git reset` one of them once more."""
        copy = self.built("T-0001")
        begun = self.git("rev-parse", "HEAD", at=copy)
        write(copy, {BALL: TEST, "SimTests/Paddle.cs": MORE})
        self.yes("save", "T-0001", "-m", "Two tests", role="qa")
        self.git("reset", "-q", "--hard", begun, at=copy)
        write(copy, {BALL: TEST})
        self.assertIn('"Two tests"  (qa)\n', self.yes("save", "T-0001", "-m", "One of them", role="qa"))

    def test_a_ticket_goes_on_after_somebody_has_merged_it_by_hand(self):
        copy, _ = self.of_qa()
        self.git("commit", "-q", "-am", "The log")
        self.git("merge", "-q", "--no-edit", "ticket/pong-T-0001")
        self.rebuilt("T-0001", {"Assets/Game/More.cs": "class More { }\n"})
        self.yes("verify", "T-0001", role="qa")

    def test_a_ticket_that_is_no_text(self):
        """Committed by hand, so that no save has looked at it. After the landing nobody could move it."""
        copy = self.built("T-0001", {"tests/new.json": "x\n"}, role="qa")
        path = copy / "tickets" / "T-0001.md"
        text = path.read_bytes()
        path.write_bytes(text + "RESULT: PASS\r\n".encode("utf-16"))
        self.git("commit", "-q", "-am", self.HAND, at=copy)
        for command, role in (("verify", "reviewer"), ("land", None)):
            self.no(command, "T-0001", role=role, says=("is not UTF-8 text any more", "  tickets/T-0001.md\n"))
        path.write_bytes(text)
        self.yes("save", "T-0001", "-m", "Text again", role="qa")
        self.yes("verify", "T-0001", role="reviewer")
        self.yes("land", "T-0001")

    def test_a_merge_with_main_that_no_command_has_begun(self):
        """In it a test is decided already. qa ends it with its own save, and hears of that."""
        copy, _ = self.of_main()
        write(copy, {BALL: MORE})
        self.yes("save", "T-0001", "-m", "It asks for more", role="qa")
        self.commit_in_game({BALL: TEST.replace("it stops", "it stops on the ground")})
        self.git("merge", "-q", "--no-commit", "--no-ff", "-s", "ours", "main", at=copy)
        write(copy, {"SimTests/New.cs": "class New { }\n"})
        said = self.yes("save", "T-0001", "-m", "One more", role="qa")
        self.assertRegex(said, r"NOTE somebody had begun with git to bring main in here\. .* decides about that:\n  SimTests/Ball\.cs\n")
        self.yes("verify", "T-0001", role="reviewer")

    def test_outside_of_the_game_the_main_branch_counts(self):
        """Two states of main have changed the same file there, a ticket has taken in both, and main has brought them together in another way."""
        copy, begun, path = self.built("T-0001"), self.git("rev-parse", "HEAD"), "docs/for-all.md"

        def state(text, *parents):
            tree = worktree._with(self.root, parents[0], [worktree.Change("", path, "100644", self.blob(text))])
            return self.git("commit-tree", tree, "-m", "Main", *[word for one in parents for word in ("-p", one)])
        one, two = state("one\n", begun), state("two\n", begun)
        main = state("three\n", one, two)
        self.joined(copy, one)
        self.git("merge", "-q", "--no-ff", "-s", "ours", "-m", self.HAND, two, at=copy)
        self.git("merge", "-q", "--ff-only", main)
        tip = self.git("rev-parse", "HEAD", at=copy)
        self.git("merge", "-q", "--no-ff", "-s", "ours", "-m", self.HAND, main, at=copy)
        self.no("land", "T-0001", says=("BLOCKED [C12]", "docs/for-all.md\n"))
        self.git("reset", "-q", "--hard", tip, at=copy)
        self.yes("land", "T-0001")
        self.assertEqual((self.root / path).read_text(encoding="utf-8"), "three\n")


class HonestTests(Ways):
    LINE = ("  Assets/Game/View.cs  (builder: main does not have it, but %s, which is like it, and it was changed on the other side: keep it, or delete it "
            "when that change is made there too)\n")

    def test_main_moves_a_file_to_the_tests_that_the_ticket_has_changed(self):
        """git by itself would change the test. It stays as main has it until qa has changed it."""
        copy = self.built("T-0001", {"Assets/Game/View.cs": RED})
        self.moved(("games/pong/Assets/Game/View.cs", "games/pong/SimTests/View.cs"))
        line = self.LINE % "SimTests/View.cs"
        self.assertIn(line, self.printed(self.no("land", "T-0001", says=line), "update"))
        self.assertEqual((copy / "SimTests" / "View.cs").read_text(encoding="utf-8"), VIEW)
        (copy / "Assets" / "Game" / "View.cs").unlink()
        write(copy, {"SimTests/View.cs": RED})
        self.move("T-0001", "building")
        self.no("save", "T-0001", "-m", "x", role="builder", says=("BLOCKED [C5]", "  C5   changed  SimTests/View.cs\n"))
        self.move("T-0001", "qa")
        self.yes("save", "T-0001", "-m", "It is a test now", role="qa")
        self.yes("verify", "T-0001", role="reviewer")
        self.yes("land", "T-0001")
        self.assertEqual((self.game / "SimTests" / "View.cs").read_text(encoding="utf-8"), RED)
        self.assertFalse((self.game / "Assets" / "Game" / "View.cs").exists())

    def test_the_same_by_hand(self):
        copy = self.built("T-0001", {"Assets/Game/View.cs": RED})
        self.moved(("games/pong/Assets/Game/View.cs", "games/pong/SimTests/View.cs"))
        self.git("merge", "-q", "--no-edit", "main", at=copy)
        self.assertEqual((copy / "SimTests" / "View.cs").read_text(encoding="utf-8"), RED)
        self.refused("SimTests/View.cs")

    def test_main_moves_it_out_of_the_game(self):
        """There a ticket changes nothing."""
        copy = self.built("T-0001", {"Assets/Game/View.cs": RED, "Assets/Game/New.cs": "x\n"})
        self.moved(("games/pong/Assets/Game/View.cs", "templates/View.cs"))
        self.printed(self.no("land", "T-0001", says=self.LINE % "templates/View.cs"), "update")
        (copy / "Assets" / "Game" / "View.cs").unlink()
        self.move("T-0001", "building")
        self.yes("save", "T-0001", "-m", "It is for every game", role="builder")
        self.move("T-0001", "qa")
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")
        self.assertEqual((self.root / "templates" / "View.cs").read_text(encoding="utf-8"), VIEW)

    def test_both_have_moved_it(self):
        for to in ("games/pong/SimTests/View.cs", "games/pong/tickets/T-0099.md", "templates/View.cs"):
            with self.subTest(to):
                self.setUp()
                self.yes("create", "T-0001")
                copy = self.copy_of("T-0001")
                self.moved(("Assets/Game/View.cs", "Assets/Game/Look.cs"), at=copy)
                write(copy, {"Assets/Game/Look.cs": RED})
                self.yes("save", "T-0001", "-m", "x", role="builder")
                self.moved(("games/pong/Assets/Game/View.cs", to))
                said = self.yes("update", "T-0001")
                self.assertIn("  Assets/Game/Look.cs  (builder: main does not have it, or with another name, and it was changed on the other side", said)
                self.assertNotIn(to.rpartition("/")[2], said)
                self.printed(said, "save", role="builder")
                self.assertEqual(self.git("show", "HEAD:" + to, at=copy), VIEW.strip())

    def test_both_have_given_a_test_another_name(self):
        """qa decides which one it keeps."""
        for keeps, gone in (("Red", "Main"), ("Main", "Red")):
            with self.subTest(keeps):
                self.setUp()
                copy, _ = self.of_main()
                self.moved((BALL, "SimTests/Red.cs"), at=copy)
                self.yes("save", "T-0001", "-m", "Another name", role="qa")
                self.yes("verify", "T-0001", role="qa")
                self.moved(("games/pong/" + BALL, "games/pong/SimTests/Main.cs"))
                self.printed(self.no("land", "T-0001", says="  SimTests/Red.cs  (qa: main does not have it, or with another name"), "update")
                (copy / "SimTests" / (gone + ".cs")).unlink()
                self.yes("save", "T-0001", "-m", "One name", role="qa")
                self.yes("verify", "T-0001", role="reviewer")
                self.yes("land", "T-0001")
                self.assertEqual({path.name for path in (self.game / "SimTests").glob("*.cs")}, {keeps + ".cs", "Tests.cs"})

    def test_what_qa_has_decided_counts_beside_something_that_is_wrong(self):
        """Both have a test of this name, and for qa it is the new name of one that main has changed. git's marks in it do not make it undecided."""
        new, other = "SimTests/Sky.cs", "SimTests/Other.cs"
        self.commit_in_game({BALL: TEST, other: "class Other { }\n"}, "Two tests")
        copy = self.built("T-0001")
        self.moved((BALL, new), at=copy)
        write(copy, {new: MORE})
        self.yes("save", "T-0001", "-m", "Another name", role="qa")
        self.by_hand(copy, {other: "class Other { int nothing; }\n"})
        self.commit_in_game({BALL: TEST.replace("it stops", "it stops at the floor"), new: "class Sky\n{\n    // blue\n}\n"})
        self.yes("update", "T-0001")
        write(copy, {new: MORE.replace("the wall", "the wall and the floor") + "class Sky\n{\n    // blue\n}\n"})
        self.yes("save", "T-0001", "-m", "Both", role="qa")
        self.assertNotIn(new, self.no("verify", "T-0001", role="reviewer", says="  C5   changed  %s\n" % other))

    def test_a_test_that_qa_has_changed_gets_another_name_on_another_computer(self):
        """There the ticket has gone on too, and took in what main has. Then the two come together, and git carries the change over to the new name."""
        copy, _ = self.of_main()
        begun = self.git("rev-parse", "HEAD", at=copy)
        write(copy, {BALL: MORE})
        self.yes("save", "T-0001", "-m", "It asks for more", role="qa")
        of_qa = self.git("rev-parse", "HEAD", at=copy)
        self.git("reset", "-q", "--hard", begun, at=copy)
        self.moved(("games/pong/" + BALL, "games/pong/SimTests/BallTests.cs"))
        self.yes("update", "T-0001")
        self.rebuilt("T-0001", {"Assets/Game/Paddle.cs": "class Paddle { }\n"})
        self.begin(copy, of_qa)
        self.yes("save", "T-0001", "-m", "Both", role="human")
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")
        self.assertEqual((self.game / "SimTests" / "BallTests.cs").read_text(encoding="utf-8"), MORE)

    def test_a_class_and_its_test_get_another_name(self):
        """What qa and the builder have changed in them goes along, whether the tool brings main in or somebody does it by hand."""
        self.commit_in_game({"SimTests/ViewTests.cs": TEST})
        copy = self.built("T-0001", {"Assets/Game/View.cs": RED})
        write(copy, {"SimTests/ViewTests.cs": MORE})
        self.yes("save", "T-0001", "-m", "It asks for more", role="qa")
        tip = self.git("rev-parse", "HEAD", at=copy)
        self.moved(*(("games/pong/" + old, "games/pong/" + new) for old, new in (
            ("Assets/Game/View.cs", "Assets/Game/Look.cs"), ("SimTests/ViewTests.cs", "SimTests/LookTests.cs"))))
        self.git("merge", "-q", "--no-edit", "main", at=copy)
        self.yes("verify", "T-0001", role="qa")
        self.git("reset", "-q", "--hard", tip, at=copy)
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")
        self.assertEqual([(self.game / name).read_text(encoding="utf-8") for name in ("Assets/Game/Look.cs", "SimTests/LookTests.cs")], [RED, MORE])

    def test_what_a_ticket_says_about_merges(self):
        """It counts when it has landed. Until then somebody is asked, in the update as in the landing."""
        self.commit_in_game({"tests/names.txt": "one\n"})
        copy = self.built("T-0001", {"tests/names.txt": "one\ntwo\n", ".gitattributes": "tests/names.txt merge=union\n"}, role="qa")
        self.commit_in_game({"tests/names.txt": "one\nthree\n"})
        self.printed(self.no("land", "T-0001", says="  tests/names.txt  (qa)\n"), "update")
        self.assertIn("<<<<<<<", (copy / "tests" / "names.txt").read_text(encoding="utf-8"))
        write(copy, {"tests/names.txt": "one\ntwo\nthree\n"})
        self.yes("save", "T-0001", "-m", "Both", role="qa")
        self.yes("verify", "T-0001", role="reviewer")
        self.yes("land", "T-0001")
        self.built("T-0002", {"tests/names.txt": "one\ntwo\nthree\nfour\n"}, role="qa")
        self.commit_in_game({"tests/names.txt": "one\ntwo\nthree\nfive\n"})
        self.yes("land", "T-0002")
        self.assertEqual(sorted((self.game / "tests" / "names.txt").read_text(encoding="utf-8").split()), ["five", "four", "one", "three", "two"])

    def test_qa_takes_what_is_right_on_one_side(self):
        """What was made on two computers comes together, and on the one somebody has changed the test of qa."""
        copy, begun = self.of_qa()
        mine = self.git("rev-parse", "HEAD", at=copy)
        self.git("reset", "-q", "--hard", begun, at=copy)
        write(copy, {BALL: MORE})
        self.yes("save", "T-0001", "-m", "It asks for more", role="qa")
        theirs = self.by_hand(copy, {BALL: EVIL})
        self.git("reset", "-q", "--hard", mine, at=copy)
        self.begin(copy, theirs, "-s", "ours")
        write(copy, {BALL: MORE})
        self.yes("save", "T-0001", "-m", "The one that asks for more", role="qa")
        self.yes("verify", "T-0001", role="qa")

    def test_a_ticket_that_took_in_another_one_before_it_landed(self):
        """Two states of the main branch come together in the ticket, and both have changed the same line. What git would make of them is nobody's
        word: what qa has saved is."""
        self.commit_in_game({BALL: TEST})
        green, blue, black, white = [TEST.replace("red", color) for color in ("green", "blue", "black", "white")]
        copy, other = self.built("T-0001"), self.built("T-0002")
        write(other, {BALL: green})
        self.yes("save", "T-0002", "-m", "It is green", role="qa")
        self.commit_in_game({BALL: blue})
        self.yes("update", "T-0001")
        self.begin(copy, self.git("rev-parse", "HEAD", at=other), "-s", "ours")
        write(copy, {BALL: black})
        self.yes("save", "T-0001", "-m", "It is black", role="qa")
        self.yes("update", "T-0002")
        write(other, {BALL: white})
        self.yes("save", "T-0002", "-m", "It is white", role="qa")
        for command, role in (("verify", "qa"), ("land", None)):
            self.yes(command, "T-0002", role=role)
        self.yes("verify", "T-0001", role="qa")
        self.printed(self.no("land", "T-0001", says="  SimTests/Ball.cs  (qa)\n"), "update")
        write(copy, {BALL: black})
        self.yes("save", "T-0001", "-m", "It stays black", role="qa")
        for command, role in (("verify", "qa"), ("land", None)):
            self.yes(command, "T-0001", role=role)
        self.assertEqual((self.game / BALL).read_text(encoding="utf-8"), black)

    def test_what_was_made_unsaved_again_and_is_saved_once_more_is_not_lost(self):
        """`verify` prints this way when somebody has committed by hand."""
        copy, _ = self.of_qa()
        self.by_hand(copy, {"SimTests/More.cs": "class More { }\n"})
        said = self.no("verify", "T-0001", role="reviewer", says="BLOCKED [C5]")
        self.typed(re.search(r"git -C \S+ reset --soft \w+", said)[0])
        self.assertNotIn("NOTE", self.yes("save", "T-0001", "-m", "Looked through", role="qa"))
        self.yes("verify", "T-0001", role="reviewer")

    def test_what_qa_has_saved_once_more_is_not_lost_when_main_changes_it(self):
        """The later save has taken the earlier one in."""
        self.commit_in_game({BALL: TEST})
        copy = self.built("T-0001", {BALL: MORE}, role="qa")
        self.git("reset", "-q", "--soft", "main", at=copy)
        self.assertNotIn("NOTE", self.yes("save", "T-0001", "-m", "Looked through", role="qa"))
        self.commit_in_game({BALL: TEST.replace("is red", "is blue")})
        self.yes("update", "T-0001")
        self.yes("verify", "T-0001", role="reviewer")
        self.yes("land", "T-0001")
        self.assertEqual((self.game / BALL).read_text(encoding="utf-8"), MORE.replace("is red", "is blue"))

    def test_two_tickets_are_looked_at_in_the_same_moment(self):
        """Each brings together what git has to make a file of its own for, in the same folder of git."""
        self.commit_in_game({"SimTests/ViewTests.cs": TEST})
        place, tips = worktree.find_place(str(self.game)), []
        for tid, change in (("T-0001", "// it falls slowly"), ("T-0002", "// it falls fast")):
            write(self.built(tid, {"Assets/Game/%s.cs" % tid[-1]: "x\n"}), {"SimTests/ViewTests.cs": TEST.replace("// it falls", change)})
            self.yes("save", tid, "-m", "A test", role="qa")
            tips.append(self.git("rev-parse", "HEAD", at=self.copy_of(tid)))
        self.commit_in_game({"SimTests/ViewTests.cs": MORE})
        alone = [worktree.merged(place, tip, "main") for tip in tips]
        with concurrent.futures.ThreadPoolExecutor(6) as pool, mock.patch.object(worktree.tempfile, "gettempdir", return_value=str(self.tmp)):
            for asked in (worktree._merged, worktree._by_themselves):  # what they know already they do not make again
                asked.cache_clear()
            together = list(pool.map(lambda tip: worktree.merged(place, tip, "main"), tips * 6))
        self.assertEqual(together, alone * 6)
        self.assertEqual([path.name for path in self.tmp.glob("studio-merged*")], [])

    def test_a_folder_where_main_has_a_file(self):
        """git puts the file beside the folder, with the name of its side, until somebody has given it another one. It takes no name that is there."""
        for role, where, stage, taken in (("builder", "Assets/Game", "building", False), ("qa", "SimTests", "qa", True)):
            with self.subTest(role):
                self.setUp()
                copy = self.built("T-0001")
                self.commit_in_game({where + "/Look": "x\n"})
                name = "/Look~" + self.git("rev-parse", "main")
                write(copy, {where + "/Look/New.cs": "class New { }\n", **({where + name: "y\n"} if taken else {})})
                self.move("T-0001", stage)
                self.yes("save", "T-0001", "-m", "New", role=role)
                self.move("T-0001", "qa")
                self.yes("verify", "T-0001", role="qa")
                name += "_" * taken
                self.printed(self.no("land", "T-0001", says="  %s  (%s: the ticket has a folder where it was, so git has called it that" % (where + name, role)),
                             "update")
                (copy / (where + name)).rename(copy / where / "Look.txt")
                self.move("T-0001", stage)
                self.yes("save", "T-0001", "-m", "Another name", role=role)
                self.move("T-0001", "qa")
                self.yes("verify", "T-0001", role="qa")
                self.yes("land", "T-0001")
                self.assertEqual({path.name: path.is_file() and path.read_text(encoding="utf-8") for path in (self.game / where).glob("Look*")},
                                 {"Look": False, "Look.txt": "x\n", **({name[1:-1]: "y\n"} if taken else {})})
                saved = self.kept("ticket.saved")[-1]["data"]
                self.assertEqual((saved["files"], saved["count"]), ([where + "/Look.txt"], 1))  # and not the name that git had given it

    def test_a_folder_where_main_has_a_file_that_is_not_the_builders(self):
        """The two kinds of files come together one after the other, and only then it shows."""
        copy = self.built("T-0001", {"Assets/global.json/New.cs": "class New { }\n"})
        self.commit_in_game({"Assets/global.json": "{}\n"})
        self.no("land", "T-0001", says=("STOP T-0001 has not landed, and nothing was changed: this is a file in the one version and a folder in the other. Whoever",
                                        "\n  Assets/global.json\n"))
        self.no("update", "T-0001", says="STOP main was not brought into the copy of T-0001: this is a file in the one version and a folder in the other. Whoever")
        self.moved(("Assets/global.json", "Assets/New"), at=copy)
        self.move("T-0001", "building")
        self.yes("save", "T-0001", "-m", "Another name", role="builder")
        self.move("T-0001", "qa")
        self.yes("verify", "T-0001", role="qa")
        self.yes("land", "T-0001")
        self.assertTrue((self.game / "Assets" / "global.json").is_file() and (self.game / "Assets" / "New" / "New.cs").is_file())


del Repos, Ways
if __name__ == "__main__":
    unittest.main()
