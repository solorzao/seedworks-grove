// Controls: C8 (boot smoke), C21 (bug-to-regression).
// This game's own tests. What holds for every game is tested in EveryGame.cs, with the helpers that the tests here use:
// no ticket has to touch or read it. Add a test = one line in All, and one method.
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
using static SimTests.EveryGame;

namespace SimTests
{
    public static partial class Tests
    {
        public static readonly KeyValuePair<string, Action>[] All =
        {
            T("Round: it comes to its end, and the next one begins", RoundEndsAndBeginsAgain),
            T("Tuning: every number changes the game", EveryNumberChangesTheGame),
        };

        private static void RoundEndsAndBeginsAgain()
        {
            World w = GameFactory.CreateWorld(1);
            Rng chance = new Rng(1);
            List<Command> doing = new List<Command>();
            foreach (bool over in new[] { true, false })
            {
                int late = w.Tick + 5 * 60 * 60;
                while (Measure.Over(w.Sim) != over)
                {
                    Check(w.Tick < late, over ? "the stand-in played for five minutes, and the round had no end" : "after the end no new round began");
                    doing.Clear();
                    Measure.StandIn(w.Sim, w.Tick, chance, doing);
                    w.Step(doing);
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
    }
}
