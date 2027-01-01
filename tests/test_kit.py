"""Tests for the calls of the kit, each in one line (tools/kit.py): none is missing, and every line is what stands in the file."""
import contextlib
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import kit  # noqa: E402

THING = '''// Controls: C8.
// Lanterns. In Begin: _space.Hang(at);
//   _lamp.Lit = true;   it shines

using Godot;

namespace Game.Runtime
{
    public enum Kind { Oil, Star } // what burns in it
    public readonly struct Wick { public readonly int Long; public Wick(int l) { Long = l; } }
    public struct Oil { public static bool operator ==(Oil a, Oil b) { return true; } }

    /// <summary>A lantern, as <see cref="Hang"/> makes it, and not {this} or "that;</summary>
    public abstract partial class Lantern : Node3D, ILive
    {
        private static readonly string Text = "public int No() { // \\"{";
        public const int Most = 7;
        public const string From = "res://oil.txt", Between = ", "; // where it lies
        public static readonly int[] Sizes = { 1, 2 }, Ages = { 3 };
        public bool Dry { get { bool set = Burnt == 0; return set; } }
        public Color Warm = Colors.Gold, Cold = new Color("0c2238").Lerp(Colors.White, 0.5f); // by night, by day
        public List<(float At, float Long)> Line = new List<(float At, float Long)>();
        public Func<int, float> Bend = x => { return x < 3 ? 1f : 2f; };

        /// <summary>Does it burn?
        /// True at night.</summary>
        public bool Lit { get { return _lit; } set { if (value) { _lit = value; } } }
        public int Burnt { get; private set; } = 3;
        public float Half => Burnt / 2f;
        [Export] public int this[int i] { get { return i; } }

        protected Lantern(string name = "a, b") : base(name) { }
        /// <summary>Hangs it there.</summary>
        public static T Hang<T>(Vector3 at, Dictionary<string, int> how = null,
            char sign = '{') where T : Node { return null; } // not this
        protected abstract void Live(int tick);
        protected internal void Near() { }
        public override void _Ready() { }
        internal void Inside() { }
        private sealed class Flame { public int High; }
        void Silent() { }
    }
    internal sealed class Hidden { public int High; }
}
'''
LINES = '''== Assets/Game/Kit/Lantern.cs
Lanterns. In Begin: _space.Hang(at);
  _lamp.Lit = true;   it shines

enum Kind { Oil, Star }   // what burns in it
struct Wick
  int Long {get}
  new Wick(int l)
struct Oil
  static bool operator ==(Oil a, Oil b)
class Lantern : Node3D, ILive   // A lantern, as Hang makes it, and not {this} or "that;
  const int Most = 7
  const string From = "res://oil.txt", Between = ", "   // where it lies
  static int[] Sizes = { 1, 2 }, Ages = { 3 } {get}
  bool Dry {get}
  Color Warm = Colors.Gold, Cold   // by night, by day
  List<(float At, float Long)> Line
  Func<int, float> Bend
  bool Lit   // Does it burn? True at night.
  int Burnt {get}
  float Half {get}
  int this[int i] {get}
  protected new Lantern(string name = "a, b")
  static T Hang<T>(Vector3 at, Dictionary<string, int> how = null, char sign = '{')   // Hangs it there.
  protected abstract void Live(int tick)
  void Near()'''


OWN = '''// Controls: C8.
// The tests of the owl

using Godot;
namespace Game.Tests
{
    public sealed partial class BootTest : EveryGame
    {
        public static readonly KeyValuePair<string, Func<BootTest, Task>>[] All =
        {
            Test("keys move the owl", t => t.KeysMove()),
            // Test("nobody", t => t.Play()),
        };

        private int _seen; // ticks
        /// <summary>In a hurry.</summary>
        private async Task KeysMove()
        { Play(true); await Step(2); }

        protected override void Play(bool on) { Press(Key.S, on); }
    }
}
'''


def said(*args):
    """(exit code, what it printed, what it complained about)"""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = kit.main([str(arg) for arg in args])
    return code, out.getvalue(), err.getvalue()


class TemplateTests(unittest.TestCase):
    """The template's own files."""

    def each(self):
        for rel, path in kit.files(kit.TEMPLATE):
            text = path.read_text(encoding="utf-8")
            with self.subTest(rel):
                yield text, [line for _, line, _ in kit.calls(text)]

    def test_every_public_call_has_a_line(self):
        seen = 0
        for text, lines in self.each():
            there = "\n".join(lines)
            hidden = re.findall(r"^( *)(?:private|internal) [^(\n;=]*\b(?:class|struct)\b[^\n]*\n(?:\1[ {][^\n]*\n|\n)*", text, flags=re.M)
            for one in hidden:  # what stands inside of a class that nobody else sees
                text = re.sub(r"^%s(?:private|internal) [^(\n;=]*\b(?:class|struct)\b[^\n]*\n(?:%s[ {][^\n]*\n|\n)*" % (one, one), "", text, flags=re.M)
            for name in re.findall(r"^ +public (?!override)[^\n(={;]*?(\w+)(?:<\w+>)?(?: =| \{|;|\(|$|,)", text, flags=re.M):
                self.assertRegex(there, r"\b%s\b" % name)
                seen += 1
        self.assertGreater(seen, 300)

    def test_every_line_is_what_stands_in_the_file(self):
        for text, lines in self.each():
            text = re.sub(r"\s+", " ", re.sub(r"//[^\n]*", "", text))
            for line in lines:
                line = re.sub(r"^(?:(?:%s|protected|new) )+(?=\S)" % "|".join(kit.KEPT), "", line.removesuffix(" {get}"))
                if "(" in line.split("=")[0]:
                    self.assertIn(line, text)
                else:
                    for one in kit.parts(line.split(" { ")[0]):
                        self.assertIn(one, text)

    def test_an_answer_is_never_so_long_that_it_is_cut_off(self):
        """Claude Code cuts it off behind 30,000 characters. What QA asks for first in a game with a land and a story was longer."""
        names = ["everygame", "land", "talk", "words", "space", "stage", "art", "program"]
        whole = "".join(said(name)[1] for name in names)
        self.assertGreater(len(whole), 30000)
        seen = ""
        while names:
            code, out, err = said(kit.TEMPLATE, *names)
            self.assertEqual((code, err), (0, ""))
            self.assertLess(len(out), 30000)
            seen += out
            rest = re.search(r'There was no room for the rest: python tools/kit.py "[^"]+" (.*)\n$', out)
            self.assertLess(len(rest.group(1).split()) if rest else 0, len(names))
            names = rest.group(1).split() if rest else []
        self.assertEqual(re.findall("^== .*", seen, flags=re.M), re.findall("^== .*", whole, flags=re.M))


class KitTests(unittest.TestCase):
    """A small game with a file of its own in the place of the template's."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.game = Path(folder.name) / "owl game"
        for rel, text in (("Assets/Game/Kit/Lantern.cs", THING), ("Assets/Game/OwlView.cs", "// Its own\n"), ("SimTests/Tests.cs", "// Its own\n")):
            path = self.game / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def test_how_each_kind_of_call_reads(self):
        self.assertEqual(kit.listed("Assets/Game/Kit/Lantern.cs", THING), LINES)

    def test_it_reads_the_files_of_the_game_that_is_named(self):
        (self.game / "Assets/Game/Kit/Words.cs").write_text("// Words, as this game has them\npublic class Words { public void Whisper(string words) { } }\n",
                                                            encoding="utf-8")
        self.assertEqual(said(self.game)[1], "%-29s Lanterns\n%-29s Words, as this game has them\n\nThis game's own:\n%-29s    1 lines  Its own\n%-29s    1 lines  Its own\n" % (
            "Assets/Game/Kit/Lantern.cs", "Assets/Game/Kit/Words.cs", "Assets/Game/OwlView.cs", "SimTests/Tests.cs"))
        code, out, _ = said(self.game, "Words.cs")
        self.assertEqual((code, out.splitlines()[-1]), (0, "  void Whisper(string words)"))

    def test_what_is_not_there_is_named_and_the_rest_comes_all_the_same(self):
        code, out, err = said("best", "lantern")
        self.assertEqual((code, out.splitlines()[:2]), (1, ["No game was named: this is what a new one has.", "== Assets/Game/Best.cs"]))
        self.assertRegex(err, "^Not in the kit of this game: lantern. It has: .*stage")
        self.assertEqual(said(self.game, "lantern")[::2], (0, ""))  # a file that this game has added to its own kit
        self.assertIn("owlview.Blink (owlview alone says what there is)", said(self.game, "owlview.Blink")[2])

    def test_a_file_of_the_games_own_reads_as_names_with_their_lines_and_each_of_them_comes_alone(self):
        path = self.game / "Assets/Tests/BootTest.cs"
        path.parent.mkdir(parents=True)
        path.write_text(OWN, encoding="utf-8")
        code, out, _ = said(self.game, "boottest")
        self.assertEqual((code, out.splitlines()[2:]), (0, ["", "     7-21  class BootTest : EveryGame", "     9-13    static KeyValuePair<string, Func<BootTest, Task>>[] All {get}",
                                                            "    15-15    int _seen   // ticks", '    17-18    Task KeysMove()   // "keys move the owl"; In a hurry.',
                                                            "    20-20    protected override void Play(bool on)"]))
        whole = said(self.game, "boottest.keysmove")[1]
        self.assertEqual(whole, """== Assets/Tests/BootTest.cs, lines 16-18, the test "keys move the owl"
        /// <summary>In a hurry.</summary>
        private async Task KeysMove()
        { Play(true); await Step(2); }
   It calls in this file: Play 20-20
""")
        self.assertEqual(said(self.game, "boottest.move the OWL")[1], whole, "by words out of the name of the test, as a builder is told it")
        self.assertIn("lines 15-15\n        private int _seen; // ticks\n", said(self.game, "boottest._seen")[1])
        self.assertIn("public static T Hang<T>(Vector3 at", said(self.game, "lantern.Hang")[1], "of the kit's files, too")

    def test_what_a_class_has_in_another_file_is_found_by_the_name_of_the_class_too(self):
        """A ticket names a test, and a view calls a method: neither says in which file of the class it stands."""
        path = self.game / "Assets/Tests/BootTest.cs"
        path.parent.mkdir(parents=True)
        path.write_text(OWN, encoding="utf-8")
        (path.parent / "ForestTest.cs").write_text(OWN.replace("KeysMove", "ForestDeer").replace("keys move the owl", "the deer comes"), encoding="utf-8")
        for words in "boottest.ForestDeer", "boottest.the deer":
            code, out, _ = said(self.game, words)
            self.assertEqual((code, out.splitlines()[:1]), (0, ['== Assets/Tests/ForestTest.cs, lines 16-18, the test "the deer comes"']), words)
        self.assertEqual(said(self.game, "owlview.ForestDeer")[0], 1, "another class has not got it")

    def test_who_reads_a_long_file_hears_where_new_things_belong(self):
        text = "// A view\nclass OwlView\n{\n%s}\n" % ("    int a;\n" * 700)
        self.assertIn("704 lines. What is new belongs into a file of its own beside it.", kit.page("Assets/Game/OwlView.cs", text, self.game))

    def test_a_game_that_is_not_there_is_never_answered_out_of_the_template(self):
        for game in (self.game / "not there", "owl-game", "."):
            code, out, err = said(game, "best")
            self.assertEqual((code, out), (1, ""))
            self.assertIn("There is no game in %s" % game, err)

    def test_two_files_of_one_name_come_together(self):
        self.assertEqual(re.findall("^== (.*)", said("everygame")[1], flags=re.M), ["Assets/Tests/EveryGame.cs", "SimTests/EveryGame.cs"])


if __name__ == "__main__":
    unittest.main()
