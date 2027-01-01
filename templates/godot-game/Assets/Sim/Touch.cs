// Things that answer a press and that nobody has to press: one sits down on the bench, strokes the cat, knocks, rings, opens, looks, takes. What is
// small costs a line here and a line in the view, and a world in which the hands can do something feels alive. A game without any needs nothing of it.
//
//   public Touch Touch;
//   Touch = new Touch(new Thing("bench", Does.Sit, 300 * U, 400 * U, 50 * U, "sit down"),     in Start: one word for the state, what one does, where, from
//       new Thing("cat", Does.Stroke, 420 * U, 410 * U, 40 * U, "stroke the cat"));           how near, and the words beside the key. In three dimensions x and z
//   Touch.Step(X, Y, again, x != 0 || y != 0, busy);                                          in each tick, last. again: once for each press. The two after it:
//                                                                                             does one walk? Is the key for something else, a talk or an errand
//                                                                                             in reach (Doings.cs says it)? That goes first. True: the key is taken
//   Touch.Write(w);                                                                           in Write
//
// The view: Touch.Near is what one could do now, or null:        if (g.Touch.Near is Thing near && !near.Answers) Dots.Key(above it, near.Says);
//   Touch.Times grows with each press, and Touch.Last answers:   if (g.Touch.Times > _touched) switch (g.Touch.Last.Name) { case "cat": Sounds.Play(Purr); ... }
//   Nothing is stepped while somebody talks, so no hint then: !g.Talk.On
//   Touch.Sits is what one sits on, or null: draw the figure there. It stands up with the first step, or with the key.
//   Answers is true for a second after the press, and Since counts its ticks: for what moves while it answers. A door (Open) is Open or shut; what one took (Take) is Gone.
// Nothing here is solid: the rules keep her out of the cat, or the view draws her beside it while she strokes it.
// Each answers so that one sees and hears it: a sound, and something that moves for a second. In a walk (SimTests/Walk.cs):
//   x to 300000      again      wait until touch.sits = bench      mark she sits

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    public enum Does { Sit, Stroke, Knock, Ring, Open, Look, Take }

    public sealed class Thing
    {
        public readonly string Name, Says;
        public readonly Does Does;
        /// <summary>Where it is. The rules may move it: a cat walks about. And it may be Gone for as long as it is not there yet.</summary>
        public int X, Y;
        public bool Gone;
        /// <summary>How near one has to come.</summary>
        public readonly int Reach;
        /// <summary>How often it has answered, and for how many ticks by now: -1 before the first time, and never more than 600.</summary>
        public int Times { get; internal set; }
        public int Since { get; internal set; } = -1;
        public bool Answers { get { return Since >= 0 && Since < 60; } }
        /// <summary>A door after the first press, until the next one.</summary>
        public bool Open { get { return Does == Does.Open && Times % 2 == 1; } }

        public Thing(string name, Does does, int x, int y, int reach, string says)
        {
            if (name == "" || name.Contains(' ')) throw new ArgumentException("the name of a thing is one word, for the state, and \"" + name + "\" is not");
            (Name, Does, X, Y, Reach, Says) = (name, does, x, y, reach, says);
        }
    }

    public sealed class Touch
    {
        public readonly IReadOnlyList<Thing> All;
        public Thing Near { get; private set; }
        public Thing Sits { get; private set; }
        public Thing Last { get; private set; }
        public int Times { get; private set; }

        public Touch(params Thing[] all)
        {
            All = all;
            for (int i = 0; i < all.Length; i++)
                if (Array.FindIndex(all, one => one.Name == all[i].Name) < i) throw new ArgumentException("two things are called \"" + all[i].Name + "\"");
        }

        public Thing this[string name]
        {
            get
            {
                foreach (Thing one in All) if (one.Name == name) return one;
                throw new ArgumentException("nothing here is called \"" + name + "\"");
            }
        }

        /// <summary>One tick. True: the key is for something already, here or before it, and nothing behind it may have it.</summary>
        public bool Step(int x, int y, bool again, bool walks, bool busy = false)
        {
            foreach (Thing one in All) if (one.Since >= 0 && one.Since < 600) one.Since++;
            bool sat = Sits != null;
            if (walks || again && !busy) Sits = null;
            Near = null;
            if (busy || Sits != null) return true;
            long least = long.MaxValue;
            foreach (Thing one in All)
            {
                long dx = one.X - x, dy = one.Y - y, far = dx * dx + dy * dy;
                if (!one.Gone && far < least && far <= (long)one.Reach * one.Reach) { least = far; Near = one; }
            }
            if (!again || Near == null || sat) return Near != null || again && sat; // the key that lets one stand up does nothing else
            (Last, Near.Since) = (Near, 0);
            Near.Times++; Times++;
            if (Near.Does == Does.Sit) Sits = Near;
            if (Near.Does == Does.Take) Near.Gone = true;
            if (Near.Does == Does.Sit || Near.Does == Does.Take) Near = null;
            return true;
        }

        public void Write(StateWriter w)
        {
            w.Str("touch.near", Near == null ? "" : Near.Name); w.Str("touch.sits", Sits == null ? "" : Sits.Name); w.Str("touch.last", Last == null ? "" : Last.Name);
            foreach (Thing one in All)
            {
                string its = "touch." + one.Name;
                w.Int(its, one.Times); w.Int(its + ".since", one.Since); w.Bool(its + ".gone", one.Gone); w.Int(its + ".x", one.X); w.Int(its + ".y", one.Y);
            }
        }
    }
}
