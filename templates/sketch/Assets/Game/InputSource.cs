// Controls: C9 (determinism), C21 (bug-to-regression).
// Rule: devices live ONLY here, at the edge. This file turns key state into Commands; the
// simulation never sees a key, a mouse or a microphone. A voice or network source would be another
// class that fills the same List<Command>: nothing downstream changes.
//
// Keys are read by where they are on the keyboard, not by what is printed on them, so W and S stay
// above each other on every layout.

using System;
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

        /// <summary>Keys and clicks that came since the last tick. One that is down and up again between two of them counts, too.</summary>
        private static readonly HashSet<Key> Came = new HashSet<Key>();
        private static bool _clicked, _down;
        private static Vector2I _point = new Vector2I(-1, -1);

        /// <summary>
        /// Called once per simulation tick, for player 1. In every tick in which they are held: "x" and "y" (-1 or 1; arrow keys and
        /// W A S D) and "act" (1; Space). Once for each press: "again" (1; Space or Enter) and "click" (1; the left button of the mouse,
        /// and 0 when it is let go). When the mouse has moved: "point_x" and "point_y", in units of the picture (960 x 540).
        /// </summary>
        public static void Poll(List<Command> into)
        {
            Ignored.RemoveWhere(key => !IsDown(key));
            int x = (Held(Key.D) || Held(Key.Right) ? 1 : 0) - (Held(Key.A) || Held(Key.Left) ? 1 : 0);
            int y = (Held(Key.S) || Held(Key.Down) ? 1 : 0) - (Held(Key.W) || Held(Key.Up) ? 1 : 0);
            if (x != 0) into.Add(new Command(1, "x", x));
            if (y != 0) into.Add(new Command(1, "y", y));
            if (Held(Key.Space)) into.Add(new Command(1, "act", 1));
            if (Came.Contains(Key.Space) || Came.Contains(Key.Enter) || Came.Contains(Key.KpEnter)) into.Add(new Command(1, "again", 1));

            Window window = ((SceneTree)Engine.GetMainLoop()).Root;
            Vector2 size = window.GetVisibleRect().Size, picture = new Vector2(960f, 540f);
            float scale = Mathf.Max(0.001f, Mathf.Min(size.X / picture.X, size.Y / picture.Y));
            Vector2I point = (Vector2I)((window.GetMousePosition() - (size - picture * scale) * 0.5f) / scale).Round();
            if (point.X != _point.X) into.Add(new Command(1, "point_x", point.X));
            if (point.Y != _point.Y) into.Add(new Command(1, "point_y", point.Y));
            _point = point;
            if (_clicked) into.Add(new Command(1, "click", 1));
            else if (_down && !Input.IsMouseButtonPressed(MouseButton.Left)) into.Add(new Command(1, "click", 0));
            _down = _clicked || _down && Input.IsMouseButtonPressed(MouseButton.Left);
            _clicked = false;
            Came.Clear();
        }

        /// <summary>Every key and click as it comes, from Kit/Stage.cs.</summary>
        public static void Hear(InputEvent what)
        {
            if (what is InputEventKey key && key.Pressed && !key.Echo) Came.Add(key.PhysicalKeycode);
            if (what is InputEventMouseButton button && button.Pressed && button.ButtonIndex == MouseButton.Left) _clicked = true;
        }

        /// <summary>
        /// A key that is down now counts as up until it is let go and pressed again. For when the
        /// keys have been used for something else, such as writing the note of a bug report.
        /// </summary>
        public static void IgnoreHeldKeys()
        {
            foreach (Key key in Enum.GetValues<Key>()) if (IsDown(key)) Ignored.Add(key);
            Came.Clear();
            _clicked = false;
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
            return IsDown(key) && !Ignored.Contains(key) || Came.Contains(key);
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
