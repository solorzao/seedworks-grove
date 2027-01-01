// Controls: C8 (boot smoke), C24 (scene safety).
// Rule: the game builds itself in code at startup. The boot scene holds this one node and nothing
// else, so there is no hand-made scene to corrupt or merge-conflict (principle P3: scenes change
// only through Godot, see tools/godot_setup.gd).

using System;
using System.IO;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Boot : Node
    {
        // Every name that Godot is given lives in a field like these. One that is made while the game
        // runs can crash or freeze Godot 4.8.0, rarely and at random (fault 2 in the studio's
        // docs/engine-seams.md).
        private static readonly StringName RunnerName = "SimRunner";
        private static readonly StringName ViewName = "SketchView";
        private static readonly StringName OverlayName = "DebugOverlay";
        private static readonly StringName FrameName = "Frame";
        private static readonly StringName ReporterName = "BugReporter";
        private static readonly StringName PulseName = "Pulse";

        /// <summary>What the game is told on its command line: the values to play (TuningSource), where bug reports go (BugReporter).</summary>
        public string[] Arguments;

        public Boot()
        {
            LogBuffer.Install(); // before anything else can go wrong
            Arguments = CommandLine();
        }

        public override void _Ready()
        {
            RenderingServer.SetDefaultClearColor(Colors.Black);
            ShowIcon();
            Curtain.Before(this, Build); // a person sees the name of the game meanwhile
        }

        private void Build()
        {
            SimRunner runner = new SimRunner();
            runner.Name = RunnerName;
            runner.Arguments = Arguments;
            AddChild(runner);
            Settings.Begin(); // before the view: it may ask for the best score

            SketchView view = new SketchView();
            view.Name = ViewName;
            view.Runner = runner;
            AddChild(view); // after the runner, so a frame draws the state that same frame reached

            DebugOverlay overlay = new DebugOverlay();
            overlay.Name = OverlayName;
            overlay.Runner = runner;
            AddChild(overlay);

            Frame frame = new Frame();
            frame.Name = FrameName;
            frame.Runner = runner;
            AddChild(frame); // after the view, so the keys of the pause come here first

            BugReporter reporter = new BugReporter();
            reporter.Name = ReporterName;
            reporter.Runner = runner;
            reporter.Arguments = Arguments;
            AddChild(reporter); // after the runner, so the picture shows the state it reports

            Pulse pulse = new Pulse();
            pulse.Name = PulseName;
            pulse.Runner = runner;
            AddChild(pulse);

            // Godot's own code made some sixty names while it loaded the classes above, and nobody holds them any more. .NET
            // frees them now, while the game waits, and not at some moment while it runs (fault 2 again).
            GC.Collect();
            GC.WaitForPendingFinalizers();
        }

        /// <summary>The window shows Assets/Art/icon.svg, when there is one. A finished program shows its icon without this, too.</summary>
        private static void ShowIcon()
        {
            using Stream file = typeof(Boot).Assembly.GetManifestResourceStream("Art/icon");
            if (file == null) return;
            using StreamReader reader = new StreamReader(file);
            using Image image = new Image();
            if (image.LoadSvgFromString(reader.ReadToEnd(), 2f) == Error.Ok) DisplayServer.SetIcon(image); // else the checks say what is wrong
        }

        /// <summary>
        /// The words the game was started with, without those that Godot took for itself. They belong
        /// behind a `--`; one that stands before it was meant just the same.
        /// </summary>
        public static string[] CommandLine()
        {
            string[] before = OS.GetCmdlineArgs();
            string[] behind = OS.GetCmdlineUserArgs();
            string[] all = new string[before.Length + behind.Length];
            before.CopyTo(all, 0);
            behind.CopyTo(all, before.Length);
            return all;
        }
    }
}
