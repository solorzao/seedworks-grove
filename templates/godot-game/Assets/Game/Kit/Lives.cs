// Draws people who have a day of their own (Assets/Sim/Lives.cs), and others without a name in the streets. In Begin, and nothing in Live:
//   _people = _space.People(g.Lives, 24);                    everybody with a name, and 24 others. They walk, sit, work, greet, and talk while it is their line
//   _people = _space.People(g.Lives, 24, ("Hanne", _space.Figure(Build.Stout, 4, coat: red, skirt: blue)));   who is to look as you say
//   _people["Hanne"].Gives(letter, _girl)                    each of them is a Figure. Who is in a room (Assets/Sim/Rooms.cs) is seen in there, when _space.In(g.In, _girl) shows it
// What somebody does, anybody can:  _man.Does = "sweeps";  also fishes, reads, works (serves, bakes, cooks, mends, paints, writes are the same). "": nothing
// In a flat game: foreach (Person one in g.Lives.All) if (!one.In) draw them at one.X / 1000f; one.Turn > 180: they look to the left. one.Goes, one.Does, one.Greets > 0

using System;
using System.Collections.Generic;
using Game.Sim;
using Godot;
using Kind = Game.Runtime.Build;

namespace Game.Runtime
{
    public sealed partial class Space
    {
        /// <summary>Everybody of these Lives, and so many others. looks: a figure of your own for a name.</summary>
        public People People(Sim.Lives lives, int others = 0, params (string Name, Figure Figure)[] looks)
        {
            Dictionary<string, Figure> own = new Dictionary<string, Figure>();
            foreach ((string name, Figure figure) in looks) own[lives[name].Name] = figure;
            List<(Person, Figure)> all = new List<(Person, Figure)>();
            foreach (Person one in lives.All) all.Add((one, own.TryGetValue(one.Name, out Figure figure) ? figure : Somebody(one.Number * 5 + 1)));
            Crowd crowd = others > 0 ? new Crowd(lives, others) : null;
            if (crowd != null) foreach (Person one in crowd.All) all.Add((one, Somebody(one.Number)));
            return Alive(new People(this, lives, crowd, all));
        }

        /// <summary>A person by a number: of thirty in a row none looks like the next.</summary>
        private Figure Somebody(int number)
        {
            float Any(int what) { return Model.Part(number, 70 + what); }
            Color Of(int what, params string[] all) { return new Color(all[(int)(Any(what) * all.Length)]); }
            Kind build = number % 7 == 3 ? Kind.Child : number % 7 == 5 ? Kind.Old : number % 5 == 2 ? Kind.Stout : Kind.Grown;
            bool skirt = number % 2 == 0, old = build == Kind.Old;
            Hat hat = Any(1) < 0.45f ? Hat.None : Any(1) < 0.62f ? Hat.Cap : Any(1) < 0.84f ? Hat.Straw : Hat.Wool;
            return Figure(build, number, coat: Of(2, "8a4f4a", "4d6a86", "6d7f54", "b98a4a", "6f5a78", "4f7d7a", "a5706c", "d8c7a4", "55606e"),
                hair: skirt ? (Hair?)null : Any(3) < 0.15f && build != Kind.Child ? Hair.Bald : Hair.Short, hat: skirt && hat == Hat.Cap ? Hat.Straw : hat,
                hats: Of(4, "d9b872", "7a5a43", "4b5a66", "9c5148"), scarf: Any(5) < 0.25f ? Of(6, "c8553d", "d9a441", "e6ddc8") : (Color?)null, beard: !skirt && build != Kind.Child && Any(7) < (old ? 0.7f : 0.3f),
                skirt: skirt ? Of(8, "4d5a72", "7c4a4a", "5e6b4a", "8a7358", "39565c") : (Color?)null, holds: old && Any(9) < 0.5f ? Holds.Stick : build != Kind.Child && Any(9) > 0.86f ? Holds.Basket : Holds.Nothing);
        }
    }

    /// <summary>All who live there. Made with _space.People(...).</summary>
    public sealed class People : ILive
    {
        public IReadOnlyList<Person> Others { get { return _crowd?.All ?? Array.Empty<Person>(); } }
        private readonly Space _space;
        private readonly Sim.Lives _lives;
        private readonly Crowd _crowd;
        private readonly List<(Person Person, Figure Figure)> _all;

        internal People(Space space, Sim.Lives lives, Crowd crowd, List<(Person, Figure)> all) { _space = space; _lives = lives; _crowd = crowd; _all = all; }

        public Figure this[string name] { get { return _all.Find(one => one.Person == _lives[name]).Figure; } }

        public void Step(int tick)
        {
            _crowd?.Step();
            Shows(tick);
        }

        public void Past(int tick) { Shows(tick); }

        private void Shows(int tick)
        {
            Person her = _lives.Her;
            foreach ((Person whole, Figure figure) in _all)
            {
                Person one = whole.Inside ?? whole; // in a room their place is that in it
                Chamber room = whole.Room;
                figure.Visible = !one.In;
                if (one.In) continue;
                Vector3 At(int x, int z) { return room == null ? _space.At(x, z) : _space.At(room, x, z); }
                bool there = !one.Goes && !one.Leaves, named = one.Name != "";
                if (named) _space.In(room, figure);
                Land.Ahead(one.Turn, 3000, out int dx, out int dz);
                figure.Sits = there && one.Does.StartsWith("sits", StringComparison.Ordinal) ? one.High / 1000f : 0f;
                figure.Go(At(one.X, one.Z), one.Goes ? null : At(one.X + dx, one.Z + dz));
                figure.Does = there ? one.Does : "";
                if (!named) { figure.Talks = one.Does == "talks" && (tick / 170 + one.Number) % 3 == 0; continue; }
                figure.Wants = one.News;
                if (_lives.Talk != null) figure.Says(_lives.Talk, one.Name);
                if (figure.Talks || one.Greets > 0) figure.Eyes = At(her.X, her.Z) + Vector3.Up * 1.1f; else figure.Eyes = null;
                if (!figure.Talks) figure.Feels = one.Greets > 0 ? "waves" : "";
            }
        }
    }

    public sealed partial class Figure
    {
        private static readonly string[] Busy = { "works", "serves", "bakes", "cooks", "mends", "paints", "writes" };

        /// <summary>What its hands do, for as long as it is so: "sweeps", "fishes", "reads", "works". Any other word: nothing.</summary>
        public string Does = "";
        private string _work = "";
        private float _busy;
        private Node3D _tool;

        /// <summary>Both arms at what it does. It comes after all else that arms do.</summary>
        private void Works(int own)
        {
            string now = Speed > 0.01f || _shows != "" || Talks || _holds != Holds.Nothing && Does != "sits" ? "" : Array.IndexOf(Busy, Does) >= 0 ? "works" : Does == "sweeps" || Does == "fishes" || Does == "reads" ? Does : "";
            _busy = Ease.To(_busy, now != "" && now == _work ? 1f : 0f, 0.1f);
            if (now != _work && _busy < 0.05f)
            {
                _tool?.QueueFree();
                _tool = null;
                _work = now;
                if (now != "" && now != "works") _body.AddChild(_tool = new MeshInstance3D { Mesh = Tool(now).Mesh() });
            }
            if (_work == "" || _busy < 0.01f) return;
            float beat = own * 0.075f, t = _torso;
            Basis upright = _body.Basis.Orthonormalized().Inverse();
            Vector3 right, left;
            if (_work == "sweeps")
            {
                Vector3 top = new Vector3(0.06f, t * 0.86f, _wide + 0.16f), foot = _body.Transform.AffineInverse() * new Vector3(0.34f * Mathf.Sin(beat), 0.02f + 0.05f * Mathf.Max(0f, Mathf.Cos(beat)), _wide + 0.62f), way = foot - top;
                _tool.Transform = new Transform3D(new Basis(new Quaternion(Vector3.Down, way.Normalized())), top);
                right = top + way.Normalized() * 0.12f; left = top + way.Normalized() * 0.42f;
                _neck.RotateObjectLocal(Vector3.Right, 0.3f * _busy);
            }
            else if (_work == "fishes")
            {
                Vector3 hold = new Vector3(0f, t * 0.42f, _wide + 0.2f);
                _tool.Transform = new Transform3D(upright * new Basis(Vector3.Right, 0.05f * Mathf.Sin(own * 0.021f)), hold);
                right = hold; left = hold + upright * new Vector3(0f, 0.14f, 0.2f);
            }
            else if (_work == "reads")
            {
                Vector3 hold = new Vector3(0f, t * 0.6f, _wide + 0.2f);
                _tool.Transform = new Transform3D(new Basis(Vector3.Right, 0.55f), hold);
                right = hold + new Vector3(-0.13f, -0.05f, 0f); left = hold + new Vector3(0.13f, -0.05f, 0f);
                _neck.RotateObjectLocal(Vector3.Right, 0.38f * _busy);
            }
            else
            {
                float rest = own % 420 > 330 ? 0f : 1f; // now and then they look up
                right = new Vector3(-0.13f + 0.07f * rest * Mathf.Cos(beat * 1.6f), t * 0.3f, _wide + 0.2f + 0.06f * rest * Mathf.Sin(beat * 1.6f));
                left = new Vector3(0.15f + 0.05f * rest * Mathf.Sin(beat * 0.8f), t * 0.3f, _wide + 0.18f);
                _neck.RotateObjectLocal(Vector3.Right, 0.3f * rest * _busy);
            }
            Grips(1, right); Grips(0, left);
        }

        /// <summary>This arm reaches there, on the body: the hand is at its end, and the elbow hangs.</summary>
        private void Grips(int i, Vector3 at)
        {
            float arm = _torso * 0.98f, a = arm * 0.46f, b = arm * 0.52f;
            Vector3 way = at - _arm[i].Position;
            float far = Mathf.Clamp(way.Length(), Mathf.Abs(a - b) + 0.02f, (a + b) * 0.998f), bend = Mathf.Acos(Mathf.Clamp((far * far - a * a - b * b) / (2f * a * b), -1f, 1f));
            Vector3 hangs = new Vector3(0f, -a - b * Mathf.Cos(bend), b * Mathf.Sin(bend)).Normalized();
            Quaternion to = new Quaternion(hangs, way.Normalized()), now = _arm[i].Basis.Orthonormalized().GetRotationQuaternion();
            _arm[i].Basis = new Basis(now.Slerp(to, _busy));
            _elbow[i].Rotation = new Vector3(Mathf.Lerp(_elbow[i].Rotation.X, -bend, _busy), _elbow[i].Rotation.Y * (1f - _busy), _elbow[i].Rotation.Z * (1f - _busy));
        }

        private Model Tool(string what)
        {
            Model m = new Model();
            Color wood = new Color("9a7148");
            if (what == "sweeps")
            {
                float far = new Vector2(Legs + _torso * 0.86f, 0.46f).Length() - 0.05f;
                m.Tube(wood, 0.017f, 0.017f, Vector3.Zero, Vector3.Down * (far - 0.24f));
                m.Turned(new Color("d3aa62"), Vector3.Down * far, 0.02f, new Vector2(0.13f, 0f), new Vector2(0.09f, 0.16f), new Vector2(0.035f, 0.28f));
                m.Turned(new Color("8c4a3c"), Vector3.Down * (far - 0.2f), 0.01f, new Vector2(0.075f, 0f), new Vector2(0.06f, 0.04f));
            }
            if (what == "fishes")
            {
                m.Tube(wood, 0.02f, 0.006f, new Vector3(0f, -0.12f, -0.17f), new Vector3(0f, 0.75f, 1.05f), new Vector3(0f, 1.25f, 2.1f));
                m.Tube(Cream(), 0.004f, 0.004f, new Vector3(0f, 1.25f, 2.1f), new Vector3(0f, -1.1f, 2.15f));
                m.Pebble(new Color("c8553d"), new Vector3(0f, -1.1f, 2.15f), Vector3.One * 0.05f, 0f, 0, 1);
            }
            if (what == "reads")
                for (int side = -1; side <= 1; side += 2)
                {
                    m.Place = new Transform3D(new Basis(Vector3.Back, side * 0.2f), Vector3.Zero);
                    m.Block(new Color("7c4a4a"), new Vector3(side * 0.085f, -0.014f, 0f), new Vector3(0.17f, 0.014f, 0.23f), 0.005f);
                    m.Block(Cream(), new Vector3(side * 0.08f, 0f, 0f), new Vector3(0.15f, 0.02f, 0.21f), 0.008f);
                }
            return m;
            static Color Cream() { return new Color("fbf4e4"); }
        }
    }
}
