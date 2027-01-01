// Sounds made of a formula, without a file and without Godot. Each is as loud as the others, begins and ends in silence, and each loop closes.
// Made once and kept: private static readonly float[] Pick = Waves.Chime(880f). Played with Sounds.Play(Pick) and Sounds.Loop(Wind, 0.3f).
// Nobody who works here can hear: `python tools/godot_run.py sounds <game>` measures and draws each one, and says what would be heard as a fault.

using System;
using System.Collections.Generic;

namespace Game.Runtime
{
    public static class Waves
    {
        public const int Rate = 22050;
        private const float Peak = 0.8f;

        /// <summary>Those that are made for Sounds.Loop.</summary>
        public static readonly HashSet<float[]> Loops = new HashSet<float[]>();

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

        /// <summary>Something swings or flies past.</summary>
        public static float[] Whoosh(float seconds = 0.35f, float low = 250f, float high = 1600f)
        {
            Random chance = new Random(4);
            float deep = 0f, middle = 0f, soft = 0f;
            return Once(seconds, t =>
            {
                float hump = Sin(0.5f * t / seconds), by = 2f * MathF.Sin(MathF.PI * (low + (high - low) * hump) / Rate);
                deep += by * middle;
                middle += by * ((float)chance.NextDouble() * 2f - 1f - deep - 0.5f * middle);
                soft += (middle - soft) * by; // else it hisses
                return soft * hump * hump;
            });
        }

        /// <summary>Something falls into water, and drops come after it.</summary>
        public static float[] Splash(float seconds = 0.8f)
        {
            Random chance = new Random(5);
            float now = 0f;
            float[] at = new float[7], hz = new float[7];
            for (int i = 0; i < at.Length; i++) { at[i] = seconds * (0.12f + 0.6f * (float)chance.NextDouble()); hz[i] = 500f + 600f * (float)chance.NextDouble(); }
            return Once(seconds, t =>
            {
                now += ((float)chance.NextDouble() * 2f - 1f - now) * (0.06f + 0.24f * MathF.Exp(-9f * t / seconds));
                float sum = now * MathF.Exp(-6f * t / seconds);
                for (int i = 0; i < at.Length; i++) if (t > at[i]) { float s = t - at[i]; sum += 0.13f * Sin(hz[i] * s * (1f + 4f * s)) * MathF.Exp(-45f * s) * MathF.Min(1f, s * 300f); }
                return sum;
            });
        }

        /// <summary>A foot on the ground: 90 on earth, 200 on wood.</summary>
        public static float[] Step(float hz = 90f)
        {
            Random chance = new Random(6);
            float now = 0f;
            return Once(0.14f, t => { now += ((float)chance.NextDouble() * 2f - 1f - now) * 0.25f; return Sin(hz * t) * MathF.Exp(-38f * t) + 0.6f * now * MathF.Exp(-50f * t); });
        }

        /// <summary>Many tiny bells: magic, a treasure, a wish.</summary>
        public static float[] Sparkle(float hz = 1047f, float seconds = 0.9f)
        {
            int[] steps = { 0, 7, 4, 12, 9, 16, 12 };
            return Once(seconds, t =>
            {
                float sum = 0f;
                for (int i = 0; i < steps.Length; i++) { float s = t - i * seconds * 0.075f, high = hz * MathF.Pow(2f, steps[i] / 12f); if (s > 0f) sum += Sin(high * s) * MathF.Exp(-9f * s) * MathF.Min(1f, s * 200f); }
                return sum;
            });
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

        /// <summary>A wheel over the joint of two rails. hollow: as on a bridge. close: it comes back from the walls, as in a tunnel.</summary>
        public static float[] Clack(float hollow = 0f, float close = 0f)
        {
            Random chance = new Random(9);
            float now = 0f;
            float One(float t) { return t < 0f ? 0f : Sin(170f * (1f - 0.4f * hollow) * t) * MathF.Exp(-(42f - 52f * hollow) * t) + 0.16f * Sin(820f * t) * MathF.Exp(-70f * t); }
            return Once(0.16f + 0.2f * hollow + 0.3f * close, t =>
            {
                now += ((float)chance.NextDouble() * 2f - 1f - now) * 0.2f;
                return One(t) + 0.7f * now * MathF.Exp(-75f * t) + close * (0.45f * One(t - 0.07f) + 0.28f * One(t - 0.15f) + 0.16f * One(t - 0.24f));
            });
        }

        /// <summary>The whistle of a train: a soft chord of steam that bends up when it begins and down when it ends.</summary>
        public static float[] Whistle(float hz = 520f, float seconds = 1.3f)
        {
            Random chance = new Random(10);
            float[] tones = { 1f, 1.26f, 1.5f }, at = new float[3];
            float breath = 0f;
            return Once(seconds, t =>
            {
                float opens = MathF.Min(1f, t / 0.12f) * MathF.Min(1f, (seconds - t) / 0.25f), sum = 0f;
                for (int i = 0; i < 3; i++) { at[i] += hz * tones[i] * (0.94f + 0.06f * opens) / Rate; sum += Sin(at[i]) + 0.18f * Sin(2f * at[i]); }
                breath += ((float)chance.NextDouble() * 2f - 1f - breath) * 0.3f;
                return (sum / 3f + 0.18f * breath) * opens;
            });
        }

        /// <summary>For Sounds.Loop: brakes on iron wheels, quiet.</summary>
        public static float[] Squeal()
        {
            return Loop(2f, t => (Sin(1180f * t) + 0.6f * Sin(1187f * t) + 0.3f * Sin(1772f * t)) * (0.7f + 0.3f * Sin(3.5f * t)));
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
            return Loop(seconds, t => { float sum = 0f; for (int i = 0; i < Tones; i++) sum += Sin(hz[i] * t + begins[i]); return sum; });
        }

        /// <summary>For Sounds.Loop: a motor, wings, a machine. beat: how often in a second it swells.</summary>
        public static float[] Hum(float hz = 110f, float beat = 8f)
        {
            float whole = Whole(hz, 1f), swells = Whole(beat, 1f);
            return Loop(1f, t => (Sin(whole * t) + 0.5f * Sin(2f * whole * t) + 0.25f * Sin(3f * whole * t)) * (0.8f + 0.2f * Sin(swells * t)));
        }

        /// <summary>For Sounds.Loop: a heart that beats so often in a minute.</summary>
        public static float[] Heart(float beats = 70f)
        {
            float Thump(float t, float hz) { return t < 0f || t > 0.2f ? 0f : (Sin(hz * t) + 0.5f * Sin(2f * hz * t)) * Sin(2.5f * t) * MathF.Exp(-9f * t); }
            return Loop(60f / beats, t => Thump(t - 0.02f, 62f) + 0.7f * Thump(t - 0.02f - 17f / beats, 55f));
        }

        /// <summary>For Sounds.Loop: a warm night.</summary>
        public static float[] Crickets()
        {
            float Chirp(float t, float every, float hz) // three short strokes, and then a rest
            {
                t -= MathF.Floor(t / every) * every;
                float stroke = t * 28f;
                return stroke >= 3f ? 0f : Sin(hz * t) * MathF.Pow(Sin(0.5f * (stroke - MathF.Floor(stroke))), 2f);
            }
            return Loop(3f, t => Chirp(t, 0.6f, 3200f) + 0.45f * Chirp(t + 0.35f, 0.75f, 2750f));
        }

        /// <summary>For Sounds.Loop: birds in the morning, each with a few whistles.</summary>
        public static float[] Birds(float seconds = 7f)
        {
            Random chance = new Random(8);
            List<float[]> all = new List<float[]>();
            for (float at = 0.1f; at < seconds - 0.9f; at += 0.5f + 0.9f * (float)chance.NextDouble())
            {
                float hz = 1700f + 900f * (float)chance.NextDouble(), bend = 3000f * ((float)chance.NextDouble() - 0.4f), loud = 0.3f + 0.7f * (float)chance.NextDouble();
                for (int i = chance.Next(2, 5); i > 0; i--) all.Add(new[] { at + 0.15f * i, hz, bend, loud });
            }
            return Loop(seconds, t =>
            {
                float sum = 0f;
                foreach (float[] one in all) { float s = t - one[0]; if (s > 0f && s < 0.11f) sum += one[3] * Sin(one[1] * s + one[2] * s * s) * MathF.Pow(Sin(s / 0.22f), 2f); }
                return sum;
            });
        }

        /// <summary>For Sounds.Loop: any formula of the time in seconds that is at its end where it began.</summary>
        public static float[] Loop(float seconds, Func<float, float> formula) { float[] wave = Made(seconds, formula); Loops.Add(wave); return wave; }

        /// <summary>Any formula of the time in seconds, silent at both ends.</summary>
        public static float[] Once(float seconds, Func<float, float> formula)
        {
            return Made(seconds, t => formula(t) * MathF.Min(1f, t * 300f) * MathF.Min(1f, (seconds - t) * 60f));
        }

        /// <summary>As Godot and a .wav file take them: 16 bits for each.</summary>
        public static byte[] Bytes(float[] wave)
        {
            byte[] data = new byte[wave.Length * 2];
            for (int i = 0; i < wave.Length; i++) BitConverter.TryWriteBytes(new Span<byte>(data, i * 2, 2), (short)(Math.Clamp(wave[i], -1f, 1f) * 32000f));
            return data;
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
