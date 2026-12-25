// Controls: C27 (experiments), C21 (bug-to-regression), C19 (human playtest).
// Rule: the game's adjustable numbers reach the rules from exactly one place, read once per
// Restart. First the command line (an experiment playtest):
//   --tuning=<path to a tuning JSON file> --variant=<E-0001/a>
// then the file the game ships (Assets/tuning.json, written only by `experiment.py apply`), then
// the game's own defaults.
// Values that cannot be used are never played as something else. If the command line asked for
// a variant and it cannot be used for any reason (no value in --tuning=, --variant without
// --tuning, a missing file, bad JSON, a name or value the game refuses), or the shipped file
// cannot be used, then Error is set, Label is cleared, one line is printed
// (`tuning: NOT <label> (not playing): <reason>`), SimRunner does not tick and DebugOverlay fills
// the screen with ScreenMessage(). A person must never judge the default values believing they
// are the variant.
// The two flags are read strictly. Every argument is looked at: one that is nearly a flag (another
// case, another number of dashes, the value as the next argument, --tuningfile=, Seedworks Studio's
// -studioTuning) also asks for a variant, and is refused by name because only the exact form above
// is accepted. A flag given twice is refused, and so is a value that starts with `-` (a flag, not a
// value).
// The line is printed as an ordinary one: Godot would put "ERROR: " before an error, and whoever
// looks for `tuning:` at the start of a line would miss it.

using System;
using System.IO;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public static class TuningSource
    {
        public const string TuningArg = "--tuning=";
        public const string VariantArg = "--variant=";
        public const string ShippedPath = "res://Assets/tuning.json";

        /// <summary>"E-0001/a" while that variant's values are really being played, else "". Always "" when Blocked.</summary>
        public static string Label = "";

        /// <summary>The variant label the command line asked for ("variant" when it gave none), or "" when it asked for no variant.</summary>
        public static string Asked = "";

        /// <summary>Why the values could not be used, or "". Not empty means the game is not playing at all.</summary>
        public static string Error = "";

        /// <summary>True when the values asked for could not be used. SimRunner does not tick; nothing may be judged.</summary>
        public static bool Blocked
        {
            get { return Error.Length > 0; }
        }

        public static Tuning Load(string[] args)
        {
            return Load(args, ShippedPath);
        }

        /// <summary>
        /// The values to play. When Blocked is true afterwards the return value is only a
        /// placeholder (the defaults) so that a world can exist; it must not be played.
        /// </summary>
        public static Tuning Load(string[] args, string shippedPath)
        {
            Label = "";
            Asked = "";
            Error = "";

            Tuning tuning = Tuning.Default;
            string problem;

            int tuningCount = 0, variantCount = 0;
            string tuningValue = null, variantValue = null, misspelt = null;
            for (int i = 0; args != null && i < args.Length; i++)
            {
                string arg = args[i];
                if (arg == null) continue;
                if (arg.StartsWith(TuningArg, StringComparison.Ordinal))
                {
                    if (tuningCount++ == 0) tuningValue = arg.Substring(TuningArg.Length);
                }
                else if (arg.StartsWith(VariantArg, StringComparison.Ordinal))
                {
                    if (variantCount++ == 0) variantValue = arg.Substring(VariantArg.Length);
                }
                else if (misspelt == null && IsNearlyAFlag(arg))
                {
                    misspelt = arg;
                }
            }

            if (tuningCount > 0 || variantCount > 0 || misspelt != null)
            {
                string path = Usable(tuningValue);
                string label = Usable(variantValue);
                Asked = label ?? "variant";
                if (misspelt != null)
                    problem = "the argument " + misspelt + " is not accepted; write exactly " + TuningArg + "<file> " + VariantArg + "<E-0001/a>";
                else if (tuningCount > 1) problem = "--tuning was given " + Times(tuningCount);
                else if (variantCount > 1) problem = "--variant was given " + Times(variantCount);
                else if (tuningCount == 0) problem = "--variant was given without " + TuningArg + "<file>";
                else if (path == null) problem = "no file path in " + TuningArg + tuningValue;
                else if (variantCount == 1 && label == null) problem = "no label in " + VariantArg + variantValue;
                else problem = TryRead(path, out tuning);
                if (problem != null) return Refuse("tuning: NOT " + Asked + " (not playing): ", problem);
                Label = Asked;
                return tuning;
            }

            if (!Exists(shippedPath)) return Tuning.Default;
            problem = TryRead(shippedPath, out tuning);
            if (problem != null) return Refuse("tuning: this game's tuning file cannot be used (not playing): ", problem);
            return tuning;
        }

        /// <summary>The lines DebugOverlay fills the screen with when Blocked, else null. First line is the headline.</summary>
        public static string[] ScreenMessage()
        {
            if (!Blocked) return null;
            if (Asked.Length > 0)
            {
                return new[] { "THIS IS NOT THE VARIANT", Asked, Error, "Close the game and tell Claude." };
            }
            return new[] { "This game's tuning file cannot be used", Error, "Close the game and tell Claude." };
        }

        private static Tuning Refuse(string linePrefix, string problem)
        {
            Label = "";
            Error = problem.Replace("\r", "").Replace("\n", " "); // one line, whatever is in it
            GD.Print(linePrefix + Error);
            return Tuning.Default;
        }

        /// <summary>Null and the values when the file can be played, else why not.</summary>
        private static string TryRead(string path, out Tuning tuning)
        {
            tuning = Tuning.Default;
            if (!Exists(path)) return "file not found: " + path;
            try
            {
                Tuning read = IsInTheGame(path) ? Tuning.FromJson(ReadFromTheGame(path)) : Tuning.Load(path);
                GameFactory.CreateSimulation(read); // throws on a name the game does not have or a value it cannot run with
                tuning = read;
                return null;
            }
            catch (Exception e)
            {
                return path + ": " + e.Message;
            }
        }

        /// <summary>Godot has to look for a file of the game: in an exported game it is not a file on the disk.</summary>
        private static bool Exists(string path)
        {
            return IsInTheGame(path) ? Godot.FileAccess.FileExists(path) : File.Exists(path);
        }

        /// <summary>The text as File.ReadAllText gives it for a file on the disk: a byte order mark is no part of it.</summary>
        private static string ReadFromTheGame(string path)
        {
            using (StreamReader reader = new StreamReader(new MemoryStream(Godot.FileAccess.GetFileAsBytes(path)))) return reader.ReadToEnd();
        }

        private static bool IsInTheGame(string path)
        {
            return path.StartsWith("res://", StringComparison.Ordinal);
        }

        private static string Times(int count)
        {
            return count == 2 ? "twice" : count + " times";
        }

        /// <summary>The value, or null when there is none, it is blank, or it starts with `-` (a flag, not a value).</summary>
        private static string Usable(string value)
        {
            if (value == null || value.Trim().Length == 0) return null;
            if (value.StartsWith("-", StringComparison.Ordinal)) return null;
            return value;
        }

        /// <summary>True for an argument that one of the two flags was meant by. The exact form is not asked about here.</summary>
        private static bool IsNearlyAFlag(string arg)
        {
            // Dashes of any kind and number: some programs turn "--" into one long dash.
            string name = arg.TrimStart(' ', '\t', '"', '\'', '-', '\u2010', '\u2011', '\u2012', '\u2013', '\u2014', '\u2015', '\u2212');
            if (name.StartsWith("studio", StringComparison.OrdinalIgnoreCase)) name = name.Substring("studio".Length);
            return name.StartsWith("tuning", StringComparison.OrdinalIgnoreCase) || name.StartsWith("variant", StringComparison.OrdinalIgnoreCase);
        }
    }
}
