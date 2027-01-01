// The journal as a book of this world: paper, the letters of the game, a small drawing beside each entry, pages that turn, a map. The rules write it
// (Assets/Sim/Journal.cs). In the view one line, last in Write:      Book.Show(g.Journal);
//   in Begin, in a game with a land, for the map:                    Book.Land(Isle.Island, Isle.Wood, Isle.Village);     the same lists as the walker and Strew have
//   in Begin, a name on that map, in metres:                         Book.Name("The Seal Rocks", -60, 140);
// Beside an entry stands Art/hanne.svg, talk-hanne.svg or what the rules named, and else a small sign in ink. A place of a game with several has
// map-the-frozen-lake.svg on the map, when there is one, and else a small drawing that its name asks for. Book.Titles and Book.Hint are its own words.
// Its paper, its ink and its cover come from Words.Board, Ink and Gold. At the top right of the picture lies a small book for J and the mouse (Book.Corner).

using System.Collections.Generic;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed class Book
    {
        /// <summary>What stands above the pages, and below the book.</summary>
        public string[] Titles = { "What I want to do", "What I know", "Whom I have met", "What I have said", "Where I have been" };
        public string Hint = "Left and right: turn the page        J: close", Nothing = "Nothing yet", When = "Day {0}, {1}";
        /// <summary>In a town where everybody has a day of their own (Journal.Finds): where whom one has met is now, and who waits for something.</summary>
        public string Now = "Now {0}", Waits = "{0} is {1}";
        /// <summary>Where the small book lies.</summary>
        public Vector2 Corner = new Vector2(918f, 42f);

        /// <summary>How much of the numbers and hints of the game it leaves to be seen.</summary>
        internal float Leaves { get; private set; } = 1f;

        private const float Left = 84f, Top = 32f, Wide = 396f, High = 464f, Middle = 480f; // of a page, and where both meet
        private const int Opens = 16, Turns = 26, Tells = 210; // ticks

        private readonly Stage _stage;
        private readonly Ink _ink;
        private readonly List<(string, float, float)> _names = new List<(string, float, float)>();
        private readonly StyleBoxFlat _box = new StyleBoxFlat { AntiAliasing = true, CornerDetail = 10 };
        private Land _land;
        private Spots[] _standing = System.Array.Empty<Spots>();
        private Chart _chart;
        private ImageTexture _page;
        private Journal _journal;
        private bool _open;
        private int _since = -99, _at, _was, _turned = -99, _count, _told = -999;
        private string _tells = "";
        private bool _ticks;
        private Color _cover;

        internal Book(Stage stage) { _stage = stage; _ink = new Ink(stage.Words, stage); }

        /// <summary>In Begin: the land of the map, and what stands on it. Nothing is painted before somebody opens the map.</summary>
        public void Land(Land land, params Spots[] standing) { _land = land; _standing = standing; }

        /// <summary>In Begin: what this place is called on the map, in metres.</summary>
        public void Name(string name, float x, float z) { _names.Add((name, x, z)); }

        /// <summary>Last in Write, in every frame.</summary>
        public void Show(Journal journal)
        {
            int tick = _stage.Tick;
            if (journal != _journal) // a game that has begun anew
            {
                (_journal, _open, _at, _count, _told, _chart) = (journal, journal.Open, journal.Page, Entries(journal, out _), -999, null);
                _since = tick - Opens;
            }
            Colours();
            if (journal.Open != _open)
            {
                (_open, _since) = (journal.Open, tick);
                if (_open) (_at, _turned) = (journal.Page, -99);
            }
            if (journal.Page != _at) (_was, _at, _turned) = (_at, journal.Page, tick);
            float part = Mathf.Clamp((tick - _since) / (float)Opens, 0f, 1f), show = _open ? Ease.Out(part) : 1f - Ease.Out(part);
            Leaves = 1f - show;
            if (!_open) Small(journal, tick);
            if (show > 0.01f) Lies(journal, tick, show);
        }

        private void Colours()
        {
            Color board = new Color(_stage.Words.Board, 1f), ink = new Color(_stage.Words.Ink, 1f), gold = _stage.Words.Gold;
            bool light = board.Luminance > 0.5f;
            _ink.Paper = light ? board.Lerp(new Color("f4e9cf"), 0.35f) : new Color("f4e9cf").Lerp(gold, 0.06f);
            _ink.Dark = light ? ink : new Color("3b2d26").Lerp(board, 0.35f);
            _ink.Gold = gold.Luminance > 0.25f ? gold : Ink.Ochre;
            _cover = light ? ink.Lerp(new Color("6b3f2c"), 0.6f) : board.Lerp(new Color("5a3326"), 0.35f);
        }

        // ------------------------------------------------------------ the small one in the corner
        private static int Entries(Journal journal, out Journal.Entry last)
        {
            int all = 0;
            last = null;
            foreach (Journal.Entry one in journal.All)
            {
                if (one.Chapter == Chapter.Said) continue;
                all += one.Done ? 2 : 1;
                if (!one.Seen) last = one;
            }
            return all;
        }

        private void Small(Journal journal, int tick)
        {
            int count = Entries(journal, out Journal.Entry last);
            if (count != _count)
            {
                if (count > _count && last != null && !Ease.Ago)
                {
                    foreach (Journal.Entry one in journal.All) if (!one.Seen && one.Done && one.Chapter == Chapter.Wants && !last.Done && _count + 1 == count) last = one; // ticked off just now
                    (_told, _tells, _ticks) = (tick, last.Words == "" ? last.Who : last.Words, last.Done);
                }
                _count = count;
            }
            float show = _ink.Art.Loud * (1f - _stage.Words.Named);
            if (_stage.Words.Talks || show <= 0.01f) { if (_stage.Words.Talks && tick - _told < 30) _told = tick; return; } // it is told when the talk is over
            int since = tick - _told;
            float jump = since < 30 ? 0.25f * Mathf.Sin(since / 30f * Mathf.Pi) : 0f, tells = since >= Tells ? 0f : Mathf.Min(Ease.Out(since / 16f), Ease.Out((Tells - since) / 16f));
            (_ink.Show, _ink.Off) = (show, Vector2.Zero);
            if (tells > 0f)
            {
                float size = Mathf.Min(17f, 17f * 440f / Words.Wide(_tells, 17f)), wide = Words.Wide(_tells, size) + 60f;
                _ink.Show = show * tells;
                Rounded(new Rect2(Corner.X - 30f - wide + 20f * (1f - tells), Corner.Y - 17f, wide, 34f), 8f, _ink.Paper, 6);
                if (_ticks) { _ink.At(Corner.X - 12f - wide + 20f * (1f - tells), Corner.Y); _ink.Pen(Ink.Red, 2.6f, -5f, 0f, -1f, 5f, 8f, -7f); }
                else { _ink.At(Corner.X - 12f - wide + 20f * (1f - tells), Corner.Y); _ink.Dot(0f, 0f, 3.6f, Ink.Red); }
                _ink.Say(_tells, Corner.X + 8f - wide + 20f * (1f - tells), Corner.Y + 6f, size, _ink.Dark);
                _ink.Show = show;
            }
            _ink.At(Corner.X, Corner.Y, 1f + jump, -0.06f - 0.3f * jump);
            Box(new Rect2(-17f, -21f, 35f, 42f), 5f, _cover, 5);
            Box(new Rect2(-12f, -18f, 28f, 37f), 3f, _ink.Paper, 0);
            Box(new Rect2(-17f, -21f, 31f, 41f), 5f, _cover.Lightened(0.06f), 0);
            _ink.Pen(new Color(_ink.Gold, 0.9f), 1.4f, -11f, -21f, -11f, 20f);
            _ink.Ring(1.5f, -1f, 9f, new Color(_ink.Gold, 0.9f), 1.3f);
            _ink.Say("J", Corner.X + 1.5f, Corner.Y + 4f, 15f, _ink.Gold, 0.5f);
            if (journal.New > 0)
            {
                _ink.At(Corner.X + 15f, Corner.Y - 18f, 1f + 0.08f * Mathf.Sin(tick * 0.09f));
                _ink.Dot(0f, 0f, 8f, _ink.Paper); _ink.Dot(0f, 0f, 6.4f, Ink.Red);
            }
            InputSource.Offer("journal", 1, new Rect2(Corner - new Vector2(22f, 25f), new Vector2(46f, 50f)), Key.J);
        }

        private void Rounded(Rect2 box, float round, Color color, int shadow) { _ink.At(0f, 0f); Box(box, round, color, shadow); }

        private void Box(Rect2 box, float round, Color color, int shadow)
        {
            _box.BgColor = _ink.Faint(color);
            _box.ShadowSize = shadow;
            _box.ShadowOffset = new Vector2(0f, shadow * 0.4f);
            _box.ShadowColor = new Color(0f, 0f, 0f, 0.22f * _ink.Show);
            _box.SetCornerRadiusAll((int)round);
            _ink.On.DrawStyleBox(_box, box);
        }

        // ------------------------------------------------------------ the large one
        private void Lies(Journal journal, int tick, float show)
        {
            using Art.Aloud stays = new Art.Aloud(_ink.Art);
            (_ink.Show, _ink.Off) = (show, Vector2.Zero);
            _ink.Art.Place(Vector2.Zero);
            _ink.On.DrawRect(_ink.Art.Window, new Color(_ink.Dark.Darkened(0.55f), 0.58f * show));
            _ink.Off = new Vector2(0f, 46f * (1f - show));
            Tabs(journal);
            Rounded(new Rect2(Left - 13f, Top - 10f, 2f * Wide + 26f, High + 20f), 13f, _cover, 18);
            _ink.At(0f, 0f);
            _ink.Pen(new Color(_ink.Gold, 0.5f), 1.2f, Left - 7f, Top - 4f, Left + 2f * Wide + 7f, Top - 4f, Left + 2f * Wide + 7f, Top + High + 4f, Left - 7f, Top + High + 4f, Left - 7f, Top - 4f);
            for (int i = 3; i > 0; i--) Rounded(new Rect2(Left - 1.6f * i, Top + 0.8f * i, 2f * Wide + 3.2f * i, High), 7f, _ink.Paper.Darkened(0.05f + 0.06f * (i % 2)), 0); // the pages below

            float turn = Mathf.Clamp((tick - _turned) / (float)Turns, 0f, 1f);
            bool on = _at > _was, turns = turn < 1f && _open;
            turn = Mathf.SmoothStep(0f, 1f, turn);
            Paper(-1f, 1f); Paper(1f, 1f);
            int left = turns && on ? _was : _at, right = turns && !on ? _was : _at; // what lies under the page that turns
            if (left == right) Spread(journal, left, tick);
            else { if (!IsMap(journal, left)) Write(journal, left * 2, tick); if (!IsMap(journal, right)) Write(journal, right * 2 + 1, tick); }
            Fold();
            if (turns) Leaf(on ? turn : 1f - turn);

            if (_open && !turns)
            {
                if (_at > 0) { Corner2(-1f); InputSource.Offer("turn", -1, new Rect2(Left, Top + High - 90f, 110f, 90f)); }
                if (_at < journal.Pages - 1) { Corner2(1f); InputSource.Offer("turn", 1, new Rect2(Left + 2f * Wide - 110f, Top + High - 90f, 110f, 90f)); }
            }
            _ink.Say(Hint, Middle, 529f, 15f, new Color(new Color("fbf4e4"), 0.85f), 0.5f, 760f);
            if (!_open) return;
            InputSource.Offer("turn", 0, new Rect2(Left - 13f, Top - 10f, 2f * Wide + 26f, High + 20f)); // a click on a page does nothing, and one beside the book closes it
            InputSource.Offer("journal", 1, new Rect2(-5000f, -5000f, 10960f, 10540f), Key.J);
            InputSource.Offer("journal", 1, new Rect2(-900f, -900f, 1f, 1f), Key.Escape);
        }

        private static bool IsMap(Journal journal, int at) { return at * 2 < journal.Sides.Count && journal.Sides[at * 2].Chapter == Chapter.Map; }

        private void Tabs(Journal journal)
        {
            List<Chapter> all = journal.Parts();
            int first = Mathf.Min(_at * 2, journal.Sides.Count - 1);
            for (int i = 0; i < all.Count; i++)
            {
                bool here = journal.Sides[first].Chapter == all[i] || first + 1 < journal.Sides.Count && journal.Sides[first + 1].Chapter == all[i];
                float y = Top + 30f + 62f * i, far = here ? 40f : 32f;
                Color color = new[] { _ink.Gold, Ink.Green, Ink.Ochre.Lerp(Ink.Red, 0.4f), Ink.Blue, Ink.Red }[(int)all[i]].Lerp(_ink.Paper, 0.25f);
                Rounded(new Rect2(Left + 2f * Wide - 6f, y, 12f + far, 50f), 9f, here ? color : color.Darkened(0.12f), 5);
                _ink.Sign(all[i], Left + 2f * Wide + 10f + far * 0.5f, y + 25f, 0.62f, _ink.Dark);
                if (_open) InputSource.Offer("page", i + 1, new Rect2(Left + 2f * Wide + 8f, y, far, 50f), Key.Key1 + i);
            }
        }

        /// <summary>One page, out from the middle: way -1 is the left one. wide: 1 is a whole one, less while it turns.</summary>
        private void Paper(float way, float wide)
        {
            if (_page == null) Make();
            _ink.Art.Place(_ink.Off + new Vector2(Middle, Top), 0f, new Vector2(way * wide, 1f));
            _ink.On.DrawTextureRect(_page, new Rect2(0f, 0f, Wide, High), false, _ink.Faint(_ink.Paper.Lightened(0.25f)));
        }

        /// <summary>Paper that is not new: fibres, a few spots, and darker towards its edges.</summary>
        private void Make()
        {
            const int W = (int)Wide, H = (int)High;
            byte[] bytes = new byte[W * H * 4];
            System.Threading.Tasks.Parallel.For(0, H, j =>
            {
                for (int i = 0; i < W; i++)
                {
                    float edge = Mathf.Min(W - 1f - i, Mathf.Min(j, H - 1f - j)), worn = Mathf.Max(0f, 1f - edge / (34f + 44f * Chart.Rough(i, j, 60f, 7)));
                    float tone = 0.97f - 0.035f * Chart.Rough(i, j, 90f, 8) - 0.02f * Chart.Rough(i * 0.25f, j, 2.2f, 9) - 0.02f * Art.Any(i, j, 10) - 0.13f * worn * worn;
                    float round = new Vector2(Mathf.Max(0f, i - (W - 9f)), Mathf.Max(0f, Mathf.Max(9f - j, j - (H - 10f)))).Length(); // the corners
                    int n = 4 * (j * W + i);
                    bytes[n] = (byte)(255f * tone); bytes[n + 1] = (byte)(255f * (tone - 0.045f * worn)); bytes[n + 2] = (byte)(255f * (tone - 0.12f * worn));
                    bytes[n + 3] = (byte)(255f * Mathf.Clamp(9.5f - round, 0f, 1f));
                }
            });
            using Image image = Image.CreateFromData(W, H, false, Image.Format.Rgba8, bytes);
            _page = ImageTexture.CreateFromImage(image);
        }

        /// <summary>The shade where both pages go down into the back of the book.</summary>
        private void Fold()
        {
            _ink.At(0f, 0f);
            foreach (float way in new[] { -1f, 1f })
                foreach ((float from, float to, float dark, float then) in new[] { (0f, 9f, 0.34f, 0.15f), (9f, 58f, 0.15f, 0f) })
                    _ink.On.DrawPolygon(new[] { new Vector2(Middle + way * from, Top + 1f), new Vector2(Middle + way * to, Top + 1f), new Vector2(Middle + way * to, Top + High - 1f), new Vector2(Middle + way * from, Top + High - 1f) },
                        new[] { _ink.Faint(_ink.Dark, dark), _ink.Faint(_ink.Dark, then), _ink.Faint(_ink.Dark, then), _ink.Faint(_ink.Dark, dark) });
        }

        /// <summary>The page on its way from the right (0) to the left (1).</summary>
        private void Leaf(float turn)
        {
            float wide = Mathf.Cos(turn * Mathf.Pi), way = wide < 0f ? -1f : 1f, lifts = Mathf.Sin(turn * Mathf.Pi);
            wide = Mathf.Max(0.02f, Mathf.Abs(wide));
            _ink.At(0f, 0f);
            float end = Middle + way * Wide * wide, falls = end + way * 46f * lifts;
            Color dark = _ink.Faint(_ink.Dark, 0.32f * lifts), none = new Color(_ink.Dark, 0f);
            _ink.On.DrawPolygon(new[] { new Vector2(end, Top + 2f), new Vector2(falls, Top + 2f), new Vector2(falls, Top + High - 2f), new Vector2(end, Top + High - 2f) }, new[] { dark, none, none, dark });
            Paper(way, wide);
            _ink.At(0f, 0f);
            Color near = _ink.Faint(_ink.Dark, 0.26f * lifts), edge = _ink.Faint(_ink.Dark, 0.05f * lifts);
            _ink.On.DrawPolygon(new[] { new Vector2(Middle, Top), new Vector2(end, Top), new Vector2(end, Top + High), new Vector2(Middle, Top + High) }, new[] { near, edge, edge, near });
            for (int row = 0; row < 11; row++) // what is written there, seen from the side
                _ink.Pen(new Color(_ink.Dark, 0.16f), 2f, Middle + way * 40f * wide, Top + 92f + 30f * row, Middle + way * (250f + 90f * Art.Any(row, 3, 3)) * wide, Top + 92f + 30f * row);
        }

        /// <summary>The corner of a page that can be turned curls a little.</summary>
        private void Corner2(float way)
        {
            float x = Middle + way * (Wide - 2f), y = Top + High - 2f, curl = 24f + 2f * Mathf.Sin(_stage.Tick * 0.06f);
            _ink.At(0f, 0f);
            _ink.Fill(_ink.Paper.Darkened(0.22f), x, y, x - way * curl, y, x, y - curl);
            _ink.Fill(_ink.Paper.Lightened(0.3f), x - way * curl, y, x, y - curl, x - way * curl * 0.82f, y - curl * 0.82f);
            _ink.Pen(new Color(_ink.Dark, 0.35f), 1f, x - way * curl, y, x - way * curl * 0.82f, y - curl * 0.82f, x, y - curl);
        }

        // ------------------------------------------------------------ what stands in it
        private void Spread(Journal journal, int at, int tick)
        {
            if (!IsMap(journal, at)) { Write(journal, at * 2, tick); Write(journal, at * 2 + 1, tick); return; }
            _chart ??= new Chart(_land, _standing, _names);
            float shown = _ink.Show, inked = Mathf.Clamp((tick - _turned - Turns) / 14f, 0f, 1f);
            _ink.Show = shown * inked;
            _chart.Draw(_ink, journal, tick);
            _ink.Show = shown;
            Heading(Titles[(int)Chapter.Map], Left + 32f);
            _ink.Sign(Chapter.Map, Left + 2f * Wide - 52f, Top + 40f, 1.15f, _ink.Dark);
        }

        private void Heading(string title, float x)
        {
            float wide = _ink.Say(title, x, Top + 48f, 27f, _ink.Dark, 0f, 330f);
            wide = Mathf.Min(wide, 330f);
            _ink.At(0f, 0f);
            float[] line = new float[22];
            for (int i = 0; i < 11; i++) { line[2 * i] = x + wide * i / 10f; line[2 * i + 1] = Top + 58f + 1.1f * Mathf.Sin(i * 1.7f); }
            _ink.Pen(new Color(Ink.Red, 0.75f), 2f, line);
        }

        private void Write(Journal journal, int side, int tick)
        {
            if (side >= journal.Sides.Count) return;
            Journal.Side one = journal.Sides[side];
            float x = (side % 2 == 0 ? Left + 32f : Middle + 34f), shown = _ink.Show;
            if (one.Chapter == Chapter.Blank) { Sprig(x + 165f, Top + 250f); return; }
            Heading(Titles[(int)one.Chapter], x);
            List<Journal.Entry> all = journal.On(one);
            float y = Top + 84f, high = 360f / Journal.Room(one.Chapter);
            if (all.Count == 0) { _ink.Say(Nothing, x, y + 34f, 17f, new Color(_ink.Dark, 0.5f)); Sprig(x + 165f, Top + 270f); }
            for (int i = 0; i < all.Count; i++) Entry(all[i], one.First + i, x, y + high * i, high, tick);
            _ink.Show = shown;
            _ink.Say((side + 1).ToString(), side % 2 == 0 ? Left + Wide * 0.5f : Middle + Wide * 0.5f, Top + High - 14f, 13f, new Color(_ink.Dark, 0.5f), 0.5f);
        }

        private void Entry(Journal.Entry one, int number, float x, float y, float high, int tick)
        {
            float mid = y + high * 0.5f - 4f, text = x + 82f, room = 250f;
            string picture = Picture(one.Who);
            Color wash = new[] { _ink.Gold, Ink.Green, Ink.Ochre, Ink.Blue, Ink.Red }[(int)one.Chapter];
            _ink.At(x + 34f, mid);
            _ink.Wash(0f, 0f, 35f, 31f, new Color(wash, 0.3f), number * 3 + (int)one.Chapter);
            if (picture != "")
            {
                _ink.At(0f, 0f);
                Vector2 its = _ink.Art.Box(picture).Size;
                its *= Mathf.Min(62f / its.X, 62f / its.Y); // in the middle of its spot, and somebody's shoulders at the foot of it
                _ink.Art.DrawInto(picture, new Rect2(_ink.Off + new Vector2(x + 34f - its.X * 0.5f, mid + (picture.StartsWith("talk-", System.StringComparison.Ordinal) ? 30f - its.Y : -its.Y * 0.5f)), its), new Color(1f, 1f, 1f, _ink.Show * (one.Done ? 0.55f : 1f)));
                if (one.Chapter == Chapter.Wants) _ink.Sign(Chapter.Wants, x + 62f, mid + 20f, 0.62f, _ink.Dark, one.Done);
            }
            else _ink.Sign(one.Chapter, x + 34f, mid, 1.1f, _ink.Dark, one.Done);

            Color ink = one.Done ? new Color(_ink.Dark, 0.55f) : _ink.Dark;
            List<(string Words, float Size, Color Color)> rows = new List<(string, float, Color)>();
            void Rows(string words, float size, Color color, int most)
            {
                List<string> all = Words.Rows(words, size, room);
                while (all.Count > most && size > 11f) all = Words.Rows(words, --size, room);
                foreach (string row in all) rows.Add((row, size, color));
            }
            string where = one.Done || one.Chapter != Chapter.Met && one.Chapter != Chapter.Wants || one.Who == "" ? null : _journal.Finds?.Invoke(one.Who)?.Where;
            if (one.Asked != "") Rows(one.Who + ": " + one.Asked, 15f, new Color(_ink.Dark, 0.66f), 3);
            if (one.Chapter == Chapter.Met) Rows(one.Who, 20f, ink, 1);
            if (one.Words != "") Rows(one.Words, one.Chapter == Chapter.Met ? 16f : 18f, one.Chapter == Chapter.Met ? new Color(ink, ink.A * 0.85f) : ink, one.Asked == "" && where == null ? 3 : 2);
            if (where != null) Rows(one.Chapter == Chapter.Met ? string.Format(Now, where) : string.Format(Waits, one.Who, where), 14f, new Color(Ink.Blue.Darkened(0.35f), 0.95f), 1);
            string when = one.Minute < 0 ? "" : string.Format(When, one.Day, one.Minute / 60 + ":" + (one.Minute % 60).ToString("00"));
            if (when != "") rows.Add((when, 13f, new Color(_ink.Dark, 0.5f)));
            float all2 = 0f;
            foreach ((string _, float size, Color _) in rows) all2 += size * 1.2f;
            float at = mid - all2 * 0.5f;
            foreach ((string words, float size, Color color) in rows)
            {
                at += size * 1.2f;
                float wide = _ink.Say(words, text, at - size * 0.26f, size, color);
                if (!one.Done || words == when) continue;
                _ink.At(0f, 0f);
                _ink.Pen(new Color(_ink.Dark, 0.6f), 1.4f, text - 2f, at - size * 0.52f, text + wide * 0.5f, at - size * 0.6f, text + wide + 3f, at - size * 0.5f);
            }
            if (one.Seen) return;
            _ink.At(x - 9f, mid - 24f, 1f + 0.1f * Mathf.Sin(tick * 0.1f)); // nobody has read it yet
            _ink.Dot(0f, 0f, 5.2f, Ink.Red);
            for (int i = 0; i < 8; i++) { Vector2 ray = Vector2.FromAngle(i * Mathf.Pi / 4f); _ink.Pen(Ink.Red, 1.6f, ray.X * 7.5f, ray.Y * 7.5f, ray.X * 10.5f, ray.Y * 10.5f); }
        }

        private string Picture(string who)
        {
            if (who == "") return "";
            string plain = who.Trim().ToLowerInvariant().Replace(' ', '-');
            return _ink.Art.Has("talk-" + plain) ? "talk-" + plain : _ink.Art.Has(plain) ? plain : "";
        }

        /// <summary>Where nothing is written: a few stalks that somebody has drawn there.</summary>
        private void Sprig(float x, float y)
        {
            for (int stalk = 0; stalk < 3; stalk++)
            {
                float leans = (stalk - 1) * 34f;
                _ink.At(x, y);
                float[] way = new float[18];
                for (int i = 0; i < 9; i++) { float t = i / 8f; way[2 * i] = leans * t * t + (stalk - 1) * 6f; way[2 * i + 1] = 92f - (150f - 22f * Mathf.Abs(stalk - 1)) * t; }
                _ink.Pen(new Color(_ink.Dark, 0.5f), 1.4f, way);
                for (int i = 2; i < 9; i++)
                    foreach (float side in new[] { -1f, 1f })
                    {
                        _ink.At(x + way[2 * i], y + way[2 * i + 1], 1f - 0.06f * i, side * 0.9f + leans * 0.008f);
                        _ink.Shape(new Color(stalk == 1 ? Ink.Ochre : Ink.Green, 0.5f), 0.8f, 0f, 0f, 4f, -8f, 0f, -18f, -4f, -8f);
                    }
            }
        }
    }
}
