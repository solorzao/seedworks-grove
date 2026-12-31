// Controls: C9 (determinism).
// Rule: a view only READS the world. It never calls Step, never mutates sim state, and nothing in
// it may influence a Command except through InputSource.
// It shows how a view draws: the ball and the paddles are pictures of Assets/Art (see Art.cs), lines and words are Godot's own.
// All places are in units of the draft, here the 160 x 90 of the field. The rules count 1000 for each of them.

using Game.Sim.Pong;
using Godot;

namespace Game.Runtime
{
    public sealed partial class PongView : Node2D
    {
        private static readonly Color FieldColor = new Color("17263f");
        private static readonly Color LineColor = new Color("3d5578");
        private static readonly Color WordColor = new Color("f4ead6");
        private static readonly Vector2 Field = new Vector2(PongGame.FieldW, PongGame.FieldH) / Unit;
        private const float Unit = 1000f;

        public SimRunner Runner;

        private Art _art;

        public override void _Ready()
        {
            _art = new Art(this);
        }

        public override void _Process(double delta)
        {
            QueueRedraw();
        }

        public override void _Draw()
        {
            PongGame pong = Runner == null || Runner.World == null ? null : Runner.World.Sim as PongGame;
            if (pong == null) return;

            _art.Begin(Field);
            DrawRect(new Rect2(Vector2.Zero, Field), FieldColor);
            for (float y = 3f; y < Field.Y; y += 7f) DrawLine(new Vector2(Field.X * 0.5f, y), new Vector2(Field.X * 0.5f, y + 4f), LineColor, 0.5f);

            _art.Write(pong.Score1.ToString(), new Vector2(Field.X * 0.5f - 6f, 11f), 9, WordColor, HorizontalAlignment.Right);
            _art.Write(pong.Score2.ToString(), new Vector2(Field.X * 0.5f + 6f, 11f), 9, WordColor);

            _art.Draw("paddle", new Vector2(PongGame.Paddle1X, pong.Paddle1Y) / Unit);
            _art.Draw("paddle", new Vector2(PongGame.Paddle2X, pong.Paddle2Y) / Unit, 0f, new Vector2(-1f, 1f)); // the same, seen in a mirror
            // The ball rolls and the game does not know it: how far it has turned comes from where it is.
            _art.Draw("ball", new Vector2(pong.BallX, pong.BallY) / Unit, pong.BallX / Unit * 0.3f);
        }
    }
}
