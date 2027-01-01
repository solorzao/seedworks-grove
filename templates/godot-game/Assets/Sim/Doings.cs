// Something to do with one's hands that one can do well or badly, and never lose by: ready ones, of which an errand is made. Whoever goes wrong does it
// again. A game needs one or two of them, and each only where the story asks for it. One that has none needs nothing of this file.
//
//   new Carry(x, y, toX, toY, near)          carry something and set it down where it belongs. Good: how near to the middle of its place
//   new Hold(x, y, near, 90, 75)             hold the key, and let go at the right moment: full after 90 ticks, best at 75 of a hundred. Good: how near to that
//   new InOrder(near, places, 2, 0, 1)       ring or press a few things in an order that one has heard (Show) or was told: first places[2]. Good: how few mistakes
//   new Call(x, y, near, far)                call, and the nearer one is to what is hidden, the stronger it answers. Good: how few calls
//   new Turn(x, y, near, 174, 0, 720)        take hold of it and turn it until it is right: a clock, a valve. It stands in a file of its own, Turn.cs. Good: how near to that
//
// In the rules, in thousandths as everything there (in three dimensions x and z):
//   public Carry Milk;                                     Milk = new Carry(...);  in Start
//   bool busy = somebody near has something to say;        in each tick in which nobody talks. again: once for each press, act: as long as the key is down.
//   busy |= Milk.Step(X, Y, again && !busy, act);          True: the key is for it now. So one press does one thing, however much is in reach,
//   busy |= Pull.Step(X, Y, again && !busy, act);          and the view shows one hint, asked in the same order.
//   busy |= Touch.Step(X, Y, again, walks, busy);          Behind them come the small things,
//   Deer.Step(X, Y, again && !busy, act);                  and a Call last of all, for one calls from anywhere
//   Milk.Write(w, "milk");                                 in Write. Milk.Done: it is done, Milk.Since: for so many ticks, Milk.Good: how well, 1 to 100
// What is said afterwards may know how good it was ("Not a drop spilled!"). Nobody is scolded, and the way goes on all the same.
//
// The view draws what one has to know, so that no word is needed (Dots is in Kit/Dots.cs):
//   Carry    it lies at Milk.X, Milk.Y, or in her hands while Milk.Held, and it belongs to Milk.ToX, Milk.ToY: Dots.Arrow there. Milk.There: here it is right
//            It lies just where it was let go: who can jump gets `again` for it only while they stand, or it hangs in the air
//   Hold     while Pull.Full > 0: Dots.Fill(above it, Pull.Full, Pull.Best, Pull.Wide)   a ring that fills, with the place where it is good
//   InOrder  Bells.Sounds is the one that sounds in this moment, or -1, Bells.Since its ticks: it swings and is heard, each with a tone of its own.
//            Bells.Right: so many of them are right by now, Bells.Wrong: so many mistakes
//   Call     Deer.Answer, 0 to 100, for 60 ticks after a call: so strongly the branch shakes, or the sound comes back. Deer.Calls grows with each call.
//            What answers has to be in the picture, or the picture's edge on that side shows it
//   Dots.Key(at, "pick it up") beside it while Near: that is what the key does
//
// The stand-in asks each what to do next, before it hesitates:      var next = g.Milk.Next(g.X, g.Y, 8 * (2 - hand));
//   it goes to next.X, next.Y and does what next.Again and next.Act say: doing.Add(new Command(1, "again", 1)), ... "act", 1.
// In a walk (SimTests/Walk.cs):   x to milk.x      again      x to milk.to_x      again      wait until milk.done = 1
//   holding:   again      act until pull.full >= 75      wait 1

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    public abstract class Doing
    {
        /// <summary>Where the key is for it, and how near one has to come: 40 units of the picture or more, less is a matter of luck.</summary>
        public int X { get; protected set; }
        public int Y { get; protected set; }
        public readonly int Reach;
        /// <summary>Is one near enough, and is it not done yet?</summary>
        public bool Near { get; protected set; }
        public bool Done { get; private set; }
        public int Good { get; private set; }
        /// <summary>Ticks since it was done, or since what was last pressed there, called or let go. Never more than 600.</summary>
        public int Since { get; protected set; }

        protected Doing(int x, int y, int reach) { X = x; Y = y; Reach = reach; }

        /// <summary>One tick. True: the key is for it now.</summary>
        public bool Step(int x, int y, bool again, bool act)
        {
            if (Since < 600) Since++;
            Near = !Done && IsNear(x, y);
            bool mine = Near;
            if (!Done) Live(x, y, again, act);
            Near &= !Done;
            return mine;
        }

        protected virtual bool IsNear(int x, int y) { return Far(X - x, Y - y) <= Reach; }
        protected abstract void Live(int x, int y, bool again, bool act);
        /// <summary>What somebody does who knows how: where to go, and whether to press the key now or to keep it down. late: by so many ticks, 0 for a good hand.</summary>
        public abstract (int X, int Y, bool Again, bool Act) Next(int x, int y, int late);
        protected abstract void Rest(StateWriter w, string name);

        public void Write(StateWriter w, string name)
        {
            w.Bool(name + ".done", Done); w.Int(name + ".good", Good); w.Int(name + ".since", Since); w.Bool(name + ".near", Near);
            w.Int(name + ".x", X); w.Int(name + ".y", Y);
            Rest(w, name + ".");
        }

        protected void End(int good) { Done = true; Good = Math.Clamp(good, 1, 100); Since = 0; }

        /// <summary>All of it within a third of the way, and less and less from there to its end.</summary>
        protected static int Well(int off, int all) { return off >= all ? 0 : Math.Min(100, 150 - 150 * off / Math.Max(1, all)); }

        protected static int Far(long x, long y) { return (int)Math.Min(int.MaxValue, Land.Root(x * x + y * y)); }
    }

    public sealed class Carry : Doing
    {
        public readonly int ToX, ToY;
        public bool Held { get; private set; }
        /// <summary>Carries one it, and would it lie right here?</summary>
        public bool There { get; private set; }

        public Carry(int x, int y, int toX, int toY, int near) : base(x, y, near) { ToX = toX; ToY = toY; }

        protected override void Live(int x, int y, bool again, bool act)
        {
            if (Held) (X, Y) = (x, y);
            int off = Far(ToX - X, ToY - Y);
            bool set = again && Held;
            if (again && Near) { Held = !Held; Since = 0; }
            There = Held && off < Reach;
            if (set && off < Reach) End(Well(off, Reach)); // anywhere else it just lies there
        }

        public override (int X, int Y, bool Again, bool Act) Next(int x, int y, int late)
        {
            (int toX, int toY) = Held ? (ToX, ToY) : (X, Y);
            return (toX, toY, !Done && Far(toX - x, toY - y) < Reach / 2, false);
        }

        protected override void Rest(StateWriter w, string name) { w.Bool(name + "held", Held); w.Bool(name + "there", There); w.Int(name + "to_x", ToX); w.Int(name + "to_y", ToY); }
    }

    public sealed class Hold : Doing
    {
        public readonly int Takes, Best, Wide;
        private int _ticks;
        private bool _holds;
        /// <summary>How full it is, 0 to 100. Whoever holds on beyond that lets it go all the same, and begins again.</summary>
        public int Full { get { return _ticks * 100 / Takes; } }
        /// <summary>How often it was let go too early or too late.</summary>
        public int Missed { get; private set; }

        /// <summary>takes: ticks until it is full. best: where it is best, of a hundred. wide: so far before and behind that it still counts.
        /// Together they stay below 100, or whoever never lets go has done it too.</summary>
        public Hold(int x, int y, int near, int takes, int best, int wide = 15) : base(x, y, near) { Takes = takes; Best = best; Wide = wide; }

        protected override void Live(int x, int y, bool again, bool act)
        {
            if (!_holds)
            {
                _ticks = Math.Max(0, _ticks - 4);
                if (again && Near) { _holds = true; _ticks = 1; }
                return;
            }
            if (act && Near && _ticks < Takes) { _ticks++; return; }
            _holds = false;
            Since = 0;
            int good = Near ? Well(Math.Abs(Full - Best), Wide) : 0;
            if (good > 0) End(good); else Missed++;
        }

        public override (int X, int Y, bool Again, bool Act) Next(int x, int y, int late)
        {
            bool there = !Done && Far(X - x, Y - y) < Reach;
            return (X, Y, there && !_holds && _ticks == 0, there && _holds && _ticks < (Best * 100 + Math.Min(late * 10000 / Takes, Wide * 70)) * Takes / 10000);
        }

        protected override void Rest(StateWriter w, string name) { w.Int(name + "ticks", _ticks); w.Int(name + "full", Full); w.Bool(name + "holds", _holds); w.Int(name + "missed", Missed); }
    }

    public sealed class InOrder : Doing
    {
        /// <summary>So long one of them sounds before the next can.</summary>
        public const int Each = 32;
        public readonly IReadOnlyList<(int X, int Y)> Places;
        private readonly int[] _order;
        private int _which = -1, _shows = -1; // the one that sounded last, and which of the order sounds by itself now
        private bool _shown, _anew;
        public int Right { get; private set; }
        public int Wrong { get; private set; }
        /// <summary>Which of the places one stands at, or -1, and which one sounds now, or -1.</summary>
        public int At { get; private set; } = -1;
        public int Sounds { get { return Since < Each ? _which : -1; } }
        /// <summary>Does the order sound by itself now? Whoever presses meanwhile begins at once.</summary>
        public bool Shows { get { return _shows >= 0; } }

        /// <summary>order: which of the places comes first, which next, counted from 0. One may come twice.</summary>
        public InOrder(int near, (int X, int Y)[] places, params int[] order) : base(places[0].X, places[0].Y, near) { Places = places; _order = order; }

        /// <summary>Once, when one comes there: lets the order be heard, and from then on again after each mistake, and for whoever stands there
        /// for ten seconds and presses nothing. Without it one has to know the order from somewhere else, such as a talk.</summary>
        public void Show()
        {
            if (Done) return;
            (_shown, _anew, _shows, Right) = (true, false, 0, 0);
            Sound(_order[0]);
        }

        private void Sound(int which) { _which = which; Since = 0; }

        protected override bool IsNear(int x, int y)
        {
            At = -1;
            int least = Reach;
            for (int i = 0; i < Places.Count; i++)
            {
                int far = Far(Places[i].X - x, Places[i].Y - y);
                if (far <= least) { least = far; At = i; }
            }
            if (At >= 0) (X, Y) = Places[At];
            return At >= 0;
        }

        protected override void Live(int x, int y, bool again, bool act)
        {
            if (again && Near && (Shows || _which < 0 || Since >= Each / 2))
            {
                _shows = -1;
                Sound(At);
                _anew = At != _order[Right];
                Right = _anew ? 0 : Right + 1;
                if (_anew) Wrong++;
                if (Right == _order.Length) End(100 - 25 * Math.Min(3, Wrong));
            }
            else if (Shows && Since >= Each)
            {
                if (++_shows < _order.Length) Sound(_order[_shows]); else _shows = -1;
            }
            else if (_shown && !Shows && (_anew && Since >= 2 * Each || Near && Since >= 600)) Show();
        }

        public override (int X, int Y, bool Again, bool Act) Next(int x, int y, int late)
        {
            (int toX, int toY) = Done ? (x, y) : Places[_order[Right]];
            return (toX, toY, !Done && !Shows && (_which < 0 || Since >= Each / 2 + late) && !(_anew && _shown) && At == _order[Right], false);
        }

        protected override void Rest(StateWriter w, string name)
        {
            w.Int(name + "right", Right); w.Int(name + "wrong", Wrong); w.Int(name + "at", At); w.Int(name + "sounds", Sounds); w.Int(name + "which", _which);
            w.Int(name + "shows", _shows); w.Bool(name + "shown", _shown); w.Bool(name + "anew", _anew); w.Str(name + "order", string.Join(" ", _order));
        }
    }

    public sealed class Call : Doing
    {
        /// <summary>So long after a call the answer comes, and so long it lasts.</summary>
        public const int Waits = 24, Lasts = 60;
        private readonly int _far;
        private int _strong;
        public int Calls { get; private set; }
        /// <summary>How strongly it answers in this moment: 0 not at all, 100 when one stands before it.</summary>
        public int Answer { get { return Calls > 0 && Since >= Waits && Since < Waits + Lasts ? _strong : 0; } }

        /// <summary>It is found with a call from within near, and answers from within far. One calls from anywhere, so the key is always for it:
        /// it is stepped last, with `again &amp;&amp; !busy`.</summary>
        public Call(int x, int y, int near, int far) : base(x, y, near) { _far = far; }

        protected override bool IsNear(int x, int y) { return true; }

        protected override void Live(int x, int y, bool again, bool act)
        {
            if (!again || Calls > 0 && Since < Waits + Lasts / 2) return;
            Calls++;
            Since = 0;
            int off = Far(X - x, Y - y);
            _strong = off <= Reach ? 100 : Math.Max(0, 99 - (int)(99L * (off - Reach) / Math.Max(1, _far - Reach)));
            if (off <= Reach) End(100 - 10 * Math.Max(0, Calls - 4));
        }

        /// <summary>It calls about every two seconds on its way, and goes straight there: nobody can know that before the third call.</summary>
        public override (int X, int Y, bool Again, bool Act) Next(int x, int y, int late)
        {
            return (X, Y, !Done && (Calls == 0 || Since >= 110 + late), false);
        }

        protected override void Rest(StateWriter w, string name) { w.Int(name + "calls", Calls); w.Int(name + "answer", Answer); w.Int(name + "strong", _strong); }
    }
}
