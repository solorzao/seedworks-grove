// Controls: C8 (boot smoke), C9 (determinism), C21 (bug-to-regression).
// What holds for every game, whatever its rules are: no ticket has to touch or read this file. A game's own tests lie in
// Tests.cs and in a file for each of its places and parts (ForestTests.cs), and who plays it here in Measure.cs. The names and
// values of its numbers are asked of the game itself.
// Those tests use what stands under "helpers" below:
//   Check(ok, "what is wrong otherwise"), Equal(expected, actual, "what it is")
//   Scripted(seed, ticks): a tape of Measure.Script. StepThrough(world, tape, () => after each step), HashOf(tape), GameOnlyHash(world)
//   Press(world, "name", 1): one step with this command of player 1. It fails at once for an action that Measure.Script never presses,
//   and says which there are: the rules pass over a name that they do not know, and nobody sees why nothing happened
//   ArgumentRefusal(tuning): why the game refuses these numbers, or null. Program.Measured(seed, ticks, tuning): counters of the stand-in
//
// Rule: tests are plain methods in a list; a failed Check throws. There is no
// test framework on purpose (no NuGet offline).
//
// Protected by control C5: the builder role may not edit this file.

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using Game.Sim;

namespace SimTests
{
    public sealed class CheckFailed : Exception
    {
        public CheckFailed(string message) : base(message) { }
    }

    public static class EveryGame
    {
        private static readonly KeyValuePair<string, Action>[] General =
        {
            T("Rng: same seed gives same sequence", RngReproducible),
            T("Rng: different seeds give different sequences", RngSeedsDiffer),
            T("Rng: NextInt and NextRange stay in range", RngRanges),
            T("Tape: JSON round trip preserves everything", TapeRoundTrip),
            T("Tape: reader tolerates arbitrary whitespace and CRLF", TapeWhitespace),
            T("Tape: reader rejects malformed input", TapeRejectsGarbage),
            T("World: same seed + same tape => same hash", SameSeedSameHash),
            T("World: different seed => different game state", DifferentSeedDifferentState),
            T("World: different commands => different hash", DifferentCommandsDifferentHash),
            T("World: hash is stable across two fresh instances", HashStableAcrossInstances),
            T("World: command arrival order within a tick does not matter", CommandOrderIndependence),
            T("World: live run equals replay from its recorded tape", LiveEqualsReplay),
            T("World: the rules stay sound over long runs on many seeds", RulesStaySound),
            T("Sample tape: replay matches tests/expected.json", SampleMatchesExpected),
            T("Tuning: no values set leaves every hash as it was", TuningUnsetLeavesHash),
            T("Tuning: a set value is in the hashed state", TuningSetValueIsHashed),
            T("Tuning: a different value changes the game", TuningDifferentValueChangesGame),
            T("Tuning: a name the game does not have is refused", TuningUnknownNameRefused),
            T("Tuning: every number has a range and is refused by name beyond it", TuningRanges),
            T("Tuning: the smallest and the largest value of every number play a sound game", TuningEdgesPlay),
            T("Tuning: every default set explicitly plays the same game", TuningDefaultsSetExplicitlyPlaySame),
            T("Tuning: what Values and the defaults hand out cannot change them", TuningHandsOutCopies),
            T("Tuning: every number says to the person who plays what it does", TuningHasItsWords),
            T("Tuning: JSON round trip", TuningJsonRoundTrip),
            T("Tape: tuning survives the JSON round trip", TapeTuningRoundTrip),
            T("Tape: the sample tape matches the file; no tuning means no tuning key", SampleTapeMatchesDiskAndNoTuningNoKey),
            T("Counters: do not change the hash", CountersDoNotChangeHash),
            T("Counters: a match reports every one of them, from zero on", CountersReported),
            T("Counters: Start begins a fresh match at zero", CountersZeroedByStart),
            T("Measure: same input, same output", MeasureRepeatable),
            T("Runner: every documented invocation is accepted", RunnerAcceptsDocumentedArguments),
            T("Runner: unknown arguments and conflicting modes are refused", RunnerRefusesBadArguments),
            T("Runner: --seeds refuses duplicates and non-numbers", RunnerRefusesBadSeeds),
            T("Talk: what is said stands in the file as it has to, and no speaker has two names", TalkIsWritten),
            T("Talk: every moment of the file is reached by the rules, or the file says that it is not in the game yet", TalkIsReached),
            T("Talk: a line comes letter by letter, and the key shows all of it, then the next", TalkIsTurned),
            T("Talk: whatever one answers, it goes on, and a wrong answer in the file is named with its line", TalkIsAnswered),
            T("Journal: what is written once stands there once, it is new until it was seen, and nothing goes on while one reads", JournalIsKept),
            T("Lives: everybody finds a way to where they are at each hour, and what they say is meant for something that can happen", LivesAreWritten),
            T("Lives: a whole day goes by, and nobody stands in a wall, in somebody else or waits for ever", LivesGoOn),
            T("Places: in each of them the stand-in comes to its end, into the next one and back again", NobodyGetsStuck),
            T("Places: each has a recorded game of its own, that no place beside it can change", EachPlaceHasATape),
            T("Play: the stand-in plays a round, and its recording ends the same way", PlayedRoundIsATape),
            T("Play: a round of the stand-in never becomes one of the game's own tapes", PlayedRoundStaysOutOfTheGame),
            T("Walk: every walk in tests/walks comes to its end", WalksComeToTheirEnd),
            T("Walk: its recording ends where it ended, and a line that cannot be done says what the state was", WalkIsATape),
        };

        /// <summary>The game's own tests: the list All of Tests, and that of each other class here, such as ForestTests in Tests. Nobody lists these classes.</summary>
        public static KeyValuePair<string, Action>[] Own()
        {
            return typeof(Tests).Assembly.GetTypes().OrderBy(one => one == typeof(Tests) ? "" : one.FullName, StringComparer.Ordinal)
                .Select(one => one.GetField("All", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic))
                .Where(all => all != null && all.FieldType == typeof(KeyValuePair<string, Action>[]))
                .SelectMany(all => (KeyValuePair<string, Action>[])all.GetValue(null)).ToArray();
        }

        public static int RunAll()
        {
            KeyValuePair<string, Action>[] own = Own();
            if (own.Length == 0)
            {
                // Tests that prove nothing about the game itself are a failure, not a pass (C8).
                Console.WriteLine("NO TESTS RAN: the game has no test of its own");
                return 1;
            }
            List<KeyValuePair<string, Action>> all = new List<KeyValuePair<string, Action>>(own);
            all.AddRange(General);
            int failed = 0;
            foreach (KeyValuePair<string, Action> test in all)
            {
                try
                {
                    test.Value();
                    Console.WriteLine("  PASS  " + test.Key);
                }
                catch (Exception ex)
                {
                    failed++;
                    Console.WriteLine("  FAIL  " + test.Key);
                    Console.WriteLine("        " + ex.GetType().Name + ": " + ex.Message);
                }
            }
            Console.WriteLine(failed == 0 ? "ALL " + all.Count + " TESTS PASSED" : failed + " of " + all.Count + " TESTS FAILED");
            return failed == 0 ? 0 : 1;
        }

        public static KeyValuePair<string, Action> T(string name, Action body)
        {
            return new KeyValuePair<string, Action>(name, body);
        }

        // ---------------------------------------------------------------- tiny asserts
        public static void Check(bool condition, string message)
        {
            if (!condition) throw new CheckFailed(message);
        }

        public static void Equal<TValue>(TValue expected, TValue actual, string what)
        {
            if (!EqualityComparer<TValue>.Default.Equals(expected, actual))
                throw new CheckFailed(what + ": expected <" + expected + "> but was <" + actual + ">");
        }

        // ---------------------------------------------------------------- helpers
        public static Tape Scripted(int seed, int ticks)
        {
            return Program.ScriptedTape(seed, ticks);
        }

        public static string HashOf(Tape tape)
        {
            return tape.Replay().StateHash();
        }

        private static string SimOnlyHash(int seed, int ticks)
        {
            World w = GameFactory.CreateWorld(seed);
            for (int i = 0; i < ticks; i++) w.Step();
            StateWriter sw = new StateWriter();
            w.Sim.Write(sw); // game state only: excludes seed/rng so equal hashes cannot be blamed on the seed field
            return sw.Hash();
        }

        /// <summary>Step <paramref name="world"/> through every tick of <paramref name="tape"/>, feeding its commands.</summary>
        public static void StepThrough(World world, Tape tape, Action afterStep = null)
        {
            List<Command> batch = new List<Command>();
            int next = 0;
            for (int t = 0; t < tape.Ticks; t++)
            {
                batch.Clear();
                while (next < tape.Entries.Count && tape.Entries[next].Tick == t)
                {
                    batch.Add(tape.Entries[next].Command);
                    next++;
                }
                world.Step(batch);
                if (afterStep != null) afterStep();
            }
        }

        /// <summary>One step of the world with this command of player 1. What the rules are to pass over goes through world.Step.</summary>
        public static void Press(World world, string action, int value = 1)
        {
            if (_actions == null)
            {
                _actions = new SortedSet<string>(StringComparer.Ordinal);
                for (int seed = 1; seed <= 3; seed++) foreach (Tape.Entry entry in Scripted(seed, 3600).Entries) _actions.Add(entry.Command.Action);
            }
            Check(_actions.Contains(action), "no action is called \"" + action + "\". There are: " + string.Join(", ", _actions)
                + ". (Measure.Script presses these; a new one belongs there first)");
            world.Step(new[] { new Command(1, action, value) });
        }

        private static SortedSet<string> _actions; // all that Measure.Script presses

        /// <summary>Hash of the game's own state only: no seed, no rng, no tuning lines.</summary>
        public static string GameOnlyHash(World world)
        {
            StateWriter sw = new StateWriter();
            world.Sim.Write(sw);
            return sw.Hash();
        }

        public static string ArgumentRefusal(Tuning tuning)
        {
            try { GameFactory.CreateWorld(1, tuning); }
            catch (ArgumentException ex) { return ex.Message; }
            return null;
        }

        /// <summary>Usable values that are not the game's own, a few for each of its numbers.</summary>
        private static IEnumerable<Tuning> Others()
        {
            foreach (KeyValuePair<string, int> own in GameFactory.TuningDefaults())
            {
                foreach (int value in new[] { own.Value / 2, own.Value * 2, own.Value - 1, own.Value + 1, 0 })
                {
                    Tuning other = Tuning.Of(own.Key, value);
                    if (value != own.Value && ArgumentRefusal(other) == null) yield return other;
                }
            }
        }

        /// <summary>The last usable value of a number on the way from its default to one that is refused.</summary>
        public static int Edge(string name, int usable, int refused)
        {
            while (Math.Abs((long)refused - usable) > 1)
            {
                int middle = (int)(((long)refused + usable) / 2);
                if (ArgumentRefusal(Tuning.Of(name, middle)) == null) usable = middle; else refused = middle;
            }
            return usable;
        }

        private static void StaysSound(Tape tape)
        {
            World w = GameFactory.CreateWorld(tape.Seed, tape.Tuning);
            StepThrough(w, tape, () =>
            {
                string problem = w.Sim.Validate();
                Check(problem == null, tape.Tuning.ToJson().Trim() + " seed " + tape.Seed + " tick " + (w.Tick - 1) + ": " + problem);
            });
        }

        public static string FindProjectRoot()
        {
            foreach (string start in new[] { Directory.GetCurrentDirectory(), AppContext.BaseDirectory })
            {
                DirectoryInfo dir = new DirectoryInfo(start);
                while (dir != null)
                {
                    if (File.Exists(Path.Combine(dir.FullName, "game.json"))) return dir.FullName;
                    dir = dir.Parent;
                }
            }
            throw new CheckFailed("could not locate game.json above the working directory");
        }

        // ---------------------------------------------------------------- tests
        private static void RngReproducible()
        {
            Rng a = new Rng(42);
            Rng b = new Rng(42);
            for (int i = 0; i < 1000; i++) Equal(a.NextUInt(), b.NextUInt(), "draw " + i);
            Equal(a.State, b.State, "final state");
        }

        private static void RngSeedsDiffer()
        {
            Rng a = new Rng(1);
            Rng b = new Rng(2);
            bool anyDifferent = false;
            for (int i = 0; i < 16; i++) anyDifferent |= a.NextUInt() != b.NextUInt();
            Check(anyDifferent, "seeds 1 and 2 produced identical output");

            Rng zero = new Rng(0); // must not get stuck at the all-zero xorshift state
            Check(zero.NextUInt() != 0 || zero.NextUInt() != 0, "seed 0 produced zeros");
        }

        private static void RngRanges()
        {
            Rng r = new Rng(7);
            for (int i = 0; i < 5000; i++)
            {
                int n = r.NextInt(10);
                Check(n >= 0 && n < 10, "NextInt out of range: " + n);
                int m = r.NextRange(-600, 600);
                Check(m >= -600 && m <= 600, "NextRange out of range: " + m);
            }
        }

        private static void TapeRoundTrip()
        {
            Tape tape = Scripted(99, 300);
            tape.Add(5, new Command(2, "say \"hi\"\\\n\t", -7)); // escapes survive
            string json = tape.ToJson();
            Tape back = Tape.FromJson(json);
            Equal(tape.Seed, back.Seed, "seed");
            Equal(tape.Ticks, back.Ticks, "ticks");
            Equal(tape.Entries.Count, back.Entries.Count, "command count");
            for (int i = 0; i < tape.Entries.Count; i++)
            {
                Equal(tape.Entries[i].Tick, back.Entries[i].Tick, "tick #" + i);
                Equal(tape.Entries[i].Command.Player, back.Entries[i].Command.Player, "player #" + i);
                Equal(tape.Entries[i].Command.Action, back.Entries[i].Command.Action, "action #" + i);
                Equal(tape.Entries[i].Command.Value, back.Entries[i].Command.Value, "value #" + i);
            }
            Equal(json, back.ToJson(), "re-serialised json");
        }

        private static void TapeWhitespace()
        {
            string messy = "\uFEFF \r\n\t{ \"commands\" :\r\n [ [ 0 ,1,\r\n \"move\" , -1 ] ,[3,2,\"move\",1]\n] ,\n\"ticks\":\t10 , \"seed\" : 5 }  \r\n";
            Tape t = Tape.FromJson(messy);
            Equal(5, t.Seed, "seed");
            Equal(10, t.Ticks, "ticks");
            Equal(2, t.Entries.Count, "commands");
            Equal(-1, t.Entries[0].Command.Value, "first value");
            Equal(2, t.Entries[1].Command.Player, "second player");

            Tape empty = Tape.FromJson("{\"seed\":1,\"ticks\":0,\"commands\":[]}");
            Equal(0, empty.Entries.Count, "empty tape commands");
        }

        private static void TapeRejectsGarbage()
        {
            string[] bad =
            {
                "", "{", "[]", "{\"seed\":1}", "{\"seed\":1.5,\"ticks\":1,\"commands\":[]}",
                "{\"seed\":1,\"ticks\":1,\"commands\":[[0,1,\"move\"]]}",
                "{\"seed\":1,\"ticks\":1,\"commands\":[]} trailing",
                "{\"seed\":1,\"ticks\":-5,\"commands\":[]}",
            };
            foreach (string text in bad)
            {
                bool threw = false;
                try { Tape.FromJson(text); }
                catch (FormatException) { threw = true; }
                Check(threw, "accepted malformed tape: " + text);
            }
        }

        private static void SameSeedSameHash()
        {
            Tape tape = Scripted(1234, 500);
            Equal(HashOf(tape), HashOf(tape), "hash of two replays");
        }

        private static void DifferentSeedDifferentState()
        {
            HashSet<string> distinct = new HashSet<string>();
            for (int seed = 1; seed <= 8; seed++) distinct.Add(SimOnlyHash(seed, 200));
            World w = GameFactory.CreateWorld(1);
            StepThrough(w, Scripted(1, 3600));
            bool draws = !w.CanonicalState().Contains("rng=" + new Rng(1).State + "\n"); // some games leave nothing to chance
            Check(distinct.Count > 1 || !draws, "8 different seeds all gave the same game state: RNG is not wired in");
            Check(HashOf(Scripted(1, 100)) != HashOf(Scripted(2, 100)), "full hash did not change with seed");
        }

        private static void DifferentCommandsDifferentHash()
        {
            Tape idle = new Tape();
            idle.Seed = 5;
            idle.Ticks = 600;
            Check(HashOf(idle) != HashOf(Scripted(5, 600)), "the commands of the scripted player did not change the state");
        }

        private static void HashStableAcrossInstances()
        {
            World w1 = GameFactory.CreateWorld(2024);
            World w2 = GameFactory.CreateWorld(2024);
            Equal(w1.StateHash(), w2.StateHash(), "hash before any step");
            List<Command> input = SomeCommands();
            for (int i = 0; i < 250; i++)
            {
                w1.Step(input);
                w2.Step(input); // interleaved on purpose: catches hidden shared static state
            }
            Equal(w1.StateHash(), w2.StateHash(), "hash after 250 interleaved steps");
            Equal(w1.CanonicalState(), w2.CanonicalState(), "canonical text");
        }

        /// <summary>Different ones for one tick: of the scripted player, the same of a second one, and one that no game knows.</summary>
        private static List<Command> SomeCommands()
        {
            List<Command> some = new List<Command>();
            foreach (Tape.Entry entry in Scripted(77, 3600).Entries)
            {
                if (some.Count < 6 && !some.Exists(one => one.ToString() == entry.Command.ToString()))
                {
                    some.Add(entry.Command);
                    some.Add(new Command(2, entry.Command.Action, entry.Command.Value));
                }
            }
            Check(some.Count > 0, "the scripted player does nothing in 3600 ticks (Script in Measure.cs)");
            some.Add(new Command(2, "noop", 3));
            return some;
        }

        private static void CommandOrderIndependence()
        {
            List<Command> forward = SomeCommands();
            List<Command> reversed = new List<Command>(forward);
            reversed.Reverse();
            List<Command> shuffled = forward.GetRange(1, forward.Count - 1);
            shuffled.Insert(shuffled.Count / 2, forward[0]);

            World a = GameFactory.CreateWorld(77);
            World b = GameFactory.CreateWorld(77);
            World c = GameFactory.CreateWorld(77);
            for (int i = 0; i < 120; i++)
            {
                a.Step(forward);
                b.Step(reversed);
                c.Step(shuffled);
            }
            Equal(a.StateHash(), b.StateHash(), "forward vs reversed");
            Equal(a.StateHash(), c.StateHash(), "forward vs shuffled");
        }

        private static void LiveEqualsReplay()
        {
            Tape recorded = new Tape();
            recorded.Seed = 31337;
            World live = GameFactory.CreateWorld(recorded.Seed);
            Rng input = new Rng(4);
            for (int t = 0; t < 1200; t++)
            {
                List<Command> cmds = new List<Command>();
                Measure.StandIn(live.Sim, t, input, cmds);
                foreach (Command c in cmds) recorded.Add(live.Tick, c); // exactly what SimRunner does in Godot
                live.Step(cmds);
            }
            Check(recorded.Entries.Count > 0, "the stand-in does nothing in 1200 ticks (StandIn in Measure.cs)");
            recorded.Ticks = live.Tick;
            Tape reloaded = Tape.FromJson(recorded.ToJson());
            Equal(live.StateHash(), reloaded.Replay().StateHash(), "live vs replay-from-json");
        }

        private static void RulesStaySound()
        {
            for (int seed = 1; seed <= 6; seed++) StaysSound(Scripted(seed * 101, 4000));
        }

        private static void SampleMatchesExpected()
        {
            string root = FindProjectRoot();
            string tapePath = Path.Combine(root, "tests", "tapes", "sample.json");
            string expectedPath = Path.Combine(root, "tests", "expected.json");
            Check(File.Exists(tapePath), "missing " + tapePath);
            Check(File.Exists(expectedPath), "missing " + expectedPath);

            Dictionary<string, object> expected = MiniJson.Parse(File.ReadAllText(expectedPath)) as Dictionary<string, object>;
            Check(expected != null && expected.ContainsKey("sample.json"), "expected.json has no entry for sample.json");
            string actual = Tape.Load(tapePath).Replay().StateHash();
            Equal((string)expected["sample.json"], actual, "sample.json hash");
        }

        // ---------------------------------------------------------------- tuning
        private static void TuningUnsetLeavesHash()
        {
            Tape tape = Scripted(12345, 600);
            World plain = GameFactory.CreateWorld(12345);
            World withDefault = GameFactory.CreateWorld(12345, Tuning.Default);
            StepThrough(plain, tape);
            StepThrough(withDefault, tape);
            Equal(plain.StateHash(), withDefault.StateHash(), "hash with no tuning vs Tuning.Default");
            Equal(plain.CanonicalState(), withDefault.CanonicalState(), "canonical text");
            Check(!withDefault.CanonicalState().Contains("tuning."), "an unset tuning wrote a line:\n" + withDefault.CanonicalState());
        }

        private static void TuningSetValueIsHashed()
        {
            World unset = GameFactory.CreateWorld(12345);
            foreach (KeyValuePair<string, int> own in GameFactory.TuningDefaults())
            {
                World set = GameFactory.CreateWorld(12345, Tuning.Of(own.Key, own.Value)); // the default value, but set
                Check(set.CanonicalState().Contains("tuning." + own.Key + "=" + own.Value + "\n"), "set value missing from the state:\n" + set.CanonicalState());
                Check(unset.StateHash() != set.StateHash(), "a set value did not change the hash");
                Equal(GameOnlyHash(unset), GameOnlyHash(set), "game state with the default value of " + own.Key + " set");
            }
        }

        private static void TuningDifferentValueChangesGame()
        {
            if (GameFactory.TuningDefaults().Count == 0) return; // a game without numbers
            string own = GameOnlyHashAfter(Tuning.Default, 3600);
            // Game state only, so the difference cannot be the tuning line itself.
            foreach (Tuning other in Others()) if (GameOnlyHashAfter(other, 3600) != own) return;
            throw new CheckFailed("whatever number is changed, the scripted player gets the same game");
        }

        private static void TuningRanges()
        {
            foreach (KeyValuePair<string, int> own in GameFactory.TuningDefaults())
            {
                foreach (int beyond in new[] { int.MinValue, int.MaxValue })
                {
                    string message = ArgumentRefusal(Tuning.Of(own.Key, beyond));
                    Check(message != null, own.Key + " was accepted as " + beyond);
                    Check(message.Contains(own.Key), "refusal of " + beyond + " does not name " + own.Key + ": " + message);
                }
            }
        }

        private static void TuningEdgesPlay()
        {
            foreach (KeyValuePair<string, int> own in GameFactory.TuningDefaults())
            {
                foreach (int beyond in new[] { int.MinValue, int.MaxValue })
                {
                    Tape tape = Scripted(1, 4000);
                    tape.Tuning = Tuning.Of(own.Key, Edge(own.Key, own.Value, beyond));
                    StaysSound(tape);
                }
            }
        }

        private static void TuningUnknownNameRefused()
        {
            string message = ArgumentRefusal(Tuning.Of("no_such", 1));
            Check(message != null, "a name the game does not have was accepted");
            Check(message.Contains("no_such"), "refusal does not name the value: " + message);
        }

        private static void TuningDefaultsSetExplicitlyPlaySame()
        {
            Tuning all = Tuning.Default;
            foreach (KeyValuePair<string, int> kv in GameFactory.TuningDefaults()) all = all.With(kv.Key, kv.Value);
            Tape tape = Scripted(12345, 3600);
            World unset = GameFactory.CreateWorld(12345);
            World set = GameFactory.CreateWorld(12345, all);
            StepThrough(unset, tape);
            StepThrough(set, tape);
            Equal(GameOnlyHash(unset), GameOnlyHash(set), "game state after 3600 ticks, defaults unset vs set explicitly");
            Check(unset.StateHash() != set.StateHash() || all.Equals(Tuning.Default), "explicitly set values are missing from the full hash");
        }

        private static void TuningHasItsWords()
        {
            Numbers numbers = GameFactory.TuningDefaults() as Numbers;
            if (numbers == null) return; // an older game that lists them in another way: the person sees their names
            HashSet<string> said = new HashSet<string>();
            foreach (Number one in numbers.InOrder)
            {
                string words = one.Words ?? "";
                Check(words.Trim().Length >= 5 && !words.Contains('_') && char.IsUpper(words[0]), one.Name + " has no words that somebody who plays understands: \"" + words + "\"");
                Check(words.Length <= 50, "the words of " + one.Name + " do not fit beside its slider (50 characters): " + words);
                Check(said.Add(words), "two numbers say the same: " + words);
                Check(one.Low < one.High, one.Name + " has nowhere to go: from " + one.Low + " to " + one.High);
            }
        }

        private static string FlatDefaults()
        {
            List<string> parts = new List<string>();
            foreach (KeyValuePair<string, int> kv in GameFactory.TuningDefaults()) parts.Add(kv.Key + "=" + kv.Value);
            return string.Join(" ", parts);
        }

        private static void TuningHandsOutCopies()
        {
            // Tuning.Default is shared by every world: nobody may reach its dictionary.
            object values = Tuning.Default.Values;
            Check(!(values is IDictionary<string, int>), "Tuning.Default.Values hands out a dictionary");
            Check(!(values is ICollection<KeyValuePair<string, int>>), "Tuning.Default.Values hands out a collection that can be added to");
            Tuning one = Tuning.Of("some_number", 900);
            object oneValues = one.Values;
            ICollection<KeyValuePair<string, int>> writable = oneValues as ICollection<KeyValuePair<string, int>>;
            if (writable != null && !writable.IsReadOnly) writable.Clear();
            Equal(900, one.Get("some_number", -1), "a set value after trying to clear Values");
            Equal("{}\n", Tuning.Default.ToJson(), "Tuning.Default after the attempts");
            Check(!Tuning.Default.IsSet("some_number"), "Tuning.Default gained a value");

            // The game's table of defaults: what is handed out is a copy.
            string before = FlatDefaults();
            string gameBefore = GameOnlyHashAfter(Tuning.Default, 600);
            IReadOnlyList<KeyValuePair<string, int>> handed = GameFactory.TuningDefaults();
            IList<KeyValuePair<string, int>> list = handed as IList<KeyValuePair<string, int>>;
            if (list != null)
            {
                for (int i = 0; i < list.Count; i++)
                {
                    try { list[i] = new KeyValuePair<string, int>(list[i].Key, 1); }
                    catch (NotSupportedException) { } // read-only is as good as a copy
                }
            }
            Equal(before, FlatDefaults(), "defaults after writing into what was handed out");
            foreach (KeyValuePair<string, int> own in GameFactory.TuningDefaults())
                Check(ArgumentRefusal(Tuning.Of(own.Key, own.Value)) == null, own.Key + " stopped being known");
            Equal(gameBefore, GameOnlyHashAfter(Tuning.Default, 600), "the default game after writing into what was handed out");

            string[] counters = GameFactory.CounterNames();
            string names = string.Join(",", counters);
            for (int i = 0; i < counters.Length; i++) counters[i] = "changed";
            Equal(names, string.Join(",", GameFactory.CounterNames()), "counter names after writing into a copy");
        }

        public static string GameOnlyHashAfter(Tuning tuning, int ticks)
        {
            Tape tape = Scripted(12345, ticks);
            World w = GameFactory.CreateWorld(12345, tuning);
            StepThrough(w, tape);
            return GameOnlyHash(w);
        }

        private static void TuningJsonRoundTrip()
        {
            Tuning t = Tuning.Of("speed", 900).With("a_zone", 0).With("gain", -3);
            Equal("{\"a_zone\": 0, \"gain\": -3, \"speed\": 900}\n", t.ToJson(), "json text");
            Tuning back = Tuning.FromJson(t.ToJson());
            Check(back.Equals(t), "round trip changed the tuning: " + back.ToJson());
            Equal(t.ToJson(), back.ToJson(), "re-serialised json");
            Equal("{}\n", Tuning.Default.ToJson(), "empty tuning json");
            Check(Tuning.FromJson("{}").Equals(Tuning.Default), "{} is not the default tuning");
            Check(!t.Equals(Tuning.Default), "a set tuning equals the default");
            Check(!t.Equals(t.With("speed", 901)), "tunings with different values are equal");

            string[] bad =
            {
                "{\"speed\": 1.5}",            // non-integer
                "{\"speed\": \"900\"}",        // string value
                "{\"speed\": {\"v\": 900}}",   // nested object
                "[900]",                              // non-object top level
                "900",
                "{\"speed\": 99999999999}",    // outside int range
            };
            foreach (string text in bad)
            {
                bool threw = false;
                try { Tuning.FromJson(text); }
                catch (FormatException) { threw = true; }
                Check(threw, "accepted malformed tuning: " + text);
            }
        }

        // ---------------------------------------------------------------- tapes with tuning
        private static void TapeTuningRoundTrip()
        {
            Tuning tuning = Tuning.Default;
            foreach (Tuning other in Others()) { tuning = other; break; }
            if (tuning.Equals(Tuning.Default)) return; // a game without numbers
            Tape tape = Scripted(7, 400);
            string plainHash = HashOf(tape);
            tape.Tuning = tuning;

            World live = GameFactory.CreateWorld(7, tuning);
            StepThrough(live, tape);

            string json = tape.ToJson();
            Check(json.Contains("  \"ticks\": 400,\n  \"tuning\": " + tuning.ToJson().Trim() + ",\n  \"commands\": ["),
                "no tuning object after ticks:\n" + json.Substring(0, Math.Min(120, json.Length)));
            Tape back = Tape.FromJson(json);
            Check(back.Tuning.Equals(tuning), "tuning changed in the round trip: " + back.Tuning.ToJson());
            Equal(json, back.ToJson(), "re-serialised json");
            Equal(live.StateHash(), back.Replay().StateHash(), "live world vs replay of the reloaded tape");
            Check(plainHash != back.Replay().StateHash(), "the tape's tuning did not reach the replayed world");

            string[] bad =
            {
                "{\"seed\":1,\"ticks\":1,\"tuning\":[900],\"commands\":[]}",
                "{\"seed\":1,\"ticks\":1,\"tuning\":{\"speed\":\"900\"},\"commands\":[]}",
                "{\"seed\":1,\"ticks\":1,\"tuning\":null,\"commands\":[]}",
            };
            foreach (string text in bad)
            {
                bool threw = false;
                try { Tape.FromJson(text); }
                catch (FormatException) { threw = true; }
                Check(threw, "accepted a tape with malformed tuning: " + text);
            }
        }

        private static void SampleTapeMatchesDiskAndNoTuningNoKey()
        {
            string path = Path.Combine(FindProjectRoot(), "tests", "tapes", "sample.json");
            // A Windows checkout may hold the file with CRLF line ends; the tape itself is written with LF.
            string onDisk = File.ReadAllText(path).Replace("\r\n", "\n");
            Tape loaded = Tape.FromJson(onDisk);
            Check(loaded.ToJson() == onDisk, "loading and saving sample.json changed it");

            // The sample tape is the scripted tape with the game's own values: none in a new game,
            // the applied ones after `experiment.py apply` recorded it again.
            Tape fresh = Scripted(12345, 600);
            fresh.Tuning = loaded.Tuning;
            Check(fresh.ToJson() == onDisk, "today's sample tape (with the tuning sample.json carries) no longer serialises to tests/tapes/sample.json");

            // Whatever the file on disk holds: no values set means no key at all, and no key loads as no values.
            string plain = Scripted(12345, 600).ToJson();
            Check(!plain.Contains("tuning"), "a tape with no tuning wrote a tuning key");
            Check(Tape.FromJson(plain).Tuning.Equals(Tuning.Default), "a tape with no tuning key loaded with values set");
            Check(onDisk.Contains("\"tuning\"") == !loaded.Tuning.Equals(Tuning.Default),
                "sample.json has a tuning key exactly when it has values set: that no longer holds");
        }

        // ---------------------------------------------------------------- counters and measuring
        private static void CountersDoNotChangeHash()
        {
            Tape tape = Scripted(1, 3600);
            World read = GameFactory.CreateWorld(1);
            World unread = GameFactory.CreateWorld(1);
            long seen = 0;
            StepThrough(read, tape, () => { foreach (KeyValuePair<string, long> kv in Measure.Counters(read.Sim)) seen += kv.Value; });
            StepThrough(unread, tape);
            Check(seen > 0 || GameFactory.CounterNames().Length == 0, "the counters never moved in 3600 ticks");
            Equal(unread.StateHash(), read.StateHash(), "hash after reading the counters every tick");
            Equal(unread.CanonicalState(), read.CanonicalState(), "canonical text");

            // Behind the world's own three lines stand exactly the game's, each with a name.
            StateWriter sw = new StateWriter();
            read.Sim.Write(sw);
            string[] lines = sw.Canonical.Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries);
            foreach (string line in lines) Check(line.IndexOf('=') > 0, "state line without a name: " + line);
            string whole = read.CanonicalState();
            Check(whole.EndsWith(sw.Canonical, StringComparison.Ordinal), "the world's state does not end with the game's lines:\n" + whole);
            Equal(3 + lines.Length, whole.Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries).Length, "lines in the world's state");
        }

        private static void CountersReported()
        {
            List<string> names = new List<string>(GameFactory.CounterNames());
            Check(!names.Contains("ticks"), "the game counts \"ticks\" itself: every game has that counter already, so take it out of CounterNames and out of Measure.Counters");
            int at = 0;
            foreach (KeyValuePair<string, long> kv in Measure.Counters(GameFactory.CreateWorld(1).Sim))
            {
                Check(at < names.Count, "a counter that CounterNames does not name: " + kv.Key);
                Equal(names[at], kv.Key, "counter #" + at);
                Equal(0L, kv.Value, kv.Key + " before any step");
                at++;
            }
            Equal(names.Count, at, "number of counters");

            SortedDictionary<string, long> c = Program.Measured(1, 3600, Tuning.Default);
            names.Add("ticks");
            names.Sort(StringComparer.Ordinal);
            Equal(string.Join(",", names), string.Join(",", c.Keys), "counter names");
            Equal(3600L, c["ticks"], "ticks");
        }

        private static void CountersZeroedByStart()
        {
            World w = GameFactory.CreateWorld(3);
            StepThrough(w, Scripted(3, 6000));
            long before = 0;
            foreach (KeyValuePair<string, long> kv in Measure.Counters(w.Sim)) before += kv.Value;
            Check(before > 0 || GameFactory.CounterNames().Length == 0, "the counters never moved in 6000 ticks");

            w.Sim.Start(new Rng(3));
            foreach (KeyValuePair<string, long> kv in Measure.Counters(w.Sim)) Equal(0L, kv.Value, kv.Key + " after Start");

            // A restarted game is the game a fresh world starts with.
            Equal(GameOnlyHash(GameFactory.CreateWorld(3)), GameOnlyHash(w), "game state after Start vs a fresh world");
        }

        private static void MeasureRepeatable()
        {
            string own = Measured(Tuning.Default, 1, 2, 3);
            Equal(own, Measured(Tuning.Default, 1, 2, 3), "the same three seeds twice");
            HashSet<string> distinct = new HashSet<string>();
            for (int seed = 1; seed <= 8; seed++) distinct.Add(Measured(Tuning.Default, seed));
            Check(distinct.Count > 1, "seeds 1 to 8 all measured the same: in a game without chance the stand-in has to use the chance it is given (StandIn in Measure.cs)");
            if (GameFactory.TuningDefaults().Count == 0) return; // a game without numbers
            foreach (Tuning other in Others()) if (Measured(other, 1, 2, 3) != own) return;
            throw new CheckFailed("whatever number is changed, the stand-in measures the same");
        }

        private static string Measured(Tuning tuning, params int[] seeds)
        {
            List<string> lines = new List<string>();
            foreach (int seed in seeds) lines.Add(Flat(Program.Measured(seed, 3600, tuning)));
            return string.Join("\n", lines);
        }

        // ---------------------------------------------------------------- the runner's arguments
        private static void RunnerAcceptsDocumentedArguments()
        {
            string[][] good =
            {
                new string[0],
                new[] { "--smoke" },
                new[] { "--smoke", "--ticks=600" },                     // tools/checks.py
                new[] { "--smoke", "--ticks=600", "--seed=7", "--tuning=t.json" },
                new[] { "--replay=tape.json" },                         // tools/checks.py
                new[] { "--replay=tape.json", "--expect-hash=abc" },
                new[] { "--record-sample=out.json" },
                new[] { "--record-sample=out.json", "--tuning=t.json" },
                new[] { "--tuning-defaults" },
                new[] { "--play=round.json" },                          // tools/godot_run.py picture --played
                new[] { "--play=round.json", "--seed=2", "--ticks=900", "--tuning=t.json" },
                new[] { "--record-sample=b.json", "--place=2" },
                new[] { "--play=round.json", "--walk=a.txt" },
                new[] { "--replay=t.json", "--changes" },
                new[] { "--measure", "--seeds=1,2,3", "--ticks=3600" },
                new[] { "--measure", "--seeds=1,2,3", "--ticks=3600", "--tuning=t.json" },
                new[] { "--tuning=t.json", "--ticks=3600", "--seeds=1", "--measure" }, // order does not matter
            };
            foreach (string[] args in good)
            {
                string problem = Program.ArgumentProblem(args);
                Check(problem == null, "refused '" + string.Join(" ", args) + "': " + problem);
            }
        }

        private static void RunnerRefusesBadArguments()
        {
            // Each entry: the arguments, then a word the refusal must contain.
            string[][] bad =
            {
                new[] { "--mesure", "--seeds=1", "--mesure" },
                new[] { "--smoke", "--tick=600", "--tick=600" },
                new[] { "--smoke", "--Ticks=600", "--Ticks=600" },
                new[] { "--measure=1", "--measure=1" },
                new[] { "--tuning-defaults=x", "--tuning-defaults=x" },
                new[] { "--replay", "--replay" },                        // a value is needed
                new[] { "--smoke", "--tuning", "--tuning" },
                new[] { "tape.json", "tape.json" },                      // not an option at all
                new[] { "--smoke", "extra", "extra" },
                new[] { "--smoke", "--measure", "--seeds=1", "only one" },
                new[] { "--replay=a.json", "--smoke", "only one" },
                new[] { "--replay=a.json", "--record-sample=b.json", "only one" },
                new[] { "--play=a.json", "--record-sample=b.json", "only one" },
                new[] { "--play", "--play" },
                new[] { "--walk=a.txt", "--walk" },
                new[] { "--play=a.json", "--changes", "--changes" },
                new[] { "--tuning-defaults", "--measure", "--seeds=1", "only one" },
                new[] { "--record-sample=b.json", "--tuning-defaults", "only one" },
                new[] { "--replay=a.json", "--replay=b.json", "--replay" },
                new[] { "--smoke", "--smoke", "--smoke" },
                new[] { "--smoke", "--ticks=1", "--ticks=2", "--ticks" },
                new[] { "--tuning=t.json", "--tuning" },                 // no mode: the tests take no tuning
                new[] { "--replay=a.json", "--tuning=t.json", "--tuning" }, // a tape carries its own
                new[] { "--tuning-defaults", "--tuning=t.json", "--tuning" },
            };
            foreach (string[] item in bad)
            {
                string[] args = new string[item.Length - 1];
                Array.Copy(item, args, args.Length);
                string must = item[item.Length - 1];
                string problem = Program.ArgumentProblem(args);
                Check(problem != null, "accepted '" + string.Join(" ", args) + "'");
                Check(problem.Contains(must), "refusal of '" + string.Join(" ", args) + "' does not mention " + must + ": " + problem);
            }

            // Main turns a refusal into "ERROR: ..." on stderr and exit code 1, and runs nothing.
            TextWriter realOut = Console.Out;
            TextWriter realError = Console.Error;
            StringWriter capturedOut = new StringWriter();
            StringWriter capturedError = new StringWriter();
            int code;
            try
            {
                Console.SetOut(capturedOut);
                Console.SetError(capturedError);
                code = Program.ArgumentProblem(new[] { "--mesure", "--seeds=1" }) == null
                    ? -1 // not refused yet: calling Main would run this whole test list again
                    : Program.Main(new[] { "--mesure", "--seeds=1" });
            }
            finally
            {
                Console.SetOut(realOut);
                Console.SetError(realError);
            }
            Equal(1, code, "exit code for --mesure");
            Check(capturedError.ToString().StartsWith("ERROR: ", StringComparison.Ordinal), "stderr does not start with ERROR: " + capturedError);
            Check(capturedError.ToString().Contains("--mesure"), "stderr does not name the argument: " + capturedError);
            Equal("", capturedOut.ToString(), "stdout for a refused invocation");
        }

        private static void RunnerRefusesBadSeeds()
        {
            Equal("1,2,3", string.Join(",", Program.ParseSeeds("1,2,3")), "seeds 1,2,3");
            Equal("-5,0,7", string.Join(",", Program.ParseSeeds("-5,0,7")), "seeds -5,0,7");
            foreach (string text in new[] { "1,2,1", "3,3", "1,+1", "", "1,,2", "1,x", "1.5", "99999999999" })
            {
                string message = null;
                try { Program.ParseSeeds(text); }
                catch (ArgumentException ex) { message = ex.Message; }
                Check(message != null, "accepted --seeds=" + text);
                Check(message.Contains("--seeds"), "refusal of --seeds=" + text + " does not name --seeds: " + message);
            }
            string duplicate = null;
            try { Program.ParseSeeds("4,9,4"); }
            catch (ArgumentException ex) { duplicate = ex.Message; }
            Check(duplicate != null && duplicate.Contains("4") && duplicate.Contains("more than once"), "duplicate refusal: " + duplicate);
        }

        private static string Flat(SortedDictionary<string, long> counters)
        {
            List<string> parts = new List<string>();
            foreach (KeyValuePair<string, long> kv in counters) parts.Add(kv.Key + "=" + kv.Value);
            return string.Join(" ", parts);
        }

        // ---------------------------------------------------------------- what is said (Assets/Talk.txt). A game without that file passes all of this
        private static void TalkIsWritten()
        {
            Check(Talk.Faults.Count == 0, "Assets/Talk.txt: " + string.Join("; ", Talk.Faults));
            string two = TwoNames(Talk.Moments);
            Check(two == null, "Assets/Talk.txt writes one speaker in two ways: " + two);

            // The reader itself
            List<Talk.Moment> read = Talk.Read("# The fox\r\nFor you: read it.\r\n\r\n## At the gate\r\nOld badger: Look: snow.\r\nFox: Why?\r\n## Later\r\n" + Talk.NotYet + "\r\nold Badger: Hm.", out List<string> faults);
            Check(faults.Count == 0 && read.Count == 2 && read[0].Name == "At the gate" && read[0].Yet && !read[1].Yet, "the moments are not read as they stand there: " + string.Join("; ", faults));
            Equal("Old badger|Look: snow.", read[0].Lines[0].Who + "|" + read[0].Lines[0].Says, "the first line");
            Check(TwoNames(read) != null, "\"Old badger\" and \"old Badger\" are taken for two");
            read = Talk.Read("## A\nOld badger (looks away): The wind (did) it.\nOld badger ( Sad ) : Hm.\nOld badger: Yes (no).", out faults);
            Equal("looks away|sad|", read[0].Lines[0].How + "|" + read[0].Lines[1].How + "|" + read[0].Lines[2].How, "how it is said");
            Check(faults.Count == 0 && read[0].Lines.TrueForAll(line => line.Who == "Old badger") && read[0].Lines[0].Says == "The wind (did) it.", "how it is said belongs to the name or to the words");
            read = Talk.Read("## A\nFox (cross): No.", out faults);
            Check(faults.Count == 1 && new List<string>(Talk.Ways).TrueForAll(faults[0].Contains), "a way that nobody knows is no fault, or the sentence does not name the ways there are");
            Equal("Fox|", read[0].Lines[0].Who + "|" + read[0].Lines[0].How, "a way that nobody knows comes to the figure, which refuses it in the middle of the game");
            read = Talk.Read("## A\n狐（sad）: なぜ？", out faults);
            Equal("狐|sad", read[0].Lines[0].Who + "|" + read[0].Lines[0].How, "a line with the brackets of a Japanese keyboard");
            Check(TwoNames(Talk.Read("## A\nFox: Yes.\n**Fox**: No.", out _)) != null && TwoNames(Talk.Read("## A\n???: Yes.\n...: No.\n狐: No.\n熊: No.", out _)) == null, "a sign beside a name hides that it is the same one, or two names are taken for one");
            foreach (string wrong in new[] { "## A\nno colon", "## A\nFox:", "## A\n: nobody", "## A\n## B\nFox: Yes.", "## A\nFox: Yes.\n## A\nFox: No.", "Fox: Yes.", "## A\nFox (sad: Yes.", "## A\n(sad): Yes.", "## A\nFox (sad) here: Yes.", "## A\nFox (): Yes.", "##A\nFox: Yes.\n## B\nFox: No.", "## A\nFox: Yes.\n##" })
            {
                Talk.Read(wrong, out faults);
                Check(faults.Count > 0, "no fault is found in " + wrong.Replace("\n", " / "));
            }
        }

        private static string TwoNames(IEnumerable<Talk.Moment> moments)
        {
            Dictionary<string, string> known = new Dictionary<string, string>();
            foreach (Talk.Moment moment in moments)
            {
                foreach ((string who, string _) in moment.Lines)
                {
                    string plain = System.Text.RegularExpressions.Regex.Replace(who.ToLowerInvariant(), @"^the\s|[\s\p{P}\p{S}]", "");
                    if (plain == "") plain = who; // "???"
                    if (!known.TryGetValue(plain, out string first)) known[plain] = first = who;
                    if (first != who) return "\"" + first + "\" and \"" + who + "\"";
                }
            }
            return null;
        }

        /// <summary>The recorded games in tests/tapes and a few whole rounds of the stand-in, until nothing is missing. A moment that the stand-in never comes to
        /// needs a stand-in that talks to everybody, or a tape.</summary>
        private static void TalkIsReached()
        {
            HashSet<string> heard = new HashSet<string>(), open = new HashSet<string>();
            Lives lives = (GameFactory.CreateWorld(1).Sim as ILives)?.Lives; // what somebody says by themselves is not for every round: Lives.Faults looks after it
            foreach (Talk.Moment one in Talk.Moments) if (one.Yet && !(lives != null && lives.Means(one.Name))) open.Add(one.Name);
            if (Talk.Moments.Count == 0) return;
            foreach (string file in Directory.GetFiles(Path.Combine(FindProjectRoot(), "tests", "tapes"), "*.json")) Hear(Tape.Load(file), heard);
            string round = Path.Combine(Path.GetTempPath(), "talk-" + Guid.NewGuid().ToString("N") + ".json");
            try
            {
                for (int seed = 1; seed <= 4 && !open.IsSubsetOf(heard); seed++)
                {
                    Played("--play=" + round, "--seed=" + seed);
                    Hear(Tape.Load(round), heard);
                }
            }
            finally
            {
                File.Delete(round);
            }
            foreach (Place place in Places.All) // a round may end long before the last of them
            {
                if (open.IsSubsetOf(heard)) break;
                foreach (int seed in new[] { 101, 202, 303, 12345 }) Hear(Program.InPlace(place.Number, Scripted(seed, 4000)), heard); // who asks a second time
                World world = GameFactory.CreateWorld(1);
                Rng chance = new Rng(1 ^ 0x57A4D);
                world.Step(new[] { new Command(1, "place", place.Number) });
                int after = 0;
                Until(world, () => { Hear(world, heard); return ((IPlaces)world.Sim).Places.Done(place.Number) && ++after > 3600; }, doing => Measure.StandIn(world.Sim, world.Tick, chance, doing),
                    1, "the stand-in does not come to the end of \"" + place.Name + "\"");
            }
            foreach (Talk.Moment one in Talk.Moments)
                if (!(one.Yet && lives != null && lives.Means(one.Name))) Check(one.Yet == heard.Contains(one.Name), one.Yet ? "nobody ever hears \"" + one.Name + "\": neither a tape nor a round of the stand-in comes to it. What the rules do not know yet has the line "
                    + Talk.NotYet + " below its heading in Assets/Talk.txt. (Does the game's Write call Talk.Write?)" : "\"" + one.Name + "\" is in the game by now: take the line " + Talk.NotYet + " out of Assets/Talk.txt");
        }

        private static void Hear(Tape tape, HashSet<string> heard)
        {
            World world = GameFactory.CreateWorld(tape.Seed, tape.Tuning);
            StepThrough(world, tape, () => Hear(world, heard));
        }

        private static void Hear(World world, HashSet<string> heard)
        {
            const string mark = "\ntalk.moment=";
            string state = world.CanonicalState();
            int at = state.IndexOf(mark, StringComparison.Ordinal);
            if (at < 0) return;
            at += mark.Length;
            heard.Add(state.Substring(at, state.IndexOf('\n', at) - at));
        }

        private static void TalkIsTurned()
        {
            Talk talk = new Talk();
            Check(!talk.On && talk.Who == "" && talk.Says == "" && talk.How == "" && talk.Letters == 0 && !talk.Step(true), "somebody talks before anything was begun");
            foreach (Talk.Moment one in Talk.Moments)
            {
                if (one.Lines.Count == 0 || one.Lines.Exists(line => line.Choices.Count > 0 || line.Only != "")) continue; // those come in TalkIsAnswered
                talk.Begin(one.Name);
                foreach (Talk.Line line in one.Lines)
                {
                    string says = line.Says;
                    Equal(line.Who + " (" + line.How + "): " + says, talk.Who + " (" + talk.How + "): " + talk.Says, "the line that is on");
                    Equal(one.Name, talk.Now, "the moment that is on");
                    for (int t = 0; t < 4; t++) Check(talk.Step(true) && talk.Says == says && talk.Letters < 4, "a key that is held down turns the page");
                    talk.Step(false);
                    if (talk.Letters < says.Length) // a short one is whole by now
                    {
                        talk.Step(true);
                        Equal(says.Length, talk.Letters, "letters after the key");
                        Check(talk.On && talk.Step(false), "the key that shows the whole line turns the page, too");
                    }
                    Check(talk.Step(true), "the key after the last letter belongs to the talk");
                }
                Check(!talk.On && !talk.Step(false), "it does not end after its last line");
            }
            string none = null;
            try { talk.Begin("no such moment"); } catch (ArgumentException e) { none = e.Message; }
            Check(none != null && none.Contains("no such moment"), "a moment that the file does not have is begun");
        }

        private static void TalkIsAnswered()
        {
            for (int pick = 1; pick <= 4; pick++) // each answer of this game, as far as one comes with always the same
            {
                Talk talk = new Talk();
                foreach (Talk.Moment one in Talk.Moments)
                {
                    if (one.Lines.Count == 0) continue;
                    talk.Begin(one.Name);
                    for (int t = 0; talk.On; t++)
                    {
                        Check(t < 60000, "\"" + one.Name + "\" never ends when one always says the answer " + pick);
                        int answers = talk.Answers, asks = talk.Asks;
                        talk.Step(new[] { asks > 0 ? new Command(1, "choose", Math.Min(pick, asks)) : new Command(1, "again", t % 2) });
                        Check(talk.Answers == answers + (asks > 0 ? 1 : 0), "an answer is not kept, or one is kept that nobody gave");
                    }
                }
            }
            const string good = "## A\nHanne: Who was it?\n> The cat. [cat]\n  Hanne (sad): No!\n  > Yes.\n    Hanne: Oh.\n  > No.\n> (say nothing)\nHanne: Bye.\n## B\n[cat] Hanne: She is gone.\n[not cat] Hanne: Sit down.";
            List<Talk.Moment> read = Talk.Read(good, out List<string> faults);
            Check(faults.Count == 0, "answers are not read as they stand there: " + string.Join("; ", faults));
            List<Talk.Line> lines = read[0].Lines;
            Equal("2/2/0/0", string.Join("/", lines.ConvertAll(line => line.Choices.Count)), "answers below each line");
            Equal("-1,0/0,0/1,0/-1,0", string.Join("/", lines.ConvertAll(line => line.Under + "," + line.Pick)), "after which answer each line is said");
            Equal("The cat.|cat|(say nothing)", lines[0].Choices[0].Says + "|" + lines[0].Choices[0].Name + "|" + lines[0].Choices[1].Name, "the words and the name of an answer");
            Equal("cat False/cat True", string.Join("/", read[1].Lines.ConvertAll(line => line.Only + " " + line.Not)), "when a line is said");
            foreach ((int row, string wrong) in new[] { (2, "## A\n> Yes."), (2, "## A\nFox: So?\n> Yes."), (7, "## A\nFox: So?\n> 1\n> 2\n> 3\n> 4\n> 5"), (4, "## A\nFox: So?\n> Yes.\n> Yes."), (3, "## A\nFox: So?\n>\n> Yes.\n> No."),
                (3, "## A\nFox: So?\n> Yes. []\n> Yes.\n> No."), (5, "## A\nFox: So?\n> Yes.\n> No.\n[nay] Fox: Oh."), (2, "## A\n[yes Fox: Oh."), (3, "## A\nFox: So?\n> Yes. [yes\n> No."), (4, "## A\nFox: So?\n> Yes.\n> No. [no].\n"),
                (5, "## A\nFox: So?\n> Yes.\n> No.\nFox [Yes.]: Oh."), (8, "## A\nFox: So?\n> Yes.\n> No.\nFox: And?\n> Yes.\n> Never.\n[Yes.] Fox: Good.") })
            {
                Talk.Read(wrong, out faults);
                Check(faults.Exists(fault => fault.StartsWith("line " + row + ": ")), "no fault in line " + row + " of " + wrong.Replace("\n", " / ") + ", but: " + string.Join("; ", faults));
            }
        }

        private static void JournalIsKept()
        {
            Journal book = new Journal();
            Command[] none = { }, key = { new Command(1, "journal", 1) }, right = { new Command(1, "x", 1) }, left = { new Command(1, "turn", -1) };
            Check(!book.Step(none) && book.New == 0 && book.Pages == 1, "an empty journal is not empty");
            book.Clock(2, 615);
            for (int t = 0; t < 3; t++) { book.Want("Find the key", "Hanne", 5000, 6000); book.Learn("It rains."); book.Met("Hanne"); }
            Check(book.All.Count == 3 && book.New == 3 && book.Wants("Find the key") && book.All[0].Day == 2 && book.All[0].Minute == 615, "what is written once stands there more than once, or without its hour");
            book.Done("Find the key"); book.Done("Find the key");
            Check(!book.Wants("Find the key") && book.All.Count == 3, "what is done is still to be done");
            for (int i = 0; i < 9; i++) book.Learn("This is number " + i);
            book.Here(1000, 2000);
            Check(book.Seen(0, 0) && !book.Seen(40, 0) && book.Step(key) && book.Open, "the key does not open it, or one sees farther than one can");
            List<Chapter> sides = new List<Chapter>();
            foreach (Journal.Side one in book.Sides) sides.Add(one.Chapter);
            Equal("Wants Knows Knows Knows Met Blank Map Map", string.Join(" ", sides), "its pages");
            Check(book.Step(right) && book.Page == 0 && book.Step(none) && book.Step(right) && book.Step(right) && book.Page == 1, "a key that is still down from walking turns a page, or one that is held turns more than one");
            Check(book.New == 7, "what was seen is still new, or what was not is no longer: " + book.New);
            book.Step(new[] { new Command(1, "page", 4) });
            Check(book.Page == 3 && book.Step(left) && book.Page == 2 && book.Step(key) && !book.Open && !book.Step(none), "the map is not where its sign leads, or the key does not close the book");
        }

        // ---------------------------------------------------------------- people with a day of their own (Assets/Sim/Lives.cs). A game without them passes this
        private static void LivesAreWritten()
        {
            if (GameFactory.CreateWorld(1).Sim is ILives game) Check(game.Lives.Faults().Count == 0, string.Join("; ", game.Lives.Faults()));
        }

        private static void LivesGoOn()
        {
            if (!(GameFactory.CreateWorld(1).Sim is ILives game)) return;
            Lives lives = game.Lives;
            lives.Start(5);
            for (int t = 0; t < 24 * 60 * lives.Pace; t++)
            {
                lives.Step(1000000000, 1000000000);
                string wrong = lives.Validate();
                Check(wrong == null, "at " + lives.Hour / 1000 + " o'clock " + wrong);
                foreach (Person one in lives.All) Check(one.Waiting < 1200, "at " + lives.Hour / 1000 + " o'clock " + one.Name + " cannot go on at " + one.X + ", " + one.Z);
            }
        }

        // ---------------------------------------------------------------- places (Assets/Sim/Places.cs). A game with one place passes all of this
        private const int Longest = 36000; // ticks in which the stand-in is done with a place

        /// <summary>It finds the places by itself. Measure.Leave says what somebody does who only wants to get out of one.</summary>
        private static void NobodyGetsStuck()
        {
            MethodInfo leave = typeof(Measure).GetMethod("Leave");
            for (int i = 0; i < Places.All.Count; i++)
            {
                Place place = Places.All[i], after = i + 1 < Places.All.Count ? Places.All[i + 1] : null, next = null;
                for (int k = Places.All.Count - 1; k > i && !place.Apart; k--) if (!Places.All[k].Apart) next = Places.All[k]; // a house is no station on the way
                Check(leave != null, "SimTests/Measure.cs has no `public static void Leave(ISimulation game, int way, List<Command> doing)`: what somebody does who only wants out of a place, way 1 to the next, -1 back");
                Check(place.Number > 0 && place.Name != "" && place.Wide >= 960, place.GetType().Name + " needs a number from 1 on, a name, and to be as wide as the picture, 960");
                Check(after == null || place.Number < after.Number, "two places have the number " + place.Number);
                for (int seed = 1; seed <= 4; seed++)
                {
                    World world = GameFactory.CreateWorld(seed);
                    Places places = ((IPlaces)world.Sim).Places;
                    Rng chance = new Rng(seed ^ 0x57A4D);
                    world.Step(new[] { new Command(1, "place", place.Number) });
                    Action<List<Command>> standIn = doing => Measure.StandIn(world.Sim, world.Tick, chance, doing);
                    Until(world, () => places.Done(place.Number), standIn, seed, "the stand-in does not come to the end of \"" + place.Name + "\"");
                    if (place.Apart) Until(world, () => !places.Here.Apart && places.Going == 0, doing => leave.Invoke(null, new object[] { world.Sim, -1, doing }), seed, "nobody comes out of \"" + place.Name + "\" again");
                    if (next == null) continue;
                    Until(world, () => places.Here.Number == next.Number && places.Going == 0, standIn, seed, "the stand-in does not go on from \"" + place.Name + "\" to \"" + next.Name + "\"");
                    Until(world, () => places.Here.Number == place.Number && places.Going == 0, doing => leave.Invoke(null, new object[] { world.Sim, -1, doing }), seed,
                        "nobody comes back from \"" + next.Name + "\" to \"" + place.Name + "\"");
                    Check(places.Done(place.Number), "\"" + place.Name + "\" was done, and is not any more when one comes back");
                }
                for (int seed = 1; seed <= 3; seed++) StaysSound(Program.InPlace(place.Number, Scripted(seed * 101, 4000)));
            }
        }

        private static void Until(World world, Func<bool> there, Action<List<Command>> hand, int seed, string otherwise)
        {
            List<Command> doing = new List<Command>();
            string at = Where(world), pressed = "";
            int press = world.Tick, move = world.Tick;          // the last tick with a key, and the last one in which it was elsewhere
            for (int t = 0; !there(); t++)
            {
                if (t % 50 == 0 && Where(world) is string now && now != at) { at = now; move = world.Tick; }
                Check(t < Longest, "seed " + seed + ": " + otherwise + " in ten minutes." + Still(world.Tick, press, at == "" ? world.Tick : move, at, pressed) + " It is left like this:\n" + world.CanonicalState());
                doing.Clear();
                hand(doing);
                if (doing.Count > 0) { press = world.Tick; pressed = doing[0].Action + " " + doing[0].Value; }
                world.Step(doing);
                string problem = world.Sim.Validate();
                Check(problem == null, "seed " + seed + " tick " + world.Tick + ": " + problem);
            }
        }

        /// <summary>Whose fault it most likely is that nobody comes on. Without it a builder moves the things of the game about until the stand-in fits.</summary>
        private static string Still(int tick, int press, int move, string at, string pressed)
        {
            const string qas = "SimTests/Measure.cs, which is QA's: hand it back.";
            if (tick - press > 1000) return " It has pressed no key since tick " + press + (at == "" ? "" : ", at" + at) + ". Then the fault is most likely in " + qas;
            if (tick - move > 1000) return " It has stood still since tick " + move + ", at" + at + ", and still presses `" + pressed + "`. When a person gets on from there, the fault is in " + qas;
            return "";
        }

        /// <summary>" x 900 z 30": where somebody is, in a game whose Write names it so.</summary>
        private static string Where(World world)
        {
            string where = "";
            foreach (string line in world.CanonicalState().Split('\n'))
                if (line.Length > 2 && line[1] == '=' && line[0] >= 'x' && line[0] <= 'z') where += " " + line[0] + " " + line.Substring(2);
            return where;
        }

        private static void EachPlaceHasATape()
        {
            if (Places.All.Count == 0) return;
            HashSet<int> has = new HashSet<int>();
            foreach (string file in Directory.GetFiles(Path.Combine(FindProjectRoot(), "tests", "tapes"), "*.json"))
            {
                World world = Tape.Load(file).Replay();
                Places places = ((IPlaces)world.Sim).Places;
                if (!places.Left && places.Here.Done) has.Add(places.Here.Number);
            }
            foreach (Place place in Places.All)
                Check(has.Contains(place.Number), "no recorded game stays in \"" + place.Name + "\" until it is done. One is made by: dotnet run --project SimTests -- --record-sample=tests/tapes/"
                    + place.GetType().Name.ToLowerInvariant() + ".json --place=" + place.Number + "  and its hash, which --replay=<file> says, goes into tests/expected.json");
        }

        // ---------------------------------------------------------------- a round of the stand-in
        private static void PlayedRoundIsATape()
        {
            string file = Path.Combine(Path.GetTempPath(), "round-" + Guid.NewGuid().ToString("N") + ".json");
            try
            {
                string whole = Played("--play=" + file);
                Tape tape = Tape.Load(file);
                Check(tape.Ticks >= 600 && tape.Entries.Count > 0, "a round has at least ten seconds, and something is done in it: " + whole);
                Check(whole.StartsWith("PLAYED seed=1 ticks=" + tape.Ticks + " rounds=") && whole.Contains(" hash=" + HashOf(tape)), "the line says something else than the tape: " + whole);
                foreach (string name in GameFactory.CounterNames()) Check(whole.Contains(" " + name + "="), "the line lacks the counter " + name + ": " + whole);
                Equal(whole, Played("--play=" + file), "the same seed");
                tape.Ticks = 300;
                Check(Played("--play=" + file, "--ticks=300").Contains(" ticks=300 ") && HashOf(Tape.Load(file)) == HashOf(tape), "300 ticks are not the beginning of the same round");
            }
            finally
            {
                File.Delete(file);
            }
        }

        private static void PlayedRoundStaysOutOfTheGame()
        {
            string root = FindProjectRoot();
            foreach (string inside in new[] { "tests/tapes/sample.json", "tests/tapes/round.json", "game.json", ".studio/../tests/a.json", "a/.studio/b.json" })
                Check(Program.NoPlaceForARound(Path.Combine(root, inside)) != null, "--play writes to " + inside);
            Check(Program.NoPlaceForARound(Path.Combine(root, ".studio", "round.json")) == null, "--play refuses .studio");
            Check(Program.NoPlaceForARound("round.txt") != null, "--play writes something else than a .json file");
        }

        // ---------------------------------------------------------------- a walk in words
        private static void WalksComeToTheirEnd()
        {
            string folder = Path.Combine(FindProjectRoot(), "tests", "walks"), values = Path.Combine(FindProjectRoot(), "Assets", "tuning.json");
            if (!Directory.Exists(folder)) return;              // a game need not have any
            Tuning its = File.Exists(values) ? Tuning.Load(values) : Tuning.Default;
            foreach (string file in Directory.GetFiles(folder, "*.txt"))
            {
                string problem = new Walk(File.ReadAllText(file), 1, its).Problem;
                Check(problem == null, Path.GetFileName(file) + ": " + problem);
            }
        }

        private static void WalkIsATape()
        {
            Command first = Scripted(1, 3600).Entries[0].Command;
            Walk walk = new Walk("# a remark\nseed 7\nwait 20\nmark begun\n" + first.Action + " " + first.Value + " for 30\nmark done\nmark done", 1, Tuning.Default);
            Check(walk.Problem == null, walk.Problem);
            Equal(7, walk.Tape.Seed, "its seed");
            Equal("20 begun, 50 done, 50 done 2", string.Join(", ", System.Linq.Enumerable.Select(walk.Marks, mark => mark.Key + " " + mark.Value)), "its marks");
            Equal(30, walk.Tape.Entries.Count, "commands of a key that is held for 30 ticks");
            Equal(50, walk.Tape.Replay().Tick, "ticks of its recording");
            string why = new Walk("wait 5\nwait until no_such_name = 1", 1, Tuning.Default).Problem;
            Check(why != null && why.StartsWith("line 2 `wait until no_such_name = 1`, tick 5: the state has no `no_such_name`. It has: "), "it says: " + why);
            walk = new Walk("no_such_action 1 for 5", 1, Tuning.Default);
            Check(walk.Said.Exists(line => line.Contains("`no_such_action` changed nothing")), "nobody says that the rules do not know an action");
        }

        private static string Played(params string[] args)
        {
            TextWriter real = Console.Out;
            StringWriter said = new StringWriter();
            try
            {
                Console.SetOut(said);
                Equal(0, Program.Main(args), "exit code of " + string.Join(" ", args));
            }
            finally
            {
                Console.SetOut(real);
            }
            return said.ToString().Trim();
        }
    }
}
