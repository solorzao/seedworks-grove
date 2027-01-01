// What Assets/ABOUT.txt tells somebody who plays. It lies in the program itself (Game.csproj). The pause shows the keys and the maker:
//
//   An owl flies through a dark forest at night and catches fireflies.
//
//   Keys
//   Space: beat the wings
//
//   Made by
//   Ann Example
//
//   Known problems
//   The moon jumps when the window is pulled very wide.
//
// Above the first heading: what the game is. The headings are exactly these three, and each may be missing. Keys has one line for each, with a
// colon, and only those of this game: what Escape, M, F11 and F9 do is the same in every game, and the pause says it by itself.

using System;
using System.Collections.Generic;
using System.IO;

namespace Game.Runtime
{
    public sealed class About
    {
        private const int Most = 8; // keys that have room in the pause

        public static readonly About Game = new About(Text("ABOUT"));

        /// <summary>The day on which the finished program was made, or "": in the studio there is none.</summary>
        public static readonly string Version = Text("VERSION").Trim();

        /// <summary>"Space" and "beat the wings", for each line.</summary>
        public readonly List<(string Key, string Does)> Keys = new List<(string Key, string Does)>();
        public readonly string Maker = "";

        public About(string text)
        {
            string heading = "";
            foreach (string each in text.Split('\n'))
            {
                string line = each.Trim();
                int colon = line.IndexOf(':');
                if (line == "Keys" || line == "Made by" || line == "Known problems") heading = line;
                else if (heading == "Keys" && colon > 0 && Keys.Count < Most) Keys.Add((line.Substring(0, colon).Trim(), line.Substring(colon + 1).Trim()));
                else if (heading == "Made by" && line != "") Maker += (Maker == "" ? "" : ", ") + line;
            }
        }

        private static string Text(string name)
        {
            using Stream file = typeof(About).Assembly.GetManifestResourceStream("Text/" + name);
            if (file == null) return "";
            using StreamReader reader = new StreamReader(file);
            return reader.ReadToEnd();
        }
    }
}
