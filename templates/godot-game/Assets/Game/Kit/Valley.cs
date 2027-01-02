// What a land has besides, in the picture: its rivers, lakes and bridges (drawn by Sea and Land by themselves), how it looks up in the snow and in an autumn wood,
// fields, and the hills that go on behind its end. In Begin, in any order, one line for each:
//   _space.SnowAbove(35f);                                        snow on the ground, on trees and on roofs that stand higher than that, thicker the higher
//   _space.Autumn(-78, -30, 130);                                 red and golden trees around there, and leaves on the ground. Without a place: everywhere
//   _space.Flowers(20, 10, 60, Colors.Gold, Colors.White);        a meadow full of them, 60 metres from side to side
//   _space.Strew(Isle.Vines, _space.CropMesh(Crops.Vine));        a field from Land.Rows, on brown soil, that leans with the slope
// In Live: _space.Afloat(g.X, g.Z) is where a boat floats, also below a bridge.

using System;
using System.Collections.Generic;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    /// <summary>What grows in rows. One mesh is a metre of a row: Land.Rows(..., every 1000).</summary>
    public enum Crops { Vine, Corn, Tulip, Lavender }

    public sealed partial class Space
    {
        private const int MostLooks = 8;
        // What the land and everything that stands on it share: where it is white, where it is autumn, which meadow is full of flowers
        private const string Looks = @"
uniform float snow = 1e6; uniform int looks = 0; uniform vec4 look[8]; uniform vec3 look_color[8]; // look: x, z, half as wide, and 1 autumn or 2 flowers
float white(vec3 spot) { return snow > 1e5 ? 0.0 : smoothstep(-2.5, 3.5, spot.y - snow + (bumps(spot.xz * 0.05) - 0.5) * 12.0 + (bumps(spot.xz * 0.6) - 0.5) * 3.0); }
float around(int i, vec2 spot) { return smoothstep(1.0, 0.75, length(spot - look[i].xy) / look[i].z + (bumps(spot * 0.07) - 0.5) * 0.35); }
float autumn(vec2 spot) { float a = 0.0; for (int i = 0; i < looks; i++) if (look[i].w < 1.5) a = max(a, around(i, spot)); return a; }
vec3 worn(vec3 tone, vec3 spot) {
  float fine = bumps(spot.xz * 2.3 + 3.0), a = autumn(spot.xz);
  if (a > 0.0) tone = mix(tone, mix(vec3(0.5, 0.24, 0.05), vec3(0.62, 0.38, 0.08), fine), a * (0.25 + 0.5 * smoothstep(0.35, 0.65, bumps(spot.xz * 0.22 + 11.0) * 0.6 + fine * 0.4)));
  for (int i = 0; i < looks; i++) if (look[i].w > 1.5)
    tone = mix(tone, look_color[i], around(i, spot.xz) * (0.15 + 0.5 * smoothstep(0.55, 0.75, bumps(spot.xz * 1.9 + float(i) * 5.0))) * smoothstep(0.3, 0.6, bumps(spot.xz * 0.11 + float(i) * 9.0)));
  return tone;
}
vec3 worn_thing(vec3 tone, vec3 spot, vec2 trunk, float over_, float sways) {
  float any = chance(floor(trunk * 2.0) + 0.5), leaf = smoothstep(1.5, 1.66, tone.g / max(0.01, tone.b)) * step(tone.r, tone.g * 1.08) * step(0.001, sways);
  if (leaf > 0.0 && autumn(trunk) > 0.12 + 0.6 * fract(any * 17.0)) {
    vec3 to = any < 0.33 ? vec3(0.93, 0.66, 0.2) : any < 0.66 ? vec3(0.87, 0.45, 0.17) : any < 0.85 ? vec3(0.74, 0.27, 0.17) : vec3(0.8, 0.72, 0.28);
    tone = mix(tone, to * (0.45 + 0.85 * tone.g), leaf);
  }
  return mix(tone, vec3(0.94, 0.965, 1.0), white(vec3(trunk.x, spot.y, trunk.y)) * smoothstep(0.1, 0.45, over_ + (bumps(spot.xz * 2.6 + spot.y) - 0.5) * 0.5));
}
";
        private static readonly StringName LooksName = "looks", LookName = "look", LookColor = "look_color";

        private readonly Vector4[] _dress = new Vector4[MostLooks];
        private readonly Vector3[] _dressColor = new Vector3[MostLooks];
        private int _looks;
        private float _snow = 1e6f;
        private byte[] _places; // the map of the land for the shaders: how high, how far from a path, how high the water, how much is tilled

        /// <summary>Above this height everything is white.</summary>
        public void SnowAbove(float high) { _snow = high; Dress(); Photos.Ask("snow"); }

        /// <summary>The leaves around there are red and golden. Without a place: everywhere.</summary>
        public void Autumn(float x = 0f, float z = 0f, float wide = 100000f) { Look(x, z, wide, 1f, Colors.White); }

        /// <summary>A meadow full of flowers in these colours.</summary>
        public void Flowers(float x, float z, float wide, params Color[] colors)
        {
            int many = (int)Mathf.Min(6000f, wide * wide * 1.3f) / colors.Length;
            for (int i = 0; i < colors.Length; i++)
            {
                Look(x, z, wide, 2f, colors[i]);
                Strew(_land.Strew(70 + _looks, many, (int)x, (int)z, (int)wide, 0, 0), Blossoms(colors[i]));
            }
        }

        private void Look(float x, float z, float wide, float what, Color color)
        {
            if (_looks == MostLooks) throw new InvalidOperationException("no more than " + MostLooks + " places can look different: one with two colours is two");
            Color linear = color.SrgbToLinear();
            _dress[_looks] = new Vector4(x, z, wide * 0.5f, what); _dressColor[_looks++] = new Vector3(linear.R, linear.G, linear.B);
            Dress();
        }

        private void Dress()
        {
            foreach (ShaderMaterial one in _goes)
                if (one != _sea && one != _heaven) Dress(one);
        }

        private void Dress(ShaderMaterial one)
        {
            one.SetShaderParameter(WhiteName, _snow); one.SetShaderParameter(LooksName, _looks);
            one.SetShaderParameter(LookName, _dress); one.SetShaderParameter(LookColor, _dressColor);
        }

        // ---- fields ----

        private static readonly Dictionary<(Crops, int, Color?), Mesh> CropMeshes = new Dictionary<(Crops, int, Color?), Mesh>();

        /// <summary>A metre of a row, for Strew. Each number is a little different; color is for the flowers.</summary>
        public Mesh CropMesh(Crops kind, int number = 0, Color? color = null)
        {
            if (CropMeshes.TryGetValue((kind, number, color), out Mesh there)) return there;
            Model m = new Model();
            float Any(int what, float from, float to) { return Mathf.Lerp(from, to, Model.Part(number * 11 + (int)kind, what)); }
            if (kind == Crops.Vine)
            {
                Color leaves = new Color("7fa23c");
                m.Block(new Color("9a7c5c"), new Vector3(0f, -0.2f, 0.45f), new Vector3(0.07f, 1.75f, 0.07f), 0.01f);
                m.Tube(new Color("6b4c38"), 0.05f, 0.03f, new Vector3(0f, -0.1f, 0f), new Vector3(0.04f, 0.75f, 0.03f));
                m.Sway = 0.02f;
                m.Bush(leaves, new Vector3(0f, 0.92f, -0.02f), new Vector3(0.26f, 0.42f, 0.62f), 0.2f, number + 3, 2);
                m.Bush(leaves.Lightened(0.12f), new Vector3(Any(1, -0.1f, 0.1f), 1.34f, Any(2, -0.3f, 0.3f)), new Vector3(0.16f, 0.2f, 0.28f), 0.2f, number + 5, 1);
                m.Sway = 0f;
                for (int i = 0; i < 6; i++) // on each side a bunch of grapes
                    m.Pebble((color ?? new Color("5b3a74")).Lightened(0.06f * (i / 2)), new Vector3((i % 2 * 2 - 1) * (0.2f + 0.02f * (i / 2)), 0.62f + 0.07f * (i / 2), Any(4 + i % 2, -0.3f, 0.3f) + 0.05f * (i / 2 % 2)), Vector3.One * (0.045f + 0.008f * (i / 2)), 0f, 0, 0);
            }
            else if (kind == Crops.Corn)
            {
                for (int i = 0; i < 3; i++)
                {
                    float z = -0.33f + 0.33f * i, high = Any(i, 1.7f, 2.2f), turn = Any(i + 5, 0f, 6f);
                    Vector3 foot = new Vector3(Any(i + 9, -0.08f, 0.08f), -0.1f, z);
                    m.Sway = 0.05f;
                    m.Tube(new Color("8fa04a"), 0.03f, 0.02f, foot, foot + Vector3.Up * high);
                    for (int k = 0; k < 4; k++) // long leaves that hang over
                    {
                        Vector3 way = new Vector3(Mathf.Cos(turn + k * 2.5f), 0f, Mathf.Sin(turn + k * 2.5f)), from = foot + Vector3.Up * high * (0.3f + 0.16f * k);
                        m.Leaf(new Color("93ab45").Lerp(new Color("c9b55a"), 0.15f * k), 0.06f, from, from + way * 0.3f + Vector3.Up * 0.28f, from + way * 0.62f + Vector3.Up * 0.02f);
                    }
                    m.Pebble(color ?? new Color("e2b94a"), foot + new Vector3(0.06f, high * 0.6f, 0f), new Vector3(0.05f, 0.14f, 0.05f), 0f, 0, 1);
                }
            }
            else
            {
                bool tulip = kind == Crops.Tulip;
                for (int i = 0; i < (tulip ? 5 : 6); i++)
                {
                    float z = tulip ? -0.4f + 0.2f * i : -0.42f + 0.17f * i, high = Any(i, 0.34f, 0.46f);
                    Vector3 foot = new Vector3(Any(i + 9, -0.08f, 0.08f), 0f, z + Any(i + 20, -0.05f, 0.05f));
                    m.Sway = 0.03f;
                    if (tulip)
                    {
                        for (int k = 0; k < 2; k++)
                        {
                            Vector3 way = new Vector3(Mathf.Cos(i * 2f + k * 3f), 0f, Mathf.Sin(i * 2f + k * 3f));
                            m.Leaf(new Color("6f9a55"), 0.035f, foot, foot + way * 0.08f + Vector3.Up * 0.16f, foot + way * 0.16f + Vector3.Up * 0.24f);
                        }
                        m.Leaf(new Color("7ba650"), 0.01f, foot, foot + Vector3.Up * high * 0.5f, foot + Vector3.Up * high);
                        m.Pebble((color ?? new Color("e0483e")).Lightened(0.14f * Model.Part(number, i + 30)), foot + Vector3.Up * high, new Vector3(0.078f, 0.1f, 0.078f), 0f, 0, 1);
                    }
                    else
                    {
                        m.Pebble(new Color("8a9a78"), foot + Vector3.Up * 0.14f, new Vector3(0.17f, 0.17f, 0.13f), 0.15f, number + i, 1);
                        for (int k = 0; k < 5; k++)
                        {
                            Vector3 way = new Vector3(Mathf.Cos(k * 1.3f + i), 0f, Mathf.Sin(k * 1.3f + i));
                            m.Leaf(color ?? new Color("8a6cc0"), 0.035f, foot + way * 0.06f + Vector3.Up * 0.2f, foot + way * 0.14f + Vector3.Up * 0.4f, foot + way * 0.2f + Vector3.Up * 0.55f);
                        }
                    }
                }
            }
            return CropMeshes[(kind, number, color)] = m.Mesh();
        }

        private static Mesh Blossoms(Color color)
        {
            Model m = new Model();
            for (int i = 0; i < 4; i++)
            {
                float turn = 1.7f * i, high = 0.3f + 0.09f * (i * 3 % 4);
                Vector3 way = new Vector3(Mathf.Cos(turn), 0f, Mathf.Sin(turn)), foot = way * (0.1f + 0.12f * i), tip = foot + way * 0.05f + Vector3.Up * high;
                m.Sway = 0.05f;
                m.Leaf(new Color("7ba650"), 0.014f, foot, foot.Lerp(tip, 0.5f), tip);
                for (int k = 0; k < 4; k++)
                {
                    Vector3 a = new Vector3(Mathf.Cos(k * 1.571f + turn), 0.35f, Mathf.Sin(k * 1.571f + turn)) * 0.07f;
                    m.Leaf(color, 0.045f, tip, tip + a * 0.6f, tip + a);
                }
            }
            return m.Mesh();
        }

        /// <summary>A piece of a row lies along the slope, and what stands in it stays upright.</summary>
        private Basis Row(Spot place, int every)
        {
            Basis turned = new Basis(Vector3.Up, Mathf.DegToRad(place.Turn));
            Vector3 along = turned.Z * every * 0.0005f, at = new Vector3(place.X, 0f, place.Z) * 0.001f;
            float rises = Mathf.Clamp(High(at.X + along.X, at.Z + along.Z) - High(at.X - along.X, at.Z - along.Z), -0.002f * every, 0.002f * every) / (every * 0.001f);
            float size = place.Size * 0.01f;
            return new Basis(turned.X * size, Vector3.Up * size, turned.Z + Vector3.Up * rises);
        }

        private void Till(Spots places)
        {
            Photos.Ask("soil");
            int side = _land.Cells + 1;
            foreach (Spot place in places.All)
            {
                int i = Math.Clamp((place.X + _land.Wide / 2) / _land.Cell, 0, _land.Cells - 1), j = Math.Clamp((place.Z + _land.Wide / 2) / _land.Cell, 0, _land.Cells - 1);
                for (int k = 0; k < 4; k++) BitConverter.TryWriteBytes(_places.AsSpan(((j + k / 2) * side + i + k % 2) * 8 + 6), (Half)1f);
            }
            using Image image = Image.CreateFromData(side, side, false, Image.Format.Rgbah, _places);
            _map.Update(image);
        }

        // ---- water ----

        /// <summary>How high the water stands at each corner, for the shaders. Beside the water it seems to go down little by little, so that its bank has no steps.</summary>
        private float[] Levels()
        {
            int side = _land.Cells + 1;
            float[] level = new float[side * side];
            bool any = false;
            for (int n = 0; n < level.Length; n++) { level[n] = Math.Max(-9f, _land.WaterAt(n % side, n / side) / 1000f); any |= level[n] >= 0f; }
            for (int way = 0; any && way < 2; way++) // there and back again
                for (int k = 0; k < level.Length; k++)
                {
                    int n = way == 0 ? k : level.Length - 1 - k, i = n % side, j = n / side, step = way == 0 ? -1 : 1;
                    if (i + step >= 0 && i + step < side) level[n] = Mathf.Max(level[n], level[n + step] - 0.7f);
                    if (j + step < 0 || j + step >= side) continue;
                    level[n] = Mathf.Max(level[n], level[n + step * side] - 0.7f);
                    for (int a = -1; a <= 1; a += 2) if (i + a >= 0 && i + a < side) level[n] = Mathf.Max(level[n], level[n + step * side + a] - 1f);
                }
            for (int n = 0; any && Style.Now.Real && n < level.Length; n++) // as real as it gets a bank is a metre wide, also where the hill falls away behind it, and wider where it is sand
            {
                int x = (n % side) * _land.Cell - _land.Wide / 2, z = (n / side) * _land.Cell - _land.Wide / 2; float beside = _land.FromWater(x, z) * 0.001f;
                if (beside > 0f && level[n] > 0.3f) level[n] = Mathf.Min(level[n], _land.Corner(n % side, n / side) * 0.001f - 0.5f * Mathf.Max(0f, beside - 0.6f - 5f * Sandy(x * 0.001f, z * 0.001f) * Mathf.SmoothStep(34f, 22f, _land.Steep(x, z))));
            }
            return level;
        }

        /// <summary>A place of the rules on the water there, also below a bridge.</summary>
        public Vector3 Afloat(int x, int z, float above = 0f) { return new Vector3(x / 1000f, _land.Water(x, z) / 1000f + above, z / 1000f); }

        private float Lowest()
        {
            int least = 0;
            for (int j = 0; j <= _land.Cells; j++) for (int i = 0; i <= _land.Cells; i++) if (_land.WaterAt(i, j) < 0) least = Math.Min(least, _land.Corner(i, j));
            return least / 1000f;
        }

        private void Streams()
        {
            foreach (Game.Sim.Land.Course lake in _land.Lakes)
            {
                List<Vector3> points = new List<Vector3>(), normals = new List<Vector3>();
                List<Color> still = Style.Now.Real ? new List<Color>() : null; // black says to the shader that this is a lake: no surf comes in, and the bank stands in it
                List<int> corners = new List<int>();
                float cell = _land.Cell / 1000f, half = _land.Wide / 2000f;
                int Of(int at) { return Math.Clamp((at + _land.Wide / 2) / _land.Cell, 0, _land.Cells); }
                bool Wet(int i, int j) { return Math.Abs(_land.WaterAt(i, j) - lake.High[0]) < 60 && _land.Corner(i, j) < lake.High[0]; }
                for (int j = Of(lake.Top); j < Of(lake.Foot); j++)
                    for (int i = Of(lake.Left); i < Of(lake.Right); i++)
                    {
                        if (!(Wet(i, j) || Wet(i + 1, j) || Wet(i, j + 1) || Wet(i + 1, j + 1))) continue;
                        int first = points.Count;
                        for (int k = 0; k < 4; k++) { points.Add(new Vector3((i + k % 2) * cell - half, lake.High[0] / 1000f, (j + k / 2) * cell - half)); normals.Add(Vector3.Up); still?.Add(Colors.Black); }
                        corners.AddRange(new[] { first, first + 1, first + 3, first, first + 3, first + 2 });
                    }
                if (corners.Count > 0) Put(Shape(points, normals, still, corners), _sea, Vector3.Zero, null, false);
                if (Style.Now.Real) Banks(lake);
            }
            foreach (Game.Sim.Land.Course river in _land.Rivers) if (Style.Now.Real) Brook(river); else Ribbon(river);
        }

        /// <summary>A river is one ribbon. In its colours: how steep it falls, where it flows to, and how still it is, for the shader of the sea.</summary>
        private void Ribbon(Game.Sim.Land.Course river)
        {
            List<(Vector3 At, bool Still)> line = new List<(Vector3, bool)>();
            for (int i = 0; i < river.X.Length; i++) line.Add((new Vector3(river.X[i], river.High[i] + 15, river.Z[i]) * 0.001f, river.Still[i]));
            Vector3 end = line[^1].At;
            float half = _land.Wide / 2000f;
            if (!line[^1].Still) // over the edge it goes on between the hills
            {
                Vector3 on = Mathf.Abs(end.X) > Mathf.Abs(end.Z) ? new Vector3(Mathf.Sign(end.X), 0f, 0f) : new Vector3(0f, 0f, Mathf.Sign(end.Z));
                for (int k = 1; k < Valleys; k++) line.Add((end + on * k, false));
            }
            List<Vector3> points = new List<Vector3>(), normals = new List<Vector3>();
            List<Color> colors = new List<Color>();
            List<Vector2> ways = new List<Vector2>();
            List<int> corners = new List<int>();
            float wide = (river.Wide + _land.Cell * 3 / 2) / 2000f, gone = 0f, quiet = line[0].Still ? 1f : 0f;
            int inside = 0;
            const int Across = 4;
            bool open = false;
            for (int i = 0; i < line.Count; i += 2)
            {
                (Vector3 at, bool still) = line[i];
                Vector3 before = line[Math.Max(0, i - 3)].At, after = line[Math.Min(line.Count - 1, i + 3)].At, way = after - before;
                float falls = -way.Y / Mathf.Max(0.01f, new Vector2(way.X, way.Z).Length());
                way.Y = 0f; way = way.Normalized();
                quiet = Mathf.MoveToward(quiet, still ? 1f : 0f, 0.14f);
                inside = still ? inside + 1 : 0;
                int left = 0; while (still && left < 12 && i + left < line.Count && line[i + left].Still) left++; // it begins a little before it leaves a lake
                if (inside > 9 && left >= 10 || inside > 9 && i + left >= line.Count) { open = false; continue; }
                gone += 2f / (1f + 5f * Mathf.Clamp(falls, 0f, 0.5f)); // where it is fast, its waves are drawn out
                int first = points.Count;
                for (int k = 0; k <= Across; k++)
                {
                    float beside = (k / (float)Across * 2f - 1f) * wide;
                    points.Add(at + new Vector3(-way.Z, 0f, way.X) * beside); normals.Add(Vector3.Up); ways.Add(new Vector2(beside, gone));
                    colors.Add(new Color(Mathf.Clamp(falls * 4f - 0.1f, 0f, 1f), way.X * 0.5f + 0.5f, way.Z * 0.5f + 0.5f, quiet));
                }
                if (open)
                    for (int k = 0; k < Across; k++)
                    {
                        int a = first - Across - 1 + k, b = first + k;
                        corners.AddRange(new[] { a, b + 1, a + 1, a, b, b + 1 });
                    }
                open = true;
            }
            if (corners.Count == 0) return;
            using Godot.Collections.Array all = new Godot.Collections.Array();
            all.Resize((int)Mesh.ArrayType.Max);
            all[(int)Mesh.ArrayType.Vertex] = points.ToArray(); all[(int)Mesh.ArrayType.Normal] = normals.ToArray();
            all[(int)Mesh.ArrayType.Color] = colors.ToArray(); all[(int)Mesh.ArrayType.TexUV] = ways.ToArray(); all[(int)Mesh.ArrayType.Index] = corners.ToArray();
            ArrayMesh made = new ArrayMesh();
            made.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, all);
            Put(made, _sea, Vector3.Zero, null, false);
        }

        /// <summary>Planks on beams from bank to bank, with a railing and legs in the water.</summary>
        private void Bridge(Game.Sim.Land.Course one)
        {
            Model m = new Model();
            Color wood = new Color("a98a68");
            float wide = one.Wide / 1000f;
            Vector3 P(int i) { return new Vector3(one.X[i], one.High[i], one.Z[i]) * 0.001f; }
            int many = one.X.Length, number = 0;
            Vector3 Side(int i) { Vector3 way = P(Math.Min(many - 1, i + 1)) - P(Math.Max(0, i - 1)); way.Y = 0f; way = way.Normalized(); return new Vector3(-way.Z, 0f, way.X); }
            for (int i = 0; i + 1 < many; i++)
            {
                Vector3 from = P(i), to = P(i + 1), way = to - from;
                int planks = Math.Max(1, Mathf.RoundToInt(way.Length() / 0.33f));
                Vector3 flat = new Vector3(way.X, 0f, way.Z);
                Basis lies = new Basis(Vector3.Up, Mathf.Atan2(flat.X, flat.Z)) * new Basis(Vector3.Right, -Mathf.Atan2(way.Y, flat.Length()));
                for (int k = 0; k < planks; k++, number++)
                {
                    m.Place = new Transform3D(lies, from.Lerp(to, (k + 0.5f) / planks));
                    m.Block(wood.Darkened(0.16f * Model.Part(number, 3)), new Vector3(0.05f * (Model.Part(number, 4) - 0.5f), -0.09f, 0f), new Vector3(wide + 0.1f, 0.1f, way.Length() / planks - 0.03f), 0.02f);
                }
            }
            m.Place = Transform3D.Identity;
            for (int side = -1; side <= 1; side += 2)
            {
                List<Vector3> rail = new List<Vector3>(), beam = new List<Vector3>();
                for (int i = 1; i < many - 1; i += 2)
                {
                    Vector3 at = P(i) + Side(i) * side * wide * 0.5f;
                    float ground = _land.Bed((int)(at.X * 1000f), (int)(at.Z * 1000f)) / 1000f;
                    bool leg = i % 4 == 1;
                    m.Tube(wood.Darkened(0.22f), leg ? 0.11f : 0.06f, leg ? 0.08f : 0.05f, new Vector3(at.X, leg ? Mathf.Min(at.Y - 0.2f, ground - 0.4f) : at.Y - 0.1f, at.Z), at + Vector3.Up * 1.02f);
                    rail.Add(at + Vector3.Up * 0.98f); beam.Add(at - Side(i) * side * 0.25f - Vector3.Up * 0.2f);
                }
                if (rail.Count < 2) continue;
                m.Tube(wood.Lightened(0.06f), 0.055f, 0.055f, rail.ToArray());
                m.Tube(wood.Lightened(0.02f), 0.035f, 0.035f, rail.ConvertAll(at => at - Vector3.Up * 0.45f).ToArray());
                m.Tube(wood.Darkened(0.3f), 0.12f, 0.12f, beam.ToArray());
            }
            Put(m.Mesh(), Standing, Vector3.Zero);
        }

        // ---- where the land ends ----

        private const int Valleys = 260; // so far outside a river still has its valley
        private static readonly float[] Rings = { 0f, 4f, 10f, 18f, 28f, 42f, 60f, 82f, 110f, 145f, 190f, 245f, 315f, 400f, 500f, 620f, 760f };

        /// <summary>How far outside of the land that is, in metres; 0 and less is on it.</summary>
        private float Outside(float x, float z) { return Mathf.Max(Mathf.Abs(x), Mathf.Abs(z)) - _land.Wide / 2000f; }

        /// <summary>How high it is there, behind the end of the land: as its edge is, and then hills that rise the farther it is. Where the sea is at the edge, it is there, too.</summary>
        private float Hills(float x, float z)
        {
            float half = _land.Wide / 2000f - 0.01f, ex = Mathf.Clamp(x, -half, half), ez = Mathf.Clamp(z, -half, half), far = new Vector2(x - ex, z - ez).Length();
            int px = (int)(ex * 1000f), pz = (int)(ez * 1000f);
            float edge = _land.Bed(px, pz) / 1000f;
            if (edge < 0f) return Mathf.Max(-9f, edge - far * 0.1f);
            float dry = Mathf.Min(1f, edge / 2.5f) * Mathf.SmoothStep(6f, 45f, _land.FromWater(px, pz) / 1000f), calm = Mathf.SmoothStep(0f, 1f, Mathf.Clamp(far / (70f + edge * 3f + Valleys * (1f - dry)), 0f, 1f));
            calm *= Mathf.Lerp(Mathf.SmoothStep(Valleys * 0.8f, Valleys, far), 1f, Mathf.SmoothStep(2f, 30f, _land.FromWater(px, pz) / 1000f)); // where a river goes on, no hill lies in it
            float hill = Mathf.SmoothStep(0.25f, 0.9f, Wave(x / 150f, z / 150f) * 0.7f + Wave(x / 61f + 9f, z / 61f) * 0.3f);
            return Mathf.Lerp(edge, Mathf.Min(edge, 8f + far * 0.02f), calm) + calm * Mathf.Min(1f, edge) * (hill * (16f + 0.13f * far) + 2f * Wave(x / 21f, z / 21f));
        }

        /// <summary>A corner of the land, or how high it goes on behind it.</summary>
        private float Corner(int i, int j)
        {
            if (i >= 0 && j >= 0 && i <= _land.Cells && j <= _land.Cells) return _land.Corner(i, j) / 1000f;
            float cell = _land.Cell / 1000f, half = _land.Wide / 2000f;
            return Hills(i * cell - half, j * cell - half);
        }

        /// <summary>Is there a wood out there? 1 is in the middle of it.</summary>
        private float Wooded(float x, float z)
        {
            float out_ = Outside(x, z);
            return Mathf.SmoothStep(0.5f, 0.62f, Wave(x / 88f + 3f, z / 88f) * 0.65f + Wave(x / 31f, z / 31f + 5f) * 0.35f) * Mathf.SmoothStep(4f, 30f, out_) * Mathf.SmoothStep(5f, 9f, Hills(x, z));
        }

        /// <summary>Trees of few corners that stand in the woods out there. Farther away than that a wood is only a darker green.</summary>
        private void Woods(float half)
        {
            const float Far = 170f, Apart = 7f;
            Model fir = new Model(), round = new Model();
            Color dark = new Color("44745a");
            for (int i = 0; i < 2; i++)
            {
                round.Sway = fir.Sway = 0.03f;
                fir.Place = new Transform3D(Basis.Identity.Scaled(Vector3.One * 100f), new Vector3(0f, 1f + 2.2f * i, 0f)); // what is small has few corners
                fir.Turned(dark.Lightened(0.1f * i), Vector3.Zero, 0f, new Vector2(0.015f - 0.005f * i, 0f), new Vector2(0f, 0.034f - 0.004f * i));
            }
            round.Pebble(new Color("6a9650"), new Vector3(0f, 3f, 0f), new Vector3(1.9f, 1.7f, 1.9f), 0.25f, 3, 1);
            List<Spot>[] all = { new List<Spot>(), new List<Spot>() };
            int many = (int)((half + Far) / Apart);
            for (int j = -many; j <= many; j++)
                for (int i = -many; i <= many; i++)
                {
                    int number = (j + many) * 997 + i + many;
                    float x = (i + Model.Part(number, 1)) * Apart, z = (j + Model.Part(number, 2)) * Apart;
                    if (Outside(x, z) < 6f || Wooded(x, z) < 0.35f + 0.4f * Model.Part(number, 3)) continue;
                    all[Wave(x / 120f + 40f, z / 120f) + 0.3f * Model.Part(number, 4) > 0.6f ? 1 : 0].Add(new Spot((int)(x * 1000f), (int)(z * 1000f), number % 360, 110 + (int)(70f * Model.Part(number, 5))));
                }
            for (int k = 0; k < 2; k++) Strew(new Spots(0, all[k].ToArray()), k == 0 ? fir.Mesh() : round.Mesh(), null, 0.3f);
        }

        private static float Wave(float x, float z)
        {
            int i = Mathf.FloorToInt(x), j = Mathf.FloorToInt(z);
            float a = x - i, b = z - j;
            a = a * a * (3f - 2f * a); b = b * b * (3f - 2f * b);
            float C(int p, int q) { return Model.Part(p * 131 + 7, q); }
            return Mathf.Lerp(Mathf.Lerp(C(i, j), C(i + 1, j), a), Mathf.Lerp(C(i, j + 1), C(i + 1, j + 1), a), b);
        }

        /// <summary>Hills that go on behind the edge of a land that does not end in the sea.</summary>
        private void Beyond(Material material)
        {
            bool dry = false;
            for (int i = 0; i <= _land.Cells; i++) dry |= _land.Corner(i, 0) > 0 || _land.Corner(i, _land.Cells) > 0 || _land.Corner(0, i) > 0 || _land.Corner(_land.Cells, i) > 0;
            if (!dry) return;
            float half = _land.Wide / 2000f, cell = _land.Cell / 1000f;
            List<float> fine = new List<float>(), rough = new List<float>();
            for (int i = 0; i <= _land.Cells; i++) { fine.Add(i * cell - half); if (i % 2 == 0 || i == _land.Cells) rough.Add(i * cell - half); }
            for (int side = 0; side < 4; side++)
            {
                Vector3 On(float along, float out_) { float far = half + out_; return side == 0 ? new Vector3(along, 0f, -far) : side == 1 ? new Vector3(far, 0f, along) : side == 2 ? new Vector3(-along, 0f, far) : new Vector3(-far, 0f, -along); }
                const int Pieces = 4;
                for (int piece = 0; piece <= Pieces; piece++) // the last is the corner
                {
                    List<float> columns = new List<float>();
                    if (piece == Pieces) foreach (float ring in Rings) columns.Add(half + ring);
                    else for (int i = rough.Count * piece / Pieces; i <= Math.Min(rough.Count - 1, rough.Count * (piece + 1) / Pieces); i++) columns.Add(rough[i]);
                    List<Vector3> points = new List<Vector3>(), normals = new List<Vector3>();
                    List<Color> colors = new List<Color>();
                    List<int> corners = new List<int>();
                    int Point(Vector3 at, bool edge)
                    {
                        int i = Mathf.RoundToInt((at.X + half) / cell), j = Mathf.RoundToInt((at.Z + half) / cell);
                        at.Y = edge ? Corner(i, j) : Hills(at.X, at.Z);
                        points.Add(at); colors.Add(new Color(edge ? 1f : 1f - Wooded(at.X, at.Z), 1f, 1f));
                        normals.Add((edge ? new Vector3(Corner(i - 1, j) - Corner(i + 1, j), 2f * cell, Corner(i, j - 1) - Corner(i, j + 1)) // as the land itself has it there
                            : new Vector3(Hills(at.X - 2f, at.Z) - Hills(at.X + 2f, at.Z), 4f, Hills(at.X, at.Z - 2f) - Hills(at.X, at.Z + 2f))).Normalized());
                        return points.Count - 1;
                    }
                    int[] before = null;
                    for (int ring = 0; ring < Rings.Length; ring++)
                    {
                        int[] now = new int[columns.Count];
                        for (int i = 0; i < now.Length; i++) now[i] = Point(On(columns[i], Rings[ring]), ring == 0 && piece < Pieces);
                        for (int i = 0; before != null && i + 1 < now.Length; i++)
                        {
                            if (Mathf.Max(Mathf.Max(points[before[i]].Y, points[before[i + 1]].Y), Mathf.Max(points[now[i]].Y, points[now[i + 1]].Y)) < -0.4f) continue;
                            float middle = (columns[i] + columns[i + 1]) * 0.5f;
                            if (ring == 1 && piece < Pieces && columns[i + 1] - columns[i] > cell * 1.5f) // the edge of the land has a corner between two of these
                            {
                                int between = Point(On(middle, 0f), true);
                                corners.AddRange(new[] { before[i], now[i], between, between, now[i], now[i + 1], between, now[i + 1], before[i + 1] });
                            }
                            else corners.AddRange(new[] { before[i], now[i], now[i + 1], before[i], now[i + 1], before[i + 1] });
                        }
                        before = now;
                    }
                    if (corners.Count > 0) Put(Shape(points, normals, colors, corners), material, Vector3.Zero, null, false);
                }
            }
            Woods(half);
        }
    }
}
