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
// The ways: glad, sad, angry, startled, looks away, whispers, points, waves. In the rules:
//   public readonly Talk Talk = new Talk();
//   if (Talk.Step(act)) return;                          in each tick: while somebody talks nothing else goes on. act: is the key down?
//   Talk.Begin("The badger waits at the gate");          by its heading; which moment comes when, the rules decide and remember
//   Talk.Write(w);                                       in Write, and in Start:  Talk.End();
// What begins a talk, or anything else behind it, takes "again", which comes once for each press: "act" stays for as long as the key is down, so the
// key that ends the talk would begin it anew.
// The key shows the whole line when its letters are still coming, and else the next line. The view:  Words.Talk(g.Talk.Who, g.Talk.Says, g.Talk.Letters, how: g.Talk.How);
// and in three dimensions _badger.Says(g.Talk, "Badger"); in each Live: the figure talks and shows how.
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
            public readonly List<Line> Lines = new List<Line>();
        }

        /// <summary>Who says it, the words, and how: one of Ways, or "".</summary>
        public readonly struct Line
        {
            public readonly string Who, Says, How;
            public Line(string who, string says, string how) { Who = who; Says = says; How = how; }
            public void Deconstruct(out string who, out string says) { who = Who; says = Says; }
        }

        /// <summary>How something can be said. Figures show it (Kit/Folk.cs), and so does Art/talk-badger-sad.svg beside the words.</summary>
        public static readonly IReadOnlyList<string> Ways = new[] { "glad", "sad", "angry", "startled", "looks away", "whispers", "points", "waves" };

        public const string NotYet = "(not in the game yet)";
        private const int Pace = 2; // ticks for a letter

        /// <summary>The moments of this game, in the order of the file, and what is wrong with the file, in sentences.</summary>
        public static readonly IReadOnlyList<Moment> Moments;
        public static readonly IReadOnlyList<string> Faults;

        private int _moment, _line, _since; // _moment: 0 while nobody talks, 1 is the first of the file
        private bool _held;

        static Talk()
        {
            using Stream file = typeof(Talk).Assembly.GetManifestResourceStream("Text/Talk");
            using StreamReader reader = file == null ? null : new StreamReader(file);
            Moments = Read(reader == null ? "" : reader.ReadToEnd(), out List<string> faults);
            Faults = faults;
        }

        public static List<Moment> Read(string text, out List<string> faults)
        {
            List<Moment> found = new List<Moment>();
            faults = new List<string>();
            foreach (string each in text.Split('\n'))
            {
                string line = each.Trim();
                int colon = line.IndexOf(':');
                if (line.StartsWith("## ", StringComparison.Ordinal))
                {
                    string name = line.Substring(3).Trim();
                    if (found.Exists(one => one.Name == name)) faults.Add("two moments are called \"" + name + "\"");
                    found.Add(new Moment { Name = name });
                }
                else if (line.StartsWith("##", StringComparison.Ordinal)) faults.Add("this is no heading: \"" + line + "\". It has to be \"## The name of the moment\"");
                else if (found.Count == 0 || line == "") continue;
                else if (line == NotYet) found[found.Count - 1].Yet = false;
                else if (colon < 1 || colon == line.Length - 1) faults.Add("nobody says this, or it says nothing: \"" + line + "\". It has to be \"Name: words\"");
                else
                {
                    string who = line.Substring(0, colon).Replace('（', '(').Replace('）', ')').Trim(), how = ""; // as a Japanese or Chinese keyboard writes them
                    int open = who.IndexOf('(');
                    if (open >= 0)
                    {
                        how = who.Substring(open + 1).TrimEnd(')', ' ').Trim().ToLowerInvariant();
                        if (open == 0 || !who.EndsWith(")", StringComparison.Ordinal) || !((IList<string>)Ways).Contains(how))
                        {
                            faults.Add("nobody can say it like this: \"" + line + "\". It has to be \"Name (" + Ways[0] + "): words\", and the ways are " + string.Join(", ", Ways));
                            how = ""; // the game goes on, and shows nothing
                        }
                        who = who.Substring(0, open).Trim();
                    }
                    found[found.Count - 1].Lines.Add(new Line(who, line.Substring(colon + 1).Trim(), how));
                }
            }
            if (found.Count == 0 && text.Trim() != "") faults.Add("there is no moment in it. Each begins with a heading: \"## The name of the moment\"");
            foreach (Moment one in found) if (one.Lines.Count == 0) faults.Add("nothing is said below \"" + one.Name + "\"");
            return found;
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

        /// <summary>In the rules, once: this moment of Assets/Talk.txt begins, named by its heading.</summary>
        public void Begin(string moment)
        {
            int at = 0;
            while (at < Moments.Count && Moments[at].Name != moment) at++;
            if (at == Moments.Count || Moments[at].Lines.Count == 0)
                throw new ArgumentException("Assets/Talk.txt says nothing below \"## " + moment + "\"");
            _moment = at + 1;
            _line = _since = 0;
            _held = true; // the key that began it may still be down
        }

        /// <summary>One tick. True while somebody talks, also in the tick in which the last line goes.</summary>
        public bool Step(bool key)
        {
            if (!On) return false;
            bool pressed = key && !_held;
            _held = key;
            int whole = Says.Length * Pace;
            if (!pressed) _since = Math.Min(_since + 1, whole);
            else if (_since < whole) _since = whole;
            else if (_line + 1 < Moments[_moment - 1].Lines.Count) { _line++; _since = 0; }
            else End();
            return true;
        }

        public void End() { _moment = _line = _since = 0; _held = false; }

        public void Write(StateWriter w)
        {
            w.Str("talk.moment", Now); w.Int("talk.line", _line); w.Int("talk.since", _since); w.Bool("talk.held", _held);
        }
    }
}
