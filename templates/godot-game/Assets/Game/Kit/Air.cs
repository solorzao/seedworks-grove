// The wind, what falls and floats in the air, and what something gives off while it moves, in three dimensions.
//   _space.Snow(1f);   Rain(1f)  Leaves(1f)  Fireflies(1f)  Mist(y, 1f)   how much, from 0 to 1 and more. Once in Begin it stays. In Live it lasts as long as it is
//                      called, comes and goes softly, and how much may depend on the place:  _space.Snow((g.High - 900) / 200f);
//   _space.Roof(new Vector3(2.4f, 2.2f, 8f), at, carriage);   under it, or in it, nothing falls. In a hill or a tunnel of a Land nothing does by itself
//   _space.Wind = new Vector2(1f, 0.4f);   to the right and towards the one who looks; 3 is a storm. Trees, grass, flags, washing, snow, steam and waves go by it
//   Trail steam = _space.Steam(at, engine);   in Begin: it comes out there from now on, moves along, and what has come out stays behind in the wind
//   steam.Much = 0.3f;   steam.Puff(2f);      in Live: how much, and one large cloud at once, for a chimney that puffs in time
//   Dust(at, wheel)  Foam(at, boat)           they come only while it moves       Spray(at)  Sparks(at)   drops that fall, sparks that rise
// All of it goes by the ticks, so a recorded game looks the same. However many flakes there are, each kind is one thing that is drawn.

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Space
    {
        // The wind for every shader that moves something: blown is how many metres it has come since the beginning, so another wind never makes anything jump.
        // A gust is a wide wave that goes over the land with it, the same one for the grass, the trees and the flags there.
        private const string Breeze = @"
uniform vec3 wind = vec3(1.0, 0.0, 0.4); uniform vec3 blown = vec3(0.0);
float gust(vec2 p) { return 0.45 + 1.1 * smoothstep(0.3, 0.75, bumps((p - blown.xz) * 0.06)); }
";
        // What floats is drawn as small cards that look at the camera. They know the ground and the roofs, and take the light of the hour and of the nearest lamps.
        private const string Floats = @"
uniform sampler2D map : filter_linear, repeat_disable; uniform vec2 fit = vec2(0.0, 9.0); uniform vec3 lit = vec3(1.0);
uniform vec3 color : source_color = vec3(1.0); uniform vec4 roofs[24]; uniform int covered = 0;
uniform vec3 lamp_at[12]; uniform vec3 lamp_color[12]; uniform int lamps = 0;
float ground(vec2 p) { vec2 m = p * fit.x + fit.y; return max(abs(m.x - 0.5), abs(m.y - 0.5)) < 0.5 ? textureLod(map, m, 0.0).r : -1000.0; }
bool under(vec3 p) {
  for (int i = 0; i < covered; i++) {
    vec3 q = vec3(dot(roofs[i * 3], vec4(p, 1.0)), dot(roofs[i * 3 + 1], vec4(p, 1.0)), dot(roofs[i * 3 + 2], vec4(p, 1.0)));
    if (max(abs(q.x), abs(q.z)) < 1.0 && q.y < 1.0 && q.y > -1.0) return true;
  }
  return false;
}
vec3 shone(vec3 p) { // a flake near a lantern is bright
  vec3 all = lit;
  for (int i = 0; i < lamps; i++) { float far = distance(p, lamp_at[i]); all += lamp_color[i] * 0.9 / (1.0 + far * far * 0.5) * smoothstep(9.0, 5.0, far); }
  return all;
}
";
        private const string Puffs = @"
vec4 ball(vec2 p, float kin, vec3 to, mat4 back) { // a soft cloud with a side to the sun: its light and how thick it is
  float rough = bumps(p * 1.7 + kin * 90.0), fine = bumps(p * 4.0 + kin * 50.0);
  vec3 face = normalize((back * vec4(p + (rough - 0.5) * 0.6, sqrt(max(0.05, 1.0 - dot(p, p))), 0.0)).xyz);
  return vec4(mix(vec3(0.7, 0.75, 0.9), vec3(1.14, 1.09, 1.0), 0.5 + 0.5 * dot(face, to)), smoothstep(1.0, 0.5, length(p) + (rough - 0.5) * 0.7 + (fine - 0.5) * 0.25));
}
";
        private static readonly Shader FallShader = new Shader { Code = @"shader_type spatial; render_mode unshaded, blend_premul_alpha, depth_draw_never, shadows_disabled, cull_disabled, skip_vertex_transform;
uniform int kind; uniform vec3 eye; uniform float now = 0.0; uniform float fallen = 0.0; uniform float much = 0.0; uniform float many; uniform float level = 0.0;
" + Noise + Breeze + Floats + @"
varying vec4 tint; varying float own;
void vertex() {
  vec4 r = vec4(MODEL_MATRIX[3].xyz, MODEL_MATRIX[0].x); // four numbers from 0 to 1 that are its own
  own = r.w;
  float deep = floor(r.w * 2.999), quick = 0.8 + 0.4 * fract(r.w * 37.0), show = clamp(much * many - float(INSTANCE_ID), 0.0, 1.0), size;
  vec3 box = vec3(20.0, 14.0, 20.0) * (1.0 + deep * (kind == 1 ? 0.7 : 1.1)), go;
  if (kind == 3) box = vec3(44.0, 5.0, 44.0);
  if (kind == 4) box = vec3(150.0, 1.0, 150.0);
  go = blown * (kind == 1 ? 1.2 : 0.55) * quick + vec3(0.0, -fallen * quick, 0.0);
  if (kind == 0) go += 0.35 * vec3(sin(now * 0.8 * quick + r.x * 40.0), 0.0, cos(now * 0.7 * quick + r.y * 40.0));
  if (kind == 2) go += 0.8 * vec3(sin(now * 1.1 * quick + r.x * 40.0), 0.25 * sin(now * 2.2 * quick + r.z * 20.0), cos(now * 0.9 * quick + r.y * 40.0));
  if (kind == 3) go = vec3(0.0);
  if (kind == 4) go = blown * 0.3;
  vec3 p = eye + mod(r.xyz * box + go - eye, box) - box * 0.5;
  vec3 from = (p - eye) / (box * 0.5);
  if (kind == 3) {
    p.y = max(0.0, ground(p.xz)) + 0.3 + 2.2 * r.y;
    p += vec3(sin(now * 0.66 + r.x * 30.0) + 0.5 * sin(now * 1.3 + r.z * 30.0), 0.4 * sin(now * 1.0 + r.y * 30.0), cos(now * 0.55 + r.z * 30.0)) * 0.9;
  }
  if (kind == 4) p.y = max(level + (r.y - 0.5) * 2.0 + 0.3 * sin(now * 0.2 + r.x * 9.0), max(0.0, ground(p.xz)) + 1.0);
  float far = -(VIEW_MATRIX * vec4(p, 1.0)).z;
  show *= smoothstep(1.0, 0.8, max(abs(from.x), abs(from.z))) * smoothstep(0.4, 1.6, far);
  if (ground(p.xz) > p.y || under(p)) show = 0.0;
  vec3 a = INV_VIEW_MATRIX[0].xyz, b = INV_VIEW_MATRIX[1].xyz; // the way from the middle of the card to its corner, in the world
  vec3 its = color; float alpha = 0.95;
  if (kind == 0) { size = (0.022 + 0.02 * r.x) * (1.0 + 0.45 * deep); alpha = 0.92; }
  if (kind == 1) { // as it is driven
    b = normalize(vec3(wind.x * 3.0, -13.0, wind.z * 3.0)); a = normalize(cross(b, p - CAMERA_POSITION_WORLD));
    size = 0.34 + 0.2 * r.x; float thin = max(0.006, far * 0.0011); a *= thin / size; alpha = 0.42 * 0.006 / thin + 0.1;
  }
  if (kind == 2) {
    float turn = now * (0.9 + 1.6 * r.x) * (r.y > 0.5 ? 1.0 : -1.0) + r.z * 30.0, tip = now * (1.3 + r.y) + r.x * 30.0;
    a = vec3(cos(turn), 0.0, sin(turn)); b = vec3(-sin(turn) * cos(tip), sin(tip), cos(turn) * cos(tip));
    size = 0.055 + 0.04 * r.y;
    its = mix(its, r.x < 0.33 ? its * vec3(1.15, 1.7, 1.0) : r.x < 0.66 ? its * vec3(0.95, 0.45, 0.5) : its, 0.85) * (0.8 + 0.35 * abs(cross(a, b).y));
  }
  if (kind == 3) { float blink = max(0.0, 0.25 + 0.75 * sin(now * 1.8 + r.x * 50.0)); size = 0.26; show *= blink * smoothstep(40.0, 20.0, far); }
  if (kind == 4) { size = 7.0 + 6.0 * r.x; b *= 0.3; alpha = 0.2; show *= smoothstep(6.0, 22.0, far) * smoothstep(level + 3.0, level - 1.0, ground(p.xz)); }
  tint = vec4(kind == 3 ? its : its * (kind == 1 ? 0.35 + 0.65 * lit : kind == 4 ? lit : shone(p)), alpha * show);
  p += (a * VERTEX.x + b * VERTEX.y) * size * (show > 0.0 ? 1.0 : 0.0);
  VERTEX = (VIEW_MATRIX * vec4(p, 1.0)).xyz; NORMAL = vec3(0.0, 0.0, 1.0);
}
void fragment() {
  vec2 p = UV * 2.0 - 1.0; float off = length(p), there;
  if (kind == 0) there = smoothstep(1.0, 0.35, off);
  else if (kind == 1) there = 1.0 - abs(p.y);
  else if (kind == 2) { if (abs(p.y) > 0.62 * (1.0 - p.x * p.x) * (1.15 - 0.4 * p.x)) discard; there = 1.0; }
  else if (kind == 3) there = pow(max(0.0, 1.0 - off), 3.0) * 0.55 + smoothstep(0.2, 0.1, off);
  else there = smoothstep(1.0, 0.0, off) * (0.5 + 0.8 * bumps(p * vec2(2.2, 1.4) + own * 90.0));
  ALPHA = tint.a * there; ALBEDO = tint.rgb * ALPHA * (kind == 2 ? 1.0 - 0.25 * smoothstep(0.1, 0.0, abs(p.y)) : 1.0);
  if (kind == 3) ALPHA = 0.0; // it only adds light
}" };

        private static readonly Shader TrailShader = new Shader { Code = @"shader_type spatial; render_mode unshaded, blend_premul_alpha, depth_draw_never, shadows_disabled, cull_disabled, skip_vertex_transform;
uniform int kind; uniform float now = 0.0; uniform vec3 sun = vec3(0.54, 0.81, 0.36); uniform float life; uniform float glow = 0.0;
" + Noise + Breeze + Floats + Puffs + @"
varying vec3 tint; varying float there; varying float own; varying float old;
void vertex() { // MODEL_MATRIX: how fast it came out; when, how large, a number of its own; how far the wind had come by then; where
  vec3 way = MODEL_MATRIX[0].xyz; float age = now - MODEL_MATRIX[1].x, size = MODEL_MATRIX[1].y; own = MODEL_MATRIX[1].z;
  old = age / (life * (0.75 + 0.5 * own));
  vec3 p = MODEL_MATRIX[3].xyz, drift = blown - vec3(MODEL_MATRIX[2].x, 0.0, MODEL_MATRIX[2].y);
  float slow = kind == 3 ? 0.4 : 2.2, gone = (1.0 - exp(-age * slow)) / slow;
  p += way * gone + drift * (kind == 3 || kind == 2 ? 0.0 : kind == 1 ? 0.3 : 0.75) * (1.0 - gone / max(age, 0.001));
  if (kind == 0) { p.y += 0.55 * age; size *= 0.3 + 1.5 * sqrt(max(0.0, old)); }
  if (kind == 1) { p.y += 0.25 * age; size *= 0.35 + 1.1 * sqrt(max(0.0, old)); }
  if (kind == 2) size *= 0.35 + 1.1 * old;
  if (kind == 3) { p.y -= 4.6 * age * age; if (p.y < max(0.0, ground(p.xz)) - 0.05) size = 0.0; }
  if (kind == 4) { p += vec3(sin(now * 3.0 + own * 40.0), 0.0, cos(now * 2.6 + own * 30.0)) * 0.12 * age; p.y += 0.9 * age; size *= 1.0 - 0.6 * old; }
  if (age < 0.0 || old >= 1.0) size = 0.0;
  there = smoothstep(0.0, 0.06, old) * smoothstep(1.0, kind == 0 ? 0.25 : 0.4, old);
  vec3 a = INV_VIEW_MATRIX[0].xyz, b = INV_VIEW_MATRIX[1].xyz;
  if (kind == 2) { a = vec3(1.0, 0.0, 0.0); b = vec3(0.0, 0.0, -1.0); } // it lies on the water
  tint = kind == 4 ? mix(color, color * vec3(1.0, 0.4, 0.2), old) : color * shone(p);
  p += (a * VERTEX.x + b * VERTEX.y) * size;
  VERTEX = (VIEW_MATRIX * vec4(p, 1.0)).xyz; NORMAL = vec3(0.0, 0.0, 1.0);
}
void fragment() {
  vec2 p = UV * 2.0 - 1.0; p.y = -p.y; float off = length(p), rough = bumps(p * 1.7 + own * 90.0), fine = bumps(p * 4.0 + own * 50.0 + old * 2.0);
  vec3 c = tint; float a;
  if (kind == 0 || kind == 1) { // a soft ball with a side to the sun
    vec4 seen = ball(p, own, sun, INV_VIEW_MATRIX);
    c *= seen.rgb; a = seen.a * (kind == 0 ? 0.62 : 0.4);
  } else if (kind == 2) a = smoothstep(0.45, 0.62, (1.0 - off) * 0.75 + fine * 0.5 + rough * 0.25 - old * 0.35) * 0.85;
  else if (kind == 3) a = smoothstep(1.0, 0.3, off) * 0.9;
  else a = pow(max(0.0, 1.0 - off), 2.0) * 0.8 + smoothstep(0.35, 0.2, off);
  ALPHA = a * there; ALBEDO = c * ALPHA;
  if (kind == 4) ALPHA = 0.0;
}" };

        private const int Flakes = 0, Drops = 1, Leafs = 2, Flies = 3, Mists = 4, Covers = 8;
        private static readonly int[] Most = { 5200, 4200, 420, 130, 70 }; // of each, for 1
        private static readonly float[] Falls = { 1.15f, 13f, 1.3f, 0f, 0f }; // metres in a second
        private static readonly Mesh Flat = new QuadMesh { Size = new Vector2(2f, 2f) };
        private static readonly StringName WindName = "wind", BlownName = "blown", KindName = "kind", FallenName = "fallen", MuchName = "much", ManyName = "many", LevelName = "level",
            RoofsName = "roofs", CoveredName = "covered", LifeName = "life";

        private sealed class Falling
        {
            public ShaderMaterial Material; public MultiMeshInstance3D Seen;
            public float Much, Wants, Level;
            public double Fallen;
            public int Asked = -1;
            public bool Lasts; // it is asked for anew in each tick
        }
        private readonly Falling[] _falls = new Falling[5];
        private readonly List<ShaderMaterial> _floats = new List<ShaderMaterial>(); // they know the ground, the roofs and the lamps
        private readonly List<(Node3D At, Vector3 Half)> _roofs = new List<(Node3D, Vector3)>();
        private readonly Vector4[] _covers = new Vector4[Covers * 3];
        private double _blownX, _blownZ;
        private int _ticks;

        /// <summary>Where the wind goes and how strong: to the right, and towards the one who looks. It may change as it likes. Nothing is calm, 3 is a storm.</summary>
        public Vector2 Wind { get; set; } = new Vector2(1f, 0.4f);

        /// <summary>Flakes all around the camera, wherever it goes.</summary>
        public void Snow(float much = 1f, Color? color = null) { Fills(Flakes, much, color ?? new Color("f6faff")); }

        /// <summary>Rain all around, as the wind drives it.</summary>
        public void Rain(float much = 1f, Color? color = null) { Fills(Drops, much, color ?? new Color("cfe0f5")); }

        /// <summary>Leaves that tumble, lighter and redder ones among them, or petals in another colour.</summary>
        public void Leaves(float much = 1f, Color? color = null) { Fills(Leafs, much, color ?? new Color("d9822b")); }

        /// <summary>Small lights over the ground that wander about and come and go. With an Hour they are there only when it is dark.</summary>
        public void Fireflies(float much = 1f, Color? color = null) { Fills(Flies, much * (_hour < 0f ? 1f : Dark), color ?? new Color("ffe58a")); }

        /// <summary>Mist that lies in the valleys up to this height and drifts.</summary>
        public void Mist(float y, float much = 1f, Color? color = null) { Fills(Mists, much, color ?? new Color("e8eef6"), y); }

        /// <summary>A room or a roof, so wide, high and deep, its foot there: in it nothing falls. It moves along with what it is put under. A House needs none.</summary>
        public void Roof(Vector3 size, Vector3 at, Node3D under = null) { _roofs.Add((Group(at + Vector3.Up * size.Y * 0.5f, under), size * 0.5f)); }

        private void Fills(int kind, float much, Color color, float level = 0f)
        {
            int tick = (GetParent() as Stage)?.Tick ?? 0;
            Falling one = _falls[kind];
            if (one == null)
            {
                if (much <= 0f) return;
                one = _falls[kind] = new Falling { Material = new ShaderMaterial { Shader = FallShader }, Much = tick == 0 ? much : 0f };
                one.Material.SetShaderParameter(KindName, kind); one.Material.SetShaderParameter(ManyName, (float)Most[kind]);
                MultiMesh many = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = Flat, InstanceCount = Most[kind] * 2 };
                for (int i = 0; i < many.InstanceCount; i++)
                    many.SetInstanceTransform(i, new Transform3D(new Basis(Vector3.Right * Model.Part(i, 74), Vector3.Up, Vector3.Back), new Vector3(Model.Part(i, 71), Model.Part(i, 72), Model.Part(i, 73))));
                one.Seen = new MultiMeshInstance3D { Multimesh = many, MaterialOverride = one.Material, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
                    CustomAabb = Everywhere, SortingOffset = kind == Mists ? -20f : 0f };
                AddChild(one.Seen);
                Drifts(one.Material);
            }
            if (one.Asked == tick - 1) one.Lasts = true;
            one.Asked = tick; one.Wants = Mathf.Clamp(much, 0f, 2f); one.Level = level;
            one.Material.SetShaderParameter(ColorName, color);
        }

        private static readonly Aabb Everywhere = new Aabb(-Vector3.One * 50000f, Vector3.One * 100000f); // it is always where the camera is

        private void Drifts(ShaderMaterial one)
        {
            if (_land != null) Fit(one); else Goes(one);
            _floats.Add(one);
        }

        /// <summary>After each Live: how far the wind has come, and what is in the air now.</summary>
        private void Blows(int tick)
        {
            _blownX += Wind.X / 20.0; _blownZ += Wind.Y / 20.0; // 3 metres in a second
            _ticks = tick;
            for (int kind = 0; kind < _falls.Length; kind++)
            {
                Falling one = _falls[kind];
                if (one == null) continue;
                if (one.Lasts && one.Asked < tick) one.Wants = 0f;
                one.Much = Mathf.MoveToward(one.Much, one.Wants, 0.008f);
                one.Fallen += Falls[kind] / 60.0;
            }
        }

        /// <summary>In each frame, before it is drawn.</summary>
        private void Floating(Vector3 eye)
        {
            Vector3 wind = new Vector3(Wind.X, 0f, Wind.Y), blown = new Vector3((float)_blownX, 0f, (float)_blownZ);
            foreach (ShaderMaterial one in _goes) { one.SetShaderParameter(WindName, wind); one.SetShaderParameter(BlownName, blown); }
            if (_floats.Count == 0) return;
            _roofs.RemoveAll(one => !IsInstanceValid(one.At));
            if (_roofs.Count > Covers) _roofs.Sort((a, b) => a.At.GlobalPosition.DistanceSquaredTo(eye).CompareTo(b.At.GlobalPosition.DistanceSquaredTo(eye)));
            int covered = Mathf.Min(Covers, _roofs.Count);
            for (int i = 0; i < covered; i++)
            {
                Transform3D into = _roofs[i].At.GlobalTransform.AffineInverse(); Vector3 half = _roofs[i].Half;
                for (int row = 0; row < 3; row++)
                    _covers[i * 3 + row] = new Vector4(into.Basis.Column0[row], into.Basis.Column1[row], into.Basis.Column2[row], into.Origin[row]) / half[row];
            }
            foreach (ShaderMaterial one in _floats) { one.SetShaderParameter(RoofsName, _covers); one.SetShaderParameter(CoveredName, covered); }
            foreach (Falling one in _falls)
            {
                if (one == null) continue;
                one.Seen.Visible = one.Much > 0.001f;
                one.Seen.Multimesh.VisibleInstanceCount = Mathf.Min(one.Seen.Multimesh.InstanceCount, 1 + (int)(one.Much * Most[Array.IndexOf(_falls, one)]));
                one.Material.SetShaderParameter(MuchName, one.Much); one.Material.SetShaderParameter(FallenName, (float)one.Fallen); one.Material.SetShaderParameter(LevelName, one.Level);
                one.Material.SetShaderParameter(EyeName, eye - Camera.GlobalBasis.Z * 7f); // most of it is where one looks
            }
        }

        // ---- what something gives off ----

        /// <summary>White steam or smoke: it shoots up, grows, and goes with the wind.</summary>
        public Trail Steam(Vector3 at, Node3D under = null, Color? color = null) { return Gives(0, at, under, color ?? new Color("fbf8f2"), 4.2f, 20f); }

        /// <summary>Dust behind a wheel, a hoof, a sledge (then white): only while it moves.</summary>
        public Trail Dust(Vector3 at, Node3D under = null, Color? color = null) { return Gives(1, at, under, color ?? new Color("cdb48c"), 1.7f, 0f); }

        /// <summary>Foam on the water behind a boat: only while it moves.</summary>
        public Trail Foam(Vector3 at, Node3D under = null, Color? color = null) { return Gives(2, at, under, color ?? new Color("f4fbff"), 4.5f, 0f); }

        /// <summary>Drops that fly up and fall: a fountain, a mill wheel, a wave on a rock.</summary>
        public Trail Spray(Vector3 at, Node3D under = null, Color? color = null) { return Gives(3, at, under, color ?? new Color("e6f4ff"), 1.2f, 60f); }

        /// <summary>Sparks that glow and rise: a fire, a chimney at night, wheels that brake.</summary>
        public Trail Sparks(Vector3 at, Node3D under = null, Color? color = null) { return Gives(4, at, under, color ?? new Color("ffab4a"), 1.5f, 24f); }

        private Trail Gives(int kind, Vector3 at, Node3D under, Color color, float life, float each)
        {
            ShaderMaterial made = new ShaderMaterial { Shader = TrailShader };
            made.SetShaderParameter(KindName, kind); made.SetShaderParameter(ColorName, color); made.SetShaderParameter(LifeName, life);
            Drifts(made);
            MultiMesh many = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = Flat, InstanceCount = 180 };
            Trail trail = new Trail(Group(at, under), kind, life, each) { Multimesh = many, MaterialOverride = made, TopLevel = true, CustomAabb = Everywhere,
                CastShadow = GeometryInstance3D.ShadowCastingSetting.Off };
            AddChild(trail);
            return Alive(trail);
        }

        internal Vector2 Blown { get { return new Vector2((float)_blownX, (float)_blownZ); } }
    }

    /// <summary>What something gives off: made with _space.Steam(...) and its kin. What has come out stays where it is, and the wind takes it.</summary>
    public sealed partial class Trail : MultiMeshInstance3D, ILive
    {
        /// <summary>How much comes: 0 is nothing, 1 as it is, 2 a great deal.</summary>
        public float Much = 1f;

        private readonly Node3D _from;
        private readonly int _kind;
        private readonly float _life, _each;
        private Vector3? _was;
        private float _due;
        private int _next, _number, _last = -100000, _tick;

        internal Trail(Node3D from, int kind, float life, float each) { _from = from; _kind = kind; _life = life; _each = each; }

        /// <summary>In Live: one large cloud at once, each time a wheel has gone round, a wave has come, something has fallen down.</summary>
        public void Puff(float large = 1f)
        {
            for (int i = 0; i < (_kind == 3 || _kind == 4 ? 14 : 5); i++) One(large, 1.3f * large, _was ?? _from.GlobalPosition, Vector3.Zero);
        }

        public void Step(int tick)
        {
            _tick = tick;
            if (!IsInstanceValid(_from) || !_from.IsInsideTree()) return;
            Vector3 now = _from.GlobalPosition, was = _was ?? now, moved = now - was;
            _was = now;
            if (moved.Length() > 4f) moved = Vector3.Zero; // it was put somewhere else
            // Steam comes by the time, dust and foam by the way: about one each so many centimetres
            _due += Mathf.Clamp(Much, 0f, 3f) * (_each > 0f ? _each / 60f : moved.Length() * (_kind == 1 ? 3.5f : 4f));
            for (; _due >= 1f; _due--) One(1f, 1f, now - moved * Model.Part(_number, 5), moved * 60f);
            Visible = tick - _last < _life * 80f;
        }

        private void One(float large, float quick, Vector3 at, Vector3 speed)
        {
            float Any(int what) { return Model.Part(_number, what) - 0.5f; }
            Vector3 about = new Vector3(Any(1), Any(2), Any(3)), up = _from.IsInsideTree() ? _from.GlobalBasis.Y.Normalized() : Vector3.Up, way; float size;
            if (_kind == 0) { way = up * 2.6f * quick + about * 1.2f + speed * 0.35f; size = 0.8f; }
            else if (_kind == 1) { way = Vector3.Up * 0.7f + about * 1.3f + speed * 0.12f; size = 0.55f; at += about * 0.15f; }
            else if (_kind == 2) { way = new Vector3(about.X, 0f, about.Z) * 0.9f; size = 0.6f; at = new Vector3(at.X, 0.07f + 0.02f * about.Y, at.Z); }
            else if (_kind == 3) { way = up * (3.2f + 2.2f * about.Y) * quick + about * new Vector3(2.4f, 0f, 2.4f) + speed * 0.4f; size = 0.05f; }
            else { way = up * 1.2f * quick + about * 2f + speed * 0.3f; size = 0.07f; }
            Vector2 blown = (GetParent() as Space)?.Blown ?? Vector2.Zero;
            Basis its = new Basis(way, new Vector3(_tick / 60f, size * large * (0.75f + 0.5f * Model.Part(_number, 4)), Model.Part(_number, 6)), new Vector3(blown.X, blown.Y, 1f));
            Multimesh.SetInstanceTransform(_next, new Transform3D(its, at));
            _next = (_next + 1) % Multimesh.InstanceCount; _number++; _last = _tick;
        }
    }
}
