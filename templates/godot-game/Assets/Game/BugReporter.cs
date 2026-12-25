// Controls: C21 (bug-to-regression).
// Rule: a bug report is a replayable bundle, not a description. F9 pauses the game, asks for a
// one-line note, and writes <bugs folder>/<utc-timestamp>/:
//   screenshot.png  what the tester saw (taken before the dialog appears)
//   tape.json       seed + every Command so far: replay with
//                   dotnet run --project SimTests -- --replay=bugs/<id>/tape.json
//   state.json      tick, seed, hash and the canonical state text at report time
//   log.txt         the last lines of Godot's console before F9 (LogBuffer)
//   meta.json       note, seed, tick, state hash, Godot version, UTC time, git commit, picture
// meta.json's stateHash must equal the STATE_HASH printed by the replay: if it does not, the bug is
// outside the simulation (view/input), and meta says so.
// Nothing is written before Enter, so a report that is cancelled leaves nothing behind.
// The game may run in a copy that is thrown away afterwards (godot_run.py play). So the one who
// starts it says where the bundles go and which commit it is: --bugs=<folder> --commit=<text>.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class BugReporter : CanvasLayer
    {
        public const string BugsArg = "--bugs=";
        public const string CommitArg = "--commit=";

        private static readonly StringName PanelStyle = "panel";
        private static readonly Theme TextSize = new Theme();
        private static readonly StyleBoxFlat Frame = new StyleBoxFlat { BgColor = new Color(0.2f, 0.2f, 0.26f), BorderColor = new Color(0.6f, 0.6f, 0.65f) };

        public SimRunner Runner;

        /// <summary>The command line of the game. It can say where bundles go and which commit is played.</summary>
        public string[] Arguments = Boot.CommandLine();

        private bool _open;
        private DateTime _began;
        private ulong _showAtFrame;
        private List<string> _log;
        private Image _picture;

        private CenterContainer _dialog;
        private PanelContainer _box;
        private LineEdit _note;
        private Label _problem;
        private Vector2 _window;

        public override void _Ready()
        {
            Layer = 101; // above the debug line
            ProcessMode = ProcessModeEnum.Always; // also while a game has paused itself
            BuildDialog();
        }

        public override void _Process(double delta)
        {
            if (_open)
            {
                if (InputSource.Pressed(GameKey.Cancel)) Close();
                else if (_dialog.Visible) FitToWindow();
                else if (Engine.GetProcessFrames() >= _showAtFrame) ShowDialog();
                return;
            }
            // No bug report from a game that is not playing (SimRunner.Blocked): there is nothing to replay.
            if (Runner != null && !Runner.Blocked && InputSource.Pressed(GameKey.BugReport)) Begin();
        }

        private void Begin()
        {
            Runner.Paused = true;
            _open = true;
            _began = DateTime.UtcNow;
            _log = LogBuffer.Snapshot(); // now: a game that goes on printing errors would soon push out what came before F9
            _showAtFrame = Engine.GetProcessFrames() + 1; // by then this frame, the state that is reported, is on screen
        }

        private void ShowDialog()
        {
            _picture = TakePicture(); // before the dialog is there
            _note.Text = string.Empty;
            _problem.Visible = false;
            _dialog.Visible = true;
            FitToWindow();
            _note.GrabFocus();
            _note.Edit(); // with an arrow key held down, the focus alone does not let anyone type
        }

        private void Close()
        {
            _open = false;
            _dialog.Visible = false;
            if (_picture != null) _picture.Dispose();
            _picture = null;
            InputSource.IgnoreHeldKeys(); // the last letters of the note can still be down
            Runner.Paused = false;
        }

        private void Save()
        {
            if (!_dialog.Visible) return; // Enter and the button at the same moment
            string dir = null;
            try
            {
                dir = NewFolder();
                Write(dir);
            }
            catch (Exception e)
            {
                try { if (dir != null) Directory.Delete(dir, true); } catch (Exception) { /* leave it; harmless */ }
                // The dialog stays, so the note is not lost.
                _problem.Text = "Not saved: " + e.Message;
                _problem.Visible = true;
                GD.Print("Bug bundle NOT written: " + e.Message);
                return;
            }
            GD.Print("Bug bundle written: " + dir);
            Close();
        }

        private string NewFolder()
        {
            string bugs = Path.GetFullPath(BugsFolder(Arguments));
            DateTime time = _began;
            string dir;
            do
            {
                dir = Path.Combine(bugs, time.ToString("yyyyMMdd'T'HHmmss'Z'", CultureInfo.InvariantCulture));
                time = time.AddSeconds(1); // never write into a bundle that is there
            }
            while (Directory.Exists(dir));
            Directory.CreateDirectory(dir);
            return dir;
        }

        private void Write(string dir)
        {
            UTF8Encoding utf8 = new UTF8Encoding(false);
            World world = Runner.World;
            string hash = world.StateHash();
            string tick = world.Tick.ToString(CultureInfo.InvariantCulture);
            string seed = world.Seed.ToString(CultureInfo.InvariantCulture);
            if (_picture != null) File.WriteAllBytes(Path.Combine(dir, "screenshot.png"), _picture.SavePngToBuffer());

            File.WriteAllText(Path.Combine(dir, "tape.json"), Runner.Tape.ToJson(), utf8);

            StringBuilder state = new StringBuilder();
            state.Append("{\n  \"tick\": ").Append(tick).Append(",\n  \"seed\": ").Append(seed);
            state.Append(",\n  \"hash\": ").Append(MiniJson.Quote(hash));
            state.Append(",\n  \"canonical\": ").Append(MiniJson.Quote(world.CanonicalState())).Append("\n}\n");
            File.WriteAllText(Path.Combine(dir, "state.json"), state.ToString(), utf8);

            File.WriteAllText(Path.Combine(dir, "log.txt"), string.Join("\n", _log), utf8);

            StringBuilder meta = new StringBuilder();
            meta.Append("{\n");
            meta.Append("  \"note\": ").Append(MiniJson.Quote(_note.Text)).Append(",\n");
            meta.Append("  \"seed\": ").Append(seed).Append(",\n");
            meta.Append("  \"tick\": ").Append(tick).Append(",\n");
            meta.Append("  \"stateHash\": ").Append(MiniJson.Quote(hash)).Append(",\n");
            meta.Append("  \"godotVersion\": ").Append(MiniJson.Quote(GodotVersion())).Append(",\n");
            meta.Append("  \"utc\": ").Append(MiniJson.Quote(DateTime.UtcNow.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", CultureInfo.InvariantCulture))).Append(",\n");
            meta.Append("  \"gitCommit\": ").Append(MiniJson.Quote(Commit(Arguments))).Append(",\n");
            meta.Append("  \"screenshot\": ").Append(MiniJson.Quote(_picture != null ? "screenshot.png" : "none, the game had no window")).Append("\n");
            meta.Append("}\n");
            File.WriteAllText(Path.Combine(dir, "meta.json"), meta.ToString(), utf8);
        }

        /// <summary>Where the bundles go: --bugs=, else the folder `bugs` of the project.</summary>
        public static string BugsFolder(string[] args)
        {
            return ValueOf(args, BugsArg) ?? ProjectSettings.GlobalizePath("res://bugs");
        }

        /// <summary>The commit that is played: --commit=, else "unknown".</summary>
        public static string Commit(string[] args)
        {
            return ValueOf(args, CommitArg) ?? "unknown";
        }

        private static string ValueOf(string[] args, string name)
        {
            for (int i = 0; args != null && i < args.Length; i++)
                if (args[i] != null && args[i].StartsWith(name, StringComparison.Ordinal) && args[i].Length > name.Length) return args[i].Substring(name.Length);
            return null;
        }

        /// <summary>What is on screen now, or null when there is no window.</summary>
        private Image TakePicture()
        {
            if (DisplayServer.GetName() == "headless") return null;
            using (ViewportTexture screen = GetViewport().GetTexture()) return screen.GetImage();
        }

        /// <summary>As game.json and the build write it, such as 4.8.0.</summary>
        private static string GodotVersion()
        {
            using (Godot.Collections.Dictionary version = Engine.GetVersionInfo())
            {
                string number = version["major"].AsInt32() + "." + version["minor"].AsInt32() + "." + version["patch"].AsInt32();
                string status = version["status"].AsString();
                return status == "stable" ? number : number + "-" + status;
            }
        }

        // ------------------------------------------------------------ the dialog
        private void BuildDialog()
        {
            Label question = new Label();
            question.Text = "Bug report - describe what went wrong, then press Enter (Esc cancels)";
            question.AutowrapMode = TextServer.AutowrapMode.WordSmart;

            _note = new LineEdit();
            _note.MaxLength = 200;
            _note.KeepEditingOnTextSubmit = true;
            _note.TextSubmitted += text => Save();

            _problem = new Label();
            _problem.AutowrapMode = TextServer.AutowrapMode.WordSmart;
            _problem.Modulate = new Color(1f, 0.5f, 0.4f);

            HBoxContainer buttons = new HBoxContainer();
            buttons.AddChild(NewButton("Save bundle", Save));
            buttons.AddChild(NewButton("Cancel", Close));

            VBoxContainer rows = new VBoxContainer();
            rows.AddChild(question);
            rows.AddChild(_note);
            rows.AddChild(_problem);
            rows.AddChild(buttons);

            Frame.SetBorderWidthAll(2);
            Frame.SetContentMarginAll(12);
            _box = new PanelContainer();
            _box.Theme = TextSize;
            _box.AddThemeStyleboxOverride(PanelStyle, Frame);
            _box.AddChild(rows);

            _dialog = new CenterContainer();
            _dialog.SetAnchorsPreset(Control.LayoutPreset.FullRect);
            _dialog.Visible = false;
            _dialog.AddChild(_box);
            AddChild(_dialog);
        }

        private static Button NewButton(string text, Action pressed)
        {
            Button button = new Button();
            button.Text = text;
            button.FocusMode = Control.FocusModeEnum.None; // the note keeps the keyboard
            button.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
            button.Pressed += pressed;
            return button;
        }

        private void FitToWindow()
        {
            Vector2 window = _dialog.GetViewportRect().Size;
            if (window == _window) return;
            _window = window;
            int size = Mathf.Clamp((int)Mathf.Min(window.X / 71f, window.Y / 40f), 12, 48); // 18 in a window of 1280 x 720
            TextSize.DefaultFontSize = size;
            _box.CustomMinimumSize = new Vector2(Mathf.Min(window.X * 0.94f, size * 38f), 0f);
        }
    }
}
