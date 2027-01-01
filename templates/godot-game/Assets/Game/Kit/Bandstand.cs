// A figure that plays an instrument of a band (Band.cs), in three dimensions. Once in Begin:
//   _otto = _space.Figure(Build.Stout, 4);  _otto.Plays(Song, Plays.Tuba);      it holds it, and while its part is heard it plays: breath, bow, bellows and beats are those of its notes
// While it does not take part the instrument is lowered, and it looks on. It goes, looks and feels as before, only its hands are not free: for Take() and Gives() it puts the instrument
// away first: _otto.Plays(null). Who plays the piano sits at it, and stays there.
//   _space.Put(Model.Instrument(Plays.Fiddle), at)      the instrument alone, such as one that hangs on a wall

using Godot;

namespace Game.Runtime
{
    public sealed partial class Model
    {
        private static readonly Color Gold = new Color("e8b445"), Silver = new Color("cfd8e0"), Black = new Color("2e2a33"), Wood = new Color("b5652f"), Pale = new Color("e6b877"), Ivory = new Color("f6efdf"), Red = new Color("b8392f");

        /// <summary>An instrument as a figure of one metre and a half holds it; its front looks to +z.</summary>
        public static Model Instrument(Plays what)
        {
            Model m = new Model();
            Vector3 V(float x, float y, float z) { return new Vector3(x, y, z); }
            Vector2 P(float x, float y) { return new Vector2(x, y); }
            switch (what)
            {
                case Runtime.Plays.Accordion: // three parts beside each other: here they are closed
                    m.AccordionHalf(1f, 0.05f); m.AccordionHalf(-1f, 0.05f); m.Bellows(0.1f); break;
                case Runtime.Plays.Clarinet: // from the mouth down
                    m.Turned(Black, V(0f, -0.62f, 0f), 0.02f, P(0.05f, 0f), P(0.028f, 0.07f), P(0.018f, 0.14f), P(0.016f, 0.56f), P(0.008f, 0.62f));
                    foreach (float y in new[] { -0.47f, -0.3f, -0.12f }) m.Turned(Silver, V(0f, y, 0f), 0.003f, P(0.021f, 0f), P(0.021f, 0.018f));
                    for (int i = 0; i < 6; i++) m.Pebble(Silver, V(0f, -0.17f - 0.045f * i, 0.019f), V(0.011f, 0.011f, 0.006f), 0f, 0, 1);
                    break;
                case Runtime.Plays.Flute: // to its right side
                    m.Tube(Silver, 0.013f, 0.013f, V(0.07f, 0f, 0f), V(-0.5f, 0f, 0f));
                    m.Tube(Silver.Lightened(0.3f), 0.017f, 0.017f, V(0.03f, 0f, 0f), V(-0.03f, 0f, 0f));
                    for (int i = 0; i < 7; i++) m.Pebble(Silver.Darkened(0.2f), V(-0.16f - 0.045f * i, 0.013f, 0f), V(0.013f, 0.006f, 0.011f), 0f, 0, 1);
                    break;
                case Runtime.Plays.Trumpet: // forward from the mouth
                    m.Tube(Gold, 0.011f, 0.011f, V(0f, 0f, 0.03f), V(0f, 0f, 0.4f));
                    m.Place = new Transform3D(new Basis(Vector3.Right, Mathf.Pi / 2f), V(0f, 0f, 0.34f));
                    m.Turned(Gold, Vector3.Zero, 0.02f, P(0.011f, 0f), P(0.018f, 0.09f), P(0.04f, 0.15f), P(0.075f, 0.18f), P(0.07f, 0.182f), P(0.02f, 0.13f));
                    m.Place = new Transform3D(new Basis(Vector3.Right, Mathf.Pi / 2f), Vector3.Zero);
                    m.Turned(Gold.Lightened(0.2f), Vector3.Zero, 0.005f, P(0.018f, 0f), P(0.009f, 0.04f));
                    m.Place = Transform3D.Identity;
                    m.Tube(Gold, 0.01f, 0.01f, V(0f, 0f, 0.32f), V(0f, -0.03f, 0.37f), V(0f, -0.085f, 0.34f), V(0f, -0.09f, 0.16f), V(0f, -0.05f, 0.12f), V(0f, -0.01f, 0.16f));
                    for (int i = 0; i < 3; i++) { m.Turned(Gold.Darkened(0.08f), V(0f, -0.1f, 0.2f + 0.04f * i), 0.004f, P(0.017f, 0f), P(0.017f, 0.13f)); m.Turned(Ivory, V(0f, 0.03f, 0.2f + 0.04f * i), 0.003f, P(0.006f, 0f), P(0.006f, 0.02f), P(0.013f, 0.025f), P(0.013f, 0.03f)); }
                    break;
                case Runtime.Plays.Tuba: // on its belly, the bell up beside its head
                    m.Turned(Gold, V(0.13f, 0.06f, 0f), 0.05f, P(0.05f, -0.1f), P(0.062f, 0.05f), P(0.075f, 0.25f), P(0.12f, 0.42f), P(0.215f, 0.53f), P(0.222f, 0.545f), P(0.2f, 0.54f), P(0.08f, 0.38f), P(0.01f, 0.25f));
                    m.Tube(Gold, 0.06f, 0.05f, V(0.13f, 0f, 0f), V(0.1f, -0.12f, 0f), V(0f, -0.17f, 0f), V(-0.1f, -0.1f, 0f), V(-0.12f, 0.06f, 0f));
                    m.Tube(Gold.Darkened(0.06f), 0.05f, 0.032f, V(-0.12f, 0.06f, 0f), V(-0.1f, 0.25f, 0f), V(-0.02f, 0.3f, 0.01f), V(0.05f, 0.2f, 0.03f), V(0.05f, 0.02f, 0.05f), V(-0.01f, -0.05f, 0.06f));
                    m.Tube(Gold.Lightened(0.1f), 0.016f, 0.012f, V(-0.11f, 0.24f, 0f), V(-0.13f, 0.34f, -0.05f), V(-0.136f, 0.38f, -0.15f)); m.Pebble(Silver, V(-0.136f, 0.384f, -0.17f), V(0.024f, 0.024f, 0.024f), 0f, 0, 1);
                    for (int i = 0; i < 3; i++) { m.Turned(Silver, V(-0.05f + 0.045f * i, -0.06f, 0.075f), 0.004f, P(0.019f, 0f), P(0.019f, 0.17f)); m.Turned(Ivory, V(-0.05f + 0.045f * i, 0.11f, 0.075f), 0.003f, P(0.007f, 0f), P(0.007f, 0.025f), P(0.015f, 0.03f), P(0.015f, 0.036f)); }
                    break;
                case Runtime.Plays.Fiddle: // its neck goes to +x, its strings look up
                    for (int i = 0; i < 2; i++) m.Raised(i == 0 ? Wood.Darkened(0.25f) : Wood, V(0f, 0.02f * i, 0f), i == 0 ? 0.035f : 0.02f, 0.008f, Waist(0.34f, i == 0 ? 0.185f : 0.2f));
                    m.Block(Black, V(0.17f, 0.045f, 0f), V(0.26f, 0.012f, 0.028f), 0.004f);
                    m.Tube(Wood.Darkened(0.1f), 0.014f, 0.012f, V(0.15f, 0.034f, 0f), V(0.33f, 0.036f, 0f));
                    m.Tube(Wood.Darkened(0.1f), 0.013f, 0.018f, V(0.33f, 0.036f, 0f), V(0.37f, 0.042f, 0f), V(0.385f, 0.02f, 0f));
                    m.Block(Pale, V(-0.03f, 0.04f, 0f), V(0.008f, 0.028f, 0.05f), 0.003f);
                    m.Block(Black, V(-0.12f, 0.042f, 0f), V(0.09f, 0.01f, 0.03f), 0.004f);
                    for (int i = 0; i < 4; i++) m.Tube(Ivory, 0.0015f, 0.0015f, V(-0.09f, 0.054f, -0.0105f + 0.007f * i), V(-0.03f, 0.07f, -0.012f + 0.008f * i), V(0.3f, 0.058f, -0.0075f + 0.005f * i));
                    for (int side = -1; side <= 1; side += 2) m.Tube(Black, 0.003f, 0.003f, V(-0.055f, 0.041f, side * 0.045f), V(-0.02f, 0.041f, side * 0.04f), V(0.01f, 0.041f, side * 0.045f));
                    break;
                case Runtime.Plays.Guitar: // its neck goes to +x, its strings look to +z
                    m.Place = new Transform3D(new Basis(Vector3.Right, Mathf.Pi / 2f), Vector3.Zero);
                    m.Raised(Wood.Darkened(0.2f), V(0f, -0.09f, 0f), 0.08f, 0.01f, Waist(0.42f, 0.32f)); m.Raised(Pale, V(0f, -0.02f, 0f), 0.02f, 0.008f, Waist(0.42f, 0.33f));
                    m.Turned(Black, V(0.05f, -0.002f, 0f), 0.001f, P(0.045f, 0f), P(0.045f, 0.004f));
                    m.Turned(Red, V(0.05f, -0.003f, 0f), 0.001f, P(0.055f, 0f), P(0.055f, 0.004f));
                    m.Block(Wood.Darkened(0.35f), V(0.31f, -0.02f, 0f), V(0.44f, 0.03f, 0.045f), 0.008f);
                    m.Block(Wood.Darkened(0.45f), V(0.57f, -0.025f, 0f), V(0.11f, 0.025f, 0.065f), 0.008f);
                    m.Block(Black, V(-0.1f, -0.005f, 0f), V(0.025f, 0.018f, 0.11f), 0.004f);
                    for (int i = 0; i < 6; i++) m.Tube(Ivory, 0.0016f, 0.0016f, V(-0.1f, 0.016f, -0.0175f + 0.007f * i), V(0.53f, 0.016f, -0.0125f + 0.005f * i));
                    for (int i = 0; i < 6; i++) m.Pebble(Silver, V(0.54f + 0.03f * (i % 3), -0.012f, i < 3 ? 0.04f : -0.04f), V(0.009f, 0.008f, 0.014f), 0f, 0, 1);
                    break;
                case Runtime.Plays.Glockenspiel: // a small table of bars on two feet of wood
                    for (int side = -1; side <= 1; side += 2) { m.Block(Wood, V(0f, 0f, side * 0.06f), V(0.52f, 0.03f, 0.03f), 0.006f); m.Block(Wood.Darkened(0.2f), V(side * 0.27f, -0.01f, 0f), V(0.03f, 0.05f, 0.2f), 0.008f); }
                    for (int i = 0; i < 10; i++) m.Block(new Color("e05a47").Lerp(Gold, Mathf.Min(1f, i / 4f)).Lerp(new Color("4f9fd0"), Mathf.Max(0f, (i - 4) / 5f)), V(-0.225f + 0.05f * i, 0.032f, 0f), V(0.04f, 0.012f, 0.21f - 0.009f * i), 0.004f);
                    break;
                case Runtime.Plays.Drum:
                    m.Turned(Red, V(0f, -0.1f, 0f), 0.01f, P(0.17f, 0f), P(0.17f, 0.13f));
                    for (int i = 0; i < 2; i++) m.Turned(Pale, V(0f, -0.105f + 0.115f * i, 0f), 0.006f, P(0.18f, 0f), P(0.18f, 0.025f));
                    m.Turned(Ivory, V(0f, 0.03f, 0f), 0.003f, P(0.165f, 0f), P(0.165f, 0.005f));
                    for (int i = 0; i < 12; i++) { float a = Mathf.Tau * i / 12f, b = Mathf.Tau * (i + 0.5f) / 12f; m.Tube(Ivory, 0.005f, 0.005f, V(0.177f * Mathf.Sin(a), 0.01f, 0.177f * Mathf.Cos(a)), V(0.177f * Mathf.Sin(b), -0.08f, 0.177f * Mathf.Cos(b))); }
                    break;
                case Runtime.Plays.Piano: // it stands on the ground, and its keys look to -z, where the one sits who plays
                    m.Block(Wood.Darkened(0.3f), V(0f, 0f, 0.2f), V(1.2f, 1.12f, 0.3f), 0.03f); m.Block(Wood.Darkened(0.15f), V(0f, 1.1f, 0.19f), V(1.28f, 0.04f, 0.38f), 0.015f);
                    m.Block(Wood.Darkened(0.3f), V(0f, 0.58f, -0.07f), V(1.2f, 0.07f, 0.28f), 0.02f);
                    for (int side = -1; side <= 1; side += 2) { m.Block(Wood.Darkened(0.35f), V(side * 0.56f, 0f, -0.13f), V(0.07f, 0.6f, 0.07f), 0.015f); m.Block(Wood.Darkened(0.15f), V(side * 0.57f, 0.64f, -0.07f), V(0.06f, 0.06f, 0.28f), 0.015f); }
                    m.Block(Ivory, V(0f, 0.65f, -0.11f), V(1.08f, 0.02f, 0.18f), 0.005f);
                    for (int i = 0; i < 28; i++) { m.Block(Black.Lightened(0.35f), V(-0.521f + 0.0386f * i, 0.668f, -0.11f), V(0.003f, 0.004f, 0.18f), 0.001f); if (i % 7 is 0 or 1 or 3 or 4 or 5) m.Block(Black, V(-0.521f + 0.0386f * i, 0.67f, -0.075f), V(0.022f, 0.016f, 0.11f), 0.004f); }
                    m.Block(Ivory, V(0f, 0.82f, 0.03f), V(0.34f, 0.24f, 0.012f), 0.004f);
                    break;
            }
            return m;
        }

        internal void AccordionHalf(float side, float from)
        {
            float x = side * (from + 0.055f);
            Block(side > 0f ? Red : Red.Darkened(0.06f), new Vector3(x, -0.17f, 0f), new Vector3(0.11f, 0.36f, 0.19f), 0.025f);
            Block(Gold, new Vector3(side * (from + 0.006f), -0.175f, 0f), new Vector3(0.014f, 0.37f, 0.2f), 0.005f);
            for (int i = 0; i < 3; i++) Block(Gold, new Vector3(x + side * 0.01f, -0.1f + 0.1f * i, 0.094f), new Vector3(0.06f, 0.05f, 0.008f), 0.004f);
            if (side < 0f) // the keys are at its right hand
                for (int i = 0; i < 9; i++) { Block(Ivory, new Vector3(x - 0.07f, -0.165f + 0.039f * i, 0.05f), new Vector3(0.035f, 0.036f, 0.09f), 0.004f); if (i % 7 is not 2 and not 6) Block(Black, new Vector3(x - 0.073f, -0.14f + 0.039f * i, 0.07f), new Vector3(0.036f, 0.018f, 0.06f), 0.003f); }
            else for (int i = 0; i < 15; i++) Pebble(Ivory, new Vector3(x + 0.056f, -0.13f + 0.065f * (i / 3), -0.05f + 0.05f * (i % 3)), new Vector3(0.006f, 0.012f, 0.012f), 0f, 0, 1);
        }

        /// <summary>The folds of an accordion, so wide.</summary>
        internal void Bellows(float wide)
        {
            const int Folds = 9;
            for (int i = 0; i < Folds; i++)
            {
                float x = ((i + 0.5f) / Folds - 0.5f) * wide;
                Block(i % 2 == 0 ? Black.Lightened(0.12f) : Ivory.Darkened(0.12f), new Vector3(x, i % 2 == 0 ? -0.155f : -0.165f, 0f), new Vector3(wide / Folds, i % 2 == 0 ? 0.33f : 0.35f, i % 2 == 0 ? 0.16f : 0.18f), 0.003f);
            }
        }

        /// <summary>The outline of a fiddle or a guitar: two bows with a waist between them, the smaller one at the neck.</summary>
        private static Vector2[] Waist(float length, float wide)
        {
            Vector2[] all = new Vector2[36];
            for (int i = 0; i < all.Length; i++)
            {
                float turn = Mathf.Tau * i / all.Length, x = Mathf.Cos(turn), side = Mathf.Sin(turn);
                float half = 0.5f * wide * (x > 0f ? 0.82f : 1f) * (1f - 0.3f * Mathf.Exp(-Mathf.Pow((x - 0.1f) / 0.2f, 2f)));
                all[i] = new Vector2(0.5f * length * x, half * Mathf.Sign(side) * Mathf.Pow(Mathf.Abs(side), 0.62f));
            }
            return all;
        }
    }

    public sealed partial class Figure
    {
        private Band _song;
        private Plays _what;
        private Node3D _held, _second, _third, _fourth; // the instrument, and what moves by itself: the bellows and its left half, a bow, two sticks
        private float _raised, _bow, _stroke = 1f, _hit, _open = 0.12f;
        private int _strokes;
        private readonly Vector3[] _hands = new Vector3[2];
        private bool _handy;

        /// <summary>Once: from now on it has this instrument, and plays what the band has for it. null: it puts it away.</summary>
        public void Plays(Band song, Plays what = Runtime.Plays.Accordion)
        {
            _held?.QueueFree(); _held = _second = _third = _fourth = null;
            _song = song; _what = what; _raised = 0f; _handy = false;
            if (song == null) return;
            _ = song.Hear(what); // whoever is not in the band is told so here
            Node3D under = what == Runtime.Plays.Piano ? this : Blown ? _neck : _body;
            under.AddChild(_held = new Node3D());
            float scale = Scaled;
            _held.Scale = Vector3.One * scale;
            if (what == Runtime.Plays.Accordion)
            {
                Model right = new Model(), left = new Model(), folds = new Model();
                right.AccordionHalf(-1f, 0f); left.AccordionHalf(1f, 0f); folds.Bellows(1f);
                Part(right, Vector3.Zero, _held); _second = Part(left, Vector3.Zero, _held); _third = Part(folds, Vector3.Zero, _held);
                return;
            }
            Part(Model.Instrument(what), Vector3.Zero, _held);
            Model stick = new Model();
            if (what == Runtime.Plays.Fiddle)
            {
                stick.Tube(new Color("7a3f24"), 0.006f, 0.004f, new Vector3(0f, 0.012f, 0f), new Vector3(0f, 0.018f, 0.28f), new Vector3(0f, 0.012f, 0.56f));
                stick.Block(new Color("f6efdf"), new Vector3(0f, -0.006f, 0.28f), new Vector3(0.008f, 0.003f, 0.54f), 0.001f);
                stick.Block(new Color("2e2a33"), new Vector3(0f, -0.006f, 0.03f), new Vector3(0.012f, 0.02f, 0.04f), 0.003f);
                _second = Part(stick, Vector3.Zero, _held);
            }
            if (what == Runtime.Plays.Glockenspiel || what == Runtime.Plays.Drum) // from the hand to its head
            {
                bool drum = what == Runtime.Plays.Drum;
                stick.Tube(new Color("c99a5b"), 0.007f, 0.006f, Vector3.Zero, new Vector3(0f, 0f, drum ? 0.16f : 0.25f));
                if (drum) for (int i = 0; i < 7; i++) stick.Tube(new Color("cfd8e0"), 0.003f, 0.002f, new Vector3(0f, 0f, 0.16f), new Vector3(0.011f * (i - 3), 0f, 0.27f));
                else stick.Pebble(new Color("b8392f"), new Vector3(0f, 0f, 0.255f), Vector3.One * 0.018f, 0f, 0, 1);
                _third = Part(stick, Vector3.Zero, _held); _fourth = Part(stick, Vector3.Zero, _held);
            }
            if (what == Runtime.Plays.Piano)
            {
                if (Sits <= 0f) Sits = 0.45f;
                stick.Block(new Color("6b4329"), new Vector3(0f, 0.37f, -0.7f), new Vector3(0.42f, 0.06f, 0.34f), 0.02f);
                for (int i = 0; i < 4; i++) stick.Block(new Color("5a3d2e"), new Vector3(i % 2 == 0 ? 0.16f : -0.16f, 0f, i < 2 ? -0.58f : -0.82f), new Vector3(0.04f, 0.38f, 0.04f), 0.01f);
                _held.Scale = Vector3.One;
                Part(stick, Vector3.Zero, _held);
            }
        }

        private bool Blown { get { return _what is Runtime.Plays.Clarinet or Runtime.Plays.Flute or Runtime.Plays.Trumpet; } }
        private float Scaled { get { return Mathf.Clamp(_torso / 0.54f, 0.75f, 1.05f); } }

        partial void Performs()
        {
            if (_held == null) return;
            Band.Part part = _song.Hear(_what);
            float beat = _song.Beat, t = _torso, w = _wide, s = Scaled;
            _raised = Ease.To(_raised, part.Plays ? 1f : 0f, 0.08f);
            _hit = part.Begins ? Mathf.Max(0.35f, part.Loud) : _hit * 0.86f;
            if (part.Begins) { _strokes++; _stroke = -_stroke; }
            float sways = Mathf.Sin(Mathf.Pi * beat / 2f) * _raised, nods = Mathf.Pow(0.5f + 0.5f * Mathf.Cos(Mathf.Tau * beat), 4f) * _raised;
            _body.Rotation += new Vector3(0.02f * nods, 0.07f * sways, 0.035f * sways);
            // it looks at what it does, and up at somebody now and then; whoever blows into something keeps still
            _neck.Rotation = Blown || _what == Runtime.Plays.Tuba ? _neck.Rotation * (1f - 0.75f * _raised) : _neck.Rotation + new Vector3(0.16f + 0.05f * nods, 0.1f * sways, _what == Runtime.Plays.Fiddle ? -0.3f : 0.05f * sways) * _raised;
            if (Blown || _what == Runtime.Plays.Tuba) _mouth.Visible = false;
            Vector3 left, right; // where its hands are, as its body sees it
            switch (_what)
            {
                case Runtime.Plays.Accordion:
                    float open = 0.1f + 0.2f * _raised * (0.5f - 0.5f * Mathf.Cos(Mathf.Pi * beat / 4f)) + 0.012f * _hit;
                    _open = Ease.To(_open, open, 0.25f);
                    _held.Position = new Vector3(-0.05f * s, t * 0.42f, w * 1.12f + 0.1f * s);
                    _held.Rotation = new Vector3(-0.12f, 0.1f * sways, 0.06f);
                    _third.Position = new Vector3(0.5f * _open, 0f, 0f); _third.Scale = new Vector3(_open, 1f, 1f);
                    _second.Position = new Vector3(_open, 0f, 0f); _second.Rotation = new Vector3(0f, 0f, -0.5f * _open * _raised);
                    left = In(new Vector3(_open + 0.13f, -0.02f, 0.02f)); right = In(new Vector3(-0.17f, -0.03f + 0.06f * Places(part.Pitch, 71), 0.06f + 0.012f * _hit));
                    break;
                case Runtime.Plays.Clarinet:
                    Mouth(0.72f - 0.1f * nods - 0.1f * sways, 0f, 1.35f);
                    left = In(new Vector3(0.015f, -0.2f, -0.02f)); right = In(new Vector3(-0.015f, -0.36f, -0.02f));
                    break;
                case Runtime.Plays.Trumpet:
                    Mouth(0.05f - 0.1f * nods, 0f, 1.1f);
                    left = In(new Vector3(0.035f, -0.05f, 0.22f)); right = In(new Vector3(-0.035f, 0.0f - 0.012f * _hit, 0.24f));
                    break;
                case Runtime.Plays.Flute:
                    Mouth(0f, -0.05f * sways, 0.9f);
                    _held.Rotation = new Vector3(0f, 0.42f - 0.5f * (1f - _raised), 0.16f + 0.05f * sways + 0.9f * (1f - _raised));
                    left = In(new Vector3(-0.15f, -0.02f, 0.025f)); right = In(new Vector3(-0.36f, -0.02f, -0.02f));
                    break;
                case Runtime.Plays.Tuba:
                    _held.Position = new Vector3(0.06f * s, t * 0.45f + 0.012f * _hit, w * 1.12f + 0.07f * s);
                    _held.Rotation = new Vector3(0.05f, 0f, -0.2f + 0.03f * sways);
                    left = In(new Vector3(0.2f, -0.02f, 0.05f)); right = In(new Vector3(-0.03f, 0.14f - 0.015f * _hit, 0.1f));
                    break;
                case Runtime.Plays.Guitar:
                    _held.Position = new Vector3(-0.07f * s, t * 0.3f, w * 1.1f + 0.06f * s);
                    _held.Rotation = new Vector3(-0.1f, -0.12f, 0.32f + 0.05f * sways);
                    left = In(new Vector3(0.42f - 0.1f * Places(part.Pitch, 62), -0.035f, 0.01f)); right = In(new Vector3(0.0f, 0.07f - 0.13f * (_stroke > 0f ? 1f - _hit : _hit) * _raised, 0.045f));
                    break;
                case Runtime.Plays.Fiddle:
                    _held.Position = new Vector3(0.16f * s, t * Mathf.Lerp(0.72f, 0.97f, _raised), w * 0.75f + 0.08f * s);
                    _held.Rotation = new Vector3(0.28f + 0.4f * (1f - _raised), -0.85f, 0.05f - 0.5f * (1f - _raised) + 0.04f * sways);
                    _bow = Ease.To(_bow, part.Plays ? 0.5f + 0.42f * _stroke : 0.5f, part.Plays ? 0.035f + 0.1f * _hit : 0.05f);
                    _second.Position = new Vector3(0.02f, 0.085f + 0.1f * (1f - _raised), 0.56f * _bow); // it lies across the strings, and its hand is at its end
                    _second.Rotation = new Vector3(-0.1f + 0.06f * Mathf.Sin(beat), Mathf.Pi, 0f);
                    left = In(new Vector3(0.3f - 0.06f * Places(part.Pitch, 74), 0.01f, 0.01f)); right = _held.Transform * (_second.Position);
                    break;
                case Runtime.Plays.Piano:
                    _held.Position = new Vector3(0f, 0f, 0.7f);
                    Transform3D back = _body.Transform.AffineInverse();
                    left = back * (_held.Transform * new Vector3(0.27f, 0.7f + 0.05f * (1f - _hit) * (_strokes % 2), -0.12f)); right = back * (_held.Transform * new Vector3(-0.15f - 0.12f * Places(part.Pitch, 74), 0.7f + 0.05f * (1f - _hit) * (1 - _strokes % 2), -0.12f));
                    break;
                default: // it hangs before it, and its two hands take turns
                    _held.Position = new Vector3(0f, t * 0.22f, w * 1.15f + 0.19f * s);
                    _held.Rotation = new Vector3(0.18f, 0f, 0.02f * sways);
                    bool bars = _what == Runtime.Plays.Glockenspiel;
                    float there = bars ? -0.2f * Places(part.Pitch, 91) : 0f;
                    Vector3 mine = new Vector3(there + (bars ? 0f : -0.04f), 0.06f, bars ? 0f : 0.02f), others = mine + new Vector3(bars ? 0.1f : 0.08f, 0f, 0f);
                    bool one = _strokes % 2 == 0;
                    right = In(Stick(_third, one ? mine : mine + Vector3.Left * 0.05f, -1f, one ? _hit : 0f)); left = In(Stick(_fourth, one ? others : mine + new Vector3(0.02f, 0f, 0f), 1f, one ? 0f : _hit));
                    break;
            }
            if (!_handy) { _hands[0] = left; _hands[1] = right; _handy = true; }
            float quick = _what == Runtime.Plays.Fiddle || _what == Runtime.Plays.Accordion || _fourth != null ? 1f : 0.45f;
            _hands[0] = _hands[0].Lerp(left, quick); _hands[1] = _hands[1].Lerp(right, quick);
            Holding(0, _hands[0]); Holding(1, _hands[1]);
        }

        private Vector3 In(Vector3 at) { Vector3 there = _held.Transform * at; return Blown ? _neck.Transform * there : there; }
        private static float Places(int pitch, int middle) { return pitch == 0 ? 0f : Mathf.Clamp((pitch - middle) / 12f, -1f, 1f); }

        /// <summary>At its mouth, so far down and to the side; lowered: so much further down while it does not play.</summary>
        private void Mouth(float down, float aside, float lowered)
        {
            float rests = 1f - _raised;
            _held.Position = new Vector3(0f, 0.47f - 0.9f * rests, 0.95f + 0.25f * rests) * _size;
            if (Grown) _held.Position = _mouth.Position + new Vector3(0f, -0.13f * rests, 0.01f + 0.035f * rests);
            _held.Rotation = new Vector3(_what == Runtime.Plays.Clarinet ? -down * _raised - 0.25f * rests : down + lowered * 0.7f * rests, aside, 0f);
        }

        /// <summary>A stick whose head is there, and up again after it has hit. Gives back where its hand is.</summary>
        private static Vector3 Stick(Node3D stick, Vector3 head, float side, float hit)
        {
            Vector3 up = head + Vector3.Up * 0.09f * (1f - hit), hand = head + new Vector3(side * 0.13f, 0.09f, -0.2f);
            stick.Position = hand;
            stick.Basis = Basis.LookingAt(hand - up, Vector3.Up);
            return hand;
        }

        /// <summary>The arm so that its hand is there, with the elbow down and a little aside.</summary>
        private void Holding(int i, Vector3 hand)
        {
            float a = _torso * 0.98f * 0.46f, b = _torso * 0.98f * 0.5f, side = i == 0 ? 1f : -1f;
            Vector3 from = _arm[i].Position, way = hand - from;
            float far = Mathf.Clamp(way.Length(), 0.06f, (a + b) * 0.995f);
            way = way.Normalized();
            Vector3 low = new Vector3(side * 0.75f, -1f, -0.25f); low = (low - way * low.Dot(way)).Normalized();
            float along = (a * a - b * b + far * far) / (2f * far);
            Vector3 elbow = way * along + low * Mathf.Sqrt(Mathf.Max(0f, a * a - along * along));
            Basis upper = Hung(elbow), fore = Hung(way * far - elbow);
            _arm[i].Basis = upper; _elbow[i].Basis = upper.Inverse() * fore;
        }

        private static Basis Hung(Vector3 way) // a limb hangs down as it is made
        {
            Vector3 up = -way.Normalized(), right = up.Cross(Mathf.Abs(up.Z) < 0.95f ? Vector3.Back : Vector3.Up).Normalized();
            return new Basis(right, up, right.Cross(up));
        }
    }
}
