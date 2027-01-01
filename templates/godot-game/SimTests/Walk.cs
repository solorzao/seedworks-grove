// Controls: C21 (a tape is what happened), C9 (determinism).
// Somebody's way through the game, written down in a few lines and played by the rules themselves. It gives an ordinary tape, the tick
// of each moment that it marks, and what the state was then. It stays right when a speed changes, and a tape of keys does not.
//   python tools/godot_run.py picture <game> --walk <file.txt>                          with a picture of each mark
//   dotnet run --project SimTests -- --play=<file.json> --walk=<file.txt>               without pictures, in a second
// What lies in tests/walks/ is walked with every run of the tests: each has to come to its end.
//
//   seed 3                                  only as the first line; else it is 1
//   x to 560000                             holds x 1 or x -1 and lets go where `x` comes to stand nearest to that. `z to 23000`: finds the key for z
//   tilt_x to ball.x 500                    the same, with this key
//   go to -17 -23                           round all that stands in the way, in a land or on a field. In metres, or units of the picture
//   go to lamp                              the same, when the state has lamp.x and lamp.z (or lamp_x, and y for z)
//   x 1 until x >= 560000                   holds it until that is true. Also: for 30
//   x 1, y -1 until found = 2 and y < 10    two at once
//   again                                   presses it once. Another value: hop 3
//   again each 50 until talk = 0            waits 50 ticks, presses, and so on. With `mark hello` behind it: a mark before each press
//   choose 2                                the second answer, when somebody asks (Assets/Talk.txt). Before it: again each 50 until asks > 0
//   choose It was the cat.                  the same by its words, or by the name that stands behind it there
//   open the journal                        and: turn the page, turn the page back, close the journal (Assets/Sim/Journal.cs)
//   hop so that row = 2 after 30            presses it at the first moment from which, 30 ticks later, that is true: onto what moves, over a gap
//   wait 20                                 or: wait until shone = 25
//   mark the lamp burns                     this moment, by a name
//   mark film                               here begin the ten seconds that the person's page shows as the film of the game: a second before what counts
//   point at star                           the mouse, to star.x and star.y in the state, in a game that shows all of its field at once.
//                                           Or: point at 480 270. Then `click`
//   3 times:                                the lines below it that are set in, once more and once more
//     hop                                   or `until caught = 20:`, which looks after each time. None of these in another
//     wait 30
//
// An action is one of the game's commands, a name one that its Write gives to the state, and # begins a remark. = != < <= > >= compare a
// name with a number or with another name; `grows`, `falls` and `changes` compare it with what it was when the line began. `talk` is 0 while
// nobody talks, and not 0 while somebody does (Assets/Sim/Talk.cs), and `asks` how many answers there are to choose from, 0 while nobody asks.
// `again` chooses the first of them, so what is to be said stands in the walk.
// After 3600 ticks, a minute, an `until` or a `to` has failed; `within 9000` behind it gives it longer. What has gone from the state, such as a ship
// that has sunk, is not true of anything until it is back. A walk is at most 36000 ticks long and has at most 40 marks.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using Game.Sim;

namespace SimTests
{
    public sealed class Walk
    {
        private const int Longest = 3600, Tries = 20, Still = 5, Coasts = 300, Stuck = 120, Waits = 600; // ticks
        private const int Most = 36000, MostMarks = 40, Times = 300; // ten minutes, what somebody still looks at, and no walk without an end
        private const int Few = 12;                          // so many changes of a value are seldom, and so many names stand in a list
        private const int Written = 30;                      // ticks: so soon nobody has read what is said
        private static readonly string[] Says = { "talk", "line", "talk.moment", "talk.line" }; // the kit's Talk, and as older games call it
        private const int Rests = 60;                        // ticks: what changes each second or more often is a clock, or somebody who walks

        public readonly Tape Tape = new Tape();
        public readonly List<KeyValuePair<int, string>> Marks = new List<KeyValuePair<int, string>>();
        public readonly List<string> Said = new List<string>();
        public string Problem;                               // the line that failed and why, or null

        private readonly World _world;
        private readonly Watch _watch;
        private Dictionary<string, string> _before;          // the state at the mark before
        private int _marked;                                 // and its tick

        /// <summary>A line that cannot be done now. Of: the name that it is about, when the state does not have that.</summary>
        private class Stopped : Exception { public string Of; public Stopped(string why) : base(why) { } }
        /// <summary>A line that is wrong in itself, or a walk that may not go on.</summary>
        private sealed class Wrong : Stopped { public Wrong(string why) : base(why) { } }

        /// <summary>Walks at once. It ends at the first line that fails.</summary>
        public Walk(string text, int seed, Tuning tuning)
        {
            string[] lines = text.Replace("\r", "").Replace("\t", "    ").Split('\n').Select(line => line.Split('#')[0].TrimEnd()).ToArray();
            int first = Array.FindIndex(lines, line => line != "");
            string[] begins = first < 0 ? new string[0] : Words(lines[first]);
            if (begins.Length == 2 && begins[0] == "seed" && int.TryParse(begins[1], NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out int own))
            {
                seed = own;
                lines[first] = "";
            }
            Tape.Seed = seed;
            Tape.Tuning = tuning;
            _world = GameFactory.CreateWorld(seed, tuning);
            _watch = new Watch(_world);
            _before = _watch.Kept();
            int at = 0, time = 0;
            try
            {
                for (; at < lines.Length; at++)
                    if (IsHead(lines[at])) Again(lines, ref at, ref time);
                    else if (lines[at] != "") Do(lines[at].Trim());
                if (Tape.Ticks == 0) Problem = "nobody does anything in it";
            }
            catch (Stopped ex)
            {
                Problem = "line " + (at + 1) + " `" + lines[at].Trim() + "`" + (time > 1 ? ", time " + time : "") + ", tick " + _world.Tick + ": " + ex.Message;
                if (_world.Tick > 0) Mark("it stopped here", true);
                Problem += ". The state then: " + string.Join(" ", _watch.State.Take(60).Select(Shown));
            }
            foreach (string action in Tape.Entries.Select(entry => entry.Command.Action).Distinct())
                if (ChangesNothing(action)) Said.Add("NOTE `" + action + "` changed nothing in all of this walk. The rules pass over an action that they do not know");
        }

        /// <summary>Walks the file, writes the tape, also when it came to no end, and says all of it. Returns the exit code.</summary>
        public static int Play(string walk, string tape, int seed, Tuning tuning)
        {
            Walk its = new Walk(File.ReadAllText(walk, Encoding.UTF8), seed, tuning);
            if (its.Tape.Ticks > 0)
            {
                Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(tape)));
                its.Tape.Save(tape);
                Console.WriteLine("WALKED seed=" + its.Tape.Seed + " ticks=" + its.Tape.Ticks + " hash=" + its._world.StateHash());
            }
            foreach (string line in its.Said) Console.WriteLine(line);
            if (its.Problem == null) return 0;
            Console.Error.WriteLine("ERROR: " + its.Problem);
            return 1;
        }

        /// <summary>When each thing in the state became another, of those that do so seldom: for a tape that is there already.</summary>
        public static IEnumerable<string> Changes(Tape tape)
        {
            World world = GameFactory.CreateWorld(tape.Seed, tape.Tuning);
            Watch watch = new Watch(world);
            ILookup<int, Command> doing = tape.Entries.ToLookup(entry => entry.Tick, entry => entry.Command);
            while (world.Tick < tape.Ticks)
            {
                world.Step(doing[world.Tick].ToList());
                watch.Look();
            }
            return watch.Changes();
        }

        private Walk(World world)
        {
            _world = world;
            _watch = new Watch(world);
        }

        /// <summary>When one comes to each moment of a story: after which tick of each recording its condition is true for the first time, such as `stage = 3 and lamp = 1`.
        /// given: a word, a file with a condition in each line, and the recordings. It says "COMES recording condition tick", "SAID recording condition tick" when
        /// somebody says the next thing soon after that, for a picture is to show words that are written to their end, and "WRONG condition why" of one that cannot be understood.</summary>
        public static int Comes(string[] given)
        {
            string[] wanted = File.ReadAllLines(given[1], Encoding.UTF8);
            string[] why = new string[wanted.Length];
            bool[] understood = new bool[wanted.Length];
            for (int n = 2; n < given.Length; n++)
            {
                Tape tape = Tape.Load(given[n]);
                World world = GameFactory.CreateWorld(tape.Seed, tape.Tuning);
                Walk its = new Walk(world);
                ILookup<int, Command> doing = tape.Entries.ToLookup(entry => entry.Tick, entry => entry.Command);
                End[] ends = new End[wanted.Length];
                int[] knew = new int[wanted.Length];                   // so many names the state had when it was not understood: with a new one it is tried again
                List<int> open = Enumerable.Range(0, wanted.Length).ToList();
                List<(int One, int Tick, string Says)> after = new List<(int, int, string)>();
                while (true)
                {
                    foreach (int one in open.ToArray())
                    {
                        if (knew[one] == its._watch.Names.Count) continue;
                        try
                        {
                            ends[one] = ends[one] ?? new End(its, Words("until " + wanted[one]));
                            bool now = ends[one].True(its._watch.State);
                            understood[one] = true;
                            if (!now) continue;
                            Console.WriteLine("COMES " + (n - 2) + " " + one + " " + world.Tick);
                            open.Remove(one);
                            after.Add((one, world.Tick + Written, null));
                        }
                        catch (Stopped ex)
                        {
                            why[one] = ex.Message;
                            knew[one] = its._watch.Names.Count;
                            if (ex is Wrong) open.Remove(one);
                        }
                    }
                    if (world.Tick >= tape.Ticks || open.Count == 0 && after.Count == 0) break;
                    world.Step(doing[world.Tick].ToList());
                    its._watch.Look();
                    string says = string.Join(" ", its._watch.State.Where(one => Array.IndexOf(Says, one.Key) >= 0).Select(Shown));
                    for (int i = after.Count - 1; i >= 0; i--)
                    {
                        if (world.Tick < after[i].Tick) continue;
                        if (world.Tick == after[i].Tick) { after[i] = (after[i].One, after[i].Tick, says); continue; }
                        if (says == after[i].Says && world.Tick < after[i].Tick + Coasts) continue;
                        if (says != after[i].Says) Console.WriteLine("SAID " + (n - 2) + " " + after[i].One + " " + world.Tick);
                        after.RemoveAt(i);
                    }
                }
            }
            for (int one = 0; one < wanted.Length; one++) if (!understood[one] && why[one] != null) Console.WriteLine("WRONG " + one + " " + why[one]);
            return 0;
        }

        // ------------------------------------------------------------ a line
        private void Do(string line)
        {
            string[] words = Words(line);
            int within = Longest;
            if (words.Length > 4 && words[words.Length - 2] == "within" && words[1] == "to") // behind an `until` it belongs to that
            {
                within = Whole(words[words.Length - 1]);
                words = words.Take(words.Length - 2).ToArray();
            }
            if (words[0] == "choose" && words.Length > 1) { Choose(line.Substring(6).Trim()); return; }
            if (words.Contains("journal") && words.Length == 3 && words[1] == "the" || line.StartsWith("turn the page", StringComparison.Ordinal)) { Read(line); return; }
            int each = Array.IndexOf(words, "each"), ends = Array.FindIndex(words, word => word == "for" || word == "until");
            if (words[0] == "mark" && words.Length > 1) Mark(line.Substring(4).Trim());
            else if (words[0] == "wait" && words.Length == 2) Hold(new List<Command>(), new End(this, new[] { "for", words[1] }));
            else if (words[0] == "wait" && ends == 1) Hold(new List<Command>(), new End(this, words.Skip(1).ToArray()));
            else if (words[0] == "mark" || words[0] == "wait" || words[0] == "seed") throw NotAWalk();
            else if (words[0] == "go" && words.Length > 2 && words.Length < 5 && words[1] == "to") GoTo(words.Skip(2).ToArray(), within);
            else if (words[0] == "point" && words.Length > 2 && words.Length < 5 && words[1] == "at") Point(words.Skip(2).ToArray());
            else if (words.Length == 3 && words[1] == "to")
            {
                if (_watch.State.All(one => one.Key != words[0])) throw new Stopped("the state has no `" + words[0] + "`. So say what it moves: `" + words[0] + " to <name> " + words[2] + "`, with one of " + Names(_watch.State)) { Of = words[0] };
                To(words[0], words[0], words[2], within);
            }
            else if (words.Length == 4 && words[1] == "to") To(words[0], words[2], words[3], within);
            else if (words.Length > 5 && Array.IndexOf(words, "so") > 0 && words[Array.IndexOf(words, "so") + 1] == "that" && words[words.Length - 2] == "after")
            {
                int so = Array.IndexOf(words, "so");
                SoThat(Commands(words.Take(so)), new End(this, new[] { "until" }.Concat(words.Skip(so + 2).Take(words.Length - so - 4)).ToArray()), Whole(words[words.Length - 1]));
            }
            else if (each > 0 && ends == each + 2)
            {
                int mark = Array.IndexOf(words, "mark", ends);
                string name = mark < 0 ? null : string.Join(" ", words.Skip(mark + 1));
                Each(Commands(words.Take(each)), Whole(words[each + 1]), new End(this, words.Skip(ends).Take((mark < 0 ? words.Length : mark) - ends).ToArray()), name);
            }
            else if (ends > 0) Hold(Commands(words.Take(ends)), new End(this, words.Skip(ends).ToArray()));
            else Step(Commands(words));
        }

        /// <summary>An answer, by its number, its name or its words.</summary>
        private void Choose(string what)
        {
            bool number = int.TryParse(what, NumberStyles.None, CultureInfo.InvariantCulture, out int pick);
            int asks = (int)Number("asks");
            if (asks == 0) throw new Stopped("nobody asks anything now. So this comes before it: `again each 50 until asks > 0`");
            List<(string Name, string Says)> answers = Answers(_world.Sim);
            if (!number) pick = 1 + answers.FindIndex(one => one.Name == what || one.Says == what);
            if (pick < 1 || pick > asks) throw new Stopped("there are " + asks + " answers" + (answers.Count == 0 ? "" : ": " + string.Join(" / ", answers.Select(one => one.Name))));
            Step(new List<Command> { new Command(1, "choose", pick) });
        }

        /// <summary>What one can answer now. It goes by the names of the kit's Talk alone: a game that began before people could be answered, or before there was
        /// a Talk, is walked and played with this file, too.</summary>
        private static List<(string Name, string Says)> Answers(ISimulation sim)
        {
            Type talks = typeof(World).Assembly.GetType("Game.Sim.Talk");
            object talk = sim.GetType().GetFields().Where(field => field.FieldType == talks).Select(field => field.GetValue(sim))
                .Concat(sim.GetType().GetProperties().Where(its => its.PropertyType == talks && its.GetIndexParameters().Length == 0).Select(its => its.GetValue(sim))).FirstOrDefault(its => its != null);
            System.Collections.IEnumerable all = talks?.GetProperty("Choices")?.GetValue(talk) as System.Collections.IEnumerable;
            return talk == null || all == null ? new List<(string Name, string Says)>()
                : all.Cast<object>().Select(one => ((string)one.GetType().GetField("Name").GetValue(one), (string)one.GetType().GetField("Says").GetValue(one))).ToList();
        }

        private void Read(string line)
        {
            if (!_watch.Knows("journal.open")) throw new Stopped("this game has no journal: no `Journal.Write(w)` stands in its Write");
            bool open = Number("journal.open") != 0;
            if (line == "open the journal" || line == "close the journal")
            {
                if (open == (line[0] == 'o')) throw new Stopped(open ? "it is open already" : "it is not open");
                Step(new List<Command> { new Command(1, "journal", 1) });
                if (Number("journal.open") != 0 == open) throw new Stopped("it does not open" + (Talking(_watch.State) ? ", for somebody talks: `again each 50 until talk = 0` comes before it" : ""));
                return;
            }
            if (line != "turn the page" && line != "turn the page back") throw NotAWalk();
            if (!open) throw new Stopped("it is not open: `open the journal` comes before it");
            long page = Number("journal.page");
            Step(new List<Command> { new Command(1, "turn", line.EndsWith("back", StringComparison.Ordinal) ? -1 : 1) });
            if (Number("journal.page") == page) throw new Stopped("there is no further page");
        }

        private static bool IsHead(string line) { return line.EndsWith(":", StringComparison.Ordinal) && Words(line)[0] != "mark"; }

        /// <summary>"3 times:" or "until caught = 20:", and the lines below it that are set in. `at` comes to the last of them.</summary>
        private void Again(string[] lines, ref int at, ref int time)
        {
            string[] words = Words(lines[at].TrimEnd(':'));
            bool counts = words.Length == 2 && words[1] == "times";
            if (words.Length == 0 || !counts && words[0] != "until") throw new Stopped("with `:` at its end a line is `3 times:` or `until caught = 20:`");
            int head = at, most = counts ? Whole(words[0]) : 0, ends = at + 1;
            End end = counts ? null : new End(this, words, Most);
            while (ends < lines.Length && (lines[ends] == "" || SetIn(lines[ends]) > SetIn(lines[head]))) ends++;
            while (lines[ends - 1] == "") ends--;
            if (ends == head + 1) throw new Stopped("what is done again stands below it, each line set in by two spaces");
            for (time = 1; counts ? time <= most : !end.Reached(); time++)
            {
                int began = _world.Tick;
                try
                {
                    for (at = head + 1; at < ends; at++)
                        if (IsHead(lines[at])) throw new Wrong("it cannot stand in another one. So write its lines out");
                        else if (lines[at] != "") Do(lines[at].Trim());
                }
                catch (Stopped ex) when (!counts && !(ex is Wrong) && (ex.Of == null || _watch.Knows(ex.Of)) && end.True(_watch.State)) { break; } // the last star is caught, and there is none to walk to
                at = head;
                if (!counts && time == Times) throw new Stopped("it is still not so after " + Times + " times");
                if (_world.Tick == began) throw new Stopped("no time goes by in the lines below it, so this has no end");
            }
            at = ends - 1;
            time = 0;
        }

        private static int SetIn(string line) { return line.Length - line.TrimStart().Length; }

        private static string[] Words(string line) { return line.Replace(",", " , ").Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries); }

        private static Stopped NotAWalk()
        {
            return new Wrong("this is no line of a walk. Such are: `x to 560000`, `x 1 until found grows`, `again`, `again each 50 until talk = 0`, `go to -17 -23`, `go to lamp`, `wait 20`, `mark the lamp burns`, and `3 times:` above lines that are set in");
        }

        private static int Whole(string word)
        {
            if (!int.TryParse(word, NumberStyles.None, CultureInfo.InvariantCulture, out int ticks) || ticks < 1) throw new Wrong("`" + word + "` is no whole number from 1 on, such as `20`");
            if (ticks > Most) throw new Wrong(word + " ticks are too many: a walk is at most " + Most + " ticks long, ten minutes");
            return ticks;
        }

        /// <summary>"x 1, y -1", or "again", which is "again 1".</summary>
        private static List<Command> Commands(IEnumerable<string> words)
        {
            List<Command> found = new List<Command>();
            foreach (string one in string.Join(" ", words).Split(','))
            {
                string[] its = Words(one);
                int value = 1;
                if (its.Length == 0 || its.Length > 2 || its.Length == 2 && !int.TryParse(its[1], NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out value)) throw NotAWalk();
                found.Add(new Command(1, its[0], value));
            }
            return found;
        }

        // ------------------------------------------------------------ doing it
        private void Step(List<Command> doing)
        {
            if (_world.Tick >= Most) throw new Wrong("a walk is at most " + Most + " ticks long, ten minutes. Begin another one for what comes later");
            foreach (Command command in doing) Tape.Add(_world.Tick, command);
            _world.Step(doing);
            Tape.Ticks = _world.Tick;
            _watch.Look();
            string problem = _world.Sim.Validate();
            if (problem != null) throw new Wrong("the rules themselves say that something is wrong: " + problem);
        }

        private void Hold(List<Command> doing, End end)
        {
            while (!end.Reached()) Step(doing);
        }

        private void Each(List<Command> doing, int ticks, End end, string mark)
        {
            for (int n = 1; !end.Reached(); n++)
            {
                if (n % ticks == 0 && mark != null) Mark(mark);
                Step(n % ticks == 0 ? doing : new List<Command>());
            }
        }

        /// <summary>The rules try each of the next ticks, in a world of its own.</summary>
        private void SoThat(List<Command> doing, End end, int after)
        {
            for (int waits = 0; waits < Waits; waits++)
            {
                World world = Copy();
                for (int n = 0; n < waits; n++) world.Step();
                world.Step(doing);
                for (int n = 1; n < after; n++) world.Step();
                if (!end.True(Watch.Of(world))) continue;
                for (int n = 0; n < waits + after; n++) Step(n == waits ? doing : new List<Command>());
                return;
            }
            throw new Stopped("at none of the next " + Waits + " ticks does that come of it");
        }

        private void Mark(string name, bool last = false)
        {
            if (Marks.Count >= MostMarks && !last) throw new Wrong("a walk has at most " + MostMarks + " marks, and this would be one more");
            int twin = 1;
            string called = name;
            while (Marks.Any(mark => mark.Value == called)) called = name + " " + ++twin;
            Marks.Add(new KeyValuePair<int, string>(_world.Tick, called));
            // What changes seldom says most
            Said.Add("MARK " + _world.Tick + " " + called + " | " + string.Join(" ", _watch.State.Where(IsNews).OrderBy(one => _watch.Count(one.Key)).Take(Few).Select(Shown)));
            _before = _watch.Kept();
            _marked = _world.Tick;
        }

        /// <summary>Is it something else than at the mark before, and no clock that only went on?</summary>
        private bool IsNews(KeyValuePair<string, string> one)
        {
            if (!_before.TryGetValue(one.Key, out string was)) return true;
            return was != one.Value && !(long.TryParse(was, out long then) && long.TryParse(one.Value, out long now) && now - then == _world.Tick - _marked);
        }

        private static string Shown(KeyValuePair<string, string> one) { return one.Key + "=" + one.Value; }

        // ------------------------------------------------------------ to a place
        /// <summary>Nobody has to know how the game speeds up and slides: each way there is tried in a world of its own first.</summary>
        private void To(string action, string name, string where, int longest)
        {
            long from = Number(name), goal = Value(_watch.State, where);
            if (from == goal) return;
            int up = goal > from ? 1 : -1;
            long plus = After(action, 1, Tries, name), minus = After(action, -1, Tries, name);
            if (plus == minus)
            {
                string other = Key(name);
                if (other == null || other == action) throw new Stopped("neither `" + action + " 1` nor `" + action + " -1` moves " + name + ", which is " + from + Talks(action));
                if (action != name) throw new Stopped("`" + action + "` does not move " + name + ", and `" + other + "` does: `" + other + " to " + name + " " + where + "`");
                string said = "`" + other + "` is the key that moves " + name;
                if (!Said.Contains("NOTE " + said)) Said.Add("NOTE " + said);
                action = other;
                plus = After(action, 1, Tries, name);
                minus = After(action, -1, Tries, name);
            }
            int way = plus > minus ? up : -up;

            List<long> passed = new List<long> { from };    // where it is after so many ticks of holding
            World ahead = Copy();
            for (int since = 0; up * (goal - passed[passed.Count - 1]) > 0; )
            {
                ahead.Step(new[] { new Command(1, action, way) });
                passed.Add(Number(ahead, name));
                since = passed[passed.Count - 1] == passed[passed.Count - 2] ? since + 1 : 0;
                if (since < Stuck && passed.Count <= longest) continue;
                Hold(new List<Command> { new Command(1, action, way) }, new End(this, new[] { "for", (passed.Count - 1).ToString(CultureInfo.InvariantCulture) }));
                throw new Stopped(name + " came from " + from + " to " + Number(name) + " and not to " + goal + (since < Stuck ? " within " + longest + " ticks" : ": it has not moved for " + Stuck + " ticks"));
            }
            int least = 0, most = passed.Count - 1, best = 0, coasts = 0;
            long off = Math.Abs(goal - from);
            long creeps = passed.Skip(1).Select((at, n) => Math.Abs(at - passed[n])).Max() / 50; // whole numbers often leave a little speed for ever
            long slides = Rest(action, way, most, name, creeps, out _, out _) - passed[most];
            for (int held = passed.FindIndex(at => up * (at + slides - goal) >= 0); most - least > 1 || held >= 0; held = -1)
            {
                int hold = held >= 0 ? held : (least + most) / 2;
                long rest = Rest(action, way, hold, name, creeps, out int still, out bool over);
                if (!over && Math.Abs(rest - goal) < off) { off = Math.Abs(rest - goal); best = hold; coasts = still; }
                if (!over && up * (rest - goal) < 0) least = Math.Max(least, hold); else most = Math.Min(most, hold);
            }
            for (int n = 0; n < best + coasts; n++) Step(n < best ? new List<Command> { new Command(1, action, way) } : new List<Command>());
        }

        /// <summary>The key that moves it most, of those that this walk and every game have, or null.</summary>
        private string Key(string name)
        {
            return new[] { "x", "y", "move" }.Concat(Tape.Entries.Select(entry => entry.Command.Action)).Distinct()
                .Select(key => new KeyValuePair<string, long>(key, Math.Abs(After(key, 1, Tries, name) - After(key, -1, Tries, name))))
                .Where(one => one.Value > 0).OrderByDescending(one => one.Value).FirstOrDefault().Key;
        }

        /// <summary>Why nothing moves: somebody talks, or would begin to.</summary>
        private string Talks(string action)
        {
            const string Over = "`again each 50 until talk = 0`";
            if (Talking(_watch.State)) return ". Somebody talks now, so this comes first: " + Over;
            foreach (string key in new[] { action, "x", "y" })
            {
                World world = Copy();
                world.Step(new[] { new Command(1, key, 1) });
                if (Talking(Watch.Of(world))) return ". The first key begins a talk, so these come first: `" + key + " 1` and then " + Over;
            }
            return "";
        }

        private static bool Talking(List<KeyValuePair<string, string>> state) { return state.Any(one => one.Key == "talk" && one.Value != "0"); }

        private World Copy() { return Tape.Replay(); }

        private long After(string action, int value, int ticks, string name)
        {
            World world = Copy();
            for (int n = 0; n < ticks; n++) world.Step(new[] { new Command(1, action, value) });
            return Number(world, name);
        }

        /// <summary>Where it comes to stand when it is held for so many ticks and let go, and how long that takes. `over`: it fell or was thrown
        /// back instead, so that was too far, and this is how far it came.</summary>
        private long Rest(string action, int way, int held, string name, long creeps, out int coasts, out bool over)
        {
            World world = Copy();
            for (int n = 0; n < held; n++) world.Step(new[] { new Command(1, action, way) });
            long at = Number(world, name), came = Math.Sign(at - Number(name));
            int still = 0;
            over = false;
            for (coasts = 0; still < Still; coasts++)
            {
                if (coasts == Coasts) throw new Stopped(name + " does not come to stand when `" + action + "` is let go. So `" + action + " " + way + " until " + name + " >= ...` is the line here");
                world.Step();
                long now = Number(world, name);
                over = (now - at) * came < -creeps;
                if (over) return at;
                still = Math.Abs(now - at) <= creeps ? still + 1 : 0;
                at = now;
            }
            return at;
        }

        // ------------------------------------------------------------ round what stands in the way
        private const int Stride = 13, Turns = 6, Runs = 12; // ticks to go the length of a square, and until somebody may turn; so often the way is tried

        /// <summary>Nobody has to say what stands where: somebody goes there in a world of its own and learns what stops them. Then they go again from the
        /// beginning and round it, until nothing stops them any more. That is the way that is walked.</summary>
        private void GoTo(string[] where, int longest)
        {
            Who(out string x, out string z, out long[] right, out long[] down);
            int square = (int)Math.Max(1, Math.Max(Far(right[0], right[1]), Far(down[0], down[1])) * Stride / Tries); // so wide
            long near = square / 2, slides = Slides(x);
            HashSet<(int, int)> shut = new HashSet<(int, int)>();
            List<Command[]> best = null, its;
            for (int run = 0, known = -1; run < Runs && known != shut.Count; run++)
            {
                known = shut.Count;
                its = Go(where, longest, x, z, right, down, square, slides, ref near, shut);
                if (best == null || its.Count < best.Count) best = its;
            }
            if (best.Count > longest) throw new Stopped(string.Join(" ", where) + " is " + best.Count + " ticks away, so this is the line: `go to " + string.Join(" ", where) + " within " + best.Count + "`");
            foreach (Command[] doing in best) Step(doing.ToList());
        }

        private List<Command[]> Go(string[] where, int longest, string x, string z, long[] right, long[] down, int square, long slides, ref long near, HashSet<(int, int)> shut)
        {
            World world = Copy();
            List<Command[]> done = new List<Command[]>();
            List<(int, int)> way = null;
            (int, int) here = default;
            (long X, long Z) was = default;
            (long X, long Z) goal = default;
            long far = long.MaxValue;
            Dictionary<(int, int), int> spent = new Dictionary<(int, int), int>(); // ticks in each square: who slides to and fro is in none of them for long
            int still = 0;
            Command[] doing = null;
            Stopped Fails(string why)
            {
                foreach (Command[] one in done.Take(longest)) Step(one.ToList()); // so that the picture shows where
                return new Stopped(string.Join(" ", where) + " is not reached: " + x + " is " + Number(x) + " and " + z + " " + Number(z) + ". " + why);
            }
            while (true)
            {
                List<KeyValuePair<string, string>> state = Watch.Of(world);
                (long X, long Z) at = (Number(state, x), Number(state, z)), old = goal;
                try { goal = Goal(state, where, "z", "y"); }
                catch (Stopped) when (far <= square * 4) { return done; }       // it was there and is gone: somebody has taken it
                if (far <= square * 4 && Far(goal.X - old.X, goal.Z - old.Z) > square) return done; // and here the next one has its name
                (int, int) now = Square(at.X, at.Z, square), last = Square(goal.X, goal.Z, square);
                (long X, long Z) then = done.Count == 0 ? at : (at.X + (at.X - was.X) * slides, at.Z + (at.Z - was.Z) * slides); // where the keys let go
                far = Far(goal.X - then.X, goal.Z - then.Z);
                if (far <= near)
                {
                    for (int n = 0; n < slides * 2; n++) done.Add(new Command[0]);
                    return done;
                }
                still = done.Count > 0 && at == was ? still + 1 : 0;
                was = at;
                if (still >= Stuck && Talking(state)) throw Fails("On the way a talk begins. So write `until talk != 0:` with this line below it, set in, then `again each 50 until talk = 0`, and then this line once more");
                if (still >= Stuck) throw Fails("Nobody has moved for " + Stuck + " ticks" + Talks("x"));
                if (done.Count >= longest * 3L || done.Count >= Most) throw Fails("That was after " + longest + " ticks. `within " + longest * 2 + "` behind it gives it longer"); // to learn takes longer than to go
                spent[now] = spent.TryGetValue(now, out int so) ? so + 1 : 1;
                if (way == null || now != here) way = Way(now, last, shut);
                here = now;
                if (way != null && spent[now] > Stride * 3)
                {
                    (int, int) next = way.Count > 0 ? way[0] : last;
                    if (next == last) near = far + square / 4;      // what stands there itself lets nobody nearer
                    shut.Add(next);
                    spent[now] = 0;
                    way = Way(now, last, shut);
                }
                if (way == null) throw Fails("No way was found. Something may stand there or all round it: name a place beside it, or go first to one that lies on the way");
                if (slides > 0 || done.Count % Turns == 0)
                {
                    (long X, long Z) to = way.Count < 2 ? goal : ((long)way[0].Item1 * square, (long)way[0].Item2 * square);
                    doing = Towards(to.X - then.X, to.Z - then.Z, right, down);
                }
                world.Step(doing);
                done.Add(doing);
            }
        }

        /// <summary>The state's own names for where somebody is whom the keys x and y move, and how far each key moves them.</summary>
        private void Who(out string x, out string z, out long[] right, out long[] down)
        {
            Dictionary<string, string>[] then = new[] { ("x", 1), ("x", -1), ("y", 1), ("y", -1) }.Select(key =>
            {
                World world = Copy();
                for (int n = 0; n < Tries; n++) world.Step(new[] { new Command(1, key.Item1, key.Item2) });
                return Watch.Of(world).GroupBy(one => one.Key).ToDictionary(all => all.Key, all => all.First().Value);
            }).ToArray();
            x = z = null; right = down = null;
            long most = 0; // who walks comes further than their speed does, and than a camera that follows
            foreach (KeyValuePair<string, string> one in _watch.State.Where(one => (one.Key == "x" || one.Key.EndsWith(".x") || one.Key.EndsWith("_x"))))
            {
                string stem = one.Key.Substring(0, one.Key.Length - 1);
                string[] both = { one.Key, _watch.Knows(stem + "z") ? stem + "z" : stem + "y" };
                if (!both.All(name => then.All(state => state.TryGetValue(name, out string text) && long.TryParse(text, out _)))) continue;
                long[][] moves = { new long[2], new long[2] };
                for (int key = 0; key < 2; key++)
                    for (int n = 0; n < 2; n++) moves[key][n] = (long.Parse(then[key * 2][both[n]]) - long.Parse(then[key * 2 + 1][both[n]])) / 2;
                long least = Math.Min(Far(moves[0][0], moves[0][1]), Far(moves[1][0], moves[1][1]));
                if (least <= most) continue;
                most = least; x = both[0]; z = both[1]; right = moves[0]; down = moves[1];
            }
            if (x == null) throw new Stopped("the keys x and y move nothing that the state calls x and z, or x and y, such as `x` or `fox.x`. Where one goes along one line it is `x to 560000`" + Talks("x"));
        }

        /// <summary>So many ticks of its speed somebody still goes on when the key is let go. 0 where they stand at once.</summary>
        private long Slides(string x)
        {
            World world = Copy();
            long[] at = new long[Tries * 4];
            for (int n = 0; n < at.Length; n++)
            {
                world.Step(n < Tries ? new[] { new Command(1, "x", 1) } : new Command[0]);
                at[n] = Number(world, x);
            }
            long speed = at[Tries - 1] - at[Tries - 2];
            return speed == 0 ? 0 : Math.Min(Tries, Math.Abs((at[at.Length - 1] - at[Tries - 1]) / speed));
        }

        /// <summary>The keys that lead there most nearly.</summary>
        private static Command[] Towards(long dx, long dz, long[] right, long[] down)
        {
            (int X, int Y) best = default;
            double most = double.MinValue;
            for (int x = -1; x <= 1; x++)
                for (int y = -1; y <= 1; y++)
                {
                    double goes = x * right[0] + y * down[0], far = x * right[1] + y * down[1], length = Math.Sqrt(goes * goes + far * far);
                    if (length == 0 || (goes * dx + far * dz) / length <= most) continue;
                    most = (goes * dx + far * dz) / length;
                    best = (x, y);
                }
            return new[] { new Command(1, "x", best.X), new Command(1, "y", best.Y) }.Where(command => command.Value != 0).ToArray();
        }

        /// <summary>From square to square, the shortest round all that are shut, without the first one. Null when there is none.</summary>
        private static List<(int, int)> Way((int I, int J) from, (int I, int J) to, HashSet<(int, int)> shut)
        {
            const int Beyond = 40; // so many squares round both
            Dictionary<(int, int), ((int, int) Before, int Cost)> seen = new Dictionary<(int, int), ((int, int), int)> { [from] = (from, 0) };
            PriorityQueue<(int I, int J), (int, int)> open = new PriorityQueue<(int I, int J), (int, int)>();
            open.Enqueue(from, (0, 0));
            int count = 0;
            while (open.TryDequeue(out (int I, int J) at, out _))
            {
                if (at == to)
                {
                    List<(int, int)> way = new List<(int, int)>();
                    for (; at != from; at = seen[at].Before) way.Insert(0, at);
                    return way;
                }
                for (int i = -1; i <= 1; i++)
                    for (int j = -1; j <= 1; j++)
                    {
                        (int I, int J) next = (at.I + i, at.J + j);
                        if (shut.Contains(next) && next != to || i != 0 && j != 0 && (shut.Contains((at.I + i, at.J)) || shut.Contains((at.I, at.J + j)))) continue;
                        if (next.I < Math.Min(from.I, to.I) - Beyond || next.I > Math.Max(from.I, to.I) + Beyond || next.J < Math.Min(from.J, to.J) - Beyond || next.J > Math.Max(from.J, to.J) + Beyond) continue;
                        int cost = seen[at].Cost + (i != 0 && j != 0 ? 14 : 10), di = Math.Abs(next.I - to.I), dj = Math.Abs(next.J - to.J);
                        if (seen.TryGetValue(next, out ((int, int) Before, int Cost) known) && known.Cost <= cost) continue;
                        seen[next] = (at, cost);
                        open.Enqueue(next, (cost + 10 * Math.Max(di, dj) + 4 * Math.Min(di, dj), count++));
                    }
            }
            return null;
        }

        private static (int, int) Square(long x, long z, int wide) { return ((int)Math.Floor((double)x / wide + 0.5), (int)Math.Floor((double)z / wide + 0.5)); }
        private static long Far(long x, long z) { return (long)Math.Sqrt((double)x * x + (double)z * z); }

        /// <summary>"-17 -23", or a name of which the state has both numbers: lamp.x and lamp.z, lamp_x and lamp_y, lamp_x2 and lamp_y2 for lamp2.</summary>
        private (long X, long Z) Goal(List<KeyValuePair<string, string>> state, string[] where, params string[] seconds)
        {
            if (where.Length == 2)
            {
                long[] two = where.Select(word => long.TryParse(word, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long number) ? number
                    : throw new Wrong("`" + word + "` is no whole number. So: `go to -17 -23`, or `go to lamp` when the state has lamp.x and lamp.z")).ToArray();
                return (two[0] * 1000, two[1] * 1000);
            }
            string stem = where[0].TrimEnd("0123456789".ToCharArray()), number = where[0].Substring(stem.Length);
            foreach (string cut in new[] { ".", "_" })
                foreach (string second in seconds)
                    foreach (string[] both in new[] { new[] { where[0] + cut + "x", where[0] + cut + second }, new[] { stem + cut + "x" + number, stem + cut + second + number } })
                        if (both.All(name => state.Any(one => one.Key == name))) return (Number(state, both[0]), Number(state, both[1]));
            if (!Places(_watch.Names, seconds).Contains(where[0]))
                throw new Wrong("the state has no " + where[0] + ".x with a " + where[0] + "." + seconds[0] + ". It has " + (Places(state.Select(one => one.Key).ToList(), seconds) is List<string> some && some.Count > 0 ? "a place for: " + string.Join(", ", some.Take(40)) : "no place by name") + ". Or say it in numbers, as in `-17 -23`");
            throw new Stopped("there is no " + where[0] + " now");
        }

        /// <summary>All that `go to` and `point at` know by name: thing1 for thing_x1 and thing_y1.</summary>
        private static List<string> Places(List<string> names, string[] seconds)
        {
            List<string> found = new List<string>();
            foreach (string name in names)
            {
                string stem = name.TrimEnd("0123456789".ToCharArray()), number = name.Substring(stem.Length);
                if (stem.Length > 2 && (stem.EndsWith(".x", StringComparison.Ordinal) || stem.EndsWith("_x", StringComparison.Ordinal))
                    && seconds.Any(second => names.Contains(stem.Substring(0, stem.Length - 1) + second + number))) found.Add(stem.Substring(0, stem.Length - 2) + number);
            }
            return found;
        }

        /// <summary>To where the mouse is: point_x and point_y, as InputSource.cs has them.</summary>
        private void Point(string[] where)
        {
            (long X, long Y) at = Goal(_watch.State, where, "y");
            if (at.X > 960 || at.Y > 540) at = ((at.X + 500) / 1000, (at.Y + 500) / 1000); // else they are units of the picture already
            if (at.X < 0 || at.Y < 0 || at.X > 960 || at.Y > 540) throw new Stopped("that is " + at.X + " " + at.Y + ", and no place in the picture, which is 960 by 540");
            Step(new List<Command> { new Command(1, "point_x", (int)at.X), new Command(1, "point_y", (int)at.Y) });
        }

        // ------------------------------------------------------------ the state
        private long Number(string name) { return Number(_watch.State, name); }

        private static long Number(World world, string name)
        {
            return Number(Watch.Of(world), name);
        }

        private static long Number(List<KeyValuePair<string, string>> state, string name)
        {
            string text = Text(state, name);
            if (!long.TryParse(text, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long value)) throw new Stopped(name + " is no number but `" + text + "`");
            return value;
        }

        private static string Text(List<KeyValuePair<string, string>> state, string name)
        {
            foreach (KeyValuePair<string, string> one in state) if (one.Key == name) return one.Value;
            throw new Stopped("the state has no `" + name + "`. It has: " + Names(state)) { Of = name };
        }

        private static string Names(List<KeyValuePair<string, string>> state) { return string.Join(", ", state.Take(80).Select(one => one.Key)); }

        /// <summary>It was there once and is not now, such as what stood in a list that has become shorter.</summary>
        private bool IsGone(string name, List<KeyValuePair<string, string>> state) { return _watch.Knows(name) && state.All(one => one.Key != name); }

        /// <summary>A number, or what a name is at this moment.</summary>
        private static long Value(List<KeyValuePair<string, string>> state, string word)
        {
            return long.TryParse(word, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out long value) ? value : Number(state, word);
        }

        /// <summary>An action without which all goes the same way.</summary>
        private bool ChangesNothing(string action)
        {
            World with = GameFactory.CreateWorld(Tape.Seed, Tape.Tuning), without = GameFactory.CreateWorld(Tape.Seed, Tape.Tuning);
            ILookup<int, Command> doing = Tape.Entries.ToLookup(entry => entry.Tick, entry => entry.Command);
            bool pressed = false;
            while (with.Tick < Tape.Ticks)
            {
                List<Command> now = doing[with.Tick].ToList(), others = now.Where(command => command.Action != action).ToList();
                pressed |= others.Count < now.Count;
                with.Step(now);
                without.Step(others);
                if (pressed && with.CanonicalState() != without.CanonicalState()) return false;
            }
            return true;
        }

        /// <summary>When a line is over: "for 30", or "until found = 2 and x > 10 within 900".</summary>
        private sealed class End
        {
            private readonly Walk _walk;
            private readonly int _began, _most;
            private readonly List<string[]> _tests = new List<string[]>(); // name, how, with what, what it was when the line began

            public End(Walk walk, string[] words, int most = Longest)
            {
                _walk = walk;
                _began = walk._world.Tick;
                _most = most;
                int within = Array.IndexOf(words, "within");
                if (words[0] == "for" && words.Length == 2) _most = Whole(words[1]);
                else if (words[0] != "until" || within >= 0 && within != words.Length - 2) throw NotAWalk();
                else
                {
                    if (within >= 0) _most = Whole(words[within + 1]);
                    foreach (string test in string.Join(" ", words.Skip(1).Take((within < 0 ? words.Length : within) - 1)).Split(new[] { " and " }, StringSplitOptions.None))
                    {
                        string[] its = Words(test);
                        bool compares = its.Length == 3 && Array.IndexOf(new[] { "=", "!=", "<", "<=", ">", ">=" }, its[1]) >= 0;
                        if (!compares && !(its.Length == 2 && Array.IndexOf(new[] { "grows", "falls", "changes" }, its[1]) >= 0))
                            throw new Wrong("`" + test + "` is no comparison. Such are: `found = 2`, `x >= 560000`, `x < door_x`, `found grows`, `lives falls`, `talk changes`");
                        _tests.Add(new[] { its[0], its[1], compares ? its[2] : "", compares && walk.IsGone(its[0], walk._watch.State) ? "" : Text(walk._watch.State, its[0]) });
                    }
                }
            }

            public bool Reached()
            {
                int since = _walk._world.Tick - _began;
                if (_tests.Count == 0) return since >= _most;
                if (True(_walk._watch.State)) return true;
                if (since < _most) return false;
                throw new Stopped("not so within " + _most + " ticks. " + string.Join(", ", _tests.Select(test => test[0]).Distinct().Select(name =>
                    _walk.IsGone(name, _walk._watch.State) ? name + " is not there now" : name + " is " + Text(_walk._watch.State, name) + (_walk._watch.Count(name) == 0 ? " and was never anything else" : " since tick " + _walk._watch.Since(name)))));
            }

            public bool True(List<KeyValuePair<string, string>> state) { return _tests.All(test => !_walk.IsGone(test[0], state) && !_walk.IsGone(test[2], state) && True(test, state)); }

            private static bool True(string[] test, List<KeyValuePair<string, string>> state)
            {
                string text = Text(state, test[0]);
                if (test[1] == "changes") return text != test[3];
                if (test[1] == "=" && text == test[2]) return true;   // also a word
                if (test[1] == "!=" && text == test[2]) return false;
                if ((test[1] == "=" || test[1] == "!=") && !long.TryParse(text, out _)) return test[1] == "!=";
                long now = Number(state, test[0]), other = test[2] == "" ? long.Parse(test[3], CultureInfo.InvariantCulture) : Value(state, test[2]);
                switch (test[1])
                {
                    case "=": return now == other;
                    case "!=": return now != other;
                    case "<": case "falls": return now < other;
                    case "<=": return now <= other;
                    case ">": case "grows": return now > other;
                    default: return now >= other;
                }
            }
        }

        /// <summary>Looks at the state after each tick and remembers when something in it became another.</summary>
        public sealed class Watch
        {
            private readonly World _world;
            private readonly Dictionary<string, List<KeyValuePair<int, string>>> _was = new Dictionary<string, List<KeyValuePair<int, string>>>(); // the first few
            private readonly Dictionary<string, int> _count = new Dictionary<string, int>(), _since = new Dictionary<string, int>();
            private readonly Dictionary<string, string> _last = new Dictionary<string, string>();
            private readonly List<string> _names = new List<string>();

            public List<KeyValuePair<string, string>> State { get; private set; }
            public readonly List<int> News = new List<int>();   // the ticks at which something became another for one of the first times
            public List<string> Names { get { return _names; } } // also of what has gone
            /// <summary>The last of them, or later: when a number that had rested went further than ever, as the thirtieth star does.</summary>
            public int Onward { get; private set; }
            private readonly Dictionary<string, long> _least = new Dictionary<string, long>(), _most = new Dictionary<string, long>();

            public Watch(World world) { _world = world; Look(); }

            /// <summary>What the game has written, by its names. Not the tick and the chance, which are no news.</summary>
            public static List<KeyValuePair<string, string>> Of(World world)
            {
                List<KeyValuePair<string, string>> found = new List<KeyValuePair<string, string>>();
                StateWriter writer = new StateWriter();
                world.Sim.Write(writer);
                bool talks = false, asks = false;
                foreach (string line in writer.Canonical.Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries))
                {
                    int cut = line.IndexOf('=');
                    if (cut == 11 && line.StartsWith("talk.moment", StringComparison.Ordinal) && !("\n" + writer.Canonical).Contains("\ntalk=")) // the kit's Talk, in one number
                        found.Add(new KeyValuePair<string, string>("talk", line.Length == 12 ? "0" : "1"));
                    talks |= line.StartsWith("talk.moment=", StringComparison.Ordinal);
                    if (line.StartsWith("talk.asks=", StringComparison.Ordinal)) { asks = true; found.Add(new KeyValuePair<string, string>("asks", line.Substring(10))); }
                    found.Add(new KeyValuePair<string, string>(line.Substring(0, cut), line.Substring(cut + 1)));
                }
                if (talks && !asks && typeof(World).Assembly.GetType("Game.Sim.Talk")?.GetProperty("Questions")?.GetValue(null) is true) found.Add(new KeyValuePair<string, string>("asks", "0"));
                return found;
            }

            public void Look()
            {
                State = Of(_world);
                foreach (KeyValuePair<string, string> one in State)
                {
                    bool known = _last.TryGetValue(one.Key, out string last);
                    if (known && last == one.Value) continue;
                    if (long.TryParse(one.Value, out long now))
                    {
                        if (!_least.TryGetValue(one.Key, out long least)) _least[one.Key] = _most[one.Key] = least = now;
                        if ((now < least || now > _most[one.Key]) && _world.Tick - _since[one.Key] > Rests) Onward = _world.Tick;
                        _least[one.Key] = Math.Min(now, least);
                        _most[one.Key] = Math.Max(now, _most[one.Key]);
                    }
                    _last[one.Key] = one.Value;
                    if (!known) { _names.Add(one.Key); _was[one.Key] = new List<KeyValuePair<int, string>>(); _count[one.Key] = 0; }
                    else if (_count[one.Key]++ < Few && News.LastOrDefault() < _world.Tick) News.Add(Onward = _world.Tick);
                    _since[one.Key] = _world.Tick;
                    if (_was[one.Key].Count <= Few) _was[one.Key].Add(new KeyValuePair<int, string>(_world.Tick, one.Value));
                }
            }

            public Dictionary<string, string> Kept() { return new Dictionary<string, string>(_last); }
            public bool Knows(string name) { return _last.ContainsKey(name); }
            public int Count(string name) { return _count[name]; }
            public int Since(string name) { return _since[name]; }

            /// <summary>The names whose value changed a few times, in the order in which that began.</summary>
            public IEnumerable<string> Seldom()
            {
                return _names.Where(name => _count[name] > 0 && _count[name] <= Few).OrderBy(name => _was[name][1].Key);
            }

            public IEnumerable<string> Changes()
            {
                List<string> seldom = Seldom().ToList();
                foreach (string name in seldom.Take(Few)) yield return "WHEN " + name + " " + Story(name);
                if (seldom.Count > Few) yield return "WHEN " + string.Join(", ", seldom.Skip(Few).Take(40)) + " too, now and then";
            }

            /// <summary>"0, 1 at 312, 2 at 540"</summary>
            public string Story(string name)
            {
                return _was[name][0].Value + ", " + string.Join(", ", _was[name].Skip(1).Select(one => one.Value + " at " + one.Key));
            }
        }
    }
}
