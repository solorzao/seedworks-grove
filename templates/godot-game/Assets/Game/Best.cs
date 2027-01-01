// The best score, kept from one day to the next (Settings.cs says for whom). In the view, in the tick in which a round has ended:
//   bool best = Best.Take(points);            is it a new best? It is kept, then
//   bool best = Best.Take(ticks, less: true); for a game in which less is better, such as a time
// Once for each round: the second time it is no new best any more. At any time:
//   Best.Score                                the number, or 0: there is none yet
// The rules know nothing of it, so a recorded game is the same whoever plays it. The quick sketch keeps its own: it has the title of the real
// game and so its folder, and it counts in another way.

namespace Game.Runtime
{
    public static class Best
    {
        /// <summary>A sketch counts in its own way, and has the same folder as the game that is built after it. So its file is another one.</summary>
        public static readonly string Name = typeof(Best).Assembly.GetType("Game.Runtime.SketchView") == null ? "best.txt" : "best-of-the-sketch.txt";

        public static int Score { get { return Then ?? _score; } private set { _score = value; } }
        private static int _score;

        /// <summary>While a closed game goes through its rounds again, unheard (Kept.cs): the best as it was in each of them, so that the view says of a
        /// round what it said then. Nothing of it is written. Else null.</summary>
        public static int? Then;

        public static bool Take(int points, bool less = false)
        {
            if (Then is int then)
            {
                if (Better(points, then, less)) Then = points;
                return Then != then;
            }
            if (Sounds.Silent && points == Score) return points > 0; // kept by an older game, that did not know what was the best then
            if (Settings.Folder != null) Score = Better(Kept(), Score, less) ? Kept() : Score; // another window may have written a better one
            if (!Better(points, Score, less)) return false;
            Score = points;
            Settings.Write(Name, points + "\n");
            return true;
        }

        public static void Load() { Score = Kept(); }

        private static bool Better(int one, int than, bool less)
        {
            return one > 0 && (than == 0 || (less ? one < than : one > than));
        }

        private static int Kept()
        {
            return int.TryParse(Settings.Read(Name), out int kept) && kept > 0 ? kept : 0;
        }
    }
}
