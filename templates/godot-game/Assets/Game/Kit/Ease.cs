// How things move. Everything here counts in ticks (60 a second): it belongs into Live, or gets the ticks since something began.

using Godot;

namespace Game.Runtime
{
    public static class Ease
    {
        /// <summary>In the tick in which another place is there (Stage.Way) nothing glides: To is at its end at once.</summary>
        public static bool Now;

        /// <summary>A closed game goes on, and this tick of it is long ago (SimRunner.Goes): Live sees it as ever, so that the view knows all that it knew then, and the
        /// kit leaves out whatever is over by the time that somebody looks: steps, glides, dots.</summary>
        public static bool Ago;

        /// <summary>Closer to where it wants to be, by this part of the way: _lean = Ease.To(_lean, wanted, 0.15f), once in each tick.</summary>
        public static float To(float from, float to, float by) { return Now ? to : from + (to - from) * by; }

        /// <summary>From 0 to 1, fast at first and gentle at the end.</summary>
        public static float Out(float part) { part = 1f - Mathf.Clamp(part, 0f, 1f); return 1f - part * part * part; }

        /// <summary>From 0 to 1, a little too far and back: for what appears.</summary>
        public static float Back(float part) { part = Mathf.Clamp(part, 0f, 1f) - 1f; return 1f + 2.6f * part * part * part + 1.6f * part * part; }

        /// <summary>A number that counts up within a second.</summary>
        public static int Count(int number, int ticks) { return Mathf.RoundToInt(number * Out(ticks / 60f)); }
    }

    /// <summary>What is pushed and swings back to 0: a squash, a jump of a number. Push it, Step it in Live, draw with its Value.</summary>
    public struct Spring
    {
        public float Value;
        private float _speed;

        /// <summary>Once, when something happens: 0.15 for a squash, 0.35 for a jump of a number.</summary>
        public void Push(float by) { _speed += by; }

        /// <summary>Once in each tick. stiff: how fast it swings; damp: how soon it rests.</summary>
        public void Step(float stiff = 0.14f, float damp = 0.8f)
        {
            _speed = (_speed - Value * stiff) * damp;
            Value += _speed;
        }

        /// <summary>For the stretch of a picture: wider and flatter, or the other way round, with the same area.</summary>
        public Vector2 Squash { get { float by = 1f + Mathf.Clamp(Value, -0.6f, 0.6f); return new Vector2(by, 1f / by); } }
    }
}
