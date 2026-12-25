// Controls: C8 (boot smoke), C9 (determinism), C21 (bug-to-regression).
// Rule: tests are plain methods in a list; a failed Check throws. There is no
// test framework on purpose (no NuGet offline). Add a test = add one line to All.
//
// Protected by control C5: the builder role may not edit this file.

using System;
using System.Collections.Generic;
using System.IO;
using Game.Sim;
using Game.Sim.Pong;

namespace SimTests
{
    public sealed class CheckFailed : Exception
    {
        public CheckFailed(string message) : base(message) { }
    }

    public static class Tests
    {
        private static readonly KeyValuePair<string, Action>[] All =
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
            T("Pong: invariants hold over long runs on many seeds", PongInvariants),
            T("Pong: ball is eventually scored (game actually plays)", PongScores),
            T("Sample tape: replay matches tests/expected.json", SampleMatchesExpected),
            T("Tuning: no values set leaves every hash as it was", TuningUnsetLeavesHash),
            T("Tuning: a set value is in the hashed state", TuningSetValueIsHashed),
            T("Tuning: a different value changes the game", TuningDifferentValueChangesGame),
            T("Tuning: a name the game does not have is refused", TuningUnknownNameRefused),
            T("Tuning: values the rules cannot run with are refused", TuningUnusableValuesRefused),
            T("Tuning: the largest usable values play a sound game", TuningLargestValuesPlay),
            T("Tuning: every default set explicitly plays the same game", TuningDefaultsSetExplicitlyPlaySame),
            T("Tuning: what Values and the defaults hand out cannot change them", TuningHandsOutCopies),
            T("Tuning: JSON round trip", TuningJsonRoundTrip),
            T("Tape: tuning survives the JSON round trip", TapeTuningRoundTrip),
            T("Tape: the sample tape matches the file; no tuning means no tuning key", SampleTapeMatchesDiskAndNoTuningNoKey),
            T("Counters: do not change the hash", CountersDoNotChangeHash),
            T("Counters: add up", CountersAddUp),
            T("Counters: Start begins a fresh match at zero", CountersZeroedByStart),
            T("Measure: same input, same output", MeasureRepeatable),
            T("Measure: the stand-in player does not read the variant", StandInIgnoresVariant),
            T("Runner: every documented invocation is accepted", RunnerAcceptsDocumentedArguments),
            T("Runner: unknown arguments and conflicting modes are refused", RunnerRefusesBadArguments),
            T("Runner: --seeds refuses duplicates and non-numbers", RunnerRefusesBadSeeds),
        };

        public static int RunAll()
        {
            if (All.Length == 0)
            {
                // Zero tests prove nothing, so an empty list is a failure, not a pass (C8).
                Console.WriteLine("NO TESTS RAN: the test list is empty");
                return 1;
            }
            int failed = 0;
            foreach (KeyValuePair<string, Action> test in All)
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
            Console.WriteLine(failed == 0 ? "ALL " + All.Length + " TESTS PASSED" : failed + " of " + All.Length + " TESTS FAILED");
            return failed == 0 ? 0 : 1;
        }

        private static KeyValuePair<string, Action> T(string name, Action body)
        {
            return new KeyValuePair<string, Action>(name, body);
        }

        // ---------------------------------------------------------------- tiny asserts
        private static void Check(bool condition, string message)
        {
            if (!condition) throw new CheckFailed(message);
        }

        private static void Equal<TValue>(TValue expected, TValue actual, string what)
        {
            if (!EqualityComparer<TValue>.Default.Equals(expected, actual))
                throw new CheckFailed(what + ": expected <" + expected + "> but was <" + actual + ">");
        }

        // ---------------------------------------------------------------- helpers
        private static Tape Scripted(int seed, int ticks)
        {
            return Program.ScriptedTape(seed, ticks);
        }

        private static string HashOf(Tape tape)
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
        private static void StepThrough(World world, Tape tape)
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
            }
        }

        /// <summary>Hash of the game's own state only: no seed, no rng, no tuning lines.</summary>
        private static string GameOnlyHash(World world)
        {
            StateWriter sw = new StateWriter();
            world.Sim.Write(sw);
            return sw.Hash();
        }

        private static string ArgumentRefusal(Tuning tuning)
        {
            try { GameFactory.CreateWorld(1, tuning); }
            catch (ArgumentException ex) { return ex.Message; }
            return null;
        }

        private static string FindProjectRoot()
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
            Check(distinct.Count > 1, "8 different seeds all gave the same game state: RNG is not wired in");
            Check(HashOf(Scripted(1, 100)) != HashOf(Scripted(2, 100)), "full hash did not change with seed");
        }

        private static void DifferentCommandsDifferentHash()
        {
            Tape a = new Tape();
            a.Seed = 5;
            a.Ticks = 200;
            Tape b = new Tape();
            b.Seed = 5;
            b.Ticks = 200;
            for (int t = 0; t < 30; t++) b.Add(t, new Command(1, "move", 1)); // paddle 1 drifts down
            Check(HashOf(a) != HashOf(b), "extra commands did not change the state");
        }

        private static void HashStableAcrossInstances()
        {
            World w1 = GameFactory.CreateWorld(2024);
            World w2 = GameFactory.CreateWorld(2024);
            Equal(w1.StateHash(), w2.StateHash(), "hash before any step");
            Command[] input = { new Command(1, "move", 1) };
            for (int i = 0; i < 250; i++)
            {
                w1.Step(input);
                w2.Step(input); // interleaved on purpose: catches hidden shared static state
            }
            Equal(w1.StateHash(), w2.StateHash(), "hash after 250 interleaved steps");
            Equal(w1.CanonicalState(), w2.CanonicalState(), "canonical text");
        }

        private static void CommandOrderIndependence()
        {
            Command[] forward =
            {
                new Command(1, "move", 1), new Command(2, "move", -1), new Command(1, "move", 0), new Command(2, "noop", 3),
            };
            Command[] reversed = { forward[3], forward[2], forward[1], forward[0] };
            Command[] shuffled = { forward[1], forward[3], forward[0], forward[2] };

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
            for (int t = 0; t < 400; t++)
            {
                List<Command> cmds = new List<Command>();
                int dir = input.NextRange(-1, 1);
                if (dir != 0)
                {
                    Command c = new Command(1, "move", dir);
                    cmds.Add(c);
                    recorded.Add(live.Tick, c); // exactly what SimRunner does in Godot
                }
                live.Step(cmds);
            }
            recorded.Ticks = live.Tick;
            Tape reloaded = Tape.FromJson(recorded.ToJson());
            Equal(live.StateHash(), reloaded.Replay().StateHash(), "live vs replay-from-json");
        }

        private static void PongInvariants()
        {
            for (int seed = 1; seed <= 6; seed++)
            {
                World w = GameFactory.CreateWorld(seed * 101);
                Rng input = new Rng(seed);
                for (int t = 0; t < 4000; t++)
                {
                    int dir = input.NextRange(-1, 1);
                    w.Step(new[] { new Command(1, "move", dir) });
                    string problem = w.Sim.Validate();
                    Check(problem == null, "seed " + seed + " tick " + t + ": " + problem);
                }
            }
        }

        private static void PongScores()
        {
            World w = GameFactory.CreateWorld(3);
            for (int t = 0; t < 6000; t++) w.Step(); // player 1 idle: should concede points
            Check(w.CanonicalState().Contains("pong.s2=") && !w.CanonicalState().Contains("pong.s1=0\npong.s2=0\n"),
                "no point was scored in 6000 ticks:\n" + w.CanonicalState());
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
            World set = GameFactory.CreateWorld(12345, Tuning.Of("paddle_speed", 1200)); // the default value, but set
            Check(set.CanonicalState().Contains("tuning.paddle_speed=1200\n"), "set value missing from the state:\n" + set.CanonicalState());
            Check(unset.StateHash() != set.StateHash(), "a set value did not change the hash");
            Equal(GameOnlyHash(unset), GameOnlyHash(set), "game state with the default value set");
        }

        private static void TuningDifferentValueChangesGame()
        {
            Tape tape = Scripted(1, 3600);
            World fast = GameFactory.CreateWorld(1, Tuning.Of("ball_speed_per_hit", 60));
            World flat = GameFactory.CreateWorld(1, Tuning.Of("ball_speed_per_hit", 0));
            StepThrough(fast, tape);
            StepThrough(flat, tape);
            // Game state only, so the difference cannot be the tuning line itself.
            Check(GameOnlyHash(fast) != GameOnlyHash(flat), "ball_speed_per_hit 60 and 0 played the same game");
        }

        private static void TuningUnknownNameRefused()
        {
            string message = ArgumentRefusal(Tuning.Of("no_such", 1));
            Check(message != null, "a name the game does not have was accepted");
            Check(message.Contains("no_such"), "refusal does not name the value: " + message);
        }

        private static void TuningUnusableValuesRefused()
        {
            KeyValuePair<string, Tuning>[] bad =
            {
                new KeyValuePair<string, Tuning>("paddle_speed", Tuning.Of("paddle_speed", 0)),
                new KeyValuePair<string, Tuning>("ball_start_speed", Tuning.Of("ball_start_speed", 0)),
                new KeyValuePair<string, Tuning>("ball_max_speed", Tuning.Of("ball_max_speed", 999)), // below the default start speed
                new KeyValuePair<string, Tuning>("ball_max_speed", Tuning.Of("ball_start_speed", 3000)), // above the default max speed
                new KeyValuePair<string, Tuning>("ball_speed_per_hit", Tuning.Of("ball_speed_per_hit", -1)),
                new KeyValuePair<string, Tuning>("ai_dead_zone", Tuning.Of("ai_dead_zone", -1)),
                // One past each upper bound.
                new KeyValuePair<string, Tuning>("paddle_speed", Tuning.Of("paddle_speed", PongGame.FieldH + 1)),
                new KeyValuePair<string, Tuning>("ball_max_speed", Tuning.Of("ball_max_speed", MaxBallSpeed + 1)),
                new KeyValuePair<string, Tuning>("ball_start_speed", Tuning.Of("ball_start_speed", 2201)), // default max speed + 1
                new KeyValuePair<string, Tuning>("ball_start_speed",
                    Tuning.Of("ball_max_speed", MaxBallSpeed).With("ball_start_speed", MaxBallSpeed + 1)),
                new KeyValuePair<string, Tuning>("ball_speed_per_hit", Tuning.Of("ball_speed_per_hit", 2201)), // default max speed + 1
                new KeyValuePair<string, Tuning>("ball_speed_per_hit",
                    Tuning.Of("ball_max_speed", MaxBallSpeed).With("ball_speed_per_hit", MaxBallSpeed + 1)),
                new KeyValuePair<string, Tuning>("ball_speed_per_hit", Tuning.Of("ball_speed_per_hit", int.MaxValue)),
                new KeyValuePair<string, Tuning>("ai_dead_zone", Tuning.Of("ai_dead_zone", PongGame.FieldH + 1)),
                new KeyValuePair<string, Tuning>("paddle_speed", Tuning.Of("paddle_speed", int.MaxValue)),
                new KeyValuePair<string, Tuning>("ball_max_speed", Tuning.Of("ball_max_speed", int.MaxValue)),
                new KeyValuePair<string, Tuning>("ai_dead_zone", Tuning.Of("ai_dead_zone", int.MaxValue)),
            };
            foreach (KeyValuePair<string, Tuning> item in bad)
            {
                string message = ArgumentRefusal(item.Value);
                Check(message != null, "accepted unusable tuning " + item.Value.ToJson().Trim());
                Check(message.Contains(item.Key), "refusal of " + item.Value.ToJson().Trim() + " does not name " + item.Key + ": " + message);
            }

            // The edges themselves are usable.
            Tuning edge = Tuning.Of("paddle_speed", 1).With("ball_start_speed", 1).With("ball_max_speed", 1)
                .With("ball_speed_per_hit", 0).With("ai_dead_zone", 0);
            Check(ArgumentRefusal(edge) == null, "refused the smallest usable values: " + ArgumentRefusal(edge));

            // So are the upper bounds, each on its own and all together.
            Tuning[] top =
            {
                Tuning.Of("paddle_speed", PongGame.FieldH),
                Tuning.Of("ball_max_speed", MaxBallSpeed),
                Tuning.Of("ball_start_speed", 2200),    // the default max speed
                Tuning.Of("ball_speed_per_hit", 2200),
                Tuning.Of("ai_dead_zone", PongGame.FieldH),
                LargestTuning(),
            };
            foreach (Tuning t in top)
            {
                Check(ArgumentRefusal(t) == null, "refused the largest usable value " + t.ToJson().Trim() + ": " + ArgumentRefusal(t));
            }

            // The messages give the range.
            Equal("tuning: paddle_speed must be from 1 to 90000", ArgumentRefusal(Tuning.Of("paddle_speed", 0)), "paddle_speed message");
            Equal("tuning: paddle_speed must be from 1 to 90000", ArgumentRefusal(Tuning.Of("paddle_speed", 90001)), "paddle_speed message");
            Equal("tuning: ball_max_speed must be from 1 to 4000", ArgumentRefusal(Tuning.Of("ball_max_speed", 4001)), "ball_max_speed message");
            Equal("tuning: ball_start_speed must be from 1 to ball_max_speed (2200)",
                ArgumentRefusal(Tuning.Of("ball_start_speed", 2201)), "ball_start_speed message");
            Equal("tuning: ball_speed_per_hit must be from 0 to ball_max_speed (2200)",
                ArgumentRefusal(Tuning.Of("ball_speed_per_hit", -1)), "ball_speed_per_hit message");
            Equal("tuning: ai_dead_zone must be from 0 to 90000", ArgumentRefusal(Tuning.Of("ai_dead_zone", 90001)), "ai_dead_zone message");
        }

        // A ball faster than the paddle's hit zone is deep could cross it in one tick.
        private const int MaxBallSpeed = 2 * (PongGame.PaddleHalfW + PongGame.BallHalf);

        private static Tuning LargestTuning()
        {
            return Tuning.Of("paddle_speed", PongGame.FieldH).With("ball_max_speed", MaxBallSpeed)
                .With("ball_start_speed", MaxBallSpeed).With("ball_speed_per_hit", MaxBallSpeed)
                .With("ai_dead_zone", PongGame.FieldH);
        }

        private static void TuningLargestValuesPlay()
        {
            Equal(4000, MaxBallSpeed, "the fastest ball allowed");
            Tuning[] variants =
            {
                LargestTuning(),
                LargestTuning().With("ai_dead_zone", 0),
                Tuning.Of("ball_max_speed", MaxBallSpeed).With("ball_speed_per_hit", MaxBallSpeed),
            };
            foreach (Tuning tuning in variants)
            {
                for (int seed = 1; seed <= 6; seed++)
                {
                    World w = GameFactory.CreateWorld(seed, tuning);
                    PongGame game = (PongGame)w.Sim;
                    Rng input = new Rng(seed);
                    for (int t = 0; t < 4000; t++)
                    {
                        w.Step(new[] { new Command(1, "move", input.NextRange(-1, 1)) });
                        string problem = w.Sim.Validate();
                        Check(problem == null, tuning.ToJson().Trim() + " seed " + seed + " tick " + t + ": " + problem);
                        Check(Math.Abs(game.BallVx) >= 1 && Math.Abs(game.BallVx) <= MaxBallSpeed,
                            tuning.ToJson().Trim() + " seed " + seed + " tick " + t + ": ball speed " + game.BallVx);
                    }
                }
            }
        }

        private static void TuningDefaultsSetExplicitlyPlaySame()
        {
            Tuning all = Tuning.Default;
            foreach (KeyValuePair<string, int> kv in GameFactory.TuningDefaults()) all = all.With(kv.Key, kv.Value);
            int count = 0;
            foreach (KeyValuePair<string, int> kv in all.Values) count++;
            Equal(5, count, "number of default values");

            Tape tape = Scripted(12345, 3600);
            World unset = GameFactory.CreateWorld(12345);
            World set = GameFactory.CreateWorld(12345, all);
            StepThrough(unset, tape);
            StepThrough(set, tape);
            Equal(GameOnlyHash(unset), GameOnlyHash(set), "game state after 3600 ticks, defaults unset vs set explicitly");
            Check(unset.StateHash() != set.StateHash(), "explicitly set values are missing from the full hash");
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
            Tuning one = Tuning.Of("paddle_speed", 900);
            object oneValues = one.Values;
            ICollection<KeyValuePair<string, int>> writable = oneValues as ICollection<KeyValuePair<string, int>>;
            if (writable != null && !writable.IsReadOnly) writable.Clear();
            Equal(900, one.Get("paddle_speed", -1), "a set value after trying to clear Values");
            Equal("{}\n", Tuning.Default.ToJson(), "Tuning.Default after the attempts");
            Check(!Tuning.Default.IsSet("paddle_speed"), "Tuning.Default gained a value");

            // The game's table of defaults: what is handed out is a copy.
            string before = FlatDefaults();
            Equal("ai_dead_zone=1500 ball_max_speed=2200 ball_speed_per_hit=60 ball_start_speed=1000 paddle_speed=1200", before, "defaults");
            string gameBefore = GameOnlyHashAfter(Tuning.Default);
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
            Check(ArgumentRefusal(Tuning.Of("ai_dead_zone", 0)) == null, "a tunable name stopped being known");
            Equal(gameBefore, GameOnlyHashAfter(Tuning.Default), "the default game after writing into what was handed out");

            string[] counters = GameFactory.CounterNames();
            counters[0] = "changed";
            Equal("points,score1,score2,total_hits", string.Join(",", GameFactory.CounterNames()), "counter names after writing into a copy");
        }

        private static string GameOnlyHashAfter(Tuning tuning)
        {
            Tape tape = Scripted(12345, 600);
            World w = GameFactory.CreateWorld(12345, tuning);
            StepThrough(w, tape);
            return GameOnlyHash(w);
        }

        private static void TuningJsonRoundTrip()
        {
            Tuning t = Tuning.Of("paddle_speed", 900).With("ai_dead_zone", 0).With("ball_speed_per_hit", -3);
            Equal("{\"ai_dead_zone\": 0, \"ball_speed_per_hit\": -3, \"paddle_speed\": 900}\n", t.ToJson(), "json text");
            Tuning back = Tuning.FromJson(t.ToJson());
            Check(back.Equals(t), "round trip changed the tuning: " + back.ToJson());
            Equal(t.ToJson(), back.ToJson(), "re-serialised json");
            Equal("{}\n", Tuning.Default.ToJson(), "empty tuning json");
            Check(Tuning.FromJson("{}").Equals(Tuning.Default), "{} is not the default tuning");
            Check(!t.Equals(Tuning.Default), "a set tuning equals the default");
            Check(!t.Equals(t.With("paddle_speed", 901)), "tunings with different values are equal");

            string[] bad =
            {
                "{\"paddle_speed\": 1.5}",            // non-integer
                "{\"paddle_speed\": \"900\"}",        // string value
                "{\"paddle_speed\": {\"v\": 900}}",   // nested object
                "[900]",                              // non-object top level
                "900",
                "{\"paddle_speed\": 99999999999}",    // outside int range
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
            Tuning tuning = Tuning.Of("paddle_speed", 900);
            Tape tape = Scripted(7, 400);
            string plainHash = HashOf(tape);
            tape.Tuning = tuning;

            World live = GameFactory.CreateWorld(7, tuning);
            StepThrough(live, tape);

            string json = tape.ToJson();
            Check(json.Contains("  \"ticks\": 400,\n  \"tuning\": {\"paddle_speed\": 900},\n  \"commands\": ["),
                "no tuning object after ticks:\n" + json.Substring(0, Math.Min(120, json.Length)));
            Tape back = Tape.FromJson(json);
            Check(back.Tuning.Equals(tuning), "tuning changed in the round trip: " + back.Tuning.ToJson());
            Equal(json, back.ToJson(), "re-serialised json");
            Equal(live.StateHash(), back.Replay().StateHash(), "live world vs replay of the reloaded tape");
            Check(plainHash != back.Replay().StateHash(), "the tape's tuning did not reach the replayed world");

            string[] bad =
            {
                "{\"seed\":1,\"ticks\":1,\"tuning\":[900],\"commands\":[]}",
                "{\"seed\":1,\"ticks\":1,\"tuning\":{\"paddle_speed\":\"900\"},\"commands\":[]}",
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
            PongGame game = (PongGame)read.Sim;
            List<Command> batch = new List<Command>();
            int next = 0;
            long seen = 0;
            for (int t = 0; t < tape.Ticks; t++)
            {
                batch.Clear();
                while (next < tape.Entries.Count && tape.Entries[next].Tick == t)
                {
                    batch.Add(tape.Entries[next].Command);
                    next++;
                }
                read.Step(batch);
                unread.Step(batch);
                foreach (KeyValuePair<string, long> kv in game.Counters()) seen += kv.Value;
            }
            Check(seen > 0, "the counters never moved in 3600 ticks");
            Equal(unread.StateHash(), read.StateHash(), "hash after reading the counters every tick");
            Equal(unread.CanonicalState(), read.CanonicalState(), "canonical text");

            // The game writes exactly its nine state lines, and no counter among them.
            StateWriter sw = new StateWriter();
            game.Write(sw);
            List<string> names = new List<string>();
            foreach (string line in sw.Canonical.Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries))
            {
                int eq = line.IndexOf('=');
                Check(eq > 0, "state line without a name: " + line);
                names.Add(line.Substring(0, eq));
            }
            Equal("pong.p1y,pong.p2y,pong.bx,pong.by,pong.bvx,pong.bvy,pong.s1,pong.s2,pong.hits", string.Join(",", names), "game state lines");
            string whole = read.CanonicalState();
            Check(whole.EndsWith(sw.Canonical, StringComparison.Ordinal), "the world's state does not end with the game's lines:\n" + whole);
            Equal(3 + names.Count, whole.Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries).Length, "lines in the world's state");
            foreach (string counter in new[] { "total_hits", "points", "score1", "score2", "counter" })
            {
                Check(!whole.Contains(counter), "the hashed state mentions '" + counter + "':\n" + whole);
            }
        }

        private static void CountersAddUp()
        {
            SortedDictionary<string, long> c = Measure.Run(1, 3600, Tuning.Default);
            Equal("points,score1,score2,ticks,total_hits", string.Join(",", c.Keys), "counter names");
            Equal(c["score1"] + c["score2"], c["points"], "points");
            Equal(3600L, c["ticks"], "ticks");
            Check(c["points"] > 0, "no point was scored in 3600 ticks");
            Check(c["total_hits"] > 0, "no paddle hit in 3600 ticks");

            List<string> names = new List<string>(PongGame.CounterNames);
            int at = 0;
            foreach (KeyValuePair<string, long> kv in ((PongGame)GameFactory.CreateWorld(1).Sim).Counters())
            {
                Equal(names[at], kv.Key, "counter #" + at);
                Equal(0L, kv.Value, kv.Key + " before any step");
                at++;
            }
            Equal(names.Count, at, "number of counters");
        }

        private static void CountersZeroedByStart()
        {
            World w = GameFactory.CreateWorld(3);
            PongGame game = (PongGame)w.Sim;
            for (int t = 0; t < 6000; t++) w.Step();
            long before = 0;
            foreach (KeyValuePair<string, long> kv in game.Counters()) before += kv.Value;
            Check(before > 0, "the counters never moved in 6000 ticks");

            game.Start(new Rng(3));
            foreach (KeyValuePair<string, long> kv in game.Counters()) Equal(0L, kv.Value, kv.Key + " after Start");

            // A restarted game is the game a fresh world starts with.
            Equal(GameOnlyHash(GameFactory.CreateWorld(3)), GameOnlyHash(w), "game state after Start vs a fresh world");
        }

        private static void MeasureRepeatable()
        {
            SortedDictionary<string, long> a = Measure.Run(1, 3600, Tuning.Default);
            SortedDictionary<string, long> b = Measure.Run(1, 3600, Tuning.Default);
            Equal(Flat(a), Flat(b), "two runs of seed 1");
            Check(Flat(a) != Flat(Measure.Run(2, 3600, Tuning.Default)), "seeds 1 and 2 measured the same");
            Check(Flat(a) != Flat(Measure.Run(1, 3600, Tuning.Of("ball_speed_per_hit", 0))), "a different tuning measured the same");
        }

        private static void StandInIgnoresVariant()
        {
            // Until the first paddle hit the ball path cannot depend on ai_dead_zone, so a
            // stand-in that reads only the ball and its own paddle must act identically.
            int moved = 0;
            for (int seed = 1; seed <= 20; seed++)
            {
                World a = GameFactory.CreateWorld(seed, Tuning.Of("ai_dead_zone", 0));
                World b = GameFactory.CreateWorld(seed, Tuning.Of("ai_dead_zone", 20000));
                PongGame ga = (PongGame)a.Sim;
                PongGame gb = (PongGame)b.Sim;
                for (int t = 0; t < 60 && ga.Hits == 0 && gb.Hits == 0; t++)
                {
                    int da = Measure.StandInMove(ga);
                    int db = Measure.StandInMove(gb);
                    Equal(da, db, "stand-in move, seed " + seed + " tick " + t);
                    if (da != 0) moved++;
                    a.Step(da == 0 ? new Command[0] : new[] { new Command(1, "move", da) });
                    b.Step(db == 0 ? new Command[0] : new[] { new Command(1, "move", db) });
                }
            }
            Check(moved > 0, "the stand-in never moved on 20 seeds: the comparison proved nothing");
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
    }
}
