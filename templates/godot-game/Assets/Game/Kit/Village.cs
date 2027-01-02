// What stands there, each in one line in Begin. at is the middle of the foot, the front looks towards +z (to the camera), turn is in degrees.
//   _space.House(new Vector3(4f, 0f, -6f), 15f, 3);   the same number is always the same house. Say more only when it has to be so: wide, floors, wall, roof
//   _space.Tree(at, Trees.Fir, 5);      _space.Fence(5, a, b, c);      _space.Jetty(from, to);      _boat = _space.Boat(at, turn, sail);      _space.Post(at);
//   _space.Glint(at)  something that can be taken: Visible = false when it is      _space.Mark(at)  here is something to do      _space.Night = 0 to 1: windows and lanterns
//   _kite = _space.Kite(at, 1.3f, red, gold);      _space.Line(_girl.Fist, _kite.Ring, 0.3f);   a line that sags between two hands, things or places, and goes along with them
// They are recipes out of the shapes of Shapes.cs. A chapel, a well, a windmill is written in the same way: look at House, and keep to soft edges,
// few colours and a little difference by Model.Part(number, what).

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public enum Trees { Round, Fir, Birch }

    /// <summary>A line that hangs between two places. Made with _space.Line(...).</summary>
    public sealed partial class Cord : MeshInstance3D, ILive
    {
        // As real as it gets it is two millimetres thick, and from far away one point of the picture wide and paler: thinner than that it would be a row of dots.
        private static readonly ShaderMaterial Thin = new ShaderMaterial { Shader = new Shader { Code = @"shader_type spatial; render_mode cull_disabled, shadows_disabled, depth_draw_never, skip_vertex_transform, specular_disabled;
varying float half_; varying float point_;
void vertex() {
  vec3 at = (MODELVIEW_MATRIX * vec4(VERTEX, 1.0)).xyz, along = normalize(mat3(MODELVIEW_MATRIX) * NORMAL), across = normalize(cross(along, at));
  point_ = max(0.0001, -at.z * 2.0 / (abs(PROJECTION_MATRIX[1][1]) * VIEWPORT_SIZE.y)); half_ = 0.5 * max(UV.y, point_);
  VERTEX = at + across * UV.x * (half_ + 0.5 * point_); NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 0.8, 0.0, 0.0)).xyz - normalize(at));
}
void fragment() {
  ALBEDO = COLOR.rgb * COLOR.rgb * 0.8; ROUGHNESS = 1.0;
  ALPHA = pow(min(1.0, UV.y * 0.5 / half_), 0.6) * clamp((half_ + 0.5 * point_ - abs(UV.x) * (half_ + 0.5 * point_)) / point_, 0.0, 1.0);
}" } };
        private const float Real = 0.002f;
        internal Node3D From, To;
        private readonly float _long;

        internal Cord(Vector3 from, Vector3 to, float sag, Color color)
        {
            _long = Mathf.Max(0.01f, from.DistanceTo(to));
            int steps = Style.Now.Real ? 28 : 4;
            Vector3[] line = new Vector3[steps + 1];
            for (int i = 0; i <= steps; i++) { float t = i / (float)steps; line[i] = new Vector3(_long * t, -4f * sag * t * (1f - t), 0f); }
            Model m = new Model();
            if (Style.Now.Real) { m.Ribbon(color, Real, line); Mesh = m.Mesh(); MaterialOverride = Thin; CastShadow = ShadowCastingSetting.Off; }
            else { m.Tube(color, 0.012f, 0.012f, line); Mesh = m.Mesh(); }
            Go(from, to);
        }

        /// <summary>From here to there: in each Live, when one of its ends moves.</summary>
        public void Go(Vector3 from, Vector3 to)
        {
            Vector3 way = to - from, along = way.Normalized(), up = Vector3.Up - along * along.Y;
            if (along == Vector3.Zero) along = Vector3.Right;
            up = (up.LengthSquared() > 1e-4f ? up : along.Cross(Vector3.Right)).Normalized();
            Transform = new Transform3D(new Basis(along * Mathf.Max(0.001f, way.Length() / _long), up, along.Cross(up)), from);
        }

        public void Step(int tick)
        {
            if (From == null || !IsInstanceValid(From) || !IsInstanceValid(To) || !From.IsInsideTree() || !To.IsInsideTree()) return;
            Node3D under = GetParent<Node3D>();
            Go(under.ToLocal(From.GlobalPosition), under.ToLocal(To.GlobalPosition));
        }
        void ILive.Past(int tick) { }
    }

    /// <summary>A kite. Made with _space.Kite(...).</summary>
    public sealed partial class Kite : Node3D, ILive
    {
        /// <summary>Where its line is tied to it.</summary>
        public readonly Node3D Ring = new Node3D();
        private readonly Node3D _sail = new Node3D();
        private readonly float _high;

        internal Kite(float high, Color[] colors)
        {
            _high = high;
            AddChild(_sail); _sail.AddChild(Ring);
            Color Dye(int i) { return colors[i % colors.Length]; }
            float k = high / 2.1f;
            Vector2[] ends = { new Vector2(0f, 0.95f), new Vector2(0.72f, 0.2f), new Vector2(0f, -1.15f), new Vector2(-0.72f, 0.2f) }; // around: above, right, below, left
            Vector2 middle = new Vector2(0f, 0.2f);
            int[] dyes = { 1, 2, 3, 0 };
            Model m = new Model();
            Color stick = new Color("3b4657");
            if (Style.Now.Real) Sewn(m, k, ends, middle, i => Dye(dyes[i % 4]));
            else
            {
                m.Glow = -0.25f;
                for (int i = 0; i < 4; i++) m.Cut(Dye(dyes[i]), Vector3.Zero, 0.03f * k, 0.005f * k, middle * k, ends[i] * k, ends[(i + 1) % 4] * k);
                m.Glow = 0f;
                m.Tube(stick, 0.02f * k, 0.02f * k, new Vector3(0f, 0.95f, 0.03f) * k, new Vector3(0f, -1.15f, 0.03f) * k);
                m.Tube(stick, 0.02f * k, 0.02f * k, new Vector3(-0.72f, 0.2f, 0.03f) * k, new Vector3(0.72f, 0.2f, 0.03f) * k);
                Vector3[] tail = { new Vector3(0f, -1.15f, 0f), new Vector3(0.22f, -1.6f, 0f), new Vector3(-0.12f, -2.05f, 0f), new Vector3(0.14f, -2.5f, 0f) };
                for (int i = 0; i < 4; i++) tail[i] *= k;
                m.Tube(stick, 0.015f * k, 0.015f * k, tail);
                for (int i = 0; i < 3; i++)
                    foreach (float side in new[] { -1f, 1f })
                        m.Cut(Dye(2 - i), tail[i + 1], 0.03f * k, 0.005f * k, Vector2.Zero, new Vector2(0.2f, -0.11f * side) * k * side, new Vector2(0.2f, 0.11f * side) * k * side);
            }
            _sail.AddChild(new MeshInstance3D { Mesh = m.Mesh() });
            Ring.Position = Style.Now.Real ? new Vector3(0f, 0.3f, 0.5f) * k : new Vector3(0f, 0.2f, 0.03f) * k;
            if (Style.Now.Real) foreach (float y in new[] { 0.7f, -0.5f }) _sail.AddChild(new Cord(new Vector3(0f, y, 0.01f) * k, Ring.Position, 0f, colors[^1])); // the bridle
        }

        /// <summary>Four pieces of cloth between two sticks, which the wind fills, each seen from both sides, and a ribbon for a tail.</summary>
        private static void Sewn(Model m, float k, Vector2[] ends, Vector2 middle, Func<int, Color> dye)
        {
            Vector3 On(Vector2 p, float belly) { return new Vector3(p.X, p.Y, -0.1f * p.X * p.X / 0.52f - belly) * k; } // the stick across is bent back
            m.Is = Made.Silk;
            for (int i = 0; i < 4; i++)
                for (int side = -1; side <= 1; side += 2)
                {
                    Vector2 a = ends[i], b = ends[(i + 1) % 4]; Color c = dye(i); int s = side;
                    m.Sway = -0.006f;
                    m.Net(8, 7, (u, v) => { float far = 0.02f + 0.98f * v; return On(middle.Lerp(a.Lerp(b, u), far), 0.085f * Mathf.Sin(Mathf.Pi * u) * far) + Vector3.Back * s * 0.0012f; }, (u, v) => v > 0.99f ? c.Darkened(0.18f) : c, new Vector3(0f, 0.2f * k, -s * 2f));
                }
            Vector3 foot = On(ends[2], 0f);
            for (int side = -1; side <= 1; side += 2)
                for (int piece = 0; piece < 6; piece++) // one piece of ribbon after the other, each in another colour
                {
                    Color c = dye(piece); int s = side, at = piece;
                    const float Long = 2.7f;
                    Vector3 Along(float t) { return foot + new Vector3(0.16f * Mathf.Sin(t * 7f) * Mathf.Min(1f, 3f * t), -Long * t * (1f - 0.12f * t), -0.25f * t * t) * k; }
                    for (int j = 0; j < 7; j++)
                    {
                        float t0 = (at + j / 7f) / 6f, t1 = (at + (j + 1) / 7f) / 6f;
                        m.Sway = -0.1f * t0 * k * 2f;
                        float from = t0, to = t1;
                        m.Net(1, 1, (u, v) =>
                        {
                            float t = Mathf.Lerp(from, to, v), turn = 1.05f * Mathf.Sin(t * 15f) + 0.3f;
                            Vector3 wide = new Vector3(Mathf.Cos(turn), 0f, -Mathf.Sin(turn)), looks = new Vector3(Mathf.Sin(turn), 0f, Mathf.Cos(turn));
                            return Along(t) + (wide * (u - 0.5f) * 0.055f + looks * s * 0.0015f) * k;
                        }, (u, v) => c, Along((t0 + t1) * 0.5f) - new Vector3(Mathf.Sin(1.05f * Mathf.Sin(t0 * 15f) + 0.3f), 0f, Mathf.Cos(1.05f * Mathf.Sin(t0 * 15f) + 0.3f)) * s);
                    }
                }
            m.Sway = 0f; m.Is = Made.Wood;
            Color stick = new Color("8a6a48");
            m.Tube(stick, 0.004f, 0.004f, On(ends[0], -0.008f), On(middle, -0.008f), On(ends[2], -0.008f));
            Vector3[] across = new Vector3[5];
            for (int i = 0; i < 5; i++) across[i] = On(ends[3].Lerp(ends[1], i / 4f), -0.016f);
            m.Tube(stick, 0.004f, 0.004f, across);
        }

        public void Step(int tick)
        {
            float t = tick / 60f;
            _sail.Position = new Vector3(0.05f * Mathf.Sin(t * 0.7f) + 0.02f * Mathf.Sin(t * 1.9f), 0.04f * Mathf.Sin(t * 1.1f + 1f), 0f) * _high;
            _sail.Rotation = new Vector3(0.05f * Mathf.Sin(t * 1.3f), 0.06f * Mathf.Sin(t * 0.9f + 2f), 0.07f * Mathf.Sin(t * 0.7f + 0.4f) + 0.02f * Mathf.Sin(t * 3.1f));
        }
        void ILive.Past(int tick) { }
    }

    public sealed partial class Space
    {
        private static readonly Color[] Walls = { new Color("f3e7d3"), new Color("e9d2ae"), new Color("f0d9cf"), new Color("cfdde0"), new Color("dfe3c8"), new Color("e7b98f") };
        private static readonly Color[] Roofs = { new Color("b5553f"), new Color("8a4a44"), new Color("5b6b80"), new Color("a86a3d"), new Color("6a5a68") };
        private static readonly Color[] Shutters = { new Color("3f7a86"), new Color("7a9a5b"), new Color("b04a42"), new Color("47598a"), new Color("d29a3a") };
        internal static readonly Color Stone = new Color("a9a398");
        private static readonly Color Wood = new Color("8a6244"), Cream = new Color("fbf4e4"), Pane = new Color("7f9fb5"), Green = new Color("6f9a4e");

        /// <summary>A house with a door, windows that shine at night, and smoke. The model itself is made by HouseModel: more of them can be put into one.</summary>
        public Node3D House(Vector3 at, float turn, int number, float wide = 0f, int floors = 0, Color? wall = null, Color? roof = null, float deep = 0f, float? door = null)
        {
            Model m = new Model();
            Vector3 chimney = HouseModel(m, number, wide, floors, wall, roof, deep, door);
            MeshInstance3D made = Put(m, at, turn);
            made.MaterialOverride = Standing;
            Smoke(chimney, made);
            if (Style.Now.Real) Dripped(at, turn, m.Covers); // Walls.cs
            return made;
        }

        /// <summary>Gathers a house into m, around 0,0,0. Gives back where its smoke comes out.</summary>
        public static Vector3 HouseModel(Model m, int number, float wide = 0f, int floors = 0, Color? wall = null, Color? roof = null, float deep = 0f, float? door = null)
        {
            float Any(int what, float from, float to) { return Mathf.Lerp(from, to, Model.Part(number, what)); }
            if (wide <= 0f) wide = Any(1, 3.6f, 5.4f);
            if (floors <= 0) floors = Model.Part(number, 2) < 0.55f ? 1 : 2;
            bool front = Model.Part(number, 3) < 0.45f; // does the gable look to the front?
            if (deep <= 0f) deep = Any(4, 3.4f, 4.4f);
            float high = 0.35f + 2.15f * floors, across = front ? wide : deep, along = front ? deep : wide, steep = Any(5, 0.85f, 1.25f), over = 0.3f;
            float top = high + 0.5f * across * steep;
            Color Next(Color[] all, int step) { return all[Mathf.PosMod(number * step, all.Length)]; } // by turns: of 30 numbers in a row no two are painted the same
            Color walls = wall ?? Next(Walls, 1), tiles = roof ?? Next(Roofs, 2), shutter = Next(Shutters, 1);

            (m.Walls, m.Tiles, m.Covers) = (walls, tiles, new Vector2(wide, deep));
            m.Raised(Stone, new Vector3(0f, -0.6f, 0f), 0.95f, 0.05f, Model.Rect(wide + 0.16f, deep + 0.16f)); // it goes on below the ground, for a slope
            Transform3D stands = m.Place, ridge = front ? stands : stands * Model.Turn(Vector3.Zero, 90f);
            m.Place = ridge;
            List<Hole>[] holes = Style.Now.Real ? new[] { new List<Hole>(), new List<Hole>(), new List<Hole>(), new List<Hole>() } : null; // then windows and doors lie in openings at the very same places (Walls.cs)
            if (holes == null) m.Cut(walls, new Vector3(0f, 0.3f, 0f), along, 0.06f, new Vector2(-0.5f * across, 0f), new Vector2(0.5f * across, 0f), new Vector2(0.5f * across, high - 0.3f), new Vector2(0f, top - 0.3f), new Vector2(-0.5f * across, high - 0.3f));
            float slope = new Vector2(0.5f * across, top - high).Length() + over, angle = Mathf.Atan(steep);
            int rows = Mathf.RoundToInt(slope / 0.5f);
            for (int side = -1; side <= 1; side += 2)
                for (int i = 0; i < rows; i++) // rows of tiles, each a little over the one below it
                {
                    float down = slope * (i + 0.5f) / rows;
                    m.Place = ridge * new Transform3D(new Basis(Vector3.Back, -side * (angle + 0.07f)), new Vector3(side * down * Mathf.Cos(angle), top + 0.03f - down * Mathf.Sin(angle), 0f));
                    m.Block(tiles.Lightened(0.1f * Model.Part(number, 20 + i * 2 + side)), Vector3.Zero, new Vector3(slope / rows + 0.1f, 0.11f, along + 2f * over), 0.035f);
                }
            m.Place = ridge;
            m.Tube(tiles.Darkened(0.12f), 0.1f, 0.1f, new Vector3(0f, top + 0.1f, -0.5f * along - over), new Vector3(0f, top + 0.1f, 0.5f * along + over));
            if (holes != null) Eaves(m, across, along, top, slope, angle, over, front);
            float from = Any(9, 0.2f, 0.33f) * along * (Model.Part(number, 10) < 0.5f ? -1f : 1f), right = across * 0.2f, stack = top + 0.45f;
            m.Block(Stone.Darkened(0.12f), new Vector3(right, top - right * steep - 0.4f, from), new Vector3(0.5f, stack - top + right * steep + 0.4f, 0.5f), 0.04f);
            m.Block(Stone, new Vector3(right, stack, from), new Vector3(0.64f, 0.14f, 0.64f), 0.04f);
            Vector3 smokes = stands.AffineInverse() * (ridge * new Vector3(right, stack + 0.2f, from));
            m.Place = stands;

            float face = 0.5f * deep, middle = door ?? Any(11, -0.25f, 0.25f) * (wide - 1.6f), lies = wide / Mathf.Max(2, Mathf.RoundToInt(wide / 1.55f));
            Color? porch = Model.Part(number, 12) < 0.5f && (holes == null || front || floors > 1) ? tiles : (Color?)null; // the edge of a roof right above a door is a roof over it
            if (holes == null) Door(m, new Vector3(middle, 0.3f, face), shutter, porch, walls); else holes[0].Add(new Hole(middle, 0.52f, 0.37f, 2.3f, number, Hole.Door));
            for (int floor = 0; floor < floors; floor++)
                for (float x = -0.5f * wide + 0.5f * lies; x < 0.5f * wide; x += lies)
                    for (int back = 0; back < 2; back++)
                    {
                        if (back == 0 && floor == 0 && Mathf.Abs(x - middle) < 1.02f) continue;
                        int own = number * 31 + (int)(x * 10f) + floor * 7 + back;
                        if (holes != null) { holes[2 * back].Add(Opened(x, 1f + 2.15f * floor, own, lies, back == 0 && floor == 0 ? Mathf.Abs(x - middle) : 9f)); continue; }
                        m.Place = stands * Model.Turn(Vector3.Zero, 180f * back);
                        Window(m, new Vector3(x, 1.0f + 2.15f * floor, face), shutter, own);
                    }
            for (int side = -1; side <= 1; side += 2)
            {
                m.Place = stands * Model.Turn(Vector3.Zero, 90f * side);
                for (int floor = 0; floor < floors; floor++)
                    if (holes != null) holes[side > 0 ? 1 : 3].Add(Opened(Any(13 + side, -0.15f, 0.15f) * deep, 1f + 2.15f * floor, number * 17 + floor * 3 + side, 9f, 9f));
                    else Window(m, new Vector3(Any(13 + side, -0.15f, 0.15f) * deep, 1.0f + 2.15f * floor, 0.5f * wide), shutter, number * 17 + floor * 3 + side);
            }
            if (holes != null)
            {
                float round = high + 0.2f * across * steep; // and the small one under the roof on each gable
                for (int k = front ? 0 : 1; k < 4; k += 2) holes[k].Add(new Hole(0f, 0.24f, round - 0.24f, round + 0.24f, number, Hole.Round));
                m.Place = stands;
                Walled(m, holes, walls, shutter, wide, deep, 0.3f, high, top, front);
                Entered(m, new Vector3(middle, 0.3f, face), porch, holes[0]);
            }
            m.Place = ridge; // a small one under the roof on each gable
            if (holes == null) foreach (float turn in new[] { 0f, 180f })
            {
                m.Place = ridge * Model.Turn(Vector3.Zero, turn);
                m.Glow = Model.Part(number, 15) < 0.6f ? 1f : 0f;
                m.Pebble(Pane, new Vector3(0f, high + 0.2f * across * steep, 0.5f * along), new Vector3(0.21f, 0.21f, 0.03f)); m.Glow = 0f;
                Vector3[] round = new Vector3[9];
                for (int i = 0; i < 9; i++) round[i] = new Vector3(0.22f * Mathf.Sin(Mathf.Tau * i / 8f), high + 0.2f * across * steep + 0.22f * Mathf.Cos(Mathf.Tau * i / 8f), 0.5f * along + 0.01f);
                m.Tube(Cream, 0.035f, 0.035f, round);
            }
            m.Place = stands;
            if (Model.Part(number, 16) < 0.6f) // a bush beside the wall
                for (int i = 0; i < 3; i++) m.Bush(Green.Darkened(0.1f * i), new Vector3(-Mathf.Sign(middle + 0.01f) * (0.5f * wide - 0.25f - 0.4f * i), 0.25f, face + 0.25f), new Vector3(0.36f, 0.36f - 0.05f * i, 0.3f), 0.12f, number + i);
            return smokes;
        }

        private static void Door(Model m, Vector3 at, Color color, Color? roof, Color wall)
        {
            m.Boards(at, one: true); m.Cut(Cream, at, 0.14f, 0.03f, Model.Arch(1.12f, 2.0f));
            m.Boards(at); m.Cut(color, at + new Vector3(0f, 0f, 0.05f), 0.1f, 0.02f, Model.Arch(0.88f, 1.86f)); m.Boards(null);
            for (int i = -1; i <= 1 && !Style.Now.Real; i += 2) m.Block(color.Darkened(0.2f), at + new Vector3(i * 0.15f, 0.1f, 0.1f), new Vector3(0.02f, 1.4f, 0.02f), 0.005f);
            m.Pebble(new Color("e9bd55"), at + new Vector3(0.3f, 0.9f, 0.13f), Vector3.One * 0.045f, 0f, 0, 1);
            m.Block(Stone.Lightened(0.15f), at + new Vector3(0f, -0.35f, 0.35f), new Vector3(1.3f, 0.3f, 0.6f), 0.05f);
            Porch(m, at, roof);
            Lit(m, at + new Vector3(0.78f, 1.45f, 0.14f), 0.55f);
        }

        /// <summary>A small roof over a door.</summary>
        private static void Porch(Model m, Vector3 at, Color? roof)
        {
            if (roof is Color tiles)
            {
                Transform3D stands = m.Place;
                m.Place = stands * Model.Turn(at + new Vector3(0f, 2.15f, 0.3f), 0f, 24f);
                m.Block(tiles, Vector3.Zero, new Vector3(1.5f, 0.09f, 0.8f));
                m.Place = stands;
                for (int i = -1; i <= 1; i += 2) m.Tube(Wood, 0.035f, 0.035f, at + new Vector3(i * 0.6f, 1.7f, 0f), at + new Vector3(i * 0.6f, 2.02f, 0.5f));
            }
        }

        private static void Window(Model m, Vector3 at, Color shutter, int number)
        {
            const float Wide = 0.62f, High = 0.82f;
            m.Boards(at + Vector3.Down * 0.3f, one: true); m.Block(Cream, at + new Vector3(0f, -0.06f, 0f), new Vector3(Wide + 0.16f, High + 0.14f, 0.1f), 0.025f);
            m.Boards(null); m.Glow = Model.Part(number, 1) < 0.72f ? 1f : 0f;
            m.Block(Pane, at + new Vector3(0f, 0.01f, 0.035f), new Vector3(Wide, High, 0.05f), 0.01f); m.Glow = 0f; m.Boards(at + Vector3.Down * 0.3f); // so high up no boot scuffs the paint
            m.Block(Cream, at + new Vector3(0f, 0.01f, 0.055f), new Vector3(0.045f, High, 0.04f), 0.01f);
            m.Block(Cream, at + new Vector3(0f, 0.5f * High, 0.055f), new Vector3(Wide, 0.045f, 0.04f), 0.01f);
            for (int side = -1; side <= 1; side += 2) m.Block(shutter, at + new Vector3(side * (Wide * 0.5f + 0.24f), -0.04f, 0.02f), new Vector3(0.28f, High + 0.1f, 0.07f), 0.02f);
            if (Model.Part(number, 2) > 0.4f) { m.Block(Cream.Darkened(0.1f), at + new Vector3(0f, -0.13f, 0.08f), new Vector3(Wide + 0.3f, 0.07f, 0.2f), 0.02f); m.Boards(null); return; }
            m.Boards(null);
            m.Block(Wood, at + new Vector3(0f, -0.24f, 0.14f), new Vector3(Wide + 0.2f, 0.18f, 0.22f), 0.03f); // flowers
            Color flowers = new[] { new Color("e2574c"), new Color("f2c14e"), new Color("e58fb0") }[number & 1];
            for (int i = 0; i < 5; i++) m.Bush(i % 2 == 0 ? flowers : Green, at + new Vector3(0.15f * (i - 2), -0.04f, 0.16f), new Vector3(0.1f, 0.09f, 0.09f), 0.1f, i, 1);
        }

        /// <summary>A small lantern into a Model, its foot there: it shines at night.</summary>
        public static void Lit(Model m, Vector3 at, float size = 1f)
        {
            Color iron = new Color("3a3f4a");
            m.Turned(iron, at, 0.01f, new Vector2(0.12f, 0f) * size, new Vector2(0.14f, 0.05f) * size, new Vector2(0.05f, 0.07f) * size);
            m.Glow = 1.1f; m.Turned(new Color("f6e3b0"), at, 0.03f * size, new Vector2(0.09f, 0.06f) * size, new Vector2(0.12f, 0.3f) * size); m.Glow = 0f;
            m.Turned(iron, at, 0.02f * size, new Vector2(0.17f, 0.3f) * size, new Vector2(0.06f, 0.42f) * size, new Vector2(0.03f, 0.48f) * size);
            for (int i = 0; i < 4; i++) { float x = i < 2 ? 0.1f : -0.1f, z = i % 2 == 0 ? 0.1f : -0.1f; m.Tube(iron, 0.012f * size, 0.012f * size, at + new Vector3(x, 0.05f, z) * size, at + new Vector3(x, 0.31f, z) * size); }
        }

        /// <summary>A tree that moves in the wind. The number: which one of its kind, how large, how turned.</summary>
        public MeshInstance3D Tree(Vector3 at, Trees kind, int number, Color? leaves = null)
        {
            Mesh tree = TreeMesh(kind, number % 4, leaves); MeshInstance3D made = Put(tree, tree.SurfaceGetMaterial(0) == Crown ? null : Standing, at);
            made.RotationDegrees = new Vector3(0f, 360f * Model.Part(number, 41), 0f);
            made.Scale = Vector3.One * Mathf.Lerp(0.8f, 1.25f, Model.Part(number, 42));
            if (_firs.ContainsKey(tree)) Needles(at, 1.4f + 2f * made.Scale.X);
            return made;
        }

        private readonly System.Collections.Generic.Dictionary<(Trees, int, Color?), Mesh> _trees = new System.Collections.Generic.Dictionary<(Trees, int, Color?), Mesh>();

        /// <summary>The same as a mesh, its foot at 0,0,0 and about 4 high: for a wood of hundreds in one MultiMesh. own: the colour of its leaves, such as red and gold in autumn.</summary>
        public Mesh TreeMesh(Trees kind, int number, Color? own = null)
        {
            if (_trees.TryGetValue((kind, number, own), out Mesh there)) return there;
            if (Style.Now.Real) return _trees[(kind, number, own)] = Grown(kind, number, own);
            Model m = new Model();
            Color bark = new Color("7a5a44"), leaves = own ?? new[] { new Color("7ba650"), new Color("8fb356"), new Color("5f9455"), new Color("a3b457") }[number & 3];
            float Any(int what, float from, float to) { return Mathf.Lerp(from, to, Model.Part(number * 7 + (int)kind, what)); }
            if (kind == Trees.Fir)
            {
                Color green = own ?? new[] { new Color("3f7357"), new Color("4a7f5a"), new Color("37695a"), new Color("557f52") }[number & 3];
                m.Turned(bark, Vector3.Zero, 0.03f, new Vector2(0.2f, -0.3f), new Vector2(0.13f, 0.9f));
                int floors = 4 + (number & 1);
                for (int i = 0; i < floors; i++)
                {
                    float up = i / (float)floors, r = Mathf.Lerp(1.15f, 0.42f, up), y = 0.65f + 3.1f * up;
                    m.Sway = 0.015f + 0.05f * up;
                    m.Place = Model.Turn(new Vector3(Any(i, -0.04f, 0.04f), y, 0f), 50f * i, Any(i + 9, -5f, 5f));
                    m.Turned(green.Lightened(0.07f * i), Vector3.Zero, 0.1f, new Vector2(r * 0.55f, 0.1f), new Vector2(r, 0f), new Vector2(r * 0.55f, 0.55f), new Vector2(0.05f, 1.35f));
                }
            }
            else if (kind == Trees.Birch)
            {
                Color white = new Color("eee9df");
                m.Tube(white, 0.11f, 0.05f, new Vector3(0f, -0.3f, 0f), new Vector3(0.05f, 1.2f, 0f), new Vector3(Any(1, -0.15f, 0.15f), 3.2f, 0.05f));
                for (int i = 0; i < 5; i++) m.Pebble(bark.Darkened(0.4f), new Vector3(0.03f, 0.3f + 0.42f * i, 0.085f - 0.008f * i), new Vector3(0.06f, 0.025f, 0.02f), 0f, 0, 1);
                m.Sway = 0.06f;
                leaves = leaves.Lerp(new Color("d9c45a"), 0.3f);
                m.Pebble(leaves, new Vector3(0.05f, 2.9f, 0f), new Vector3(0.7f, 1.3f, 0.66f), 0.13f, number, 3);
                for (int i = 0; i < 6; i++) // and round it smaller ones, as its twigs hang
                {
                    float turn = i * 2.4f + Any(3, 0f, 6f), off = 0.5f - 0.05f * i;
                    m.Pebble(leaves.Lightened(0.03f * i), new Vector3(0.05f + off * Mathf.Cos(turn), 1.95f + 0.34f * i, off * Mathf.Sin(turn)), new Vector3(0.4f, 0.52f, 0.4f) * (1f - 0.06f * i), 0.13f, number * 7 + i, 2);
                }
            }
            else
            {
                m.Turned(bark, Vector3.Zero, 0.2f, new Vector2(0.34f, -0.3f), new Vector2(0.17f, 0.35f), new Vector2(0.14f, 1.9f));
                m.Tube(bark, 0.09f, 0.05f, new Vector3(0f, 1.2f, 0f), new Vector3(0.45f, 1.7f, 0.1f), new Vector3(0.7f, 2.2f, 0.1f));
                m.Sway = 0.035f;
                m.Pebble(leaves, new Vector3(0f, 2.75f, 0f), new Vector3(1.2f, 1.0f, 1.15f), 0.13f, number, 3);
                for (int i = 0; i < 4; i++)
                {
                    float turn = Mathf.Tau * (i / 4f + Model.Part(number, 1));
                    m.Pebble(i == 0 ? leaves.Lightened(0.1f) : leaves.Darkened(0.06f * i), new Vector3(Mathf.Sin(turn) * 0.75f, Any(i + 3, 2.2f, 3.1f), Mathf.Cos(turn) * 0.75f), Vector3.One * Any(i + 8, 0.55f, 0.8f), 0.14f, number * 5 + i, 2);
                }
            }
            return _trees[(kind, number, own)] = m.Mesh();
        }

        /// <summary>A bench to sit on: 0.45 high, as Sits takes it.</summary>
        public MeshInstance3D Bench(Vector3 at, float turn = 0f) { Model m = new Model(); BenchModel(m); return Put(m, at, turn); }

        private static void BenchModel(Model m)
        {
            for (int i = 0; i < 3; i++) m.Block(Wood.Lightened(0.06f * i), new Vector3(0f, 0.39f, 0.19f - 0.17f * i), new Vector3(1.7f, 0.06f, 0.15f), 0.02f);
            for (int i = 0; i < 2; i++) m.Block(Wood.Lightened(0.05f * i), new Vector3(0f, 0.6f + 0.17f * i, -0.27f - 0.03f * i), new Vector3(1.7f, 0.13f, 0.05f), 0.02f);
            for (int side = -1; side <= 1; side += 2)
            {
                m.Block(Stone, new Vector3(side * 0.65f, -0.2f, 0f), new Vector3(0.14f, 0.59f, 0.46f), 0.03f);
                m.Tube(Wood, 0.035f, 0.03f, new Vector3(side * 0.65f, 0.35f, -0.23f), new Vector3(side * 0.65f, 0.9f, -0.33f));
            }
        }

        /// <summary>Along these points, never quite straight.</summary>
        public MeshInstance3D Fence(int number, params Vector3[] line)
        {
            Model m = new Model();
            Color wood = new Color("b79a78");
            int post = 0;
            for (int i = 0; i + 1 < line.Length; i++)
            {
                Vector3 way = line[i + 1] - line[i], flat = new Vector3(way.X, 0f, way.Z);
                int parts = Mathf.Max(1, Mathf.RoundToInt(way.Length() / 1.3f));
                Basis turned = new Basis(Vector3.Up, Mathf.Atan2(flat.X, flat.Z));
                for (int k = 0; k <= parts; k++, post++)
                {
                    Vector3 at = line[i].Lerp(line[i + 1], k / (float)parts);
                    if (k < parts || i + 2 == line.Length)
                    {
                        m.Place = new Transform3D(turned * new Basis(Vector3.Back, 0.1f * (Model.Part(number, post) - 0.5f)), at);
                        m.Block(wood.Darkened(0.12f * Model.Part(number, post + 99)), new Vector3(0f, -0.2f, 0f), new Vector3(0.12f, 1.05f + 0.1f * Model.Part(number, post + 50), 0.12f), 0.03f);
                    }
                    m.Place = Transform3D.Identity;
                    if (k == parts) continue;
                    Vector3 next = line[i].Lerp(line[i + 1], (k + 1) / (float)parts);
                    foreach (float y in new[] { 0.32f, 0.64f }) m.Tube(wood.Lightened(0.08f), 0.035f, 0.035f, at + Vector3.Up * (y + 0.05f * Model.Part(number, post + 7)), next + Vector3.Up * (y + 0.05f * Model.Part(number, post + 8)));
                }
            }
            return Put(m.Mesh(), Standing, Vector3.Zero);
        }

        /// <summary>Planks on posts, from the land out into the water. The y of both is the height of the planks.</summary>
        public MeshInstance3D Jetty(Vector3 from, Vector3 to, float wide = 1.8f, int number = 1)
        {
            Model m = new Model();
            Color wood = new Color("a98a68");
            Vector3 way = to - from;
            float far = way.Length(), flat = new Vector2(way.X, way.Z).Length();
            Transform3D level = new Transform3D(new Basis(Vector3.Up, Mathf.Atan2(way.X, way.Z)), from), along = level.RotatedLocal(Vector3.Right, -Mathf.Atan2(way.Y, flat)); // down to the water, and its posts stand upright
            m.Place = along;
            int planks = Mathf.RoundToInt(far / 0.34f), posts = Mathf.Max(1, Mathf.RoundToInt(far / 2.4f));
            for (int i = 0; i < planks; i++)
                m.Block(wood.Darkened(0.16f * Model.Part(number, i)), new Vector3(0.06f * (Model.Part(number, i + 200) - 0.5f), -0.09f, far * (i + 0.5f) / planks), new Vector3(wide, 0.09f, far / planks - 0.035f), 0.02f);
            for (int side = -1; side <= 1; side += 2)
            {
                m.Place = along;
                m.Block(wood.Darkened(0.3f), new Vector3(side * wide * 0.36f, -0.25f, far * 0.5f), new Vector3(0.14f, 0.16f, far), 0.02f);
                m.Place = level;
                for (int i = 0; i <= posts; i++)
                {
                    float tall = 0.35f + 0.25f * Model.Part(number, i * 2 + side + 60), y = way.Y * i / posts, z = flat * i / posts;
                    m.Turned(wood.Darkened(0.35f), new Vector3(side * (wide * 0.5f + 0.06f), y, z), 0.03f, new Vector2(0.11f, -1.8f), new Vector2(0.1f, tall));
                    m.Turned(new Color("d9cdb0"), new Vector3(side * (wide * 0.5f + 0.06f), y + tall - 0.16f, z), 0.01f, new Vector2(0.125f, 0f), new Vector2(0.125f, 0.06f));
                }
            }
            return Put(m, Vector3.Zero);
        }

        /// <summary>A boat with a sail that rocks on the water. Its foot is the water; its bow looks to the right. To sail it set its Place and Heading.</summary>
        public Boat Boat(Vector3 at, float turn, Color? sail = null, Color? hull = null)
        {
            Model m = new Model();
            Color side = hull ?? new Color("3f7a86"), wood = new Color("b98d5e"), cloth = sail ?? new Color("f4e6cb");
            Vector2[] line = Model.Hull(4.2f, 1.6f);
            m.Boards(new Vector3(0f, -0.3f, 0f), 1); m.Raised(side, new Vector3(0f, -0.3f, 0f), 0.78f, 0.06f, line, 0.72f); m.Boards(null);
            Vector3[] rim = new Vector3[line.Length + 1];
            for (int i = 0; i < rim.Length; i++) { Vector2 p = line[i % line.Length]; rim[i] = new Vector3(p.X, 0.53f + 0.28f * Mathf.Pow(Mathf.Max(0f, p.X / 2.1f), 2f), p.Y); }
            m.Tube(Cream, 0.07f, 0.07f, rim);
            m.Raised(wood.Darkened(0.25f), new Vector3(0f, 0.4f, 0f), 0.1f, 0.01f, Model.Hull(3.8f, 1.36f));
            foreach (float x in new[] { -1.2f, -0.1f }) m.Block(wood, new Vector3(x, 0.5f, 0f), new Vector3(0.34f, 0.1f, 1.3f));
            m.Tube(wood, 0.07f, 0.04f, new Vector3(0.55f, 0.3f, 0f), new Vector3(0.55f, 4.3f, 0f));
            m.Tube(wood, 0.045f, 0.035f, new Vector3(0.5f, 1.05f, 0f), new Vector3(-1.75f, 1.0f, 0f));
            m.Cloth(cloth, 0.28f, new Vector3(-1.7f, 1.12f, 0f), new Vector3(0.47f, 1.15f, 0f), new Vector3(0.5f, 4.15f, 0f), new Vector3(0.38f, 4.15f, 0f));
            m.Cloth(cloth.Darkened(0.06f), 0.18f, new Vector3(0.7f, 1.1f, 0f), new Vector3(2.05f, 0.85f, 0f), new Vector3(0.64f, 3.75f, 0f), new Vector3(0.62f, 3.75f, 0f));
            m.Cloth(side.Lerp(new Color("d9533f"), 0.8f), 0.05f, new Vector3(0.55f, 4.12f, 0f), new Vector3(0.05f, 4.22f, 0f), new Vector3(0.05f, 4.28f, 0f), new Vector3(0.55f, 4.38f, 0f));
            Boat made = new Boat { Mesh = m.Mesh(), Place = at, Heading = turn };
            AddChild(made);
            return Alive(made);
        }

        /// <summary>A lantern on a post. It lights the ground around it when Night comes.</summary>
        public Node3D Post(Vector3 at, float turn = 0f)
        {
            Model m = new Model();
            PostModel(m);
            Node3D made = Put(m, at, turn);
            Shines(new Vector3(0f, 2.5f, 0f), 7f, made);
            return made;
        }

        private static void PostModel(Model m)
        {
            m.Turned(new Color("3a3f4a"), Vector3.Zero, 0.03f, new Vector2(0.17f, -0.2f), new Vector2(0.15f, 0.14f), new Vector2(0.06f, 0.24f), new Vector2(0.045f, 2.35f));
            Lit(m, new Vector3(0f, 2.3f, 0f), 1.25f);
        }

        /// <summary>The light around a lantern, so far: when Night comes, and on the water, too.</summary>
        private void Shines(Vector3 at, float far, Node3D under)
        {
            Lamplight shine = new Lamplight { Of = this, Position = at, OmniRange = far, LightColor = new Color("ffb45e"), DistanceFadeEnabled = true, DistanceFadeBegin = 45f, DistanceFadeLength = 10f };
            under.AddChild(shine);
            _lamps.Add((shine, 1.7f));
            Alive(shine);
        }

        /// <summary>A flag on a pole. It looks where the wind goes, and hangs when there is none.</summary>
        public Node3D Flag(Vector3 at, Color color, float high = 4f, Color? stripe = null, Node3D under = null)
        {
            Node3D made = Group(at, under);
            Model pole = new Model();
            pole.Turned(Wood, Vector3.Zero, 0.02f, new Vector2(0.06f, -0.3f), new Vector2(0.035f, high));
            pole.Pebble(new Color("e9bd55"), new Vector3(0f, high + 0.05f, 0f), Vector3.One * 0.07f, 0f, 0, 1);
            Put(pole, Vector3.Zero, 0f, made);
            float wide = high * 0.36f, tall = high * 0.24f;
            Model cloth = new Model();
            for (int i = 0; i < 3; i++)
            {
                float top = high - 0.08f - tall * i / 3f, low = top - tall / 3f;
                cloth.Cloth(i == 1 ? stripe ?? color : color, 0f, new Vector3(wide, top, 0f), new Vector3(wide, low, 0f), new Vector3(0f, low, 0f), new Vector3(0f, top, 0f), 0.14f);
            }
            Alive(new Waver(this, Put(cloth, Vector3.Zero, 0f, made)));
            return made;
        }

        /// <summary>Washing on a line between two posts, or between what stands there already: shirts, cloths and trousers that flap in the wind.</summary>
        public MeshInstance3D Washing(Vector3 from, Vector3 to, int number = 1, bool posts = true, float high = 2f)
        {
            Model m = new Model();
            Vector3 way = to - from;
            float far = new Vector2(way.X, way.Z).Length();
            m.Place = new Transform3D(new Basis(Vector3.Up, -Mathf.Atan2(way.Z, way.X)), from);
            Vector3 On(float x) { float t = x / far; return new Vector3(x, high + way.Y * t - 0.5f * t * (1f - t), 0f); }
            if (posts) foreach (float x in new[] { 0f, far }) m.Turned(Wood, On(x) - Vector3.Up * (high + 0.2f), 0.02f, new Vector2(0.07f, 0f), new Vector2(0.05f, high + 0.3f));
            m.Tube(new Color("d9cdb0"), 0.012f, 0.012f, On(0f), On(far * 0.25f), On(far * 0.5f), On(far * 0.75f), On(far));
            Color[] dyes = { Cream, new Color("c9574a"), new Color("7fa7bd"), new Color("e3b45c"), Cream.Darkened(0.06f), new Color("8fae7a") };
            int n = 0;
            for (float x = 0.45f; x < far - 0.7f; n++)
            {
                float wide = 0.45f + 0.45f * Model.Part(number, n), tall = 0.5f + 0.35f * Model.Part(number, n + 40);
                Color dye = dyes[Mathf.PosMod(number + n * 5, dyes.Length)];
                Vector3 a = On(x), b = On(x + wide);
                void Piece(float left, float right, float top, float foot, float flaps)
                {
                    Vector3 In(float u, float v) { return a.Lerp(b, u) - Vector3.Up * tall * v; }
                    m.Cloth(dye, 0f, In(left, foot), In(right, foot), In(right, top), In(left, top), flaps);
                }
                int kind = (int)(3f * Model.Part(number, n + 80));
                if (kind == 0) Piece(0f, 1f, 0f, 1f, 0.12f); // a cloth
                else if (kind == 1) { Piece(0.2f, 0.8f, 0f, 1f, 0.12f); Piece(0f, 0.2f, 0.02f, 0.4f, 0.05f); Piece(0.8f, 1f, 0.02f, 0.4f, 0.05f); } // a shirt
                else { Piece(0.1f, 0.9f, 0f, 0.35f, 0.04f); Piece(0.1f, 0.47f, 0f, 1.2f, 0.14f); Piece(0.53f, 0.9f, 0f, 1.2f, 0.13f); } // trousers
                x += wide + 0.22f;
            }
            return Put(m, Vector3.Zero);
        }

        /// <summary>A line between two places, which sags by so many metres: of a kite, a boat, a lead, a tent. Its ends may be nodes, and then it goes along with them by itself:
        /// _space.Line(_girl.Fist, _kite.Ring, 0.3f). Otherwise, when one of them moves, in each Live: _line.Go(from, to).</summary>
        public Cord Line(Vector3 from, Vector3 to, float sag = 0.1f, Color? color = null) { Cord made = new Cord(from, to, sag, color ?? Cream); AddChild(made); return made; }

        public Cord Line(Node3D from, Node3D to, float sag = 0.1f, Color? color = null)
        {
            Cord made = new Cord(from.GlobalPosition, to.GlobalPosition, sag, color ?? Cream) { From = from, To = to };
            AddChild(made);
            _alive.Insert(0, made); // behind all others, or its end would be where the hand has just been
            return made;
        }

        /// <summary>A kite of cloth in the wind, so high, in one to four colours. It sways by itself. Turn it with its RotationDegrees, and its line is tied to its Ring.</summary>
        public Kite Kite(Vector3 at, float high = 1.3f, params Color[] colors)
        {
            Kite made = new Kite(high, colors.Length > 0 ? colors : new[] { Style.Now.Real ? Dusty : Cream }) { Position = at };
            AddChild(made);
            return Alive(made);
        }
        private static readonly Color Dusty = new Color("c8564a");

        private sealed class Waver : ILive // a flag turns into the wind
        {
            private readonly Space _space; private readonly Node3D _cloth;
            public Waver(Space space, Node3D cloth) { _space = space; _cloth = cloth; }
            public void Step(int tick)
            {
                if (!IsInstanceValid(_cloth) || _space.Wind.Length() < 0.05f) return;
                _cloth.GlobalRotation = new Vector3(0f, -Mathf.Atan2(_space.Wind.Y, _space.Wind.X) + 0.12f * Mathf.Sin(tick * 0.021f), 0f);
            }
            void ILive.Past(int tick) { }
        }

        private Mesh _smoke;

        /// <summary>It rises there from now on: above a chimney, a fire, a pot.</summary>
        public MeshInstance3D Smoke(Vector3 at, Node3D under = null)
        {
            if (_smoke == null)
            {
                List<Vector3> points = new List<Vector3>(), normals = new List<Vector3>();
                List<Color> own = new List<Color>();
                List<int> corners = new List<int>();
                for (int i = 0; i < 9; i++)
                    foreach (int k in new[] { 0, 1, 3, 0, 3, 2 })
                    {
                        corners.Add(points.Count); points.Add(Vector3.Zero); normals.Add(Vector3.Up); own.Add(new Color(k % 2, k / 2, i / 9f));
                    }
                _smoke = Shape(points, normals, own, corners);
            }
            MeshInstance3D made = Put(_smoke, Smokes, at, under, false);
            made.ExtraCullMargin = 8f;
            return made;
        }

        /// <summary>Here is something to do: a golden mark that turns and dances. Visible = false when it is done. For a figure: _man.Wants = true.</summary>
        public Mark Mark(Vector3 at) { Mark made = new Mark { Position = at }; AddChild(made); return Alive(made); }

        /// <summary>Something that can be taken glints there. Visible = false when it is taken.</summary>
        public MeshInstance3D Glint(Vector3 at, Node3D under = null)
        {
            MeshInstance3D made = Put(Star, Glints, at, under, false);
            made.ExtraCullMargin = 1f;
            return made;
        }

        private static readonly Mesh Star = new QuadMesh { Size = Vector2.One };

        // Nine soft puffs in one mesh: each rises, grows, goes with the wind and fades. Which corner of its card a point is, and its own time, is in its colour.
        private static readonly ShaderMaterial Smokes = new ShaderMaterial { Shader = new Shader { Code = @"shader_type spatial; render_mode unshaded, shadows_disabled, depth_draw_never, cull_disabled, skip_vertex_transform;
uniform float now = 0.0; uniform vec3 sun = vec3(0.54, 0.81, 0.36); uniform vec3 lit = vec3(1.0);
varying float there; varying vec2 card; varying float own;
" + Noise + Breeze + Puffs + @"
void vertex() {
  vec3 at = MODEL_MATRIX[3].xyz;
  float t = fract(now * 0.1 + COLOR.b + at.x * 0.37), size = 0.16 + 0.62 * t;
  own = COLOR.b; card = COLOR.rg * 2.0 - 1.0; there = smoothstep(0.0, 0.08, t) * smoothstep(1.0, 0.35, t) * 0.6;
  at += wind * (2.4 * t * t) + vec3(0.1 * sin(now + 7.0 * own), 2.3 * t, 0.15 * sin(4.0 * t + at.z));
  VERTEX = (VIEW_MATRIX * vec4(at, 1.0)).xyz + vec3(card * size, 0.0); NORMAL = vec3(0.0, 0.0, 1.0);
}
void fragment() { vec4 seen = ball(card, own, sun, INV_VIEW_MATRIX); ALBEDO = vec3(0.86, 0.85, 0.84) * seen.rgb * lit; ALPHA = seen.a * there; }" } };

        // A star of four rays that always looks at the camera and flares now and then.
        private static readonly ShaderMaterial Glints = new ShaderMaterial { Shader = new Shader { Code = @"shader_type spatial; render_mode unshaded, blend_add, depth_draw_never, shadows_disabled, cull_disabled, fog_disabled;
uniform float now = 0.0;
varying float flare;
void vertex() {
  vec3 at = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
  flare = 0.55 + 0.45 * pow(max(0.0, sin(now * 2.6 + at.x * 3.0 + at.z * 5.0)), 3.0);
  VERTEX *= 0.4 + 0.5 * flare;
  MODELVIEW_MATRIX = VIEW_MATRIX * mat4(INV_VIEW_MATRIX[0], INV_VIEW_MATRIX[1], INV_VIEW_MATRIX[2], MODEL_MATRIX[3]);
}
void fragment() {
  vec2 p = abs(UV - 0.5) * 2.0;
  float rays = max(0.0, 1.0 - (sqrt(p.x) + sqrt(p.y))), middle = pow(max(0.0, 1.0 - length(p)), 3.0);
  ALBEDO = (vec3(1.0, 0.9, 0.55) * rays * 2.6 + vec3(1.0, 0.72, 0.3) * middle * 0.9) * flare;
}" } };
    }

    /// <summary>Made with _space.Boat(...). Where it is (Place) and where its bow looks (Heading, in degrees) may be set in each Live; it rocks by itself.</summary>
    public sealed partial class Boat : MeshInstance3D, ILive
    {
        public Vector3 Place;
        public float Heading;

        public void Past(int tick) { }

        public void Step(int tick)
        {
            float t = tick / 60f + Place.X * 0.3f;
            Position = Place + Vector3.Up * 0.05f * Mathf.Sin(t * 1.3f);
            Rotation = new Vector3(0.05f * Mathf.Sin(t * 0.9f), Mathf.DegToRad(Heading), 0.03f * Mathf.Sin(t * 1.3f + 1f));
        }
    }

    /// <summary>The light of a lantern: on when it is dark.</summary>
    public sealed partial class Lamplight : OmniLight3D, ILive
    {
        public Space Of;
        public void Past(int tick) { }
        public void Step(int tick) { Visible = Of.Night > 0.02f; LightEnergy = Of.Night * (1.7f + 0.08f * Mathf.Sin(tick * 0.11f + Position.X)); }
    }

    /// <summary>The mark above whoever has something to say. Made with _space.Mark(...) or _man.Wants = true.</summary>
    public sealed partial class Mark : MeshInstance3D, ILive
    {
        private static Mesh _shape;
        internal static float Loud = 1f; // while a great moment is shown there are none
        private Vector3? _at;

        public Mark()
        {
            if (_shape == null)
            {
                Model m = new Model { Glow = -0.45f };
                Color gold = new Color("ffcf4a");
                m.Turned(gold, Vector3.Zero, 9f, new Vector2(0.02f, 0.17f), new Vector2(0.05f, 0.2f), new Vector2(0.1f, 0.46f), new Vector2(0.06f, 0.54f), new Vector2(0.01f, 0.55f));
                m.Pebble(gold, new Vector3(0f, 0.07f, 0f), Vector3.One * 0.065f);
                _shape = m.Mesh();
            }
            Mesh = _shape;
            CastShadow = ShadowCastingSetting.Off;
        }

        public void Past(int tick) { _at ??= Position; }

        public void Step(int tick)
        {
            _at ??= Position;
            float hop = Mathf.Abs(Mathf.Sin(tick * 0.055f));
            Position = _at.Value + Vector3.Up * 0.12f * hop;
            Scale = new Vector3(1f + 0.12f * (1f - hop), 0.9f + 0.1f * hop, 1f + 0.12f * (1f - hop)) * Mathf.Max(0.001f, Loud);
            Rotation = new Vector3(0f, tick * 0.03f, 0f);
        }
    }
}
