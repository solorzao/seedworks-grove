// What answers at once when something happens: dots that fly, rings, words that rise, and an arrow that points. In the world of Art.

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed class Dots
    {
        private struct One
        {
            public Vector2 At, By, To;
            public int Age, Life;
            public float Size, Fall;
            public Color Color;
            public string Words;
            public bool Flies, Ring, Low;
        }

        private readonly List<One> _all = new List<One>();
        private readonly Random _chance = new Random(3); // only for the look
        private readonly CanvasItem _on;
        private readonly Art _art;
        private int _tick;
        private bool _under;
        internal float Loud = 1f; // an arrow fades while a great moment is shown

        public Dots(CanvasItem on, Art art) { _on = on; _art = art; }

        /// <summary>Dots in all directions. speed: units in a tick; fall: how they are pulled down (0: not at all).</summary>
        public void Burst(Vector2 at, Color color, int many = 12, float speed = 3.5f, float size = 4f, float fall = 0.09f)
        {
            for (int i = 0; i < many; i++)
                _all.Add(new One { At = at, By = Vector2.FromAngle(Any() * Mathf.Tau) * speed * (0.4f + 0.8f * Any()) - new Vector2(0f, fall * 12f),
                    Life = 24 + (int)(24 * Any()), Size = size * (0.5f + 0.8f * Any()), Fall = fall, Color = color });
        }

        /// <summary>A single one that stays and fades: a trail, dust, a drop. It lies above everything, or where Paint calls Dots.Under().</summary>
        public void Leave(Vector2 at, Color color, float size = 3f, int life = 30, Vector2 by = default, float fall = 0f)
        {
            _all.Add(new One { At = at, By = by, Life = life, Size = size, Fall = fall, Color = color, Low = true });
        }

        /// <summary>One that flies from here to there: a coin to its number.</summary>
        public void Fly(Vector2 from, Vector2 to, Color color, float size = 7f, int life = 28)
        {
            _all.Add(new One { At = from, To = to, Life = life, Size = size, Color = color, Flies = true });
        }

        /// <summary>A ring that grows to this size and fades.</summary>
        public void Ring(Vector2 at, Color color, float size = 60f, int life = 24)
        {
            _all.Add(new One { At = at, Life = life, Size = size, Color = color, Ring = true });
        }

        /// <summary>Words that rise from there and fade: "+2".</summary>
        public void Rise(string words, Vector2 at, Color color, float size = 26f, int life = 60)
        {
            _all.Add(new One { At = at, Words = words, Life = life, Size = size, Color = color });
        }

        /// <summary>In Paint: a round dot.</summary>
        public void Dot(Vector2 at, float size, Color color)
        {
            _art.Place(at);
            _on.DrawCircle(Vector2.Zero, size, color, true, -1f, true);
            _art.Place(Vector2.Zero);
        }

        /// <summary>In Paint: an arrow whose tip nods at this place, from above, or turned (radians).</summary>
        public void Arrow(Vector2 at, Color? color = null, float turn = 0f)
        {
            if (Loud < 0.02f) return;
            Color its = color ?? Colors.White;
            its.A *= Loud;
            Vector2[] shape =
            {
                new Vector2(0f, 0f), new Vector2(-20f, -22f), new Vector2(-8.5f, -22f), new Vector2(-8.5f, -44f),
                new Vector2(8.5f, -44f), new Vector2(8.5f, -22f), new Vector2(20f, -22f), new Vector2(0f, 0f),
            };
            bool was = _art.Bright;
            _art.Bright = true;
            Vector2 nod = new Vector2(0f, -7f - 6f * Mathf.Sin(_tick * 0.11f)).Rotated(turn);
            _art.Place(at + nod + new Vector2(1.5f, 4f), turn);
            _on.DrawColoredPolygon(shape[..7], new Color(0.05f, 0.13f, 0.22f, 0.28f * Loud));
            _art.Place(at + nod, turn);
            _on.DrawColoredPolygon(shape[..7], its);
            _on.DrawPolyline(shape, its, 2f, true); // smooth edges
            _art.Bright = was;
            _art.Place(Vector2.Zero);
        }

        public void Clear() { _all.Clear(); }

        public void Step()
        {
            _tick++;
            for (int i = _all.Count - 1; i >= 0; i--)
            {
                One one = _all[i];
                one.Age++;
                one.By.Y += one.Fall;
                one.At += one.By;
                if (one.Age >= one.Life) _all.RemoveAt(i); else _all[i] = one;
            }
        }

        /// <summary>In Paint: what Leave has left is drawn here, and so behind all that comes after this.</summary>
        public void Under()
        {
            _under = true;
            foreach (One one in _all) if (one.Low) Fading(one);
        }

        public void Draw(Words words)
        {
            foreach (One one in _all)
            {
                if (one.Low && _under) continue;
                float part = one.Age / (float)one.Life, left = Mathf.Min(1f, 2.5f * (1f - part));
                Color color = new Color(one.Color, one.Color.A * left);
                if (one.Words != null)
                    words.Say(_art, one.Words, one.At.X, one.At.Y - 46f * Ease.Out(part), one.Size * Ease.Back(one.Age / 12f), color, 0.5f, true);
                else if (one.Ring)
                {
                    _art.Place(one.At);
                    Color thin = new Color(one.Color, one.Color.A * (1f - part));
                    _on.DrawArc(Vector2.Zero, Mathf.Max(1f, one.Size * Ease.Out(part)), 0f, Mathf.Tau, 48, thin, 1f + 5f * (1f - part), true);
                }
                else if (one.Flies)
                    Dot(one.At.Lerp(one.To, part * part * (3f - 2f * part)) - new Vector2(0f, 60f * part * (1f - part)), one.Size, one.Color);
                else Fading(one);
            }
            _under = false;
            _art.Place(Vector2.Zero);
        }

        private void Fading(One one)
        {
            float left = Mathf.Min(1f, 2.5f * (1f - one.Age / (float)one.Life));
            Dot(one.At, one.Size * left, new Color(one.Color, one.Color.A * left));
        }

        private float Any() { return (float)_chance.NextDouble(); }
    }
}
