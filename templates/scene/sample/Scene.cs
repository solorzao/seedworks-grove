// The studio's own example of every style with depth: a child, a dog and a kite on a hill, as in kite.svg beside it.
// `python tools/styles.py samples` builds it with the template's kit. How a scene for a game is written stands in templates/scene/.

using Game.Sim;
using Godot;

namespace Game.Runtime
{
    internal static class Hills
    {
        public static readonly Land Land = new Land(400, 11, Land.Isle(0, 0, 900, 12), Land.Hill(-4, 6, 90, 13), Land.Hill(-120, -150, 220, 40), Land.Hill(110, -175, 240, 52), Land.Hill(10, -190, 200, 34),
            Land.Flat(36, -66, 46, 13), Land.River(7, -60, -140, -6, -92, 18, -58, 70, -34, 190, -20), Land.Path(2, -7, 3, -2, 12, 4, 40));
        public static readonly Spots Wood = Land.Strew(6, 420, 0, -130, 130);
        public static readonly Spots Village = new Spots(0, Spot.House("a", 25000, -62000, 15, 2), Spot.House("b", 34000, -58000, -10, 3), Spot.House("c", 43000, -63000, -25, 5),
            Spot.House("d", 31000, -72000, 20, 4), Spot.House("e", 41000, -74000, -5, 1));
    }

    public sealed partial class Scene : Stage
    {
        private static readonly Color Red = new Color("e0523c"), Gold = new Color("ffcb47"), Teal = new Color("35a3a0"), Cream = new Color("fff3dc"), Dark = new Color("3b4657");

        private Space _space;
        private Figure _child;
        private Animal _dog;
        private Vector3 _here, _kite;

        protected override void Begin()
        {
            _space = new Space();
            AddChild(_space);
            Color grass = new Color("7fb450");
            _space.Hour(16.4f);
            _space.Land(Hills.Land, grass, new Color("dcc596"), new Color("9a8f8c"));
            _space.Sea(new Color("8fd3da"), new Color("3f8fb8"));
            _space.Grass(grass, new Color("fff4d0"));
            _space.Strew(Hills.Wood, _space.TreeMesh(Trees.Round, 2));
            _space.Build(Hills.Village);

            _here = On(1.1f, 4.6f);
            _space.House(On(-8.6f, -3.4f), 28f, 3, 5.4f, 1, new Color("fbeed2"), new Color("d2573c"));
            _space.Tree(On(-13.4f, -6.5f), Trees.Round, 7, new Color("5cae58"));
            _space.Fence(4, On(-13.5f, 2.6f), On(-10.4f, 3.4f), On(-7.6f, 3.2f));
            _space.Post(On(-3.6f, 1.6f));
            _space.Bench(On(-5.7f, 1.4f), 20f);

            _child = _space.Figure(Build.Child, 5, coat: Gold, hat: Hat.Wool, hats: Teal, scarf: Red);
            _child.Go(_here, _here + new Vector3(4f, 0f, 4.4f));
            _dog = _space.Animal(Beast.Dog);
            _dog.Go(On(-0.35f, 5.1f), _here + new Vector3(4f, 0f, 2f));

            Vector3 lantern = On(2.5f, 5.3f);
            Model light = new Model();
            light.Turned(Dark, Vector3.Zero, 0.01f, new Vector2(0.13f, 0f), new Vector2(0.13f, 0.05f));
            light.Turned(Dark, new Vector3(0f, 0.3f, 0f), 0.01f, new Vector2(0.14f, 0f), new Vector2(0.03f, 0.1f));
            light.Glow = 1f;
            light.Turned(new Color("ffdf8a"), new Vector3(0f, 0.05f, 0f), 0.02f, new Vector2(0.1f, 0f), new Vector2(0.1f, 0.25f));
            _space.Put(light, lantern);
            _space.Lamp(lantern + Vector3.Up * 0.5f, 7f, new Color("ffc27a"));

            _kite = _here + new Vector3(4.3f, 4.6f, 1.2f);
            if (Style.Now.Real) // as real as it gets it is of cloth, and its line is thin and ends in a closed hand. All other styles keep the one below
            {
                Kite cloth = _space.Kite(_kite, 1.35f, Red, Gold, Teal, Cream);
                cloth.RotationDegrees = new Vector3(-12f, -14f, -24f);
                _space.Line(_child.Fist, cloth.Ring, 0.3f);
                return;
            }
            Model kite = new Model();
            Vector2 top = new Vector2(0f, 0.95f), foot = new Vector2(0f, -1.15f), left = new Vector2(-0.72f, 0.2f), right = new Vector2(0.72f, 0.2f), middle = new Vector2(0f, 0.2f);
            kite.Glow = -0.25f;
            kite.Cut(Red, Vector3.Zero, 0.03f, 0.005f, middle, top, left);
            kite.Cut(Gold, Vector3.Zero, 0.03f, 0.005f, middle, right, top);
            kite.Cut(Cream, Vector3.Zero, 0.03f, 0.005f, foot, middle, left);
            kite.Cut(Teal, Vector3.Zero, 0.03f, 0.005f, foot, right, middle);
            kite.Glow = 0f;
            kite.Tube(Dark, 0.02f, 0.02f, new Vector3(0f, 0.95f, 0.03f), new Vector3(0f, -1.15f, 0.03f));
            kite.Tube(Dark, 0.02f, 0.02f, new Vector3(-0.72f, 0.2f, 0.03f), new Vector3(0.72f, 0.2f, 0.03f));
            Vector3[] tail = { new Vector3(0f, -1.15f, 0f), new Vector3(0.22f, -1.6f, 0f), new Vector3(-0.12f, -2.05f, 0f), new Vector3(0.14f, -2.5f, 0f) };
            kite.Tube(Dark, 0.015f, 0.015f, tail);
            Color[] bows = { Teal, Gold, Red };
            for (int i = 0; i < 3; i++)
                foreach (float side in new[] { -1f, 1f })
                    kite.Cut(bows[i], tail[i + 1], 0.03f, 0.005f, side > 0f ? new[] { Vector2.Zero, new Vector2(0.2f, -0.11f), new Vector2(0.2f, 0.11f) } : new[] { Vector2.Zero, new Vector2(-0.2f, 0.11f), new Vector2(-0.2f, -0.11f) });
            MeshInstance3D flies = _space.Put(kite, _kite);
            flies.RotationDegrees = new Vector3(-12f, -14f, -24f);

            Model line = new Model();
            Vector3 hand = _here + new Vector3(0f, 0.84f, 0f) + (_kite - _here).Normalized() * 0.5f;
            line.Tube(Cream, 0.012f, 0.012f, Vector3.Zero, (_kite - hand) * 0.5f + Vector3.Down * 0.25f, _kite - hand);
            _space.Put(line, hand);
        }

        protected override void Live()
        {
            _child.Feels = "points";
            _child.PointsAt = _kite;
            _child.Eyes = _kite;
            _dog.Eyes = _kite;
            _space.Hour(StudioStyles.View == "evening" ? 19.9f : 16.4f);
            _space.Fov = StudioStyles.View == "near" ? 32f : 48f;
            (Vector3 from, Vector3 to) = StudioStyles.View == "near"
                ? (_here + new Vector3(1.1f, 1.25f, 3.5f), _here + new Vector3(0.15f, 0.92f, 0f))
                : (_here + new Vector3(0.9f, 2.5f, 9.2f), _here + new Vector3(0.3f, 2.35f, 0f));
            _space.Camera.LookAtFromPosition(from, to, Vector3.Up);
        }

        protected override void Paint() { }
        protected override void Write() { }

        private Vector3 On(float x, float z) { return _space.At((int)(x * 1000f), (int)(z * 1000f)); }
    }
}
