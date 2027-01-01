// Controls: C8 (boot smoke), C21 (bug-to-regression).
// This game's own tests. What holds for every game is tested in EveryGame.cs, with the helpers that the tests here use:
// no ticket has to touch or read it. A new game writes this file and Measure.cs anew, and keeps EveryNumberChangesTheGame.
// Add a test = one line in All, and one method.
// What a place or a part of the game brings is tested in a file of its own, such as ForestTests.cs, which nobody lists:
//   using static SimTests.EveryGame;
//   public static partial class Tests // so it has all that stands here, private or not
//   {
//       private static class ForestTests // and its own names clash with those of no other file
//       {
//           private static readonly KeyValuePair<string, Action>[] All =
//           {
//               T("Forest: the deer comes when one calls", DeerComes),
//           };
//           private static void DeerComes() { ... }
//       }
//   }
//
// Protected by control C5: the builder role may not edit this file.

using System;
using System.Collections.Generic;
using System.Linq;
using Game.Sim;
using Game.Sim.Pong;
using static SimTests.EveryGame;

namespace SimTests
{
    public static partial class Tests
    {
        public static readonly KeyValuePair<string, Action>[] All =
        {
            T("Pong: ball is eventually scored (game actually plays)", PongScores),
            T("Pong: the serve follows the seed", ServeFollowsSeed),
            T("Tuning: values the rules cannot run with are refused", TuningUnusableValuesRefused),
            T("Tuning: the largest usable values play a sound game", TuningLargestValuesPlay),
            T("Tuning: every number changes the game", EveryNumberChangesTheGame),
            T("Counters: add up", CountersAddUp),
            T("Measure: the stand-in player does not read the variant", StandInIgnoresVariant),
        };

        private static void PongScores()
        {
            World w = GameFactory.CreateWorld(3);
            for (int t = 0; t < 6000; t++) w.Step(); // player 1 idle: should concede points
            Check(w.CanonicalState().Contains("pong.s2=") && !w.CanonicalState().Contains("pong.s1=0\npong.s2=0\n"),
                "no point was scored in 6000 ticks:\n" + w.CanonicalState());
        }

        private static void ServeFollowsSeed()
        {
            HashSet<string> distinct = new HashSet<string>();
            for (int seed = 1; seed <= 8; seed++) distinct.Add(GameOnlyHash(GameFactory.CreateWorld(seed)));
            Check(distinct.Count > 1, "the ball starts alike with 8 different seeds");
        }

        private static void TuningUnusableValuesRefused()
        {
            Equal("ai_dead_zone=1500 ball_max_speed=2200 ball_speed_per_hit=60 ball_start_speed=1000 paddle_speed=1200",
                string.Join(" ", GameFactory.TuningDefaults().Select(kv => kv.Key + "=" + kv.Value)), "defaults");
            (string Named, Tuning Values)[] bad =
            {
                ("paddle_speed", Tuning.Of("paddle_speed", 0)),
                ("ball_start_speed", Tuning.Of("ball_start_speed", 0)),
                ("ball_max_speed", Tuning.Of("ball_max_speed", 999)), // below the default start speed
                ("ball_max_speed", Tuning.Of("ball_start_speed", 3000)), // above the default max speed
                ("ball_speed_per_hit", Tuning.Of("ball_speed_per_hit", -1)),
                ("ai_dead_zone", Tuning.Of("ai_dead_zone", -1)),
                // One past each upper bound.
                ("paddle_speed", Tuning.Of("paddle_speed", PongGame.FieldH + 1)),
                ("ball_max_speed", Tuning.Of("ball_max_speed", MaxBallSpeed + 1)),
                ("ball_start_speed", Tuning.Of("ball_start_speed", 2201)), // default max speed + 1
                ("ball_start_speed", Tuning.Of("ball_max_speed", MaxBallSpeed).With("ball_start_speed", MaxBallSpeed + 1)),
                ("ball_speed_per_hit", Tuning.Of("ball_speed_per_hit", 2201)), // default max speed + 1
                ("ball_speed_per_hit", Tuning.Of("ball_max_speed", MaxBallSpeed).With("ball_speed_per_hit", MaxBallSpeed + 1)),
                ("ai_dead_zone", Tuning.Of("ai_dead_zone", PongGame.FieldH + 1)),
            };
            foreach ((string named, Tuning values) in bad)
            {
                string message = ArgumentRefusal(values);
                Check(message != null, "accepted unusable tuning " + values.ToJson().Trim());
                Check(message.Contains(named), "refusal of " + values.ToJson().Trim() + " does not name " + named + ": " + message);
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
            Equal("tuning: ball_start_speed must be at most ball_max_speed (2200)",
                ArgumentRefusal(Tuning.Of("ball_start_speed", 2201)), "ball_start_speed message");
            Equal("tuning: ball_speed_per_hit must be from 0 to 4000",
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

        private static void EveryNumberChangesTheGame()
        {
            string own = GameOnlyHashAfter(Tuning.Default, 3600);
            foreach (KeyValuePair<string, int> number in GameFactory.TuningDefaults())
            {
                // Its smallest and its largest usable value: half of it may be refused, or be the same.
                Check(new[] { int.MinValue, int.MaxValue }.Any(beyond =>
                        GameOnlyHashAfter(Tuning.Of(number.Key, Edge(number.Key, number.Value, beyond)), 3600) != own),
                    number.Key + " matters to nothing: whatever value it has, the same game is played");
            }
        }

        private static void CountersAddUp()
        {
            SortedDictionary<string, long> c = Program.Measured(1, 3600, Tuning.Default);
            Equal("points,score1,score2,ticks,total_hits", string.Join(",", c.Keys), "counter names");
            Equal(c["score1"] + c["score2"], c["points"], "points");
            Check(c["points"] > 0, "no point was scored in 3600 ticks");
            Check(c["total_hits"] > 0, "no paddle hit in 3600 ticks");

            // The state holds exactly nine lines, and no counter among them.
            StateWriter sw = new StateWriter();
            GameFactory.CreateWorld(1).Sim.Write(sw);
            Equal("pong.p1y,pong.p2y,pong.bx,pong.by,pong.bvx,pong.bvy,pong.s1,pong.s2,pong.hits",
                string.Join(",", sw.Canonical.Trim().Split('\n').Select(line => line.Split('=')[0])), "game state lines");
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
                PongGame ga = (PongGame)a.Sim, gb = (PongGame)b.Sim;
                for (int t = 0; t < 60 && ga.Hits == 0 && gb.Hits == 0; t++)
                {
                    List<Command> da = new List<Command>(), db = new List<Command>();
                    Measure.StandIn(ga, t, null, da);
                    Measure.StandIn(gb, t, null, db);
                    Equal(string.Join(" ", da), string.Join(" ", db), "stand-in move, seed " + seed + " tick " + t);
                    moved += da.Count;
                    a.Step(da);
                    b.Step(db);
                }
            }
            Check(moved > 0, "the stand-in never moved on 20 seeds: the comparison proved nothing");
        }
    }
}
