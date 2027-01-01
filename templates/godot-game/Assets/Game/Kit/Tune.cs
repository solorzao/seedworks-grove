// A quiet tune that a game can have for hours: soft chords that lead somewhere and come back, and a few notes over them. Made of a formula,
// without a file. One line makes it, and Sounds.Sing(Song) in Begin plays it round and round, without a seam:
//   private static readonly Tune Song = new Tune(Mood.Calm, 7);       another number is another tune. Two games should not have the same
//   new Tune(Mood.Merry, 3, tempo: 112, key: 2)                       beats in a minute (60 to 140); 0 is C, 2 D, 9 A. Left out, both fit the mood
//   Sounds.Sing(Song, 0.5f, lively: danger)                           also in every tick: how loud, and how much is heard of its second voice, which drives
// Each mood has an instrument: Calm a flute, Merry plucked strings, Mysterious a music box, Tense a low organ, Sad soft strings.
//
// A game with a story has a melody of its own, its theme. Each place has a tune of its own, and the theme comes back in all of them:
//   private static readonly Melody Fox = new Melody(4);                 another number is another melody. It stands above the tunes that take it
//   private static readonly Tune Village = new Tune(Mood.Merry, 1, theme: Fox), Lake = new Tune(Mood.Sad, 2, theme: Fox, bars: 32);
//   Sounds.Moment(Fox)                                                once, whole and bright, with bells: a lamp burns again, the end
//   new Melody("1:2 5:2 4 3 4:2 | 2:2 ...")                            one of your own, two to four bars: the step of the scale (1 is home, 8 is home
//                                                                     higher up, 0 is just below 1) and how many eighths it lasts, 1 if left out;
//                                                                     r is a rest, a bar has 8 eighths, and | is only for the eye
// A tune is sixteen bars, 30 to 60 seconds. bars: 32 is for a place where somebody stays long: a second part, and a part without the song.
// A tune that single instruments play, which come in one by one, and of which one may play wrong: Kit/Band.cs.
// What it is made of stands in Notes, and `python tools/godot_run.py sounds <game>` draws it, with the theme in gold, and says what is odd in a theme.

using System;
using System.Collections.Generic;
using System.Threading.Tasks;

namespace Game.Runtime
{
    public enum Mood { Calm, Merry, Mysterious, Tense, Sad }

    public class Tune
    {
        /// <summary>At and Long in beats; Pitch as on a piano: 60 is the C in the middle, 61 one key higher.</summary>
        public struct Note { public float At, Long; public int Pitch; public Voice Voice; }
        public enum Voice { Chord, Bass, Song, Drive, Theme, Figure }

        private static readonly int[] Major = { 0, 2, 4, 5, 7, 9, 11 }, Dorian = { 0, 2, 3, 5, 7, 9, 10 }, Minor = { 0, 2, 3, 5, 7, 8, 10 }, Harmonic = { 0, 2, 3, 5, 7, 8, 11 };
        // Which chords follow each other, by the step of the scale that each stands on. Every four end open, so that they lead on.
        private static readonly string[][] First = { new[] { "1645", "1345", "1425" }, new[] { "1415", "1645", "1465" }, new[] { "1417", "1347", "1747" }, new[] { "1465", "1645", "1415" }, new[] { "1637", "1647", "1467" } };
        private static readonly string[][] Then = { new[] { "4165", "6425" }, new[] { "6425", "4165" }, new[] { "3417", "4147" }, new[] { "4165", "6145" }, new[] { "4137", "6347" } };
        // A bar in eighths: x begins a note, - holds it, a dot is a rest.
        private static readonly string[] Slow = { "x--xx---", "x---x-x-", "..x-x---", "x-x-x---", "x-----.." }, Quick = { "x-xxx-x-", "xxx-x---", "x-.xx---", "x-x-xxx-" }, Short = { "xxx-..x-", "x-.xx-..", "..xxx---" };

        public readonly Mood Mood;
        public readonly int Tempo, Key;
        public readonly Melody Theme;
        public string Chords { get; protected set; } = "";
        public readonly List<Note> Notes = new List<Note>();
        public virtual float Seconds { get { return Chords.Length * 4 * Beat / (float)Waves.Rate; } }
        private int Beat { get { return Waves.Rate * 60 / Tempo; } }

        /// <summary>Both voices as Godot takes them, made by another thread: it takes a moment, and no game waits for it.</summary>
        public Task<(byte[] Song, byte[] Drive)> Made { get { return _made ??= Task.Run(() => (Waves.Bytes(Wave()), Waves.Bytes(Wave(true)))); } }
        private Task<(byte[], byte[])> _made;
        /// <summary>Godot has it now. A minute of it is 5 MB, so only what is heard is kept.</summary>
        internal virtual void Forget() { _made = null; }
        /// <summary>In each tick before it is played: can it begin?</summary>
        internal virtual bool Ready { get { return Made.IsCompleted; } }

        private readonly int[] _scale;
        private protected readonly Random Chance;

        public Tune(Mood mood, int number = 1, int tempo = 0, int key = -1, Melody theme = null, int bars = 16)
            : this(mood, new Random(number * 31 + (int)mood), tempo, key < 0 && theme != null ? theme.Key : key)
        {
            Theme = theme;
            // Four bars each. T: the theme. t: its beginning, and an answer. L: the theme an octave lower, or higher where the bass is in the way.
            // r: two bars of rest, then a few notes that lead on.
            // -: no song at all. The others are songs of this tune alone; a is the second half of A, and comes home, and an A that comes again is its first half.
            // So in each round two bars and more belong to the chords alone: a melody that never rests gets on one's nerves.
            string form = theme == null ? "AaBA" : Any(new[] { "TtTr", "TrTt", "TtLr" });
            if (bars > 16) form += theme == null ? "-CAa" : form[2] == 'L' ? "-BTr" : "-BLr";
            Dictionary<char, (string Chords, List<Note> Song)> own = new Dictionary<char, (string, List<Note>)>();
            for (int i = 0; i < form.Length; i++)
            {
                char part = form[i];
                int bar = Chords.Length, next = theme == null ? 0 : Begins(form[(i + 1) % form.Length]);
                if (part == '-') { Chords += Any(First[(int)mood]); for (int k = 0; k < 4; k++) Under(bar + k, true); continue; }
                if (part == 'T' || part == 't' || part == 'L') Themed(part, next);
                else if (part == 'r') { Chords += Any(Then[(int)mood]); Notes.AddRange(Leading(bar, 3, 2, null, next)); }
                else if (own.TryGetValue(char.ToUpperInvariant(part), out (string Chords, List<Note> Song) known))
                {
                    Chords += part == 'a' ? known.Chords.Substring(0, 3) + "1" : known.Chords; // open it leads on, and with a 1 it is at home
                    int home = Place(Key, 60);
                    if (known.Song[^1].Pitch - home > 6) home += 12; // the nearer of the two
                    Again(known.Song, bar, part == 'a' ? home : 0);
                }
                else
                {
                    Chords += Any((part == 'A' ? First : Then)[(int)mood]);
                    List<Note> song = theme != null ? Leading(bar, 3, 0, null, next) : Phrase(bar, part == 'A' ? Chance.Next(2) * 2 + 2 : 3);
                    Notes.AddRange(song);
                    for (int k = 0; k < song.Count; k++) { Note one = song[k]; one.At -= bar * 4f; song[k] = one; }
                    own[part] = (Chords.Substring(bar), song);
                }
                for (int k = 0; k < 4; k++) Under(bar + k);
            }
        }

        private protected Tune(Mood mood, Random chance, int tempo, int key)
        {
            Chance = chance;
            Mood = mood;
            Tempo = tempo == 0 ? new[] { 70, 108, 72, 88, 66 }[(int)mood] + Chance.Next(7) : Math.Clamp(tempo, 60, 140);
            Key = (key < 0 ? Chance.Next(12) : key) % 12;
            _scale = new[] { Major, Major, Dorian, Harmonic, Minor }[(int)mood];
        }

        public override string ToString()
        {
            string chords = Chords;
            for (int at = Chords.Length - 4; at > 0; at -= 4) chords = chords.Insert(at, " ");
            string bars = string.Join(", ", _themed);
            return Mood + ", " + Home() + (_scale == Major ? " major" : _scale == Dorian ? " dorian" : " minor") + ", " + Tempo + " beats a minute, " + Played
                + (Theme == null ? "" : ", the whole theme from bar " + bars) + ", chords " + chords;
        }

        private protected virtual string Played { get { return Names[(int)Mood]; } }
        private protected string Home() { return new[] { "C", "C sharp", "D", "E flat", "E", "F", "F sharp", "G", "A flat", "A", "B flat", "B" }[Key]; }

        /// <summary>The whole of it as numbers from -1 to 1: the tune, or its second voice alone.</summary>
        public virtual float[] Wave(bool drive = false) { return Wave(drive, Chords.Length * 4 * Beat); }

        private protected float[] Wave(bool drive, int length)
        {
            float[] all = new float[length], song = new float[length];
            foreach (Note note in Notes)
            {
                if (drive != (note.Voice == Voice.Drive)) continue;
                if (note.Voice == Voice.Chord) Play(all, note, Pad, 1f);
                if (note.Voice == Voice.Bass) Play(all, note, Deep, 1f);
                if (note.Voice == Voice.Song || note.Voice == Voice.Theme) Play(song, note, this is Melody ? Bells : Instruments[(int)Mood], 1f);
                if (note.Voice == Voice.Figure) Play(song, note, this is Melody ? Plucked : Instruments[(int)Mood], 0.5f);
                if (note.Voice == Voice.Drive) Play(all, note, Driving, note.Pitch < 50 ? 1.6f : 1f);
            }
            int late = Beat * 3 / 4; // an echo makes room around the few notes
            for (int i = 0; i < all.Length; i++) all[i] += song[i] + 0.3f * song[(i - late + all.Length) % all.Length] + 0.11f * song[(i - 2 * late + all.Length) % all.Length];
            float most = 0.9f;
            foreach (float one in all) most = MathF.Max(most, MathF.Abs(one));
            if (most > 0.9f) for (int i = 0; i < all.Length; i++) all[i] *= 0.9f / most; // never cut off
            return all;
        }

        // ------------------------------------------------------------ what is played
        private readonly List<int> _themed = new List<int>(); // the bars in which the theme begins, and is whole

        /// <summary>Four bars with the theme, in the steps of this mood and with chords that fit it here.</summary>
        private void Themed(char part, int next)
        {
            int bar = Chords.Length, whole = Theme.Bars, bars = part == 't' ? whole / 2 : whole;
            string answer = Any(Then[(int)Mood]);
            string chords = Fitting(Theme, bars);
            for (int from = 0; from + bars <= 4; from += bars)
            {
                if (part == 't' && from > 0) break;
                if (part != 't') _themed.Add(bar + from + 1);
                Sing(Theme, bar + from, bars, Home(part == 'L'));
                Chords += chords;
            }
            int left = 4 - (Chords.Length - bar);
            if (left == 0) return;
            if (part != 't') { Chords += "1"; return; } // one of three bars, and then a breath
            Chords += answer.Substring(4 - left);
            int at = 0;
            foreach ((float At, float Long, int Step) one in Theme.Line) if (one.At < bars * 4f) at = one.Step;
            Notes.AddRange(Leading(bar, Math.Clamp(at, 0, 8), 4 - left, Theme.Rhythm(0), next));
        }

        /// <summary>Where home is for the theme, as high as one can sing it. The other octave is the lower one, if the bass leaves room there.</summary>
        private int Home(bool other)
        {
            int home = Place(Key, 60), low = 0;
            if (home + Step(Theme.Highest) > 86) home -= 12;
            foreach ((float At, float Long, int Step) one in Theme.Line) low = Math.Min(low, one.Step);
            return !other ? home : home - 12 + Step(low) >= 50 ? home - 12 : home + 12 + Step(Theme.Highest) <= 86 ? home + 12 : home;
        }

        /// <summary>The first note of a part that begins with the theme. 0: another part, which begins where it likes.</summary>
        private int Begins(char part) { return part == 'T' || part == 't' || part == 'L' ? Home(part == 'L') + Step(Theme.Line[0].Step) : 0; }

        /// <summary>A phrase between two others: nobody sings much more than an octave at once, so it begins near the last note, and ends near the next one.</summary>
        private List<Note> Leading(int bar, int at, int from, string rhythm, int next)
        {
            List<Note> best = null;
            int last = 0, least = int.MaxValue;
            foreach (Note one in Notes) if (one.Voice == Voice.Song || one.Voice == Voice.Theme) last = one.Pitch; // they come one after the other
            for (int i = 0; i < 300 && least > 12; i++)
            {
                List<Note> song = Phrase(bar, Math.Max(0, at - i / 2 % 5), from, rhythm);
                int lower = i % 2 == 1 && song.TrueForAll(one => one.Pitch >= 64) ? -12 : 0, widest = 0, before = last;
                for (int k = 0; k < song.Count; k++)
                {
                    Note one = song[k]; one.Pitch += lower; song[k] = one;
                    widest = Math.Max(widest, Math.Abs(one.Pitch - before)); before = one.Pitch;
                }
                if (next > 0) widest = Math.Max(widest, Math.Abs(next - before));
                if (widest < least) { least = widest; best = song; }
            }
            return best;
        }

        /// <summary>So many bars of the theme, from this bar on.</summary>
        private protected void Sing(Melody theme, int bar, int bars, int home)
        {
            foreach ((float At, float Long, int Step) one in theme.Line)
                if (one.At < bars * 4f) Put(bar * 4f + one.At, MathF.Min(one.Long, bars * 4f - one.At), home + Step(one.Step), Voice.Theme);
        }

        /// <summary>For each of these bars of the theme the chord under which it sounds well. Where there are several, chance takes one.</summary>
        private protected string Fitting(Melody theme, int bars)
        {
            string chords = "";
            for (int bar = 0; bar < bars; bar++)
            {
                float best = float.MinValue;
                int takes = 0;
                for (int root = 0; root < 7; root++)
                {
                    if (Step(root + 4) - Step(root) != 7) continue; // the harsh ones
                    float fits = (bar == theme.Bars - 1 && root == 0 ? 4f : 0f) + (bar == 0 && root == 0 || bar == theme.Bars - 2 && (root == 3 || root == 4) ? 1f : 0f) + (float)Chance.NextDouble();
                    if (chords != "" && chords[^1] == '1' + root) fits -= 1f;
                    foreach ((float At, float Long, int Step) one in theme.Line)
                    {
                        float heard = MathF.Min(one.At + one.Long, bar * 4f + 4f) - MathF.Max(one.At, bar * 4f);
                        if (heard <= 0f) continue;
                        if (Fits(one.Step, root, 0)) fits += heard;
                        else if (one.Long >= 1f) fits -= Fits(one.Step, root, 2) ? heard : 20f;
                    }
                    if (fits > best) { best = fits; takes = root; }
                }
                chords += (char)('1' + takes);
            }
            return chords;
        }

        /// <summary>A song of this tune once more: its first half, or with a home its second, which ends there.</summary>
        private void Again(List<Note> song, int bar, int home)
        {
            foreach (Note one in song)
            {
                if (home > 0 ? one.At < 8f : one.At >= 8f) continue;
                Note note = one;
                note.At += bar * 4f;
                if (home > 0 && one.At >= 12f) note.Pitch = home;
                Notes.Add(note);
            }
        }

        /// <summary>The chord of a bar, its bass, and the second voice: all in the same place of the piano, so that each goes only a little way to the next.
        /// With a figure the chord is also played note by note, where no song is.</summary>
        private protected void Under(int bar, bool figure = false)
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
            if (figure) for (int i = 0; i < 4; i++) Put(bar * 4f + i, 1f, chord[new[] { 0, 1, 2, 1 }[i]] + 12, Voice.Figure);
        }

        /// <summary>Four bars of the song, or the last ones of four: up and then down, mostly in steps. What is held belongs to the chord; only short ones off the
        /// beat pass between.</summary>
        private List<Note> Phrase(int bar, int at, int from = 0, string rhythm = null)
        {
            string[] bars = Mood == Mood.Merry ? Quick : Mood == Mood.Tense ? Short : Slow;
            string one = rhythm ?? Any(bars), two = Any(bars);
            List<Note> made = new List<Note>();
            for (int i = from; i < 4; i++)
            {
                string bow = i == 3 ? "x-----.." : i == 1 ? two : one;
                for (int eighth = 0; eighth < 8; eighth++)
                {
                    if (bow[eighth] != 'x') continue;
                    int holds = 1;
                    while (eighth + holds < 8 && bow[eighth + holds] == '-') holds++;
                    int way = (i < 2 ? 1 : -1) * (Chance.Next(4) == 0 ? -1 : 1);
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
        private protected int Step(int step) { int octave = (int)MathF.Floor(step / 7f); return octave * 12 + _scale[step - octave * 7]; }
        /// <summary>The same note within the twelve keys that begin here.</summary>
        private protected static int Place(int pitch, int from) { return from + ((pitch - from) % 12 + 12) % 12; }
        private protected void Put(float at, float beats, int pitch, Voice voice) { Notes.Add(new Note { At = at, Long = beats, Pitch = pitch, Voice = voice }); }
        private protected string Any(string[] of) { return of[Chance.Next(of.Length)]; }

        // ------------------------------------------------------------ how it sounds
        /// <summary>One of the waves that an instrument is laid together from: how many times as high, how loud, within how many seconds it rises, how long it rings
        /// on, how fast it fades (0: it is held), and how far it trembles.</summary>
        private readonly struct Layer
        {
            public readonly float[] Wave;
            public readonly float High, Loud, Rises, Rings, Fades, Trembles;
            public Layer(float[] wave, float high, float loud, float rises, float rings, float fades = 0f, float trembles = 0f)
            { Wave = wave; High = high; Loud = loud; Rises = rises; Rings = rings; Fades = fades; Trembles = trembles; }
        }

        // One wave of each, with a few overtones: looked up, that is much faster than a sine.
        private static readonly float[] Sine = One(1f), Warm = One(1f, 0.38f, 0.14f, 0.06f, 0.02f), Airy = One(1f, 0.24f, 0.06f, 0.02f), Rich = One(1f, 0.6f, 0.42f, 0.3f, 0.2f, 0.14f, 0.09f, 0.05f),
            Pipes = One(1f, 0.75f, 0.3f, 0.35f, 0f, 0.16f, 0f, 0.12f), Wire = One(1f, 0.6f, 0.35f, 0.2f), Pick = One(0f, 0f, 0.5f, 1f, 0.8f, 0.7f, 0.5f, 0.3f);

        private static readonly Layer[]
            Flute = { new Layer(Airy, 1f, 0.23f, 0.07f, 0.25f, 0.1f, 0.005f) },
            Plucked = { new Layer(Wire, 1f, 0.25f, 0.004f, 0.3f, 3.4f), new Layer(Pick, 1f, 0.08f, 0.003f, 0.1f, 13f) },
            MusicBox = { new Layer(Sine, 1f, 0.34f, 0.003f, 1f, 2.6f), new Layer(Sine, 4f, 0.12f, 0.002f, 0.4f, 6f), new Layer(Sine, 6.27f, 0.07f, 0.002f, 0.1f, 17f) },
            Organ = { new Layer(Pipes, 1f, 0.1f, 0.03f, 0.12f), new Layer(Warm, 0.5f, 0.1f, 0.04f, 0.12f) },
            Strings = { new Layer(Rich, 0.996f, 0.08f, 0.16f, 0.4f, 0f, 0.004f), new Layer(Rich, 1f, 0.08f, 0.2f, 0.4f, 0f, 0.006f), new Layer(Rich, 1.0045f, 0.08f, 0.18f, 0.4f, 0f, 0.005f) },
            Bells = { new Layer(Sine, 0.5f, 0.1f, 0.01f, 1.8f, 0.7f), new Layer(Sine, 1f, 0.28f, 0.004f, 1.6f, 1.2f), new Layer(Sine, 2f, 0.07f, 0.004f, 1.2f, 1.8f), new Layer(Sine, 2.76f, 0.07f, 0.003f, 0.8f, 3.5f), new Layer(Sine, 5.4f, 0.035f, 0.002f, 0.3f, 8f) },
            Pad = { new Layer(Warm, 0.9985f, 0.045f, 0.5f, 1.1f), new Layer(Warm, 1.0015f, 0.045f, 0.5f, 1.1f) },
            Deep = { new Layer(Warm, 1f, 0.15f, 0.05f, 0.5f, 0.35f) },
            Driving = { new Layer(Warm, 1f, 0.1f, 0.01f, 0.2f, 4f) };
        private static readonly Layer[][] Instruments = { Flute, Plucked, MusicBox, Organ, Strings }; // one for each mood
        private static readonly string[] Names = { "a flute", "plucked strings", "a music box", "a low organ", "soft strings" };

        private static float[] One(params float[] tones)
        {
            float[] wave = new float[4096];
            for (int i = 0; i < wave.Length; i++) for (int n = 0; n < tones.Length; n++) wave[i] += tones[n] * MathF.Sin(MathF.Tau * (n + 1) * i / 4096f);
            return wave;
        }

        /// <summary>Lays a note over what is there. What rings on after the end comes in at the beginning: so the loop closes.</summary>
        private void Play(float[] all, Note note, Layer[] instrument, float louder)
        {
            float seconds = note.Long * 60f / Tempo;
            foreach (Layer one in instrument)
            {
                double hz = 440.0 * Math.Pow(2.0, (note.Pitch - 69) / 12.0) * one.High;
                if (hz > 9000.0) continue; // higher than this rate can carry
                int many = (int)((seconds + one.Rings) * Waves.Rate), up = (int)(one.Rises * Waves.Rate), down = (int)(seconds * Waves.Rate), to = (int)(note.At * Beat) % all.Length;
                uint turn = (uint)(hz / Waves.Rate * 4294967296.0), now = turn, at = 0; // a whole turn is all that fits into it
                float loud = one.Loud * louder, less = MathF.Exp(-one.Fades / Waves.Rate);
                for (int i = 0; i < many; i++)
                {
                    if (one.Trembles > 0f && i % 64 == 0) // a player begins to do that when a note is held
                        now = (uint)(turn * (1.0 + one.Trembles * Math.Clamp(i / (float)Waves.Rate - 0.25f, 0f, 0.5f) * 2f * Math.Sin(Math.Tau * 5.2 * i / Waves.Rate)));
                    float heard = loud;
                    if (i < up) { float part = i / (float)up; heard *= part * part * (3f - 2f * part); }
                    if (i > down) { float part = (many - i) / (float)(many - down); heard *= part * part * (3f - 2f * part); }
                    all[to] += heard * one.Wave[at >> 20];
                    loud *= less;
                    if (loud < 0.0002f) break; // it has faded
                    at += now;
                    if (++to == all.Length) to = 0;
                }
            }
        }
    }

    /// <summary>The melody that belongs to the game. By itself it is a short tune for Sounds.Moment: in major, with bells, once.</summary>
    public sealed class Melody : Tune
    {
        /// <summary>At and Long in beats; Step 0 is home, 7 is home higher up, and each scale makes its own notes of them.</summary>
        public readonly List<(float At, float Long, int Step)> Line;
        public readonly int Bars;
        public int Highest { get { int high = 0; foreach ((float At, float Long, int Step) one in Line) high = Math.Max(high, one.Step); return high; } }
        public override float Seconds { get { return base.Seconds + 2.5f; } } // until the last bell is silent

        public Melody(int number = 1, int key = -1) : this(null, new Random(number * 37 + 5), key < 0 ? Math.Abs(number * 5) % 12 : key) { }

        public Melody(string written, int key = -1) : this(Read(written), new Random(1), key) { }

        private Melody(List<(float, float, int)> line, Random chance, int key) : base(Mood.Merry, chance, 104, key)
        {
            Line = line ?? Sung(chance);
            Bars = Math.Max(2, (int)MathF.Ceiling(Long(Line) / 4f)); // its second one may be a rest
            Sing(this, 0, Bars, Place(Key, 60) + (Place(Key, 60) + Step(Highest) > 86 ? -12 : 0));
            Chords = Fitting(this, Bars);
            for (int bar = 0; bar < Bars; bar++) Under(bar, true);
        }

        /// <summary>As it is written: 1:2 5:2 4 3 4:2 | ...</summary>
        public override string ToString()
        {
            string line = "";
            float at = 0f;
            void Rest(float to) { if (to > at) line += " r:" + (int)((to - at) * 2f); }
            foreach ((float At, float Long, int Step) one in Line)
            {
                Rest(one.At);
                if (one.At > 0f && one.At % 4f == 0f) line += " |";
                line += " " + (one.Step + 1) + (one.Long == 0.5f ? "" : ":" + (int)(one.Long * 2f));
                at = one.At + one.Long;
            }
            Rest(Bars * 4f);
            return line.Trim() + ", home is " + Home();
        }

        public override float[] Wave(bool drive = false)
        {
            if (drive) return new float[2]; // it has no second voice
            float[] wave = Wave(false, (int)(Seconds * Waves.Rate));
            int ends = Waves.Rate / 2;
            for (int i = 0; i < ends; i++) wave[wave.Length - 1 - i] *= i / (float)ends;
            return wave;
        }

        /// <summary>When the notes of a bar begin and how long they are held, as x--xx---.</summary>
        internal string Rhythm(int bar) { return Rhythm(Line, bar); }

        private static string Rhythm(List<(float At, float Long, int Step)> line, int bar)
        {
            char[] bow = "........".ToCharArray();
            foreach ((float At, float Long, int Step) one in line)
                for (int i = 0; i < one.Long * 2f; i++) { int at = (int)(one.At * 2f) + i - bar * 8; if (at >= 0 && at < 8) bow[at] = i == 0 ? 'x' : '-'; }
            return new string(bow);
        }

        /// <summary>What makes it hard to sing, or hard to know again. Those that are made here have nothing of it.</summary>
        public IEnumerable<string> Doubts() { return Doubts(Line); }

        private static IEnumerable<string> Doubts(List<(float At, float Long, int Step)> line)
        {
            int bars = (int)MathF.Ceiling(Long(line) / 4f);
            int high = int.MinValue, low = int.MaxValue, leaps = 0, widest = 0, same = 0, row = 1, rows = 1;
            float first = 0f, last = 0f;
            foreach ((float At, float Long, int Step) one in line)
            {
                if (one.Step > high) { high = one.Step; first = one.At; }
                if (one.Step == high) last = one.At;
                low = Math.Min(low, one.Step);
                int often = 0;
                foreach ((float At, float Long, int Step) other in line) if (other.Step == one.Step) often++;
                same = Math.Max(same, often);
            }
            for (int i = 1; i < line.Count; i++)
            {
                int wide = Math.Abs(line[i].Step - line[i - 1].Step);
                if (wide > 2) leaps++;
                widest = Math.Max(widest, wide);
                row = wide == 0 ? row + 1 : 1;
                rows = Math.Max(rows, row);
            }
            if (line[^1].Step % 7 != 0) yield return "it does not end at home, on 1 or 8";
            if (high - low > 9) yield return "it goes over more than ten steps, and that is hard to sing";
            if (high - low < 4) yield return "it stays within four steps, and nobody will remember it";
            if (leaps == 0) yield return "it has no leap, a way of three steps or more. One is what people remember";
            if (leaps > 2) yield return "it leaps " + leaps + " times. One leap is remembered, many are not";
            if (widest > 7) yield return "one of its leaps is wider than from 1 to 8";
            if (rows > 2) yield return "it has the same note " + rows + " times in a row";
            if (same * 3 > line.Count) yield return "more than a third of it is the same note";
            if (high - line[0].Step < 2 || high - line[^1].Step < 2 || first < bars || last > bars * 3.25f) yield return "it has no bow: its highest note should lie in the middle";
            bool again = bars < 3;
            for (int a = 0; a < bars; a++) for (int b = 0; b < a; b++) again |= Rhythm(line, a) == Rhythm(line, b);
            if (!again) yield return "no bar has the rhythm of another, so nobody will know it again by that";
        }

        private static float Long(List<(float At, float Long, int Step)> line) { float end = 0f; foreach ((float At, float Long, int Step) one in line) end = MathF.Max(end, one.At + one.Long); return end; }

        private static List<(float, float, int)> Read(string written)
        {
            List<(float At, float Long, int Step)> line = new List<(float, float, int)>();
            int at = 0;
            foreach (string word in written.Split(new[] { ' ', '|', '\n', '\r', '\t' }, StringSplitOptions.RemoveEmptyEntries))
            {
                string[] parts = word.Split(':');
                int step = 1, holds = 1;
                if (parts.Length > 2 || parts[0] != "r" && !int.TryParse(parts[0], out step) || parts.Length == 2 && !int.TryParse(parts[1], out holds) || holds < 1 || step < -3 || step > 12)
                    throw new ArgumentException("in this theme nobody can read \"" + word + "\". It is a step from -3 to 12, and after a colon how many eighths: 5:2");
                if (parts[0] != "r") line.Add((at / 2f, holds / 2f, step - 1));
                at += holds;
            }
            if (at < 16 || at > 32 || at % 8 != 0 || line.Count < 4)
                throw new ArgumentException("a theme is two, three or four bars of 8 eighths with four notes or more, and this one has " + at + " eighths and " + line.Count + " notes: " + written);
            return line;
        }

        /// <summary>A melody that one can sing: the rhythm of its first bar comes again, with the same ups and downs; it leaps once, climbs, and comes home.
        /// Chance draws until one keeps all of that. What is held belongs to the chords 1, 4 and 5, which are soft in every scale.</summary>
        private List<(float, float, int)> Sung(Random chance)
        {
            string[] bows = { "x--xx-x-", "x-x-x---", "x--xx---", "x-xxx---", "x---x-x-", "x-x-x-xx", "x-xxx-x-" };
            while (true)
            {
                string one = Any(bows), two = Any(bows); if (one == two) continue;
                string chords = Any(new[] { "1451", "1541", "1151", "1411" }), end = Any(new[] { "x--xx---", "x-xxx---" });
                string[] bars = chance.Next(2) == 0 ? new[] { one, two, one, end } : new[] { one, one, two, end };
                List<(float At, float Long, int Step)> line = new List<(float, float, int)>();
                int step = chance.Next(3) * 2, leap = 1 + chance.Next(3);
                List<int> ways = new List<int> { 0 };
                for (int at = 0; at < 32 && ways.Count > 0; at++)
                {
                    int bar = at / 8, i = line.Count, holds = 1;
                    if (bars[bar][at % 8] != 'x') continue;
                    while (at % 8 + holds < 8 && bars[bar][at % 8 + holds] == '-') holds++;
                    int like = bar > 0 && bars[bar] == one ? line.FindIndex(note => note.At * 2f == at % 8) : 0; // the same place of the first bar
                    ways.Clear();
                    for (int way = -2; way <= 5; way++)
                    {
                        int next = step + way, over = ((next - (chords[bar] - '1')) % 7 + 7) % 7;
                        if (i == 0 ? way != 0 : i == leap ? way < 3 : way > 2 || i == leap + 1 && way > 0) continue;
                        if (next < -1 || next > 8 || (holds > 1 || at % 4 == 0) && over != 0 && over != 2 && over != 4) continue;
                        if (like > 0 && Math.Sign(way) != Math.Sign(line[like].Step - line[like - 1].Step)) continue;
                        for (int often = way == 0 ? 1 : way > 0 == bar < 2 ? 5 : 2; often > 0; often--) ways.Add(way);
                    }
                    if (ways.Count == 0) break;
                    step += ways[chance.Next(ways.Count)];
                    line.Add((at / 2f, holds / 2f, step));
                }
                if (ways.Count > 0 && step == 0 && line.Count <= 14 && string.Join("", Doubts(line)) == "") return line;
            }
        }
    }
}
