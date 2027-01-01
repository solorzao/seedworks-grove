// How full, how far, how hot, and who that is: bars, strips, dials and names over heads, each one line in Write, readable over every picture.
//   Words.Bar("Fire", g.Heat / 1000f, 34f, 112f, from: 0.35f, to: 0.85f);              it glides to its value; between from and to it is good, and red elsewhere
//   Words.Strip(g.At / (float)g.Long, Stops);                                          static readonly (string, float)[] Stops = { ("Vineyard", 0f), ("Forest", 0.4f), ("Sea", 1f) };
//   Words.Dial("Steam", g.Steam / 1000f, 880f, 470f, number: "7 bar", from: 0.2f);     a round one with a needle. x and y are its middle
//   Words.Name("Lise", OnPicture(head), near: true);                                   in each frame for everybody who is there: it comes and goes by itself as near is true or not
// In three dimensions a name is one line in Begin, _lise.Called = "Lise"; and the same dials hang on a wall: Gauge.cs.
// The colours are those of Words: what is full stands out from its trough by itself, whatever Board, Ink and Gold are.
//
// All that is laid over the picture knows of the rest. Who has to make room: a Line for numbers, bars and words; the bubble of Dots.Key for these and for a
// Line; names for all of them and for each other. None of the three lies over a face. Numbers, bars and dials fade while a talk or the panel at the end lies there.

using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Words
    {
        private sealed class Glides { public float At, Speed; public int Tick; } // what comes to its value by itself
        private sealed class Called { public Vector2 Head; public float Shown; public bool Near, Speaks, Full; public int Tick, Id; } // Full: there is no room for it
        private static readonly Color Red = new Color("ff5a3c");
        private readonly Dictionary<(string, int, int), Glides> _glides = new Dictionary<(string, int, int), Glides>();
        private readonly Dictionary<string, Called> _names = new Dictionary<string, Called>();
        private readonly StyleBoxFlat _plain = new StyleBoxFlat { AntiAliasing = true, CornerDetail = 10 };

        /// <summary>How far two colours are apart for the eye, 1 to 21: words need 4.5, and what is full against its trough 3.</summary>
        internal static float Apart(Color a, Color b)
        {
            float x = a.SrgbToLinear().Luminance + 0.05f, y = b.SrgbToLinear().Luminance + 0.05f;
            return Mathf.Max(x, y) / Mathf.Min(x, y);
        }

        /// <summary>This colour, only as much lighter or darker as it takes to be so far apart from what lies behind it.</summary>
        internal static Color Seen(Color color, Color on, float apart = 3.6f)
        {
            Color to = Apart(Colors.White, on) > Apart(Colors.Black, on) ? Colors.White : Colors.Black, made = color;
            for (int i = 1; i <= 20 && Apart(made, on) < apart; i++) made = color.Lerp(to, i / 20f);
            return made;
        }

        private Color Trough { get { return Apart(Board, Colors.Black) < 5f ? new Color(Board.Darkened(0.5f), 1f) : new Color(Board.Lerp(Ink, 0.18f), 1f); } }
        private static bool Good(float full, float from, float to) { return full >= from - 0.001f && full <= to + 0.001f; }

        private float Glide(string word, float x, float y, float to, bool swings = false)
        {
            if (_glides.Count > 60) _glides.Clear();
            bool there = _glides.TryGetValue((word, (int)x, (int)y), out Glides one) && Tick - one.Tick < 30 && !Ease.Now;
            if (one == null) _glides[(word, (int)x, (int)y)] = one = new Glides();
            if (!there) (one.At, one.Speed) = (to, 0f);
            for (int i = one.Tick; i < Tick && there; i++)
                if (swings) { one.Speed = (one.Speed + (to - one.At) * 0.05f) * 0.78f; one.At += one.Speed; } // a needle goes a little too far and comes back
                else one.At += (to - one.At) * 0.12f;
            one.Tick = Tick;
            return one.At;
        }

        /// <summary>How full something is (0 to 1), on a small board with its word. x is its left edge (lies 0), its middle (0.5) or its right one (1), and y its
        /// middle: below a Number at y it stands well at y + 80. Between from and to it is good, which a line below it shows; elsewhere it is red.</summary>
        public void Bar(string word, float full, float x, float y, float wide = 170f, float lies = 0f, float from = 0f, float to = 1f, Color? color = null)
        {
            const float High = 13f;
            Rect2 box = new Rect2(x - wide * lies - 16f, y - 19f, wide + 32f, 38f);
            full = Mathf.Clamp(Glide(word, x, y, full), 0f, 1f);
            float show = After * Yields(box), begins = word == "" ? 0f : Wide(word, 18f) + 12f;
            Stands(box);
            if (show <= 0.01f) return;
            bool good = Good(full, from, to), marked = from > 0f || to < 1f;
            Color trough = Trough, its = Seen(good ? color ?? Gold : Red, trough);
            Rounded(box, 19f, show);
            if (word != "") Say(word, box.Position.X + 16f, y + 6f, 18f, new Color(Ink, show), 0f, false);
            Rect2 all = new Rect2(box.Position.X + 16f + begins, y - High * 0.5f - (marked ? 2.5f : 0f), wide - begins, High);
            Full(all, full, its, trough, show);
            if (marked) Pill(new Rect2(all.Position.X + all.Size.X * from, all.End.Y + 4f, all.Size.X * (to - from), 3f), 1.5f, new Color(Seen(color ?? Gold, Board), show));
        }

        /// <summary>What is full, in its trough.</summary>
        private void Full(Rect2 all, float full, Color color, Color trough, float show)
        {
            float high = all.Size.Y;
            Pill(all.Grow(1.5f), high * 0.5f + 1.5f, new Color(Ink, 0.3f * show));
            Pill(all, high * 0.5f, new Color(trough, show));
            if (full <= 0.004f) return;
            Rect2 part = new Rect2(all.Position, Mathf.Max(high, all.Size.X * full), high);
            Pill(part, high * 0.5f, new Color(color, show));
            if (part.Size.X > high) Pill(new Rect2(part.Position + new Vector2(high * 0.4f, high * 0.2f), part.Size.X - high * 0.8f, high * 0.2f), high * 0.1f, new Color(1f, 1f, 1f, 0.35f * show));
        }

        /// <summary>A way from its beginning (0) to its end (1), the places on it, and where one is. y is its middle. Of names that do not fit beside each other the
        /// next place comes first, then the last one, then the others.</summary>
        public void Strip(float at, (string Name, float At)[] places, float x = 480f, float y = 40f, float wide = 420f)
        {
            Rect2 box = new Rect2(x - wide * 0.5f - 34f, y - 26f, wide + 68f, 52f);
            at = Mathf.Clamp(Glide("way", x, y, at), 0f, 1f);
            float show = After * Yields(box), left = x - wide * 0.5f, line = y - 8f;
            Stands(box);
            if (show <= 0.01f) return;
            Color trough = Trough, its = Seen(Gold, trough);
            Rounded(box, 22f, show);
            Full(new Rect2(left, line - 3.5f, wide, 7f), at, its, trough, show);
            int next = places.Length - 1;
            for (int i = places.Length - 1; i >= 0; i--) if (places[i].At > at + 0.005f) next = i;
            _rooms.Clear();
            for (int turn = 0; turn < places.Length + 2; turn++)
            {
                int i = turn == 0 ? next : turn == 1 ? places.Length - 1 : turn - 2;
                if (turn == 1 && i == next || turn > 1 && (i == next || i == places.Length - 1)) continue;
                (string name, float there) = places[i];
                float px = left + wide * there, half = Wide(name, 15f) * 0.5f;
                bool been = there <= at + 0.005f;
                Dot(new Vector2(px, line), 7f, new Color(been ? its : Ink, show));
                if (!been) Dot(new Vector2(px, line), 4.5f, new Color(trough, show));
                Rect2 room = new Rect2(Mathf.Clamp(px - half, box.Position.X + 12f, box.End.X - 12f - 2f * half), y, 2f * half, 20f);
                bool fits = true;
                foreach (Rect2 other in _rooms) fits &= !other.Grow(5f).Intersects(room);
                if (!fits) continue;
                _rooms.Add(room);
                Say(name, room.Position.X, y + 18f, 15f, new Color(i == next ? Seen(Gold, Board, 5.5f) : Ink, show), 0f, false);
            }
            Dot(new Vector2(left + wide * at, line), 11f, new Color(Ink, show));
            Dot(new Vector2(left + wide * at, line), 8f, new Color(Seen(Gold, Ink, 2f), show));
        }
        private readonly List<Rect2> _rooms = new List<Rect2>();

        /// <summary>A round dial with a needle, 0 to 1, its word, and a number when it has one. Between from and to it is good; elsewhere the needle is red.</summary>
        public void Dial(string word, float full, float x, float y, string number = "", float from = 0f, float to = 1f, float size = 46f)
        {
            Rect2 box = new Rect2(x - size - 8f, y - size - 8f, 2f * size + 16f, 2f * size + 16f);
            full = Mathf.Clamp(Glide(word, x, y, Mathf.Clamp(full, 0f, 1f), true), -0.02f, 1.02f);
            float show = After * Yields(box);
            Stands(box);
            if (show <= 0.01f) return;
            Color face = Trough, its = Seen(Gold, face), needle = Seen(Good(full, from, to) ? Ink : Red, face, 4.5f);
            Rounded(box, size + 8f, show);
            float seen = show * Loud;
            Vector2 at = new Vector2(x, y);
            Dot(at, size, new Color(face, show));
            float Turn(float part) { return Mathf.Pi * (0.75f + 1.5f * part); }
            if (from > 0f || to < 1f) _on.DrawArc(at, size - 5f, Turn(from), Turn(to), 32, new Color(its, seen), 5f, true);
            for (int i = 0; i <= 10; i++)
            {
                Vector2 way = Vector2.FromAngle(Turn(i / 10f));
                _on.DrawLine(at + way * (size - 3f), at + way * (size - (i % 5 == 0 ? 13f : 9f)), new Color(Ink, 0.85f * seen), i % 5 == 0 ? 2.5f : 1.5f, true);
            }
            Vector2 points = Vector2.FromAngle(Turn(full)), side = new Vector2(-points.Y, points.X) * size * 0.07f;
            _on.DrawColoredPolygon(new[] { at + points * (size - 11f), at + side - points * size * 0.2f, at - side - points * size * 0.2f }, new Color(needle, seen));
            _on.DrawPolyline(new[] { at + points * (size - 11f), at + side - points * size * 0.2f, at - side - points * size * 0.2f, at + points * (size - 11f) }, new Color(needle, seen), 1.2f, true);
            Dot(at, size * 0.13f, new Color(needle, show));
            if (number != "") Say(number, x, y + size * 0.52f, 15f, new Color(Ink, show), 0.5f, false);
            float half = Wide(word, 15f) * 0.5f;
            Rect2 below = new Rect2(x - half - 10f, y + size - 7f, 2f * half + 20f, 22f);
            Rounded(below, 11f, show);
            Pill(below, 11f, new Color(Board, show)); // the dial does not shine through
            Say(word, x, y + size + 9f, 15f, new Color(Ink, show), 0.5f, false);
        }

        private void Dot(Vector2 at, float size, Color color)
        {
            Screen.Place(Vector2.Zero);
            color.A *= Loud;
            _on.DrawCircle(at, size, color, true, -1f, true);
        }

        private void Pill(Rect2 box, float round, Color color)
        {
            color.A *= Loud;
            _plain.BgColor = color;
            _plain.SetCornerRadiusAll(Mathf.CeilToInt(Mathf.Min(round, 0.5f * Mathf.Min(box.Size.X, box.Size.Y))));
            Screen.Place(Vector2.Zero);
            _on.DrawStyleBox(_plain, box);
        }

        /// <summary>In Paint or Write, in each frame, for everybody who has a name: it is small, over this place on the picture, where their hair ends, and slides beside
        /// it when something is there. near: whether it is to be seen; it comes and goes softly. speaks: in gold. face: how far it is from there to their chin.</summary>
        public void Name(string name, Vector2 head, bool near = true, bool speaks = false, float face = 44f)
        {
            if (!_names.TryGetValue(name, out Called one)) _names[name] = one = new Called { Tick = Tick - 1, Id = -1000 - _names.Count };
            if (one.Tick < Tick - 20) one.Shown = 0f;
            (one.Head, one.Near, one.Speaks) = (head, near || speaks, speaks);
            one.Shown = Mathf.MoveToward(one.Shown, one.Near && !one.Full ? 1f : 0f, 0.07f * (Tick - one.Tick));
            one.Tick = Tick;
            Face(new Rect2(head + new Vector2(-0.45f * face, 2f), 0.9f * face, face));
        }

        /// <summary>Before Write: the boards lie above the names.</summary>
        internal void Names()
        {
            const float Size = 16f, High = 25f;
            foreach ((string name, Called one) in _names)
            {
                if (one.Tick != Tick || one.Shown <= 0f && !(one.Near && one.Full)) continue; // one without room goes on looking for it
                float wide = Wide(name, Size) + 22f;
                Vector2 at = new Vector2(Mathf.Clamp(one.Head.X, Edge + wide * 0.5f, Stage.W - Edge - wide * 0.5f), Mathf.Max(one.Head.Y - 5f, Edge + High));
                Rect2 box = new Rect2(at.X - wide * 0.5f, at.Y - High, wide, High);
                box.Position += Aside(one.Id, box, 3);
                one.Full = _lies[one.Id].Crowded;
                if (one.Shown <= 0f) continue;
                float show = Ease.Out(one.Shown);
                Rounded(box, High * 0.5f, show);
                Say(name, box.GetCenter().X, box.End.Y - 7.5f, Size, new Color(one.Speaks ? Seen(Gold, Board, 5.5f) : Ink, show), 0.5f, false);
            }
        }

        // ---- who makes room for whom ----

        /// <summary>A board: where it is when nothing is in its way, and how far beside that it is now. Rank: the higher makes room for the lower.</summary>
        private sealed class Lies { public Rect2 Wanted; public Vector2 Off, To; public int Tick, Rank, Since; public bool Crowded; public Rect2 Box { get { return new Rect2(Wanted.Position + Off, Wanted.Size); } } }
        private readonly Dictionary<int, Lies> _lies = new Dictionary<int, Lies>();
        // What stands still, and the faces: those of this frame and of the one before, so that the order in which a view draws does not matter
        private List<Rect2> _stands = new List<Rect2>(), _stood = new List<Rect2>(), _faces = new List<Rect2>(), _faced = new List<Rect2>();
        private readonly List<(Rect2 Box, float Gap)> _ways = new List<(Rect2, float)>();
        private readonly List<float> _up = new List<float>(), _aside = new List<float>();
        private int _came;

        internal void Begin()
        {
            (_stands, _stood) = (_stood, _stands); _stands.Clear();
            (_faces, _faced) = (_faced, _faces); _faces.Clear();
        }

        /// <summary>A face, here on the picture (960 x 540), in each frame: no name, hint or bubble of a key lies over it. Name says it of its own.</summary>
        public void Face(Rect2 box) { _faces.Add(box); }

        /// <summary>Something that stays where it is. What lies within a board belongs to that.</summary>
        private void Stands(Rect2 box)
        {
            foreach (Rect2 one in _stands) if (one.Grow(2f).Encloses(box)) return;
            foreach (Lies one in _lies.Values) if (one.Tick == Tick && one.Box.Grow(32f).Encloses(box)) return;
            _stands.Add(box);
        }

        /// <summary>How much is seen of what stands still while a talk or the panel at the end lies over it.</summary>
        private float Yields(Rect2 box)
        {
            bool under = false;
            foreach (Lies one in _lies.Values) under |= one.Rank == 0 && one.Tick >= Tick - 1 && one.Box.Intersects(box);
            return 1f - Mathf.Clamp(Glide("under", box.Position.X, box.Position.Y, under ? 1.1f : -0.1f), 0f, 1f);
        }

        /// <summary>How far beside its place a board lies now. id: the same for the same board.</summary>
        internal Vector2 Aside(int id, Rect2 wanted, int rank = 0)
        {
            if (_cleared < Tick) _clear.Clear();
            bool there = _lies.TryGetValue(id, out Lies one) && one.Tick >= Tick - 8;
            if (!there && _lies.Count > 60) _lies.Clear(); // of all that ever stood there
            if (!there) _lies[id] = one = new Lies { Rank = rank, Since = ++_came };
            bool still = there && one.Tick == Tick && one.Wanted == wanted;
            one.Wanted = wanted;
            if (!still) one.To = Free(one);
            if (!there) one.Off = one.To;
            else if (rank == 3) one.Off += ((one.To - one.Off) * (1f - Mathf.Pow(0.8f, Tick - one.Tick))).LimitLength(10f * (Tick - one.Tick)); // quickly past each other, and no jump
            else one.Off = one.To + (one.Off - one.To) * Mathf.Pow(0.88f, Tick - one.Tick);
            if ((one.Off - one.To).LengthSquared() < 0.01f) one.Off = one.To;
            one.Tick = Tick;
            return one.Off;
        }

        /// <summary>The shortest way to where it covers nothing that counts, and no other board: up or down, and only then to the side.</summary>
        private Vector2 Free(Lies one)
        {
            Rect2 box = one.Wanted;
            bool name = one.Rank == 3;
            _ways.Clear();
            foreach (Rect2 what in _clear) _ways.Add((what, Gap));
            int counts = _ways.Count;
            foreach (Lies other in _lies.Values)
                if (other != one && other.Tick >= Tick - 8 && !(other.Rank == 3 && other.Crowded) && (other.Rank < one.Rank || other.Rank == one.Rank && other.Since < one.Since))
                    _ways.Add((new Rect2(other.Wanted.Position + other.To, other.Wanted.Size), name ? 3f : 6f));
            if (one.Rank > 0)
            {
                foreach (List<Rect2> all in new[] { _stands, _stood }) foreach (Rect2 what in all) if (!what.Grow(2f).Encloses(box) && !Own(what)) _ways.Add((what, 6f));
                foreach (List<Rect2> all in new[] { _faces, _faced }) foreach (Rect2 what in all) _ways.Add((what, 2f));
            }
            bool Own(Rect2 what) { foreach (Lies lie in _lies.Values) if (lie.Tick >= Tick - 8 && lie.Box.Grow(32f).Encloses(what)) return true; return false; } // it belongs to a board that is in the list already
            bool Covers(Vector2 off, bool wide)
            {
                Rect2 at = new Rect2(box.Position + off, box.Size);
                for (int i = 0; i < _ways.Count; i++)
                    if (_ways[i].Box.Grow(!wide ? 0f : i < counts ? 2f * Gap : 2f * _ways[i].Gap).Intersects(at)) return true;
                return false;
            }
            one.Crowded = false;
            if (!Covers(Vector2.Zero, one.To != Vector2.Zero)) return Vector2.Zero; // what moves at its edge does not let it jump to and fro
            _up.Clear(); _aside.Clear();
            _up.AddRange(new[] { 0f, Edge - box.Position.Y, Stage.H - Edge - box.End.Y });
            _aside.AddRange(new[] { 0f, Edge - box.Position.X, Stage.W - Edge - box.End.X });
            float far = name ? 64f : 2000f; // a name further away would be somebody else's
            for (int i = 0; i < _ways.Count; i++)
            {
                (Rect2 what, float gap) = _ways[i];
                if (!what.Grow(far).Intersects(box)) continue;
                _up.Add(what.Position.Y - gap - box.End.Y); _up.Add(what.End.Y + gap - box.Position.Y);
                if (i < counts || one.Rank > 1) { _aside.Add(what.Position.X - gap - box.End.X); _aside.Add(what.End.X + gap - box.Position.X); }
            }
            (float Costs, Vector2 Off) best = (float.MaxValue, Vector2.Zero);
            foreach (float x in _aside)
                foreach (float y in _up)
                {
                    Vector2 off = new Vector2(x, y);
                    Rect2 at = new Rect2(box.Position + off, box.Size);
                    if (name && (Mathf.Abs(x) > far || y < -far || y > 4f)) continue;
                    if (at.Position.X < Mathf.Min(Edge, box.Position.X) - 0.1f || at.End.X > Mathf.Max(Stage.W - Edge, box.End.X) + 0.1f || at.Position.Y < Edge - 0.1f || at.End.Y > Stage.H - Edge + 0.1f) continue;
                    float costs = (name ? 1.2f : 2f) * Mathf.Abs(x) + Mathf.Abs(y) - (off.DistanceTo(one.To) < 40f ? 30f : 0f); // where it has gone it stays, when it can
                    for (int i = 0; i < _ways.Count && costs < best.Costs; i++)
                        if (i < counts) costs += 100f * _ways[i].Box.Intersection(at).Area;
                        else if (_ways[i].Box.Intersects(at)) costs += 3000f;
                    if (costs < best.Costs) best = (costs, off);
                }
            one.Crowded = best.Costs > 2900f;
            return name && one.Crowded ? one.To : best.Off;
        }
    }
}
