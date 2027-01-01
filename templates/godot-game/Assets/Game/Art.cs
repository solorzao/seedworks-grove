// Draws the pictures of Assets/Art/*.svg. They lie in the program itself (Game.csproj), Godot imports none of them, and each
// becomes a texture just as sharp as it is shown. Everything here is in units of the draft: the picture that the game is to look like.
//
// Who makes such a file has to know:
// - Its 0,0 is where it is put, and what it turns and stretches around: the middle of a wheel, the foot of a flower.
// - So the viewBox reaches to both sides of it, as in viewBox="-20 -20 40 40", with a little room around it.
//   No width and no height beside it. One unit is one of the draft, so what is cut out of the draft keeps its numbers.
// - The gradients and clips that a thing uses come along into its file, under <defs>.
// - Godot leaves out words, and all filters but feGaussianBlur. Write() draws the words, in the letters of words.ttf when that lies here:
//   the studio brings it with the chosen picture. A shadow that was a feDropShadow is a shape of
//   its own, dark, half seen and a little lower, and a glow a radialGradient that ends in stop-opacity="0".
// - What moves by itself is a file of its own: the wing beside the bee, the light beside the lamp.
// - icon.svg is for the window, the taskbar and the file of the finished program: square, the whole icon with its ground, and so plain that it
//   can still be told at 16 pixels. Nobody has to make it: without it `tools/program.py` draws one from the figure that is called like the game.

using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Xml;
using System.Xml.Linq;
using Godot;

namespace Game.Runtime
{
    public sealed class Art
    {
        private static readonly Font Own = Letters(); // null in a game without any

        /// <summary>The letters of this game, Assets/Art/words.ttf, or Godot's own, these as heavy as words mostly are in a draft.</summary>
        public static readonly Font Heavy = Own ?? new FontVariation { BaseFont = ThemeDB.FallbackFont, VariationEmbolden = 0.8f };

        /// <summary>The same for what is small and quiet. A font of the game's own has one weight, so there both are alike.</summary>
        public static readonly Font Plain = Own ?? ThemeDB.FallbackFont;

        private const float Spare = 1.25f; // what grows is made anew this much larger than it is now, so not in every frame
        private const float Most = 4096f; // pixels of a texture's longer side: what is shown larger gets soft, and not slow
        private const int Rest = 10; // so many frames of the same size, and the window is no longer being pulled larger

        private sealed class Picture
        {
            public string Svg;
            public Rect2 Box;
            public ImageTexture Texture, Shade, Rim;
            public Rect2 Around, Inked; // where its shade and its rim reach
            public float Made; // pixels for a unit
            public bool Place; // and no figure (Kit/Rim.cs)
            public bool? Lined; // does it want a line in whole points?
            public int Frame; // when it was drawn last, and where: in that picture and in the one before
            public HashSet<Vector2> Was = new HashSet<Vector2>(), Now = new HashSet<Vector2>();
        }

        private readonly Dictionary<string, Picture> _pictures = new Dictionary<string, Picture>();
        private readonly List<ImageTexture> _old = new List<ImageTexture>(); // what was drawn a moment ago may still need them
        private readonly CanvasItem _its;
        private CanvasItem _on { get { return _its is Stage stage ? stage.To : _its; } } // the words of some styles have a page of their own (Kit/Front.cs)
        private float _pixels; // for one unit of the draft
        private float _point; // pixels in whose steps all stands and moves, in a style that has such (Kit/Style.cs)
        private Vector2 _eye, _loose; // where 0,0 of the world would lie without it, and what is lost of that
        private bool _goes; // what is drawn now moves in the world
        private int _frame;
        private float _far; // the same without the camera
        private float _settled; // and that, when the textures were made
        private int _still;
        private readonly Rim _rim = new Rim();

        /// <summary>From units of the draft to places in the window. The AffineInverse() of it says where in the draft the mouse is.</summary>
        public Transform2D Stage { get; private set; } = Transform2D.Identity;

        /// <summary>The whole window in units of the draft: larger than the draft when it has another shape.</summary>
        public Rect2 Window { get { return Stage.AffineInverse() * _on.GetViewportRect(); } }

        /// <summary>True for what shines by itself: Night leaves it as it is, until this is false again. A window, a flame, the lantern. The place stays.</summary>
        public bool Bright { get { return _bright; } set { _bright = value; Go(); } }

        /// <summary>A round spot, white in its middle, that ends softly at its edge.</summary>
        public ImageTexture Round { get { return _round ??= Spot(); } }

        internal float Loud = 1f; // less while a great moment is shown, and only for what stands on the screen
        /// <summary>using Art.Aloud stays = new Art.Aloud(Screen); what is drawn until the end of the method stays all the same.</summary>
        internal readonly struct Aloud : IDisposable
        {
            private readonly Art _art;
            private readonly float _was;
            public Aloud(Art art) { _art = art; _was = art.Loud; art.Loud = 1f; }
            public void Dispose() { _art.Loud = _was; }
        }
        private Color? Faded(Color? tint)
        {
            if (Loud >= 1f) return tint;
            Color all = tint ?? Colors.White;
            all.A *= Loud;
            return all;
        }
        internal const float Mark = 131072f; // pixels: see Kit/Light.cs
        internal bool Marked; // while it is night
        internal bool Floats; // as snow does
        private bool _bright;
        private float _share; // 0 is lit as the world is, 1 to 3 lies further and further from the lamps
        private ImageTexture _round;
        private Transform2D _near = Transform2D.Identity; // the world itself
        internal Transform2D There = Transform2D.Identity; // what is drawn now is around this place

        /// <summary>Draws on this node, in its _Draw. One for each node, made in its _Ready.</summary>
        public Art(CanvasItem on)
        {
            _its = on;
            on.TextureFilter = CanvasItem.TextureFilterEnum.LinearWithMipmaps; // else what is shown much smaller than it was made flickers
            on.TreeExiting += () => { Forget(); Free(); _round?.Dispose(); _round = null; };
        }

        /// <summary>First in every _Draw: a draft of this size stands in the middle of the window, as large as it fits.</summary>
        public void Begin(Vector2 draft)
        {
            Vector2 window = _on.GetViewportRect().Size;
            float scale = Mathf.Max(0.001f, Mathf.Min(window.X / draft.X, window.Y / draft.Y));
            Begin((window - draft * scale) * 0.5f, scale);
        }

        /// <summary>The same for a game with a camera of its own: where 0,0 lies on the node, and how long a unit is there. near: by how much of that
        /// the camera has come nearer. That makes no picture smaller that was made already, or each would be made again whenever it goes to and fro.</summary>
        public void Begin(Vector2 origin, float scale, float near = 1f)
        {
            Free();
            float pixels = scale * (_on.GetViewportTransform() * _on.GetGlobalTransform()).Scale.X;
            float far = pixels / near;
            _still = Mathf.IsEqualApprox(far, _far) ? _still + 1 : 0; // about: a node that turns has never quite the same
            if (_pixels == 0f) _settled = far;
            if (_still == Rest && !Mathf.IsEqualApprox(far, _settled))
            {
                Forget(); // the window has its new size: all of them as sharp as they can be
                _settled = far;
            }
            _far = far;
            _pixels = pixels;
            _point = _on is Front ? 0f : Style.Now.Point(_on.GetViewportRect().Size); // words stand where they are put
            _frame++;
            _eye = origin;
            _loose = origin - Whole(origin);
            Stage = _near = new Transform2D(0f, new Vector2(scale, scale), 0f, Whole(origin));
            _share = 0f;
            _bright = false;
            _rim.Begin();
            Place(Vector2.Zero);
        }

        /// <summary>From here on all that is drawn goes along with the camera by only this part: 0 stands still like the moon, 0.3 are hills far away, 1 is the
        /// world again, 1.3 are leaves in front. Its places are those of the world while the camera looks at the middle of the first picture.</summary>
        public void Far(float part)
        {
            Vector2 still = _on.GetViewportRect().Size * 0.5f - new Vector2(Runtime.Stage.W, Runtime.Stage.H) * 0.5f * _near.Scale;
            Vector2 origin = still.Lerp(_eye, part);
            _loose = origin - Whole(origin);
            Stage = new Transform2D(0f, _near.Scale, 0f, Whole(origin));
            _share = Mathf.Round(3f * Mathf.Clamp(1f - part, 0f, 1f));
            Place(Vector2.Zero);
        }

        /// <summary>From here on the node's own DrawCircle, DrawPolyline and so on are around this place, turned (radians) and stretched.</summary>
        public void Place(Vector2 at, float turn = 0f, Vector2? stretch = null)
        {
            There = new Transform2D(turn, stretch ?? Vector2.One, 0f, at);
            Go();
        }

        private Vector2 Whole(Vector2 at) { return _point > 0f ? (at / _point).Round() * _point : at; }

        /// <summary>Where a thing stands in whole points. What stands in the world goes by in one piece with the camera. What moves in it has its place from
        /// where the camera really is: else the one whom the camera follows would tremble, for both are rounded, and not at the same time.</summary>
        private Vector2 Stands(Vector2 at) { return Whole(_goes ? at + _loose : at); }

        /// <summary>Did nothing like it stand here in the picture before? What is strewn or in a row is land, and stands.</summary>
        private bool Moves(Picture picture, Vector2 at)
        {
            if (_point <= 0f || _alone || _strewn) return false;
            if (picture.Frame != _frame) { (picture.Was, picture.Now) = (picture.Now, picture.Was); picture.Now.Clear(); picture.Frame = _frame; }
            picture.Now.Add(at);
            return picture.Was.Count > 0 && !picture.Was.Contains(at);
        }

        private void Go()
        {
            Transform2D there = Stage * There;
            there.Origin = Stands(there.Origin);
            if (Marked) there.Origin.Y += Mark * (_bright ? -1f : Floats ? 4f : _share);
            _on.DrawSetTransformMatrix(there);
        }

        /// <summary>A picture at this place: turned, stretched (-1 mirrors) and tinted (white with less alpha fades it).</summary>
        public void Draw(string name, Vector2 at, float turn = 0f, Vector2? stretch = null, Color? tint = null)
        {
            Vector2 by = (stretch ?? Vector2.One).Abs();
            if (by.X == 0f || by.Y == 0f) return;
            Picture picture = Sharp(name, Mathf.Max(by.X, by.Y));
            _goes = Moves(picture, at);
            if (!_alone) Throws(name, at, turn, stretch, tint);
            if (!_alone && !_strewn) Lined(picture, at, turn, stretch, tint);
            if (!_alone && Style.Now.Outline > 0f)
            {
                Transform2D there = new Transform2D(turn, stretch ?? Vector2.One, 0f, at);
                foreach (Rim.Part one in _rim.Behind(name, there, picture.Box, tint?.A ?? 1f, picture.Place || _strewn)) Inked(one);
            }
            Place(at, turn, stretch);
            _on.DrawTextureRect(picture.Texture, picture.Box, false, Faded(tint));
            _goes = false;
            Place(Vector2.Zero);
        }

        private bool _alone; // without its shadow, for that is there already
        private bool _strewn; // one of many: no line around it, or at least no part of a figure

        private void Inked(Rim.Part one)
        {
            Picture picture = Find(one.Name);
            if (picture.Rim == null) return;
            There = one.At;
            Go();
            _on.DrawTextureRect(picture.Rim, picture.Inked, false, Faded(Style.Now.Ink with { A = one.Seen }));
            Place(Vector2.Zero);
        }

        /// <summary>The shadow of a drawing on what lies behind it, in a style where all is cut from paper: always to the right and down, and farther from what is larger or nearer.</summary>
        private void Throws(string name, Vector2 at, float turn, Vector2? stretch, Color? tint)
        {
            Color dark = Style.Now.Shadow;
            if (dark.A <= 0f) return;
            Picture picture = Find(name);
            if (picture.Shade == null) Shade(picture);
            Vector2 by = (stretch ?? Vector2.One).Abs();
            Place(at + Away(picture, Mathf.Max(by.X, by.Y)), turn, stretch);
            dark.A *= tint?.A ?? 1f;
            _on.DrawTextureRect(picture.Shade, picture.Around, false, Faded(dark));
            Place(Vector2.Zero);
        }

        /// <summary>A dark line around a thing, one point wide, in a style that has such: so it is told from what lies behind it, whatever colour that has.
        /// Not around what is large, far away, strewn or in a row, for that is the land, and not around light, mist and what is half seen.</summary>
        private void Lined(Picture picture, Vector2 at, float turn, Vector2? stretch, Color? tint)
        {
            Color line = Style.Now.Line;
            if (line.A <= 0f || _point <= 0f || _share != 0f || _bright || Floats || (tint?.A ?? 1f) < 1f) return;
            Transform2D there = Stage * new Transform2D(turn, stretch ?? Vector2.One, 0f, at);
            Vector2 size = picture.Box.Size * there.Scale.Abs() / _point, window = _on.GetViewportRect().Size / _point;
            if (Mathf.Min(size.X, size.Y) < 4f || size.X > window.X * 0.4f || size.Y > window.Y * 0.6f || !(picture.Lined ??= Wants(picture))) return;
            Vector2 stands = Stands(there.Origin);
            for (int i = 0; i < 4; i++)
            {
                there.Origin = stands + new Vector2(i == 0 ? -1f : i == 1 ? 1f : 0f, i == 2 ? -1f : i == 3 ? 1f : 0f) * _point;
                _on.DrawSetTransformMatrix(there);
                _on.DrawTextureRect(picture.Texture, picture.Box, false, line);
            }
        }

        /// <summary>Light and mist have no edge that wants a line, and what is dark there already, or was drawn with a line of its own, has enough.</summary>
        private static bool Wants(Picture picture)
        {
            using Image image = new Image();
            image.LoadSvgFromString(picture.Svg, Mathf.Min(4f, 128f / Mathf.Max(picture.Box.Size.X, picture.Box.Size.Y)));
            image.Convert(Image.Format.Rgba8);
            byte[] from = image.GetData();
            int row = 4 * image.GetWidth(), half = 0, whole = 0, rim = 0, dark = 0;
            bool Open(int i) { return i < 0 || i >= from.Length || from[i + 3] <= 240; }
            for (int i = 0; i < from.Length; i += 4)
            {
                if (from[i + 3] <= 240) { if (from[i + 3] > 12) half++; continue; }
                whole++;
                if (!Open(i - row) && !Open(i + row) && !Open(i - 4) && !Open(i + 4)) continue;
                rim++;
                if (0.3f * from[i] + 0.59f * from[i + 1] + 0.11f * from[i + 2] < 70f) dark++;
            }
            return whole > half && dark * 2 < rim;
        }

        private Vector2 Away(Picture picture, float by) { return new Vector2(0.8f, 0.55f) * (Soft(picture) * by * (1f - 0.22f * _share)); }

        /// <summary>How far its shadow reaches, in its own units.</summary>
        private static float Soft(Picture picture) { return Mathf.Clamp(Mathf.Min(picture.Box.Size.X, picture.Box.Size.Y) * 0.06f, 0.9f, 6f); }

        /// <summary>Its outline, soft and small. What is half clear, such as mist and a glow, throws none.</summary>
        private static void Shade(Picture picture)
        {
            const int Room = 6;
            float each = Mathf.Max(2f / Soft(picture), 1.01f / Mathf.Min(picture.Box.Size.X, picture.Box.Size.Y));
            using Image image = new Image();
            image.LoadSvgFromString(picture.Svg, each);
            image.Convert(Image.Format.Rgba8);
            int wide = image.GetWidth(), high = image.GetHeight(), w = wide + 2 * Room, h = high + 2 * Room;
            byte[] from = image.GetData(), to = new byte[w * h * 4];
            float[] now = new float[w * h], next = new float[w * h];
            for (int i = 0; i < wide * high; i++) now[(i / wide + Room) * w + i % wide + Room] = Mathf.Clamp((from[4 * i + 3] / 255f - 0.5f) * 2.5f, 0f, 1f);
            foreach (int step in new[] { 1, w, 1, w })
            {
                for (int i = 2 * step; i < w * h - 2 * step; i++) next[i] = (now[i - 2 * step] + now[i - step] + now[i] + now[i + step] + now[i + 2 * step]) * 0.2f;
                (now, next) = (next, now);
            }
            for (int i = 0; i < w * h; i++) { to[4 * i] = to[4 * i + 1] = to[4 * i + 2] = 255; to[4 * i + 3] = (byte)(255f * now[i]); }
            using Image made = Image.CreateFromData(w, h, false, Image.Format.Rgba8, to);
            picture.Shade = ImageTexture.CreateFromImage(made);
            Vector2 one = picture.Box.Size / new Vector2(wide, high);
            picture.Around = new Rect2(picture.Box.Position - one * Room, one * new Vector2(w, h));
        }

        /// <summary>The same along the edge of a ground that is no drawing (Stage.Ground).</summary>
        internal void Throws(Vector2[] edge)
        {
            Color dark = Style.Now.Shadow;
            if (dark.A <= 0f) return;
            Place(new Vector2(2f, 0f));
            for (float wide = 2f; wide < 18f; wide += 2.5f) _on.DrawPolyline(edge, dark with { A = dark.A * 0.14f }, wide, true);
            Place(Vector2.Zero);
        }

        /// <summary>Is there an Assets/Art/name.svg?</summary>
        public bool Has(string name) { return _pictures.ContainsKey(name) || typeof(Art).Assembly.GetManifestResourceInfo("Art/" + name) != null; }

        /// <summary>The viewBox of a picture.</summary>
        internal Rect2 Box(string name) { return Find(name).Box; }

        /// <summary>A picture as large as it fits into this box, whatever its own 0,0 is, and standing on its lower edge.</summary>
        public void DrawInto(string name, Rect2 box, Color? tint = null)
        {
            Rect2 its = Find(name).Box;
            float by = Mathf.Min(box.Size.X / its.Size.X, box.Size.Y / its.Size.Y);
            Draw(name, new Vector2(box.GetCenter().X, box.End.Y) - new Vector2(its.GetCenter().X, its.End.Y) * by, 0f, new Vector2(by, by), tint);
        }

        /// <summary>One of any length, such as a log: only what lies between x = left and x = right of the SVG gets longer, by so many units.</summary>
        public void DrawLong(string name, Vector2 at, float left, float right, float longer, Color? tint = null)
        {
            Picture picture = Sharp(name, 1f);
            longer = Mathf.Max(longer, left - right);
            if (Style.Now.Shadow.A > 0f)
            {
                if (picture.Shade == null) Shade(picture);
                Color dark = Style.Now.Shadow;
                Long(picture.Shade, picture.Around, at + Away(picture, 1f), left, right, longer, dark with { A = dark.A * (tint?.A ?? 1f) });
            }
            if (picture.Rim != null) Long(picture.Rim, picture.Inked, at, left, right, longer, Style.Now.Ink with { A = tint?.A ?? 1f });
            Long(picture.Texture, picture.Box, at, left, right, longer, tint);
        }

        private void Long(Texture2D texture, Rect2 box, Vector2 at, float left, float right, float longer, Color? tint)
        {
            Vector2 pixels = texture.GetSize() / box.Size;
            float[] from = { box.Position.X, left, right, box.End.X }, to = { box.Position.X, left, right + longer, box.End.X + longer };
            Place(at);
            for (int i = 0; i < 3; i++)
                _on.DrawTextureRectRegion(texture, new Rect2(to[i], box.Position.Y, to[i + 1] - to[i], box.Size.Y),
                    new Rect2((from[i] - box.Position.X) * pixels.X, 0f, (from[i + 1] - from[i]) * pixels.X, box.Size.Y * pixels.Y), Faded(tint));
            Place(Vector2.Zero);
        }

        /// <summary>A picture that fills the window whatever shape that has, such as a sky. In a window of another shape than the draft it is larger
        /// than the rest: the ground on which something stands is put there with Draw, in an SVG that reaches beyond the draft on every side.</summary>
        public void Fill(string name, Color? tint = null)
        {
            Rect2 window = Window, box = Find(name).Box;
            float by = Mathf.Max(window.Size.X / box.Size.X, window.Size.Y / box.Size.Y);
            Draw(name, window.GetCenter() - box.GetCenter() * by, 0f, new Vector2(by, by), tint);
        }

        /// <summary>A picture again and again beside itself, over the whole window: hills, a wood, a fence. Every other one is turned round, so that
        /// they always fit together; mirror: false leaves that out. The one in the middle lies where Draw(name, (x, y)) would put it.</summary>
        public void Row(string name, float y, float x = 0f, float size = 1f, bool mirror = true, Color? tint = null)
        {
            Rect2 window = Window, box = Find(name).Box;
            float step = box.Size.X * size - 1f / _pixels, first = x + box.Position.X * size; // a pixel over each other, else a thin line shows between them
            int from = Mathf.FloorToInt((window.Position.X - first) / step);
            (Vector2 At, Vector2 By) One(int i)
            {
                bool round = mirror && (i & 1) != 0;
                return (new Vector2(first + i * step + (round ? box.End.X : -box.Position.X) * size, y), new Vector2(round ? -size : size, size));
            }
            for (int i = from; first + i * step < window.End.X; i++) Throws(name, One(i).At, 0f, One(i).By, tint); // all of them first, for none lies on the next
            _alone = true;
            for (int i = from; first + i * step < window.End.X; i++) Draw(name, One(i).At, 0f, One(i).By, tint);
            _alone = false;
        }

        /// <summary>Strews these pictures over the whole width, or between from and to, about so far apart: never at equal distances, some smaller, some
        /// turned round. The same number gives the same places each time. path: how high each place lies, such as that of Ground.
        /// The windows of a house as a picture of their own, with the same number and Bright, lie exactly in the houses.</summary>
        public void Strew(string[] names, int number, float apart, Func<float, float> path, float from = -1e6f, float to = 1e6f, float size = 1f, float smaller = 0.35f, Color? tint = null)
        {
            Rect2 window = Window;
            float room = 0f;
            foreach (string name in names) room = Mathf.Max(room, size * Mathf.Max(-Find(name).Box.Position.X, Find(name).Box.End.X));
            float left = Mathf.Max(from, window.Position.X - room), right = Mathf.Min(to, window.End.X + room);
            _strewn = true;
            for (int i = Mathf.FloorToInt(left / apart) - 1; i * apart < right; i++)
            {
                float x = (i + 0.14f + 0.72f * Any(number, i, 1)) * apart, its = size * (1f - smaller * Any(number, i, 2));
                if (x < left || x > right) continue;
                Draw(names[(int)(Any(number, i, 3) * names.Length)], new Vector2(x, path(x)), 0f, new Vector2(Any(number, i, 4) < 0.5f ? -its : its, its), tint);
            }
            _strewn = false;
        }

        /// <summary>Light in the air: a soft round shine of this colour, that ends so far from its middle. The night leaves it bright. at is a place of the
        /// world, whatever Place has said, and that goes on after it.</summary>
        public void Glow(Vector2 at, float far, Color color)
        {
            bool was = _bright;
            Transform2D there = There;
            There = Transform2D.Identity;
            Bright = true;
            _on.DrawTextureRect(Round, new Rect2(at.X - far, at.Y - far, far * 2f, far * 2f), false, color);
            There = there;
            Bright = was;
        }

        /// <summary>Anything from 0 to 1, and always the same for the same numbers.</summary>
        public static float Any(int number, int i, int of)
        {
            uint n = unchecked((uint)number * 374761393u + (uint)i * 668265263u + (uint)of * 2246822519u);
            n = unchecked((n ^ n >> 13) * 1274126177u);
            n = unchecked((n ^ n >> 16) * 2654435761u);
            return (n >> 8) / 16777216f;
        }

        private static ImageTexture Spot()
        {
            const int Size = 64;
            byte[] bytes = new byte[Size * Size * 4];
            for (int i = 0; i < Size * Size; i++)
            {
                Vector2 at = new Vector2(i % Size + 0.5f, i / Size + 0.5f) / (Size * 0.5f) - Vector2.One;
                float near = Mathf.Max(0f, 1f - at.LengthSquared());
                bytes[4 * i] = bytes[4 * i + 1] = bytes[4 * i + 2] = 255;
                bytes[4 * i + 3] = (byte)Mathf.RoundToInt(255f * near * near);
            }
            using Image image = Image.CreateFromData(Size, Size, false, Image.Format.Rgba8, bytes);
            image.GenerateMipmaps();
            return ImageTexture.CreateFromImage(image);
        }

        /// <summary>Words as sharp as the pictures. Their line begins, has its middle or ends at this place. Returns where they are in the draft.</summary>
        public Rect2 Write(string words, Vector2 at, int size, Color color, HorizontalAlignment lies = HorizontalAlignment.Left, Font font = null)
        {
            font ??= Plain;
            Vector2 room = font.GetStringSize(words, HorizontalAlignment.Left, -1f, size);
            if (lies != HorizontalAlignment.Left) at.X -= lies == HorizontalAlignment.Center ? room.X * 0.5f : room.X;
            // Godot keeps every letter in every sharpness that it was asked for, so while a camera comes nearer it is asked for few
            float sharp = Mathf.IsEqualApprox(_pixels, _settled) ? _settled : Mathf.Ceil(_pixels * 4f) / 4f;
            _on.DrawString(font, at, words, HorizontalAlignment.Left, -1f, size, color, oversampling: sharp);
            return new Rect2(at.X, at.Y - font.GetAscent(size), room);
        }

        /// <summary>The font of the game. A letter that it lacks is one of Godot's own. tnum: numbers of the same width, where it has them.</summary>
        private static Font Letters()
        {
            using Stream file = typeof(Art).Assembly.GetManifestResourceStream("Art/words.ttf");
            if (file == null) return null;
            using BinaryReader reader = new BinaryReader(file);
            FontFile font = new FontFile { Data = reader.ReadBytes((int)file.Length), Fallbacks = new Godot.Collections.Array<Font> { ThemeDB.FallbackFont } };
            if (Style.Now.Stepped) (font.Antialiasing, font.SubpixelPositioning) = (TextServer.FontAntialiasing.None, TextServer.SubpixelPositioning.Disabled);
            return new FontVariation { BaseFont = font, OpentypeFeatures = new Godot.Collections.Dictionary { ["tnum"] = 1 } };
        }

        private Picture Sharp(string name, float size)
        {
            Picture picture = Find(name);
            float most = Most / Mathf.Max(picture.Box.Size.X, picture.Box.Size.Y);
            float wanted = Mathf.Min(most, Mathf.Max(size * _pixels, 1.01f / Mathf.Min(picture.Box.Size.X, picture.Box.Size.Y))); // one pixel at least
            if (picture.Texture != null && picture.Made >= wanted * 0.99f) return picture;
            picture.Made = picture.Texture == null ? wanted : Mathf.Min(most, wanted * Spare);
            if (picture.Texture != null) _old.Add(picture.Texture);
            if (picture.Rim != null) { _old.Add(picture.Rim); picture.Rim = null; }
            using Image image = new Image();
            Error error = image.LoadSvgFromString(picture.Svg, picture.Made);
            if (error != Error.Ok) throw new InvalidDataException("Godot cannot draw Assets/Art/" + name + ".svg: " + error);
            if (Style.Now.Outline > 0f)
            {
                using Image line = Rim.Of(image, picture.Box, size, Style.Now.Outline, out picture.Inked, out picture.Place);
                line?.GenerateMipmaps();
                if (line != null) picture.Rim = ImageTexture.CreateFromImage(line);
            }
            image.FixAlphaEdges(); // else a dark rim shows where it is turned or stretched
            image.GenerateMipmaps();
            picture.Texture = ImageTexture.CreateFromImage(image);
            return picture;
        }

        private Picture Find(string name)
        {
            if (_pictures.TryGetValue(name, out Picture picture)) return picture;
            using Stream file = typeof(Art).Assembly.GetManifestResourceStream("Art/" + name)
                ?? throw new FileNotFoundException("there is no Assets/Art/" + name + ".svg in the program");
            using StreamReader reader = new StreamReader(file);
            picture = new Picture { Svg = reader.ReadToEnd() };
            string shown;
            // Of a file that is cut off Godot draws nothing, and says nothing
            try { shown = XDocument.Parse(picture.Svg).Root.Attribute("viewBox")?.Value ?? ""; }
            catch (XmlException e) { throw new InvalidDataException("Assets/Art/" + name + ".svg is broken: " + e.Message); }
            string[] box = shown.Split(new[] { ' ', ',', '\t', '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries);
            float Number(int i) { return i < box.Length && float.TryParse(box[i], NumberStyles.Float, CultureInfo.InvariantCulture, out float n) ? n : float.NaN; }
            if (box.Length != 4 || !float.IsFinite(Number(0) + Number(1)) || !(Number(2) > 0f) || !(Number(3) > 0f)) throw new InvalidDataException("Assets/Art/" + name + ".svg has no viewBox with four numbers");
            picture.Box = new Rect2(Number(0), Number(1), Number(2), Number(3));
            picture.Svg = Style.Now.Cut(picture.Svg);
            return _pictures[name] = picture;
        }

        private void Forget()
        {
            foreach (Picture picture in _pictures.Values)
            {
                if (picture.Texture != null) { _old.Add(picture.Texture); picture.Texture = null; }
                if (picture.Shade != null) { _old.Add(picture.Shade); picture.Shade = null; }
                if (picture.Rim != null) { _old.Add(picture.Rim); picture.Rim = null; }
            }
        }

        private void Free()
        {
            foreach (ImageTexture texture in _old) texture.Dispose(); // now, and not on another thread later
            _old.Clear();
        }
    }
}
