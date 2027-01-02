// The land of the rules (Assets/Sim/Land.cs) in the picture, what is strewn over it, the sea around it, and the camera that follows somebody. In Begin:
//   _space.Land(Isle.Island, grass, sand, rock, path);   _space.Sea(shallow, deep);
//   _space.Strew(Isle.Wood, mesh);                       one shape many times, each turned and as large as its place says
//   _space.Grass(grass, Colors.Gold);                    grass that moves in the wind, with flowers here and there
// A land may be 1000 metres wide, with thousands of trees: what is far away is drawn with fewer corners by itself, and what is small is left out.
// In Live: Vector3 her = _space.At(g.X, g.Z); stands on the ground there, and _space.Follow(her, g.Turn, tall: 0.33f, horizon: 0.4f)
// looks at her from behind and above, as in the picture that was chosen. _space.Build(Isle.Village) puts the houses there that stop her in the rules.

using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Space
    {
        internal const string Noise = @"
float chance(vec2 p) { p = fract(p * vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x * 7.13); }
float bumps(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(chance(i), chance(i + vec2(1.0, 0.0)), f.x), mix(chance(i + vec2(0.0, 1.0)), chance(i + vec2(1.0, 1.0)), f.x), f.y); }
";
        private static readonly Shader GroundShader = new Shader { Code = @"shader_type spatial; render_mode specular_disabled;
uniform sampler2D map : filter_linear, repeat_disable; uniform vec2 fit; uniform vec3 sun = vec3(0.6, 0.9, 0.4);
uniform vec3 grass : source_color; uniform vec3 sand : source_color; uniform vec3 rock : source_color; uniform vec3 path : source_color;
varying " + Whole + "vec3 at; varying vec3 n; varying " + Whole + @"vec3 shade;
" + Noise + Breeze + Painting + Looks + @"
void vertex() { at = VERTEX; n = NORMAL; shade = cloudy(at); }
void fragment() {
  float wide = bumps(at.xz * 0.045), patch_ = bumps(at.xz * 0.19 + 7.0), fine = bumps(at.xz * 1.7), level = at.y + (patch_ - 0.5) * 1.1 + (fine - 0.5) * 0.25;
  vec4 place = texture(map, at.xz * fit.x + fit.y); float over = min(at.y, (at.y - place.b) * 1.4); // above the sea, or above the river here
  level = min(level, over + (patch_ - 0.5) * 1.1 + (fine - 0.5) * 0.25);
  NORMAL = lies(NORMAL, VERTEX); vec3 up = FOLD > 0.0 ? facing(NORMAL, VERTEX, INV_VIEW_MATRIX) : normalize(n);
  vec3 c = mix(grass, grass * vec3(1.28, 1.12, 0.62), smoothstep(0.45, 0.8, wide) * 0.75);
  c = mix(c, grass * vec3(0.62, 0.82, 0.86), smoothstep(0.52, 0.78, patch_) * 0.55);
  c = worn(c, at);
  c = mix(c, c * vec3(0.34, 0.5, 0.55) * (0.75 + 0.5 * bumps(at.xz * 0.22)), 1.0 - COLOR.r); // far woods, as one sees them from here
  c = mix(c, sand, smoothstep(1.3, 0.95, level) * smoothstep(0.75, 0.95, up.y));
  float ledge = bumps(vec2((at.x + at.z) * 0.35, at.y * 1.9)), crack = bumps(vec2((at.x - at.z) * 1.1, at.y * 0.7)); // layers, and cracks through them
  vec3 stone = rock * (0.66 + 0.34 * smoothstep(0.3, 0.55, ledge) + 0.22 * smoothstep(0.6, 0.7, ledge) - 0.16 * smoothstep(0.68, 0.76, crack));
  c = mix(c, stone, smoothstep(0.82, 0.79, up.y + (patch_ - 0.5) * 0.06 + (fine - 0.5) * 0.07));
  c = mix(c, vec3(0.28, 0.17, 0.09) * (0.8 + 0.4 * fine), place.a * 0.85);
  c = mix(c, path * (0.94 + 0.12 * patch_), smoothstep(0.35, -0.15, place.g + (fine - 0.5) * 0.9) * smoothstep(0.05, 0.3, over));
  c = mix(c, vec3(0.86, 0.91, 1.0), white(at) * smoothstep(0.62, 0.8, up.y + (fine - 0.5) * 0.12) * (1.0 - 0.45 * smoothstep(0.3, -0.1, place.g)));
  c *= mix(0.68, 1.0, smoothstep(0.05, 0.4, over + (fine - 0.5) * 0.12)); // wet
  c *= 0.95 + 0.1 * fine;
  ALBEDO = c * mix(vec3(0.72, 0.8, 1.0), vec3(1.1, 1.05, 0.92), tone(0.5 + 0.5 * dot(facing(up, VERTEX, INV_VIEW_MATRIX), sun))) * shade; ROUGHNESS = 1.0; }" + Lamps };

        private static readonly Shader SeaShader = new Shader { Code = @"shader_type spatial; render_mode unshaded, shadows_disabled;
uniform sampler2D map : filter_linear, repeat_disable; uniform vec2 fit; uniform float now = 0.0;
uniform vec3 shallow : source_color; uniform vec3 deep : source_color; uniform vec3 edge : source_color = vec3(0.75, 0.87, 0.93); uniform vec3 top : source_color = vec3(0.3, 0.55, 0.8);
uniform vec3 sun = vec3(0.49, 0.74, 0.33); uniform vec3 shine : source_color = vec3(1.0, 0.95, 0.85); uniform vec3 lit = vec3(1.0);
uniform vec3 lamp_at[12]; uniform vec3 lamp_color[12]; uniform int lamps = 0;
varying vec3 lies_;
" + Noise + Breeze + Folding + @"
float ripples(vec2 p) { return bumps(p * vec2(0.8, 0.32)) * 1.1 + bumps(p * vec2(2.1, 0.8) + 9.0) * 0.5 + bumps(p * vec2(4.6, 2.0)) * 0.2; }
float swell(vec2 p) { return bumps(p * 0.16 - blown.xz * 0.035) * 1.6 + bumps(p * 0.55 - vec2(now * 0.22, -now * 0.16)) * 0.55 + bumps(p * vec2(1.5, 1.9) - blown.xz * 0.17) * 0.16; }
void vertex() { VERTEX.y += 0.07 * sin(now * 0.8); lies_ = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; }
void fragment() {
  vec3 at = lies_; if (FOLD > 0.0) at.xz = middle(at.xz / FOLD) * FOLD;
  vec2 m = at.xz * fit.x + fit.y; float inside = step(abs(m.x - 0.5), 0.5) * step(abs(m.y - 0.5), 0.5);
  float runs = 1.0 - COLOR.a, depth = mix(mix(9.0, 2.2, runs), at.y - 0.07 * sin(now * 0.8) - texture(map, m).r, inside); // runs: 1 in a river, 0 in a lake and the sea
  vec3 to = at - CAMERA_POSITION_WORLD; float far = length(to); to /= far;
  float calm = 1.0 / (1.0 + far * 0.02), h = swell(at.xz);
  vec2 lean = vec2(h - swell(at.xz + vec2(0.35, 0.0)), h - swell(at.xz + vec2(0.0, 0.35))), flow = vec2(UV.x, UV.y - now * 1.7);
  if (runs > 0.01) { // the waves go along with the river, and lie longer where it is fast
    vec2 down = COLOR.gb * 2.0 - 1.0; float here = ripples(flow);
    vec2 by = vec2(here - ripples(flow + vec2(0.25, 0.0)), here - ripples(flow + vec2(0.0, 0.25)));
    lean = mix(lean, (vec2(-down.y, down.x) * by.x + down * by.y) * 0.8, runs); h = mix(h, here * 1.25, runs);
  }
  vec3 n = normalize(vec3(lean.x * calm, 0.9, lean.y * calm));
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
  seam = max(seam, line * smoothstep(0.35, 0.6, ragged) * smoothstep(1.9, 0.4, depth) * 0.8 * (1.0 - runs));
  seam *= 1.0 - 0.55 * runs;
  seam = max(seam, runs * max(smoothstep(0.1, 0.5, COLOR.r), smoothstep(0.7, 0.4, depth) * 0.6) * smoothstep(0.5, 0.78, bumps(flow * vec2(1.7, 0.45)) + (ragged - 0.5) * 0.35)); // where it falls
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
        private static readonly StringName WhiteName = "snow", GrassName = "grass", SandName = "sand", RockName = "rock", PathName = "path", MapName = "map",
            FitName = "fit", ShallowName = "shallow", DeepName = "deep", ColorName = "color", FlowerName = "flower", SquareName = "square", FlowersName = "flowers", EyeName = "eye";
        private ImageTexture _map;
        private ShaderMaterial _sea;
        private readonly List<ShaderMaterial> _meadows = new List<ShaderMaterial>();
        private float _behind, _up = -1f;
        private const float Lens = 35f; // on a land one looks from farther away: with a wide lens houses lean

        /// <summary>Draws this land. Colours: what grows, what lies at the water, what is steep, and the paths (without it a light brown).</summary>
        public void Land(Game.Sim.Land land, Color grass, Color sand, Color rock, Color? path = null)
        {
            _land = land; Photos.Ask("grass"); Photos.Ask("rock");
            int side = land.Cells + 1, n = 0;
            _places = new byte[side * side * 8];
            float[] level = Levels();
            for (int j = 0; j < side; j++)
                for (int i = 0; i < side; i++)
                {
                    BitConverter.TryWriteBytes(_places.AsSpan(n), (Half)(land.Corner(i, j) / 1000f));
                    BitConverter.TryWriteBytes(_places.AsSpan(n + 2), (Half)(land.PathAt(i, j) / 1000f));
                    BitConverter.TryWriteBytes(_places.AsSpan(n + 4), (Half)level[n / 8]);
                    if (land.PathAt(i, j) < 1000) Photos.Ask("path"); if (land.Corner(i, j) / 1000f < Mathf.Max(0f, level[n / 8]) + 2f) Photos.Ask("sand");
                    n += 8; // and the last is for what is tilled
                }
            using (Image image = Image.CreateFromData(side, side, false, Image.Format.Rgbah, _places)) _map = ImageTexture.CreateFromImage(image);
            ShaderMaterial made = new ShaderMaterial { Shader = GroundShader };
            made.SetShaderParameter(GrassName, Photos.HalfWay("grass", grass, 0.42f, 0.12f)); made.SetShaderParameter(SandName, Photos.HalfWay("sand", sand, 0.58f)); made.SetShaderParameter(RockName, Photos.HalfWay("rock", rock, 0.67f));
            made.SetShaderParameter(PathName, Photos.HalfWay("path", path ?? new Color("c9a878"), 0.41f));
            Fit(made);
            const int Piece = 24; // squares on a side: what the camera does not see is not drawn
            for (int j = 0; j < land.Cells; j += Piece) for (int i = 0; i < land.Cells; i += Piece)
            {
                int right = Math.Min(i + Piece, land.Cells), bottom = Math.Min(j + Piece, land.Cells);
                bool rough = land.Wide > 400000 && !Near(i, j, right, bottom); // a wide land is drawn with larger squares far away, but not where a dam or a cutting is
                Field(made, i, j, right, bottom, 1, 0f, rough ? Far : 0f);
                if (rough) Field(made, i, j, right, bottom, 4, Far, 0f);
            }
            Fov = Lens;
            Camera.Far = Mathf.Max(Camera.Far, land.Wide / 1000f * 3f);
            Sun.DirectionalShadowMaxDistance = 130f;
            Air.FogDepthBegin = 25f; Air.FogDepthEnd = Camera.Far * 0.8f; Air.FogDepthCurve = 0.5f; Air.FogDensity = 1f; // the sea ends in the sky
            Beyond(made);
            foreach (Game.Sim.Land.Course one in land.Bridges) Bridge(one);
        }

        private void Fit(ShaderMaterial made)
        {
            float side = _land.Cells + 1f;
            made.SetShaderParameter(MapName, _map);
            made.SetShaderParameter(FitName, new Vector2(_land.Cells / side * 1000f / _land.Wide, 0.5f)); // from metres to the map
            Goes(made); Dress(made);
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
            float High(int i, int j) { return Corner(i, j); }
            int Made(int i, int j, float deep = 0f)
            {
                int key = (j * (_land.Cells + 1) + i) * 2 + (deep > 0f ? 1 : 0);
                if (made.TryGetValue(key, out int there)) return there;
                points.Add(new Vector3(i * cell - half, High(i, j) - deep, j * cell - half));
                normals.Add(new Vector3(High(i - 1, j) - High(i + 1, j), 2f * cell, High(i, j - 1) - High(i, j + 1)).Normalized());
                return made[key] = points.Count - 1;
            }
            void Skirt(int i, int j, int x, int z) // down from its edge: no gap to a neighbour with small squares
            {
                int a = Made(i, j), b = Made(x, z), c = Made(i, j, 4f), d = Made(x, z, 4f);
                corners.AddRange(new[] { a, b, d, a, d, c, a, d, b, a, c, d });
            }
            for (int j = top; j < bottom; j += step)
                for (int i = left; i < right; i += step)
                {
                    int x = Math.Min(i + step, right), z = Math.Min(j + step, bottom);
                    if (Mathf.Max(Mathf.Max(High(i, j), High(x, j)), Mathf.Max(High(i, z), High(x, z))) < -0.4f) continue; // nobody sees it below the sea
                    int a = Made(i, j), b = Made(x, j), c = Made(i, z), d = Made(x, z);
                    corners.AddRange(new[] { a, b, d, c, a, d }); // as Height in the rules goes, so that feet stand on it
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

        /// <summary>The sea at height 0 as far as one sees, with foam at the shore of the land that was drawn before it, and the rivers and lakes of that land.</summary>
        public void Sea(Color shallow, Color deep)
        {
            _sea = new ShaderMaterial { Shader = SeaShader };
            _sea.SetShaderParameter(ShallowName, shallow); _sea.SetShaderParameter(DeepName, deep);
            if (_land != null) Fit(_sea); else { _sea.SetShaderParameter(FitName, new Vector2(0f, 9f)); Goes(_sea); }
            Camera.Far = Mathf.Max(Camera.Far, 1200f);
            float wide = Camera.Far * 1.9f;
            if (_land != null) Streams();
            if (_land == null || Lowest() < 0f) Put(new PlaneMesh { Size = new Vector2(wide, wide), SubdivideWidth = 15, SubdivideDepth = 15 }, _sea, Vector3.Zero, null, false);
        }

        /// <summary>A place of the rules (thousandths of a metre) on the ground, a bridge or the step before a door, or so far above it. Who wades through a ford
        /// is in the water; else it is on it.</summary>
        public Vector3 At(int x, int z, float above = 0f)
        {
            if (_land == null) return new Vector3(x / 1000f, above, z / 1000f);
            if (Outside(x / 1000f, z / 1000f) > 0f) return new Vector3(x / 1000f, Mathf.Max(0f, Hills(x / 1000f, z / 1000f)) + above, z / 1000f);
            int high = _land.Height(x, z), water = _land.Water(x, z);
            bool floats = water > high && (water == 0 || water - high > 600);
            return new Vector3(x / 1000f, (floats ? water / 1000f : High(x / 1000f, z / 1000f)) + above, z / 1000f);
        }

        /// <summary>How high the ground is, or the step before a door, in metres, as everything here.</summary>
        public float High(float x, float z)
        {
            if (_land == null) return 0f;
            if (Outside(x, z) > 0f) return Hills(x, z);
            int ax = Mathf.RoundToInt(x * 1000f), az = Mathf.RoundToInt(z * 1000f);
            foreach (Spot home in _homes) if (home.OnStep(ax, az)) return _land.Stands(home, ax, az) / 1000f;
            return _land.Height(ax, az) / 1000f;
        }
        private readonly List<Spot> _homes = new List<Spot>();

        /// <summary>The street or the square on which the one is whom the camera follows, or the nearest house with a name, or null. For Pulse.cs.</summary>
        internal string Near()
        {
            if (_followed < 0) return null;
            int x = Mathf.RoundToInt(_her.X * 1000f), z = Mathf.RoundToInt(_her.Z * 1000f), least = 40000;
            foreach (Streets town in _towns) foreach (Streets.Way one in town.Ways) if (!string.IsNullOrEmpty(one.Name) && one.Off(x, z, 0, out _, out _) <= 0) return one.Name;
            string found = null;
            foreach (Spot one in _homes)
                if (!string.IsNullOrEmpty(one.Name) && one.Far(x, z) < least) (least, found) = (one.Far(x, z), one.Name);
            return found;
        }

        /// <summary>One shape at all these places, drawn as a few things however many they are. Without a material it has the one of the shape.
        /// What is small is left out far away. sink: so far it stands in the ground, for slopes.</summary>
        public void Strew(Spots places, Mesh mesh, Material material = null, float sink = 0.05f)
        {
            float large = mesh.GetAabb().Size.Length(), seen = Mathf.Clamp(large * 75f, places.Every > 0 ? 260f : 60f, 2000f), piece = seen < 200f ? 24f : 60f;
            if (material == null && mesh.SurfaceGetMaterial(0) == Painted) material = Standing;
            if (places.Every > 0) Till(places);
            if (_land != null && _firs.TryGetValue(mesh, out Color needles))
            {
                foreach (Spot place in places.All) Needles(new Vector3(place.X, 0f, place.Z) * 0.001f, 1.4f + 0.02f * place.Size);
                if (places.All.Length >= 30) Afar(places, needles);
            }
            if (mesh.GetAabb().Size.Y > 1.2f) mesh = Coarser(mesh); // small flowers would lose their blossoms first, and a field its colour
            Dictionary<(int, int), List<Transform3D>> pieces = new Dictionary<(int, int), List<Transform3D>>();
            foreach (Spot place in places.All)
            {
                Vector3 at = At(place.X, place.Z, -sink);
                (int, int) key = (Mathf.FloorToInt(at.X / piece), Mathf.FloorToInt(at.Z / piece));
                if (!pieces.TryGetValue(key, out List<Transform3D> there)) pieces[key] = there = new List<Transform3D>();
                there.Add(new Transform3D(places.Every > 0 ? Row(place, places.Every) : new Basis(Vector3.Up, Mathf.DegToRad(place.Turn)).Scaled(Vector3.One * place.Size * 0.01f), at));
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

        private static readonly ConditionalWeakTable<Mesh, Mesh> Coarse = new ConditionalWeakTable<Mesh, Mesh>();

        /// <summary>The same shape, and for far away with fewer and fewer triangles: a wood then costs a quarter, and nobody sees it.</summary>
        private static Mesh Coarser(Mesh mesh)
        {
            if (!(mesh is ArrayMesh shape) || shape.GetSurfaceCount() != 1 || shape.SurfaceGetPrimitiveType(0) != Mesh.PrimitiveType.Triangles || shape.SurfaceGetArrayIndexLen(0) < 600) return mesh;
            if (Coarse.TryGetValue(mesh, out Mesh there)) return there;
            ImporterMesh made = new ImporterMesh();
            made.AddSurface(Mesh.PrimitiveType.Triangles, mesh.SurfaceGetArrays(0), null, null, mesh.SurfaceGetMaterial(0), "shape", Style.Now.Real ? (ulong)Model.WithMade : 0);
            made.GenerateLods(60f, 25f, new Godot.Collections.Array());
            there = made.GetSurfaceLodCount(0) > 0 ? made.GetMesh() : mesh;
            Coarse.Add(mesh, there);
            return there;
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
                float[] stuff = Style.Now.Real ? all[(int)Mesh.ArrayType.Custom0].AsFloat32Array() : Array.Empty<float>(); // what it is made of
                float[] hangs = Style.Now.Real ? all[(int)Mesh.ArrayType.Custom1].AsFloat32Array() : Array.Empty<float>(); // and from where its twigs hang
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
                if (stuff.Length > 0) some[(int)Mesh.ArrayType.Custom0] = Model.Of(stuff, kept.ConvertAll(one => one.of));
                if (hangs.Length > 0) some[(int)Mesh.ArrayType.Custom1] = Model.Of(hangs, kept.ConvertAll(one => one.of));
                made.AddSurfaceFromArrays(Mesh.PrimitiveType.Triangles, some, null, null, stuff.Length > 0 ? Model.WithMade : 0);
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
" + Noise + Breeze + Painting + Looks + @"
float high(vec2 p) { return textureLod(map, p * fit.x + fit.y, 0.0).r; }
void vertex() {
  vec2 foot = MODEL_MATRIX[3].xz; foot += square * floor((eye.xz - foot) / square + 0.5);
  float h = high(foot), wide = bumps(foot * 0.045), patch_ = bumps(foot * 0.19 + 7.0), any = chance(floor(foot * 3.0));
  float steep = length(vec2(high(foot + vec2(1.5, 0.0)) - h, high(foot + vec2(0.0, 1.5)) - h)) / 1.5;
  float size = smoothstep(0.5, 0.36, distance(foot, eye.xz) / square) * smoothstep(1.2, 1.7, h) * smoothstep(0.75, 0.5, steep)
    * smoothstep(0.1, 0.7, textureLod(map, foot * fit.x + fit.y, 0.0).g) * (0.55 + 0.9 * patch_) * (0.75 + 0.5 * any);
  vec4 place = textureLod(map, foot * fit.x + fit.y, 0.0);
  size *= smoothstep(0.35, 0.8, h - place.b) * (1.0 - place.a) * (1.0 - white(vec3(foot.x, h, foot.y)));
  size *= mix(1.0, smoothstep(0.52, 0.66, bumps(foot * 0.09 + 40.0)), flowers); // flowers stand together
  vec3 at = vec3(foot.x, h, foot.y) + mat3(MODEL_MATRIX) * VERTEX * size;
  float blows = gust(foot), by = COLOR.r * COLOR.r * 0.13 * size * blows * (0.7 + sin(now * 1.7 + at.x * 0.3 + at.z * 0.22) * 0.6 + sin(now * 3.9 + at.x * 1.3) * 0.25);
  VERTEX = (inverse(MODEL_MATRIX) * vec4(at + wind * by - vec3(0.0, 0.6 * by * length(wind), 0.0), 1.0)).xyz;
  c = mix(color, color * vec3(1.28, 1.12, 0.62), smoothstep(0.45, 0.8, wide) * 0.75); // the colour of the ground there, and lighter at the tips
  c = mix(c, color * vec3(0.62, 0.82, 0.86), smoothstep(0.52, 0.78, patch_) * 0.55) * (0.84 + 0.36 * COLOR.r);
  c = mix(c, vec3(0.62, 0.36, 0.1), 0.5 * autumn(foot) * any);
  c *= 1.0 + 0.3 * COLOR.r * smoothstep(0.9, 1.5, blows); // a gust that goes over the meadow is seen
  c = mix(c * mix(vec3(0.72, 0.8, 1.0), vec3(1.1, 1.05, 0.92), 0.5 + 0.5 * sun.y), flower, COLOR.g) * cloudy(at); }
void fragment() { NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz); ALBEDO = c; " + Meadowy + " }" + Lamps };

        /// <summary>Grass around the camera on the land that was drawn before it, where it is neither path nor sand nor steep. With a second colour there are flowers.
        /// It costs the same on an island of any size.</summary>
        public void Grass(Color grass, Color? flower = null)
        {
            if (Style.Now.Real) GrassShader.Code = TrueGrass;
            grass = Photos.HalfWay("grass", grass, 0.42f, 0.12f);
            Meadows(grass, grass, !Style.Now.Real ? 9000 : Modest ? 14000 : 42000, 0);
            if (flower is Color color) Meadows(grass, color, 900, 1);
            if (Style.Now.Real) Sticks(Modest ? 700 : 1800);
        }

        private void Meadows(Color grass, Color flower, int count, int blossoms)
        {
            List<Vector3> points = new List<Vector3>(), normals = new List<Vector3>();
            List<Color> colors = new List<Color>();
            List<int> corners = new List<int>();
            void Point(Vector3 at, float up, float blossom) { points.Add(at); normals.Add(Vector3.Up); colors.Add(new Color(up, blossom, 0f)); corners.Add(corners.Count); }
            if (Style.Now.Real) Blades((at, look, up, blossom, shade) => { points.Add(at); normals.Add(look.Normalized()); colors.Add(new Color(up, blossom, shade)); corners.Add(corners.Count); }, blossoms);
            else for (int i = 0; i < 6; i++)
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

        private static readonly Shader TuftShader = new Shader { Code = @"shader_type spatial; render_mode specular_disabled, cull_disabled;
uniform vec3 color : source_color; uniform vec3 flower : source_color; uniform float now = 0.0; uniform vec3 sun = vec3(0.6, 0.9, 0.4);
varying vec3 c;
" + Noise + @"
void vertex() {
  vec3 at = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz, foot = MODEL_MATRIX[3].xyz;
  float by = COLOR.r * COLOR.r * 0.16 * (0.5 + sin(now * 1.7 + at.x * 0.3 + at.z * 0.22) * 0.6 + sin(now * 3.9 + at.x * 1.3) * 0.25);
  VERTEX = (inverse(MODEL_MATRIX) * vec4(at + vec3(by, 0.0, by * 0.4), 1.0)).xyz;
  float wide = bumps(foot.xz * 0.045), patch_ = bumps(foot.xz * 0.19 + 7.0); // the colour of the ground there, and lighter at the tips
  c = mix(color, color * vec3(1.28, 1.12, 0.62), smoothstep(0.45, 0.8, wide) * 0.75);
  c = mix(c, color * vec3(0.62, 0.82, 0.86), smoothstep(0.52, 0.78, patch_) * 0.55) * (0.86 + 0.5 * COLOR.r);
  c = mix(c, flower, COLOR.g);
  c *= mix(vec3(0.72, 0.8, 1.0), vec3(1.1, 1.05, 0.92), 0.5 + 0.5 * sun.y); NORMAL = normalize(inverse(mat3(MODEL_MATRIX)) * vec3(0.0, 1.0, 0.0)); }
void fragment() { NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz); ALBEDO = c; ROUGHNESS = 1.0; }" };

        /// <summary>One tuft of grass for Strew, as games have it that were begun before there was Grass, which costs less and covers all the land.</summary>
        internal Mesh Tuft(Color grass, Color? flower = null)
        {
            List<Vector3> points = new List<Vector3>(), normals = new List<Vector3>();
            List<Color> colors = new List<Color>();
            List<int> corners = new List<int>();
            void Point(Vector3 at, float up, float blossom) { points.Add(at); normals.Add(Vector3.Up); colors.Add(new Color(up, blossom, 0f)); corners.Add(corners.Count); }
            for (int i = 0; i < 7; i++)
            {
                float turn = i * 2.4f, high = 0.28f + 0.16f * ((i * 5) % 7) / 7f;
                Vector3 way = new Vector3(Mathf.Cos(turn), 0f, Mathf.Sin(turn)), side = new Vector3(-way.Z, 0f, way.X) * 0.035f, foot = way * (0.05f + 0.028f * i), tip = foot + way * 0.12f + Vector3.Up * high;
                Point(foot - side, 0f, 0f); Point(foot + side, 0f, 0f); Point(tip, 1f, 0f);
                if (flower == null || i % 3 != 0) continue;
                for (int k = 0; k < 5; k++) // a blossom of five petals, seen from above and from the side
                {
                    Vector3 a = new Vector3(Mathf.Cos(k * 1.257f), 0.35f, Mathf.Sin(k * 1.257f)) * 0.085f, b = new Vector3(Mathf.Cos(k * 1.257f + 0.95f), 0.35f, Mathf.Sin(k * 1.257f + 0.95f)) * 0.085f;
                    Point(tip, 1f, 0.75f); Point(tip + a, 1f, 1f); Point(tip + b, 1f, 1f);
                }
            }
            ArrayMesh made = Shape(points, normals, colors, corners);
            ShaderMaterial material = new ShaderMaterial { Shader = TuftShader };
            material.SetShaderParameter(ColorName, grass); material.SetShaderParameter(FlowerName, flower ?? grass);
            made.SurfaceSetMaterial(0, material);
            Goes(material);
            return made;
        }

        /// <summary>Puts there what the rules have built (Assets/Sim/Land.cs), the very same that stops who walks: houses, lanterns, benches, boats.</summary>
        public void Build(Spots all) { foreach (Spot one in all.All) if (one.Is != Built.Any) Build(one); }

        /// <summary>One of them, and a house in the colours of the game: foreach (Spot one in Isle.Village.All) _space.Build(one, wall, roof).</summary>
        public Node3D Build(Spot one, Color? wall = null, Color? roof = null)
        {
            Vector3 at = At(one.X, one.Z);
            if (one.Is == Built.House) { _homes.Add(one); if (Style.Now.Real) Dripped(one); }
            return one.Is switch
            {
                Built.House => House(at, one.Turn, one.Number, one.Wide / 1000f, one.Floors, wall, roof, one.Deep / 1000f, one.Door / 1000f),
                Built.Post => Post(at, one.Turn),
                Built.Bench => Bench(at, one.Turn),
                Built.Boat => Boat(at, one.Turn),
                Built.Stall => Stall(at, one.Turn, one.Number),
                Built.Well => Well(at, one.Turn),
                Built.Any => throw new ArgumentException("only what Spot.House and its kin have made is built; for the rest there is Strew"),
                _ => Furniture(one, at),
            };
        }

        // What is between the camera and who it follows, or right before the lens, is seen through: fine holes, more of them towards the middle.
        // Also the wall right behind which she walks, 0.3 m from her, and never what lies lower than her feet. Shadows stay, and people never vanish (solid).
        private const string Clears = @"
uniform vec4 her = vec4(0.0); uniform float lens = 1.0; instance uniform float solid = 0.0;
float clears(vec3 v, vec3 h, vec3 up, vec2 at) {
  vec3 d = v - h; vec3 back = up * dot(h, up) - h;
  float before = smoothstep(0.02, 0.14, dot(d, back) / max(0.01, length(back))) * smoothstep(-0.74, -0.64, dot(d, up));
  float beside = length((v.xy * h.z / v.z - h.xy) * vec2(1.0, 0.8));
  float gone = max(before * (1.0 - smoothstep(0.9 * lens, 2.1 * lens, beside)), 1.0 - smoothstep(1.2 * lens, 3.0 * lens, -v.z)) * her.w * (1.0 - solid);
  return gone * 1.02 - fract(52.9829189 * fract(dot(at, vec2(0.06711056, 0.00583715)))); }
float torn(vec3 p) { return 0.5 + 0.25 * sin(p.x * 3.1 + 2.0 * sin(p.y * 2.3 + p.z)) + 0.25 * sin(p.y * 4.7 + p.z * 3.9 + 2.0 * sin(p.x * 2.9)); }
";
        // As real as it gets nothing may consist of dots: there the opening has an edge, a little ragged, and the trees part (Foliage.cs). It is only as wide as somebody, and begins at
        // the knee: of a stone in the grass or a post beside one no half may be left.
        private static string Clear { get { return "if (!IN_SHADOW_PASS && her.w > 0.0 && clears(VERTEX, (VIEW_MATRIX * vec4(her.xyz, 1.0)).xyz, VIEW_MATRIX[1].xyz, " + (Style.Now.Real
            ? "vec2(0.0)) > 0.86 + 0.12 * torn((INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).xyz) && (INV_VIEW_MATRIX * vec4(VERTEX, 1.0)).y > her.y - 0.3) discard;" : "FRAGCOORD.xy) > 0.0) discard;"); } }
        private static readonly StringName HerName = "her", LensName = "lens", SolidName = "solid";
        private const float Person = 1.5f; // so many metres high, a child and a grown one
        private float _clear;
        private int _followed = -9;
        private Vector3 _her, _stood;

        /// <summary>In Live: the camera follows somebody as in the picture that was chosen. tall: how much of the picture's height a person has, such as a third
        /// (0.33) or a sixth; horizon: how far from the top of the picture the sky ends. It glides, goes up where a hill is in its way, and houses and trees between
        /// it and her are seen through. turn: where somebody goes, in degrees, as Land.Ahead takes it: 0 is away from the one who looks.</summary>
        public void Follow(Vector3 who, float turn = 0f, float tall = 0.23f, float horizon = 0.36f)
        {
            if (tall > 0.9f || horizon > 1f) throw new ArgumentException("Follow is told parts of the picture and no metres: how tall she stands in it (0.23) and where the horizon lies (0.36 from the top)");
            if (_chamber != null) return; // in a room it is In that looks
            float lens = Mathf.Tan(Mathf.DegToRad(Fov) * 0.5f), far = Person / (2f * tall * lens);
            bool alley = !Ease.Ago && Alley(who, turn, _up < 0f, ref far);
            float half = lens * _wider, feet = Mathf.Min(0.94f, 0.7f + 0.6f * tall); // where she stands in it: the nearer, the lower
            float below = Mathf.Atan((2f * feet - 1f) * half), down = Mathf.Atan((1f - 2f * horizon) * half);
            float up = Mathf.Max(0.8f, far * Mathf.Tan(below + down));
            if (alley && far < 4f) up = Mathf.Max(up, 1.3f + Mathf.Sqrt(16f - far * far)); // no room at all: from above
            if (_up < 0f) { if (!alley) _behind = turn; _up = up; }
            float away = alley ? 0f : Mathf.PosMod(turn - _behind + 180f, 360f) - 180f;
            _behind += away * (Mathf.Abs(away) > 150f ? 0.004f : 0.03f); // who comes towards it is seen from the front for a while
            Vector3 back = new Vector3(-Mathf.Sin(Mathf.DegToRad(_behind)), 0f, Mathf.Cos(Mathf.DegToRad(_behind))), head = who + Vector3.Up * 1.3f;
            float needs = up;
            for (int i = 1; i <= 12; i++) // the straight line from the head to the camera stays above the ground
            {
                float part = i / 12f;
                Vector3 there = head + back * far * part;
                needs = Mathf.Max(needs, 1.3f + (Mathf.Max(0f, High(there.X, there.Z)) + 0.7f - head.Y) / part);
            }
            if (alley) needs = Mathf.Min(needs, Lid(who + back * far) - who.Y);
            _up = Mathf.Lerp(_up, needs, needs > _up || alley ? 0.12f : 0.03f);
            float near = alley ? 1f : Mathf.Min(1f, 1.6f * far / Mathf.Max(0.01f, _up)), ahead = far * near + 3f; // under a steep wall it comes nearer, too
            float tilt = Mathf.Atan(_up / (far * near)) - below; // she stays where she stands in the picture, and the horizon when nothing is in the way
            Vector3 look = who - back * 3f + Vector3.Up * (_up - ahead * Mathf.Tan(tilt));
            Glides(look, back * ahead + Vector3.Up * (_up + who.Y - look.Y), 0.14f, default, true);
            _her = who + Vector3.Up * 0.5f * Person; _stood = Camera.Position; _followed = (GetParent() as Stage)?.Tick ?? 0;
        }

        /// <summary>Once a tick: only while the camera is where Follow has it is anything seen through, so that a great moment keeps its houses.</summary>
        private void Clearing(int tick)
        {
            if (tick - _followed > 1) _wider = Mathf.MoveToward(_wider, 1f, 0.02f);
            Litters();
            _clear = Mathf.MoveToward(_clear, tick - _followed <= 1 && Camera.Position.DistanceTo(_stood) < 0.1f ? 1f : 0f, 0.05f);
            foreach (ShaderMaterial one in _goes) { one.SetShaderParameter(HerName, new Vector4(_her.X, _her.Y, _her.Z, _clear)); if (_towns.Count > 0) one.SetShaderParameter(LensName, _room < 0f ? 1f : 0.35f); } // between two walls less of them
        }
    }
}
