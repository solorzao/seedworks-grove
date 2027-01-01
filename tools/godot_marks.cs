// Knows what words, boards and bars a game has drawn, and where, and says of a picture what of them cannot be read.
//
// Controls: C8 (boot smoke). Principle: P5.
// `tools/godot_run.py picture` puts this file into its own copy of a game and calls it from the places where Kit/Words.cs and Kit/Marks.cs draw
// (MARK_PLACES there). It is in no game, and in no finished program. tools/godot_picture.gd hands it each picture that somebody will look at, and
// passes on what it says: a line for each fault, `kind|what|number|where`, which godot_run.py puts into words.
//
// What counts is what is seen, so the light and dark of the picture itself is measured: on the letters, and right beside them, where a shadow or an outline helps.

using System;
using System.Collections.Generic;
using System.Linq;
using Godot;

namespace Game.Runtime
{
    public static class StudioMarks
    {
        private struct One { public string Words; public Rect2 Box; public Color Color; public float Size; public int Order; public bool Screen; } // of a bar or dial Words is its name, if it has said it
        private const float Least = 13f, Large = 18.5f, Plain = 4.5f, Less = 3f; // units of 960 x 540, where letters as heavy as these count as large; what words need, and what large ones and bars need
        private static readonly StringName Meta = "studio_marks", Worked = "studio_worked"; // the second: how many seconds this program has used the processor, for when the game is timed
        private static List<One> _now = new List<One>(), _last = new List<One>();
        private static List<One> _bars = new List<One>(), _were = new List<One>();
        private static List<(Rect2 Box, bool Face)> _free = new List<(Rect2, bool)>();
        private static ulong _frame = ulong.MaxValue;

        private static void Turn()
        {
            ulong frame = Engine.GetProcessFrames();
            if (frame == _frame) return;
            if (_frame == ulong.MaxValue)
            {
                Engine.Singleton.SetMeta(Meta, Callable.From<Image, string>(Look));
                Engine.Singleton.SetMeta(Worked, Callable.From(() => System.Diagnostics.Process.GetCurrentProcess().TotalProcessorTime.TotalSeconds));
            }
            (_now, _last, _bars, _were) = (_last, _now, _were, _bars);
            _now.Clear(); _bars.Clear(); _free.Clear();
            _frame = frame;
        }

        /// <summary>Words, as they are drawn. size: as high as they are in the units of stage.</summary>
        public static void Word(Transform2D stage, string words, float x, float y, float size, Color color, float lies, bool screen)
        {
            Turn();
            if (!words.Any(char.IsLetterOrDigit)) return;
            float wide = Game.Runtime.Words.Wide(words, size);
            _now.Add(new One { Words = words, Box = stage * new Rect2(x - wide * lies, y - size * 0.72f, wide, size * 0.76f), Color = color, Size = size * stage.Scale.Y, Order = _now.Count, Screen = screen });
        }

        /// <summary>A board, a trough, what is full.</summary>
        public static void Board(Transform2D stage, Rect2 box, Color color)
        {
            Turn();
            _now.Add(new One { Box = stage * box, Color = color, Order = _now.Count, Screen = true });
        }

        /// <summary>A bar, its trough, or a dial, which says its name.</summary>
        public static void Bar(Transform2D stage, Rect2 box, Color color, string name = null)
        {
            Turn();
            _bars.Add(new One { Words = name, Box = stage * box, Color = color, Order = _now.Count });
        }

        /// <summary>A face, or what Words.Clear keeps free.</summary>
        public static void Free(Transform2D stage, Rect2 box, bool face) { Turn(); _free.Add((stage * box, face)); }

        private static float Light(byte c) { float v = c / 255f; return v <= 0.04045f ? v / 12.92f : Mathf.Pow((v + 0.055f) / 1.055f, 2.4f); }
        private static float Apart(float a, float b) { return (Mathf.Max(a, b) + 0.05f) / (Mathf.Min(a, b) + 0.05f); }

        /// <summary>A picture of the last frame, looked at.</summary>
        private static string Look(Image picture)
        {
            List<string> said = new List<string>();
            if (Engine.GetProcessFrames() - _frame > 1) return ""; // nothing of it was drawn then
            using Image copy = (Image)picture.Duplicate();
            copy.Convert(Image.Format.Rgb8);
            byte[] pixels = copy.GetData();
            int wide = copy.GetWidth(), high = copy.GetHeight();
            float scale = Mathf.Min(wide / 960f, high / 540f);
            float[] light = Enumerable.Range(0, 256).Select(c => Light((byte)c)).ToArray();
            float At(int x, int y) { int i = 3 * (y * wide + x); return 0.2126f * light[pixels[i]] + 0.7152f * light[pixels[i + 1]] + 0.0722f * light[pixels[i + 2]]; }
            string Where(Rect2 box)
            {
                Vector2 at = box.GetCenter() / new Vector2(wide, high);
                return (at.X < 0.34f ? "left" : at.X > 0.66f ? "right" : "middle") + (at.Y < 0.34f ? " above" : at.Y > 0.66f ? " below" : "");
            }
            void Say(string kind, string what, float number, Rect2 box) { said.Add(string.Join("|", kind, what.Replace('|', ' ').Replace('\n', ' '), number.ToString("0.0", System.Globalization.CultureInfo.InvariantCulture), Where(box))); }

            List<One> words = _now.Where(one => one.Words != null && one.Color.A >= 0.55f && !Goes(one)).ToList(), boards = _now.Where(one => one.Words == null && one.Color.A >= 0.3f).ToList();
            Rect2 window = new Rect2(0f, 0f, wide, high);
            foreach (One one in words)
            {
                if (!window.Intersects(one.Box)) continue;
                One? over = boards.Where(board => board.Order > one.Order && board.Color.A > 0.5f && Share(one.Box, board.Box) > 0.1f).Select(board => (One?)board).FirstOrDefault();
                float away = Mathf.Max(Mathf.Max(-one.Box.Position.X, one.Box.End.X - wide), Mathf.Max(-one.Box.Position.Y, one.Box.End.Y - high)) / scale;
                if (one.Size / scale < Least) Say("small", one.Words, one.Size / scale, one.Box);
                if (one.Screen && away > 2f) Say("edge", one.Words, away, one.Box);
                else if (over is One it) Say("under", one.Words + "\u0001" + Name(it), 0f, one.Box);
                else if (one.Screen || one.Size / scale >= Least)
                {
                    float needs = one.Size / scale >= Large ? Less : Plain, has = Read(one);
                    if (has < needs) Say(needs == Plain ? "dim" : "dim large", one.Words, has, one.Box);
                }
            }
            for (int i = 0; i < words.Count; i++)
                for (int k = 0; k < i; k++)
                {
                    Rect2 both = words[i].Box.Intersection(words[k].Box);
                    if (both.Size.X > 3f * scale && both.Size.Y > 3f * scale && words[i].Words != words[k].Words) Say("over", words[i].Words + "\u0001" + words[k].Words, 0f, both);
                }
            foreach (One board in boards) // one that lies over half of a word, and not under all of it: the end of a hint hangs out of it
            {
                float tall = board.Box.Size.Y / scale;
                if (tall < 5f || tall > 26f || words.Any(one => Share(one.Box, board.Box) > 0.5f)) continue;
                One? trough = boards.Where(one => one.Order < board.Order && one.Box.Grow(2f * scale).Encloses(board.Box) && one.Box.Size.Y - board.Box.Size.Y < 14f * scale
                    && one.Box.Size.X > board.Box.Size.X + 8f * scale && !words.Any(word => Share(word.Box, one.Box) > 0.5f)).OrderBy(one => one.Box.Area).Select(one => (One?)one).FirstOrDefault();
                if (trough is not One its) continue;
                bool right = its.Box.End.X - board.Box.End.X > board.Box.Position.X - its.Box.Position.X; // on which side it is empty
                float full = Middle(new Rect2(board.Box.Position, board.Box.Size)), empty = Middle(right ? new Rect2(board.Box.End.X + 3f, its.Box.Position.Y, its.Box.End.X - board.Box.End.X - 6f, its.Box.Size.Y)
                    : new Rect2(its.Box.Position.X + 3f, its.Box.Position.Y, board.Box.Position.X - its.Box.Position.X - 6f, its.Box.Size.Y));
                if (full >= 0f && empty >= 0f && Apart(full, empty) < Less) Say("bar", Near(its.Box), Apart(full, empty), its.Box);
            }
            List<One> bars = _bars.Where(one => one.Color.A >= 0.55f && !_were.Any(was => was.Box == one.Box && Mathf.Abs(was.Color.A - one.Color.A) > 0.01f)).ToList();
            foreach (One bar in bars)
            {
                string its = bar.Words ?? words.Where(one => one.Order < bar.Order && Away(one, bar.Box) < 40f * scale).Select(one => one.Words).LastOrDefault() ?? Near(bar.Box);
                float away = Mathf.Max(Mathf.Max(-bar.Box.Position.X, bar.Box.End.X - wide), Mathf.Max(-bar.Box.Position.Y, bar.Box.End.Y - high)) / scale, size = bar.Box.Size.X / scale;
                if (away > 2f && window.Intersects(bar.Box)) Say("edge bar", its, away, bar.Box);
                bool whole = !bars.Any(one => one.Order < bar.Order && one.Box.Grow(2f * scale).Encloses(bar.Box)) && !words.Any(one => bar.Box.Grow(2f * scale).Encloses(one.Box)); // neither what is full nor a board
                if (size < 40f && (bar.Words != null || whole && bar.Box.Size.Y > 5f * scale)) Say("small bar", its, size, bar.Box);
                One? over = boards.Where(board => board.Order >= bar.Order && board.Color.A > 0.5f && !bar.Box.Grow(3f * scale).Encloses(board.Box) && Share(bar.Box, board.Box) > 0.1f).Select(board => (One?)board).FirstOrDefault();
                if (over is One it) Say("under bar", its + "\u0001" + Name(it), 0f, bar.Box);
            }
            bool Ends(One one) { return boards.Any(board => board.Box.Size.Y > 200f * scale && board.Box.Grow(2f).Encloses(one.Box)); } // the panel at the end: the round is over, and it may lie over everybody
            foreach ((Rect2 free, bool face) in _free.Distinct())
                foreach (One one in words.Where(one => one.Screen && Share(free, one.Box) > 0.12f).Concat(boards.Where(board => board.Color.A > 0.5f && board.Box.Size.Y > 14f * scale && Share(free, board.Box) > (face ? 0.3f : 0.15f))).Where(one => !face || !Ends(one)).Take(1))
                    Say(face ? "face" : "free", one.Words ?? Name(one), 0f, free);
            return string.Join("\n", said);

            // Comes or goes just now, or grows: nobody is to read it yet
            bool Goes(One one)
            {
                IEnumerable<One> same = _last.Where(was => was.Words == one.Words && was.Screen == one.Screen);
                return same.Any() && !same.Any(was => Mathf.Abs(was.Color.A - one.Color.A) < 0.01f && Mathf.Abs(was.Size - one.Size) < 0.5f);
            }

            string Name(One board) { string on = words.Where(one => one.Order > board.Order && board.Box.Grow(2f).Encloses(one.Box)).Select(one => one.Words).FirstOrDefault(); return on ?? ""; }
            string Near(Rect2 box)
            {
                return words.Where(one => Away(one, box) < 40f * scale).OrderBy(one => Away(one, box)).Select(one => one.Words).FirstOrDefault() ?? "";
            }

            float Away(One one, Rect2 box)
            {
                Vector2 gap = (one.Box.GetCenter() - box.GetCenter()).Abs() - (one.Box.Size + box.Size) * 0.5f;
                return Mathf.Max(0f, gap.X) + Mathf.Max(0f, gap.Y);
            }

            // How light the middle one of the pixels along the middle of a box is; -1: it is too small
            float Middle(Rect2 box)
            {
                List<float> all = new List<float>();
                for (int row = 1; row <= 3; row++)
                    for (int x = Mathf.Max(0, (int)box.Position.X + 1); x < Mathf.Min(wide, (int)box.End.X - 1); x++)
                    {
                        int y = (int)(box.Position.Y + box.Size.Y * (0.35f + 0.15f * row));
                        if (y >= 0 && y < high) all.Add(At(x, y));
                    }
                if (all.Count < 4) return -1f;
                all.Sort();
                return all[all.Count / 2];
            }

            // How far the letters are apart from what is right beside them, where a quarter of them has it worst
            float Read(One one)
            {
                int left = Mathf.Max(0, (int)one.Box.Position.X - 2), right = Mathf.Min(wide - 1, (int)one.Box.End.X + 2), top = Mathf.Max(0, (int)one.Box.Position.Y - 2), foot = Mathf.Min(high - 1, (int)one.Box.End.Y + 2);
                if (right - left < 4 || foot - top < 4) return 99f;
                int reach = Mathf.Clamp(Mathf.RoundToInt(one.Size * 0.15f), 3, 7);
                int r = one.Color.R8, g = one.Color.G8, b = one.Color.B8, all = (right - left + 1) * (foot - top + 1), many = 0;
                int close = one.Color.A > 0.97f ? 30 : 30 + (int)(150f * (1f - one.Color.A));
                bool[] ink = new bool[all];
                float sum = 0f;
                for (int y = top; y <= foot; y++)
                    for (int x = left; x <= right; x++)
                    {
                        int i = 3 * (y * wide + x);
                        if (Math.Abs(pixels[i] - r) > close || Math.Abs(pixels[i + 1] - g) > close || Math.Abs(pixels[i + 2] - b) > close) continue;
                        ink[(y - top) * (right - left + 1) + x - left] = true;
                        sum += At(x, y); many++;
                    }
                if (many < all * 0.03f) return one.Screen ? 1f : 99f; // in the world a night or a lamp gives it another colour
                if (many > all * 0.6f) return 1f;
                float its = sum / many;
                List<float> beside = new List<float>();
                for (int y = top; y <= foot; y++)
                    for (int x = left; x <= right; x++)
                    {
                        if (!ink[(y - top) * (right - left + 1) + x - left]) continue;
                        foreach ((int dx, int dy) in new[] { (1, 0), (-1, 0), (0, 1), (0, -1) })
                        {
                            float best = 0f;
                            int far = 1;
                            for (; far <= reach; far++) // the edge of a letter is soft, so what is beside it begins a pixel or two further on
                            {
                                int px = x + dx * far, py = y + dy * far;
                                if (px < left || px > right || py < top || py > foot || ink[(py - top) * (right - left + 1) + px - left]) break;
                                best = Mathf.Max(best, Apart(its, At(px, py)));
                            }
                            if (far > reach) beside.Add(best);
                        }
                    }
                if (beside.Count < 8) return 1f;
                beside.Sort();
                return beside[beside.Count / 4];
            }
        }

        /// <summary>How much of the first box lies in the second, 0 to 1.</summary>
        private static float Share(Rect2 of, Rect2 on) { return of.Intersection(on).Area / Mathf.Max(1f, of.Area); }
    }
}
