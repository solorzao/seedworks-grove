// Controls: C21 (bug-to-regression), C8 (boot smoke).
// Rule: F3 shows the tick, seed and state-hash prefix, and hides them again. When a tester says "it broke
// around tick 812", the agent can replay to exactly that tick and compare hashes. Until F3 is pressed the
// line is not there, for it would lie over every picture of the game. F4 toggles slow motion.
// Two things F3 never hides. During an experiment playtest a small tag in the top-right corner
// names the variant on screen. And when the values asked for cannot be used (TuningSource.Blocked)
// the whole window is filled with a message saying so, in large text, and nothing else is drawn
// over it: a person must never judge the default values believing they are the variant.
// Every text wraps and grows with the window, so it stays readable and never leaves its place: the
// line keeps to the left, the tag to the right, and the middle is free for the game's score.

using Godot;

namespace Game.Runtime
{
    /// <summary>What DebugOverlay draws in one frame. The tag is the variant tag; the line is the F3 debug line.</summary>
    public enum OverlayDraw
    {
        Nothing,
        LineOnly,
        TagOnly,
        TagAndLine,
        Blocked,
    }

    public sealed partial class DebugOverlay : CanvasLayer
    {
        private const float Margin = 8f;
        private const float LinePart = 0.42f; // of the window's width
        private const float TagPart = 0.4f;
        private const TextServer.LineBreakFlag Wrap = TextServer.LineBreakFlag.Mandatory | TextServer.LineBreakFlag.WordBound | TextServer.LineBreakFlag.Adaptive;

        private static readonly Color BlockedColor = new Color(0.55f, 0f, 0f);
        private static readonly Color TagColor = new Color(1f, 0.85f, 0.2f);
        private static readonly Font Plain = ThemeDB.FallbackFont;
        private static readonly Font Bold = new FontVariation { BaseFont = Plain, VariationEmbolden = 0.8f };

        public SimRunner Runner;

        /// <summary>What was drawn last.</summary>
        public OverlayDraw Drawn { get; private set; }

        /// <summary>As the debug line says it: smoothed, so that it can be read.</summary>
        public float FramesPerSecond
        {
            get { return 1f / Mathf.Max(0.0001f, _smoothedDelta); }
        }

        private bool _visible; // tools/godot_picture.gd sets it by this name
        private float _smoothedDelta = 1f / 60f;
        private ulong _lastFrame = Time.GetTicksUsec();
        private Node2D _canvas;

        public override void _Ready()
        {
            Layer = 100; // above the game, whatever it draws
            ProcessMode = ProcessModeEnum.Always; // also while a game has paused itself
            _canvas = new Node2D();
            _canvas.Draw += Paint;
            AddChild(_canvas);
        }

        public override void _Process(double delta)
        {
            if (InputSource.Pressed(GameKey.DebugToggle)) _visible = !_visible;
            if (Runner != null && InputSource.Pressed(GameKey.SlowMo))
            {
                Runner.TimeScale = Runner.TimeScale < 1f ? 1f : 0.25f;
            }
            // Godot cuts delta off at 8 to 9 of its own steps, so 7 frames a second would be the least. A frame that long is taken by
            // the clock. No other is: with --fixed-fps two pictures of the same tick are to be the same, and this line is in them.
            ulong now = Time.GetTicksUsec();
            float frame = (float)delta;
            if (delta * Engine.PhysicsTicksPerSecond > Engine.MaxPhysicsStepsPerFrame - 1) frame = Mathf.Max(frame, (now - _lastFrame) / 1000000f);
            _smoothedDelta = Mathf.Lerp(_smoothedDelta, frame, 0.1f);
            _lastFrame = now;
            _canvas.QueueRedraw();
        }

        /// <summary>
        /// The one place that decides what is on screen. Blocked wins over everything and F3 cannot
        /// hide it; a variant label is tagged whether or not the debug line is visible.
        /// </summary>
        public static OverlayDraw WhatToDraw(bool visible, bool blocked, string label)
        {
            if (blocked) return OverlayDraw.Blocked;
            bool tag = !string.IsNullOrEmpty(label);
            if (tag) return visible ? OverlayDraw.TagAndLine : OverlayDraw.TagOnly;
            return visible ? OverlayDraw.LineOnly : OverlayDraw.Nothing;
        }

        private void Paint()
        {
            Vector2 window = _canvas.GetViewportRect().Size;
            bool lineVisible = _visible && Runner != null && Runner.World != null;
            Drawn = WhatToDraw(lineVisible, TuningSource.Blocked, TuningSource.Label);
            switch (Drawn)
            {
                case OverlayDraw.Blocked:
                    DrawBlocked(window, TuningSource.ScreenMessage());
                    return;
                case OverlayDraw.TagOnly:
                    DrawVariantTag(window, TuningSource.Label);
                    return;
                case OverlayDraw.TagAndLine:
                    DrawVariantTag(window, TuningSource.Label);
                    DrawLine(window);
                    return;
                case OverlayDraw.LineOnly:
                    DrawLine(window);
                    return;
                default:
                    return;
            }
        }

        /// <summary>Top-left: fps, tick, seed, state-hash prefix, the variant label when there is one, and the keys.</summary>
        private void DrawLine(Vector2 window)
        {
            string hash = Runner.World.StateHash();
            string text = "fps " + Mathf.RoundToInt(FramesPerSecond)
                + "  tick " + Runner.World.Tick
                + "  seed " + Runner.World.Seed
                + "  hash " + hash.Substring(0, 8)
                + (Runner.TimeScale < 1f ? "  SLOW-MO" : string.Empty)
                + (TuningSource.Label.Length > 0 ? "  " + TuningSource.Label : string.Empty)
                + "\nW/S or Up/Down move  F3 overlay  F4 slow-mo  F9 report bug";
            // In a narrow window a row ends between two of these, never between the words of "F3 overlay". One that is only
            // about 320 wide has no room for that: there a row also ends behind "Up/" and "slow-".
            text = text.Replace("  ", "\t").Replace(' ', '\u00a0').Replace("\t", "  ");
            int size = SmallSize(window);
            Vector2 at = new Vector2(Margin, Margin + Plain.GetAscent(size));
            // The dark edge keeps it readable over anything the game draws.
            _canvas.DrawMultilineStringOutline(Plain, at, text, HorizontalAlignment.Left, window.X * LinePart, size, -1, Mathf.Max(2, size / 4), Colors.Black, Wrap);
            _canvas.DrawMultilineString(Plain, at, text, HorizontalAlignment.Left, window.X * LinePart, size, -1, Colors.White, Wrap);
        }

        /// <summary>The whole window, filled, with the lines in large text. First and last line are the largest.</summary>
        private void DrawBlocked(Vector2 window, string[] lines)
        {
            _canvas.DrawRect(new Rect2(Vector2.Zero, window), BlockedColor);

            float width = window.X * 0.92f;
            int bigSize = Mathf.Clamp((int)(window.Y / 12f), 20, 72);
            while (bigSize > 8 && HeightOf(lines, bigSize, width) > window.Y * 0.96f) bigSize -= 1 + bigSize / 12; // a small window, or a long reason

            float y = (window.Y - HeightOf(lines, bigSize, width)) * 0.5f;
            for (int i = 0; i < lines.Length; i++)
            {
                Font font = FontOf(lines, i);
                int size = SizeOf(lines, i, bigSize);
                _canvas.DrawMultilineString(font, new Vector2(window.X * 0.04f, y + font.GetAscent(size)), lines[i], HorizontalAlignment.Center, width, size, -1, Colors.White, Wrap);
                y += font.GetMultilineStringSize(lines[i], HorizontalAlignment.Center, width, size, -1, Wrap).Y + bigSize * 0.3f;
            }
        }

        private static float HeightOf(string[] lines, int bigSize, float width)
        {
            float height = bigSize * 0.3f * (lines.Length - 1);
            for (int i = 0; i < lines.Length; i++)
                height += FontOf(lines, i).GetMultilineStringSize(lines[i], HorizontalAlignment.Center, width, SizeOf(lines, i, bigSize), -1, Wrap).Y;
            return height;
        }

        // The headline, the variant label and the closing instruction are large; the reason (long, a file path) is half that.
        private static int SizeOf(string[] lines, int i, int bigSize)
        {
            return i == lines.Length - 2 ? Mathf.Max(Mathf.Min(16, bigSize), bigSize / 2) : bigSize;
        }

        private static Font FontOf(string[] lines, int i)
        {
            return i == lines.Length - 2 ? Plain : Bold;
        }

        /// <summary>Top-right corner, filled so it reads over anything: which variant is on screen.</summary>
        private void DrawVariantTag(Vector2 window, string label)
        {
            string text = "variant " + label;
            int size = SmallSize(window);
            Vector2 room = Bold.GetMultilineStringSize(text, HorizontalAlignment.Center, window.X * TagPart, size, -1, Wrap);
            Rect2 box = new Rect2(window.X - room.X - 3f * Margin, Margin, room.X + 2f * Margin, room.Y + Margin);
            _canvas.DrawRect(box, TagColor);
            _canvas.DrawMultilineString(Bold, box.Position + new Vector2(Margin, Margin * 0.5f + Bold.GetAscent(size)), text, HorizontalAlignment.Center, room.X, size, -1, Colors.Black, Wrap);
        }

        /// <summary>16 in a window of 1280 x 720.</summary>
        private static int SmallSize(Vector2 window)
        {
            return Mathf.Clamp((int)Mathf.Min(window.X / 80f, window.Y / 45f), 12, 48);
        }
    }
}
