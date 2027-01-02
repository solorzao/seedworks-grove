// What a person sees until the game is there: its name, on the dark ground that a finished program begins with. In the program it stands at once, and behind
// it the view builds its world, which takes a moment in three dimensions, and the first picture is drawn. Then it fades, and the first tick is made.
// It is there again when a game goes on that was closed after hours of play, and says so.
//
// The first time on a computer the first picture takes long: the system makes everything that draws this game ready for the graphics card and keeps it
// for the next time. On a Mac those are 12 to 20 seconds for a large scene, and nothing new can be shown meanwhile. So a sentence stands below the
// name then, from the first picture on. A line in the person's own folder (Settings.cs) says for which card and which version of the game it is done.
//
// Boot.cs calls it: Curtain.Before(this, Build). Without a person, in tests and for pictures, there is none, and everything is there at once.

using System;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Curtain : CanvasLayer
    {
        private const float Fades = 0.35f; // seconds

        private const string Ready = "Getting everything ready. This takes longer only the first time.", Back = "Going back to where you were";

        /// <summary>The file with that line. A sketch has its own, as it has for the best score.</summary>
        internal static readonly string Done = Best.Name.Replace("best", "ready");

        private static readonly string Title = ProjectSettings.GetSetting("application/config/name").AsString();
        private static readonly Color Ground = new Color("181c26"), Ink = new Color("f6efdf"); // the ground is that of tools/godot_program.gd

        private readonly Node2D _sheet = new Node2D();
        private Art _art;
        private Action _build;
        private int _frames, _whole; // since when it stands there, and frames in which all behind it was there
        private float _shown = 1f, _word; // how much of it is there, and of the line below the name
        private bool _first; // nothing of this game has been drawn on this computer yet

        /// <summary>The line below the name, or "".</summary>
        internal string Says { get; private set; } = "";

        /// <summary>The curtain is there, and behind it all is built that Boot has to build. Without a person it is only built.</summary>
        public static void Before(Node boot, Action build)
        {
            if (Settings.PersonPlays()) Hang(boot, build, Settings.Own); else build();
        }

        /// <summary>The folder is asked for here, for Settings knows only when all is built whether anything is kept.</summary>
        internal static Curtain Hang(Node boot, Action build, string folder = null)
        {
            Curtain made = new Curtain { _build = build, _first = folder != null && Settings.Read(Done, folder) != Here() };
            if (made._first) (made.Says, made._word) = (Ready, 1f);
            boot.AddChild(made);
            return made;
        }

        /// <summary>This card, this system and this version of the game. With any other one all has to be made ready again.</summary>
        private static string Here()
        {
            return RenderingServer.GetVideoAdapterName() + "; " + OS.GetName() + " " + OS.GetVersion() + "; " + typeof(Curtain).Assembly.ManifestModule.ModuleVersionId + "\n";
        }

        public override void _Ready()
        {
            Layer = 95; // above the pause
            ProcessMode = ProcessModeEnum.Always;
            _art = new Art(_sheet);
            _sheet.Draw += Paint;
            AddChild(_sheet);
        }

        public override void _Process(double delta)
        {
            if (_build != null)
            {
                if (++_frames < 3) return; // now it is really seen
                Action build = _build;
                _build = null;
                build();
            }
            SimRunner runner = Frame.Now?.Runner;
            if (runner == null) return;
            bool comes = Frame.Now.Comes;
            if (comes && _shown < 1f) (_shown, _whole) = (1f, 0); // "Back to where you were"
            if (comes && Says != Back) (Says, _word) = (Back, 0f);
            if (!comes && _first && Says != Ready) (Says, _word) = (Ready, 1f);
            _word = comes ? Mathf.Min(1f, _word + (float)delta * 2f) : _word;
            _whole = comes ? 0 : _whole + 1;
            GetViewport().Disable3D = comes || _first && _whole < 2; // nobody sees it, and the way back takes half as long. And the sentence has to be seen before the long picture
            if (_whole > 2)
            {
                if (_first) Settings.Write(Done, Here()); // the first picture is drawn
                _first = false;
                _shown = Mathf.Max(0f, _shown - Mathf.Min((float)delta, 0.12f) / Fades); // a slow one does not take the curtain away at once
            }
            if (_shown == 0f) (Says, _word) = ("", 0f);
            runner.Waits = _shown == 1f;
            Visible = _shown > 0f;
            if (Visible) _sheet.QueueRedraw();
        }

        private void Paint()
        {
            Vector2 window = _sheet.GetViewportRect().Size;
            float scale = Mathf.Max(0.001f, Mathf.Min(window.X / Stage.W, window.Y / Stage.H)), wide = Art.Heavy.GetStringSize(Title, HorizontalAlignment.Left, -1f, 52).X;
            _art.Begin((window - new Vector2(Stage.W, Stage.H) * scale) * 0.5f, scale);
            _sheet.DrawRect(_art.Window, new Color(Ground, _shown));
            _art.Write(Title, new Vector2(Stage.W * 0.5f, 268f), (int)(52f * Mathf.Min(1f, 860f / Mathf.Max(1f, wide))), new Color(Ink, _shown), HorizontalAlignment.Center, Art.Heavy);
            if (_word <= 0f) return;
            Color soft = new Color(Ink, 0.7f * _shown * _word);
            _art.Write(Says, new Vector2(Stage.W * 0.5f, 316f), 19, soft, HorizontalAlignment.Center, Art.Plain);
            if (Says != Back) return;
            float part = Frame.Now.Comes ? Frame.Now.Runner.Part : 1f;
            _sheet.DrawLine(new Vector2(380f, 344f), new Vector2(580f, 344f), new Color(soft, soft.A * 0.25f), 3f, true);
            if (part > 0.01f) _sheet.DrawLine(new Vector2(380f, 344f), new Vector2(380f + 200f * part, 344f), soft, 3f, true);
        }
    }
}
