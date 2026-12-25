// Controls: C9 (determinism), C21 (bug-to-regression).
// Rule: devices live ONLY here, at the edge. This file turns key state into Commands; the
// simulation never sees a key, a mouse or a microphone. A voice or network source would be another
// class that fills the same List<Command>: nothing downstream changes.
//
// Keys are read by where they are on the keyboard, not by what is printed on them, so W and S stay
// above each other on every layout.

using System.Collections.Generic;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    /// <summary>The keys that are pressed once and not held.</summary>
    public enum GameKey
    {
        DebugToggle,
        SlowMo,
        BugReport,
        Cancel,
    }

    public static class InputSource
    {
        // Known to Godot as actions, because Godot remembers a press of an action until the next
        // frame. A key that is down and up again between two frames would else be missed.
        private static readonly StringName DebugToggle = Action("game_debug_toggle", Key.F3);
        private static readonly StringName SlowMo = Action("game_slow_mo", Key.F4);
        private static readonly StringName BugReport = Action("game_bug_report", Key.F9);
        private static readonly StringName Cancel = Action("game_cancel", Key.Escape);

        /// <summary>Keys that were down at the last IgnoreHeldKeys and have not been let go since.</summary>
        private static readonly HashSet<Key> Ignored = new HashSet<Key>();

        /// <summary>
        /// Level-based: while a move key is held, emit one "move" Command per tick for player 1
        /// (-1 up, +1 down). Nothing is emitted when idle. Called once per simulation tick.
        /// </summary>
        public static void Poll(List<Command> into)
        {
            Ignored.RemoveWhere(key => !IsDown(key));
            int dir = 0;
            if (Held(Key.W) || Held(Key.Up)) dir -= 1;
            if (Held(Key.S) || Held(Key.Down)) dir += 1;
            if (dir != 0) into.Add(new Command(1, "move", dir));
        }

        /// <summary>
        /// A move key that is down now counts as up until it is let go and pressed again. For when
        /// the keys have been used for something else, such as writing the note of a bug report.
        /// </summary>
        public static void IgnoreHeldKeys()
        {
            foreach (Key key in new[] { Key.W, Key.Up, Key.S, Key.Down }) if (IsDown(key)) Ignored.Add(key);
        }

        /// <summary>True in the one frame in which the key went down.</summary>
        public static bool Pressed(GameKey key)
        {
            switch (key)
            {
                case GameKey.DebugToggle: return Input.IsActionJustPressed(DebugToggle);
                case GameKey.SlowMo: return Input.IsActionJustPressed(SlowMo);
                case GameKey.BugReport: return Input.IsActionJustPressed(BugReport);
                case GameKey.Cancel: return Input.IsActionJustPressed(Cancel);
            }
            return false;
        }

        private static bool Held(Key key)
        {
            return IsDown(key) && !Ignored.Contains(key);
        }

        private static bool IsDown(Key key)
        {
            return Input.IsPhysicalKeyPressed(key);
        }

        private static StringName Action(StringName name, Key key)
        {
            InputMap.AddAction(name);
            using (InputEventKey press = new InputEventKey())
            {
                press.PhysicalKeycode = key;
                InputMap.ActionAddEvent(name, press);
            }
            return name;
        }
    }
}
