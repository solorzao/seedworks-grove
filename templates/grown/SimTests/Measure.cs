// Controls: C27 (experiment contract), C9 (determinism).
// Rule: this file is the game's own, like Tests.cs. It says who plays the game when nobody is at the keys. Program.cs lets the
// stand-in play one match for each seed and reports the game's counters, so an experiment can compare sets of values.
// Same seed + same ticks + same tuning => same counters, every time.
// The pictures and the film of a whole round are made of what it does, too: python tools/godot_run.py picture <game> --played
//
// The stand-in is that of the sketch and lies in StandIn.cs: one class with three hands, 0 clumsy, 1 fair, 2 good.
//
// Protected by control C5: the builder role may not edit this file.

using System.Collections.Generic;
using Game.Sim;

namespace SimTests
{
    public static class Measure
    {
        /// <summary>The game's run counters, in the order of GameFactory.CounterNames. The sketch counted nothing but its points.</summary>
        public static IEnumerable<KeyValuePair<string, long>> Counters(ISimulation game)
        {
            return new[] { new KeyValuePair<string, long>("points", Game.Sim.StandIn.Points(game)) };
        }

        /// <summary>What the stand-in for a person does in the coming tick: the fair hand. It looks at the game, and never at the numbers that can be changed.</summary>
        public static void StandIn(ISimulation game, int tick, Rng chance, List<Command> doing)
        {
            Game.Sim.StandIn.Play(game, tick, 1, chance, doing);
        }

        /// <summary>Is a round over, and the next one has not begun?</summary>
        public static bool Over(ISimulation game)
        {
            return Game.Sim.StandIn.Over(game);
        }

        /// <summary>
        /// Fill the tape with a player who looks at nothing: it holds keys for a few dozen ticks, then others, and points and clicks somewhere.
        /// tests/tapes/sample.json is made of it, and it presses everything that InputSource.cs can tell the rules.
        /// </summary>
        public static void Script(Tape tape, Rng chance)
        {
            int x = 0, y = 0, act = 0, until = 0;
            for (int t = 0; t < tape.Ticks; t++)
            {
                if (t >= until)
                {
                    x = chance.NextRange(-1, 1);
                    y = chance.NextRange(-1, 1);
                    act = chance.NextInt(2);
                    until = t + chance.NextRange(10, 50);
                    tape.Add(t, new Command(1, "point_x", chance.NextInt(960)));
                    tape.Add(t, new Command(1, "point_y", chance.NextInt(540)));
                    tape.Add(t, new Command(1, "click", chance.NextInt(2)));
                    if (act == 1) tape.Add(t, new Command(1, "again", 1));
                }
                if (x != 0) tape.Add(t, new Command(1, "x", x));
                if (y != 0) tape.Add(t, new Command(1, "y", y));
                if (act != 0) tape.Add(t, new Command(1, "act", 1));
            }
        }
    }
}
