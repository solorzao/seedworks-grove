// A town of the rules (Assets/Sim/Streets.cs) in the picture. One line in Begin, after the land:   _space.Town(Isle.Harbour);
// Cobbles, steps, walls, houses, shops, lamps, stalls: all that stops who walks, where it stops them. It is drawn as a few things however many houses there are,
// windows and lamps are lit by the Hour, and the clock of a tower shows it. _space.Follow(her, g.Turn) finds its way through the alleys by itself.
//   _space.Stall(at, turn, 3)      _space.Well(at)      one of them alone, in a village
// A house is TownHouse: look there, and at Village.cs, before you draw one of your own.

using System;
using System.Collections.Generic;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Model
    {
        /// <summary>A flat face of four corners that is seen from the side that out looks to.</summary>
        internal void Face(Color color, Vector3 look, Vector3 a, Vector3 b, Vector3 c, Vector3 d)
        {
            int first = _points.Count;
            Point(a, look, color); Point(b, look, color); Point(c, look, color); Point(d, look, color);
            Quad(first, first + 1, first + 2, first + 3);
        }

        /// <summary>A small block as Block makes it, but with sharp edges and no back: a quarter of the triangles, for the many thin bars of windows.</summary>
        internal void Slat(Color color, Vector3 at, Vector3 size)
        {
            Vector3 x = new Vector3(0.5f * size.X, 0f, 0f), y = new Vector3(0f, size.Y, 0f), z = new Vector3(0f, 0f, 0.5f * size.Z);
            Face(color, Vector3.Back, at - x + z, at + x + z, at + x + y + z, at - x + y + z);
            Face(color, Vector3.Up, at - x + y - z, at + x + y - z, at + x + y + z, at - x + y + z);
            Face(color, Vector3.Down, at - x - z, at + x - z, at + x + z, at - x + z);
            foreach (float side in new[] { -1f, 1f }) Face(color, new Vector3(side, 0f, 0f), at + side * x - z, at + side * x + z, at + side * x + y + z, at + side * x + y - z);
        }

        /// <summary>A beam from here to there, such as in the wall of a house.</summary>
        internal void Beam(Color color, Vector3 from, Vector3 to, float wide, float thick)
        {
            Transform3D stands = Place;
            Vector3 way = to - from;
            Place = stands * new Transform3D(new Basis(Vector3.Back, Mathf.Atan2(way.Y, way.X)), (from + to) * 0.5f);
            Block(color, new Vector3(0f, -0.5f * wide, 0f), new Vector3(way.Length() + wide * 0.6f, wide, thick), 0.02f);
            Place = stands;
        }
    }

    public sealed partial class Space
    {
        private static readonly Shader CobbleShader = new Shader { Code = @"shader_type spatial; render_mode specular_disabled;
uniform vec3 stone : source_color = vec3(0.68, 0.64, 0.58); uniform vec3 sun = vec3(0.54, 0.81, 0.36);
varying vec3 at; varying vec3 n; varying " + Whole + @"vec3 shade;
" + Noise + Breeze + Painting + @"
void vertex() { at = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; n = NORMAL; shade = cloudy(at); }
void fragment() {
  vec2 p = at.xz * 3.5 + 0.35 * vec2(bumps(at.xz * 0.7), bumps(at.zx * 0.7 + 9.0)), i = floor(p), f = fract(p), id = vec2(0.0);
  float one = 9.0, two = 9.0;
  for (int b = -1; b <= 1; b++) for (int a = -1; a <= 1; a++) {
    vec2 c = vec2(float(a), float(b)); float h = chance(i + c);
    vec2 d = c + 0.5 + 0.62 * (vec2(h, fract(h * 37.0)) - 0.5) - f; float far = max(abs(d.x), abs(d.y)) * 0.45 + length(d) * 0.6;
    if (far < one) { two = one; one = far; id = i + c; } else if (far < two) two = far; }
  float near = clamp(1.5 - length(fwidth(p)) * 1.6, 0.0, 1.0), joint = smoothstep(0.015, 0.16, two - one), any = chance(id + 3.0), wide = bumps(at.xz * 0.16), patch_ = bumps(at.xz * 0.6 + 5.0);
  vec3 c = stone * (0.9 + 0.16 * wide) * mix(vec3(1.0), vec3(0.95, 0.99, 1.06), patch_);
  if (FOLD > 0.0) { near = 0.0; c = stone * (0.86 + 0.18 * chance(round(middle(at.xz * 0.8) * 4.0)) + 0.06 * wide); } // folded: plates, each in one colour
  c *= mix(1.0, (0.84 + 0.3 * any) * mix(0.58, 1.06, joint), near * 0.9);
  c = mix(c, vec3(0.36, 0.43, 0.24), near * (1.0 - joint) * smoothstep(0.5, 0.75, bumps(at.xz * 0.35 + 20.0)) * 0.6); // grass between them here and there
  c *= COLOR.rgb;
  ALBEDO = c * mix(vec3(0.72, 0.8, 1.0), vec3(1.1, 1.05, 0.92), tone(0.5 + 0.5 * dot(facing(normalize(n), VERTEX, INV_VIEW_MATRIX), sun))) * shade; ROUGHNESS = 1.0; }" + Lamps };

        private static readonly Color Forged = new Color("3a3f4a"), Slab = new Color("c9c1b2"), Beams = new Color("6b4a38"), Gold = new Color("e9bd55"), Leaf = new Color("6c9650");
        private static readonly Color[] Plaster = { new Color("f6ead6"), new Color("ecc98f"), new Color("f1d3c4"), new Color("c9dadd"), new Color("e4a784"), new Color("dfe3c8"), new Color("e8d9b8"), new Color("d98f78") };
        private static readonly Color[] Tiles = { new Color("b5553f"), new Color("a24b3c"), new Color("8a4a44"), new Color("c06a45"), new Color("5b6b80"), new Color("9c5a3d") };
        private static readonly Color[] Cloths = { new Color("c8503f"), new Color("3f7a86"), new Color("d29a3a"), new Color("5d8a5a"), new Color("7d5a8c") };
        private const int Chunk = 28; // metres: what stands in one of these squares is drawn as one

        private readonly List<Streets> _towns = new List<Streets>();

        private sealed class Blocks
        {
            public readonly Dictionary<(int, int), (Model Large, Model Small)> All = new Dictionary<(int, int), (Model, Model)>();
            public (Model Large, Model Small) At(float x, float z)
            {
                (int, int) key = (Mathf.FloorToInt(x / Chunk), Mathf.FloorToInt(z / Chunk));
                if (!All.TryGetValue(key, out (Model, Model) there)) All[key] = there = (new Model(), new Model());
                return there;
            }
        }

        /// <summary>Draws a town of the land that was drawn before: its streets, its houses, and what stands in them.</summary>
        public void Town(Streets town)
        {
            if (_land == null || !_land.Towns.Contains(town)) throw new InvalidOperationException("a town is drawn on the land that it was made with: Land.Town(...) among its parts, and _space.Land(...) before _space.Town(...)");
            _towns.Add(town);
            ShaderMaterial cobbles = new ShaderMaterial { Shader = CobbleShader };
            Goes(cobbles);
            Blocks pieces = new Blocks();
            foreach (Streets.Way way in town.Ways) Pave(way, cobbles, pieces);
            foreach (Streets.Edge edge in town.Kerbs) Kerb(edge, pieces);
            foreach (Streets.Edge wall in town.Walls) Close(wall, pieces);
            List<Vector3> lit = new List<Vector3>();
            foreach (Spot one in town.Things.All)
            {
                Vector3 at = At(one.X, one.Z);
                (Model large, Model small) = pieces.At(at.X, at.Z);
                large.Place = small.Place = Model.Turn(at, one.Turn);
                if (one.Is == Built.Post) { PostModel(large); Lights(at + Vector3.Up * 2.5f); lit.Add(at); }
                else if (one.Is == Built.Bench) BenchModel(large);
                else if (one.Is == Built.Stall) StallModel(large, one.Number);
                else if (one.Is == Built.Well) WellModel(large);
            }
            foreach (Spot one in town.Pots.All)
            {
                Vector3 at = At(one.X, one.Z);
                (Model large, _) = pieces.At(at.X, at.Z);
                large.Place = Model.Turn(at, one.Turn);
                PotModel(large, one.Turn);
            }
            for (int i = 0; i < town.Houses.All.Length; i++)
            {
                Spot one = town.Houses.All[i];
                one.Beside(one.Door, one.Deep / 2 + 500, out int x, out int z);
                Vector3 at = new Vector3(one.X / 1000f, _land.Height(x, z) / 1000f, one.Z / 1000f), door = At(x, z);
                (Model large, Model small) = pieces.At(at.X, at.Z);
                large.Place = small.Place = Model.Turn(at, one.Turn);
                if (town.Fronts[i] == Streets.Front.Tower) { Tower(large, one, at); continue; }
                bool lamp = !lit.Exists(other => other.DistanceTo(door) < 9f);
                Vector3 smokes = TownHouse(large, small, one, town.Fronts[i] == Streets.Front.Shop, lamp, Alone(town, i, -1), Alone(town, i, 1));
                if (lamp) { lit.Add(door); Lights(Model.Turn(at, one.Turn) * new Vector3(one.Door / 1000f + 0.8f, 2.35f, one.Deep / 2000f + 0.5f)); }
                if (i % 7 == 0) Smoke(smokes);
            }
            foreach (Streets.Across one in town.Over)
            {
                (Model large, _) = pieces.At(one.X / 1000f, one.Z / 1000f);
                large.Place = Model.Turn(new Vector3(one.X / 1000f, one.High / 1000f, one.Z / 1000f), one.Turn);
                if (one.Arch) ArchModel(large, one); else Washing(large, one);
            }
            foreach ((Model large, Model small) in pieces.All.Values)
            {
                Put(large, Vector3.Zero);
                if (small.Triangles == 0) continue;
                MeshInstance3D made = Put(small, Vector3.Zero); // frames, shutters, flowers: nobody sees them from far away, and their shadows neither
                made.CastShadow = GeometryInstance3D.ShadowCastingSetting.Off; made.VisibilityRangeEnd = 110f;
            }
        }

        /// <summary>Is there no other house on this side of it?</summary>
        private static bool Alone(Streets town, int which, int side)
        {
            Spot one = town.Houses.All[which];
            one.Beside(side * (one.Wide / 2 + 500), 300, out int x, out int z);
            return !Array.Exists(town.Houses.All, other => other.From(x, z) <= 0);
        }

        private void Lights(Vector3 at)
        {
            Lamplight shine = new Lamplight { Of = this, Position = at, OmniRange = 10f, LightColor = new Color("ffb45e"), DistanceFadeEnabled = true, DistanceFadeBegin = 45f, DistanceFadeLength = 10f };
            AddChild(shine);
            _lamps.Add((shine, 1.7f));
            Alive(shine);
        }

        // ---- the camera between the houses ----

        private float _room = -1f, _wider = 1f; // so far behind her it stands, among houses, and so much more it sees there
        private readonly List<Spot> _around = new List<Spot>();

        /// <summary>For Follow: among houses the camera looks for the street that it can stand in, as near to behind her as there is room, and where there is little
        /// of it comes nearer and sees wider, so that she stays as tall as she was. So it is never in a house, and it swings round a corner.</summary>
        private bool Alley(Vector3 who, float turn, bool first, ref float far)
        {
            int x = Mathf.RoundToInt(who.X * 1000f), z = Mathf.RoundToInt(who.Z * 1000f), reach = (int)(far * 1000f) + 6000;
            List<Spot> near = _around; near.Clear();
            foreach (Streets town in _towns) foreach (Spot one in town.Houses.All) if (Math.Max(Math.Abs(one.X - x), Math.Abs(one.Z - z)) < reach) near.Add(one);
            if (near.Count == 0) { _room = -1f; _wider = Mathf.MoveToward(_wider, 1f, 0.02f); return false; }
            float most = far;
            float Room(float degrees)
            {
                float a = Mathf.DegToRad(degrees), t = 0.8f;
                for (; t < most; t += 0.35f)
                {
                    int px = x - (int)(Mathf.Sin(a) * t * 1000f), pz = z + (int)(Mathf.Cos(a) * t * 1000f);
                    foreach (Spot one in near) if (Math.Abs(one.X - px) < 5200 && Math.Abs(one.Z - pz) < 5200 && one.From(px, pz) < Mathf.Min(950, 250 + (int)(t * 130f))) return Mathf.Max(0.8f, t - 0.35f);
                }
                return most;
            }
            float best = _behind, value = float.MinValue;
            for (int k = -9; k <= 9; k++)
            {
                float there = turn + 10f * k, off = Mathf.Abs(Mathf.PosMod(there - _behind + 180f, 360f) - 180f), worth = Room(there) / most - Mathf.Abs(k) * 0.055f - off * 0.0012f;
                if (worth > value) { value = worth; best = there; }
            }
            float away = Mathf.PosMod(best - _behind + 180f, 360f) - 180f;
            if (first) { _behind = best; away = 0f; _room = Room(best); }
            _behind += Mathf.Clamp(away * 0.05f, -1.5f, 1.5f);
            float room = Room(_behind);
            if (_room < 0f) _room = most; // it came from the open land
            for (int k = 1; k <= 3 && Mathf.Abs(away) > 4f; k++) room = Mathf.Min(room, Room(_behind + 7f * k * Mathf.Sign(away)) + 1.1f * k); // where it swings past a corner it comes nearer already
            _room = Mathf.Lerp(_room, room, room < _room ? 0.12f : 0.03f);
            far = _room;
            _wider = Mathf.Clamp(most / far, 1f, 1.8f);
            return true;
        }

        /// <summary>So high the camera may stand there: below the lantern of an arch, and already a little before it.</summary>
        private float Lid(Vector3 there)
        {
            float lid = float.MaxValue;
            foreach (Streets town in _towns)
                foreach (Streets.Across one in town.Over)
                    if (one.Arch && new Vector2(there.X - one.X / 1000f, there.Z - one.Z / 1000f).Length() < 3f) lid = Mathf.Min(lid, one.High / 1000f + 2.8f);
            return lid;
        }

        // ---- the ground ----

        private void Pave(Streets.Way way, ShaderMaterial cobbles, Blocks pieces)
        {
            List<Vector3> points = new List<Vector3>(), normals = new List<Vector3>();
            List<Color> colors = new List<Color>(); List<int> corners = new List<int>();
            void Flat(Vector3 a, Vector3 b, Vector3 c, Vector3 d, Color tint)
            {
                int first = points.Count; Vector3 up = (b - a).Cross(c - a).Normalized(); if (up.Y < 0f) { up = -up; (b, d) = (d, b); }
                points.AddRange(new[] { a, b, c, d });
                for (int i = 0; i < 4; i++) { normals.Add(up); colors.Add(tint); }
                corners.AddRange(new[] { first, first + 2, first + 1, first, first + 3, first + 2 });
            }
            if (way.Square)
            {
                float x = way.X[0] / 1000f, z = way.Z[0] / 1000f, a = way.Wide / 2000f, b = way.Deep / 2000f, y = way.High / 1000f;
                int across = Mathf.CeilToInt(a / 6f), down = Mathf.CeilToInt(b / 6f); // in pieces, for lamps light a few things each
                for (int i = 0; i < across; i++) for (int j = 0; j < down; j++)
                {
                    float l = x - a + 2f * a * i / across, r = x - a + 2f * a * (i + 1) / across, t = z - b + 2f * b * j / down, f = z - b + 2f * b * (j + 1) / down;
                    Flat(new Vector3(l, y, t), new Vector3(l, y, f), new Vector3(r, y, f), new Vector3(r, y, t), new Color(1.05f, 1.02f, 0.97f));
                }
                if (way.Market) // a ring of light stones around the fountain
                {
                    Model m = pieces.At(x, z).Large; m.Place = new Transform3D(Basis.Identity, new Vector3(x, y, z));
                    for (int i = 0; i < 40; i++)
                    {
                        float t = Mathf.Tau * i / 40f, n = Mathf.Tau * (i + 0.9f) / 40f;
                        Vector3 p = new Vector3(Mathf.Sin(t), 0f, Mathf.Cos(t)), q = new Vector3(Mathf.Sin(n), 0f, Mathf.Cos(n)), up = Vector3.Up * 0.012f;
                        m.Face(Slab.Darkened(0.1f * Model.Part(i, 3)), Vector3.Up, p * 2.75f + up, q * 2.75f + up, q * 3.3f + up, p * 3.3f + up);
                    }
                }
            }
            else
            {
                float wide = way.Wide / 2000f;
                Vector3 Side(int segment) { return new Vector3(way.Z[segment + 1] - way.Z[segment], 0f, way.X[segment] - way.X[segment + 1]).Normalized(); }
                List<int> cuts = new List<int>();
                foreach (Streets.Step one in way.Steps) cuts.Add(one.At);
                for (int i = 0; i + 1 < way.X.Length; i++)
                {
                    Vector3 side = Side(i) * wide, a = new Vector3(way.X[i], 0f, way.Z[i]) / 1000f, b = new Vector3(way.X[i + 1], 0f, way.Z[i + 1]) / 1000f;
                    float all = way.From[i + 1] - way.From[i];
                    for (int at = way.From[i]; at < way.From[i + 1];)
                    {
                        int next = Math.Min(at + 2000, way.From[i + 1]);
                        foreach (int cut in cuts) if (cut > at && cut < next) { next = cut; break; }
                        float from = way.Level[Math.Min(at / 100, way.Level.Length - 1)] / 1000f, to = way.Level[Math.Clamp((next - 1) / 100, 0, way.Level.Length - 1)] / 1000f;
                        Vector3 p = a.Lerp(b, (at - way.From[i]) / all) + Vector3.Up * from, q = a.Lerp(b, (next - way.From[i]) / all) + Vector3.Up * to;
                        Flat(p - side, p + side, q + side, q - side, Colors.White);
                        at = next;
                    }
                    if (i > 0) // round the corner
                    {
                        Vector3 before = Side(i - 1) * wide, middle = a + Vector3.Up * way.Level[Math.Min(way.From[i] / 100, way.Level.Length - 1)] / 1000f;
                        for (int s = -1; s <= 1; s += 2)
                            for (int t = 0; t < 6; t++) Flat(middle, middle + s * before.Lerp(side, t / 6f).Normalized() * wide, middle + s * before.Lerp(side, (t + 1) / 6f).Normalized() * wide, middle, Colors.White);
                    }
                }
                foreach (Streets.Step one in way.Steps)
                {
                    way.Place(one.At, out int x, out int z);
                    int k = 0; while (k + 2 < way.X.Length && one.At > way.From[k + 1]) k++;
                    Vector3 side = Side(k), at = new Vector3(x, one.Low, z) / 1000f;
                    Model m = pieces.At(at.X, at.Z).Large;
                    float high = (one.High - one.Low) / 1000f, turn = Mathf.RadToDeg(Mathf.Atan2(side.X, side.Z)) + 90f;
                    Vector3 ahead = new Vector3(-side.Z, 0f, side.X) * (one.Up ? 1f : -1f);
                    if (ahead.Dot(new Vector3(way.X[k + 1] - way.X[k], 0f, way.Z[k + 1] - way.Z[k])) < 0f == one.Up) ahead = -ahead;
                    m.Place = Model.Turn(at + ahead * 0.13f, turn);
                    m.Block(Slab.Darkened(0.12f * Model.Part(one.At / 100, 1)), new Vector3(0f, -0.2f, 0f), new Vector3(2f * wide, high + 0.212f, 0.3f), 0.03f);
                }
            }
            if (corners.Count > 0) Put(Shape(points, normals, colors, corners), cobbles, Vector3.Zero, null, false);
        }

        /// <summary>A band of flat stones along the houses, where it is not too steep for it.</summary>
        private static void Kerb(Streets.Edge edge, Blocks pieces)
        {
            for (int i = 0; i + 1 < edge.X.Count; i++)
            {
                bool steps = false;
                for (int k = Math.Max(0, i - 2); k < Math.Min(edge.X.Count - 1, i + 3); k++) steps |= Math.Abs(edge.High[k] - edge.High[k + 1]) > 40;
                if (steps) continue;
                Vector3 On(int k, float inside, float up) { return new Vector3(edge.X[k] - edge.OutX[k] * inside, edge.High[k] + up * 1000f, edge.Z[k] - edge.OutZ[k] * inside) / 1000f; }
                Model m = pieces.At(edge.X[i] / 1000f, edge.Z[i] / 1000f).Large; m.Place = Transform3D.Identity;
                Color tone = Slab.Darkened(0.04f + 0.16f * Model.Part(edge.X[0] + i / 4, 5));
                Vector3 inwards = new Vector3(-edge.OutX[i], 0f, -edge.OutZ[i]) / 1000f;
                m.Face(tone, Vector3.Up, On(i, -0.1f, 0.05f), On(i + 1, -0.1f, 0.05f), On(i + 1, 0.3f, 0.05f), On(i, 0.3f, 0.05f));
                m.Face(tone.Darkened(0.15f), inwards, On(i, 0.3f, 0.05f), On(i + 1, 0.3f, 0.05f), On(i + 1, 0.31f, -0.05f), On(i, 0.31f, -0.05f));
            }
        }

        private void Close(Streets.Edge wall, Blocks pieces)
        {
            bool garden = wall.Is == Streets.Closes.Garden, quay = wall.Is == Streets.Closes.Quay;
            float high = garden ? 2.5f : quay ? 0.24f : 0.92f, thick = quay ? 0.55f : 0.34f;
            int number = wall.X[0] + wall.Z[0], last = wall.X.Count - 1;
            for (int i = 0; i < last;)
            {
                int j = Math.Min(last, i + 5); if (last - j < 3) j = last;
                Vector3 a = new Vector3(wall.X[i], 0f, wall.Z[i]) / 1000f, b = new Vector3(wall.X[j], 0f, wall.Z[j]) / 1000f, out_ = new Vector3(wall.OutX[i] + wall.OutX[j], 0f, wall.OutZ[i] + wall.OutZ[j]).Normalized();
                float top = Math.Max(wall.High[i], wall.High[j]) / 1000f, along = a.DistanceTo(b);
                Vector3 middle = (a + b) * 0.5f + out_ * thick * 0.5f, far = middle + out_ * 1.6f;
                float foot = Mathf.Min(Mathf.Min(wall.High[i], wall.High[j]) / 1000f, _land.Bed((int)(far.X * 1000f), (int)(far.Z * 1000f)) / 1000f) - 0.8f;
                if (foot < 0f) foot = -2f;
                (Model m, Model small) = pieces.At(middle.X, middle.Z);
                m.Place = small.Place = Model.Turn(new Vector3(middle.X, top, middle.Z), Mathf.RadToDeg(Mathf.Atan2(-out_.X, -out_.Z)));
                Color tone = garden ? Plaster[Mathf.PosMod(number, Plaster.Length)].Lerp(Stone, 0.55f) : Stone.Lightened(0.08f * Model.Part(number, i));
                m.Block(tone, new Vector3(0f, foot - top, 0f), new Vector3(along + 0.04f, high + top - foot, thick), 0.03f);
                m.Block(garden ? Tiles[Mathf.PosMod(number, 4)] : Slab, new Vector3(0f, high - 0.03f, 0f), new Vector3(along + 0.06f, 0.13f, thick + 0.16f), 0.04f);
                if (garden && Model.Part(number, i + 40) < 0.6f) // ivy, and a bush that looks over it
                    for (int k = 0; k < 4; k++) small.Bush(Leaf.Darkened(0.12f * Model.Part(number + k, i)), new Vector3((Model.Part(number, i + k) - 0.5f) * along, high + 0.2f - 0.45f * k, 0.12f), new Vector3(0.5f, 0.34f, 0.24f), 0.16f, number + i + k, 1);
                if (quay && (i / 5) % 4 == 2) m.Turned(Forged, new Vector3(0f, high + 0.08f, 0f), 0.03f, new Vector2(0.17f, 0f), new Vector2(0.12f, 0.1f), new Vector2(0.11f, 0.38f), new Vector2(0.2f, 0.45f), new Vector2(0.18f, 0.55f));
                if (!garden && !quay && Model.Part(number, i + 7) < 0.3f) // flowers on the wall
                {
                    small.Turned(new Color("b5654a"), new Vector3(0f, high + 0.1f, 0f), 0.02f, new Vector2(0.12f, 0f), new Vector2(0.17f, 0.24f));
                    for (int k = 0; k < 5; k++) small.Bush(k % 2 == 0 ? Leaf : Cloths[Mathf.PosMod(number + i, 3) * 2 % 5].Lightened(0.15f), new Vector3(0.13f * (k - 2), high + 0.42f + 0.06f * (k % 2), 0.04f * (k % 3)), Vector3.One * 0.13f, 0.1f, k, 1);
                }
                i = j;
            }
        }

        // ---- the houses ----

        /// <summary>A house between two others into m, and what is only seen from near into small. Gives back where its smoke comes out.</summary>
        private static Vector3 TownHouse(Model m, Model small, Spot one, bool shop, bool lamp, bool left, bool other)
        {
            int number = one.Number, floors = one.Floors;
            float wide = one.Wide / 1000f - 0.02f, deep = one.Deep / 1000f, face = 0.5f * deep, middle = one.Door / 1000f;
            float Any(int what, float from, float to) { return Mathf.Lerp(from, to, Model.Part(number, what)); }
            Transform3D stands = m.Place;
            void To(Transform3D place) { m.Place = small.Place = place; }
            int kind = (int)(Model.Part(number, 50) * 10f); // 0-2 beams, 3-5 plain, 6-7 a gable of steps, 8-9 its long side to the street
            bool beams = kind < 3, stepped = kind == 6 || kind == 7, side = kind > 7;
            Color walls = Plaster[Mathf.PosMod(number * 3, Plaster.Length)], tiles = Tiles[Mathf.PosMod(number * 5, Tiles.Length)], shutter = Shutters[Mathf.PosMod(number * 2, Shutters.Length)];
            if (beams) walls = Plaster[Mathf.PosMod(number, 2) * 6].Lightened(0.15f);
            float ground = 2.85f, each = 2.45f, high = ground + each * (floors - 1) + 0.25f, across = side ? deep : wide, along = side ? wide : deep, steep = side ? Any(5, 0.8f, 1f) : Any(5, 1.15f, 1.5f), top = high + 0.5f * across * steep;

            (m.Walls, m.Tiles) = (walls, tiles);
            m.Raised(Stone, new Vector3(0f, -2.6f, 0f), 2.95f, 0.04f, Model.Rect(wide, deep + 0.06f));
            Transform3D ridge = side ? stands * Model.Turn(Vector3.Zero, 90f) : stands;
            m.Place = ridge;
            m.Cut(walls, Vector3.Zero, along, 0.04f, new Vector2(-0.5f * across, 0f), new Vector2(0.5f * across, 0f), new Vector2(0.5f * across, high), new Vector2(0f, top), new Vector2(-0.5f * across, high));
            float over = side ? 0.34f : 0.06f, slope = new Vector2(0.5f * across, top - high).Length() + over, angle = Mathf.Atan(steep), out_ = side ? 0f : stepped ? -0.12f : 0.3f;
            int rows = Mathf.Max(3, Mathf.RoundToInt(slope / 0.62f));
            for (int s = -1; s <= 1; s += 2)
                for (int i = 0; i < rows; i++)
                {
                    float down = slope * (i + 0.5f) / rows;
                    m.Place = ridge * new Transform3D(new Basis(Vector3.Back, -s * (angle + 0.06f)), new Vector3(s * down * Mathf.Cos(angle), top + 0.03f - down * Mathf.Sin(angle), 0.5f * out_));
                    m.Block(tiles.Lightened(0.12f * Model.Part(number, 20 + i * 2 + s)), Vector3.Zero, new Vector3(slope / rows + 0.1f, 0.11f, along + out_), 0.035f);
                }
            m.Place = ridge;
            m.Tube(tiles.Darkened(0.12f), 0.1f, 0.1f, new Vector3(0f, top + 0.1f, -0.5f * along), new Vector3(0f, top + 0.1f, 0.5f * along + out_));
            float from = Any(9, -0.3f, 0.05f) * along, right = across * 0.24f * (number % 2 == 0 ? 1f : -1f), stack = top + 0.5f;
            m.Block(Stone.Lerp(tiles, 0.35f), new Vector3(right, top - Mathf.Abs(right) * steep - 0.4f, from), new Vector3(0.56f, stack - top + Mathf.Abs(right) * steep + 0.4f, 0.56f), 0.04f);
            m.Block(Stone, new Vector3(right, stack, from), new Vector3(0.7f, 0.13f, 0.7f), 0.04f);
            Vector3 smokes = ridge * new Vector3(right, stack + 0.2f, from);
            To(stands);

            if (stepped) // the wall goes on above the roof, in steps
            {
                List<Vector2> line = new List<Vector2> { new Vector2(0.5f * wide, high - 0.6f) };
                const int Steps = 4;
                for (int i = 0; i < Steps; i++) { float x = 0.5f * wide * (1f - i / (Steps + 0.4f)), y = high + 0.35f + (top - high) * (i + 0.4f) / Steps; line.Add(new Vector2(x, y)); line.Add(new Vector2(0.5f * wide * (1f - (i + 1) / (Steps + 0.4f)), y)); }
                for (int i = line.Count - 1; i >= 0; i--) line.Add(new Vector2(-line[i].X, line[i].Y));
                m.Cut(walls, new Vector3(0f, 0f, face - 0.05f), 0.3f, 0.03f, line.ToArray());
                for (int i = 0; i < Steps; i++)
                    for (int s = -1; s <= 1; s += 2)
                    {
                        float a = 0.5f * wide * (1f - i / (Steps + 0.4f)), b = 0.5f * wide * (1f - (i + 1) / (Steps + 0.4f)), y = high + 0.35f + (top - high) * (i + 0.4f) / Steps;
                        m.Block(Slab, new Vector3(s * (a + b) * 0.5f, y, face - 0.05f), new Vector3(a - b + 0.1f, 0.1f, 0.42f), 0.03f);
                    }
            }
            float wall = face + (stepped ? 0.1f : 0f);
            if (!shop && number % 3 == 0) m.Block(Cream.Darkened(0.08f), new Vector3(0f, ground - 0.02f, wall), new Vector3(wide - 0.05f, 0.12f, 0.1f), 0.03f);
            int windows = Mathf.Max(2, Mathf.RoundToInt(wide / 1.6f));
            float lies = wide / windows;
            if (beams) // on a strong beam, the upper floors a little farther out
            {
                wall = face + 0.16f;
                m.Block(walls, new Vector3(0f, ground, face), new Vector3(wide, high - ground, 0.3f), 0.02f);
                m.Cut(walls, new Vector3(0f, 0f, face), 0.3f, 0.02f, new Vector2(0.5f * wide, high - 0.02f), new Vector2(0f, top - 0.05f), new Vector2(-0.5f * wide, high - 0.02f));
                for (int i = 0; i < 6; i++) m.Block(Beams, new Vector3((i - 2.5f) * wide / 6f, ground - 0.16f, face + 0.08f), new Vector3(0.15f, 0.16f, 0.34f), 0.03f);
                for (int floor = 1; floor <= floors; floor++) m.Beam(Beams, new Vector3(-0.5f * wide + 0.1f, ground + each * (floor - 1) + (floor == floors ? 0.2f : 0.06f), wall), new Vector3(0.5f * wide - 0.1f, ground + each * (floor - 1) + (floor == floors ? 0.2f : 0.06f), wall), 0.17f, 0.07f);
                for (int floor = 1; floor < floors; floor++)
                {
                    float low = ground + each * (floor - 1) + 0.1f, up = ground + each * floor;
                    for (int i = 0; i <= windows; i++) { float x = Mathf.Clamp(-0.5f * wide + lies * i, -0.5f * wide + 0.1f, 0.5f * wide - 0.1f); m.Beam(Beams, new Vector3(x, low, wall), new Vector3(x, up, wall), 0.14f, 0.06f); }
                    m.Beam(Beams, new Vector3(-0.5f * wide + 0.1f, low, wall), new Vector3(-0.5f * wide + lies * 0.3f, up, wall), 0.1f, 0.05f);
                    m.Beam(Beams, new Vector3(0.5f * wide - 0.1f, low, wall), new Vector3(0.5f * wide - lies * 0.3f, up, wall), 0.1f, 0.05f);
                }
                if (!side) foreach (int s in new[] { -1, 1 }) { m.Beam(Beams, new Vector3(s * 0.5f * wide, high, wall), new Vector3(0f, top - 0.06f, wall), 0.15f, 0.07f); m.Beam(Beams, new Vector3(s * wide * 0.25f, high + 0.2f, wall), new Vector3(0f, high + 0.5f * (top - high), wall), 0.1f, 0.05f); }
            }
            for (int floor = 1; floor < floors; floor++)
                for (int i = 0; i < windows; i++) TownWindow(m, small, new Vector3(-0.5f * wide + lies * (i + 0.5f), ground + each * (floor - 1) + 0.72f, wall), shutter, number * 31 + i + floor * 7, !beams && lies > 1.45f, 0.62f, 1.05f);
            if (!side) TownWindow(m, small, new Vector3(0f, high + 0.16f * (top - high), wall), shutter, number * 13 + 5, false, 0.55f, 0.8f);
            else // a small one that looks out of the roof
            {
                float y = high + 0.1f, back = face - 0.55f;
                m.Cut(walls.Lightened(0.08f), new Vector3(0f, 0f, back), 1.1f, 0.03f, new Vector2(-0.62f, y - 0.1f), new Vector2(0.62f, y - 0.1f), new Vector2(0.62f, y + 1.1f), new Vector2(0f, y + 1.75f), new Vector2(-0.62f, y + 1.1f));
                foreach (int s in new[] { -1, 1 }) { m.Place = stands * new Transform3D(new Basis(Vector3.Back, -s * 0.81f), new Vector3(s * 0.38f, y + 1.44f, back + 0.1f)); m.Block(tiles, Vector3.Zero, new Vector3(1.05f, 0.1f, 1.45f), 0.03f); }
                To(stands);
                TownWindow(m, small, new Vector3(0f, y + 0.22f, back + 0.55f), shutter, number * 13 + 5, false, 0.6f, 0.8f);
            }
            To(stands * Model.Turn(Vector3.Zero, 180f));
            for (int floor = 0; floor < floors; floor++) for (int i = 0; i < 2; i++) TownWindow(m, small, new Vector3((i - 0.5f) * wide * 0.5f, 0.85f + floor * each, face), shutter, Model.Part(number * 17 + i + floor * 3, 1) < 0.5f ? Back : Back - 1, false, 0.62f, 1f);
            foreach (int s in new[] { -1, 1 }) // and beside it, where no other house stands
                if (s < 0 ? left : other)
                {
                    To(stands * Model.Turn(Vector3.Zero, 90f * s));
                    for (int floor = 0; floor < floors; floor++) for (int i = 0; i < 2; i++)
                        if ((number + floor + i * s) % 4 != 0) TownWindow(m, small, new Vector3((i - 0.5f) * deep * 0.48f, (floor == 0 ? 1.05f : 0.95f) + floor * each, 0.5f * wide), shutter, number * 19 + i + floor * 5 + s, true, 0.62f, 1f);
                }
            To(stands);

            if (shop) ShopFront(m, small, one, wide, face + (stepped ? 0.1f : 0f), middle);
            else
            {
                Door(small, new Vector3(middle, 0.02f, face + (stepped ? 0.1f : 0f)), shutter, !beams && Model.Part(number, 12) < 0.35f ? tiles : (Color?)null, walls);
                for (int i = 0; i < windows; i++)
                {
                    float x = -0.5f * wide + lies * (i + 0.5f);
                    if (Mathf.Abs(x - middle) < 1.15f) continue;
                    TownWindow(m, small, new Vector3(x, 0.95f, face + (stepped ? 0.1f : 0f)), shutter, number * 31 + i, Mathf.Abs(x - middle) > 1.6f && lies > 1.45f, 0.66f, 1.05f);
                }
            }
            if (lamp) { small.Tube(Forged, 0.03f, 0.03f, new Vector3(middle + 0.8f, 2.62f, face), new Vector3(middle + 0.8f, 2.68f, face + 0.42f)); Lit(m, new Vector3(middle + 0.8f, 2.14f, face + 0.42f), 1f); }
            return smokes;
        }

        private const int Back = int.MaxValue; // the number of a window behind a house: lit, and one less is dark

        private static void TownWindow(Model m, Model small, Vector3 at, Color shutter, int number, bool shutters, float wide, float high)
        {
            m.Glow = number == Back || number != Back - 1 && Model.Part(number, 1) < 0.66f ? 1f : 0f;
            m.Slat(Pane, at, new Vector3(wide, high, 0.05f)); m.Glow = 0f;
            foreach (float side in new[] { -0.5f, 0.5f }) small.Slat(Cream, at + new Vector3(side * wide, 0f, 0.03f), new Vector3(0.09f, high, 0.1f));
            small.Slat(Cream, at + new Vector3(0f, high - 0.03f, 0.04f), new Vector3(wide + 0.16f, 0.1f, 0.12f));
            small.Block(Cream, at + new Vector3(0f, -0.07f, 0.06f), new Vector3(wide + 0.2f, 0.08f, 0.18f), 0.02f);
            small.Slat(Cream, at + new Vector3(0f, 0f, 0.025f), new Vector3(0.045f, high, 0.05f));
            small.Slat(Cream, at + new Vector3(0f, high * 0.58f, 0.025f), new Vector3(wide, 0.045f, 0.05f));
            if (number >= Back - 1) return; // behind the house nobody leans out
            if (shutters) for (int side = -1; side <= 1; side += 2) small.Block(shutter, at + new Vector3(side * (wide * 0.5f + 0.2f), -0.02f, 0.02f), new Vector3(0.27f, high + 0.06f, 0.07f), 0.02f);
            if (Model.Part(number, 2) > 0.36f) return;
            small.Block(Wood, at + new Vector3(0f, -0.2f, 0.17f), new Vector3(wide + 0.14f, 0.17f, 0.2f), 0.03f);
            Color flowers = new[] { new Color("e2574c"), new Color("f2c14e"), new Color("e58fb0"), new Color("f6f0e2") }[number & 3];
            for (int i = 0; i < 5; i++) small.Bush(i % 2 == 0 ? flowers : Leaf, at + new Vector3(0.145f * (i - 2), 0f, 0.19f), new Vector3(0.12f, 0.11f, 0.1f), 0.1f, i, 1);
        }

        /// <summary>A wide window with what is sold there, an awning in stripes and a sign that says it without a word.</summary>
        private static void ShopFront(Model m, Model small, Spot one, float wide, float face, float door)
        {
            int number = one.Number;
            Color paint = Shutters[Mathf.PosMod(number * 3 + 1, Shutters.Length)].Darkened(0.08f), stripe = Cloths[Mathf.PosMod(number, Cloths.Length)];
            float side = door > 0f ? -1f : 1f, left = door > 0f ? -0.5f * wide + 0.2f : door + 0.75f, right = door > 0f ? door - 0.75f : 0.5f * wide - 0.2f, middle = 0.5f * (left + right), glass = right - left;
            m.Block(paint, new Vector3(0f, 0.02f, face), new Vector3(wide - 0.1f, 2.62f, 0.14f), 0.03f);
            m.Glow = 1f; m.Block(Pane.Lightened(0.15f), new Vector3(middle, 0.72f, face + 0.05f), new Vector3(glass, 1.5f, 0.06f), 0.01f);
            m.Block(Pane, new Vector3(door, 0.95f, face + 0.05f), new Vector3(0.62f, 1.1f, 0.06f), 0.01f); m.Glow = 0f;
            small.Block(paint.Darkened(0.2f), new Vector3(door, 0.06f, face + 0.055f), new Vector3(0.9f, 0.85f, 0.06f), 0.02f);
            foreach (int s in new[] { -1, 1 }) small.Block(Cream, new Vector3(door + s * 0.48f, 0.05f, face + 0.06f), new Vector3(0.09f, 2.1f, 0.08f), 0.02f);
            small.Pebble(Gold, new Vector3(door - side * 0.3f, 0.98f, face + 0.14f), Vector3.One * 0.045f, 0f, 0, 1);
            int panes = Mathf.Max(2, Mathf.RoundToInt(glass / 0.6f));
            for (int i = 0; i <= panes; i++) small.Slat(Cream, new Vector3(left + glass * i / panes, 0.7f, face + 0.06f), new Vector3(0.06f, 1.56f, 0.08f));
            small.Block(Cream, new Vector3(middle, 1.68f, face + 0.06f), new Vector3(glass, 0.06f, 0.08f), 0.015f);
            small.Block(Cream, new Vector3(middle, 0.62f, face + 0.12f), new Vector3(glass + 0.16f, 0.1f, 0.3f), 0.03f);
            for (int i = 0; i < panes * 2; i++) small.Pebble(Cloths[(number + i) % 5].Lightened(0.25f), new Vector3(left + glass * (i + 0.5f) / (panes * 2), 0.8f, face + 0.14f), new Vector3(0.11f, 0.1f, 0.08f), 0.12f, i, 1);
            Transform3D stands = m.Place;
            int stripes = Mathf.Max(4, Mathf.RoundToInt((glass + 0.3f) / 0.3f));
            m.Place = stands * new Transform3D(new Basis(Vector3.Right, 0.52f), new Vector3(middle, 2.45f, face + 0.5f));
            m.Is = Made.Cloth;
            for (int i = 0; i < stripes; i++) m.Slat(i % 2 == 0 ? stripe : Cream, new Vector3((i + 0.5f - stripes * 0.5f) * (glass + 0.3f) / stripes, 0f, 0f), new Vector3((glass + 0.3f) / stripes, 0.05f, 1.1f));
            m.Place = stands;
            for (int i = 0; i < stripes; i++) m.Pebble(i % 2 == 0 ? stripe : Cream, new Vector3(middle + (i + 0.5f - stripes * 0.5f) * (glass + 0.3f) / stripes, 2.17f, face + 0.97f), new Vector3(0.5f * (glass + 0.3f) / stripes, 0.13f, 0.025f), 0f, 0, 1);
            m.Is = Made.Guessed;

            float x = -side * (0.5f * wide - 0.15f); // the sign hangs out into the street on the side of the door
            m.Tube(Forged, 0.03f, 0.03f, new Vector3(x, 4.1f, face - 0.1f), new Vector3(x, 4.1f, face + 1.05f)); m.Tube(Forged, 0.022f, 0.022f, new Vector3(x, 4.55f, face), new Vector3(x, 4.1f, face + 0.7f));
            m.Place = stands * Model.Turn(new Vector3(x, 3.6f, face + 0.62f), 90f);
            Sign(m, one.Name ?? "", number, paint);
            m.Place = stands;
        }

        private static void Sign(Model m, string name, int number, Color paint)
        {
            bool Has(params string[] words) { return Array.Exists(words, word => name.Contains(word, StringComparison.OrdinalIgnoreCase)); }
            Vector2[] round = new Vector2[20];
            for (int i = 0; i < 20; i++) round[i] = new Vector2(0.4f * Mathf.Cos(Mathf.Tau * i / 20f), 0.4f * Mathf.Sin(Mathf.Tau * i / 20f));
            m.Cut(Cream, Vector3.Zero, 0.06f, 0.01f, round);
            Vector3[] rim = new Vector3[13];
            for (int i = 0; i < 13; i++) rim[i] = new Vector3(0.4f * Mathf.Cos(Mathf.Tau * i / 12f), 0.4f * Mathf.Sin(Mathf.Tau * i / 12f), 0f);
            m.Tube(paint, 0.05f, 0.05f, rim);
            int what = Has("bak", "bread") ? 0 : Has("clock", "watch") ? 1 : Has("fish", "harbour") ? 2 : Has("inn", "tavern", "mug", "caf", "tea") ? 3 : Has("book", "print", "letter", "post") ? 4 : Has("flower", "garden") ? 5 : (int)(Model.Part(number, 61) * 6f);
            Color ink = paint.Darkened(0.35f), crust = new Color("b9743a");
            for (int s = -1; s <= 1; s += 2) // it is read from both sides
            {
                float z = s * 0.05f;
                if (what == 0) m.Tube(crust, 0.045f, 0.045f, new Vector3(-0.12f, -0.2f, z), new Vector3(0.1f, 0.02f, z), new Vector3(0.22f, 0.14f, z), new Vector3(0.1f, 0.2f, z), new Vector3(0f, 0.06f, z), new Vector3(-0.1f, 0.2f, z), new Vector3(-0.22f, 0.14f, z), new Vector3(-0.1f, 0.02f, z), new Vector3(0.12f, -0.2f, z));
                else if (what == 1) { m.Tube(ink, 0.03f, 0.03f, new Vector3(0f, 0f, z), new Vector3(0f, 0.24f, z)); m.Tube(ink, 0.035f, 0.035f, new Vector3(0f, 0f, z), new Vector3(0.14f, -0.07f, z)); for (int i = 0; i < 12; i++) m.Pebble(ink, new Vector3(0.31f * Mathf.Sin(i * 0.5236f), 0.31f * Mathf.Cos(i * 0.5236f), z), Vector3.One * (i % 3 == 0 ? 0.035f : 0.02f), 0f, 0, 1); }
                else if (what == 2) { m.Pebble(new Color("5b8aa0"), new Vector3(0.04f, 0f, z), new Vector3(0.22f, 0.11f, 0.03f)); m.Cut(new Color("5b8aa0"), new Vector3(0f, 0f, z), 0.04f, 0.005f, new Vector2(-0.14f, 0f), new Vector2(-0.3f, 0.13f), new Vector2(-0.3f, -0.13f)); }
                else if (what == 3) { m.Block(new Color("b98d5e"), new Vector3(-0.03f, -0.2f, z), new Vector3(0.24f, 0.3f, 0.05f), 0.02f); m.Pebble(Cream.Lightened(0.5f), new Vector3(-0.03f, 0.13f, z), new Vector3(0.15f, 0.07f, 0.04f), 0.1f); m.Tube(ink, 0.025f, 0.025f, new Vector3(0.1f, 0.05f, z), new Vector3(0.2f, -0.03f, z), new Vector3(0.1f, -0.13f, z)); }
                else if (what == 4) foreach (int side in new[] { -1, 1 }) m.Cut(side < 0 ? new Color("47598a") : new Color("5d70a4"), new Vector3(0f, 0f, z), 0.04f, 0.005f, new Vector2(side * 0.01f, -0.16f), new Vector2(side * 0.25f, -0.1f), new Vector2(side * 0.25f, 0.18f), new Vector2(side * 0.01f, 0.12f));
                else { for (int i = 0; i < 6; i++) m.Pebble(new Color("d9647e"), new Vector3(0.14f * Mathf.Sin(i * 1.0472f), 0.14f * Mathf.Cos(i * 1.0472f), z), new Vector3(0.085f, 0.085f, 0.025f), 0f, 0, 1); m.Pebble(Gold, new Vector3(0f, 0f, z * 1.3f), new Vector3(0.08f, 0.08f, 0.03f), 0f, 0, 1); }
            }
        }

        private void Tower(Model m, Spot one, Vector3 at)
        {
            float wide = one.Wide / 1000f - 0.02f; const float High = 15f;
            Transform3D stands = m.Place;
            Color stone = new Color("d8cbb2"), tiles = new Color("4f6b7c");
            m.Raised(Stone, new Vector3(0f, -2.6f, 0f), 3.2f, 0.06f, Model.Rect(wide + 0.1f, wide + 0.1f));
            m.Raised(stone, Vector3.Zero, High, 0.08f, Model.Rect(wide, wide));
            foreach (float y in new[] { 3.4f, 9.2f, High }) m.Block(Slab, new Vector3(0f, y, 0f), new Vector3(wide + 0.34f, 0.24f, wide + 0.34f), 0.06f);
            for (int i = 0; i < 4; i++)
                for (int k = 0; k < 13; k++) { Vector2 corner = new Vector2(i < 2 ? 1f : -1f, i % 2 == 0 ? 1f : -1f) * 0.5f * (wide - 0.3f); m.Block(Slab.Darkened(0.06f * (k % 3)), new Vector3(corner.X, 0.5f + 1.1f * k, corner.Y), new Vector3(k % 2 == 0 ? 0.62f : 0.42f, 0.5f, k % 2 == 0 ? 0.42f : 0.62f), 0.04f); }
            Door(m, new Vector3(0f, 0.02f, 0.5f * wide), Shutters[3], null, stone);
            Clockwork clock = new Clockwork { Of = this, Position = at, RotationDegrees = new Vector3(0f, one.Turn, 0f) };
            for (int i = 0; i < 4; i++)
            {
                m.Place = stands * Model.Turn(Vector3.Zero, 90f * i);
                foreach (float y in new[] { 4.9f, 7.2f })
                {
                    if (i == 0 || y > 5f) { m.Cut(Cream, new Vector3(0f, y, 0.5f * wide), 0.1f, 0.02f, Model.Arch(0.86f, 1.5f)); m.Glow = 1f; m.Cut(Pane, new Vector3(0f, y + 0.1f, 0.5f * wide + 0.04f), 0.08f, 0.01f, Model.Arch(0.62f, 1.28f)); m.Glow = 0f; }
                }
                Vector2[] face = new Vector2[28]; Vector3[] rim = new Vector3[17];
                for (int k = 0; k < 28; k++) face[k] = new Vector2(1.5f * Mathf.Cos(Mathf.Tau * k / 28f), 1.5f * Mathf.Sin(Mathf.Tau * k / 28f));
                for (int k = 0; k < 17; k++) rim[k] = new Vector3(1.5f * Mathf.Cos(Mathf.Tau * k / 16f), 12f + 1.5f * Mathf.Sin(Mathf.Tau * k / 16f), 0.5f * wide + 0.08f);
                m.Glow = 0.75f; m.Cut(new Color("fdf6e2"), new Vector3(0f, 12f, 0.5f * wide), 0.14f, 0.02f, face); m.Glow = 0f;
                m.Tube(Gold, 0.1f, 0.1f, rim);
                for (int k = 0; k < 12; k++)
                {
                    float turn = Mathf.Tau * k / 12f; Vector3 way = new Vector3(Mathf.Sin(turn), Mathf.Cos(turn), 0f), middle = new Vector3(0f, 12f, 0.5f * wide + 0.08f);
                    m.Tube(Forged, 0.045f, 0.045f, middle + way * (k % 3 == 0 ? 1.05f : 1.15f), middle + way * 1.26f);
                }
                clock.Hands(0.5f * wide + 0.14f, 90f * i);
                // above it the bell, between four pillars with arches
                m.Cut(stone, new Vector3(0f, High + 0.2f, 0.5f * wide - 0.35f), 0.4f, 0.03f, Doorway(wide - 0.3f, 2.9f, wide - 1.7f, 2.4f));
            }
            m.Place = stands;
            m.Turned(new Color("c49a45"), new Vector3(0f, High + 1f, 0f), 0.12f, new Vector2(0.68f, 0f), new Vector2(0.5f, 0.28f), new Vector2(0.36f, 0.85f), new Vector2(0.12f, 1.05f));
            m.Block(Beams, new Vector3(0f, High + 2.2f, 0f), new Vector3(wide - 0.8f, 0.2f, 0.2f), 0.03f);
            m.Block(Slab, new Vector3(0f, High + 3.05f, 0f), new Vector3(wide + 0.3f, 0.22f, wide + 0.3f), 0.06f);
            for (int i = 0; i < 7; i++) m.Raised(tiles.Lightened(0.05f * (i % 2)), new Vector3(0f, High + 3.25f + 0.72f * i, 0f), 0.8f, 0.03f, Model.Rect((wide + 0.5f) * (1f - (i + 0.9f) / 7.4f), (wide + 0.5f) * (1f - (i + 0.9f) / 7.4f)), (1f - i / 7.4f) / (1f - (i + 0.9f) / 7.4f));
            m.Tube(Forged, 0.05f, 0.03f, new Vector3(0f, High + 8f, 0f), new Vector3(0f, High + 9.8f, 0f));
            m.Pebble(Gold, new Vector3(0f, High + 8.7f, 0f), Vector3.One * 0.2f);
            m.Cut(Gold, new Vector3(0.3f, High + 9.3f, 0f), 0.05f, 0.01f, new Vector2(-0.3f, 0f), new Vector2(0.5f, 0.02f), new Vector2(0.3f, 0.2f), new Vector2(0.5f, 0.38f), new Vector2(-0.3f, 0.3f));
            AddChild(clock); Alive(clock);
        }

        /// <summary>The outline of a wall with an arch in it, from the front.</summary>
        private static Vector2[] Doorway(float wide, float high, float hole, float top)
        {
            List<Vector2> all = new List<Vector2> { new Vector2(0.5f * wide, 0f), new Vector2(0.5f * wide, high), new Vector2(-0.5f * wide, high), new Vector2(-0.5f * wide, 0f), new Vector2(-0.5f * hole, 0f) };
            for (int i = 0; i <= 8; i++) all.Add(new Vector2(-0.5f * hole * Mathf.Cos(Mathf.Pi * i / 8f), top - 0.5f * hole + 0.5f * hole * Mathf.Sin(Mathf.Pi * i / 8f)));
            all.Add(new Vector2(0.5f * hole, 0f));
            return all.ToArray();
        }

        // ---- over the street, and in it ----

        private static void ArchModel(Model m, Streets.Across one) // so high that the camera of Follow goes through below its lantern
        {
            float wide = one.Wide / 1000f + 0.5f; Transform3D stands = m.Place;
            Color walls = Plaster[Mathf.PosMod(one.Number * 3, Plaster.Length)], tiles = Tiles[Mathf.PosMod(one.Number, 4)];
            (m.Walls, m.Tiles) = (walls, tiles);
            m.Cut(walls, new Vector3(0f, 2.7f, 0f), 2.1f, 0.03f, new Vector2(0.5f * wide, 0f), new Vector2(0.5f * wide, 3.9f), new Vector2(-0.5f * wide, 3.9f), new Vector2(-0.5f * wide, 0f),
                new Vector2(-0.42f * wide, 0.5f), new Vector2(-0.27f * wide, 0.9f), new Vector2(0f, 1.1f), new Vector2(0.27f * wide, 0.9f), new Vector2(0.42f * wide, 0.5f));
            for (int side = 0; side < 2; side++)
            {
                m.Place = stands * Model.Turn(Vector3.Zero, 180f * side);
                TownWindow(m, m, new Vector3(0f, 4.55f, 1.05f), Shutters[one.Number % 5], one.Number * 7 + side, true, 0.7f, 1f);
                m.Place *= new Transform3D(new Basis(Vector3.Right, 0.6f), new Vector3(0f, 6.9f, 0.62f));
                for (int i = 0; i < 2; i++) m.Block(tiles.Lightened(0.07f * i), new Vector3(0f, -0.04f * i, 0.72f * (i - 0.5f)), new Vector3(wide, 0.11f, 0.78f), 0.03f);
            }
            m.Place = stands;
            Lit(m, new Vector3(0f, 3.15f, 0f), 1f); m.Tube(Forged, 0.02f, 0.02f, new Vector3(0f, 3.55f, 0f), new Vector3(0f, 3.9f, 0f));
        }

        private static void Washing(Model m, Streets.Across one)
        {
            float wide = one.Wide / 1000f + 0.1f, high = 4.7f + 0.5f * Model.Part(one.Number, 1);
            Vector3 Rope(float t) { return new Vector3((t - 0.5f) * wide, high - 0.9f * t * (1f - t), 0f); }
            m.Tube(Cream.Darkened(0.25f), 0.014f, 0.014f, Rope(0f), Rope(0.25f), Rope(0.5f), Rope(0.75f), Rope(1f));
            int many = Mathf.RoundToInt(wide / 0.72f);
            for (int i = 0; i < many; i++)
            {
                float t = (i + 0.5f) / many, half = 0.26f / wide * (0.8f + 0.5f * Model.Part(one.Number, i)), down = 0.55f + 0.5f * Model.Part(one.Number, i + 20);
                Color cloth = i % 2 == 0 ? new Color("fbf6ea") : Cloths[(one.Number + i) % 5].Lightened(0.2f);
                m.Sway = 0.05f;
                m.Cloth(cloth, 0.07f, Rope(t - half) + Vector3.Down * down, Rope(t + half) + Vector3.Down * down, Rope(t + half), Rope(t - half));
                m.Sway = 0f;
            }
        }

        /// <summary>A stall of a market with its awning. The number: what it sells, and in which colours.</summary>
        public MeshInstance3D Stall(Vector3 at, float turn = 0f, int number = 1) { Model m = new Model(); StallModel(m, number); return Put(m, at, turn); }

        private static void StallModel(Model m, int number)
        {
            Transform3D stands = m.Place;
            Color stripe = Cloths[Mathf.PosMod(number, 5)], wood = new Color("a98a68");
            m.Block(wood, new Vector3(0f, 0.1f, 0.15f), new Vector3(2.5f, 0.68f, 0.95f), 0.03f);
            for (int i = 0; i < 8; i++) m.Block(wood.Darkened(0.05f + 0.1f * Model.Part(number, i)), new Vector3(-1.09f + 0.312f * i, 0.08f, 0.64f), new Vector3(0.28f, 0.7f, 0.04f), 0.01f);
            m.Block(wood.Lightened(0.12f), new Vector3(0f, 0.78f, 0.18f), new Vector3(2.62f, 0.07f, 1.12f), 0.02f);
            foreach (float x in new[] { -1.22f, 1.22f }) { m.Tube(wood.Darkened(0.2f), 0.045f, 0.045f, new Vector3(x, -0.1f, 0.62f), new Vector3(x, 2.05f, 0.62f)); m.Tube(wood.Darkened(0.2f), 0.045f, 0.045f, new Vector3(x, -0.1f, -0.6f), new Vector3(x, 2.5f, -0.6f)); }
            m.Place = stands * new Transform3D(new Basis(Vector3.Right, 0.33f), new Vector3(0f, 2.28f, 0.1f));
            m.Is = Made.Cloth;
            for (int i = 0; i < 9; i++) m.Slat(i % 2 == 0 ? stripe : Cream, new Vector3((i - 4f) * 0.31f, 0f, 0f), new Vector3(0.31f, 0.05f, 1.75f));
            m.Place = stands;
            for (int i = 0; i < 9; i++) m.Pebble(i % 2 == 0 ? stripe : Cream, new Vector3((i - 4f) * 0.31f, 1.95f, 0.93f), new Vector3(0.155f, 0.15f, 0.03f), 0f, 0, 1);
            m.Is = Made.Guessed;
            Color[] goods = Mathf.PosMod(number, 3) switch { 0 => new[] { new Color("e08a35"), new Color("c9453a"), new Color("8fae45") }, 1 => new[] { new Color("d9a35f"), new Color("c4854a"), new Color("e8c48a") }, _ => new[] { new Color("e58fb0"), new Color("f2c14e"), new Color("f6f0e2") } };
            for (int k = 0; k < 3; k++)
            {
                m.Block(Wood.Lightened(0.1f), new Vector3((k - 1) * 0.84f, 0.84f, 0.25f), new Vector3(0.74f, 0.13f, 0.72f), 0.02f);
                for (int i = 0; i < 9; i++) m.Pebble(goods[k].Darkened(0.14f * Model.Part(number + k, i)), new Vector3((k - 1) * 0.84f + 0.22f * (i % 3 - 1), 1.0f + 0.03f * (i % 2), 0.25f + 0.21f * (i / 3 - 1)), new Vector3(0.12f, 0.11f, 0.12f), 0.05f, i, 1);
            }
        }

        /// <summary>A fountain in a round basin.</summary>
        public MeshInstance3D Well(Vector3 at, float turn = 0f) { Model m = new Model(); WellModel(m); return Put(m, at, turn); }

        private static void WellModel(Model m)
        {
            Color stone = new Color("d5cab6"), water = new Color("8cc4d4");
            Vector2[] Eight(float size) { Vector2[] all = new Vector2[8]; for (int i = 0; i < 8; i++) all[i] = new Vector2(Mathf.Sin(Mathf.Tau * (i + 0.5f) / 8f), Mathf.Cos(Mathf.Tau * (i + 0.5f) / 8f)) * size; return all; }
            m.Raised(Slab, new Vector3(0f, -0.1f, 0f), 0.26f, 0.05f, Eight(1.98f));
            m.Raised(stone, new Vector3(0f, 0.1f, 0f), 0.52f, 0.06f, Eight(1.72f));
            m.Raised(water.Darkened(0.1f), new Vector3(0f, 0.45f, 0f), 0.19f, 0.01f, Eight(1.46f));
            Vector3[] rim = new Vector3[9]; Vector2[] line = Eight(1.6f);
            for (int i = 0; i < 9; i++) rim[i] = new Vector3(line[i % 8].X, 0.66f, line[i % 8].Y);
            for (int i = 0; i < 8; i++) m.Tube(stone.Lightened(0.12f), 0.14f, 0.14f, rim[i], rim[i + 1]);
            m.Turned(stone, new Vector3(0f, 0.5f, 0f), 0.08f, new Vector2(0.42f, 0f), new Vector2(0.24f, 0.35f), new Vector2(0.17f, 1.1f), new Vector2(0.3f, 1.25f), new Vector2(0.86f, 1.52f), new Vector2(0.9f, 1.62f), new Vector2(0.76f, 1.6f));
            m.Turned(water, new Vector3(0f, 2.06f, 0f), 0.02f, new Vector2(0.78f, 0f), new Vector2(0.74f, 0.07f));
            m.Turned(stone.Lightened(0.06f), new Vector3(0f, 2.05f, 0f), 0.06f, new Vector2(0.16f, 0f), new Vector2(0.11f, 0.4f), new Vector2(0.2f, 0.52f), new Vector2(0.07f, 0.72f), new Vector2(0.02f, 0.86f));
            m.Sway = 0.025f;
            for (int i = 0; i < 8; i++) // the water that falls
            {
                float turn = Mathf.Tau * i / 8f; Vector3 way = new Vector3(Mathf.Sin(turn), 0f, Mathf.Cos(turn));
                m.Tube(new Color("dff2f6"), 0.035f, 0.02f, way * 0.84f + Vector3.Up * 2.12f, way * 1.05f + Vector3.Up * 1.85f, way * 1.16f + Vector3.Up * 1.3f, way * 1.2f + Vector3.Up * 0.66f);
                m.Pebble(new Color("eefafc"), way * 1.2f + Vector3.Up * 0.66f, new Vector3(0.14f, 0.05f, 0.14f), 0.1f, i, 1);
            }
            m.Sway = 0f;
        }

        private static void PotModel(Model m, int number)
        {
            switch (number % 4)
            {
                case 0: // a barrel
                    m.Turned(Wood, Vector3.Zero, 0.06f, new Vector2(0.25f, 0f), new Vector2(0.33f, 0.42f), new Vector2(0.25f, 0.84f));
                    foreach (float y in new[] { 0.17f, 0.62f }) m.Turned(Forged, new Vector3(0f, y, 0f), 0.01f, new Vector2(0.31f, 0f), new Vector2(0.32f, 0.06f));
                    break;
                case 1: // a basket with apples
                    m.Turned(new Color("c79a5c"), Vector3.Zero, 0.03f, new Vector2(0.24f, 0f), new Vector2(0.32f, 0.36f), new Vector2(0.29f, 0.36f));
                    for (int i = 0; i < 9; i++) m.Pebble(i % 3 == 0 ? new Color("9db04a") : new Color("c9453a"), new Vector3(0.2f * Mathf.Sin(i * 2.4f) * (i > 0 ? 1f : 0f), 0.38f + (i == 0 ? 0.08f : 0f), 0.2f * Mathf.Cos(i * 2.4f) * (i > 0 ? 1f : 0f)), Vector3.One * 0.095f, 0f, 0, 1);
                    break;
                default: // flowers in a pot, and a small tree in another
                    m.Turned(new Color("b5654a"), Vector3.Zero, 0.03f, new Vector2(0.19f, 0f), new Vector2(0.28f, 0.38f), new Vector2(0.3f, 0.44f));
                    if (number % 4 == 2) { m.Tube(Wood, 0.04f, 0.03f, new Vector3(0f, 0.4f, 0f), new Vector3(0f, 1f, 0f)); m.Bush(Leaf, new Vector3(0f, 1.3f, 0f), new Vector3(0.38f, 0.42f, 0.38f), 0.1f, number); break; }
                    for (int i = 0; i < 9; i++) m.Bush(i % 2 == 0 ? Leaf : new[] { new Color("e2574c"), new Color("f2c14e"), new Color("e58fb0") }[number / 4 % 3], new Vector3(0.19f * Mathf.Sin(i * 2.4f), 0.55f + 0.1f * (i % 3), 0.19f * Mathf.Cos(i * 2.4f)), Vector3.One * 0.15f, 0.12f, i, 1);
                    break;
            }
        }
    }

    /// <summary>The hands of the clock on a tower: they show the hour that _space.Hour was told.</summary>
    public sealed partial class Clockwork : Node3D, ILive
    {
        internal Space Of;
        private readonly List<(Node3D Long, Node3D Short)> _hands = new List<(Node3D, Node3D)>();
        private static Mesh _long, _short;

        internal void Hands(float before, float turn)
        {
            if (_long == null)
            {
                Model one = new Model(), two = new Model(); Color iron = new Color("3a3f4a");
                one.Tube(iron, 0.06f, 0.03f, new Vector3(0f, -0.25f, 0f), new Vector3(0f, 1.15f, 0f)); two.Tube(iron, 0.085f, 0.05f, new Vector3(0f, -0.2f, 0f), new Vector3(0f, 0.75f, 0f)); two.Pebble(iron, Vector3.Zero, Vector3.One * 0.12f, 0f, 0, 1);
                _long = one.Mesh(); _short = two.Mesh();
            }
            Node3D side = new Node3D { RotationDegrees = new Vector3(0f, turn, 0f) };
            MeshInstance3D a = new MeshInstance3D { Mesh = _long, Position = new Vector3(0f, 12f, before) }, b = new MeshInstance3D { Mesh = _short, Position = new Vector3(0f, 12f, before) };
            side.AddChild(a); side.AddChild(b); AddChild(side);
            _hands.Add((a, b));
        }

        void ILive.Past(int tick) { }
        void ILive.Step(int tick)
        {
            float hour = Of.Now;
            foreach ((Node3D long_, Node3D short_) in _hands) { long_.Rotation = new Vector3(0f, 0f, -Mathf.Tau * (hour % 1f)); short_.Rotation = new Vector3(0f, 0f, -Mathf.Tau * hour / 12f); }
        }
    }
}
