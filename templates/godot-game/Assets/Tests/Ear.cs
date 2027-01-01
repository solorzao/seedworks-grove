// Nobody who works on a game here can hear it. This finds its sounds and says what would be heard: for the tests in EveryGame.cs, and for
// `python tools/godot_run.py sounds <game>`. A sound is a `static readonly float[]`, Tune or Melody of any class, also several in one array. It is called what its field is called: Pick, or Steps[2].

using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Reflection;
using Game.Runtime;

namespace Game.Tests
{
    public sealed class Ear
    {
        public const int Window = 2048, Hop = 512;
        private const int Few = 400; // numbers: a shorter float[] is no sound
        private const float Hz = Waves.Rate / (float)Window;

        public string Name;
        public object Sound; // the float[] or the Tune
        public float[] Wave;
        public bool Loops;
        public float Loud; // dB below the loudest that there can be, where it is loudest for a fifth of a second
        public float Low, High; // where nine tenths of what is heard lie
        public float First, Last; // the pitch at its beginning and at its end; 0 when it has none
        public float Shrill; // how much of it lies above 4500 Hz, 0 to 1
        public float Clicks = -1f; // the second at which it jumps, as it does nowhere around; -1: it does not
        public readonly List<float[]> Frames = new List<float[]>(); // how strong each pitch is, moment by moment
        /// <summary>What is wrong for certain. A test fails at it.</summary>
        public readonly List<string> Faults = new List<string>();

        public float Seconds { get { return Wave.Length / (float)Waves.Rate; } }

        /// <summary>Every sound of the game.</summary>
        public static List<Ear> All()
        {
            List<Ear> all = new List<Ear>();
            foreach (Type type in typeof(Ear).Assembly.GetTypes().Where(one => !one.ContainsGenericParameters && one.Namespace != typeof(Ear).Namespace && !typeof(Tune).IsAssignableFrom(one)))
                foreach (FieldInfo field in type.GetFields(BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly))
                {
                    if (field.IsLiteral || !(typeof(Tune).IsAssignableFrom(field.FieldType) || field.FieldType.IsArray && !field.FieldType.GetElementType().IsPrimitive || field.FieldType == typeof(float[]))) continue;
                    object value = field.GetValue(null);
                    if (value is float[] || value is Tune) Find(all, field.Name, value);
                    else if (value is IList several) for (int i = 0; i < several.Count; i++) Find(all, field.Name + "[" + i + "]", several[i]);
                }
            return all;
        }

        private static void Find(List<Ear> all, string name, object value)
        {
            if (all.Any(one => one.Sound == value)) return;
            if (value is float[] wave && wave.Length >= Few) all.Add(new Ear { Name = name, Sound = wave, Wave = wave, Loops = Waves.Loops.Contains(wave) });
            if (value is Tune) all.Add(new Ear { Name = name, Sound = value, Loops = value.GetType().Name != "Melody" }); // that one is played once
        }

        /// <summary>Listens to it. A tune is made here, and that takes a moment.</summary>
        public Ear Listen()
        {
            Wave ??= ((Tune)Sound).Wave();
            float most = Wave.Max(Math.Abs), step = 0f;
            for (int i = 1; i < Wave.Length; i++) step = Math.Max(step, Math.Abs(Wave[i] - Wave[i - 1]));
            if (Wave.Any(one => !float.IsFinite(one))) { Faults.Add("a number in it is none, so nobody knows what is heard"); return this; }
            if (most < 0.02f) { Faults.Add("nobody can hear it: it is as good as silent"); return this; }
            if (most > 1.001f) Faults.Add("it goes up to " + Said(most) + " and is cut off at 1, and that rattles");
            if (!Loops)
            {
                if (Math.Abs(Wave[0]) > 0.05f) Faults.Add("it begins with a click: its first number is " + Said(Wave[0]) + " and not 0");
                if (Wave.Skip(Wave.Length - 20).Max(Math.Abs) > 0.05f) Faults.Add("it ends with a click: it is cut off while it is still loud");
            }
            else if (Math.Abs(Wave[0] - Wave[^1]) > Math.Max(step * 1.01f, 0.02f)) Faults.Add("the loop has a seam: from its end to its beginning it jumps by " + Said(Math.Abs(Wave[0] - Wave[^1])) + ", a click each time");
            Clicks = Jump();
            Measure();
            return this;
        }

        /// <summary>Where the wave bends far more sharply than in the 30 thousandths of a second on both sides: a noise or a hard tone does that all the time.</summary>
        private float Jump()
        {
            const int Around = Waves.Rate * 3 / 100;
            float[] bends = new float[Wave.Length];
            for (int i = 2; i < Wave.Length; i++) bends[i] = Math.Abs(Wave[i] - 2f * Wave[i - 1] + Wave[i - 2]);
            for (int i = 2; i < Wave.Length; i++)
            {
                if (bends[i] < 0.12f) continue;
                float beside = 0f;
                for (int k = Math.Max(2, i - Around); k < Math.Min(Wave.Length, i + Around); k++) if (Math.Abs(k - i) > 3) beside = Math.Max(beside, bends[k]);
                if (bends[i] > 4f * beside) return i / (float)Waves.Rate;
            }
            return -1f;
        }

        private void Measure()
        {
            int fifth = Math.Min(Wave.Length, Waves.Rate / 5);
            double sum = 0.0, best = 0.0;
            float slow = 0f;
            double[] heard = new double[Wave.Length]; // what is very low is hardly heard
            for (int i = 0; i < Wave.Length; i++) { slow += (Wave[i] - slow) * 0.03f; heard[i] = Math.Pow(Wave[i] - slow, 2); }
            for (int i = 0; i < Wave.Length; i++) { sum += heard[i] - (i >= fifth ? heard[i - fifth] : 0.0); best = Math.Max(best, sum); }
            Loud = (float)(10.0 * Math.Log10(Math.Max(1e-9, best / fifth)));

            float[] all = new float[Window / 2];
            int hop = Math.Max(Hop, Wave.Length / 1200);
            for (int from = 0; from < Wave.Length; from += hop)
            {
                float[] frame = Strong(from);
                Frames.Add(frame);
                for (int i = 0; i < all.Length; i++) all[i] += frame[i] * frame[i];
            }
            float whole = all.Sum() + 1e-12f, so = 0f;
            for (int i = 0; i < all.Length; i++)
            {
                if (so < whole * 0.05f) Low = i * Hz;
                if (so < whole * 0.95f) High = i * Hz;
                if (i * Hz > 4500f) Shrill += all[i] / whole;
                so += all[i];
            }
            float peak = Frames.Max(one => one.Max());
            float[] pitches = Frames.Where(one => one.Max() > peak * 0.1f).Select(Pitch).ToArray();
            if (pitches.Count(one => one == 0f) * 4 < pitches.Length) { First = pitches.First(one => one > 0f); Last = pitches.Last(one => one > 0f); }
        }

        /// <summary>The one pitch of a moment that stands out, or 0: then it is a noise, or several at once.</summary>
        private static float Pitch(float[] frame)
        {
            int at = Array.IndexOf(frame, frame.Max());
            float around = 0f, whole = 1e-12f;
            for (int i = 0; i < frame.Length; i++) { whole += frame[i] * frame[i]; if (Math.Abs(i - at) < 4) around += frame[i] * frame[i]; }
            if (around < whole * 0.5f || at == 0) return 0f;
            float a = frame[at - 1], b = frame[at], c = at + 1 < frame.Length ? frame[at + 1] : 0f;
            return (at + 0.5f * (a - c) / (a - 2f * b + c - 1e-9f)) * Hz;
        }

        /// <summary>How strong each pitch is in the moment around this place: Fourier's way, the fast one.</summary>
        private float[] Strong(int middle)
        {
            float[] re = new float[Window], im = new float[Window];
            for (int i = 0, back = 0; i < Window; i++)
            {
                int at = middle + i - Window / 2;
                re[back] = at >= 0 && at < Wave.Length ? Wave[at] * (0.5f - 0.5f * MathF.Cos(MathF.Tau * i / Window)) : 0f;
                int bit = Window >> 1;
                for (; (back & bit) != 0; bit >>= 1) back ^= bit;
                back |= bit;
            }
            for (int half = 1; half < Window; half *= 2)
                for (int turn = 0; turn < half; turn++)
                {
                    (float sin, float cos) = MathF.SinCos(-MathF.PI * turn / half);
                    for (int i = turn; i < Window; i += 2 * half)
                    {
                        float x = re[i + half] * cos - im[i + half] * sin, y = re[i + half] * sin + im[i + half] * cos;
                        re[i + half] = re[i] - x; im[i + half] = im[i] - y; re[i] += x; im[i] += y;
                    }
                }
            float[] strong = new float[Window / 2];
            for (int i = 0; i < strong.Length; i++) strong[i] = MathF.Sqrt(re[i] * re[i] + im[i] * im[i]);
            return strong;
        }

        /// <summary>What may be meant that way, beside all the others.</summary>
        public IEnumerable<string> Doubts(List<Ear> all)
        {
            float[] others = all.Where(one => one != this && !(one.Sound is Tune)).Select(one => one.Loud).OrderBy(one => one).ToArray();
            float middle = others.Length == 0 ? Loud : others[others.Length / 2];
            if (!(Sound is Tune) && Loud > middle + 8f) yield return "it is much louder than most others. So play it with a smaller `loud`";
            if (Loud < middle - 20f) yield return "it is so much softer than the others that hardly anybody will hear it";
            if (Clicks >= 0f) yield return "it clicks " + Said(Clicks) + " s after its beginning: it jumps there, as it does nowhere around";
            if (Shrill > 0.35f && Seconds > 0.1f) yield return "it is shrill: " + (int)(Shrill * 100f) + " % of it lies above 4500 Hz";
            // By its name: a game from before there were themes has a Tune without one, and this file is laid into its copy.
            if (Sound is Tune && Sound.GetType().GetMethod("Doubts")?.Invoke(Sound, null) is IEnumerable<string> odd) foreach (string what in odd) yield return what;
            if (Loops && Sound is Tune && all.Any(one => one.Sound is Tune && !one.Loops) && Sound.GetType().GetField("Theme")?.GetValue(Sound) == null)
                yield return "the game has a melody of its own, and this tune has nothing of it. Is there a `theme:`? Then the Melody has to stand above the tune, or it is not there yet";
            if (High < 90f) yield return "it is so low that the speakers of a laptop do not play it";
            if (!Loops && !(Sound is Tune) && Seconds > 4f) yield return "it lasts " + Said(Seconds) + " seconds. Is it meant for Sounds.Loop? Then make it with Waves.Loop";
        }

        /// <summary>One line: how long, how loud, how high.</summary>
        public string Line()
        {
            string high = First <= 0f || Sound is Tune ? "from " + Round(Low) + " to " + Round(High) + " Hz"
                : Math.Abs(First - Last) < 0.06f * First ? "at " + Round(First) + " Hz" : "from " + Round(First) + " Hz to " + Round(Last) + " Hz";
            return Said(Seconds) + " s, " + (int)Math.Round(Loud) + " dB, " + high + (Loops ? ", a loop" : "") + (Sound is Tune tune ? (Loops ? ", a tune: " : ", a theme: ") + tune : "");
        }

        private static int Round(float hz) { return hz < 200f ? (int)Math.Round(hz) : (int)Math.Round(hz / 10f) * 10; }
        private static string Said(float number) { return number.ToString(Math.Abs(number) < 10f ? "0.0#" : "0", CultureInfo.InvariantCulture); }
    }
}
