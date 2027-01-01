// The rooms of the rules (Assets/Sim/Chamber.cs) in the picture, as in a doll's house: the wall in front is left out. One line in Live, behind Hour and Follow:
//   _space.In(g.In, _girl);                  g.In is the Indoors of the rules. It gets dark for a moment, and she is in there or out again: the light of that hour falls
//                                            through the windows, in the evening lamps and stove are lit, the camera sees the whole room, the wind outside is muffled
//   _girl.Go(_space.At(g.In, g.X, g.Z));     where she is, in there or on the land. _space.At(Isle.Bakery, x, z) is a place in that room, for who lives there
//   _space.In(Isle.Bakery, _baker);          in Begin, or in Live when he comes and goes: he is in that room. With null he is outside
//   _space.Between(_girl.Head, _baker.Head)  works in there, too, and from the front
//   _space.Room(Isle.Bakery, wall, floor)    in Begin, only for colours of your own. It gives back the room: Put(model, at, 0f, that) puts something of the game's into it
// What is not in the room where she is costs nothing, and nobody sees it; whoever is outside goes on with their day all the same.
// The sounds of a room are its own: the fire, the clocks. What the game plays with Sounds.Loop is outside: say inside: true when it is not.

using System;
using System.Collections.Generic;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Space
    {
        private const float Tall = 2.6f, Low = 1.05f, Thick = 0.2f, Sill = 0.92f, Head = 2.08f; // of the walls, in a room under the roof of its sides, and of the windows

        private sealed class Inner
        {
            public Chamber Of;
            public Node3D Root;
            public Color Wall, Floor;
            public Model Model = new Model();
            public readonly List<Transform3D> Hands = new List<Transform3D>();
            public readonly List<(OmniLight3D Light, float Strong, bool Fire)> Lights = new List<(OmniLight3D, float, bool)>();
            public MultiMesh Clocks;
            public int Made; // so many of its parts are in the model already
            public Vector3 Out = Vector3.Forward; // from which side the day comes in
            public float Top = Tall;
            public bool Own; // a clock that has a name ticks for itself: an even beat of the others would drown that it limps
        }

        private readonly Dictionary<Chamber, Inner> _chambers = new Dictionary<Chamber, Inner>();
        private Node _apart; // no Node3D: so the rooms are seen while all the rest is not
        private Inner _chamber;
        private DirectionalLight3D _ray, _fill;
        private (Godot.Environment.BGMode Mode, Color Color, bool Fog) _open;
        private ShaderMaterial _view, _flames;
        private float _lit, _heads;
        private int _inside = -9;

        // ---- what is called

        /// <summary>In Live, after Hour and Follow: where she is, in a room or outside, with all that belongs to it.</summary>
        public void In(Indoors way, Walker her)
        {
            if (!Ease.Ago) foreach (Chamber room in way.Rooms) if (Builds(The(room), 1)) break; // a little in each tick, so that no door has to wait
            const float Half = Indoors.Takes / 2f;
            View.Gone = way.Going == 0 ? 0f : Mathf.SmoothStep(0f, 1f, 1f - Mathf.Abs(way.Going - Half) / Half);
            In(way.Here, her);
            if (Ease.Ago) return;
            if (way.Going == Indoors.Takes - 1 && _heard.IsCompleted) View.Sounds.Play(Heard.Latch, 1f, 0.35f);
            if (way.Here != _chamber?.Of) Enter(way.Here == null ? null : The(way.Here));
            if (_chamber == null) return;
            _inside = View.Tick;
            Glances(her.Position, way.Arrived);
            Burns(View.Tick);
        }

        /// <summary>Somebody is in that room from now on, or with null outside. Where they stand there says Go(_space.At(room, x, z)).</summary>
        public void In(Chamber room, Walker who)
        {
            Node3D to = room == null ? this : The(room).Root;
            if (who.GetParent() != to) who.Moves(to, room == null ? High : null);
        }

        /// <summary>A place in a room.</summary>
        public Vector3 At(Chamber room, int x, int z, float above = 0f) { return new Vector3(x / 1000f, above, z / 1000f); }
        /// <summary>Where she is, in there or on the land.</summary>
        public Vector3 At(Indoors way, int x, int z, float above = 0f) { return way.Here == null ? At(x, z, above) : At(way.Here, x, z, above); }

        /// <summary>The room itself, to put something into. wall, floor: in Begin, when they shall have other colours than its Trade gives them.</summary>
        public Node3D Room(Chamber room, Color? wall = null, Color? floor = null)
        {
            Inner it = The(room);
            (it.Wall, it.Floor) = (wall ?? it.Wall, floor ?? it.Floor);
            return it.Root;
        }

        // ---- how it is made

        private Inner The(Chamber room)
        {
            if (_chambers.TryGetValue(room, out Inner there)) return there;
            if (_apart == null) AddChild(_apart = new Node());
            _heard ??= System.Threading.Tasks.Task.Run(() => new[] { Heard.Latch, Heard.Tock, Heard.Embers });
            (Color wall, Color floor) = room.Trade switch
            {
                Trade.Clocks => (new Color("7fa097"), new Color("a87850")),
                Trade.Bakery => (new Color("f1dcb8"), new Color("c08a6a")),
                Trade.Tavern => (new Color("c9925f"), new Color("8f6242")),
                _ => (new Color("dcc7a8"), new Color("b98a5c")),
            };
            Inner made = new Inner { Of = room, Root = new Node3D { Visible = false }, Wall = wall, Floor = floor };
            made.Top = room.Slant ? Low + 0.5f * room.Wide / 1000f * Slope : Tall;
            _apart.AddChild(made.Root);
            return _chambers[room] = made;
        }

        private const float Slope = 0.85f; // how steep the roof over an attic is

        /// <summary>So many parts more. False: it is done already.</summary>
        private bool Builds(Inner it, int parts)
        {
            Spot[] all = it.Of.All;
            if (it.Model == null) return false;
            for (; parts > 0 && it.Made <= all.Length; parts--, it.Made++)
            {
                it.Model.Place = Transform3D.Identity;
                if (it.Made == 0) { Shell(it); continue; }
                Spot one = all[it.Made - 1];
                if (one.Is == Built.Window || one.Is == Built.Door || one.Is == Built.Roof) continue;
                if (one.Name != null && (one.Is == Built.Clock || one.Is == Built.TallClock)) { Clock(it.Of, one.Name); continue; } // one of its own, that can be wrong and be set (Clocks.cs)
                Vector3 at = new Vector3(one.X / 1000f, 0f, one.Z / 1000f);
                it.Model.Place = Model.Turn(at, one.Turn);
                if (it.Of.Slant && one.Is == Built.Lamp) { Hanging(it.Model, it.Top); continue; }
                Furnish(it.Model, one, it.Of.Trade, it.Hands, it.Of.Slant && one.Turn != 0);
            }
            if (it.Made <= all.Length) return true;
            Lights(it);
            Put(it.Model, Vector3.Zero, 0f, it.Root);
            it.Model = null;
            return true;
        }

        private float Roof(Inner it, float x) { return it.Of.Slant ? it.Top - Mathf.Abs(x) * Slope : Tall; }

        private void Shell(Inner it)
        {
            Model m = it.Model; Chamber room = it.Of;
            float w = room.Wide / 1000f, d = room.Deep / 1000f;
            Color beam = Walnut.Lerp(it.Floor, 0.15f);
            // The floor, with its edge in front
            m.Block(beam.Darkened(0.25f), new Vector3(0f, -0.3f, 0f), new Vector3(w + 2f * Thick, 0.24f, d + 2f * Thick), 0.02f);
            if (room.Trade == Trade.Bakery)
            {
                int across = Mathf.RoundToInt(w / 0.55f), deep = Mathf.RoundToInt(d / 0.55f);
                for (int i = 0; i < across; i++) for (int j = 0; j < deep; j++)
                    m.Block(it.Floor.Lerp((i + j) % 2 == 0 ? Linen : Brick, 0.22f).Darkened(0.08f * Model.Part(i, j)), new Vector3(w * ((i + 0.5f) / across - 0.5f), -0.06f, d * ((j + 0.5f) / deep - 0.5f)), new Vector3(w / across - 0.014f, 0.06f, d / deep - 0.014f), 0.01f);
            }
            else
            {
                int boards = Mathf.RoundToInt(w / 0.27f);
                for (int i = 0; i < boards; i++)
                {
                    float joint = d * (0.5f * Model.Part(i, 3) - 0.25f);
                    for (int part = 0; part < 2; part++)
                    {
                        float from = part == 0 ? -0.5f * d : joint, to = part == 0 ? joint : 0.5f * d + 0.1f;
                        m.Block(it.Floor.Lightened(0.1f * Model.Part(i, part + 5)).Darkened(0.12f * Model.Part(i, part + 8)), new Vector3(w * ((i + 0.5f) / boards - 0.5f), -0.06f, 0.5f * (from + to)), new Vector3(w / boards - 0.01f, 0.06f, to - from - 0.008f), 0.008f);
                    }
                }
            }
            // The three walls, with their openings. Under a roof the two sides are low, and the roof leans on them
            Transform3D back = Model.Turn(new Vector3(0f, 0f, -0.5f * d), 0f);
            Wall(it, back, 0, w, x => Roof(it, x), 0f);
            foreach (int turn in new[] { 90, 270 })
            {
                Transform3D side = Model.Turn(new Vector3(turn == 90 ? -0.5f * w : 0.5f * w, 0f, 0f), turn);
                if (!room.Slant) { Wall(it, side, turn, d, x => Tall, 0f); continue; }
                Wall(it, side, -turn, d, x => Low, 0f);
                float lean = Mathf.Atan(1f / Slope), far = new Vector2(0.5f * w, 0.5f * w * Slope).Length() - 0.05f;
                Wall(it, side * new Transform3D(new Basis(Vector3.Right, lean), new Vector3(0f, Low, 0f)), turn, d, x => far, Low);
            }
            // Beams
            m.Place = Transform3D.Identity;
            if (room.Slant)
            {
                for (int side = -1; side <= 1; side += 2)
                    for (int k = 0; k < 3; k++)
                    {
                        float z = -0.5f * d + 0.09f + k * (d - 0.2f) * 0.5f;
                        if (Near(room, side < 0 ? 90 : 270, z)) continue;
                        m.Tube(beam, 0.07f, 0.07f, new Vector3(side * (0.5f * w - 0.02f), Low, z), new Vector3(side * 0.05f, it.Top - 0.06f, z));
                    }
                m.Block(beam, new Vector3(0f, it.Top - 0.2f, 0f), new Vector3(0.14f, 0.16f, d), 0.02f);
                m.Block(beam, new Vector3(0f, Mathf.Max(2.05f, it.Top - 0.75f), -0.5f * d + 0.08f), new Vector3((it.Top - Mathf.Max(2.05f, it.Top - 0.75f)) / Slope * 2f, 0.14f, 0.14f), 0.02f);
            }
            else
            {
                m.Block(beam, new Vector3(0f, Tall - 0.14f, -0.5f * d + 0.07f), new Vector3(w, 0.18f, 0.16f), 0.02f);
                for (int side = -1; side <= 1; side += 2)
                {
                    m.Block(beam, new Vector3(side * (0.5f * w - 0.07f), Tall - 0.14f, 0f), new Vector3(0.16f, 0.18f, d + 0.04f), 0.02f);
                    m.Block(beam.Lightened(0.03f), new Vector3(side * (0.5f * w - 0.06f), 0f, -0.5f * d + 0.06f), new Vector3(0.15f, Tall, 0.15f), 0.02f);
                }
                m.Block(beam.Lightened(0.04f), new Vector3(0f, Tall - 0.2f, -0.06f * d), new Vector3(w + 0.1f, 0.2f, 0.18f), 0.025f); // what the lamps hang from
                for (float x = -0.5f * w + 1.05f; x < 0.5f * w - 0.5f; x += 1.05f) m.Block(beam.Darkened(0.05f), new Vector3(x, Tall - 0.1f, -0.5f * d + 0.34f), new Vector3(0.13f, 0.16f, 0.7f), 0.02f); // the joists are cut off, so that one sees in
            }
        }

        private static bool Near(Chamber room, int turn, float along) { return Array.Exists(room.All, one => one.Is == Built.Window && one.Turn == turn && Mathf.Abs(one.Z / 1000f - along) < one.Wide / 2000f + 0.15f); }

        /// <summary>One wall, seen from its inside: in front of it is +z, and it goes up as far as top says. Around doors and windows it is left out.</summary>
        private void Wall(Inner it, Transform3D place, int turn, float wide, Func<float, float> top, float from)
        {
            Model m = it.Model;
            m.Place = place;
            Color panel = it.Of.Trade == Trade.Tavern ? Walnut.Lightened(0.08f) : it.Of.Trade == Trade.Clocks ? Oak.Darkened(0.05f) : it.Wall.Darkened(0.1f);
            List<(float At, float Half, float Foot, float Head, Spot One)> holes = new List<(float, float, float, float, Spot)>();
            foreach (Spot one in it.Of.All)
            {
                if (one.Turn != Math.Abs(turn) || one.Is != Built.Window && (one.Is != Built.Door || turn < 0)) continue;
                if (one.Is == Built.Window && turn < 0) continue; // that one is in the roof above
                float at = (place.AffineInverse() * new Vector3(one.X / 1000f, 0f, one.Z / 1000f)).X;
                if (turn == 0) at = one.X / 1000f; else at = (turn == 90 ? -1f : 1f) * one.Z / 1000f;
                float foot = one.Is == Built.Door ? 0f : from > 0f ? 0.3f : Sill, head = one.Is == Built.Door ? 2.04f : from > 0f ? 1.35f : Head;
                holes.Add((at, 0.5f * one.Wide / 1000f, foot, head, one));
            }
            holes.Sort((a, b) => a.At.CompareTo(b.At));
            void Piece(float a, float b, float foot, Func<float, float> high, Color color)
            {
                if (b - a < 0.01f) return;
                List<Vector2> line = new List<Vector2> { new Vector2(a, foot), new Vector2(b, foot), new Vector2(b, high(b)) };
                if (a < 0f && b > 0f) line.Add(new Vector2(0f, high(0f)));
                line.Add(new Vector2(a, high(a)));
                m.Cut(color, new Vector3(0f, 0f, -0.5f * Thick), Thick, 0.0015f, line.ToArray());
            }
            float done = -0.5f * wide - (turn == 0 ? Thick : 0f), end = -done;
            bool paneled = from == 0f && turn >= 0 && it.Of.Trade != Trade.Bakery;
            void Panel(float a, float b)
            {
                int many = Mathf.Max(1, Mathf.RoundToInt((b - a) / 0.24f));
                if (!paneled || b - a < 0.05f) return;
                for (int i = 0; i < many; i++) m.Block(panel.Lightened(0.05f * Model.Part(i + turn, 7)), new Vector3(a + (i + 0.5f) * (b - a) / many, 0f, 0.012f), new Vector3((b - a) / many - 0.008f, 0.86f, 0.03f), 0.006f);
                m.Block(panel.Lightened(0.08f), new Vector3(0.5f * (a + b), 0.85f, 0.02f), new Vector3(b - a, 0.05f, 0.06f), 0.015f);
            }
            foreach ((float at, float half, float foot, float head, Spot one) in holes)
            {
                Piece(done, at - half, 0f, top, it.Wall); Panel(Mathf.Max(done, -0.5f * wide), at - half);
                Piece(at - half, at + half, 0f, x => foot, it.Wall); if (foot > 0f) Panel(at - half, at + half);
                Piece(at - half, at + half, head, top, it.Wall);
                done = at + half;
                if (one.Is == Built.Door) DoorLeaf(m, at, half); else Opening(it, m, at, half, foot, head, place, one, from > 0f);
            }
            Piece(done, end, 0f, top, it.Wall); Panel(done, 0.5f * wide);
            if (from == 0f) foreach ((float a, float b) in Between(holes.FindAll(one => one.Foot == 0f).ConvertAll(one => (one.At, one.Half)), 0.5f * wide)) m.Block(Walnut, new Vector3(0.5f * (a + b), 0f, 0.025f), new Vector3(b - a, 0.1f, 0.05f), 0.012f);
        }

        private static IEnumerable<(float, float)> Between(List<(float At, float Half)> holes, float half)
        {
            float done = -half;
            foreach ((float at, float wide) in holes) { yield return (done, at - wide - 0.08f); done = at + wide + 0.08f; }
            yield return (done, half);
        }

        private static void DoorLeaf(Model m, float x, float half)
        {
            Color wood = Oak.Darkened(0.1f), frame = Walnut;
            m.Block(wood.Darkened(0.2f), new Vector3(x, 0f, -0.14f), new Vector3(2f * half, 2.04f, 0.08f), 0.004f);
            for (int i = 0; i < 5; i++) m.Block(wood.Lightened(0.07f * (i % 2)), new Vector3(x - half + (i + 0.5f) * 0.4f * half, 0.02f, -0.07f), new Vector3(0.4f * half - 0.01f, 2f, 0.05f), 0.01f);
            foreach (float y in new[] { 0.35f, 1.55f }) m.Block(Steel, new Vector3(x - 0.25f * half, y, -0.035f), new Vector3(1.4f * half, 0.06f, 0.02f), 0.008f);
            m.Pebble(Brass, new Vector3(x + half - 0.12f, 0.98f, -0.01f), Vector3.One * 0.04f, 0f, 0, 1);
            for (int side = -1; side <= 1; side += 2) m.Block(frame, new Vector3(x + side * (half + 0.04f), 0f, 0.02f), new Vector3(0.11f, 2.06f, 0.1f), 0.02f);
            m.Block(frame, new Vector3(x, 2.03f, 0.02f), new Vector3(2f * half + 0.24f, 0.13f, 0.12f), 0.02f);
            m.Block(Clay.Darkened(0.25f), new Vector3(x, 0f, 0.5f), new Vector3(1.7f * half, 0.02f, 0.5f), 0.008f); // a mat
        }

        private void Opening(Inner it, Model m, float x, float half, float foot, float head, Transform3D place, Spot one, bool roof)
        {
            Color frame = it.Of.Trade == Trade.Tavern ? Walnut.Lightened(0.1f) : Linen;
            float high = head - foot, middle = 0.5f * (foot + head);
            for (int side = -1; side <= 1; side += 2)
            {
                m.Block(frame, new Vector3(x + side * (half - 0.02f), foot, -0.07f), new Vector3(0.07f, high, 0.2f), 0.012f);
                m.Block(frame, new Vector3(x + side * (half + 0.045f), foot - 0.06f, 0.015f), new Vector3(0.1f, high + 0.12f, 0.05f), 0.014f);
            }
            m.Block(frame, new Vector3(x, foot - 0.02f, -0.07f), new Vector3(2f * half, 0.06f, 0.2f), 0.01f);
            m.Block(frame, new Vector3(x, head - 0.04f, -0.07f), new Vector3(2f * half, 0.06f, 0.2f), 0.01f);
            m.Block(frame, new Vector3(x, head + 0.02f, 0.015f), new Vector3(2f * half + 0.2f, 0.1f, 0.06f), 0.014f);
            for (int i = 1, bars = Mathf.Max(2, Mathf.RoundToInt(half / 0.28f)); i < bars; i++) m.Block(frame, new Vector3(x - half + 2f * half * i / bars, foot, -0.1f), new Vector3(0.045f, high, 0.05f), 0.008f);
            m.Block(frame, new Vector3(x, foot + high * 0.56f, -0.1f), new Vector3(2f * half, 0.045f, 0.05f), 0.008f);
            if (!roof)
            {
                m.Block(frame.Darkened(0.05f), new Vector3(x, foot - 0.07f, 0.09f), new Vector3(2f * half + 0.28f, 0.05f, 0.24f), 0.015f);
                Transform3D stands = m.Place;
                m.Place = stands * Model.Turn(new Vector3(x, foot - 0.02f, 0.08f), 0f);
                int n = one.X / 100 + one.Z / 100;
                Thing(m, 11, new Vector3(-half * 0.55f, 0f, 0.02f), n + 2); if (Model.Part(n, 2) < 0.6f) Thing(m, it.Of.Trade == Trade.Clocks ? 5 : 2, new Vector3(half * 0.55f, 0f, 0.02f), n);
                m.Place = stands;
                if (it.Of.Trade != Trade.Clocks) // curtains
                {
                    Color cloth = Pick(Fabrics, (int)it.Of.Trade + 4).Lerp(Linen, 0.3f);
                    m.Tube(Brass, 0.014f, 0.014f, new Vector3(x - half - 0.26f, head + 0.13f, 0.1f), new Vector3(x + half + 0.26f, head + 0.13f, 0.1f));
                    for (int side = -1; side <= 1; side += 2)
                        for (int i = 0; i < 4; i++) m.Tube(cloth.Darkened(0.07f * (i % 2)), 0.032f, 0.05f, new Vector3(x + side * (half + 0.2f - 0.075f * i), head + 0.12f, 0.1f), new Vector3(x + side * (half + 0.17f - 0.045f * i), middle - 0.1f, 0.11f), new Vector3(x + side * (half + 0.2f - 0.06f * i), foot - 0.2f, 0.1f));
                }
            }
            // The sky of the hour behind it
            _view ??= new ShaderMaterial { Shader = new Shader { Code = ViewCode } };
            MeshInstance3D sky = Put(new QuadMesh { Size = new Vector2(2f * half + 0.1f, high + 0.1f) }, _view, Vector3.Zero, it.Root, false);
            sky.Transform = place * new Transform3D(Basis.Identity, new Vector3(x, middle, -Thick - 0.01f));
            if (it.Out == Vector3.Forward && one.Turn != 0 || one.Turn == 0) it.Out = one.Turn == 0 ? new Vector3(0f, 0f, -1.001f) : new Vector3(one.Turn == 90 ? -1f : 1f, 0f, 0f);
            OmniLight3D day = new OmniLight3D { Position = place * new Vector3(x, middle + 0.1f, 0.55f), OmniRange = 3.6f, OmniAttenuation = 1.2f, LightEnergy = 0f };
            it.Root.AddChild(day);
            it.Lights.Add((day, half * 1.3f, false));
        }

        private void Lights(Inner it)
        {
            Chamber room = it.Of;
            float w = room.Wide / 1000f, d = room.Deep / 1000f;
            void Warm(Vector3 at, float far, float strong, Color color, bool fire, bool shadow)
            {
                OmniLight3D made = new OmniLight3D { Position = at, OmniRange = far, OmniAttenuation = 1.1f, LightColor = color, LightEnergy = 0f, ShadowEnabled = shadow, ShadowBlur = 1.8f, ShadowOpacity = 0.8f };
                it.Root.AddChild(made);
                it.Lights.Add((made, strong, fire));
            }
            _flames ??= new ShaderMaterial { Shader = new Shader { Code = FlameCode } };
            foreach (Spot one in room.All)
            {
                Transform3D there = Model.Turn(new Vector3(one.X / 1000f, 0f, one.Z / 1000f), one.Turn);
                if (one.Is == Built.Lamp) Warm(there * new Vector3(0f, 1.92f, 0f), 5.6f, 2.2f, new Color("ffc47c"), false, true);
                else if (one.Is == Built.Workbench) Warm(there * new Vector3(one.Wide / 2000f - 0.35f, 1.17f, 0.05f), 2f, 0.9f, new Color("ffc884"), false, false);
                else if (one.Is == Built.Stove)
                {
                    bool open = room.Trade == Trade.Bakery || room.Trade == Trade.Tavern;
                    float wide = open ? Mathf.Min(1.05f, one.Wide * 0.00055f) : 0.42f, high = open ? 0.72f : 0.42f;
                    Warm(there * new Vector3(0f, 0.55f, one.Deep / 2000f + 0.35f), open ? 4f : 3f, open ? 1.5f : 1.1f, new Color("ff8a44"), true, false);
                    MeshInstance3D flames = Put(new QuadMesh { Size = new Vector2(wide * 0.95f, high * 0.95f) }, _flames, Vector3.Zero, it.Root, false);
                    flames.Transform = there * new Transform3D(Basis.Identity, new Vector3(0f, (open ? 0.3f : 0.26f) + 0.49f * high, one.Deep / 2000f + 0.055f));
                }
            }
            // What is left out of the picture keeps the sun out all the same
            void Shade(Vector3 at, Vector3 size) { MeshInstance3D made = Put(new BoxMesh { Size = size }, null, at, it.Root); made.CastShadow = GeometryInstance3D.ShadowCastingSetting.ShadowsOnly; }
            Shade(new Vector3(0f, 0.5f * it.Top, 0.5f * d + 0.35f), new Vector3(w + 1f, it.Top + 0.4f, 0.1f));
            if (!room.Slant) Shade(new Vector3(0f, Tall + 0.06f, 0f), new Vector3(w + 0.8f, 0.1f, d + 0.8f));
            if (it.Hands.Count == 0) return;
            Model hands = new Model(); // a long and a short one, drawn by one MultiMesh: each is turned by the hour
            hands.Cut(Steel.Darkened(0.2f), new Vector3(0f, 0f, 0f), 0.03f, 0.002f, new Vector2(-0.05f, -0.16f), new Vector2(0.05f, -0.16f), new Vector2(0.022f, 1f), new Vector2(-0.022f, 1f));
            it.Clocks = new MultiMesh { TransformFormat = MultiMesh.TransformFormatEnum.Transform3D, Mesh = hands.Mesh(), InstanceCount = it.Hands.Count * 2 };
            it.Root.AddChild(new MultiMeshInstance3D { Multimesh = it.Clocks, CastShadow = GeometryInstance3D.ShadowCastingSetting.Off });
        }

        // ---- in there

        private void Enter(Inner to)
        {
            if (_chamber == null) _open = (Air.BackgroundMode, Air.BackgroundColor, Air.FogEnabled);
            else _chamber.Root.Visible = false;
            _chamber = to;
            Visible = to == null;
            View.Sounds.Indoors = to != null;
            _placed = false; _up = -1f; _stale = true;
            _clear = 0f;
            foreach (ShaderMaterial one in _goes) one.SetShaderParameter(HerName, Vector4.Zero);
            if (_ray != null) _ray.Visible = _fill.Visible = to != null;
            if (to == null) { (Air.BackgroundMode, Air.BackgroundColor, Air.FogEnabled) = _open; if (_hour < 0f) Plain(); return; }
            while (Builds(to, 99)) { }
            to.Root.Visible = true;
            if (_ray == null)
            {
                _ray = new DirectionalLight3D { ShadowEnabled = true, ShadowBlur = 0.9f, ShadowOpacity = 1f, DirectionalShadowMode = DirectionalLight3D.ShadowMode.Orthogonal, DirectionalShadowMaxDistance = 24f };
                _apart.AddChild(_ray);
                _apart.AddChild(_fill = new DirectionalLight3D { ShadowEnabled = false, LightColor = new Color("ffcf9a"), LightSpecular = 0f }); // from the side that is left out, so that a face can be read in the evening
                _fill.LookAtFromPosition(new Vector3(0.3f, 0.6f, 1f), Vector3.Zero, Vector3.Up);
            }
            Daylight();
        }

        /// <summary>As it was in a scene that has no Hour.</summary>
        private void Plain() { Air.AmbientLightColor = new Color("e2ecff"); Air.AmbientLightEnergy = 0.55f; Night = 0f; foreach (ShaderMaterial one in _goes) one.SetShaderParameter(SunName, new Vector3(0.54f, 0.81f, 0.36f)); }

        /// <summary>The light of the hour in the room. Hour calls it, too, when it has set that of outside.</summary>
        private void Daylight()
        {
            if (_chamber == null) return;
            float hour = _hour < 0f ? 11f : _hour;
            int n = 1;
            while (n < Day.Length - 1 && Day[n].At < hour) n++;
            var a = Day[n - 1]; var b = Day[n];
            float t = Mathf.Clamp((hour - a.At) / (b.At - a.At), 0f, 1f), strong = Mathf.Lerp(a.Strong, b.Strong, t);
            Color light = a.Light.Lerp(b.Light, t), edge = a.Edge.Lerp(b.Edge, t);
            float dark = hour > 12f ? Mathf.SmoothStep(18.3f, 20.4f, hour) : 1f - Mathf.SmoothStep(5f, 6.6f, hour);
            _lit = hour > 12f ? Mathf.SmoothStep(16.6f, 19.2f, hour) : 1f - Mathf.SmoothStep(6.2f, 8f, hour); // in a room one lights the lamp earlier
            Night = _lit;
            Air.BackgroundMode = Godot.Environment.BGMode.Color; Air.FogEnabled = false;
            Air.BackgroundColor = new Color("38313c").Lerp(new Color("1b1724"), _lit);
            Air.AmbientLightColor = new Color("efe2d6").Lerp(new Color("8f7fa8"), _lit); Air.AmbientLightEnergy = Mathf.Lerp(0.72f, 0.33f, _lit);

            float day = Mathf.Clamp((hour - 5.8f) / 14.2f, 0f, 1f), night = Mathf.PosMod(hour - 20f, 24f) / 9.8f;
            float part = day > 0f && day < 1f ? day : Mathf.Clamp(night, 0f, 1f);
            Vector3 from = _chamber.Out.Normalized().Rotated(Vector3.Up, Mathf.DegToRad(Mathf.Lerp(38f, -38f, part))) * 1f + Vector3.Up * (0.45f + 0.4f * Mathf.Sin(Mathf.Pi * part));
            if (_chamber.Of.Slant) from += Vector3.Up * 0.5f;
            from = from.Normalized();
            _ray.LookAtFromPosition(from * 12f, Vector3.Zero, Vector3.Up);
            _ray.LightColor = light; _ray.LightEnergy = strong * (day > 0f && day < 1f ? 1.7f : 0.9f); _ray.Visible = strong > 0.005f; _fill.LightEnergy = Mathf.Lerp(0.1f, 0.3f, _lit);
            Vector3 painted = (from * new Vector3(0.5f, 1f, 0.5f) + new Vector3(0f, 0.45f, 0.55f)).Normalized(); // what looks at us is not all in shade
            foreach (ShaderMaterial one in _goes)
            {
                if (one != _sea && one != _heaven) one.SetShaderParameter(SunName, painted);
                one.SetShaderParameter(CloudsName, 0f); one.SetShaderParameter(RimName, Vector3.Zero); // no cloud goes over a table, and no sky shines on its edge
            }
            if (_hour >= 0f) Grade(new Color("8c6a5e"), new Color("ffd9a8"), 0.5f); // the dark of a room is warm
            _view?.SetShaderParameter(TopName, a.Top.Lerp(b.Top, t)); _view?.SetShaderParameter(EdgeName, edge); _view?.SetShaderParameter(CloudName, a.Cloud.Lerp(b.Cloud, t)); _view?.SetShaderParameter(DarkPart, dark);
            foreach ((OmniLight3D lamp, float much, bool fire) in _chamber.Lights)
                if (lamp.OmniRange == 3.6f) { lamp.LightColor = edge.Lerp(Colors.White, 0.35f); lamp.LightEnergy = much * (1f - dark) * 1.1f; lamp.Visible = dark < 0.98f; }
            if (_above != null) Indoor();
        }

        /// <summary>In each tick: fire and lamps are never quite still, and the clocks go.</summary>
        private void Burns(int tick)
        {
            float flicker = 0.9f + 0.06f * Mathf.Sin(tick * 0.31f) + 0.05f * Mathf.Sin(tick * 0.83f + 2f);
            bool burns = false;
            foreach ((OmniLight3D lamp, float much, bool fire) in _chamber.Lights)
            {
                if (lamp.OmniRange == 3.6f) continue;
                burns |= fire;
                lamp.LightEnergy = much * (fire ? flicker * (0.45f + 0.75f * _lit) : _lit * (0.97f + 0.03f * flicker));
                lamp.Visible = fire || _lit > 0.02f;
            }
            _flames?.SetShaderParameter(NowName, tick / 60f); _view?.SetShaderParameter(NowName, tick / 60f);
            if (!_heard.IsCompleted) return;
            if (burns) View.Sounds.Loop(Heard.Embers, 0.16f, 1f, true);
            if (_chamber.Clocks == null) return;
            if (tick % 30 == 0 && !_chamber.Own) View.Sounds.Play(Heard.Tock, tick % 60 == 0 ? 1f : 0.84f, 0.07f);
            float hour = _hour < 0f ? 10.2f : _hour;
            for (int i = 0; i < _chamber.Hands.Count; i++)
                for (int k = 0; k < 2; k++)
                {
                    float turn = k == 0 ? hour / 12f : hour - Mathf.Floor(hour), size = k == 0 ? 0.5f : 0.78f;
                    _chamber.Clocks.SetInstanceTransform(i * 2 + k, _chamber.Hands[i] * new Transform3D(new Basis(Vector3.Back, -Mathf.Tau * turn) * Basis.Identity.Scaled(new Vector3(k == 0 ? 1.3f : 1f, size, 1f)), new Vector3(0f, -0.05f, 0.03f * k)));
                }
        }

        /// <summary>The camera in a room: all of it is seen, and it goes a little with her.</summary>
        private void Glances(Vector3 her, bool arrived)
        {
            Chamber room = _chamber.Of;
            float w = room.Wide / 1000f, d = room.Deep / 1000f, high = _chamber.Top;
            float up = Mathf.Tan(Mathf.DegToRad(Fov) * 0.5f), side = up * Stage.W / Stage.H, far = 3f, most = 0.05f * w;
            Vector3 look = new Vector3(0f, 0.43f * high, 0f), way = new Vector3(0f, 0.3f, 1f).Normalized();
            Basis lens = new Transform3D(Basis.Identity, way).LookingAt(Vector3.Zero, Vector3.Up).Basis.Inverse();
            Vector3[] corners = { new Vector3(0.5f * w, -0.2f, 0.5f * d), new Vector3(room.Slant ? 0.1f : 0.5f * w, room.Slant ? high - 0.2f : high, room.Slant ? 0.5f * d : -0.5f * d), new Vector3(0.5f * w + 0.1f, room.Slant ? Low : high, 0.5f * d) };
            for (int i = 0; i < 3; i++) // as near as it gets, with as much above the room as below it
            {
                float top = -9f, foot = 9f;
                foreach (Vector3 corner in corners)
                {
                    Vector3 seen = lens * (corner - look);
                    far = Mathf.Max(far, seen.Z + Mathf.Max((seen.X + most) / side, Mathf.Abs(seen.Y) / up * 1.06f));
                }
                foreach (Vector3 corner in corners) { Vector3 seen = lens * (corner - look); float y = seen.Y / (far - seen.Z); top = Mathf.Max(top, y); foot = Mathf.Min(foot, y); }
                if (i < 2) (look.Y, far) = (look.Y + 0.5f * (top + foot) * far, 3f);
            }
            look.X = Mathf.Clamp(her.X / (0.5f * w), -1f, 1f) * most;
            Glide(look, way * far, arrived ? 1f : 0.05f);
        }

        /// <summary>From where two are seen who talk in here: from the front, and from no place behind a wall.</summary>
        private Vector3 Front(Vector3 from, Vector3 middle, float wide)
        {
            float far = 0.5f * wide / (Mathf.Tan(Mathf.DegToRad(Fov) * 0.5f) * Stage.W / Stage.H), half = _chamber.Of.Wide / 2000f - 0.25f;
            from = new Vector3(from.X, 0f, Mathf.Max(Mathf.Abs(from.X) * 1.3f, Mathf.Abs(from.Z))).Normalized();
            float x = Mathf.Clamp(middle.X + from.X * far, -half, half) - middle.X;
            return new Vector3(x, 0.26f * far, Mathf.Sqrt(Mathf.Max(0.1f, far * far - x * x))).Normalized();
        }

        /// <summary>Made beside the game as soon as there is a room, so that nothing waits for them.</summary>
        /// <summary>Made when a room is there, and never among the sounds of a game without one.</summary>
        private static class Heard
        {
            private static float[] _latch, _tock, _embers;
            internal static float[] Latch { get { return _latch ??= Waves.Knock(210f); } }
            internal static float[] Tock { get { return _tock ??= Waves.Clack(); } }
            internal static float[] Embers { get { return _embers ??= Waves.Rush(90f, 420f); } }
        }
        private static System.Threading.Tasks.Task _heard;

        // The sky of the hour behind a window, hills far away, and at night the stars
        private const string ViewCode = @"shader_type spatial; render_mode unshaded, shadows_disabled, fog_disabled, cull_disabled;
uniform vec3 top : source_color; uniform vec3 edge : source_color; uniform vec3 cloud : source_color; uniform float dark = 0.0; uniform float now = 0.0;
varying vec3 at;
" + Noise + @"
void vertex() { at = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz; }
void fragment() {
  vec2 p = vec2(at.x + at.z * 0.8 + (at.x - CAMERA_POSITION_WORLD.x) * 0.25, 1.0 - UV.y);
  vec3 c = mix(edge, top, smoothstep(0.15, 1.3, p.y));
  float soft = bumps(vec2(p.x * 1.4 + now * 0.012, p.y * 3.5)) * 0.6 + bumps(vec2(p.x * 3.2 + now * 0.02, p.y * 7.0 + 4.0)) * 0.4;
  c = mix(c, cloud, smoothstep(0.5, 0.72, soft) * 0.75 * (1.0 - 0.5 * dark));
  vec2 cell = p * vec2(9.0, 11.0), i = floor(cell); float star = chance(i + 3.0);
  c += vec3(0.95, 0.97, 1.0) * step(0.62, star) * smoothstep(0.1, 0.03, length(fract(cell) - 0.25 - 0.5 * vec2(fract(star * 17.0), fract(star * 31.0)))) * smoothstep(0.4, 1.0, dark) * (0.75 + 0.25 * sin(now * 2.0 + star * 90.0));
  float far = 0.3 + 0.16 * bumps(vec2(p.x * 0.9 + 2.0, 1.0)), near = 0.14 + 0.2 * bumps(vec2(p.x * 1.6 + 9.0, 5.0)) + 0.02 * bumps(vec2(p.x * 14.0, 2.0));
  vec3 light = mix(vec3(1.0), vec3(0.16, 0.2, 0.38), dark);
  c = mix(c, mix(edge, vec3(0.3, 0.46, 0.46) * light, 0.5), smoothstep(0.006, -0.006, p.y - far));
  c = mix(c, mix(edge, vec3(0.2, 0.38, 0.18) * light, 0.8), smoothstep(0.006, -0.006, p.y - near));
  ALBEDO = c; }";

        // Flames that lick up, bright below and at their middle
        private const string FlameCode = @"shader_type spatial; render_mode unshaded, blend_add, depth_draw_never, shadows_disabled, fog_disabled, cull_disabled;
uniform float now = 0.0;
varying vec3 at;
" + Noise + @"
void vertex() { at = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz; }
void fragment() {
  vec2 p = vec2(UV.x * 2.0 - 1.0, 1.0 - UV.y); float t = now * 1.5 + at.x * 3.0;
  float n = bumps(vec2(p.x * 3.0, p.y * 2.6 - t * 1.7)) * 0.65 + bumps(vec2(p.x * 7.0 + 3.0, p.y * 5.0 - t * 2.6)) * 0.35;
  float body = (1.0 - p.x * p.x) * 1.15 - p.y * 1.25 + (n - 0.5) * 1.0;
  ALBEDO = vec3(0.95, 0.24, 0.05) * smoothstep(0.1, 0.5, body) + vec3(0.9, 0.5, 0.1) * smoothstep(0.4, 0.8, body) + vec3(0.4, 0.35, 0.2) * smoothstep(0.75, 1.1, body); }";
    }
}
