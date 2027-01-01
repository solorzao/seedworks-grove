// Controls: C21 (bug-to-regression), C9 (determinism).
// Rule: a Tape (seed + timestamped Commands) IS the bug report. Anything a
// player did is recorded as Commands, so an agent can replay it headless
// with `dotnet run --project SimTests -- --replay=tape.json` and get the
// exact same state hash, then freeze it as a regression test.
//
// Format (exact):  {"seed": 123, "ticks": 600, "commands": [[tick, player, "action", value], ...]}
// A tape recorded with tuning values set also carries them, after "ticks":
//   "tuning": {"paddle_speed": 900}
// so a replay never reads a tuning file. No "tuning" key means no values set.
// Whitespace between tokens is irrelevant. No packages: the reader/writer
// below are small and hand-written so the Sim stays dependency-free.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;

namespace Game.Sim
{
    public sealed class Tape
    {
        public struct Entry
        {
            public int Tick;
            public Command Command;
        }

        private readonly List<Entry> _entries = new List<Entry>();

        public int Seed;

        /// <summary>Number of ticks the recording covers (replay runs exactly this many).</summary>
        public int Ticks;

        /// <summary>The tuning the recording was made with. Replay builds its world with exactly this.</summary>
        public Tuning Tuning = Tuning.Default;

        public IReadOnlyList<Entry> Entries
        {
            get { return _entries; }
        }

        /// <summary>Record that <paramref name="command"/> was applied at <paramref name="tick"/> (== World.Tick before the Step).</summary>
        public void Add(int tick, Command command)
        {
            Entry e;
            e.Tick = tick;
            e.Command = command;
            _entries.Add(e);
        }

        /// <summary>Replay on a fresh world and return it (inspect Tick / StateHash() afterwards).
        /// seen: is shown the world at its beginning and after each tick.</summary>
        public World Replay(Action<World> seen = null)
        {
            World world = GameFactory.CreateWorld(Seed, Tuning);
            if (seen != null) seen(world);
            // Stable sort by tick; commands within a tick keep their recorded order (World re-sorts anyway).
            List<Entry> sorted = _entries.OrderBy(e => e.Tick).ToList();
            List<Command> batch = new List<Command>();
            int next = 0;
            for (int tick = 0; tick < Ticks; tick++)
            {
                batch.Clear();
                while (next < sorted.Count && sorted[next].Tick < tick) next++; // ignore negative ticks
                while (next < sorted.Count && sorted[next].Tick == tick)
                {
                    batch.Add(sorted[next].Command);
                    next++;
                }
                world.Step(batch);
                if (seen != null) seen(world);
            }
            return world;
        }

        // ------------------------------------------------------------------ JSON

        public string ToJson()
        {
            StringBuilder sb = new StringBuilder();
            sb.Append("{\n");
            sb.Append("  \"seed\": ").Append(Seed.ToString(CultureInfo.InvariantCulture)).Append(",\n");
            sb.Append("  \"ticks\": ").Append(Ticks.ToString(CultureInfo.InvariantCulture)).Append(",\n");
            Tuning tuning = Tuning ?? Tuning.Default;
            bool anySet = false;
            foreach (KeyValuePair<string, int> kv in tuning.Values) { anySet = true; break; }
            if (anySet) sb.Append("  \"tuning\": ").Append(tuning.ToJsonObject()).Append(",\n");
            sb.Append("  \"commands\": [");
            for (int i = 0; i < _entries.Count; i++)
            {
                Entry e = _entries[i];
                sb.Append(i == 0 ? "\n    [" : ",\n    [");
                sb.Append(e.Tick.ToString(CultureInfo.InvariantCulture)).Append(", ");
                sb.Append(e.Command.Player.ToString(CultureInfo.InvariantCulture)).Append(", ");
                sb.Append(MiniJson.Quote(e.Command.Action)).Append(", ");
                sb.Append(e.Command.Value.ToString(CultureInfo.InvariantCulture)).Append(']');
            }
            sb.Append(_entries.Count == 0 ? "]\n" : "\n  ]\n");
            sb.Append("}\n");
            return sb.ToString();
        }

        public static Tape FromJson(string json)
        {
            Dictionary<string, object> root = MiniJson.Parse(json) as Dictionary<string, object>;
            if (root == null) throw new FormatException("tape: top-level value must be an object");

            Tape tape = new Tape();
            tape.Seed = ToInt(Require(root, "seed"), "seed");
            tape.Ticks = ToInt(Require(root, "ticks"), "ticks");
            if (tape.Ticks < 0) throw new FormatException("tape: ticks must be >= 0");
            object tuning;
            if (root.TryGetValue("tuning", out tuning)) tape.Tuning = Tuning.FromParsed(tuning);

            List<object> commands = Require(root, "commands") as List<object>;
            if (commands == null) throw new FormatException("tape: commands must be an array");
            for (int i = 0; i < commands.Count; i++)
            {
                List<object> row = commands[i] as List<object>;
                if (row == null || row.Count != 4)
                    throw new FormatException("tape: command #" + i + " must be [tick, player, \"action\", value]");
                string action = row[2] as string;
                if (action == null) throw new FormatException("tape: command #" + i + " action must be a string");
                tape.Add(ToInt(row[0], "tick"), new Command(ToInt(row[1], "player"), action, ToInt(row[3], "value")));
            }
            return tape;
        }

        public static Tape Load(string path)
        {
            return FromJson(File.ReadAllText(path, Encoding.UTF8));
        }

        public void Save(string path)
        {
            File.WriteAllText(path, ToJson(), new UTF8Encoding(false));
        }

        private static object Require(Dictionary<string, object> obj, string key)
        {
            object v;
            if (!obj.TryGetValue(key, out v)) throw new FormatException("tape: missing \"" + key + "\"");
            return v;
        }

        private static int ToInt(object v, string what)
        {
            return MiniJson.ToInt(v, "tape", what);
        }
    }

    /// <summary>
    /// Minimal JSON: objects, arrays, strings, integers, true/false/null. Floats are
    /// rejected on purpose (nothing in the Sim may depend on them).
    /// Parse returns Dictionary&lt;string,object&gt;, List&lt;object&gt;, string, long, bool or null.
    /// </summary>
    public static class MiniJson
    {
        public static object Parse(string text)
        {
            if (text == null) throw new FormatException("json: null input");
            int pos = 0;
            if (text.Length > 0 && text[0] == '\uFEFF') pos = 1; // tolerate a UTF-8 BOM
            object value = ReadValue(text, ref pos);
            SkipWhitespace(text, ref pos);
            if (pos != text.Length) throw Error(text, pos, "unexpected trailing content");
            return value;
        }

        /// <summary>JSON string literal (with quotes) for <paramref name="s"/>.</summary>
        public static string Quote(string s)
        {
            StringBuilder sb = new StringBuilder(s.Length + 2);
            sb.Append('"');
            foreach (char c in s)
            {
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (c < ' ') sb.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
                        else sb.Append(c);
                        break;
                }
            }
            sb.Append('"');
            return sb.ToString();
        }

        /// <summary>A parsed value as an int, or FormatException("<owner>: <what> ...") when it is not a whole number in int range.</summary>
        internal static int ToInt(object v, string owner, string what)
        {
            if (!(v is long)) throw new FormatException(owner + ": " + what + " must be an integer");
            long l = (long)v;
            if (l < int.MinValue || l > int.MaxValue) throw new FormatException(owner + ": " + what + " out of int range");
            return (int)l;
        }

        private static FormatException Error(string text, int pos, string message)
        {
            return new FormatException("json: " + message + " at offset " + pos);
        }

        private static void SkipWhitespace(string t, ref int p)
        {
            while (p < t.Length && (t[p] == ' ' || t[p] == '\t' || t[p] == '\n' || t[p] == '\r')) p++;
        }

        private static object ReadValue(string t, ref int p)
        {
            SkipWhitespace(t, ref p);
            if (p >= t.Length) throw Error(t, p, "unexpected end of input");
            char c = t[p];
            if (c == '{') return ReadObject(t, ref p);
            if (c == '[') return ReadArray(t, ref p);
            if (c == '"') return ReadString(t, ref p);
            if (c == '-' || (c >= '0' && c <= '9')) return ReadInteger(t, ref p);
            if (Literal(t, ref p, "true")) return true;
            if (Literal(t, ref p, "false")) return false;
            if (Literal(t, ref p, "null")) return null;
            throw Error(t, p, "unexpected character '" + c + "'");
        }

        private static bool Literal(string t, ref int p, string word)
        {
            if (string.CompareOrdinal(t, p, word, 0, word.Length) != 0) return false;
            p += word.Length;
            return true;
        }

        private static Dictionary<string, object> ReadObject(string t, ref int p)
        {
            Dictionary<string, object> result = new Dictionary<string, object>();
            p++; // {
            SkipWhitespace(t, ref p);
            if (p < t.Length && t[p] == '}') { p++; return result; }
            while (true)
            {
                SkipWhitespace(t, ref p);
                if (p >= t.Length || t[p] != '"') throw Error(t, p, "expected object key");
                string key = ReadString(t, ref p);
                SkipWhitespace(t, ref p);
                if (p >= t.Length || t[p] != ':') throw Error(t, p, "expected ':'");
                p++;
                result[key] = ReadValue(t, ref p);
                SkipWhitespace(t, ref p);
                if (p >= t.Length) throw Error(t, p, "unterminated object");
                if (t[p] == ',') { p++; continue; }
                if (t[p] == '}') { p++; return result; }
                throw Error(t, p, "expected ',' or '}'");
            }
        }

        private static List<object> ReadArray(string t, ref int p)
        {
            List<object> result = new List<object>();
            p++; // [
            SkipWhitespace(t, ref p);
            if (p < t.Length && t[p] == ']') { p++; return result; }
            while (true)
            {
                result.Add(ReadValue(t, ref p));
                SkipWhitespace(t, ref p);
                if (p >= t.Length) throw Error(t, p, "unterminated array");
                if (t[p] == ',') { p++; continue; }
                if (t[p] == ']') { p++; return result; }
                throw Error(t, p, "expected ',' or ']'");
            }
        }

        private static string ReadString(string t, ref int p)
        {
            StringBuilder sb = new StringBuilder();
            p++; // opening quote
            while (true)
            {
                if (p >= t.Length) throw Error(t, p, "unterminated string");
                char c = t[p++];
                if (c == '"') return sb.ToString();
                if (c != '\\') { sb.Append(c); continue; }
                if (p >= t.Length) throw Error(t, p, "unterminated escape");
                char e = t[p++];
                switch (e)
                {
                    case '"': sb.Append('"'); break;
                    case '\\': sb.Append('\\'); break;
                    case '/': sb.Append('/'); break;
                    case 'b': sb.Append('\b'); break;
                    case 'f': sb.Append('\f'); break;
                    case 'n': sb.Append('\n'); break;
                    case 'r': sb.Append('\r'); break;
                    case 't': sb.Append('\t'); break;
                    case 'u':
                        int code;
                        if (p + 4 > t.Length || !int.TryParse(t.Substring(p, 4), NumberStyles.AllowHexSpecifier, CultureInfo.InvariantCulture, out code))
                            throw Error(t, p, "bad \\u escape");
                        sb.Append((char)code);
                        p += 4;
                        break;
                    default:
                        throw Error(t, p - 1, "bad escape '\\" + e + "'");
                }
            }
        }

        private static long ReadInteger(string t, ref int p)
        {
            int start = p;
            if (t[p] == '-') p++;
            int digits = p;
            while (p < t.Length && t[p] >= '0' && t[p] <= '9') p++;
            if (p == digits) throw Error(t, start, "bad number");
            if (p < t.Length && (t[p] == '.' || t[p] == 'e' || t[p] == 'E'))
                throw Error(t, start, "non-integer numbers are not allowed");
            long v;
            if (!long.TryParse(t.Substring(start, p - start), NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out v))
                throw Error(t, start, "number out of range");
            return v;
        }
    }
}
