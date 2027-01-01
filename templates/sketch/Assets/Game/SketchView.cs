// What the sketch looks like. It only reads the rules (Assets/Sim/Sketch.cs). Write it anew for your game: this one is the example, and shows most of it.
// Everything is in units of the picture, 960 x 540, with 0,0 at its top left. In Kit/ are the helpers, each a small file with a line about every method:
//
// Stage (what this class stands on)
//   Begin, Live, Paint, Write  once; after each tick of the rules; the world in each frame; the words above it. Tick and Time count on for ever
//   Glide(place) Look Zoom     the camera, only if the world is larger than the picture          Shake(8f)   the picture shakes
//   Fill(above, below)         the whole window in a colour; Art.Fill("sky") does it with a picture     Edges(color)   beside a picture that ends at 960 x 540
// Art (the pictures of Assets/Art/*.svg, cut out of the chosen draft; their 0,0 is where they are put and turned; more at the head of Art.cs)
//   Art.Draw("bee", at, turn, stretch, tint)   Art.DrawLong(...)       Art.Place(at); then Godot's own DrawLine, DrawPolyline ... around that place
//   Art.Place(at, 0f, new Vector2(1f, 0.3f)); DrawCircle(Vector2.Zero, 30f, color); Art.Place(Vector2.Zero);   a flat shadow: Place stretches, too
// Words (Words.Open, Shade, Board, Ink, Gold are its colours: take them from the draft)
//   Words.Say("Hello", 480, 90, 30, lies: 0.5f)   lies: 0 begins there, 0.5 has its middle there, 1 ends there          Words.Clock(ticks) gives 1:05
//   Words.Number("Stars", "2 / 3", 34, 44)        a small label with the number large below it; pop: a Spring's Value makes it jump;
//                                                 Words.Boards = true puts a board under each: over a bright or restless picture
//   Every language, but no emoji: these lie over each other or are missing. Draw an SVG
//   Words.Line("Arrow keys: run")                 one line on a rounded board: the keys, a hint
//   Words.End(title, number, under, best, "Space: once more", ticks)   the panel at the end
// Dots (in the world; from Live, but Dot, Arrow and Under from Paint)
//   Dots.Burst(at, color)  Dots.Ring(at, color)  Dots.Rise("+2", at, color)  Dots.Fly(from, to, color)  Dots.Leave(at, color)  Dots.Dot(at, 4, color)  Dots.Arrow(at)
//   Dots.Under() in Paint: what Leave has left lies behind all that is drawn after it
// Sounds (Waves makes them of a formula, quiet, once and for all: private static readonly float[] Pick = Waves.Chime(880f);)
//   Sounds.Play(Pick, pitch, loud)   Waves.Chime(hz)  Tone(hz, to)  Knock(hz)  Noise(seconds, low)  Tune(each, hz, hz, ...)
//   Sounds.Loop(Wind, loud)          in each tick; left out it goes silent.   Waves.Rush(120, 700) wind, water, rain, rolling   Hum(hz, beat) wings, a motor
// Ease   Ease.To(from, to, 0.1f) once in each tick   Ease.Out(0 to 1)   Ease.Back(0 to 1)   Ease.Count(number, ticks)   Spring: Push(0.2f), Step(), Value, Squash
// Space (three dimensions, behind all of that)
//   in Begin: _space = new Space(); AddChild(_space); _space.Sky("sky", "clouds"), each with viewBox="0 0 960 540"
//   then _space.Ball(0.5f, color, at)  Box(size, ...)  Drum(top, bottom, high, ...)
//   Group(at): things that move together   Card("tree", wide, at): a picture in the scene   Put(mesh, _space.Soft(color), at): any other shape
//   _space.Air.FogLightColor, _space.Sun.LightColor ...: the light and the mist, from the draft   Space.Roll(ball, moved, radius)   Space.Picture(name, 512): a texture
//   in Live: _space.Glide(look, from), _space.Fov for how much it sees; set the Position of what moves.   in Write: _space.On(place) says where on the picture that is
//
// The rules know nothing of all this, so what has happened is found by comparing: g.Found > _found. No names in quotes for Godot while the game runs.

using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class SketchView : Stage
    {
        private static readonly float[] Pick = Waves.Chime(784f), Go = Waves.Tone(330f, 520f), Wind = Waves.Rush();
        private static readonly float[] Win = Waves.Tune(0.13f, 523f, 659f, 784f, 1047f), Lose = Waves.Tune(0.2f, 440f, 392f, 330f);
        private static readonly Color Gold = new Color("ffd45c");

        private Sketch _game;
        private Vector2 _dot;
        private float _lean, _face = 1f, _keys = 1f;
        private Spring _squash, _pop;
        private int _found;
        private Phase _phase;

        protected override void Begin() { Words.Shade = new Color("2a2150"); Words.Board = new Color(0.17f, 0.15f, 0.36f, 0.88f); }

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
                if (g.Phase == Phase.Over) { Sounds.Play(g.Won ? Win : Lose); if (!g.Won) Shake(7f); }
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
            Art.Fill("sky");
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
                    g.Points == g.Best && g.Rounds > 1 ? "Your best so far!" : "Best " + g.Best, "Space: once more", g.PhaseTicks);
        }

        private Vector2 Star(int i)
        {
            return new Vector2(_game.ThingX[i], _game.ThingY[i]) / Sketch.U + new Vector2(0f, 5f * Mathf.Sin(Time * 2f + i * 2f));
        }
    }
}
