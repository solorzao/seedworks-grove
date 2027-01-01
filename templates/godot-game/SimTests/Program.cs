// Controls: C7 (static gate), C8 (boot smoke), C9 (determinism), C21 (bug-to-regression).
// Rule: everything an agent needs to verify the game runs headless through
// this one console program, with no Godot and no packages.
//
//   dotnet run --project SimTests                          run all unit tests (exit 1 on failure)
//   dotnet run --project SimTests -- --smoke --ticks=600   boot + invariants + self-replay
//   dotnet run --project SimTests -- --replay=tape.json [--expect-hash=H]
//                                                          prints STATE_HASH=<h> and TICKS=<n>, and with --changes when
//                                                          each thing in the state became another that seldom does
//   dotnet run --project SimTests -- --record-sample=out.json   write the scripted sample tape
//   dotnet run --project SimTests -- --record-sample=tests/tapes/forest.json --place=2
//                                                          the stand-in plays the place with that number (Assets/Sim/Places.cs) from its
//                                                          beginning to its end and never leaves it: so the tape holds the rules of
//                                                          that place, and no place beside it ever changes it
//   dotnet run --project SimTests -- --tuning-defaults     one line of JSON: the game's tunable names with
//                                                          their defaults, and its counter names
//   dotnet run --project SimTests -- --measure --seeds=1,2,3 --ticks=3600
//                                                          one "MEASURE seed=1 <counter>=.. ..." line per seed (C27)
//   dotnet run --project SimTests -- --play=<file.json>   the stand-in plays a whole round and the beginning of the
//                                                          next, and that is written down as a tape, outside of the game or in
//                                                          its .studio, where no agent writes by hand. One line says how it went.
//                                                          To see it: python tools/godot_run.py picture <game> --played
//   dotnet run --project SimTests -- --play=<file.json> --walk=<file.txt>
//                                                          the same of somebody who does what stands in that file (Walk.cs says
//                                                          how it is written), with the tick of each of its marks
//
//   --tuning=<file> gives --smoke, --record-sample, --measure and --play a set of tuning values
//   ({"<name>": 900}); absent means the game's defaults. A replayed tape carries its own.
//
// At most one mode per run: --replay, --record-sample, --smoke, --measure, --play or
// --tuning-defaults; none runs the unit tests. Options: --ticks=N, --seed=N (--smoke, --play),
// --seeds=A,B,C (--measure), --expect-hash=H and --changes (--replay), --walk=<file> (--play), --place=N (--record-sample), --tuning=<file>.
// Anything else (a misspelt or repeated argument, two modes, --tuning with a
// mode that takes none, a seed listed twice) prints "ERROR: ..." on stderr and
// exits 1 before anything runs, so a typo can never quietly run something else.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using Game.Sim;

namespace SimTests
{
    public static class Program
    {
        /// <summary>
        /// tools/checks.py reads UTF-8 through a pipe. On Windows .NET writes into a pipe in the console's
        /// code page, and an umlaut in the name of a test is lost. Here and not in Main, because this happens
        /// once: a test puts its own writers in place and calls Main.
        /// </summary>
        static Program()
        {
            if (Console.IsOutputRedirected) Console.SetOut(Utf8(Console.OpenStandardOutput()));
            if (Console.IsErrorRedirected) Console.SetError(Utf8(Console.OpenStandardError()));
        }

        private static TextWriter Utf8(Stream stream)
        {
            return new StreamWriter(stream, new UTF8Encoding(false)) { AutoFlush = true };
        }

        public static int Main(string[] args)
        {
            string problem = ArgumentProblem(args);
            if (problem != null)
            {
                Console.Error.WriteLine("ERROR: " + problem);
                return 1;
            }
            try
            {
                string replay = Arg(args, "--replay");
                string record = Arg(args, "--record-sample");
                if (replay != null) return Replay(replay, Arg(args, "--expect-hash"), Array.IndexOf(args, "--changes") >= 0);
                if (Array.IndexOf(args, "--tuning-defaults") >= 0) return TuningDefaults();
                string tuningPath = Arg(args, "--tuning");
                Tuning tuning = tuningPath != null ? Tuning.Load(tuningPath) : Tuning.Default;
                if (record != null) return RecordSample(record, tuning, IntArg(args, "--place", 0));
                string play = Arg(args, "--play");
                string walk = Arg(args, "--walk");
                if (play != null && walk != null) return Walked(walk, play, IntArg(args, "--seed", 1), tuning);
                if (play != null) return Play(play, IntArg(args, "--seed", 1), Arg(args, "--ticks"), tuning);
                if (Array.IndexOf(args, "--measure") >= 0)
                {
                    return RunMeasure(Arg(args, "--seeds"), Arg(args, "--ticks"), tuning);
                }
                if (Array.IndexOf(args, "--smoke") >= 0)
                {
                    return Smoke(IntArg(args, "--ticks", 600), IntArg(args, "--seed", 1), tuning);
                }
                return EveryGame.RunAll();
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine("ERROR: " + ex.GetType().Name + ": " + ex.Message);
                return 1;
            }
        }

        // ------------------------------------------------------------ replay (C9, C21)
        private static int Replay(string path, string expectHash, bool changes)
        {
            Tape tape = Tape.Load(path);
            World world = tape.Replay();
            string hash = world.StateHash();
            Console.WriteLine("STATE_HASH=" + hash);
            Console.WriteLine("TICKS=" + world.Tick.ToString(CultureInfo.InvariantCulture));
            if (changes) foreach (string line in Walk.Changes(tape)) Console.WriteLine(line);
            if (expectHash != null && !string.Equals(expectHash, hash, StringComparison.OrdinalIgnoreCase))
            {
                Console.Error.WriteLine("MISMATCH expected=" + expectHash + " actual=" + hash);
                return 1;
            }
            return 0;
        }

        // ------------------------------------------------------------ smoke (C8)
        private static int Smoke(int ticks, int seed, Tuning tuning)
        {
            Tape tape = ScriptedTape(seed, ticks);
            tape.Tuning = tuning;
            World world = GameFactory.CreateWorld(seed, tuning);
            List<Command> batch = new List<Command>();
            int next = 0;
            for (int t = 0; t < ticks; t++)
            {
                batch.Clear();
                while (next < tape.Entries.Count && tape.Entries[next].Tick == t)
                {
                    batch.Add(tape.Entries[next].Command);
                    next++;
                }
                world.Step(batch);
                string problem = world.Sim.Validate();
                if (problem != null)
                {
                    Console.Error.WriteLine("SMOKE FAIL at tick " + t + ": " + problem);
                    return 1;
                }
            }
            string live = world.StateHash();
            string replayed = tape.Replay().StateHash();
            if (live != replayed)
            {
                Console.Error.WriteLine("SMOKE FAIL: live run and tape replay disagree: " + live + " vs " + replayed);
                return 1;
            }
            Console.WriteLine("SMOKE OK ticks=" + ticks + " seed=" + seed + " hash=" + live);
            return 0;
        }

        // ------------------------------------------------------------ sample tape
        private static int RecordSample(string outPath, Tuning tuning, int place)
        {
            Tape tape = ScriptedTape(12345, place > 0 ? 0 : 600);
            tape.Tuning = tuning;
            if (place > 0) tape = InPlace(place, tape, true);
            GameFactory.CreateWorld(tape.Seed, tuning); // refuse values the game cannot run with before writing anything
            string dir = Path.GetDirectoryName(Path.GetFullPath(outPath));
            if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
            tape.Save(outPath);
            Console.WriteLine("wrote " + outPath + " (" + tape.Entries.Count + " commands, " + tape.Ticks + " ticks)");
            return 0;
        }

        /// <summary>A tape of the scripted player (Measure.Script), driven by its own seeded Rng. Same inputs => same tape, every time.</summary>
        public static Tape ScriptedTape(int seed, int ticks)
        {
            Tape tape = new Tape();
            tape.Seed = seed;
            tape.Ticks = ticks;
            Measure.Script(tape, new Rng(seed ^ 0x5EED));
            return tape;
        }

        /// <summary>The same tape in the place with this number, until somebody wants to leave that. played: by the stand-in, until the place is done.</summary>
        public static Tape InPlace(int place, Tape of, bool played = false)
        {
            Tape tape = new Tape { Seed = of.Seed, Tuning = of.Tuning };
            World world = GameFactory.CreateWorld(of.Seed, of.Tuning);
            if (!(world.Sim is IPlaces game)) throw new ArgumentException("this game has no places (Assets/Sim/Places.cs)");
            List<Command> batch = new List<Command> { new Command(1, "place", place) };
            Rng chance = new Rng(of.Seed ^ 0x57A4D);
            for (int next = 0; played ? !game.Places.Done(place) && world.Tick < 36000 : world.Tick < of.Ticks; batch.Clear())
            {
                if (played && world.Tick > 0) Measure.StandIn(world.Sim, world.Tick, chance, batch);
                while (next < of.Entries.Count && of.Entries[next].Tick <= world.Tick) batch.Add(of.Entries[next++].Command);
                world.Step(batch);
                if (game.Places.Left) break; // without this tick
                foreach (Command command in batch) tape.Add(world.Tick - 1, command);
                tape.Ticks = world.Tick;
            }
            return tape;
        }

        /// <summary>Let the stand-in (Measure.StandIn) play <paramref name="ticks"/> ticks on <paramref name="seed"/> and return the counters, sorted by name.</summary>
        public static SortedDictionary<string, long> Measured(int seed, int ticks, Tuning tuning)
        {
            World world = GameFactory.CreateWorld(seed, tuning);
            Rng chance = new Rng(seed ^ 0x57A4D); // the stand-in's own choices, apart from the world's
            List<Command> batch = new List<Command>();
            for (int t = 0; t < ticks; t++)
            {
                batch.Clear();
                Measure.StandIn(world.Sim, t, chance, batch);
                world.Step(batch);
                string problem = world.Sim.Validate();
                if (problem != null) throw new InvalidOperationException("tick " + t + ": " + problem);
            }
            SortedDictionary<string, long> result = new SortedDictionary<string, long>(StringComparer.Ordinal);
            foreach (KeyValuePair<string, long> kv in Measure.Counters(world.Sim)) result[kv.Key] = kv.Value;
            result["ticks"] = ticks;
            return result;
        }

        // ------------------------------------------------------------ experiments (C27)
        private static int TuningDefaults()
        {
            List<string> defaults = new List<string>();
            foreach (KeyValuePair<string, int> kv in GameFactory.TuningDefaults())
            {
                defaults.Add(MiniJson.Quote(kv.Key) + ": " + kv.Value.ToString(CultureInfo.InvariantCulture));
            }
            // "ticks" is the runner's own counter (see Measured); the rest are the game's.
            List<string> names = new List<string>(GameFactory.CounterNames());
            names.Add("ticks");
            names.Sort(StringComparer.Ordinal);
            List<string> counters = new List<string>();
            foreach (string name in names) counters.Add(MiniJson.Quote(name));
            Console.WriteLine("{\"defaults\": {" + string.Join(", ", defaults) + "}, \"counters\": [" + string.Join(", ", counters) + "]}");
            return 0;
        }

        private static int RunMeasure(string seedList, string ticksText, Tuning tuning)
        {
            List<int> seeds = ParseSeeds(seedList);
            int ticks = ticksText == null ? 3600 : ParseTicks(ticksText);

            // Measure everything first: a failure on any seed prints no partial table.
            List<string> lines = new List<string>();
            foreach (int seed in seeds)
            {
                System.Text.StringBuilder line = new System.Text.StringBuilder();
                line.Append("MEASURE seed=").Append(seed.ToString(CultureInfo.InvariantCulture));
                foreach (KeyValuePair<string, long> kv in Measured(seed, ticks, tuning))
                {
                    line.Append(' ').Append(kv.Key).Append('=').Append(kv.Value.ToString(CultureInfo.InvariantCulture));
                }
                lines.Add(line.ToString());
            }
            foreach (string line in lines) Console.WriteLine(line);
            return 0;
        }

        // ------------------------------------------------------------ a round of the stand-in
        private const int TwoMinutes = 7200, Longest = 36000;   // of a game that does not say when a round is over, and of one that does
        private const int ThreeMinutes = 10800, Stuck = 3600;   // a round that never is over ends here, or later: when for a minute nothing has come of it
        private const int LeadsUp = 60, Film = 600;             // the film on the person's page begins a little before what it shows, and is ten seconds long
        private const int Comes = 120;                          // so much of it at least is what comes of that
        private const int Least = 600;                          // a round that is over at once is followed by more of them
        private const int Looks = 150, GivesUp = 450, Next = 90; // the end is looked at, no new round begins, and the new one has begun

        /// <summary>The stand-in plays one whole round and the beginning of the next, or <paramref name="ticks"/> of the very same game. After the end it waits a moment, as a person does.</summary>
        private static int Play(string path, int seed, string ticksText, Tuning tuning)
        {
            string refused = NoPlaceForARound(path);
            if (refused != null) throw new ArgumentException(refused);
            int asked = ticksText == null ? 0 : ParseTicks(ticksText);
            Func<ISimulation, bool> says = RoundIsOver();
            int most = asked > 0 ? asked : says == null ? TwoMinutes : Longest;
            Tape tape = new Tape();
            tape.Seed = seed;
            tape.Tuning = tuning;
            World world = GameFactory.CreateWorld(seed, tuning);
            Rng chance = new Rng(seed ^ 0x57A4D); // as in Measured
            List<Command> batch = new List<Command>();
            List<string> ends = new List<string>();             // from which tick until which a round was over: "300-451"
            Walk.Watch watch = new Walk.Watch(world);
            List<KeyValuePair<string, long>> counted = null;    // when the last round was over, for a new one begins with nothing
            bool over = says != null && says(world.Sim);        // a game may begin in the state in which its rounds end, and that is no end of one
            for (int since = 0; world.Tick < most; since++)
            {
                if (says != null && says(world.Sim) != over)
                {
                    over = !over;
                    since = 0;
                    if (over) counted = Measure.Counters(world.Sim).ToList();
                    if (over) ends.Add(world.Tick + "-");
                    else if (ends.Count > 0) ends[ends.Count - 1] += world.Tick;
                }
                if (asked == 0 && ends.Count > 0 && world.Tick >= Least && since >= (over ? GivesUp : Next)) break;
                if (asked == 0 && ends.Count == 0 && world.Tick >= ThreeMinutes && world.Tick - watch.Onward >= Stuck) break;
                batch.Clear();
                if (!over || ends.Count == 0 || since >= Looks) Measure.StandIn(world.Sim, world.Tick, chance, batch);
                foreach (Command command in batch) tape.Add(world.Tick, command);
                world.Step(batch);
                watch.Look();
                string problem = world.Sim.Validate();
                if (problem != null) throw new InvalidOperationException("tick " + world.Tick + ": " + problem);
            }
            tape.Ticks = world.Tick;
            string hash = world.StateHash();
            if (tape.Replay().StateHash() != hash)
                throw new InvalidOperationException("the round, played again from its recording, goes another way: something changes the game besides the commands");
            Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(path)));
            tape.Save(path);
            StringBuilder line = new StringBuilder("PLAYED seed=" + seed + " ticks=" + tape.Ticks + " rounds=" + (says == null ? "-" : ends.Count.ToString()));
            if (ends.Count > 0) line.Append(" over=").Append(string.Join(",", ends));
            line.Append(" hash=").Append(hash);
            foreach (KeyValuePair<string, long> kv in counted ?? Measure.Counters(world.Sim)) line.Append(' ').Append(kv.Key).Append('=').Append(kv.Value);
            Console.WriteLine(line);
            foreach (string change in watch.Changes()) Console.WriteLine(change);
            Console.WriteLine("FILM " + FilmBegins(tape.Ticks, ends, watch.News));
            return 0;
        }

        /// <summary>The film shows the last thing that happened before a round was over, and what came of it, such as a lamp that burns and the
        /// windows that light up after that. What led to it is in it too, when it fits: the lamp, and not only the thanks for it. Not the end alone:
        /// that is a panel. When nothing happened, it leads up to the end.</summary>
        private static int FilmBegins(int ticks, List<string> ends, List<int> changes)
        {
            int begun = 0, over = ticks;
            if (ends.Count > 0) over = int.Parse(ends[ends.Count - 1].Split('-')[0], CultureInfo.InvariantCulture);
            if (ends.Count > 1) begun = int.Parse(ends[ends.Count - 2].Split('-')[1], CultureInfo.InvariantCulture);
            int news = changes.LastOrDefault(tick => tick > begun && tick < over);
            int first = changes.FirstOrDefault(tick => tick > begun && tick >= news + LeadsUp + Comes - Film);
            return Math.Max(1, Math.Min(news > 0 ? first - LeadsUp : over, Math.Min(over + LeadsUp, ticks) - Film));
        }

        private static int Walked(string walk, string path, int seed, Tuning tuning)
        {
            string refused = NoPlaceForARound(path);
            if (refused != null) throw new ArgumentException(refused);
            return Walk.Play(walk, path, seed, tuning);
        }

        /// <summary>Over in Measure.cs, or null in a game that has none: it is not asked for by its name, for older games are played with this file too.</summary>
        private static Func<ISimulation, bool> RoundIsOver()
        {
            MethodInfo over = typeof(Measure).GetMethod("Over");
            return over == null ? null : (Func<ISimulation, bool>)Delegate.CreateDelegate(typeof(Func<ISimulation, bool>), over);
        }

        /// <summary>Why a round of the stand-in may not be written there, or null. In a game it goes into .studio: nobody has recorded it, so it is none of the tapes in tests/.</summary>
        public static string NoPlaceForARound(string path)
        {
            string full = Path.GetFullPath(path), inside = "";
            if (!full.EndsWith(".json", StringComparison.Ordinal)) return "--play writes a .json file, and not " + path;
            for (string folder = full; folder != null; folder = Path.GetDirectoryName(folder))
            {
                if (File.Exists(Path.Combine(folder, "game.json")))
                    return inside == ".studio" ? null : "--play writes into the game's .studio folder or outside of the game, and not to " + path;
                inside = Path.GetFileName(folder);
            }
            return null;
        }

        // ------------------------------------------------------------ arg helpers
        private static readonly string[] ModeFlags = { "--smoke", "--measure", "--tuning-defaults" };   // written bare
        private static readonly string[] ModeOptions = { "--replay", "--record-sample", "--play" };     // written --name=value
        private static readonly string[] Options = { "--ticks", "--seed", "--seeds", "--expect-hash", "--place", "--tuning", "--walk" };
        private static readonly string[] TuningModes = { "--smoke", "--record-sample", "--measure", "--play" };
        private const string ModeList = "--replay, --record-sample, --smoke, --measure, --play, --tuning-defaults";

        /// <summary>
        /// What is wrong with the command line, or null when it is one this program
        /// understands. Checked before anything runs: an argument that is not known
        /// is never ignored, because ignoring it would run a different mode (a
        /// misspelt --measure used to run the unit tests and exit 0).
        /// </summary>
        public static string ArgumentProblem(string[] args)
        {
            List<string> modes = new List<string>();
            List<string> seen = new List<string>();
            bool tuning = false;
            foreach (string arg in args)
            {
                int eq = arg.IndexOf('=');
                string name = eq < 0 ? arg : arg.Substring(0, eq);
                bool isModeFlag = Array.IndexOf(ModeFlags, name) >= 0, isBare = isModeFlag || name == "--changes";
                bool isModeOption = Array.IndexOf(ModeOptions, name) >= 0;
                bool isOption = Array.IndexOf(Options, name) >= 0;
                if (!isBare && !isModeOption && !isOption) return "unknown argument '" + arg + "'";
                if (isBare && eq >= 0) return name + " takes no value, got '" + arg + "'";
                if (!isBare && eq < 0) return name + " needs a value: " + name + "=<value>";
                if (seen.Contains(name)) return name + " was given more than once";
                seen.Add(name);
                if (isModeFlag || isModeOption) modes.Add(name);
                if (name == "--tuning") tuning = true;
            }
            if (modes.Count > 1) return "only one of " + ModeList + " can be given, got " + string.Join(" and ", modes);
            if (seen.Contains("--changes") && !modes.Contains("--replay")) return "--changes is only used by --replay";
            if (seen.Contains("--walk") && !modes.Contains("--play")) return "--walk is only used by --play=<file.json>, where its recording goes";
            if (tuning && (modes.Count == 0 || Array.IndexOf(TuningModes, modes[0]) < 0))
            {
                return "--tuning is only used by --smoke, --record-sample, --measure and --play"
                    + (modes.Count == 0 ? "; no mode was given" : ", not by " + modes[0]);
            }
            return null;
        }

        /// <summary>The seeds of <c>--seeds=1,2,3</c>, in the order given. A seed listed twice is refused.</summary>
        public static List<int> ParseSeeds(string seedList)
        {
            if (string.IsNullOrEmpty(seedList)) throw new ArgumentException("--measure needs --seeds=1,2,3");
            List<int> seeds = new List<int>();
            foreach (string part in seedList.Split(','))
            {
                int seed;
                if (!int.TryParse(part, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out seed))
                    throw new ArgumentException("--seeds must be whole numbers separated by commas, got '" + seedList + "'");
                // The same seed twice is the same match twice: it would count double in an average.
                if (seeds.Contains(seed))
                    throw new ArgumentException("--seeds lists " + seed.ToString(CultureInfo.InvariantCulture) + " more than once, got '" + seedList + "'");
                seeds.Add(seed);
            }
            return seeds;
        }

        private static int ParseTicks(string text)
        {
            int ticks;
            if (!int.TryParse(text, NumberStyles.None, CultureInfo.InvariantCulture, out ticks) || ticks < 1)
                throw new ArgumentException("--ticks must be a whole number of at least 1, got '" + text + "'");
            return ticks;
        }

        private static string Arg(string[] args, string name)
        {
            string prefix = name + "=";
            foreach (string a in args)
            {
                if (a.StartsWith(prefix, StringComparison.Ordinal)) return a.Substring(prefix.Length);
            }
            return null;
        }

        private static int IntArg(string[] args, string name, int fallback)
        {
            string v = Arg(args, name);
            int parsed;
            return v != null && int.TryParse(v, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out parsed) ? parsed : fallback;
        }
    }
}
