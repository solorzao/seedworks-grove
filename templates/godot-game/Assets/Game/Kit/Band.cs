// A tune that is played by single instruments, which come in one by one: the music tells how far one has come. One line makes it, above the view:
//   private static readonly Band Song = new Band(Mood.Merry, 7, Ours, Plays.Accordion, Plays.Tuba, Plays.Fiddle);    Ours is the game's Melody, or null
//   Sounds.Sing(Song, 0.5f)                     once in Begin, as any Tune (Kit/Tune.cs). Whoever is not named in Now plays from the beginning
// In each Live, from what the rules know:
//   Song.Now(Plays.Fiddle, g.Friends > 2)       plays or not: comes in with the next bar, and goes out softly. The beat, the key and the place in the tune stay
//   Song.Wrong(Plays.Tuba, g.Sulks ? 1f : 0f)   1: late and flat, so that everybody hears it; 0.4: nearly. Back at 0 it takes a breath, runs up, and is right with the next bar
//   Song.Follows(g.Train.At / 12500f)           goes at the pace of wheels, steps, a clock: how many beats they have made so far. At rest it finds its own pace again
//   Song.Hear(Plays.Tuba).Loud                  what one hears of it just now, for a picture that moves with it: Plays, Begins, Loud, Pitch. Song.Beat: 2.5 is the middle of the third beat
// In three dimensions a figure plays it, once in Begin: _otto.Plays(Song, Plays.Tuba);      (Kit/Bandstand.cs)
// Who does what follows from who is there, anew with each bar: fiddle, trumpet, clarinet and flute take turns with the melody, the others of them play a second voice
// and answer it; accordion, guitar and piano play chords, the tuba the bass, the glockenspiel glints above it, the drum keeps time. Who is alone plays the melody.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;

namespace Game.Runtime
{
    public enum Plays { Accordion, Clarinet, Fiddle, Flute, Trumpet, Tuba, Guitar, Piano, Glockenspiel, Drum }

    public sealed partial class Band : Tune
    {
        /// <summary>What one hears of somebody in this tick. Plays: takes part. Begins: a note begins now. Loud: 0 to 1, falls as the note does. Pitch: as on a piano, 0 before the first.</summary>
        public struct Part { public bool Plays, Begins; public float Loud; public int Pitch; }

        private enum Does { Nothing, Leads, Second, Answers, Holds, Chords, Weaves, Bass, Glints, Keeps }
        private struct Event { public double At; public float Long, Loud; public int Who, Pitch; public bool Run, Off; public float Bend; }
        private sealed class Sounding { public int Who; public double Until; public float Loud, Falls, Was; public long Voice; }
        private sealed class Player
        {
            public Plays Plays;
            public Does Does;
            public int Moves; // so many keys higher or lower than written it plays the melody
            public bool Wanted = true, On;
            public float Here = 1f, Wrong, Sour; // Sour: how wrong what is heard is
            public double Right = double.MaxValue; // the beat with which it is right again
            public Part Part;
            public double Ends;
            public readonly Queue<Event> Next = new Queue<Event>();
        }

        /// <summary>Who makes the notes heard: Godot (Sounds.cs), or a wave that is measured.</summary>
        internal interface IHeard
        {
            /// <summary>This sample so many seconds from now.</summary>
            long Play(int sample, float later, float pitch, float loud);
            void Loud(long voice, float loud);
            void Stop(long voice);
        }

        internal const float Ahead = 0.1f, Silent = 0.15f; // seconds: so early a note is given away, and so much silence is before each sample. So each begins on time, whatever the picture does
        private const float Slowest = 0.72f, Fastest = 1.5f; // more than twice as fast, so that there is a place for the pace of anything
        // The lowest and the highest note of each, and the one around which it plays a melody
        private static readonly (int Low, int High, int Sings)[] Ranges = { (40, 90, 71), (50, 88, 67), (55, 93, 74), (67, 96, 81), (55, 82, 69), (33, 60, 46), (40, 81, 64), (36, 96, 74), (79, 105, 91), (36, 42, 39) };
        private static readonly Plays[] Front = { Plays.Fiddle, Plays.Trumpet, Plays.Clarinet, Plays.Flute }, Alone = { Plays.Accordion, Plays.Glockenspiel, Plays.Guitar, Plays.Piano, Plays.Tuba },
            Chordal = { Plays.Accordion, Plays.Guitar, Plays.Piano };

        private Player[] _players;
        private readonly List<Note>[] _song; // of each bar, At from its beginning
        private readonly int[][] _chords;
        private readonly int[] _low;
        private readonly bool[] _scaled = new bool[12];
        private bool Brisk { get { return Mood == Mood.Merry || Mood == Mood.Tense; } }

        // where it is
        private double _at, _turns, _until = double.MaxValue;
        private float _pace, _outside, _before, _speed, _fold = 1f, _lift;
        private bool _told, _tells;
        private int _bar, _first = -1, _leads;
        private List<Event> _coming = new List<Event>();
        private List<Sounding> _sounding = new List<Sounding>();

        public Band(Mood mood, int number, Melody theme, params Plays[] plays) : base(mood, number, theme: theme)
        {
            int bars = Chords.Length;
            _song = new List<Note>[bars]; _chords = new int[bars][]; _low = new int[bars];
            for (int i = 0; i < bars; i++) { _song[i] = new List<Note>(); _low[i] = 99; }
            for (int i = 0; i < 7; i++) _scaled[(Key + Step(i)) % 12] = true;
            foreach (Note note in Notes.OrderBy(one => one.At).ThenBy(one => one.Pitch))
            {
                int bar = (int)(note.At / 4f);
                Note here = note; here.At -= bar * 4f;
                if (note.Voice == Voice.Song || note.Voice == Voice.Theme) _song[bar].Add(here);
                if (note.Voice == Voice.Chord) _chords[bar] = (_chords[bar] ?? new int[0]).Append(note.Pitch).ToArray();
                if (note.Voice == Voice.Bass) _low[bar] = Math.Min(_low[bar], note.Pitch);
            }
            int[] all = _song.SelectMany(one => one).Select(one => one.Pitch).OrderBy(one => one).ToArray();
            if (plays.Length == 0) plays = new[] { Plays.Accordion, Plays.Tuba, Plays.Fiddle };
            _players = plays.Distinct().Select(one => new Player { Plays = one, Moves = (int)Math.Round((Ranges[(int)one].Sings - all[all.Length / 2]) / 12.0) * 12 }).ToArray();
            _pace = Own;
        }

        private float Own { get { return Tempo / 3600f; } } // beats in a tick

        /// <summary>In which beat it is, from 0 on, round after round; a bar has four.</summary>
        public float Beat { get { return (float)(_at % (Chords.Length * 4)); } }
        /// <summary>How many beats it makes in a minute just now.</summary>
        public float Pace { get { return _pace * 3600f; } }

        /// <summary>Whether this one plays. It comes in with the next bar, and goes out within one.</summary>
        public void Now(Plays who, bool plays) { Of(who).Wanted = plays; }
        /// <summary>How wrong this one plays, 0 to 1. From 0 on it is right with the next bar, and one hears it become right.</summary>
        public void Wrong(Plays who, float much) { Of(who).Wrong = Math.Clamp(much, 0f, 1f); }
        /// <summary>In each Live: so many beats something outside has made so far. The tune goes with it, or twice as fast, or half, whichever it can.</summary>
        public void Follows(float beats) { _outside = beats; _tells = true; }
        /// <summary>What one hears of this one in this tick.</summary>
        public Part Hear(Plays who) { return Of(who).Part; }

        private Player Of(Plays who)
        {
            foreach (Player one in _players) if (one.Plays == who) return one;
            throw new ArgumentException("nobody in this band plays the " + who + ": name it where the band is made, new Band(..., Plays." + who + ")");
        }

        private protected override string Played { get { return string.Join(", ", _players.Select(one => one.Plays.ToString().ToLowerInvariant())); } }

        // ------------------------------------------------------------ from tick to tick
        /// <summary>From the beginning, with all who shall play.</summary>
        internal void Begins()
        {
            _at = _turns = 0.0; _pace = Own; _told = _tells = false; _speed = _lift = 0f; _fold = 1f; _bar = 0; _first = -1; _leads = 0;
            _coming.Clear(); _sounding.Clear();
            foreach (Player one in _players) { one.On = one.Wanted; one.Here = 1f; one.Sour = one.Wrong; one.Right = double.MaxValue; one.Part = default; one.Next.Clear(); one.Does = Does.Nothing; }
        }

        /// <summary>One tick. heard is null while there is nobody who makes it heard.</summary>
        internal void Step(IHeard heard, float lively = 0f)
        {
            Paces(lively);
            _at += _pace;
            double reach = _at + Ahead * 60f * _pace;
            while (reach >= _bar * 4) Bar(_bar++);
            foreach (Player one in _players)
            {
                if (one.On) one.Here = Math.Clamp(one.Here + (one.Wanted ? 0.1f : -_pace / 4f), 0f, 1f); // who has gone stays at 0, with the last note too
                if (one.On && one.Here == 0f) { one.On = false; one.Part = default; one.Next.Clear(); }
                Rights(one, reach);
            }
            int due = 0;
            while (due < _coming.Count && _coming[due].At <= reach) Gives(_coming[due++], heard);
            _coming.RemoveRange(0, due);
            for (int i = _sounding.Count - 1; i >= 0; i--)
            {
                Sounding one = _sounding[i];
                if (_at >= one.Until) { one.Loud *= MathF.Exp(-1f / (60f * one.Falls)); if (one.Falls < 0.2f) one.Falls *= 1.05f; } // at first quickly, and the rest as the room gives it back
                float loud = one.Loud * _players[one.Who].Here;
                if (loud != one.Was) heard?.Loud(one.Voice, one.Was = loud);
                if (loud > 0.0015f && _at < one.Until + 8.0) continue;
                heard?.Stop(one.Voice);
                _sounding.RemoveAt(i);
            }
            foreach (Player one in _players) Shows(one);
            _lift = Math.Max(0f, _lift - _pace / 8f);
        }

        private void Shows(Player one)
        {
            one.Part.Plays = one.On;
            one.Part.Begins = false;
            while (one.Next.Count > 0 && one.Next.Peek().At <= _at)
            {
                Event now = one.Next.Dequeue();
                one.Part.Pitch = now.Pitch; one.Part.Begins = true;
                one.Part.Loud = Math.Min(1f, now.Loud); one.Ends = now.At + now.Long;
            }
            float falls = one.Plays >= Plays.Guitar ? 0.94f : _at < one.Ends ? 0.997f : 0.8f;
            if (!one.Part.Begins) one.Part.Loud *= falls;
        }

        /// <summary>How fast: as it likes, or with what goes outside. Never at once.</summary>
        private void Paces(float lively)
        {
            float wants = Own * (1f + 0.15f * lively);
            if (_tells)
            {
                float moved = MathF.Abs(_outside - _before);
                if (!_told || moved > 0.5f) moved = _told ? _speed : 0f; // it was put somewhere else
                _speed += (moved - _speed) * (_told ? 0.08f : 1f);
                _turns += moved; _before = _outside; _told = true;
                if (_speed > Own * 0.1f)
                {
                    while (_speed * _fold < Own * Slowest) _fold *= 2f;
                    while (_speed * _fold > Own * Fastest) _fold *= 0.5f;
                    double apart = _turns * _fold - _at;
                    apart -= Math.Round(apart); // so far from the next beat of the other one
                    wants = _speed * _fold * (1f + Math.Clamp((float)apart * 0.3f, -0.06f, 0.06f));
                }
            }
            _tells = false;
            _pace += Math.Clamp(wants - _pace, -0.008f * Own, 0.008f * Own);
        }

        /// <summary>One who was wrong becomes right: a breath of one beat, in which it runs up the chord, and then the bar with everybody.</summary>
        private void Rights(Player one, double reach)
        {
            int who = Array.IndexOf(_players, one);
            if (one.Wrong >= 0.05f)
            {
                if (one.Right < double.MaxValue) _coming.RemoveAll(note => note.Run && note.Who == who); // wrong again before it was right
                one.Sour = one.Wrong; one.Right = double.MaxValue;
                return;
            }
            if (one.Sour == 0f) return;
            if (!one.On) { one.Sour = 0f; one.Right = double.MaxValue; return; }
            if (one.Right == double.MaxValue)
            {
                double next = Math.Ceiling((reach + 1.05) / 4.0) * 4.0;
                one.Right = next;
                int[] run = RunsUp(one, (int)Math.Round(next / 4.0) % Chords.Length);
                for (int i = 0; i < 5; i++)
                    Comes(new Event { At = next - 1.0 + 0.25 * i, Long = i < 4 ? 0.24f : 1.6f, Who = who, Pitch = one.Plays == Plays.Drum ? i < 4 ? 39 : 36 : run[i], Loud = 0.65f + 0.1f * i, Run = true });
            }
            if (reach < one.Right) return;
            one.Sour = 0f; one.Right = double.MaxValue; _lift = 1f;
        }

        /// <summary>Five notes of the chord, each higher than the one before, to the first one of this bar.</summary>
        private int[] RunsUp(Player one, int bar)
        {
            int[] run = new int[5];
            run[4] = Near(one, _chords[bar][0], _song[bar].Count > 0 ? _song[bar][0].Pitch + one.Moves : Ranges[(int)one.Plays].Sings);
            for (int i = 3; i >= 0; i--) { int p = run[i + 1] - 1; while (!In(_chords[bar], p)) p--; run[i] = p; }
            int up = 0;
            while (run[0] + up < Ranges[(int)one.Plays].Low) up += 12; // all of it, or it would fall in the middle
            for (int i = 0; i < 5; i++) run[i] = Within(one, run[i] + up);
            return run;
        }

        /// <summary>A note is given to whoever makes it heard, as it should be or wrong.</summary>
        private void Gives(Event note, IHeard heard)
        {
            Player one = _players[note.Who];
            if (!one.On) return;
            float chance = Chanced(note);
            if (one.Sour > 0f && !note.Run && !note.Off && note.At < one.Right)
            {
                if (one.Right < double.MaxValue && note.At >= one.Right - 1.0) return; // the breath
                bool drum = one.Plays == Plays.Drum;
                note.At += one.Sour * (drum ? 0.2f + 0.1f * chance : 0.13f + 0.09f * chance);
                note.Bend = drum ? 0f : -one.Sour * (0.3f + 0.15f * chance);
                if (!drum && one.Sour > 0.5f && chance > 0.72f) note.Bend += 1f; // and now and then quite another note
                note.Loud *= 1f + 0.15f * one.Sour;
                note.Off = true;
                Comes(note); // it is given away when its turn is, now that it is late
                return;
            }
            note.Loud *= 1f + 0.2f * _lift;
            one.Next.Enqueue(note);
            if (heard == null) return;
            int sample = Sample(one.Plays, note.Pitch, out int made);
            float loud = note.Loud * Weighs(one) * (0.95f + 0.1f * chance), later = (float)(note.At - _at) / _pace / 60f + 0.006f * chance; // nobody plays like a clock
            long voice = heard.Play(sample, later, MathF.Pow(2f, (note.Pitch + note.Bend - made) / 12f), loud * one.Here);
            _sounding.Add(new Sounding { Who = note.Who, Until = note.At + note.Long, Loud = loud, Was = loud * one.Here, Falls = Releases[(int)one.Plays], Voice = voice });
        }

        private static float Chanced(Event note) { uint n = (uint)((int)(note.At * 8.0) * 374761393 + note.Pitch * 668265263 + note.Who * 977); n = (n ^ (n >> 13)) * 1274126177u; return ((n ^ (n >> 16)) & 0xffff) / 65536f; }

        private void Comes(Event note)
        {
            int at = _coming.Count;
            while (at > 0 && _coming[at - 1].At > note.At) at--;
            _coming.Insert(at, note);
        }

        // ------------------------------------------------------------ who plays what
        /// <summary>A bar begins: who shall play does, and everybody takes the part that is left for them.</summary>
        private void Bar(int count)
        {
            if (count * 4 >= _until) return;
            int bar = count % Chords.Length;
            foreach (Player one in _players) if (one.Wanted && !one.On) { one.On = true; one.Here = 1f; if (Array.IndexOf(Front, one.Plays) >= 0) { _first = Array.IndexOf(Front, one.Plays); _leads = count; } }
            Shares(count);
            for (int i = 0; i < _players.Length; i++)
                if (_players[i].On) foreach (Event one in Written(i, _players[i].Does, bar)) { Event note = one; note.At += count * 4.0; Comes(note); }
        }

        private bool _bare, _ground; // nobody plays chords, somebody plays the bass

        private void Shares(int count)
        {
            Player Is(Plays what) { foreach (Player one in _players) if (one.On && one.Plays == what) return one; return null; }
            foreach (Player one in _players) one.Does = Does.Nothing;
            List<Player> front = Front.Select(Is).Where(one => one != null).ToList();
            Player leads = front.Count > 0 ? front[count / 4 % front.Count] : Alone.Select(Is).FirstOrDefault(one => one != null);
            if (_first >= 0 && count < _leads + 4 && Is(Front[_first]) is Player newest) leads = newest; // who has just come in is heard
            if (leads != null) leads.Does = Does.Leads;
            int next = 0;
            foreach (Player one in front) if (one != leads) one.Does = new[] { Does.Second, Does.Answers, Does.Holds }[next++];
            next = 0;
            foreach (Plays what in Chordal) if (Is(what) is Player one && one != leads) one.Does = new[] { Does.Chords, Does.Weaves, Does.Holds }[next++];
            _bare = next == 0;
            if (Is(Plays.Tuba) is Player tuba && tuba != leads) tuba.Does = Does.Bass;
            _ground = Is(Plays.Tuba) is Player low && low != leads;
            if (Is(Plays.Glockenspiel) is Player bells && bells != leads) bells.Does = Does.Glints;
            if (Is(Plays.Drum) is Player drum) drum.Does = leads == null ? Does.Leads : Does.Keeps;
        }

        /// <summary>The notes of one bar for somebody who does this there.</summary>
        private List<Event> Written(int who, Does does, int bar)
        {
            List<Event> made = new List<Event>();
            Player one = _players[who];
            Plays what = one.Plays;
            int[] chord = _chords[bar];
            List<Note> song = _song[bar];
            bool last = bar % 4 == 3, rings = what == Plays.Guitar || what == Plays.Piano;
            void Put(float at, float holds, int pitch, float loud) { made.Add(new Event { At = at, Long = holds, Who = who, Pitch = Within(one, pitch), Loud = loud * (at == 0f ? 1f : at == 2f ? 0.94f : at % 1f == 0f ? 0.88f : 0.82f) }); }
            void Three(float at, float holds, float loud) { foreach (int pitch in chord) Put(at, holds, pitch, loud); }
            if (what == Plays.Drum)
            {
                if (does == Does.Leads) foreach (Note note in song) Put(note.At, 0.3f, 39, 0.8f); // alone it taps the melody
                Put(0f, 1f, 36, 1f); Put(2f, 1f, 36, 0.8f);
                if (Brisk) { Put(1f, 0.5f, 39, 0.75f); Put(3f, 0.5f, 39, 0.75f); for (float at = 0.5f; at < 4f; at += 1f) Put(at, 0.4f, 42, 0.5f); if (last && does == Does.Keeps) { Put(3.5f, 0.2f, 39, 0.55f); Put(3.75f, 0.2f, 39, 0.65f); } }
                else { Put(1f, 0.9f, 42, 0.7f); Put(3f, 0.9f, 42, 0.7f); if (last) Put(3.5f, 0.4f, 39, 0.35f); }
                return made;
            }
            switch (does)
            {
                case Does.Leads:
                    foreach (Note note in song) Put(note.At, note.Long * (what == Plays.Tuba ? 0.85f : 0.96f), note.Pitch + one.Moves, 1f);
                    if (!_bare) break;
                    // nobody plays chords: so it does that itself, with the other hand, or where the melody rests
                    bool hands = what == Plays.Accordion || rings;
                    if (hands && Brisk) { Three(1f, 0.4f, 0.36f); Three(3f, 0.4f, 0.36f); }
                    else if (hands) for (int i = 0; i < 8; i++) if (i % 2 == 0 || what != Plays.Accordion) Put(i * 0.5f, what == Plays.Accordion ? 0.95f : 1f, chord[new[] { 0, 1, 2, 1 }[(what == Plays.Accordion ? i / 2 : i) % 4]], 0.4f);
                    if (hands && !_ground) { Put(0f, 0.9f, _low[bar], 0.55f); Put(2f, 0.9f, Fifth(bar), 0.5f); }
                    if (!hands) for (int at = 0; at < 4; at++) if (song.TrueForAll(note => at >= note.At + note.Long || at + 1f <= note.At)) Put(at, 0.8f, Near(one, chord[new[] { 0, 1, 2, 1 }[at]], Ranges[(int)what].Sings - 5), 0.5f);
                    break;
                case Does.Second: // a third or a sixth below, and what is held belongs to the chord
                    foreach (Note note in song)
                    {
                        int pitch = note.Pitch - 3;
                        while (note.Long >= 1f || note.At % 1f == 0f ? !In(chord, pitch) : !_scaled[pitch % 12]) pitch--;
                        Put(note.At, note.Long * 0.94f, Octave(one, pitch), 0.66f);
                    }
                    if (song.Count == 0) { Put(0f, 1.9f, Near(one, chord[1], Ranges[(int)what].Sings - 2), 0.5f); Put(2f, 1.9f, Near(one, chord[2], Ranges[(int)what].Sings - 2), 0.5f); }
                    break;
                case Does.Answers: // where the melody holds or rests
                    float free = 0f, until = 4f;
                    foreach (Note note in song) { if (note.Long >= 1.5f) { free = note.At + 0.5f; until = note.At + note.Long; } else if (note.At + note.Long <= 2f) free = note.At + note.Long; else if (note.At >= free && until == 4f) until = note.At; }
                    int over = Near(one, chord[0], Ranges[(int)what].Sings - 3);
                    if (until - free < 1f) { Put(0f, 1.8f, Near(one, chord[2], Ranges[(int)what].Sings - 4), 0.4f); break; }
                    for (float at = free; at < until - 0.1f && at < free + 2f; at += 0.5f) { Put(at, 0.42f, over, 0.55f); do over++; while (!In(chord, over)); }
                    break;
                case Does.Holds:
                    Put(0f, 1.95f, Near(one, chord[1], Ranges[(int)what].Sings - 6), 0.42f); Put(2f, 1.9f, Near(one, chord[bar % 2 == 0 ? 2 : 0], Ranges[(int)what].Sings - 6), 0.4f);
                    break;
                case Does.Chords:
                    if (Brisk) { Three(1f, 0.42f, 0.5f); Three(3f, 0.42f, 0.5f); if (last) Three(3.5f, 0.3f, 0.36f); }
                    else if (rings) { Three(0f, 1.9f, 0.34f); for (int i = 1; i < 8; i++) Put(i * 0.5f, 1.2f, chord[new[] { 0, 1, 2, 1 }[i % 4]] + 12 * (i % 4 == 0 ? 1 : 0), 0.4f); }
                    else { Three(0f, 1.9f, 0.4f); Three(2f, 1.9f, 0.36f); }
                    if (!_ground && what != Plays.Accordion) { Put(0f, 1.4f, _low[bar], 0.7f); Put(2f, 1.4f, Fifth(bar), 0.6f); }
                    break;
                case Does.Weaves:
                    for (int i = 0; i < 8; i++) Put(i * 0.5f, 0.8f, chord[new[] { 0, 2, 1, 2, 0, 1, 2, 1 }[i]] + 12, 0.34f);
                    break;
                case Does.Bass:
                    if (Brisk)
                    {
                        int goes = _low[(bar + 1) % Chords.Length];
                        Put(0f, 0.72f, _low[bar], 1f); Put(2f, 0.72f, Fifth(bar), 0.9f);
                        if (last) { int step = goes - 1; while (!_scaled[step % 12]) step--; Put(3f, 0.6f, step, 0.75f); }
                    }
                    else { Put(0f, 1.85f, _low[bar], 0.9f); Put(2f, 1.7f, bar % 2 == 0 ? Fifth(bar) : _low[bar], 0.75f); }
                    break;
                case Does.Glints:
                    foreach (Note note in song) if (note.At % 2f == 0f || note.Long >= 1.5f) Put(note.At, 1f, note.Pitch + one.Moves, 0.5f);
                    if (song.Count == 0) for (int i = 0; i < 3; i++) Put(1f + i * 0.5f, 1f, Near(one, chord[i], 88), 0.4f);
                    break;
            }
            return made;
        }

        private static bool In(int[] chord, int pitch) { foreach (int one in chord) if ((one - pitch) % 12 == 0) return true; return false; }
        private int Fifth(int bar) { int low = _low[bar]; foreach (int one in _chords[bar]) if (((one - low) % 12 + 12) % 12 is 7) return low + 7 > 47 ? low - 5 : low + 7; return low; }
        /// <summary>The same note as near to this place as its octaves come, where this one can play it.</summary>
        private static int Near(Player one, int pitch, int place) { return Within(one, Place(pitch, place - 6)); }
        private static int Octave(Player one, int pitch) { int sings = Ranges[(int)one.Plays].Sings; while (pitch < sings - 14) pitch += 12; while (pitch > sings + 10) pitch -= 12; return pitch; }
        private static int Within(Player one, int pitch) { (int low, int high, _) = Ranges[(int)one.Plays]; while (pitch < low) pitch += 12; while (pitch > high) pitch -= 12; return pitch; }

        /// <summary>How loud somebody is beside the others. Each sample is as loud as the other ones, so this is the whole mixture.</summary>
        private float Weighs(Player one)
        {
            int many = 0;
            foreach (Player other in _players) if (other.On) many++;
            return 0.5f * MathF.Pow(many, -0.12f) * (one.Does == Does.Bass ? 0.95f : one.Plays == Plays.Drum ? 0.6f : one.Does == Does.Glints ? 0.8f : 1f);
        }
    }
}
