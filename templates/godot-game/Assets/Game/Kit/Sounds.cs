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
        private static readonly StringName EffectsBus = "Effects", MusicBus = "Music"; // Godot's two volumes, both lead to the one of the whole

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

        /// <summary>For tests: how often this sound or tune was played since the game began. A loop counts each tick in which it is to be heard.</summary>
        public static int Heard(object sound) { return _heard.GetValueOrDefault(sound); }

        private readonly AudioStreamPlayer[] _voices = new AudioStreamPlayer[8];
        private readonly Dictionary<float[], AudioStreamWav> _made = new Dictionary<float[], AudioStreamWav>();
        private readonly Dictionary<float[], AudioStreamPlayer> _loops = new Dictionary<float[], AudioStreamPlayer>();
        private readonly Dictionary<float[], float> _wanted = new Dictionary<float[], float>();
        private readonly List<Singer> _songs = new List<Singer>();
        private readonly Random _chance = new Random(7);
        private int _next;
        private bool _still;

        public override void _Ready() { _heard.Clear(); Held = false; Mix(); }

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

        /// <summary>In each tick in which it is to be heard: how loud a loop is now (0 to 1), and how high. It begins and ends gently by itself.</summary>
        public void Loop(float[] wave, float loud, float pitch = 1f)
        {
            if (Silent) return;
            if (!_loops.TryGetValue(wave, out AudioStreamPlayer voice))
            {
                _loops[wave] = voice = Voice(EffectsBus);
                voice.Stream = Made(wave, true);
                voice.VolumeDb = -80f;
                voice.Play();
            }
            _wanted[wave] = Mathf.Clamp(loud, 0f, 1f);
            voice.PitchScale = Mathf.Max(0.05f, pitch);
            if (loud > 0.001f) Count(wave);
        }

        /// <summary>Plays this tune round and round until another one is asked for, or null. Once in Begin, or in every tick: how loud, and lively, how much
        /// of its second voice drives it on (0 to 1). All of that comes and goes gently.</summary>
        public void Sing(Tune tune, float loud = 0.5f, float lively = 0f)
        {
            Singer now = _songs.Find(one => one.Tune == tune);
            if (tune != null && now == null)
            {
                _songs.Add(now = new Singer { Tune = tune });
                Count(tune);
            }
            foreach (Singer one in _songs) one.Loud = 0f;
            if (now != null) { now.Loud = Mathf.Clamp(loud, 0f, 1f); now.Lively = Mathf.Clamp(lively, 0f, 1f); }
        }

        /// <summary>After each Live: every loop comes closer to what was wanted, never at once. One that Live has not named goes silent.</summary>
        public void Step()
        {
            if (Silent) return;
            foreach ((float[] wave, AudioStreamPlayer voice) in _loops)
                voice.VolumeDb = Mathf.Lerp(voice.VolumeDb, Db(_wanted.GetValueOrDefault(wave) * Whole), 0.2f);
            _wanted.Clear();
            for (int i = _songs.Count - 1; i >= 0; i--)
                if (!_songs[i].Step(this)) _songs.RemoveAt(i);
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
            foreach (Singer one in _songs) one.Free();
            _made.Clear(); _loops.Clear(); _songs.Clear();
        }

        /// <summary>A tune that is being played, or is still being made.</summary>
        private sealed class Singer
        {
            public Tune Tune;
            public float Loud, Lively;
            private float _loud, _lively;
            private int _waited;
            private AudioStreamPlayer _voice;
            private AudioStreamSynchronized _both;
            private AudioStreamWav _song, _drive;

            public bool Step(Sounds sounds)
            {
                if (_voice == null)
                {
                    if (_waited++ < 20 || !Tune.Made.IsCompleted) return true; // it is made when the game has begun, which so begins no later
                    _song = Wav(Tune.Made.Result.Song, true); _drive = Wav(Tune.Made.Result.Drive, true);
                    _both = new AudioStreamSynchronized { StreamCount = 2 };
                    _both.SetSyncStream(0, _song); _both.SetSyncStream(1, _drive);
                    _voice = sounds.Voice(MusicBus);
                    _voice.Stream = _both;
                    _voice.VolumeDb = -80f;
                    _voice.Play();
                }
                _loud += Mathf.Clamp(Loud - _loud, -0.01f, 0.01f); // from nothing to the whole within a second and a half
                _lively += Mathf.Clamp(Lively - _lively, -0.01f, 0.01f);
                _voice.VolumeDb = Db(_loud * Song);
                _both.SetSyncStreamVolume(1, Db(_lively));
                if (_loud > 0f || Loud > 0f) return true;
                _voice.Stop(); _voice.Stream = null; _voice.QueueFree();
                Free();
                return false;
            }

            public void Free() { _both?.Dispose(); _song?.Dispose(); _drive?.Dispose(); }
        }

        private static void Mix()
        {
            if (AudioServer.GetBusIndex(MusicBus) < 0)
            {
                foreach (StringName name in new[] { EffectsBus, MusicBus }) { AudioServer.AddBus(); AudioServer.SetBusName(AudioServer.BusCount - 1, name); }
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
            AudioStreamWav sound = new AudioStreamWav { Format = AudioStreamWav.FormatEnum.Format16Bits, MixRate = Waves.Rate, Data = data };
            if (loop) { sound.LoopMode = AudioStreamWav.LoopModeEnum.Forward; sound.LoopEnd = data.Length / 2; }
            return sound;
        }
    }
}
