// Clocks that go, tick and strike by themselves, and that one can read from across a room or a square. One line in Begin, and they show the hour of the town (_space.Hour):
//   _clock = _space.Clock(at, Clocks.Wall, turn)      at is the middle of its face. Wall: a pendulum hangs below it. Cuckoo: a small house with a bird. Door: on an iron arm, with a face
//                                                     to both ends of the street. Tower: a face 3 m wide. Two stand on the ground, and at is their foot: Post, for a street, and Case
//   _clock = _space.Clock("the clock tower")          after Town: all four faces of the tower that is called so there. _space.Clock("Greta"): one that hangs over her door
//   _clock = _space.Clock(Isle.Bakery, "the clock")   the one in that room that has this name on its page: Chamber.Clock(800, name: "the clock"), with number: 2 a cuckoo, or Chamber.TallClock(...)
// In Live, only for a clock that is not as all others are:
//   _clock.Shows = g.Lives["Greta"].Hour / 1000f;     an hour of its own, 0 to 24
//   _clock.Goes = g.Mended;                           false: it stands still, at what it shows or showed last, and nothing of it is heard
//   _clock.Limps = 0.6f;                              0 to 1: tick-tock . . tick-tock, and its pendulum hangs aside. So one hears that it is wrong before one sees it
//   _clock.Strike(3);                                 once. Each full hour that it shows it strikes by itself, as often as it has to
//   _clock.Turns(g.Clock, _girl);                     when one sets it (Assets/Sim/Turn.cs), this alone in place of the three: what it shows and how it limps comes from there, a hint says
//                                                     what the key does, and while she has hold of it the camera is before its face. Her own watch in the corner is right
//   Words.Watch(g.Lives.Hour / 1000f, 900f, 70f);     in Write: a pocket watch on the picture, that shows this hour
// The nearest two are heard to tick, in a room only those that hang in there; a tower is heard to strike all over the town.

using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    /// <summary>Where a clock belongs, and what it looks like there.</summary>
    public enum Clocks { Wall, Cuckoo, Case, Post, Door, Tower }

    public sealed partial class Clock : Node3D, ILive
    {
        /// <summary>In Live: the hour that it shows, 0 to 24. Without it that of the town.</summary>
        public float Shows = float.NaN;
        /// <summary>False: it stands still and is silent.</summary>
        public bool Goes = true;
        /// <summary>0: its beat is even. 1: as uneven as it gets.</summary>
        public float Limps;
        /// <summary>How loud it is, 0 to 1.</summary>
        public float Loud = 1f;
        public Clocks Kind { get; }

        // For each kind: from the middle of its face to the rim, so many ticks one beat takes, how high it ticks, so far that is heard, and so far its strokes
        private static readonly (float Wide, int Beat, float High, float Ticks, float Strikes)[] Kinds =
            { (0.27f, 30, 1f, 7f, 16f), (0.18f, 21, 1.3f, 7f, 16f), (0.215f, 40, 0.72f, 9f, 18f), (0.42f, 30, 0.62f, 9f, 30f), (0.34f, 30, 0.8f, 8f, 25f), (1.44f, 60, 0.34f, 20f, 180f) };
        private const int Apart = 40, Lasts = 50; // ticks from one stroke to the next, and how much longer the camera stays when it is right

        private readonly Space _of;
        private readonly List<(Node3D Whole, Node3D Short, Node3D Long)> _faces = new List<(Node3D, Node3D, Node3D)>();
        private Node3D _swings, _bird;
        private Turn _doing;
        private Walker _who;
        private string _does, _lets;
        private float _at = float.NaN, _was = float.NaN, _to = float.NaN, _swing = 1f, _limps, _out;
        private int _told = -9, _strokes, _next, _front, _toothed, _minute, _stays;
        private bool _second, _held, _hid, _watch;

        private (float Wide, int Beat, float High, float Ticks, float Strikes) Its { get { return Kinds[(int)Kind]; } }
        internal float Away = float.MaxValue; // from who hears it, in this tick
        internal bool Ticks { get { return Goes && Loud > 0f && Away < Its.Ticks; } }

        internal Clock(Space of, Clocks kind) { (_of, Kind) = (of, kind); Bells.Comes(); }

        // ---- what is called

        /// <summary>It strikes so many times.</summary>
        public void Strike(int many) { if (!Ease.Ago) (_strokes, _next) = (Mathf.Max(0, many), 0); }

        /// <summary>In Live, in each tick: the doing of the rules sets this clock. does, lets: what the key does, in the words of the game. watch: her own one, which is right, is seen meanwhile.</summary>
        public void Turns(Turn doing, Walker who = null, string does = "set the clock", string lets = "let go", bool watch = true)
        {
            if (doing.All != 720) throw new ArgumentException("a clock has 720 minutes, and this one is turned through " + doing.All + ": show it with a _space.Gauge");
            Stage stage = _of.Around;
            (_doing, _who, _does, _lets, _watch, _told) = (doing, who, does, lets, watch, stage.Tick);
            Shows = doing.At / 60f;
            Limps = doing.Done ? 0f : Mathf.Sqrt(Mathf.Max(0f, 1f - doing.Even / 100f));
            bool held = doing.Held, begins = held && !_held, ends = !held && _held;
            _held = held;
            if (Ease.Ago) { _stays = 0; return; }
            if (begins)
            {
                (_front, _minute) = (Nearest(), doing.At);
                if (who is Figure figure) figure.Reach();
                Plays(stage, Bells.Tooth, 0.7f, 0.3f);
            }
            if (ends && doing.Done) { _stays = Lasts; Plays(stage, Bells.Right, 1f, 0.4f); }
            if (held && Math.Abs(doing.At - _minute) >= 3 && stage.Tick - _toothed >= 4)
            {
                (_minute, _toothed) = (doing.At, stage.Tick); // the teeth of its wheel: higher and fuller the nearer it is to where it belongs
                Plays(stage, Bells.Tooth, 0.8f + 0.5f * doing.Even / 100f, 0.14f + 0.16f * doing.Even / 100f);
            }
            if (!held && --_stays < 0) { _stays = 0; return; }
            _of.Show(Front(out Vector3 ahead), Its.Wide * Stage.W / Turn.Face, ahead);
        }

        // ---- what it is made of

        internal void Face(Vector3 at, float turn)
        {
            Node3D whole = new Node3D { Position = at, RotationDegrees = new Vector3(0f, turn, 0f), Scale = Vector3.One * Its.Wide };
            (Mesh dial, Mesh brief, Mesh far) = Space.Dial(Kind >= Clocks.Post);
            MeshInstance3D Part(Mesh mesh) { MeshInstance3D made = new MeshInstance3D { Mesh = mesh, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off }; whole.AddChild(made); return made; }
            Part(dial);
            _faces.Add((whole, Part(brief), Part(far)));
            AddChild(whole);
        }

        internal void Swings(Mesh mesh, Vector3 at) { AddChild(_swings = new MeshInstance3D { Mesh = mesh, Position = at }); }
        internal void Bird(Mesh mesh, Vector3 at) { Node3D door = new Node3D { Position = at }; door.AddChild(_bird = new MeshInstance3D { Mesh = mesh }); AddChild(door); }

        /// <summary>The middle of the face that one looks at, and where that looks.</summary>
        private Vector3 Front(out Vector3 ahead) { Node3D face = _faces[_front].Whole; ahead = face.GlobalBasis.Z.Normalized(); return face.GlobalPosition; }

        /// <summary>Which of its faces looks at the camera most.</summary>
        private int Nearest()
        {
            int best = 0; float most = float.MinValue;
            for (int i = 0; i < _faces.Count; i++)
            {
                float there = (_of.Camera.GlobalPosition - _faces[i].Whole.GlobalPosition).Normalized().Dot(_faces[i].Whole.GlobalBasis.Z.Normalized());
                if (there > most) (best, most) = (i, there);
            }
            return best;
        }

        // ---- in each tick

        private void Aims() { if (!float.IsNaN(Shows)) _to = Shows; else if (Goes || float.IsNaN(_to)) _to = _of.Now; }

        void ILive.Past(int tick) { Aims(); _at = _was = float.NaN; _strokes = 0; }

        void ILive.Step(int tick)
        {
            Aims();
            Stage stage = _of.Around;
            if (_told < tick - 1) { _held = false; _doing = null; _stays = 0; } // the view does not say it any more
            if (float.IsNaN(_at) || Ease.Now) _at = _was = _to;
            float gap = Less(_to - _at), gone = Less(_to - _was);
            _at += _held ? gap * 0.45f : Mathf.Clamp(gap * 0.2f, -0.15f, 0.15f);
            if (Goes && !_held && gone > 0f && gone < 0.2f && Mathf.FloorToInt(Mathf.PosMod(_to, 12f)) != Mathf.FloorToInt(Mathf.PosMod(_was, 12f))) Strike((Mathf.FloorToInt(_to) + 11) % 12 + 1);
            _was = _to;
            foreach ((_, Node3D brief, Node3D far) in _faces) { brief.Rotation = new Vector3(0f, 0f, -Mathf.Tau * _at / 12f); far.Rotation = new Vector3(0f, 0f, -Mathf.Tau * Mathf.PosMod(_at, 1f)); }
            // the beat: of two of them one is the longer, the more it limps
            (_, int beat, float high, _, float strikes) = Its;
            _limps = Mathf.Lerp(_limps, Goes ? Mathf.Clamp(Limps, 0f, 1f) : 0f, 0.1f);
            _swing = Mathf.MoveToward(_swing, Goes ? 1f : 0f, 0.02f);
            float first = beat * (1f + 0.45f * _limps), part = tick % (2 * beat);
            bool second = part >= first;
            float along = second ? (part - first) / (2 * beat - first) : part / first;
            if (_swings != null) _swings.Rotation = new Vector3(0f, 0f, _swing * (0.1f * Mathf.Cos(Mathf.Pi * along) * (second ? -1f : 1f) + 0.1f * _limps));
            bool heard = _of.Hears(this, tick);
            if (second != _second && _strokes == 0 && heard) Plays(stage, Bells.Tick, high * (second ? 0.84f : 1f), (0.04f + 0.13f * (1f - Away / Its.Ticks)) * Loud);
            _second = second;
            if (_strokes > 0 && --_next <= 0)
            {
                _strokes--; _next = Apart;
                float near = Loud * (1f - Away / strikes);
                if (near > 0f) Plays(stage, Kind == Clocks.Tower ? Bells.Deep : Kind == Clocks.Cuckoo ? Bells.Cuckoo : Bells.Small, Kind == Clocks.Case ? 0.75f : 1f, (Kind == Clocks.Tower ? 0.5f : 0.34f) * near);
            }
            _out = Mathf.MoveToward(_out, _strokes > 0 || _next > 12 ? 1f : 0f, 0.1f);
            if (_next > 0 && _strokes == 0) _next--;
            if (_bird != null) (_bird.Visible, _bird.Position, _bird.Rotation) = (_out > 0f, new Vector3(0f, 0f, 0.13f * Ease.Out(_out)), new Vector3(_next > 22 ? 0.3f * Mathf.Sin((_next - 22) / 18f * Mathf.Pi) : 0f, 0f, 0f));
            Hides(stage);
        }

        private static float Less(float hours) { return Mathf.PosMod(hours + 6f, 12f) - 6f; } // the shorter way round
        private static void Plays(Stage stage, Func<float[]> wave, float pitch, float loud) { if (stage != null && Bells.Ready) stage.Sounds.Play(wave(), pitch, loud); }

        /// <summary>Who sets it stands between it and the camera, and is not seen as long as that is so.</summary>
        private void Hides(Stage stage)
        {
            bool hides = false;
            if (_who != null && IsInstanceValid(_who) && stage != null && (_held || _stays > 0 || _hid) && stage.Staged.Part > 0.45f)
            {
                Vector3 face = Front(out Vector3 ahead), her = _who.GlobalPosition - face, flat = new Vector3(ahead.X, 0f, ahead.Z).Normalized();
                float before = her.Dot(flat);
                hides = before > -0.2f && (her - flat * before) is Vector3 aside && new Vector2(aside.X, aside.Z).Length() < 0.5f + Its.Wide && _who.Crown.Y + 0.2f > face.Y - 1.7f * Its.Wide;
            }
            if (hides == _hid || _who == null || !IsInstanceValid(_who)) return;
            (_who.Visible, _hid) = (!hides, hides);
        }

        // ---- on the picture

        /// <summary>In each frame: what the key does, when one is near, and while it is held what turns it and what lets go.</summary>
        internal void Drawn(Stage stage)
        {
            if (_doing == null || stage.Tick - _told > 1 || !IsVisibleInTree()) return;
            if (!_held && _stays == 0)
            {
                if (!_doing.Near) return;
                _front = Nearest();
                Vector3 face = Front(out _);
                if (_of.Camera.IsPositionBehind(face)) return;
                Vector2 middle = _of.On(face);
                float round = Mathf.Max(12f, middle.DistanceTo(_of.On(face + Vector3.Up * Its.Wide * 1.15f)));
                stage.Dots.Key(middle + Vector2.Up * round, _does);
                InputSource.Offer("take", 1, new Rect2(middle - Vector2.One * round, Vector2.One * round * 2f).Grow(8f));
                return;
            }
            Words words = stage.Words;
            float loud = words.Screen.Loud;
            words.Screen.Loud = stage.Staged.Part; // all else has faded
            if (_watch) words.Watch(_doing.To / 60f, 850f, 104f, 56f);
            if (_held) words.Hands(_lets);
            words.Screen.Loud = loud;
        }

        /// <summary>What it sounds like, made beside the game when the first clock is there.</summary>
        private static class Bells
        {
            private static float[] _tick, _tooth, _small, _deep, _cuckoo, _right;
            private static Task _made;
            internal static bool Ready { get { return _made != null && _made.IsCompleted; } }
            internal static void Comes() { _made ??= Task.Run(() => { Tick(); Tooth(); Small(); Deep(); Cuckoo(); Right(); }); }
            internal static float[] Tick() { return _tick ??= Waves.Clack(); }
            internal static float[] Tooth() { return _tooth ??= Waves.Knock(1300f, 0.04f); }
            internal static float[] Small() { return _small ??= Waves.Chime(740f, 1.5f); }
            internal static float[] Right() { return _right ??= Waves.Tune(0.12f, 784f, 988f, 1175f, 1568f); }

            internal static float[] Deep() // as a bell of a church: a hum an octave below, a minor third, and what is high dies away first
            {
                (float High, float Loud, float Falls)[] parts = { (0.5f, 0.34f, 0.8f), (1f, 0.5f, 1.2f), (1.19f, 0.36f, 1.6f), (1.5f, 0.18f, 2f), (2f, 0.44f, 2.4f), (2.67f, 0.16f, 4f), (3.98f, 0.1f, 6f) };
                return _deep ??= Waves.Once(4f, t => { float all = 0f; foreach ((float high, float much, float falls) in parts) all += much * Mathf.Exp(-falls * t) * Mathf.Sin(Mathf.Tau * 175f * high * t); return all * 0.5f * Mathf.Min(1f, t * 250f); });
            }

            internal static float[] Cuckoo() // two notes of a small bellows, a third apart
            {
                return _cuckoo ??= Waves.Once(0.72f, t =>
                {
                    bool two = t > 0.31f; float since = two ? t - 0.31f : t, lasts = two ? 0.36f : 0.24f, hz = two ? 523f : 659f;
                    if (since > lasts) return 0f;
                    float soft = Mathf.Min(1f, since * 30f) * Mathf.Min(1f, (lasts - since) * 16f);
                    return soft * 0.5f * (Mathf.Sin(Mathf.Tau * hz * since) + 0.18f * Mathf.Sin(Mathf.Tau * 2f * hz * since) + 0.07f * Mathf.Sin(Mathf.Tau * 3f * hz * since));
                });
            }
        }
    }

    public sealed partial class Space
    {
        private readonly List<Clock> _dials = new List<Clock>();
        private readonly Dictionary<string, Clock> _overDoors = new Dictionary<string, Clock>();
        private readonly Dictionary<(Chamber, string), Clock> _inRooms = new Dictionary<(Chamber, string), Clock>();
        private Clock _nearest, _other;
        private int _listened = -9;
        internal Stage Around { get { return GetParent() as Stage; } }

        /// <summary>A clock. at: the middle of its face; for a Post and a Case, which stand there, their foot. turn: so many degrees, and at 0 it looks towards +z.</summary>
        public Clock Clock(Vector3 at, Clocks kind, float turn = 0f, Node3D under = null)
        {
            Clock made = new Clock(this, kind) { Position = at, RotationDegrees = new Vector3(0f, turn, 0f) };
            Model m = new Model();
            Cases(made, m, kind);
            (under ?? this).AddChild(made);
            Put(m.Mesh(), kind == Clocks.Post || kind == Clocks.Door ? Standing : null, Vector3.Zero, made);
            return Hangs(made);
        }

        /// <summary>After Town: that of a tower of this name, or one that hangs over the door of the house of this name.</summary>
        public Clock Clock(string house)
        {
            if (_overDoors.TryGetValue(house, out Clock there)) return there;
            foreach (Streets town in _towns)
                foreach (Spot one in town.Houses.All)
                {
                    if (one.Name != house) continue;
                    one.Beside(one.Door, one.Deep / 2 + 500, out int x, out int z);
                    float side = one.Door / 1000f - 0.95f, half = one.Wide / 2000f - 0.25f; // beside the lamp of the door, and not before a window above it
                    if (side < -half) side = Mathf.Min(half, one.Door / 1000f + 1.35f);
                    Vector3 foot = new Vector3(one.X / 1000f, _land.Height(x, z) / 1000f, one.Z / 1000f);
                    return _overDoors[house] = Clock(Model.Turn(foot, one.Turn) * new Vector3(side, 3.16f, 0.5f * one.Deep / 1000f + 0.84f), Clocks.Door, one.Turn);
                }
            throw new ArgumentException("no house is called " + house + " in a town that _space.Town has drawn, so no clock can hang there");
        }

        /// <summary>The clock of a room that has this name on its page.</summary>
        public Clock Clock(Chamber room, string name)
        {
            if (_inRooms.TryGetValue((room, name), out Clock there)) return there;
            Spot one = room.Named(name);
            if (one.Is != Built.Clock && one.Is != Built.TallClock) throw new ArgumentException(name + " in the room of " + room.Name + " is no clock");
            Transform3D wall = Model.Turn(new Vector3(one.X / 1000f, 0f, one.Z / 1000f), one.Turn);
            bool bird = one.Number % 2 == 0;
            Clock made = one.Is == Built.TallClock ? Clock(wall.Origin, Clocks.Case, one.Turn, The(room).Root) : Clock(wall * new Vector3(0f, bird ? 1.78f : 1.86f, 0.01f), bird ? Clocks.Cuckoo : Clocks.Wall, one.Turn, The(room).Root);
            The(room).Own = true;
            return _inRooms[(room, name)] = made;
        }

        private Clock Hangs(Clock made) { _dials.Add(made); return Alive(made); }

        /// <summary>Is it one of the two that are heard to tick in this tick? And how far from who hears it each of them is.</summary>
        internal bool Hears(Clock one, int tick)
        {
            if (_listened == tick) return one == _nearest || one == _other;
            _listened = tick; _nearest = _other = null;
            Vector3 ear = Around != null && tick - _followed <= 2 ? _her : Camera.GlobalPosition;
            for (int i = _dials.Count - 1; i >= 0; i--)
            {
                Clock dial = _dials[i];
                if (!IsInstanceValid(dial)) { _dials.RemoveAt(i); continue; }
                bool there = dial.IsVisibleInTree();
                dial.Away = there ? dial.GlobalPosition.DistanceTo(ear) : _chamber != null && dial.Kind == Clocks.Tower ? 120f : float.MaxValue; // through the walls only the great bell is heard
                if (there && _chamber != null) dial.Away = Mathf.Min(dial.Away, 2.5f);
                if (!dial.Ticks) continue;
                if (_nearest == null || dial.Away < _nearest.Away) (_nearest, _other) = (dial, _nearest);
                else if (_other == null || dial.Away < _other.Away) _other = dial;
            }
            return one == _nearest || one == _other;
        }

        /// <summary>In each frame, before the view draws.</summary>
        private void Dials() { if (Around is Stage stage) foreach (Clock one in _dials) if (IsInstanceValid(one)) one.Drawn(stage); }

        // ---- their shapes

        private static readonly (Mesh, Mesh, Mesh)[] Drawn = new (Mesh, Mesh, Mesh)[2];

        /// <summary>A face that is one metre from its middle to the rim, its short and its long hand. street: it shines when it gets dark.</summary>
        internal static (Mesh Dial, Mesh Short, Mesh Long) Dial(bool street)
        {
            if (Drawn[street ? 1 : 0].Item1 != null) return Drawn[street ? 1 : 0];
            Color paper = new Color("fbf3df"), ink = new Color("29222e");
            Model m = new Model { Glow = street ? 0.7f : -0.25f, Is = Made.Paint }; // painted, and never rusty: the hour is to be read
            Round(m, paper, Vector3.Zero, 0f, new Vector2(1f, -0.03f), new Vector2(1f, 0f));
            m.Glow = 0f;
            void Flat(float a, float b, float c, float d, float foot, float top) { m.Face(ink, Vector3.Back, new Vector3(a, foot, 0.012f), new Vector3(b, foot, 0.012f), new Vector3(c, top, 0.012f), new Vector3(d, top, 0.012f)); }
            for (int i = 0; i < 60; i++) // the minutes between two thin lines
            {
                m.Place = new Transform3D(new Basis(Vector3.Back, -Mathf.Tau * i / 60f), Vector3.Zero);
                float half = i % 5 == 0 ? 0.019f : 0.0065f, step = Mathf.Tan(Mathf.Pi / 60f);
                Flat(-half, half, half, -half, 0.882f, 0.952f);
                foreach (float far in new[] { 0.882f, 0.944f }) Flat(-step * far, step * far, step * (far + 0.008f), -step * (far + 0.008f), far, far + 0.008f);
            }
            string[] words = { "XII", "I", "II", "III", "IIII", "V", "VI", "VII", "VIII", "IX", "X", "XI" }; // and four as clocks have it
            const float Foot = 0.63f, Top = 0.835f, Thick = 0.021f, Thin = 0.009f, Arm = 0.05f;
            for (int i = 0; i < 12; i++)
            {
                m.Place = new Transform3D(new Basis(Vector3.Back, -Mathf.Tau * i / 12f), Vector3.Zero);
                float wide = 0f, x;
                foreach (char one in words[i]) wide += one == 'I' ? 0.066f : 0.148f;
                x = -0.5f * wide;
                foreach (char one in words[i])
                {
                    float half = one == 'I' ? 0.033f : 0.074f;
                    x += half;
                    if (one == 'I') Flat(x - Thick, x + Thick, x + Thick, x - Thick, Foot, Top);
                    else
                    {
                        float foot = one == 'V' ? 0f : Arm; // the one goes down to the middle, the other across
                        Flat(x + foot - Thick, x + foot + Thick, x - Arm + Thick, x - Arm - Thick, Foot, Top);
                        Flat(x - foot - Thin, x - foot + Thin, x + Arm + Thin, x + Arm - Thin, Foot, Top);
                    }
                    x += half;
                }
                foreach (float y in new[] { Foot, Top - 0.013f }) Flat(-0.5f * wide, 0.5f * wide, 0.5f * wide, -0.5f * wide, y, y + 0.013f);
            }
            Model brief = new Model { Is = Made.Paint }, far2 = new Model { Is = Made.Paint };
            brief.Cut(ink, new Vector3(0f, 0f, 0.045f), 0.022f, 0.005f, new Vector2(-0.034f, -0.17f), new Vector2(0.034f, -0.17f), new Vector2(0.03f, 0.25f), new Vector2(0.105f, 0.335f), new Vector2(0.022f, 0.47f), new Vector2(0f, 0.57f), new Vector2(-0.022f, 0.47f), new Vector2(-0.105f, 0.335f), new Vector2(-0.03f, 0.25f));
            far2.Cut(ink, new Vector3(0f, 0f, 0.075f), 0.02f, 0.005f, new Vector2(-0.032f, -0.22f), new Vector2(0.032f, -0.22f), new Vector2(0.026f, 0f), new Vector2(0.012f, 0.9f), new Vector2(-0.012f, 0.9f), new Vector2(-0.026f, 0f));
            Round(far2, new Color("d9a441"), new Vector3(0f, 0f, 0.03f), 0.01f, new Vector2(0.075f, 0f), new Vector2(0.075f, 0.065f), new Vector2(0.045f, 0.085f));
            return Drawn[street ? 1 : 0] = (m.Mesh(), brief.Mesh(), far2.Mesh());
        }

        /// <summary>Something round that looks at us: points (how far from its middle, how far to the front), from behind to the front.</summary>
        private static void Round(Model m, Color color, Vector3 at, float soft, params Vector2[] line)
        {
            Transform3D stands = m.Place;
            m.Place = stands * new Transform3D(Model.Turn(Vector3.Zero, 0f, 90f).Basis.Scaled(Vector3.One * 0.01f), at); // a hundred times as large, so that it is round
            m.Turned(color, Vector3.Zero, soft * 100f, Array.ConvertAll(line, one => one * 100f));
            m.Place = stands;
        }

        /// <summary>A ring around a face, from its rim to the outside, and the face lies so far before the wall.</summary>
        private static void Bezel(Model m, Color color, Vector3 at, float wide, float thick, float before)
        {
            Round(m, color, at, 0.12f * thick, new Vector2(wide + thick, before - thick), new Vector2(wide + thick, before + 0.1f * thick), new Vector2(wide + 0.3f * thick, before + 0.5f * thick), new Vector2(wide * 0.985f, before - 0.1f * thick), new Vector2(wide * 0.98f, before - 0.3f * thick));
        }

        private static void Cases(Clock made, Model m, Clocks kind)
        {
            Color wood = Walnut.Lightened(0.04f), dark = Walnut.Darkened(0.5f), iron = new Color("33474b");
            Model swings = new Model();
            void Glass(float foot, float wide, float high, float z) // behind it the pendulum goes
            {
                m.Is = Made.Wood; m.Block(dark, new Vector3(0f, foot, z - 0.01f), new Vector3(wide, high, 0.02f), 0.004f); m.Is = Made.Guessed;
                for (int side = -1; side <= 1; side += 2) m.Block(Brass, new Vector3(side * 0.5f * wide, foot - 0.008f, z + 0.012f), new Vector3(0.012f, high + 0.016f, 0.026f), 0.003f);
                foreach (float y in new[] { foot - 0.008f, foot + high - 0.004f }) m.Block(Brass, new Vector3(0f, y, z + 0.012f), new Vector3(wide, 0.012f, 0.026f), 0.003f);
            }
            void Bob(float far, float wide) { swings.Tube(Brass, 0.006f, 0.006f, Vector3.Zero, new Vector3(0f, -far, 0f)); Round(swings, Brass.Lightened(0.1f), new Vector3(0f, -far, -0.006f), 0.004f, new Vector2(wide, 0f), new Vector2(wide, 0.01f), new Vector2(0.3f * wide, 0.018f)); }
            if (kind == Clocks.Wall)
            {
                const float R = 0.27f;
                m.Block(wood, new Vector3(0f, -0.76f, 0.05f), new Vector3(0.35f, 0.62f, 0.1f), 0.02f);
                m.Block(wood.Darkened(0.16f), new Vector3(0f, -0.8f, 0.055f), new Vector3(0.4f, 0.05f, 0.12f), 0.014f);
                m.Pebble(wood.Darkened(0.16f), new Vector3(0f, -0.81f, 0.05f), new Vector3(0.05f, 0.05f, 0.04f));
                Glass(-0.71f, 0.27f, 0.42f, 0.1f);
                Round(m, wood.Darkened(0.06f), Vector3.Zero, 0.014f, new Vector2(R + 0.055f, 0f), new Vector2(R + 0.055f, 0.1f), new Vector2(R + 0.02f, 0.125f));
                Bezel(m, Brass, Vector3.Zero, R, 0.022f, 0.128f);
                made.Face(new Vector3(0f, 0f, 0.128f), 0f);
                Bob(0.46f, 0.055f);
                made.Swings(swings.Mesh(), new Vector3(0f, -0.15f, 0.112f));
            }
            else if (kind == Clocks.Cuckoo)
            {
                const float R = 0.18f;
                Color pine = Oak.Darkened(0.12f), leaf = new Color("6f8a4a");
                m.Cut(pine, new Vector3(0f, 0f, 0.075f), 0.15f, 0.012f, new Vector2(-0.25f, -0.26f), new Vector2(0.25f, -0.26f), new Vector2(0.25f, 0.27f), new Vector2(0f, 0.5f), new Vector2(-0.25f, 0.27f));
                Transform3D stands = m.Place;
                for (int side = -1; side <= 1; side += 2)
                {
                    m.Place = stands * new Transform3D(new Basis(Vector3.Back, side * -0.744f), new Vector3(side * 0.158f, 0.392f, 0.085f));
                    m.Block(pine.Darkened(0.3f), Vector3.Zero, new Vector3(0.46f, 0.035f, 0.24f), 0.01f);
                    m.Place = stands;
                    for (int i = 0; i < 4; i++) m.Pebble(leaf.Darkened(0.1f * (i % 2)), new Vector3(side * (0.235f - 0.012f * i), -0.24f + 0.13f * i, 0.158f), new Vector3(0.045f, 0.065f, 0.018f), 0.1f, i, 1);
                    float hangs = side < 0 ? 0.62f : 0.86f; // what draws it: two cones on their chains
                    m.Tube(Brass.Darkened(0.2f), 0.004f, 0.004f, new Vector3(side * 0.1f, -0.25f, 0.06f), new Vector3(side * 0.1f, -hangs, 0.06f));
                    m.Pebble(Walnut, new Vector3(side * 0.1f, -hangs - 0.07f, 0.06f), new Vector3(0.032f, 0.08f, 0.032f), 0.12f, 3 + side);
                }
                m.Cut(dark, new Vector3(0f, 0.255f, 0.148f), 0.012f, 0.002f, Model.Arch(0.13f, 0.16f));
                Bezel(m, Brass, Vector3.Zero, R, 0.018f, 0.168f);
                made.Face(new Vector3(0f, 0f, 0.168f), 0f);
                Color bird = new Color("5f7fa8");
                Model sings = new Model();
                sings.Pebble(bird, new Vector3(0f, 0.045f, -0.02f), new Vector3(0.034f, 0.036f, 0.052f)); sings.Pebble(bird.Lightened(0.1f), new Vector3(0f, 0.085f, 0.018f), new Vector3(0.027f, 0.027f, 0.027f));
                sings.Pebble(new Color("f2c14e"), new Vector3(0f, 0.082f, 0.052f), new Vector3(0.008f, 0.008f, 0.02f), 0f, 0, 1); sings.Pebble(Linen, new Vector3(0f, 0.035f, 0.01f), new Vector3(0.024f, 0.026f, 0.03f), 0f, 0, 1);
                for (int side = -1; side <= 1; side += 2) sings.Pebble(dark, new Vector3(side * 0.019f, 0.093f, 0.034f), Vector3.One * 0.006f, 0f, 0, 1);
                made.Bird(sings.Mesh(), new Vector3(0f, 0.26f, 0.1f));
                swings.Tube(Walnut, 0.006f, 0.006f, Vector3.Zero, new Vector3(0f, -0.3f, 0f));
                swings.Cut(leaf, new Vector3(0f, -0.33f, 0f), 0.016f, 0.004f, new Vector2(0f, 0.07f), new Vector2(-0.045f, 0.01f), new Vector2(-0.03f, -0.04f), new Vector2(0f, -0.075f), new Vector2(0.03f, -0.04f), new Vector2(0.045f, 0.01f));
                made.Swings(swings.Mesh(), new Vector3(0f, -0.24f, 0.1f));
            }
            else if (kind == Clocks.Case)
            {
                const float R = 0.215f;
                m.Block(wood.Darkened(0.14f), Vector3.Zero, new Vector3(0.62f, 0.13f, 0.38f), 0.02f);
                m.Block(wood, new Vector3(0f, 0.12f, 0f), new Vector3(0.56f, 0.42f, 0.33f), 0.02f);
                m.Block(wood.Darkened(0.14f), new Vector3(0f, 0.52f, 0f), new Vector3(0.6f, 0.05f, 0.36f), 0.015f);
                m.Block(wood.Lightened(0.05f), new Vector3(0f, 0.56f, 0f), new Vector3(0.44f, 0.84f, 0.27f), 0.02f);
                Glass(0.66f, 0.28f, 0.66f, 0.137f);
                m.Block(wood.Darkened(0.14f), new Vector3(0f, 1.38f, 0f), new Vector3(0.62f, 0.06f, 0.38f), 0.015f);
                m.Block(wood, new Vector3(0f, 1.43f, 0f), new Vector3(0.57f, 0.57f, 0.33f), 0.02f);
                m.Cut(wood.Darkened(0.14f), new Vector3(0f, 1.97f, 0f), 0.38f, 0.02f, Vault(0.64f, 0.17f));
                for (int side = -1; side <= 1; side++) m.Turned(Brass, new Vector3(side * 0.28f, side == 0 ? 2.14f : 2.01f, 0.12f), 0.01f, new Vector2(0.03f, 0f), new Vector2(0.018f, 0.03f), new Vector2(0.03f, 0.06f), new Vector2(0f, 0.12f));
                Bezel(m, Brass, new Vector3(0f, 1.715f, 0f), R, 0.022f, 0.182f);
                made.Face(new Vector3(0f, 1.715f, 0.182f), 0f);
                Bob(0.62f, 0.062f);
                made.Swings(swings.Mesh(), new Vector3(0f, 1.38f, 0.152f));
            }
            else if (kind == Clocks.Post)
            {
                const float R = 0.42f, Up = 2.82f;
                m.Turned(iron, Vector3.Zero, 0.03f, new Vector2(0.25f, 0f), new Vector2(0.25f, 0.13f), new Vector2(0.17f, 0.22f), new Vector2(0.14f, 0.6f), new Vector2(0.17f, 0.66f), new Vector2(0.09f, 0.74f));
                m.Turned(iron, new Vector3(0f, 0.7f, 0f), 0.02f, new Vector2(0.085f, 0f), new Vector2(0.062f, 1.38f), new Vector2(0.11f, 1.44f), new Vector2(0.11f, 1.5f), new Vector2(0.06f, 1.58f), new Vector2(0.07f, 1.76f));
                foreach (float y in new[] { 0.68f, 2.1f }) m.Turned(Gold, new Vector3(0f, y, 0f), 0.01f, new Vector2(0.125f, 0f), new Vector2(0.125f, 0.035f));
                for (int side = -1; side <= 1; side += 2) m.Tube(iron, 0.028f, 0.016f, new Vector3(side * 0.05f, 1.86f, 0f), new Vector3(side * 0.2f, 1.96f, 0f), new Vector3(side * 0.3f, 2.14f, 0f), new Vector3(side * 0.26f, 2.34f, 0f), new Vector3(side * 0.31f, 2.46f, 0f));
                Drum(new Vector3(0f, Up, 0f), R, 0.13f);
                m.Turned(Gold, new Vector3(0f, Up + R + 0.05f, 0f), 0.015f, new Vector2(0.1f, 0f), new Vector2(0.045f, 0.07f), new Vector2(0.075f, 0.14f), new Vector2(0.03f, 0.21f), new Vector2(0f, 0.34f));
                made.Face(new Vector3(0f, Up, 0.145f), 0f); made.Face(new Vector3(0f, Up, -0.145f), 180f);
            }
            else if (kind == Clocks.Door)
            {
                const float R = 0.34f;
                m.Block(Forged, new Vector3(0f, -0.3f, -0.815f), new Vector3(0.1f, 0.86f, 0.05f), 0.015f);
                m.Tube(Forged, 0.028f, 0.02f, new Vector3(0f, 0.49f, -0.82f), new Vector3(0f, 0.49f, 0.24f));
                m.Pebble(Gold, new Vector3(0f, 0.49f, 0.27f), Vector3.One * 0.045f);
                m.Tube(Forged, 0.022f, 0.014f, new Vector3(0f, -0.22f, -0.8f), new Vector3(0f, -0.06f, -0.62f), new Vector3(0f, 0.16f, -0.5f), new Vector3(0f, 0.36f, -0.5f), new Vector3(0f, 0.48f, -0.34f));
                for (int side = -1; side <= 1; side += 2) m.Tube(Forged, 0.014f, 0.014f, new Vector3(0f, 0.48f, side * 0.13f), new Vector3(0f, 0.36f, side * 0.11f));
                m.Place = Model.Turn(Vector3.Zero, 90f);
                Drum(Vector3.Zero, R, 0.09f);
                m.Place = Transform3D.Identity;
                made.Face(new Vector3(0.105f, 0f, 0f), 90f); made.Face(new Vector3(-0.105f, 0f, 0f), 270f);
            }
            else
            {
                Round(m, Slab, Vector3.Zero, 0.03f, new Vector2(1.78f, 0f), new Vector2(1.78f, 0.1f), new Vector2(1.6f, 0.15f));
                Bezel(m, Gold, Vector3.Zero, 1.44f, 0.11f, 0.16f);
                made.Face(new Vector3(0f, 0f, 0.16f), 0f);
            }

            void Drum(Vector3 at, float wide, float half) // round, with a face on both sides
            {
                Transform3D stands = m.Place;
                Round(m, iron, at, 0.02f, new Vector2(wide + 0.05f, -half), new Vector2(wide + 0.05f, half));
                for (int side = 0; side < 2; side++)
                {
                    m.Place = stands * Model.Turn(at, 180f * side);
                    Bezel(m, Gold, Vector3.Zero, wide, 0.024f, half + 0.015f);
                }
                m.Place = stands;
            }
        }
    }

    public sealed partial class Words
    {
        /// <summary>In Write: a pocket watch that shows this hour, 0 to 24. x and y are the middle of its face.</summary>
        public void Watch(float hour, float x, float y, float size = 44f)
        {
            Vector2 at = new Vector2(x, y), up = Vector2.Up * size;
            Color gold = new Color("d9a441"), ink = new Color("29222e");
            Stands(new Rect2(at - Vector2.One * size * 1.15f, Vector2.One * size * 2.3f));
            Screen.Place(Vector2.Zero);
            Color Its(Color color, float part = 1f) { return new Color(color, color.A * part * Loud); }
            _on.DrawArc(at + up * 1.5f, size * 0.2f, 0f, Mathf.Tau, 24, Its(gold.Darkened(0.15f)), size * 0.07f, true);
            _on.DrawLine(at + up * 1.05f, at + up * 1.32f, Its(gold), size * 0.2f, true);
            Dot(at + Vector2.Down * size * 0.05f, size * 1.16f, new Color(Shade, 0.3f));
            Dot(at, size * 1.13f, gold.Darkened(0.25f));
            Dot(at, size * 1.08f, gold.Lightened(0.15f));
            Dot(at, size * 0.94f, new Color("fbf3df"));
            for (int i = 0; i < 12; i++)
            {
                Vector2 way = Vector2.Up.Rotated(Mathf.Tau * i / 12f);
                _on.DrawLine(at + way * size * 0.84f, at + way * size * (i % 3 == 0 ? 0.64f : 0.74f), Its(ink), size * (i % 3 == 0 ? 0.075f : 0.04f), true);
            }
            foreach ((float turn, float far, float wide) in new[] { (hour / 12f, 0.48f, 0.11f), (hour, 0.76f, 0.06f) })
            {
                Vector2 way = Vector2.Up.Rotated(Mathf.Tau * Mathf.PosMod(turn, 1f));
                _on.DrawLine(at - way * size * 0.14f, at + way * size * far, Its(ink), size * wide, true);
            }
            Dot(at, size * 0.09f, gold);
        }

        /// <summary>While somebody has hold of the hands of a clock: an arrow on each side of its face, and below it what the key does.</summary>
        internal void Hands(string lets, string key = "Space")
        {
            Color board = Board;
            for (int side = -1; side <= 1; side += 2)
            {
                Vector2 at = new Vector2(Stage.W * 0.5f + side * (Turn.Face + 78f), Stage.H * 0.5f);
                Board = Ink;
                Rounded(new Rect2(at - new Vector2(25f, 25f), new Vector2(50f, 50f)), 13f);
                Board = board;
                _on.DrawColoredPolygon(new[] { at + new Vector2(side * 13f, 0f), at + new Vector2(side * -8f, -12f), at + new Vector2(side * -8f, 12f) }, new Color(board, Loud));
            }
            const float Size = 20f;
            float cap = Wide(key, Size) + 22f, wide = cap + Wide(lets, Size) + 30f, left = (Stage.W - wide) * 0.5f, top = Stage.H - 52f;
            Rounded(new Rect2(left, top, wide, 42f), 21f);
            Board = Ink;
            Rounded(new Rect2(left + 7f, top + 7f, cap, 28f), 9f);
            Board = board;
            Say(key, left + 7f + cap * 0.5f, top + 28f, Size, new Color(board, 1f), 0.5f, false);
            Say(lets, left + cap + 16f, top + 28f, Size, Ink, 0f, false);
        }
    }
}
