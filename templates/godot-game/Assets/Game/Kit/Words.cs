// Words and numbers on the screen, in units of the picture (960 x 540), with a soft shadow, so that they can be read over anything.

using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed class Words
    {
        /// <summary>Colours, to be taken from the chosen picture: words over the picture, their shadow, a board, words on it, the number that counts.</summary>
        public Color Open = Colors.White, Shade = new Color("0c2238"), Board = new Color(0.07f, 0.15f, 0.27f, 0.86f), Ink = Colors.White,
            Gold = new Color("ffd45c");

        /// <summary>True puts a board under each Number: over a bright or restless picture.</summary>
        public bool Boards;

        /// <summary>Draws on the screen, where no camera moves it: Words.Screen.Draw("heart", new Vector2(40, 90)).</summary>
        public readonly Art Screen;
        public int Tick;
        /// <summary>How much of numbers and hints is seen: 0 while a great moment is shown (Scene.cs). For what a view draws itself on the screen.</summary>
        public float Loud { get { return Screen.Loud; } }
        internal int Above = -9; // the tick in which the camera has left the room above the faces to the board
        private int _quiet;
        private string _says = "";
        private List<string> _rows;

        private readonly CanvasItem _on;
        private readonly StyleBoxFlat _board = new StyleBoxFlat { AntiAliasing = true, ShadowSize = 7, ShadowOffset = new Vector2(0f, 3f),
            CornerDetail = 12 };

        public Words(CanvasItem on) { _on = on; Screen = new Art(on); }

        /// <summary>Words whose line begins at x (lies 0), has its middle there (0.5) or ends there (1). The size may change in every frame.</summary>
        public void Say(string words, float x, float y, float size = 22f, Color? color = null, float lies = 0f, bool shadow = true)
        {
            Say(Screen, words, x, y, size, color ?? Open, lies, shadow);
        }

        /// <summary>A number as pictures have it: a small label, and the number large below it. pop (0 to 1) makes it jump. Gives where it ends.</summary>
        public float Number(string label, string number, float x, float y, float lies = 0f, float pop = 0f, Color? color = null)
        {
            Color open = Boards ? Ink : Open;
            float wide = Mathf.Max(Wide(label, 19f), Wide(number, 42f));
            if (Boards) Rounded(new Rect2(x - wide * lies - 16f, y - 26f, wide + 32f, 78f), 20f);
            Say(label, x, y, 19f, new Color(open, 0.9f), lies, !Boards);
            Say(number, x, y + 41f, 42f * (1f + 0.2f * pop), color ?? open, lies, !Boards);
            return x + Wide(number, 42f) * (1f - lies);
        }

        /// <summary>One line on a rounded board: the keys, a hint. show (0 to 1) lets it come and go.</summary>
        public void Line(string words, float y = 492f, float show = 1f, float x = 480f, float size = 21f)
        {
            if (show <= 0.01f) return;
            size = Mathf.Min(size, size * 880f / Wide(words, size));
            float wide = Wide(words, size) + size * 2f, high = size * 1.9f;
            y += 14f * (1f - show);
            Rounded(new Rect2(x - wide * 0.5f, y - high * 0.5f, wide, high), high * 0.5f, show);
            Say(words, x, y + size * 0.35f, size, new Color(Ink, show), 0.5f, false);
        }

        /// <summary>What somebody says: a board with their name, the line letter by letter, a sign when it goes on, and their picture, which Assets/Art
        /// has as talk-badger.svg for "Badger" (left out, the words have its room). It goes away by itself when `says` is "". y: where its top is, and the
        /// board stays whole above the lower edge.</summary>
        public void Talk(string who, string says, int letters, float y = 24f)
        {
            if (says == "") { _quiet = Tick; return; }
            using Art.Aloud stays = new Art.Aloud(Screen);
            if (Above >= Tick - 1) y = 24f;
            float show = Mathf.Min(1f, (Tick - _quiet) / 10f);
            if (says != _says) { _says = says; _rows = Rows(says); }
            y = Mathf.Min(y, Stage.H - 168f) - 30f * (1f - Ease.Out(show));
            bool seen = Screen.Has(Face(who));
            float x = seen ? 262f : 124f;
            Color board = Board;
            Board.A = 1f; // what lies behind would make the words hard to read
            Rounded(new Rect2(84f, y, 792f, 156f), 26f, show);
            Board = board;
            if (seen) Screen.DrawInto(Face(who), new Rect2(100f, y - 12f, 148f, 160f), new Color(1f, 1f, 1f, show));
            Say(who, x, y + 34f, 20f, new Color(Gold, show), 0f, false);
            for (int i = 0, at = 0; i < _rows.Count; at += _rows[i].Length, i++)
            {
                at = says.IndexOf(_rows[i], at, System.StringComparison.Ordinal); // no space stands between two rows of Chinese
                int there = Mathf.Min(letters - at, _rows[i].Length);
                if (there > 0 && char.IsHighSurrogate(_rows[i][there - 1])) there--; // half a sign cannot be drawn
                if (there <= 0) break;
                Say(_rows[i].Substring(0, there), x, y + 68f + 32f * i, 25f, new Color(Ink, show), 0f, false);
            }
            if (letters < says.Length) return;
            float low = y + 134f + 3f * Mathf.Sin(Tick * 0.12f);
            Screen.Place(Vector2.Zero);
            _on.DrawPolyline(new[] { new Vector2(832f, low - 5f), new Vector2(840f, low + 3f), new Vector2(848f, low - 5f) }, new Color(Gold, show), 4f, true);
        }

        /// <summary>The name of the picture of who speaks: talk-old-badger.</summary>
        private static string Face(string who) { return "talk-" + who.Trim().ToLowerInvariant().Replace(' ', '-'); }

        /// <summary>A line as the board of Talk breaks it. It has room for three rows of 590 units, and this holds for a line with a picture beside it.
        /// What has no space and is longer than a row, as a sentence in Japanese, is broken between two signs.</summary>
        public static List<string> Rows(string says)
        {
            List<string> rows = new List<string> { "" };
            foreach (string word in says.Split(' '))
            {
                string more = rows[^1] == "" ? word : rows[^1] + " " + word;
                if (Wide(more, 25f) <= 590f) { rows[^1] = more; continue; }
                if (rows[^1] != "") rows.Add("");
                if (Wide(word, 25f) <= 590f) { rows[^1] = word; continue; }
                for (System.Globalization.TextElementEnumerator signs = System.Globalization.StringInfo.GetTextElementEnumerator(word); signs.MoveNext();)
                {
                    if (Wide(rows[^1] + signs.Current, 25f) > 590f) rows.Add("");
                    rows[^1] += signs.Current;
                }
            }
            return rows;
        }

        /// <summary>The panel at the end. ticks: since the round is over. Ease.Count lets the number count up.
        /// key: what begins the next round, "Space: once more".</summary>
        public void End(string title, string number, string under, string best, string key, int ticks, float x = 480f, float y = 262f)
        {
            using Art.Aloud stays = new Art.Aloud(Screen);
            float show = Mathf.Min(1f, ticks / 14f);
            y += (1f - Ease.Back(ticks / 26f)) * 70f;
            float Fits(string words, float size) { return Mathf.Min(size, size * 800f / Mathf.Max(1f, Wide(words, size))); } // smaller, if it is very long
            float big = Fits(title, 32f), huge = Fits(number, 80f), small = Fits(under, 20f), low = Fits(best, 19f), last = Fits(key, 24f);
            float wide = 80f + Mathf.Max(320f, Mathf.Max(Mathf.Max(Wide(title, big), Wide(number, huge)), Mathf.Max(Wide(under, small), Mathf.Max(Wide(best, low), Wide(key, last)))));
            Rounded(new Rect2(x - wide * 0.5f, y - 138f, wide, 276f), 28f, show);
            Say(title, x, y - 82f, big, new Color(Ink, show), 0.5f, false);
            Say(number, x, y + 6f, huge, new Color(Gold, show), 0.5f, false);
            Say(under, x, y + 36f, small, new Color(Ink, show * 0.85f), 0.5f, false);
            Say(best, x, y + 68f, low, new Color(Ink, show * 0.7f), 0.5f, false);
            if (ticks > 40) Say(key, x, y + 112f, last * (1f + 0.035f * Mathf.Sin(Tick * 0.09f)), Ink, 0.5f, false);
        }

        /// <summary>A rounded board of its own, for what the others do not have.</summary>
        public void Rounded(Rect2 box, float round, float show = 1f)
        {
            show *= Loud;
            _board.BgColor = new Color(Board, Board.A * show);
            _board.ShadowColor = new Color(Shade, 0.2f * show);
            _board.SetCornerRadiusAll((int)round);
            Screen.Place(Vector2.Zero);
            _on.DrawStyleBox(_board, box);
        }

        /// <summary>How many units these words take.</summary>
        public static float Wide(string words, float size)
        {
            return Art.Heavy.GetStringSize(words, HorizontalAlignment.Left, -1f, 40).X * size / 40f;
        }

        /// <summary>Ticks as minutes and seconds: 1:05.</summary>
        public static string Clock(int ticks) { int s = (Mathf.Max(0, ticks) + 59) / 60; return s / 60 + ":" + (s % 60).ToString("00"); }

        /// <summary>The same as the first Say, with any Art: with that of the world the words go along with the camera.</summary>
        public void Say(Art art, string words, float x, float y, float size, Color color, float lies, bool shadow)
        {
            if (art == Screen) color.A *= Loud;
            if (color.A <= 0f) return;
            int made = Mathf.Max(8, 4 * Mathf.CeilToInt(size / 4f)); // few sizes, and drawn smaller: a size of its own in every frame would be slow
            float by = size / made, sharp = art.Stage.Scale.X;
            Vector2 at = new Vector2(-Wide(words, made) * lies, 0f);
            art.Place(new Vector2(x, y), 0f, new Vector2(by, by));
            if (shadow)
            {
                Vector2 low = at + new Vector2(0f, made * 0.07f);
                for (int soft = 3; soft > 0; soft--)
                    _on.DrawStringOutline(Art.Heavy, low, words, HorizontalAlignment.Left, -1f, made, made * soft / 9,
                        new Color(Shade, 0.13f * color.A), oversampling: sharp);
                _on.DrawString(Art.Heavy, low, words, HorizontalAlignment.Left, -1f, made, new Color(Shade, 0.4f * color.A), oversampling: sharp);
            }
            _on.DrawString(Art.Heavy, at, words, HorizontalAlignment.Left, -1f, made, color, oversampling: sharp);
            art.Place(Vector2.Zero);
        }
    }
}
