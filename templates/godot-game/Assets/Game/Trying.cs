// The person tries other numbers while they play: a line of the pause, "Try other numbers", or F2, opens a panel with a slider for each.
// Moving one begins a new round with it. What was set stays until the window is closed, "As it was" puts all of it back, and "Keep these for my
// game" writes it into the file that the studio has named on the command line:  --tried=<file>
//   {"utc": "...", "numbers": [{"name": "climb", "words": "How strongly a beat lifts the owl", "was": 320, "now": 360}]}
// The game itself stays as it is. The studio's page shows what is in that file, and only the person's click there brings it on its way.
//
// Without that word on the command line there is nothing of all this: not in a finished program, a test, a picture, a recorded game or a variant of
// an experiment. The numbers and their words come from the rules (Assets/Sim/Numbers.cs). A game that lists them in another way shows their
// names. What the rules refuse, no slider reaches: they are asked. While other numbers are played nothing is kept, no best score and no long
// game, for they are not those of the game.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using Game.Sim;
using Godot;
using File = System.IO.File;

namespace Game.Runtime
{
    public sealed partial class Frame
    {
        public const string TriedArg = "--tried=";
        public const string TryLine = "Try other numbers";
        public const string KeptWords = "Written down. You find it on the studio's page.", NotKeptWords = "That could not be written down.";
        private const int OnOnePage = 8;
        private const float Width = 322f, Edge = 20f, FirstSlider = 62f, Slot = 41f, Press = 30f;
        private const string Back = "As it was", Mine = "Keep these for my game", More = "More";

        /// <summary>True while the panel has the keys and the mouse. The game stands still.</summary>
        public bool Tries { get; private set; }

        private string _file;
        private Number[] _numbers = Array.Empty<Number>(); // Value: what it is in the game
        private int[] _now = Array.Empty<int>();
        private (int From, int To)[] _free; // how far the rules let each of them go, with the others as they are
        private bool _moved, _grabbed;
        private int _row, _page;
        private string _answer = "", _folder;

        private bool Changed { get { return _numbers.Where((one, i) => _now[i] != one.Value).Any(); } }
        private int Here { get { return Math.Min(OnOnePage, _numbers.Length - _page * OnOnePage); } } // sliders on this page
        private string[] Presses { get { return _numbers.Length > OnOnePage ? new[] { More, Back, Mine } : new[] { Back, Mine }; } }
        private float Tall { get { return Top(Here + Presses.Length) + 54f; } }

        /// <summary>From now on the person can try other numbers, and this is where it is written down when they want to keep them.</summary>
        public void Offer(string file)
        {
            Tuning own = Runner.Tape.Tuning;
            IReadOnlyList<KeyValuePair<string, int>> all = GameFactory.TuningDefaults();
            _numbers = (all is Numbers numbers ? numbers.InOrder : all.Select(one => Named(one.Key, one.Value)))
                .Select(one => new Number(one.Name, own.Get(one.Name, one.Value), one.Low, one.High, one.Words)).ToArray();
            _now = _numbers.Select(one => one.Value).ToArray();
            _file = file;
            if (_numbers.Length > 0) _rows = new[] { GoesOn, Again, Others, Sound, Music, Screen, Close };
        }

        /// <summary>The file that the studio has named, or null.</summary>
        private static string Told(string[] arguments)
        {
            string file = (arguments ?? Array.Empty<string>()).FirstOrDefault(one => one != null && one.StartsWith(TriedArg, StringComparison.Ordinal))?.Substring(TriedArg.Length);
            return string.IsNullOrWhiteSpace(file) || OS.HasFeature("template") || TuningSource.Asked != "" ? null : file;
        }

        /// <summary>A number of a game that knows no ranges and no words for it.</summary>
        private static Number Named(string name, int value)
        {
            string words = name.Replace('_', ' ');
            int far = value == 0 ? 10 : (int)Math.Clamp(value * 3L, int.MinValue, int.MaxValue);
            return new Number(name, value, Math.Min(0, far), Math.Max(0, far), char.ToUpperInvariant(words[0]) + words.Substring(1));
        }

        public void TryOthers()
        {
            if (_rows.Length == Lines.Length || Runner.Blocked) return;
            Pause();
            if (Runner.World.Tick == 0) FirstTick();
            Tries = true;
            _shown = 0f;
            _answer = "";
            _free = null;
        }

        // ------------------------------------------------------------ what the numbers are
        /// <summary>The ends of a slider and its steps. A game may allow a hundred times what it has; three times is as far as anybody feels a difference.</summary>
        private (int Low, int High, int Step) Slider(int i)
        {
            Number one = _numbers[i];
            int high = one.Value > 0 && one.Low >= 0 ? (int)Math.Max(one.Value, Math.Min(one.High, one.Value * 3L)) : one.High;
            double raw = ((double)high - one.Low) / 40.0, ten = Math.Pow(10.0, Math.Floor(Math.Log10(Math.Max(1.0, raw))));
            return (one.Low, high, (int)Math.Max(1.0, ten * (raw / ten > 5.0 ? 10.0 : raw / ten > 2.0 ? 5.0 : raw / ten > 1.0 ? 2.0 : 1.0)));
        }

        private bool Runs(int i, int value)
        {
            Tuning with = Tuning.Default;
            for (int j = 0; j < _numbers.Length; j++) with = with.With(_numbers[j].Name, j == i ? value : _now[j]);
            try { GameFactory.CreateSimulation(with); return true; }
            catch (Exception) { return false; }
        }

        /// <summary>The last value that the rules take on the way from the one that is set to this one.</summary>
        private int Furthest(int i, int to)
        {
            if (Runs(i, to)) return to;
            long good = _now[i], bad = to;
            while (Math.Abs(bad - good) > 1)
            {
                long middle = (good + bad) / 2;
                if (Runs(i, (int)middle)) good = middle; else bad = middle;
            }
            return (int)good;
        }

        /// <summary>To this value, or as near to it as the rules can go.</summary>
        public void Set(string name, int value) { Move(Array.FindIndex(_numbers, one => one.Name == name), value); }

        private void Move(int i, int value)
        {
            (int low, int high, _) = Slider(i);
            value = Math.Clamp(value, Math.Max(low, Free(i).From), Math.Min(high, Free(i).To));
            if (value == _now[i] || !Runs(i, value)) return;
            _now[i] = value;
            _free = null;
            _moved = true;
            _answer = "";
        }

        private (int From, int To) Free(int i)
        {
            _free ??= Enumerable.Range(0, _numbers.Length).Select(j => (Furthest(j, Slider(j).Low), Furthest(j, Slider(j).High))).ToArray();
            return _free[i];
        }

        /// <summary>By a few steps, always past the values that lie whole steps away from the game's own.</summary>
        private void Shift(int i, int by)
        {
            (_, _, int step) = Slider(i);
            double steps = ((double)_now[i] - _numbers[i].Value) / step;
            Move(i, (int)Math.Clamp(_numbers[i].Value + (long)(by > 0 ? Math.Floor(steps) + by : Math.Ceiling(steps) + by) * step, int.MinValue, int.MaxValue));
        }

        /// <summary>A world gets its numbers when it is made. So a new round begins, and stands there until the panel is closed.</summary>
        private void BeginWithThem()
        {
            _moved = false;
            if (Runner.Tried == null)
            {
                Kept.Leave(Runner);
                _folder = Settings.Folder;
                Settings.Folder = null;
            }
            Runner.Tried = Changed ? _numbers.Select((one, i) => (one, i)).Where(it => _now[it.i] != it.one.Value)
                .Aggregate(Tuning.Default, (all, it) => all.With(it.one.Name, _now[it.i])) : null;
            if (Runner.Tried == null)
            {
                Settings.Folder = _folder;
                Best.Load();
            }
            Runner.Restart(Runner.Seed);
            FirstTick();
        }

        /// <summary>A view draws nothing before it, and the panel would stand before a black window.</summary>
        private void FirstTick() { Runner.Take(new Tape { Seed = Runner.Seed, Tuning = Runner.Tape.Tuning, Ticks = 1 }); }

        /// <summary>How loud it is has nothing to do with the numbers, so that is kept in any case.</summary>
        private static void SaveSettings()
        {
            string folder = Settings.Folder;
            if (Now?.Runner.Tried != null) Settings.Folder = Now._folder;
            Settings.Save();
            Settings.Folder = folder;
        }

        private void PutBack()
        {
            _now = _numbers.Select(one => one.Value).ToArray();
            _free = null;
            _moved = true;
            _answer = "";
        }

        private void KeepThem()
        {
            IEnumerable<string> rows = _numbers.Select((one, i) => (one, now: _now[i])).Where(it => it.now != it.one.Value).Select(it => string.Create(CultureInfo.InvariantCulture,
                $"{{\"name\": {MiniJson.Quote(it.one.Name)}, \"words\": {MiniJson.Quote(it.one.Words)}, \"was\": {it.one.Value}, \"now\": {it.now}}}"));
            string text = "{\"utc\": " + MiniJson.Quote(DateTime.UtcNow.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", CultureInfo.InvariantCulture)) + ", \"numbers\": [" + string.Join(", ", rows) + "]}\n";
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(_file)));
                File.WriteAllText(_file + ".new", text, new UTF8Encoding(false));
                File.Move(_file + ".new", _file, true);
                _answer = KeptWords;
            }
            catch (Exception e)
            {
                GD.Print("the numbers were NOT written down: " + e.Message);
                _answer = NotKeptWords;
            }
        }

        // ------------------------------------------------------------ keys, mouse, gamepad
        private void Turn(Key key, InputEvent what)
        {
            if (what is InputEventKey held && held.Pressed && held.Echo && (held.PhysicalKeycode == Key.Left || held.PhysicalKeycode == Key.Right)) key = held.PhysicalKeycode;
            if (what is InputEventMouse mouse) { Point(mouse); return; }
            int rows = Here + Presses.Length;
            switch (key)
            {
                case Key.Escape: case Key.Backspace: GoOn(); break;
                case Key.Up: case Key.W: _row = (_row + rows - 1) % rows; break;
                case Key.Down: case Key.S: _row = (_row + 1) % rows; break;
                case Key.Left: case Key.A: if (_row < Here) Shift(_page * OnOnePage + _row, -1); break;
                case Key.Right: case Key.D: if (_row < Here) Shift(_page * OnOnePage + _row, 1); break;
                case Key.Space: case Key.Enter: case Key.KpEnter: if (_row < Here) GoOn(); else Do(Presses[_row - Here]); break;
            }
        }

        private void Point(InputEventMouse mouse)
        {
            if (_shown == 0f) return; // not drawn yet: nobody can mean a line of it, and _art still says where the pause has lain
            Vector2 at = _art.Stage.AffineInverse() * mouse.Position;
            InputEventMouseButton click = mouse as InputEventMouseButton;
            bool clicked = click != null && click.Pressed && click.ButtonIndex == MouseButton.Left;
            if (click != null && !click.Pressed) _grabbed = false;
            if (!_grabbed)
            {
                if (at.X < 0f || at.Y < 0f || at.X > Width || at.Y > Tall) { if (clicked) GoOn(); return; } // back into the game
                int row = Enumerable.Range(0, Here + Presses.Length).FirstOrDefault(i => at.Y >= Top(i) && at.Y < Top(i) + Deep(i), -1);
                if (row < 0) return;
                _row = row;
                if (!clicked) return;
                if (row >= Here) { Do(Presses[row - Here]); return; }
                _grabbed = true;
            }
            int i = _page * OnOnePage + _row;
            (int low, int high, int step) = Slider(i);
            double there = low + Math.Clamp((at.X - Edge) / (Width - 2f * Edge), 0f, 1f) * ((double)high - low), own = _numbers[i].Value;
            Move(i, (int)Math.Clamp(own + Math.Round((there - own) / step) * step, low, high));
        }

        private void Do(string press)
        {
            if (press == More) { _page = (_page + 1) % ((_numbers.Length - 1) / OnOnePage + 1); _row = Here; }
            else if (press == Back && Changed) PutBack();
            else if (press == Mine && Changed) KeepThem();
        }

        // ------------------------------------------------------------ how it looks
        /// <summary>Where a slider lies in the window, or one of the lines below them.</summary>
        public Rect2 PlaceOf(string name)
        {
            int i = Array.FindIndex(_numbers, one => one.Name == name) - _page * OnOnePage;
            int row = i >= 0 && i < Here ? i : Here + Array.IndexOf(Presses, name);
            return _art.Stage * new Rect2(Edge, Top(row), Width - 2f * Edge, Deep(row));
        }

        /// <summary>On each page the lines below the sliders lie at the same place, so that the mouse finds "More" where it has just clicked it.</summary>
        private float Top(int row) { return FirstSlider + (row < Here ? row * Slot : Mathf.Min(OnOnePage, _numbers.Length) * Slot + (row - Here) * Press + 8f); }

        private float Deep(int row) { return row < Here ? Slot : Press; }

        private void PaintTrying(Vector2 window)
        {
            float show = 1f - (1f - _shown) * (1f - _shown), scale = Mathf.Max(0.001f, Mathf.Min(window.X * 0.5f / Width, window.Y / Mathf.Max(540f, Tall + 28f)));
            _art.Begin(new Vector2(window.X - (Width + 14f - (1f - show) * 20f) * scale, (window.Y - Tall * scale) * 0.5f), scale);
            Rounded(new Rect2(0f, 0f, Width, Tall), 22f, new Color(_paper, show), 20);
            Color ink = new Color(_ink, show), soft = new Color(_ink, 0.62f * show);
            Say(TryLine, Edge, 33f, 20, Width - 2f * Edge, ink, HorizontalAlignment.Left, Art.Heavy);
            Say("Each change begins a new round", Edge, 51f, 12, Width - 2f * Edge, soft, HorizontalAlignment.Left, Art.Plain);
            for (int row = 0; row < Here; row++) PaintSlider(_page * OnOnePage + row, Top(row), row == _row, show);
            for (int i = 0; i < Presses.Length; i++)
            {
                bool here = _row == Here + i;
                float y = Top(Here + i), strong = Presses[i] == More || Changed ? 1f : 0.35f;
                if (here) Rounded(new Rect2(Edge - 10f, y, Width - 2f * Edge + 20f, Press - 2f), 12f, new Color(_ink, 0.11f * show));
                Say(Presses[i], Edge, y + 19f, 15, Width - 2f * Edge, new Color(_ink, strong * show), HorizontalAlignment.Left, Art.Heavy);
            }
            float foot = Top(Here + Presses.Length) + 24f;
            if (_answer != "") Say(_answer, Edge, foot, 13, Width - 2f * Edge, new Color(_ink, show), HorizontalAlignment.Left, Art.Heavy);
            else Say("Space  play with them      F2  come back here", Edge, foot, 12, Width - 2f * Edge, soft, HorizontalAlignment.Left, Art.Plain);
        }

        private void PaintSlider(int i, float top, bool here, float show)
        {
            Number one = _numbers[i];
            (int low, int high, _) = Slider(i);
            float line = top + 27f, long_ = Width - 2f * Edge;
            float At(int value) { return Edge + long_ * (float)(((double)value - low) / Math.Max(1.0, (double)high - low)); }
            if (here) Rounded(new Rect2(Edge - 10f, top - 2f, long_ + 20f, Slot - 1f), 12f, new Color(_ink, 0.11f * show));
            bool other = _now[i] != one.Value;
            float room = long_ - 44f;
            Say(one.Words, Edge, top + 13f, 13, room, new Color(_ink, (here ? 1f : 0.82f) * show), HorizontalAlignment.Left, Art.Heavy);
            Say(_now[i].ToString(CultureInfo.InvariantCulture), Width - Edge, top + 13f, 13, 42f, new Color(_ink, (other ? 1f : 0.6f) * show), HorizontalAlignment.Right, other ? Art.Heavy : Art.Plain);
            _sheet.DrawLine(new Vector2(Edge, line), new Vector2(Width - Edge, line), new Color(_ink, 0.12f * show), 4f, true); // where the rules cannot go it stays pale
            _sheet.DrawLine(new Vector2(At(Free(i).From), line), new Vector2(At(Free(i).To), line), new Color(_ink, 0.26f * show), 4f, true);
            float own = At(one.Value), now = At(_now[i]);
            if (other) _sheet.DrawLine(new Vector2(own, line), new Vector2(now, line), new Color(_glow, 0.8f * show), 4f, true);
            _sheet.DrawLine(new Vector2(own, line - 6f), new Vector2(own, line + 6f), new Color(_ink, 0.7f * show), 2f, true); // the value of the game
            _sheet.DrawCircle(new Vector2(now, line), here ? 7.5f : 6f, new Color(_glow, show), antialiased: true);
        }

        /// <summary>While other numbers than the game's own are played, a small sign says so.</summary>
        private void PaintOthers(Vector2 window)
        {
            _art.Begin(window, Mathf.Max(0.001f, Mathf.Min(window.X / 960f, window.Y / 540f)));
            Rounded(new Rect2(-152f, -34f, 142f, 24f), 12f, new Color(_paper, 0.8f));
            _sheet.DrawCircle(new Vector2(-139f, -22f), 3.5f, new Color(_glow, 1f), antialiased: true);
            Say("F2  your numbers", -129f, -17.5f, 13, 112f, _ink, HorizontalAlignment.Left, Art.Plain);
        }
    }
}
