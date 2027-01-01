"""Tests for the north star of a game: who may write it, and what looks whether it still holds (tools/star.py, the guards; C3, C7, C16, C19)."""
import contextlib
import io
import json
import os
import shutil
import unittest
from unittest import mock

from test_p_page_run import PageCase  # noqa: E402
import test_a_worktree
from studio_case import REPO, a_run, on_the_page

import letters
import question
import star
import studio_events
import studio_view
import styles

DIRECTION = (REPO / "templates/docs/direction.md").read_text(encoding="utf-8")
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540" width="960" height="540"><rect width="960" height="540" fill="#123456"/></svg>'


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class Stars(test_a_worktree.Repos):
    def setUp(self):
        super().setUp()
        test_a_worktree.write(self.game, {"Assets/Game/Kit/Style.cs": "class Style {}\n", "docs/direction.md": DIRECTION, **{"docs/drafts/%s.svg" % one: SVG for one in "abc"}})
        (self.root / "studio.json").write_text(json.dumps({"projects": [{"slug": "pong", "title": "Pong", "path": "games/pong"}]}), encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Three pictures")
        for style in ("water", "pixel"):
            self.drawn(style)

    def drawn(self, style, pictures="ab", views=styles.VIEWS, what="seen"):
        for picture in pictures:
            for view in views:
                file = self.game / styles.MADE / ("%s-%s-%s.webp" % (picture, style, view))
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(("%s: %s" % (what, file.name)).encode("ascii"))

    def take(self, *words, role=None):
        """(exit code, what was printed) of styles.py take."""
        self.forget()
        said = io.StringIO()
        with mock.patch.dict(os.environ, {"STUDIO_ROLE": role} if role else {}), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = styles.main(["take", str(self.game), *words])
        return code, said.getvalue()

    def taken(self, style="water", picture="b"):
        return on_the_page(lambda: star.take(self.game, style, picture))

    def all_of_it(self):
        """The files of the star as they are now: none, or some bytes."""
        return [star._bytes(self.game / name) for name in (styles.STYLE, *("docs/star/%s.webp" % view for view in styles.VIEWS), "docs/direction.md")]

    def beside(self, copy):
        """As if `styles.py beside` had just laid both into one picture."""
        (copy / ".studio").mkdir(exist_ok=True)
        for name in (".studio/look.png", styles.BESIDE):
            (copy / name).write_bytes(b"seen")

    def ask(self):
        return question.ask("pong", {"title": "How shall your game look?", "then": "Build it.", "fields": [{
            "id": "look", "label": "Which picture is it?", "into": "docs/direction.md#Look", "words": "may", "suggest": "a",
            "choices": [{"id": one, "label": "Picture " + one, "picture": "docs/drafts/%s.svg" % one, "styles": ["water", "pixel"]} for one in "ab"]}]}, game_dir=self.game)

    def click(self, qid, choice="b", style="pixel", words=""):
        self.forget()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as amiss:
            on_the_page(lambda: question.answer(qid, {"look": {"choice": choice, "style": style, "words": words}}))
        return amiss.getvalue()


class TakingIt(Stars):
    def test_all_of_it_is_laid_in_one_go_and_is_what_they_saw(self):
        self.assertEqual(self.taken()["style"], "water")
        text, *pictures, page = self.all_of_it()
        self.assertEqual(text.split(b"\n")[0], b"water")
        self.assertEqual(pictures, [b"seen: b-water-%s.webp" % view.encode() for view in styles.VIEWS])
        self.assertIn(b"The picture: docs/drafts/b.svg\nThe style: Watercolour\n", page)
        self.assertEqual([(e["actor"], e["data"]["style"], e["data"]["picture"]) for e in self.log() if e["type"] == "style.taken"], [("human", "water", "b")])
        self.assertEqual(star.faults(self.game), [])

    def test_a_test_of_the_game_that_knows_its_letters_by_name_knows_those_of_the_style_after_the_click(self):
        """An older game held all its words to "Fraunces". The person took pixel art, the words came in other letters, and nothing got into the game any more."""
        says = 'class BootTest { bool Ours(string name) => name.Contains("%s"); string Of = "%s"; string Other = "Fraunces are flowers"; }\n'
        test_a_worktree.write(self.game, {"Game.csproj": "<Project>\n</Project>\n", "Assets/Game/Art.cs": "// Art/words.ttf\n", "Assets/Tests/BootTest.cs": says % ("Fraunces", "Fraunces SemiBold")})
        self.assertTrue(letters.lay(self.game, "storybook"))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Its words are in Fraunces")
        self.taken("pixel")
        self.assertEqual(letters.there(self.game), "pixels")
        self.assertEqual((self.game / "Assets/Tests/BootTest.cs").read_text(encoding="utf-8"), says % ("Jersey 15", "Jersey 15"))
        self.assertEqual(self.git("status", "--porcelain", "--", "games/pong").strip(), "", "it is saved with the click")

    def test_it_is_saved_at_once_so_that_no_piece_of_work_waits_for_it(self):
        self.taken()
        self.assertEqual(self.git("status", "--porcelain", "--", "."), "")
        self.yes("create", "T-0001")
        self.assertEqual((self.copy_of("T-0001") / styles.STYLE).read_text(encoding="utf-8").split("\n")[0], "water")

    def test_another_choice_takes_the_place_of_the_first_and_their_own_words_stay(self):
        file = self.game / "docs/direction.md"
        file.write_text(DIRECTION.replace("## Look\n", "## Look\nLike a letter from the sea.\n"), encoding="utf-8")
        self.taken()
        self.drawn("pixel", ["now"], "12")
        self.taken("pixel", None)
        page = file.read_text(encoding="utf-8")
        self.assertIn("Like a letter from the sea.\n\nThe picture: docs/drafts/b.svg\nThe style: Pixel art\n", page)
        self.assertNotIn("Watercolour", page)
        self.assertEqual(self.all_of_it()[3], b"seen: now-pixel-1.webp", "a game with two moments shows the first one twice")
        self.assertEqual(star.faults(self.game), [])

    def test_nothing_is_laid_in_when_one_of_it_cannot_be(self):
        before = self.all_of_it()
        for broken in (mock.patch.object(star.fc, "not_written", return_value="the disk is full"), mock.patch.object(star.records, "write_atomic", side_effect=OSError("no"))):
            with broken, self.assertRaisesRegex(star.Refused, "Nothing was changed"):
                self.taken()
            self.assertEqual(self.all_of_it(), before)

    def test_what_nobody_has_seen_cannot_be_taken(self):
        for style, picture in (("comic", "b"), ("pixel", "c"), ("pixel", None), ("velvet", "b")):
            with self.subTest(style=style, picture=picture), self.assertRaises(star.Refused):
                self.taken(style, picture)
        self.assertIsNone(self.all_of_it()[0])

    def test_only_the_person_takes_one(self):
        for role in ("designer", "builder", "qa", "tech-lead", "producer", "reviewer", "system"):
            code, said = self.take("water", "b", role=role)
            self.assertEqual((code, said.split()[:2]), (1, ["BLOCKED", "[C3]"]), role)
        with a_run():
            for more in ((), ("--answer", "Q-3fa1c2")):
                code, said = self.take("water", "b", *more)
                self.assertEqual((code, said.split()[:2]), (1, ["BLOCKED", "[C3]"]), more)
        self.assertIsNone(self.all_of_it()[0])
        self.assertEqual(self.take("water", "b")[0], 0, "the conversation with the person writes down what they say")

    def test_the_click_on_a_picture_takes_just_that_one(self):
        with a_run():
            qid = self.ask()
            self.assertEqual(self.take("pixel", "b", "--answer", qid)[0], 1, "they have not answered yet")
            self.assertEqual(self.click(qid), "")
            self.assertEqual(styles.chosen(self.game), "pixel")
            self.assertEqual(self.take("water", "b", "--answer", qid)[0], 1, "they clicked another one")
            self.assertEqual(styles.chosen(self.game), "pixel")
            self.assertEqual(star.faults(self.game), [])

    def test_pictures_that_were_drawn_anew_since_the_click_are_not_what_they_chose(self):
        with a_run():
            qid = self.ask()
            with mock.patch.object(question, "_act"):
                self.click(qid)
            self.drawn("pixel", what="drawn anew")
            code, said = self.take("pixel", "b", "--answer", qid)
        self.assertEqual(code, 1)
        self.assertIn("not the pictures any more", said)

    def test_no_line_in_the_log_says_it_in_their_place(self):
        for kind in ("style.taken", "model.taken", "story.taken"):
            with contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertEqual(studio_events._cli(["emit", "--type", kind, "--project", "pong", "--summary", "x"]), 2)
            self.assertIn("Only tools/", said.getvalue())


class ItHolds(Stars):
    def setUp(self):
        super().setUp()
        self.taken()

    def test_a_change_by_hand_is_found_wherever_it_was_made(self):
        for name, new in ((styles.STYLE, b"pixel\n"), (styles.STYLE, b"water\nbleed: 9\n"), (styles.STYLE, b"velvet\n"), (styles.STYLE, b"water\nsuggested: yes\n"), (styles.STYLE, None),
                          ("docs/star/near.webp", b"another"), ("docs/star/near.webp", None), ("docs/direction.md", DIRECTION.encode("utf-8"))):
            file = self.game / name
            was = file.read_bytes()
            with self.subTest(name=name, new=new):
                file.write_bytes(new) if new is not None else file.unlink()
                found = star.faults(self.game)
                file.write_bytes(was)
                self.assertEqual(len(found), 1, found)
                self.assertIn("Only the person's choice writes it", found[0])
        self.assertEqual(star.faults(self.game), [])

    def test_all_places_changed_together_are_still_not_their_choice(self):
        for name in (styles.STYLE, "docs/direction.md"):
            file = self.game / name
            file.write_text(file.read_text(encoding="utf-8").replace("water", "pixel").replace("Watercolour", "Pixel art"), encoding="utf-8")
        self.assertIn("are not as the person has taken them", star.faults(self.game)[0])

    def test_c7_says_it(self):
        import checks
        (self.game / styles.STYLE).write_text("pixel\n", encoding="utf-8")
        self.assertIn(styles.STYLE + " says pixel", checks.check_c7(checks.Runner(self.game))[1])

    def test_line_ends_of_windows_are_no_change(self):
        for name in (styles.STYLE, "docs/direction.md"):
            (self.game / name).write_bytes((self.game / name).read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(star.faults(self.game), [])

    def test_a_game_without_a_star_has_nothing_to_hold(self):
        self.assertEqual(star.faults(self.root / "games" / "blocks"), [])

    def test_a_copy_may_still_have_the_one_before_and_gets_the_new_one_when_it_lands(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        self.taken("pixel", "a")
        self.assertEqual(star.faults(copy), [])
        self.assertEqual(star.faults(self.game), [])
        test_a_worktree.write(copy, {"Assets/Game/View.cs": "class View { int red; }\n"})
        self.move("T-0001", "building")
        self.yes("save", "T-0001", "-m", "Red", role="builder")
        self.move("T-0001", "review")
        self.move("T-0001", "qa")
        self.beside(copy)
        self.yes("verify", "T-0001", "--star", "close", role="qa")
        self.yes("land", "T-0001")
        self.assertEqual(styles.chosen(self.game), "pixel")
        self.assertEqual(star.faults(self.game), [])

    def test_no_ticket_brings_another_style_whoever_saves_it(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        self.move("T-0001", "building")
        for name in (styles.STYLE, "docs/star/whole.webp"):
            was = (copy / name).read_bytes()
            (copy / name).write_bytes(b"pixel\n")
            for role in ("builder", "qa", "reviewer", "tech-lead", None):
                with self.subTest(name=name, role=role):
                    self.no("save", "T-0001", "-m", "Pixels", role=role, says="[C3]")
            (copy / name).write_bytes(was)

    def test_one_that_a_program_has_committed_past_the_guards_does_not_land(self):
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        (copy / styles.STYLE).write_bytes(b"pixel\n")
        self.git("commit", "-qam", "Pixels", at=copy)
        self.move("T-0001", "building")
        self.move("T-0001", "review")
        self.move("T-0001", "qa")
        said = self.tool("verify", "T-0001", role="qa")
        self.assertEqual(said[0], 1)
        self.assertIn("C3", said[1])
        self.assertIn(styles.STYLE, said[1])

    def test_the_edit_tools_write_none_of_it_for_anybody(self):
        for name in (styles.STYLE, "Assets/style.TXT", "docs/star/whole.webp", "docs/star"):
            for who in ({}, {"agent_id": "a1", "agent_type": "builder"}, {"agent_id": "a2", "agent_type": "designer"}, {"agent_id": "a3", "agent_type": "general-purpose"}):
                with self.subTest(name=name, who=who):
                    ran = self.hook("protect_tests.py", {"tool_name": "Write", "tool_input": {"file_path": str(self.game / name), "content": "pixel"}, "cwd": str(self.root), **who})
                    self.assertEqual(ran.returncode, 2)
                    self.assertIn("[C3]", ran.stderr)
        for name in ("docs/start.md", "Assets/Game/STYLE.txt", "docs/drafts/star.svg"):
            ran = self.hook("protect_tests.py", {"tool_name": "Write", "tool_input": {"file_path": str(self.game / name), "content": "x"}, "cwd": str(self.root)})
            self.assertEqual(ran.returncode, 0, name)

    def test_the_person_may_take_a_game_away_or_copy_it_and_git_may_put_back_what_was_committed(self):
        for command in ("cp -r games/pong %s/kept" % self.tmp, "cp -r games/pong games/pong2", "rm -rf games/pong2", "git checkout -- games/pong", "git stash"):
            with self.subTest(command=command):
                ran = self.hook("shell_guard.py", {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.root)})
                self.assertEqual((ran.returncode, ran.stderr), (0, ""))

    def test_who_switches_the_style_off_is_red_and_what_lies_in_front_is_looked_at(self):
        self.taken()
        home = self.root / "games/pong"
        self.assertEqual(star.around(home), ([], []))
        test_a_worktree.write(home, {"Assets/Game/PongView.cs": "// Style.Wear is not for views\nclass View { void Begin() { Style . Wear(\"comic\"); } }\n",
                                     "Assets/Game/Sky.cs": "class Sky {\n object a = new CanvasLayer { Layer = -5 };\n object b = new CanvasLayer { Layer = 3 };\n object c = new WorldEnvironment();\n object d = new Label { Text = \"new Label()\" };\n Rect2 e = new Rect2(0, 0, 1, 1); }\n",
                                     "Assets/Game/Kit/Own.cs": "class Own : CanvasLayer { }\n", "Assets/Game/Frame.cs": "class Frame : CanvasLayer { }\n"})
        wrong, look = star.around(home)
        self.assertEqual([one.split(" ")[0] for one in wrong], ["Assets/Game/PongView.cs:2"])
        self.assertEqual([one.split(" ")[0] for one in look], ["Assets/Game/Sky.cs:3", "Assets/Game/Sky.cs:4", "Assets/Game/Sky.cs:5"])
        (home / styles.STYLE).unlink()
        self.assertEqual(star.around(home), ([], []), "a game without a style may do what it likes")

    def test_a_sketch_wears_the_style_alone(self):
        self.taken()
        self.yes("create", "T-0001")
        copy = self.copy_of("T-0001")
        for view in styles.VIEWS:
            (copy / styles.STAR / (view + ".webp")).unlink()
        page = copy / "docs/direction.md"
        page.write_text("".join(line for line in page.read_text(encoding="utf-8").splitlines(True) if not line.startswith(star.SAYS)), encoding="utf-8")
        self.assertEqual(star.faults(copy), [])
        (copy / styles.STYLE).write_text("wood\n", encoding="utf-8")
        self.assertTrue(star.faults(copy), "nobody has taken that one")


class HowCloseItIs(Stars):
    def setUp(self):
        super().setUp()
        self.taken()

    def handed_over(self, tid="T-0001"):
        """A piece that waits for QA's yes."""
        self.yes("create", tid)
        copy = self.copy_of(tid)
        test_a_worktree.write(copy, {"Assets/Game/%s.cs" % tid[2:]: "class View { int red; }\n"})
        self.move(tid, "building")
        self.yes("save", tid, "-m", "Red", role="builder")
        self.move(tid, "review")
        self.move(tid, "qa")
        return copy

    def said(self):
        view = on_the_page(studio_view.build)
        return next(g for g in view["games"] if g["slug"] == "pong")["star"]["said"]

    def test_qa_says_it_with_the_yes_and_nobody_has_to_guess(self):
        copy = self.handed_over()
        self.no("verify", "T-0001", "--star", "close", role="qa", says="nobody has looked at the game beside its north star")
        self.beside(copy)
        self.no("verify", "T-0001", role="qa", says="Say it behind --star")
        self.no("verify", "T-0001", "--star", "paler", role="qa", says="one sentence for the person")
        for name in (styles.BESIDE, ".studio/look.png"):
            self.beside(copy)
            os.utime(copy / name, (1, 1))
            self.no("verify", "T-0001", "--star", "close", role="qa", says="as it is saved now")

    def test_the_person_reads_it_when_the_piece_is_in_their_game(self):
        self.assertIsNone(self.said())
        for tid, words, reads in (("T-0001", "the houses are paler than in your picture", "The houses are paler than in your picture."), ("T-0002", "Close.", "")):
            self.beside(self.handed_over(tid))
            before = self.said()
            self.yes("verify", tid, "--star", words, role="qa")
            self.assertEqual(self.said(), before, "it is not in their game yet")
            self.yes("land", tid)
            self.assertEqual(self.said(), reads)
        self.taken("pixel", "a")
        self.assertIsNone(self.said(), "that was said about another style")

    def test_the_person_themselves_and_a_game_without_a_star_are_not_asked(self):
        self.handed_over()
        self.yes("verify", "T-0001")
        self.assertEqual(star.held(self.root / "games" / "blocks", None, 0), (None, ""))


class OnThePage(PageCase):
    def test_under_the_star_stands_how_close_the_newest_piece_is(self):
        views = []
        for said in ("", "The houses are paler than in your picture.", None):
            view = self.studio()
            view["games"][0].update(star={"style": "water", "name": "Watercolour", "says": "", "views": ["/a", "/b", "/c"], "now": "/now", "said": said}, styles=None)
            views.append(view)
        close, differs, nobody = self.ask(views, "return said([starBox(studio.games[0])]);")
        self.assertIn("close to your north star", close)
        self.assertNotIn("What is different", close)
        self.assertIn("What is different: The houses are paler than in your picture.", differs)
        self.assertNotIn("the newest piece", nobody, "nobody has looked, so nothing is said")
        self.assertIn("Watercolour", nobody)


if __name__ == "__main__":
    unittest.main()
