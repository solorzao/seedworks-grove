// The rules of the sketch: a dot runs about and collects three stars before the time is up. The real rules go where HERE stands.
// Whole numbers only, no clock, and no other chance than the Rng that is handed in: so a recorded game plays again the same way.
// 1000 units are one of the picture (960 x 540), 60 ticks are a second. Give nothing a name of Godot's own, such as Tree, Node or Timer.

using System;
using System.Collections.Generic;

namespace Game.Sim
{
    public enum Phase { Waiting, Playing, Over }
    public sealed class Sketch : ISimulation
    {
        public const int U = 1000, RoundTicks = 9 * 60, Things = 3; // HERE: the numbers of the game
        private const int Speed = 5200, Reach = 46;

        // HERE: everything that the rules remember. Only they change it, and each of it also stands in Write.
        public int X, Y, Vx, Vy, Found;
        public readonly int[] ThingX = new int[Things], ThingY = new int[Things];
        public readonly bool[] Taken = new bool[Things];

        public Phase Phase;
        public int PhaseTicks, Played, Points, Best, Rounds; // since the phase began, since the first key; Rounds: those that are over
        public bool Won { get { return Found == Things; } }
        public int Left { get { return RoundTicks - Played; } }

        /// <summary>HERE: how a round begins, the first one and each that follows.</summary>
        public void Start(Rng rng)
        {
            Enter(Phase.Waiting);
            X = 480 * U; Y = 330 * U; Vx = Vy = Found = Points = Played = 0;
            for (int i = 0; i < Things; i++)
            {
                Taken[i] = false; ThingX[i] = (130 + 270 * i + rng.NextInt(160)) * U;
                ThingY[i] = (i == 1 ? rng.NextRange(150, 210) : rng.NextRange(170, 440)) * U;
            }
        }

        public void Step(IReadOnlyList<Command> commands, Rng rng)
        {
            int x = 0, y = 0; bool again = false;
            foreach (Command command in commands) // from InputSource.cs: x, y, act, again, point_x, point_y, click
            {
                if (command.Action == "x") x = Math.Sign(command.Value);
                else if (command.Action == "y") y = Math.Sign(command.Value);
                else if (command.Action == "again") again = true;
            }
            PhaseTicks++;
            if (Phase == Phase.Over && again && PhaseTicks > 40) Start(rng); // not by a key that was still meant for the round
            else if (Phase == Phase.Waiting && (x != 0 || y != 0)) Enter(Phase.Playing); // the first key begins the round
            if (Phase == Phase.Playing) Play(x, y, rng);
        }

        /// <summary>HERE: one tick of the game. What comes by chance comes from rng: rng.NextInt(6) is 0 to 5, NextRange(1, 6) is 1 to 6.</summary>
        private void Play(int x, int y, Rng rng)
        {
            Played++;
            int top = x != 0 && y != 0 ? Speed * 71 / 100 : Speed; // as fast across as straight on
            Vx += (x * top - Vx) / 8; X = Math.Clamp(X + Vx, 40 * U, 920 * U);
            Vy += (y * top - Vy) / 8; Y = Math.Clamp(Y + Vy, 110 * U, 480 * U);
            for (int i = 0; i < Things; i++)
            {
                long dx = (ThingX[i] - X) / U, dy = (ThingY[i] - Y) / U;
                if (!Taken[i] && dx * dx + dy * dy < Reach * Reach) { Taken[i] = true; Found++; Points += 100; }
            }
            if (Won) Points += Left / 6; // the time that is left counts, too
            if (Won || Left == 0) { Best = Math.Max(Best, Points); Rounds++; Enter(Phase.Over); }
        }

        private void Enter(Phase phase) { Phase = phase; PhaseTicks = 0; }
        public string Validate() { return null; }
        public void Write(StateWriter w)
        {
            w.Int("phase", (int)Phase); w.Int("phase_ticks", PhaseTicks); w.Int("played", Played);
            w.Int("points", Points); w.Int("best", Best); w.Int("rounds", Rounds);
            w.Int("x", X); w.Int("y", Y); w.Int("vx", Vx); w.Int("vy", Vy); w.Int("found", Found);
            for (int i = 0; i < Things; i++) { w.Int("thing_x" + i, ThingX[i]); w.Int("thing_y" + i, ThingY[i]); w.Bool("taken" + i, Taken[i]); }
        }
    }
}
