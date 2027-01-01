// For slow.py beside it, which lays this file into the project that draws the looks. Both go when it is known why two looks ran at one picture a second.
//
//   godot --path <project> --fixed-fps 60 --script res://Assets/Game/StudioSlow.cs -- <file: what a STYLE.txt says> <seconds> [bare] [apart] [hidden]
//
// The scene begins as tools/godot_styles.cs begins it. bare: what the style lays over the finished picture is taken off. apart: nothing is shown in the window.
// hidden: the window is put away for the first half of the time. First it says how long the first picture took, for with that the card makes ready most of what it
// needs. Then for each second behind it how many pictures were drawn, how often Godot's loop turned, for how many things the card had to make ready something
// new, whether that was still going on behind the pictures, and whether Godot takes the window for one that somebody can see: else it draws only when it has
// something to clear away.

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Threading.Tasks;
using Godot;

namespace Game.Runtime
{
    public sealed partial class StudioSlow : SceneTree
    {
        private static readonly RenderingServer.RenderingInfo[] Kinds = { RenderingServer.RenderingInfo.PipelineCompilationsCanvas, RenderingServer.RenderingInfo.PipelineCompilationsMesh,
            RenderingServer.RenderingInfo.PipelineCompilationsSurface, RenderingServer.RenderingInfo.PipelineCompilationsDraw, RenderingServer.RenderingInfo.PipelineCompilationsSpecialization };

        private long _began, _ended;
        private int _drawn;
        private double _longest, _within; // the picture that took longest, and how much of that was drawing

        public override void _Initialize() { _ = Go(OS.GetCmdlineUserArgs()); }

        private async Task Go(string[] told)
        {
            int code = 1;
            try
            {
                bool bare = told.Contains("bare"), apart = told.Contains("apart"), hidden = told.Contains("hidden");
                int most = int.Parse(told[1]);
                Style.Wear(File.ReadAllText(told[0]));
                RenderingServer.SetDefaultClearColor(Colors.Black);
                SimRunner runner = new SimRunner();
                Stage stage = (Stage)Activator.CreateInstance(Type.GetType("Game.Runtime.Scene", true));
                stage.Runner = runner;
                SubViewport view = new SubViewport { Size = new Vector2I(1920, 1080), OwnWorld3D = true, RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled };
                Root.AddChild(runner);
                view.AddChild(stage);
                Root.AddChild(view);
                for (int i = 0; i < 40; i++) await ToSignal(this, SceneTree.SignalName.ProcessFrame);
                foreach (Node one in stage.GetChildren())
                    if (bare && one is Over or BackBufferCopy) one.Free();

                ulong[] before = Made(), made = before, then = before;
                List<int> drawn = new List<int>(), turns = new List<int>(), news = new List<int>(), seen = new List<int>(), behind = new List<int>();
                int turned = 0;
                double first = 0.0;
                if (apart) RenderingServer.RenderLoopEnabled = false;
                else
                {
                    RenderingServer.FramePreDraw += Begins;
                    RenderingServer.FramePostDraw += Ends;
                    view.RenderTargetUpdateMode = SubViewport.UpdateMode.Always;
                }
                long last = Last();
                _ended = Stopwatch.GetTimestamp();
                for (Stopwatch all = Stopwatch.StartNew(); drawn.Count < most;)
                {
                    await ToSignal(this, SceneTree.SignalName.ProcessFrame);
                    turned++;
                    if (apart)
                    {
                        RenderingServer.ViewportSetUpdateMode(view.GetViewportRid(), RenderingServer.ViewportUpdateMode.Once);
                        Begins();
                        RenderingServer.ForceDraw(false, 1.0 / 60.0);
                        Ends();
                    }
                    if (first == 0.0)
                    {
                        if (_drawn == 0 && all.Elapsed.TotalSeconds < 30.0) continue;
                        first = all.Elapsed.TotalSeconds;
                        then = made = Made();
                        if (hidden) DisplayServer.WindowSetMode(DisplayServer.WindowMode.Minimized);
                        GD.Print("@ begins");
                        (_drawn, turned, _longest, _within, _ended) = (0, 0, 0.0, 0.0, Stopwatch.GetTimestamp());
                        all.Restart();
                        continue;
                    }
                    bool done = WorkerThreadPool.IsTaskCompleted(last);
                    int noticed = drawn.Count;
                    for (; drawn.Count < most && all.Elapsed.TotalSeconds >= drawn.Count + 1; (_drawn, turned) = (0, 0)) // one picture can last longer than a second
                    {
                        ulong[] now = Made();
                        drawn.Add(_drawn); turns.Add(turned); news.Add((int)(Sum(now) - Sum(made))); seen.Add(DisplayServer.WindowCanDraw() ? 1 : 0); behind.Add(done ? 0 : 1);
                        made = now;
                        if (hidden && drawn.Count == most / 2) DisplayServer.WindowSetMode(DisplayServer.WindowMode.Windowed);
                    }
                    if (done && drawn.Count > noticed) { WorkerThreadPool.WaitForTaskCompletion(last); last = Last(); }
                }
                GD.Print("@ slow " + JsonSerializer.Serialize(new Dictionary<string, object>
                {
                    ["drawn"] = drawn, ["turns"] = turns, ["news"] = news, ["seen"] = seen, ["behind"] = behind, ["before"] = before, ["then"] = then, ["after"] = made,
                    ["first"] = Math.Round(first, 2), ["longest"] = Math.Round(_longest, 2), ["within"] = Math.Round(_within, 2), ["view"] = new[] { view.Size.X, view.Size.Y }, ["scale"] = Math.Round(view.Scaling3DScale, 3),
                    ["edges"] = view.Msaa3D.ToString(), ["window"] = new[] { Root.Size.X, Root.Size.Y }, ["card"] = RenderingServer.GetVideoAdapterName(),
                }));
                WorkerThreadPool.WaitForTaskCompletion(last);
                code = 0;
            }
            catch (Exception e) { GD.PushError("slow: " + e); }
            Quit(code);
        }

        private void Begins() { _began = Stopwatch.GetTimestamp(); }

        private void Ends()
        {
            long now = Stopwatch.GetTimestamp();
            double took = Stopwatch.GetElapsedTime(_ended, now).TotalSeconds;
            if (took > _longest) (_longest, _within) = (took, Stopwatch.GetElapsedTime(_began, now).TotalSeconds);
            _ended = now;
            _drawn++;
        }

        /// <summary>Something for Godot's helpers that is nothing. It gets its turn when everything has had it that they were to make ready for the card before.</summary>
        private static long Last() { return WorkerThreadPool.AddTask(Callable.From(() => { })); }

        private static ulong[] Made() { return Kinds.Select(one => RenderingServer.GetRenderingInfo(one)).ToArray(); }

        private static ulong Sum(ulong[] some) { return some.Aggregate(0UL, (sum, one) => sum + one); }
    }
}
