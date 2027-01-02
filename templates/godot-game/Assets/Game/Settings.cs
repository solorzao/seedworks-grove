// What somebody has set (loudness, sound off, the whole screen) is there again the next time. Small files of the person's own in
// Godot's folder for the game, `user://`, so a finished program has them too. Only a game that a person plays reads or writes one:
// no test, no picture, no recorded game and no variant of an experiment does. Then Folder is null, and everything is as in a new game.
// A file that is missing, broken or cannot be written changes nothing, and nobody is told.

using System;
using System.IO;
using Godot;
using File = System.IO.File;

namespace Game.Runtime
{
    public static class Settings
    {
        public const int Steps = 5; // of the loudness
        private const string Name = "settings.txt";

        /// <summary>Where the files lie, or null: nothing is kept.</summary>
        public static string Folder;

        /// <summary>Godot's folder for the game, where they lie when a person plays.</summary>
        internal static string Own { get { return ProjectSettings.GlobalizePath("user://"); } }

        /// <summary>The game fills the whole screen.</summary>
        public static bool Whole;

        /// <summary>Is there a window, and no script that has started the game, as tests and pictures do?</summary>
        public static bool PersonPlays()
        {
            if (DisplayServer.GetName() == "headless") return false;
            using (Variant script = Engine.GetMainLoop().GetScript()) return script.VariantType == Variant.Type.Nil;
        }

        /// <summary>Once at the start, when TuningSource knows what is played, and before there is a view.</summary>
        public static void Begin()
        {
            Load(PersonPlays() && TuningSource.Asked == "" ? Own : null);
        }

        public static void Load(string folder)
        {
            Folder = folder;
            Sounds.Effects = Sounds.Music = 1f;
            Sounds.Off = Sounds.Held = Whole = false;
            foreach (string line in Read(Name).Split('\n'))
            {
                string[] words = line.Trim().Split(' ');
                if (words.Length != 2 || !int.TryParse(words[1], out int value) || value < 0 || value > Steps) continue;
                if (words[0] == "sound") Sounds.Effects = value / (float)Steps;
                if (words[0] == "music") Sounds.Music = value / (float)Steps;
                if (words[0] == "silent") Sounds.Off = value == 1;
                if (words[0] == "whole_screen") Whole = value == 1;
            }
            Best.Load();
            Kept.Load();
        }

        /// <summary>After each change at once: a window can be closed at any time.</summary>
        public static void Save()
        {
            Write(Name, "sound " + Step(Sounds.Effects) + "\nmusic " + Step(Sounds.Music) + "\nsilent " + (Sounds.Off ? 1 : 0) + "\nwhole_screen " + (Whole ? 1 : 0) + "\n");
        }

        public static int Step(float loud) { return Mathf.RoundToInt(loud * Steps); }

        /// <summary>One of the person's files, or "". Before Begin the folder has to be named (Curtain.cs).</summary>
        public static string Read(string name, string folder = null)
        {
            folder ??= Folder;
            try { return folder == null ? "" : File.ReadAllText(Path.Combine(folder, name)); }
            catch (Exception) { return ""; }
        }

        /// <summary>Beside the old one first: a computer that is switched off meanwhile leaves one of the two whole.</summary>
        public static void Write(string name, string text)
        {
            if (Folder == null) return;
            try
            {
                string path = Path.Combine(Folder, name);
                File.WriteAllText(path + ".new", text);
                File.Move(path + ".new", path, true);
            }
            catch (Exception) { /* it counts until the game is closed */ }
        }
    }
}
