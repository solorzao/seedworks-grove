// Sounds made of a formula, without a file and without Godot. Each is as loud as the others, begins and ends in silence, and each loop closes.
// Made once and kept: private static readonly float[] Pick = Waves.Chime(880f). Played with Sounds.Play(Pick) and Sounds.Loop(Wind, 0.3f).

using System;

namespace Game.Runtime
{
    public static class Waves
    {
        public const int Rate = 22050;
        private const float Peak = 0.8f;

        /// <summary>A soft tone that glides from one pitch to another: up for a jump, down for a loss.</summary>
        public static float[] Tone(float hz, float to = 0f, float seconds = 0.18f)
        {
            float bend = ((to == 0f ? hz : to) - hz) / (2f * seconds);
            return Once(seconds, t => (Sin(hz * t + bend * t * t) + 0.25f * Sin(2f * (hz * t + bend * t * t))) * (1f - t / seconds));
        }

        /// <summary>Glass or a small bell: something is found, reached, won.</summary>
        public static float[] Chime(float hz = 880f, float seconds = 0.9f) { return Once(seconds, t => Bell(t, hz, 4.5f / seconds)); }

        /// <summary>Wood or a step, when it is low a thump: something touches something.</summary>
        public static float[] Knock(float hz = 220f, float seconds = 0.16f)
        {
            return Once(seconds, t => (Sin(hz * t) + 0.4f * Sin(hz * 2.7f * t)) * MathF.Exp(-7f * t / seconds));
        }

        /// <summary>Noise that dies away. low 0.02 is thunder, 0.2 a splash or a crash, 0.8 a hiss.</summary>
        public static float[] Noise(float seconds = 0.4f, float low = 0.2f)
        {
            Random chance = new Random(1);
            float now = 0f;
            return Once(seconds, t => { now += ((float)chance.NextDouble() * 2f - 1f - now) * low; return now * MathF.Exp(-4f * t / seconds); });
        }

        /// <summary>Some notes one after the other: rising for a win, falling for an end. Waves.Tune(0.14f, 523, 659, 784, 1047).</summary>
        public static float[] Tune(float each, params float[] hz)
        {
            return Once(each * hz.Length + 0.7f, t =>
            {
                float sum = 0f;
                for (int i = 0; i < hz.Length; i++) sum += Bell(t - i * each, hz[i], 5f);
                return sum;
            });
        }

        /// <summary>For Sounds.Loop: wind (120 to 700), water (200 to 1800), rain (900 to 6000), something rolling (60 to 400).</summary>
        public static float[] Rush(float low = 120f, float high = 700f, float seconds = 2f)
        {
            Random chance = new Random(2);
            const int Tones = 48;
            float[] hz = new float[Tones], begins = new float[Tones];
            for (int i = 0; i < Tones; i++)
            {
                hz[i] = Whole(low + (high - low) * MathF.Pow((float)chance.NextDouble(), 1.5f), seconds);
                begins[i] = (float)chance.NextDouble();
            }
            return Made(seconds, t => { float sum = 0f; for (int i = 0; i < Tones; i++) sum += Sin(hz[i] * t + begins[i]); return sum; });
        }

        /// <summary>For Sounds.Loop: a motor, wings, a machine. beat: how often in a second it swells.</summary>
        public static float[] Hum(float hz = 110f, float beat = 8f)
        {
            float whole = Whole(hz, 1f), swells = Whole(beat, 1f);
            return Made(1f, t => (Sin(whole * t) + 0.5f * Sin(2f * whole * t) + 0.25f * Sin(3f * whole * t)) * (0.8f + 0.2f * Sin(swells * t)));
        }

        /// <summary>Any formula of the time in seconds, silent at both ends.</summary>
        public static float[] Once(float seconds, Func<float, float> formula)
        {
            return Made(seconds, t => formula(t) * MathF.Min(1f, t * 300f) * MathF.Min(1f, (seconds - t) * 60f));
        }

        private static float[] Made(float seconds, Func<float, float> formula)
        {
            float[] wave = new float[(int)(seconds * Rate)];
            float most = 0.0001f;
            for (int i = 0; i < wave.Length; i++) { wave[i] = formula(i / (float)Rate); most = MathF.Max(most, MathF.Abs(wave[i])); }
            for (int i = 0; i < wave.Length; i++) wave[i] *= Peak / most;
            return wave;
        }

        private static float Bell(float t, float hz, float fades)
        {
            if (t < 0f) return 0f;
            float body = Sin(hz * t) * MathF.Exp(-fades * t), glint = 0.35f * Sin(hz * 2.76f * t) * MathF.Exp(-2.2f * fades * t);
            return MathF.Min(1f, t * 300f) * (body + glint + 0.15f * Sin(hz * 5.4f * t) * MathF.Exp(-4f * fades * t));
        }

        /// <summary>The nearest pitch of which whole waves fit into a loop.</summary>
        private static float Whole(float hz, float seconds) { return MathF.Max(1f, MathF.Round(hz * seconds)) / seconds; }
        private static float Sin(float turns) { return MathF.Sin(MathF.Tau * (turns - MathF.Floor(turns))); }
    }
}
