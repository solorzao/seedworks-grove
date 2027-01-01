// Controls: C9 (determinism), C21 (bug-to-regression).
// Rule: devices live ONLY here, at the edge. This file turns keys, the mouse and a gamepad into Commands; the
// simulation never sees any of them. A voice or network source would be another class that fills the same
// List<Command>: nothing downstream changes.
//
// Most games need not change a line: see at Poll what the rules are told. One more key: a line in Poll with Held(Key.X) or Once(Key.X),
// and one in Buttons, so that the gamepad has it too.
//
// Keys are read by where they are on the keyboard, not by what is printed on them, so W and S stay
// above each other on every layout. M alone goes by its letter, for the screen names it so.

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
        Numbers,
    }

    public static class InputSource
    {
        // Known to Godot as actions, because Godot remembers a press of an action until the next
        // frame. A key that is down and up again between two frames would else be missed.
        private static readonly StringName DebugToggle = Action("game_debug_toggle", Key.F3);
        private static readonly StringName SlowMo = Action("game_slow_mo", Key.F4);
        private static readonly StringName BugReport = Action("game_bug_report", Key.F9);
        private static readonly StringName Cancel = Action("game_cancel", Key.Escape);
        private static readonly StringName Numbers = Action("game_numbers", Key.F1);

        /// <summary>A button of a gamepad is as good as these keys. The left stick is the arrow keys, too.</summary>
        private static readonly Dictionary<JoyButton, Key[]> Buttons = new Dictionary<JoyButton, Key[]>
        {
            { JoyButton.DpadLeft, new[] { Key.Left } },
            { JoyButton.DpadRight, new[] { Key.Right } },
            { JoyButton.DpadUp, new[] { Key.Up } },
            { JoyButton.DpadDown, new[] { Key.Down } },
            { JoyButton.A, new[] { Key.Space, Key.Enter } }, // the lower one
            { JoyButton.X, new[] { Key.Space } },
            { JoyButton.Y, new[] { Key.Space } },
            { JoyButton.B, new[] { Key.Backspace, Key.Space } }, // it goes back in the pause
            { JoyButton.Start, new[] { Key.Escape } },
            { JoyButton.Back, new[] { Key.M } },
            { JoyButton.LeftShoulder, new[] { Key.J } }, // the journal, in a game that has one
            { JoyButton.RightShoulder, new[] { Key.J } },
        };

        /// <summary>The picture that "point_x" and "point_y" count in, as large as it fits into the window.</summary>
        private static readonly Vector2 Picture = new Vector2(960f, 540f);

        /// <summary>What is down on the gamepads: which one, which part of it, and the key that it stands for.</summary>
        private static readonly HashSet<(int Pad, int Part, Key Key)> Pads = new HashSet<(int Pad, int Part, Key Key)>();

        /// <summary>Keys that were down at the last IgnoreHeldKeys and have not been let go since.</summary>
        private static readonly HashSet<Key> Ignored = new HashSet<Key>();

        /// <summary>Keys and clicks that came since the last tick. One that is down and up again between two of them counts, too.</summary>
        private static readonly HashSet<Key> Came = new HashSet<Key>();
        private static readonly Vector2I Nowhere = new Vector2I(-1, -1);
        private static bool _clicked, _down, _mouse;
        private static Vector2I _point = Nowhere;
        private static int _pad = -1; // the gamepad that was heard last

        /// <summary>What the picture offers just now: an answer, the sign of the journal, the corner of a page. A click into the box gives the command, and so does
        /// the key; over is the command for a mouse that only comes there. The view says it in each frame in which it is there, and no game without it has it.</summary>
        internal static void Offer(string command, int value, Rect2 box, Key key = Key.None, string over = "")
        {
            ulong now = Engine.GetProcessFrames();
            if (_offered != now) Offered.Clear();
            _offered = now;
            Offered.Add((command, value, box, key, over));
        }

        /// <summary>Does this key belong to something that is offered now?</summary>
        internal static bool Offers(Key key)
        {
            if (Engine.GetProcessFrames() <= _offered + 1) foreach ((string, int, Rect2, Key Key, string) one in Offered) if (one.Key == key) return true;
            return false;
        }

        private static readonly List<(string Command, int Value, Rect2 Box, Key Key, string Over)> Offered = new List<(string, int, Rect2, Key, string)>();
        private static ulong _offered;

        private static void Take(List<Command> into, Vector2I was)
        {
            if (Engine.GetProcessFrames() > _offered + 1) return; // it is gone from the picture
            bool taken = false;
            foreach ((string command, int value, Rect2 box, Key key, string over) in Offered)
            {
                bool there = _mouse && box.HasPoint(_point), number = key >= Key.Key1 && key <= Key.Key9 && Once(Key.Kp1 + (key - Key.Key1));
                if (!taken && (there && _clicked || key != Key.None && Once(key) || number)) { into.Add(new Command(1, command, value)); taken = true; }
                else if (there && over != "" && _point != was) into.Add(new Command(1, over, value));
            }
        }

        /// <summary>
        /// Called once per simulation tick, for player 1. In every tick in which they are held: "x" and "y" (-1 or 1; arrow keys and
        /// W A S D) and "act" (1; Space). Once for each press: "again" (1; Space or Enter) and "click" (1; the left button of the mouse,
        /// and 0 when it is let go). When the mouse has moved: "point_x" and "point_y", in units of the picture (960 x 540).
        /// Nothing when idle, and the rules pass over what they do not know.
        /// </summary>
        public static void Poll(List<Command> into)
        {
            Ignored.RemoveWhere(key => !IsDown(key));
            int x = (Held(Key.D) || Held(Key.Right) ? 1 : 0) - (Held(Key.A) || Held(Key.Left) ? 1 : 0);
            int y = (Held(Key.S) || Held(Key.Down) ? 1 : 0) - (Held(Key.W) || Held(Key.Up) ? 1 : 0);
            if (x != 0) into.Add(new Command(1, "x", x));
            if (y != 0) into.Add(new Command(1, "y", y));
            if (y != 0) into.Add(new Command(1, "move", y)); // the word that Pong has for "y": this line goes when Pong goes
            if (Held(Key.Space)) into.Add(new Command(1, "act", 1));
            if (Once(Key.Space) || Once(Key.Enter) || Once(Key.KpEnter)) into.Add(new Command(1, "again", 1));
            Vector2I was = _point;
            if (_mouse) Point(into);
            Take(into, was);
            _clicked = false;
            Came.Clear();
        }

        private static void Point(List<Command> into)
        {
            Window window = ((SceneTree)Engine.GetMainLoop()).Root;
            Vector2 size = window.GetVisibleRect().Size;
            float scale = Mathf.Max(0.001f, Mathf.Min(size.X / Picture.X, size.Y / Picture.Y));
            Vector2I point = (Vector2I)((window.GetMousePosition() - (size - Picture * scale) * 0.5f) / scale).Round();
            if (point.X != _point.X) into.Add(new Command(1, "point_x", point.X));
            if (point.Y != _point.Y) into.Add(new Command(1, "point_y", point.Y));
            _point = point;
            if (_clicked) into.Add(new Command(1, "click", 1));
            else if (_down && !Input.IsMouseButtonPressed(MouseButton.Left)) into.Add(new Command(1, "click", 0));
            _down = _clicked || _down && Input.IsMouseButtonPressed(MouseButton.Left);
        }

        /// <summary>Every event as it comes, from Frame.cs. Returns the key that went down with it, also for a gamepad, or Key.None.</summary>
        public static Key Hear(InputEvent what)
        {
            switch (what)
            {
                case InputEventKey key when key.Pressed && !key.Echo:
                    Came.Add(key.PhysicalKeycode);
                    bool letter = key.Keycode > Key.None && key.Keycode < (Key)128; // else the keyboard has other letters, and the place counts
                    return key.Keycode == Key.M || letter && key.PhysicalKeycode == Key.M ? key.Keycode : key.PhysicalKeycode;
                case InputEventMouseMotion:
                    _mouse = true;
                    return Key.None;
                case InputEventMouseButton button when button.Pressed && button.ButtonIndex == MouseButton.Left:
                    _mouse = _clicked = true;
                    return Key.None;
                case InputEventJoypadButton button when Buttons.TryGetValue(button.ButtonIndex, out Key[] keys):
                    Key first = Key.None;
                    foreach (Key one in keys) if (OnPad(button.Device, (int)button.ButtonIndex, one, button.Pressed) && first == Key.None) first = one;
                    return first;
                case InputEventJoypadMotion stick when stick.Axis == JoyAxis.LeftX || stick.Axis == JoyAxis.LeftY:
                    bool wide = stick.Axis == JoyAxis.LeftX;
                    Key less = wide ? Key.Left : Key.Up, more = wide ? Key.Right : Key.Down;
                    bool there = Leans(stick, less, -stick.AxisValue), here = Leans(stick, more, stick.AxisValue); // both: one of them may have to be let go
                    return there ? less : here ? more : Key.None;
            }
            return Key.None;
        }

        /// <summary>A stick that leans a little less than it has to for a press still holds the key, so that none trembles.</summary>
        private static bool Leans(InputEventJoypadMotion stick, Key key, float far)
        {
            int part = -1 - (int)stick.Axis;
            return OnPad(stick.Device, part, key, far > (Pads.Contains((stick.Device, part, key)) ? 0.35f : 0.5f));
        }

        private static bool OnPad(int pad, int part, Key key, bool down)
        {
            if (!down) Pads.Remove((pad, part, key));
            if (!down || !Pads.Add((pad, part, key))) return false;
            Came.Add(key);
            _pad = pad;
            return true;
        }

        /// <summary>A gamepad is gone, and nobody will let go of its buttons any more. Returns whether it was the one that played.</summary>
        public static bool Lose(int pad)
        {
            Pads.RemoveWhere(held => held.Pad == pad);
            return pad == _pad;
        }

        /// <summary>A game that begins anew, or goes on from a recording, has not been told where the mouse is. down: the last that it has heard of
        /// its button is that it went down.</summary>
        public static void Forget(bool down = false)
        {
            _point = Nowhere;
            _down |= down;
        }

        /// <summary>As at the start of the program: nothing has been pressed, and the mouse has not moved. For the tests, which play many games in one.</summary>
        public static void Anew()
        {
            Ignored.Clear();
            Came.Clear();
            Pads.Clear();
            Offered.Clear();
            _clicked = _down = _mouse = false;
            _point = Nowhere;
            _pad = -1;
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
                case GameKey.Numbers: return Input.IsActionJustPressed(Numbers);
            }
            return false;
        }

        /// <summary>In Poll: this key went down since the last tick.</summary>
        private static bool Once(Key key)
        {
            return Came.Contains(key);
        }

        /// <summary>In Poll: this key is down, or was for a moment since the last tick.</summary>
        private static bool Held(Key key)
        {
            return IsDown(key) && !Ignored.Contains(key) || Came.Contains(key);
        }

        private static bool IsDown(Key key)
        {
            if (Input.IsPhysicalKeyPressed(key)) return true;
            foreach ((int Pad, int Part, Key Key) held in Pads) if (held.Key == key) return true;
            return false;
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
