// What is said in the game stands in Assets/Talk.txt, where the person reads it and changes it. No line of it stands in the code:
//
//   ## The badger waits at the gate
//   Badger: Oh. A light. I had almost forgotten what colour the snow is.
//   Fox: Why is it so dark?
//
//   ## The owl wakes up
//   (not in the game yet)
//   Owl: Who carries the sun up my tree?
//
// A heading begins a moment, and below it stands who speaks, a colon, and the words, a line for each. What stands above the first heading is for
// whoever reads the file. Behind a name may stand how it is said, where one shall see more than the words tell:
//   Badger (looks away): The wind did it. I was asleep.
// The ways: glad, sad, angry, startled, looks away, whispers, points, waves.
// Where one decides what to say, two to four answers stand below the line that asks, each behind a >:
//   Hanne: Did you see who took the key?
//   > It was the cat. [blamed the cat]                   in brackets a name for it, where it counts later. Without one its words are its name
//     Hanne: My cat? Never!                              set in: this is said only after that answer. It may ask something, too
//   > I do not know.
//   > (say nothing)
//   Hanne: Good night.                                   and this after each of them
// And anywhere else in the file, also days later:
//   [blamed the cat] Hanne (sad): My cat has not come home.         only if one has said that.    [not blamed the cat] Hanne: Sit down, both of you.
// In the rules:
//   public readonly Talk Talk = new Talk();
//   if (Talk.Step(commands)) return;                     in each tick: while somebody talks nothing else goes on
//   if (Talk.Chose("blamed the cat")) ...                has one said that? The last answer counts, when one was asked again
//   Talk.Begin("The badger waits at the gate");          by its heading; which moment comes when, the rules decide and remember
//   Talk.Write(w);                                       in Write, and in Start:  Talk.End();
// What begins a talk, or anything else behind it, takes "again", which comes once for each press: "act" stays for as long as the key is down, so the
// key that ends the talk would begin it anew.
// The key shows the whole line when its letters are still coming, and else the next line. The answers come when the line is whole; up and down and the key, 1 to 4
// or the mouse choose one (the command "choose" 1 to 4). The view:  Words.Talk(g.Talk);  and in three dimensions _badger.Says(g.Talk, "Badger"); in each Live: the figure talks and shows how.
// A game without that file has nothing of all this.

using System;
using System.Collections.Generic;
using System.IO;

namespace Game.Sim
{
    public sealed class Talk
    {
        /// <summary>A heading, and what is said below it. Yet: false when the file says that it is not in the game yet.</summary>
        public sealed class Moment
        {
            public string Name = "";
            public bool Yet = true;
            internal int Row;
            public readonly List<Line> Lines = new List<Line>();
        }

        /// <summary>What one can answer. Name: what stands behind it in brackets, or else its words.</summary>
        public readonly struct Choice
        {
            public readonly string Says, Name;
            public Choice(string says, string name) { Says = says; Name = name; }
        }

        /// <summary>Who says it, the words, and how: one of Ways, or "". Choices: what one can answer, mostly nothing. Only: it is said when one has chosen this,
        /// or with Not when one has not. Under and Pick: it is said after that answer to that line of the moment (-1: always).</summary>
        public readonly struct Line
        {
            public readonly string Who, Says, How, Only;
            public readonly bool Not;
            public readonly int Under, Pick;
            public readonly List<Choice> Choices;
            internal readonly int Row;
            public Line(string who, string says, string how, string only = "", bool not = false, int under = -1, int pick = 0, int row = 0)
            {
                Who = who; Says = says; How = how; Only = only; Not = not; Under = under; Pick = pick; Row = row;
                Choices = new List<Choice>();
            }
            public void Deconstruct(out string who, out string says) { who = Who; says = Says; }
        }

        /// <summary>How something can be said. Figures show it (Kit/Folk.cs), and so does Art/talk-badger-sad.svg beside the words.</summary>
        public static readonly IReadOnlyList<string> Ways = new[] { "glad", "sad", "angry", "startled", "looks away", "whispers", "points", "waves" };

        public const string NotYet = "(not in the game yet)";
        private const int Pace = 2; // ticks for a letter
        private const int Waits = 20, Least = 2, Most = 4; // ticks before the key chooses, for who pressed it only to read on; and so many answers

        /// <summary>The moments of this game, in the order of the file, and what is wrong with the file, in sentences.</summary>
        public static readonly IReadOnlyList<Moment> Moments;
        public static readonly IReadOnlyList<string> Faults;

        /// <summary>Is anything asked in this game?</summary>
        public static bool Questions { get; }

        private int _moment, _line, _since; // _moment: 0 while nobody talks, 1 is the first of the file
        private bool _held;
        private int _mark, _way, _asked; // while one is asked: the answer that is marked, the arrow that is still down, and for how long
        private int _from; // what one has answered since this moment began
        private readonly List<(int Moment, int Line, int Pick)> _said = new List<(int, int, int)>(); // all that one has answered

        static Talk()
        {
            using Stream file = typeof(Talk).Assembly.GetManifestResourceStream("Text/Talk");
            using StreamReader reader = file == null ? null : new StreamReader(file);
            Moments = Read(reader == null ? "" : reader.ReadToEnd(), out List<string> faults);
            Faults = faults;
            foreach (Moment one in Moments) Questions |= one.Lines.Exists(line => line.Choices.Count > 0);
        }

        public static List<Moment> Read(string text, out List<string> faults)
        {
            List<Moment> found = new List<Moment>();
            faults = new List<string>();
            List<(int In, int Line, int Pick)> open = new List<(int, int, int)>(); // the answers below which a line may stand that is set in
            string[] rows = text.Split('\n');
            for (int row = 1; row <= rows.Length; row++)
            {
                string line = rows[row - 1].Trim(), at = "line " + row + ": ";
                int colon = line.IndexOf(':'), setIn = SetIn(rows[row - 1]);
                if (line.StartsWith("## ", StringComparison.Ordinal))
                {
                    string name = line.Substring(3).Trim();
                    if (found.Exists(one => one.Name == name)) faults.Add(at + "two moments are called \"" + name + "\"");
                    found.Add(new Moment { Name = name, Row = row });
                    open.Clear();
                    continue;
                }
                if (line.StartsWith("##", StringComparison.Ordinal)) { faults.Add(at + "this is no heading: \"" + line + "\". It has to be \"## The name of the moment\""); continue; }
                if (found.Count == 0 || line == "") continue;
                if (line == NotYet) { found[found.Count - 1].Yet = false; continue; }
                List<Line> lines = found[found.Count - 1].Lines;
                int beside = -1; // the line that the answer above this one belongs to
                while (open.Count > 0 && open[open.Count - 1].In >= setIn)
                {
                    beside = open[open.Count - 1].In == setIn ? open[open.Count - 1].Line : -1;
                    open.RemoveAt(open.Count - 1);
                }
                (int _, int under, int pick) = open.Count > 0 ? open[open.Count - 1] : (0, -1, 0);
                if (line[0] == '>' || line[0] == '\uff1e')
                {
                    if (beside < 0 && under == lines.Count - 1 && under >= 0) { beside = under; open.RemoveAt(open.Count - 1); } // a little further in, and nothing is said between them
                    int asks = beside >= 0 ? beside : lines.Count - 1;
                    string says = line.Substring(1).Replace('\uff3b', '[').Replace('\uff3d', ']').Trim(), name = "";
                    int cut = says.EndsWith("]", StringComparison.Ordinal) ? says.LastIndexOf('[') : -1;
                    if (cut >= 0) { name = says.Substring(cut + 1).TrimEnd(']').Trim(); says = says.Substring(0, cut).Trim(); }
                    if (asks < 0 || beside < 0 && lines[asks].Under != under) faults.Add(at + "nobody has asked anything before this answer: \"" + line + "\". Above it stands the line that asks, \"Name: words\"");
                    else if (says == "" || cut >= 0 && name == "") faults.Add(at + "this answer says nothing: \"" + line + "\". It has to be \"> words\" or \"> words [a name for it]\"");
                    else if (says[0] == '[') faults.Add(at + "an answer is there for everybody: \"" + line + "\". A name for it stands behind its words: \"> words [a name for it]\"");
                    else if (lines[asks].Choices.Count == Most) faults.Add(at + "this is one answer too many: \"" + line + "\". There is room for two to four");
                    else
                    {
                        if (says.IndexOf('[') >= 0 || says.IndexOf(']') >= 0) faults.Add(at + "the name of this answer is not whole, or not at its end: \"" + line + "\". It has to be \"> words [a name for it]\"");
                        if (name == "") name = says;
                        if (lines[asks].Choices.Exists(one => one.Name == name || one.Says == says)) faults.Add(at + "two answers to one line are the same: \"" + line + "\"");
                        lines[asks].Choices.Add(new Choice(says, name));
                        open.Add((setIn, asks, lines[asks].Choices.Count - 1));
                    }
                    continue;
                }
                string only = "";
                bool not = false;
                if (line[0] == '[' || line[0] == '\uff3b')
                {
                    int ends = line.IndexOfAny(new[] { ']', '\uff3d' });
                    only = ends < 0 ? "" : line.Substring(1, ends - 1).Trim();
                    if (not = only.StartsWith("not ", StringComparison.Ordinal)) only = only.Substring(4).Trim();
                    if (only == "") { faults.Add(at + "it does not say when this is said: \"" + line + "\". It has to be \"[what one has answered] Name: words\""); continue; }
                    line = line.Substring(ends + 1).Trim();
                    colon = line.IndexOf(':');
                }
                if (colon < 1 || colon == line.Length - 1) { faults.Add(at + "nobody says this, or it says nothing: \"" + line + "\". It has to be \"Name: words\", or \"> words\" for an answer"); continue; }
                if (line.IndexOf('[', 0, colon) >= 0) { faults.Add(at + "when this is said stands in front of the name: \"" + line + "\". It has to be \"[what one has answered] Name: words\""); continue; }
                string who = line.Substring(0, colon).Replace('（', '(').Replace('）', ')').Trim(), how = ""; // as a Japanese or Chinese keyboard writes them
                int opens = who.IndexOf('(');
                if (opens >= 0)
                {
                    how = who.Substring(opens + 1).TrimEnd(')', ' ').Trim().ToLowerInvariant();
                    if (opens == 0 || !who.EndsWith(")", StringComparison.Ordinal) || !((IList<string>)Ways).Contains(how))
                    {
                        faults.Add(at + "nobody can say it like this: \"" + line + "\". It has to be \"Name (" + Ways[0] + "): words\", and the ways are " + string.Join(", ", Ways));
                        how = ""; // the game goes on, and shows nothing
                    }
                    who = who.Substring(0, opens).Trim();
                }
                lines.Add(new Line(who, line.Substring(colon + 1).Trim(), how, only, not, under, pick, row));
            }
            if (found.Count == 0 && text.Trim() != "") faults.Add("there is no moment in it. Each begins with a heading: \"## The name of the moment\"");
            foreach (Moment one in found)
            {
                if (one.Lines.Count == 0) faults.Add("line " + one.Row + ": nothing is said below \"" + one.Name + "\"");
                foreach (Line line in one.Lines)
                {
                    if (line.Choices.Count > 0 && line.Choices.Count < Least) faults.Add("line " + line.Row + ": there is only one answer to \"" + line.Says + "\". It needs two to four, and what is said after one of them is set in below it");
                    if (line.Only != "" && Amiss(found, line.Only) is string wrong) faults.Add("line " + line.Row + ": " + wrong);
                }
            }
            return found;
        }

        private static int SetIn(string line)
        {
            int far = 0;
            foreach (char c in line) if (c == ' ') far++; else if (c == '\t') far += 4; else break;
            return far;
        }

        /// <summary>What is wrong with this name of an answer, or null. Two with the same words, such as "Yes.", need names of their own before anybody can ask for one.</summary>
        private static string Amiss(IReadOnlyList<Moment> moments, string name)
        {
            List<string> all = new List<string>();
            int named = 0, words = 0;
            foreach (Moment one in moments)
                foreach (Line line in one.Lines)
                    foreach (Choice choice in line.Choices)
                    {
                        all.Add(choice.Name);
                        if (choice.Name == name && choice.Says != name) named++; else if (choice.Says == name) words++;
                    }
            if (named + words == 0) return "no answer is called \"" + name + "\"" + (all.Count == 0 ? ", for nobody is asked anything" : ". There are: " + string.Join(" / ", all));
            return words > 1 || words == 1 && named > 0 ? "more than one answer is \"" + name + "\". Give each a name behind its words: \"> " + name + " [a name for it]\"" : null;
        }

        /// <summary>Does somebody talk now?</summary>
        public bool On { get { return _moment > 0; } }
        /// <summary>The heading of the moment that is on, who speaks, the whole line, and how it is said (one of Ways): "" while nobody talks.</summary>
        public string Now { get { return On ? Moments[_moment - 1].Name : ""; } }
        public string Who { get { return On ? Moments[_moment - 1].Lines[_line].Who : ""; } }
        public string Says { get { return On ? Moments[_moment - 1].Lines[_line].Says : ""; } }
        public string How { get { return On ? Moments[_moment - 1].Lines[_line].How : ""; } }
        /// <summary>How many letters of the line are there by now.</summary>
        public int Letters { get { return Math.Min(Says.Length, _since / Pace); } }

        /// <summary>What one can answer now, when the line that asks is whole; else there is nothing in it. Mark: the one that is marked, 0 is the first.</summary>
        public IReadOnlyList<Choice> Choices { get { return Asks > 0 ? Moments[_moment - 1].Lines[_line].Choices : Array.Empty<Choice>(); } }
        /// <summary>How many answers there are to choose from now: 0 while nobody asks. The stand-in chooses with the command "choose", 1 to Asks.</summary>
        public int Asks { get { return On && _since >= Says.Length * Pace ? Moments[_moment - 1].Lines[_line].Choices.Count : 0; } }
        public int Mark { get { return _mark; } }

        /// <summary>Has one answered this, by its name or its words? When one was asked the same again, the last answer counts.</summary>
        public bool Chose(string answer)
        {
            if (Amiss(Moments, answer) is string wrong) throw new ArgumentException("Assets/Talk.txt: " + wrong);
            return Has(answer);
        }

        private bool Has(string answer)
        {
            for (int i = 0; i < _said.Count; i++)
            {
                Choice one = Of(_said[i]);
                if ((one.Name == answer || one.Says == answer) && Last(_said[i].Moment, _said[i].Line) == _said[i].Pick) return true;
            }
            return false;
        }

        private int Last(int moment, int line, int from = 0)
        {
            for (int i = _said.Count - 1; i >= from; i--) if (_said[i].Moment == moment && _said[i].Line == line) return _said[i].Pick;
            return -1;
        }

        private static Choice Of((int Moment, int Line, int Pick) one) { return Moments[one.Moment].Lines[one.Line].Choices[one.Pick]; }

        /// <summary>So many times one has answered something, and each of them: who asked, what, and what one said. The journal keeps them (Journal.cs).</summary>
        public int Answers { get { return _said.Count; } }
        public (string Who, string Asked, string Said) Answer(int i)
        {
            Line line = Moments[_said[i].Moment].Lines[_said[i].Line];
            return (line.Who, line.Says, Of(_said[i]).Says);
        }

        /// <summary>In the rules, once: this moment of Assets/Talk.txt begins, named by its heading.</summary>
        public void Begin(string moment)
        {
            int at = 0;
            while (at < Moments.Count && Moments[at].Name != moment) at++;
            if (at == Moments.Count || Moments[at].Lines.Count == 0)
                throw new ArgumentException("Assets/Talk.txt says nothing below \"## " + moment + "\"");
            _moment = at + 1;
            _from = _said.Count;
            _held = true; // the key that began it may still be down
            Go(0);
        }

        /// <summary>To this line, or the next that is said here: some are only for who has answered something else.</summary>
        private void Go(int line)
        {
            _since = 0;
            for (_line = line; _line < Moments[_moment - 1].Lines.Count; _line++) if (IsSaid(_line)) return;
            End();
        }

        private bool IsSaid(int at)
        {
            Line line = Moments[_moment - 1].Lines[at];
            return (line.Only == "" || Has(line.Only) != line.Not) && (line.Under < 0 || Last(_moment - 1, line.Under, _from) == line.Pick);
        }

        /// <summary>One tick, with all that came from the keys, the mouse or a recording. True while somebody talks, also in the tick in which the last line goes.</summary>
        public bool Step(IReadOnlyList<Command> commands)
        {
            bool key = false;
            int way = 0, over = 0, choose = 0;
            foreach (Command one in commands)
            {
                key |= (one.Action == "act" || one.Action == "again" || one.Action == "click" && Asks == 0) && one.Value != 0;
                if (one.Action == "y") way = Math.Sign(one.Value); else if (one.Action == "over") over = one.Value; else if (one.Action == "choose") choose = one.Value;
            }
            return Step(key, way, over, choose);
        }

        /// <summary>One tick. True while somebody talks, also in the tick in which the last line goes.</summary>
        public bool Step(bool key) { return Step(key, 0, 0, 0); }

        private bool Step(bool key, int way, int over, int choose)
        {
            if (!On) return false;
            bool pressed = key && !_held;
            _held = key;
            if (Asks > 0)
            {
                _asked = Math.Min(_asked + 1, Waits);
                if (way != 0 && _way == 0) _mark = (_mark + way + Asks) % Asks;
                _way = way;
                if (over > 0 && over <= Asks) _mark = over - 1;
                if (choose > 0 && choose <= Asks) Take(choose - 1);
                else if (pressed && _asked == Waits) Take(_mark);
                return true;
            }
            int whole = Says.Length * Pace;
            if (!pressed) _since = Math.Min(_since + 1, whole);
            else if (_since < whole) _since = whole;
            else Go(_line + 1);
            (_mark, _way, _asked) = (0, 1, 0); // an arrow that one has walked with marks nothing until it was let go
            return true;
        }

        private void Take(int pick)
        {
            _said.Add((_moment - 1, _line, pick));
            Go(_line + 1);
        }

        public void End() { _moment = _line = _since = 0; _held = false; }

        public void Write(StateWriter w)
        {
            w.Str("talk.moment", Now); w.Int("talk.line", _line); w.Int("talk.since", _since); w.Bool("talk.held", _held);
            if (Asks > 0) { w.Int("talk.asks", Asks); w.Int("talk.mark", _mark + 1); w.Int("talk.way", _way); w.Int("talk.asked", _asked); }
            if (On && _from > 0) w.Int("talk.from", _from);
            for (int i = 0; i < _said.Count; i++) w.Str("talk.said" + (i + 1), Moments[_said[i].Moment].Name + ": " + Of(_said[i]).Name);
        }
    }
}
