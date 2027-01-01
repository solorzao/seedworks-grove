// What the sketch looks like. It only reads the rules (Assets/Sim/Sketch.cs). Write it anew for your game: this one is the example, and shows most of it.
// It stands on Kit/Stage.cs. The head of that file names every helper on one page: read it first. Everything is in units of the picture, 960 x 540.
// The rules know nothing of all this, so what has happened is found by comparing: g.Found > _found. No names in quotes for Godot while the game runs.

using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class SketchView : Stage
    {
        private static readonly float[] Pick = Waves.Chime(784f), Go = Waves.Tone(330f, 520f), Wind = Waves.Rush();
        private static readonly float[] Lose = Waves.Tune(0.2f, 440f, 392f, 330f);
        private static readonly Melody Theme = new Melody(3); // the game's own: another number is another melody
        private static readonly Tune Song = new Tune(Mood.Mysterious, 1, theme: Theme);
        private static readonly Color Gold = new Color("ffd45c");

        private Sketch _game;
        private Vector2 _dot;
        private float _lean, _face = 1f, _keys = 1f;
        private Spring _squash, _pop;
        private int _found;
        private Phase _phase;
        private bool _best; // the round that is over was the best so far

        protected override void Begin()
        {
            Words.Shade = new Color("2a2150"); Words.Board = new Color(0.17f, 0.15f, 0.36f, 0.88f);
            Frame.Wear(new Color("2a2150"), new Color("f4ead6"), Gold); // the pause: its board, its words, what shines
            Sounds.Sing(Song);
        }

        protected override void Live()
        {
            _game = Runner.World.Sim as Sketch;
            if (_game == null) return;
            Sketch g = _game;
            _dot = new Vector2(g.X, g.Y) / Sketch.U;
            Vector2 speed = new Vector2(g.Vx, g.Vy) / 5200f; // about 1 at full speed

            // What has happened since the last tick.
            if (g.Found > _found)
            {
                _squash.Push(0.16f); _pop.Push(0.35f);
                Sounds.Play(Pick, 1f + 0.12f * g.Found);
                Dots.Burst(_dot, Gold, 16); Dots.Ring(_dot, Gold); Dots.Rise("+100", _dot - new Vector2(0f, 34f), Gold);
            }
            if (g.Phase != _phase)
            {
                if (g.Phase == Phase.Playing) { Sounds.Play(Go); _squash.Push(-0.12f); }
                if (g.Phase == Phase.Over)
                {
                    bool had = Best.Score > 0;
                    _best = Best.Take(g.Points) && had; // kept from one day to the next (Best.cs)
                    if (g.Won) Sounds.Moment(Theme); // the melody once, whole and bright
                    else { Sounds.Play(Lose); Shake(7f); }
                }
            }
            _found = g.Found; _phase = g.Phase;

            // What moves by itself.
            _squash.Step(); _pop.Step();
            _lean = Ease.To(_lean, speed.X * 0.22f, 0.15f);
            if (Mathf.Abs(speed.X) > 0.1f) _face = Ease.To(_face, Mathf.Sign(speed.X), 0.25f);
            _keys = Ease.To(_keys, g.Phase == Phase.Waiting ? 1f : 0f, 0.08f);
            if (speed.Length() > 0.3f && Tick % 4 == 0) Dots.Leave(_dot + new Vector2(0f, 14f), new Color(1f, 0.9f, 0.7f, 0.5f), 5f, 26);
            Sounds.Loop(Wind, 0.06f + 0.12f * speed.Length());
        }

        protected override void Paint()
        {
            if (_game == null) return;
            Night(new Color("5a62b8"), 0.45f); // painted as by day, and this makes it dark; a lamp gives its colours back
            Lamp(_dot, 190f, Gold, 0.75f);
            Art.Fill("sky");
            Art.Bright = true; Art.Draw("moon", new Vector2(690f, 330f)); Art.Bright = false; // what shines by itself: the night leaves it as it is
            Rect2 all = Art.Window;
            DrawRect(new Rect2(all.Position.X, 850f, all.Size.X, Mathf.Max(0f, all.End.Y - 850f)), new Color("353f78")); // the ground below, in a high window
            foreach (float side in new[] { -799f, 2719f }) Art.Draw("hills", new Vector2(side, 0f), 0f, new Vector2(-1f, 1f)); // mirrored, in a wide one
            Art.Draw("hills", Vector2.Zero);
            for (int i = 0; i < 26; i++) // fireflies: any place that comes from i is the same in every round
            {
                Vector2 home = new Vector2(Mathf.PosMod(i * 137.5f, 960f), 90f + Mathf.PosMod(i * 83.3f, 420f));
                Vector2 at = home + new Vector2(16f * Mathf.Sin(Time * 0.5f + i), 12f * Mathf.Sin(Time * 0.8f + i * 2f));
                Dots.Dot(at, 1.6f + i % 3 * 0.6f, new Color(1f, 0.95f, 0.75f, 0.35f + 0.3f * Mathf.Sin(Time * 2f + i * 1.7f)));
            }

            int next = -1;
            for (int i = 0; i < Sketch.Things; i++)
            {
                if (_game.Taken[i]) continue;
                if (next < 0) next = i;
                Lamp(Star(i), 70f, Gold, 0.5f);
                Art.Draw("star", Star(i), 0.12f * Mathf.Sin(Time * 1.7f + i), Vector2.One * (1f + 0.06f * Mathf.Sin(Time * 3f + i)));
            }
            if (next >= 0 && _game.Phase == Phase.Waiting) Dots.Arrow(Star(next) - new Vector2(0f, 30f));

            Dots.Under(); // its trail
            float bob = 3f * Mathf.Sin(Time * 4f);
            Dots.Dot(_dot + new Vector2(4f, 9f), 27f, new Color(0.12f, 0.1f, 0.28f, 0.22f)); // its shadow
            Art.Draw("dot", _dot + new Vector2(0f, bob), _lean, _squash.Squash * new Vector2(Mathf.Abs(_face) < 0.2f ? 0.2f : _face, 1f));
        }

        protected override void Write()
        {
            if (_game == null) return;
            Sketch g = _game;
            Words.Number("Stars", g.Found + " / " + Sketch.Things, 34f, 44f, pop: _pop.Value);
            Words.Number("Time", Words.Clock(g.Left), 926f, 44f, 1f, color: g.Left < 180 ? Gold : null);
            Words.Line("Arrow keys: run. Fetch all three stars before the time is up!", show: _keys);
            if (g.Phase == Phase.Over)
                Words.End(g.Won ? "All three stars!" : "The time is up", Ease.Count(g.Points, g.PhaseTicks).ToString(), "points",
                    _best ? "Your best so far!" : "Best " + Best.Score, "Space: once more", g.PhaseTicks);
        }

        private Vector2 Star(int i)
        {
            return new Vector2(_game.ThingX[i], _game.ThingY[i]) / Sketch.U + new Vector2(0f, 5f * Mathf.Sin(Time * 2f + i * 2f));
        }
    }
}
