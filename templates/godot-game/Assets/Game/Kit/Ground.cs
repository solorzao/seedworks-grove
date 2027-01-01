// The land of the rules (Assets/Sim/Land.cs) in the picture, what is strewn over it, the sea around it, and the camera that follows somebody. In Begin:
//   _space.Land(Isle.Island, grass, sand, rock, path);   _space.Sea(shallow, deep);
//   _space.Strew(Isle.Wood, mesh);                       one shape many times, each turned and as large as its place says
//   _space.Grass(grass, Colors.Gold);                    grass that moves in the wind, with flowers here and there
// A land may be 1000 metres wide, with thousands of trees: what is far away is drawn with fewer corners by itself, and what is small is left out.
// In Live: Vector3 her = _space.At(g.X, g.Z); stands on the ground there, and _space.Follow(her, g.Turn) looks at her from behind and above.

using System;
using System.Collections.Generic;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Space
    {
        private const string Noise = @"
float chance(vec2 p) { p = fract(p * vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x * 7.13); }
float bumps(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(chance(i), chance(i + vec2(1.0, 0.0)), f.x), mix(chance(i + vec2(0.0, 1.0)), chance(i + vec2(1.0, 1.0)), f.x), f.y); }
";
        private static readonly Shader GroundShader = new Shader { Code = @"shader_type spatial; render_mode specular_disabled;
uniform sampler2D map : filter_linear, repeat_disable; uniform vec2 fit; uniform vec3 sun = vec3(0.6, 0.9, 0.4);
uniform vec3 grass : source_color; uniform vec3 sand : source_color; uniform vec3 rock : source_color; uniform vec3 path : source_color;
varying vec3 at; varying vec3 n;
" + Noise + @"
void vertex() { at = VERTEX; n = NORMAL; }
void fragment() {
  float wide = bumps(at.xz * 0.045), patch_ = bumps(at.xz * 0.19 + 7.0), fine = bumps(at.xz * 1.7), level = at.y + (patch_ - 0.5) * 1.1 + (fine - 0.5) * 0.25;
  vec3 up = normalize(n);
  vec3 c = mix(grass, grass * vec3(1.28, 1.12, 0.62), smoothstep(0.45, 0.8, wide) * 0.75);
  c = mix(c, grass * vec3(0.62, 0.82, 0.86), smoothstep(0.52, 0.78, patch_) * 0.55);
  c = mix(c, sand, smoothstep(1.3, 0.95, level) * smoothstep(0.75, 0.95, up.y));
  float ledge = bumps(vec2((at.x + at.z) * 0.35, at.y * 1.9)), crack = bumps(vec2((at.x - at.z) * 1.1, at.y * 0.7)); // layers, and cracks through them
  vec3 stone = rock * (0.66 + 0.34 * smoothstep(0.3, 0.55, ledge) + 0.22 * smoothstep(0.6, 0.7, ledge) - 0.16 * smoothstep(0.68, 0.76, crack));
  c = mix(c, stone, smoothstep(0.82, 0.79, up.y + (patch_ - 0.5) * 0.06 + (fine - 0.5) * 0.07));
  c = mix(c, path * (0.94 + 0.12 * patch_), smoothstep(0.35, -0.15, texture(map, at.xz * fit.x + fit.y).g + (fine - 0.5) * 0.9) * smoothstep(0.05, 0.3, at.y));
  c *= mix(0.68, 1.0, smoothstep(0.05, 0.4, at.y + (fine - 0.5) * 0.12)); // wet
  c *= 0.95 + 0.1 * fine;
  ALBEDO = c * mix(vec3(0.72, 0.8, 1.0), vec3(1.1, 1.05, 0.92), 0.5 + 0.5 * dot(up, sun)); ROUGHNESS = 1.0; }" };

        private static readonly Shader SeaShader = new Shader { Code = @"shader_type spatial; render_mode unshaded, shadows_disabled;
uniform sampler2D map : filter_linear, repeat_disable; uniform vec2 fit; uniform float now = 0.0;
uniform vec3 shallow : source_color; uniform vec3 deep : source_color; uniform vec3 edge : source_color = vec3(0.75, 0.87, 0.93); uniform vec3 top : source_color = vec3(0.3, 0.55, 0.8);
uniform vec3 sun = vec3(0.49, 0.74, 0.33); uniform vec3 shine : source_color = vec3(1.0, 0.95, 0.85); uniform vec3 lit = vec3(1.0);
uniform vec3 lamp_at[12]; uniform vec3 lamp_color[12]; uniform int lamps = 0;
varying vec3 at;
" + Noise + @"
float swell(vec2 p) { return bumps(p * 0.16 + vec2(now * 0.10, now * 0.07)) * 1.6 + bumps(p * 0.55 - vec2(now * 0.22, -now * 0.16)) * 0.55 + bumps(p * vec2(1.5, 1.9) + vec2(now * 0.5, now * 0.35)) * 0.16; }
void vertex() { VERTEX.y += 0.07 * sin(now * 0.8); at = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; }
void fragment() {
  vec2 m = at.xz * fit.x + fit.y; float inside = step(abs(m.x - 0.5), 0.5) * step(abs(m.y - 0.5), 0.5);
  float depth = mix(9.0, -texture(map, m).r, inside);
  vec3 to = at - CAMERA_POSITION_WORLD; float far = length(to); to /= far;
  float calm = 1.0 / (1.0 + far * 0.02), h = swell(at.xz);
  vec3 n = normalize(vec3((h - swell(at.xz + vec2(0.35, 0.0))) * calm, 0.9, (h - swell(at.xz + vec2(0.0, 0.35))) * calm));
  vec3 r = reflect(to, n); r.y = abs(r.y);
  float wide = bumps(at.xz * 0.03 + 3.0);
  vec3 c = mix(shallow, deep, smoothstep(0.1, 5.5, depth + (wide - 0.5) * 2.0));
  c *= 0.9 + 0.2 * smoothstep(0.9, 1.7, h) * calm + 0.06 * wide;
  c *= lit;
  c = mix(c, mix(edge, top, smoothstep(0.0, 0.6, r.y)), 0.08 + 0.5 * pow(1.0 - clamp(dot(-to, n), 0.0, 1.0), 3.0));
  // Foam: a seam where it touches, and two that come in
  float ragged = bumps(at.xz * 1.1 + now * 0.15), slow = bumps(at.xz * 0.12);
  float seam = smoothstep(0.34, 0.1, depth + 0.16 * sin(now * 0.8 + slow * 7.0) + (ragged - 0.5) * 0.35);
  float comes = fract(depth * 0.75 + now * 0.11 + slow * 1.3), line = smoothstep(0.84, 0.97, comes) * smoothstep(1.0, 0.985, comes);
  seam = max(seam, line * smoothstep(0.35, 0.6, ragged) * smoothstep(1.9, 0.4, depth) * 0.8);
  c = mix(c, vec3(0.97, 0.985, 1.0) * lit, clamp(seam, 0.0, 1.0) * 0.92);
  // The glitter: many small mirrors under sun and moon
  float mirror = max(0.0, dot(normalize(vec3(r.x, r.y * 0.55 + sun.y * 0.45, r.z)), sun)), spark = bumps(at.xz * vec2(1.3, 2.6) + vec2(now * 0.9, -now * 0.6));
  c += shine * (pow(mirror, 90.0) * 0.35 + pow(mirror, 28.0) * smoothstep(0.66, 0.8, spark) * 1.1) * smoothstep(0.0, 0.5, depth);
  for (int i = 0; i < lamps; i++) { // a lamp draws its line over the water
    vec3 l = lamp_at[i] - at; float along = max(0.0, dot(l, r)), beside = length(l - r * along);
    c += lamp_color[i] * exp(-beside * beside * 0.35) * (0.35 + 0.65 * smoothstep(0.35, 0.7, spark)) / (1.0 + along * 0.06);
  }
  ALBEDO = c; }" };

        private Game.Sim.Land _land;
        private static readonly StringName GrassName = "grass", SandName = "sand", RockName = "rock", PathName = "path", MapName = "map",
            FitName = "fit", ShallowName = "shallow", DeepName = "deep", ColorName = "color", FlowerName = "flower", SquareName = "square", FlowersName = "flowers", EyeName = "eye";
        private ImageTexture _map;
        private ShaderMaterial _sea;
        private readonly List<ShaderMaterial> _meadows = new List<ShaderMaterial>();
        private float _behind, _up = -1f;

        /// <summary>Draws this land. Colours: what grows, what lies at the water, what is steep, and the paths (without it a light brown).</summary>
        public void Land(Game.Sim.Land land, Color grass, Color sand, Color rock, Color? path = null)
        {
            _land = land;
            int side = land.Cells + 1, n = 0;
            byte[] map = new byte[side * side * 4];
            for (int j = 0; j < side; j++)
                for (int i = 0; i < side; i++)
                {
                    BitConverter.TryWriteBytes(map.AsSpan(n), (Half)(land.Corner(i, j) / 1000f));
                    BitConverter.TryWriteBytes(map.AsSpan(n + 2), (Half)(land.PathAt(i, j) / 1000f));
                    n += 4;
                }
            using (Image image = Image.CreateFromData(side, side, false, Image.Format.Rgh, map)) _map = ImageTexture.CreateFromImage(image);
            ShaderMaterial made = new ShaderMaterial { Shader = GroundShader };
            made.SetShaderParameter(GrassName, grass); made.SetShaderParameter(SandName, sand); made.SetShaderParameter(RockName, rock);
            made.SetShaderParameter(PathName, path ?? new Color("c9a878"));
            Fit(made);
            const int Piece = 24; // squares on a side: what the camera does not see is not drawn
            for (int j = 0; j < land.Cells; j += Piece) for (int i = 0; i < land.Cells; i += Piece)
            {
                int right = Math.Min(i + Piece, land.Cells), bottom = Math.Min(j + Piece, land.Cells);
                bool rough = land.Wide > 400000 && !Near(i, j, right, bottom); // a wide land is drawn with larger squares far away, but not where a dam or a cutting is
                Field(made, i, j, right, bottom, 1, 0f, rough ? Far : 0f);
                if (rough) Field(made, i, j, right, bottom, 4, Far, 0f);
            }
            Camera.Far = Mathf.Max(Camera.Far, land.Wide / 1000f * 3f);
            Sun.DirectionalShadowMaxDistance = 130f;
            Air.FogDepthBegin = 60f; Air.FogDepthEnd = Camera.Far * 0.8f; Air.FogDensity = 1f; // the sea ends in the sky
        }

        private void Fit(ShaderMaterial made)
        {
            float side = _land.Cells + 1f;
            made.SetShaderParameter(MapName, _map);
            made.SetShaderParameter(FitName, new Vector2(_land.Cells / side * 1000f / _land.Wide, 0.5f)); // from metres to the map
            Goes(made);
        }

        private const float Far = 170f; // metres

        private bool Near(int left, int top, int right, int bottom) // a railway or a road?
        {
            float cell = _land.Cell / 1000f, half = _land.Wide / 2000f, by = 12f;
            foreach (Track line in _land.Tracks)
                for (int s = 0; s <= line.Long; s += 8000)
                {
                    Track.Place at = line.At(s);
                    float x = (at.X / 1000f + half) / cell, z = (at.Z / 1000f + half) / cell, off = by / cell;
                    if (x > left - off && x < right + off && z > top - off && z < bottom + off) return true;
                }
            return false;
        }

        private void Field(ShaderMaterial material, int left, int top, int right, int bottom, int step, float begin, float end)
        {
            List<Vector3> points = new List<Vector3>(), normals = new List<Vector3>();
            List<int> corners = new List<int>();
            Dictionary<int, int> made = new Dictionary<int, int>();
            float cell = _land.Cell / 1000f, half = _land.Wide / 2000f;
            float High(int i, int j) { return _land.Corner(Math.Clamp(i, 0, _land.Cells), Math.Clamp(j, 0, _land.Cells)) / 1000f; }
            int Corner(int i, int j, float deep = 0f)
            {
                int key = (j * (_land.Cells + 1) + i) * 2 + (deep > 0f ? 1 : 0);
                if (made.TryGetValue(key, out int there)) return there;
                points.Add(new Vector3(i * cell - half, High(i, j) - deep, j * cell - half));
                normals.Add(new Vector3(High(i - 1, j) - High(i + 1, j), 2f * cell, High(i, j - 1) - High(i, j + 1)).Normalized());
                return made[key] = points.Count - 1;
            }
            void Skirt(int i, int j, int x, int z) // down from its edge: no gap to a neighbour with small squares
            {
                int a = Corner(i, j), b = Corner(x, z), c = Corner(i, j, 4f), d = Corner(x, z, 4f);
                corners.AddRange(new[] { a, b, d, a, d, c, a, d, b, a, c, d });
            }
            for (int j = top; j < bottom; j += step)
                for (int i = left; i < right; i += step)
                {
                    int x = Math.Min(i + step, right), z = Math.Min(j + step, bottom);
                    if (Mathf.Max(Mathf.Max(High(i, j), High(x, j)), Mathf.Max(High(i, z), High(x, z))) < -0.4f) continue; // nobody sees it below the sea
                    int a = Corner(i, j), b = Corner(x, j), c = Corner(i, z), d = Corner(x, z);
                    corners.AddRange(new[] { a, b, d, a, d, c }); // as Height in the rules goes, so that feet stand on it
                    if (step == 1) continue;
                    if (i == left) Skirt(i, j, i, z);
                    if (x == right) Skirt(x, j, x, z);
                    if (j == top) Skirt(i, j, x, j);
                    if (z == bottom) Skirt(i, z, x, z);
                }
            if (corners.Count == 0) return;
            MeshInstance3D piece = Put(Shape(points, normals, null, corners), Pierced(material, new Rect2(left * cell - half, top * cell - half, (right - left) * cell, (bottom - top) * cell)), Vector3.Zero);
            piece.VisibilityRangeBegin = begin; piece.VisibilityRangeEnd = end;
        }

        private static ArrayMesh Shape(List<Vector3> points, List<Vector3> normals, List<Color> colors, List<int> corners)
        {
            using Godot.Collections.Array all = new Godot.Collections.Array();
            all.Resize((int)Mesh.ArrayType.Max);
            all[(int)Mesh.ArrayType.Vertex] = points.ToArray(); all[(int)Mesh.ArrayType.Normal] = normals.ToArray();
            if (colors != null) all[(int)Mesh.ArrayType.Color] = colors.ToArray();
            all[(int)Mesh.ArrayType.Index] = corners.ToArray();
            ArrayMesh made = new ArrayMesh();
            made.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, all);
            return made;
        }

        /// <summary>The sea at height 0 as far as one sees, with foam at the shore of the land that was drawn before it.</summary>
        public void Sea(Color shallow, Color deep)
        {
            _sea = new ShaderMaterial { Shader = SeaShader };
            _sea.SetShaderParameter(ShallowName, shallow); _sea.SetShaderParameter(DeepName, deep);
            if (_land != null) Fit(_sea); else { _sea.SetShaderParameter(FitName, new Vector2(0f, 9f)); Goes(_sea); }
            Camera.Far = Mathf.Max(Camera.Far, 1200f);
            float wide = Camera.Far * 1.9f;
            Put(new PlaneMesh { Size = new Vector2(wide, wide), SubdivideWidth = 15, SubdivideDepth = 15 }, _sea, Vector3.Zero, null, false);
        }

        /// <summary>A place of the rules (thousandths of a metre) on the ground, or so far above it. On the water it is 0.</summary>
        public Vector3 At(int x, int z, float above = 0f) { return new Vector3(x / 1000f, Mathf.Max(0f, _land.Height(x, z) / 1000f) + above, z / 1000f); }

        /// <summary>How high the ground is, in metres, as everything here.</summary>
        public float High(float x, float z) { return _land == null ? 0f : _land.Height((int)(x * 1000f), (int)(z * 1000f)) / 1000f; }

        /// <summary>One shape at all these places, drawn as a few things however many they are. Without a material it has the one of the shape.
        /// What is small is left out far away. sink: so far it stands in the ground, for slopes.</summary>
        public void Strew(Spots places, Mesh mesh, Material material = null, float sink = 0.05f)
        {
            float large = mesh.GetAabb().Size.Length(), seen = Mathf.Clamp(large * 75f, 60f, 2000f), piece = seen < 200f ? 24f : 60f;
            Dictionary<(int, int), List<Transform3D>> pieces = new Dictionary<(int, int), List<Transform3D>>();
            foreach (Spot place in places.All)
            {
                Vector3 at = At(place.X, place.Z, -sink);
                (int, int) key = (Mathf.FloorToInt(at.X / piece), Mathf.FloorToInt(at.Z / piece));
                if (!pieces.TryGetValue(key, out List<Transform3D> there)) pieces[key] = there = new List<Transform3D>();
                there.Add(new Transform3D(new Basis(Vector3.Up, Mathf.DegToRad(place.Turn)).Scaled(Vector3.One * place.Size * 0.01f), at));
            }
            Mesh rough = Rough(mesh, large / 12f);
            foreach (KeyValuePair<(int, int), List<Transform3D>> one in pieces)
            {
                Vector3 middle = one.Value[0].Origin; // what is far is measured from here
                void Some(Mesh shape, float begin, float end)
                {
                    MultiMesh many = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = shape, InstanceCount = one.Value.Count };
                    for (int i = 0; i < one.Value.Count; i++) many.SetInstanceTransform(i, new Transform3D(one.Value[i].Basis, one.Value[i].Origin - middle));
                    AddChild(new MultiMeshInstance3D { Multimesh = many, MaterialOverride = material, Position = middle, VisibilityRangeBegin = begin, VisibilityRangeEnd = end,
                        CastShadow = large < 1.2f ? GeometryInstance3D.ShadowCastingSetting.Off : GeometryInstance3D.ShadowCastingSetting.On });
                }
                float last = seen < 2000f ? seen : 0f, close = large * 16f;
                if (rough == null || (last > 0f && close > last)) { Some(mesh, 0f, last); continue; }
                Some(mesh, 0f, close); Some(rough, close, last);
            }
        }

        private readonly Dictionary<Mesh, Mesh> _rough = new Dictionary<Mesh, Mesh>();

        /// <summary>The same shape with a tenth of its corners, for far away: what lies close together becomes one corner. None for a shape that is simple anyway.</summary>
        private Mesh Rough(Mesh mesh, float cell)
        {
            if (_rough.TryGetValue(mesh, out Mesh there)) return there;
            if (mesh.GetFaces().Length < 1200) return _rough[mesh] = null;
            ArrayMesh made = new ArrayMesh();
            for (int surface = 0; surface < mesh.GetSurfaceCount(); surface++)
            {
                using Godot.Collections.Array all = mesh.SurfaceGetArrays(surface);
                Vector3[] at = all[(int)Mesh.ArrayType.Vertex].AsVector3Array(), up = all[(int)Mesh.ArrayType.Normal].AsVector3Array();
                Color[] own = all[(int)Mesh.ArrayType.Color].AsColorArray();
                Vector2[] uv = all[(int)Mesh.ArrayType.TexUV].AsVector2Array();
                int[] corners = all[(int)Mesh.ArrayType.Index].AsInt32Array();
                Dictionary<Vector3I, (Vector3 sum, int many)> cells = new Dictionary<Vector3I, (Vector3, int)>();
                Dictionary<(Vector3I, Color, int), int> points = new Dictionary<(Vector3I, Color, int), int>();
                List<(Vector3I cell, Vector3 up, int of)> kept = new List<(Vector3I, Vector3, int)>();
                int[] to = new int[at.Length];
                for (int i = 0; i < at.Length; i++)
                {
                    Vector3I cellOf = new Vector3I(Mathf.FloorToInt(at[i].X / cell), Mathf.FloorToInt(at[i].Y / cell), Mathf.FloorToInt(at[i].Z / cell));
                    cells.TryGetValue(cellOf, out (Vector3 sum, int many) so);
                    cells[cellOf] = (so.sum + at[i], so.many + 1);
                    int side = (up[i].X < 0f ? 1 : 0) + (up[i].Y < 0f ? 2 : 0) + (up[i].Z < 0f ? 4 : 0); // both sides of a cloth stay
                    (Vector3I, Color, int) key = (cellOf, own.Length > 0 ? own[i] : Colors.White, side);
                    if (!points.TryGetValue(key, out to[i])) { points[key] = to[i] = kept.Count; kept.Add((cellOf, Vector3.Zero, i)); }
                    (Vector3I c, Vector3 n, int of) = kept[to[i]];
                    kept[to[i]] = (c, n + up[i], of);
                }
                Vector3 On(int i) { (Vector3 sum, int many) = cells[kept[i].cell]; return sum / many; }
                List<int> left = new List<int>();
                int count = corners.Length > 0 ? corners.Length : at.Length;
                for (int i = 0; i + 2 < count; i += 3)
                {
                    int a = to[corners.Length > 0 ? corners[i] : i], b = to[corners.Length > 0 ? corners[i + 1] : i + 1], c = to[corners.Length > 0 ? corners[i + 2] : i + 2];
                    if (kept[a].cell == kept[b].cell || kept[b].cell == kept[c].cell || kept[a].cell == kept[c].cell) continue;
                    if ((On(b) - On(a)).Cross(On(c) - On(a)).Dot(kept[a].up + kept[b].up + kept[c].up) > 0f) (b, c) = (c, b); // it is seen from outside
                    left.Add(a); left.Add(b); left.Add(c);
                }
                if (left.Count == 0) continue;
                using Godot.Collections.Array some = new Godot.Collections.Array();
                some.Resize((int)Mesh.ArrayType.Max);
                Vector3[] places = new Vector3[kept.Count], normals = new Vector3[kept.Count];
                for (int i = 0; i < kept.Count; i++) { places[i] = On(i); normals[i] = kept[i].up.Normalized(); }
                some[(int)Mesh.ArrayType.Vertex] = places; some[(int)Mesh.ArrayType.Normal] = normals; some[(int)Mesh.ArrayType.Index] = left.ToArray();
                if (own.Length > 0) some[(int)Mesh.ArrayType.Color] = kept.ConvertAll(one => own[one.of]).ToArray();
                if (uv.Length > 0) some[(int)Mesh.ArrayType.TexUV] = kept.ConvertAll(one => uv[one.of]).ToArray();
                made.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, some);
                made.SurfaceSetMaterial(made.GetSurfaceCount() - 1, mesh.SurfaceGetMaterial(surface));
            }
            return _rough[mesh] = made;
        }

        // So many tufts lie in a square around the camera and no more. Who leaves it on one side comes in again on the other, at the height of the map there.
        private const float Meadow = 56f;
        private static readonly Shader GrassShader = new Shader { Code = @"shader_type spatial; render_mode specular_disabled, cull_disabled;
uniform sampler2D map : filter_linear, repeat_disable; uniform vec2 fit; uniform vec3 eye; uniform float square; uniform float flowers = 0.0;
uniform vec3 color : source_color; uniform vec3 flower : source_color; uniform float now = 0.0; uniform vec3 sun = vec3(0.54, 0.81, 0.36);
varying vec3 c;
" + Noise + @"
float high(vec2 p) { return textureLod(map, p * fit.x + fit.y, 0.0).r; }
void vertex() {
  vec2 foot = MODEL_MATRIX[3].xz; foot += square * floor((eye.xz - foot) / square + 0.5);
  float h = high(foot), wide = bumps(foot * 0.045), patch_ = bumps(foot * 0.19 + 7.0), any = chance(floor(foot * 3.0));
  float steep = length(vec2(high(foot + vec2(1.5, 0.0)) - h, high(foot + vec2(0.0, 1.5)) - h)) / 1.5;
  float size = smoothstep(0.5, 0.36, distance(foot, eye.xz) / square) * smoothstep(1.2, 1.7, h) * smoothstep(0.75, 0.5, steep)
    * smoothstep(0.1, 0.7, textureLod(map, foot * fit.x + fit.y, 0.0).g) * (0.55 + 0.9 * patch_) * (0.75 + 0.5 * any);
  size *= mix(1.0, smoothstep(0.52, 0.66, bumps(foot * 0.09 + 40.0)), flowers); // flowers stand together
  vec3 at = vec3(foot.x, h, foot.y) + mat3(MODEL_MATRIX) * VERTEX * size;
  float by = COLOR.r * COLOR.r * 0.13 * size * (0.5 + sin(now * 1.7 + at.x * 0.3 + at.z * 0.22) * 0.7 + sin(now * 3.9 + at.x * 1.3) * 0.25);
  VERTEX = (inverse(MODEL_MATRIX) * vec4(at + vec3(by, 0.0, by * 0.4), 1.0)).xyz;
  c = mix(color, color * vec3(1.28, 1.12, 0.62), smoothstep(0.45, 0.8, wide) * 0.75); // the colour of the ground there, and lighter at the tips
  c = mix(c, color * vec3(0.62, 0.82, 0.86), smoothstep(0.52, 0.78, patch_) * 0.55) * (0.84 + 0.36 * COLOR.r);
  c = mix(c * mix(vec3(0.72, 0.8, 1.0), vec3(1.1, 1.05, 0.92), 0.5 + 0.5 * sun.y), flower, COLOR.g); }
void fragment() { NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz); ALBEDO = c; ROUGHNESS = 1.0; }" };

        /// <summary>Grass around the camera on the land that was drawn before it, where it is neither path nor sand nor steep. With a second colour there are flowers.
        /// It costs the same on an island of any size.</summary>
        public void Grass(Color grass, Color? flower = null)
        {
            Meadows(grass, grass, 9000, 0);
            if (flower is Color color) Meadows(grass, color, 900, 1);
        }

        private void Meadows(Color grass, Color flower, int count, int blossoms)
        {
            List<Vector3> points = new List<Vector3>(), normals = new List<Vector3>();
            List<Color> colors = new List<Color>();
            List<int> corners = new List<int>();
            void Point(Vector3 at, float up, float blossom) { points.Add(at); normals.Add(Vector3.Up); colors.Add(new Color(up, blossom, 0f)); corners.Add(corners.Count); }
            for (int i = 0; i < 6; i++)
            {
                float turn = i * 2.4f, high = 0.3f + 0.16f * ((i * 5) % 7) / 7f;
                Vector3 way = new Vector3(Mathf.Cos(turn), 0f, Mathf.Sin(turn)), side = new Vector3(-way.Z, 0f, way.X) * 0.035f, foot = way * (0.04f + 0.03f * i), tip = foot + way * 0.12f + Vector3.Up * high;
                Point(foot - side, 0f, 0f); Point(foot + side, 0f, 0f); Point(tip, 1f, 0f);
                for (int k = 0; k < 5 * blossoms * (i % 2); k++) // a blossom of five petals
                {
                    Vector3 a = new Vector3(Mathf.Cos(k * 1.257f), 0.35f, Mathf.Sin(k * 1.257f)) * 0.08f, b = new Vector3(Mathf.Cos(k * 1.257f + 0.95f), 0.35f, Mathf.Sin(k * 1.257f + 0.95f)) * 0.08f;
                    Point(tip, 1f, 0.75f); Point(tip + a, 1f, 1f); Point(tip + b, 1f, 1f);
                }
            }
            ShaderMaterial material = new ShaderMaterial { Shader = GrassShader };
            material.SetShaderParameter(ColorName, grass); material.SetShaderParameter(FlowerName, flower);
            material.SetShaderParameter(SquareName, Meadow); material.SetShaderParameter(FlowersName, blossoms);
            Fit(material);
            _meadows.Add(material);
            MultiMesh many = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = Shape(points, normals, colors, corners), InstanceCount = count };
            Rng chance = new Rng(count);
            for (int i = 0; i < count; i++)
                many.SetInstanceTransform(i, new Transform3D(new Basis(Vector3.Up, chance.NextInt(628) * 0.01f), new Vector3(chance.NextInt(5600) * 0.01f, 0f, chance.NextInt(5600) * 0.01f)));
            AddChild(new MultiMeshInstance3D { Multimesh = many, MaterialOverride = material, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                CustomAabb = new Aabb(-Vector3.One * 5000f, Vector3.One * 10000f) }); // it is always where the camera is
        }

        /// <summary>In Live: the camera follows somebody from so far behind and so high above, glides, and goes up where a hill is in its way.
        /// turn: where somebody goes, in degrees, as Land.Ahead takes it: 0 is away from the one who looks.</summary>
        public void Follow(Vector3 who, float turn = 0f, float far = 9f, float up = 4.5f)
        {
            if (_up < 0f) { _behind = turn; _up = up; }
            float away = Mathf.PosMod(turn - _behind + 180f, 360f) - 180f;
            _behind += away * (Mathf.Abs(away) > 150f ? 0.004f : 0.03f); // who comes towards it is seen from the front for a while
            Vector3 head = who + Vector3.Up * 1.3f, back = new Vector3(-Mathf.Sin(Mathf.DegToRad(_behind)), 0f, Mathf.Cos(Mathf.DegToRad(_behind)));
            float needs = up;
            for (int i = 1; i <= 12; i++) // the straight line from the head to the camera stays above the ground
            {
                float part = i / 12f;
                Vector3 there = head + back * far * part;
                needs = Mathf.Max(needs, (Mathf.Max(0f, High(there.X, there.Z)) + 0.7f - head.Y) / part);
            }
            _up = Mathf.Lerp(_up, needs, needs > _up ? 0.12f : 0.03f);
            float near = Mathf.Min(1f, 1.6f * far / Mathf.Max(0.01f, _up)); // under a steep wall it comes nearer, too
            Vector3 look = head - back * 3f + Vector3.Up * 0.5f; // a little ahead, where the world is
            Glide(look, back * (far * near + 3f) + Vector3.Up * (_up - 0.5f), 0.14f);
            float lowest = Mathf.Max(0f, High(Camera.Position.X, Camera.Position.Z)) + 0.5f;
            if (Camera.Position.Y < lowest) Camera.LookAtFromPosition(new Vector3(Camera.Position.X, lowest, Camera.Position.Z), _look, Vector3.Up);
        }
    }
}
