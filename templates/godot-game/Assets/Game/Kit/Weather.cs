// What is in the air: one line in Paint, mostly the last one. much: 0 to 1 and more, and it may grow slowly; wind: 1 blows to the right, -1 to the left, and may change.
// Each lies in several depths and goes along with the camera rightly. It follows from the ticks alone, and no flake is a thing of its own.

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed class Weather
    {
        private const float Wide = 1040f, High = 640f; // a piece of sky. The same one comes again beside itself, so a wider window sees more flakes
        private const int Snows = 0, Rains = 1, Leafs = 2, Glows = 3, Flies = 4, Mists = 5;

        private struct One { public Vector2 At; public float A, B, Show; public int I; }

        private readonly CanvasItem _its;
        private CanvasItem _on { get { return _its is Stage stage ? stage.To : _its; } }
        private readonly Art _art;
        private readonly List<One> _some = new List<One>();
        private readonly double[] _blown = new double[6], _fallen = new double[6]; // how far, so that another wind never makes them jump
        private readonly float?[] _wind = new float?[6];
        private int _tick;

        public Weather(CanvasItem on, Art art) { _its = on; _art = art; }

        internal void Step()
        {
            _tick++;
            for (int i = 0; i < 6; i++) _blown[i] += _wind[i] ?? 0f;
            _fallen[Snows] += 1.1; _fallen[Rains] += 15.0; _fallen[Leafs] += 1.3; _fallen[Glows] -= 0.9;
        }

        /// <summary>The first time it has blown like this from the beginning, for how soon a game draws is not the same each time.</summary>
        private void Blow(int kind, float wind)
        {
            if (_wind[kind] == null) _blown[kind] = (double)wind * _tick;
            _wind[kind] = wind;
        }

        /// <summary>Flakes, small and many far away, large and soft in front.</summary>
        public void Snow(float much = 1f, float wind = -0.3f, Color? color = null)
        {
            Color white = color ?? new Color(0.96f, 0.98f, 1f);
            Blow(Snows, wind * 2f);
            for (int deep = 0; deep < 4; deep++)
            {
                float far = 0.4f + 0.35f * deep, size = 2.1f + 1.1f * deep + (deep == 3 ? 3f : 0f);
                Spread(Snows, far, much * (80 - 18 * deep), 0.5f + 0.35f * deep, 14f);
                foreach (One one in _some) Soft(one.At, size * (0.75f + 0.5f * one.B), new Color(white, white.A * one.Show * (deep == 3 ? 0.55f : 0.9f)));
            }
            Land();
        }

        /// <summary>Thin lines, as the wind drives them.</summary>
        public void Rain(float much = 1f, float wind = -0.2f, Color? color = null)
        {
            Color pale = color ?? new Color(0.75f, 0.85f, 1f, 0.5f);
            Blow(Rains, wind * 15f);
            for (int deep = 0; deep < 3; deep++)
            {
                float far = 0.5f + 0.4f * deep;
                Spread(Rains, far, much * (90 - 20 * deep), 0.6f + 0.3f * deep, 0f);
                if (_some.Count == 0) continue;
                Vector2[] lines = new Vector2[_some.Count * 2];
                Vector2 way = new Vector2(wind, 1f) * (16f + 12f * deep);
                for (int i = 0; i < _some.Count; i++) { lines[2 * i] = _some[i].At; lines[2 * i + 1] = _some[i].At + way * (0.7f + 0.6f * _some[i].B); }
                _on.DrawMultiline(lines, new Color(pale, pale.A * (0.5f + 0.25f * deep)), 0.8f + 0.45f * deep);
            }
            Land();
        }

        /// <summary>Leaves that tumble, or petals in another colour.</summary>
        public void Leaves(float much = 1f, float wind = -0.6f, Color? color = null)
        {
            Color of = color ?? new Color("d9822b");
            Blow(Leafs, wind * 2.4f);
            for (int deep = 0; deep < 3; deep++)
            {
                float size = 4f + 2.5f * deep;
                Spread(Leafs, 0.6f + 0.4f * deep, much * (18 - 4 * deep), 0.7f + 0.3f * deep, 34f);
                foreach (One one in _some)
                {
                    float turn = one.A * 6f + _tick * (0.02f + 0.03f * one.B), flat = Mathf.Cos(_tick * 0.05f + one.B * 20f);
                    _art.Place(one.At, turn, new Vector2(size, size * (0.25f + 0.45f * Mathf.Abs(flat))));
                    Color its = of.Lerp(one.I % 3 == 0 ? of.Lightened(0.35f) : of.Darkened(0.3f), one.A);
                    _on.DrawColoredPolygon(Leaf, new Color(its, of.A * one.Show));
                }
            }
            Land();
        }
        private static readonly Vector2[] Leaf = { new Vector2(-1.3f, 0f), new Vector2(-0.6f, -0.7f), new Vector2(0.3f, -0.75f), new Vector2(1.3f, 0f), new Vector2(0.3f, 0.75f), new Vector2(-0.6f, 0.7f) };

        /// <summary>Glowing sparks that rise, as over a fire. The night leaves them bright.</summary>
        public void Sparks(float much = 1f, float wind = 0.2f, Color? color = null)
        {
            Color hot = color ?? new Color("ff9a3c");
            Blow(Glows, wind * 2f);
            for (int deep = 0; deep < 3; deep++)
            {
                Spread(Glows, 0.6f + 0.35f * deep, much * (22 - 4 * deep), 0.7f + 0.35f * deep, 22f);
                foreach (One one in _some) Shine(one.At, 1.5f + 0.6f * deep, hot, one.Show * (0.55f + 0.45f * Mathf.Sin(_tick * (0.1f + 0.15f * one.B) + one.A * 40f)));
            }
            Land();
        }

        /// <summary>Small lights that wander about and come and go. The night leaves them bright.</summary>
        public void Fireflies(float much = 1f, Color? color = null)
        {
            Color warm = color ?? new Color("ffe58a");
            for (int deep = 0; deep < 3; deep++)
            {
                Spread(Flies, 0.6f + 0.3f * deep, much * (14 - 3 * deep), 0f, 0f);
                foreach (One one in _some)
                {
                    Vector2 about = new Vector2(Mathf.Sin(_tick * 0.011f + one.A * 30f) * 46f, Mathf.Sin(_tick * 0.017f + one.B * 30f) * 26f);
                    Shine(one.At + about, 1.6f + 0.5f * deep, warm, one.Show * Mathf.Max(0f, 0.35f + 0.65f * Mathf.Sin(_tick * 0.03f + one.A * 50f)));
                }
            }
            Land();
        }

        /// <summary>Mist that drifts around this height of the world.</summary>
        public void Mist(float y, float much = 1f, float wind = 0.15f, Color? color = null)
        {
            Color pale = color ?? new Color(0.85f, 0.9f, 1f);
            Blow(Mists, wind * 2f);
            for (int deep = 0; deep < 3; deep++)
            {
                Spread(Mists, 0.5f + 0.35f * deep, 5f, 0.6f + 0.4f * deep, 0f, 420f);
                foreach (One one in _some)
                {
                    Vector2 half = new Vector2(260f + 160f * one.A, 34f + 30f * one.B);
                    Vector2 at = new Vector2(one.At.X, y + (one.B - 0.5f) * 70f + 6f * Mathf.Sin(_tick * 0.008f + one.A * 9f));
                    _on.DrawTextureRect(_art.Round, new Rect2(at - half, half * 2f), false, new Color(pale, pale.A * 0.3f * Mathf.Min(1.5f, much)));
                }
            }
            Land();
        }

        private void Land() { _art.Floats = false; _art.Far(1f); }

        private void Shine(Vector2 at, float size, Color color, float show)
        {
            if (show <= 0f) return;
            _art.Glow(at, size * 6f, new Color(color, color.A * 0.3f * show));
            _art.Glow(at, size * 1.6f, new Color(color.Lightened(0.4f), color.A * show));
        }

        private void Soft(Vector2 at, float size, Color color)
        {
            _on.DrawTextureRect(_art.Round, new Rect2(at.X - size, at.Y - size, size * 2f, size * 2f), false, color);
        }

        /// <summary>Goes to this depth, and finds the places of so many in each piece of sky that the window shows there.</summary>
        private void Spread(int kind, float far, float many, float speed, float sway, float edge = 40f)
        {
            _some.Clear();
            _art.Floats = kind != Leafs;
            _art.Far(far);
            Rect2 seen = _art.Window.Grow(edge);
            int number = kind * 64 + (int)(far * 20f);
            for (int i = 0; i < many; i++)
            {
                float a = Art.Any(number, i, 1), b = Art.Any(number, i, 2), quick = speed * (0.8f + 0.4f * a);
                double x = Art.Any(number, i, 3) * Wide + _blown[kind] * quick + sway * Mathf.Sin(_tick * 0.012f * (0.7f + b) + a * 40f);
                double y = Art.Any(number, i, 4) * High + _fallen[kind] * quick;
                float left = (float)(seen.Position.X + Mathf.PosMod(x - seen.Position.X, Wide)), top = (float)(seen.Position.Y + Mathf.PosMod(y - seen.Position.Y, High));
                for (float across = left; across < seen.End.X; across += Wide)
                    for (float down = top; down < (kind == Mists ? top + 1f : seen.End.Y); down += High)
                        _some.Add(new One { At = new Vector2(across, down), A = a, B = b, I = i, Show = Mathf.Min(1f, many - i) });
            }
        }
    }
}
