// How one place of several looks and sounds (Assets/Sim/Places.cs). Each is a file of its own beside the view of the game, which draws once what
// all of them share: whoever walks there, who speaks, the keys. Nobody lists them: the view of the class Forest is the PlaceView<Forest>.
//
//   public sealed class ForestView : PlaceView<Forest>
//   {
//       private static readonly Tune Song = new Tune(Mood.Mysterious, 5, theme: FoxView.Fox);
//       public override void Live() { Sounds.Sing(Song, 0.5f); }                          after each tick
//       public override void Paint() { Night(Blue, 0.7f); Art.Fill("sky"); ... }          all that is behind whoever walks there
//       public override void Front() { Weather.Snow(1f); }                                and what is before them. Write(): words
//   }                                                                                     Here is the place itself: if (Here.Broken) ...
//
// In the view of the game (FoxView : Stage), and the one line that leads from a place to the next is the first:
//   Live:   PlaceView place = Way(g.Places); ...; place.Live();
//   Paint:  place.Paint(); then the fox; place.Front();          Write: place.Write(); and the words
// It gets dark softly, in the dark the camera and all that goes by Glide and Ease.To stand where they belong at once, and it gets light again with
// the name of the place. The tune goes over by itself, because the next place sings another one.

using System;
using System.Collections.Generic;
using System.Linq;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public abstract class PlaceView
    {
        internal Stage On;
        internal Place At;

        protected SimRunner Runner { get { return On.Runner; } }
        protected Art Art { get { return On.Art; } }
        protected Words Words { get { return On.Words; } }
        protected Dots Dots { get { return On.Dots; } }
        protected Weather Weather { get { return On.Weather; } }
        protected Sounds Sounds { get { return On.Sounds; } }
        /// <summary>For Godot's own DrawLine, DrawCircle ...: Pen.DrawLine(...), after Art.Place as ever.</summary>
        protected Node2D Pen { get { return On; } }
        protected int Tick { get { return On.Tick; } }
        protected float Time { get { return On.Time; } }
        protected Vector2 Look { get { return On.Look; } }

        protected Vector2 OnPicture(Vector2 place) { return On.OnPicture(place); }
        protected void Fill(Color above, Color? below = null) { On.Fill(above, below); }
        protected void Night(Color color, float dark = 0.8f) { On.Night(color, dark); }
        protected void Lamp(Vector2 at, float far, Color color, float strong = 1f, float flicker = 0.05f) { On.Lamp(at, far, color, strong, flicker); }
        protected void Ground(Func<float, float> path, Color above, Color below, Color? rim = null, float thick = 5f) { On.Ground(path, above, below, rim, thick); }
        protected void Shake(float units) { On.Shake(units); }
        protected void Show(Vector2 place, float wide = 1.6f * Stage.W) { On.Show(place, wide); }
        protected void Between(Vector2 a, Vector2 b) { On.Between(a, b); }

        /// <summary>When one comes here, each time: what happened here before is no news.</summary>
        public virtual void Begin() { }
        public virtual void Live() { }
        public abstract void Paint();
        public virtual void Front() { }
        public virtual void Write() { }
    }

    public abstract class PlaceView<T> : PlaceView where T : Place
    {
        protected T Here { get { return (T)At; } }
    }

    public abstract partial class Stage
    {
        private readonly Dictionary<Type, PlaceView> _views = new Dictionary<Type, PlaceView>();
        private PlaceView _place;
        private float _gone;   // how dark the way from one place to the next is
        private int _named = -1000; // since when its name stands there

        /// <summary>First in Live, in a game with several places: how the place looks where one is. On the way to another it gets dark, and light again there.</summary>
        protected PlaceView Way(Places places)
        {
            const float Half = Places.Takes / 2;
            _gone = places.Going == 0 ? 0f : Mathf.SmoothStep(0f, 1f, 1f - Mathf.Abs(places.Going - Half) / Half);
            if (_place?.At == places.Here) return _place;
            Type of = places.Here.GetType();
            if (!_views.TryGetValue(of, out PlaceView next))
            {
                Type its = typeof(Stage).Assembly.GetTypes().FirstOrDefault(one => !one.IsAbstract && typeof(PlaceView<>).MakeGenericType(of).IsAssignableFrom(one));
                if (its == null) throw new InvalidOperationException("no class is a PlaceView<" + of.Name + ">, so nobody can see this place");
                _views[of] = next = (PlaceView)Activator.CreateInstance(its);
            }
            _named = _place != null && places.Going > 0 ? Tick : -1000;
            _place = next;
            (next.On, next.At) = (this, places.Here);
            Wide = places.Here.Wide;
            Ease.Now = true;
            Dots.Clear();
            next.Begin();
            return next;
        }

        private void PaintWay()
        {
            if (_gone > 0f)
            {
                Words.Screen.Place(Vector2.Zero);
                DrawRect(Words.Screen.Window, new Color(Words.Shade.Darkened(0.6f), _gone));
            }
            float since = Tick - _named, show = Mathf.Min(Mathf.Clamp(since / 25f, 0f, 1f), Mathf.Clamp((170f - since) / 40f, 0f, 1f));
            if (show > 0f) Words.Say(_place.At.Name, W * 0.5f, 200f - 8f * Ease.Out(since / 60f), 54, new Color(Words.Ink, show), 0.5f);
        }
    }
}
