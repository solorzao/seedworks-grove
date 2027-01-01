// What the view of a game stands on: a picture of 960 x 540 in the middle of any window, a camera, and what lives between two ticks.
// Everything is in units of that picture, with 0,0 at its top left. All that moves goes by the ticks of the rules and never by the clock, so a
// recorded game looks the same each time. PongView.cs is a small view on it. In this folder are the helpers, each a small file with a line about
// every method, and this page names them all:
// Stage (what the view is: public sealed partial class OwlView : Stage)
//   Begin, Live, Paint, Write  once; after each tick of the rules; the world in each frame; the words above it. Tick and Time count on for ever
//   Glide(place) Look Zoom     the camera, only if the world is larger than the picture (Wide = 3000f in Begin: how wide)      Shake(8f)   the picture shakes
//   Show(place, 2400f)         the great moment: the camera goes there and sees so much, and numbers and hints fade. Between(a, b) near while two talk (their faces).
//                              Open(tower, 1400f, g.Walked > 0) the first seconds. Each in Live in place of Glide, as long as it lasts: Kit/Scene.cs
//   Way(g.Places)              only in a game with several places, a file for each: Kit/PlaceView.cs, and Assets/Sim/Places.cs for the rules
//   Fill(above, below)         the whole window in a colour; Art.Fill("sky") does it with a picture     Edges(color)   beside a picture that ends at 960 x 540
//   Kept.On();                 in Begin, in a game that takes longer than a few minutes: who closes it goes on there the next time (Kept.cs)
// Art (the pictures of Assets/Art/*.svg, cut out of the chosen draft; their 0,0 is where they are put and turned; more at the head of Art.cs)
//   Art.Draw("bee", at, turn, stretch, tint)   Art.DrawLong(...)       Art.Place(at); then Godot's own DrawLine, DrawPolyline ... around that place
//   Art.Far(0.3f)   what follows goes along with the camera by only 0.3: hills far away. 1 is the world again, 1.3 leaves in front, 0 the moon
//   Art.Row("hills", y)   beside itself over the whole window      Art.Strew(Trees, 7, 90f, path)   pictures strewn about 90 apart along a path, by the number 7
//   Ground(path, above, below, rim)   the ground below a line, as wide as the window: private static float Hill(float x) => 400f + 20f * Mathf.Sin(x * 0.01f);
// Night, lamps, weather (in Paint. Paint the world as by day, and the night makes it dark)
//   Night(color, 0.8f) first, then Lamp(at, far, color, strong: 0 to 1): warm around it, as many as you like. Words and flying Dots stay bright. What glows by itself: Art.Bright = true; draw it; Art.Bright = false;
//   Art.Glow(at, far, color)   a soft shine in the air      Weather.Snow(1f, wind: -0.3f)  Rain(1f)  Leaves(1f)  Sparks(1f)  Fireflies(1f)  Mist(y, 1f)   after the world
//   Art.Place(at, 0f, new Vector2(1f, 0.3f)); DrawCircle(Vector2.Zero, 30f, color); Art.Place(Vector2.Zero);   a flat shadow: Place stretches, too
// Words (Words.Open, Shade, Board, Ink, Gold are its colours, set in Begin: take them from the draft. The pause wears Board, Ink and Gold)
//   Words.Title(g.Phase != Phase.Waiting, "a line")   first in Write, in a story: the name of the game over its first seconds, until that is true. What you write with Say then: while Words.Named > 0
//   Words.Say("Hello", 480, 90, 30, lies: 0.5f)   lies: 0 begins there, 0.5 has its middle there, 1 ends there. No emoji: draw an SVG.   Words.Clock(ticks): 1:05
//   Words.Number("Stars", "2 / 3", 34, 44)        label and number; pop: a Spring's Value makes it jump; Words.Boards = true: on boards, over a restless picture
//   Words.Bar("Fire", 0.7f, 34, 124, from: 0.4f)  how full: good from there on, else red.   Strip(way, Stops) where one is on a way   Dial("Steam", 0.5f, 880, 460)   Name("Lise", OnPicture(head), near) over a head   Face(box): Marks.cs
//   Words.Line("Arrow keys: run")                 one line on a rounded board: the keys, a hint
//   Words.Clear(OnPicture(star), 60f)             in Live or Paint, as long as it counts: boards, lines and the bubble of a key glide out of its way
//   Words.Talk(g.Talk)                            somebody speaks, on a board at the top (y: 380 puts it below; numbers there only while !g.Talk.On), and what one can answer. All that is said stands in
//                                                 Assets/Talk.txt: Assets/Sim/Talk.cs. Art/talk-badger.svg is the face beside what "Badger" says, talk-badger-sad.svg when it is "Badger (sad): "
//   Words.End(title, number, under, best, "Space: once more", ticks)   the panel at the end. A story has no number there (""): a quiet card at the top, and the picture is seen
// Book.Show(g.Journal)   last in Write: a journal that J opens (Assets/Sim/Journal.cs), and its map: in Begin Book.Land(Isle.Island, Isle.Wood, Isle.Village)   Book.Name("Seal Bay", -60, 140)
// Dots (in the world; from Live, but Dot, Arrow, Fill, Key and Under from Paint)
//   Dots.Burst(at, color)  Dots.Ring(at, color)  Dots.Rise("+2", at, color)  Dots.Fly(from, to, color)  Dots.Leave(at, color)  Dots.Dot(at, 4, color)  Dots.Arrow(at)  Dots.Fill(at, ...) fills while one holds the key (Sim/Doings.cs)
//   Dots.Under() in Paint: what Leave has left lies behind all that is drawn after it      Dots.Key(at, "sit down") in Paint: what the key does there now (Sim/Touch.cs)
// Sounds (Waves makes them of a formula, quiet, once and for all: private static readonly float[] Pick = Waves.Chime(880f);)
//   Sounds.Play(Pick, pitch, loud)   Waves.Chime(hz)  Tone(hz, to)  Knock(hz)  Noise(seconds, low)  Tune(each, hz, hz, ...)  Step(hz)  Whoosh()  Splash()  Sparkle()  Clack()  Whistle()
//   Sounds.Loop(Wind, loud)          in each tick; left out it goes silent.   Waves.Rush(120, 700) wind, water, rain, rolling   Hum(hz, beat) wings, a motor
//   and                              Waves.Heart(beats)  Crickets()  Birds()  Squeal()   Loop(seconds, formula): one of your own
//   Sounds.Sing(Song, loud, lively)  a tune under it all, once in Begin or in every tick.   static readonly Tune Song = new Tune(Mood.Calm, 7): Merry, Mysterious, Tense, Sad
//   Sounds.Moment(Fox)               something great: the game's own melody once, whole and bright.   static readonly Melody Fox = new Melody(4), above the tunes, and in each
//                                    place the same melody in another mood: new Tune(Mood.Sad, 2, theme: Fox). The next tune is sung by one line, too: Sing lets the last one go
//   new Band(Mood.Merry, 7, Fox, Plays.Tuba, Plays.Fiddle)   in place of a Tune: single instruments. In Live: Song.Now(Plays.Fiddle, g.Friends > 2) comes in or goes; Wrong(who, 1f); Follows(beats); Hear(who): Band.cs
// Ease   Ease.To(from, to, 0.1f) once in each tick   Ease.Out(0 to 1)   Ease.Back(0 to 1)   Ease.Count(number, ticks)   Spring: Push(0.2f), Step(), Value, Squash
// Space (three dimensions, behind all of that: a scene, or a whole island to walk on, with its sea, its sky, its hour, people, houses)
//   in Begin: _space = new Space(); AddChild(_space);   All its helpers stand on a page of their own, at the head of Space.cs: for a game in three dimensions
//
// The rules know nothing of all this, so what has happened is found by comparing: g.Found > _found. No names in quotes for Godot while the game runs.

using Godot;

namespace Game.Runtime
{
    public abstract partial class Stage : Node2D
    {
        public const float W = 960f, H = 540f;

        public SimRunner Runner;

        /// <summary>Draws the pictures of Assets/Art (see Art.cs) in the world: they go along with the camera.</summary>
        protected internal Art Art;
        /// <summary>Words, numbers and the panel at the end, on the screen: no camera moves them.</summary>
        protected internal Words Words;
        /// <summary>What flies, spreads and points, in the world.</summary>
        protected internal Dots Dots;
        /// <summary>What is in the air: snow, rain, leaves, mist.</summary>
        protected internal Weather Weather;
        /// <summary>The journal of a game that has one (Assets/Sim/Journal.cs). Any other game has nothing of it.</summary>
        protected Book Book { get { return _book ??= new Book(this); } }
        private Book _book;
        protected internal readonly Sounds Sounds = new Sounds();

        /// <summary>The place that the camera looks at, and how near: 1 shows 960 x 540.</summary>
        protected internal Vector2 Look = new Vector2(W, H) * 0.5f;
        protected float Zoom = 1f;
        /// <summary>How wide the world is, in Begin, when it is wider than the picture: `picture --along` goes from its left end to its right one. Way says it for each place.</summary>
        public float Wide = W;
        /// <summary>Where the camera of `picture --along` stands: then no words lie over the world. Else it is no number.</summary>
        public float Along = float.NaN;

        /// <summary>Ticks and seconds since the game was opened, also between two rounds.</summary>
        protected internal int Tick;
        protected internal float Time { get { return Tick / 60f; } }

        /// <summary>After each Live: for what goes on by itself, as the figures of Space do.</summary>
        internal event System.Action<int> Ticked;
        /// <summary>In each frame, before Paint: who stands in the scene says where faces and names are.</summary>
        internal event System.Action Drawing;

        private int _seen;
        private float _shake;
        private Light _light;
        private bool _dark, _lit;
        private Material _day; // what the view may have set for itself
        private Color _night;
        private int _lamps;

        /// <summary>Once, when all of the above is there.</summary>
        protected virtual void Begin() { }
        /// <summary>After each tick of the rules: what has happened, sounds, dots, springs, the camera.</summary>
        protected abstract void Live();
        /// <summary>In each frame: the world, from the back to the front. The dots come over it.</summary>
        protected abstract void Paint();
        /// <summary>In each frame, above all that: the words.</summary>
        protected abstract void Write();

        /// <summary>The camera glides towards this place; by: how much of the way in one tick.</summary>
        protected void Glide(Vector2 to, float by = 0.06f) { Look = Ease.Now ? to : Look.Lerp(to, by); }

        /// <summary>Where on the picture (960 x 540) a place of the world is seen: for Words.Clear. In Paint it knows where the camera of a great moment is, too.</summary>
        protected internal Vector2 OnPicture(Vector2 place) { return (place - Look) * Zoom + new Vector2(W, H) * 0.5f; }

        /// <summary>The picture shakes, by so many units at first.</summary>
        protected internal void Shake(float units) { _shake = Mathf.Max(_shake, units); }

        /// <summary>The whole window in one colour, or from one above to another below: first in Paint.</summary>
        protected internal void Fill(Color above, Color? below = null)
        {
            Rect2 all = Art.Window;
            Color end = below ?? above;
            Art.Place(Vector2.Zero);
            DrawPolygon(new[] { all.Position, new Vector2(all.End.X, all.Position.Y), all.End, new Vector2(all.Position.X, all.End.Y) },
                new[] { above, above, end, end });
        }

        /// <summary>In Paint, before anything that is Far or Bright: what is white becomes this colour where no lamp is. dark: 0 is day, 1 the colour itself.</summary>
        protected internal void Night(Color color, float dark = 0.8f)
        {
            _light ??= new Light();
            _night = Colors.White.Lerp(color, Mathf.Clamp(dark, 0f, 1f));
            _dark = Art.Marked = Words.Screen.Marked = true;
            Art.Place(Vector2.Zero);
        }

        /// <summary>In Paint: a lamp at this place, that shines so far. strong (0 to 1) lights it slowly; flicker: how much it does so by itself. What is drawn
        /// after it lies in front of its shine, and is lit all the same.</summary>
        protected internal void Lamp(Vector2 at, float far, Color color, float strong = 1f, float flicker = 0.05f)
        {
            float i = ++_lamps * 2.4f;
            strong = Mathf.Min(1f, strong); // more than all of the dark cannot be taken away
            strong *= 1f - flicker * (1f + Mathf.Sin(Tick * 0.13f + i) * Mathf.Sin(Tick * 0.31f + i * 2f));
            if (strong <= 0f) return;
            Transform2D stage = Art.Stage;
            if (_dark) _light.Add(stage * at, far * stage.Scale.X, color * strong);
            Art.Glow(at, far * 0.55f, new Color(color, (_dark ? 0.22f : 0.08f) * strong)); // by day hardly anything of it is seen
        }

        /// <summary>In Paint: the ground below a line, as wide as the window and down to its foot. above: its colour at the line, below: 160 units further
        /// down; rim: a soft line along it, such as snow that lies there.</summary>
        protected internal void Ground(System.Func<float, float> path, Color above, Color below, Color? rim = null, float thick = 5f)
        {
            const float Step = 12f;
            Rect2 all = Art.Window;
            int first = Mathf.FloorToInt(all.Position.X / Step), many = Mathf.CeilToInt(all.End.X / Step) - first + 1;
            Vector2[] line = new Vector2[many], points = new Vector2[many * 3];
            Color[] colors = new Color[many * 3];
            int[] corners = new int[(many - 1) * 12];
            for (int i = 0; i < many; i++)
            {
                float x = (first + i) * Step, y = path(x);
                line[i] = new Vector2(x, y);
                points[3 * i] = line[i]; points[3 * i + 1] = new Vector2(x, y + 160f); points[3 * i + 2] = new Vector2(x, Mathf.Max(y + 160f, all.End.Y));
                colors[3 * i] = above; colors[3 * i + 1] = colors[3 * i + 2] = below;
                for (int k = 0; i > 0 && k < 2; k++)
                {
                    int at = (i - 1) * 12 + k * 6, a = 3 * (i - 1) + k, b = 3 * i + k;
                    corners[at] = a; corners[at + 1] = corners[at + 3] = b; corners[at + 2] = corners[at + 5] = a + 1; corners[at + 4] = b + 1;
                }
            }
            Art.Throws(line);
            Art.Place(Vector2.Zero);
            RenderingServer.CanvasItemAddTriangleArray(To.GetCanvasItem(), corners, points, colors);
            DrawPolyline(line, rim ?? above, thick, true);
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
            Weather = new Weather(this, Art);
            AddChild(Sounds);
            Begin();
            Wear();
            Frame.Wear(Words.Board, Words.Ink, Words.Gold); // the pause is a board of this game, too
            Runner.Seen = See;
        }

        public override void _Process(double delta)
        {
            if (Runner == null || Runner.World == null || Runner.Coming) return;
            Sounds.Held = Runner.Paused || Runner.Waits;
            See();
            QueueRedraw();
            _front?.QueueRedraw(); // after the stage: it takes over where the camera was
        }

        private void See()
        {
            if (Runner.World.Tick < _seen) _seen = 0; // it was started anew
            for (; _seen < Runner.World.Tick; _seen++)
            {
                Words.Tick = ++Tick;
                Ease.Now = false;
                _shake *= 0.88f;
                Dots.Step();
                Weather.Step();
                Live();
                Staged.Step();
                Ticked?.Invoke(Tick);
                Sounds.Step();
            }
        }

        public override void _Draw()
        {
            if (Runner == null || Runner.World == null || Runner.Coming) return;
            Vector2 window = GetViewportRect().Size;
            float scale = Mathf.Max(0.001f, Mathf.Min(window.X / W, window.Y / H));
            Vector2 shaken = new Vector2(Mathf.Sin(Tick * 2.1f), Mathf.Cos(Tick * 2.9f)) * _shake;
            _dark = Art.Marked = Words.Screen.Marked = false;
            _lamps = 0;
            _light?.Clear();
            Vector2 look = Look;
            float zoom = Zoom;
            bool along = !float.IsNaN(Along);
            Stages(along ? 0f : Staged.Part);
            if (along) Look.X = Along;
            Art.Begin(window * 0.5f - (Look + shaken) * scale * Zoom, scale * Zoom, Zoom);
            Words.Screen.Begin(new Vector2(W, H));
            Words.Screen.Bright = true;
            Words.Tick = Tick;
            Words.Begin();
            if (!along) Drawing?.Invoke();
            Paint();
            Art.Far(1f);
            Art.Bright = true;
            Dots.Draw(Words);
            (_sawAt, _sawBy) = (Look, Zoom);
            if (_front == null) Says();
            (Look, Zoom) = (look, zoom);
            if (_dark) _light.Reckon(_night, window);
            if (_dark && !_lit) _day = Material;
            if (_dark != _lit) Material = _dark ? _light.Material : _day;
            // What is marked lies far outside for Godot, until the shader has moved it back: so it is always drawn
            if (_dark || _lit) RenderingServer.CanvasItemSetCustomRect(GetCanvasItem(), _dark, new Rect2(Vector2.Zero, window));
            _lit = _dark;
        }
    }
}
