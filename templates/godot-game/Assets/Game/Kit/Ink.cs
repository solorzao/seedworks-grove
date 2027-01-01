// A pen and a little colour, for what is drawn on paper: the journal (Book.cs) and its map (Chart.cs). Small drawings around a place, their foot at 0,0.

using System;
using Godot;

namespace Game.Runtime
{
    internal sealed class Ink
    {
        public readonly Art Art;
        private readonly CanvasItem _its;
        /// <summary>The stage, or the page in front of it in a look that has one (Front.cs).</summary>
        public CanvasItem On { get { return _its is Stage stage ? stage.To : _its; } }
        public readonly Words Words;
        public Color Dark, Paper, Gold;
        /// <summary>How much of all that is there, and how far all of it is moved.</summary>
        internal float Show = 1f;
        public Vector2 Off;

        public static readonly Color Green = new Color("7f9a5b"), Fir = new Color("5f8268"), Red = new Color("b5523b"), Blue = new Color("7fa9b5"), Ochre = new Color("cfa35a"), Stone = new Color("a99f8d");

        public Ink(Words words, CanvasItem on) { Words = words; Art = words.Screen; _its = on; }

        internal void At(float x, float y, float size = 1f, float turn = 0f, bool round = false) { Art.Place(Off + new Vector2(x, y), turn, new Vector2(round ? -size : size, size)); }

        internal Color Faint(Color color, float alpha = 1f) { return new Color(color, color.A * alpha * Show); }

        internal void Fill(Color color, params float[] xy) { On.DrawColoredPolygon(Points(xy), Faint(color)); }

        internal void Pen(Color color, float wide, params float[] xy) { On.DrawPolyline(Points(xy), Faint(color), wide, true); }

        /// <summary>An outline that is filled, too.</summary>
        internal void Shape(Color fill, float wide, params float[] xy)
        {
            Fill(fill, xy);
            Vector2[] all = Points(xy);
            Array.Resize(ref all, all.Length + 1);
            all[^1] = all[0];
            On.DrawPolyline(all, Faint(Dark, 0.85f), wide, true);
        }

        internal void Dot(float x, float y, float round, Color color) { On.DrawCircle(new Vector2(x, y), round, Faint(color), antialiased: true); }

        internal void Ring(float x, float y, float round, Color color, float wide, float from = 0f, float to = Mathf.Tau) { On.DrawArc(new Vector2(x, y), round, from, to, 28, Faint(color), wide, true); }

        /// <summary>A spot of water colour with an edge that is a little darker, never quite round, by this number.</summary>
        internal void Wash(float x, float y, float wide, float high, Color color, int number)
        {
            Vector2[] edge = new Vector2[31];
            for (int i = 0; i < 30; i++)
            {
                float a = i * Mathf.Tau / 30f, far = 1f + 0.05f * Mathf.Sin(a * 2f + number) + 0.04f * Mathf.Sin(a * 5f + number * 2.3f) + 0.02f * Mathf.Sin(a * 9f + number);
                edge[i] = new Vector2(x + Mathf.Cos(a) * wide * far, y + Mathf.Sin(a) * high * far);
            }
            edge[30] = edge[0];
            On.DrawColoredPolygon(edge[..30], Faint(color));
            On.DrawPolyline(edge, Faint(color, 0.7f), 1.6f, true);
        }

        internal float Say(string words, float x, float y, float size, Color color, float lies = 0f, float room = 0f)
        {
            if (room > 0f) size = Mathf.Min(size, size * room / Mathf.Max(1f, Words.Wide(words, size)));
            Words.Say(Art, words, Off.X + x, Off.Y + y, size, Faint(color), lies, false);
            return Words.Wide(words, size);
        }

        /// <summary>Paper around the letters of these words, before they are said.</summary>
        internal void Halo(string words, float x, float y, float size, Color color, float lies)
        {
            int made = Mathf.Max(8, 4 * Mathf.CeilToInt(size / 4f));
            Art.Place(Off + new Vector2(x, y), 0f, Vector2.One * (size / made));
            On.DrawStringOutline(Art.Heavy, new Vector2(-Words.Wide(words, made) * lies, 0f), words, HorizontalAlignment.Left, -1f, made, made / 4, Faint(color), oversampling: Art.Stage.Scale.X);
            Art.Place(Vector2.Zero);
        }

        private static Vector2[] Points(float[] xy)
        {
            Vector2[] all = new Vector2[xy.Length / 2];
            for (int i = 0; i < all.Length; i++) all[i] = new Vector2(xy[2 * i], xy[2 * i + 1]);
            return all;
        }

        // ------------------------------------------------------------ what stands on a map, about 24 units high at size 1
        internal void House(float x, float y, float size, int number)
        {
            At(x, y, size, 0f, number % 2 == 1);
            Color roof = new[] { Red, new Color("9c6b4f"), new Color("6f7f92"), new Color("c07a3f") }[(int)(Art.Any(number, 1, 3) * 4f)], wall = Paper.Lightened(0.35f);
            Fill(new Color(Dark, 0.16f), -12f, 1f, 15f, 1f, 19f, -3f, -8f, -3f);
            Shape(wall, 1f, -12f, 0f, 0f, 0f, 0f, -11f, -6f, -18f, -12f, -11f);
            Shape(wall.Darkened(0.12f), 1f, 0f, 0f, 13f, -1f, 13f, -10f, 0f, -11f);
            Shape(roof.Darkened(0.12f), 1f, 8.5f, -17f, 8.5f, -22f, 11f, -22f, 11f, -15f);
            Shape(roof, 1f, -6f, -18.5f, 8f, -18f, 15f, -9f, 1f, -10f);
            Pen(Dark, 1.4f, -13.5f, -9.5f, -6f, -18.5f, 1f, -10f);
            Fill(Dark.Lightened(0.15f), -8.2f, 0f, -4.2f, 0f, -4.2f, -6.5f, -8.2f, -6.5f);
            Fill(Ochre, 4f, -3.5f, 8.5f, -4f, 8.5f, -7.6f, 4f, -7.3f);
        }

        internal void Tree(float x, float y, float size, int number, bool fir)
        {
            At(x, y, size);
            float lean = Art.Any(number, 2, 1) * 2f - 1f, shade = Art.Any(number, 2, 2) * 0.16f;
            Fill(new Color(Dark, 0.14f), -5f, 1f, 7f, 1f, 11f, -1.6f, -2f, -1.6f);
            Pen(Dark, 1.5f, 0f, 0f, lean * 0.3f, -6f);
            if (fir)
            {
                Shape(Fir.Darkened(shade), 0.9f, -7f, -4f, 7f, -4f, lean, -14f);
                Shape(Fir.Darkened(shade).Lightened(0.08f), 0.9f, -5.2f, -10.5f, 5.2f, -10.5f, lean, -20f);
                return;
            }
            Dot(lean - 2.6f, -10f, 6f, Dark.Lerp(Green, 0.15f)); Dot(lean + 3f, -11f, 5.6f, Dark.Lerp(Green, 0.15f)); Dot(lean, -15f, 5.6f, Dark.Lerp(Green, 0.15f));
            Color leaf = Green.Darkened(shade);
            Dot(lean - 2.6f, -10f, 5.1f, leaf); Dot(lean + 3f, -11f, 4.7f, leaf); Dot(lean, -15f, 4.7f, leaf);
            Dot(lean - 1.6f, -15.5f, 2.4f, leaf.Lightened(0.2f));
        }

        internal void Hill(float x, float y, float size, Color color)
        {
            At(x, y, size);
            Shape(color, 1.1f, -26f, 0f, -18f, -8f, -11f, -17f, -5f, -22f, 1f, -23f, 7f, -19f, 14f, -10f, 26f, 0f);
            foreach (float at in new[] { 4f, 8f, 12f, 16f }) Pen(new Color(Dark, 0.5f), 0.9f, at, -17f + at * 0.7f, at + 3.5f, -9f + at * 0.55f);
        }

        internal void Waves(float x, float y, float size, Color color)
        {
            At(x, y, size);
            for (int row = 0; row < 3; row++)
            {
                float[] xy = new float[26];
                for (int i = 0; i < 13; i++) { xy[2 * i] = -18f + 3f * i + 5f * (row % 2); xy[2 * i + 1] = -12f + 6f * row - 1.7f * Mathf.Abs(Mathf.Sin(i * 0.8f)); }
                Pen(color, 1.3f, xy);
            }
        }

        internal void Boat(float x, float y, float size)
        {
            At(x, y, size);
            Shape(new Color("9c6b4f"), 1f, -11f, -5f, 11f, -5f, 7f, 0f, -7f, 0f);
            Shape(Paper.Lightened(0.4f), 1f, 1f, -7f, 1f, -21f, 10f, -8f);
            Shape(Red, 1f, -1f, -7f, -1f, -18f, -7f, -8f);
        }

        internal void Tower(float x, float y, float size)
        {
            At(x, y, size);
            Fill(new Color(Dark, 0.16f), -6f, 1f, 8f, 1f, 14f, -3f, -2f, -3f);
            Shape(Paper.Lightened(0.4f), 1f, -6f, 0f, 6f, 0f, 4f, -24f, -4f, -24f);
            Fill(Red, -5.3f, -7f, 5.3f, -7f, 4.9f, -12f, -4.9f, -12f); Fill(Red, -4.6f, -17f, 4.6f, -17f, 4.1f, -22f, -4.1f, -22f);
            Shape(Ochre, 1f, -3.4f, -24f, 3.4f, -24f, 3.4f, -29f, -3.4f, -29f);
            Shape(Red, 1f, -5f, -29f, 5f, -29f, 0f, -34f);
        }

        /// <summary>A flag in the ground: here somebody waits.</summary>
        internal void Flag(float x, float y, float size, Color color, int tick)
        {
            At(x, y, size);
            float[] xy = new float[20];
            for (int i = 0; i < 5; i++)
            {
                float far = i * 4f, sways = Mathf.Sin(tick * 0.07f - i * 0.9f) * 0.35f * i;
                (xy[2 * i], xy[2 * i + 1], xy[18 - 2 * i], xy[19 - 2 * i]) = (far, -26f + sways, far, -15f + sways);
            }
            Fill(new Color(Dark, 0.2f), -3f, 1f, 5f, 1f, 8f, -1.5f, 0f, -1.5f);
            Shape(color, 1f, xy);
            Pen(Dark, 1.9f, 0f, 1f, 0f, -28f);
            Dot(0f, -28f, 1.9f, Dark);
        }

        /// <summary>Here one is.</summary>
        internal void Pin(float x, float y, float size, Color color, int tick)
        {
            At(x, y, size);
            float beat = tick % 90 / 90f;
            Ring(0f, 0f, 4f + 16f * beat, new Color(color, 1f - beat), 1.8f);
            Fill(new Color(Dark, 0.22f), -4f, 1f, 5f, 1.6f, 9f, -1f, 0f, -2f);
            At(x, y - 2f * size * Mathf.Abs(Mathf.Sin(tick * 0.05f)), size);
            Shape(color, 1.2f, 0f, 0f, -5f, -9f, -7.6f, -15f, -6f, -21f, 0f, -24f, 6f, -21f, 7.6f, -15f, 5f, -9f);
            Dot(0f, -15.5f, 3.2f, Paper.Lightened(0.5f));
        }

        // ------------------------------------------------------------ what stands beside an entry, about 44 units wide around 0,0
        internal void Sign(Game.Sim.Chapter what, float x, float y, float size, Color color, bool done = false)
        {
            At(x, y, size);
            switch (what)
            {
                case Game.Sim.Chapter.Wants:
                    Pen(color, 2f, -12f, -11f, 11f, -12f, 12f, 11f, -11f, 12f, -12.5f, -12.5f);
                    if (done) Pen(Red, 3.4f, -7f, -1f, -1f, 7f, 15f, -17f);
                    break;
                case Game.Sim.Chapter.Knows: // a leaf that was pressed between the pages
                    Shape(Green, 1.3f, -12f, 12f, -11f, 0f, -4f, -9f, 13f, -14f, 10f, 2f, 2f, 10f);
                    Pen(color, 1.3f, -17f, 17f, -6f, 6f, 9f, -10f);
                    Pen(color, 1f, -5f, 5f, -6f, -3f); Pen(color, 1f, 0f, -1f, 0f, -8f); Pen(color, 1f, -5f, 5f, 4f, 5f); Pen(color, 1f, 1f, -2f, 8f, -2f);
                    break;
                case Game.Sim.Chapter.Met:
                    Shape(Ochre, 1.3f, -15f, 16f, -12f, 6f, -5f, 2f, 5f, 2f, 12f, 6f, 15f, 16f);
                    Dot(0f, -5f, 8.6f, color); Dot(0f, -5f, 7.4f, Paper.Lightened(0.3f));
                    Shape(Red, 1.3f, -9f, -7f, -6f, -14f, 0f, -17f, 6f, -14f, 9f, -7f);
                    break;
                case Game.Sim.Chapter.Said:
                    Shape(Paper.Lightened(0.4f), 1.6f, -15f, -11f, -11f, -14f, 11f, -14f, 15f, -11f, 15f, 3f, 11f, 6f, 1f, 6f, -7f, 14f, -6f, 6f, -11f, 6f, -15f, 3f);
                    foreach (float dot in new[] { -7f, 0f, 7f }) Dot(dot, -4f, 1.9f, color);
                    break;
                case Game.Sim.Chapter.Map:
                    Ring(0f, 0f, 14f, color, 1.5f);
                    Fill(Red, 0f, -18f, 4f, 0f, -4f, 0f); Fill(color, 0f, 18f, 4f, 0f, -4f, 0f);
                    Fill(new Color(color, 0.5f), -18f, 0f, 0f, -4f, 0f, 4f); Fill(new Color(color, 0.5f), 18f, 0f, 0f, -4f, 0f, 4f);
                    break;
            }
        }
    }
}
