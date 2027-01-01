// Controls: C9 (determinism).
// Rule: a view only READS the world. It never calls Step, never mutates sim state, and nothing in
// it may influence a Command except through InputSource.
// It shows how a view stands on Kit/Stage.cs, whose head names all helpers: the ball and the paddles are pictures of Assets/Art (see Art.cs), and a
// sound is played when the rules have gone on and something is different. Places are in units of the picture, 960 x 540: six for each of the field's 160 x 90.

using Game.Sim.Pong;
using Godot;

namespace Game.Runtime
{
    public sealed partial class PongView : Stage
    {
        private static readonly Color FieldColor = new Color("17263f");
        private static readonly Color LineColor = new Color("3d5578");
        private static readonly Color WordColor = new Color("f4ead6");
        private static readonly Color BallColor = new Color("ffb84d");
        private static readonly float[] Paddle = Waves.Knock(330f), Wall = Waves.Knock(210f, 0.12f), Point = Waves.Chime(659f);
        private static readonly Tune Song = new Tune(Mood.Calm, 1);
        private const float Six = 6f, Unit = PongGame.FieldW / W;

        private PongGame _pong;
        private int _hits, _points, _way;

        protected override void Begin()
        {
            Sounds.Sing(Song, 0.35f);
            Frame.Wear(FieldColor, WordColor, BallColor); // the pause, in the game's own colours
        }

        protected override void Live()
        {
            _pong = Runner.World.Sim as PongGame;
            if (_pong == null) return;
            int points = _pong.Score1 + _pong.Score2, way = Mathf.Sign(_pong.BallVy);
            if (points > _points) Sounds.Play(Point);
            else if (_pong.Hits > _hits) Sounds.Play(Paddle, 1f + 0.02f * Mathf.Min(_pong.Hits, 12));
            else if (way == -_way && way != 0) Sounds.Play(Wall, 1f, 0.3f);
            _points = points; _hits = _pong.Hits; _way = way;
        }

        protected override void Paint()
        {
            if (_pong == null) return;
            DrawRect(new Rect2(0f, 0f, W, H), FieldColor);
            for (float y = 18f; y < H; y += 42f) DrawLine(new Vector2(W * 0.5f, y), new Vector2(W * 0.5f, y + 24f), LineColor, 3f);

            Art.Write(_pong.Score1.ToString(), new Vector2(W * 0.5f - 36f, 66f), 54, WordColor, HorizontalAlignment.Right);
            Art.Write(_pong.Score2.ToString(), new Vector2(W * 0.5f + 36f, 66f), 54, WordColor);

            Art.Draw("paddle", new Vector2(PongGame.Paddle1X, _pong.Paddle1Y) / Unit, 0f, new Vector2(Six, Six));
            Art.Draw("paddle", new Vector2(PongGame.Paddle2X, _pong.Paddle2Y) / Unit, 0f, new Vector2(-Six, Six)); // the same, seen in a mirror
            // The ball rolls and the game does not know it: how far it has turned comes from where it is.
            Art.Draw("ball", new Vector2(_pong.BallX, _pong.BallY) / Unit, _pong.BallX / 1000f * 0.3f, new Vector2(Six, Six));
        }

        protected override void Write() { }
    }
}
