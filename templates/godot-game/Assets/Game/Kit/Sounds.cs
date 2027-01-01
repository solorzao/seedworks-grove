// Plays what Waves.cs and Tune.cs make. Quiet from the beginning: a game must never frighten anybody. Every Stage has one: Sounds.Play(Pick).
// What holds for all that the game plays is static, and is set by whoever plays: how loud, off, and that the game stands still.

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Sounds : Node
    {
        private const float Whole = 0.5f, Song = 0.4f; // how loud the loudest sound may be, and a tune under it
        private static readonly StringName EffectsBus = "Effects", MusicBus = "Music", OutsideBus = "Outside"; // Godot's volumes, all lead to the one of the whole, Outside through the effects

        private static readonly Dictionary<object, int> _heard = new Dictionary<object, int>();
        private static float _effects = 1f, _music = 1f;
        private static bool _off;

        /// <summary>How loud the sounds are, and the tunes: 0 to 1. At half it seems half as loud.</summary>
        public static float Effects { get { return _effects; } set { _effects = Mathf.Clamp(value, 0f, 1f); Mix(); } }
        public static float Music { get { return _music; } set { _music = Mathf.Clamp(value, 0f, 1f); Mix(); } }
        /// <summary>Nothing is heard, and everything goes on.</summary>
        public static bool Off { get { return _off; } set { _off = value; Mix(); } }
        /// <summary>The game stands still, and each of its sounds stays where it is. What is played meanwhile, by a menu, is heard.</summary>
        public static bool Held;
        /// <summary>What was played before is being played again, unheard (SimRunner.Take): only a tune is remembered.</summary>
        public static bool Silent;

        /// <summary>She is in a room: what sounds outside comes through the walls.</summary>
        internal bool Indoors
        {
            set
            {
                int outside = AudioServer.GetBusIndex(OutsideBus);
                AudioServer.SetBusEffectEnabled(outside, 0, value);
                AudioServer.SetBusVolumeDb(outside, value ? -5f : 0f);
            }
        }

        /// <summary>For tests: how often this sound or tune was played since the game began. A loop counts each tick in which it is to be heard.</summary>
        public static int Heard(object sound) { return _heard.GetValueOrDefault(sound); }

        private readonly AudioStreamPlayer[] _voices = new AudioStreamPlayer[8];
        private readonly Dictionary<float[], AudioStreamWav> _made = new Dictionary<float[], AudioStreamWav>();
        private readonly Dictionary<float[], AudioStreamPlayer> _loops = new Dictionary<float[], AudioStreamPlayer>();
        private readonly Dictionary<float[], float> _wanted = new Dictionary<float[], float>();
        private readonly Random _chance = new Random(7);
        private int _next;
        private bool _still;
        private Tune _tune; // what is to be heard, and who plays: the tune before it, as long as that one goes down
        private float _loud, _lively;
        private Singer _song;
        private int _rest = 20; // ticks until the next tune may begin. The first is made when the game has begun, which so begins no later
        private Melody _theme; // of the moment that is asked for, or played
        private AudioStreamPlayer _moment;
        private AudioStreamWav _bright;
        private int _left, _asked = 9; // ticks of it, and ticks since somebody asked for one

        public override void _Ready() { _heard.Clear(); Held = false; Mix(); Indoors = false; }

        /// <summary>Plays a sound once. pitch 1.1 is a little higher: for the third coin in a row. loud: 0 to 1. Each time it is a hair higher or lower.</summary>
        public void Play(float[] wave, float pitch = 1f, float loud = 0.5f)
        {
            if (Silent) return;
            AudioStreamPlayer voice = _voices[_next] ??= Voice(EffectsBus);
            _next = (_next + 1) % _voices.Length;
            voice.Stream = Made(wave, false);
            voice.PitchScale = Mathf.Max(0.05f, pitch * (0.988f + 0.024f * (float)_chance.NextDouble()));
            voice.VolumeDb = Db(loud * Whole);
            voice.StreamPaused = false;
            voice.Play();
            Count(wave);
        }

        /// <summary>In each tick in which it is to be heard: how loud a loop is now (0 to 1), and how high. It begins and ends gently by itself.
        /// In a room (Indoors.cs) it comes from outside and is muffled; inside: true is what sounds in there, such as a fire.</summary>
        public void Loop(float[] wave, float loud, float pitch = 1f, bool inside = false)
        {
            if (Silent) return;
            if (!_loops.TryGetValue(wave, out AudioStreamPlayer voice))
            {
                _loops[wave] = voice = Voice(inside ? EffectsBus : OutsideBus);
                voice.Stream = Made(wave, true);
                voice.VolumeDb = -80f;
                voice.Play();
            }
            _wanted[wave] = Mathf.Clamp(loud, 0f, 1f);
            voice.PitchScale = Mathf.Max(0.05f, pitch);
            if (loud > 0.001f) Count(wave);
        }

        /// <summary>Plays this tune round and round until another one is asked for, or null. Once in Begin, or in every tick: how loud, and lively, how much
        /// of its second voice drives it on (0 to 1). All of that comes and goes gently. Before another tune begins this one goes down, and there is a short
        /// rest: two melodies are never heard at once. Who turns round before that hears the first go on.</summary>
        public void Sing(Tune tune, float loud = 0.5f, float lively = 0f)
        {
            if (tune != null && tune != _tune) Count(tune);
            _tune = tune;
            _loud = Mathf.Clamp(loud, 0f, 1f);
            _lively = Mathf.Clamp(lively, 0f, 1f);
        }

        /// <summary>Something great happens: the theme once, whole and bright, about ten seconds. The tune goes down for it and comes back after it, and a new
        /// one that is asked for begins after it. While a moment is heard there is no second one, and who asks in every tick hears it once.</summary>
        public void Moment(Melody theme)
        {
            bool still = _asked < 2;
            _asked = 0;
            if (_theme != null || still || Silent) return; // what was great long ago is not heard when a closed game goes on
            _theme = theme;
            Count(theme);
        }

        /// <summary>After each Live: every loop comes closer to what was wanted, never at once. One that Live has not named goes silent.</summary>
        public void Step()
        {
            _asked++;
            if (Silent) return;
            foreach ((float[] wave, AudioStreamPlayer voice) in _loops)
                voice.VolumeDb = Mathf.Lerp(voice.VolumeDb, Db(_wanted.GetValueOrDefault(wave) * Whole), 0.2f);
            _wanted.Clear();
            Great();
            if (_rest > 0) _rest--;
            else if (_song?.Tune != _tune && _tune != null)
            {
                _ = _tune.Theme?.Made; // before the next one begins, so that a moment comes at once
                if (_tune.Made.IsCompleted && _song == null && _theme == null) { _song = new Singer(this, _tune); _tune.Forget(); }
            }
            bool wanted = _song != null && _song.Tune == _tune;
            if (_song == null || _song.Step(wanted ? _loud : 0f, _lively, _theme != null) || wanted) return;
            _song.End();
            _song = null;
            _rest = 40;
        }

        private void Great()
        {
            if (_theme == null) return;
            if (_moment == null)
            {
                if (!_theme.Made.IsCompleted) return;
                _bright = Wav(_theme.Made.Result.Song, false);
                _moment = Voice(MusicBus);
                _moment.Stream = _bright;
                _moment.VolumeDb = Db(Song * 0.7f);
                _moment.Play();
                _left = (int)(_theme.Seconds * 60f);
            }
            if (_left-- > 0) return;
            _moment.Stop(); _moment.Stream = null; _moment.QueueFree();
            _bright.Dispose();
            _moment = null; _theme = null;
        }

        public override void _Process(double delta)
        {
            if (Held == _still) return;
            _still = Held;
            foreach (Node voice in GetChildren()) ((AudioStreamPlayer)voice).StreamPaused = _still;
        }

        public override void _ExitTree() // now, and not on another thread later
        {
            foreach (Node voice in GetChildren()) { ((AudioStreamPlayer)voice).Stop(); ((AudioStreamPlayer)voice).Stream = null; }
            foreach (AudioStreamWav sound in _made.Values) sound.Dispose();
            _song?.Free(); _bright?.Dispose();
            _made.Clear(); _loops.Clear();
        }

        /// <summary>A tune that is being played.</summary>
        private sealed class Singer
        {
            public readonly Tune Tune;
            private float _loud, _lively;
            private bool _begins = true;
            private readonly AudioStreamPlayer _voice;
            private readonly AudioStreamSynchronized _both;
            private readonly AudioStreamWav _song, _drive;

            public Singer(Sounds sounds, Tune tune)
            {
                Tune = tune;
                _song = Wav(tune.Made.Result.Song, true); _drive = Wav(tune.Made.Result.Drive, true);
                _both = new AudioStreamSynchronized { StreamCount = 2 };
                _both.SetSyncStream(0, _song); _both.SetSyncStream(1, _drive);
                _voice = sounds.Voice(MusicBus);
                _voice.Stream = _both;
                _voice.VolumeDb = -80f;
                _voice.Play();
            }

            /// <summary>False when it is silent. Under a moment it goes on unheard.</summary>
            public bool Step(float loud, float lively, bool under)
            {
                float to = under ? 0f : loud, by = _begins && to > 0f ? 0.05f : under ? 0.03f : 0.01f; // its first note is heard, for it begins out of a rest. Else gently
                _loud += Mathf.Clamp(to - _loud, -by, by);
                _lively += Mathf.Clamp(lively - _lively, -0.01f, 0.01f);
                if (_loud == to) _begins = false;
                _voice.VolumeDb = Db(_loud * Song);
                _both.SetSyncStreamVolume(1, Db(_lively));
                return _loud > 0f;
            }

            public void End() { _voice.Stop(); _voice.Stream = null; _voice.QueueFree(); Free(); }
            public void Free() { _both.Dispose(); _song.Dispose(); _drive.Dispose(); }
        }

        private static void Mix()
        {
            if (AudioServer.GetBusIndex(MusicBus) < 0)
            {
                foreach (StringName name in new[] { EffectsBus, MusicBus, OutsideBus }) { AudioServer.AddBus(); AudioServer.SetBusName(AudioServer.BusCount - 1, name); }
                int outside = AudioServer.BusCount - 1;
                AudioServer.SetBusSend(outside, EffectsBus);
                AudioServer.AddBusEffect(outside, new AudioEffectLowPassFilter { CutoffHz = 420f, Resonance = 0.4f });
                AudioServer.SetBusEffectEnabled(outside, 0, false);
                // Eight bells at once would be far too loud. Together they get no louder than one alone may be.
                AudioServer.AddBusEffect(0, new AudioEffectHardLimiter { CeilingDb = -6f });
            }
            AudioServer.SetBusVolumeDb(AudioServer.GetBusIndex(EffectsBus), Db(_effects * _effects));
            AudioServer.SetBusVolumeDb(AudioServer.GetBusIndex(MusicBus), Db(_music * _music));
            AudioServer.SetBusMute(0, _off);
        }

        private static float Db(float loud) { return Mathf.LinearToDb(Mathf.Clamp(loud, 0f, 1f) + 0.0001f); }
        private static void Count(object sound) { _heard[sound] = Heard(sound) + 1; }

        private AudioStreamPlayer Voice(StringName bus)
        {
            AudioStreamPlayer voice = new AudioStreamPlayer { Bus = bus };
            AddChild(voice);
            return voice;
        }

        private AudioStreamWav Made(float[] wave, bool loop)
        {
            return _made.TryGetValue(wave, out AudioStreamWav sound) ? sound : _made[wave] = Wav(Waves.Bytes(wave), loop);
        }

        private static AudioStreamWav Wav(byte[] data, bool loop)
        {
            int end = data.Length / 2;
            if (loop && end > 0) { Array.Resize(ref data, data.Length + 2); data[^2] = data[0]; data[^1] = data[1]; } // Godot looks one number ahead: without it each round ends with a crack
            AudioStreamWav sound = new AudioStreamWav { Format = AudioStreamWav.FormatEnum.Format16Bits, MixRate = Waves.Rate, Data = data };
            if (loop) { sound.LoopMode = AudioStreamWav.LoopModeEnum.Forward; sound.LoopEnd = end; }
            return sound;
        }
    }
}
