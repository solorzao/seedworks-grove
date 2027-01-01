// Controls: C9 (determinism).
// The journal of whoever plays: what one wants to do, what one knows, whom one has met, what one has said, and the map. The rules write it, each
// entry in one line, and the view draws it as a book (Kit/Book.cs: Book.Show(g.Journal); last in Write). In the rules:
//
//   public readonly Journal Journal;                     in the constructor of the game: Journal = new Journal(Talk);   without a talk: new Journal()
//   if (Journal.Step(commands)) return;                  first in Step: while one reads the game stands still, and all of the following comes after it
//   Journal.Want("Find the key of the mill", "Hanne");   what one wants to do, and for whom. Beside it is Art/hanne.svg or talk-hanne.svg, when there is one
//   Journal.Want("Ask at the mill", "Hanne", x: g.MillX, z: g.MillZ);      the same, and the map shows where she waits. With several places: place: 3
//   Journal.Done("Find the key of the mill");            it is ticked off, and no longer on the map
//   Journal.Learn("The key lay in the well.", "key");    what one has learned, with a picture of Assets/Art
//   Journal.Met("Hanne", "She bakes before it is light.");                 whom one has met. A second time with other words it says those
//   Journal.Clock(g.Day, g.Minute);                      in each tick, in a game with days: from then on each entry has its day and its hour. Minutes since midnight
//   Journal.Here(X, Z);                                  in each tick, on a Land: where one is. The map shows what one has come near to (sees: 40 metres)
//   Journal.Here(In.Outside(X, Z));                      the same in a town with rooms that one goes into: in there it is the door of the house (Chamber.cs)
//   Journal.Here(Places);                                the same in a game with several places: it shows where one has been
//   Journal.Finds = Lives.Finds;                         in the constructor: whom one has met, the book says where they are at this hour, and who waits has the flag on the map there (Lives.cs)
//   Journal.Write(w);                                    in Write
// The same line once more writes nothing new, so it may stand there in every tick. What one has answered in a Talk comes into it by itself.
//
// J opens and closes it, and a gamepad has it on its shoulders: the command "journal". A click beside the book closes it, too. The arrows turn its
// pages (x), and so does "turn" 1 or -1; "page" 2 opens the second of its parts. In a walk: open the journal, turn the page, close the journal.

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    /// <summary>The chapters of the journal, in their order.</summary>
    public enum Chapter { Wants, Knows, Met, Said, Map, Blank }

    public sealed class Journal
    {
        public const int Nowhere = int.MinValue, Square = 8000; // what one has seen of a land is kept in squares of 8 metres

        public sealed class Entry
        {
            public Chapter Chapter;
            public string Words = "", Who = "", Asked = ""; // Who: whom it is about, or what. Asked: what one has answered
            public int Day, Minute = -1, X = Nowhere, Z = Nowhere, Place;
            public bool Done, Seen;
        }

        /// <summary>One side of the book: so many entries of a part, from this one on.</summary>
        public readonly struct Side
        {
            public readonly Chapter Chapter;
            public readonly int First;
            public Side(Chapter part, int first) { Chapter = part; First = first; }
        }

        /// <summary>So many entries have room on a side.</summary>
        public static int Room(Chapter part) { return part == Chapter.Said ? 3 : 4; }

        private readonly Talk _talk;
        private readonly List<Entry> _all = new List<Entry>();
        private readonly HashSet<(int, int)> _seen = new HashSet<(int, int)>();
        private readonly List<Side> _sides = new List<Side>();
        private (int, int) _square = (Nowhere, Nowhere);
        private int _answers, _day, _minute = -1, _way;
        private long _sum; // of the squares that one has seen

        /// <summary>Where somebody of this name is now: in words, and on the land. null: nobody is called so.</summary>
        public Func<string, (string Where, int X, int Z)?> Finds;

        public Journal(Talk talk = null) { _talk = talk; }

        /// <summary>Where the map has the flag of this wish: where the page said, or where they are who wait for it. null: nowhere.</summary>
        public (int X, int Z)? Waits(Entry one)
        {
            if (one.Chapter != Chapter.Wants || one.Done) return null;
            if (one.X != Nowhere) return (one.X, one.Z);
            return one.Who != "" && Finds?.Invoke(one.Who) is (string, int, int) found ? (found.Item2, found.Item3) : ((int, int)?)null;
        }

        public IReadOnlyList<Entry> All { get { return _all; } }
        /// <summary>Does one read in it now?</summary>
        public bool Open { get; private set; }
        /// <summary>Two sides lie open: this is 0 for the first two, 1 for the next.</summary>
        public int Page { get; private set; }
        public int Pages { get { return (Sides.Count + 1) / 2; } }
        /// <summary>So many entries nobody has seen yet.</summary>
        public int New { get { int all = 0; foreach (Entry one in _all) if (!one.Seen) all++; return all; } }
        /// <summary>Where one is on the land, or Nowhere, and the places of a game that has several, or null.</summary>
        public int X { get; private set; } = Nowhere;
        public int Z { get; private set; } = Nowhere;
        public Places Places { get; private set; }

        public void Want(string what, string who = "", int x = Nowhere, int z = Nowhere, int place = 0)
        {
            Entry one = Find(Chapter.Wants, what) ?? Add(Chapter.Wants, what, who);
            if (!one.Done) (one.X, one.Z, one.Place) = (x, z, place); // who waits may walk about
        }

        public void Done(string what)
        {
            Entry one = Find(Chapter.Wants, what) ?? Add(Chapter.Wants, what, ""); // some find a thing before anybody has asked for it
            if (!one.Done) (one.Done, one.Seen) = (true, false);
        }

        public void Learn(string what, string picture = "") { if (Find(Chapter.Knows, what) == null) Add(Chapter.Knows, what, picture); }

        public void Met(string who, string what = "")
        {
            Entry one = _all.Find(each => each.Chapter == Chapter.Met && each.Who == who) ?? Add(Chapter.Met, what, who);
            if (one.Words != what && what != "") (one.Words, one.Seen) = (what, false);
        }

        /// <summary>Does it stand in there, and is it not done yet?</summary>
        public bool Wants(string what) { return Find(Chapter.Wants, what) is Entry one && !one.Done; }

        public void Clock(int day, int minute) { _day = day; _minute = minute; }

        public void Here(Places places) { Places = places; }

        public void Here((int X, int Z) at, int sees = 40) { Here(at.X, at.Z, sees); }

        public void Here(int x, int z, int sees = 40)
        {
            X = x; Z = z;
            (int I, int J) now = (Of(x), Of(z));
            if (now == _square) return;
            _square = now;
            int far = sees * Land.M / Square;
            (int left, int top, int right, int low) = Around;
            Around = (Math.Min(left, now.I - far), Math.Min(top, now.J - far), Math.Max(right, now.I + far), Math.Max(low, now.J + far));
            for (int j = -far; j <= far; j++)
                for (int i = -far; i <= far; i++)
                    if (i * i + j * j <= far * far && _seen.Add((now.I + i, now.J + j))) _sum += (now.I + i) * 7919L + (now.J + j) * 104729L + 1;
        }

        /// <summary>So many squares one has seen, and the first and the last of them in each direction.</summary>
        public int Squares { get { return _seen.Count; } }
        public (int Left, int Top, int Right, int Low) Around { get; private set; } = (int.MaxValue, int.MaxValue, int.MinValue, int.MinValue);

        /// <summary>Has one come near to this square of the land? i and j as Of gives them.</summary>
        public bool Seen(int i, int j) { return _seen.Contains((i, j)); }
        public static int Of(int at) { return (at + 4096 * Square) / Square - 4096; }

        private Entry Find(Chapter part, string what) { return _all.Find(one => one.Chapter == part && one.Words == what); }

        private Entry Add(Chapter part, string what, string who)
        {
            Entry one = new Entry { Chapter = part, Words = what, Who = who, Day = _day, Minute = _minute };
            _all.Add(one);
            _sides.Clear();
            return one;
        }

        /// <summary>The entries of a part as they stand in the book: what one still wants to do comes before what is done.</summary>
        public List<Entry> Of(Chapter part)
        {
            List<Entry> found = _all.FindAll(one => one.Chapter == part && !one.Done);
            found.AddRange(_all.FindAll(one => one.Chapter == part && one.Done));
            return found;
        }

        /// <summary>All sides of the book. What one wants and what one knows is always there, the rest when something stands in it; the map takes two.</summary>
        public IReadOnlyList<Side> Sides
        {
            get
            {
                if (_sides.Count > 0) return _sides;
                foreach (Chapter part in new[] { Chapter.Wants, Chapter.Knows, Chapter.Met, Chapter.Said })
                {
                    int many = _all.FindAll(one => one.Chapter == part).Count;
                    for (int first = 0; first < many || first == 0 && part <= Chapter.Knows; first += Room(part)) _sides.Add(new Side(part, first));
                }
                if (_sides.Count % 2 != 0) _sides.Add(new Side(Chapter.Blank, 0));
                if (X == Nowhere && Places == null) return _sides;
                _sides.Add(new Side(Chapter.Map, 0)); _sides.Add(new Side(Chapter.Map, 1));
                return _sides;
            }
        }

        /// <summary>The parts that there are, each once, for whoever opens one of them: the first is 1.</summary>
        public List<Chapter> Parts()
        {
            List<Chapter> found = new List<Chapter>();
            foreach (Side one in Sides) if (one.Chapter != Chapter.Blank && !found.Contains(one.Chapter)) found.Add(one.Chapter);
            return found;
        }

        /// <summary>One tick, first of all. True while one reads in it, and nothing else goes on.</summary>
        public bool Step(IReadOnlyList<Command> commands)
        {
            for (; _talk != null && _answers < _talk.Answers; _answers++)
            {
                (string who, string asked, string said) = _talk.Answer(_answers);
                Entry one = Add(Chapter.Said, said, who);
                (one.Asked, one.Seen) = (asked, true); // one knows what one has said
            }
            int way = 0, turn = 0, part = 0;
            bool key = false, closes = false;
            foreach (Command one in commands)
            {
                if (one.Action == "x") way = Math.Sign(one.Value);
                else if (one.Action == "turn") turn = Math.Sign(one.Value);
                else if (one.Action == "page") part = one.Value;
                else if (one.Action == "journal") key = one.Value != 0;
                else if (one.Action == "again") closes = one.Value != 0;
            }
            if (!Open)
            {
                if (!key || _talk != null && _talk.On) return false;
                Open = true;
                _way = 1; // an arrow that one has walked with turns no page until it was let go
                _sides.Clear();
                for (int i = Sides.Count - 1; i >= 0; i--) if (On(Sides[i]).Exists(one => !one.Seen)) Page = i / 2; // where something new stands
                Page = Math.Clamp(Page, 0, Pages - 1);
                return true;
            }
            if (way != 0 && _way == 0) turn = way;
            _way = way;
            if (key || closes) { Look(); Open = false; return true; }
            List<Chapter> parts = Parts();
            int to = Math.Clamp(Page + turn, 0, Pages - 1);
            if (part > 0 && part <= parts.Count) to = _sides.FindIndex(one => one.Chapter == parts[part - 1]) / 2;
            if (to == Page) return true;
            Look();
            Page = to;
            return true;
        }

        /// <summary>What stands on this side.</summary>
        public List<Entry> On(Side side)
        {
            List<Entry> all = Of(side.Chapter);
            return side.Chapter >= Chapter.Map ? all : all.GetRange(side.First, Math.Min(Room(side.Chapter), all.Count - side.First));
        }

        private void Look()
        {
            for (int i = Page * 2; i < Math.Min(Sides.Count, Page * 2 + 2); i++) foreach (Entry one in On(Sides[i])) one.Seen = true;
        }

        public void Write(StateWriter w)
        {
            w.Bool("journal.open", Open); w.Int("journal.page", Page); w.Int("journal.new", New); w.Int("journal.way", _way); w.Int("journal.answers", _answers);
            if (_minute >= 0) { w.Int("journal.day", _day); w.Int("journal.minute", _minute); }
            if (_square.Item1 != Nowhere) { w.Int("journal.seen", _seen.Count); w.Int("journal.squares", _sum); w.Int("journal.at", _square.Item1 * 10000L + _square.Item2); }
            for (int i = 0; i < _all.Count; i++)
            {
                Entry one = _all[i];
                string about = one.Who + "/" + one.Day + "/" + one.Minute + (one.X == Nowhere ? "" : "/" + one.X + "," + one.Z) + (one.Place == 0 ? "" : "/" + one.Place);
                w.Str("journal" + (i + 1), one.Chapter + ": " + one.Words + " (" + about + ")" + (one.Done ? " done" : "") + (one.Seen ? "" : " new"));
            }
        }
    }
}
