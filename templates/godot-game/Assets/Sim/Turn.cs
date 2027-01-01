// A thing that one takes hold of and turns until it is right: the hands of a clock, a valve, the wheel of a crane. One more doing of the hands beside those in
// Doings.cs, and for the same moments; whoever lets go too early takes hold again and goes on from there.
//
//   new Turn(Lives, "Greta", x, z, 1500)             her clock, out of doors: it shows her hour (.Late("Greta", 360) in Lives.cs). Set right it is done, and Lives.Sets("Greta") is
//                                                    told by itself; let go at a wrong hour, she lives by that one from now on
//   new Turn(Lives, "Greta", Isle.Bakery, "the clock")     the same in her room: Chamber.Clock(800, name: "the clock") stands on its page
//   new Turn(x, z, 1500, 174, 0, 720)                one of nobody's: it stands at 174 (six minutes to three) and belongs at 0. There are 720, and behind the last one comes
//                                                    the first again. Clock.To = Lives.Minute % 720 in each tick: it belongs where the town's hour is
//   new Turn(x, z, 1200, 20, 75, 100, round: false)  a valve that stands at 20 and belongs at 75, and at 0 and at 100 it goes no further
//
// In the rules, in each tick in which nobody talks, beside the other doings. It reads the keys and the mouse itself, so it gets the commands, too:
//   busy |= Clock.Step(X, Z, again && !busy, act, commands);               in a room: ..., commands, In.Here)
//   if (Clock.Held) return;                                                while she has hold of it she walks nowhere
//   Clock.Write(w, "clock");                                               in Write
// One press takes hold, and one more lets go; or one holds the key, and lets go of that. In between left and right turn it, at first step by step and then faster
// and faster. With the mouse one takes the long hand at its end and the short one near the middle, and leads them round; a click beside the clock lets go.
//   Clock.At      where it stands, and Clock.To where it belongs     Clock.Off    so far it still has to go: more than 0 to the right, less than 0 to the left
//   Clock.Even    0 to 100, as near as it is: what ear and eye get. A clock limps less and less, a valve hisses less     Clock.Held   somebody has hold of it
// The view: one line in Live for a clock, _clock.Turns(g.Clock, _girl), shows all of that (Kit/Clocks.cs): the camera comes near, and the hands follow.
//
// The stand-in:    var next = g.Clock.Next(g.X, g.Z, 8 * (2 - hand));  as with every doing, and while g.Clock.Held:  doing.Add(new Command(1, "x", g.Clock.Way()));
// In a walk:       go to clock      again      x 1 until clock.off <= 0      again      wait until clock.done = 1

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    public sealed class Turn : Doing
    {
        /// <summary>While one has hold of it the view shows it so large, from the middle of the picture (480, 270) to its rim: the mouse counts on that.</summary>
        public const int Face = 170;
        private const int Left = 480, Top = 270, Tap = 20, Nowhere = -99999; // the middle of the picture; whoever lets go of the key sooner has only tapped it; the mouse has not moved yet

        public readonly int All, Wide;
        public readonly bool Round;
        /// <summary>The room that it is in, or null: outside.</summary>
        public readonly Chamber Room;
        /// <summary>Whose clock it is, or null.</summary>
        public readonly string Whose;
        private readonly Lives _lives;
        private readonly int _circle; // so much is one time round for who leads the long hand

        public int At { get; set; }
        public int To { get; set; }
        public bool Held { get; private set; }
        private int _way, _runs, _part, _held, _angle, _round, _x = Nowhere, _y = Nowhere;
        private bool _here = true, _down, _taken, _leads, _inner, _moved;
        private bool _click, _free, _takes; // what the mouse did in this tick

        /// <summary>at: where it stands, to: where it belongs, all: so many there are. round: behind the last one comes the first. wide: so far beside is right, too.</summary>
        public Turn(int x, int y, int near, int at, int to, int all, bool round = true, int wide = 5) : base(x, y, near)
        {
            if (all < 2 || wide * 2 >= all) throw new ArgumentException("of " + all + " that it can be turned through, " + wide + " on each side cannot all be right");
            (At, To, All, Round, Wide) = (at, to, all, round, wide);
            _circle = round && all == 720 ? 60 : all;
        }

        /// <summary>Somebody's clock, out of doors or in a room. wide: so many minutes beside is right, too.</summary>
        public Turn(Lives lives, string whose, int x, int y, int near, int wide = 5) : this(lives, whose, null, x, y, near, wide) { }
        public Turn(Lives lives, string whose, Chamber room, string clock, int near = 1300, int wide = 5) : this(lives, whose, room, Before(room, clock).X, Before(room, clock).Z, near, wide) { }

        private Turn(Lives lives, string whose, Chamber room, int x, int y, int near, int wide) : this(x, y, near, 0, 0, 720, true, wide)
        {
            (_lives, Whose, Room) = (lives, whose, room);
            if (!lives[whose].Own) throw new ArgumentException(whose + " has no hour of their own, and a clock that is right cannot be set: say .Late(\"" + whose + "\", 90) on the page of Lives");
            if (Math.Abs(lives[whose].Late) > 360) throw new ArgumentException("the clock of " + whose + " is wrong by more than 360 minutes: on a clock nobody can tell eight hours late from four hours early");
            Follows();
        }

        private static (int X, int Z) Before(Chamber room, string clock) { room.Before(clock, out int x, out int z); return (x, z); }

        /// <summary>So far it still has to go: more than 0 to the right, less than 0 to the left.</summary>
        public int Off { get { int off = To - At; return Round ? ((off + All / 2) % All + All) % All - All / 2 : off; } }
        /// <summary>0 to 100, as near as it is to where it belongs.</summary>
        public int Even { get { return 100 - Math.Min(100, Math.Abs(Off) * 100 / Math.Max(1, Round ? All / 2 : All)); } }

        [Obsolete("it reads the keys itself: Step(X, Z, again && !busy, act, commands)", true)]
        public new bool Step(int x, int y, bool again, bool act) { throw new NotSupportedException(); }

        /// <summary>One tick. True: the key is for it now. here: the room in which she is, or null.</summary>
        public bool Step(int x, int y, bool again, bool act, IReadOnlyList<Command> commands, Chamber here = null)
        {
            (_way, _click, _free, _takes, _here) = (0, false, false, false, here == Room);
            foreach (Command one in commands)
                switch (one.Action)
                {
                    case "x": _way = Math.Sign(one.Value); break;
                    case "point_x": _x = one.Value; break;
                    case "point_y": _y = one.Value; break;
                    case "click": _click = one.Value > 0; _free = one.Value == 0; break;
                    case "take": _takes = true; break; // somebody clicked on it in the picture
                }
            Follows();
            return base.Step(x, y, again, act);
        }

        private void Follows()
        {
            if (_lives != null) { To = _lives.Minute % All; if (!Held && !Done) At = (_lives[Whose].Minute % All + All) % All; }
            if (Done) At = To;
        }

        protected override bool IsNear(int x, int y) { return _here && base.IsNear(x, y); }

        protected override void Live(int x, int y, bool again, bool act)
        {
            if (!Held)
            {
                if (!Near || !again && !_takes) return;
                (Held, _down, _taken, _held, _runs, _leads, _moved, Since) = (true, act, true, 0, 0, false, false, 0);
                return;
            }
            _held++;
            bool lets = again || !Near || _down && !act && _held > Tap;
            _down &= act;
            lets |= Mouse();
            if (!_leads) Keys();
            if (lets) Ends();
        }

        private void Keys()
        {
            if (_way == 0) { _runs = 0; return; }
            if (_runs == 0 || Math.Sign(_runs) != _way) (_runs, _part) = (0, 1000); // the first step at once
            _runs += _way;
            int most = Math.Max(170, All * 1000 / 360), fast = 170 + (most - 170) * Math.Clamp(Math.Abs(_runs) - 20, 0, 90) / 90;
            if (Math.Abs(Off) * 24 < All && Math.Sign(Off) == _way) fast = Math.Min(fast, 500); // where it belongs it goes a little harder: one feels it
            _part += _runs == _way ? 0 : fast;
            Moves(_way * (_part / 1000));
            _part %= 1000;
        }

        /// <summary>True: a click beside it, or it was let go where it belongs.</summary>
        private bool Mouse()
        {
            if (_x == Nowhere || _y == Nowhere) return false;
            int far = Far(_x - Left, _y - Top), angle = Ways.Turn(_x - Left, _y - Top);
            if (_click)
            {
                if (far > Face * 5 / 4) return true;
                (_leads, _inner, _angle, _round) = (true, far < Face / 2, angle, 0);
                return false;
            }
            if (!_leads) return false;
            if (_free) { _leads = false; return Math.Abs(Off) <= Wide; }
            if (far < 12) return false; // too near to the middle to say which way it points
            int by = ((angle - _angle + 180) % 360 + 360) % 360 - 180;
            _angle = angle;
            _round += by * (_inner ? All : _circle);
            Moves(_round / 360);
            _round %= 360;
            return false;
        }

        private void Moves(int by)
        {
            if (by == 0) return;
            _moved = true;
            At = Round ? ((At + by) % All + All) % All : Math.Clamp(At + by, 0, All);
        }

        private void Ends()
        {
            int off = Off;
            (Held, _leads, Since) = (false, false, 0);
            if (Math.Abs(off) <= Wide)
            {
                At = To;
                End(Well(Math.Abs(off), Wide + 1));
                _lives?.Sets(Whose);
            }
            else if (_moved) _lives?.Sets(Whose, off);
        }

        /// <summary>What somebody does who knows how: takes hold, and lets go when it is right. Which key turns it meanwhile says Way.</summary>
        public override (int X, int Y, bool Again, bool Act) Next(int x, int y, int late)
        {
            bool there = !Done && Far(X - x, Y - y) < Reach;
            return (X, Y, there && (!Held && Since >= Math.Min(late, 60) || Held && _held > 5 + late && Way(late) == 0), false);
        }

        /// <summary>The key that turns it to where it belongs: 1 right, -1 left, 0 none.</summary>
        public int Way(int late = 0) { return Held && Math.Abs(Off) > (late > 0 ? Wide / 2 : 0) ? Math.Sign(Off) : 0; }

        protected override void Rest(StateWriter w, string name)
        {
            w.Int(name + "at", At); w.Int(name + "to", To); w.Int(name + "off", Off); w.Bool(name + "held", Held); w.Bool(name + "taken", _taken);
            w.Str(name + "hand", _runs + " " + _part + " " + _held + " " + _angle + " " + _round + " " + _x + " " + _y + (_down ? " down" : "") + (_leads ? _inner ? " short" : " long" : "") + (_moved ? " moved" : ""));
        }
    }
}
