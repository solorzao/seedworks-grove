// How the instruments of a band sound (Band.cs), each made of a formula. What one knows an instrument by is less the form of its wave than how a note begins,
// what its overtones do while it is held, and how it ends:
//   accordion     three reeds a hair apart, so that they beat; many overtones, no beginning to speak of, and the bellows breathe
//   clarinet      closed at one end: only the odd overtones, hollow and even, without trembling
//   fiddle        a saw that goes through a box of wood, which makes each overtone differently loud; the bow scratches first, and a held note trembles
//   flute         nearly nothing but its lowest tone, breath around it, a small puff first, and it swells more than it bends
//   trumpet       the louder the brighter: the upper tones come later than the lower ones, from a little below
//   tuba          the same far down, round and dark, a puff of air first
//   guitar        plucked near its end, which leaves out every fifth or sixth overtone; the high ones die first
//   piano         a hammer, overtones a little too high, fast away at first and then long
//   glockenspiel  a bar and no string: 1, 2.76, 5.4 times as high
//   drum          a soft boom, a brush that taps, a brush that sweeps
// Each is made once for every third key, by another thread, and played up to one key higher or lower.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading.Tasks;

namespace Game.Runtime
{
    public sealed partial class Band
    {
        private static readonly float[] Releases = { 0.045f, 0.045f, 0.08f, 0.06f, 0.05f, 0.07f, 0.16f, 0.07f, 1.2f, 1f }; // within so many seconds it goes down when a note ends
        private static readonly float[] Longest = { 3.4f, 3.4f, 3.4f, 3.2f, 3f, 2.6f, 2.2f, 2.4f, 1.7f, 0.6f };

        private readonly List<(Plays Who, int Pitch, float Long)> _cuts = new List<(Plays, int, float)>();
        private Task<byte[][]> _samples;
        private int _asked;

        /// <summary>Everybody's notes as Godot takes them, made by another thread.</summary>
        internal Task<byte[][]> Samples { get { Cuts(); return _samples ??= Task.Run(() => _cuts.Select(one => Waves.Bytes(Sampled(one.Who, one.Pitch, one.Long))).ToArray()); } }
        internal override void Forget() { _samples = null; _asked = 0; }
        /// <summary>A second after somebody has asked for it, also when its sounds are not made yet: so the same tick always looks the same. They come in with the next note.</summary>
        internal override bool Ready { get { _ = Samples; return ++_asked > 60; } }

        /// <summary>Which notes are needed, and how long at the slowest: for everything that anybody in this band may ever do in this tune.</summary>
        private void Cuts()
        {
            if (_cuts.Count > 0) return;
            Dictionary<(Plays, int), float> all = new Dictionary<(Plays, int), float>();
            int front = _players.Count(one => Array.IndexOf(Front, one.Plays) >= 0), chordal = _players.Count(one => Array.IndexOf(Chordal, one.Plays) >= 0);
            (bool bare, bool ground) = (_bare, _ground);
            for (int i = 0; i < _players.Length; i++)
            {
                Plays who = _players[i].Plays;
                List<Does> does = new List<Does> { Does.Leads };
                if (Array.IndexOf(Front, who) >= 0) does.AddRange(new[] { Does.Second, Does.Answers, Does.Holds }.Take(front - 1));
                else if (Array.IndexOf(Chordal, who) >= 0) does.AddRange(new[] { Does.Chords, Does.Weaves, Does.Holds }.Take(chordal));
                else does.Add(who == Plays.Tuba ? Does.Bass : who == Plays.Drum ? Does.Keeps : Does.Glints);
                void Needs(int pitch, float beats)
                {
                    (Plays, int) key = (who, (int)Math.Round(pitch / 3.0) * 3);
                    all[key] = Math.Min(Longest[(int)who], Math.Max(beats * 60f / Tempo / Slowest + 0.3f, all.GetValueOrDefault(key)));
                }
                for (int way = 0; way < 2; way++)
                {
                    _bare = way == 0; _ground = way == 1;
                    foreach (Does one in does)
                        for (int bar = 0; bar < Chords.Length; bar++)
                            foreach (Event note in Written(i, one, bar)) Needs(note.Pitch, note.Long);
                }
                for (int bar = 0; bar < Chords.Length && who != Plays.Drum; bar++) { int[] run = RunsUp(_players[i], bar); for (int k = 0; k < 5; k++) Needs(run[k], k < 4 ? 0.24f : 1.6f); }
            }
            (_bare, _ground) = (bare, ground);
            foreach (((Plays who, int pitch), float holds) in all) _cuts.Add((who, pitch, holds));
        }

        private int Sample(Plays who, int pitch, out int made)
        {
            int best = 0, apart = int.MaxValue;
            for (int i = 0; i < _cuts.Count; i++)
                if (_cuts[i].Who == who && Math.Abs(_cuts[i].Pitch - pitch) < apart) { apart = Math.Abs(_cuts[i].Pitch - pitch); best = i; }
            made = _cuts[best].Pitch;
            return best;
        }

        // ------------------------------------------------------------ one note
        /// <summary>One note of an instrument, as loud as those of the others, with a little silence before it.</summary>
        internal static float[] Sampled(Plays who, int pitch, float seconds)
        {
            float hz = 440f * MathF.Pow(2f, (pitch - 69) / 12f);
            int before = (int)(Silent * Waves.Rate);
            float[] all = new float[before + (int)(seconds * Waves.Rate)];
            Span<float> wave = all.AsSpan(before);
            Random chance = new Random((int)who * 101 + pitch);
            if (who < Plays.Guitar) Held(wave, hz, Tones[(int)who], chance);
            else if (who == Plays.Drum) Drummed(wave, pitch, chance);
            else Struck(wave, hz, who, chance);
            int ends = Math.Min(wave.Length, Waves.Rate / 12);
            for (int i = 0; i < ends; i++) { float part = i / (float)ends; wave[wave.Length - 1 - i] *= part * part * (3f - 2f * part); }
            // as loud as the others, as an ear takes it, for which the very low counts less
            float slow = 0f, most = 0f;
            double sum = 0.0;
            int from = who < Plays.Guitar ? Waves.Rate / 10 : 0, to = Math.Min(wave.Length, from + Waves.Rate / 4);
            for (int i = 0; i < wave.Length; i++)
            {
                slow += (wave[i] - slow) * 0.055f; // 200 Hz
                most = MathF.Max(most, MathF.Abs(wave[i]));
                if (i >= from && i < to) sum += (wave[i] - slow) * (wave[i] - slow);
            }
            float louder = MathF.Min(0.2f / (float)Math.Sqrt(sum / (to - from) + 1e-9), 0.95f / (most + 1e-9f));
            for (int i = 0; i < wave.Length; i++) wave[i] *= louder;
            return all;
        }

        /// <summary>What is blown, bowed or pressed. Two waves, a dull and a bright one, and it goes from the one to the other and back.</summary>
        private sealed class Tone
        {
            public Func<int, float, float> Dull, Bright; // how strong an overtone is: the how manieth, and at how many Hz
            public float Rises, Opens, Shines = 1f; // seconds until it is there, seconds until it is bright, and how bright it stays then
            public float Sags, Fades; // so much softer it gets after its beginning, and so much of it fades in a second
            public float Bends, Swells, After = 0.3f, Fast = 5.3f; // trembling: in cents, in loudness, after so many seconds, so often in a second
            public float Breath, Puff, Hiss = 2f; // noise while it is held, and at its beginning; Hiss: so many times as high as the tone
            public float Below; // cents from which it comes up
            public float[] Reeds = { 0f }; // cents beside each other, those that are off are softer
        }

        private static float Hill(float hz, float middle, float wide) { float far = (hz - middle) / wide; return 1f / (1f + far * far); }
        private static float Above(float hz, float from, float steep) { return 1f / (1f + MathF.Pow(hz / from, steep)); } // less and less above it

        /// <summary>The box of a fiddle: the air in it at 275 Hz, its wood at 460 and 550, the bridge around 2500, and valleys between.</summary>
        private static float Box(float hz)
        {
            return 0.34f + 0.9f * Hill(hz, 275f, 40f) + 0.9f * Hill(hz, 460f, 50f) + 0.7f * Hill(hz, 560f, 60f) + 0.6f * Hill(hz, 950f, 110f) + 0.7f * Hill(hz, 1350f, 150f) + 0.8f * Hill(hz, 2500f, 500f) + 0.35f * Hill(hz, 3600f, 400f);
        }

        private static readonly Tone[] Tones =
        {
            new Tone { Dull = (n, hz) => MathF.Pow(n, -0.9f) * Above(hz, 2600f, 3f), Bright = (n, hz) => MathF.Pow(n, -0.55f) * (0.7f + Hill(hz, 1500f, 700f)) * (n % 2 == 0 ? 0.75f : 1f) * Above(hz, 4600f, 4f),
                Rises = 0.045f, Opens = 0.1f, Shines = 0.85f, Swells = 0.07f, After = 0f, Fast = 2.1f, Breath = 0.012f, Puff = 0.03f, Reeds = new[] { -9f, 0f, 9f } },
            new Tone { Dull = (n, hz) => n % 2 == 1 ? MathF.Pow(n, -1.5f) : 0.012f, Bright = (n, hz) => (n % 2 == 1 ? MathF.Pow(n, -0.75f) : 0.02f + 0.07f * MathF.Min(1f, n / 10f)) * Above(hz, 2300f, 3f),
                Rises = 0.035f, Opens = 0.07f, Shines = 0.8f, Sags = 0.1f, Bends = 2f, Breath = 0.01f, Puff = 0.05f, Hiss = 5f },
            new Tone { Dull = (n, hz) => MathF.Pow(n, -1.05f) * Box(hz * 0.985f), Bright = (n, hz) => MathF.Pow(n, -0.85f) * Box(hz * 1.015f),
                Rises = 0.06f, Opens = 0.12f, Shines = 0.55f, Bends = 20f, Swells = 0.1f, After = 0.16f, Fast = 5.8f, Breath = 0.02f, Puff = 0.16f, Hiss = 4.5f, Below = 14f },
            new Tone { Dull = (n, hz) => n == 1 ? 1f : n == 2 ? 0.12f : n == 3 ? 0.03f : 0f, Bright = (n, hz) => n == 1 ? 1f : n == 2 ? 0.36f : n == 3 ? 0.14f : n == 4 ? 0.05f : n == 5 ? 0.02f : 0f,
                Rises = 0.07f, Opens = 0.05f, Shines = 0.6f, Bends = 7f, Swells = 0.24f, After = 0.14f, Fast = 5f, Breath = 0.09f, Puff = 0.26f, Hiss = 1.9f, Below = 8f },
            new Tone { Dull = (n, hz) => MathF.Pow(n, -1.9f), Bright = (n, hz) => (0.45f + 1.1f * Hill(hz, 1250f, 600f)) * Above(hz, 3000f, 3.5f),
                Rises = 0.035f, Opens = 0.075f, Shines = 0.72f, Sags = 0.28f, Bends = 8f, Swells = 0.05f, After = 0.35f, Breath = 0.006f, Puff = 0.05f, Below = 45f },
            new Tone { Dull = (n, hz) => MathF.Pow(n, -2f), Bright = (n, hz) => (0.6f + 1.2f * Hill(hz, 260f, 150f)) * MathF.Pow(n, -0.35f) * Above(hz, 620f, 3.2f),
                Rises = 0.05f, Opens = 0.08f, Shines = 0.62f, Sags = 0.3f, Fades = 0.5f, Breath = 0.01f, Puff = 0.1f, Hiss = 6f, Below = 35f },
        };

        private static readonly int Table = 4096;

        private static float[] Waved(Func<int, float, float> strong, float hz, out float whole)
        {
            float[] wave = new float[Table + 1];
            whole = 0f;
            for (int n = 1; n * hz < 9500f && n <= 60; n++)
            {
                float one = strong(n, n * hz);
                if (one < 0.0005f) continue;
                whole += one * one;
                float begins = n * n * 0.37f; // all at once would be a spike
                for (int i = 0; i <= Table; i++) wave[i] += one * MathF.Sin(MathF.Tau * (n * i / (float)Table + begins));
            }
            whole = MathF.Sqrt(whole);
            for (int i = 0; i <= Table; i++) wave[i] /= whole;
            return wave;
        }

        private static void Held(Span<float> wave, float hz, Tone tone, Random chance)
        {
            float[] dull = Waved(tone.Dull, hz, out _), bright = Waved(tone.Bright, hz, out _);
            float deep = 0f, middle = 0f, by = 2f * MathF.Sin(MathF.PI * MathF.Min(5000f, hz * tone.Hiss) / Waves.Rate), began = 6.28f * (float)chance.NextDouble();
            double[] at = tone.Reeds.Select(_ => chance.NextDouble() * Table).ToArray(), turn = new double[at.Length];
            float mix = 0f, swell = 1f;
            for (int i = 0; i < wave.Length; i++)
            {
                float t = i / (float)Waves.Rate;
                if (i % 32 == 0)
                {
                    float grown = Math.Clamp((t - tone.After) / 0.35f, 0f, 1f), sway = MathF.Sin(MathF.Tau * tone.Fast * t + began) * grown;
                    float cents = tone.Bends * sway - tone.Below * MathF.Exp(-t / 0.022f);
                    for (int k = 0; k < at.Length; k++) turn[k] = hz * Math.Pow(2.0, (cents + tone.Reeds[k]) / 1200.0) * Table / Waves.Rate;
                    float opens = Math.Clamp(t / tone.Opens, 0f, 1f);
                    mix = Math.Clamp(opens * opens * (tone.Shines + (1f - tone.Shines) * MathF.Exp(-Math.Max(0f, t - tone.Opens) / 0.09f)) + (tone.Bends > 10f ? 0.4f * sway : 0.5f * tone.Swells * sway), 0f, 1f);
                    swell = (1f + tone.Swells * sway) * (1f - tone.Sags * (1f - MathF.Exp(-Math.Max(0f, t - tone.Rises) / 0.08f))) * MathF.Exp(-tone.Fades * t);
                }
                float sum = 0f;
                for (int k = 0; k < at.Length; k++)
                {
                    int here = (int)at[k];
                    float part = (float)(at[k] - here), a = dull[here] + part * (dull[here + 1] - dull[here]), b = bright[here] + part * (bright[here + 1] - bright[here]);
                    sum += (a + mix * (b - a)) * (tone.Reeds[k] == 0f ? 1f : 0.62f);
                    at[k] += turn[k];
                    if (at[k] >= Table) at[k] -= Table;
                }
                deep += by * middle;
                middle += by * ((float)chance.NextDouble() * 2f - 1f - deep - 0.7f * middle);
                float rises = Math.Clamp(t / tone.Rises, 0f, 1f);
                rises = rises * rises * (3f - 2f * rises);
                wave[i] = (sum / at.Length * rises + middle * (tone.Breath * rises + tone.Puff * MathF.Exp(-t / 0.035f) * Math.Min(1f, t * 300f))) * swell;
            }
        }

        /// <summary>A string or a bar that is struck once: each overtone rings and fades by itself.</summary>
        private static void Struck(Span<float> wave, float hz, Plays who, Random chance)
        {
            void Ring(Span<float> to, double high, float loud, float fades)
            {
                if (high > 9500.0 || loud < 0.0005f) return;
                double turn = Math.Tau * high / Waves.Rate, less = Math.Exp(-fades / Waves.Rate), a = 2.0 * Math.Cos(turn) * less, b = less * less, before = 0.0, now = Math.Sin(turn) * less * loud;
                for (int i = 1; i < to.Length; i++) { to[i] += (float)now; double next = a * now - b * before; before = now; now = next; }
            }
            if (who == Plays.Glockenspiel) { Ring(wave, hz, 1f, 2.4f); Ring(wave, hz * 1.0012, 0.25f, 2f); Ring(wave, hz * 2.756, 0.4f, 7f); Ring(wave, hz * 5.404, 0.2f, 16f); }
            else
                for (int n = 1; n <= 30 && n * hz < 9500f; n++)
                {
                    if (who == Plays.Guitar)
                        Ring(wave, n * hz * Math.Sqrt(1.0 + 0.00006 * n * n), MathF.Abs(MathF.Sin(MathF.PI * n * 0.19f)) * MathF.Pow(n, -0.9f) * (0.5f + Hill(n * hz, 110f, 40f) + 0.8f * Hill(n * hz, 220f, 70f)) * Above(n * hz, 3800f, 2f), 1.1f + hz / 260f + 0.5f * n);
                    else
                    {
                        float loud = (0.25f + MathF.Abs(MathF.Sin(MathF.PI * n * 0.123f))) * MathF.Pow(n, -1f) * Above(n * hz, 1900f, 2.2f), fades = 1.6f + hz / 180f + 0.22f * n;
                        double high = n * hz * Math.Sqrt(1.0 + 0.0004 * n * n);
                        Ring(wave, high * 0.99985, 0.72f * loud, fades * 1.9f); Ring(wave, high * 1.0003, 0.3f * loud, fades * 0.35f); // three strings, which soon no longer swing together
                    }
                }
            float soft = 0f, knock = who == Plays.Glockenspiel ? 0.25f : who == Plays.Guitar ? 0.5f : 0.35f, dull = who == Plays.Piano ? 0.12f : 0.5f;
            for (int i = 0; i < wave.Length; i++)
            {
                float t = i / (float)Waves.Rate;
                if (t < 0.06f) { soft += ((float)chance.NextDouble() * 2f - 1f - soft) * dull; wave[i] += knock * soft * MathF.Exp(-t / 0.007f); }
                if (t < 0.004f) wave[i] *= t / 0.004f;
            }
        }

        private static void Drummed(Span<float> wave, int which, Random chance)
        {
            float deep = 0f, middle = 0f, high = which == 36 ? 260f : which == 39 ? 2300f : 4200f, by = 2f * MathF.Sin(MathF.PI * high / Waves.Rate);
            double turns = 0.0;
            for (int i = 0; i < wave.Length; i++)
            {
                float t = i / (float)Waves.Rate;
                deep += by * middle;
                middle += by * ((float)chance.NextDouble() * 2f - 1f - deep - (which == 36 ? 1f : 1.4f) * middle);
                turns += (which == 36 ? 62f + 60f * MathF.Exp(-t / 0.03f) : 190f) / Waves.Rate;
                float skin = MathF.Sin((float)(Math.Tau * (turns % 1.0))), sweep = Math.Clamp(t / 0.22f, 0f, 1f);
                wave[i] = which == 36 ? skin * MathF.Exp(-t / 0.13f) + 0.45f * MathF.Sin(MathF.Tau * 148f * t) * MathF.Exp(-t / 0.06f) + 0.25f * middle * MathF.Exp(-t / 0.02f)
                    : which == 39 ? middle * (MathF.Exp(-t / 0.045f) + 0.12f * MathF.Exp(-t / 0.15f)) + 0.35f * skin * MathF.Exp(-t / 0.035f)
                    : middle * MathF.Sin(MathF.PI * MathF.Sqrt(sweep)) * (0.75f + 0.25f * MathF.Sin(MathF.Tau * 31f * t));
                wave[i] *= Math.Min(1f, t / 0.003f);
            }
        }

        // ------------------------------------------------------------ as a wave, to be measured
        private sealed class Paper : IHeard
        {
            private sealed class One { public int Sample; public double At; public float Pitch, Loud, To; public bool Ends; }
            private readonly Dictionary<long, One> _all = new Dictionary<long, One>();
            private readonly byte[][] _samples;
            private readonly List<long> _over = new List<long>();
            private long _count;
            public Paper(byte[][] samples) { _samples = samples; }
            public long Play(int sample, float later, float pitch, float loud) { _all[++_count] = new One { Sample = sample, At = (Silent - later * pitch) * Waves.Rate, Pitch = pitch, Loud = loud, To = loud }; return _count; }
            public void Loud(long voice, float loud) { if (_all.TryGetValue(voice, out One one)) one.To = loud; }
            public void Stop(long voice) { if (_all.TryGetValue(voice, out One one)) { one.To = 0f; one.Ends = true; } }

            public void Mix(Span<float> to)
            {
                foreach ((long voice, One one) in _all)
                {
                    ReadOnlySpan<short> wave = MemoryMarshal.Cast<byte, short>(_samples[one.Sample]);
                    for (int i = 0; i < to.Length; i++, one.At += one.Pitch)
                    {
                        int at = (int)one.At;
                        if (at < 0) continue;
                        if (at + 1 >= wave.Length) { one.Ends = true; break; }
                        float part = (float)(one.At - at);
                        to[i] += (wave[at] + part * (wave[at + 1] - wave[at])) / 32000f * (one.Loud + (one.To - one.Loud) * i / to.Length);
                    }
                    one.Loud = one.To;
                    if (one.Ends) _over.Add(voice);
                }
                foreach (long voice in _over) _all.Remove(voice);
                _over.Clear();
            }
        }

        /// <summary>So many ticks of it as they are heard, for whoever measures. live: what the view does in each of them.</summary>
        internal float[] Record(int ticks, Action<Band, int> live = null)
        {
            Cuts();
            Band other = (Band)MemberwiseClone(); // the one that is played now goes on
            other._players = _players.Select(one => new Player { Plays = one.Plays, Moves = one.Moves }).ToArray();
            other._coming = new List<Event>(); other._sounding = new List<Sounding>();
            Paper paper = new Paper(Samples.Result);
            float[] all = new float[ticks * (Waves.Rate / 60) + ticks / 2]; // 22050 in 60 ticks
            live?.Invoke(other, 0);
            other.Begins();
            for (int tick = 0, at = 0; tick < ticks; tick++)
            {
                int to = (int)((tick + 1L) * Waves.Rate / 60);
                if (tick > 0) live?.Invoke(other, tick);
                other.Step(paper);
                paper.Mix(all.AsSpan(at, to - at));
                at = to;
            }
            return all;
        }

        /// <summary>One round with everybody, closed to a loop. Nobody has to fear the seam: it is played note by note, and never begins anew.</summary>
        public override float[] Wave(bool drive = false)
        {
            if (drive) return new float[2];
            int ticks = (int)MathF.Ceiling(Chords.Length * 4 / Own), rings = 120, round = (int)((double)Chords.Length * 4 / Own / 60.0 * Waves.Rate);
            float[] all = Record(ticks + rings, (band, _) => band._until = Chords.Length * 4);
            float[] wave = new float[round];
            for (int i = 0; i < all.Length; i++) wave[i % round] += all[i];
            return wave;
        }
    }
}
