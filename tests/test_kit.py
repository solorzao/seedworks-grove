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

    /// <summary>A lantern, as <see cref="Hang"/> makes it, and not {this} or "that;</summary>
    public abstract partial class Lantern : Node3D, ILive
    {
        private static readonly string Text = "public int No() { // \\"{";
        public const int Most = 7;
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
  int Long
  new Wick(int l)
class Lantern : Node3D, ILive   // A lantern, as Hang makes it, and not {this} or "that;
  const int Most = 7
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

    def test_however_many_are_asked_for_they_come_back_in_one_piece(self):
        """Claude Code cuts an answer off behind 30,000 characters."""
        few = said("space", "land", "words")[1]
        for name in ("Space", "Land", "Words"):
            path = next(path for _, path in kit.files(kit.TEMPLATE) if path.name == name + ".cs")
            for _, line, about in kit.calls(path.read_text(encoding="utf-8")):
                self.assertIn(line + ("   // " + about if about else "") + "\n", few + "\n")  # all that is said
        six = ("stage", "space", "land", "folk", "village", "words")
        out = said(*six)[1]
        self.assertLess(len(out), 30000)
        self.assertRegex(out, r"^Only a few words about each call, .* Ask for fewer of them to read all\.\n\n== Assets/Game/Kit/Stage\.cs\n")
        self.assertNotIn("There was no room", out)
        for name in six:
            text = next(path for _, path in kit.files(kit.TEMPLATE) if path.stem.lower() == name).read_text(encoding="utf-8")
            for line in kit.head(text) + [line for _, line, _ in kit.calls(text)]:  # how they are used, and every call, are there as ever
                self.assertIn(line, out)
        every = [path.stem.lower() for _, path in kit.files(kit.TEMPLATE)]
        code, out, _ = said(*dict.fromkeys(every))
        self.assertEqual((code, len(out) < 30000), (0, True))
        there, left = re.findall(r"^== .*/(\w+)\.cs$", out, flags=re.M), re.search(r"\n\nThere was no room for: (.+)\. Ask for them next\.\n$", out)[1].split()
        self.assertEqual([name.lower() for name in there] + left, [name for n, name in enumerate(every) if name not in every[:n] or name in map(str.lower, there)])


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
        self.assertEqual(said(self.game)[1], "%-29s Words, as this game has them\n" % "Assets/Game/Kit/Words.cs")
        code, out, _ = said(self.game, "Words.cs")
        self.assertEqual((code, out.splitlines()[-1]), (0, "  void Whisper(string words)"))

    def test_what_is_not_there_is_named_and_the_rest_comes_all_the_same(self):
        code, out, err = said("best", "lantern")
        self.assertEqual((code, out.splitlines()[0]), (1, "== Assets/Game/Best.cs"))
        self.assertRegex(err, "^Not in the kit of this game: lantern. It has: .*stage")
        code, _, err = said(self.game / "not there", "best")
        self.assertEqual((code, err), (1, "There is no game in %s.\n" % (self.game / "not there")))

    def test_two_files_of_one_name_come_together(self):
        self.assertEqual(re.findall("^== (.*)", said("everygame")[1], flags=re.M), ["Assets/Tests/EveryGame.cs", "SimTests/EveryGame.cs"])


if __name__ == "__main__":
    unittest.main()
