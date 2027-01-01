// A line around each drawing of Assets/Art, for a style that is drawn with ink (Style.Outline). It is made once, together with the drawing's picture,
// and lies behind it. What is stout gets a thick one and what is thin a thin one, so a flake of snow has none. Without a line stay, too:
//   what is half clear or fades away, such as mist, a glow, or the shine of a lamp on one side of a figure
//   what goes on beyond its own picture, such as hills, a wood or a fence, and what is wider than half the screen: a place, and no figure
//   what is dark at its edge already, such as a mill far away, or was drawn with a line of its own
// A figure made of several drawings (fox-tail, fox-leg, fox-body: the same first word, drawn one after the other) has one line around all of them.

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    internal sealed class Rim
    {
        private const float Backdrop = 480f, Least = 0.7f; // units of the picture
        private const int Ahead = 12; // so many drawings may have come or gone since the frame before

        internal struct Part
        {
            public string Name;
            public Transform2D At;
            public float Seen;
            public Rect2 Whole; // the figure, as far as it was drawn
            public int First; // where it began
            public bool Place; // or one of many things, and not a part of any other
        }

        private List<Part> _now = new List<Part>(), _before = new List<Part>();
        private readonly List<Part> _lines = new List<Part>();
        private int _read, _laid;

        /// <summary>First in each frame.</summary>
        internal void Begin()
        {
            (_now, _before) = (_before, _now);
            _now.Clear();
            _read = 0;
            _laid = -1;
        }

        /// <summary>The lines that come before this drawing. The first one of a figure brings those of all the others, where they stood to it a frame
        /// ago, or one would see where a leg is put on. place: it is no figure. alone: and it is not a part of one.</summary>
        internal List<Part> Behind(string name, Transform2D at, Rect2 box, float seen, bool place, bool alone)
        {
            _lines.Clear();
            Part its = new Part { Name = name, At = at, Seen = seen, Whole = at * box, First = _now.Count, Place = place || alone };
            bool on = false;
            if (_now.Count > 0 && !its.Place && !_now[^1].Place)
            {
                Part last = _now[^1];
                on = _now[last.First].Name != name && Word(last.Name).SequenceEqual(Word(name)) && last.Whole.Intersects(its.Whole);
                if (on) (its.First, its.Whole) = (last.First, last.Whole.Merge(its.Whole));
            }
            _now.Add(its);

            int was = _read, end = Math.Min(_before.Count, _read + Ahead);
            while (was < end && _before[was].Name != name) was++;
            bool known = was < end;
            if (known) _read = was + 1;
            if (!on || !known || was > _laid) _lines.Add(its);
            if (on || !known) return _lines;
            Vector2 moved = at.Origin - _before[was].At.Origin;
            for (_laid = was; _laid + 1 < _before.Count && _before[_laid + 1].First == _before[was].First;)
            {
                Part next = _before[++_laid];
                next.At.Origin += moved;
                _lines.Add(next);
            }
            return _lines;
        }

        private static ReadOnlySpan<char> Word(string name)
        {
            int end = name.IndexOf('-');
            return end < 0 ? name : name.AsSpan(0, end);
        }

        /// <summary>The line of one drawing, white, to be drawn in the colour of the ink, or null. size: how large it is. around: where it reaches.</summary>
        internal static Image Of(Image image, Rect2 box, float size, float most, out Rect2 around, out bool place)
        {
            around = box;
            place = Mathf.Max(box.Size.X, box.Size.Y) * size > Backdrop;
            if (place) return null;
            image.Convert(Image.Format.Rgba8);
            int wide = image.GetWidth(), high = image.GetHeight();
            byte[] from = image.GetData();
            List<int> edge = Edge(from, wide, high, out float stout, out place);
            float pixels = wide / (box.Size.X * size), line = Mathf.Min(most, 0.2f * stout / pixels);
            if (line < Least) return null;

            line *= pixels;
            int room = Mathf.CeilToInt(line + 1.3f), w = wide + 2 * room, h = high + 2 * room;
            byte[] to = new byte[2 * w * h];
            List<(int By, byte Much)> dot = new List<(int, byte)>();
            for (int y = -room; y <= room; y++)
                for (int x = -room; x <= room; x++)
                {
                    float much = Mathf.Min(1f, line + 1.3f - Mathf.Sqrt(x * x + y * y)); // the last solid point lies a little inside the edge
                    if (much > 0f) dot.Add((2 * (y * w + x) + 1, (byte)(255f * much)));
                }
            foreach (int i in edge)
            {
                int at = 2 * ((i / wide + room) * w + i % wide + room);
                foreach ((int by, byte much) in dot) if (to[at + by] < much) to[at + by] = much;
            }
            for (int i = 0; i < w * h; i++) to[2 * i] = 255;
            for (int i = 0; i < wide * high; i++)
                if (from[4 * i + 3] >= Solid) to[2 * ((i / wide + room) * w + i % wide + room) + 1] = 0; // else it shows when the drawing fades away
            Vector2 one = box.Size / new Vector2(wide, high);
            around = new Rect2(box.Position - one * room, one * new Vector2(w, h));
            return Image.CreateFromData(w, h, false, Image.Format.La8, to);
        }

        private const int Solid = 230, Half = 128; // of 255

        /// <summary>The solid points with nothing beside them, and how stout it all is, in pixels: not at all, if it wants no line.</summary>
        private static List<int> Edge(byte[] from, int wide, int high, out float stout, out bool on)
        {
            List<int> edge = new List<int>();
            int area = 0, turns = 0, left = 0, right = 0, top = 0, low = 0, dark = 0;
            bool Clear(int x, int y) { return x < 0 || y < 0 || x >= wide || y >= high || from[4 * (y * wide + x) + 3] < Half; }
            for (int i = 0; i < wide * high; i++)
            {
                if (from[4 * i + 3] < Half) continue;
                int x = i % wide, y = i / wide;
                area++;
                if (Clear(x - 1, y)) turns++;
                if (Clear(x + 1, y)) turns++;
                if (Clear(x, y - 1)) turns++;
                if (Clear(x, y + 1)) turns++;
                if (from[4 * i + 3] < Solid) continue;
                if (x == 0) left++;
                if (y == 0) top++;
                if (x == wide - 1) right++;
                if (y == high - 1) low++;
                if (!Clear(x - 2, y) && !Clear(x + 2, y) && !Clear(x, y - 2) && !Clear(x, y + 2)) continue;
                edge.Add(i);
                if (0.3f * from[4 * i] + 0.59f * from[4 * i + 1] + 0.11f * from[4 * i + 2] < 70f) dark++;
            }
            on = Mathf.Min(left, right) > 0.06f * high || Mathf.Min(top, low) > 0.06f * wide;
            stout = on || turns == 0 || dark > 0.7f * edge.Count ? 0f : 2f * area / (0.785f * turns); // how thick a line is, and of a ball the radius
            return edge;
        }
    }
}
