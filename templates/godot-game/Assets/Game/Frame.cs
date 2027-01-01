// What every game has around it, and no game has to build: the pause with its settings, the sound key and the whole screen.
//
//   Escape, or Start on a gamepad   the game stands still, its sounds too, and a panel lies over it. It goes on from the same tick
//   M, F11                          sound off and on, the whole screen and back, at any time. Settings.cs keeps what was set
//   F1                              the board with the numbers of how the game runs (Pulse.cs)
//   F2                              other numbers for the game, when the studio has opened its window (Trying.cs)
//   by itself                       it pauses when the window loses the keyboard, or the gamepad is pulled out, while a person plays
//
// Its colours are those of the game's own boards: Words.Board, Ink and Gold, which the view sets (Kit/Stage.cs hands them on).
// What a game can say, each in one line in the Begin of its view:
//   Frame.Escape = false;           the game has a menu of its own, or needs that key. It can still open this one: Frame.Now.Pause()
//   Frame.M = false;                the same for M
//   Kept.On();                      it takes longer than a few minutes: who closes it goes on there the next time (see Kept.cs)
//   Frame.Wear(paper, ink, glow);   in a view that does not stand on Stage: the colours of the board, the words on it, and what shines
//
// The words come from the game's title and from Assets/ABOUT.txt (see About.cs). The rules know nothing of all this, no tape holds it, and
// whoever reads Runner.World in each frame, and keeps nothing of it, gets along with "Begin again" too.

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Frame : CanvasLayer
    {
        public static readonly string[] Lines = { "Go on", "Begin again", "Sound", "Music", "The whole screen", "Close the game" };
        private const int GoesOn = 0, Again = 1, Sound = 2, Music = 3, Screen = 4, Close = 5, Others = 6;
        private int[] _rows = { GoesOn, Again, Sound, Music, Screen, Close }; // the lines of this pause, from the top

        // What these do is the same in every game. Who is given the game reads the same words beside it (tools/program.py).
        public static readonly (string Key, string Does)[] Own =
            { ("Escape", "pause and settings"), ("M", "sound off and on"), ("F11", "the whole screen"), ("F9", "report a problem"), ("F1", "how the game runs") };
        private const string Maker = "Made with Seedworks Grove";

        private static readonly string Title = ProjectSettings.GetSetting("application/config/name").AsString();

        private static Color _paper = new Color("13233f"), _ink = new Color("f6efdf"), _glow = new Color("ffd166");

        public static bool Escape = true, M = true;

        /// <summary>The one of the game that runs.</summary>
        public static Frame Now { get; private set; }

        public SimRunner Runner;

        /// <summary>Does a person play? Only then it pauses by itself.</summary>
        public bool Person = Settings.PersonPlays();

        /// <summary>What "Close the game" does.</summary>
        public Action Leave;

        public bool Open { get { return Runner.Resting && !Tries && !Comes; } }

        /// <summary>A closed game is on its way to where it was.</summary>
        public bool Comes { get; private set; }
        private bool _stood; // in the pause, when that began

        /// <summary>What the small sign says now, or "".</summary>
        public string Sign { get { return _signed > 0f ? Sounds.Off ? "Sound off" : "Sound on" : ""; } }

        // Places in units of the panel: 0,0 is its top left.
        private const float Wide = 500f, Side = 44f, First = 84f, Row = 38f, Line = 21f, Dot = 25f;
        private const int KeySize = 14;
        private const float Half = Wide * 0.5f - Side - 12f; // for a key and what it does
        private static readonly List<(string Key, string Does)> Its = InRows(About.Game.Keys);
        private float Under { get { return First + _rows.Length * Row + 16f; } }
        private float High { get { return Under + 24f + Mathf.Max(Its.Count, Own.Length) * Line + 36f; } }

        private readonly Node2D _sheet = new Node2D();
        private readonly StyleBoxFlat _box = new StyleBoxFlat { AntiAliasing = true, CornerDetail = 12 };
        private Art _art;
        private int _at; // of _rows
        private float _shown, _signed;
        private bool _played;
        private ulong _quiet; // until then the window may lose the keyboard for a moment, for it has just changed its size
        private Input.MouseModeEnum _mouse;

        public static void Wear(Color paper, Color ink, Color glow)
        {
            _paper = new Color(paper, 1f);
            // Whatever the game's colours are: the words can be read on the board
            _ink = Mathf.Abs(ink.Luminance - paper.Luminance) > 0.4f ? new Color(ink, 1f) : paper.Luminance > 0.5f ? new Color("1d2433") : new Color("fbf7ee");
            _glow = new Color(glow, 1f);
        }

        public override void _Ready()
        {
            Now = this;
            Layer = 90; // above the game, and below the debug line and the bug report
            ProcessMode = ProcessModeEnum.Always;
            Leave ??= () => GetTree().Quit();
            _art = new Art(_sheet);
            _sheet.Visible = false;
            _sheet.Draw += Paint;
            AddChild(_sheet);
            Input.JoyConnectionChanged += Connected;
            if (Settings.Whole) Fill();
            if (Person && Told(Runner.Arguments) is string file) Offer(file);
            Return();
        }

        public override void _ExitTree()
        {
            Input.JoyConnectionChanged -= Connected;
            if (Now == this) Now = null;
            Kept.Keep(Runner, wait: true); // however it is closed
        }

        /// <summary>The game stands where it was closed, when there is something like that, and in the pause, so that nobody is run over.</summary>
        public void Return()
        {
            if (!Kept.Ask(Runner)) return;
            (Comes, _stood, Runner.Resting) = (true, Runner.Resting, true);
            Come(250.0); // a short one is there at once
        }

        private ulong _came; // where a frame takes long to draw, more is done in each

        private void Come(double most)
        {
            bool? comes = Kept.Comes(Runner, most);
            _came = Time.GetTicksMsec();
            if (!(comes is bool there)) return;
            (Comes, Runner.Resting, _at) = (false, _stood, GoesOn);
            if (there || Kept.Says(0) != "") Pause();
        }

        public void Pause()
        {
            if (Runner.Resting || Runner.Blocked) return;
            Runner.Resting = true;
            Kept.Keep(Runner);
            _at = GoesOn;
            _shown = 0f;
            _mouse = Input.MouseMode;
            Input.MouseMode = Input.MouseModeEnum.Visible;
        }

        public void GoOn()
        {
            if (!Runner.Resting) return;
            Tries = _grabbed = false;
            Runner.Resting = false;
            Input.MouseMode = _mouse;
            InputSource.IgnoreHeldKeys(); // the key that has closed it is still down
        }

        public override void _Notification(int what)
        {
            if (what == NotificationWMCloseRequest) Kept.Keep(Runner, wait: true); // at once: a computer that shuts down may not wait for more
            if (what == NotificationWMWindowFocusOut && Time.GetTicksMsec() > _quiet) PauseByItself();
        }

        private void Connected(long pad, bool connected)
        {
            if (!connected && InputSource.Lose((int)pad)) PauseByItself();
        }

        /// <summary>Only in the middle of a game: one that nobody has touched yet still waits for its first key.</summary>
        private void PauseByItself()
        {
            if (Person && _played && !Runner.Reporting) Pause();
        }

        public override void _Process(double delta)
        {
            Sounds.Held = Runner.Paused || Runner.Waits;
            if (Comes) Come(Math.Clamp((Time.GetTicksMsec() - _came) * 2.0, 40.0, 250.0)); else Kept.Look(Runner);
            if (_moved) BeginWithThem(); // once for each frame, however fast a slider is pulled
            _signed -= (float)delta;
            _shown = Mathf.Min(1f, _shown + (float)delta * 7f);
            // Not in the frame of F9 either: the picture of a bug report shows the game.
            bool seen = !Runner.Reporting && !InputSource.Pressed(GameKey.BugReport);
            _sheet.Visible = Runner.Resting || Runner.Tried != null ? seen : _signed > 0f;
            if (_sheet.Visible) _sheet.QueueRedraw();
        }

        // ------------------------------------------------------------ keys, mouse, gamepad
        public override void _Input(InputEvent what)
        {
            Key key = InputSource.Hear(what);
            if (Runner.Reporting) return; // what is typed now is for its note
            InputEventMouseButton click = what as InputEventMouseButton;
            bool clicked = click != null && click.Pressed && click.ButtonIndex == MouseButton.Left;
            _played |= clicked || key != Key.None;

            if (key == Key.M && M) { Sounds.Off = !Sounds.Off; _signed = 1.2f; SaveSettings(); }
            else if (key == Key.F11) Switch();
            else if (Comes) { } // nobody sees yet what a key would do
            else if (key == Key.F2 && _rows.Length > Lines.Length) { if (Tries) GoOn(); else if (Open) Choose(Others); else TryOthers(); }
            else if (Tries) Turn(key, what);
            else if (Open) Choose(key, what as InputEventMouse, clicked);
            else if (key == Key.Escape && Escape && !InputSource.Offers(key)) Pause(); // it closes the journal first
            else return;
            GetViewport().SetInputAsHandled(); // the game hears nothing of it
        }

        private void Choose(Key key, InputEventMouse mouse, bool clicked)
        {
            if (mouse != null)
            {
                Vector2 at = _art.Stage.AffineInverse() * mouse.Position;
                int row = Mathf.FloorToInt((at.Y - First) / Row);
                if (at.X < Side - 20f || at.X > Wide - Side + 20f || row < 0 || row >= _rows.Length) return;
                _at = row;
                if (!clicked) return;
                int dot = Mathf.FloorToInt((at.X - (Wide - Side - Settings.Steps * Dot)) / Dot) + 1;
                int line = _rows[row];
                if ((line == Sound || line == Music) && dot >= 0) Set(line, dot == Step(line) ? dot - 1 : dot); // the last one that shines goes out
                else Choose(line);
                return;
            }
            switch (key)
            {
                case Key.Escape: case Key.Backspace: GoOn(); break;
                case Key.Up: case Key.W: _at = (_at + _rows.Length - 1) % _rows.Length; break;
                case Key.Down: case Key.S: _at = (_at + 1) % _rows.Length; break;
                case Key.Left: case Key.A: Turn(-1); break;
                case Key.Right: case Key.D: Turn(1); break;
                case Key.Space: case Key.Enter: case Key.KpEnter: Choose(_rows[_at]); break;
            }
        }

        private void Turn(int by)
        {
            int line = _rows[_at];
            if (line == Sound || line == Music) Set(line, Step(line) + by);
            if (line == Screen && Settings.Whole != by > 0) Switch();
        }

        private void Choose(int line)
        {
            switch (line)
            {
                case GoesOn: GoOn(); break;
                case Again when Kept.Before > 0: Return(); break; // and it stands still there
                case Again: Kept.Leave(Runner); GoOn(); InputSource.Forget(); Runner.Restart(Runner.Seed); break;
                case Sound: case Music: Set(line, (Step(line) + 1) % (Settings.Steps + 1)); break;
                case Screen: Switch(); break;
                case Close: Leave(); break;
                case Others: GoOn(); TryOthers(); break;
            }
        }

        private static int Step(int row) { return Settings.Step(row == Sound ? Sounds.Effects : Sounds.Music); }

        private static void Set(int row, int step)
        {
            float loud = Mathf.Clamp(step, 0, Settings.Steps) / (float)Settings.Steps;
            if (row == Sound) Sounds.Effects = loud; else Sounds.Music = loud;
            Sounds.Off = false; // who turns it up wants to hear it
            SaveSettings();
        }

        private void Switch()
        {
            Settings.Whole = !Settings.Whole;
            Fill();
            SaveSettings();
        }

        private void Fill()
        {
            _quiet = Time.GetTicksMsec() + 700;
            GetTree().Root.Mode = Settings.Whole ? Window.ModeEnum.Fullscreen : Window.ModeEnum.Windowed;
        }

        // ------------------------------------------------------------ how it looks
        /// <summary>Where a line of Lines lies in the window, or -1: that for other numbers.</summary>
        public Rect2 Place(int line) { return _art.Stage * Box(Array.IndexOf(_rows, line < 0 ? Others : line)); }

        private static Rect2 Box(int row) { return new Rect2(Side - 20f, First + row * Row, Wide - 2f * Side + 40f, Row); }

        private void Paint()
        {
            Vector2 window = _sheet.GetViewportRect().Size;
            if (Tries) { PaintTrying(window); return; }
            if (!Open)
            {
                if (Runner.Tried != null) PaintOthers(window);
                if (_signed > 0f) PaintSign(window);
                return;
            }
            float show = 1f - (1f - _shown) * (1f - _shown);
            float scale = Mathf.Max(0.001f, Mathf.Min(window.X / (Wide + 36f), window.Y / (High * 1.07f)));
            _art.Begin((window - new Vector2(Wide, High) * scale) * 0.5f + new Vector2(0f, (1f - show) * 12f * scale), scale);
            _sheet.DrawRect(_art.Window, new Color(_paper.Darkened(0.5f), 0.4f * show));
            Rounded(new Rect2(0f, 0f, Wide, High), 26f, new Color(_paper, 0.98f * show), 24);

            Color ink = new Color(_ink, show), soft = new Color(_ink, 0.66f * show), line = new Color(_ink, 0.14f * show);
            Say(Title, Wide * 0.5f, 54f, 30, Wide - 2f * Side, ink, HorizontalAlignment.Center, Art.Heavy);
            Say(Kept.Says(Runner.World.Tick), Wide * 0.5f, 77f, 14, Wide - 2f * Side, soft, HorizontalAlignment.Center, Art.Plain);
            for (int row = 0; row < _rows.Length; row++) PaintLine(_rows[row], row, show);

            _sheet.DrawLine(new Vector2(Side + 6f, Under), new Vector2(Wide - Side, Under), line, 1.5f);
            for (int i = 0; i < Its.Count; i++) PaintKey(Its[i], Side + 6f, i, ink, soft);
            for (int i = 0; i < Own.Length; i++) PaintKey(Own[i], Its.Count > 0 ? Wide * 0.5f + 12f : Side + 6f, i, ink, soft);
            string foot = (About.Game.Maker == "" ? "" : "By " + About.Game.Maker + "   \u00b7   ") + Maker + (About.Version == "" ? "" : "   \u00b7   " + About.Version);
            Say(foot, Wide * 0.5f, High - 18f, 12, Wide - 2f * Side, new Color(_ink, 0.5f * show), HorizontalAlignment.Center, Art.Plain);
        }

        private void PaintLine(int i, int row, float show)
        {
            Rect2 box = Box(row);
            bool here = row == _at;
            float y = box.GetCenter().Y;
            if (here) Rounded(box.Grow(-1f), 14f, new Color(_ink, 0.11f * show));
            if (here) _sheet.DrawCircle(new Vector2(Side - 7f, y), 3.5f, new Color(_glow, show), antialiased: true);
            bool back = i == Again && Kept.Before > 0; // it was chosen a moment ago, perhaps by mistake
            Say(back ? "Back to where you were" : i == Others ? TryLine : Lines[i], Side + 6f, y + 6.5f, 19, 250f, new Color(_ink, (here ? 1f : 0.8f) * show), HorizontalAlignment.Left, Art.Heavy);

            float right = Wide - Side;
            if (back) _art.Write(Kept.Long(Kept.Before), new Vector2(right - 3f, y + 5f), 14, new Color(_ink, 0.6f * show), HorizontalAlignment.Right, Art.Plain);
            if (i == Sound || i == Music)
            {
                if (Sounds.Off) Say("off", right - Settings.Steps * Dot - 10f, y + 5f, 14, 60f, new Color(_ink, 0.6f * show), HorizontalAlignment.Right, Art.Plain);
                for (int dot = 1; dot <= Settings.Steps; dot++)
                    _sheet.DrawCircle(new Vector2(right - (Settings.Steps - dot + 0.5f) * Dot, y), dot <= Step(i) ? 7f : 5f,
                        dot <= Step(i) ? new Color(_glow, (Sounds.Off ? 0.35f : 1f) * show) : new Color(_ink, 0.22f * show), antialiased: true);
            }
            if (i == Screen)
            {
                Rounded(new Rect2(right - 45f, y - 11f, 42f, 22f), 11f, Settings.Whole ? new Color(_glow, show) : new Color(_ink, 0.22f * show));
                _sheet.DrawCircle(new Vector2(right - (Settings.Whole ? 14f : 34f), y), 8f, new Color(Settings.Whole ? _paper : _ink, show), antialiased: true);
            }
        }

        private void PaintKey((string Key, string Does) key, float x, int row, Color ink, Color soft)
        {
            float y = Under + 28f + row * Line;
            int size = Fits(key.Key + "  " + key.Does, KeySize, Half, Art.Heavy); // smaller only where a key or a single word is too long
            if (key.Key != "") x = _art.Write(key.Key, new Vector2(x, y), size, ink, font: Art.Heavy).End.X + 8f;
            _art.Write(key.Does, new Vector2(x, y), size, soft, font: Art.Plain);
        }

        /// <summary>What is too long for one row goes on in the next.</summary>
        private static List<(string Key, string Does)> InRows(List<(string Key, string Does)> keys)
        {
            List<(string Key, string Does)> rows = new List<(string Key, string Does)>();
            foreach ((string key, string does) in keys)
            {
                string begins = key, row = "";
                foreach (string word in does.Split(' '))
                {
                    if ((begins != "" || row != "") && Fits(begins + "  " + row + " " + word, KeySize, Half, Art.Heavy) < KeySize)
                    {
                        rows.Add((begins, row));
                        begins = row = "";
                    }
                    row += (row == "" ? "" : " ") + word;
                }
                rows.Add((begins, row));
            }
            return rows;
        }

        /// <summary>For a second, when M was pressed.</summary>
        private void PaintSign(Vector2 window)
        {
            float show = Mathf.Min(1f, Mathf.Min(_signed * 4f, (1.2f - _signed) * 10f + 0.2f));
            _art.Begin(new Vector2(window.X * 0.5f, 0f), Mathf.Max(0.001f, Mathf.Min(window.X / 480f, window.Y / 480f)));
            Rounded(new Rect2(-76f, 20f, 152f, 40f), 20f, new Color(_paper, 0.92f * show), 10);
            Color ink = new Color(_ink, show), glow = new Color(Sounds.Off ? _ink : _glow, show);
            _sheet.DrawColoredPolygon(new[] { new Vector2(-56f, 36f), new Vector2(-50f, 36f), new Vector2(-43f, 30f), new Vector2(-43f, 50f), new Vector2(-50f, 44f), new Vector2(-56f, 44f) }, glow);
            if (Sounds.Off)
                foreach (float way in new[] { -4f, 4f }) _sheet.DrawLine(new Vector2(-38f, 40f - way), new Vector2(-30f, 40f + way), glow, 2f, true);
            else
                foreach (float far in new[] { 5f, 10f }) _sheet.DrawArc(new Vector2(-42f, 40f), far, -0.8f, 0.8f, 12, glow, 2f, true);
            _art.Write(Sign, new Vector2(-18f, 46f), 17, ink, font: Art.Heavy);
        }

        private void Rounded(Rect2 box, float round, Color color, int shadow = 0)
        {
            _box.BgColor = color;
            _box.SetCornerRadiusAll((int)round);
            _box.ShadowSize = shadow;
            _box.ShadowColor = new Color(0f, 0f, 0f, 0.16f * color.A);
            _sheet.DrawStyleBox(_box, box);
        }

        private void Say(string words, float x, float y, int size, float room, Color color, HorizontalAlignment lies, Font font)
        {
            _art.Write(words, new Vector2(x, y), Fits(words, size, room, font), color, lies, font);
        }

        /// <summary>The same size, or as much smaller as these words need.</summary>
        private static int Fits(string words, int size, float room, Font font)
        {
            return Mathf.Max(6, Mathf.Min(size, (int)(size * room / Mathf.Max(1f, font.GetStringSize(words, HorizontalAlignment.Left, -1f, size).X))));
        }
    }
}
