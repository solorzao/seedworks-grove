// Controls: C9 (determinism), C8 (boot smoke via Validate), C21 (replayable).
// Rule: game rules are pure, integer-only code. No floats (fixed-point ints
// instead), no clocks, no engine types, no static mutable state.
//
// Units: 1000 sim units = 1 "pixel" of the 160x90 playfield. Positions and
// velocities are ints; velocities are units per tick (60 ticks per second).
//
// Commands understood: Action "move", Value -1 (up) / 0 / +1 (down).
//   Player 1 is driven by commands. Player 2 follows a small deterministic AI
//   unless a "move" command for player 2 arrives that tick (e.g. a co-op or
//   network partner), in which case the command wins.
//
// Tuning: the five adjustable numbers (the Defaults table below) come in
// through the constructor and never change afterwards. The constructor
// refuses any value outside the range the rules can run with.

using System;
using System.Collections.Generic;

namespace Game.Sim.Pong
{
    public sealed class PongGame : ISimulation
    {
        // ---- fixed-point playfield (units) ----
        public const int FieldW = 160000;
        public const int FieldH = 90000;
        public const int PaddleHalfH = 8000;
        public const int PaddleHalfW = 1000;
        public const int Paddle1X = 6000;
        public const int Paddle2X = FieldW - 6000;
        public const int BallHalf = 1000;

        // The ball may be inside a paddle's hit zone for this many units of travel.
        // A ball faster than this could cross a paddle in one tick without touching it.
        public const int MaxBallSpeed = 2 * (PaddleHalfW + BallHalf);

        // ---- tuning: names and defaults, in name order ----
        // The ONLY place a default is written. Private and never changed after
        // start-up: TuningDefaults() hands out copies.
        private static readonly KeyValuePair<string, int>[] Defaults =
        {
            new KeyValuePair<string, int>("ai_dead_zone", 1500),
            new KeyValuePair<string, int>("ball_max_speed", 2200),
            new KeyValuePair<string, int>("ball_speed_per_hit", 60),
            new KeyValuePair<string, int>("ball_start_speed", 1000),
            new KeyValuePair<string, int>("paddle_speed", 1200),
        };

        /// <summary>The tunable names with their default values, in name order. A fresh copy every call.</summary>
        public static KeyValuePair<string, int>[] TuningDefaults()
        {
            return (KeyValuePair<string, int>[])Defaults.Clone();
        }

        /// <summary>Names of the run counters reported for experiments, in name order.</summary>
        public static readonly string[] CounterNames = { "points", "score1", "score2", "total_hits" };

        private readonly int _paddleSpeed;
        private readonly int _ballStartSpeed;
        private readonly int _ballMaxSpeed;
        private readonly int _ballSpeedPerHit;
        private readonly int _aiDeadZone;

        public PongGame() : this(Tuning.Default)
        {
        }

        public PongGame(Tuning tuning)
        {
            if (tuning == null) tuning = Tuning.Default;
            foreach (KeyValuePair<string, int> kv in tuning.Values)
            {
                if (!IsTunable(kv.Key)) throw new ArgumentException("tuning: unknown value '" + kv.Key + "'");
            }
            _aiDeadZone = ValueOf(tuning, "ai_dead_zone");
            _ballMaxSpeed = ValueOf(tuning, "ball_max_speed");
            _ballSpeedPerHit = ValueOf(tuning, "ball_speed_per_hit");
            _ballStartSpeed = ValueOf(tuning, "ball_start_speed");
            _paddleSpeed = ValueOf(tuning, "paddle_speed");

            // Every value has a lower AND an upper bound, so no sum or product in
            // the rules can leave int range and the ball can never skip a paddle.
            // ball_max_speed is checked before the two ranges that end at it.
            if (_paddleSpeed < 1 || _paddleSpeed > FieldH)
                throw new ArgumentException("tuning: paddle_speed must be from 1 to " + FieldH);
            // A faster ball could cross a paddle in one tick.
            if (_ballMaxSpeed < 1 || _ballMaxSpeed > MaxBallSpeed)
                throw new ArgumentException("tuning: ball_max_speed must be from 1 to " + MaxBallSpeed);
            if (_ballStartSpeed < 1 || _ballStartSpeed > _ballMaxSpeed)
                throw new ArgumentException("tuning: ball_start_speed must be from 1 to ball_max_speed (" + _ballMaxSpeed + ")");
            if (_ballSpeedPerHit < 0 || _ballSpeedPerHit > _ballMaxSpeed)
                throw new ArgumentException("tuning: ball_speed_per_hit must be from 0 to ball_max_speed (" + _ballMaxSpeed + ")");
            if (_aiDeadZone < 0 || _aiDeadZone > FieldH)
                throw new ArgumentException("tuning: ai_dead_zone must be from 0 to " + FieldH);
        }

        // ---- state: everything below must be written in Write() ----
        public int Paddle1Y { get; private set; }
        public int Paddle2Y { get; private set; }
        public int BallX { get; private set; }
        public int BallY { get; private set; }
        public int BallVx { get; private set; }
        public int BallVy { get; private set; }
        public int Score1 { get; private set; }
        public int Score2 { get; private set; }
        public int Hits { get; private set; }

        // ---- run counters: NOT state, never written in Write() ----
        // They summarise a whole run for experiments (how many hits, how many
        // points) and never feed back into the rules, so they cannot change what
        // happens next and must not change the hash.
        private long _totalHits;
        private long _points;

        /// <summary>The run counters, in the order of <see cref="CounterNames"/>.</summary>
        public IEnumerable<KeyValuePair<string, long>> Counters()
        {
            return new[]
            {
                new KeyValuePair<string, long>("points", _points),
                new KeyValuePair<string, long>("score1", Score1),
                new KeyValuePair<string, long>("score2", Score2),
                new KeyValuePair<string, long>("total_hits", _totalHits),
            };
        }

        public void Start(Rng rng)
        {
            Paddle1Y = FieldH / 2;
            Paddle2Y = FieldH / 2;
            Score1 = 0;
            Score2 = 0;
            _totalHits = 0;
            _points = 0;
            Serve(rng);
        }

        public void Step(IReadOnlyList<Command> commands, Rng rng)
        {
            // 1. Interpret commands. Later commands in canonical order override earlier ones.
            int move1 = 0;
            int move2 = 0;
            bool player2Commanded = false;
            for (int i = 0; i < commands.Count; i++)
            {
                Command c = commands[i];
                if (c.Action != "move") continue; // unknown actions are ignored, never fatal
                int dir = Math.Max(-1, Math.Min(1, c.Value));
                if (c.Player == 1)
                {
                    move1 = dir;
                }
                else if (c.Player == 2)
                {
                    move2 = dir;
                    player2Commanded = true;
                }
            }
            if (!player2Commanded) move2 = AiMove();

            // 2. Paddles.
            Paddle1Y = ClampPaddle(Paddle1Y + move1 * _paddleSpeed);
            Paddle2Y = ClampPaddle(Paddle2Y + move2 * _paddleSpeed);

            // 3. Ball.
            BallX += BallVx;
            BallY += BallVy;

            if (BallY - BallHalf <= 0)
            {
                BallY = BallHalf;
                BallVy = Math.Abs(BallVy);
            }
            else if (BallY + BallHalf >= FieldH)
            {
                BallY = FieldH - BallHalf;
                BallVy = -Math.Abs(BallVy);
            }

            int p1Right = Paddle1X + PaddleHalfW;
            int p2Left = Paddle2X - PaddleHalfW;
            if (BallVx < 0 && BallX - BallHalf <= p1Right && BallX + BallHalf >= Paddle1X - PaddleHalfW
                && Math.Abs(BallY - Paddle1Y) <= PaddleHalfH + BallHalf)
            {
                Bounce(Paddle1Y, p1Right + BallHalf, 1);
            }
            else if (BallVx > 0 && BallX + BallHalf >= p2Left && BallX - BallHalf <= Paddle2X + PaddleHalfW
                && Math.Abs(BallY - Paddle2Y) <= PaddleHalfH + BallHalf)
            {
                Bounce(Paddle2Y, p2Left - BallHalf, -1);
            }
            else if (BallX < 0)
            {
                Score2++;
                _points++;
                Serve(rng);
            }
            else if (BallX > FieldW)
            {
                Score1++;
                _points++;
                Serve(rng);
            }
        }

        public void Write(StateWriter w)
        {
            w.Int("pong.p1y", Paddle1Y);
            w.Int("pong.p2y", Paddle2Y);
            w.Int("pong.bx", BallX);
            w.Int("pong.by", BallY);
            w.Int("pong.bvx", BallVx);
            w.Int("pong.bvy", BallVy);
            w.Int("pong.s1", Score1);
            w.Int("pong.s2", Score2);
            w.Int("pong.hits", Hits);
        }

        public string Validate()
        {
            if (BallY < 0 || BallY > FieldH) return "ball left the field vertically: y=" + BallY;
            if (BallX < -_ballMaxSpeed || BallX > FieldW + _ballMaxSpeed) return "ball escaped horizontally: x=" + BallX;
            if (Paddle1Y < PaddleHalfH || Paddle1Y > FieldH - PaddleHalfH) return "paddle 1 out of bounds: " + Paddle1Y;
            if (Paddle2Y < PaddleHalfH || Paddle2Y > FieldH - PaddleHalfH) return "paddle 2 out of bounds: " + Paddle2Y;
            if (BallVx == 0) return "ball has no horizontal velocity";
            if (Score1 < 0 || Score2 < 0) return "negative score";
            return null;
        }

        // The serve direction and angle come from the seeded Rng: this is how
        // different seeds produce different (but reproducible) games.
        private void Serve(Rng rng)
        {
            int dir = rng.NextInt(2) == 0 ? -1 : 1;
            BallX = FieldW / 2;
            BallY = FieldH / 2;
            BallVx = dir * _ballStartSpeed;
            BallVy = rng.NextRange(-600, 600);
            Hits = 0;
        }

        private void Bounce(int paddleY, int newBallX, int newDirection)
        {
            Hits++;
            _totalHits++;
            // In long: Hits grows for as long as a rally lasts, so the product could
            // leave int range. The result is at most _ballMaxSpeed, so it fits an int.
            int speed = (int)Math.Min((long)_ballMaxSpeed, _ballStartSpeed + (long)Hits * _ballSpeedPerHit);
            BallX = newBallX;
            BallVx = newDirection * speed;
            // Hitting off-centre steers the ball. Integer division truncates toward
            // zero in C#, which is well defined and identical everywhere.
            int vy = BallVy + (BallY - paddleY) / 6;
            BallVy = Math.Max(-speed, Math.Min(speed, vy));
        }

        private int AiMove()
        {
            int target = BallVx > 0 ? BallY : FieldH / 2;
            int diff = target - Paddle2Y;
            if (diff > _aiDeadZone) return 1;
            if (diff < -_aiDeadZone) return -1;
            return 0;
        }

        private static bool IsTunable(string name)
        {
            for (int i = 0; i < Defaults.Length; i++)
            {
                if (Defaults[i].Key == name) return true;
            }
            return false;
        }

        /// <summary>The value set in <paramref name="tuning"/>, or the default from the table.</summary>
        private static int ValueOf(Tuning tuning, string name)
        {
            for (int i = 0; i < Defaults.Length; i++)
            {
                if (Defaults[i].Key == name) return tuning.Get(name, Defaults[i].Value);
            }
            throw new InvalidOperationException("no default for tuning value '" + name + "'");
        }

        private static int ClampPaddle(int y)
        {
            return Math.Max(PaddleHalfH, Math.Min(FieldH - PaddleHalfH, y));
        }
    }
}
