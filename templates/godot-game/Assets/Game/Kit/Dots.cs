// What answers at once when something happens: dots that fly, rings, words that rise, an arrow that points, and what the key does now. In the world of Art.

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
        private readonly CanvasItem _its;
        private CanvasItem _on { get { return _its is Stage stage ? stage.To : _its; } }
        private readonly Art _art;
        private int _tick;
        private bool _under, _asked, _stays;
        private Vector2 _tip;
        private string _key, _does = "";
        private float _shown;
        internal float Loud = 1f; // an arrow fades while a great moment is shown

        public Dots(CanvasItem on, Art art) { _its = on; _art = art; }

        /// <summary>Dots in all directions. speed: units in a tick; fall: how they are pulled down (0: not at all).</summary>
        public void Burst(Vector2 at, Color color, int many = 12, float speed = 3.5f, float size = 4f, float fall = 0.09f)
        {
            for (int i = 0; i < many && !Ease.Ago; i++)
                _all.Add(new One { At = at, By = Vector2.FromAngle(Any() * Mathf.Tau) * speed * (0.4f + 0.8f * Any()) - new Vector2(0f, fall * 12f),
                    Life = 24 + (int)(24 * Any()), Size = size * (0.5f + 0.8f * Any()), Fall = fall, Color = color });
        }

        /// <summary>A single one that stays and fades: a trail, dust, a drop. It lies above everything, or where Paint calls Dots.Under().</summary>
        public void Leave(Vector2 at, Color color, float size = 3f, int life = 30, Vector2 by = default, float fall = 0f)
        {
            if (!Ease.Ago) _all.Add(new One { At = at, By = by, Life = life, Size = size, Fall = fall, Color = color, Low = true });
        }

        /// <summary>One that flies from here to there: a coin to its number.</summary>
        public void Fly(Vector2 from, Vector2 to, Color color, float size = 7f, int life = 28)
        {
            if (!Ease.Ago) _all.Add(new One { At = from, To = to, Life = life, Size = size, Color = color, Flies = true });
        }

        /// <summary>A ring that grows to this size and fades.</summary>
        public void Ring(Vector2 at, Color color, float size = 60f, int life = 24)
        {
            if (!Ease.Ago) _all.Add(new One { At = at, Life = life, Size = size, Color = color, Ring = true });
        }

        /// <summary>Words that rise from there and fade: "+2".</summary>
        public void Rise(string words, Vector2 at, Color color, float size = 26f, int life = 60)
        {
            if (!Ease.Ago) _all.Add(new One { At = at, Words = words, Life = life, Size = size, Color = color });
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

        /// <summary>In Paint, as long as it is so: what the key does now, on a small board whose tip points at this place. It comes and goes by itself, is
        /// whole in the picture, and no lamp and no camera changes its size. There is one at a time.</summary>
        public void Key(Vector2 at, string does, string key = "Space")
        {
            (_tip, _does, _key, _asked) = (at, does, key, true);
        }

        /// <summary>In Paint: a ring that fills while the key is held, with the place where it is good to let go. All three of a hundred, as Hold has them.</summary>
        public void Fill(Vector2 at, float full, float best, float wide, Color good, float size = 32f)
        {
            float Turn(float part) { return Mathf.Tau * (Mathf.Clamp(part, 0f, 100f) / 100f - 0.25f); } // it begins at the top
            bool was = _art.Bright, there = Mathf.Abs(full - best) < wide * 0.67f;
            _art.Bright = true;
            _art.Place(at, 0f, Vector2.One * (there ? 1.1f : 1f));
            _on.DrawCircle(Vector2.Zero, size + 9f, new Color(0.05f, 0.1f, 0.2f, 0.55f), true, -1f, true);
            _on.DrawArc(Vector2.Zero, size, 0f, Mathf.Tau, 48, new Color(1f, 1f, 1f, 0.25f), 9f, true);
            _on.DrawArc(Vector2.Zero, size, Turn(best - wide * 0.67f), Turn(best + wide * 0.67f), 24, good, 15f, true);
            _on.DrawArc(Vector2.Zero, size, Turn(0f), Turn(full), 48, Colors.White, 6f, true);
            _on.DrawCircle(Vector2.FromAngle(Turn(full)) * size, 7f, Colors.White, true, -1f, true);
            if (there) _on.DrawCircle(Vector2.Zero, size * 0.42f, good, true, -1f, true); // now
            _art.Bright = was;
            _art.Place(Vector2.Zero);
        }

        public void Clear() { _all.Clear(); _shown = 0f; }

        public void Step()
        {
            _tick++;
            _shown = Mathf.Clamp(_shown + (_stays ? 0.12f : -0.12f), 0f, 1f);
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
            if (_shown > 0f) Hint(words);
            (_stays, _asked) = (_asked, false);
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

        private void Hint(Words words)
        {
            const float Size = 20f, Round = 21f;
            Vector2 tip = words.Screen.Stage.AffineInverse() * (_art.Stage * _tip);
            float cap = Words.Wide(_key, Size) + 22f, wide = cap + Words.Wide(_does, Size) + 30f, up = 5f * Ease.Out(_shown);
            float left = Mathf.Clamp(tip.X - wide * 0.5f, 8f, Stage.W - 8f - wide), top = Mathf.Clamp(tip.Y - 52f - up, 8f, Stage.H - 50f);
            Vector2 aside = words.Aside(-3, new Rect2(left, top, wide, 52f), 2);
            left += aside.X; top += aside.Y;
            float below = tip.Y < top ? -1f : 1f; // it lies below what it is about, and points up
            tip = new Vector2(Mathf.Clamp(tip.X, left + Round, left + wide - Round), below > 0f ? top + 52f : top - 10f);
            Color board = words.Board;
            words.Rounded(new Rect2(left, top, wide, 42f), Round, _shown);
            _on.DrawColoredPolygon(new[] { tip, tip + new Vector2(-8f, -10.5f * below), tip + new Vector2(8f, -10.5f * below) }, new Color(board, board.A * _shown));
            words.Board = words.Ink;
            words.Rounded(new Rect2(left + 7f, top + 7f, cap, 28f), 9f, _shown);
            words.Board = board;
            words.Say(_key, left + 7f + cap * 0.5f, top + 28f, Size, new Color(board, _shown), 0.5f, false);
            words.Say(_does, left + cap + 16f, top + 28f, Size, new Color(words.Ink, _shown), 0f, false);
        }

        private void Fading(One one)
        {
            float left = Mathf.Min(1f, 2.5f * (1f - one.Age / (float)one.Life));
            Dot(one.At, one.Size * left, new Color(one.Color, one.Color.A * left));
        }

        private float Any() { return (float)_chance.NextDouble(); }
    }
}
