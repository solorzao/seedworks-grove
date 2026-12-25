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
    public static class InputSource
    {
        /// <summary>
        /// Level-based: while a move key is held, emit one "move" Command per tick for player 1
        /// (-1 up, +1 down). Nothing is emitted when idle. Called once per simulation tick.
        /// </summary>
        public static void Poll(List<Command> into)
        {
            int dir = 0;
            if (Held(Key.W) || Held(Key.Up)) dir -= 1;
            if (Held(Key.S) || Held(Key.Down)) dir += 1;
            if (dir != 0) into.Add(new Command(1, "move", dir));
        }

        private static bool Held(Key key)
        {
            return Input.IsPhysicalKeyPressed(key);
        }
    }
}
