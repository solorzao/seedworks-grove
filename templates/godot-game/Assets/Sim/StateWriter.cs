// Controls: C9 (determinism), C21 (bug-to-regression).
// Rule: the state hash is computed from ONE canonical text form, written by
// the simulation in a fixed order. Never hash memory layouts, never iterate a
// Dictionary/HashSet without sorting first, never write floats.
//
// The canonical text is also what you diff when two runs disagree: it is
// line-based "name=value", so the first differing line names the culprit.

using System.Globalization;
using System.Security.Cryptography;
using System.Text;

namespace Game.Sim
{
    public sealed class StateWriter
    {
        private readonly StringBuilder _text = new StringBuilder();

        public void Int(string name, long value)
        {
            Line(name, value.ToString(CultureInfo.InvariantCulture));
        }

        public void Bool(string name, bool value)
        {
            Line(name, value ? "1" : "0");
        }

        public void Str(string name, string value)
        {
            // Escape so a value can never forge an extra line.
            string v = (value ?? string.Empty).Replace("\\", "\\\\").Replace("\n", "\\n").Replace("\r", "\\r");
            Line(name, v);
        }

        public void ULong(string name, ulong value)
        {
            Line(name, value.ToString(CultureInfo.InvariantCulture));
        }

        /// <summary>The canonical text, one "name=value" per line.</summary>
        public string Canonical
        {
            get { return _text.ToString(); }
        }

        /// <summary>SHA-256 of the canonical text (UTF-8), lowercase hex.</summary>
        public string Hash()
        {
            return Sha256Hex(Canonical);
        }

        public static string Sha256Hex(string text)
        {
            using (SHA256 sha = SHA256.Create())
            {
                byte[] bytes = sha.ComputeHash(Encoding.UTF8.GetBytes(text));
                StringBuilder sb = new StringBuilder(bytes.Length * 2);
                for (int i = 0; i < bytes.Length; i++)
                {
                    sb.Append(bytes[i].ToString("x2", CultureInfo.InvariantCulture));
                }
                return sb.ToString();
            }
        }

        private void Line(string name, string value)
        {
            _text.Append(name).Append('=').Append(value).Append('\n');
        }
    }
}
