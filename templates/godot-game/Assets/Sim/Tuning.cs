// Controls: C9 (determinism), C21 (bug-to-regression).
// Rule: a game's adjustable numbers are named whole numbers handed to the
// rules when the world is made, never read from a file or a global while it
// runs. A value that was SET is part of the hashed state (as "tuning.<name>"),
// so two runs with different values can never share a hash. A value that was
// not set falls back to the game's own default and writes nothing, so a
// world with no values set hashes exactly as it did before tuning existed.
//
// JSON form (exact):  {"ball_speed_per_hit": 30, "paddle_speed": 900}
// Names sorted, whole numbers in int range only.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;

namespace Game.Sim
{
    public sealed class Tuning : IEquatable<Tuning>
    {
        public static readonly Tuning Default = new Tuning(new SortedDictionary<string, int>(StringComparer.Ordinal));

        private readonly SortedDictionary<string, int> _values;

        private Tuning(SortedDictionary<string, int> values)
        {
            _values = values;
        }

        public static Tuning Of(string name, int value)
        {
            return Default.With(name, value);
        }

        /// <summary>A copy with <paramref name="name"/> set. This object is never changed.</summary>
        public Tuning With(string name, int value)
        {
            if (name == null) throw new ArgumentNullException("name");
            SortedDictionary<string, int> copy = new SortedDictionary<string, int>(_values, StringComparer.Ordinal);
            copy[name] = value;
            return new Tuning(copy);
        }

        public bool IsSet(string name)
        {
            return _values.ContainsKey(name);
        }

        public int Get(string name, int fallback)
        {
            int v;
            return _values.TryGetValue(name, out v) ? v : fallback;
        }

        /// <summary>
        /// The values that were set, sorted by name (ordinal). A read-only walk: the
        /// dictionary itself is never handed out, so a caller cannot cast its way to changing it.
        /// </summary>
        public IEnumerable<KeyValuePair<string, int>> Values
        {
            get
            {
                foreach (KeyValuePair<string, int> kv in _values) yield return kv;
            }
        }

        /// <summary>Write each set value into the hashed state, sorted by name. Nothing when none is set.</summary>
        public void Write(StateWriter w)
        {
            foreach (KeyValuePair<string, int> kv in _values) w.Int("tuning." + kv.Key, kv.Value);
        }

        public bool Equals(Tuning other)
        {
            if (ReferenceEquals(other, null) || other._values.Count != _values.Count) return false;
            foreach (KeyValuePair<string, int> kv in _values)
            {
                int theirs;
                if (!other._values.TryGetValue(kv.Key, out theirs) || theirs != kv.Value) return false;
            }
            return true;
        }

        public override bool Equals(object obj)
        {
            return Equals(obj as Tuning);
        }

        public override int GetHashCode()
        {
            int h = 17;
            foreach (KeyValuePair<string, int> kv in _values)
            {
                // Not string.GetHashCode(): that is randomised per process.
                foreach (char c in kv.Key) h = unchecked(h * 31 + c);
                h = unchecked(h * 31 + kv.Value);
            }
            return h;
        }

        // ------------------------------------------------------------------ JSON

        /// <summary>One line: <c>{"a": 1, "b": 2}</c> and a newline.</summary>
        public string ToJson()
        {
            return ToJsonObject() + "\n";
        }

        /// <summary>The JSON object with no trailing newline, for embedding in another document.</summary>
        internal string ToJsonObject()
        {
            StringBuilder sb = new StringBuilder();
            sb.Append('{');
            bool first = true;
            foreach (KeyValuePair<string, int> kv in _values)
            {
                if (!first) sb.Append(", ");
                first = false;
                sb.Append(MiniJson.Quote(kv.Key)).Append(": ").Append(kv.Value.ToString(CultureInfo.InvariantCulture));
            }
            sb.Append('}');
            return sb.ToString();
        }

        public static Tuning FromJson(string json)
        {
            return FromParsed(MiniJson.Parse(json));
        }

        /// <summary>Build from a value MiniJson.Parse returned.</summary>
        internal static Tuning FromParsed(object parsed)
        {
            Dictionary<string, object> root = parsed as Dictionary<string, object>;
            if (root == null) throw new FormatException("tuning: must be an object of whole numbers");
            SortedDictionary<string, int> values = new SortedDictionary<string, int>(StringComparer.Ordinal);
            foreach (KeyValuePair<string, object> kv in root)
            {
                values[kv.Key] = MiniJson.ToInt(kv.Value, "tuning", kv.Key);
            }
            return new Tuning(values);
        }

        public static Tuning Load(string path)
        {
            return FromJson(File.ReadAllText(path, Encoding.UTF8));
        }
    }
}
