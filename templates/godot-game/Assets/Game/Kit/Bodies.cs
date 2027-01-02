// People for the looks that are as real as it gets ("real" and "model" in Style.cs): a skull with a face in it, hair in strands, hands with fingers, and clothes that hang.
// Nobody in here is anybody who lives: a face comes from the number of its figure, like everything else. The joints are those of Folk.cs, so whatever moves there moves here.
// A head is reckoned in halves of its own height: its middle lies between the eyes, the chin is at -1.

using System;
using Godot;
using static Godot.Mathf;

namespace Game.Runtime
{
    public sealed partial class Model
    {
        /// <summary>A skin over a net of points: at(u, v) says where each of them is. It closes around u, or else it lies over a point and is seen from outside. strands: hair, so wide and so long.</summary>
        internal void Net(int across, int along, Func<float, float, Vector3> at, Func<float, float, Color> color, Vector3? over = null, Vector2? strands = null)
        {
            int first = _points.Count, wide = across + 1;
            bool round = over == null;
            Vector3[] all = new Vector3[wide * (along + 1)], looks = new Vector3[all.Length], middles = new Vector3[along + 1];
            for (int j = 0; j <= along; j++)
                for (int i = 0; i <= across; i++)
                {
                    all[j * wide + i] = at((float)i / across, (float)j / along);
                    if (i < across) middles[j] += all[j * wide + i] / across;
                }
            float outside = 0f;
            for (int j = 0; j <= along; j++)
                for (int i = 0; i <= across; i++)
                {
                    int left = i > 0 ? i - 1 : round ? across - 1 : 0, right = i < across ? i + 1 : round ? 1 : across, k = j * wide;
                    looks[k + i] = (all[k + right] - all[k + left]).Cross(all[Math.Min(along, j + 1) * wide + i] - all[Math.Max(0, j - 1) * wide + i]);
                    outside += looks[k + i].Dot(all[k + i] - (over ?? middles[j]));
                }
            for (int j = 0; j <= along; j++)
                for (int i = 0; i <= across; i++)
                {
                    int k = j * wide + i;
                    Vector3 look = looks[k].LengthSquared() > 1e-16f ? looks[k].Normalized() * Sign(outside) : (all[k] - middles[j == 0 ? 1 : j - 1]).Normalized(); // at its end it looks the way it goes
                    Point(all[k], look, color((float)i / across, (float)j / along));
                    if (strands is Vector2 much) Strand((float)i / across * much.X, (float)j / along * much.Y);
                }
            for (int j = 0; j < along; j++) Strip(first + j * wide, first + (j + 1) * wide, across);
        }

        /// <summary>A lock of hair along these points, which lies over a middle.</summary>
        internal void Lock(Color color, float wide, Vector3 middle, Vector3[] line, int count)
        {
            int first = _points.Count;
            float own = first * 0.0137f, along = 0f;
            for (int i = 0; i < count; i++)
            {
                Vector3 way = (line[Math.Min(count - 1, i + 1)] - line[Math.Max(0, i - 1)]).Normalized(), up = line[i] - middle;
                up = (up - way * up.Dot(way)).Normalized();
                float much = wide * (i == count - 1 ? 0.1f : i == 0 ? 0.3f : 1f);
                Vector3 side = way.Cross(up);
                if (i > 0) along += line[i].DistanceTo(line[i - 1]);
                for (int s = -1; s <= 1; s++) { Point(line[i] + side * s * much + up * (s == 0 ? 0.35f : -0.25f) * much, up + side * s * 0.9f, color); Strand(own + s * much, along); }
            }
            for (int i = 0; i < count - 1; i++) Strip(first + i * 3, first + i * 3 + 3, 2);
        }

        private void Strand(float across, float along) { _made[^4] = across; _made[^3] = along; _made[^2] = 0f; }
    }

    public sealed partial class Figure
    {
        private static bool Grown { get { return Style.Now.Real; } } // no toy, but somebody who stands between true houses
        private float _lift, _shoulder = 0.86f; // from the neck to the middle of the head, and how far outside the arms begin
        private readonly Node3D[] _palm = new Node3D[2];

        private static float Bump(float x, float y, float at, float high, float wide, float tall) { x = (x - at) / wide; y = (y - high) / tall; return Exp(-x * x - y * y); }

        /// <summary>The shape of a head.</summary>
        private sealed class Skull
        {
            private static readonly float[] Down = { 0.35f, 0.2f, 0.1f, 0.02f, -0.1f, -0.25f, -0.38f, -0.46f, -0.54f, -0.62f, -0.7f, -0.8f, -0.9f, -0.97f, -1f };
            private static readonly float[] Front = { 0.815f, 0.83f, 0.805f, 0.77f, 0.752f, 0.755f, 0.765f, 0.785f, 0.775f, 0.775f, 0.735f, 0.76f, 0.74f, 0.66f, 0.56f };
            private static readonly float[] Back = { -0.88f, -0.87f, -0.86f, -0.84f, -0.8f, -0.71f, -0.58f, -0.46f, -0.27f, -0.1f, 0.04f, 0.2f, 0.38f, 0.5f, 0.56f };
            private static readonly float[] Wide = { 0.665f, 0.66f, 0.65f, 0.645f, 0.645f, 0.615f, 0.575f, 0.55f, 0.52f, 0.48f, 0.435f, 0.355f, 0.25f, 0.13f, 0f };
            private static readonly float[] NoseDown = { 0.1f, 0f, -0.1f, -0.2f, -0.27f, -0.32f, -0.355f, -0.385f, -0.41f }, NoseOut = { 0f, 0.035f, 0.095f, 0.16f, 0.21f, 0.21f, 0.15f, 0.05f, 0f };

            public readonly float Old, Young, Soft, Eye; // Eye: how high the eyes are
            private readonly float _nose, _tip, _jaw, _brow, _cheek, _lips, _chin;

            public Skull(Build build, int number, bool soft)
            {
                float Any(int what) { return 2f * Model.Part(number, 70 + what) - 1f; }
                Old = build == Build.Old ? 1f : 0f; Young = build == Build.Child ? 1f : 0f; Soft = Young > 0f ? 0.7f : soft ? 0.85f : 0.12f;
                Eye = -0.14f * Young - 0.03f * Soft * (1f - Young);
                _nose = (1f + 0.18f * Any(0) + 0.12f * Old) * (1f - 0.34f * Soft) * (1f - 0.3f * Young); _tip = 1f + 0.14f * Any(1) + 0.1f * Old - 0.14f * Soft;
                _jaw = 1f + 0.05f * Any(2) - 0.17f * Soft + 0.13f * Young + (build == Build.Stout ? 0.09f : 0f); _brow = Max(0f, 0.05f + 0.015f * Any(3) - 0.04f * Soft);
                _cheek = (build == Build.Stout ? 0.05f : 0.035f) + 0.015f * Any(4) + 0.03f * Young; _lips = 1f + 0.25f * Any(5) + 0.6f * Soft - 0.35f * Old; _chin = 1f + 0.5f * Any(6) - 0.5f * Soft - 0.6f * Young;
            }

            public static float Read(float[] at, float[] of, float y)
            {
                int i = 0;
                while (i < at.Length - 2 && y < at[i + 1]) i++;
                float Slope(int k) { return k <= 0 || k >= at.Length - 1 ? 0f : (of[k + 1] - of[k - 1]) / (at[k + 1] - at[k - 1]); }
                float wide = at[i + 1] - at[i], t = Clamp((y - at[i]) / wide, 0f, 1f), u = t * t, c = u * t;
                return (2f * c - 3f * u + 1f) * of[i] + (c - 2f * u + t) * wide * Slope(i) + (3f * u - 2f * c) * of[i + 1] + (c - u) * wide * Slope(i + 1);
            }

            /// <summary>The same height in a face whose eyes are in the middle.</summary>
            public float Same(float y) { return y > Eye ? (y - Eye) / (1f - Eye) : (y - Eye) / (1f + Eye); }
            public float High(float same) { return same > 0f ? Eye + same * (1f - Eye) : Eye + same * (1f + Eye); }

            private (float Wide, float Middle, float Deep) Ring(float y)
            {
                float s = Same(y), low = Min(s, 0.35f), front = Read(Down, Front, low), back = Read(Down, Back, low), wide = Read(Down, Wide, low), jaw = SmoothStep(0.05f, -0.45f, s);
                wide *= Lerp(1f, _jaw, jaw);
                float middle = (front + back) * 0.5f, deep = (front - back) * 0.5f;
                if (s <= 0.35f) return (wide, middle, deep);
                float up = Min(1f, (s - 0.35f) / 0.65f), much = Sqrt(Max(0f, 1f - Pow(up, 2.25f)));
                return (wide * much, middle - 0.04f * up, deep * much);
            }

            /// <summary>How far the face stands out there, or lies deeper.</summary>
            private float Relief(float x, float y)
            {
                float a = Abs(x), z = _brow * Bump(a, y, 0.24f, 0.15f, 0.2f, 0.07f);
                z -= Lerp(0.125f, 0.1f, Young) * Bump(a, y, 0.27f, 0f, 0.15f, 0.1f) + 0.05f * Bump(a, y, 0.11f, 0.01f, 0.05f, 0.08f);
                z += _cheek * Bump(a, y, 0.4f, -0.18f, 0.17f, 0.12f) + (0.075f * Young + 0.012f * Soft - 0.03f - 0.035f * Old) * Bump(a, y, 0.4f, -0.47f, 0.14f, 0.16f);
                float nose = Read(NoseDown, NoseOut, y) * _nose, across = Lerp(0.06f, 0.088f * _tip, SmoothStep(0.02f, -0.27f, y));
                if (y < 0.1f && y > -0.41f) z += nose * Exp(-Pow(a / across, 2.4f));
                z += 0.085f * _nose * Bump(a, y, 0.108f * _tip, -0.32f, 0.045f, 0.045f) - 0.012f * Bump(a, y, 0f, -0.44f, 0.025f, 0.035f);
                z += 0.042f * _lips * Bump(a, y, 0.05f, -0.507f, 0.13f, 0.026f) + 0.05f * _lips * Bump(a, y, 0f, -0.588f, 0.13f, 0.033f);
                z -= 0.045f * Exp(-Pow((y - Mouth(a)) / 0.013f, 2f)) * SmoothStep(0.235f, 0.17f, a) + 0.016f * Bump(a, y, 0.22f, -0.53f, 0.03f, 0.03f);
                z -= 0.022f * Bump(a, y, 0f, -0.68f, 0.13f, 0.04f) - 0.028f * _chin * Bump(a, y, 0f, -0.85f, 0.13f, 0.09f);
                return z - (0.008f + 0.02f * Old) * (1f - 0.8f * Young) * Fold(a, y);
            }

            private static float Mouth(float a) { return -0.543f - 0.01f * Exp(-a * a / 0.004f) + 0.36f * a * a; }
            private static float Fold(float a, float y) { return Exp(-Pow((a - 0.165f + (y + 0.34f) * 0.5f) / 0.026f, 2f)) * SmoothStep(-0.6f, -0.5f, y) * SmoothStep(-0.3f, -0.36f, y); } // from the nose past the mouth

            /// <summary>A place on it: round it by this angle, 0 is the nose, and so high. off: so far away from it.</summary>
            public Vector3 At(float angle, float y, float off = 0f)
            {
                (float wide, float middle, float deep) = Ring(y);
                float x = wide * Sin(angle), front = Cos(angle), z = middle + deep * front;
                if (front > 0f) z += Relief(x, Same(y)) * SmoothStep(0f, 0.4f, front);
                Vector3 at = new Vector3(x, y, z);
                return off == 0f ? at : at + off * new Vector3(Sin(angle) / 0.66f, Max(0f, y - 0.3f) / 0.5f, front / 0.85f).Normalized();
            }

            /// <summary>A place on the face, so far to the side.</summary>
            public Vector3 On(float x, float y, float off = 0f) { return At(Asin(Clamp(x / Max(0.01f, Ring(y).Wide), -1f, 1f)), y, off); }

            /// <summary>The place on it in this direction from its middle.</summary>
            public Vector3 Out(Vector3 way, float off)
            {
                float near = 0.3f, far = 1.6f;
                for (int i = 0; i < 11; i++)
                {
                    float half = (near + far) * 0.5f;
                    Vector3 at = Middle + way * half;
                    (float wide, float middle, float deep) = Ring(at.Y);
                    float x = at.X / Max(0.001f, wide), z = (at.Z - middle) / Max(0.001f, deep);
                    if (at.Y < 1f && at.Y > -1f && x * x + z * z < 1f) near = half; else far = half;
                }
                return Middle + way * (near + off);
            }

            public static readonly Vector3 Middle = new Vector3(0f, 0.1f, -0.05f);

            /// <summary>Where the hair begins, at this angle.</summary>
            public float Line(float angle)
            {
                float a = Abs(angle), y = Read(HairAt, HairOn, -a) - (0.07f * Soft + 0.1f * Young) * SmoothStep(0.85f, 0.5f, a) + 0.1f * Soft * Exp(-Pow((a - 0.85f) / 0.2f, 2f));
                return y + (a < 0.8f ? (0.07f + 0.05f * Old) * (1f - Soft) * Exp(-Pow((a - 0.5f) / 0.2f, 2f)) + 0.05f * Old : a < 1.45f ? 0.16f * Soft * Exp(-Pow((a - 1.25f) / 0.12f, 2f)) : 0f);
            }
            private static readonly float[] HairAt = { 0f, -0.45f, -0.75f, -0.95f, -1.1f, -1.25f, -1.4f, -1.5f, -1.75f, -1.95f, -2.15f, -2.6f, -3.1416f };
            private static readonly float[] HairOn = { 0.6f, 0.61f, 0.52f, 0.3f, 0.08f, -0.1f, 0.02f, 0.27f, 0.3f, 0.02f, -0.35f, -0.52f, -0.56f };

            /// <summary>The color of the skin there: redder where the blood is near, darker where little light comes.</summary>
            public Color Tint(Color skin, float x, float y, bool shaved)
            {
                float a = Abs(x); y = Same(y);
                float red = 0.3f * Bump(a, y, 0.38f, -0.24f, 0.17f, 0.14f) + 0.3f * Bump(a, y, 0f, -0.29f, 0.12f, 0.08f) + 0.08f * Bump(a, y, 0f, -0.85f, 0.2f, 0.1f);
                Color c = skin.Lerp(new Color("d0604c"), red * (0.8f + 0.5f * Young));
                float side = Min(1f, a / 0.205f), top = Lerp(-0.478f, -0.53f, Pow(side, 1.7f)) + 0.01f * Exp(-Pow((a - 0.05f) / 0.03f, 2f)), low = Lerp(-0.62f, -0.54f, side * side);
                float lip = a > 0.215f ? 0f : SmoothStep(top + 0.012f, top - 0.008f, y) * SmoothStep(low - 0.014f, low + 0.01f, y);
                c = c.Lerp(new Color("a84a42"), lip * (0.32f + 0.34f * Soft - 0.14f * Young) * (1f - 0.35f * Old));
                if (shaved) c = c.Lerp(new Color("5d5652"), 0.16f * SmoothStep(-0.3f, -0.5f, y) * SmoothStep(0.62f, 0.5f, a) * (1f - lip));
                float dark = 0.2f * Bump(a, y, 0.25f, 0.04f, 0.15f, 0.07f) + 0.1f * Bump(a, y, 0.26f, -0.12f, 0.11f, 0.035f) * (1f + Old) + 0.75f * Bump(a, y, 0.058f, -0.378f, 0.032f, 0.016f) + 0.2f * Bump(a, y, 0f, -0.42f, 0.13f, 0.03f)
                    + 0.16f * Bump(a, y, 0f, -0.665f, 0.12f, 0.03f) + 0.6f * Exp(-Pow((y - Mouth(a)) / 0.012f, 2f)) * SmoothStep(0.225f, 0.17f, a) + (0.05f + 0.1f * Old) * Fold(a, y) + 0.25f * SmoothStep(-0.93f, -1f, y);
                if (Old > 0f) dark += 0.07f * SmoothStep(0.3f, 0.95f, Sin(y * 62f + 2f * Sin(a * 9f))) * SmoothStep(0.24f, 0.34f, y) * SmoothStep(0.66f, 0.55f, y) * SmoothStep(0.5f, 0.3f, a);
                dark = Min(0.85f, dark);
                return new Color(c.R * (1f - dark), c.G * (1f - dark * 1.08f), c.B * (1f - dark * 1.1f));
            }
        }

        private static readonly float[] Angles = Turns(), Heights = Steps();
        private static float[] Turns() // most of them are in the face
        {
            float[] all = new float[67];
            for (int i = 0; i <= 33; i++) { float a = i <= 15 ? i * 0.042f : i <= 26 ? 0.63f + (i - 15) * 0.0855f : 1.5705f + (i - 26) * 0.22444f; all[33 + i] = Min(a, Pi); all[33 - i] = -Min(a, Pi); }
            return all;
        }
        private static float[] Steps()
        {
            float[] face = { 0.35f, 0.3f, 0.25f, 0.21f, 0.17f, 0.13f, 0.09f, 0.05f, 0.02f, -0.01f, -0.04f, -0.07f, -0.1f, -0.14f, -0.18f, -0.22f, -0.255f, -0.285f, -0.31f, -0.33f, -0.35f, -0.365f, -0.38f, -0.395f, -0.42f, -0.45f, -0.47f, -0.485f, -0.5f,
                -0.515f, -0.53f, -0.54f, -0.55f, -0.565f, -0.58f, -0.6f, -0.62f, -0.645f, -0.67f, -0.7f, -0.74f, -0.78f, -0.82f, -0.86f, -0.9f, -0.935f, -0.96f, -0.98f, -0.992f, -1f }, all = new float[face.Length + 9];
            for (int i = 0; i < 9; i++) all[i] = 0.35f + 0.65f * Cos(i / 9f * Pi * 0.5f);
            face.CopyTo(all, 9);
            return all;
        }

        private static readonly Color[] Irises = { new Color("5b3a22"), new Color("3d2a1c"), new Color("6d5a34"), new Color("5d7588"), new Color("4d6a55"), new Color("46566a") };

        /// <summary>Its head with everything on it. far: as one sees it from a distance, with a quarter of the hair.</summary>
        private Model Skulled(Build build, Color skin, Color hair, Hair style, Hat hat, Color hats, bool beard, Color ribbon, bool soft, bool far)
        {
            float h = _size;
            Skull s = new Skull(build, Number, soft);
            Model m = new Model { Is = Made.Skin };
            int step = far ? 2 : 1, rows = (Heights.Length - 1) / step, turns = (Angles.Length - 1) / step;
            bool shaved = !beard && s.Soft < 0.5f;
            m.Net(turns, rows, (u, v) => s.At(Angles[RoundToInt(u * turns) * step], s.High(Heights[RoundToInt(v * rows) * step])) * h,
                (u, v) => { float a = Angles[RoundToInt(u * turns) * step], y = s.High(Heights[RoundToInt(v * rows) * step]); return Cos(a) > 0f ? s.Tint(skin, s.At(a, y).X, y, shaved) : skin; });
            float thick = (build == Build.Child ? 0.44f : build == Build.Stout ? 0.56f : Lerp(0.52f, 0.37f, s.Soft)) * (0.5f + 0.5f * _wide / 0.2f);
            m.Net(20, 8, (u, v) => { float a = u * Tau, r = thick * (1f + 0.2f * Pow(1f - v, 3f) - 0.1f * v); return new Vector3(Sin(a) * r, Lerp(-0.35f, -_lift / h - 0.3f, v), Lerp(-0.17f, -0.34f, v) + Cos(a) * r * 0.96f) * h; },
                (u, v) => skin.Darkened(0.1f + 0.1f * Cos(u * Tau) * SmoothStep(0.5f, 0.1f, v)));
            Color red = skin.Lerp(new Color("c9543f"), 0.22f);
            for (int side = -1; side <= 1; side += 2)
            {
                Ear(m, s, red, side, h);
                Lids(m, s, skin, side, h);
                for (int i = 0; i < 15; i += far ? 3 : 1) // the brows
                {
                    float t = i / 14f, x = Lerp(0.1f, 0.44f, t), y = s.High(0.185f + 0.035f * Sin(t * 2.6f) - 0.03f * t + 0.02f * s.Young - 0.02f * (1f - s.Soft));
                    m.Is = Made.Hair;
                    Vector3[] line = { s.On(side * x, y - 0.014f, 0.006f) * h, s.On(side * (x + 0.04f), y + 0.012f * (1f - t), 0.022f) * h, s.On(side * (x + 0.085f), y + 0.004f - 0.03f * t, 0.01f) * h };
                    m.Lock(hair.Darkened(0.25f), (0.012f + 0.009f * (1f - s.Soft) * (1f - s.Young)) * (far ? 1.6f : 1f) * h, Vector3.Zero, line, 3);
                }
            }
            Haired(m, s, hair, style, hat, h, ribbon, far);
            if (beard) Beard(m, s, hair, h, far);
            m.Is = hat == Hat.Straw ? Made.Guessed : Made.Worn;
            m.Place = new Transform3D(new Basis(Vector3.Right, DegToRad(-7f)) * Basis.FromScale(new Vector3(0.75f, 0.84f, 0.9f)), new Vector3(0f, 0.4f, -0.04f) * h); // no head is round
            Hatted(m, hat, hats, ribbon, h);
            return m;
        }

        private static void Ear(Model m, Skull s, Color red, int side, float h)
        {
            Vector3 at = s.At(side * 1.66f, s.High(-0.1f)), up = new Vector3(0f, 0.98f, -0.2f), back = new Vector3(side * 0.42f, -0.18f, -0.88f).Normalized(), outwards = new Vector3(side * 0.9f, 0f, 0.42f).Normalized();
            m.Net(22, 9, (u, v) =>
            {
                float t = u * Tau, far = v < 0.7f ? v / 0.7f : 1f - 0.45f * (v - 0.7f) / 0.3f, y = Sin(t), z = Cos(t), rim = SmoothStep(-0.75f, 0.1f, y + 0.4f * z); // the rim runs out into the lobe
                float high = v < 0.7f ? 0.045f * rim * Exp(-Pow((far - 0.88f) / 0.1f, 2f)) + 0.034f * Exp(-Pow((far - 0.56f) / 0.1f, 2f)) * Max(0f, z * 0.8f + y * 0.4f) - 0.05f * (1f - far) + 0.03f * Max(0f, -y - 0.6f) * far : -0.13f * (v - 0.7f) / 0.3f;
                return (at + up * (y * far * (y > 0f ? 0.22f : 0.25f) - 0.05f * (1f - far)) + back * (z * far * (z > 0f ? 0.17f * (1f + 0.3f * y) : 0.075f) + 0.03f) + outwards * (high + 0.04f)) * h;
            }, (u, v) => red.Darkened(v < 0.4f ? 0.5f - 1.05f * v : v < 0.55f ? 0.14f * SmoothStep(0.55f, 0.4f, v) + 0.05f : 0.05f));
        }

        private static Vector3 EyeAt(Skull s, int side) { Vector3 on = s.On(side * 0.27f, s.Eye); return new Vector3(on.X, s.Eye, on.Z - 0.02f); }
        private static float Ball(Skull s) { return 0.122f + 0.014f * s.Soft + 0.014f * s.Young; }

        private static void Lids(Model m, Skull s, Color skin, int side, float h)
        {
            Vector3 at = EyeAt(s, side); float r = Ball(s);
            Vector3 On(float round, float high, float far) { return (at + new Vector3(side * Sin(round) * Cos(high), Sin(high), Cos(round) * Cos(high)) * far) * h; }
            m.Net(12, 8, (u, v) => On(Lerp(-1.3f, 1.3f, u), Lerp(-1.2f, 1.2f, v), r * 0.95f), (u, v) => skin.Darkened(0.12f), at * h); // what is seen of a closed eye
            for (int up = -1; up <= 1; up += 2)
                m.Net(14, 5, (u, v) =>
                {
                    float x = Lerp(-1.25f, 1.25f, u), open = Pow(Max(0f, Cos(x * 1.26f)), 0.75f), edge = up > 0 ? (0.33f + 0.05f * s.Young - 0.05f * s.Old) * open - 0.03f * x - 0.05f : (-0.27f - 0.06f * s.Young) * open - 0.03f * x - 0.05f;
                    return On(x, Lerp(edge, up * 1.35f, Pow(v, 1.3f)), r * (v == 0f ? 1.02f : 1.13f - 0.05f * v));
                }, (u, v) => v == 0f ? (up > 0 ? new Color("2e211c") : skin.Lerp(new Color("7a4038"), 0.45f)) : skin.Lerp(new Color("b0604e"), up > 0 ? 0.14f : 0.2f).Darkened(up > 0 && v < 0.3f ? 0.22f : 0.08f), at * h);
        }

        /// <summary>Both eyes, as they stand in the head.</summary>
        private Model Balls(Skull s, float h)
        {
            Model m = new Model { Is = Made.Eye };
            Color iris = Irises[(int)(Model.Part(Number, 79) * Irises.Length)];
            for (int side = -1; side <= 1; side += 2)
            {
                Vector3 at = EyeAt(s, side) - new Vector3(0f, s.Eye, 0f); float r = Ball(s);
                m.Net(18, 9, (u, v) => { float a = u * Tau, t = new[] { 0f, 0.13f, 0.2f, 0.24f, 0.36f, 0.5f, 0.56f, 0.8f, 1.1f, 1.5f }[RoundToInt(v * 9f)]; return (at + new Vector3(Cos(a) * Sin(t), Sin(a) * Sin(t), Cos(t) * (t < 0.5f ? 1.03f : 1f)) * r) * h; },
                    (u, v) => { int i = RoundToInt(v * 9f); return i < 3 ? new Color("0b0908") : i < 5 ? iris.Lerp(iris.Lightened(0.25f), 0.5f + 0.5f * Sin(u * 60f)) : i == 5 ? iris.Darkened(0.55f) : new Color("c9c0b8").Lerp(new Color("a87c6e"), i > 7 ? 0.6f : 0.12f); });
            }
            return m;
        }

        private void Haired(Model m, Skull s, Color hair, Hair style, Hat hat, float h, Color ribbon, bool far)
        {
            bool bald = style == Hair.Bald, tied = style == Hair.Bun || style == Hair.Braids, falls = style == Hair.Long;
            float thick = tied ? 0.05f : falls ? 0.09f : 0.055f + 0.04f * Model.Part(Number, 80), from = bald ? 0.36f : 1f, part = (Model.Part(Number, 81) < 0.5f ? -1f : 1f) * (tied || falls ? 0.02f : 0.24f);
            if (hat != Hat.None) thick = Min(thick, 0.05f);
            m.Is = Made.Hair;
            m.Net(54, 11, (u, v) =>
            {
                float a = Lerp(-Pi, Pi, u), low = s.Line(a), y = from == 1f ? low + (1f - low) * Cos(v * Pi * 0.5f) : Lerp(Max(from, low), low, v);
                return s.At(a, y, thick * (1f - Pow(v, 5f)) * (from == 1f ? 1f : Min(1f, v * 4f)) - 0.014f * (from == 1f ? Pow(v, 5f) : 1f)) * h;
            }, (u, v) => hair.Darkened(0.3f), null, new Vector2(4.4f * h, 1.3f * h));

            Vector3[] line = new Vector3[11];
            int many = (bald ? 130 : hat != Hat.None ? 230 : 480) / (far ? 4 : 1), seed = 200;
            Vector3 crown = new Vector3(0.08f * Sign(part), 0.9f, -0.42f).Normalized(), middle = Skull.Middle * h;
            for (int k = 0; k < many; k++)
            {
                float Any() { return Model.Part(Number, seed++); }
                float a = (2f * Any() - 1f) * Pi, low = s.Line(a), top = bald ? 0.34f : hat != Hat.None ? Max(low, 0.34f) : 0.985f, y = Lerp(low + 0.03f, top, Sqrt(Any()));
                if (y > top) continue;
                float side = Any() < 0.5f ? -1f : 1f, lift = thick + 0.02f + 0.03f * Any(), step = (falls ? 0.24f : tied ? 0.2f : 0.15f) * (0.8f + 0.4f * Any());
                Vector3 at = (s.At(a, y) - Skull.Middle).Normalized();
                int count = 0, most = falls ? 11 : tied ? 9 : 4 + (int)(2f * Any());
                Vector3 gathers = style == Hair.Bun ? new Vector3(0f, 0.32f, -1f).Normalized() : new Vector3(0.78f * (at.X == 0f ? side : Sign(at.X)), -0.42f, -0.42f).Normalized();
                bool hangs = false;
                Vector3 last = Vector3.Zero;
                while (count < most)
                {
                    Vector3 now = hangs ? last + new Vector3(0.02f * Sin(k * 1.7f + count), -0.24f, last.Z > 0.1f ? -0.03f : 0.015f) : s.Out(at, lift);
                    line[count++] = now * h; last = now;
                    if (hangs) continue;
                    Vector3 way;
                    if (tied) { if (at.Dot(gathers) > 0.985f) break; way = (gathers - at).Normalized() + new Vector3(Sign(at.X - part * 0.2f) * 0.5f * Max(0f, at.Y), 0f, 0f); }
                    else if (falls) way = new Vector3(Sign(at.X - part) * 0.9f, -0.8f, -0.25f);
                    else way = (at - crown).Normalized() + new Vector3(-Sign(part) * Sign(part * at.X < part * part ? 1f : -1f) * 0.9f * Max(0f, at.Z) * Max(0f, at.Y), -0.15f, 0f);
                    at = (at + (way - at * way.Dot(at)).Normalized() * step).Normalized();
                    Vector3 next = s.Out(at, 0f); float round = Atan2(next.X, next.Z);
                    if (falls && next.Y < -0.05f) { if (Abs(round) < 1f) break; hangs = true; }
                    else if (!falls && next.Y < s.Line(round) - (Abs(round) < 0.8f ? 0.1f : 0.03f)) break;
                }
                if (count < 3) continue;
                float tone = Any();
                m.Lock(tone < 0.5f ? hair.Darkened(0.32f * (0.5f - tone) * 2f) : hair.Lightened(0.12f * (tone - 0.5f) * 2f), (0.024f + 0.026f * Any()) * (far ? 2.2f : 1f) * h, hangs ? new Vector3(0f, line[count / 2].Y, -0.1f * h) : middle, line, count);
            }
            if (style == Hair.Bun)
                for (int k = 0; k < 26; k++) // wound round and round
                {
                    float a = k * 2.4f, tilt = 1.1f * Sin(k * 1.9f);
                    for (int i = 0; i < 7; i++) { float t = a + i * 0.45f; Vector3 on = new Vector3(Cos(t) * Cos(tilt), Sin(t) * Cos(tilt), -Sin(tilt) * 0.75f); line[i] = (new Vector3(0f, 0.36f, -1.06f) + on * 0.27f) * h; }
                    m.Lock(hair.Darkened(0.25f * Model.Part(Number, 90 + k)), 0.075f * h, new Vector3(0f, 0.36f, -1.06f) * h, line, 7);
                }
            if (style != Hair.Braids) return;
            for (int side = -1; side <= 1; side += 2)
            {
                Vector3 Along(float t) { return new Vector3(side * (0.66f + 0.1f * t), -0.3f - 1.5f * t, -0.36f + 0.5f * t) * h; }
                for (int i = 0; i < 13; i++)
                {
                    float t = i / 12f, big = Lerp(0.125f, 0.085f, t) * h;
                    m.Pebble(hair.Darkened(0.12f * (i % 2)), Along(t) + new Vector3(0.3f, 0f, 0.4f) * big * (i % 2 == 0 ? 1f : -1f), new Vector3(0.8f, 1.15f, 0.8f) * big, 0f, 0, 1);
                }
                m.Is = Made.Cloth; m.Pebble(ribbon.Lightened(0.1f), Along(1.05f), new Vector3(0.1f, 0.05f, 0.1f) * h, 0f, 0, 1); m.Is = Made.Hair;
                m.Pebble(hair, Along(1.14f), new Vector3(0.07f, 0.13f, 0.07f) * h, 0f, 0, 1);
            }
        }

        private void Beard(Model m, Skull s, Color hair, float h, bool far)
        {
            int seed = 2600;
            float Any() { return Model.Part(Number, seed++); }
            m.Is = Made.Hair;
            m.Net(28, 9, (u, v) => // what is under the strands
            {
                float a = Lerp(-1.32f, 1.32f, u), top = Lerp(-0.66f, 0f, Pow(Abs(a) / 1.32f, 1.5f)), y = Lerp(top, -0.96f, Min(1f, v * 1.25f));
                return (s.At(a, s.High(y), 0.07f * Sin(Min(1f, v * 1.25f) * 1.7f) * Cos(a * 1.1f) - (v == 0f ? 0.015f : 0f)) + Vector3.Down * 0.22f * Max(0f, v - 0.8f) * 5f * Cos(a)) * h;
            }, (u, v) => hair.Darkened(0.3f), Vector3.Zero, new Vector2(1.6f * h, 1f * h));
            Vector3[] line = new Vector3[5];
            for (int k = 0; k < (far ? 100 : 400); k++)
            {
                float a = (2f * Any() - 1f) * 1.3f, top = Lerp(-0.64f, 0f, Pow(Abs(a) / 1.32f, 1.5f)), y = Lerp(top, -0.94f, Any() * Any()), ahead = Cos(a * 0.9f), much = 0.34f + 0.2f * Any();
                Vector3 at = s.At(a, s.High(y), 0.03f), tip = new Vector3(at.X * 0.62f, at.Y - much * (0.45f + 0.75f * ahead), at.Z * (0.82f + 0.1f * ahead) + 0.05f), bulge = at.Lerp(tip, 0.45f) + new Vector3(at.X * 0.25f, 0.02f, 0.14f * ahead);
                for (int i = 0; i < 5; i++) { float t = i / 4f; line[i] = at.Lerp(bulge, t).Lerp(bulge.Lerp(tip, t), t) * h; }
                float tone = Any();
                m.Lock(tone < 0.5f ? hair.Darkened(0.4f * (0.5f - tone)) : hair.Lightened(0.2f * (tone - 0.5f)), (0.018f + 0.016f * Any()) * (far ? 2.2f : 1f) * h, new Vector3(0f, -0.5f, 0.1f) * h, line, 5);
            }
            for (int k = 0; k < 64; k++) // and the moustache
            {
                float side = k % 2 == 0 ? 1f : -1f, x = 0.015f + 0.17f * Any(), y = s.High(-0.445f - 0.04f * Any());
                line[0] = s.On(side * x, y, 0.015f) * h; line[1] = s.On(side * (x + 0.05f), y - 0.035f, 0.055f) * h; line[2] = s.On(side * (x + 0.1f), y - 0.1f, 0.05f) * h; line[3] = s.On(side * (x + 0.13f), y - 0.19f, 0.045f) * h;
                m.Lock(hair.Darkened(0.2f * Any()), 0.018f * h, Vector3.Zero, line, 4);
            }
        }

        /// <summary>Somebody of flesh and blood on the same joints. Gives the parts of the left and of the right side: thigh, shin, shoe, upper arm, forearm.</summary>
        private Mesh[][] Born(Build build, Color skin, Color hair, Hair style, Hat hat, Color hats, bool beard, Color coat, Color leg, Color? scarf, Color? skirt)
        {
            if (skin.V > 0.8f) skin = skin.Lerp(new Color("c58a68"), 0.35f); // nobody is as pale as a drawing
            bool hers = skirt != null || style != Hair.Short && style != Hair.Bald; // a finer face
            float t = _torso, h = _size, girth = _wide / 0.2f, arm = t * 0.98f, big = t / 0.54f, soft = skirt != null ? 0.9f : 1f;
            Part(Coat(build, coat, leg, scarf, skirt), Vector3.Zero, _body);
            _body.AddChild(_neck);
            _neck.Position = new Vector3(0f, t * 0.98f, build == Build.Old ? 0.03f : 0f);
            if (skirt != null) _shoulder = 0.79f;
            for (int i = 0; i < 2; i++)
            {
                MeshInstance3D head = Part(Skulled(build, skin, hair, style, hat, hats, beard, coat, hers, i == 1), Vector3.Up * _lift, _neck);
                if (i == 0) head.VisibilityRangeEnd = 12f; else head.VisibilityRangeBegin = 12f;
            }
            Skull s = new Skull(build, Number, hers);
            _eyes = Part(Balls(s, h), new Vector3(0f, _lift + s.Eye * h, 0f), _neck);
            Model mouth = new Model { Is = Made.Skin };
            mouth.Pebble(new Color("4a1f1c"), Vector3.Zero, new Vector3(0.13f, 0.06f, 0.035f) * h, 0f, 0, 2);
            _mouth = Part(mouth, Vector3.Up * _lift + s.On(0f, s.High(-0.545f), -0.012f) * h, _neck);

            float a = Legs * 0.48f, b = Legs * 0.44f;
            Model thigh = new Model { Is = Made.Worn }, shin = new Model { Is = Made.Worn }, upper = new Model { Is = Made.Worn };
            Limb(thigh, skirt ?? leg, a, 0.083f * girth, 0.061f * girth, 1.06f, 0.02f, 0.03f, 1f);
            if (skirt == null) Limb(shin, leg, b, 0.061f * girth, 0.054f * girth, 1.08f, 0.03f, 0.05f, 2f, 0.3f);
            else Limb(shin, leg, b, 0.052f * girth, 0.034f * girth, 1.08f, 0f, 0f, 2f);
            Limb(upper, coat, arm * 0.46f, 0.06f * girth * soft, 0.049f * girth * soft, 1.1f, 0.02f, 0.045f, 3f);
            Mesh[][] all = new Mesh[2][];
            _sole = big * Sqrt(girth / Max(0.5f, big)) * soft;
            Mesh up = upper.Mesh(), high = thigh.Mesh(), low = shin.Mesh();
            for (int i = 0; i < 2; i++)
            {
                int side = i == 0 ? 1 : -1;
                Model lower = new Model { Is = Made.Worn };
                Limb(lower, coat, arm * 0.395f, 0.05f * girth * soft, 0.039f * Sqrt(girth) * soft, 1.05f, 0.04f, 0.035f, 4f + side, 0.15f);
                all[i] = new[] { high, low, Shoe(side, _sole), up, lower.Mesh() };
            }
            for (int i = 0; i < 2; i++)
            {
                _palm[i] = new MeshInstance3D { Position = Vector3.Down * arm * 0.405f };
                _flesh = skin; _wrist = big * soft * Lerp(1f, girth, 0.3f);
                Bends(i, i == 1 && _holds != Holds.Nothing ? 1 : 0);
            }
            return all;
        }

        /// <summary>How wide it is, how much it stoops, how large its head is, and how high that stands over its shoulders.</summary>
        private static (float, float, float, float) Grows(Build build, int number)
        {
            (float wide, float stoop, float size, float neck) = build switch { Build.Child => (0.155f, 0f, 0.097f, 0.035f), Build.Old => (0.195f, 0.2f, 0.106f, 0.055f), Build.Stout => (0.24f, -0.03f, 0.112f, 0.04f), _ => (0.2f, 0.02f, 0.111f, 0.062f) };
            size *= 0.97f + 0.06f * Model.Part(number, 69);
            return (wide, stoop, size, neck + size);
        }

        private Vector3 Trunk(float a, float y, float off, float[][] cut)
        {
            float s = Sin(a), c = Cos(a), w = _wide, seed = 6f * Model.Part(Number, 91), x = Sign(s) * Pow(Abs(s), 0.88f), z = Sign(c) * Pow(Abs(c), 0.88f);
            float fold = (0.45f * Sin(a * 5f + 9f * y + seed) + 0.35f * Sin(-a * 7f + 13f * y + 2f * seed) + 0.35f * Sin(a * 3f - 21f * y + 3f * seed)) * (0.0022f + 0.0065f * Exp(-Pow((y - 0.24f) / 0.3f, 2f)));
            return new Vector3(x * Skull.Read(cut[0], cut[1], y) * w + s * (off + fold), y * _torso, z * Skull.Read(cut[0], cut[c > 0f ? 2 : 3], y) * w + c * (off + fold));
        }

        private Model Coat(Build build, Color coat, Color leg, Color? scarf, Color? skirt)
        {
            bool child = build == Build.Child, open = skirt == null && !child;
            float t = _torso, w = _wide, hem = Legs * (child ? 0.26f : 0.25f), belly = build == Build.Stout ? 0.26f : child ? 0.1f : 0f, slim = skirt != null ? 0.1f : 0f, seed = 6f * Model.Part(Number, 92);
            float[][] cut = {
                new[] { 1.04f, 0.985f, 0.935f, 0.85f, 0.72f, 0.55f, 0.36f, 0.16f, 0f },
                new[] { 0.33f, 0.53f - slim * 0.9f, 0.84f - slim * 1.1f, 0.99f - slim * 0.8f, 0.93f - slim * 0.5f, 0.86f + belly * 0.4f - slim * 0.6f, 0.81f + belly * 0.8f - slim, 0.84f + belly * 0.8f, 0.9f + belly * 0.5f },
                new[] { 0.3f, 0.37f, 0.46f, 0.58f, 0.66f + slim, 0.65f + belly * 0.8f + slim * 0.3f, 0.6f + belly * 1.5f, 0.6f + belly * 1.3f, 0.6f + belly * 0.7f },
                new[] { 0.34f, 0.44f, 0.54f, 0.61f, 0.63f, 0.58f, 0.55f + belly * 0.2f, 0.62f + belly * 0.2f, 0.68f + belly * 0.2f } };
            float Edge(float y) { return open ? y > 0.74f ? 0.03f + 0.95f * Pow((y - 0.74f) / 0.3f, 1.2f) : 0.03f : 0.02f; } // how far the coat is open there, as an angle
            Model m = new Model { Is = Made.Worn };
            Color lining = coat.Darkened(0.35f);
            m.Net(58, 26, (u, v) =>
            {
                float y = Lerp(1.04f, -0.02f, v), from = Edge(y), a = Lerp(from, Tau - from + 0.14f * SmoothStep(open ? 0.76f : 1.1f, open ? 0.71f : 1.05f, y), u); // one side lies under the other, or one would look through between them
                return Trunk(a, y, (u == 0f || u == 1f ? -0.014f : 0f) + (u < 0.06f ? 0.005f : 0f) - (skirt != null ? 0.03f * SmoothStep(0.36f, 0.24f, y) : 0f), cut);
            }, (u, v) => u == 0f || u == 1f ? lining : coat, new Vector3(0f, t * 0.5f, 0f));
            m.Is = Made.Worn;
            if (open)
            {
                Color shirt = new Color("c8c1b3").Lerp(coat.Lightened(0.4f), 0.35f * Model.Part(Number, 93));
                m.Net(20, 10, (u, v) => Trunk(Lerp(-1.25f, 1.25f, u), Lerp(1.045f, 0.68f, v), -0.012f, cut), (u, v) => shirt, new Vector3(0f, t * 0.6f, -0.1f));
                m.Net(26, 6, (u, v) => // its collar, up on the inside and down on the outside
                {
                    float a = Lerp(0.16f, Tau - 0.16f, u), r = w * 0.335f + (v < 0.5f ? -0.003f : 0.002f), high = v < 0.5f ? Lerp(1.02f, 1.095f, v * 2f) : Lerp(1.095f, 0.985f, v * 2f - 1f);
                    return new Vector3(Sin(a) * r, t * high - 0.012f * SmoothStep(1f, 0f, Abs(Sin(a * 0.5f)) * 3f), Cos(a) * r * 0.97f);
                }, (u, v) => shirt, new Vector3(0f, t, 0f));
                for (int side = -1; side <= 1; side += 2) // the lapels
                    m.Net(4, 10, (u, v) => { float y = Lerp(1.0f, 0.72f, v), from = Edge(y), wide = 0.52f * Pow(Max(0f, Sin(Pi * Lerp(0.3f, 1f, v))), 0.7f); return Trunk(side * (from + u * wide), y, u == 0f || u == 1f ? 0f : 0.009f, cut); }, (u, v) => coat.Darkened(0.08f), new Vector3(0f, t * 0.8f, -0.05f));
            }
            float gap = open ? 0.62f : 0.2f;
            m.Net(34, 7, (u, v) => // a collar that lies over
            {
                float a = Lerp(gap, Tau - gap, u), point = 0.03f * SmoothStep(0.16f, 0f, Min(u, 1f - u)), fold = Min(1f, v / 0.35f), falls = Max(0f, (v - 0.35f) / 0.65f) * (open ? 1f : 0.7f), r = w * (0.345f + 0.05f * falls) + 0.013f * Sin(falls * 1.9f) + point * falls;
                return new Vector3(Sin(a) * r * (1f + 0.14f * falls), t * (1.0f + 0.075f * fold) - (0.046f + point) * falls, Cos(a) * r - 0.01f);
            }, (u, v) => coat.Darkened(0.05f), new Vector3(0f, t * 1.0f, 0f));
            m.Is = Made.Paint;
            for (int i = 0; i < (child ? 3 : 4); i++) { Vector3 on = Trunk(0.045f, 0.66f - 0.17f * i, 0.006f, cut); m.Pebble(coat.Lightened(0.35f).Lerp(new Color("6a5138"), 0.6f), on, new Vector3(0.0105f, 0.0105f, 0.005f), 0f, 0, 1); }
            m.Is = Made.Worn;
            m.Pebble(skirt ?? leg, new Vector3(0f, -0.015f, -0.004f), new Vector3(w * 0.86f, Legs * 0.15f, w * 0.6f * (1f + belly * 0.5f)), 0f, 0, 2); // what carries the trousers
            if (skirt == null) // below the hips it hangs straight down when somebody leans, or the legs would come through it
            {
                Model hangs = new Model { Is = Made.Worn };
                hangs.Net(58, 9, (u, v) =>
                {
                    float deep = Min(1f, v / 0.9f), y = 0.05f - (hem / t + 0.05f) * deep, gone = Max(0f, -y * t / hem), from = 0.03f + 0.12f * gone * gone, a = Lerp(from, Tau - from, u);
                    float out_ = 0.004f + 0.03f * gone + 0.009f * gone * Sin(a * 8f + seed + 2f * Sin(a * 3f)) + (u < 0.06f ? 0.005f : 0f) - (u == 0f || u == 1f || v == 1f ? 0.014f : 0f);
                    Vector3 on = Trunk(a, Max(0f, y), out_, cut);
                    return new Vector3(on.X, y * t + (v == 1f ? 0.004f : 0f), on.Z);
                }, (u, v) => u == 0f || u == 1f || v == 1f ? lining : coat, new Vector3(0f, -hem * 0.5f, 0f));
                _tails = Part(hangs, Vector3.Zero, _body);
            }
            if (skirt is Color cloth)
            {
                float flat = _flat, waist = Skull.Read(cut[0], cut[1], 0.3f) + 0.02f;
                Model hangs = new Model { Is = Made.Worn };
                hangs.Net(84, 15, (u, v) =>
                {
                    float deep = Min(1f, v / 0.94f), y = Lerp(0.3f * t, -0.66f * Legs, deep), a = u * Tau, r = y > -0.12f * Legs ? Lerp(1.22f, waist, Pow(Max(0f, (y + 0.12f * Legs) / (0.3f * t + 0.12f * Legs)), 0.8f)) : Lerp(1.22f, 1.6f, (-0.12f * Legs - y) / (0.54f * Legs));
                    float fold = (0.5f * Sin(a * 11f + seed + 1.3f * Sin(a * 2f)) + 0.35f * Sin(a * 19f + 2f * seed) + 0.2f * Sin(a * 5f - 4f * deep)) * (0.015f + 0.085f * deep * deep);
                    r *= w * (1f + fold) * (v == 1f ? 0.95f : 1f);
                    return new Vector3(Sin(a) * r, y + 0.008f * Sin(a * 11f + seed) * deep, Cos(a) * r * Lerp(0.72f, flat, Min(1f, deep * 2f)));
                }, (u, v) => v == 1f ? cloth.Darkened(0.4f) : cloth);
                _skirt = Part(hangs, Vector3.Zero, _body);
            }
            if (scarf is Color wool)
            {
                for (int k = 0; k < 2; k++)
                {
                    Vector3[] round = new Vector3[9];
                    for (int i = 0; i < 9; i++) round[i] = new Vector3(Sin(Tau * i / 8f) * w * (0.44f - 0.03f * k), t * (1.02f + 0.06f * k) + 0.012f * Sin(i * 1.7f + k * 2f), Cos(Tau * i / 8f) * w * (0.46f - 0.03f * k));
                    m.Tube(wool, 0.026f, 0.028f, round);
                }
                m.Net(8, 12, (u, v) => { float a = u * Tau, y = Lerp(1.03f, 0.42f, v); Vector3 on = Trunk(0.42f + 0.05f * Sin(v * 5f), Min(0.9f, y), 0.016f, cut); return new Vector3(on.X + Cos(a) * 0.036f * (1f - 0.2f * Sin(v * 3f)), y * t, on.Z + Sin(a) * 0.011f); }, (u, v) => v > 0.92f ? wool.Lightened(0.25f) : wool);
            }
            return m;
        }

        /// <summary>A sleeve or the leg of trousers from its joint down, round at both ends, with folds where it bends.</summary>
        private static void Limb(Model m, Color color, float length, float from, float to, float deep, float first, float last, float seed, float end = 0.9f)
        {
            m.Net(18, 22, (u, v) =>
            {
                float a = u * Tau, top = from * 0.92f, low = to * end, y = Lerp(top, -length - low, v), over = y > 0f ? y / top : y < -length ? (-length - y) / low : 0f, part = Clamp(-y / length, 0f, 1f);
                float much = first * Exp(-part * 5f) + last * Exp(-(1f - part) * 5f) + 0.008f, r = Lerp(from, to, part) * Sqrt(Max(0f, 1f - over * over));
                r *= 1f + much * (Sin(y * 110f + 3f * Sin(a + seed) + seed) + 0.6f * Sin(a * 3f + y * 40f + seed * 2f));
                return new Vector3(Sin(a) * r, y, Cos(a) * r * deep);
            }, (u, v) => color);
        }

        private float _sole = 1f; // how large its shoes are
        private readonly float[] _push = new float[2], _slope = new float[2];
        private readonly Vector3[] _stood = new Vector3[2];

        /// <summary>A shoe rolls over its tip when it leaves and over its heel when it lands, and lies on a slope as the slope does: so it never sinks in. Gives back where its ankle goes for that.</summary>
        private Vector3 Rolls(int i, float fast, ref float heel)
        {
            Foot foot = Feet[i];
            Vector3 ahead = new Basis(Vector3.Up, Yaw) * Vector3.Back;
            if (foot.Part >= 1f) heel = 0.9f * (0.35f + 0.65f * fast) * (_push[i] = Min(1f, Speed / 0.01f) * Max(0f, _way.Dot(ahead)) * (1f - _sit) * SmoothStep(0.1f, 0.55f, -foot.Ahead / Legs)); // the body has gone on
            else if (heel > 0f) heel *= _push[i];
            if (_stood[i] != foot.At)
            {
                float before = Under(foot.At + ahead * 0.1f), behind = Under(foot.At - ahead * 0.1f);
                _slope[i] = Abs(before + behind - 2f * Under(foot.At)) > 0.02f ? 0f : Atan2(before - behind, 0.2f); // the edge of a step is no slope
                _stood[i] = foot.At;
            }
            float over = heel > 0f ? 0.172f * _sole + 0.0035f : -0.068f * _sole - 0.0035f, s = Sin(heel), c = 1f - Cos(heel);
            heel -= _slope[i];
            return new Vector3(0f, over * s - 0.043f * c, 0.043f * s + over * c);
        }

        private static Mesh Shoe(int side, float big)
        {
            Model m = new Model { Is = Made.Worn };
            float[] at = { 0f, -0.06f, -0.14f, -0.28f, -0.45f, -0.6f, -0.74f, -0.88f, -0.96f, -1f }, wide = { 0f, 0.025f, 0.032f, 0.034f, 0.033f, 0.041f, 0.045f, 0.038f, 0.024f, 0f }, top = { -0.01f, 0.045f, 0.062f, 0.064f, 0.05f, 0.03f, 0.014f, 0.003f, -0.01f, -0.025f };
            Vector3 On(float u, float v, float more, bool sole)
            {
                float a = u * Tau, w = Skull.Read(at, wide, -v) + more, up = Cos(a), x = Sign(Sin(a)) * Pow(Abs(Sin(a)), 0.7f), low = -0.043f;
                float y = sole ? (up > 0f ? -0.026f : low) : up > 0f ? Lerp(-0.03f, Skull.Read(at, top, -v), Pow(up, 0.75f)) : -0.03f;
                return new Vector3((x * (v == 0f || v == 1f ? 0f : w) + side * 0.008f * Sin(v * Pi)) * big, (y + 0.043f) * big - 0.043f, (Lerp(-0.068f, 0.172f, v) + (v < 0.5f ? -more : more)) * big);
            }
            m.Net(18, 18, (u, v) => On(u, v, 0f, false), (u, v) => Leather);
            m.Net(18, 18, (u, v) => On(u, v, 0.0035f, true), (u, v) => Leather.Darkened(0.55f));
            return m.Mesh();
        }

        private Color _flesh;
        private float _wrist; // how large its hands are
        private readonly Mesh[] _fingers = new Mesh[6];

        /// <summary>This hand hangs loosely (0), is closed (1), or points (2). Each of them is made when it is wanted for the first time.</summary>
        private void Bends(int i, int how) { ((MeshInstance3D)_palm[i]).Mesh = _fingers[3 * i + how] ??= Fingers(_flesh, i == 0 ? 1 : -1, how, _wrist); }

        /// <summary>The middle of a closed hand, where what it holds goes through.</summary>
        private Vector3 Grip(int i) { return _palm[i].Transform * (new Vector3(i == 0 ? -0.019f : 0.019f, -0.083f, 0.012f) * _wrist); }

        /// <summary>A hand from the wrist down, the thumb to the front.</summary>
        private static Mesh Fingers(Color skin, int side, int how, float big)
        {
            Model m = new Model { Is = Made.Skin };
            Color tips = skin.Lerp(new Color("d0604c"), 0.16f), nail = skin.Lerp(new Color("f2d8cc"), 0.5f);
            m.Net(16, 10, (u, v) =>
            {
                float a = u * Tau, y = Lerp(0.05f, -0.096f, v), part = Clamp(-y / 0.096f, 0f, 1f), over = y < -0.082f ? (-0.082f - y) / 0.014f : 0f, end = Sqrt(Max(0f, 1f - over * over));
                float wide = Lerp(0.025f, 0.041f, SmoothStep(0f, 0.55f, part)) * end, thick = Lerp(0.0185f, 0.0125f, part) * end, z = Cos(a), x = Sin(a);
                float heel = x * side < 0f ? 0.006f * Bump(z, part, 0.55f, 0.35f, 0.5f, 0.3f) + 0.004f * Bump(z, part, -0.6f, 0.4f, 0.4f, 0.4f) : 0f; // the ball of the thumb
                return new Vector3(Sign(x) * Pow(Abs(x), 0.8f) * (thick + heel), y, Sign(z) * Pow(Abs(z), 0.8f) * wide) * big;
            }, (u, v) => skin);
            float[] starts = { -0.084f, -0.09f, -0.087f, -0.078f }, far = { 0.068f, 0.077f, 0.071f, 0.055f }, thick_ = { 0.0084f, 0.0087f, 0.0082f, 0.0071f };
            for (int f = 0; f < 5; f++)
            {
                bool thumb = f == 4, closed = how == 1 || how == 2 && f > 0;
                Vector3[] line = new Vector3[4];
                float bend = 0f, aside = thumb ? 0f : (1.5f - f) * 0.045f;
                line[0] = (thumb ? new Vector3(-side * 0.006f, -0.03f, 0.03f) : new Vector3(0f, starts[f], 0.0295f - 0.0197f * f)) * big;
                for (int k = 1; k < 4; k++)
                {
                    float[] share = { 0.44f, 0.31f, 0.25f };
                    if (thumb)
                    {
                        Vector3 way = closed ? (k == 1 ? new Vector3(-side * 0.55f, -0.75f, 0.2f) : new Vector3(-side * 0.85f, -0.35f, -0.55f)) : new Vector3(-side * (0.28f + 0.1f * k), -0.86f, 0.62f - 0.25f * k);
                        line[k] = line[k - 1] + way.Normalized() * (k == 1 ? 0.034f : 0.023f) * big;
                        continue;
                    }
                    bend += closed ? (k == 1 ? 1.25f : 1.35f) : 0.16f + 0.06f * f + 0.05f * k;
                    line[k] = line[k - 1] + new Vector3(-side * Sin(bend), -Cos(bend), aside * (closed ? 0.2f : 1f)) * far[f] * share[k - 1] * big;
                }
                float r = thumb ? 0.0102f : thick_[f];
                m.Tube(tips, r * 1.08f * big, r * 0.8f * big, line);
                Vector3 end = (line[3] - line[2]).Normalized(), back = new Vector3(side, 0f, thumb ? 0.5f : 0f);
                back = (back - end * back.Dot(end)).Normalized();
                m.Place = new Transform3D(new Basis(end.Cross(back), end, back), line[3] + (back * r * 0.62f + end * r * 0.15f) * big);
                m.Pebble(nail, Vector3.Zero, new Vector3(r * 0.58f, r * 0.85f, r * 0.24f) * big, 0f, 0, 1);
                m.Place = Transform3D.Identity;
            }
            return m.Mesh();
        }

        /// <summary>How its hands are turned: the back to the front when it walks, the palm to the front when it waves.</summary>
        private void Palms()
        {
            for (int i = 0; i < 2; i++)
            {
                float side = i == 0 ? 1f : -1f, to = -0.45f * side;
                if (i == 1 && _holds != Holds.Nothing) to = _holds == Holds.Stick ? 0f : -1.45f * side;
                else if (_does > 0.01f)
                    to = Lerp(to, (_shows == "waves" && i == Shown ? 1.45f : _shows == "glad" ? 0.9f : _shows == "startled" ? 1.3f : _shows == "gives" && i == Empty ? 1.5f : _shows == "angry" ? -1.2f : -0.45f) * side, _does);
                else to += 0.5f * side * Clamp(-_elbow[i].Rotation.X - 0.4f, 0f, 1f); // what it says with its hands it says with open ones
                _palm[i].Rotation = new Vector3(0f, to, 0f);
                bool points = _shows == "points" && _does > 0.5f && i == Pointing;
                Bends(i, i == 1 && _holds != Holds.Nothing || _fist != null && i == (_shows == "points" ? Pointing : Shown) ? 1 : points ? 2 : 0);
            }
        }
    }
}
