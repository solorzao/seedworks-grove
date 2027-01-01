// Words and numbers on the screen, in units of the picture (960 x 540), with a soft shadow, so that they can be read over anything.

using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Words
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
        private int _quiet, _told, _since; // of Talk: nobody spoke, somebody did, this line began
        private float _high, _was;         // its board now, and with the line before
        private string _says = "";
        private List<string> _rows;
        private static readonly string Name = ProjectSettings.GetSetting("application/config/name").AsString();
        private const int Stays = 240, Least = 90, Goes = 40; // ticks that the name is there by itself, and at least, and until it has gone
        private int _named = -1, _leaves;

        private sealed class Lies { public Rect2 Wanted; public Vector2 Off, To; public int Tick; } // a board: where it is when nothing is in its way, and how far beside that it is now
        private const float Edge = 10f, Gap = 14f; // from the edge of the picture, and from what counts
        private readonly Dictionary<int, Lies> _lies = new Dictionary<int, Lies>();
        private readonly List<Rect2> _clear = new List<Rect2>();
        private int _cleared = -1;

        private readonly CanvasItem _on;
        private readonly StyleBoxFlat _board = new StyleBoxFlat { AntiAliasing = true, ShadowSize = 7, ShadowOffset = new Vector2(0f, 3f),
            CornerDetail = 12 };

        public Words(CanvasItem on) { _on = on; Screen = new Art(on); }

        /// <summary>Words whose line begins at x (lies 0), has its middle there (0.5) or ends there (1). The size may change in every frame.</summary>
        public void Say(string words, float x, float y, float size = 22f, Color? color = null, float lies = 0f, bool shadow = true)
        {
            Say(Screen, words, x, y, size, color ?? Open, lies, shadow);
        }

        /// <summary>In Live or in Paint, as long as it counts: nothing that is said lies over this part of the picture (960 x 540), such as the door that opens or the
        /// star to catch. The board of Talk, a Line, the panel at the end and the bubble of Dots.Key glide out of its way, stay whole in the picture, and
        /// come back after it.</summary>
        public void Clear(Rect2 box)
        {
            if (_cleared != Tick) _clear.Clear();
            _cleared = Tick;
            if (!_clear.Contains(box)) _clear.Add(box);
        }

        /// <summary>The same around a place: Words.Clear(_space.On(door), 90), and in two dimensions Words.Clear(OnPicture(star), 60).</summary>
        public void Clear(Vector2 at, float round = 70f) { Clear(new Rect2(at - Vector2.One * round, Vector2.One * round * 2f)); }

        /// <summary>How far beside its place a board lies now. id: the same for the same board.</summary>
        internal Vector2 Aside(int id, Rect2 wanted)
        {
            if (_cleared < Tick) _clear.Clear();
            bool there = _lies.TryGetValue(id, out Lies one) && one.Tick >= Tick - 8;
            if (!there && _lies.Count > 30) _lies.Clear(); // of all that ever stood there
            if (!there) _lies[id] = one = new Lies();
            bool still = there && one.Tick == Tick && one.Wanted == wanted;
            one.Wanted = wanted;
            if (!still) one.To = Free(one);
            one.Off = there ? one.To + (one.Off - one.To) * Mathf.Pow(0.88f, Tick - one.Tick) : one.To;
            if ((one.Off - one.To).LengthSquared() < 0.01f) one.Off = one.To;
            one.Tick = Tick;
            return one.Off;
        }

        /// <summary>The shortest way to where it covers nothing that counts, and no other board: up or down, and only then to the side.</summary>
        private Vector2 Free(Lies one)
        {
            Rect2 box = one.Wanted;
            bool Covers(Vector2 off, float gap) { foreach (Rect2 what in _clear) if (what.Grow(gap).Intersects(new Rect2(box.Position + off, box.Size))) return true; return false; }
            if (!Covers(Vector2.Zero, one.To == Vector2.Zero ? 0f : 2f * Gap)) return Vector2.Zero; // what moves at its edge does not let it jump to and fro
            List<float> rows = new List<float> { 0f, Edge - box.Position.Y, Stage.H - Edge - box.End.Y }, columns = new List<float> { 0f, Edge - box.Position.X, Stage.W - Edge - box.End.X };
            List<Rect2> others = new List<Rect2>();
            foreach (Lies other in _lies.Values) if (other != one && other.Tick >= Tick - 8) others.Add(new Rect2(other.Wanted.Position + other.To, other.Wanted.Size));
            foreach (Rect2 what in _clear) { rows.Add(what.Position.Y - Gap - box.End.Y); rows.Add(what.End.Y + Gap - box.Position.Y); columns.Add(what.Position.X - Gap - box.End.X); columns.Add(what.End.X + Gap - box.Position.X); }
            foreach (Rect2 what in others) { rows.Add(what.Position.Y - 6f - box.End.Y); rows.Add(what.End.Y + 6f - box.Position.Y); }
            float Hidden(Rect2 at) { float all = 0f; foreach (Rect2 what in _clear) all += what.Intersection(at).Area; return all; }
            (float Costs, Vector2 Off) best = (float.MaxValue, Vector2.Zero);
            foreach (float x in columns)
                foreach (float y in rows)
                {
                    Vector2 off = new Vector2(x, y);
                    Rect2 at = new Rect2(box.Position + off, box.Size);
                    if (at.Position.X < Mathf.Min(Edge, box.Position.X) - 0.1f || at.End.X > Mathf.Max(Stage.W - Edge, box.End.X) + 0.1f || at.Position.Y < Edge - 0.1f || at.End.Y > Stage.H - Edge + 0.1f) continue;
                    float costs = 2f * Mathf.Abs(x) + Mathf.Abs(y) + 100f * Hidden(at) - (off.DistanceTo(one.To) < 40f ? 30f : 0f); // where it has gone it stays, when it can
                    foreach (Rect2 what in others) if (what.Intersects(at)) costs += 3000f;
                    if (costs < best.Costs) best = (costs, off);
                }
            return best.Off;
        }

        /// <summary>The name of the game over the first seconds, while the game goes on: first in Write, in one that tells a story. It goes when somebody has
        /// begun, and by itself. Number and Line wait for it. It comes once, and not with a further round. under: a line below it.</summary>
        public void Title(bool begun, string under = "", float y = 176f) { Title(Name, begun, under, y); }

        /// <summary>How much of the name is there, 0 to 1: what the view writes with Say can wait for it, too.</summary>
        public float Named
        {
            get { return _named < 0 ? 0f : Mathf.SmoothStep(0f, 1f, Mathf.Min((Tick - _named + 1) / 24f, 1f - (Tick - _leaves) / (float)Goes)); }
        }

        private float After { get { return _named < 0 ? 1f : Mathf.Clamp((Tick - _leaves - Goes) / 20f, 0f, 1f); } }

        internal void Title(string name, bool begun, string under, float y)
        {
            using Art.Aloud stays = new Art.Aloud(Screen); // the opening shows what the game is about, and its name belongs to that
            if (_named < 0) (_named, _leaves) = (Tick, Tick + Stays);
            if (begun) _leaves = Mathf.Min(_leaves, Mathf.Max(Tick, _named + Least));
            float show = Named, size = 68f, half = name.Length * 0.5f;
            if (show <= 0f) return;
            int cut = -1; // a long one has two rows, of about the same length
            bool wide = Wide(name, size) > 800f;
            for (int i = 0; i < name.Length; i++)
                if (wide && name[i] == ' ' && (cut < 0 || Mathf.Abs(i - half) < Mathf.Abs(cut - half))) cut = i;
            string first = cut < 0 ? "" : name.Substring(0, cut), last = name.Substring(cut + 1);
            size = Mathf.Min(size, size * 800f / Mathf.Max(1f, Mathf.Max(Wide(first, size), Wide(last, size))));
            y += 8f * (1f - Ease.Out((Tick - _named) / 60f)) + (cut < 0 ? 0f : size * 0.5f);
            Color shade = Shade;
            if (Shade.Luminance > 0.5f && Open.Luminance > 0.5f) Shade = Ink.Luminance < 0.5f ? Ink : new Color("0c2238"); // some have a bright one, for dark words
            if (first != "") Say(first, 480f, y - size * 1.08f, size, new Color(Open, show), 0.5f);
            Say(last, 480f, y, size, new Color(Open, show), 0.5f);
            if (under != "") Say(under, 480f, y + 40f, Mathf.Min(24f, 24f * 800f / Wide(under, 24f)), new Color(Open, 0.9f * show), 0.5f);
            Shade = shade;
        }

        /// <summary>A number as pictures have it: a small label, and the number large below it. pop (0 to 1) makes it jump. Gives where it ends.</summary>
        public float Number(string label, string number, float x, float y, float lies = 0f, float pop = 0f, Color? color = null)
        {
            Color open = Boards ? Ink : Open, count = color ?? open;
            float wide = Mathf.Max(Wide(label, 19f), Wide(number, 42f)), show = After;
            if (Boards && show > 0f) Rounded(new Rect2(x - wide * lies - 16f, y - 26f, wide + 32f, 78f), 20f, show);
            if (show > 0f) Say(label, x, y, 19f, new Color(open, 0.9f * show), lies, !Boards);
            if (show > 0f) Say(number, x, y + 41f, 42f * (1f + 0.2f * pop), new Color(count, count.A * show), lies, !Boards);
            return x + Wide(number, 42f) * (1f - lies);
        }

        /// <summary>One line on a rounded board: the keys, a hint. show (0 to 1) lets it come and go.</summary>
        public void Line(string words, float y = 492f, float show = 1f, float x = 480f, float size = 21f)
        {
            show *= After;
            if (show <= 0.01f) return;
            size = Mathf.Min(size, size * 880f / Wide(words, size));
            float wide = Wide(words, size) + size * 2f, high = size * 1.9f;
            Vector2 aside = Aside(1000 * (int)y + (int)x, new Rect2(x - wide * 0.5f, y - high * 0.5f, wide, high));
            x += aside.X; y += aside.Y + 14f * (1f - show);
            Rounded(new Rect2(x - wide * 0.5f, y - high * 0.5f, wide, high), high * 0.5f, show);
            Say(words, x, y + size * 0.35f, size, new Color(Ink, show), 0.5f, false);
        }

        /// <summary>What somebody says: a board with their name, the line letter by letter, a sign when it goes on, and their picture, which Assets/Art
        /// has as talk-badger.svg for "Badger" (left out, the words have its room). how: as it is said, and then talk-badger-sad.svg comes first. It goes away by
        /// itself when `says` is "". The board is as high as its rows, or as the picture. y: where its top is with three rows; in the lower half it stands on its
        /// foot, whole above the lower edge.</summary>
        public void Talk(string who, string says, int letters, float y = 24f, string how = "")
        {
            if (says == "") { _quiet = Tick; _high = 0f; return; }
            using Art.Aloud stays = new Art.Aloud(Screen);
            if (Above >= Tick - 1) y = 24f;
            float show = Mathf.Min(1f, (Tick - _quiet) / 10f);
            if (Tick - _told > 8) _high = 0f; // a view may call it only while somebody speaks
            _told = Tick;
            if (says != _says || _high == 0f) { _says = says; _rows = Rows(says); _was = _high; _since = Tick; }
            string face = Face(who, how);
            bool seen = face != "";
            float high = seen ? 156f : 60f + 32f * _rows.Count;
            _high = _was == 0f ? high : Mathf.Lerp(_was, high, Mathf.SmoothStep(0f, 1f, Mathf.Min(1f, (Tick - _since) / 12f)));
            if (y < Stage.H * 0.5f) _leaves = Mathf.Min(_leaves, Tick); // the name of the game makes room
            else y = Mathf.Min(y, Stage.H - 168f) + 156f - _high;
            Vector2 aside = Aside(-1, new Rect2(84f, y, 792f, _high));
            y += aside.Y - 30f * (1f - Ease.Out(show));
            float x = seen ? 262f : 124f;
            (_top, _foot) = (y, y + _high);
            Color board = Board;
            Board.A = 1f; // what lies behind would make the words hard to read
            Rounded(new Rect2(84f, y, 792f, _high), 26f, show);
            Board = board;
            if (seen) Screen.DrawInto(face, new Rect2(100f, y - 12f, 148f, _high + 4f), new Color(1f, 1f, 1f, show));
            Say(who, x, y + 34f, 20f, new Color(Gold, show), 0f, false);
            for (int i = 0, at = 0; i < _rows.Count; at += _rows[i].Length, i++)
            {
                at = says.IndexOf(_rows[i], at, System.StringComparison.Ordinal); // no space stands between two rows of Chinese
                int there = Mathf.Min(letters - at, _rows[i].Length);
                if (there > 0 && char.IsHighSurrogate(_rows[i][there - 1])) there--; // half a sign cannot be drawn
                if (there <= 0) break;
                Say(_rows[i].Substring(0, there), x, y + 68f + 32f * i, 25f, new Color(Ink, show), 0f, false);
            }
            if (letters < says.Length || _asks) return;
            float low = y + _high - 22f + 3f * Mathf.Sin(Tick * 0.12f);
            Screen.Place(Vector2.Zero);
            _on.DrawPolyline(new[] { new Vector2(832f, low - 5f), new Vector2(840f, low + 3f), new Vector2(848f, low - 5f) }, new Color(Gold, show), 4f, true);
        }

        /// <summary>The picture of who speaks: talk-old-badger-looks-away when there is one, else talk-old-badger, else "".</summary>
        internal string Face(string who, string how)
        {
            string plain = "talk-" + who.Trim().ToLowerInvariant().Replace(' ', '-'), own = plain + "-" + how.Replace(' ', '-');
            return Screen.Has(own) ? own : Screen.Has(plain) ? plain : "";
        }

        /// <summary>A line as the board of Talk breaks it. It has room for three rows of 590 units, and this holds for a line with a picture beside it.
        /// What has no space and is longer than a row, as a sentence in Japanese, is broken between two signs.</summary>
        public static List<string> Rows(string says, float size = 25f, float room = 590f)
        {
            List<string> rows = new List<string> { "" };
            foreach (string word in says.Split(' '))
            {
                string more = rows[^1] == "" ? word : rows[^1] + " " + word;
                if (Wide(more, size) <= room) { rows[^1] = more; continue; }
                if (rows[^1] != "") rows.Add("");
                if (Wide(word, size) <= room) { rows[^1] = word; continue; }
                for (System.Globalization.TextElementEnumerator signs = System.Globalization.StringInfo.GetTextElementEnumerator(word); signs.MoveNext();)
                {
                    if (Wide(rows[^1] + signs.Current, size) > room) rows.Add("");
                    rows[^1] += signs.Current;
                }
            }
            return rows;
        }

        /// <summary>The panel at the end. ticks: since the round is over. Ease.Count lets the number count up.
        /// key: what begins the next round, "Space: once more". Without a number, as a story ends, it is a quiet card at the top, only as high as its
        /// words, and the picture is seen below it and through it. y: its middle, when what the story ends with stands up there (420: at the foot).</summary>
        public void End(string title, string number, string under, string best, string key, int ticks, float x = 480f, float? y = null)
        {
            using Art.Aloud stays = new Art.Aloud(Screen);
            bool quiet = string.IsNullOrEmpty(number);
            float show = Mathf.Min(1f, ticks / (quiet ? 40f : 14f)), mid = y ?? (quiet ? 128f : 262f);
            mid += quiet ? 14f * (1f - Ease.Out(show)) : (1f - Ease.Back(ticks / 26f)) * 70f;
            float Fits(string words, float size) { return Mathf.Min(size, size * 800f / Mathf.Max(1f, Wide(words, size))); } // smaller, if it is very long
            float big = Fits(title, quiet ? 44f : 32f), huge = Fits(number ?? "", 80f), small = Fits(under, 20f), low = Fits(best, 19f), last = Fits(key, 24f);
            float wide = 80f + Mathf.Max(quiet ? 240f : 320f, Mathf.Max(Mathf.Max(Wide(title, big), Wide(number ?? "", huge)), Mathf.Max(Wide(under, small), Mathf.Max(Wide(best, low), Wide(key, last)))));
            // Where each row stands, from the top of the board. A quiet card has no room for what is not there.
            float second = quiet ? under == "" ? 60f : 94f : 174f, third = quiet ? second + (best == "" ? 0f : 30f) : 206f, fourth = quiet ? third + (key == "" ? 0f : 42f) : 250f;
            float top = mid - (fourth + 26f) * 0.5f;
            Vector2 aside = Aside(-2, new Rect2(x - wide * 0.5f, (y ?? (quiet ? 128f : 262f)) - (fourth + 26f) * 0.5f, wide, fourth + 26f));
            x += aside.X; top += aside.Y;
            Rounded(new Rect2(x - wide * 0.5f, top, wide, fourth + 26f), 28f, quiet ? 0.8f * show : show);
            Say(title, x, top + (quiet ? 60f : 56f), big, new Color(Ink, show), 0.5f, false);
            if (!quiet) Say(number, x, top + 144f, huge, new Color(Gold, show), 0.5f, false);
            Say(under, x, top + second, small, new Color(Ink, show * 0.85f), 0.5f, false);
            Say(best, x, top + third, low, new Color(Ink, show * 0.7f), 0.5f, false);
            if (ticks > 40) Say(key, x, top + fourth, last * (1f + 0.035f * Mathf.Sin(Tick * 0.09f)), Ink, 0.5f, false);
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
