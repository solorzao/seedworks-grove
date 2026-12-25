// Controls: C21 (bug-to-regression).
// Rule: a bug report must carry the recent console output, so the agent sees the errors the player
// saw. This keeps the last N messages that Godot printed, as they stood on the console, in a ring
// buffer. An error is one message, with its stack trace. Boot puts the buffer in place before it does
// anything else, so a start that goes wrong is in it.
// Godot calls Listener on whatever thread prints, so every use of the messages takes the lock.
// Nothing in here may print: it would be called again by its own message.
// What is not in it: the lines from before the first script ran, such as the one that names the
// graphics card, and Console.WriteLine, which does not go through Godot.

using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public static partial class LogBuffer
    {
        private const int Capacity = 500;
        private static readonly string[] Lines = new string[Capacity];
        private static readonly object Lock = new object();
        private static int _next;
        private static int _count;
        private static Listener _listener;

        /// <summary>Start listening. Doing it again changes nothing.</summary>
        public static void Install()
        {
            if (_listener != null) return;
            _listener = new Listener();
            OS.AddLogger(_listener);
        }

        /// <summary>Oldest first.</summary>
        public static List<string> Snapshot()
        {
            lock (Lock)
            {
                List<string> result = new List<string>(_count);
                int start = _count < Capacity ? 0 : _next;
                for (int i = 0; i < _count; i++) result.Add(Lines[(start + i) % Capacity]);
                return result;
            }
        }

        /// <summary>One message, however many lines it has: an error in every frame would else push out all the rest within a second.</summary>
        internal static void Add(string message)
        {
            message = message.Replace("\r\n", "\n").TrimEnd('\n'); // on Windows the lines of a stack trace end with both
            lock (Lock)
            {
                Lines[_next] = message;
                _next = (_next + 1) % Capacity;
                if (_count < Capacity) _count++;
            }
        }

        internal sealed partial class Listener : Logger
        {
            /// <summary>What was printed.</summary>
            public override void _LogMessage(string message, bool error)
            {
                Add(message);
            }

            /// <summary>Errors and warnings, of Godot and of the game. An exception that nobody caught comes here too, with its stack trace in <paramref name="code"/>.</summary>
            public override void _LogError(string function, string file, int line, string code, string rationale, bool editorNotify,
                int errorType, Godot.Collections.Array<ScriptBacktrace> scriptBacktraces)
            {
                string kind = errorType == (int)ErrorType.Warning ? "WARNING: "
                    : errorType == (int)ErrorType.Script ? "SCRIPT ERROR: "
                    : errorType == (int)ErrorType.Shader ? "SHADER ERROR: "
                    : "ERROR: ";
                string text = kind + (string.IsNullOrEmpty(rationale) ? code : rationale) + "\n   at: " + function + " (" + file + ":" + line + ")";
                // Let go of at once: what is left to .NET's clean-up thread is freed at any moment (fault 2 in the studio's
                // docs/engine-seams.md). So it is scriptBacktraces[i] and not traces[i], which hands each one over inside a
                // Variant that nobody can let go of. A game with errors in every frame crashed of that within seconds.
                using (Godot.Collections.Array traces = (Godot.Collections.Array)scriptBacktraces)
                {
                    for (int i = 0; i < traces.Count; i++)
                    {
                        using (ScriptBacktrace trace = scriptBacktraces[i])
                        {
                            if (!trace.IsEmpty()) text += "\n" + trace.Format(3, 4);
                        }
                    }
                }
                Add(text);
            }
        }
    }
}
