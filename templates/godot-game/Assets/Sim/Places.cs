// A game with more than one place (a village, a forest, a lake; a level, an island, a day) is cut so that the next one is a new file here, a new
// file in the view (Kit/PlaceView.cs) and its words. Nothing of the places before it changes, so several are built at the same time.
//
//   Assets/Sim/FoxGame.cs    once: walking, talking, looking for things, what one carries along. It is the ISimulation, and it is an IPlaces:
//     public Places Places { get; } = new Places();
//     Places.Start(rng);                             in Start, last
//     if (Places.Step(commands, rng)) { if (Places.Arrived) X = Places.Way > 0 ? 70 : Places.Here.Wide - 70; return; }      first in Step
//     if (X >= Places.Here.Wide - 70) Places.Go(1);  the way out: 1 to the next place, -1 back. Where there is none, nothing happens
//     Places.Write(w);                               in Write, and Places.Validate() in Validate
//   Assets/Sim/FoxPlace.cs   abstract class FoxPlace : Place, with what the places of this game have in common, such as who stands where,
//                            what a key does there:  public abstract void Step(FoxGame g, bool again);
//                            and where one goes next:  public abstract int Aim(FoxGame g);  the stand-in (SimTests/Measure.cs) asks that and names
//                            no place, so nobody changes it for a new one
//   Assets/Sim/Forest.cs     public sealed class Forest : FoxPlace: one place, with what stands in it, who lives there and the rules that only it has
//
// Nobody lists the places: they are found by themselves and come in the order of their numbers. A number is for good, for recorded games hold it.
// Take those of the plan, so that a place that is built early leaves room for one before it.
//
// Whoever goes on finds a place later as it was left. Only the places where one has been are in the state: so a new one changes no recorded game.
// The command "place" begins in any of them: a recorded game of the lake does, and so do the tests and `picture --along 4`. No key gives it.
// A game with one place needs nothing of this file.

using System;
using System.Collections.Generic;
using System.Linq;

namespace Game.Sim
{
    /// <summary>What a game with several places is, beside an ISimulation.</summary>
    public interface IPlaces { Places Places { get; } }

    public abstract class Place
    {
        /// <summary>Which one it is on the way: 1, 2, 3.</summary>
        public abstract int Number { get; }
        /// <summary>As the person reads it when one comes there: "The frozen lake".</summary>
        public abstract string Name { get; }
        /// <summary>How wide it is, in units of the picture (960 x 540).</summary>
        public abstract int Wide { get; }
        /// <summary>Has one done here what there is to do? A test of every game lets the stand-in play until it is so, and go on then.</summary>
        public abstract bool Done { get; }
        /// <summary>When somebody comes here for the first time.</summary>
        public abstract void Start(Rng rng);
        /// <summary>Every piece of state that only this place has.</summary>
        public abstract void Write(StateWriter w);
        public virtual string Validate() { return null; }
    }

    public sealed class Places
    {
        /// <summary>So many ticks one is on the way from a place to the next. In the middle of them the place changes.</summary>
        public const int Takes = 60;

        private static readonly Type[] Types = typeof(Place).Assembly.GetTypes().Where(one => !one.IsAbstract && typeof(Place).IsAssignableFrom(one))
            .OrderBy(one => New(one).Number).ThenBy(one => one.FullName, StringComparer.Ordinal).ToArray();

        /// <summary>One of each place of this game, in their order, for whoever wants to know what there is.</summary>
        public static IReadOnlyList<Place> All { get; } = Types.Select(New).ToArray();

        private readonly SortedDictionary<int, Place> _been = new SortedDictionary<int, Place>();

        /// <summary>Where one is.</summary>
        public Place Here { get; private set; }
        /// <summary>How many ticks the way still takes; 0: one is not on the way.</summary>
        public int Going { get; private set; }
        /// <summary>1: one goes on, or has come from the place before. -1: one goes back, or has come from the one behind.</summary>
        public int Way { get; private set; }
        /// <summary>In the one tick in which the place changes.</summary>
        public bool Arrived { get; private set; }
        /// <summary>Has anybody wanted to leave a place, also where no other one is yet? It is not in the state.</summary>
        public bool Left { get; private set; }

        /// <summary>Is the place with this number done?</summary>
        public bool Done(int number) { return _been.TryGetValue(number, out Place one) && one.Done; }

        /// <summary>Has one been there?</summary>
        public bool Been(int number) { return _been.ContainsKey(number); }

        /// <summary>The place before (-1) or behind (1) this one, or null.</summary>
        public Place Beside(int way)
        {
            return way > 0 ? All.FirstOrDefault(one => one.Number > Here.Number) : All.LastOrDefault(one => one.Number < Here.Number);
        }

        public void Start(Rng rng)
        {
            _been.Clear();
            (Going, Way, Left) = (0, 1, false);
            Enter(All[0].Number, rng);
        }

        /// <summary>One sets out. False: there is no place on that side.</summary>
        public bool Go(int way)
        {
            Left = true;
            if (Going > 0 || Beside(way) == null) return Going > 0;
            (Way, Going) = (Math.Sign(way), Takes);
            return true;
        }

        /// <summary>One tick. True while one is on the way, and nothing else goes on.</summary>
        public bool Step(IReadOnlyList<Command> commands, Rng rng)
        {
            Arrived = false;
            foreach (Command command in commands)
            {
                if (command.Action != "place") continue;
                (Way, Going) = (1, 0);
                Enter(command.Value, rng);
                return true;
            }
            if (Going == 0) return false;
            if (--Going == Takes / 2) Enter(Beside(Way).Number, rng);
            return true;
        }

        private void Enter(int number, Rng rng)
        {
            if (!_been.TryGetValue(number, out Place one))
            {
                Type type = Types.FirstOrDefault(each => New(each).Number == number);
                if (type == null) throw new ArgumentException("there is no place with the number " + number);
                _been[number] = one = New(type);
                one.Start(rng);
            }
            Here = one;
            Arrived = true;
        }

        private static Place New(Type type) { return (Place)Activator.CreateInstance(type); }

        public string Validate() { return _been.Values.Select(one => one.Validate() is string wrong ? one.Name + ": " + wrong : null).FirstOrDefault(wrong => wrong != null); }

        public void Write(StateWriter w)
        {
            w.Int("place", Here.Number); w.Int("place.going", Going); w.Int("place.way", Way);
            foreach (Place one in _been.Values)
            {
                w.Int("in", one.Number);
                one.Write(w);
            }
        }
    }
}
