// What the town looks like. It only reads the rules (Assets/Sim/Sketch.cs). The heads of Kit/Space.cs and Kit/Stage.cs name every helper on one page each: read them first.

using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class SketchView : Stage
    {
        private static readonly Tune Song = new Tune(Mood.Calm, 5);
        private Space _space;
        private Figure _girl;
        private HouseViews _houses;
        private People _people;

        protected override void Begin()
        {
            Sketch g = (Sketch)Runner.World.Sim;
            _space = new Space(); AddChild(_space);
            _space.Land(Isle.Island, new Color("8fae5c"), new Color("dccb9c"), new Color("a39688")); _space.Sea(new Color("86cdbf"), new Color("2f7c9c"));
            _space.Town(Isle.Harbour);
            _girl = _space.Figure(Build.Child, 3, coat: new Color("cf3f34"), hat: Hat.Wool);
            _houses = Doors(g.Houses.All, _space, _girl);
            _people = _space.People(g.Lives, 16, _houses.Who());
            Book.Land(Isle.Island);
            Sounds.Sing(Song);
        }

        protected override void Live()
        {
            Sketch g = (Sketch)Runner.World.Sim;
            _space.Hour(g.Lives.Hour / 1000f);
            _girl.Go(_space.At(g.In, g.X, g.Z));
            _space.Follow(_girl.Position, g.Turn);
            _space.In(g.In, _girl);
            _houses.Live();
            if (g.Talk.On || g.Phase == Phase.Over) _space.Between(_girl.Head, _people[g.Talk.On ? g.Talk.Who : "Hanne"].Head);
        }

        protected override void Paint()
        {
            Sketch g = (Sketch)Runner.World.Sim;
            if (g.Phase == Phase.Over || g.Talk.On || g.Houses.Holds) return;
            if (g.Lives.Near != null) Dots.Key(_space.On(_people[g.Lives.Near].Crown), "talk");
            else if (g.In.Near != null) Dots.Key(_space.On(_girl.Crown), g.In.Near == "" ? "go out" : "go in");
        }

        protected override void Write()
        {
            Sketch g = (Sketch)Runner.World.Sim;
            Words.Title(g.Phase != Phase.Waiting);
            Words.Line("Arrow keys: walk. Space: talk, and go in. J: the book", show: g.Phase == Phase.Waiting ? 1f : 0f);
            _houses.Write();
            Words.Talk(g.Talk);
            Book.Show(g.Journal);
            if (g.Phase == Phase.Over) Words.End("There will be bread", "", "And the town is on time again.", "", "Space: once more", g.PhaseTicks);
        }
    }
}
