// How one house of a town looks and sounds beyond what the kit draws by itself: its room, its lamps and who is in it are there without a line (Assets/Sim/House.cs). Each is a file of its own
// beside the view of the game, and nobody lists them: that of the class Bakery is the HouseView<Bakery>. A house that has none is seen all the same.
//
//   public sealed class BakeryView : HouseView<Bakery>
//   {
//       private Clock _clock;
//       public override void Begin() { Space.Room(Bakery.Shop, cream, brick); _clock = Space.Clock(Bakery.Shop, "the clock"); }
//       public override (string, Figure)[] Who() { return new[] { ("Greta", Space.Figure(Build.Stout, 4, coat: red, skirt: blue)) }; }      how its people look
//       public override void Live() { _clock.Turns(Here.Clock, Her); }      in each tick, wherever she is.      Here: the house itself, Her: whom one steers
//       public override void Write() { }                                      words above all of it
//   }
//
// In the view of the game:
//   Begin:  _houses = Doors(g.Houses.All, _space, _girl);      after Town, and then      _space.People(g.Lives, 24, _houses.Who());
//   Live:   _houses.Live();      behind Hour, In and the camera      Write:  _houses.Write();

using System;
using System.Collections.Generic;
using System.Linq;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public abstract class HouseView
    {
        internal Stage On;
        internal House Of;
        protected Space Space { get; private set; }
        /// <summary>Whom one steers.</summary>
        protected Walker Her { get; private set; }
        protected Art Art { get { return On.Art; } }
        protected Words Words { get { return On.Words; } }
        protected Dots Dots { get { return On.Dots; } }
        protected Sounds Sounds { get { return On.Sounds; } }
        protected int Tick { get { return On.Tick; } }

        internal HouseView Opens(Stage on, House of, Space space, Walker her) { (On, Of, Space, Her) = (on, of, space, her); Begin(); return this; }

        /// <summary>Once, when the game begins.</summary>
        public virtual void Begin() { }
        /// <summary>Those of its people who are to look as you say.</summary>
        public virtual (string Name, Figure Figure)[] Who() { return Array.Empty<(string, Figure)>(); }
        public virtual void Live() { }
        public virtual void Write() { }
    }

    public abstract class HouseView<T> : HouseView where T : House
    {
        protected T Here { get { return (T)Of; } }
    }

    /// <summary>Those of all houses of the town. Made with Doors(...).</summary>
    public sealed class HouseViews
    {
        private readonly List<HouseView> _all;
        internal HouseViews(List<HouseView> all) { _all = all; }
        public (string Name, Figure Figure)[] Who() { return _all.SelectMany(one => one.Who()).ToArray(); }
        public void Live() { foreach (HouseView one in _all) one.Live(); }
        public void Write() { foreach (HouseView one in _all) one.Write(); }
    }

    public abstract partial class Stage
    {
        /// <summary>In Begin, in a town whose houses are files of their own: what each of them has to show.</summary>
        protected HouseViews Doors(IEnumerable<House> houses, Space space, Walker her)
        {
            Type[] all = typeof(Stage).Assembly.GetTypes();
            List<HouseView> made = new List<HouseView>();
            foreach (House house in houses)
            {
                Type its = all.FirstOrDefault(one => !one.IsAbstract && typeof(HouseView<>).MakeGenericType(house.GetType()).IsAssignableFrom(one));
                if (its != null) made.Add(((HouseView)Activator.CreateInstance(its)).Opens(this, house, space, her));
            }
            return new HouseViews(made);
        }
    }
}
