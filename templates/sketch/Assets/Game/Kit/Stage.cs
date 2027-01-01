// What SketchView stands on: a picture of 960 x 540 in the middle of any window, a camera, and what lives between two ticks.
// All that moves goes by the ticks of the rules and never by the clock, so a recorded game looks the same each time.

using Godot;

namespace Game.Runtime
{
    public abstract partial class Stage : Node2D
    {
        public const float W = 960f, H = 540f;

        public SimRunner Runner;

        /// <summary>Draws the pictures of Assets/Art (see Art.cs) in the world: they go along with the camera.</summary>
        protected Art Art;
        /// <summary>Words, numbers and the panel at the end, on the screen: no camera moves them.</summary>
        protected Words Words;
        /// <summary>What flies, spreads and points, in the world.</summary>
        protected Dots Dots;
        protected readonly Sounds Sounds = new Sounds();

        /// <summary>The place that the camera looks at, and how near: 1 shows 960 x 540.</summary>
        protected Vector2 Look = new Vector2(W, H) * 0.5f;
        protected float Zoom = 1f;

        /// <summary>Ticks and seconds since the game was opened, also between two rounds.</summary>
        protected int Tick;
        protected float Time { get { return Tick / 60f; } }

        private int _seen;
        private float _shake;

        /// <summary>Once, when all of the above is there.</summary>
        protected virtual void Begin() { }
        /// <summary>After each tick of the rules: what has happened, sounds, dots, springs, the camera.</summary>
        protected abstract void Live();
        /// <summary>In each frame: the world, from the back to the front. The dots come over it.</summary>
        protected abstract void Paint();
        /// <summary>In each frame, above all that: the words.</summary>
        protected abstract void Write();

        /// <summary>The camera glides towards this place; by: how much of the way in one tick.</summary>
        protected void Glide(Vector2 to, float by = 0.06f) { Look = Look.Lerp(to, by); }

        /// <summary>The picture shakes, by so many units at first.</summary>
        protected void Shake(float units) { _shake = Mathf.Max(_shake, units); }

        /// <summary>The whole window in one colour, or from one above to another below: first in Paint.</summary>
        protected void Fill(Color above, Color? below = null)
        {
            Rect2 all = Art.Window;
            Color end = below ?? above;
            Art.Place(Vector2.Zero);
            DrawPolygon(new[] { all.Position, new Vector2(all.End.X, all.Position.Y), all.End, new Vector2(all.Position.X, all.End.Y) },
                new[] { above, above, end, end });
        }

        /// <summary>First in Write, for a picture that ends at its edges: what a window of another shape shows beside it gets this colour.</summary>
        protected void Edges(Color color)
        {
            Rect2 all = Words.Screen.Window;
            Words.Screen.Place(Vector2.Zero);
            DrawRect(new Rect2(all.Position, all.Size.X, -all.Position.Y), color);
            DrawRect(new Rect2(all.Position.X, H, all.Size.X, all.End.Y - H), color);
            DrawRect(new Rect2(all.Position, -all.Position.X, all.Size.Y), color);
            DrawRect(new Rect2(W, all.Position.Y, all.End.X - W, all.Size.Y), color);
        }

        public override void _Ready()
        {
            Art = new Art(this);
            Words = new Words(this);
            Dots = new Dots(this, Art);
            AddChild(Sounds);
            Begin();
        }

        public override void _Input(InputEvent what) { InputSource.Hear(what); }

        public override void _Process(double delta)
        {
            if (Runner == null || Runner.World == null) return;
            Sounds.Still(Runner.Paused);
            if (Runner.World.Tick < _seen) _seen = 0; // it was started anew
            for (; _seen < Runner.World.Tick; _seen++)
            {
                Tick++;
                _shake *= 0.88f;
                Dots.Step();
                Live();
                Sounds.Step();
            }
            QueueRedraw();
        }

        public override void _Draw()
        {
            if (Runner == null || Runner.World == null) return;
            Vector2 window = GetViewportRect().Size;
            float scale = Mathf.Max(0.001f, Mathf.Min(window.X / W, window.Y / H));
            Vector2 shaken = new Vector2(Mathf.Sin(Tick * 2.1f), Mathf.Cos(Tick * 2.9f)) * _shake;
            Art.Begin(window * 0.5f - (Look + shaken) * scale * Zoom, scale * Zoom);
            Words.Screen.Begin(new Vector2(W, H));
            Words.Tick = Tick;
            Paint();
            Dots.Draw(Words);
            Write();
        }
    }
}
