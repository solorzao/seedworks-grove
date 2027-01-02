// Shapes with soft edges, gathered into one thing. However many of them a Model has, in however many colours, it is drawn as one object:
//   Model m = new Model();
//   m.Raised(stone, Vector3.Zero, 3f, 0.1f, Model.Rect(2f, 2f));          a block 3 high, its edges rounded by 0.1
//   m.Turned(roof, new Vector3(0f, 3f, 0f), 0.05f, new Vector2(1.5f, 0f), new Vector2(0f, 2f));
//   _space.Put(m, at);                                                    Village.cs is made of nothing else: read House before you write a chapel
// Everything is in metres, y is up, and the front of a thing looks towards +z, which is where the camera stands. at is the middle of its foot.

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Model
    {
        /// <summary>Where what follows stands and how it is turned: m.Place = Model.Turn(at, 90f).</summary>
        public Transform3D Place = Transform3D.Identity;
        /// <summary>What follows shines: 1 when it gets dark, as a window does; -1 always, in its own colour. 0 again for the rest.</summary>
        public float Glow;
        /// <summary>What follows moves in the wind by so many metres at its top.</summary>
        public float Sway;

        private readonly List<Vector3> _points = new List<Vector3>(), _normals = new List<Vector3>();
        private readonly List<Color> _colors = new List<Color>();
        private readonly List<Vector2> _ways = new List<Vector2>();
        private readonly List<int> _corners = new List<int>();

        public int Triangles { get { return _corners.Count / 3; } }

        /// <summary>What m.Place takes: there, turned by so many degrees, and leaning to the front by so many.</summary>
        public static Transform3D Turn(Vector3 at, float degrees, float lean = 0f)
        {
            return new Transform3D(new Basis(Vector3.Up, Mathf.DegToRad(degrees)) * new Basis(Vector3.Right, Mathf.DegToRad(lean)), at);
        }

        /// <summary>Turned on a lathe: points (how far from the middle, how high) from the foot to the top. soft rounds its corners; 9 makes one curve of them all.</summary>
        public void Turned(Color color, Vector3 at, float soft, params Vector2[] line)
        {
            List<Vector2> all = new List<Vector2>(line);
            if (line[0].X > 0.001f) all.Insert(0, new Vector2(0f, line[0].Y)); // it is closed below and above
            if (line[^1].X > 0.001f) all.Add(new Vector2(0f, line[^1].Y));
            List<(Vector2 At, Vector2 Out)> side = new List<(Vector2, Vector2)>();
            float widest = 0f;
            for (int i = 0; i < all.Count; i++)
            {
                widest = Mathf.Max(widest, all[i].X);
                if (i == 0) { side.Add((all[0], Right(all[1] - all[0]))); continue; }
                if (i == all.Count - 1) { side.Add((all[i], Right(all[i] - all[i - 1]))); continue; }
                Vector2 before = all[i] - all[i - 1], after = all[i + 1] - all[i];
                float round = Mathf.Min(soft, 0.5f * Mathf.Min(before.Length(), after.Length()));
                Vector2 from = all[i] - before.Normalized() * round, to = all[i] + after.Normalized() * round;
                int steps = round > 0.2f * Mathf.Min(before.Length(), after.Length()) && !Style.Now.Folded ? 4 : 1;
                for (int s = 0; s <= steps; s++)
                {
                    float t = s / (float)steps;
                    side.Add((from.Lerp(all[i], t).Lerp(all[i].Lerp(to, t), t), Right(before).Lerp(Right(after), t).Normalized()));
                }
            }
            int around = Style.Now.Folded ? 7 : Mathf.Clamp((int)(8f + 10f * Mathf.Sqrt(widest)), 8, 28), first = _points.Count;
            foreach ((Vector2 point, Vector2 normal) in side)
                for (int a = 0; a <= around; a++)
                {
                    float turn = Mathf.Tau * a / around;
                    Vector3 way = new Vector3(Mathf.Sin(turn), 0f, Mathf.Cos(turn));
                    Point(at + way * point.X + Vector3.Up * point.Y, way * normal.X + Vector3.Up * normal.Y, color);
                }
            for (int i = 1; i < side.Count; i++) Strip(first + (i - 1) * (around + 1), first + i * (around + 1), around);
        }

        /// <summary>An outline seen from above, x and z around the middle, pulled up so high. foot: how large it is below, 0.7 for the hull of a boat.</summary>
        public void Raised(Color color, Vector3 at, float high, float soft, Vector2[] outline, float foot = 1f)
        {
            Pulled(color, p => at + new Vector3(p.X, p.Y, p.Z), high, soft, outline, foot);
        }

        /// <summary>An outline seen from the front, x and y, cut out of a board so thick: a gable, a sign, a sail. at is in the middle of the thickness.</summary>
        public void Cut(Color color, Vector3 at, float thick, float soft, params Vector2[] outline)
        {
            Pulled(color, p => at + new Vector3(p.X, p.Z, p.Y - 0.5f * thick), thick, soft, outline, 1f);
        }

        /// <summary>A block with soft edges: a beam, a step, a chimney.</summary>
        public void Block(Color color, Vector3 at, Vector3 size, float soft = 0.03f)
        {
            _grain = Grain(size);
            Raised(color, at, size.Y, soft, Rect(size.X, size.Z));
            _grain = _laid > 0 ? _laid : 2;
        }

        /// <summary>A ball (size: how far to the side, up, and to the front), with its middle there. bumps 0.15 and a number make a stone or the crown of a tree of it.</summary>
        public void Pebble(Color color, Vector3 at, Vector3 size, float bumps = 0f, int number = 0, int fine = 2)
        {
            (Vector3[] ball, int[] corners) = Sphere(Style.Now.Folded ? Math.Max(1, fine - 1) : fine);
            Vector3[] made = new Vector3[ball.Length], normals = new Vector3[ball.Length];
            Vector3 one = new Vector3(2.1f + Part(number, 1), 1.9f + Part(number, 2), 2.3f + Part(number, 3)), many = one * 2.1f;
            float begin = 6f * Part(number, 4);
            for (int i = 0; i < ball.Length; i++)
            {
                Vector3 p = ball[i];
                float up = bumps == 0f ? 0f : 0.6f * (Mathf.Sin(p.X * one.X + begin) + Mathf.Sin(p.Y * one.Y + p.Z * one.Z + begin)) * 0.5f
                    + 0.4f * Mathf.Sin(p.X * many.X - begin) * Mathf.Sin(p.Y * many.Y + begin) * Mathf.Sin(p.Z * many.Z);
                made[i] = p * size * (1f + 1.6f * bumps * up);
            }
            for (int i = 0; i < corners.Length; i += 3)
            {
                Vector3 a = made[corners[i]], normal = (made[corners[i + 1]] - a).Cross(made[corners[i + 2]] - a);
                if (normal.Dot(a) < 0f) normal = -normal;
                for (int k = 0; k < 3; k++) normals[corners[i + k]] += normal;
            }
            int first = _points.Count;
            Made was = Is; Is = Ball(color, bumps);
            for (int i = 0; i < made.Length; i++) Point(at + made[i], normals[i], color);
            Is = was;
            for (int i = 0; i < corners.Length; i += 3) Corner(first + corners[i], first + corners[i + 1], first + corners[i + 2]);
        }

        /// <summary>A soft line through these points, so thick at its beginning and at its end: a rope, a railing, a branch, an arm.</summary>
        public void Tube(Color color, float from, float to, params Vector3[] line)
        {
            List<Vector3> way = new List<Vector3>();
            for (int i = 0; i + 1 < line.Length; i++)
            {
                Vector3 before = line[Math.Max(0, i - 1)], after = line[Math.Min(line.Length - 1, i + 2)];
                int steps = line.Length == 2 ? 1 : Style.Now.Folded ? 2 : 4;
                for (int s = 0; s < steps; s++) way.Add(line[i].CubicInterpolate(line[i + 1], before, after, s / (float)steps));
            }
            way.Add(line[^1]);
            int around = Style.Now.Folded ? 5 : Mathf.Clamp((int)(4f + 30f * Mathf.Max(from, to)), 5, 10), first = _points.Count, rings = 0;
            Vector3 side = Vector3.Zero;
            void Ring(Vector3 at, Vector3 ahead, float thick, float along)
            {
                side = side == Vector3.Zero ? ahead.Cross(Mathf.Abs(ahead.Y) < 0.9f ? Vector3.Up : Vector3.Right).Normalized() : (side - ahead * side.Dot(ahead)).Normalized();
                Vector3 other = ahead.Cross(side);
                for (int a = 0; a <= around; a++)
                {
                    Vector3 way = side * Mathf.Cos(Mathf.Tau * a / around) + other * Mathf.Sin(Mathf.Tau * a / around);
                    Point(at + way * thick * Mathf.Sqrt(Mathf.Max(0f, 1f - along * along)), way * Mathf.Sqrt(Mathf.Max(0f, 1f - along * along)) + ahead * along, color);
                }
                rings++;
            }
            Vector3 begins = (way[1] - way[0]).Normalized(), ends = (way[^1] - way[^2]).Normalized();
            Ring(way[0] - begins * from, begins, from, -1f); Ring(way[0] - begins * from * 0.7f, begins, from, -0.7f);
            for (int i = 0; i < way.Count; i++)
                Ring(way[i], (way[Math.Min(way.Count - 1, i + 1)] - way[Math.Max(0, i - 1)]).Normalized(), Mathf.Lerp(from, to, i / (float)(way.Count - 1)), 0f);
            Ring(way[^1] + ends * to * 0.7f, ends, to, 0.7f); Ring(way[^1] + ends * to, ends, to, 1f);
            for (int i = 1; i < rings; i++) Strip(first + (i - 1) * (around + 1), first + i * (around + 1), around);
        }

        /// <summary>A leaf or a blade from its foot over its middle to its tip, widest in the middle, seen from both sides: for hundreds of them.</summary>
        public void Leaf(Color color, float wide, Vector3 foot, Vector3 middle, Vector3 tip)
        {
            Vector3 way = (tip - foot).Normalized(), side = (Mathf.Abs(way.Y) > 0.95f ? Vector3.Right : way.Cross(Vector3.Up)).Normalized() * wide;
            int first = _points.Count;
            Made was = Is; if (was == Made.Guessed && Leafy(color)) Is = Made.Green;
            for (int k = 0; k < 2; k++)
                foreach (Vector3 at in new[] { foot, middle - side, middle + side, tip }) Point(at, k == 0 ? Vector3.Up : Vector3.Up * 0.2f - side.Cross(way), color);
            for (int k = 0; k < 2; k++)
            {
                int a = first + 4 * k;
                if (k == 0) _corners.AddRange(new[] { a, a + 1, a + 2, a + 1, a + 3, a + 2 }); else _corners.AddRange(new[] { a, a + 2, a + 1, a + 1, a + 2, a + 3 });
            }
            Is = was;
        }

        /// <summary>A cloth between four corners that the wind fills by so much: a sail, an awning. flaps: it hangs on the edge from d to c, and its other end flaps in the
        /// wind by so many metres: a flag, a shirt on a line.</summary>
        public void Cloth(Color color, float belly, Vector3 a, Vector3 b, Vector3 c, Vector3 d, float flaps = 0f)
        {
            const int Steps = 6;
            float sway = Sway; Made was = Is; if (was == Made.Guessed) Is = Made.Cloth; // also a sail that hangs still
            Vector3 front = (b - a).Cross(d - a).Normalized();
            Vector3 On(float u, float v) { return a.Lerp(b, u).Lerp(d.Lerp(c, u), v) + front * belly * 4f * u * (1f - u) * Mathf.Sin(Mathf.Pi * (0.15f + 0.75f * v)); }
            for (int side = -1; side <= 1; side += 2)
            {
                int first = _points.Count;
                for (int v = 0; v <= Steps; v++)
                    for (int u = 0; u <= Steps; u++)
                    {
                        float x = u / (float)Steps, y = v / (float)Steps;
                        Vector3 normal = (On(x + 0.02f, y) - On(x - 0.02f, y)).Cross(On(x, y + 0.02f) - On(x, y - 0.02f)).Normalized() * side;
                        if (flaps > 0f) Sway = -flaps * (1f - y);
                        Point(On(x, y) + normal * 0.008f, normal, color);
                    }
                for (int v = 0; v < Steps; v++) Strip(first + v * (Steps + 1), first + (v + 1) * (Steps + 1), Steps);
            }
            Sway = sway; Is = was;
        }

        /// <summary>All that was gathered, ready to be drawn, also a hundred times with a MultiMesh: its colours are in it.</summary>
        public ArrayMesh Mesh()
        {
            using Godot.Collections.Array all = new Godot.Collections.Array();
            all.Resize((int)Godot.Mesh.ArrayType.Max);
            all[(int)Godot.Mesh.ArrayType.Vertex] = _points.ToArray();
            all[(int)Godot.Mesh.ArrayType.Normal] = _normals.ToArray();
            all[(int)Godot.Mesh.ArrayType.Color] = _colors.ToArray();
            all[(int)Godot.Mesh.ArrayType.TexUV] = _ways.ToArray();
            all[(int)Godot.Mesh.ArrayType.Index] = _corners.ToArray();
            ArrayMesh made = new ArrayMesh();
            if (_made.Count > 0) all[(int)Godot.Mesh.ArrayType.Custom0] = _made.ToArray();
            if (_made.Count > 0 && Hangs() is { Length: > 0 } hangs) all[(int)Godot.Mesh.ArrayType.Custom1] = hangs;
            Bones(all);
            made.AddSurfaceFromArrays(Godot.Mesh.PrimitiveType.Triangles, all, null, null, _made.Count > 0 ? WithMade : 0);
            made.SurfaceSetMaterial(0, Space.Painted);
            return made;
        }

        // Outlines, for Raised and Cut
        public static Vector2[] Rect(float wide, float deep)
        {
            return new[] { new Vector2(-wide, -deep) * 0.5f, new Vector2(wide, -deep) * 0.5f, new Vector2(wide, deep) * 0.5f, new Vector2(-wide, deep) * 0.5f };
        }

        /// <summary>Seen from above a boat, its bow to the right; seen from the front a door with an arch is Arch.</summary>
        public static Vector2[] Hull(float length, float wide)
        {
            List<Vector2> all = new List<Vector2>();
            for (int i = 0; i <= 16; i++)
            {
                float t = i / 16f, x = length * (t - 0.5f), y = 0.5f * wide * Mathf.Pow(Mathf.Max(0f, Mathf.Sin(Mathf.Pi * (0.22f + 0.78f * t))), 0.8f);
                all.Add(new Vector2(x, y));
                if (i < 16) all.Insert(0, new Vector2(x, -y));
            }
            return all.ToArray();
        }

        public static Vector2[] Arch(float wide, float high)
        {
            List<Vector2> all = new List<Vector2> { new Vector2(-0.5f * wide, 0f), new Vector2(0.5f * wide, 0f) };
            for (int i = 0; i <= 8; i++) all.Add(new Vector2(0.5f * wide * Mathf.Cos(Mathf.Pi * i / 8f), high - 0.5f * wide + 0.5f * wide * Mathf.Sin(Mathf.Pi * i / 8f)));
            return all.ToArray();
        }

        /// <summary>From 0 to 1, always the same for the same two numbers: what makes one house different from the next.</summary>
        public static float Part(int number, int what)
        {
            uint n = (uint)(number * 374761393 + what * 668265263);
            n = (n ^ (n >> 13)) * 1274126177u;
            n ^= n >> 16;
            return (n & 0xffffff) / (float)0x1000000;
        }

        // Flat faces keep their own normals, and a narrow strip between them takes both: that is what an edge that catches the light is made of.
        private void Pulled(Color color, Func<Vector3, Vector3> lay, float high, float soft, Vector2[] outline, float foot)
        {
            int n = outline.Length;
            float area = 0f, shortest = float.MaxValue;
            for (int i = 0; i < n; i++) { area += outline[i].Cross(outline[(i + 1) % n]); shortest = Mathf.Min(shortest, outline[i].DistanceTo(outline[(i + 1) % n])); }
            float out1 = area > 0f ? 1f : -1f, edge = Mathf.Min(soft, 0.45f * high);
            Vector2[] before = new Vector2[n], after = new Vector2[n], inner = new Vector2[n], normalBefore = new Vector2[n], normalAfter = new Vector2[n];
            for (int i = 0; i < n; i++)
            {
                Vector2 p = outline[i], from = p - outline[(i + n - 1) % n], to = outline[(i + 1) % n] - p;
                Vector2 a = Right(from) * out1, b = Right(to) * out1, middle = (a + b).Normalized();
                float cos = Mathf.Max(0.35f, middle.Dot(a));
                bool curve = a.Dot(b) > 0.8f; // a piece of a curve and no corner
                float trim = curve ? 0f : Mathf.Min(edge, 0.45f * Mathf.Min(from.Length(), to.Length()));
                before[i] = p - from.Normalized() * trim; after[i] = p + to.Normalized() * trim;
                normalBefore[i] = curve ? middle : a; normalAfter[i] = curve ? middle : b;
                inner[i] = p - middle * edge / cos;
            }
            int first = _points.Count;
            void Level(float y, float size) { for (int i = 0; i < n; i++) { Laid(before[i] * size, normalBefore[i], y); Laid(after[i] * size, normalAfter[i], y); } }
            void Laid(Vector2 p, Vector2 normal, float y) { Point(lay(new Vector3(p.X, y, p.Y)), lay(new Vector3(normal.X, 0f, normal.Y)) - lay(Vector3.Zero), color); }
            Level(edge, foot); Level(high - edge, 1f);
            int below = first + 2 * n, caps = first + 4 * n;
            Vector3 up = lay(Vector3.Up) - lay(Vector3.Zero);
            for (int i = 0; i < n; i++) Point(lay(new Vector3(inner[i].X * foot, 0f, inner[i].Y * foot)), -up, color);
            for (int i = 0; i < n; i++) Point(lay(new Vector3(inner[i].X, high, inner[i].Y)), up, color);
            for (int i = 0; i < n; i++)
            {
                int j = (i + 1) % n, a = 2 * i, b = a + 1, c = 2 * j;
                Quad(first + b, first + c, below + c, below + b); Quad(first + a, first + b, below + b, below + a);
                Quad(below + b, below + c, caps + n + j, caps + n + i); Corner(below + a, below + b, caps + n + i);
                Quad(first + b, first + c, caps + j, caps + i); Corner(first + a, first + b, caps + i);
            }
            int[] flat = Geometry2D.TriangulatePolygon(inner);
            for (int i = 0; i < flat.Length; i += 3)
            {
                Corner(caps + flat[i], caps + flat[i + 1], caps + flat[i + 2]);
                Corner(caps + n + flat[i], caps + n + flat[i + 1], caps + n + flat[i + 2]);
            }
        }

        private void Point(Vector3 at, Vector3 normal, Color color)
        {
            _points.Add(Place * at);
            _normals.Add((Place.Basis * normal).Normalized());
            _colors.Add(color);
            _ways.Add(new Vector2(Glow, Sway));
            if (Style.Now.Real) Remember(at, color);
        }

        /// <summary>Which side of it is seen follows from its normals, so nobody has to think of the order.</summary>
        private void Corner(int a, int b, int c)
        {
            Vector3 cross = (_points[b] - _points[a]).Cross(_points[c] - _points[a]);
            if (cross.LengthSquared() < 1e-14f) return;
            _corners.Add(a);
            bool turned = cross.Dot(_normals[a] + _normals[b] + _normals[c]) > 0f;
            _corners.Add(turned ? c : b); _corners.Add(turned ? b : c);
        }

        private void Quad(int a, int b, int c, int d) { Corner(a, b, c); Corner(a, c, d); }
        private void Strip(int low, int high, int count) { for (int i = 0; i < count; i++) Quad(low + i, low + i + 1, high + i + 1, high + i); }
        private static Vector2 Right(Vector2 way) { return new Vector2(way.Y, -way.X).Normalized(); }

        private static readonly Dictionary<int, (Vector3[], int[])> Spheres = new Dictionary<int, (Vector3[], int[])>();

        private static (Vector3[], int[]) Sphere(int fine)
        {
            if (Spheres.TryGetValue(fine, out (Vector3[], int[]) there)) return there;
            List<Vector3> points = new List<Vector3> { Vector3.Up, Vector3.Down, Vector3.Left, Vector3.Right, Vector3.Forward, Vector3.Back };
            List<int> corners = new List<int> { 0, 2, 4, 0, 4, 3, 0, 3, 5, 0, 5, 2, 1, 4, 2, 1, 3, 4, 1, 5, 3, 1, 2, 5 };
            for (int level = 0; level < fine; level++)
            {
                Dictionary<(int, int), int> halves = new Dictionary<(int, int), int>();
                int Half(int a, int b)
                {
                    (int, int) key = a < b ? (a, b) : (b, a);
                    if (!halves.TryGetValue(key, out int at)) { halves[key] = at = points.Count; points.Add((points[a] + points[b]).Normalized()); }
                    return at;
                }
                List<int> next = new List<int>();
                for (int i = 0; i < corners.Count; i += 3)
                {
                    int a = corners[i], b = corners[i + 1], c = corners[i + 2], ab = Half(a, b), bc = Half(b, c), ca = Half(c, a);
                    next.AddRange(new[] { a, ab, ca, ab, b, bc, ca, bc, c, ab, bc, ca });
                }
                corners = next;
            }
            return Spheres[fine] = (points.ToArray(), corners.ToArray());
        }
    }

    /// <summary>Something in the scene that goes on by itself with every tick.</summary>
    public interface ILive
    {
        void Step(int tick);
        /// <summary>A tick of long ago (Ease.Ago): only what is still to be seen minutes later. Whose picture follows from the tick alone has nothing to do here.</summary>
        void Past(int tick) { Step(tick); }
    }

    public sealed partial class Space
    {
        // As Soft is, but with the colours of each point, so that a whole house is one object. What sways goes by the tick (now).
        private static readonly Shader PaintedShader = new Shader { Code = @"shader_type spatial; render_mode specular_disabled;
uniform float night = 0.0; uniform float now = 0.0; uniform vec3 sun = vec3(0.54, 0.81, 0.36);
uniform float stands = 0.0; varying vec3 n; varying " + Whole + "vec3 shade; varying " + Whole + @"vec3 there; varying flat vec2 root;
" + Clears + Noise + Breeze + Painting + Looks + @"
vec3 linear(vec3 c) { return mix(pow((c + 0.055) / 1.055, vec3(2.4)), c / 12.92, lessThan(c, vec3(0.04045))); }
void vertex() {
  n = normalize(mat3(MODEL_MATRIX) * NORMAL);
  vec3 at = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; there = at; root = MODEL_MATRIX[3].xz;
  shade = cloudy(at);
  float blows = gust(at.xz), by = max(0.0, UV.y) * blows * (0.35 + 0.6 * sin(now * 1.3 + at.x * 0.35 + at.z * 0.2) + 0.4 * sin(now * 2.9 + at.x * 1.1 + at.y * 0.9));
  vec3 go = wind * by;
  if (UV.y < 0.0) { // a cloth flaps across itself, and both of its sides the same way
    float side = dot(NORMAL, vec3(0.31, 0.0, 0.95)) < 0.0 ? -1.0 : 1.0;
    vec3 across = NORMAL * side, tangent = normalize(cross(vec3(0.0, 1.0, 0.0), across));
    float turn = now * 5.5 - dot(VERTEX, tangent) * 4.5 - VERTEX.y * 1.5, much = -UV.y * min(1.6, 0.2 + 0.8 * length(wind) * blows);
    go = mat3(MODEL_MATRIX) * across * much * (sin(turn) + 0.35 * sin(turn * 1.7 + 1.0) + 0.5);
    n = normalize(mat3(MODEL_MATRIX) * (NORMAL + side * tangent * 4.5 * much * cos(turn)));
  }
  VERTEX += (vec4(go, 0.0) * MODEL_MATRIX).xyz / dot(MODEL_MATRIX[0].xyz, MODEL_MATRIX[0].xyz);
}
void fragment() {
  " + Clear + @"
  NORMAL = lies(NORMAL, VERTEX);
  float t = tone(0.5 + 0.5 * dot(facing(normalize(n), VERTEX, INV_VIEW_MATRIX), sun));
  vec3 c = COLOR.rgb;
  if (stands > 0.5) c = worn_thing(c, there, root, normalize(n).y, UV.y);
  if (FOLD > 0.0 && stands > 0.5 && UV.y > 0.001) c *= 0.88 + 0.24 * chance(floor(there.xz * 5.0) + floor(there.y * 4.0)); // folded: the faces of a crown differ a little
  vec3 dark = mix(c * 0.7, vec3(0.227, 0.353, 0.549), 0.18), light = mix(mix(c, vec3(1.0), 0.22), vec3(1.0, 0.94, 0.72), 0.12);
  ALBEDO = linear(t < 0.7 ? mix(dark, c, t / 0.7) : mix(c, light, (t - 0.7) / 0.3)) * shade;
  EMISSION = UV.x < 0.0 ? ALBEDO * -UV.x : vec3(1.0, 0.47, 0.12) * 1.7 * UV.x * night;
  EMISSION += edge(NORMAL, VIEW, n.y) * (1.0 - min(1.0, abs(UV.x)));
  " + Marked + " }" + Lamps };
        private static readonly StringName NightName = "night", NowPart = "now", StandsName = "stands";

        /// <summary>The one material of all that a Model gathers.</summary>
        public static readonly ShaderMaterial Painted = new ShaderMaterial { Shader = PaintedShader };
        /// <summary>The same for what stays where it is, such as a tree or a house: the snow lies on it, and its leaves turn (Valley.cs).</summary>
        public static readonly ShaderMaterial Standing = Stands();

        private static ShaderMaterial Stands()
        {
            ShaderMaterial made = new ShaderMaterial { Shader = PaintedShader };
            made.SetShaderParameter(StandsName, 1f);
            return made;
        }

        /// <summary>0 is day and 1 is night: how much windows and lanterns shine.</summary>
        public float Night
        {
            get { return _night; }
            set { if (_night != value) { _night = value; Painted.SetShaderParameter(NightName, value); Standing.SetShaderParameter(NightName, value); } }
        }
        private static float _night; // one for all, as the material is: in a second Space the windows would stay as the first has left them
        partial void Dusk(float dark) { Night = dark; } // with an Hour it comes by itself
        private readonly List<ILive> _alive = new List<ILive>();

        /// <summary>Puts a Model there, turned by so many degrees.</summary>
        public MeshInstance3D Put(Model model, Vector3 at, float turn = 0f, Node3D under = null)
        {
            MeshInstance3D made = Put(model.Mesh(), null, at, under);
            made.RotationDegrees = new Vector3(0f, turn, 0f);
            return made;
        }

        private T Alive<T>(T one) where T : ILive
        {
            _alive.Add(one);
            if (one is Walker who) foreach (Node part in who.FindChildren("*", "GeometryInstance3D", true, false)) ((GeometryInstance3D)part).SetInstanceShaderParameter(SolidName, 1f);
            return one;
        }

        /// <summary>After each Live of the view: figures walk, boats rock, gulls fly.</summary>
        private void Lives(int tick)
        {
            float seconds = tick / 60f;
            Blows(tick);
            if (!Ease.Ago)
            {
                Painted.SetShaderParameter(NowPart, seconds); Standing.SetShaderParameter(NowPart, seconds);
                Glints.SetShaderParameter(NowPart, seconds);
            }
            for (int i = _alive.Count - 1; i >= 0; i--)
                if (_alive[i] is GodotObject there && !IsInstanceValid(there)) _alive.RemoveAt(i);
                else if (Ease.Ago) _alive[i].Past(tick);
                else _alive[i].Step(tick);
            Leaves(tick);
        }
    }
}
