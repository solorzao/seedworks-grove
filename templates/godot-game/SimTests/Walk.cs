// Controls: C21 (a tape is what happened), C9 (determinism).
// Somebody's way through the game, written down in a few lines and played by the rules themselves. It gives an ordinary tape, the tick
// of each moment that it marks, and what the state was then. It stays right when a speed changes, and a tape of keys does not.
//   python tools/godot_run.py picture <game> --walk <file.txt>                          with a picture of each mark
//   dotnet run --project SimTests -- --play=<file.json> --walk=<file.txt>               without pictures, in a second
// What lies in tests/walks/ is walked with every run of the tests: each has to come to its end.
//
//   seed 3                                  only as the first line; else it is 1
//   x to 560000                             holds x 1 or x -1 and lets go where `x` comes to stand nearest to that
//   tilt_x to ball.x 500                    the same, when the value has another name than the action
//   x 1 until x >= 560000                   holds it until that is true. Also: for 30
//   x 1, y -1 until found = 2 and y < 10    two at once
//   again                                   presses it once. Another value: hop 3
//   again each 50 until talk = 0            waits 50 ticks, presses, and so on. With `mark hello` behind it: a mark before each press
//   hop so that row = 2 after 30            presses it at the first moment from which, 30 ticks later, that is true: onto what moves, over a gap
//   wait 20                                 or: wait until shone = 25
//   mark the lamp burns                     this moment, by a name
//   mark film                               here begin the ten seconds that the person's page shows as the film of the game: a second before what counts
//
// An action is one of the game's commands, a name one that its Write gives to the state, and # begins a remark. = != < <= > >= compare a
// name with a number or with another name; `grows`, `falls` and `changes` compare it with what it was when the line began.
// After 3600 ticks, a minute, an `until` has failed; `within 9000` behind it gives it longer. What has gone from the state, such as a ship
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
        private const int Most = 36000, MostMarks = 40;      // ten minutes, and what somebody still looks at
        private const int Few = 12;                          // so many changes of a value are seldom, and so many names stand in a list
        private const int Rests = 60;                        // ticks: what changes each second or more often is a clock, or somebody who walks

        public readonly Tape Tape = new Tape();
        public readonly List<KeyValuePair<int, string>> Marks = new List<KeyValuePair<int, string>>();
        public readonly List<string> Said = new List<string>();
        public string Problem;                               // the line that failed and why, or null

        private readonly World _world;
        private readonly Watch _watch;
        private Dictionary<string, string> _before;          // the state at the mark before
        private int _marked;                                 // and its tick

        private sealed class Stopped : Exception { public Stopped(string why) : base(why) { } }

        /// <summary>Walks at once. It ends at the first line that fails.</summary>
        public Walk(string text, int seed, Tuning tuning)
        {
            string[] lines = text.Replace("\r", "").Split('\n').Select(line => line.Split('#')[0].Trim()).ToArray();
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
            int at = 0;
            try
            {
                for (; at < lines.Length; at++) if (lines[at] != "") Do(lines[at]);
                if (Tape.Ticks == 0) Problem = "nobody does anything in it";
            }
            catch (Stopped ex)
            {
                Problem = "line " + (at + 1) + " `" + lines[at] + "`, tick " + _world.Tick + ": " + ex.Message;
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

        // ------------------------------------------------------------ a line
        private void Do(string line)
        {
            string[] words = Words(line);
            int each = Array.IndexOf(words, "each"), ends = Array.FindIndex(words, word => word == "for" || word == "until");
            if (words[0] == "mark" && words.Length > 1) Mark(line.Substring(4).Trim());
            else if (words[0] == "wait" && words.Length == 2) Hold(new List<Command>(), new End(this, new[] { "for", words[1] }));
            else if (words[0] == "wait" && ends == 1) Hold(new List<Command>(), new End(this, words.Skip(1).ToArray()));
            else if (words[0] == "mark" || words[0] == "wait" || words[0] == "seed") throw NotAWalk();
            else if (words.Length == 3 && words[1] == "to")
            {
                if (_watch.State.All(one => one.Key != words[0])) throw new Stopped("the state has no `" + words[0] + "`. So say what it moves: `" + words[0] + " to <name> " + words[2] + "`, with one of " + Names(_watch.State));
                To(words[0], words[0], words[2]);
            }
            else if (words.Length == 4 && words[1] == "to") To(words[0], words[2], words[3]);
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

        private static string[] Words(string line) { return line.Replace(",", " , ").Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries); }

        private static Stopped NotAWalk()
        {
            return new Stopped("this is no line of a walk. Such are: `x to 560000`, `x 1 until found grows`, `again`, `again each 50 until talk = 0`, `wait 20`, `mark the lamp burns`");
        }

        private static int Whole(string word)
        {
            if (!int.TryParse(word, NumberStyles.None, CultureInfo.InvariantCulture, out int ticks) || ticks < 1) throw new Stopped("`" + word + "` is no number of ticks");
            if (ticks > Most) throw new Stopped(word + " ticks are too many: a walk is at most " + Most + " ticks long, ten minutes");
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
            if (_world.Tick >= Most) throw new Stopped("a walk is at most " + Most + " ticks long, ten minutes. Begin another one for what comes later");
            foreach (Command command in doing) Tape.Add(_world.Tick, command);
            _world.Step(doing);
            Tape.Ticks = _world.Tick;
            _watch.Look();
            string problem = _world.Sim.Validate();
            if (problem != null) throw new Stopped("the rules themselves say that something is wrong: " + problem);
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
            if (Marks.Count >= MostMarks && !last) throw new Stopped("a walk has at most " + MostMarks + " marks, and this would be one more");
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
        private void To(string action, string name, string where)
        {
            long from = Number(name), goal = Value(_watch.State, where);
            if (from == goal) return;
            int up = goal > from ? 1 : -1;
            long plus = After(action, 1, Tries, name), minus = After(action, -1, Tries, name);
            if (plus == minus) throw new Stopped("neither `" + action + " 1` nor `" + action + " -1` moves " + name + ", which is " + from);
            int way = plus > minus ? up : -up;

            List<long> passed = new List<long> { from };    // where it is after so many ticks of holding
            World ahead = Copy();
            for (int since = 0; up * (goal - passed[passed.Count - 1]) > 0; )
            {
                ahead.Step(new[] { new Command(1, action, way) });
                passed.Add(Number(ahead, name));
                since = passed[passed.Count - 1] == passed[passed.Count - 2] ? since + 1 : 0;
                if (since < Stuck && passed.Count <= Longest) continue;
                Hold(new List<Command> { new Command(1, action, way) }, new End(this, new[] { "for", (passed.Count - 1).ToString(CultureInfo.InvariantCulture) }));
                throw new Stopped(name + " came from " + from + " to " + Number(name) + " and not to " + goal + (since < Stuck ? "" : ": it has not moved for " + Stuck + " ticks"));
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
            throw new Stopped("the state has no `" + name + "`. It has: " + Names(state));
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

            public End(Walk walk, string[] words)
            {
                _walk = walk;
                _began = walk._world.Tick;
                _most = Longest;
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
                            throw new Stopped("`" + test + "` is no comparison. Such are: `found = 2`, `x >= 560000`, `x < door_x`, `found grows`, `lives falls`, `talk changes`");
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
                foreach (string line in writer.Canonical.Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries))
                {
                    int cut = line.IndexOf('=');
                    found.Add(new KeyValuePair<string, string>(line.Substring(0, cut), line.Substring(cut + 1)));
                }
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
