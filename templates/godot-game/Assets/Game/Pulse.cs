// Controls: C21 (bug-to-regression).
// What a game measures of itself, once a second: how many pictures it shows, what the processor, the graphics card and the memory have to do with it,
// and how much is drawn. The names of the numbers and what each means stand in the studio's docs/plans/2027-01-01-how-a-game-runs.md.
//
//   F1                    shows and hides the board at the left, in a finished program too. STUDIO_BOARD=1: it is there from the beginning
//   STUDIO_PULSE=<file>   one line of JSON for each second goes there, and a last one when the window closes, and beside it the recording of the round
//                         with the slowest second, for its picture: how.tape.json beside how.jsonl. A finished program writes nothing
//   F9                    a bug report takes the last half minute along (Lately)
//
// Boot.cs adds it, and nothing in a game has to know of it. SimRunner.cs says how long the rules took. Frames are timed by the clock and not by Godot's
// delta, which is cut off when a frame takes long. In the frame it only reads counters into arrays that are there already. What takes longer, asking the
// system for the memory and writing the line, another thread does once a second. Where nobody plays and nobody asked, as in a test, it does nothing.
//
// A second in which the game stood still (the pause, the curtain, a window made small) is idle and counts for nothing.

using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using Game.Sim;
using Godot;

namespace Game.Runtime
{
    public sealed partial class Pulse : CanvasLayer
    {
        public const string FileName = "STUDIO_PULSE", BoardName = "STUDIO_BOARD";
        public const int Kept = 30; // seconds: what the curve shows and a bug report takes along
        private const int Most = 4096; // frames in one second
        private const double Mega = 1024.0 * 1024.0;

        /// <summary>One second.</summary>
        public struct Second
        {
            public int At, Tick, Draws, Nodes;
            public int Lost, Resources, Objects; // nodes that are in no picture any more; pictures, sounds, shapes and materials; and all that Godot counts
            public double Fps, Slow, CpuMs, GpuMs, RulesMs; // the slowest frame, and what one frame or one step of the rules takes, in milliseconds
            public double Cpu, Gpu; // percent of the whole processor, and of the time. Gpu is below 0 where no graphics card draws
            public long Memory, Graphics, Triangles, Garbage; // megabytes, megabytes, triangles in a frame, kilobytes a second
            public double Fresh; // megabytes that the code has made since C# cleared away last: nobody knows yet what of it is rubbish
            public string Where;
            public bool Idle, Last;

            /// <summary>The line of the file.</summary>
            public string Json()
            {
                static string As(FormattableString words) { return words.ToString(CultureInfo.InvariantCulture); }
                return As($"{{\"at\": {At}, \"tick\": {Tick}, \"fps\": {Fps:0.0}, \"slow\": {Slow:0.0}, \"cpu_ms\": {CpuMs:0.00}, \"gpu_ms\": {GpuMs:0.00}, ")
                    + As($"\"rules_ms\": {RulesMs:0.000}, \"cpu\": {Cpu:0.0}, \"gpu\": ") + (Gpu < 0 ? "null" : As($"{Gpu:0.0}"))
                    + As($", \"memory\": {Memory}, \"graphics\": {Graphics}, \"draws\": {Draws}, \"triangles\": {Triangles}, \"nodes\": {Nodes}, \"lost\": {Lost}, \"resources\": {Resources}, \"objects\": {Objects}, ")
                    + As($"\"garbage\": {Garbage}, \"fresh\": {Fresh:0.0}")
                    + (string.IsNullOrEmpty(Where) ? "" : ", \"where\": " + MiniJson.Quote(Where)) + (Idle ? ", \"idle\": true" : "") + (Last ? ", \"last\": true" : "") + "}";
            }
        }

        // SimRunner adds to these: how long the steps of the rules took, by the Stopwatch, and how many there were.
        internal static long RulesTook;
        internal static int RulesSteps;

        /// <summary>The one of the game that runs.</summary>
        public static Pulse Now { get; private set; }

        public SimRunner Runner;

        /// <summary>Is there a graphics card that draws, and not the processor?</summary>
        public static bool RealCard { get; private set; }

        private readonly double[] _frames = new double[Most], _cpu = new double[Most], _gpu = new double[Most];
        private readonly Second[] _lately = new Second[Kept]; // the newest at (_meter.Done - 1) % Kept
        private int _seconds, _count;
        private bool _measures, _idle, _told, _hasWindow;
        private long _began, _ends, _frame, _drawing; // by the Stopwatch
        private Rid _window;
        private string _file;
        private (double Fps, double Slow) _slowest = (double.MaxValue, 0.0);
        private Tape _slowestTape; // somebody can begin several rounds, and a tick is one of a round
        private readonly Meter _meter = new Meter();

        public override void _Ready()
        {
            Now = this;
            Layer = 99; // above the game, its pause and its curtain, and below the debug line
            ProcessMode = ProcessModeEnum.Always;
            ProcessPriority = int.MinValue; // a frame begins here
            _file = OS.HasFeature("template") ? "" : OS.GetEnvironment(FileName);
            MakeBoard();
            if (OS.GetEnvironment(BoardName) == "1") Shown = true;
            if (Shown || _file != "" || Settings.PersonPlays()) Measure();
        }

        /// <summary>From now on it measures.</summary>
        private void Measure()
        {
            if (_measures) return;
            _measures = true;
            _window = GetTree().Root.GetViewportRid();
            _hasWindow = DisplayServer.GetName() != "headless"; // that one says it can never draw
            string card = RenderingServer.GetVideoAdapterName();
            RealCard = IsCard(card, RenderingServer.GetVideoAdapterType() == RenderingDevice.DeviceType.Cpu);
            RenderingServer.ViewportSetMeasureRenderTime(_window, true);
            RenderingServer.FramePreDraw += Draws;
            _meter.Start(_file);
            Begin(Stopwatch.GetTimestamp());
        }

        /// <summary>Programs that draw in place of a card. With OpenGL Godot does not say what does it, so the name counts too.</summary>
        public static bool IsCard(string name, bool processor)
        {
            foreach (string one in new[] { "llvmpipe", "softpipe", "swiftshader", "basic render" })
                if (name.Contains(one, StringComparison.OrdinalIgnoreCase)) return false;
            return !processor && name != "";
        }

        public override void _ExitTree()
        {
            if (Now == this) Now = null;
            if (!_measures) return;
            _measures = false;
            RenderingServer.FramePreDraw -= Draws;
            if (_told) Ends(Stopwatch.GetTimestamp(), true);
            _meter.Stop();
            if (_file == "" || _slowestTape == null) return;
            try { File.WriteAllText(Path.ChangeExtension(_file, ".tape.json"), _slowestTape.ToJson(), new UTF8Encoding(false)); }
            catch (Exception e) { GD.Print("the recording of the slowest moment was NOT written: " + e.Message); }
        }

        /// <summary>All that the game does in a frame before it is drawn is done.</summary>
        private void Draws() { _drawing = Stopwatch.GetTimestamp(); }

        public override void _Process(double delta)
        {
            if (InputSource.Pressed(GameKey.Numbers)) { Shown = !Shown; Measure(); }
            if (!_measures) return;
            long now = Stopwatch.GetTimestamp();
            bool still = Runner == null || Runner.Paused || Runner.Waits || Runner.Coming || Runner.Blocked || _hasWindow && !DisplayServer.WindowCanDraw();
            if (!_told)
            {
                if (still && !(Runner?.Blocked ?? true)) { Begin(now); return; } // it opens: nobody can play yet
                _told = true;
                Tell();
                Begin(now);
                return;
            }
            _idle |= still;
            if (_count < Most)
            {
                _frames[_count] = Milliseconds(now - _frame);
                _cpu[_count] = Milliseconds(Math.Max(0L, _drawing - _frame)) + RenderingServer.ViewportGetMeasuredRenderTimeCpu(_window)
                    + RenderingServer.GetFrameSetupTimeCpu();
                _gpu[_count++] = RenderingServer.ViewportGetMeasuredRenderTimeGpu(_window);
            }
            _frame = now;
            if (now >= _ends) Ends(now, false);
            PaintBoard();
        }

        private void Begin(long now)
        {
            _began = _frame = _drawing = now;
            _ends = now + Stopwatch.Frequency;
            _count = RulesSteps = 0;
            RulesTook = 0;
            _idle = false;
        }

        private static double Milliseconds(long ticks) { return ticks * 1000.0 / Stopwatch.Frequency; }

        private void Ends(long now, bool last)
        {
            double took = Milliseconds(now - _began);
            Second one = Sum(_frames, _cpu, _gpu, _count, took, RealCard);
            one.At = (int)(Time.GetTicksMsec() / 1000);
            one.Tick = Runner?.World?.Tick ?? 0;
            one.RulesMs = RulesSteps == 0 ? 0.0 : Milliseconds(RulesTook) / RulesSteps;
            one.Graphics = (long)(Performance.GetMonitor(Performance.Monitor.RenderVideoMemUsed) / Mega);
            one.Draws = (int)Performance.GetMonitor(Performance.Monitor.RenderTotalDrawCallsInFrame);
            one.Triangles = (long)Performance.GetMonitor(Performance.Monitor.RenderTotalPrimitivesInFrame);
            one.Nodes = (int)Performance.GetMonitor(Performance.Monitor.ObjectNodeCount);
            one.Lost = (int)Performance.GetMonitor(Performance.Monitor.ObjectOrphanNodeCount);
            one.Resources = (int)Performance.GetMonitor(Performance.Monitor.ObjectResourceCount);
            one.Objects = (int)Performance.GetMonitor(Performance.Monitor.ObjectCount);
            one.Where = Where();
            one.Idle = _idle || last && (took < 500.0 || _count == 0); // too short to say anything
            one.Last = last;
            _meter.Take(this, _seconds++, one);
            (double, double) slow = (Math.Round(one.Fps, 1), -Math.Round(one.Slow, 1)); // as tools/pulse.py finds the slowest one in the file
            if (!one.Idle && slow.CompareTo(_slowest) < 0) (_slowest, _slowestTape) = (slow, Runner?.Tape);
            long ends = _ends;
            Begin(now);
            if (now < ends + Stopwatch.Frequency / 2) _ends = ends + Stopwatch.Frequency; // each second on its own mark, so that none is left out
        }

        /// <summary>What the frames of one second come to. The three lists are put in order by it.</summary>
        public static Second Sum(double[] frames, double[] cpu, double[] gpu, int count, double took, bool card)
        {
            Second one = new Second { Gpu = card ? 0.0 : -1.0 };
            if (count == 0 || took <= 0.0) return one;
            one.Fps = count * 1000.0 / took;
            one.Slow = Middle(frames, count, 1.0);
            one.CpuMs = Middle(cpu, count, 0.5);
            one.GpuMs = Middle(gpu, count, 0.5);
            if (card) one.Gpu = Math.Min(100.0, one.GpuMs * one.Fps / 10.0);
            return one;
        }

        /// <summary>The one that stands so far along when they are in order: 0.5 is the middle one, 1 the largest.</summary>
        private static double Middle(double[] all, int count, double part)
        {
            Array.Sort(all, 0, count);
            return all[(int)((count - 1) * part)];
        }

        /// <summary>Where one is, in a game with several places or a land with names.</summary>
        private string Where()
        {
            string place = (Runner?.World?.Sim as IPlaces)?.Places?.Here?.Name, near = (GetTree().Root.GetCamera3D()?.GetParent() as Space)?.Near();
            return place == null || near == null || near == place ? near ?? place : place + ", " + near;
        }

        /// <summary>The first line: where it runs.</summary>
        private void Tell()
        {
            double opened;
            using (Process own = Process.GetCurrentProcess()) opened = Math.Max(0.0, (DateTime.Now - own.StartTime).TotalSeconds);
            Vector2I size = DisplayServer.WindowGetSize();
            float screen = DisplayServer.ScreenGetRefreshRate();
            static string As(FormattableString words) { return words.ToString(CultureInfo.InvariantCulture); }
            static string Is(bool so) { return so ? "true" : "false"; }
            _meter.Tell(As($"{{\"pulse\": 1, \"computer\": {MiniJson.Quote(OS.GetProcessorName())}, \"cores\": {System.Environment.ProcessorCount}, ")
                + As($"\"card\": {MiniJson.Quote(RenderingServer.GetVideoAdapterName())}, \"real_card\": {Is(RealCard)}, \"window\": [{size.X}, {size.Y}], ")
                + "\"screen\": " + (screen > 0f ? As($"{screen:0}") : "null") + ", \"sync\": " + Is(DisplayServer.WindowGetVsyncMode() != DisplayServer.VSyncMode.Disabled)
                + As($", \"debug\": {Is(OS.IsDebugBuild())}, \"opened\": {opened:0.0}") + "}");
        }

        /// <summary>The line about the computer and those of the last half minute, or "" when nothing was measured.</summary>
        public static string Lately()
        {
            Pulse now = Now;
            if (now == null || now._meter.Done == 0) return "";
            StringBuilder all = new StringBuilder(now._meter.Told).Append('\n');
            lock (now._meter)
                for (int i = Math.Max(0, now._meter.Done - Kept); i < now._meter.Done; i++) all.Append(now._lately[i % Kept].Json()).Append('\n');
            return all.ToString();
        }

        /// <summary>What the system has to be asked for, and the file. All of it happens on a thread of its own, so no frame waits for it.</summary>
        private sealed class Meter
        {
            public string Told { get; private set; } = "";
            public volatile int Done; // so many seconds are whole

            private readonly AutoResetEvent _asked = new AutoResetEvent(false);
            private Thread _thread;
            private FileStream _to;
            private volatile bool _ends;
            private Pulse _of;
            private int _number = -1;
            private Second _one;
            private TimeSpan _worked;
            private long _clock, _thrown, _mine;

            public void Start(string file)
            {
                if (file != "")
                    try { _to = new FileStream(file, FileMode.Append, System.IO.FileAccess.Write, FileShare.ReadWrite | FileShare.Delete); }
                    catch (Exception e) { GD.Print("how the game runs is NOT written down: " + e.Message); }
                _thread = new Thread(Run) { IsBackground = true, Name = "pulse" };
                _thread.Start();
            }

            public void Tell(string line)
            {
                Told = line;
                _asked.Set();
            }

            public void Take(Pulse of, int number, Second one)
            {
                lock (this) (_of, _number, _one) = (of, number, one);
                _asked.Set();
            }

            public void Stop()
            {
                _ends = true;
                _asked.Set();
                if (_thread.Join(2000)) { _to?.Dispose(); _asked.Dispose(); }
            }

            private void Run()
            {
                bool told = false;
                while (true)
                {
                    _asked.WaitOne();
                    bool ends = _ends;
                    long now = Stopwatch.GetTimestamp(), thrown = GC.GetTotalAllocatedBytes();
                    TimeSpan worked = System.Environment.CpuUsage.TotalTime;
                    if (!told && Told != "")
                    {
                        told = true;
                        Write(Told);
                        (_clock, _worked, _thrown) = (now, worked, thrown);
                    }
                    Pulse of;
                    int number;
                    Second one;
                    lock (this) (of, number, one, _number) = (_of, _number, _one, -1);
                    if (number >= 0)
                    {
                        double seconds = Math.Max(0.001, (now - _clock) / (double)Stopwatch.Frequency);
                        one.Cpu = Percent((worked - _worked).TotalSeconds, seconds, System.Environment.ProcessorCount);
                        one.Garbage = Math.Max(0L, (long)((thrown - _thrown - _mine) / 1024.0 / seconds));
                        one.Memory = (long)(Memory() / Mega);
                        (_clock, _worked, _thrown) = (now, worked, thrown);
                        long before = GC.GetAllocatedBytesForCurrentThread();
                        one.Fresh = Math.Max(0L, GC.GetTotalMemory(false) - GC.GetGCMemoryInfo(GCKind.Any).HeapSizeBytes) / Mega;
                        lock (this) of._lately[number % Pulse.Kept] = one;
                        Done = number + 1;
                        if (_to != null) Write(one.Json());
                        _mine = GC.GetAllocatedBytesForCurrentThread() - before; // what this thread throws away is not the game's
                    }
                    if (ends) return;
                }
            }

            private void Write(string line)
            {
                try
                {
                    if (_to == null) return;
                    _to.Write(Encoding.UTF8.GetBytes(line + "\n")); // in one piece: others read the file meanwhile
                    _to.Flush();
                }
                catch (Exception) { _to = null; } // the disk is full or gone, and the game goes on
            }
        }

        /// <summary>Percent of the whole processor, as the Task Manager says it: all its cores together are 100.</summary>
        public static double Percent(double worked, double seconds, int cores) { return Math.Clamp(100.0 * worked / seconds / cores, 0.0, 100.0); }

        // ------------------------------------------------------------ the board
        private const float Wide = 228f, High = 138f, Edge = 12f, First = 68f, Row = 15f; // in units of 960 x 540
        private const float Left = 12f, Top = 88f; // below the counters of most games, and above whoever walks along the ground
        private const double Hitch = 50.0; // milliseconds: a frame that long is seen as a jerk
        private const double Full = 1000.0 / 60.0; // and with more than this for each one it is not 60 a second
        private static readonly Color Ground = new Color(0.07f, 0.09f, 0.14f, 0.86f), Ink = new Color("f6efdf");
        private static readonly Color Soft = new Color(0.965f, 0.937f, 0.875f, 0.62f), Warm = new Color("ffab5e");
        private static readonly Font Plain = ThemeDB.FallbackFont, Heavy = new FontVariation { BaseFont = Plain, VariationEmbolden = 0.8f };

        /// <summary>Is the board there?</summary>
        public bool Shown { get; private set; }

        private readonly Node2D _sheet = new Node2D();
        private readonly StyleBoxFlat _box = new StyleBoxFlat { BgColor = Ground, AntiAliasing = true, CornerDetail = 10 };
        private readonly Vector2[] _line = new Vector2[Kept];
        private Art _art;
        private Second _seen; // the last one that counted
        private int _painted = -1;
        private Vector2 _size;

        private void MakeBoard()
        {
            _art = new Art(_sheet);
            _box.SetCornerRadiusAll(12);
            _sheet.Visible = false;
            _sheet.Draw += Paint;
            AddChild(_sheet);
        }

        /// <summary>It is drawn anew once a second. Between two seconds Godot shows what it has.</summary>
        private void PaintBoard()
        {
            bool now = Shown && _told && !(Runner?.Reporting ?? false) && !InputSource.Pressed(GameKey.BugReport); // the picture of a bug report shows the game
            if (now != _sheet.Visible) _sheet.Visible = now;
            if (!now) return;
            Vector2 size = _sheet.GetViewportRect().Size;
            if (_painted == _meter.Done && size == _size) return;
            (_painted, _size) = (_meter.Done, size);
            _sheet.QueueRedraw();
        }

        /// <summary>The second so many before the newest one.</summary>
        private Second Back(int ago) { return _lately[(_meter.Done - 1 - ago) % Kept]; }

        private void Paint()
        {
            Vector2 window = _sheet.GetViewportRect().Size;
            float scale = Mathf.Clamp(Mathf.Min(window.X / 960f, window.Y / 540f), 1.1f, 3f);
            _art.Begin(new Vector2(Left * scale, Mathf.Min(Top * scale, Mathf.Max(0f, window.Y - High * scale))), scale);
            _sheet.DrawStyleBox(_box, new Rect2(0f, 0f, Wide, High));
            bool still = true, any = false;
            lock (_meter)
                for (int ago = 0; ago < Math.Min(Kept, _meter.Done) && !any; ago++)
                {
                    if (ago == 0) still = Back(0).Idle;
                    any = !Back(ago).Idle;
                    if (any) _seen = Back(ago);
                }
            bool known = any || _seen.Fps > 0.0;
            CultureInfo plain = CultureInfo.InvariantCulture;

            Say("Pictures a second", Edge, 20f, 10, Soft);
            string frames = known ? Math.Round(_seen.Fps).ToString("0", plain) : "";
            bool slow = known && RealCard && _seen.Fps < 50.0;
            _art.Write(frames, new Vector2(Wide - Edge - 21f, 22f), 18, slow ? Warm : Ink, HorizontalAlignment.Right, Heavy);
            if (known) Say("fps", Wide - Edge, 22f, 10, Soft, HorizontalAlignment.Right);
            Curve(new Rect2(Edge, 30f, Wide - 2f * Edge, 22f));
            if (still && known) Say("The game stands still", Edge, 62f, 8, Soft); else Say("The last half minute", Edge, 62f, 8, Soft);

            string Much(double value, string form, string of) { return known ? value.ToString(form, plain) + of : ""; }
            Line(0, "Processor", Much(_seen.Cpu, "0", " %"), Much(_seen.CpuMs, "0.0", " ms"), RealCard && _seen.CpuMs > Full);
            if (RealCard) Line(1, "Graphics card", Much(_seen.Gpu, "0", " %"), Much(_seen.GpuMs, "0.0", " ms"), _seen.GpuMs > Full);
            else Line(1, "Graphics card", "", "none here, so it is slow", false);
            Line(2, "Memory", "", Much(_seen.Memory, "0", " MB"), false);
            Line(3, known ? "Drawn in " + Many(_seen.Draws) + " parts" : "Drawn", "", known ? Many(_seen.Triangles) + " triangles" : "", false);
        }

        private void Line(int row, string what, string first, string second, bool bad)
        {
            float y = First + 11f + row * Row;
            Say(what, Edge, y, 10, Soft);
            Say(first, 142f, y, 10, bad ? Warm : Ink, HorizontalAlignment.Right);
            Say(second, Wide - Edge, y, 10, bad ? Warm : Ink, HorizontalAlignment.Right);
        }

        private void Say(string words, float x, float y, int size, Color color, HorizontalAlignment lies = HorizontalAlignment.Left)
        {
            _art.Write(words, new Vector2(x, y), size, color, lies, Plain);
        }

        /// <summary>12, 48,000 and 1.2 million: nobody reads more of it.</summary>
        public static string Many(long count)
        {
            CultureInfo plain = CultureInfo.InvariantCulture;
            return count >= 1000000 ? (count / 1000000.0).ToString("0.0", plain) + " million" : (count >= 10000 ? count / 1000 * 1000 : count).ToString("#,0", plain);
        }

        /// <summary>The newest second at the right. Where the game stood still there is a gap, and where one frame took so long that it was seen a dot.</summary>
        private void Curve(Rect2 box)
        {
            lock (_meter)
            {
                int there = Math.Min(Kept, _meter.Done), many = 0;
                double top = 60.0;
                for (int ago = 0; ago < there; ago++) if (!Back(ago).Idle) top = Math.Max(top, Back(ago).Fps);
                _sheet.DrawLine(new Vector2(box.Position.X, box.End.Y), box.End, new Color(Ink, 0.16f), 1f);
                float sixty = box.End.Y - (float)(60.0 / top) * box.Size.Y; // as many as most screens show
                _sheet.DrawLine(new Vector2(box.Position.X, sixty), new Vector2(box.End.X, sixty), new Color(Ink, 0.1f), 1f);
                for (int ago = there - 1; ago >= -1; ago--)
                {
                    if (ago < 0 || Back(ago).Idle)
                    {
                        if (many > 1) _sheet.DrawPolyline(_line.AsSpan(0, many), Ink, 1.6f, true);
                        many = 0;
                        continue;
                    }
                    Second one = Back(ago);
                    Vector2 at = new Vector2(box.End.X - ago * box.Size.X / (Kept - 1), box.End.Y - (float)(one.Fps / top) * box.Size.Y);
                    _line[many++] = at;
                    if (one.Slow > Hitch && RealCard) _sheet.DrawCircle(new Vector2(at.X, box.End.Y), 2.6f, Warm, antialiased: true);
                }
            }
        }

        // ------------------------------------------------------------ the memory, as the lists of the system show it: what belongs to this game alone
        private static long Memory()
        {
            try
            {
                if (OperatingSystem.IsWindows())
                {
                    Counters found = new Counters { Size = (uint)Marshal.SizeOf<Counters>() };
                    if (K32GetProcessMemoryInfo(GetCurrentProcess(), ref found, found.Size) && found.Own > 0) return (long)found.Own;
                }
                else if (OperatingSystem.IsLinux())
                {
                    string[] pages = File.ReadAllText("/proc/self/statm").Split(' '); // all of it, what is in the memory, and of that what others share
                    return (long.Parse(pages[1], CultureInfo.InvariantCulture) - long.Parse(pages[2], CultureInfo.InvariantCulture)) * System.Environment.SystemPageSize;
                }
            }
            catch (Exception) { /* an older Windows does not know it */ }
            return System.Environment.WorkingSet;
        }

        /// <summary>PROCESS_MEMORY_COUNTERS_EX2 of Windows. Own is what the Task Manager shows. Windows 10 knows it since the end of 2023.</summary>
        [StructLayout(LayoutKind.Sequential)]
        private struct Counters
        {
            public uint Size, Faults;
            public nuint MostIn, In, MostPaged, Paged, MostNotPaged, NotPaged, File, MostFile, Private, Own;
            public ulong Shared;
        }

        [DllImport("kernel32.dll")]
        private static extern nint GetCurrentProcess();

        [DllImport("kernel32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool K32GetProcessMemoryInfo(nint process, ref Counters counters, uint size);
    }
}
