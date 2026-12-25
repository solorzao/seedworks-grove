// Controls: C27 (experiment contract), C9 (determinism).
// Rule: this file is specific to the game, like Tests.cs: it plays one whole
// match headless and reports the game's counters, so an experiment can compare
// sets of tuning values on the same seeds.
//
// Player 1 is a fixed scripted stand-in for the human. It reads only the ball
// and its own paddle and uses its own constant, never the tuning, so it makes
// the same decisions against every variant. Its paddle is still moved by the
// game at the variant's paddle_speed, so a paddle_speed variant changes how
// well the stand-in plays too, not only the computer opponent. Player 2 is
// the game's own computer opponent, which does use the variant's values.
// Same seed + same ticks + same tuning => same counters, every time.
//
// Protected by control C5: the builder role may not edit this file.

using System;
using System.Collections.Generic;
using Game.Sim;
using Game.Sim.Pong;

namespace SimTests
{
    public static class Measure
    {
        private const int StandInDeadZone = 1500;   // fixed: the stand-in never uses the variant's values

        /// <summary>The stand-in's move for the coming tick: -1 (up), 0 or +1 (down).</summary>
        public static int StandInMove(PongGame game)
        {
            int target = game.BallVx < 0 ? game.BallY : PongGame.FieldH / 2;
            int diff = target - game.Paddle1Y;
            return diff > StandInDeadZone ? 1 : diff < -StandInDeadZone ? -1 : 0;
        }

        /// <summary>Play <paramref name="ticks"/> ticks on <paramref name="seed"/> and return the counters, sorted by name.</summary>
        public static SortedDictionary<string, long> Run(int seed, int ticks, Tuning tuning)
        {
            World world = GameFactory.CreateWorld(seed, tuning);
            PongGame game = (PongGame)world.Sim;
            List<Command> batch = new List<Command>();
            for (int t = 0; t < ticks; t++)
            {
                batch.Clear();
                int dir = StandInMove(game);
                if (dir != 0) batch.Add(new Command(1, "move", dir));
                world.Step(batch);
                string problem = world.Sim.Validate();
                if (problem != null) throw new InvalidOperationException("tick " + t + ": " + problem);
            }
            SortedDictionary<string, long> result = new SortedDictionary<string, long>(StringComparer.Ordinal);
            foreach (KeyValuePair<string, long> kv in game.Counters()) result[kv.Key] = kv.Value;
            result["ticks"] = ticks;
            return result;
        }
    }
}
