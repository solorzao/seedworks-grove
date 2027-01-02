// The outside of a house as real as it gets: walls with openings in them, and windows and doors that lie in those as deep as a hand is long. Only Style.Now.Real builds it, every other
// look lays both on a closed wall (Village.cs). HouseModel says where the openings are, for all looks the same, and Walled builds the rest:
//   List<Hole>[] holes = one list for each wall: the front, the right one, the back, the left one      holes[0].Add(new Hole(x, 0.52f, 0.37f, 2.3f, number, Hole.Door))
//   m.Wall(color, half, foot, high, top, holes[0])      a wall whose outside is at z = 0, from -half to half, with a gable when top is more than high

using System;
using System.Collections.Generic;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    /// <summary>An opening in a wall: its middle, half its width, its foot and its head. A door has an arch on top, and a round one is a small window under the roof.</summary>
    internal readonly struct Hole
    {
        internal const int Window = 0, Door = 1, Round = 2;
        internal const float Deep = 0.14f;
        internal readonly float At, Half, Foot, Head;
        internal readonly int Number, Is;

        internal Hole(float at, float half, float foot, float head, int number, int what = Window) { At = at; Half = half; Foot = foot; Head = head; Number = number; Is = what; }

        internal float Arch { get { return Is == Door ? 0.55f * Half : Is == Round ? Half : 0f; } } // so much of its height is the arch

        /// <summary>Its outline, from the left foot round to the left again, or one that lies so far inside of it. The foot of a door stays where it is.</summary>
        internal Vector2[] Line(float inside)
        {
            float half = Half - inside, foot = Is == Door ? Foot : Foot + inside, head = Head - inside, arch = Is == Window ? 0f : Mathf.Max(0.01f, Arch - inside * (Is == Round ? 1f : 0.55f));
            if (Is == Window) return new[] { new Vector2(At - half, foot), new Vector2(At + half, foot), new Vector2(At + half, head), new Vector2(At - half, head) };
            List<Vector2> all = new List<Vector2>();
            if (Is == Door) { all.Add(new Vector2(At - half, foot)); all.Add(new Vector2(At + half, foot)); }
            for (int i = 0, n = Is == Door ? 10 : 15; i <= n; i++) { float turn = Is == Door ? Mathf.Pi * i / 10f : Mathf.Tau * i / 16f; all.Add(new Vector2(At + half * Mathf.Cos(turn), head - arch + arch * Mathf.Sin(turn))); }
            return all.ToArray();
        }
    }

    public sealed partial class Model
    {
        /// <summary>A wall with openings. Its outside is at z = 0 and looks to +z, from x = -half to half, from foot to high, and in the middle to top when it has a gable. short_: so much is left
        /// out at both ends, for a corner that is not sharp. Around each opening go faces as deep as Hole.Deep. Where two pieces meet they share their corners, or light would shine through.</summary>
        internal void Wall(Color color, float half, float foot, float high, float top, List<Hole> holes, float short_ = 0.02f)
        {
            const float Same = 0.0005f;
            float Top(float x) { return Mathf.Lerp(top, high, Mathf.Abs(x) / half); }
            List<float> xs = new List<float> { -half + short_, half - short_ };
            if (top > high + Same) xs.Add(0f);
            foreach (Hole one in holes) { xs.Add(one.At - one.Half); xs.Add(one.At + one.Half); if (one.Is != Hole.Window) xs.Add(one.At); }
            xs.Sort();
            for (int i = xs.Count - 1; i > 0; i--) if (xs[i] - xs[i - 1] < Same) xs.RemoveAt(i);
            List<float>[] breaks = new List<float>[xs.Count];
            for (int i = 0; i < xs.Count; i++) breaks[i] = new List<float>();
            void Break(float x, float y) { int i = xs.FindIndex(one => Mathf.Abs(one - x) < 2f * Same); if (i >= 0) breaks[i].Add(y); }
            List<(int Column, float From, float To)> solid = new List<(int, float, float)>();
            for (int c = 0; c + 1 < xs.Count; c++)
            {
                float a = xs[c], b = xs[c + 1], from = foot;
                List<Hole> here = holes.FindAll(one => one.At - one.Half < a + Same && one.At + one.Half > b - Same);
                here.Sort((p, q) => p.Foot.CompareTo(q.Foot));
                foreach (Hole one in here) { if (one.Foot - from > Same) solid.Add((c, from, one.Foot)); from = one.Head; }
                solid.Add((c, from, float.MaxValue));
            }
            foreach ((int c, float from, float to) in solid) for (int side = 0; side < 2; side++) { breaks[c + side].Add(from); if (to < float.MaxValue) breaks[c + side].Add(to); }
            foreach (Hole one in holes) if (one.Is != Hole.Window) for (int side = -1; side <= 1; side += 2) Break(one.At + side * one.Half, one.Head - one.Arch);
            foreach (List<float> one in breaks) one.Sort();
            List<float> Rising(int i, float from, float to)
            {
                float end = Mathf.Min(to, Top(xs[i]));
                List<float> all = new List<float> { from };
                foreach (float y in breaks[i]) if (y > all[^1] + Same && y < end - Same) all.Add(y);
                all.Add(end);
                return all;
            }
            foreach ((int c, float from, float to) in solid)
            {
                List<float> left = Rising(c, from, to), right = Rising(c + 1, from, to);
                int first = _points.Count, other = first + left.Count;
                foreach (float y in left) Point(new Vector3(xs[c], y, 0f), Vector3.Back, color);
                foreach (float y in right) Point(new Vector3(xs[c + 1], y, 0f), Vector3.Back, color);
                for (int i = 0, j = 0; i + 1 < left.Count || j + 1 < right.Count;)
                    if (j + 1 == right.Count || i + 1 < left.Count && left[i + 1] <= right[j + 1]) { Corner(first + i, other + j, first + i + 1); i++; }
                    else { Corner(first + i, other + j, other + j + 1); j++; }
            }
            foreach (Hole one in holes)
            {
                Vector2[] line = one.Line(0f);
                for (int i = 0; i < line.Length; i++)
                {
                    Vector2 p = line[i], q = line[(i + 1) % line.Length];
                    if (one.Is == Hole.Round || p.Y > one.Foot + Same || q.Y > one.Foot + Same) Reveal(color, p, q, 0f, -Hole.Deep); // else there lies the sill, or the threshold
                }
                for (int up = one.Is == Hole.Round ? -1 : 1; up <= 1 && one.Is != Hole.Window; up += 2)
                    for (int side = -1; side <= 1; side += 2) // between an arch and the corner of its box: from the edge to the middle there are corners above, where pieces of the wall meet, and on the arch
                    {
                        float level = up > 0 ? one.Head : one.Foot, middle = one.Head - one.Arch;
                        List<float> box = xs.FindAll(x => (x - one.At) * side > -Same && (x - one.At) * side < one.Half + Same);
                        if (side > 0) box.Reverse();
                        int steps = one.Is == Hole.Round ? 4 : 5, first = _points.Count, arch = first + box.Count;
                        float Away(int i) { return one.Half * Mathf.Cos(0.5f * Mathf.Pi * i / steps); }
                        foreach (float x in box) Point(new Vector3(x, level, 0f), Vector3.Back, color);
                        for (int i = 0; i <= steps; i++) Point(new Vector3(one.At + side * Away(i), middle + up * one.Arch * Mathf.Sin(0.5f * Mathf.Pi * i / steps), 0f), Vector3.Back, color);
                        for (int i = 0, j = 0; i + 1 < box.Count || j < steps;)
                            if (j == steps || i + 1 < box.Count && Mathf.Abs(box[i + 1] - one.At) >= Away(j + 1)) { Corner(first + i, arch + j, first + i + 1); i++; }
                            else { Corner(first + i, arch + j, arch + j + 1); j++; }
                    }
            }
        }

        /// <summary>From one point of an outline to the next, from so far in front to so far behind, seen from the middle of the outline.</summary>
        private void Reveal(Color color, Vector2 p, Vector2 q, float from, float to)
        {
            Vector2 way = (q - p).Normalized();
            Face(color, new Vector3(-way.Y, way.X, 0f), new Vector3(p.X, p.Y, from), new Vector3(q.X, q.Y, from), new Vector3(q.X, q.Y, to), new Vector3(p.X, p.Y, to));
        }

        /// <summary>A frame between two outlines, its face at z and so deep: what lies behind it lies behind it.</summary>
        internal void Frame(Color color, Vector2[] outer, Vector2[] inner, float z, float deep)
        {
            int grain = _grain;
            for (int i = 0; i < outer.Length; i++)
            {
                int j = (i + 1) % outer.Length;
                if (Mathf.Abs(outer[i].Y - inner[i].Y) < 0.001f && Mathf.Abs(outer[j].Y - inner[j].Y) < 0.001f && Mathf.Abs(outer[i].Y - outer[j].Y) < 0.001f) continue; // the foot of a door has none
                Vector2 way = outer[j] - outer[i];
                _grain = Mathf.Abs(way.X) > Mathf.Abs(way.Y) ? 4 : 5;
                Face(color, Vector3.Back, new Vector3(outer[i].X, outer[i].Y, z), new Vector3(outer[j].X, outer[j].Y, z), new Vector3(inner[j].X, inner[j].Y, z), new Vector3(inner[i].X, inner[i].Y, z));
                Reveal(color, inner[i], inner[j], z, z - deep);
            }
            _grain = grain;
        }

        /// <summary>What fills an outline that has no dent: a pane, the leaf of a door.</summary>
        internal void Sheet(Color color, Vector2[] line, float z)
        {
            int first = _points.Count;
            foreach (Vector2 p in line) Point(new Vector3(p.X, p.Y, z), Vector3.Back, color);
            for (int i = 1; i + 1 < line.Length; i++) Corner(first, first + i, first + i + 1);
        }

        /// <summary>A bar before something: its front and its two long sides, at the middle of its foot.</summary>
        internal void Bar(Color color, Vector3 at, Vector3 size)
        {
            Vector3 x = new Vector3(0.5f * size.X, 0f, 0f), y = new Vector3(0f, size.Y, 0f), z = new Vector3(0f, 0f, size.Z);
            _grain = Grain(size);
            Face(color, Vector3.Back, at - x + z, at + x + z, at + x + y + z, at - x + y + z);
            if (size.Y > size.X) foreach (float side in new[] { -1f, 1f }) Face(color, new Vector3(side, 0f, 0f), at + side * x, at + side * x + z, at + side * x + y + z, at + side * x + y);
            else { Face(color, Vector3.Up, at - x + y, at + x + y, at + x + y + z, at - x + y + z); Face(color, Vector3.Down, at - x, at + x, at + x + z, at - x + z); }
            _grain = _laid > 0 ? _laid : 2;
        }

        /// <summary>What water has left on a wall: dirty above in its middle, and as clean as the wall at its edges.</summary>
        internal void Streak(Color clean, Color dirty, Vector3 top, float wide, float long_)
        {
            int first = _points.Count;
            for (int row = 0; row < 3; row++)
                for (int i = -1; i <= 1; i++) Point(top + new Vector3(0.5f * wide * i, -0.5f * long_ * row * (i == 0 ? 1f : 0.9f), 0.003f), Vector3.Back, i != 0 ? clean : row == 0 ? dirty : row == 1 ? dirty.Lerp(clean, 0.45f) : clean);
            for (int row = 0; row < 2; row++) for (int i = 0; i < 2; i++) { int a = first + 3 * row + i; Quad(a, a + 1, a + 4, a + 3); }
        }

        /// <summary>The corner of a house where two walls meet that leave out so much: one narrow face that takes the light of both.</summary>
        internal void Edge(Color color, Vector3 a, Vector3 b, Vector3 lookA, Vector3 lookB, float high)
        {
            int first = _points.Count;
            Point(a, lookA, color); Point(b, lookB, color); Point(b + Vector3.Up * high, lookB, color); Point(a + Vector3.Up * high, lookA, color);
            Quad(first, first + 1, first + 2, first + 3);
        }

        /// <summary>A step of stone that many feet have hollowed out. at: the middle of its back edge below, size: how wide, how high, how deep.</summary>
        internal void Worn(Color color, Vector3 at, Vector3 size)
        {
            const int Wide = 10;
            (float Z, float Down, float Hollow, Vector3 Look)[] line =
            {
                (0f, 0f, 0.35f, Vector3.Up), (0.55f * size.Z, 0f, 0.8f, Vector3.Up), (size.Z - 0.045f, 0.004f, 1f, new Vector3(0f, 1f, 0.15f)), (size.Z - 0.012f, 0.016f, 1f, new Vector3(0f, 0.8f, 0.6f)),
                (size.Z, 0.05f, 0.8f, Vector3.Back), (size.Z, size.Y, 0f, Vector3.Back)
            };
            int first = _points.Count;
            foreach ((float z, float down, float hollow, Vector3 look) in line)
                for (int i = 0; i <= Wide; i++)
                {
                    float x = size.X * (i / (float)Wide - 0.5f), t = x / (0.24f * size.X), dent = 0.028f * hollow * Mathf.Exp(-t * t);
                    Point(at + new Vector3(x, size.Y - down - dent, z), look + new Vector3(-2f * dent * t / (0.24f * size.X) * look.Y, 0f, 0f), color);
                }
            for (int i = 0; i + 1 < line.Length; i++) Strip(first + i * (Wide + 1), first + (i + 1) * (Wide + 1), Wide);
            foreach (float side in new[] { -1f, 1f }) Face(color, new Vector3(side, 0f, 0f), at + new Vector3(0.5f * side * size.X, 0f, 0f), at + new Vector3(0.5f * side * size.X, 0f, size.Z), at + new Vector3(0.5f * side * size.X, size.Y - 0.02f, size.Z - 0.005f), at + new Vector3(0.5f * side * size.X, size.Y, 0f));
        }
    }

    public sealed partial class Space
    {
        /// <summary>The four walls of a house with what lies in their openings. holes: for the front, the right one, the back and the left one. front: the gable looks to the front.</summary>
        private static void Walled(Model m, List<Hole>[] holes, Color walls, Color shutter, float wide, float deep, float foot, float high, float top, bool front)
        {
            const float Soft = 0.02f;
            Transform3D stands = m.Place;
            for (int k = 0; k < 4; k++)
            {
                float half = 0.5f * (k % 2 == 0 ? wide : deep), far = 0.5f * (k % 2 == 0 ? deep : wide);
                m.Place = stands * Model.Turn(Vector3.Zero, 90f * k) * new Transform3D(Basis.Identity, new Vector3(0f, 0f, far));
                m.Is = Made.Plaster;
                m.Wall(walls, half, foot, high, k % 2 == 0 == front ? top : high, holes[k], Soft);
                m.Edge(walls, new Vector3(half - Soft, foot, 0f), new Vector3(half, foot, -Soft), Vector3.Back, Vector3.Right, high - foot);
                m.Is = Made.Guessed;
                float leaf = 0.5f;
                List<Hole> shut = holes[k].FindAll(one => one.Is == Hole.Window && Beside(one, holes[k], half) > 0.25f);
                foreach (Hole one in shut) leaf = Mathf.Min(leaf, Mathf.Min(one.Half, Beside(one, holes[k], half) - 0.04f)); // all shutters of a wall are as wide as the narrowest
                foreach (Hole one in holes[k])
                    if (one.Is == Hole.Door) Hung(m, one, shutter);
                    else Glazed(m, one, walls, shutter, shut.Contains(one) ? leaf : 0f);
            }
            m.Place = stands;
        }

        /// <summary>How much wall there is beside an opening, on the side where there is less.</summary>
        private static float Beside(Hole one, List<Hole> all, float half)
        {
            float room = half - Mathf.Abs(one.At) - one.Half;
            foreach (Hole other in all) if (other.At != one.At && other.Foot < one.Head && other.Head > one.Foot) room = Mathf.Min(room, (other.Is == Hole.Window ? 0.5f : 1f) * (Mathf.Abs(other.At - one.At) - one.Half - other.Half)); // two windows share what is between them
            return room;
        }

        /// <summary>What lies in a window: a frame with two wings, the pane behind it, a sill that sticks out, what the rain has washed down below its ends, and shutters as wide as leaf.</summary>
        private static void Glazed(Model m, Hole one, Color walls, Color shutter, float leaf)
        {
            bool round = one.Is == Hole.Round;
            float edge = round ? 0.04f : 0.055f, high = one.Head - one.Foot;
            Vector3 foot = new Vector3(one.At, one.Foot, 0f);
            Vector2[] inner = one.Line(edge);
            m.Boards(foot + Vector3.Down * 0.3f, one: true); m.Frame(Cream, one.Line(0f), inner, -0.08f, 0.032f);
            if (round) m.Bar(Cream, foot + new Vector3(0f, edge, -0.1f), new Vector3(0.03f, high - 2f * edge, 0.015f));
            else
            {
                m.Bar(Cream, foot + new Vector3(0f, edge, -0.1f), new Vector3(0.08f, high - 2f * edge, 0.03f)); // where the wings meet
                for (int i = 1; i < 3; i++) m.Bar(Cream, foot + new Vector3(0f, edge + (high - 2f * edge) * i / 3f - 0.013f, -0.11f), new Vector3(2f * (one.Half - edge), 0.026f, 0.014f));
            }
            m.Boards(null);
            m.Glow = Model.Part(one.Number, round ? 15 : 1) < (round ? 0.6f : 0.72f) ? 1f : 0f;
            m.Sheet(Pane, inner, -0.112f); m.Glow = 0f;
            if (round) return;

            m.Block(Stone.Lightened(0.12f), foot + new Vector3(0f, -0.055f, -0.02f), new Vector3(2f * one.Half + 0.16f, 0.055f, 0.19f), 0.012f);
            Color dirt = walls.Lerp(new Color("4b4538"), 0.6f);
            m.Is = Made.Plaster;
            for (int side = -1; side <= 1; side++)
                m.Streak(walls, side == 0 ? walls.Lerp(dirt, 0.35f) : dirt, foot + new Vector3(side * (one.Half + 0.03f), -0.055f, 0f), side == 0 ? 1.8f * one.Half : 0.1f + 0.06f * Model.Part(one.Number, 31 + side), side == 0 ? 0.3f : 0.35f + 0.55f * Model.Part(one.Number, 41 + side));
            m.Is = Made.Guessed;

            if (leaf > 0f)
                for (int side = -1; side <= 1; side += 2)
                {
                    Vector3 at = foot + new Vector3(side * (one.Half + 0.5f * leaf + 0.012f), -0.005f, 0.014f);
                    m.Boards(foot + Vector3.Down * 0.3f); m.Block(shutter, at + new Vector3(0f, 0f, 0.017f), new Vector3(leaf, high + 0.01f, 0.034f), 0.008f);
                    foreach (float y in new[] { 0.14f, 0.8f }) m.Bar(shutter.Darkened(0.05f), at + new Vector3(0f, y * high, 0.033f), new Vector3(leaf - 0.05f, 0.08f, 0.018f));
                    m.Boards(null);
                    foreach (float y in new[] { 0.165f, 0.825f }) m.Bar(Forged, at + new Vector3(-side * (0.5f * leaf - 0.07f), y * high, 0.05f), new Vector3(0.16f, 0.028f, 0.007f));
                }
            if (Model.Part(one.Number, 2) > 0.4f) return;
            m.Block(Wood, foot + new Vector3(0f, 0.005f, 0.0f), new Vector3(2f * one.Half - 0.1f, 0.16f, 0.15f), 0.015f); // flowers stand on the sill
            Color flowers = new[] { new Color("e2574c"), new Color("f2c14e"), new Color("e58fb0") }[one.Number & 1];
            for (int i = 0; i < 5; i++) m.Bush(i % 2 == 0 ? flowers : Green, foot + new Vector3((one.Half - 0.12f) * 0.5f * (i - 2), 0.21f, 0.02f), new Vector3(0.12f, 0.1f, 0.1f), 0.1f, i, 1);
        }

        /// <summary>What lies in a door: its frame, the leaf behind it with two hinges and a handle, and a threshold.</summary>
        private static void Hung(Model m, Hole one, Color color)
        {
            Vector3 foot = new Vector3(one.At, one.Foot, 0f);
            Vector2[] inner = one.Line(0.075f);
            m.Boards(foot, one: true); m.Frame(Cream, one.Line(0f), inner, -0.05f, 0.045f);
            m.Boards(foot); m.Sheet(color, inner, -0.095f); m.Boards(null);
            float half = one.Half - 0.075f;
            foreach (float y in new[] { 0.3f, 1.32f }) m.Bar(Forged, foot + new Vector3(-0.3f * half, y, -0.095f), new Vector3(1.36f * half, 0.045f, 0.01f));
            m.Bar(Forged, foot + new Vector3(half - 0.1f, 0.86f, -0.095f), new Vector3(0.05f, 0.2f, 0.008f));
            m.Pebble(new Color("e9bd55"), foot + new Vector3(half - 0.1f, 0.99f, -0.055f), new Vector3(0.032f, 0.032f, 0.032f), 0f, 0, 1);
            m.Block(Stone, foot + new Vector3(0f, -0.1f, -0.03f), new Vector3(2f * one.Half + 0.12f, 0.1f, 0.25f), 0.015f);
        }

        /// <summary>A window of a house whose middle the other looks have there too, with its foot at y, as large as one is built. lies: how far it is to the next one, door: how far to the middle of the door.</summary>
        private static Hole Opened(float x, float y, int number, float lies, float door)
        {
            float half = Mathf.Max(0.3f, Mathf.Min(Mathf.Min(0.475f, 0.5f * lies - 0.3f), door - 0.74f));
            return new Hole(x, half, y - 0.05f, y + 1.2f, number);
        }

        /// <summary>What is before a door: its small roof, a step that feet have hollowed out, and the lamp on an arm, on the side where no window is.</summary>
        private static void Entered(Model m, Vector3 at, Color? roof, List<Hole> beside)
        {
            m.Worn(Stone.Lightened(0.1f), at + new Vector3(0f, -0.6f, 0.05f), new Vector3(1.3f, 0.55f, 0.6f));
            Porch(m, at, roof);
            float side = beside.Exists(one => one.Is == Hole.Window && one.Foot < at.Y + 1.9f && Mathf.Abs(one.At - at.X - 0.78f) < one.Half + 0.12f) ? -1f : 1f;
            Vector3 lamp = at + new Vector3(side * 0.78f, 1.45f, 0.2f);
            Lit(m, lamp, 0.55f); Arm(m, lamp, at.Z);
        }

        private static readonly Color Zinc = new Color("9aa0a4");

        /// <summary>What keeps the rain from the walls, where the roof goes along z: a gutter below each of its edges with a pipe down a wall, and a board along each gable. Angle and slope are
        /// those of the tiles. front: the gable looks to the front. The pipes hang on the walls beside the front and never on it, for there the shutters need the room.</summary>
        private static void Eaves(Model m, float across, float along, float top, float slope, float angle, float over, bool front)
        {
            Transform3D ridge = m.Place;
            float x = (slope + 0.05f) * Mathf.Cos(angle) + 0.01f, y = top + 0.03f - (slope + 0.05f) * Mathf.Sin(angle) - 0.075f, end = 0.5f * along + over - 0.04f, wall = 0.5f * across + 0.055f, z = 0.5f * along;
            m.Is = Made.Iron;
            for (int side = -1; side <= 1; side += 2)
            {
                m.Tube(Zinc, 0.055f, 0.055f, new Vector3(side * x, y, -end), new Vector3(side * x, y, end));
                Vector3[] pipe = front
                    ? new[] { new Vector3(side * x, y - 0.03f, z - 0.09f), new Vector3(side * wall, y - 0.34f, z - 0.09f), new Vector3(side * wall, 0.6f, z - 0.09f), new Vector3(side * (wall + 0.13f), 0.43f, z - 0.09f) }
                    : new[] { new Vector3(side * x, y - 0.03f, z + 0.17f), new Vector3(side * (wall - 0.13f), y - 0.34f, z + 0.055f), new Vector3(side * (wall - 0.13f), 0.6f, z + 0.055f), new Vector3(side * (wall - 0.13f), 0.43f, z + 0.185f) };
                for (int i = 0; i < 3; i++) m.Tube(Zinc, 0.036f, 0.036f, pipe[i], pipe[i + 1]);
            }
            m.Is = Made.Wood;
            for (int side = -1; side <= 1; side += 2)
                for (int face = -1; face <= 1; face += 2)
                {
                    m.Place = ridge * new Transform3D(new Basis(Vector3.Back, -side * angle), new Vector3(side * 0.5f * slope * Mathf.Cos(angle), top + 0.03f - 0.5f * slope * Mathf.Sin(angle), face * (0.5f * along + over - 0.02f)));
                    m.Block(Wood.Darkened(0.2f), new Vector3(0f, -0.2f, 0f), new Vector3(slope + 0.04f, 0.17f, 0.03f), 0.006f);
                }
            m.Is = Made.Guessed; m.Place = ridge;
        }

        /// <summary>Where the rain drips from the roof there is no meadow up to the wall, but a strip of earth with small stones: in the map of the land a house is as near there as a path.</summary>
        private void Dripped(Vector3 at, float turn, Vector2 covers)
        {
            if (_places == null) return;
            int Thousandths(float metres) { return Mathf.RoundToInt(metres * 1000f); }
            Spot home = new Spot(Built.House, null, Thousandths(at.X), Thousandths(at.Z), Mathf.RoundToInt(turn), Thousandths(covers.X), Thousandths(covers.Y));
            int side = _land.Cells + 1, cell = _land.Cell, half = _land.Wide / 2, far = (home.Wide + home.Deep) / 2 + cell;
            for (int j = Math.Max(0, (home.Z - far + half) / cell); j < side && j * cell - half <= home.Z + far; j++)
                for (int i = Math.Max(0, (home.X - far + half) / cell); i < side && i * cell - half <= home.X + far; i++)
                {
                    int n = (j * side + i) * 8 + 2; float off = home.From(i * cell - half, j * cell - half) * 0.001f - 0.1f;
                    if (off < (float)BitConverter.ToHalf(_places, n)) BitConverter.TryWriteBytes(_places.AsSpan(n), (Half)off);
                }
            _littered = true; // it goes to the picture with the needles (Foliage.cs)
        }

        /// <summary>An arm of iron that holds the lamp beside a door: lamp is the foot of it, the wall lies at z = wall.</summary>
        private static void Arm(Model m, Vector3 lamp, float wall)
        {
            Vector3 at = new Vector3(lamp.X, lamp.Y, wall);
            m.Bar(Forged, at + new Vector3(0f, -0.16f, 0f), new Vector3(0.06f, 0.18f, 0.012f));
            m.Tube(Forged, 0.014f, 0.012f, at + new Vector3(0f, -0.12f, 0.01f), at + new Vector3(0f, -0.1f, 0.6f * (lamp.Z - wall)), lamp + Vector3.Down * 0.005f);
        }
    }
}
