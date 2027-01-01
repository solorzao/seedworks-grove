// Dials on a thing in three dimensions, and the names of those who walk there. One line in Begin, and one in Live that says what it shows:
//   _steam = _space.Gauge(new Vector3(0.2f, 1.6f, 0.4f), 0.14f, under: _engine, from: 0.3f, to: 0.8f);     _steam.Shows = g.Steam / 1000f;     a needle from 0 to 1
//   _heat = _space.Thermometer(at, 0.9f);     _heat.Shows = g.Heat / 1000f;     its column from 0 to 1     _clock = _space.Clock(at, 0.5f);     _clock.Shows = 17.5f;     half past five
// at is the middle of a dial, and the foot of a thermometer. The size is how far it is from the middle to the rim, or how high it is, in metres. It looks towards +z, as the front of a
// house does; turn: so many degrees. under: what it hangs on, and at is a place on that. Between from and to the rim has a band in green, and in red beside it.
//   _lise.Called = "Lise";     in Begin: her name stands over her when who is followed is near, and while she speaks. Without a Follow it is whoever is near the camera.

using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    /// <summary>Something that shows a number. Its needle swings a little before it rests.</summary>
    public sealed partial class Gauge : Node3D, ILive
    {
        /// <summary>In Live: 0 to 1, and for a clock the hour, 0 to 24.</summary>
        public float Shows;
        private readonly int _kind; // 0 a needle, 1 a column, 2 two hands
        private readonly Node3D _one, _two;
        private float _at = float.NaN, _speed;
        private static readonly Color Brass = new Color("d9a441"), Paper = new Color("fbf3df"), Dark = new Color("2c2430"), Red = new Color("d8402f"), Green = new Color("4f9a5a");

        internal Gauge(int kind, float size, float from, float to)
        {
            _kind = kind;
            Model m = new Model(), hand = new Model();
            Transform3D front = new Transform3D(Model.Turn(Vector3.Zero, 0f, 90f).Basis.Scaled(Vector3.One * 0.1f), Vector3.Zero); // ten times as large, so that it is round
            if (kind == 1)
            {
                m.Glow = -0.25f;
                m.Cut(Brass, new Vector3(0f, 0.5f, 0.02f), 0.04f, 0.02f, Model.Rect(0.27f, 1f));
                m.Cut(Paper, new Vector3(0f, 0.5f, 0.045f), 0.02f, 0.01f, Model.Rect(0.22f, 0.95f));
                m.Tube(new Color("b9c2c9"), 0.03f, 0.03f, new Vector3(0f, 0.14f, 0.06f), new Vector3(0f, 0.9f, 0.06f));
                for (int i = 0; i <= 10; i++) m.Block(Dark, new Vector3(i % 5 == 0 ? 0.07f : 0.065f, 0.2f + 0.068f * i, 0.058f), new Vector3(i % 5 == 0 ? 0.06f : 0.035f, 0.008f, 0.006f), 0.001f);
                m.Glow = -0.5f;
                m.Pebble(Red, new Vector3(0f, 0.12f, 0.065f), Vector3.One * 0.055f);
                hand.Glow = -0.5f;
                hand.Turned(Red, Vector3.Zero, 0.01f, new Vector2(0.036f, 0f), new Vector2(0.036f, 1f));
            }
            else
            {
                m.Place = front;
                m.Turned(Brass, Vector3.Zero, 0.3f, new Vector2(10f, 0f), new Vector2(10f, 1.6f), new Vector2(8.8f, 1.6f), new Vector2(8.6f, 1f));
                m.Glow = -0.25f;
                m.Turned(Paper, new Vector3(0f, 0.9f, 0f), 0.02f, new Vector2(8.7f, 0f), new Vector2(8.7f, 0.15f));
                int marks = kind == 2 ? 12 : 11;
                for (int i = 0; i < marks; i++)
                {
                    bool large = i % (kind == 2 ? 3 : 5) == 0;
                    m.Place = new Transform3D(new Basis(Vector3.Back, kind == 2 ? -Mathf.Tau * i / 12f : Turn(i / 10f)), Vector3.Zero);
                    m.Block(Dark, new Vector3(0f, large ? 0.6f : 0.68f, 0.108f), new Vector3(large ? 0.07f : 0.035f, large ? 0.2f : 0.12f, 0.012f), 0.003f);
                }
                m.Place = Transform3D.Identity;
                void Band(float a, float b, Color color)
                {
                    if (b - a < 0.01f) return;
                    Vector3[] line = new Vector3[9];
                    for (int i = 0; i < 9; i++) line[i] = new Basis(Vector3.Back, Turn(Mathf.Lerp(a, b, i / 8f))) * new Vector3(0f, 0.8f, 0.1f);
                    m.Tube(color, 0.035f, 0.035f, line);
                }
                if (kind == 0 && (from > 0f || to < 1f)) { Band(0f, from - 0.03f, Red); Band(from, to, Green); Band(to + 0.03f, 1f, Red); }
                hand.Cut(Dark, new Vector3(0f, 0f, 0.15f), 0.03f, 0.006f, kind == 2 ? Hand(0.5f, 0.055f) : Hand(0.66f, 0.05f));
                if (kind == 0) { hand.Place = front; hand.Turned(Brass, new Vector3(0f, 1.3f, 0f), 0.2f, new Vector2(1.1f, 0f), new Vector2(1.1f, 0.7f)); }
            }
            Scale = Vector3.One * size;
            AddChild(new MeshInstance3D { Mesh = m.Mesh() });
            AddChild(_one = new MeshInstance3D { Mesh = hand.Mesh(), CastShadow = GeometryInstance3D.ShadowCastingSetting.Off });
            if (kind == 1) _one.Position = new Vector3(0f, 0.14f, 0.066f);
            if (kind != 2) return;
            Model minute = new Model();
            minute.Cut(Dark, new Vector3(0f, 0f, 0.19f), 0.03f, 0.006f, Hand(0.76f, 0.038f));
            minute.Place = front;
            minute.Turned(Brass, new Vector3(0f, 1.3f, 0f), 0.2f, new Vector2(0.9f, 0f), new Vector2(0.9f, 1f));
            AddChild(_two = new MeshInstance3D { Mesh = minute.Mesh(), CastShadow = GeometryInstance3D.ShadowCastingSetting.Off });
        }

        private static float Turn(float part) { return Mathf.Pi * (0.75f - 1.5f * part); } // from the left below, over the top, to the right below
        private static Vector2[] Hand(float far, float wide) { return new[] { new Vector2(-wide, -0.14f), new Vector2(wide, -0.14f), new Vector2(wide * 0.9f, 0f), new Vector2(wide * 0.3f, far), new Vector2(-wide * 0.3f, far), new Vector2(-wide * 0.9f, 0f) }; }

        void ILive.Past(int tick) { _at = float.NaN; }

        void ILive.Step(int tick)
        {
            if (float.IsNaN(_at) || Ease.Now) (_at, _speed) = (Shows, 0f);
            _speed = (_speed + (_kind == 2 ? Mathf.PosMod(Shows - _at + 12f, 24f) - 12f : Shows - _at) * 0.05f) * (_kind == 0 ? 0.8f : 0.6f);
            _at += _speed;
            if (_kind == 0) _one.Rotation = new Vector3(0f, 0f, Turn(Mathf.Clamp(_at, -0.04f, 1.04f)));
            else if (_kind == 1) _one.Scale = new Vector3(1f, 0.06f + 0.68f * Mathf.Clamp(_at, 0f, 1f), 1f);
            else { _one.Rotation = new Vector3(0f, 0f, -Mathf.Tau * _at / 12f); _two.Rotation = new Vector3(0f, 0f, -Mathf.Tau * Mathf.PosMod(_at, 1f)); }
        }
    }

    public abstract partial class Walker
    {
        /// <summary>The name that stands over it when who is followed comes near, and while it speaks.</summary>
        public string Called = "";
        internal Vector3 Crown { get { return GlobalPosition + Vector3.Up * (Top - 0.12f); } }
    }

    public sealed partial class Space
    {
        /// <summary>A round one with a needle on a wall, an engine, a boiler.</summary>
        public Gauge Gauge(Vector3 at, float size = 0.25f, float turn = 0f, Node3D under = null, float from = 0f, float to = 1f) { return Hang(new Gauge(0, size, from, to), at, turn, under); }

        /// <summary>A thermometer, so high.</summary>
        public Gauge Thermometer(Vector3 at, float high = 0.8f, float turn = 0f, Node3D under = null) { return Hang(new Gauge(1, high, 0f, 1f), at, turn, under); }

        /// <summary>A clock whose hands go: on a tower, a station, over a hearth.</summary>
        public Gauge Clock(Vector3 at, float size = 0.4f, float turn = 0f, Node3D under = null) { return Hang(new Gauge(2, size, 0f, 1f), at, turn, under); }

        private Gauge Hang(Gauge made, Vector3 at, float turn, Node3D under)
        {
            made.Position = at;
            made.RotationDegrees = new Vector3(0f, turn, 0f);
            (under ?? this).AddChild(made);
            return Alive(made);
        }

        /// <summary>Before each frame: where the faces are, and the names of those who are near. They lie over the scene, so a name is seen also when a wall is between.</summary>
        private void Names()
        {
            if (!(GetParent() is Stage stage)) return;
            bool follows = stage.Tick - _followed <= 2;
            foreach (Walker one in _folk)
            {
                if (!IsInstanceValid(one) || !one.IsVisibleInTree()) continue;
                Vector3 hair = one.Crown;
                float away = Camera.GlobalPosition.DistanceTo(hair);
                if (away > 40f || Camera.IsPositionBehind(hair)) continue;
                Vector2 top = On(hair);
                float face = Mathf.Min(300f, top.DistanceTo(On(hair + Vector3.Down * 0.52f)));
                if (top.X < -20f || top.X > Stage.W + 20f || top.Y < -20f || top.Y > Stage.H + 20f) continue;
                bool talks = one is Figure figure && figure.Talks, near = follows ? _her.DistanceTo(hair) < 5f && _her.DistanceTo(hair + Vector3.Down) > 0.6f : away < 12f;
                if (one.Called != "") stage.Words.Name(one.Called, top, near, talks, face);
                else if (one is Figure && face > 12f) stage.Words.Face(new Rect2(top.X - 0.45f * face, top.Y, 0.9f * face, face));
            }
        }
    }
}
