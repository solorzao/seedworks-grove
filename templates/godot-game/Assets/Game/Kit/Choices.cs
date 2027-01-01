// What one can answer when somebody asks (Assets/Sim/Talk.cs): the boards below that of the talk. Words.Talk(g.Talk) in Write draws both.
// They stand right below the board; where two talk in front of the camera, and in three dimensions, at the foot of the picture, and the faces stay free.

using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Words
    {
        private const float One = 40f, Next = 46f; // how high one of them is, and how far below it the next one is
        private readonly StyleBoxFlat _answer = new StyleBoxFlat { AntiAliasing = true, ShadowSize = 7, ShadowOffset = new Vector2(0f, 3f), CornerDetail = 12 };
        private bool _asks;                // somebody waits for an answer now
        private float _top, _foot, _wide;  // of the board of the talk; and how wide the answers are
        private int _open, _last = -9, _many;
        private string _about = "";
        private bool? _deep;

        /// <summary>Somebody talks in this tick.</summary>
        internal bool Talks { get { return Tick - _told <= 1; } }

        /// <summary>So many units below the middle of the picture the faces are while two talk: in the middle of what the boards leave free.</summary>
        internal float Below { get { return Tick - _last <= 2 ? (186f + Stage.H - 8f - Next * _many) * 0.5f - Stage.H * 0.5f : 65f; } }

        /// <summary>All that is said now, and the answers when one is asked: in Write, in every frame. It goes away by itself when nobody talks. y: as above.</summary>
        public void Talk(Game.Sim.Talk talk, float y = 24f)
        {
            _asks = talk.Asks > 0;
            Talk(talk.Who, talk.Says, talk.Letters, y, talk.How);
            if (_asks) Answers(talk.Choices, talk.Mark, talk.Says);
            _asks = false;
        }

        private void Answers(IReadOnlyList<Game.Sim.Talk.Choice> all, int mark, string about)
        {
            using Art.Aloud stays = new Art.Aloud(Screen);
            if (Tick - _last > 2 || about != _about)
            {
                (_open, _about, _wide) = (Tick, about, 360f);
                foreach (Game.Sim.Talk.Choice one in all) _wide = Mathf.Min(792f, Mathf.Max(_wide, Wide(one.Says, 21f) + 92f));
            }
            (_last, _many) = (Tick, all.Count);
            _deep ??= HasSpace();
            float high = Next * all.Count - (Next - One), top = _foot + 12f;
            if (_top > Stage.H * 0.5f) top = _top - 12f - high;
            else if (Above >= Tick - 1 || _deep == true) top = Stage.H - 14f - high;
            Vector2 at = Aside(-3, new Rect2(480f - _wide * 0.5f, top, _wide, high)) + new Vector2(480f - _wide * 0.5f, top);
            for (int i = 0; i < all.Count; i++)
            {
                float show = Ease.Out((Tick - _open - 4f * i) / 14f);
                if (show <= 0f) continue;
                bool here = i == mark;
                Rect2 box = new Rect2(at.X, at.Y + Next * i + 12f * (1f - show), _wide, One);
                InputSource.Offer("choose", i + 1, box, Key.Key1 + i, "over");
                _answer.BgColor = new Color(here ? Board.Lerp(Gold, 0.13f) : Board, show);
                _answer.BorderColor = new Color(Gold, show);
                _answer.ShadowColor = new Color(Shade, 0.2f * show);
                _answer.SetBorderWidthAll(here ? 3 : 0);
                _answer.SetCornerRadiusAll(20);
                Screen.Place(Vector2.Zero);
                _on.DrawStyleBox(_answer, here ? box.Grow(2f) : box);
                Vector2 disc = new Vector2(box.Position.X + 25f, box.GetCenter().Y);
                _on.DrawCircle(disc, 12f, here ? new Color(Gold, show) : new Color(Ink, 0.14f * show), antialiased: true);
                Color number = !here ? new Color(Ink, 0.85f) : Mathf.Abs(Gold.Luminance - Board.Luminance) > 0.3f ? new Color(Board, 1f) : Ink;
                Say((i + 1).ToString(), disc.X, disc.Y + 5.5f, 16f, new Color(number, number.A * show), 0.5f, false);
                string says = all[i].Says;
                float size = Mathf.Min(21f, 21f * (_wide - 72f) / Mathf.Max(1f, Wide(says, 21f)));
                Say(says, box.Position.X + 48f, box.GetCenter().Y + 7.5f, size, new Color(Ink, (says.StartsWith('(') ? 0.72f : 1f) * show), 0f, false);
            }
        }

        private bool HasSpace()
        {
            foreach (Node one in _its.GetChildren()) if (one is Space) return true;
            return false;
        }
    }
}
