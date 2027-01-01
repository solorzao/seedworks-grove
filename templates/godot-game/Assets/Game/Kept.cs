// A game that takes longer than a few minutes goes on where somebody has closed it. It asks for that with one line in the Begin of its view:
//   Kept.On();
// The rules need nothing for it, whatever the game is: with the same seed and the same commands they come to the same place. So what is kept is
// the recording that SimRunner makes anyway, and the hash of the state at its end. Going on is playing it again, as fast as it goes and unheard.
// That takes a moment after hours of play: it is done in pieces between the frames, behind the name of the game (Curtain.cs).
//
// It is written when the game pauses, when it is closed, and every half a minute while it is played, in case the power goes. The next time the
// game stands there, in the pause (Frame.cs). "Begin again" writes nothing over a longer game until the new one is two minutes old: until then
// that line of the pause leads back, and who closes the game finds the longer one again.
// When the rules or the numbers have become others, the recording leads somewhere else, and the hash tells. Then the game begins anew and says so.
// Only where a person plays (Settings.cs). Of two windows of the same game that one is kept in which somebody has played last.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using Game.Sim;
using File = System.IO.File;

namespace Game.Runtime
{
    public static class Kept
    {
        private const int Often = 30 * SimRunner.TicksPerSecond;
        private const long Most = 200000000; // bytes. Two hours in which the mouse never rests are about 20 million

        /// <summary>From how many ticks on a game is not given up for a newer one.</summary>
        public static int Worth = 120 * SimRunner.TicksPerSecond;

        /// <summary>A sketch keeps its own, as it does with the best score.</summary>
        public static readonly string Name = Best.Name.Replace("best", "played");

        /// <summary>The longer game that lies in the file while a new one is still young: how many ticks it has, or 0.</summary>
        public static int Before { get { return Settings.Folder == null ? 0 : _before; } private set { _before = value; } }
        private static int _before;

        private static bool _on;
        private static string _news = "";
        private static Tape _tape;                 // the one that is being kept
        private static int _entries, _ticks;       // how much of it has been handed on to be written
        private static int? _best;                 // the best score when it began (Best.Then)
        private static (Tape Of, int Score) _began;
        private static Task<(Tape Tape, string Commands, int? Best, bool Changed)> _read;
        private static StringBuilder _text;        // its commands as they stand in the file. Only the writing touches it
        private static Task _writing = Task.CompletedTask;
        private static volatile bool _missed;      // the last time it could not be written, such as on a full disk

        /// <summary>In Begin of the view.</summary>
        public static void On() { _on = Settings.Folder != null; }

        /// <summary>At the start of a game, when it is known for whom something is kept (Settings.Load).</summary>
        public static void Load() { _on = false; _news = ""; _tape = null; _read = null; _began = default; Best.Then = null; Before = 0; _missed = false; }

        /// <summary>What the pause says about it, or "".</summary>
        public static string Says(int ticks)
        {
            return !_on ? "" : _news != "" ? _news : ticks < 60 * SimRunner.TicksPerSecond ? "" : "You have played for " + Long(ticks);
        }

        public static string Long(int ticks)
        {
            int minutes = ticks / (60 * SimRunner.TicksPerSecond), hours = minutes / 60;
            string Of(int many, string what) { return many + " " + what + (many == 1 ? "" : "s"); }
            return minutes < 60 ? Of(minutes, "minute") : Of(hours, "hour") + (minutes % 60 == 0 ? "" : " " + Of(minutes % 60, "minute"));
        }

        /// <summary>The game stands where it was closed. False: there is nothing of the kind, and it is as it was.</summary>
        public static bool Return(SimRunner runner) { return Ask(runner) && Comes(runner, double.MaxValue) == true; }

        /// <summary>A closed game is on its way, and Comes takes it further in each frame. False: there is none.</summary>
        public static bool Ask(SimRunner runner)
        {
            if (!_on || runner.Blocked) return false;
            Before = 0;
            _news = "";
            string path = Path.Combine(Settings.Folder, Name);
            Tuning tuning = runner.Tape.Tuning;
            _writing.Wait();
            if (!File.Exists(path)) return false;
            _read = Task.Run(() => Read(path, tuning)); // beside the picture: after two hours it takes seconds, and half of that is here
            return true;
        }

        /// <summary>For so many milliseconds. True: it stands where it was closed. False: that could not be, and it is as it was, or begins anew and says why.
        /// null: it is still on its way.</summary>
        public static bool? Comes(SimRunner runner, double most)
        {
            try
            {
                if (_read != null)
                {
                    if (!_read.Wait((int)Math.Min(most, int.MaxValue))) return null;
                    (Tape tape, string commands, int? best, bool changed) = _read.Result;
                    _read = null;
                    if (changed)
                    {
                        _news = "The game has changed since last time, so it starts over";
                        File.Delete(Path.Combine(Settings.Folder, Name)); // it is said once
                        runner.Take(new Tape { Seed = runner.Seed, Tuning = runner.Tape.Tuning, Ticks = 1 }); // a view draws nothing before the first tick
                    }
                    if (tape == null) return false;
                    (_tape, _entries, _ticks, _text, _best, Best.Then) = (tape, tape.Entries.Count, tape.Ticks, new StringBuilder(commands), best, best);
                    runner.Comes(tape);
                }
                if (!runner.Goes(most)) return null;
                Best.Then = null;
                return true;
            }
            catch (Exception) { /* a file that nobody can read: the game begins anew */ }
            _read = null;
            Best.Then = null;
            return false;
        }

        /// <summary>What lies there, when it still leads to where it was closed. No tape: it does not, or nobody can read it.</summary>
        private static (Tape Tape, string Commands, int? Best, bool Changed) Read(string path, Tuning tuning)
        {
            if (new FileInfo(path).Length > Most) return default;
            string[] parts = File.ReadAllText(path).Split('\n', 4); // the sum of all that follows; hash, seed, ticks, the best score before it; the numbers; the commands
            if (parts.Length < 4 || parts[0] != Sum(parts[1], parts[2], parts[3])) return default; // cut off, or not one of these
            string[] head = parts[1].Split(' ');
            Tape tape = new Tape { Seed = Number(head[1]), Ticks = Number(head[2]) };
            if (parts[2] != tuning.ToJsonObject() || !Leads(tape, tuning, parts[3], head[0])) return (null, null, null, true);
            return (tape, parts[3], head.Length > 3 ? Number(head[3]) : null, false);
        }

        /// <summary>Does this recording still end in the state in which it was closed?</summary>
        private static bool Leads(Tape tape, Tuning tuning, string commands, string hash)
        {
            tape.Tuning = tuning;
            foreach (string line in commands.Split('\n', StringSplitOptions.RemoveEmptyEntries)) // from which tick, how many, player, value, action
            {
                string[] words = line.Split(' ', 5);
                Command command = new Command(Number(words[2]), words[4], Number(words[3]));
                int from = Number(words[0]), many = Number(words[1]);
                for (int i = 0; i < many; i++) tape.Add(from + i, command);
            }
            try { return tape.Replay().StateHash() == hash; }
            catch (Exception) { return false; } // other rules, that cannot do what was done
        }

        /// <summary>In each frame.</summary>
        public static void Look(SimRunner runner)
        {
            if (runner.Tape != _began.Of) _began = (runner.Tape, Best.Score); // no round of it is over yet
            if (_on && Math.Abs(runner.World.Tick - (_tape == runner.Tape ? _ticks : 0)) >= Often) Keep(runner);
        }

        /// <summary>Writes down where the game is, on another thread. wait: until it lies there.</summary>
        public static void Keep(SimRunner runner, bool wait = false)
        {
            if (_on && Settings.Folder != null && Changed(runner)) Hand(runner); // other numbers are being tried out (Trying.cs)
            if (wait) _writing.Wait(5000);
        }

        /// <summary>"Begin again" was chosen: from now on this one is the one before, when it is worth it.</summary>
        public static void Leave(SimRunner runner)
        {
            Keep(runner);
            _news = "";
            if (_on && Before == 0 && _tape == runner.Tape && _ticks >= Worth) Before = _ticks;
        }

        /// <summary>Is there something that is not written yet, and is it worth it? After a step that has failed the tape is longer than the game:
        /// played again it would fail again, so the last one before that stays.</summary>
        private static bool Changed(SimRunner runner)
        {
            Tape tape = runner.Tape;
            return _read == null && !runner.Coming && tape.Entries.Count > 0 && tape.Ticks == runner.World.Tick && (Before == 0 || tape.Ticks >= Worth) && (tape != _tape || tape.Ticks != _ticks || _missed);
        }

        private static void Hand(SimRunner runner)
        {
            Tape tape = runner.Tape;
            if (tape != _tape) (_tape, _entries, _text, _best) = (tape, 0, new StringBuilder(), tape == _began.Of ? _began.Score : Best.Score);
            Tape.Entry[] fresh = new Tape.Entry[tape.Entries.Count - _entries]; // only what is new: after two hours all of it would take too long here
            for (int i = 0; i < fresh.Length; i++) fresh[i] = tape.Entries[_entries + i];
            (_entries, _ticks, Before, _news) = (tape.Entries.Count, tape.Ticks, 0, "");
            string state = runner.World.CanonicalState(), rest = string.Create(CultureInfo.InvariantCulture, $" {tape.Seed} {tape.Ticks}") + (_best == null ? "" : " " + _best), numbers = tape.Tuning.ToJsonObject();
            string path = Path.Combine(Settings.Folder, Name);
            StringBuilder text = _text;
            _writing = _writing.ContinueWith(_ => Write(path, StateWriter.Sha256Hex(state) + rest, numbers, text, fresh), TaskScheduler.Default);
        }

        private static void Write(string path, string head, string numbers, StringBuilder text, Tape.Entry[] fresh)
        {
            try
            {
                Shorten(fresh, text);
                string commands = text.ToString();
                // Beside the old one first, and really on the disk before it takes its place: so one of the two is always whole.
                using (FileStream file = new FileStream(path + ".new", FileMode.Create, FileAccess.Write, FileShare.None))
                {
                    file.Write(Encoding.UTF8.GetBytes(Sum(head, numbers, commands) + "\n" + head + "\n" + numbers + "\n" + commands));
                    file.Flush(true);
                }
                File.Move(path + ".new", path, true);
                _missed = false;
            }
            catch (Exception) { _missed = true; } // nobody is told. The next one may be written, also when nothing was played since
        }

        /// <summary>A key that is held is a command in every tick: one line for as long as it lasts.</summary>
        private static void Shorten(Tape.Entry[] fresh, StringBuilder into)
        {
            Dictionary<(int, int, string), (int From, int Many)> lasting = new Dictionary<(int, int, string), (int From, int Many)>();
            void End((int Player, int Value, string Action) one, int from, int many)
            {
                into.Append(CultureInfo.InvariantCulture, $"{from} {many} {one.Player} {one.Value} {one.Action}\n");
            }
            foreach (Tape.Entry entry in fresh)
            {
                (int, int, string) key = (entry.Command.Player, entry.Command.Value, entry.Command.Action);
                bool there = lasting.TryGetValue(key, out (int From, int Many) run);
                if (there && entry.Tick == run.From + run.Many) { lasting[key] = (run.From, run.Many + 1); continue; }
                if (there) End(key, run.From, run.Many);
                lasting[key] = (entry.Tick, 1);
            }
            foreach (((int, int, string) key, (int From, int Many) run) in lasting) End(key, run.From, run.Many);
        }

        private static int Number(string text) { return int.Parse(text, CultureInfo.InvariantCulture); }
        private static string Sum(string head, string numbers, string commands) { return StateWriter.Sha256Hex(head + "\n" + numbers + "\n" + commands); }
    }
}
