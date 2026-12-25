// Controls: C9 (determinism).
// Rule: a view only READS the world. It never calls Step, never mutates sim state, and nothing in
// it may influence a Command except through InputSource.
// Drawn with plain rectangles and Godot's built-in font, so no assets are needed.

using Game.Sim.Pong;
using Godot;

namespace Game.Runtime
{
    public sealed partial class PongView : Node2D
    {
        private static readonly Color FieldColor = new Color(0.05f, 0.05f, 0.08f);
        private static readonly Color LineColor = new Color(0.3f, 0.3f, 0.35f);
        private static readonly Color PaddleColor = new Color(0.9f, 0.9f, 0.95f);
        private static readonly Color BallColor = new Color(1f, 0.8f, 0.2f);

        public SimRunner Runner;

        public override void _Process(double delta)
        {
            QueueRedraw();
        }

        public override void _Draw()
        {
            PongGame pong = Runner == null || Runner.World == null ? null : Runner.World.Sim as PongGame;
            if (pong == null) return;

            // Fit the 160x90 field into the window, letterboxed, units -> pixels.
            Vector2 window = GetViewportRect().Size;
            float scale = Mathf.Min(window.X / PongGame.FieldW, window.Y / PongGame.FieldH);
            Vector2 field = new Vector2(PongGame.FieldW, PongGame.FieldH) * scale;
            Vector2 corner = (window - field) * 0.5f;

            DrawRect(new Rect2(corner, field), FieldColor);
            DrawRect(new Rect2(corner.X + field.X * 0.5f - 1f, corner.Y, 2f, field.Y), LineColor);

            Box(corner, scale, PongGame.Paddle1X, pong.Paddle1Y, PongGame.PaddleHalfW, PongGame.PaddleHalfH, PaddleColor);
            Box(corner, scale, PongGame.Paddle2X, pong.Paddle2Y, PongGame.PaddleHalfW, PongGame.PaddleHalfH, PaddleColor);
            Box(corner, scale, pong.BallX, pong.BallY, PongGame.BallHalf, PongGame.BallHalf, BallColor);

            int size = Mathf.Max(8, (int)(field.Y * 0.08f));
            DrawString(ThemeDB.FallbackFont, corner + new Vector2(0f, size * 1.2f), pong.Score1 + "   " + pong.Score2,
                HorizontalAlignment.Center, field.X, size, Colors.White);
        }

        private void Box(Vector2 corner, float scale, int x, int y, int halfW, int halfH, Color color)
        {
            DrawRect(new Rect2(corner + new Vector2(x - halfW, y - halfH) * scale, new Vector2(halfW, halfH) * 2f * scale), color);
        }
    }
}
