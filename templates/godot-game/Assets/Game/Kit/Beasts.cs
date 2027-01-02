// Animals for the looks that are as real as it gets ("real" and "model" in Style.cs): one skin over all their bones, so that no seam is seen where a leg, the neck or the
// tail begins, and a coat in place of varnish. Nobody who builds a view has to think of it: _space.Animal(Beast.Dog) is this one there, and Folk.cs moves both of them.
// A body is a table of round pieces in metres, as it stands: from here to there, the way its hair lies, so thick at both ends, and each of them on a bone.

using System;
using System.Collections.Generic;
using Godot;
using static Godot.Mathf;

namespace Game.Runtime
{
    /// <summary>The pieces of a body, and the one skin that lies over all of them. It is made once for each kind, and every animal of that kind wears it in its own colours.</summary>
    internal sealed class Hide
    {
        private sealed class Piece
        {
            public readonly float X, Y, Z, U, V, W, Thick, End, Wide, Soft, Less, Inner; // where it begins, and its way
            public readonly int Bone;
            public Piece(int bone, Vector3 at, Vector3 way, float thick, float end, float wide, float soft)
            {
                (X, Y, Z, U, V, W, Thick, End, Wide, Soft, Bone) = (at.X, at.Y, at.Z, way.X, way.Y, way.Z, thick, end, wide, soft, bone);
                Less = 1f / Max(1e-9f, way.LengthSquared()); Inner = 1f / (wide * wide);
            }
        }
        private readonly List<Piece> _pieces = new List<Piece>();
        private readonly float _size;
        private readonly Dictionary<float, Model> _skins = new Dictionary<float, Model>();
        private readonly List<int> _some = new List<int>(); // which of them count where one is looking
        private readonly List<float> _off = new List<float>();

        public Hide(float size) { _size = size; }

        /// <summary>wide: how much wider than high it is. soft: how far it flows into the others.</summary>
        internal void Add(int bone, Vector3 from, Vector3 to, float thick, float end, float wide = 1f, float soft = 0.03f)
        {
            _pieces.Add(new Piece(bone, from * _size, (to - from) * _size, thick * _size, end * _size, wide, soft * _size));
        }

        // Plain numbers in place of Vector3, for these are asked a million times for one skin.
        private static float Off(Piece p, float x, float y, float z)
        {
            x -= p.X; y -= p.Y; z -= p.Z;
            float t = (x * p.U + y * p.V + z * p.W) * p.Less;
            t = t < 0f ? 0f : t > 1f ? 1f : t;
            x -= p.U * t; y -= p.V * t; z -= p.W * t;
            float r = p.Thick + (p.End - p.Thick) * t, rest = y * y + z * z;
            if (p.Wide == 1f) return MathF.Sqrt(x * x + rest) - r;
            x *= x * p.Inner;
            float a = MathF.Sqrt(x + rest) / r, b = MathF.Sqrt(x * p.Inner + rest) / (r * r);
            return b < 1e-5f ? -r : a * (a - 1f) / b;
        }

        /// <summary>How far outside of the skin that is. Where two pieces meet, one flows into the other.</summary>
        private float Off(float x, float y, float z)
        {
            float all = 9f;
            for (int i = 0; i < _some.Count; i++)
            {
                Piece p = _pieces[_some[i]];
                float one = Off(p, x, y, z), apart = all - one, h = 1f - (apart < 0f ? -apart : apart) / p.Soft;
                if (one < all) all = one;
                if (h > 0f) all -= h * h * p.Soft * 0.25f;
            }
            return all;
        }

        /// <summary>Four places about this one: how far outside it is, and the way out.</summary>
        private float Off(Vector3 at, float e, out Vector3 looks)
        {
            float a = Off(at.X + e, at.Y - e, at.Z - e), b = Off(at.X - e, at.Y - e, at.Z + e), c = Off(at.X - e, at.Y + e, at.Z - e), d = Off(at.X + e, at.Y + e, at.Z + e);
            looks = new Vector3(a - b - c + d, -a - b + c + d, -a + b - c + d);
            float long_ = looks.Length();
            looks /= long_;
            return (a + b + c + d) * e / long_; // a quarter of them all, by how fast it grows
        }

        /// <summary>Only the pieces that count within so far of there.</summary>
        private void Near(float x, float y, float z, float within)
        {
            _some.Clear(); _off.Clear();
            float least = 9f;
            for (int i = 0; i < _pieces.Count; i++) { float one = Off(_pieces[i], x, y, z); _off.Add(one); if (one < least) least = one; }
            for (int i = 0; i < _pieces.Count; i++) if (_off[i] < least + 2f * within + _pieces[i].Soft) _some.Add(i);
        }

        /// <summary>The place on the skin that one comes to from in there.</summary>
        internal Vector3 On(Vector3 inside, Vector3 way)
        {
            Vector3 at = inside * _size; way = way.Normalized();
            Near(at.X, at.Y, at.Z, 9f);
            for (int i = 0; i < 24; i++) at -= way * Off(at.X, at.Y, at.Z) * 0.9f;
            return at;
        }

        /// <summary>On which bones the skin hangs there, and how much on each: where two of them meet it gives way softly.</summary>
        private void Hangs(Model m, Vector3 at)
        {
            Span<float> off = stackalloc float[16]; off.Fill(9f);
            float least = 9f, soft = 0.014f * _size;
            foreach (int i in _some) { Piece p = _pieces[i]; float one = Off(p, at.X, at.Y, at.Z); if (one < off[p.Bone]) off[p.Bone] = one; if (one < least) least = one; }
            for (int b = 0; b < 16; b++) off[b] = off[b] > 8f ? 0f : Exp(-(off[b] - least) / (b is 1 or 2 ? 1.6f * soft : soft));
            m.Hang(off);
        }

        /// <summary>The skin, in even little squares so wide, put into an empty model. color: what it has there, and the way it looks there.</summary>
        internal void Skin(Model m, float fine, Func<Vector3, Vector3, Color> color)
        {
            if (!_skins.TryGetValue(fine, out Model made)) _skins[fine] = made = Made(fine * _size);
            m.Wears(made, (at, looks) => color(at / _size, looks));
        }

        private Model Made(float fine)
        {
            Model m = new Model { Is = Runtime.Made.Fur };
            const int Block = 4;
            Vector3 low = Vector3.One * 9f, high = -low;
            foreach (Piece p in _pieces)
                for (int end = 0; end < 2; end++)
                {
                    Vector3 at = new Vector3(p.X + end * p.U, p.Y + end * p.V, p.Z + end * p.W), wide = Vector3.One * (Max(p.Thick, p.End) * Max(1f, p.Wide) + 2f * fine);
                    low = low.Min(at - wide); high = high.Max(at + wide);
                }
            int mx = CeilToInt((high.X - low.X) / fine / Block), my = CeilToInt((high.Y - low.Y) / fine / Block), mz = CeilToInt((high.Z - low.Z) / fine / Block), nx = mx * Block + 1, ny = my * Block + 1, nz = mz * Block + 1, nxy = nx * ny;
            float[] off = new float[nxy * nz]; Array.Fill(off, 99f);
            int[] points = new int[off.Length];
            float half = 0.87f * Block * fine;
            List<(int, int, int)> cells = new List<(int, int, int)>();
            for (int bz = 0; bz < mz; bz++) for (int by = 0; by < my; by++) for (int bx = 0; bx < mx; bx++)
            {
                float x0 = low.X + (bx + 0.5f) * Block * fine, y0 = low.Y + (by + 0.5f) * Block * fine, z0 = low.Z + (bz + 0.5f) * Block * fine;
                Near(x0, y0, z0, half);
                float here = Off(x0, y0, z0);
                if (here > 1.1f * half || here < -1.6f * half) continue; // the skin does not come through here
                for (int z = bz * Block; z <= (bz + 1) * Block; z++) for (int y = by * Block; y <= (by + 1) * Block; y++) for (int x = bx * Block, k = z * nxy + y * nx + x; x <= (bx + 1) * Block; x++, k++)
                    if (off[k] == 99f) off[k] = Off(low.X + x * fine, low.Y + y * fine, low.Z + z * fine);
                for (int z = bz * Block; z < (bz + 1) * Block; z++) for (int y = by * Block; y < (by + 1) * Block; y++) for (int x = bx * Block, k = z * nxy + y * nx + x; x < (bx + 1) * Block; x++, k++)
                {
                    bool inside = off[k] < 0f;
                    if (off[k + 1] < 0f == inside && off[k + nx] < 0f == inside && off[k + nx + 1] < 0f == inside && off[k + nxy] < 0f == inside && off[k + nxy + 1] < 0f == inside && off[k + nxy + nx] < 0f == inside && off[k + nxy + nx + 1] < 0f == inside) continue;
                    Vector3 sum = Vector3.Zero; int cuts = 0; // where the edges of this little cube go through the skin
                    for (int e = 0; e < 12; e++)
                    {
                        int axis = e >> 2, u = e & 1, v = (e >> 1) & 1, ax = axis == 0 ? 0 : u, ay = axis == 1 ? 0 : axis == 0 ? u : v, az = axis == 2 ? 0 : v;
                        float a = off[k + ax + ay * nx + az * nxy], b = off[k + ax + ay * nx + az * nxy + (axis == 0 ? 1 : axis == 1 ? nx : nxy)];
                        if (a < 0f == b < 0f) continue;
                        float t = a / (a - b); cuts++;
                        sum += new Vector3(ax + (axis == 0 ? t : 0f), ay + (axis == 1 ? t : 0f), az + (axis == 2 ? t : 0f));
                    }
                    Vector3 at = low + (new Vector3(x, y, z) + sum / cuts) * fine;
                    at -= Off(at, 0.3f * fine, out Vector3 looks) * looks; // onto the skin itself
                    at -= Off(at, 0.3f * fine, out looks) * looks;
                    points[k] = m.Coat(at, looks) + 1;
                    Hangs(m, at);
                    cells.Add((x, y, z));
                }
            }
            foreach ((int x, int y, int z) in cells)
            {
                int k = z * nxy + y * nx + x;
                bool inside = off[k] < 0f;
                if (y > 0 && z > 0 && off[k + 1] < 0f != inside) m.Patch(points[k] - 1, points[k - nx] - 1, points[k - nx - nxy] - 1, points[k - nxy] - 1);
                if (x > 0 && z > 0 && off[k + nx] < 0f != inside) m.Patch(points[k] - 1, points[k - 1] - 1, points[k - 1 - nxy] - 1, points[k - nxy] - 1);
                if (x > 0 && y > 0 && off[k + nxy] < 0f != inside) m.Patch(points[k] - 1, points[k - 1] - 1, points[k - 1 - nx] - 1, points[k - nx] - 1);
            }
            return m;
        }
    }

    public sealed partial class Model
    {
        private readonly List<int> _bones = new List<int>();
        private readonly List<float> _holds = new List<float>();

        /// <summary>A point of a skin.</summary>
        internal int Coat(Vector3 at, Vector3 looks) { Point(at, looks, Colors.White); return _points.Count - 1; }

        /// <summary>A skin that is there already, in other colours.</summary>
        internal void Wears(Model skin, Func<Vector3, Vector3, Color> color)
        {
            _points.AddRange(skin._points); _normals.AddRange(skin._normals); _ways.AddRange(skin._ways); _corners.AddRange(skin._corners); _made.AddRange(skin._made); _bones.AddRange(skin._bones); _holds.AddRange(skin._holds);
            for (int i = 0; i < _points.Count; i++) _colors.Add(color(_points[i], _normals[i]));
        }

        /// <summary>A line without a thickness of its own, which a shader makes as wide as it is to be seen (Cord in Village.cs).</summary>
        internal void Ribbon(Color color, float thick, Vector3[] line)
        {
            int first = _points.Count;
            for (int i = 0; i < line.Length; i++)
                for (int side = -1; side <= 1; side += 2) { Point(line[i], line[Math.Min(line.Length - 1, i + 1)] - line[Math.Max(0, i - 1)], color); _ways[^1] = new Vector2(side, thick); }
            for (int i = 0; i + 1 < line.Length; i++) { int a = first + 2 * i; _corners.AddRange(new[] { a, a + 1, a + 2, a + 1, a + 3, a + 2 }); }
        }

        internal void Patch(int a, int b, int c, int d) { if (a >= 0 && b >= 0 && c >= 0 && d >= 0) Quad(a, b, c, d); }

        /// <summary>The last point hangs on these bones, so much on each: the four that hold it most.</summary>
        internal void Hang(Span<float> much)
        {
            float all = 0f;
            int first = _holds.Count;
            for (int k = 0; k < 4; k++)
            {
                int most = 0;
                for (int b = 1; b < much.Length; b++) if (much[b] > much[most]) most = b;
                _bones.Add(most); _holds.Add(much[most]); all += much[most]; much[most] = 0f;
            }
            for (int k = 0; k < 4; k++) _holds[first + k] /= all;
        }

        /// <summary>All that was made since then hangs on this one bone.</summary>
        internal void Hang(int bone) { while (_bones.Count < _points.Count * 4) { _bones.Add(bone); _holds.Add(_bones.Count % 4 == 1 ? 1f : 0f); } }

        /// <summary>For Mesh(): on which bones each point hangs, when there are any.</summary>
        private void Bones(Godot.Collections.Array all)
        {
            if (_bones.Count == 0) return;
            all[(int)Godot.Mesh.ArrayType.Bones] = _bones.ToArray(); all[(int)Godot.Mesh.ArrayType.Weights] = _holds.ToArray();
        }
    }

    public sealed partial class Animal
    {
        private static bool Grown { get { return Style.Now.Real; } } // no toy, but one that lives beside true houses
        private const int Body = 0, Neck = 1, Head = 2, Tail = 3, Upper = 4, Lower = 8, Hock = 12; // the bones. Of the last three one for each leg
        private static readonly Dictionary<Beast, Hide> Hides = new Dictionary<Beast, Hide>();
        private static readonly NodePath Above = new NodePath("..");
        private Skeleton3D _skeleton;
        private readonly Node3D[] _hock = { new Node3D(), new Node3D() };
        private Vector3 _nape, _atlas; // where the neck begins, and where the head turns on it
        private float _sole; // how high above the ground a leg ends in its paw
        private readonly Vector3[] _joint = new Vector3[4];
        private readonly float[] _bone = new float[5]; // how long: in front the upper and the lower one, behind the thigh, the shin and the foot up to its heel

        /// <summary>How each kind is built, against a dog of middle height: how large it is, how long its legs and its neck, how deep its chest, how large its head, how long and how thick its muzzle.</summary>
        private static (float Size, float Leg, float Chest, float Head, float Muzzle, float Snout) Built(Beast kind)
        {
            return kind switch { Beast.Fox => (0.73f, 0.96f, 0.88f, 1f, 1.06f, 0.74f), Beast.Cat => (0.58f, 0.84f, 0.84f, 1.1f, 0.24f, 0.82f), _ => (1f, 1f, 1f, 1f, 1f, 1f) };
        }

        /// <summary>One of flesh and blood on the same joints.</summary>
        private void Born(Beast kind, Color color, int number)
        {
            (float size, float leg, float chest, float head, float muzzle, float snout) = Built(kind);
            bool dog = kind == Beast.Dog, cat = kind == Beast.Cat, fox = kind == Beast.Fox;
            AddChild(_body); _body.AddChild(_neck); _body.AddChild(_tail);
            Feet = new Foot[4]; Legs = 0.36f * size * leg;
            float down = 0.36f * (leg - 1f); // shorter legs: all that they carry lies so much lower
            Vector3 V(float x, float y, float z) { return new Vector3(x, y + down * SmoothStep(0.02f, 0.3f, y), z); }
            Hide h = new Hide(size);

            // the trunk: deep and narrow in front, drawn up before the thighs
            h.Add(Body, V(0f, 0.386f, 0.105f), V(0f, 0.4f, -0.03f), 0.114f * chest, 0.102f * chest, 0.68f, 0.05f);
            h.Add(Body, V(0f, 0.405f, -0.03f), V(0f, 0.42f, -0.155f), 0.1f * chest, 0.074f, 0.76f, 0.05f);
            h.Add(Body, V(0f, 0.424f, -0.155f), V(0f, 0.42f, -0.218f), 0.074f, 0.053f, 0.9f, 0.05f);
            h.Add(Body, V(0f, 0.372f, 0.158f), V(0f, 0.352f, 0.1f), 0.058f * chest, 0.072f * chest, 0.84f, 0.06f); // the breastbone
            h.Add(Body, V(0f, 0.468f, 0.1f), V(0f, 0.472f, 0f), 0.036f, 0.03f, 1.1f, 0.06f); // the withers
            _nape = V(0f, 0.44f, 0.13f); _atlas = V(0f, 0.585f, 0.258f) + new Vector3(0f, cat ? -0.045f : 0f, cat ? 0.012f : 0f);
            h.Add(Neck, _atlas, _nape + new Vector3(0f, -0.01f, 0f), 0.049f, 0.084f * chest, 0.84f, 0.06f);

            // the head, all of it in front of where it turns
            Vector3 skull = _atlas + new Vector3(0f, 0.034f, 0.036f);
            Vector3 O(float x, float y, float z) { return skull + new Vector3(x, y, z) * head; }
            float long_ = 0.1f * muzzle, m0 = 0.038f * snout, m1 = 0.0285f * snout;
            h.Add(Head, O(0f, 0.002f, 0.032f), O(0f, 0.005f, -0.014f), 0.051f * head, 0.054f * head, cat ? 1.14f : 1.03f, 0.03f);
            for (int side = -1; side <= 1; side += 2)
            {
                h.Add(Head, O(side * 0.026f, -0.02f, 0.045f), O(side * 0.033f, -0.016f, 0f), 0.027f * head, 0.032f * head, 1f, 0.03f); // cheeks
                h.Add(Head, O(side * 0.019f, 0.028f, 0.056f), O(side * 0.03f, 0.03f, 0.028f), 0.0135f * head, 0.016f * head, 1f, 0.025f); // brows
                h.Add(Head, O(side * 0.011f * snout, -0.03f, 0.056f + long_ * 0.86f), O(side * 0.02f, -0.03f, 0.04f), 0.0175f * snout * head, 0.022f * head, 1f, 0.016f); // lips
            }
            h.Add(Head, O(0f, -0.018f, 0.058f + long_), O(0f, -0.006f, 0.045f), m1 * head, m0 * head, cat ? 1.25f : 0.94f, 0.03f);
            h.Add(Head, O(0f, -0.043f, 0.046f + long_ * 0.86f), O(0f, -0.038f, 0.02f), 0.0155f * snout * head, 0.023f * head, 1.15f, 0.01f); // the lower jaw

            // the legs: in front nearly straight below the elbow, behind with knee and heel
            float thin = fox ? 0.9f : cat ? 1.1f : 1f;
            for (int i = 0; i < 4; i++)
            {
                float s = i % 2 == 0 ? 1f : -1f;
                if (i < 2)
                {
                    Vector3 shoulder = V(s * 0.055f, 0.372f, 0.152f), elbow = V(s * 0.06f, 0.276f, 0.094f), wrist = V(s * 0.058f, 0.105f, 0.116f), paw = V(s * 0.058f, 0.03f, 0.132f);
                    h.Add(Body, V(s * 0.042f, 0.462f, 0.085f), V(s * 0.053f, 0.375f, 0.146f), 0.032f, 0.035f, 0.9f, 0.06f);
                    h.Add(Upper + i, shoulder, elbow, 0.036f, 0.032f * thin, 0.9f, 0.055f);
                    h.Add(Lower + i, elbow, wrist, 0.0295f * thin, 0.0165f * thin, 0.95f, 0.035f);
                    h.Add(Lower + i, wrist, paw, 0.0178f * thin, 0.0155f * thin, 1f, 0.012f);
                    h.Add(Lower + i, V(s * 0.058f, 0.0205f, 0.13f), V(s * 0.059f, 0.018f, 0.154f), 0.0195f, 0.0165f, 1.15f, 0.012f);
                    for (int toe = -1; toe <= 1; toe += 2) h.Add(Lower + i, V(s * 0.059f + toe * 0.009f, 0.0125f, 0.15f), V(s * 0.059f + toe * 0.01f, 0.011f, 0.172f), 0.0115f, 0.0105f, 1f, 0.005f);
                    _joint[i] = shoulder; _bone[0] = shoulder.DistanceTo(elbow); _bone[1] = elbow.DistanceTo(paw);
                    Feet[i] = new Foot { Home = new Vector3(paw.X, 0f, paw.Z) * size };
                }
                else
                {
                    Vector3 hip = V(s * 0.046f, 0.415f, -0.162f), knee = V(s * 0.063f, 0.29f, -0.1f), heel = V(s * 0.06f, 0.146f, -0.218f), paw = V(s * 0.06f, 0.03f, -0.198f);
                    h.Add(Upper + i, hip, knee, 0.066f, 0.036f, 0.7f, 0.055f);
                    h.Add(Upper + i, V(s * 0.046f, 0.405f, -0.208f), V(s * 0.06f, 0.275f, -0.15f), 0.048f, 0.03f, 0.78f, 0.055f);
                    h.Add(Lower + i, knee, heel, 0.0345f * thin, 0.0142f * thin, 0.88f, 0.04f);
                    h.Add(Lower + i, V(s * 0.06f, 0.215f, -0.19f), V(s * 0.06f, 0.155f, -0.231f), 0.0115f, 0.011f, 1f, 0.02f); // the sinew to its heel
                    h.Add(Hock + i - 2, V(s * 0.06f, 0.15f, -0.222f), paw, 0.0165f * thin, 0.015f * thin, 0.95f, 0.014f);
                    h.Add(Hock + i - 2, V(s * 0.06f, 0.0195f, -0.198f), V(s * 0.061f, 0.0175f, -0.176f), 0.0185f, 0.016f, 1.15f, 0.012f);
                    for (int toe = -1; toe <= 1; toe += 2) h.Add(Hock + i - 2, V(s * 0.061f + toe * 0.009f, 0.0125f, -0.18f), V(s * 0.061f + toe * 0.01f, 0.011f, -0.159f), 0.0113f, 0.0103f, 1f, 0.005f);
                    _joint[i] = hip; _bone[2] = hip.DistanceTo(knee); _bone[3] = knee.DistanceTo(heel); _bone[4] = heel.DistanceTo(paw);
                    Feet[i] = new Foot { Home = new Vector3(paw.X, 0f, paw.Z) * size };
                }
                Feet[i].Side = (i % 2 == 0) == (i < 2) ? 0 : 1; // the left one in front goes with the right one behind
            }

            Vector3 root = V(0f, 0.45f, -0.235f);
            Vector3[] tail = dog ? new[] { root, root + new Vector3(0f, 0.004f, -0.06f), root + new Vector3(0f, 0.03f, -0.13f), root + new Vector3(0f, 0.075f, -0.19f), root + new Vector3(0f, 0.125f, -0.215f) }
                : fox ? new[] { root, root + new Vector3(0f, -0.03f, -0.08f), root + new Vector3(0f, -0.085f, -0.2f), root + new Vector3(0f, -0.1f, -0.34f), root + new Vector3(0f, -0.085f, -0.46f) }
                : new[] { root, root + new Vector3(0f, 0.03f, -0.08f), root + new Vector3(0f, 0.12f, -0.15f), root + new Vector3(0f, 0.25f, -0.165f), root + new Vector3(0f, 0.36f, -0.12f) };
            float[] brush = dog ? new[] { 0.024f, 0.021f, 0.018f, 0.0145f, 0.009f } : fox ? new[] { 0.024f, 0.036f, 0.056f, 0.052f, 0.014f } : new[] { 0.024f, 0.021f, 0.0195f, 0.0185f, 0.015f };
            for (int i = 0; i < 4; i++) h.Add(Tail, tail[i], tail[i + 1], brush[i], brush[i + 1], 1f, i == 0 ? 0.04f : 0.02f);

            // where the joints of Folk.cs are, in the trunk, which stands so high
            Vector3 middle = Vector3.Up * 0.98f * Legs;
            for (int i = 0; i < 4; i++) _joint[i] = _joint[i] * size - middle;
            for (int i = 0; i < 5; i++) _bone[i] *= size;
            _nape = _nape * size - middle; _atlas = _atlas * size - middle; _tail.Position = root * size - middle;
            _body.Position = middle; _neck.Position = _atlas; _sole = 0.03f * size;
            for (int i = 0; i < 4; i++) { AddChild(_upper[i] = new Node3D()); AddChild(_lower[i] = new Node3D()); Steps(i, _body.Transform * _joint[i], Feet[i].Home + Vector3.Up * _sole); }
            foreach (Node3D one in _hock) AddChild(one);
            AddChild(_skeleton = new Skeleton3D());
            for (int b = 0; b < 14; b++) { _skeleton.AddBone("b" + b); _skeleton.SetBoneRest(b, Pose(b)); _skeleton.SetBonePose(b, Pose(b)); }
            Skin skin = _skeleton.CreateSkinFromRestTransforms();

            if (Hides.TryGetValue(kind, out Hide known)) h = known; else Hides[kind] = h;
            Func<Vector3, Vector3, Color> coat = Colours(kind, color, number, O(0f, 0f, 0f));
            for (int far = Space.Modest ? 1 : 0; far < 2; far++) // from near by, and from far away. A modest computer draws only the coarse one
            {
                Model m = new Model { Is = Made.Fur };
                h.Skin(m, far == 0 ? 0.0088f : 0.0165f, coat);
                Features(m, h, kind, color, size, head, long_, O, far == 1);
                m.Hang(Head);
                MeshInstance3D made = new MeshInstance3D { Mesh = m.Mesh(), Skin = skin, Skeleton = Above };
                if (far == 0) made.VisibilityRangeEnd = 11f; else if (!Space.Modest) made.VisibilityRangeBegin = 11f;
                _skeleton.AddChild(made);
            }
        }

        /// <summary>The colour of its coat there: darker along its back, light on its breast, its belly, its paws and about its mouth.</summary>
        private static Func<Vector3, Vector3, Color> Colours(Beast kind, Color color, int number, Vector3 head)
        {
            Color pale = color.Lerp(new Color("f4e9da"), kind == Beast.Cat ? 0.5f : 0.68f), dark = color.Darkened(kind == Beast.Fox ? 0.2f : 0.34f), sock = new Color("3a2c29");
            float seed = 6f * Model.Part(number, 31);
            return (at, looks) =>
            {
                float torn = 0.5f * (Sin(at.X * 61f + at.Y * 47f + seed) + Sin(at.Z * 53f - at.Y * 38f + 2f * seed)) * 0.5f + 0.25f * Sin(at.X * 131f + 3f * seed) * Sin(at.Z * 117f - at.Y * 109f), x = Abs(at.X);
                Vector3 up = at - head;
                float back = SmoothStep(0.25f, 0.95f, looks.Y + 0.25f * torn) * SmoothStep(0.34f, 0.46f, at.Y) * (up.Z > -0.03f && up.Y > -0.06f ? 0.5f : 1f);
                float breast = SmoothStep(0.085f, 0.05f, x + 0.02f * torn) * SmoothStep(0.13f, 0.19f, at.Z + 0.02f * torn) * SmoothStep(0.52f, 0.43f, at.Y) * SmoothStep(-0.1f, 0.5f, looks.Z - 0.5f * looks.Y);
                float belly = SmoothStep(-0.35f, -0.85f, looks.Y + 0.2f * torn) * SmoothStep(0.19f, 0.26f, at.Y) * SmoothStep(0.5f, 0.42f, at.Y) * 0.8f;
                float mouth = SmoothStep(0.055f, 0.085f, up.Z + 0.01f * torn) * SmoothStep(0.0f, -0.018f, up.Y + 0.01f * torn), under = SmoothStep(-0.02f, -0.045f, up.Y) * SmoothStep(-0.02f, 0.02f, up.Z);
                float paw = SmoothStep(0.085f, 0.05f, at.Y + 0.015f * torn) * (at.Z > -0.28f ? 1f : 0f);
                float light = Max(Max(breast, belly), Max(mouth, under));
                Color c = color.Lerp(dark, 0.75f * back);
                float hangs = at.Z < -0.27f ? (kind == Beast.Cat ? 1f : 0f) : SmoothStep(0.36f, 0.27f, at.Y); // on its legs its hair hangs down, and elsewhere it lies back
                if (kind == Beast.Fox) { c = c.Lerp(pale, light).Lerp(sock, SmoothStep(0.2f, 0.12f, at.Y + 0.02f * torn) * (at.Z > -0.28f ? 1f : 0f)); return (at.Z < -0.28f ? c.Lerp(pale, SmoothStep(-0.56f, -0.63f, at.Z + 0.02f * torn)) : c) with { A = hangs }; }
                if (kind == Beast.Cat) { float bands = SmoothStep(0.1f, 0.9f, Sin((at.Z < -0.27f ? at.Y : at.Z - 0.3f * at.Y) * 105f + 2.6f * torn + seed)) * SmoothStep(-0.5f, 0.3f, looks.Y + 0.4f); c = c.Lerp(dark.Darkened(0.2f), 0.5f * bands); }
                return c.Lerp(pale, Max(light, paw)) with { A = hangs };
            };
        }

        /// <summary>Eyes, nose, mouth and ears. All of them hang on the head.</summary>
        private static void Features(Model m, Hide h, Beast kind, Color color, float size, float head, float long_, Func<float, float, float, Vector3> o, bool far)
        {
            bool dog = kind == Beast.Dog, cat = kind == Beast.Cat;
            Color black = new Color("1d1715"), iris = cat ? new Color("a8a04a") : kind == Beast.Fox ? new Color("9a6224") : new Color("4a2a16");
            m.Hang(Head);
            for (int side = -1; side <= 1; side += 2)
            {
                float s = side;
                Vector3 way = new Vector3(s * (cat ? 0.5f : 0.56f), cat ? 0.12f : 0.2f, 0.72f).Normalized(), on = h.On(o(0f, 0.004f, 0.022f), way), ahead = new Vector3(s * 0.45f, 0.06f, 0.9f).Normalized();
                float r = (cat ? 0.0155f : 0.0118f) * head * size;
                Vector3 at = on - way * r * 0.45f, right = Vector3.Up.Cross(ahead).Normalized(), up = ahead.Cross(right);
                m.Is = Made.Eye;
                m.Net(far ? 8 : 14, far ? 4 : 7, (u, v) => { float a = u * Tau, t = v * 1.5f; return at + (right * Cos(a) * Sin(t) + up * Sin(a) * Sin(t) + ahead * Cos(t)) * r; },
                    (u, v) => v < (cat ? 0.22f : 0.36f) ? new Color("0a0808") : v < 0.62f ? iris.Darkened(0.5f * v) : black, at - ahead * r);
                m.Is = Made.Skin;
                Vector3[] rim = new Vector3[9]; // the edge of its lids
                for (int i = 0; i < 9; i++) { float a = i * Tau / 8f, t = Lerp(0.95f, 0.62f, Abs(Sin(a))) * (Sin(a) > 0f ? 0.92f : 1.06f); rim[i] = at + (right * Cos(a) * Sin(t) + up * (Sin(a) * Sin(t) + 0.12f * s * Cos(a)) + ahead * Cos(t)) * r * 1.03f; }
                m.Tube(black, 0.0024f * head * size, 0.0024f * head * size, rim);

                m.Is = Made.Fur;
                Vector3[] line = dog ? new[] { o(s * 0.036f, 0.045f, -0.012f), o(s * 0.066f, 0.042f, -0.004f), o(s * 0.079f, -0.006f, 0.01f), o(s * 0.071f, -0.062f, 0.022f) }
                    : new[] { o(s * 0.033f, 0.03f, -0.012f), o(s * 0.042f, 0.056f, -0.014f), o(s * 0.05f, 0.083f, -0.014f), o(s * (cat ? 0.054f : 0.056f), cat ? 0.098f : 0.118f, -0.016f) };
                float[] wide = dog ? new[] { 0.02f, 0.029f, 0.031f, 0.012f } : cat ? new[] { 0.03f, 0.023f, 0.012f, 0.001f } : new[] { 0.03f, 0.026f, 0.016f, 0.001f };
                Color outer = dog ? color.Darkened(0.3f) : color.Darkened(0.12f), inner = dog ? color.Darkened(0.35f) : new Color("c9a796").Lerp(color, 0.3f);
                m.Net(far ? 8 : 14, far ? 5 : 9, (u, v) =>
                {
                    float a = u * Tau, t = Min(v, 0.999f) * 3f; int i = (int)t; t -= i;
                    Vector3 along = line[i].CubicInterpolate(line[i + 1], line[Max(0, i - 1)], line[Min(3, i + 2)], t), to = (line[i + 1] - line[i]).Normalized();
                    float w = Lerp(wide[i], wide[i + 1], t) * (v == 1f ? 0.25f : 1f) * head;
                    Vector3 across = dog ? new Vector3(-0.25f * s, 0f, 1f).Normalized() : new Vector3(s * 0.84f, 0f, -0.54f), outwards = to.Cross(across).Normalized();
                    if (outwards.X * s + (dog ? 0f : 0.0001f) < 0f) outwards = -outwards;
                    if (!dog) outwards = new Vector3(s * 0.5f, 0.1f, 0.86f).Normalized(); // it opens to the front
                    float cup = dog ? 0.006f * Cos(a) * Cos(a) : -0.016f * Cos(a) * Cos(a) * (1f - v);
                    return (along + across * Cos(a) * w + outwards * (Sin(a) * 0.0032f - cup * head) + (v == 0f ? -to * 0.012f : Vector3.Zero)) * size;
                }, (u, v) => Sin(u * Tau) > 0.05f != dog ? inner : outer);
            }
            // the nose, and where the lips meet
            Vector3 tip = h.On(o(0f, -0.014f, 0.05f + long_), new Vector3(0f, 0.3f, 1f));
            m.Is = Made.Paint;
            Color leather = cat ? new Color("b0766c") : black;
            m.Pebble(leather, tip, new Vector3(0.0145f, 0.0105f, 0.0115f) * size * head * (cat ? 0.62f : 1f), 0f, 0, far ? 1 : 2);
            if (far) return;
            m.Is = Made.Skin;
            Vector3[] lips = new Vector3[9];
            for (int i = 0; i < 9; i++)
            {
                float t = (i - 4) / 4f, a = Abs(t);
                lips[i] = h.On(o(0f, -0.037f, 0.03f + long_ * 0.45f), new Vector3(t * 1.1f, a * a * 0.16f - 0.06f, 1.05f - 1.25f * Pow(a, 1.6f)));
            }
            m.Tube(black.Lerp(color, 0.15f), 0.0017f * size * head, 0.0017f * size * head, lips);
        }

        private Transform3D Pose(int bone)
        {
            if (bone >= Hock) return _hock[bone - Hock].Transform;
            if (bone >= Lower) return _lower[bone - Lower].Transform;
            if (bone >= Upper) return _upper[bone - Upper].Transform;
            if (bone == Tail) return _body.Transform * _tail.Transform;
            if (bone == Body) return _body.Transform;
            Vector3 turned = _neck.Rotation; // the neck does half of it, and the head the rest
            Transform3D neck = _body.Transform * new Transform3D(Basis.FromEuler(turned * 0.45f), _nape);
            return bone == Neck ? neck : neck * new Transform3D(Basis.FromEuler(turned * 0.55f), _atlas - _nape);
        }

        private void Poses() { for (int b = 0; b < 14; b++) _skeleton.SetBonePose(b, Pose(b)); }

        /// <summary>A leg from its joint to its paw. Behind it has one more than people have: the foot up to its heel, which stands up, and lies on the ground when it sits.</summary>
        private void Steps(int i, Vector3 from, Vector3 paw)
        {
            if (i < 2) { Bend(_upper[i], _lower[i], from, paw, _bone[0], _bone[1], -1f); return; }
            Vector3 up = (Vector3.Up + Vector3.Forward * 0.2f).Lerp((from - paw).Normalized(), 0.3f * (1f - _sit)).Lerp(new Vector3(0f, 0.12f, -1f), 0.9f * _sit).Normalized(), heel = paw + up * _bone[4];
            Bend(_upper[i], _lower[i], from, heel, _bone[2], _bone[3], 1f);
            Hang(_hock[i - 2], heel, paw, 1f);
        }
    }
}
