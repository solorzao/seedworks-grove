"""What one decides to say, and the journal that keeps it: templates/godot-game/Assets/Sim/Talk.cs and Journal.cs. .NET alone plays a small talk, without Godot.
What is true of every game stands in the game's own tests (SimTests/EveryGame.cs). Left out where there is no .NET."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from studio_case import REPO
from test_jj_land import PROJECT

GAME = REPO / "templates/godot-game"
SIM = GAME / "Assets/Sim"
TALK = """# What is said

## At the well
Hanne: Who took the key?
> It was the cat. [blamed the cat]
  Hanne (angry): My cat?
> I do not know.
> (say nothing)
Hanne: Good night.

## Days later
[blamed the cat] Hanne: My cat is gone.
[not blamed the cat] Hanne: Sit down.

## Only then
[blamed the cat] Hanne: She came back.
"""
PROGRAM = """using System;
using System.Collections.Generic;
using System.Linq;
using Game.Sim;

static class Program
{
    static Command[] Do(string action, int value = 1) { return new[] { new Command(1, action, value) }; }
    static readonly Command[] None = { };
    static string Said(Action what) { try { what(); return "nothing"; } catch (Exception e) { return e.Message; } }
    static void Until(Talk talk, Func<bool> so) { for (int t = 0; t < 2000 && !so(); t++) talk.Step(None); }
    static string State(Action<StateWriter> write) { StateWriter w = new StateWriter(); write(w); return w.Canonical.Replace("\\n", " "); }
    static string All(Talk talk, string moment) // what is said in it, with the first answer
    {
        List<string> said = new List<string>();
        for (talk.Begin(moment); talk.On;)
        {
            if (said.Count == 0 || said[^1] != talk.Says) said.Add(talk.Says);
            if (talk.Asks > 0) talk.Step(Do("choose")); else { talk.Step(Do("again")); talk.Step(None); }
        }
        return string.Join("|", said);
    }

    static void Main()
    {
        Console.WriteLine("faults " + string.Join("; ", Talk.Faults) + Talk.Questions);
        Talk talk = new Talk();
        talk.Begin("At the well");
        Console.WriteLine($"early {talk.Asks} {State(talk.Write).Contains("asks")}");
        talk.Step(Do("again")); talk.Step(None); talk.Step(Do("again"));           // the press that shows the whole line
        talk.Step(None); talk.Step(Do("again"));                                   // and one that only reads on
        Console.WriteLine($"pressed {talk.Asks} {talk.Answers} {talk.Choices[0].Says}");
        for (int i = 0; i < 30; i++) talk.Step(Do("y", 1));                        // an arrow that is held marks one further, and no more
        int held = talk.Mark;
        talk.Step(None); talk.Step(Do("y", 1)); int second = talk.Mark;
        talk.Step(None); talk.Step(Do("y", 1)); talk.Step(None); talk.Step(Do("y", 1)); int around = talk.Mark;
        talk.Step(Do("over", 3)); int mouse = talk.Mark;
        talk.Step(Do("choose", 9));
        Console.WriteLine($"marked {held} {second} {around} {mouse} {talk.Answers}");
        talk.Step(None); talk.Step(Do("act"));
        Console.WriteLine($"chosen {talk.Answers} {talk.Says} {talk.Chose("(say nothing)")} {talk.Chose("blamed the cat")} {State(talk.Write).Contains("talk.said1=At the well: (say nothing)")}");
        Console.WriteLine("after " + talk.Step(Do("act")) + " " + talk.Letters);
        Talk other = new Talk();
        Console.WriteLine("blamed " + All(other, "At the well") + " / " + All(other, "Days later") + " / " + All(other, "Only then") + " " + other.Chose("It was the cat."));
        Talk kind = new Talk();
        kind.Begin("At the well"); Until(kind, () => kind.Asks > 0); kind.Step(Do("choose", 2)); kind.End();
        Console.WriteLine("kind " + All(kind, "Days later") + " / " + All(kind, "Only then"));
        kind.Begin("At the well"); Until(kind, () => kind.Asks > 0); kind.Step(Do("choose", 1)); kind.End();
        Console.WriteLine($"again {kind.Chose("blamed the cat")} {kind.Chose("I do not know.")} {kind.Answers}");
        Talk.Read("## A\\nFox: So?\\n> Yes. [yes\\n> No. [no].\\nFox [no]: Oh.\\n- Hm.", out List<string> faults);
        Console.WriteLine("slips " + string.Join("; ", faults));
        Console.WriteLine("nobody " + Said(() => kind.Chose("blamed the dog")));

        Journal book = new Journal(kind);
        book.Step(None);
        Console.WriteLine($"kept {book.Of(Chapter.Said).Count} {book.New} {book.All[1].Asked} {book.All[1].Words}");
        kind.Begin("Days later");
        bool opens = book.Step(Do("journal"));
        kind.End();
        string shut = State(book.Write);
        book.Step(Do("journal"));
        Console.WriteLine($"talks {opens} {book.Open} {shut != State(book.Write)} {string.Join(" ", book.Parts())}");
        Journal one = new Journal();
        for (int x = 0; x < 90000; x += 700) one.Here(x, 0);
        Console.WriteLine($"seen {one.Squares > 150 && one.Squares < 400} {one.Seen(Journal.Of(50000), 0)} {one.Seen(Journal.Of(50000), Journal.Of(60000))} {one.Around.Right > 11}");
    }
}
"""


class TheTemplateTests(unittest.TestCase):
    def test_a_game_without_them_pays_nothing(self):
        """Nothing makes a book or a map before the view asks for one, and no key gives a command that is not offered."""
        stage = (GAME / "Assets/Game/Kit/Stage.cs").read_text(encoding="utf-8")
        self.assertIn("return _book ??= new Book(this);", stage)
        keys = (GAME / "Assets/Game/InputSource.cs").read_text(encoding="utf-8")
        self.assertNotIn('"journal"', keys)
        self.assertNotIn('"choose"', keys)

    def test_it_lies_on_the_page_in_front_in_a_look_that_has_one(self):
        """A painted picture has its words on a page of their own, and Godot draws nothing that is asked of the stage while that page is being drawn."""
        for path in sorted((GAME / "Assets/Game/Kit").glob("*.cs")):
            text = path.read_text(encoding="utf-8")
            if "CanvasItem on)" in text:
                self.assertIn(" is Stage stage ? stage.To : ", text, path.name)

    def test_who_plays_with_the_mouse_alone_can_close_the_book(self):
        """A click beside it closes it. One on a page is offered before that and turns nothing."""
        book = (GAME / "Assets/Game/Kit/Book.cs").read_text(encoding="utf-8")
        page, beside = book.find('Offer("turn", 0, new Rect2(Left'), book.find('Offer("journal", 1, new Rect2(-5000f, -5000f, 10960f, 10540f), Key.J)')
        self.assertTrue(0 < page < beside, (page, beside))


@unittest.skipUnless(shutil.which("dotnet"), "there is no .NET here")
class WhatOneSaysTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, True)
        for name in [*(path.name for path in SIM.glob("Land*.cs")), "Valley.cs", "Streets.cs", "Track.cs", "Rng.cs", "StateWriter.cs", "Command.cs", "Talk.cs", "Journal.cs", "Places.cs", "ISimulation.cs"]:
            shutil.copy(SIM / name, folder)
        (folder / "Talk.txt").write_text(TALK, encoding="utf-8")
        (folder / "book.csproj").write_text(PROJECT.replace("</Project>", '  <ItemGroup><EmbeddedResource Include="Talk.txt" LogicalName="Text/Talk" /></ItemGroup>\n</Project>'), encoding="utf-8")
        (folder / "Program.cs").write_text(PROGRAM, encoding="utf-8")
        done = subprocess.run(["dotnet", "run", "--project", str(folder / "book.csproj")], capture_output=True, text=True, encoding="utf-8", timeout=900)
        if done.returncode:
            raise AssertionError(done.stdout + done.stderr)
        cls.said = dict(line.split(" ", 1) for line in done.stdout.splitlines())

    def test_the_answers_come_when_the_line_is_whole_and_not_before(self):
        self.assertEqual((self.said["faults"], self.said["early"]), ("True", "0 False"))

    def test_no_press_that_was_meant_to_read_on_chooses_anything(self):
        self.assertEqual(self.said["pressed"], "3 0 It was the cat.")

    def test_one_is_marked_with_arrows_and_the_mouse_and_the_key_takes_it(self):
        self.assertEqual(self.said["marked"], "1 2 1 2 0", "held for long, once more, round to the first, the mouse, and a number that is not there")
        self.assertEqual(self.said["chosen"], "1 Good night. True False True")
        self.assertEqual(self.said["after"], "True 0", "the key that has chosen shows no line whole")

    def test_what_is_said_next_hangs_on_it_also_in_another_moment(self):
        self.assertEqual(self.said["blamed"], "Who took the key?|My cat?|Good night. / My cat is gone. / She came back. True")
        self.assertEqual(self.said["kind"], "Sit down. / ")

    def test_the_last_answer_counts_and_all_of_them_are_kept(self):
        self.assertEqual(self.said["again"], "True False 2")
        self.assertEqual(self.said["kept"], "2 0 Who took the key? It was the cat.")

    def test_the_rules_hear_of_an_answer_that_nobody_can_give(self):
        self.assertIn('no answer is called "blamed the dog". There are: blamed the cat / I do not know. / (say nothing)', self.said["nobody"])

    def test_a_slip_with_the_brackets_is_named_with_its_line_and_never_shown(self):
        for words in ("line 3: the name of this answer is not whole", "line 4: the name of this answer is not whole", "line 5: when this is said stands in front of the name",
                      'line 6: nobody says this, or it says nothing: "- Hm.". It has to be "Name: words", or "> words" for an answer'):
            self.assertIn(words, self.said["slips"])

    def test_the_journal_opens_when_nobody_talks_and_its_map_grows(self):
        self.assertEqual(self.said["talks"], "False True True Wants Knows Said")
        self.assertEqual(self.said["seen"], "True True False True")


if __name__ == "__main__":
    unittest.main()
