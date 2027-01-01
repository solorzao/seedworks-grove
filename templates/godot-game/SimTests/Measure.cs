// Controls: C27 (experiment contract), C9 (determinism).
// Rule: this file is the game's own, like Tests.cs. It says who plays the game when nobody is at the keys. Program.cs lets the
// stand-in play one match for each seed and reports the game's counters, so an experiment can compare sets of values.
// Same seed + same ticks + same tuning => same counters, every time.
// The pictures and the film of a whole round are made of what it does, too: python tools/godot_run.py picture <game> --played
//
// The stand-in of the quick sketch (Assets/Sim/StandIn.cs in its copy) fits in here. Its Play becomes StandIn, with
// `const int hand = 1;` as the first line (the fair one) and its tables beside it, its Over becomes Over, and what it
// knows of the sketch's rules gets the names of the real ones.
//
// Where somebody walks on a Land (Assets/Sim/Land.cs) it only says where it wants to go, round houses and trees and not up a cliff:
//     bool can = Isle.Ground.Way(g.X, g.Z, toX, toZ, 2500, IslandGame.Step, out int dx, out int dz, Isle.Wood, Isle.Houses);
//     if (dx != 0) doing.Add(new Command(1, "x", Math.Sign(dx)));
//     if (dz != 0) doing.Add(new Command(1, "y", Math.Sign(dz)));
// 2500 is a little less than the 3 metres from which one can talk there. Both are 0 when it is there, and can is false when nobody gets there.
//
// Where somebody asks (Assets/Sim/Talk.cs) it chooses, and never always the same:
//     if (g.Talk.Asks > 0) { doing.Add(new Command(1, "choose", 1 + chance.NextInt(g.Talk.Asks))); return; }
// and in a game with a journal it reads in it now and then: new Command(1, "journal", 1) opens it and closes it again.
//
// Protected by control C5: the builder role may not edit this file.

using System.Collections.Generic;
using Game.Sim;
using Game.Sim.Pong;

namespace SimTests
{
    public static class Measure
    {
        private const int StandInDeadZone = 1500;   // fixed: the stand-in never uses the variant's values

        /// <summary>The game's run counters, in the order of GameFactory.CounterNames.</summary>
        public static IEnumerable<KeyValuePair<string, long>> Counters(ISimulation game)
        {
            return ((PongGame)game).Counters();
        }

        /// <summary>
        /// What the stand-in for a person does in the coming tick. It looks at the game, here at the ball and its own paddle, and never at
        /// the numbers that can be changed, so it decides alike against every variant. Its paddle is still moved at the variant's
        /// paddle_speed. Player 2 is the game's own computer opponent, which does use the variant's values.
        /// </summary>
        public static void StandIn(ISimulation game, int tick, Rng chance, List<Command> doing)
        {
            PongGame pong = (PongGame)game;
            int off = (pong.BallVx < 0 ? pong.BallY : PongGame.FieldH / 2) - pong.Paddle1Y;
            if (off > StandInDeadZone) doing.Add(new Command(1, "move", 1));
            if (off < -StandInDeadZone) doing.Add(new Command(1, "move", -1));
        }

        // This Pong goes on and on, so two minutes of it are played. A game whose rounds end says here when one is over, until the next
        // has begun. Then a whole round is played and the beginning of the next, which the stand-in begins with the key for it:
        //     public static bool Over(ISimulation game) { return ((FrogGame)game).Phase == Phase.Over; }

        /// <summary>
        /// Fill the tape with a player who looks at nothing: here one that holds a direction for a few dozen ticks, then
        /// picks another. tests/tapes/sample.json is made of it, and it presses everything that the rules know.
        /// </summary>
        public static void Script(Tape tape, Rng chance)
        {
            int dir = 0;
            int holdUntil = 0;
            for (int t = 0; t < tape.Ticks; t++)
            {
                if (t >= holdUntil)
                {
                    dir = chance.NextRange(-1, 1);
                    holdUntil = t + chance.NextRange(10, 50);
                }
                if (dir != 0) tape.Add(t, new Command(1, "move", dir));
            }
        }
    }
}
