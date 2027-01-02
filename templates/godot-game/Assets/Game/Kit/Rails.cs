// A way of the rules (Assets/Sim/Track.cs) in the picture, and what runs on it. In Begin, after _space.Land(...):
//   _space.Rails(Isle.Line);                                  bed, sleepers and rails, and by themselves the bridges with their arches and the tunnels with their mouths
//   _engine = _space.Engine(Isle.Line, green);   _coach = _space.Coach(Isle.Line, red);   _cart = _space.Cart(Isle.Line, brown);
//   _space.Halt(Isle.Line, "the vineyard");                   a platform with its name; one stands on it at _space.At(X, Z, Space.Platform)
//   _space.Road(Isle.Line, grey);   _space.Rope(Isle.Line) and _space.Cabin(Isle.Line, red)      the same without rails: a road; a cable car, whose points have heights
//   _space.Wagon(Isle.Line, 3f, model, 0.35f)                 a thing of your own on two axles 3 m apart, with wheels of that radius (0: none, as a boat). Its foot is the top of the rail
//   _space.Row(Isle.Line.Beside(25, 3, 0, Isle.Line.Long), mesh)      what rushes past close beside it: one shape at all these places
// In Live: _engine.Go(g.Train.At - 3400);  the middle of the thing is there, its wheels turn as far as it went, and it lies in the bend and on the slope as it has to
//   _coach.Body       what is put under it goes along: _space.Put(model, at, 0f, _coach.Body). Its front is +z, its floor at _coach.Floor
//   _coach.Takes(_girl);   _girl.Go(_coach.In(g.Right, g.Ahead));      somebody is in the carriage, by the numbers that the rules have: right and ahead of its middle
//   _coach.Out(_girl);     and from then on she goes by places of the world again     _coach.World(place)   where a place in it is in the world: for the camera, for Eyes

using System;
using System.Collections.Generic;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Model
    {
        /// <summary>An outline (x to the right, y up) drawn along many places: a rail, a wall, a pipe. Each of its edges is seen from its right side: a floor goes from the right to the left.</summary>
        public void Swept(Color color, IReadOnlyList<Transform3D> way, params Vector2[] outline)
        {
            Transform3D place = Place;
            for (int e = 0; e + 1 < outline.Length; e++)
            {
                Vector2 normal = Right(outline[e + 1] - outline[e]);
                int first = _points.Count;
                foreach (Transform3D there in way)
                {
                    Place = place * there;
                    Point(new Vector3(outline[e].X, outline[e].Y, 0f), new Vector3(normal.X, normal.Y, 0f), color);
                    Point(new Vector3(outline[e + 1].X, outline[e + 1].Y, 0f), new Vector3(normal.X, normal.Y, 0f), color);
                }
                for (int i = 0; i + 1 < way.Count; i++) Quad(first + 2 * i, first + 2 * i + 1, first + 2 * i + 3, first + 2 * i + 2);
            }
            Place = place;
        }
    }

    /// <summary>Something that runs on a way, in one piece between its two axles. Made with _space.Wagon, Engine, Coach or Cart.</summary>
    public sealed partial class Wagon : Node3D
    {
        /// <summary>What goes along with it is put under this.</summary>
        public readonly Node3D Body = new Node3D();
        /// <summary>How high the floor is on which one stands in it.</summary>
        public float Floor;
        /// <summary>How far it has gone since the last tick, in metres.</summary>
        public float Moved { get; private set; }
        /// <summary>Is there a hill over it?</summary>
        public bool InTunnel { get { return _at is int at && _line.Is(at) == Runs.Tunnel; } }
        /// <summary>What can be taken off to look into it: _coach.Roof.Visible = false. An engine has one over its driver.</summary>
        public MeshInstance3D Roof;

        /// <summary>It stays upright on a slope, as what hangs on a rope does.</summary>
        public bool Upright;

        private readonly Track _line;
        private readonly float _axles;
        private readonly List<(Node3D What, float Radius)> _wheels = new List<(Node3D, float)>();
        private readonly List<(Node3D What, Vector3 At, float Crank)> _rods = new List<(Node3D, Vector3, float)>();
        private float _round, _rock;
        private int? _at;

        public Wagon(Track line, float axles) { _line = line; _axles = axles; AddChild(Body); }

        internal void Wheel(Node3D what, float radius) { _wheels.Add((what, radius)); }
        internal void Rod(Node3D what, Vector3 at, float crank) { _rods.Add((what, at, crank)); }

        /// <summary>In each Live: its middle is so far along the way, in thousandths of a metre.</summary>
        public void Go(int at)
        {
            Moved = (at - (_at ?? at)) / 1000f; _at = at;
            Transform3D lies = Space.Lies(_line.Car(at, (int)(_axles * 1000f)));
            Transform = Upright ? new Transform3D(new Basis(lies.Basis.X, Vector3.Up, lies.Basis.X.Cross(Vector3.Up)), lies.Origin) : lies;
            foreach ((Node3D what, float radius) in _wheels) what.RotateX(Moved / radius);
            if (_wheels.Count > 0) _round += Moved / _wheels[0].Radius;
            foreach ((Node3D what, Vector3 place, float crank) in _rods) what.Position = place + new Vector3(0f, -Mathf.Sin(_round), Mathf.Cos(_round)) * crank;
            _rock = Ease.To(_rock, Mathf.Min(1f, Mathf.Abs(Moved) * 6f), 0.05f); // it rocks a little, more when it is fast
            float s = at / 1000f;
            Body.Rotation = new Vector3(0.0016f * Mathf.Sin(s * 1.1f), 0f, 0.006f * Mathf.Sin(s * 0.43f) + 0.003f * Mathf.Sin(s * 1.27f)) * _rock;
            Body.Position = new Vector3(0f, 0.008f * Mathf.Sin(s * 0.9f) * _rock, 0f);
        }

        /// <summary>A place in it for Go of somebody who is in it, and for Put: so far to its right and ahead of its middle, as the rules have it in thousandths, and so high above the floor.</summary>
        public Vector3 In(int right, int ahead, float up = 0f) { return new Vector3(-right / 1000f, Floor + up, ahead / 1000f); }

        /// <summary>Where in the world a place in it is.</summary>
        public Vector3 World(Vector3 inside) { return GlobalTransform * Body.Transform * inside; }

        /// <summary>From now on somebody is in here: Go, Eyes and PointsAt are places in it.</summary>
        public void Takes(Walker who) { if (who.GetParent() != Body) who.Moves(Body, null); }

        /// <summary>And from now on in the world again.</summary>
        public void Out(Walker who) { if (who.GetParent() == Body) who.Moves(GetParent<Space>(), GetParent<Space>().High); }
    }

    public sealed partial class Space
    {
        private const float Arch1 = 2.35f, Top = 4.6f, Sleeper = 0.7f; // a tunnel: half as wide, and so high over the rail
        private static readonly Color Ballast = new Color("a89c8c"), Iron = new Color("6c6f78"), Tarred = new Color("5d4738"), Inside = new Color("4a4650");

        /// <summary>Where a place of a way lies and how it is turned: +z ahead, +x to its left.</summary>
        internal static Transform3D Lies(Track.Place at)
        {
            Vector3 ahead = new Vector3(at.ToX, at.ToUp, at.ToZ).Normalized(), left = Vector3.Up.Cross(ahead).Normalized();
            return new Transform3D(new Basis(left, ahead.Cross(left), ahead), new Vector3(at.X, at.High, at.Z) / 1000f);
        }

        /// <summary>The same, but what stands upright stays so: for walls and piers.</summary>
        private static Transform3D Stands(Track.Place at)
        {
            Vector3 ahead = new Vector3(at.ToX, 0f, at.ToZ).Normalized();
            return new Transform3D(new Basis(Vector3.Up.Cross(ahead), Vector3.Up, ahead + Vector3.Up * (at.ToUp / 1000f)), new Vector3(at.X, at.High, at.Z) / 1000f);
        }

        private static List<Transform3D> Between(Track line, int from, int to, int every, Func<Track.Place, Transform3D> how)
        {
            List<Transform3D> all = new List<Transform3D>();
            int many = Math.Max(1, (to - from + every / 2) / every);
            for (int i = 0; i <= many; i++) all.Add(how(line.At(from + (int)((long)(to - from) * i / many))));
            return all;
        }

        /// <summary>The pieces of a way that are this, from where to where.</summary>
        private static IEnumerable<(int From, int To)> Pieces(Track line, Runs what)
        {
            for (int s = 0, from = -1; s <= line.Long + 1000; s += 1000)
            {
                bool there = s <= line.Long && line.Is(s) == what;
                if (there && from < 0) from = s;
                if (!there && from >= 0) { yield return (from, Math.Min(line.Long, s)); from = -1; }
            }
        }

        /// <summary>Draws a way with rails. Its bridges and tunnels come by themselves. stone: what they are built of.</summary>
        public void Rails(Track line, Color? stone = null)
        {
            const int Piece = 48000;
            BoxMesh sleeper = new BoxMesh { Size = new Vector3(1.9f, 0.14f, 0.26f) };
            for (int from = 0; from < line.Long; from += Piece)
            {
                int to = Math.Min(line.Long, from + Piece);
                List<Transform3D> way = Between(line, from, to, 2000, Lies);
                Transform3D back = new Transform3D(Basis.Identity, way[way.Count / 2].Origin);
                for (int i = 0; i < way.Count; i++) way[i] = back.AffineInverse() * way[i];
                Model m = new Model();
                float half = Mathf.Max(1.3f, line.Wide / 2000f - 0.5f);
                m.Swept(Ballast, way, new Vector2(-half, -0.2f), new Vector2(-half - 0.9f, -0.9f));
                m.Swept(Ballast.Darkened(0.06f), way, new Vector2(half, -0.2f), new Vector2(-half, -0.2f));
                m.Swept(Ballast, way, new Vector2(half + 0.9f, -0.9f), new Vector2(half, -0.2f));
                for (int side = -1; side <= 1; side += 2)
                {
                    m.Swept(Iron, way, new Vector2(side * 0.5f - 0.035f, 0f), new Vector2(side * 0.5f - 0.045f, -0.14f));
                    m.Swept(Iron.Lightened(0.4f), way, new Vector2(side * 0.5f + 0.035f, 0f), new Vector2(side * 0.5f - 0.035f, 0f));
                    m.Swept(Iron, way, new Vector2(side * 0.5f + 0.045f, -0.14f), new Vector2(side * 0.5f + 0.035f, 0f));
                }
                Put(m, back.Origin);
                int many = (int)((to - from) / 1000f / Sleeper);
                MultiMesh sleepers = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = sleeper, InstanceCount = many };
                for (int i = 0; i < many; i++) sleepers.SetInstanceTransform(i, back.AffineInverse() * Lies(line.At(from + (int)((i + 0.5f) * Sleeper * 1000f))) * new Transform3D(Basis.Identity, Vector3.Down * 0.19f));
                AddChild(new MultiMeshInstance3D { Multimesh = sleepers, MaterialOverride = Soft(Tarred), Position = back.Origin, VisibilityRangeEnd = 220f, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off });
            }
            Carries(line, stone ?? Stone);
        }

        /// <summary>The same for a way without rails: a road, a track of earth, in this colour and as wide as its bed.</summary>
        public void Road(Track line, Color color, Color? stone = null)
        {
            const int Piece = 48000;
            float half = line.Wide / 2000f;
            for (int from = 0; from < line.Long; from += Piece)
            {
                List<Transform3D> way = Between(line, from, Math.Min(line.Long, from + Piece), 2000, Lies);
                Vector3 origin = way[way.Count / 2].Origin;
                for (int i = 0; i < way.Count; i++) way[i] = new Transform3D(way[i].Basis, way[i].Origin - origin);
                Model m = new Model();
                m.Swept(color.Darkened(0.15f), way, new Vector2(-half, 0f), new Vector2(-half - 0.7f, -0.7f));
                m.Swept(color, way, new Vector2(half, 0f), new Vector2(-half, 0f));
                m.Swept(color.Darkened(0.15f), way, new Vector2(half + 0.7f, -0.7f), new Vector2(half, 0f));
                Put(m, origin);
            }
            Carries(line, stone ?? Stone);
        }

        /// <summary>A rope through the air for a cable car: a way whose points have heights of their own. Masts stand under it, so many metres apart.</summary>
        public void Rope(Track line, int every = 60)
        {
            Color steel = new Color("8d98a3");
            for (int from = 0; from < line.Long; from += 90000)
            {
                List<Transform3D> way = Between(line, from, Math.Min(line.Long, from + 90000), 5000, Lies);
                Vector3 origin = way[0].Origin;
                for (int i = 0; i < way.Count; i++) way[i] = new Transform3D(way[i].Basis, way[i].Origin - origin);
                Model m = new Model();
                m.Swept(Iron, way, new Vector2(0.04f, -0.06f), new Vector2(0f, 0f), new Vector2(-0.04f, -0.06f), new Vector2(0.04f, -0.06f));
                Put(m, origin);
            }
            for (int s = every * 500; s < line.Long; s += every * 1000)
            {
                Transform3D there = Stands(line.At(s));
                float deep = there.Origin.Y - High(there.Origin.X, there.Origin.Z);
                if (deep < 4f) continue;
                Model m = new Model();
                for (int side = -1; side <= 1; side += 2) m.Tube(steel, 0.22f, 0.12f, new Vector3(side * (1.9f + 0.05f * deep), -deep - 1f, 0f), new Vector3(side * 1.9f, 0.9f, 0f));
                m.Tube(steel, 0.13f, 0.13f, new Vector3(-2.1f, 0.9f, 0f), new Vector3(2.1f, 0.9f, 0f));
                m.Tube(steel, 0.07f, 0.07f, new Vector3(0f, 0.9f, 0f), new Vector3(0f, 0f, 0f));
                MeshInstance3D made = Put(m, there.Origin);
                made.Rotation = new Vector3(0f, Mathf.Atan2(there.Basis.Z.X, there.Basis.Z.Z), 0f);
            }
        }

        /// <summary>What carries a way over what is low and through what is high.</summary>
        private void Carries(Track line, Color stone)
        {
            foreach ((int from, int to) in Pieces(line, Runs.Bridge)) Spans(line, from, to, stone);
            foreach ((int from, int to) in Pieces(line, Runs.Tunnel)) Pipe(line, from, to, stone);
        }

        /// <summary>A bridge: a wall on arches, each of them as high as the valley is deep there.</summary>
        private void Spans(Track line, int from, int to, Color stone)
        {
            from -= 2500; to += 2500;
            float half = line.Wide / 2000f + 0.1f, deepest = 0f;
            for (int s = from; s <= to; s += 2000) { Track.Place at = line.At(s); deepest = Mathf.Max(deepest, at.High / 1000f - Mathf.Max(0f, High(at.X / 1000f, at.Z / 1000f))); }
            int spans = Math.Max(1, (int)((to - from) / 1000f / Mathf.Clamp(deepest, 7f, 14f)));
            Model m = null; Vector3 origin = Vector3.Zero;
            for (int i = 0; i < spans; i++)
            {
                int a = from + (int)((long)(to - from) * i / spans), b = from + (int)((long)(to - from) * (i + 1) / spans);
                Track.Place middle = line.Car((a + b) / 2, b - a);
                Transform3D stands = Stands(middle);
                if (i % 5 == 0) { if (m != null) Put(m, origin); m = new Model(); origin = stands.Origin; }
                stands.Origin -= origin;
                float wide = (b - a) / 1000f, pier = Mathf.Clamp(wide * 0.2f, 1.2f, 2.4f);
                float Deep(int s) // from the rail down into the ground
                {
                    Track.Place at = line.At(s); float least = float.MaxValue;
                    for (int side = -1; side <= 1; side++) { at.Beside((int)(side * half * 1000f), 0, out int x, out int z); least = Mathf.Min(least, High(x / 1000f, z / 1000f)); }
                    return Mathf.Max(2.2f, at.High / 1000f - Mathf.Max(-4f, least) + 1f);
                }
                float left = Deep(a), right = Deep(b), open = wide / 2f - pier / 2f, crown = 1.25f, rise = Mathf.Min(open, Mathf.Max(0.3f, Mathf.Min(left, right) - 1.6f - crown));
                List<Vector2> wall = new List<Vector2> { new Vector2(-wide / 2f, -0.6f), new Vector2(wide / 2f, -0.6f), new Vector2(wide / 2f, -right), new Vector2(open, -right) };
                for (int k = 0; k <= 12; k++) wall.Add(new Vector2(open * Mathf.Cos(Mathf.Pi * k / 12f), -crown - rise + rise * Mathf.Sin(Mathf.Pi * k / 12f)));
                wall.Add(new Vector2(-open, -left)); wall.Add(new Vector2(-wide / 2f, -left));
                // the board of Cut stands across the way: x goes ahead, y up, and its thickness to the side
                Transform3D across = stands * new Transform3D(new Basis(Vector3.Back, Vector3.Up, Vector3.Left), Vector3.Zero);
                m.Place = across;
                m.Cut(stone.Lerp(Colors.White, 0.08f * (Model.Part(i, 3) - 0.5f)), Vector3.Zero, 2f * half - 0.3f, 0f, wall.ToArray());
                for (int side = -1; side <= 1; side += 2) // a ring of lighter stones around the arch
                    for (int k = 0; k < 11; k++)
                    {
                        float turn = Mathf.Pi * (k + 0.5f) / 11f;
                        Vector2 on = new Vector2((open + 0.22f) * Mathf.Cos(turn), -crown - rise + (rise + 0.22f) * Mathf.Sin(turn));
                        m.Place = across * new Transform3D(new Basis(Vector3.Back, Mathf.Atan2((rise + 0.1f) * Mathf.Cos(turn), -open * Mathf.Sin(turn)) + Mathf.Pi), new Vector3(on.X, on.Y - 0.2f, side * (half - 0.15f)));
                        m.Block(stone.Lightened(k % 2 == 0 ? 0.18f : 0.1f), Vector3.Zero, new Vector3((open + rise) * 0.135f, 0.42f, 0.16f), 0.03f);
                    }
                m.Place = across * new Transform3D(Basis.Identity, new Vector3(-wide / 2f, -left, 0f)); // the foot of each pier is a little wider
                m.Block(stone.Darkened(0.08f), Vector3.Zero, new Vector3(pier + 0.5f, Mathf.Max(0.4f, left - crown - rise - 0.3f) * 0.3f + 1f, 2f * half + 0.2f), 0.06f);
                m.Place = Transform3D.Identity;
                List<Transform3D> way = Between(line, a, b, 2000, Lies);
                for (int k = 0; k < way.Count; k++) way[k] = new Transform3D(way[k].Basis, way[k].Origin - origin);
                for (int side = -1; side <= 1; side += 2) // the deck and its low walls
                {
                    Vector2 P(float x, float y) { return new Vector2(side * x, y); }
                    Vector2[] edge = { P(0f, -1f), P(half + 0.18f, -1f), P(half + 0.18f, -0.62f), P(half, -0.55f), P(half, 0.3f), P(half + 0.08f, 0.32f), P(half + 0.08f, 0.45f), P(half - 0.36f, 0.45f), P(half - 0.36f, 0.32f), P(half - 0.28f, 0.3f), P(half - 0.28f, -0.6f) };
                    if (side < 0) Array.Reverse(edge);
                    m.Swept(stone.Lightened(0.06f), way, edge);
                }
            }
            if (m != null) Put(m, origin);
        }

        /// <summary>A tunnel: its inside, and a mouth at both ends where the hill begins.</summary>
        private void Pipe(Track line, int from, int to, Color stone)
        {
            (from, to) = Mouths(line, from, to);
            const int Piece = 40000;
            List<Vector2> arch = new List<Vector2> { new Vector2(Arch1, -0.7f), new Vector2(-Arch1, -0.7f) }, outer = new List<Vector2>();
            for (int k = 0; k <= 10; k++) arch.Add(new Vector2(-Arch1 * Mathf.Cos(Mathf.Pi * k / 10f), Top - Arch1 + Arch1 * Mathf.Sin(Mathf.Pi * k / 10f)));
            arch.Add(arch[0]);
            for (int a = from; a < to; a += Piece)
            {
                List<Transform3D> way = Between(line, a, Math.Min(to, a + Piece), 2500, Stands);
                Vector3 origin = way[0].Origin;
                for (int i = 0; i < way.Count; i++) way[i] = new Transform3D(way[i].Basis, way[i].Origin - origin);
                Model m = new Model();
                m.Swept(Inside, way, arch.ToArray());
                for (int s = a + 3000; s < Math.Min(to, a + Piece); s += 6000) // ribs of stone that go by, and a lamp on every second
                {
                    List<Transform3D> rib = Between(line, s, s + 700, 700, Stands);
                    for (int i = 0; i < rib.Count; i++) rib[i] = new Transform3D(rib[i].Basis.Scaled(new Vector3(0.95f, 0.97f, 1f)), rib[i].Origin - origin);
                    m.Swept(Inside.Lightened(0.3f), rib, arch.GetRange(1, arch.Count - 2).ToArray());
                    if ((s / 6000) % 2 != 0) continue;
                    m.Place = rib[0];
                    m.Glow = -1f;
                    foreach (int side in new[] { -1, 1 }) m.Pebble(new Color("ffc46b"), new Vector3(side * (Arch1 - 0.22f), 1.9f, 0.35f), new Vector3(0.1f, 0.18f, 0.12f), 0f, 0, 1);
                    m.Glow = 0f;
                    m.Place = Transform3D.Identity;
                }
                Put(m, origin);
            }
            Mouth(line, from, 1, stone); Mouth(line, to, -1, stone);
        }

        private void Mouth(Track line, int at, int inwards, Color stone)
        {
            const float Half = 3.9f, High1 = 6.3f, Thick = 1f;
            Transform3D stands = Stands(line.At(at));
            Model m = new Model { Place = new Transform3D(stands.Basis, Vector3.Zero) };
            List<Vector2> wall = new List<Vector2> { new Vector2(-Arch1, -1.2f), new Vector2(-Half, -1.2f), new Vector2(-Half, High1 - 0.5f), new Vector2(-Half * 0.5f, High1), new Vector2(Half * 0.5f, High1), new Vector2(Half, High1 - 0.5f), new Vector2(Half, -1.2f), new Vector2(Arch1, -1.2f) };
            for (int k = 0; k <= 12; k++) wall.Add(new Vector2(Arch1 * Mathf.Cos(Mathf.Pi * k / 12f), Top - Arch1 + Arch1 * Mathf.Sin(Mathf.Pi * k / 12f)));
            m.Cut(stone, Vector3.Zero, Thick, 0.05f, wall.ToArray());
            for (int k = 0; k < 13; k++) // the ring of stones
            {
                float turn = Mathf.Pi * (k + 0.5f) / 13f;
                Transform3D there = new Transform3D(new Basis(Vector3.Back, turn - Mathf.Pi / 2f), new Vector3((Arch1 + 0.26f) * Mathf.Cos(turn), Top - Arch1 + (Arch1 + 0.26f) * Mathf.Sin(turn), 0f));
                m.Place = new Transform3D(stands.Basis, Vector3.Zero) * there;
                m.Block(stone.Lightened(k == 6 ? 0.3f : k % 2 == 0 ? 0.2f : 0.12f), new Vector3(0f, k == 6 ? -0.35f : -0.25f, 0f), new Vector3(0.62f, k == 6 ? 0.75f : 0.5f, Thick + 0.24f), 0.04f);
            }
            m.Place = new Transform3D(stands.Basis, Vector3.Zero);
            for (int side = -1; side <= 1; side += 2) m.Block(stone.Lightened(0.14f), new Vector3(side * (Half - 0.3f), -1.2f, 0f), new Vector3(0.9f, High1 + 1f, Thick + 0.3f), 0.06f);
            m.Block(stone.Lightened(0.2f), new Vector3(0f, High1 - 0.1f, 0f), new Vector3(Half * 2f + 0.3f, 0.3f, Thick + 0.4f), 0.06f);
            List<Transform3D> foot = Between(line, at - (inwards > 0 ? 3000 : 1500), at + (inwards > 0 ? 1500 : 3000), 1500, Stands); // the ground is cut open here, and so it has a floor of its own
            for (int i = 0; i < foot.Count; i++) foot[i] = new Transform3D(foot[i].Basis, foot[i].Origin - stands.Origin);
            m.Place = Transform3D.Identity;
            m.Swept(stone.Darkened(0.2f), foot, new Vector2(3.1f, -0.42f), new Vector2(-3.1f, -0.42f));
            // the vault as far as it lies before the hill
            List<Transform3D> way = Between(line, inwards > 0 ? at : at - 12000, inwards > 0 ? at + 12000 : at, 3000, Stands);
            for (int i = 0; i < way.Count; i++) way[i] = new Transform3D(way[i].Basis, way[i].Origin - stands.Origin);
            List<Vector2> vault = new List<Vector2> { new Vector2(Half - 0.5f, -1f) };
            for (int k = 0; k <= 8; k++) vault.Add(new Vector2((Half - 0.5f) * Mathf.Cos(Mathf.Pi * k / 8f), Top - Arch1 + (High1 - 0.4f - Top + Arch1) * Mathf.Sin(Mathf.Pi * k / 8f)));
            vault.Add(new Vector2(-Half + 0.5f, -1f));
            m.Place = Transform3D.Identity;
            m.Swept(stone.Darkened(0.05f), way, vault.ToArray());
            Put(m, stands.Origin);
        }

        /// <summary>Where the wall of a mouth stands: before the first place at which the hill reaches over the rail.</summary>
        private (int, int) Mouths(Track line, int from, int to)
        {
            bool Free(int s)
            {
                Track.Place at = line.At(s);
                for (int side = -3; side <= 3; side++) { at.Beside(side * 900, 0, out int x, out int z); if (High(x / 1000f, z / 1000f) * 1000f > at.High + 300) return false; }
                return true;
            }
            for (int k = 0; k < 24 && from > 2000 && !Free(from); k++) from -= 500;
            for (int k = 0; k < 24 && to < line.Long - 2000 && !Free(to); k++) to += 500;
            return (from - 300, to + 300);
        }

        // ---- where it stops ----

        /// <summary>So high over the ground does one stand on a platform: _space.At(X, Z, Space.Platform).</summary>
        public const float Platform = 0.97f;

        /// <summary>A halt at a place of the way that has a name: a platform on its right (side -1: left), so long, with a shelter, a bench, lanterns and a board with its name.
        /// From 1.6 to 5 metres beside the middle of the way one stands on it.</summary>
        public Node3D Halt(Track line, string name, int side = 1, float along = 22f, Color? roof = null)
        {
            int where = line.Where(name), half = (int)(along * 500f);
            Node3D made = Group(Lies(line.At(where)).Origin);
            Vector3 origin = made.Position;
            List<Transform3D> way = Between(line, where - half, where + half, 2000, Stands);
            for (int i = 0; i < way.Count; i++) way[i] = new Transform3D(way[i].Basis, way[i].Origin - origin);
            float s = -side; // to the right is less than 0 here
            Vector2 P(float x, float y) { return new Vector2(s * x, y); }
            Vector2[] edge = { P(1.6f, -1.4f), P(1.6f, 0.5f), P(1.5f, 0.5f), P(1.5f, 0.62f), P(1.95f, 0.62f) }, floor = { P(1.95f, 0.62f), P(5f, 0.6f) }, back = { P(5f, 0.6f), P(5f, -1.4f) };
            if (s > 0f) { Array.Reverse(edge); Array.Reverse(floor); Array.Reverse(back); }
            Model m = new Model();
            Color paved = new Color("c9b79a"), wood = new Color("7a5a40");
            m.Swept(Stone.Lightened(0.15f), way, edge); m.Swept(paved, way, floor); m.Swept(Stone, way, back);
            for (int end = 0; end < 2; end++)
            {
                m.Place = way[end * (way.Count - 1)];
                m.Block(Stone, new Vector3(s * 3.28f, -1.4f, (end * 2 - 1) * 0.02f), new Vector3(3.44f, 1.99f, 0.12f), 0.02f);
            }
            Transform3D middle = Stands(line.At(where)); middle.Origin -= origin;
            m.Place = middle * new Transform3D(new Basis(Vector3.Up, -s * Mathf.Pi / 2f), new Vector3(s * 4.2f, 0.6f, 0f)); // its front looks to the rails
            for (int x = -1; x <= 1; x += 2)
            {
                m.Block(wood, new Vector3(x * 1.9f, 0f, 0.6f), new Vector3(0.14f, 2.3f, 0.14f));
                m.Block(wood, new Vector3(x * 1.95f, 0f, -0.1f), new Vector3(0.08f, 2.2f, 1.1f));
                m.Block(wood.Lightened(0.1f), new Vector3(x * 0.6f, 0f, -0.25f), new Vector3(0.08f, 0.42f, 0.36f));
            }
            m.Block(Cream, new Vector3(0f, 0f, -0.62f), new Vector3(3.9f, 2.5f, 0.1f));
            m.Block(wood.Lightened(0.1f), new Vector3(0f, 0.4f, -0.25f), new Vector3(1.9f, 0.07f, 0.45f));
            m.Block(wood.Lightened(0.1f), new Vector3(0f, 0.62f, -0.5f), new Vector3(1.9f, 0.3f, 0.06f));
            Transform3D shelter = m.Place;
            m.Place = shelter * Model.Turn(new Vector3(0f, 2.36f, 0.1f), 0f, 9f);
            m.Block(roof ?? Roofs[0], Vector3.Zero, new Vector3(4.5f, 0.12f, 1.9f), 0.04f);
            m.Place = shelter * new Transform3D(Basis.Identity, new Vector3(0f, 2.62f, 0.75f));
            float wide = 0.9f + 0.235f * name.Length;
            m.Block(wood, new Vector3(0f, 0f, 0f), new Vector3(wide + 0.14f, 0.62f, 0.08f), 0.03f);
            m.Block(Cream, new Vector3(0f, 0.06f, 0.03f), new Vector3(wide, 0.5f, 0.06f), 0.03f);
            Put(m, Vector3.Zero, 0f, made);
            Label3D says = new Label3D { Text = name, Font = Art.Heavy, FontSize = 64, PixelSize = 0.0062f, Modulate = new Color("4a3a30"), OutlineSize = 0, DoubleSided = false, AlphaCut = Label3D.AlphaCutMode.Discard };
            made.AddChild(says);
            says.Transform = m.Place * new Transform3D(Basis.Identity, new Vector3(0f, 0.31f, 0.075f));
            for (int end = -1; end <= 1; end += 2)
            {
                Track.Place there = line.At(where + end * (half - 2500));
                there.Beside(side * 4500, 0, out int x, out int z);
                Post(new Vector3(x / 1000f, there.High / 1000f + 0.6f, z / 1000f));
            }
            return made;
        }

        // ---- the hill is open where a tunnel begins ----

        private const int Holes = 16;
        private static readonly StringName HolesName = "holes", ManyName = "many";
        private List<Vector4> _holes;
        private Shader _pierced;

        /// <summary>The material of the land for this piece of it: another one where a tunnel comes out.</summary>
        private Material Pierced(ShaderMaterial ground, Rect2 piece)
        {
            if (_holes == null)
            {
                _holes = new List<Vector4>();
                foreach (Track line in _land.Tracks)
                    foreach ((int a, int b) in Pieces(line, Runs.Tunnel))
                    {
                        (int from, int to) = Mouths(line, a, b);
                        for (int s = from; s < to; s += 2000) // as far as the hill is not yet over the vault
                        {
                            Track.Place at = line.At(s); float least = float.MaxValue, most = float.MinValue;
                            for (int side = -2; side <= 2; side++) for (int ahead = -1; ahead <= 1; ahead++)
                                { at.Beside(side * 1400, ahead * 1500, out int x, out int z); float high = High(x / 1000f, z / 1000f) - at.High / 1000f; least = Mathf.Min(least, high); most = Mathf.Max(most, high); }
                            if (least < Top + 0.8f && most > -0.9f) _holes.Add(new Vector4(at.X / 1000f, at.High / 1000f, at.Z / 1000f, Mathf.Atan2(at.ToX, at.ToZ)));
                        }
                    }
            }
            List<Vector4> here = _holes.FindAll(one => piece.Grow(6f).HasPoint(new Vector2(one.X, one.Z)));
            if (here.Count == 0) return ground;
            _pierced ??= Wears(new Shader { Code = GroundShader.Code.Replace("void fragment() {", "uniform vec4 holes[16]; uniform int many = 0;\nvoid fragment() {\n  for (int i = 0; i < many; i++) { vec3 to = at - holes[i].xyz; float s = sin(holes[i].w), c = cos(holes[i].w);\n"
                + "    if (abs(to.x * s + to.z * c) < 1.25 && abs(to.x * c - to.z * s) < 2.6 && to.y > -0.75 && to.y < 4.9) discard; }") });
            ShaderMaterial made = (ShaderMaterial)ground.Duplicate();
            made.Shader = _pierced;
            Goes(made);
            made.SetShaderParameter(HolesName, here.GetRange(0, Math.Min(Holes, here.Count)).ToArray());
            made.SetShaderParameter(ManyName, Math.Min(Holes, here.Count));
            return made;
        }

        // ---- what runs on it ----

        /// <summary>One shape at all these places beside a way. What is small is left out far away.</summary>
        public void Row(Spots places, Mesh mesh, Material material = null) { Strew(places, mesh, material); }

        /// <summary>A thing of your own that runs on the way: its model stands on the top of the rails, its front is +z.</summary>
        public Wagon Wagon(Track line, float axles, Model model, float wheels = 0f, float floor = 0f)
        {
            Wagon made = new Wagon(line, axles) { Floor = floor };
            AddChild(made);
            Put(model, Vector3.Zero, 0f, made.Body);
            if (wheels > 0f) for (int end = -1; end <= 1; end += 2) Axle(made, end * axles / 2f, wheels, Iron);
            return made;
        }

        private void Axle(Wagon under, float at, float radius, Color color)
        {
            Model m = new Model();
            for (int side = -1; side <= 1; side += 2)
            {
                m.Place = new Transform3D(new Basis(Vector3.Back, Mathf.Pi / 2f), new Vector3(side * 0.5f + 0.05f, 0f, 0f));
                m.Turned(Iron.Lightened(0.25f), Vector3.Zero, 0.01f, new Vector2(radius * 0.84f, 0f), new Vector2(radius, 0f), new Vector2(radius, 0.1f), new Vector2(radius * 0.84f, 0.1f), new Vector2(radius * 0.84f, 0.05f));
                m.Turned(color, Vector3.Zero, 0.01f, new Vector2(radius * 0.22f, -0.03f), new Vector2(radius * 0.22f, 0.13f));
                for (int k = 0; k < 8; k++)
                {
                    m.Place = new Transform3D(new Basis(Vector3.Right, Mathf.Tau * k / 8f), new Vector3(side * 0.5f, 0f, 0f));
                    m.Block(color, Vector3.Zero, new Vector3(0.06f, radius * 0.9f, 0.07f), 0.01f);
                }
            }
            m.Place = Transform3D.Identity;
            m.Tube(Iron, 0.05f, 0.05f, new Vector3(-0.5f, 0f, 0f), new Vector3(0.5f, 0f, 0f));
            under.Wheel(Put(m, new Vector3(0f, radius, at), 0f, under), radius);
        }

        /// <summary>A little steam engine, 6.8 long (its middle is 3.4 behind its front), with a cab in which two people stand: Floor, In(0, -1900).</summary>
        public Wagon Engine(Track line, Color color, Color? trim = null)
        {
            Color brass = trim ?? new Color("e0b04a"), black = new Color("3a3a42"), red = new Color("b8453a");
            Model m = new Model();
            m.Block(red, new Vector3(0f, 0.72f, 3.25f), new Vector3(2.1f, 0.34f, 0.16f));
            m.Block(red, new Vector3(0f, 0.72f, -3.25f), new Vector3(2.1f, 0.34f, 0.16f));
            m.Block(black, new Vector3(0f, 0.92f, 0f), new Vector3(2.1f, 0.12f, 6.5f));
            m.Block(black, new Vector3(0f, 0.55f, 0f), new Vector3(0.7f, 0.4f, 6.2f));
            Transform3D Lying(float x, float y, float z) { return new Transform3D(new Basis(Vector3.Right, Mathf.Pi / 2f), new Vector3(x, y, z)); }
            for (int side = -1; side <= 1; side += 2)
            {
                m.Place = Lying(side * 0.7f, 0.72f, 3.3f);
                m.Turned(black, Vector3.Zero, 0.02f, new Vector2(0.08f, 0f), new Vector2(0.08f, 0.2f), new Vector2(0.2f, 0.2f), new Vector2(0.2f, 0.27f));
                m.Place = Lying(side * 0.95f, 0.62f, 1.75f);
                m.Turned(color.Darkened(0.1f), Vector3.Zero, 0.04f, new Vector2(0.24f, 0f), new Vector2(0.24f, 0.85f)); // the cylinders
                m.Place = Transform3D.Identity;
                m.Block(color, new Vector3(side * 0.82f, 1.02f, 0.7f), new Vector3(0.42f, 0.75f, 2.6f), 0.06f); // the water
                m.Block(brass, new Vector3(side * 1.035f, 1.36f, 0.7f), new Vector3(0.02f, 0.05f, 2.4f), 0.005f);
            }
            m.Place = Lying(0f, 1.78f, -0.9f);
            m.Turned(color, Vector3.Zero, 0.03f, new Vector2(0.64f, 0f), new Vector2(0.64f, 3.2f));
            m.Turned(black, new Vector3(0f, 3.1f, 0f), 0.06f, new Vector2(0.66f, 0f), new Vector2(0.66f, 0.75f), new Vector2(0.52f, 0.82f));
            m.Turned(black.Lightened(0.1f), new Vector3(0f, 3.9f, 0f), 0.04f, new Vector2(0.44f, 0f), new Vector2(0.42f, 0.06f), new Vector2(0.08f, 0.1f));
            for (int k = 0; k < 4; k++) m.Turned(brass, new Vector3(0f, 0.25f + 0.93f * k, 0f), 0.01f, new Vector2(0.655f, 0f), new Vector2(0.655f, 0.06f));
            m.Place = Transform3D.Identity;
            m.Turned(black, new Vector3(0f, 2.3f, 2.55f), 0.03f, new Vector2(0.2f, 0f), new Vector2(0.17f, 0.9f), new Vector2(0.3f, 1.05f), new Vector2(0.3f, 1.2f), new Vector2(0.2f, 1.22f), new Vector2(0.16f, 1.05f));
            m.Turned(brass, new Vector3(0f, 3.34f, 2.55f), 0.01f, new Vector2(0.305f, 0f), new Vector2(0.305f, 0.07f));
            m.Turned(brass, new Vector3(0f, 2.3f, 1.1f), 9f, new Vector2(0.3f, 0f), new Vector2(0.28f, 0.35f), new Vector2(0.2f, 0.55f), new Vector2(0.02f, 0.62f));
            m.Turned(color, new Vector3(0f, 2.3f, 0f), 9f, new Vector2(0.26f, 0f), new Vector2(0.25f, 0.25f), new Vector2(0.02f, 0.4f));
            m.Turned(brass, new Vector3(0.28f, 2.35f, -0.55f), 0.02f, new Vector2(0.04f, 0f), new Vector2(0.04f, 0.2f), new Vector2(0.09f, 0.24f), new Vector2(0.07f, 0.42f)); // the whistle
            Lit(m, new Vector3(0f, 2.5f, 3.05f), 0.8f);
            // the cab: open to the back above the coal
            const float Front = -0.95f, Back = -2.9f, High1 = 3.25f;
            for (int side = -1; side <= 1; side += 2)
            {
                m.Block(color, new Vector3(side * 1f, 0.98f, (Front + Back) / 2f), new Vector3(0.08f, 1f, Front - Back), 0.02f);
                m.Block(color, new Vector3(side * 1f, 0.98f, Front), new Vector3(0.1f, High1 - 1f, 0.12f), 0.02f);
                m.Block(color, new Vector3(side * 1f, 0.98f, Back), new Vector3(0.1f, High1 - 1f, 0.12f), 0.02f);
                m.Block(color, new Vector3(side * 1f, 2.95f, (Front + Back) / 2f), new Vector3(0.1f, 0.3f, Front - Back), 0.02f);
                m.Block(color, new Vector3(side * 0.82f, 0.98f, Front), new Vector3(0.4f, High1 - 1f, 0.08f), 0.02f);
                m.Block(brass, new Vector3(side * 1f, 1.97f, (Front + Back) / 2f), new Vector3(0.12f, 0.05f, Front - Back), 0.01f);
            }
            m.Block(color, new Vector3(0f, 0.98f, Front), new Vector3(1.3f, 1.35f, 0.08f), 0.02f);
            m.Block(color, new Vector3(0f, 2.95f, Front), new Vector3(2f, 0.3f, 0.08f), 0.02f);
            m.Block(black, new Vector3(0f, 0.98f, Front - 0.14f), new Vector3(0.95f, 1.15f, 0.2f), 0.05f); // the fire behind its door
            m.Glow = -1f; m.Pebble(new Color("ff9a3c"), new Vector3(0f, 1.45f, Front - 0.25f), new Vector3(0.24f, 0.17f, 0.03f)); m.Glow = 0f;
            for (int k = 0; k < 3; k++) { m.Place = Lying(-0.3f + 0.3f * k, 2.28f, Front - 0.05f) * new Transform3D(new Basis(Vector3.Right, Mathf.Pi), Vector3.Zero); m.Turned(brass, Vector3.Zero, 0.01f, new Vector2(0.11f, 0f), new Vector2(0.11f, 0.06f)); m.Turned(Cream, new Vector3(0f, 0.05f, 0f), 0.005f, new Vector2(0.085f, 0f), new Vector2(0.085f, 0.02f)); }
            m.Place = Transform3D.Identity;
            m.Block(color, new Vector3(0f, 0.98f, -3.22f), new Vector3(2f, 1f, 0.08f), 0.02f);
            m.Block(color, new Vector3(0f, 0.98f, -2.72f), new Vector3(1.9f, 0.6f, 0.06f), 0.02f);
            for (int k = 0; k < 16; k++) m.Pebble(black.Darkened(0.3f), new Vector3(-0.8f + 1.6f * Model.Part(k, 1), 1.6f + 0.25f * Model.Part(k, 2), -2.98f + 0.16f * (Model.Part(k, 3) - 0.5f)), Vector3.One * (0.14f + 0.08f * Model.Part(k, 4)), 0.15f, k, 1);

            Wagon made = new Wagon(line, 3.1f) { Floor = 1.04f };
            AddChild(made);
            Put(m, Vector3.Zero, 0f, made.Body);
            made.Roof = Bow(made, new Vector3(0f, High1 - 0.05f, (Front + Back) / 2f - 0.1f), 2.3f, 2.5f, black.Lightened(0.05f));
            foreach (float at in new[] { -1.55f, 0f, 1.55f }) Axle(made, at, 0.44f, red);
            for (int side = -1; side <= 1; side += 2)
            {
                Model rod = new Model();
                rod.Block(Iron.Lightened(0.35f), new Vector3(0f, -0.05f, 0f), new Vector3(0.06f, 0.1f, 3.3f), 0.02f);
                foreach (float at in new[] { -1.55f, 0f, 1.55f }) rod.Pebble(brass, new Vector3(side * 0.03f, 0f, at), new Vector3(0.05f, 0.08f, 0.08f), 0f, 0, 1);
                made.Rod(Put(rod, Vector3.Zero, 0f, made), new Vector3(side * 0.68f, 0.44f, 0f), 0.2f);
            }
            return made;
        }

        /// <summary>A bowed roof: its edges are at this height.</summary>
        private MeshInstance3D Bow(Wagon on, Vector3 at, float wide, float deep, Color color)
        {
            List<Vector2> bow = new List<Vector2>();
            for (int k = 0; k <= 8; k++) { float x = wide * (k / 8f - 0.5f); bow.Add(new Vector2(x, 0.36f * (1f - 4f * x * x / wide / wide))); }
            for (int k = 8; k >= 0; k--) bow.Add(bow[k] + Vector2.Up * -0.08f);
            Model m = new Model();
            m.Cut(color, Vector3.Zero, deep, 0.02f, bow.ToArray());
            return Put(m, at, 0f, on.Body);
        }

        /// <summary>A carriage to sit in and to walk through, 10.6 long over its two open ends. Its seats are 450 high at In(700, a) and In(-700, a), for a = -3000, -1500, 0, 1500, 3000, one looks
        /// ahead on them, and In(0, a) is the aisle. One gets in at both ends, over the step at In(1000, 4700) and its like. Roof.Visible = false looks into it from above.</summary>
        public Wagon Coach(Track line, Color color, Color? trim = null)
        {
            Color cream = trim ?? Cream, wood = new Color("c08a55"), black = new Color("45434a");
            const float Floor = 1.02f, Long = 8.6f, Half = 1.2f, Sill = 0.85f, Head = 1.75f, High1 = 2.15f; // above the floor
            Model m = new Model();
            m.Block(black, new Vector3(0f, 0.66f, 0f), new Vector3(1.5f, 0.3f, Long + 1.6f));
            m.Block(wood.Darkened(0.25f), new Vector3(0f, Floor - 0.1f, 0f), new Vector3(2f * Half, 0.1f, Long + 2f), 0.02f);
            for (int side = -1; side <= 1; side += 2)
            {
                float x = side * (Half - 0.04f);
                m.Block(color, new Vector3(x, Floor - 0.22f, 0f), new Vector3(0.08f, Sill + 0.12f, Long), 0.02f);
                m.Block(cream, new Vector3(x, Floor + Sill - 0.1f, 0f), new Vector3(0.1f, 0.1f, Long + 0.02f), 0.02f);
                m.Block(cream, new Vector3(x, Floor + Head, 0f), new Vector3(0.08f, High1 - Head, Long), 0.02f);
                for (int k = 0; k <= 6; k++) m.Block(cream, new Vector3(x, Floor + Sill - 0.1f, -Long / 2f + 0.06f + (Long - 0.12f) * k / 6f), new Vector3(0.1f, Head - Sill + 0.15f, k % 6 == 0 ? 0.14f : 0.1f), 0.02f);
                for (int k = 0; k < 6; k++) m.Block(color.Darkened(0.18f), new Vector3(side * (Half + 0.005f), Floor - 0.1f, -Long / 2f + 0.06f + (Long - 0.12f) * (k + 0.5f) / 6f), new Vector3(0.02f, Sill - 0.2f, 1.1f), 0.008f);
                for (int end = -1; end <= 1; end += 2)
                {
                    float z = end * (Long / 2f - 0.04f);
                    m.Block(color, new Vector3(side * 0.8f, Floor - 0.1f, z), new Vector3(0.8f, Sill, 0.08f), 0.02f); // beside the door that is always open
                    m.Block(cream, new Vector3(side * 0.45f, Floor - 0.1f, z), new Vector3(0.1f, High1, 0.1f), 0.02f);
                    m.Block(cream, new Vector3(side * 0.8f, Floor + Head, z), new Vector3(0.8f, High1 - Head, 0.08f), 0.02f);
                    float edge = end * (Long / 2f + 0.95f);
                    m.Tube(black, 0.03f, 0.03f, new Vector3(side * 1.1f, Floor, edge), new Vector3(side * 1.1f, Floor + High1, edge)); // what carries the roof, and a railing
                    m.Tube(black, 0.025f, 0.025f, new Vector3(side * 1.1f, Floor + 0.9f, edge), new Vector3(side * 0.4f, Floor + 0.9f, edge));
                    for (int k = 0; k < 4; k++) m.Tube(black, 0.014f, 0.014f, new Vector3(side * (0.45f + 0.2f * k), Floor, edge), new Vector3(side * (0.45f + 0.2f * k), Floor + 0.9f, edge));
                    m.Block(black, new Vector3(side * 1.1f, 0.62f, end * (Long / 2f + 0.5f)), new Vector3(0.45f, 0.06f, 0.7f), 0.02f); // the step
                }
                for (int k = 0; k < 5; k++) // the seats, of wood
                {
                    float z = -3f + 1.5f * k;
                    m.Block(wood, new Vector3(side * 0.7f, Floor + 0.38f, z), new Vector3(0.86f, 0.07f, 0.46f), 0.02f);
                    m.Block(wood.Darkened(0.2f), new Vector3(side * 0.7f, Floor, z), new Vector3(0.7f, 0.38f, 0.08f), 0.02f);
                    for (int b = 0; b < 3; b++) m.Block(wood.Lightened(0.08f), new Vector3(side * 0.7f, Floor + 0.52f + 0.16f * b, z - 0.26f - 0.02f * b), new Vector3(0.86f, 0.12f, 0.05f), 0.02f);
                }
                m.Block(wood.Darkened(0.1f), new Vector3(side * 0.98f, Floor + Head + 0.02f, 0f), new Vector3(0.34f, 0.04f, Long - 0.4f), 0.01f); // for the luggage
            }
            m.Block(cream, new Vector3(0f, Floor + Head + 0.1f, Long / 2f - 0.04f), new Vector3(0.9f, High1 - Head - 0.1f, 0.08f), 0.02f);
            m.Block(cream, new Vector3(0f, Floor + Head + 0.1f, -Long / 2f + 0.04f), new Vector3(0.9f, High1 - Head - 0.1f, 0.08f), 0.02f);
            Wagon made = new Wagon(line, 5.6f) { Floor = Floor };
            AddChild(made);
            Put(m, Vector3.Zero, 0f, made.Body);
            made.Roof = Bow(made, new Vector3(0f, Floor + High1 - 0.02f, 0f), 2f * Half + 0.3f, Long + 2.1f, new Color("b9b2a4"));
            for (int end = -1; end <= 1; end += 2) Axle(made, end * 2.8f, 0.4f, black);
            return made;
        }

        /// <summary>The cabin of a cable car, 2.6 long, which hangs under the rope. One stands in it: In(0, 0).</summary>
        public Wagon Cabin(Track line, Color color)
        {
            Model m = new Model();
            const float Foot = -3.2f, High1 = 2.1f;
            Color dark = new Color("4a4d57");
            m.Tube(dark, 0.06f, 0.06f, new Vector3(0f, 0f, 0f), new Vector3(0f, Foot + High1, 0f));
            m.Block(dark, new Vector3(0f, -0.12f, 0f), new Vector3(0.16f, 0.2f, 1.1f), 0.04f);
            m.Block(color, new Vector3(0f, Foot, 0f), new Vector3(1.9f, 0.12f, 2.6f), 0.05f);
            m.Block(color, new Vector3(0f, Foot + High1, 0f), new Vector3(2f, 0.16f, 2.7f), 0.07f);
            for (int side = -1; side <= 1; side += 2)
            {
                m.Block(color, new Vector3(side * 0.91f, Foot, 0f), new Vector3(0.08f, 0.95f, 2.6f), 0.03f);
                m.Block(color, new Vector3(0f, Foot, side * 1.26f), new Vector3(1.9f, 0.95f, 0.08f), 0.03f);
                for (int end = -1; end <= 1; end += 2) m.Block(Cream, new Vector3(side * 0.9f, Foot + 0.9f, end * 1.25f), new Vector3(0.1f, High1 - 0.85f, 0.1f), 0.02f);
                m.Block(Cream, new Vector3(side * 0.9f, Foot + 0.92f, 0f), new Vector3(0.11f, 0.06f, 2.62f), 0.02f);
            }
            Wagon made = Wagon(line, 1f, m, 0f, Foot + 0.12f);
            made.Upright = true;
            return made;
        }

        /// <summary>A little open cart as in a mine, 2.2 long. One stands in it: In(0, 0).</summary>
        public Wagon Cart(Track line, Color color)
        {
            Model m = new Model();
            Color iron = new Color("4c4a50");
            m.Block(iron, new Vector3(0f, 0.42f, 0f), new Vector3(1f, 0.16f, 2f));
            m.Block(color, new Vector3(0f, 0.58f, 0f), new Vector3(1.2f, 0.08f, 1.8f));
            for (int side = -1; side <= 1; side += 2)
            {
                m.Block(color, new Vector3(side * 0.62f, 0.58f, 0f), new Vector3(0.08f, 0.75f, 1.9f), 0.02f);
                m.Block(color, new Vector3(0f, 0.58f, side * 0.92f), new Vector3(1.24f, 0.75f, 0.08f), 0.02f);
                m.Block(iron, new Vector3(side * 0.63f, 1.28f, 0f), new Vector3(0.12f, 0.08f, 2f), 0.02f);
                m.Block(iron, new Vector3(0f, 1.28f, side * 0.93f), new Vector3(1.3f, 0.08f, 0.12f), 0.02f);
                for (int k = -1; k <= 1; k += 2) m.Block(iron, new Vector3(side * 0.67f, 0.6f, k * 0.55f), new Vector3(0.04f, 0.7f, 0.1f), 0.01f);
            }
            return Wagon(line, 1.2f, m, 0.28f, 0.66f);
        }
    }
}
