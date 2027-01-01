// One moment of a game in three dimensions, before there is a game: docs/drafts/scene.cs. The person sees it in several styles and three views, and the
// sketch goes on from it: Begin and Live move into its view as they stand. Copy this file, keep the three parts below, and put your own place into them.
//   python tools/styles.py show <game> scene --in toy --views whole      the first look, then mend, then all of it
//   python tools/kit.py <game> space      names everything that can stand in it, a line each. docs/kit/*.webp show it
// StudioStyles.View is the view that the studio asks for: whole, evening, near. It is built once, and only the camera and the hour are others.

using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Scene : Stage
    {
        // 1. The place. A page that the rules can walk on later, in metres: x to the right, z towards the one who looks. Kept small, so it is there in a second.
        private static readonly Land Valley = new Land(240, 5,
            Land.Isle(0, 0, 500, 3),                                                             // wider than the land: it has no sea, and goes on in hills
            Land.Hill(-70, -95, 130, 34), Land.Hill(60, -120, 150, 46), Land.Hill(85, -20, 70, 12), // the far one is the highest, and the middle stays free
            Land.Lake(6, -22, 66, 2), Land.Flat(-15, 17, 20, 3), Land.Path(2, -40, 40, -14, 20, -4, 9));
        private static readonly Spots Woods = Valley.Strew(5, 150, -62, -30, 46), Firs = Valley.Strew(9, 130, 62, -42, 44);

        private Space _space;
        private Figure _girl, _man;
        private Animal _dog;

        protected override void Begin()
        {
            _space = new Space(); AddChild(_space);
            Color grass = new Color("86ab55"), red = new Color("c9463d"); // red has nobody else: it is whom one steers
            _space.Land(Valley, grass, new Color("dccb9c"), new Color("9a8f8c")); _space.Sea(new Color("7fd0c4"), new Color("2b7fa6"));
            _space.Strew(Woods, _space.TreeMesh(Trees.Round, 0)); _space.Strew(Firs, _space.TreeMesh(Trees.Fir, 1)); _space.Grass(grass, new Color("f6e27a"));

            // 2. Who is there, and what. Large things first, then whatever somebody does with them.
            _space.House(On(-15f, 15f), 35f, 3); _space.Tree(On(-20f, 9f), Trees.Birch, 2); _space.Bench(On(-9f, 12.5f), 20f);
            _space.Jetty(new Vector3(-4f, 2.6f, 9f), new Vector3(1f, 2.6f, -3f)); _space.Post(new Vector3(-0.3f, 2.6f, -2.6f)); _space.Post(On(-6.5f, 11f)); // the lanterns light by themselves
            _space.Boat(new Vector3(3.6f, 2f, -2.2f), 65f, new Color("f0a04b")); _space.Boat(new Vector3(24f, 2f, -34f), 200f);
            _girl = _space.Figure(Build.Child, 3, coat: red, hat: Hat.Wool, hats: red); _dog = _space.Animal(Beast.Dog);
            _man = _space.Figure(Build.Old, 2, coat: new Color("3f5f7a"), hat: Hat.Straw, beard: true, holds: Holds.Lantern);
        }

        protected override void Live()
        {
            // The moment: she has come running down the jetty, and the ferryman holds out his hand. Go(where, what they look at).
            Vector3 her = new Vector3(-1.7f, 2.7f, 3.4f), him = new Vector3(0.1f, 2.7f, -0.9f);
            _girl.Go(her, him); _dog.Go(new Vector3(-3.1f, 2.7f, 5.2f), her); _man.Go(him, her); _man.Feels = "waves";

            // 3. The three views. The evening is the whole at another hour. Near shows a face: 3 to 5 metres away, as high as their eyes.
            string view = StudioStyles.View;
            _space.Hour(view == "evening" ? 20.1f : 16.2f);
            (Vector3 from, Vector3 to, float wide) = view == "near" ? (new Vector3(3.2f, 4.4f, 5.2f), new Vector3(-1.2f, 3.5f, 1.4f), 34f)
                : (new Vector3(-6f, 8.2f, 21f), new Vector3(3f, 4.2f, -8f), 46f);
            _space.Fov = wide;
            _space.Glide(to, from - to, 1f);
        }

        protected override void Paint() { }

        /// <summary>The words that the player reads, and nothing else. They stay sharp in every style.</summary>
        protected override void Write() { if (StudioStyles.View != "near") Words.Number("Across the lake", "2 / 5", 34f, 44f); }

        private Vector3 On(float x, float z) { return new Vector3(x, _space.High(x, z), z); }
    }
}
