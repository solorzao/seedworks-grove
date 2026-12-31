// Plays the sounds of Waves.cs. Quiet from the beginning: a sketch must never frighten anybody.

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Sounds : Node
    {
        private const float Whole = 0.5f; // how loud the loudest may be

        private readonly AudioStreamPlayer[] _voices = new AudioStreamPlayer[8];
        private readonly Dictionary<float[], AudioStreamWav> _made = new Dictionary<float[], AudioStreamWav>();
        private readonly Dictionary<float[], AudioStreamPlayer> _loops = new Dictionary<float[], AudioStreamPlayer>();
        private int _next;

        /// <summary>Plays a sound once. pitch 1.1 is a little higher: for the third coin in a row. loud: 0 to 1.</summary>
        public void Play(float[] wave, float pitch = 1f, float loud = 0.5f)
        {
            AudioStreamPlayer voice = _voices[_next] ??= Voice();
            _next = (_next + 1) % _voices.Length;
            voice.Stream = Made(wave, false);
            voice.PitchScale = Mathf.Max(0.05f, pitch);
            voice.VolumeDb = Mathf.LinearToDb(Mathf.Clamp(loud, 0f, 1f) * Whole);
            voice.Play();
        }

        /// <summary>In each tick: how loud a loop is now (0 to 1), and how high. It begins by itself, and with 0 nothing of it is heard.</summary>
        public void Loop(float[] wave, float loud, float pitch = 1f)
        {
            if (!_loops.TryGetValue(wave, out AudioStreamPlayer voice))
            {
                _loops[wave] = voice = Voice();
                voice.Stream = Made(wave, true);
                voice.VolumeDb = -80f;
                voice.Play();
            }
            voice.VolumeDb = Mathf.Lerp(voice.VolumeDb, Mathf.LinearToDb(Mathf.Clamp(loud, 0f, 1f) * Whole + 0.0001f), 0.2f); // never at once
            voice.PitchScale = Mathf.Max(0.05f, pitch);
        }

        private AudioStreamPlayer Voice()
        {
            AudioStreamPlayer voice = new AudioStreamPlayer();
            AddChild(voice);
            return voice;
        }

        private AudioStreamWav Made(float[] wave, bool loop)
        {
            if (_made.TryGetValue(wave, out AudioStreamWav sound)) return sound;
            byte[] data = new byte[wave.Length * 2];
            for (int i = 0; i < wave.Length; i++)
                BitConverter.TryWriteBytes(new Span<byte>(data, i * 2, 2), (short)(Mathf.Clamp(wave[i], -1f, 1f) * 32000f));
            sound = new AudioStreamWav { Format = AudioStreamWav.FormatEnum.Format16Bits, MixRate = Waves.Rate, Data = data };
            if (loop) { sound.LoopMode = AudioStreamWav.LoopModeEnum.Forward; sound.LoopEnd = wave.Length; }
            return _made[wave] = sound;
        }
    }
}
