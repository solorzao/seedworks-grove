// What the bakery has to show beside its room and its lamps, which are drawn by themselves (Kit/HouseView.cs).

using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed class BakeryView : HouseView<Bakery>
    {
        private Clock _clock;
        public override void Begin() { _clock = Space.Clock(Bakery.Shop, "the clock"); }
        public override (string, Figure)[] Who() { return new[] { ("Greta", Space.Figure(Build.Stout, 5, coat: new Color("f3ead6"), hair: Hair.Bun, skirt: new Color("b9795a"))) }; }
        public override void Live() { _clock.Turns(Here.Clock, Her); }
    }
}
