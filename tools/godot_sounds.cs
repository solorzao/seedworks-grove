// Lists the sounds of a game and draws them, for somebody who cannot hear.
//
// Controls: C8 (boot smoke). Principle: P5.
// `tools/godot_run.py sounds` puts this file into its own copy of a game and runs it there, without a window and without a sound card. What
// it finds and what it says of a sound comes from Assets/Tests/Ear.cs of the game. It is in no game, and in no finished program.
//
//   godot --headless --path <copy> --script <this file in the copy> -- --picture=<file.png> [--waves=<folder>]

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using Game.Runtime;
using Godot;

namespace Game.Tests
{
    public sealed partial class StudioSounds : SceneTree
    {
        private const int Wide = 560, High = 84, Score = 180, Gap = 12, Head = 22, Most = 16; // of the two halves of a strip, a tune's are higher; more sounds than Most stand in two columns
        private static readonly Color Ground = new Color("14202f"), Board = new Color("1d2d42"), Ink = new Color("e8eef5"), Line = new Color("7fc8f0"), Gold = new Color("ffd45c"), Dim = new Color("3f5f80"), Fault = new Color("ff9a7a");

        public override void _Initialize()
        {
            int code = 1;
            try { Listen(); code = 0; }
            catch (Exception e) { GD.PushError("sounds: " + e); }
            Quit(code);
        }

        private static void Listen()
        {
            string Told(string name) { return OS.GetCmdlineUserArgs().Where(one => one.StartsWith(name, StringComparison.Ordinal)).Select(one => one.Substring(name.Length)).FirstOrDefault(); }
            List<Ear> all = Ear.All();
            Parallel.ForEach(all, one => one.Listen());
            List<string[]> lines = new List<string[]>();
            foreach (Ear one in all)
            {
                string[] wrong = one.Faults.Concat(one.Faults.Count > 0 ? new string[0] : one.Doubts(all)).ToArray();
                GD.Print("@ sound " + one.Name + ": " + (one.Loud == 0f ? "" : one.Line()));
                foreach (string what in wrong) GD.Print("@ wrong " + one.Name + ": " + what);
                lines.Add(wrong);
            }
            if (all.Count == 0) return;
            int across = all.Count > Most ? 2 : 1, rows = (all.Count + across - 1) / across;
            Image sheet = Image.CreateEmpty(across * (2 * Wide + 3 * Gap), Enumerable.Range(0, across).Max(column => Below(all.Skip(column * rows).Take(rows))), false, Image.Format.Rgb8);
            sheet.Fill(Ground);
            for (int i = 0; i < all.Count; i++)
            {
                Vector2I at = new Vector2I(Gap + i / rows * (2 * Wide + 3 * Gap), Below(all.Skip(i / rows * rows).Take(i % rows)));
                Write(sheet, all[i].Name + "   " + (all[i].Loud == 0f ? "" : all[i].Line()), at + new Vector2I(0, 15), Ink, lines[i].Length > 0 ? Wide * 2 - 100 : Wide * 2);
                if (lines[i].Length > 0) Write(sheet, "look at this one", at + new Vector2I(2 * Wide - 100, 15), Fault, 110);
                if (all[i].Sound is Tune tune) Notes(sheet, tune, at + new Vector2I(0, Head)); else Waving(sheet, all[i], at + new Vector2I(0, Head));
                Pitches(sheet, all[i], at + new Vector2I(Wide + Gap, Head), Tall(all[i]));
            }
            sheet.SavePng(Told("--picture="));
            string folder = Told("--waves=");
            if (folder != null) foreach (Ear one in all) File.WriteAllBytes(Path.Combine(folder, one.Name.Replace('[', '-').Replace("]", "") + ".wav"), Wav(one.Wave));
        }

        private static int Tall(Ear sound) { return sound.Sound is Tune ? Score : High; }

        /// <summary>Where a strip begins that has these above it.</summary>
        private static int Below(IEnumerable<Ear> above) { return Gap + above.Sum(one => Tall(one) + Head + Gap); }

        /// <summary>A tune as it is written down: from the left to the right in time, a line for each bar, each note as high as it is. The theme is gold, the song
        /// light, and the chords and the bass dark. The theme is known by their name, for the Tune of an older game has none.</summary>
        private static void Notes(Image sheet, Tune tune, Vector2I at)
        {
            sheet.FillRect(new Rect2I(at, Wide, Score), Board);
            const int low = 36, high = 90;
            float beats = tune.Notes.Max(one => one.At + one.Long), wide = Wide / beats;
            for (int bar = 1; bar < beats / 4f; bar++) sheet.FillRect(new Rect2I(at.X + (int)(bar * 4 * wide), at.Y, 1, Score), bar % 4 == 0 ? Dim : Ground);
            foreach (Tune.Note note in tune.Notes.OrderBy(one => one.Voice.ToString() == "Theme"))
            {
                string voice = note.Voice.ToString();
                if (voice == "Drive" || note.Pitch < low || note.Pitch > high) continue;
                int y = (int)((high - note.Pitch) * Score / (high - low + 1f)), x = (int)(note.At * wide), to = (int)((note.At + note.Long) * wide);
                sheet.FillRect(new Rect2I(at.X + x, at.Y + y, Math.Max(2, to - x - 1), voice == "Theme" || voice == "Song" ? 4 : 3), voice == "Theme" ? Gold : voice == "Song" ? Line : Dim);
            }
        }

        /// <summary>From the left to the right in time, as loud as it is high.</summary>
        private static void Waving(Image sheet, Ear sound, Vector2I at)
        {
            sheet.FillRect(new Rect2I(at, Wide, High), Board);
            for (int x = 0; x < Wide; x++)
            {
                int from = (int)((long)sound.Wave.Length * x / Wide), to = Math.Max(from + 1, (int)((long)sound.Wave.Length * (x + 1) / Wide));
                float low = 1f, high = -1f;
                for (int i = from; i < to && i < sound.Wave.Length; i++) { low = Math.Min(low, sound.Wave[i]); high = Math.Max(high, sound.Wave[i]); }
                int top = (int)((1f - Math.Clamp(high, -1f, 1f)) * 0.5f * (High - 1)), foot = (int)((1f - Math.Clamp(low, -1f, 1f)) * 0.5f * (High - 1));
                sheet.FillRect(new Rect2I(at.X + x, at.Y + top, 1, Math.Max(1, foot - top + 1)), Line);
            }
        }

        /// <summary>From the left to the right in time, from 50 Hz at the foot to 10000 at the top, as bright as it is strong.</summary>
        private static void Pitches(Image sheet, Ear sound, Vector2I at, int high)
        {
            sheet.FillRect(new Rect2I(at, Wide, high), Board);
            if (sound.Frames.Count == 0) return;
            float most = sound.Frames.Max(one => one.Max()) + 1e-9f;
            for (int x = 0; x < Wide; x++)
            {
                float[] frame = sound.Frames[x * sound.Frames.Count / Wide];
                for (int y = 0; y < high; y++)
                {
                    float place = 50f * MathF.Pow(200f, 1f - (y + 1f) / high) * Ear.Window / Waves.Rate, end = 50f * MathF.Pow(200f, 1f - y / (float)high) * Ear.Window / Waves.Rate;
                    float strong = 0f;
                    for (int i = (int)place; i <= end && i < frame.Length; i++) strong = Math.Max(strong, frame[i]);
                    float bright = Math.Clamp(1f + 20f * MathF.Log10(strong / most + 1e-9f) / 60f, 0f, 1f); // 60 dB below the strongest it is dark
                    if (bright > 0f) sheet.SetPixel(at.X + x, at.Y + y, bright < 0.6f ? Board.Lerp(new Color("b04a78"), bright / 0.6f) : new Color("b04a78").Lerp(new Color("ffe9a8"), (bright - 0.6f) / 0.4f));
                }
            }
            foreach (float hz in new[] { 100f, 1000f }) // two thin lines to read it by
                sheet.FillRect(new Rect2I(at.X, at.Y + (int)(high * (1f - MathF.Log(hz / 50f) / MathF.Log(200f))), 6, 1), Ink);
        }

        /// <summary>Words without a window: letter by letter out of the font's own picture.</summary>
        private static void Write(Image sheet, string words, Vector2I at, Color color, int room)
        {
            TextServer server = TextServerManager.GetPrimaryInterface();
            Rid font = ThemeDB.FallbackFont.GetRids()[0];
            Vector2I size = new Vector2I(14, 0);
            float x = at.X;
            foreach (char letter in words)
            {
                long glyph = server.FontGetGlyphIndex(font, 14, letter, 0);
                float wide = server.FontGetGlyphAdvance(font, 14, glyph).X;
                if (x + wide > at.X + room) return;
                server.FontRenderGlyph(font, size, glyph);
                Rect2I box = (Rect2I)server.FontGetGlyphUVRect(font, size, glyph);
                if (box.Size.X > 0)
                {
                    using Image page = server.FontGetTextureImage(font, size, server.FontGetGlyphTextureIdx(font, size, glyph));
                    Vector2I to = new Vector2I((int)x, at.Y) + (Vector2I)server.FontGetGlyphOffset(font, size, glyph).Round();
                    for (int i = 0; i < box.Size.X; i++) for (int k = 0; k < box.Size.Y; k++)
                    {
                        Vector2I there = to + new Vector2I(i, k);
                        if (there.X >= 0 && there.Y >= 0 && there.X < sheet.GetWidth() && there.Y < sheet.GetHeight()) sheet.SetPixelv(there, sheet.GetPixelv(there).Lerp(color, page.GetPixelv(box.Position + new Vector2I(i, k)).A));
                    }
                }
                x += wide;
            }
        }

        private static byte[] Wav(float[] wave)
        {
            using MemoryStream file = new MemoryStream();
            using BinaryWriter to = new BinaryWriter(file);
            to.Write(Encoding.ASCII.GetBytes("RIFF")); to.Write(36 + wave.Length * 2); to.Write(Encoding.ASCII.GetBytes("WAVEfmt ")); to.Write(16);
            to.Write((short)1); to.Write((short)1); to.Write(Waves.Rate); to.Write(Waves.Rate * 2); to.Write((short)2); to.Write((short)16);
            to.Write(Encoding.ASCII.GetBytes("data")); to.Write(wave.Length * 2);
            to.Write(Waves.Bytes(wave));
            return file.ToArray();
        }
    }
}
