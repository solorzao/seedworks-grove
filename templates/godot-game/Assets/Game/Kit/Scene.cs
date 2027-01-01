// The moment that matters is staged, a talk, and the first seconds of a story. Each is one line in Live, there for as long as the moment lasts by
// the rules' own ticks: if (g.Shone > 0) Show(Lamp, 2400f); In the tick in which it is no longer there the camera goes back, softly, to where the
// view has it by Glide or Follow. Numbers, hints, arrows and marks fade away meanwhile. What is said and the panel at the end stay.
// In three dimensions the same three belong to Space: _space.Show(...). Places are those of the world, and wide is how much is seen from left to right.

using System;
using Godot;

namespace Game.Runtime
{
    /// <summary>How far the camera has gone from whom it follows to the moment: Part, 0 to 1.</summary>
    internal sealed class Staged
    {
        private const float Goes = 55f; // ticks
        private float _way, _back = Goes;
        private bool _asked, _began; // _began: in the last tick it was there already

        internal float Part { get; private set; }
        /// <summary>The line stood there in this tick: it is not on its way back.</summary>
        internal bool Lasts { get; private set; }

        /// <summary>In each tick of the moment. back: how many ticks the way back takes. True: it begins only now.</summary>
        internal bool Ask(float back = Goes, bool there = false)
        {
            _asked = true; _back = back;
            if (!_began && there) _way = 1f;
            return !_began || Ease.Now;
        }

        internal void Hurry() { _back = Mathf.Min(_back, Goes); }

        internal void Step()
        {
            _way = Ease.Now ? (_asked ? 1f : 0f) : Mathf.Clamp(_way + (_asked ? 1f / Goes : -1f / _back), 0f, 1f);
            Lasts = _asked;
            _asked = false;
            _began = _way > 0f;
            Part = Mathf.SmoothStep(0f, 1f, _way);
        }
    }

    public abstract partial class Stage
    {
        private const int Stands = 80, Leaves = 130; // ticks of the opening: it looks, and then it goes to who walks

        internal readonly Staged Staged = new Staged();
        private Vector2 _at, _last; // _last, _lately: as they were before this tick, for of two lines in one tick the last one holds
        private float _near, _lately;
        private int _aimed = -1;
        private bool _flat; // the moment is one of two dimensions
        private int _opened = -1;

        /// <summary>In Live, while something great happens: the camera goes there and opens so wide that all of it is seen. place and wide may
        /// move with what happens. The foot of the picture stays where it is, so above 2.5 * W there is much sky, and who stands there is small.</summary>
        protected internal void Show(Vector2 place, float wide = 1.6f * W) { Aim(place, W / wide, Staged.Ask()); }

        /// <summary>In Live, in place of Glide, while two talk: near, with both faces below the board of Words.Talk. a and b: where their faces are.</summary>
        protected internal void Between(Vector2 a, Vector2 b)
        {
            float near = Mathf.Clamp(0.5f * W / Mathf.Max(1f, Mathf.Abs(a.X - b.X)), 0.7f, 1.5f);
            Words.Above = Tick;
            Aim((a + b) * 0.5f + Vector2.Up * Words.Below / near, near, Staged.Ask());
        }

        /// <summary>In Live, in every tick: the game begins with what it is about, and goes from there to who walks. walks: somebody has walked, and that
        /// shortens it. After four seconds it does nothing any more.</summary>
        protected internal void Open(Vector2 from, float wide, bool walks) { if (Opens(walks)) Aim(from, W / wide, Staged.Ask(Leaves, true)); }

        internal bool Opens(bool walks)
        {
            int tick = _seen + 1; // and not that of the rules: the first frame is a slow one, and they are some ticks ahead in it
            bool opens = (tick <= 1 || _opened >= Tick - 1) && tick <= Stands && !walks;
            if (opens) _opened = Tick;
            else if (walks) Staged.Hurry();
            return opens;
        }

        private void Aim(Vector2 at, float near, bool fresh)
        {
            _flat = true;
            if (_aimed != Tick) (_last, _lately, _aimed) = (_at, _near, Tick);
            Vector2 half = new Vector2(W, H) * 0.5f / near;
            if (at.Y <= H) at.Y = Mathf.Min(near < 1f ? at.Y + half.Y * 0.6f : at.Y, H - half.Y); // below the world there is nothing
            if (Wide > W || (near > 1f && Look == new Vector2(W, H) * 0.5f)) at.X = half.X * 2f >= Wide ? Wide * 0.5f : Mathf.Clamp(at.X, half.X, Wide - half.X); // nor beside it, also where the camera of the view never moves
            _at = fresh ? at : _last.Lerp(at, 0.05f);
            _near = fresh ? near : Mathf.Lerp(_lately, near, 0.05f);
        }

        /// <summary>What is seen in this frame. Look and Zoom are the view's own again after it.</summary>
        private void Stages(float part)
        {
            Words.Screen.Loud = Dots.Loud = (1f - part) * (_book == null ? 1f : _book.Leaves); // nor beside an open journal
            if (!_flat || part <= 0f) return;
            Look = Look.Lerp(_at, part);
            Zoom *= Mathf.Pow(_near / Zoom, part);
        }
    }

    public sealed partial class Space
    {
        private Vector3 _eye, _aim, _a, _b, _lastEye, _lastAim; // the last two: before this tick, for of two lines in one tick the last one holds
        private Transform3D _own = Transform3D.Identity, _put = Transform3D.Identity; // where the view has the camera, and where it is
        private float _side, _wide;
        private int _aimed = -1;
        private bool _two;
        private readonly System.Collections.Generic.List<(Walker Who, Vector3? Eyes)> _turned = new System.Collections.Generic.List<(Walker, Vector3?)>();

        private Stage View { get { return GetParent() as Stage ?? throw new InvalidOperationException("a Space is a child of the Stage: AddChild(_space)"); } }

        /// <summary>In Live, while something great happens: the camera goes there and sees so many metres from left to right. Who stands near turns the
        /// head to it. from: the direction from which it is seen; without it that in which the camera is, a little above.</summary>
        public void Show(Vector3 place, float wide = 14f, Vector3? from = null) { Aim(place, wide, from, View.Staged.Ask()); }

        /// <summary>In Live, in place of Follow or Glide, while two talk: near, from the side on which the camera is, with both faces below the board of
        /// Words.Talk. a and b: their faces, _girl.Head. Each looks at the other, and a little to us.</summary>
        public void Between(Vector3 a, Vector3 b)
        {
            bool fresh = View.Staged.Ask();
            Vector3 way = new Vector3(b.X - a.X, 0f, b.Z - a.Z), across = new Vector3(-way.Z, 0f, way.X).Normalized(), middle = (a + b) * 0.5f;
            if (way.Length() < 0.1f) across = new Vector3(_own.Basis.Z.X, 0f, _own.Basis.Z.Z).Normalized(); // one talks alone: Between(her, her)
            if (fresh || !_two) _side = (_own.Origin - middle).Dot(across) < 0f ? -1f : 1f;
            float wide = Mathf.Max(3.4f, way.Length() * 2f);
            View.Words.Above = View.Tick;
            (_two, _a, _b) = (true, a, b);
            Aims(middle + Vector3.Up * wide / Stage.W * View.Words.Below, wide, _chamber != null ? Front(across * _side, middle, wide) : across * _side + Vector3.Up * 0.16f, fresh);
        }

        /// <summary>In Live, in every tick: the game begins with what it is about, and goes from there to who walks. walks: somebody has walked, and that
        /// shortens it. After four seconds it does nothing any more.</summary>
        public void Open(Vector3 place, float wide, bool walks, Vector3? from = null) { if (View.Opens(walks)) Aim(place, wide, from, View.Staged.Ask(130f, true)); }

        private void Aim(Vector3 place, float wide, Vector3? from, bool fresh)
        {
            _two = false;
            Vector3 way = from ?? _own.Origin - place;
            if (from == null) way.Y = 0.15f * new Vector2(way.X, way.Z).Length();
            Aims(place, wide, way, fresh);
        }

        private void Aims(Vector3 place, float wide, Vector3 from, bool fresh)
        {
            if (new Vector2(from.X, from.Z).Length() < 0.01f * from.Length()) from += _own.Basis.Z * 0.1f * from.Length(); // straight from above nothing is up in the picture
            Vector3 way = from.Normalized() * 0.5f * wide / (Mathf.Tan(Mathf.DegToRad(Fov) * 0.5f) * Stage.W / Stage.H);
            float higher = 0f;
            for (int i = 2; i <= 12; i++) // no hill between the place and the one who looks
            {
                Vector3 there = place + way * i / 12f;
                higher = Mathf.Max(higher, (Mathf.Max(0f, Under(there)) + 0.5f * i / 12f - there.Y) * 12f / i);
            }
            Vector3 eye = place + way + Vector3.Up * higher;
            if (_aimed != View.Tick) (_lastEye, _lastAim, _aimed) = (_eye, _aim, View.Tick);
            _eye = fresh ? eye : _lastEye.Lerp(eye, 0.05f);
            _aim = fresh ? place : _lastAim.Lerp(place, 0.05f);
            _wide = wide;
        }

        /// <summary>After Live, and before who walks there takes the tick: the camera between where the view has it and the moment, and the heads.</summary>
        private void Stages(int tick)
        {
            float part = View.Staged.Part;
            if (!Ease.Ago && _late) Placed();
            if (!Ease.Ago && _unlit) Hour(_hour);
            if (Camera.Transform != _put) (_own, _put, _late) = (Camera.Transform, Camera.Transform, false); // the view has moved it
            if (_late) _own.Origin = _look + _from; // and here it only will
            if (Ease.Ago) { Heads(part); return; }
            Runtime.Mark.Loud = 1f - part;
            Transform3D now = _own;
            if (part > 0f && _eye != _aim)
            {
                now.Origin = _own.Origin.Lerp(_eye, part);
                now.Origin.Y = Mathf.Max(now.Origin.Y, Mathf.Max(0f, Under(now.Origin)) + 0.5f);
                Quaternion there = new Transform3D(Basis.Identity, _eye).LookingAt(_aim, Vector3.Up).Basis.GetRotationQuaternion();
                now.Basis = new Basis(_own.Basis.GetRotationQuaternion().Slerp(there, part));
                Heads(part);
            }
            if (now != Camera.Transform) Camera.Transform = now;
            _put = Camera.Transform;
        }

        private float Under(Vector3 there) { return _chamber != null ? 0f : High(there.X, there.Z); } // in a room the floor is even
        private void Heads(float part) { if (View.Staged.Lasts && part > 0f && _eye != _aim) foreach (ILive one in _alive) if (one is Walker who && IsInstanceValid(who)) Turns(who); }

        private void Turns(Walker who)
        {
            float To(Vector3 at) { return new Vector2(at.X - who.Position.X, at.Z - who.Position.Z).Length(); }
            Vector3? there = null;
            if (!_two) { if (To(_aim) < _wide * 1.5f) there = _aim; }
            else if (Mathf.Min(To(_a), To(_b)) < 0.7f)
            {
                (Vector3 own, Vector3 other) = To(_a) < To(_b) ? (_a, _b) : (_b, _a);
                Vector3 way = other - own, us = new Vector3(_eye.X - _aim.X, 0f, _eye.Z - _aim.Z).Normalized();
                there = own + way + us * 0.6f * way.Length(); // as on a stage
            }
            if (there == null) return;
            _turned.Add((who, who.Eyes));
            who.Eyes = there;
        }

        /// <summary>What the view itself had them look at is theirs again.</summary>
        private void Rests(int tick)
        {
            foreach ((Walker who, Vector3? eyes) in _turned) who.Eyes = eyes;
            _turned.Clear();
        }
    }
}
