// Who walks there: people, animals, gulls. In Begin: _girl = _space.Figure(Build.Child, 3, coat: new Color("e8b23a"), hair: Hair.Braids);
// In each Live: _girl.Go(place); and she walks, for a foot that stands on the ground stays where it is until the next step. Nobody else moves her.
//   _girl.Go(place, face: other)   looks there and not where she goes        _girl.Eyes = baker.Head;   only her head turns (null: straight on)
//   _girl.Talks = true;   while her words stand there      _girl.Take();   once: she bends down      _girl.Sits = 0.45f;   on something so high; 0: she stands
//   _girl.Reach();        once: she holds out her hand, to knock, to ring, to stroke what is as high as her belt. What lies on the ground: Take()
//   _man.Wants = true;    a mark above his head            _space.Put(model, at, 0f, _girl.Hand);   anything into her hand
//   _man.Says(g.Talk, "Jory");   in each Live: while it is his line he talks, and his body shows how, as Assets/Talk.txt has it: Jory (looks away): ...
//   _man.Feels = "sad";   the same without words, for as long as it is so: glad, sad, angry, startled, looks away, whispers, points, waves. "": nothing
//   _man.PointsAt = place;   where points points to      _man.Gives(thing, _girl);   once: what lies in his hand goes into hers
//   _space.Line(_girl.Fist, _kite.Ring, 0.3f);   the hand with which she points is closed around a line: of a kite, a balloon, a lead
// Who has nothing to do breathes, shifts their weight and looks around, and up at whoever comes near.
// The same number is always the same person; what you name yourself is as you say. Who never gets a Go stands where Go has put them last.

using System;
using Godot;

namespace Game.Runtime
{
    public enum Build { Child, Grown, Old, Stout }
    public enum Hair { Short, Long, Bun, Braids, Bald }
    public enum Hat { None, Cap, Wool, Straw }
    public enum Holds { Nothing, Basket, Stick, Lantern }
    public enum Beast { Dog, Fox, Cat }

    /// <summary>What has feet. Each foot stands on its place until the other one has landed, so none slides, however fast and wherever it goes.</summary>
    public abstract partial class Walker : Node3D, ILive
    {
        protected sealed class Foot { public Vector3 Home, At, From; public float Part = 1f, Ahead; public int Side; }
        protected Foot[] Feet;
        protected float Legs, Speed, Yaw;
        protected int Number;

        /// <summary>How high the land is there. Space sets it: feet stand on a slope by themselves.</summary>
        internal Func<float, float, float> Ground;
        /// <summary>What the head turns to, as far as a neck can. null: straight on.</summary>
        public Vector3? Eyes;
        /// <summary>A mark above it: it wants to talk.</summary>
        public bool Wants { get { return _mark != null && _mark.Visible; } set { if (value && _mark == null) AddChild(_mark = new Mark { Position = new Vector3(0f, Top, 0f) }); if (_mark != null) _mark.Visible = value; } }

        /// <summary>All who are there, from Space: whoever stands about looks up at who comes near.</summary>
        internal System.Collections.Generic.List<Walker> Others;
        private protected Vector3? Near; // that one's face, for a while
        private Walker _who;
        private int _seen;
        private Mark _mark;
        private Vector3 _to;
        private protected Vector3 _way = Vector3.Back;
        private Vector3? _face;
        private bool _there, _away;
        private Vector3 _last;
        private int _side;
        private float _rest = 1f;

        protected abstract float Top { get; }
        protected abstract void Live(int tick);

        /// <summary>In each tick: where it is now. face: a place that it looks at; without it, it looks where it goes.</summary>
        public void Go(Vector3 at, Vector3? face = null) { _to = at; _face = face; if (!_there) Settle(); }

        /// <summary>Into something that runs, or out of it: from now on its places are those in there, and it stands on without a jump.</summary>
        internal void Moves(Node3D to, Func<float, float, float> ground)
        {
            Transform3D from = GlobalTransform, over = to.GlobalTransform.AffineInverse() * GetParent<Node3D>().GlobalTransform;
            Ground = ground; Eyes = null; _face = null; Near = null; _who = null;
            Reparent(to, true);
            Transform = to.GlobalTransform.AffineInverse() * from;
            Yaw = Rotation.Y; _to = Position;
            foreach (Foot foot in Feet) { foot.At = over * foot.At; foot.From = over * foot.From; }
        }

        private void Settle()
        {
            Position = _last = _to;
            if (!_there && _face is Vector3 face) Yaw = Mathf.Atan2(face.X - _to.X, face.Z - _to.Z);
            _there = true;
            foreach (Foot foot in Feet) { foot.At = OnGround(HomeOf(foot)); foot.Part = 1f; }
        }

        public void Step(int tick)
        {
            if (!Visible) { _away = true; return; } // whoever is not seen costs nothing
            if (!_there) { _to = Position; Yaw = Rotation.Y; Settle(); _there = false; } // nobody gives it a Go: it stands where it was put
            if (_away) { _away = false; Settle(); }
            if (Others != null && (tick + Number * 7) % 15 == 0) LookUp();
            Vector3 moved = new Vector3(_to.X - Position.X, 0f, _to.Z - Position.Z);
            float far = moved.Length();
            if (far > 1.5f) { Settle(); far = 0f; } // it was put somewhere else
            Position = _last = _to;
            Speed = Ease.To(Speed, far, 0.2f);
            Faces(moved, far);
            Rotation = new Vector3(0f, Yaw, 0f);
            Walk(moved, far);
            Live(tick);
            _mark?.Step(tick);
        }

        private void Faces(Vector3 moved, float far)
        {
            Vector3 toward = _face is Vector3 face ? face - _to : far > 0.003f ? moved : Vector3.Zero;
            toward.Y = 0f;
            if (toward.Length() > 0.001f) Yaw = Mathf.LerpAngle(Yaw, Mathf.Atan2(toward.X, toward.Z), 0.18f);
        }

        /// <summary>Long ago: it goes there as it once did, for how its feet stand now comes from that. But nobody sees its body, which costs the most.</summary>
        public void Past(int tick)
        {
            bool looks = Others != null && (tick + Number * 7) % 15 == 0;
            if (!_there && looks) (_to, Yaw) = (Position, Rotation.Y);
            if (looks) LookUp();
            if (!_there) { Counts(); return; }
            Vector3 moved = new Vector3(_to.X - _last.X, 0f, _to.Z - _last.Z);
            float far = moved.Length();
            if (far > 1.5f) { Settle(); far = 0f; }
            if (_last != _to) Position = _last = _to;
            Speed = Ease.To(Speed, far, 0.2f);
            Faces(moved, far);
            Walk(moved, far);
            Counts();
        }

        /// <summary>What goes on in it over the ticks, also when nobody sees it.</summary>
        private protected virtual void Counts() { }

        /// <summary>Who goes by within three metres, and not behind its back, is looked at, and for two seconds more when they stand there.</summary>
        private void LookUp()
        {
            float near = Speed < 0.01f ? 3f : 0f; // who walks looks where they go
            Walker who = null;
            for (int i = Others.Count - 1; i >= 0; i--)
            {
                Walker other = Others[i];
                if (!IsInstanceValid(other)) { Others.RemoveAt(i); continue; }
                if (other == this || other.GetParent() != GetParent() || other.Speed < 0.004f && other != _who) continue;
                Vector3 way = other._to - _to;
                if (way.Length() >= near || Mathf.Abs(Mathf.AngleDifference(Yaw, Mathf.Atan2(way.X, way.Z))) > 2f) continue;
                near = way.Length(); who = other;
            }
            _seen = who == null || who.Speed > 0.004f ? 0 : _seen + 1;
            _who = _seen > 8 ? null : who;
            Near = _who == null ? null : who.Position + Vector3.Up * (who.Top - 0.4f);
        }

        private void Walk(Vector3 moved, float far)
        {
            bool goes = far > 0.002f;
            if (goes) _way = moved / far;
            float reach = Legs * Mathf.Clamp(0.2f + 4f * Speed / Mathf.Max(0.3f, Legs), 0.2f, 0.56f); // so far before the hip a foot lands, and so far behind it leaves
            bool air = false;
            float other = float.MaxValue; // how far before the hip the hindmost of the standing feet is
            foreach (Foot foot in Feet)
            {
                foot.Ahead = (foot.At - HomeOf(foot)).Dot(_way);
                if (foot.Part < 1f) air = true; else other = Mathf.Min(other, foot.Ahead);
            }
            if (!air)
            {
                int lifts = goes ? 1 - _side : -1;
                if (!goes) foreach (Foot foot in Feet) if (Flat(foot.At - HomeOf(foot)) > 0.14f * Legs) lifts = foot.Side;
                if (lifts >= 0)
                {
                    _side = lifts;
                    other = float.MaxValue;
                    foreach (Foot foot in Feet) if (foot.Side == lifts) { foot.From = foot.At; foot.Part = 0f; } else other = Mathf.Min(other, foot.Ahead);
                    _rest = Mathf.Max(0.02f, other + reach);
                }
            }
            float left = Mathf.Max(0f, other + reach - far); // so far does the body go until the standing foot has to leave, and then this one has landed
            foreach (Foot foot in Feet)
            {
                if (foot.Part >= 1f) continue;
                foot.Part = Mathf.Clamp(goes ? Mathf.Max(foot.Part + 0.015f, 1f - left / _rest) : foot.Part + 0.07f, foot.Part, foot.Part + Mathf.Max(0.2f, 2.5f * far / Legs));
                Vector3 to = OnGround(HomeOf(foot) + (goes ? _way * (reach + left) : Vector3.Zero));
                float part = Mathf.Clamp(foot.Part, 0f, 1f), even = part * part * (3f - 2f * part);
                foot.At = foot.From.Lerp(to, even) + Vector3.Up * Mathf.Sin(Mathf.Pi * part) * Legs * (0.1f + 1.6f * Speed);
                if (foot.Part >= 1f) foot.At = to;
            }
        }

        private protected static float Flat(Vector3 way) { way.Y = 0f; return way.Length(); }
        private protected Vector3 HomeOf(Foot foot) { return _to + new Basis(Vector3.Up, Yaw) * foot.Home; }
        private Vector3 OnGround(Vector3 at) { at.Y = _to.Y + Under(at); return at; }

        /// <summary>So much higher is the ground there than under itself. On a jetty or on a step, above the land, everything is even.</summary>
        private protected float Under(Vector3 at)
        {
            if (Ground == null) return 0f;
            float own = Mathf.Max(0f, Ground(_to.X, _to.Z));
            return Mathf.Abs(_to.Y - own) > 0.05f ? 0f : Mathf.Max(0f, Ground(at.X, at.Z)) - own;
        }

        /// <summary>So much higher is the ground so far before it.</summary>
        private protected float Rise(float far) { return Under(_to + new Basis(Vector3.Up, Yaw) * Vector3.Back * far); }

        /// <summary>Two parts of a leg from the hip to the ankle, with the knee to the front (1) or to the back (-1). Gives back where the ankle has come to.
        /// Who turns around at once has one leg too far behind for a moment: it gets a little longer, which nobody sees, and the foot does not slip.</summary>
        private protected static Vector3 Bend(Node3D upper, Node3D lower, Vector3 hip, Vector3 ankle, float a, float b, float knee)
        {
            Vector3 way = ankle - hip;
            float far = Mathf.Clamp(way.Length(), Mathf.Abs(a - b) + 0.01f, (a + b) * 2.5f), more = Mathf.Max(1f, far / ((a + b) * 0.998f));
            a *= more; b *= more;
            way = way.Normalized();
            Vector3 front = (Vector3.Back - way * way.Z).Normalized() * knee;
            float along = (a * a - b * b + far * far) / (2f * far);
            Vector3 middle = hip + way * along + front * Mathf.Sqrt(Mathf.Max(0f, a * a - along * along));
            Hang(upper, hip, middle, more); Hang(lower, middle, hip + way * far, more);
            return hip + way * far;
        }

        private protected static void Hang(Node3D limb, Vector3 from, Vector3 to, float more) // it is made so that it hangs down from its beginning
        {
            Vector3 up = (from - to).Normalized(), right = up.Cross(Vector3.Back).Normalized();
            limb.Transform = new Transform3D(new Basis(right, up * more, right.Cross(up)), from);
        }

        protected static MeshInstance3D Part(Model model, Vector3 at, Node3D under)
        {
            MeshInstance3D made = new MeshInstance3D { Mesh = model.Mesh(), Position = at };
            under.AddChild(made);
            return made;
        }

        /// <summary>How far the head is turned to what Eyes looks at: to the side and down.</summary>
        private protected Vector2 Glance(float high)
        {
            if (!((Eyes ?? Near) is Vector3 there)) return Vector2.Zero;
            Vector3 way = there - Position;
            return new Vector2(Mathf.Clamp(Mathf.AngleDifference(Yaw, Mathf.Atan2(way.X, way.Z)), -1.1f, 1.1f), Mathf.Clamp(Mathf.Atan2(high - way.Y, Flat(way)), -0.5f, 0.6f));
        }
    }

    /// <summary>A person. Made with _space.Figure(...).</summary>
    public sealed partial class Figure : Walker
    {
        private static readonly Color[] Skins = { new Color("f6d3b8"), new Color("eebd97"), new Color("d59a6c"), new Color("a86f48"), new Color("7a4c32") };
        private static readonly Color[] Hairs = { new Color("3b2a24"), new Color("6b4329"), new Color("a5622f"), new Color("d8a552"), new Color("2b2b33") };
        private static readonly Color[] Coats = { new Color("3f6fa3"), new Color("c8553d"), new Color("5f8f5a"), new Color("d9a441"), new Color("7d5a8c"), new Color("3c8c8a"), new Color("b8738a") };
        private static readonly Color[] Trousers = { new Color("46506b"), new Color("6b5646"), new Color("55604e"), new Color("7c6f63") };
        private static readonly Color Grey = new Color("e6e2da"), Dark = new Color("2c2430"), Leather = new Color("5a3d2e");

        /// <summary>True while its words stand there.</summary>
        public bool Talks;
        /// <summary>How high the seat is on which it sits; 0: it stands.</summary>
        public float Sits;
        /// <summary>What its body shows: one of Talk.Ways, or "". Its feet stay where they stand.</summary>
        public string Feels
        {
            get { return _feels; }
            set
            {
                if (value != "" && !System.Linq.Enumerable.Contains(Sim.Talk.Ways, value)) throw new ArgumentException("nobody can feel \"" + value + "\": the ways are " + string.Join(", ", Sim.Talk.Ways));
                _feels = value;
            }
        }
        /// <summary>Where it points, while it points. null: to its side.</summary>
        public Vector3? PointsAt;
        /// <summary>The right hand: what is put under it, it holds.</summary>
        public readonly Node3D Hand = new Node3D();
        /// <summary>The hand with which it points, closed around what is tied to it: _space.Line(_girl.Fist, _kite.Ring).</summary>
        public Node3D Fist { get { if (_fist == null) _elbow[1].AddChild(_fist = new Node3D { Position = Hand.Position }); return _fist; } }
        private Node3D _fist;
        /// <summary>Where its face is, for Eyes of somebody else.</summary>
        public Vector3 Head { get { return Position + Vector3.Up * (Top - 0.4f); } }

        private readonly Node3D _body = new Node3D(), _neck = new Node3D(), _left = new Node3D();
        private readonly Node3D[] _thigh = new Node3D[2], _shin = new Node3D[2], _shoe = new Node3D[2], _arm = new Node3D[2], _elbow = new Node3D[2];
        private readonly Vector2[] _bends = new Vector2[2];
        private string _feels = "", _shows = ""; // _shows: what the body does now. It comes back to rest before it does the next
        private float _does, _own, _idle, _aside = 1f;
        private Vector4 _stance;
        private Vector3 _nod;
        private int _since, _given = Hands;
        private bool _changes; // from one feeling to the next
        private bool _upright; // does its hand hold level what lies in it?
        private Node3D _thing;
        private Figure _other; // with whom it is giving or taking
        private const int Hands = 76; // ticks for giving something
        private MeshInstance3D _eyes, _mouth;
        private readonly float _torso, _wide, _stoop, _size, _hip, _high, _flat;
        private readonly Holds _holds;
        private Node3D _skirt, _tails; // _tails: of a coat
        private float _take, _reach, _talk, _sit, _lean, _spread, _deep;
        private Vector2 _turned;

        protected override float Top { get { return _high; } }

        /// <summary>Once: it bends down, takes something from the ground, and stands up again. It is down after 20 ticks.</summary>
        public void Take() { _take = 1f; }

        /// <summary>Once: it holds its hand out to what it looks at, moves it there a little, and takes it back. It is there after 12 ticks.</summary>
        public void Reach() { _reach = 1f; }

        /// <summary>In each Live: while this one's line is on, it talks, and shows how the line is said.</summary>
        public void Says(Sim.Talk talk, string name) { Talks = talk.Who == name; Feels = Talks ? talk.How : ""; }

        /// <summary>Once: this thing, which lies in its hand, goes into the hand of the other, who stands before it. After 38 ticks the other one has it.</summary>
        public void Gives(Node3D thing, Figure to)
        {
            if (_given < Hands && _thing != null) Over(); // the last one was not there yet
            _lies = thing.GetParent() == Palm ? thing.Transform : Transform3D.Identity;
            _thing = thing; _other = to; to._other = this; to._thing = null;
            _given = to._given = 0;
            thing.Reparent(Palm, true);
            if (Ease.Ago) thing.Transform = _lies; // long ago no hand was moved to where it was
        }

        private protected override void Counts()
        {
            _take = Mathf.Max(0f, _take - 1f / 44f);
            _reach = Mathf.Max(0f, _reach - 1f / 70f);
            for (int i = 0; i < 2; i++) Feet[i].Home.Z = Sits > 0f ? Legs * 0.52f : 0f;
            if (_given < Hands && ++_given == Hands / 2 && _thing != null) Over();
            string now = _given < Hands ? "gives" : _take > 0f || _reach > 0f ? "" : _feels;
            bool other = _changes = now != _shows;
            _does = Ease.To(_does, other || now == "" ? 0f : 1f, other && _shows != "gives" ? 0.25f : now == "startled" ? 0.35f : 0.12f);
            if (other && _does < 0.05f)
            {
                float there = Glance(_high - 0.4f).X;
                _aside = Mathf.Abs(there) > 0.1f ? -Mathf.Sign(there) : Number % 2 == 0 ? 1f : -1f; // away from whom it looks at
                _shows = now; _since = 0;
            }
            _since++;
        }

        private void Over() { _thing.Reparent(_other.Palm, true); if (Ease.Ago) _thing.Transform = _lies; _other._carries = _thing; _other._lies = _lies; _thing = null; }

        /// <summary>The hand that holds nothing of its own.</summary>
        private Node3D Palm { get { return _holds == Holds.Nothing ? Hand : _left; } }
        private Node3D _carries; // what somebody has given to it
        private Transform3D _lies = Transform3D.Identity; // and how that lies in the hand

        public Figure(Build build, int number, Color? coat, Color? trousers, Color? skin, Color? hairs, Hair? hair, Hat hat, Color? hats, Color? scarf, bool beard, Color? skirt, Holds holds)
        {
            Number = number;
            _holds = holds;
            (Legs, _torso, _wide, _size, _stoop) = build switch
            {
                Build.Child => (0.46f, 0.38f, 0.165f, 0.205f, 0f),
                Build.Old => (0.60f, 0.50f, 0.20f, 0.20f, 0.42f),
                Build.Stout => (0.60f, 0.60f, 0.30f, 0.215f, -0.04f),
                _ => (0.74f, 0.54f, 0.20f, 0.20f, 0.02f),
            };
            if (Grown) (_wide, _stoop, _size, _lift) = Grows(build, number);
            _hip = _wide * 0.5f;
            _high = Grown ? 1.01f * Legs + 0.98f * _torso + _lift + 0.4f : Legs + _torso + 2.9f * _size;
            _flat = build == Build.Stout ? 0.92f : build == Build.Child ? 0.94f : 0.82f;
            T Any<T>(T[] of, int what) { return of[(int)(Model.Part(number, what) * of.Length)]; }
            T Next<T>(T[] of, int step) { return of[Mathf.PosMod(number * step, of.Length)]; } // by turns: of 35 numbers in a row no two are the same person
            Color skinned = skin ?? Next(Skins, 2), cloth = coat ?? Next(Coats, 3), leg = trousers ?? Any(Trousers, 3);
            Color haired = hairs ?? (build == Build.Old ? Grey : Any(Hairs, 4)), head = hats ?? (hat == Hat.Straw ? new Color("e2c27a") : cloth.Darkened(0.35f));
            if (Grown && hairs == null && build != Build.Old && skinned.V < 0.88f) haired = Hairs[number % 2 * 4]; // dark
            Hair style = hair ?? (skirt != null ? (build == Build.Child ? Hair.Braids : Hair.Bun) : Hair.Short);

            Feet = new Foot[2];
            AddChild(_body);
            float arm = _torso * 0.98f;
            Mesh[][] meshes = new Mesh[2][]; // of its left side and of its right one
            if (Grown) meshes = Born(build, skinned, haired, style, hat, head, beard, cloth, leg, scarf, skirt);
            else
            {
                Part(Torso(build, cloth, scarf, skirt), Vector3.Zero, _body);
                _body.AddChild(_neck);
                _neck.Position = new Vector3(0f, _torso * 0.98f, build == Build.Old ? 0.05f : 0f);
                Part(Face(build, skinned, haired, style, hat, head, beard, cloth), new Vector3(0f, _size * 0.95f, 0f), _neck);
                Model eyes = new Model(), mouth = new Model();
                for (int side = -1; side <= 1; side += 2)
                {
                    eyes.Pebble(Dark, new Vector3(side * 0.37f, 0f, 0f) * _size, new Vector3(0.095f, 0.15f, 0.05f) * _size);
                    eyes.Glow = -0.6f; eyes.Pebble(Colors.White, new Vector3(side * 0.37f + 0.035f, 0.06f, 0.045f) * _size, new Vector3(0.032f, 0.04f, 0.015f) * _size, 0f, 0, 1); eyes.Glow = 0f;
                }
                mouth.Pebble(new Color("8c3b3b"), Vector3.Zero, new Vector3(0.14f, 0.11f, 0.04f) * _size, 0f, 0, 1);
                _eyes = Part(eyes, new Vector3(0f, 0.95f, 0.85f) * _size, _neck);
                _mouth = Part(mouth, new Vector3(0f, 0.5f, 0.895f) * _size, _neck);

                float girth = _wide / 0.2f;
                Model thigh = new Model(), shin = new Model(), shoe = new Model(), upper = new Model(), lower = new Model();
                float a = Legs * 0.48f, b = Legs * 0.44f;
                thigh.Tube(skirt ?? leg, 0.085f * girth, (skirt == null ? 0.068f : 0.085f) * girth, Vector3.Zero, Vector3.Down * a);
                shin.Tube(leg, 0.068f * girth, 0.058f * girth, Vector3.Zero, Vector3.Down * b);
                shoe.Pebble(Leather, new Vector3(0f, 0.02f, 0.045f), new Vector3(0.068f, 0.062f, 0.12f) * Mathf.Sqrt(girth));
                upper.Tube(cloth, 0.062f * girth, 0.056f * girth, Vector3.Zero, Vector3.Down * arm * 0.46f);
                lower.Tube(cloth, 0.056f * girth, 0.058f * girth, Vector3.Zero, Vector3.Down * arm * 0.34f);
                lower.Pebble(skinned, Vector3.Down * arm * 0.52f, new Vector3(0.045f, 0.06f, 0.05f) * Mathf.Sqrt(girth));
                meshes[0] = meshes[1] = new Mesh[] { thigh.Mesh(), shin.Mesh(), shoe.Mesh(), upper.Mesh(), lower.Mesh() };
            }
            for (int i = 0; i < 2; i++)
            {
                int side = i == 0 ? 1 : -1; // 0 is its left one: it looks towards +z
                Feet[i] = new Foot { Side = i, Home = new Vector3(side * _hip, 0f, 0f) };
                AddChild(_thigh[i] = new MeshInstance3D { Mesh = meshes[i][0] });
                AddChild(_shin[i] = new MeshInstance3D { Mesh = meshes[i][1] });
                AddChild(_shoe[i] = new MeshInstance3D { Mesh = meshes[i][2] });
                _body.AddChild(_arm[i] = new MeshInstance3D { Mesh = meshes[i][3], Position = new Vector3(side * _wide * _shoulder, _torso * 0.84f, 0f) });
                _arm[i].AddChild(_elbow[i] = new MeshInstance3D { Mesh = meshes[i][4], Position = Vector3.Down * arm * 0.46f });
                if (Grown) _elbow[i].AddChild(_palm[i]);
            }
            _elbow[1].AddChild(Hand); _elbow[0].AddChild(_left);
            Hand.Position = _left.Position = Vector3.Down * arm * 0.54f;
            if (holds != Holds.Nothing) Part(Held(holds), Vector3.Zero, Hand);
        }

        private Model Torso(Build build, Color coat, Color? scarf, Color? skirt)
        {
            Model m = new Model { Place = new Transform3D(Basis.FromScale(new Vector3(1f, 1f, _flat)), Vector3.Zero) };
            float t = _torso, w = _wide, hem = skirt != null ? 0.02f : Legs * (build == Build.Child ? 0.42f : 0.3f), belly = build == Build.Stout ? 1.1f : 0.93f;
            float Flare(float y) { return w * Mathf.Lerp(1.34f, belly, (hem + y) / (hem + t * 0.3f)); } // how wide a coat is there
            m.Turned(coat, Vector3.Zero, 0.06f, skirt != null ? new Vector2(w * 0.95f, -hem) : new Vector2(Flare(-0.06f), -0.06f), new Vector2(w * belly, t * 0.3f),
                new Vector2(w * 0.97f, t * 0.72f), new Vector2(w * 0.72f, t * 0.95f), new Vector2(w * 0.3f, t * 1.04f));
            if (skirt == null) // what is below hangs straight down when somebody leans forward, or the legs would come through it
            {
                Model hangs = new Model { Place = m.Place };
                hangs.Turned(coat, Vector3.Zero, 0.03f, new Vector2(w * 0.9f, -hem), new Vector2(w * 1.34f, -hem), new Vector2(Flare(0f), 0f));
                _tails = Part(hangs, Vector3.Zero, _body);
            }
            if (skirt is Color cloth)
            {
                Model hangs = new Model { Place = m.Place };
                hangs.Turned(cloth, Vector3.Zero, 0.05f, new Vector2(w * 1.5f, -Legs * 0.66f), new Vector2(w * 1.66f, -Legs * 0.66f), new Vector2(w * 1.25f, -Legs * 0.12f), new Vector2(w * belly * 1.03f, t * 0.3f));
                _skirt = Part(hangs, Vector3.Zero, _body);
            }
            for (int i = 0; i < 3; i++) m.Pebble(coat.Lightened(0.55f), new Vector3(0f, t * (0.68f - 0.22f * i), w * (i == 0 ? 0.985f : belly * 1.0f) * 1.01f), Vector3.One * 0.016f, 0f, 0, 1);
            if (scarf is Color wool)
            {
                Vector3[] round = new Vector3[9];
                for (int i = 0; i < 9; i++) round[i] = new Vector3(Mathf.Sin(Mathf.Tau * i / 8f) * w * 0.56f, t * 0.99f, Mathf.Cos(Mathf.Tau * i / 8f) * w * 0.66f);
                m.Tube(wool, 0.05f, 0.05f, round);
                m.Sway = 0.012f;
                m.Tube(wool, 0.04f, 0.05f, new Vector3(w * 0.35f, t * 0.97f, w * 0.72f), new Vector3(w * 0.45f, t * 0.75f, w * 1.12f), new Vector3(w * 0.42f, t * 0.45f, w * 1.14f));
            }
            return m;
        }

        private Model Face(Build build, Color skin, Color hair, Hair style, Hat hat, Color hats, bool beard, Color ribbon)
        {
            Model m = new Model();
            float r = _size;
            Vector3 At(float x, float y, float z) { return new Vector3(x, y, z) * r; }
            m.Pebble(skin, Vector3.Zero, At(0.96f, 1f, 0.93f), 0f, 0, 3);
            m.Pebble(skin.Lerp(new Color("e07a5f"), 0.3f), At(0f, -0.13f, 0.95f), At(0.13f, 0.12f, 0.13f), 0f, 0, 1);
            for (int side = -1; side <= 1; side += 2)
            {
                m.Pebble(skin, At(side * 0.95f, -0.04f, 0f), At(0.12f, 0.2f, 0.15f), 0f, 0, 1);
                m.Pebble(skin.Lerp(new Color("e8705a"), 0.34f), At(side * 0.53f, -0.27f, 0.715f), At(0.17f, 0.1f, 0.035f), 0f, 0, 1);
                m.Tube(hair.Darkened(0.15f), 0.028f * r, 0.022f * r, At(side * 0.26f, 0.3f, 0.895f), At(side * 0.38f, 0.335f, 0.855f), At(side * 0.5f, 0.29f, 0.795f));
                if (style == Hair.Braids)
                {
                    m.Tube(hair, 0.17f * r, 0.13f * r, At(side * 0.82f, 0f, -0.35f), At(side * 1.16f, -0.35f, -0.25f), At(side * 1.2f, -0.95f, -0.12f));
                    m.Pebble(ribbon.Lightened(0.15f), At(side * 1.2f, -0.98f, -0.12f), At(0.17f, 0.1f, 0.17f), 0f, 0, 1);
                    m.Pebble(hair, At(side * 1.2f, -1.18f, -0.12f), At(0.13f, 0.2f, 0.13f), 0f, 0, 1);
                }
                if (beard) m.Pebble(hair, At(side * 0.17f, -0.3f, 0.9f), At(0.21f, 0.09f, 0.11f), 0f, 0, 1);
            }
            if (style == Hair.Bald) m.Pebble(hair, At(0f, -0.02f, -0.2f), At(1.03f, 0.42f, 0.9f), 0f, 0, 2);
            else m.Pebble(hair, At(0f, 0.2f, -0.17f), At(1.05f, 0.98f, 1f), 0.02f, Number, 3);
            if (style == Hair.Long) m.Pebble(hair, At(0f, -0.55f, -0.36f), At(1.08f, 1.45f, 0.62f), 0f, 0, 2);
            if (style == Hair.Bun) m.Pebble(hair, At(0f, 0.95f, -0.72f), At(0.42f, 0.4f, 0.4f), 0.05f, Number, 2);
            if (beard) m.Pebble(hair, At(0f, -0.62f, 0.47f), At(0.68f, 0.62f, 0.5f), 0.04f, Number, 2);
            else m.Tube(new Color("a8504a"), 0.022f * r, 0.022f * r, At(-0.17f, -0.4f, 0.845f), At(0f, -0.46f, 0.845f), At(0.17f, -0.4f, 0.845f));
            m.Place = Model.Turn(At(0f, 0.42f, -0.06f), 0f, -7f);
            Hatted(m, hat, hats, ribbon, r);
            return m;
        }

        private static void Hatted(Model m, Hat hat, Color hats, Color ribbon, float r)
        {
            Vector3 At(float x, float y, float z) { return new Vector3(x, y, z) * r; }
            Vector2 At2(float x, float y) { return new Vector2(x, y) * r; }
            if (hat == Hat.Cap)
            {
                m.Turned(hats, Vector3.Zero, 0.03f, At2(1.03f, -0.05f), At2(1.04f, 0.3f), At2(1.3f, 0.55f), At2(0.95f, 0.72f));
                m.Pebble(Dark, At(0f, 0.02f, 0.92f), At(0.72f, 0.07f, 0.46f), 0f, 0, 2);
                m.Pebble(new Color("e9bd55"), At(0f, 0.27f, 1.07f), At(0.13f, 0.13f, 0.06f), 0f, 0, 1);
            }
            if (hat == Hat.Wool)
            {
                m.Turned(hats, Vector3.Zero, 9f, At2(1.04f, 0f), At2(1.1f, 0.3f), At2(0.95f, 0.8f), At2(0.4f, 1.15f), At2(0.02f, 1.2f));
                m.Turned(hats.Lightened(0.25f), Vector3.Zero, 0.03f, At2(1.1f, -0.08f), At2(1.16f, 0.05f), At2(1.14f, 0.24f));
                m.Pebble(hats.Lightened(0.45f), At(0f, 1.24f, 0f), At(0.27f, 0.25f, 0.27f), 0.08f, 3, 2);
            }
            if (hat == Hat.Straw)
            {
                m.Turned(hats, Vector3.Zero, 0.04f, At2(1.9f, -0.06f), At2(1.9f, 0.02f), At2(1.06f, 0.14f), At2(0.96f, 0.72f), At2(0.55f, 0.86f));
                m.Turned(ribbon, Vector3.Zero, 0.01f, At2(1.15f, 0.12f), At2(1.1f, 0.38f));
            }
        }

        /// <summary>Whoever plays an instrument has both arms at it (Bandstand.cs).</summary>
        partial void Performs();

        private Model Held(Holds what)
        {
            Model m = new Model();
            Color straw = new Color("c99a5b"), wood = new Color("7a5638");
            if (what == Holds.Basket)
            {
                m.Turned(straw, new Vector3(0f, -0.34f, 0f), 0.03f, new Vector2(0.11f, 0f), new Vector2(0.17f, 0.16f), new Vector2(0.14f, 0.17f), new Vector2(0.12f, 0.1f));
                m.Tube(straw.Darkened(0.2f), 0.014f, 0.014f, new Vector3(0f, -0.2f, -0.15f), new Vector3(0f, 0f, 0f), new Vector3(0f, -0.2f, 0.15f));
                for (int i = 0; i < 4; i++) m.Pebble(new Color("dfa254"), new Vector3(0.06f * Mathf.Sin(1.6f * i), -0.17f, 0.07f * Mathf.Cos(1.6f * i)), new Vector3(0.06f, 0.045f, 0.06f), 0.05f, i, 1);
            }
            if (what == Holds.Stick) m.Tube(wood, 0.02f, 0.016f, new Vector3(0f, 0.05f, -0.1f), new Vector3(0f, 0.1f, 0f), new Vector3(0f, 0.02f, 0.03f), new Vector3(0f, -0.62f * (Legs + 0.1f), 0.02f));
            if (what == Holds.Lantern) Space.Lit(m, new Vector3(0f, -0.3f, 0f), 0.6f);
            return m;
        }

        protected override void Live(int tick)
        {
            int own = tick + Number * 37;
            Counts();
            float held = Mathf.Min(1f, 3f * Mathf.Sin(Mathf.Pi * _reach));
            float down = Mathf.Sin(Mathf.Pi * _take * _take * (3f - 2f * _take)), fast = Mathf.Min(1f, Speed / 0.05f), still = 1f - Mathf.Min(1f, Speed / 0.01f);
            _talk = Ease.To(_talk, Talks ? 1f : 0f, 0.12f);
            _sit = Ease.To(_sit, Sits > 0f ? 1f : 0f, 0.1f);
            Shows(own);
            _idle = Ease.To(_idle, _shows == "" && !Talks && _take <= 0f ? still : 0f, 0.04f);
            float rests = Mathf.Clamp(3f * Mathf.Sin(own * (0.009f + 0.005f * Model.Part(Number, 60))), -1f, 1f) * _idle * (1f - 0.7f * _sit); // on which leg: 1 is the left one

            float spread = 0f, deep = 0f, leg = Legs * (Grown ? 0.917f : 0.905f); // whoever is no toy stands on straight legs
            foreach (Foot foot in Feet) spread = Mathf.Max(spread, Mathf.Abs(foot.Ahead));
            _spread = Ease.To(_spread, Mathf.Min(spread, Legs * 0.7f), 0.5f);
            float hips = Legs * ((Grown ? 1.01f : 0.97f) - _stance.W) - _spread * _spread / (1.4f * Legs) - down * Legs * 0.42f + (Grown ? 0.001f : 0.006f) * Mathf.Sin(own * 0.05f) * still - (Grown ? 0.004f : 0.02f) * Legs * Mathf.Abs(rests);
            foreach (Foot foot in Feet) // no standing foot may be further away than a leg is long, as the lower one on a slope is soon
                if (foot.Part >= 1f) deep = Mathf.Max(deep, hips - (foot.At.Y - Position.Y + Legs * 0.1f + Mathf.Sqrt(Mathf.Max(0f, leg * leg - Mathf.Pow(Flat(foot.At - HomeOf(foot)), 2f)))));
            _deep = Mathf.Max(deep, Ease.To(_deep, deep, 0.2f));
            hips -= Mathf.Min(_deep, Legs * 0.5f);
            _lean = Ease.To(_lean, _stoop + 0.16f * fast + 0.3f * Mathf.Clamp(Rise(0.4f) / 0.4f, -0.6f, 0.8f) * (1f - still), 0.1f);
            float step = (Feet[0].Ahead - Feet[1].Ahead) / Legs * (1f - _sit);
            _body.Position = new Vector3(0.45f * _hip * rests, Mathf.Lerp(hips, Sits + 0.1f, _sit), -down * 0.1f - _stoop * 0.1f);
            _body.Rotation = new Vector3(_lean * (1f - 0.4f * _sit) + down * 0.95f + _stance.X, _stance.Y + 0.25f * _turned.X * _idle - 0.16f * step, 0.07f * rests);
            _body.Scale = new Vector3(1f, 1f + 0.008f * Mathf.Sin(own * 0.05f), 1f);
            if (_tails != null)
            {
                _tails.Rotation = new Vector3(-0.85f * _body.Rotation.X, 0f, 0f);
                _tails.Scale = new Vector3(1f, 1f - 0.5f * _sit, 1f + 0.5f * _spread / Legs * (1f - _sit));
            }
            if (_skirt != null) // it hangs straight down, opens with a step, and lies on her knees when she sits
            {
                _skirt.Rotation = new Vector3(-0.85f * _body.Rotation.X, 0f, 0f);
                _skirt.Scale = new Vector3(1f, 1f - 0.65f * _sit, 1f + 0.8f * _spread / Legs * (1f - _sit));
            }

            float around = 2f * Model.Part(Number, 50 + own / 190) - 1f;
            Vector2 looks = (Eyes ?? Near) != null ? Glance(_high - 0.4f) : new Vector2(0.9f * around * Mathf.Abs(around), 0.1f * around) * still;
            _turned = _turned.Lerp(looks, 0.1f);
            float word = Mathf.Sin(tick * 0.31f + Number) * Mathf.Sin(tick * 0.117f), free = 1f - _own;
            _neck.Rotation = new Vector3(_turned.Y * free - _body.Rotation.X * 0.85f + down * 0.35f + 0.06f * word * _talk + _nod.X, _turned.X * (free - 0.25f * _idle) + 0.16f * step + _nod.Y, 0.05f * Mathf.Sin(tick * 0.06f) * _talk - 0.05f * rests + _nod.Z);
            _eyes.Scale = new Vector3(1f, own % 223 < 6 || own % 611 < 5 ? 0.12f : 1f, 1f);
            _mouth.Visible = _talk > 0.3f;
            _mouth.Scale = new Vector3(1f - 0.3f * Mathf.Abs(word), 0.25f + 0.9f * Mathf.Abs(word) * _talk, 1f);

            bool carries = _carries != null && IsInstanceValid(_carries) && _carries.GetParent() == Palm;
            for (int i = 0; i < 2; i++)
            {
                Foot foot = Feet[i];
                float side = i == 0 ? 1f : -1f, swing = Feet[1 - i].Ahead / Legs * (1f - _sit);
                Vector2 arm = new Vector2(-0.85f * swing + 0.04f * Mathf.Sin(own * 0.05f) * _idle, -0.18f - 0.75f * fast * Mathf.Min(1f, Speed / 0.06f) - 0.25f * Mathf.Max(0f, swing));
                bool holds = i == 1 && _holds != Holds.Nothing || i == Empty && carries;
                if (holds) arm = new Vector2(-0.3f * swing - 0.25f, _holds == Holds.Stick && i == 1 ? -0.75f : -0.9f);
                float says = i == Empty && !carries ? _talk : 0.25f * _talk;
                arm = arm.Lerp(new Vector2(-0.45f - 0.22f * Mathf.Sin(tick * 0.09f + Number), -1.35f - 0.35f * Mathf.Sin(tick * 0.14f)), says);
                arm = arm.Lerp(new Vector2(-0.55f, -0.75f), _sit * (1f - says));
                arm = arm.Lerp(new Vector2(-1.25f, -0.15f), i == 1 ? down : 0.3f * down);
                if (i == 1) arm = arm.Lerp(new Vector2(-1.35f + 0.16f * Mathf.Sin(tick * 0.28f), -0.25f), held);
                _bends[i] = _bends[i].Lerp(arm, 0.3f);
                Vector3 upper = new Vector3(_bends[i].X - (_lean - _stoop) * 0.5f - _stoop * 0.8f, 0f, side * 0.13f), fore = new Vector3(_bends[i].Y, 0f, 0f);
                if (_does > 0.01f && !(holds && _shows != "gives") && Gesture(i, side) is (Vector3, Vector3) shown) { upper = upper.Lerp(shown.Upper, _does); fore = fore.Lerp(shown.Fore, _does); }
                _arm[i].Rotation = upper;
                _arm[i].Position = new Vector3(_arm[i].Position.X, _torso * (0.84f + _stance.Z), 0f);
                _elbow[i].Rotation = fore;

                Vector3 sole = Transform.AffineInverse() * foot.At, ankle = sole + new Vector3(0f, Legs * 0.1f, 0f);
                float heel = foot.Part < 1f ? 0.9f * Mathf.Clamp(1f - 1.7f * foot.Part, -0.35f, 1f) * (0.35f + 0.65f * fast) : 0f;
                if (Grown) ankle += Rolls(i, fast, ref heel);
                Vector3 hip = _body.Transform * new Vector3(side * _hip, 0f, 0f);
                _shoe[i].Position = Bend(_thigh[i], _shin[i], hip, ankle, Legs * 0.48f, Legs * 0.44f, 1f) - new Vector3(0f, Legs * 0.1f - 0.045f, 0f);
                _shoe[i].Rotation = new Vector3(heel, 0f, 0f);
            }
            if (Grown) Palms();
            if (_fist != null) Clasps(_shows == "points" ? Pointing : Shown);
            Performs();
            if (_skirt != null) Hangs();
            if (_holds != Holds.Nothing) Hand.Rotation = new Vector3(-_arm[1].Rotation.X - _elbow[1].Rotation.X - _body.Rotation.X, 0f, 0f); // it hangs straight down
            Works(own);
            bool upright = carries || _given < Hands;
            if (_upright && !upright) Palm.Basis = Basis.Identity;
            _upright = upright;
            if (!upright) return;
            Palm.Basis = (_body.Basis * _arm[Empty].Basis * _elbow[Empty].Basis).Orthonormalized().Inverse(); // nothing is spilled
            Node3D thing = _thing ?? (carries ? _carries : null);
            if (thing != null) thing.Transform = thing.Transform.InterpolateWith(_lies, 0.2f);
        }

        /// <summary>What the body does with what it feels: how it stands and where the head goes. The arms do the rest (Gesture).</summary>
        private void Shows(int own)
        {
            Vector4 stance = Vector4.Zero; // how far it leans forward and turns, how high the shoulders are, and how low it stands
            Vector3 nod = Vector3.Zero;
            float owns = 0f; // how much of the head's turning is the feeling's own, and not for what Eyes looks at
            switch (_changes ? "" : _shows)
            {
                case "glad": stance = new Vector4(-0.1f, 0f, 0.05f, 0.05f + 0.05f * Mathf.Sin(_since * 0.24f)); nod = new Vector3(-0.16f, 0f, 0.1f * Mathf.Sin(_since * 0.12f)); break;
                case "sad": stance = new Vector4(0.26f, 0f, -0.08f, 0.02f); nod = new Vector3(0.6f, 0f, 0.03f * Mathf.Sin(own * 0.03f)); owns = 0.7f; break;
                case "angry": stance = new Vector4(0.2f, 0f, 0.06f, 0.02f); nod = new Vector3(0.05f, 0.13f * Mathf.Sin(_since * 0.26f) * (_since % 150 < 72 ? 1f : 0f), 0f); break;
                case "startled": stance = new Vector4(-0.3f, 0f, 0.12f, 0.08f) * (_since < 45 ? 1f : 0.6f); nod = new Vector3(-0.1f, 0f, 0f); break;
                case "looks away": // and now and then a quick look back, whether it was believed
                    bool back = _since % 210 > 170;
                    stance = new Vector4(-0.05f, _aside * 0.4f, 0.07f, 0f); nod = back ? new Vector3(0.12f, -_aside * 0.25f, 0f) : new Vector3(0.3f, _aside * 0.95f, 0f); owns = back ? 0f : 1f; break;
                case "whispers": stance = new Vector4(0.36f, 0.4f * _turned.X, 0.08f, 0.05f); nod = new Vector3(0.05f, 0f, -0.1f); break;
                case "waves": stance = new Vector4(-0.05f, 0f, 0f, 0f); nod = new Vector3(-0.1f, 0f, 0.05f * Mathf.Sin(_since * 0.2f)); break;
                case "points":
                case "gives":
                    Vector3 way = Aim();
                    float to = Mathf.Atan2(way.X, way.Z);
                    stance = new Vector4(_shows == "gives" ? 0.16f : 0.04f, Mathf.Clamp(0.35f * to, -0.6f, 0.6f), 0.02f, 0f);
                    if (_since % 200 > 120) break; // it looks there, and then again at whom it speaks to
                    nod = new Vector3(0f, Mathf.Clamp(0.65f * to, -1f, 1f), 0f); owns = 1f; break;
            }
            stance.X *= 1f - _stoop;
            float by = _shows == "startled" ? 0.35f : 0.13f;
            _stance = _stance.Lerp(stance, by);
            _nod = _nod.Lerp(nod, by);
            _own = Ease.To(_own, owns, by);
        }

        /// <summary>The arm and the forearm of this side, when the feeling has something for them: 0 is the left one.</summary>
        private (Vector3 Upper, Vector3 Fore)? Gesture(int i, float side)
        {
            bool mine = i == (_shows == "gives" ? Empty : Shown);
            float bent = _body.Rotation.X;
            (Vector3, Vector3) Arm(float forward, float aside, float elbow, float inward = 0f) { return (new Vector3(-forward, 0f, side * aside), new Vector3(-elbow, 0f, -side * inward)); }
            switch (_shows)
            {
                case "glad": return Arm(0.75f, 0.75f, 1.75f + 0.2f * Mathf.Sin(_since * 0.24f));
                case "sad": return Arm(bent + 0.05f, 0.02f, 0.12f);
                case "angry": return Arm(-0.35f, 0.85f, 0.25f, 1.65f); // the hands on the hips
                case "startled": return _since < 45 ? Arm(0.35f, 1.25f, 0.5f) : Arm(1.15f, 0f, 2.1f, 0.15f); // flung out, and then before the mouth
                case "looks away": return mine ? Arm(1.9f, 0.45f, 2.35f) : null; // the hand at the back of the neck
                case "whispers": return mine ? Arm(0.95f, 0.1f, 2.25f) : null; // beside the mouth
                case "waves": return mine ? Arm(0.15f, 2.5f + 0.38f * Mathf.Sin(_since * 0.24f), 0.1f) : null;
                case "points":
                case "gives":
                    if (_shows == "gives" ? !mine : i != Pointing) return null;
                    Vector3 way = (_body.Basis.Inverse() * Aim()).Normalized();
                    return (new Vector3(-Mathf.Pi / 2f - Mathf.Asin(way.Y), Mathf.Atan2(way.X, way.Z), 0f), new Vector3(_shows == "gives" ? -0.25f : 0f, 0f, 0f));
                default: return null;
            }
        }

        /// <summary>What is in its fist goes along with this hand.</summary>
        private void Clasps(int i)
        {
            if (_fist.GetParent() != _elbow[i]) _fist.Reparent(_elbow[i], false);
            _fist.Position = Grown ? Grip(i) : Hand.Position;
        }

        private int Empty { get { return _holds == Holds.Nothing ? 1 : 0; } }
        /// <summary>The hand that shows what it feels: the other one, when somebody has given it something.</summary>
        private int Shown { get { return _carries != null && IsInstanceValid(_carries) && _carries.GetParent() == Hand ? 0 : Empty; } }
        /// <summary>It points with the arm on that side, if that hand is free.</summary>
        private int Pointing { get { return Shown == 0 || PointsAt is Vector3 there && (Transform.AffineInverse() * there).X > 0f ? 0 : 1; } }

        /// <summary>From its shoulder to where it points, or to the middle between it and the one whom it gives something.</summary>
        private Vector3 Aim()
        {
            Vector3 shoulder = Vector3.Up * (Sits > 0f ? Sits + 0.1f + _torso * 0.84f : Legs + _torso * 0.84f);
            if (_shows == "gives") return Transform.AffineInverse() * ((Position + _other.Position) * 0.5f + Vector3.Up * 0.3f * (_high + _other._high)) - shoulder;
            return PointsAt is Vector3 there ? Transform.AffineInverse() * there - shoulder : new Vector3(Shown == 0 ? 1f : -1f, 0.25f, 0.2f);
        }

        /// <summary>The skirt begins at the waist, hangs straight down from there, never into the ground, and lies on her knees when she sits. To the front and to the back it is as wide as her legs are.</summary>
        private void Hangs()
        {
            float cut = 0.3f * _torso, low = -0.66f * Legs; // the waist and the hem, as it was made
            Basis upright = new Basis(Vector3.Right, -_body.Rotation.X);
            Transform3D back = (_body.Transform * new Transform3D(upright, Vector3.Zero)).AffineInverse();
            Vector3 waist = upright.Inverse() * new Vector3(0f, cut, 0f);
            float ground = Mathf.Max(0f, Mathf.Max(Rise(0.3f), Rise(-0.3f))) + 0.05f - _body.Position.Y;
            float hem = Mathf.Max(low * (1f - 0.65f * _sit), Mathf.Min(ground, waist.Y - 0.3f * (cut - low))), high = (waist.Y - hem) / (cut - low); // beside a cliff there is still a skirt
            float thick = 0.5f * _wide, front = 0f, behind = 0f, shift = 0f, wide = 1f;
            for (int pass = 0; pass < 2; pass++) // first to the middle of her legs, and then as wide as they need it from there
            {
                for (int i = 0; i < 4; i++)
                {
                    Vector3 at = back * _shin[i / 2].Position, heel = back * _shoe[i / 2].Position;
                    if (i % 2 == 1) at = at.Lerp(heel, Mathf.Clamp((at.Y - hem) / Mathf.Max(0.01f, at.Y - heel.Y), 0f, 1f)); // the knee, and the leg where the hem is
                    float under = waist.Y - at.Y, z = at.Z - waist.Z, made = under / high; // and there it was made so wide, and before each leg so deep:
                    float round = Mathf.Min(1.16f + 0.76f * (made - cut) / Legs, 0.96f + 0.29f * made / (cut + 0.12f * Legs)), aside = Mathf.Abs(at.X) / _wide + 0.1f;
                    float deep = 0.95f * _flat * _wide * Mathf.Sqrt(Mathf.Max(0.3f, round * round - aside * aside));
                    if (pass == 0) { front = Mathf.Max(front, z + thick); behind = Mathf.Max(behind, thick - z); }
                    else if (under > 0f) wide = Mathf.Max(wide, Mathf.Max(z + thick - shift * under, thick - z + shift * under) / deep);
                }
                if (pass == 0) shift = 0.5f * (front - behind) / (waist.Y - hem) * (1f - _sit);
            }
            Vector3 down = new Vector3(0f, high, -shift * high);
            _skirt.Transform = new Transform3D(upright * new Basis(Vector3.Right, down, new Vector3(0f, 0f, Mathf.Lerp(wide, 1f, _sit))), upright * (waist - down * cut));
        }
    }

    /// <summary>A dog, a fox or a cat. Made with _space.Animal(...). It goes as people do, and Sits = true lets it sit down.</summary>
    public sealed partial class Animal : Walker
    {
        public bool Sits;

        private readonly Node3D _body = new Node3D(), _neck = new Node3D(), _tail;
        private readonly Node3D[] _upper = new Node3D[4], _lower = new Node3D[4];
        private readonly Beast _kind;
        private readonly float _long, _thick;
        private float _sit, _tilt, _high;
        private Vector2 _turned;

        protected override float Top { get { return Legs + _thick * 4f + 0.25f; } }

        public Animal(Beast kind, Color color, int number)
        {
            _kind = kind; Number = number;
            (Legs, _long, _thick) = kind switch { Beast.Fox => (0.28f, 0.44f, 0.105f), Beast.Cat => (0.2f, 0.34f, 0.08f), _ => (0.36f, 0.5f, 0.135f) };
            float w = _thick, l = _long;
            Color light = color.Lerp(new Color("fff6e8"), 0.75f), dark = new Color("2c2430"), feet = kind == Beast.Fox ? new Color("4a3230") : color;
            if (Grown) { _tail = new Node3D(); Born(kind, color, number); return; }
            Model.Who = (Colors.Transparent, color); // fur
            AddChild(_body);
            Model m = new Model();
            float all = l * 0.68f + 2.5f * w; // from the rump to the chest in one piece, turned on a lathe that lies
            m.Place = new Transform3D(new Basis(Vector3.Right, Mathf.Pi * 0.5f), new Vector3(0f, 0.01f, -all * 0.5f));
            m.Turned(color, Vector3.Zero, 9f, new Vector2(0.01f, 0f), new Vector2(w * 0.95f, w * 0.25f), new Vector2(w * 1.1f, w * 1.4f), new Vector2(w * 0.94f, all * 0.5f), new Vector2(w * 1.14f, all - w * 1.3f),
                new Vector2(w * 0.95f, all - w * 0.25f), new Vector2(0.01f, all));
            m.Place = Transform3D.Identity;
            m.Pebble(light, new Vector3(0f, -w * 0.25f, l * 0.42f), new Vector3(w * 0.72f, w * 0.95f, w * 1.15f), 0f, 0, 3);
            m.Tube(color, w * 0.85f, w * 0.6f, new Vector3(0f, w * 0.3f, l * 0.42f), new Vector3(0f, w * 1.5f, l * 0.6f));
            Part(m, Vector3.Zero, _body);

            float r = kind == Beast.Dog ? w * 0.92f : w * 1.08f, nose = kind == Beast.Cat ? 1.02f : kind == Beast.Fox ? 1.95f : 1.6f;
            Vector3 At(float x, float y, float z) { return new Vector3(x, y, z) * r; }
            m = new Model();
            m.Pebble(color, Vector3.Zero, At(1f, 0.92f, 1f), 0f, 0, 2);
            m.Tube(light, 0.52f * r, kind == Beast.Dog ? 0.4f * r : 0.24f * r, At(0f, -0.28f, 0.55f), At(0f, -0.34f, nose - 0.25f));
            m.Pebble(dark, At(0f, -0.16f, nose), At(0.17f, 0.13f, 0.13f), 0f, 0, 1);
            for (int side = -1; side <= 1; side += 2)
            {
                m.Pebble(dark, At(side * 0.44f, 0.2f, 0.83f), At(0.12f, 0.15f, 0.08f), 0f, 0, 1);
                m.Place = new Transform3D(new Basis(Vector3.Back, -side * 0.28f), At(side * 0.55f, 0.55f, -0.1f));
                if (kind == Beast.Dog) { m.Place = new Transform3D(new Basis(Vector3.Back, side * 0.3f), At(side * 0.9f, 0.1f, -0.1f)); m.Pebble(color.Darkened(0.25f), At(0f, -0.1f, 0f), At(0.16f, 0.62f, 0.36f), 0f, 0, 2); }
                else m.Turned(color, Vector3.Zero, 0.01f, new Vector2(0.38f, 0f) * r, new Vector2(0.03f, kind == Beast.Fox ? 1f : 0.75f) * r);
                m.Place = Transform3D.Identity;
            }
            _body.AddChild(_neck);
            _neck.Position = new Vector3(0f, w * 1.95f, l * 0.68f);
            Part(m, Vector3.Zero, _neck);

            m = new Model();
            if (kind == Beast.Fox) { m.Tube(color, 0.03f, 0.085f, Vector3.Zero, new Vector3(0f, -0.05f, -0.14f), new Vector3(0f, -0.06f, -0.28f)); m.Pebble(light, new Vector3(0f, -0.05f, -0.38f), new Vector3(0.07f, 0.07f, 0.13f)); }
            else if (kind == Beast.Cat) m.Tube(color, 0.022f, 0.02f, Vector3.Zero, new Vector3(0f, 0.08f, -0.12f), new Vector3(0f, 0.24f, -0.13f), new Vector3(0f, 0.32f, -0.07f));
            else m.Tube(color, 0.04f, 0.022f, Vector3.Zero, new Vector3(0f, 0.1f, -0.1f), new Vector3(0f, 0.22f, -0.1f));
            _tail = Part(m, new Vector3(0f, w * 0.45f, -l * 0.34f - w), _body);

            Feet = new Foot[4];
            Model thigh = new Model(), shin = new Model();
            thigh.Tube(color, w * 0.5f, w * 0.33f, Vector3.Zero, Vector3.Down * Legs * 0.56f);
            shin.Tube(feet, w * 0.33f, w * 0.27f, Vector3.Zero, Vector3.Down * Legs * 0.5f);
            shin.Pebble(kind == Beast.Dog ? light : feet, new Vector3(0f, -Legs * 0.5f, w * 0.12f), new Vector3(w * 0.33f, w * 0.27f, w * 0.45f), 0f, 0, 1);
            Mesh a = thigh.Mesh(), b = shin.Mesh();
            for (int i = 0; i < 4; i++) // the left one in front goes with the right one behind
            {
                int side = i % 2 == 0 ? 1 : -1, front = i < 2 ? 1 : -1;
                Feet[i] = new Foot { Side = side * front > 0 ? 0 : 1, Home = new Vector3(side * w * 0.6f, 0f, front * l * 0.38f) };
                AddChild(_upper[i] = new MeshInstance3D { Mesh = a });
                AddChild(_lower[i] = new MeshInstance3D { Mesh = b });
            }
            Model.Who = null;
        }

        private protected override void Counts() { for (int i = 2; i < 4; i++) Feet[i].Home.Z = Grown ? (Sits ? -0.15f : -0.555f) * Legs : Sits ? -_long * 0.1f : -_long * 0.38f; }

        protected override void Live(int tick)
        {
            int own = tick + Number * 53;
            _sit = Ease.To(_sit, Sits && Speed < 0.005f ? 1f : 0f, 0.1f);
            Counts();
            float fast = Mathf.Min(1f, Speed / 0.06f), half = _long * 0.38f, before = Rise(half), behind = Rise(-half); // on a slope it lies as the slope does
            _tilt = Ease.To(_tilt, Mathf.Atan2(before - behind, 2f * half), 0.3f);
            _high = Ease.To(_high, (before + behind) / 2f, 0.3f);
            (float sinks, float leans, float lifts) = Grown ? (0.4f, 0.95f, _kind == Beast.Fox ? 1.15f : _kind == Beast.Cat ? 0.35f : 0.6f) : (0.34f, 0.72f, 0.3f); // how it sits, and its tail above the ground
            _body.Position = new Vector3(0f, _high + Legs * (0.98f - sinks * _sit) + 0.02f * fast * Mathf.Sin(Mathf.Pi * 2f * Feet[0].Part), 0f);
            _body.Rotation = new Vector3(-_tilt - leans * _sit + 0.05f * fast * Mathf.Sin(Mathf.Pi * 2f * Feet[1].Part), 0f, 0f);
            _turned = _turned.Lerp(Glance(Legs + 0.25f) + (Eyes == null ? new Vector2(0.8f * (Model.Part(Number, 50 + own / 130) - 0.5f) * (1f - fast), 0f) : Vector2.Zero), 0.1f);
            _neck.Rotation = new Vector3(_turned.Y + _tilt + leans * _sit + 0.04f * Mathf.Sin(own * 0.06f), _turned.X, 0f);
            float wags = _kind == Beast.Dog ? 0.5f * Mathf.Sin(own * 0.32f) : 0.25f * Mathf.Sin(own * 0.05f);
            _tail.Rotation = new Vector3(lifts * _sit, wags, 0f);
            Transform3D back = Transform.AffineInverse();
            for (int i = 0; i < 4; i++)
            {
                if (Grown) { Steps(i, _body.Transform * _joint[i], back * Feet[i].At + Vector3.Up * 0.083f * Legs); continue; }
                Vector3 hip = _body.Transform * new Vector3(Feet[i].Home.X, -_thick * 0.2f, (i < 2 ? 1f : -1f) * _long * 0.38f);
                Bend(_upper[i], _lower[i], hip, back * Feet[i].At + Vector3.Up * 0.03f, Legs * 0.56f, Legs * 0.5f, i < 2 ? -1f : 1f);
            }
            if (Grown) Poses();
        }
    }

    /// <summary>It sails round its place, comes down to where it sits, and flies on. Made with _space.Gull(...).</summary>
    public sealed partial class Gull : Node3D, ILive
    {
        private readonly Vector3 _around;
        private readonly Vector3? _seat;
        private readonly float _far;
        private readonly int _number;
        private readonly Node3D[] _wing = new Node3D[2];
        private float _yaw;

        public Gull(Vector3 around, float far, Vector3? seat, int number)
        {
            _around = around; _far = far; _seat = seat; _number = number;
            Color white = new Color("fbfaf4"), grey = new Color("a9b7c4"), beak = new Color("eda23c"), dark = new Color("3a3a44");
            Model m = new Model();
            m.Pebble(white, Vector3.Zero, new Vector3(0.085f, 0.085f, 0.21f));
            m.Pebble(white, new Vector3(0f, 0.085f, 0.17f), new Vector3(0.062f, 0.062f, 0.07f));
            m.Tube(beak, 0.02f, 0.01f, new Vector3(0f, 0.08f, 0.22f), new Vector3(0f, 0.065f, 0.29f));
            m.Raised(white, new Vector3(0f, 0.01f, -0.24f), 0.02f, 0.008f, Model.Rect(0.1f, 0.16f));
            for (int side = -1; side <= 1; side += 2)
            {
                m.Pebble(dark, new Vector3(side * 0.045f, 0.1f, 0.205f), Vector3.One * 0.012f, 0f, 0, 1);
                m.Tube(beak, 0.01f, 0.01f, new Vector3(side * 0.03f, -0.06f, 0f), new Vector3(side * 0.03f, -0.17f, 0f));
            }
            Part(m, this);
            for (int i = 0; i < 2; i++)
            {
                float side = i == 0 ? 1f : -1f;
                m = new Model();
                m.Raised(grey, Vector3.Zero, 0.018f, 0.007f, new[] { new Vector2(0f, -0.07f), new Vector2(0f, 0.08f), new Vector2(side * 0.24f, 0.13f), new Vector2(side * 0.44f, 0.03f), new Vector2(side * 0.42f, -0.06f), new Vector2(side * 0.22f, -0.03f) });
                m.Raised(dark, Vector3.Zero, 0.018f, 0.007f, new[] { new Vector2(side * 0.44f, 0.03f), new Vector2(side * 0.62f, -0.13f), new Vector2(side * 0.42f, -0.06f) });
                _wing[i] = Part(m, this);
                _wing[i].Position = new Vector3(side * 0.05f, 0.04f, 0.02f);
            }
        }

        private static Node3D Part(Model model, Node3D under)
        {
            MeshInstance3D made = new MeshInstance3D { Mesh = model.Mesh() };
            under.AddChild(made);
            return made;
        }

        public void Past(int tick) { }

        public void Step(int tick)
        {
            const int Round = 1500;
            int own = tick + _number * 311, now = own % Round;
            float way = _number % 2 == 0 ? 1f : -1f, turn = way * own * 0.011f + _number, far = _far * (0.8f + 0.2f * Mathf.Sin(own * 0.004f));
            Vector3 flies = _around + new Vector3(Mathf.Sin(turn) * far, 0.12f * _far * Mathf.Sin(own * 0.013f), Mathf.Cos(turn) * far * 0.7f);
            float sits = _seat == null ? 0f : Mathf.SmoothStep(0f, 1f, Mathf.Clamp(Mathf.Min(now - 760f, 1500f - now) / 150f, 0f, 1f));
            Vector3 to = _seat is Vector3 seat ? flies.Lerp(seat + Vector3.Up * 0.17f, sits) : flies, moved = to - Position;
            Position = to;
            bool still = sits > 0.999f;
            if (!still && new Vector2(moved.X, moved.Z).Length() > 0.002f) _yaw = Mathf.LerpAngle(_yaw, Mathf.Atan2(moved.X, moved.Z), 0.15f);
            Rotation = new Vector3(0f, _yaw + (still ? 0.5f * (Model.Part(_number, own / 160) - 0.5f) : 0f), still ? 0f : -way * 0.35f * (1f - sits));
            float beats = sits > 0f ? 1f : Mathf.Clamp(Mathf.Sin(own * 0.017f) * 3f - 1f, 0f, 1f), flap = still ? 0f : 0.14f + Mathf.Sin(own * 0.33f) * 0.6f * beats;
            for (int i = 0; i < 2; i++)
            {
                float side = i == 0 ? 1f : -1f;
                _wing[i].Rotation = new Vector3(0f, still ? side * 1.45f : 0f, still ? side * -0.25f : side * flap);
                _wing[i].Scale = still ? new Vector3(0.55f, 1f, 1f) : Vector3.One;
            }
        }
    }

    public sealed partial class Space
    {
        private readonly System.Collections.Generic.List<Walker> _folk = new System.Collections.Generic.List<Walker>();

        /// <summary>A person. The number chooses what you do not say; whoever is to be known again gets their own coat and hat.</summary>
        public Figure Figure(Build build, int number, Color? coat = null, Color? trousers = null, Color? skin = null, Color? hairs = null, Hair? hair = null,
            Hat hat = Hat.None, Color? hats = null, Color? scarf = null, bool beard = false, Color? skirt = null, Holds holds = Holds.Nothing)
        {
            Figure made = new Figure(build, number, coat, trousers, skin, hairs, hair, hat, hats, scarf, beard, skirt, holds) { Ground = High, Others = _folk };
            _folk.Add(made);
            AddChild(made);
            if (holds == Holds.Lantern) Shines(new Vector3(0f, -0.15f, 0.1f), 5f, made.Hand);
            return Alive(made);
        }

        /// <summary>A dog, a fox, a cat. In each Live: _dog.Go(place).</summary>
        public Animal Animal(Beast kind, Color? color = null, int number = 1)
        {
            Animal made = new Animal(kind, color ?? new Color(kind == Beast.Fox ? "d9702f" : kind == Beast.Cat ? "8a8794" : "c08a55"), number) { Ground = High, Others = _folk };
            _folk.Add(made);
            AddChild(made);
            return Alive(made);
        }

        /// <summary>A gull sails around this place, so far from it. seat: where it comes down now and then. It needs nothing in Live.</summary>
        public Gull Gull(Vector3 around, float far, Vector3? seat = null, int number = 1)
        {
            Gull made = new Gull(around, far, seat, number);
            AddChild(made);
            return Alive(made);
        }
    }
}
