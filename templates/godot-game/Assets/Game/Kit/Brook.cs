// A stream as real as it gets, and what lies on its banks and on those of a lake. Valley.cs calls it in that look alone: all the others keep their plain ribbon.
// Where it is steep a stream goes down like stairs. It lies nearly level in a pool, comes to a lip of boulders and falls into the next pool, every two to four metres.
// So it is white where it falls and nowhere else, and wide above a lip and narrow below it, because the pool lies deeper in the same channel. It never stands higher
// than the rules say, so nobody who walks beside it has wet feet.

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Model
    {
        /// <summary>A stone that reaches a metre from its middle: a ball from which frost and water have taken a few sides, and dark below, where it is always wet.</summary>
        internal void Boulder(Color color, int number, int fine)
        {
            (Vector3[] ball, int[] corners) = Sphere(fine);
            Vector3[] made = new Vector3[ball.Length], normals = new Vector3[ball.Length];
            for (int i = 0; i < ball.Length; i++)
            {
                float far = 1f;
                for (int k = 0; k < 10; k++)
                {
                    float up = 2f * Part(number * 31 + k, 21) - 1f, turn = Mathf.Tau * Part(number * 31 + k, 22), beside = Mathf.Sqrt(1f - up * up);
                    float on = ball[i].Dot(new Vector3(beside * Mathf.Cos(turn), up, beside * Mathf.Sin(turn)));
                    if (on > 0.3f) far = Mathf.Min(far, (0.48f + 0.36f * Part(number * 31 + k, 23)) / on);
                }
                made[i] = ball[i] * far;
            }
            for (int i = 0; i < corners.Length; i += 3)
            {
                Vector3 a = made[corners[i]], normal = (made[corners[i + 1]] - a).Cross(made[corners[i + 2]] - a);
                if (normal.Dot(a) < 0f) normal = -normal;
                for (int k = 0; k < 3; k++) normals[corners[i + k]] += normal;
            }
            int first = _points.Count;
            for (int i = 0; i < made.Length; i++) Point(made[i], normals[i], color.Darkened(0.5f * Mathf.SmoothStep(0.3f, -0.05f, made[i].Y)));
            for (int i = 0; i < corners.Length; i += 3) Corner(first + corners[i], first + corners[i + 1], first + corners[i + 2]);
        }
    }

    public sealed partial class Space
    {
        private Color _stone = Colors.Gray, _sward = Colors.Green; // of which colour the rock of the land is, and its grass

        /// <summary>One river from its spring to the sea, or until it is out of sight.</summary>
        private void Brook(Game.Sim.Land.Course river)
        {
            List<Vector3> line = new List<Vector3>();
            List<float> gone = new List<float>(); // metres from the spring
            List<bool> still = new List<bool>();
            void To(Vector3 at, bool lake) { gone.Add(line.Count == 0 ? 0f : gone[^1] + new Vector2(at.X - line[^1].X, at.Z - line[^1].Z).Length()); line.Add(at); still.Add(lake); }
            for (int i = 0; i < river.X.Length; i++) To(new Vector3(river.X[i], river.High[i] + 15, river.Z[i]) * 0.001f, river.Still[i]);
            float inland = gone[^1], wide = (river.Wide + _land.Cell * 3 / 2) / 2000f;
            if (!still[^1]) // over the edge it goes on between the hills
            {
                Vector3 end = line[^1], on = Mathf.Abs(end.X) > Mathf.Abs(end.Z) ? new Vector3(Mathf.Sign(end.X), 0f, 0f) : new Vector3(0f, 0f, Mathf.Sign(end.Z));
                for (int k = 1; k < Valleys; k++) To(end + on * k, false);
            }
            float far = gone[^1];
            int Of(float d) { int i = gone.BinarySearch(d); return Math.Clamp(i < 0 ? ~i - 1 : i, 0, line.Count - 2); }
            Vector3 Middle(float d) { d = Mathf.Clamp(d, 0f, far); int i = Of(d); return line[i].Lerp(line[i + 1], (d - gone[i]) / Mathf.Max(0.01f, gone[i + 1] - gone[i])); }
            Vector3 Ahead(float d) { Vector3 way = Middle(d + 3f) - Middle(d - 3f); way.Y = 0f; return way.Normalized(); }
            Vector3 Beside(float d, float x) { Vector3 way = Ahead(d); return Middle(d) + new Vector3(-way.Z, 0f, way.X) * x; }
            float Steep(float d) { float a = Mathf.Max(0f, d - 3f), b = Mathf.Min(far, d + 3f); return (Middle(a).Y - Middle(b).Y) / (b - a); }

            // the lips: where each one is, how far it is to the end of its pool, and how deep it falls into it
            List<(float At, float Long, float Drop)> lips = new List<(float, float, float)>();
            for (float d = 2f; d < inland - 4f;)
            {
                float steep = Steep(d);
                if (steep < 0.07f || still[Of(d)]) { d += 1f; continue; }
                float pool = Mathf.Clamp(0.25f / steep, 2.2f, 3f) * (0.75f + 0.75f * Model.Part(lips.Count, 31));
                lips.Add((d, pool, Middle(d).Y - Middle(d + pool).Y)); d += pool;
            }
            float Along(float x, int k) { return 2.2f * (Wave(x * 0.34f + 50f, k * 3.7f) - 0.5f) + 1.2f * (Wave(x * 1.1f, k * 5.3f + 20f) - 0.5f); } // no lip goes straight across
            float Notch(float x, int k) { return 0.55f * lips[k].Drop * Mathf.SmoothStep(0.42f, 0.75f, Wave(x * 0.8f + 30f, k * 6.1f)); } // and the water finds its gaps in it
            float Foot(float x, int k) { return (0.2f + 0.45f * lips[k].Drop) * (0.45f + 1.4f * Wave(x * 0.55f + 9f, k * 2.9f)); } // here it drops, there it slides
            float Much(float x, int k) { return Mathf.SmoothStep(0.08f, 0.5f, lips[k].Drop) * (0.15f + 0.85f * Mathf.SmoothStep(0.3f, 0.62f, Wave(x * 0.5f + 70f, k * 4.1f))); }
            float Surface(float d) { foreach ((float at, float pool, float drop) in lips) if (d >= at + 0.3f && d < at + pool) return Middle(at + pool).Y; return Middle(d).Y; }

            // the water: rows from bank to bank, many of them where it falls
            int across = Modest ? 8 : 16, open = -1;
            List<Vector3> points = new List<Vector3>();
            List<Color> colors = new List<Color>();
            List<Vector2> ways = new List<Vector2>();
            List<int> corners = new List<int>();
            void Row(float d, Func<float, float> shift, Func<float, float> high, Func<float, float> white)
            {
                int i = Of(d), inside = 0, left = 0;
                while (inside < 20 && still[Math.Max(0, i - inside)]) inside++;
                while (left < 12 && i + left < line.Count && still[i + left]) left++; // it begins a little before it leaves a lake
                if (inside > 18 && (left >= 10 || i + left >= line.Count)) { open = -1; return; }
                float quiet = Mathf.Min(1f, inside * 0.07f);
                int first = points.Count;
                for (int k = 0; k <= across; k++)
                {
                    float x = (k / (float)across * 2f - 1f) * wide, at = d + shift(x);
                    Vector3 way = Ahead(at), p = Beside(at, x); p.Y = high(x);
                    points.Add(p); ways.Add(new Vector2(x, at)); colors.Add(new Color(white(x), way.X * 0.5f + 0.5f, way.Z * 0.5f + 0.5f, quiet));
                }
                if (open >= 0) for (int k = 0; k < across; k++) corners.AddRange(new[] { open + k, first + k + 1, open + k + 1, open + k, first + k, first + k + 1 });
                open = first;
            }
            for (float d = 0f, next = 0f; d < far; d = next)
            {
                int lip = lips.FindIndex(one => one.At >= d - 0.01f);
                if (lip < 0 || lips[lip].At > d + 0.01f) // it only flows
                {
                    Row(d, x => 0f, x => Middle(d).Y, x => 0.25f * Mathf.SmoothStep(0.02f, 0.08f, Steep(d)));
                    next = d + (d < inland ? 2f : 6f);
                    if (lip >= 0 && next > lips[lip].At - 1.3f) next = d < lips[lip].At - 1.31f ? lips[lip].At - 1.3f : lips[lip].At;
                    continue;
                }
                (float begins, float pool, float drop) = lips[lip]; float above = Middle(begins).Y, below = Middle(begins + pool).Y; int now = lip; next = begins + pool;
                bool goes = lip + 1 < lips.Count && lips[lip + 1].At < next + 0.01f;
                foreach ((float part, float white) in new[] { (0f, 0.12f), (0.3f, 0.5f), (0.62f, 0.85f), (1f, 1f) })
                    Row(begins, x => Along(x, now) + part * Foot(x, now), x => Mathf.Lerp(above - Notch(x, now), below, Mathf.Pow(part, 1.6f)), x => white * Much(x, now));
                for (float on = 0.35f; on < pool - 0.5f; on += 0.55f)
                {
                    float t = on / pool, white = Mathf.Exp(-on / (0.35f + 0.8f * drop));
                    Row(begins + on, x => Mathf.Lerp(Along(x, now) + Foot(x, now), goes ? Along(x, now + 1) : 0f, t), x => below, x => white * Much(x, now));
                }
            }
            if (corners.Count == 0) return;
            Vector3[] normals = new Vector3[points.Count];
            for (int i = 0; i < corners.Count; i += 3)
            {
                Vector3 a = points[corners[i]], normal = (points[corners[i + 1]] - a).Cross(points[corners[i + 2]] - a);
                if (normal.Y < 0f) normal = -normal;
                for (int k = 0; k < 3; k++) normals[corners[i + k]] += normal;
            }
            for (int i = 0; i < normals.Length; i++) normals[i] = normals[i].Normalized();
            using Godot.Collections.Array all = new Godot.Collections.Array();
            all.Resize((int)Mesh.ArrayType.Max);
            all[(int)Mesh.ArrayType.Vertex] = points.ToArray(); all[(int)Mesh.ArrayType.Normal] = normals;
            all[(int)Mesh.ArrayType.Color] = colors.ToArray(); all[(int)Mesh.ArrayType.TexUV] = ways.ToArray(); all[(int)Mesh.ArrayType.Index] = corners.ToArray();
            ArrayMesh made = new ArrayMesh();
            made.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, all);
            Put(made, _sea, Vector3.Zero, null, false);

            // boulders: a row of them carries each lip, some lie below it, and the smaller ones are where the water touches its bank
            Stones lay = new Stones(this);
            float Shoreline(float d, int side) { float x = 1.2f; while (x < wide + 1f && Ground(Beside(d, side * x)) < Surface(d)) x += 0.2f; return x; }
            for (int k = 0; k < lips.Count; k++)
            {
                (float at, float pool, float drop) = lips[k]; float above = Middle(at).Y, below = Middle(at + pool).Y, left = -Shoreline(at, -1), right = Shoreline(at, 1);
                for (float x = left - 0.4f; x < right + 0.4f;)
                {
                    int n = k * 100 + (int)((x + 50f) * 7f); float r = (0.17f + 0.72f * Mathf.Pow(Model.Part(n, 41), 2.2f)) * (0.8f + 0.45f * Mathf.Min(1.2f, drop));
                    x += r * (0.7f + 0.7f * Model.Part(n, 42));
                    if (Much(x, k) < 0.75f * Model.Part(n, 43) && Wave(x * 0.7f, k * 9.1f) > 0.3f) lay.One(Beside(at + Along(x, k) + (0.9f * Model.Part(n, 47) - 0.3f) * r, x) with { Y = above - r * (0.05f + 0.6f * Model.Part(n, 44)) }, r, n);
                    if (Model.Part(n, 45) < 0.35f) lay.One(Beside(at + Along(x, k) + Foot(x, k) + 0.2f + 1.3f * Model.Part(n, 46), x) with { Y = below - 0.3f * r }, r * 0.8f, n + 1);
                    x += r * 0.7f;
                }
            }
            for (float d = 1f; d < inland; d += 0.45f)
                for (int side = -1; side <= 1; side += 2)
                {
                    int n = (int)(d * 20f) * 2 + side; float steep = Mathf.SmoothStep(0.03f, 0.12f, Steep(d));
                    if (still[Of(d)] || Wave(d * 0.23f + side * 40f, 3.3f) + 0.5f * Model.Part(n, 51) < 0.62f - 0.2f * steep) continue;
                    float x = Shoreline(d, side) + (Model.Part(n, 52) - 0.45f) * (1f + steep), r = (0.06f + 0.26f * Mathf.Pow(Model.Part(n, 53), 2.2f)) * (1f + 1.3f * steep);
                    Vector3 p = Beside(d, side * x); lay.One(p with { Y = Mathf.Max(Ground(p) + 0.1f * r, Surface(d) - 0.7f * r) }, r, n);
                    if (Model.Part(n, 54) < 0.75f) { Vector3 q = Beside(d + 0.2f, side * (Shoreline(d, side) + 0.25f + 0.5f * Model.Part(n, 55))); lay.Tuft(q, Beside(d, 0f) - q, n); }
                }
            lay.Done();
        }

        private float Ground(Vector3 at) { return _land.Bed(Mathf.RoundToInt(at.X * 1000f), Mathf.RoundToInt(at.Z * 1000f)) * 0.001f; }

        /// <summary>Along the bank of a lake: stones of several sizes half in the water, and grass that hangs over it. Where it has sand there are few.</summary>
        private void Banks(Game.Sim.Land.Course lake)
        {
            Stones lay = new Stones(this);
            float cell = _land.Cell / 1000f, half = _land.Wide / 2000f, level = lake.High[0] * 0.001f;
            int Of(int at) { return Math.Clamp((at + _land.Wide / 2) / _land.Cell, 0, _land.Cells - 1); }
            for (int j = Of(lake.Top) - 1; j <= Of(lake.Foot) + 1; j++)
                for (int i = Of(lake.Left) - 1; i <= Of(lake.Right) + 1; i++)
                {
                    if (i < 0 || j < 0 || i >= _land.Cells || j >= _land.Cells) continue;
                    float a = _land.Corner(i, j) * 0.001f - level, b = _land.Corner(i + 1, j) * 0.001f - level, c = _land.Corner(i, j + 1) * 0.001f - level, d = _land.Corner(i + 1, j + 1) * 0.001f - level;
                    if (Mathf.Min(Mathf.Min(a, b), Mathf.Min(c, d)) > 0f || Mathf.Max(Mathf.Max(a, b), Mathf.Max(c, d)) < 0f) continue;
                    Vector3 falls = new Vector3(a + c - b - d, 0f, a + b - c - d);
                    for (int k = 0; k < 14; k++)
                    {
                        int n = (j * 1000 + i) * 20 + k; Vector3 p = new Vector3((i + Model.Part(n, 61)) * cell - half, 0f, (j + Model.Part(n, 62)) * cell - half); p.Y = Ground(p);
                        float over = p.Y - level, sand = Sandy(p.X, p.Z);
                        if (k < 6 && over > 0.1f && over < 0.5f && sand < 0.5f) lay.Tuft(p, falls, n);
                        if (k >= 6 && over > -0.3f && over < 0.16f && Model.Part(n, 63) > 0.35f + 0.6f * sand) { float r = 0.05f + 0.3f * Mathf.Pow(Model.Part(n, 64), 3f); lay.One(p + Vector3.Up * 0.1f * r, r, n); }
                    }
                }
            lay.Done();
        }

        /// <summary>Where the bank of a river or a lake is sand: here and there, and where a path comes to it. The shader of the ground reckons the same.</summary>
        private float Sandy(float x, float z)
        {
            float here = Mathf.Sin(x * 0.15f + 1f) * Mathf.Sin(z * 0.13f + 2f) + 0.5f * Mathf.Sin((x + z) * 0.09f), path = _land.FromPath(Mathf.RoundToInt(x * 1000f), Mathf.RoundToInt(z * 1000f)) * 0.001f;
            return Mathf.Max(Mathf.SmoothStep(0.05f, 0.35f, here), Mathf.SmoothStep(9f, 5f, path));
        }

        /// <summary>Gathers stones and tufts, and draws them as a few things: the large ones are seen from afar, the small ones and the grass from near.</summary>
        private sealed class Stones
        {
            private const int Shapes = 3;
            private readonly Space _of;
            private readonly Dictionary<(int X, int Z, int Kind), List<Transform3D>> _all = new Dictionary<(int, int, int), List<Transform3D>>();

            internal Stones(Space of) { _of = of; }

            /// <summary>Is there so much room beside a path, and no street, no square and no bridge?</summary>
            private bool Free(Vector3 at, float beside)
            {
                int x = Mathf.RoundToInt(at.X * 1000f), z = Mathf.RoundToInt(at.Z * 1000f);
                return _of._land.FromPath(x, z) >= (int)(beside * 1000f) && _of._land.Height(x, z) == _of._land.Bed(x, z);
            }

            /// <summary>A stone as large as r from its middle to its side. None on a path, in a ford or below a bridge.</summary>
            internal void One(Vector3 at, float r, int n)
            {
                if (Modest && r < 0.16f || !Free(at, 1.3f + r)) return;
                Basis lies = new Basis(Vector3.Up, Mathf.Tau * Model.Part(n, 81)) * new Basis(Vector3.Right, 0.35f * (Model.Part(n, 82) - 0.5f));
                Add(at, lies.Scaled(new Vector3(0.95f + 0.35f * Model.Part(n, 83), 0.62f + 0.3f * Model.Part(n, 84), 0.95f + 0.3f * Model.Part(n, 85)) * r), r > 0.3f ? 60f : 30f, (r > 0.3f ? 0 : Shapes) + n % Shapes);
            }

            /// <summary>Long grass that leans over the water.</summary>
            internal void Tuft(Vector3 at, Vector3 over, int n)
            {
                if (Modest && n % 2 == 0 || !Free(at, 0.9f)) return;
                over.Y = 0f; over = over.Normalized();
                Basis lean = over == Vector3.Zero ? Basis.Identity : new Basis(Vector3.Up.Cross(over), 0.35f + 0.5f * Model.Part(n, 91));
                Add(at, lean * new Basis(Vector3.Up, Mathf.Tau * Model.Part(n, 92)).Scaled(Vector3.One * (1.5f + 1.1f * Model.Part(n, 93))), 30f, 2 * Shapes);
            }

            private void Add(Vector3 at, Basis lies, float piece, int kind)
            {
                (int, int, int) key = (Mathf.FloorToInt(at.X / piece), Mathf.FloorToInt(at.Z / piece), kind);
                if (!_all.TryGetValue(key, out List<Transform3D> there)) _all[key] = there = new List<Transform3D>();
                there.Add(new Transform3D(lies, at));
            }

            internal void Done()
            {
                foreach (KeyValuePair<(int X, int Z, int Kind), List<Transform3D>> one in _all)
                {
                    bool grass = one.Key.Kind == 2 * Shapes, large = one.Key.Kind < Shapes; Vector3 middle = one.Value[0].Origin;
                    MultiMesh many = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = grass ? _of.Sedge() : _of.Boulder(one.Key.Kind), InstanceCount = one.Value.Count };
                    for (int i = 0; i < one.Value.Count; i++) many.SetInstanceTransform(i, new Transform3D(one.Value[i].Basis, one.Value[i].Origin - middle));
                    _of.AddChild(new MultiMeshInstance3D { Multimesh = many, Position = middle, VisibilityRangeEnd = large ? 420f : grass ? 75f : 90f,
                        CastShadow = large ? GeometryInstance3D.ShadowCastingSetting.On : GeometryInstance3D.ShadowCastingSetting.Off });
                }
            }
        }

        private readonly Dictionary<int, Mesh> _boulders = new Dictionary<int, Mesh>();
        private Mesh Boulder(int kind)
        {
            if (_boulders.TryGetValue(kind, out Mesh there)) return there;
            Model m = new Model { Is = Made.Rock };
            m.Boulder(_stone.Darkened(0.1f + 0.12f * (kind % 3)), kind, kind < 3 ? 2 : 1);
            return _boulders[kind] = m.Mesh();
        }

        private static readonly Shader SedgeShader = new Shader();
        private Mesh _sedge;
        private Mesh Sedge() // the blades of a meadow that are not left out at the water
        {
            if (_sedge != null) return _sedge;
            List<Vector3> points = new List<Vector3>(), normals = new List<Vector3>();
            List<Color> colors = new List<Color>();
            List<int> corners = new List<int>();
            Blades((at, look, up, blossom, shade) => { points.Add(at); normals.Add(look.Normalized()); colors.Add(new Color(up, blossom, shade)); corners.Add(corners.Count); }, 0);
            SedgeShader.Code = TrueGrass.Replace("smoothstep(0.35, 0.8, h - place.b)", "1.0");
            ShaderMaterial made = new ShaderMaterial { Shader = SedgeShader };
            made.SetShaderParameter(ColorName, _sward); made.SetShaderParameter(SquareName, 1e6f); Fit(made); _meadows.Add(made);
            ArrayMesh shape = Shape(points, normals, colors, corners); shape.SurfaceSetMaterial(0, made);
            return _sedge = shape;
        }
    }
}
