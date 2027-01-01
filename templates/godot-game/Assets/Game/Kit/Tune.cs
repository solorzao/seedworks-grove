// A quiet tune that a game can have for hours: soft chords that lead somewhere and come back, and a few notes over them. Made of a formula,
// without a file. One line makes it, and Sounds.Sing(Night) in Begin plays it round and round, without a seam:
//   private static readonly Tune Night = new Tune(Mood.Calm, 7);      another number is another tune. Two games should not have the same
//   new Tune(Mood.Merry, 3, tempo: 112, key: 2)                       beats in a minute (60 to 140); 0 is C, 2 D, 9 A. Left out, both fit the mood
//   Sounds.Sing(Night, 0.5f, lively: danger)                          also in every tick: how loud, and how much is heard of its second voice, which drives
// It is sixteen bars, 30 to 60 seconds. What it is made of stands in Notes, and `python tools/godot_run.py sounds <game>` shows it.

using System;
using System.Collections.Generic;
using System.Threading.Tasks;

namespace Game.Runtime
{
    public enum Mood { Calm, Merry, Mysterious, Tense, Sad }

    public sealed class Tune
    {
        /// <summary>At and Long in beats; Pitch as on a piano: 60 is the C in the middle, 61 one key higher.</summary>
        public struct Note { public float At, Long; public int Pitch; public Voice Voice; }
        public enum Voice { Chord, Bass, Song, Drive }

        private const int Bars = 16;
        private static readonly int[] Major = { 0, 2, 4, 5, 7, 9, 11 }, Dorian = { 0, 2, 3, 5, 7, 9, 10 }, Minor = { 0, 2, 3, 5, 7, 8, 10 }, Harmonic = { 0, 2, 3, 5, 7, 8, 11 };
        // Which chords follow each other, by the step of the scale that each stands on. Every four end open, so that they lead on.
        private static readonly string[][] First = { new[] { "1645", "1345", "1425" }, new[] { "1415", "1645", "1465" }, new[] { "1417", "1347", "1747" }, new[] { "1465", "1645", "1415" }, new[] { "1637", "1647", "1467" } };
        private static readonly string[][] Then = { new[] { "4165", "6425" }, new[] { "6425", "4165" }, new[] { "3417", "4147" }, new[] { "4165", "6145" }, new[] { "4137", "6347" } };
        // A bar in eighths: x begins a note, - holds it, a dot is a rest.
        private static readonly string[] Slow = { "x--xx---", "x---x-x-", "..x-x---", "x-x-x---", "x-----.." }, Quick = { "x-xxx-x-", "xxx-x---", "x-.xx---", "x-x-xxx-" }, Short = { "xxx-..x-", "x-.xx-..", "..xxx---" };

        public readonly Mood Mood;
        public readonly int Tempo, Key;
        public readonly string Chords;
        public readonly List<Note> Notes = new List<Note>();
        public float Seconds { get { return Bars * 4 * Beat / (float)Waves.Rate; } }
        private int Beat { get { return Waves.Rate * 60 / Tempo; } }

        /// <summary>Both voices as Godot takes them, made once, by another thread: it takes a moment, and no game waits for it.</summary>
        public Task<(byte[] Song, byte[] Drive)> Made { get { return _made ??= Task.Run(() => (Waves.Bytes(Wave()), Waves.Bytes(Wave(true)))); } }
        private Task<(byte[], byte[])> _made;

        private readonly int[] _scale;
        private readonly Random _chance;

        public Tune(Mood mood, int number = 1, int tempo = 0, int key = -1)
        {
            _chance = new Random(number * 31 + (int)mood);
            Mood = mood;
            Tempo = tempo == 0 ? new[] { 70, 108, 72, 88, 66 }[(int)mood] + _chance.Next(7) : Math.Clamp(tempo, 60, 140);
            Key = (key < 0 ? _chance.Next(12) : key) % 12;
            _scale = new[] { Major, Major, Dorian, Harmonic, Minor }[(int)mood];
            string first = Any(First[(int)mood]), then = Any(Then[(int)mood]);
            Chords = first + first.Substring(0, 3) + "1" + then + first; // the second time it comes home, the last time it leads to the beginning
            for (int bar = 0; bar < Bars; bar++) Under(bar);
            List<Note> song = Phrase(0, _chance.Next(2) * 2 + 2);
            int home = Place(Key, 60); // where the second time ends: the nearer of the two
            if (song[song.Count - 1].Pitch - home > 6) home += 12;
            foreach (int bar in new[] { 0, 4, 12 })
                foreach (Note one in song)
                {
                    if (bar == 4 && one.At < 8f || bar == 12 && one.At >= 8f) continue; // the chords alone: a melody that never rests gets on one's nerves
                    Note note = one;
                    note.At += bar * 4f;
                    if (bar == 4 && one.At >= 12f) note.Pitch = home;
                    Notes.Add(note);
                }
            Notes.AddRange(Phrase(8, home > 71 ? 6 : 3));
        }

        public override string ToString()
        {
            string name = new[] { "C", "C sharp", "D", "E flat", "E", "F", "F sharp", "G", "A flat", "A", "B flat", "B" }[Key];
            return Mood + ", " + name + (_scale == Major ? " major" : _scale == Dorian ? " dorian" : " minor") + ", " + Tempo + " beats a minute, chords " + Chords.Insert(12, " ").Insert(8, " ").Insert(4, " ");
        }

        /// <summary>The whole of it as numbers from -1 to 1: the tune, or its second voice alone.</summary>
        public float[] Wave(bool drive = false)
        {
            float[] all = new float[Bars * 4 * Beat], song = new float[all.Length];
            bool merry = Mood == Mood.Merry;
            foreach (Note note in Notes)
            {
                if (drive != (note.Voice == Voice.Drive)) continue;
                float seconds = note.Long * 60f / Tempo;
                if (note.Voice == Voice.Chord) foreach (float beside in new[] { 0.9985f, 1.0015f }) Add(all, note, Warm, beside, 0.045f, 0.5f, seconds, 1.1f, 0f);
                if (note.Voice == Voice.Bass) Add(all, note, Warm, 1f, 0.15f, 0.05f, seconds, 0.5f, 0.35f);
                if (note.Voice == Voice.Song) Add(song, note, Clear, 1f, 0.3f, 0.014f, seconds, merry ? 0.5f : 1.2f, merry ? 2.4f : 1.3f);
                if (note.Voice == Voice.Drive) Add(all, note, Warm, 1f, note.Pitch < 50 ? 0.16f : 0.1f, 0.01f, seconds, 0.2f, 4f);
            }
            int late = Beat * 3 / 4; // an echo makes room around the few notes
            for (int i = 0; i < all.Length; i++) all[i] += song[i] + 0.3f * song[(i - late + all.Length) % all.Length] + 0.11f * song[(i - 2 * late + all.Length) % all.Length];
            return all;
        }

        // ------------------------------------------------------------ what is played
        /// <summary>The chord of a bar, its bass, and the second voice: all in the same place of the piano, so that each goes only a little way to the next.</summary>
        private void Under(int bar)
        {
            int root = Chords[bar] - '1';
            int[] chord = { Place(Key + Step(root), 55), Place(Key + Step(root + 2), 55), Place(Key + Step(root + 4), 55) };
            int low = Place(Key + Step(root), 38);
            foreach (int pitch in chord) Put(bar * 4f, 4f, pitch, Voice.Chord);
            if (Mood == Mood.Merry) { Put(bar * 4f, 2f, low, Voice.Bass); Put(bar * 4f + 2f, 2f, low + (Step(root + 4) - Step(root)), Voice.Bass); }
            else Put(bar * 4f, 4f, low, Voice.Bass);
            Array.Sort(chord);
            for (int i = 0; i < 8; i++) Put(bar * 4f + i * 0.5f, 0.5f, chord[new[] { 0, 1, 2, 1, 0, 2, 1, 2 }[i]] + 12, Voice.Drive);
            for (int i = 0; i < 4; i++) Put(bar * 4f + i, 0.5f, low, Voice.Drive);
        }

        /// <summary>Four bars of the song: up and then down, mostly in steps. What is held belongs to the chord; only short ones off the beat pass between.</summary>
        private List<Note> Phrase(int bar, int at)
        {
            string[] bars = Mood == Mood.Merry ? Quick : Mood == Mood.Tense ? Short : Slow;
            string one = Any(bars), two = Any(bars);
            List<Note> made = new List<Note>();
            for (int i = 0; i < 4; i++)
            {
                string bow = i == 3 ? "x-----.." : i == 1 ? two : one;
                for (int eighth = 0; eighth < 8; eighth++)
                {
                    if (bow[eighth] != 'x') continue;
                    int holds = 1;
                    while (eighth + holds < 8 && bow[eighth + holds] == '-') holds++;
                    int way = (i < 2 ? 1 : -1) * (_chance.Next(4) == 0 ? -1 : 1);
                    if (at + way > 8 || at + way < 0) way = -way;
                    int next = at + way;
                    int near = holds > 2 || eighth % 4 == 0 ? 0 : holds; // on the beat it belongs to the chord, off it a short one may pass
                    for (int far = 2; next < 0 || next > 8 || !Fits(next, Chords[bar + i] - '1', near); far++) next = at + (far % 2 == 0 ? -way : way) * ((far + 1) / 2);
                    at = next;
                    made.Add(new Note { At = (bar + i) * 4f + eighth * 0.5f, Long = holds * 0.5f, Pitch = Place(Key, 60) + Step(at), Voice = Voice.Song });
                }
            }
            return made;
        }

        /// <summary>A note of the chord, or near 1: any, or near 2: any that is no half step beside one of the chord, which would rub.</summary>
        private bool Fits(int step, int root, int near)
        {
            bool rubs = false;
            foreach (int over in new[] { 0, 2, 4 })
            {
                int apart = ((Step(step) - Step(root + over)) % 12 + 12) % 12;
                if (apart == 0) return true;
                rubs |= apart == 1 || apart == 11;
            }
            return near == 1 || near == 2 && !rubs;
        }

        /// <summary>A step of the scale in keys of the piano.</summary>
        private int Step(int step) { int octave = (int)MathF.Floor(step / 7f); return octave * 12 + _scale[step - octave * 7]; }
        /// <summary>The same note within the twelve keys that begin here.</summary>
        private static int Place(int pitch, int from) { return from + ((pitch - from) % 12 + 12) % 12; }
        private void Put(float at, float beats, int pitch, Voice voice) { Notes.Add(new Note { At = at, Long = beats, Pitch = pitch, Voice = voice }); }
        private string Any(string[] of) { return of[_chance.Next(of.Length)]; }

        // ------------------------------------------------------------ how it sounds
        // One wave of each, with a few overtones: looked up, that is much faster than a sine.
        private static readonly float[] Warm = One(1f, 0.38f, 0.14f, 0.06f, 0.02f), Clear = One(1f, 0.22f, 0.02f, 0.05f);

        private static float[] One(params float[] tones)
        {
            float[] wave = new float[4096];
            for (int i = 0; i < wave.Length; i++) for (int n = 0; n < tones.Length; n++) wave[i] += tones[n] * MathF.Sin(MathF.Tau * (n + 1) * i / 4096f);
            return wave;
        }

        /// <summary>Lays a note over what is there. What rings on after the end comes in at the beginning: so the loop closes.</summary>
        private void Add(float[] all, Note note, float[] wave, float beside, float loud, float rises, float seconds, float rings, float fades)
        {
            int from = (int)(note.At * Beat), many = (int)((seconds + rings) * Waves.Rate);
            int up = (int)(rises * Waves.Rate), down = (int)(seconds * Waves.Rate), to = from % all.Length;
            uint turn = (uint)(440.0 * Math.Pow(2.0, (note.Pitch - 69) / 12.0) * beside / Waves.Rate * 4294967296.0), at = 0; // a whole turn is all that fits into it
            float less = MathF.Exp(-fades / Waves.Rate);
            for (int i = 0; i < many; i++)
            {
                float now = loud;
                if (i < up) { float part = i / (float)up; now *= part * part * (3f - 2f * part); }
                if (i > down) { float part = (many - i) / (float)(many - down); now *= part * part * (3f - 2f * part); }
                all[to] += now * wave[at >> 20];
                loud *= less;
                at += turn;
                if (++to == all.Length) to = 0;
            }
        }
    }
}
