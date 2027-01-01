// Measures a game from before there was Assets/Game/Pulse.cs, and writes the same lines: docs/plans/2027-01-01-how-a-game-runs.md names them.
//
// Controls: none of its own. Principle: P5.
// tools/pulse.py puts it into its own copy of such a game, and tools/godot_pulse.gd adds it when the seconds begin that count. It is in no game, and in
// no finished program. How long the rules take and where one is it cannot know, and leaves out.

using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using Godot;

namespace Game.Runtime
{
    public sealed partial class StudioPulse : Node
    {
        private static readonly StringName Shown = "studio_tick"; // godot_tape.cs says there how far the game is
        private static readonly double[] Frames = new double[8192], Cpu = new double[8192], Gpu = new double[8192];

        private StreamWriter _to;
        private Rid _window;
        private bool _card;
        private int _count;
        private long _began, _frame, _drawing, _thrown;
        private TimeSpan _worked;
        private Process _own;

        public override void _Ready()
        {
            ProcessPriority = int.MinValue; // a frame begins here
            _own = Process.GetCurrentProcess();
            _to = new StreamWriter(System.Environment.GetEnvironmentVariable("STUDIO_PULSE")) { AutoFlush = true };
            _window = GetTree().Root.GetViewportRid();
            RenderingServer.ViewportSetMeasureRenderTime(_window, true);
            RenderingServer.FramePreDraw += () => _drawing = Stopwatch.GetTimestamp();
            string card = RenderingServer.GetVideoAdapterName();
            _card = RenderingServer.GetVideoAdapterType() != RenderingDevice.DeviceType.Cpu && !card.Contains("llvmpipe");
            Vector2I size = DisplayServer.WindowGetSize();
            _to.WriteLine(FormattableString.Invariant($"{{\"pulse\": 1, \"computer\": {Json.Stringify(OS.GetProcessorName())}, \"cores\": {System.Environment.ProcessorCount}, ")
                + FormattableString.Invariant($"\"card\": {Json.Stringify(card)}, \"real_card\": {(_card ? "true" : "false")}, \"window\": [{size.X}, {size.Y}], \"sync\": false, \"debug\": true}}"));
            Begin();
        }

        private void Begin()
        {
            _own.Refresh();
            (_worked, _thrown, _count) = (_own.TotalProcessorTime, GC.GetTotalAllocatedBytes(), 0);
            _began = _frame = _drawing = Stopwatch.GetTimestamp();
        }

        private static double Milliseconds(long ticks) { return ticks * 1000.0 / Stopwatch.Frequency; }

        private static double Middle(double[] of, int count, double part)
        {
            Array.Sort(of, 0, count);
            return of[(int)((count - 1) * part)];
        }

        public override void _Process(double delta)
        {
            long now = Stopwatch.GetTimestamp();
            if (_count < Frames.Length)
            {
                Frames[_count] = Milliseconds(now - _frame);
                Cpu[_count] = Milliseconds(Math.Max(0L, _drawing - _frame)) + RenderingServer.ViewportGetMeasuredRenderTimeCpu(_window) + RenderingServer.GetFrameSetupTimeCpu();
                Gpu[_count++] = RenderingServer.ViewportGetMeasuredRenderTimeGpu(_window);
            }
            _frame = now;
            double took = Milliseconds(now - _began);
            if (took < 1000.0) return;
            long thrown = GC.GetTotalAllocatedBytes() - _thrown;
            _own.Refresh();
            double fps = _count * 1000.0 / took, slow = Middle(Frames, _count, 1.0), cpu = Middle(Cpu, _count, 0.5), gpu = Middle(Gpu, _count, 0.5);
            double share = (_own.TotalProcessorTime - _worked).TotalMilliseconds / took / System.Environment.ProcessorCount * 100.0;
            string card = _card ? Math.Min(100.0, gpu * fps / 10.0).ToString("0.0", CultureInfo.InvariantCulture) : "null";
            _to.WriteLine(FormattableString.Invariant($"{{\"at\": {Time.GetTicksMsec() / 1000}, \"tick\": {Engine.Singleton.GetMeta(Shown, 0).AsInt32()}, \"fps\": {fps:0.0}, \"slow\": {slow:0.0}, \"cpu_ms\": {cpu:0.00}, ")
                + FormattableString.Invariant($"\"gpu_ms\": {gpu:0.00}, \"cpu\": {share:0.0}, \"gpu\": {card}, \"memory\": {_own.WorkingSet64 / 1048576}, ")
                + FormattableString.Invariant($"\"graphics\": {(long)(Performance.GetMonitor(Performance.Monitor.RenderVideoMemUsed) / 1048576.0)}, \"draws\": {(long)Performance.GetMonitor(Performance.Monitor.RenderTotalDrawCallsInFrame)}, ")
                + FormattableString.Invariant($"\"triangles\": {(long)Performance.GetMonitor(Performance.Monitor.RenderTotalPrimitivesInFrame)}, \"nodes\": {(long)Performance.GetMonitor(Performance.Monitor.ObjectNodeCount)}, ")
                + FormattableString.Invariant($"\"garbage\": {(long)(thrown / 1024.0 / took * 1000.0)}}}"));
            Begin();
        }
    }
}
