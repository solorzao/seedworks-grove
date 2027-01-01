// Draws the pictures of Assets/Art/*.svg. They lie in the program itself (Game.csproj), Godot imports none of them, and each
// becomes a texture just as sharp as it is shown. Everything here is in units of the draft: the picture that the game is to look like.
//
// Who makes such a file has to know:
// - Its 0,0 is where it is put, and what it turns and stretches around: the middle of a wheel, the foot of a flower.
// - So the viewBox reaches to both sides of it, as in viewBox="-20 -20 40 40", with a little room around it.
//   No width and no height beside it. One unit is one of the draft, so what is cut out of the draft keeps its numbers.
// - The gradients and clips that a thing uses come along into its file, under <defs>.
// - Godot leaves out words, and all filters but feGaussianBlur. Write() draws the words. A shadow that was a feDropShadow is a shape of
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
        /// <summary>Godot's own font as heavy as words mostly are in a draft: for Write.</summary>
        public static readonly Font Heavy = new FontVariation { BaseFont = ThemeDB.FallbackFont, VariationEmbolden = 0.8f };

        private const float Spare = 1.25f; // what grows is made anew this much larger than it is now, so not in every frame
        private const float Most = 4096f; // pixels of a texture's longer side: what is shown larger gets soft, and not slow
        private const int Rest = 10; // so many frames of the same size, and the window is no longer being pulled larger

        private sealed class Picture { public string Svg; public Rect2 Box; public ImageTexture Texture; public float Made; } // Made: pixels for a unit

        private readonly Dictionary<string, Picture> _pictures = new Dictionary<string, Picture>();
        private readonly List<ImageTexture> _old = new List<ImageTexture>(); // what was drawn a moment ago may still need them
        private readonly CanvasItem _on;
        private float _pixels; // for one unit of the draft
        private float _settled; // the same, when the textures were made
        private int _still;

        /// <summary>From units of the draft to places in the window. The AffineInverse() of it says where in the draft the mouse is.</summary>
        public Transform2D Stage { get; private set; } = Transform2D.Identity;

        /// <summary>The whole window in units of the draft: larger than the draft when it has another shape.</summary>
        public Rect2 Window { get { return Stage.AffineInverse() * _on.GetViewportRect(); } }

        /// <summary>Draws on this node, in its _Draw. One for each node, made in its _Ready.</summary>
        public Art(CanvasItem on)
        {
            _on = on;
            on.TextureFilter = CanvasItem.TextureFilterEnum.LinearWithMipmaps; // else what is shown much smaller than it was made flickers
            on.TreeExiting += () => { Forget(); Free(); };
        }

        /// <summary>First in every _Draw: a draft of this size stands in the middle of the window, as large as it fits.</summary>
        public void Begin(Vector2 draft)
        {
            Vector2 window = _on.GetViewportRect().Size;
            float scale = Mathf.Max(0.001f, Mathf.Min(window.X / draft.X, window.Y / draft.Y));
            Begin((window - draft * scale) * 0.5f, scale);
        }

        /// <summary>The same for a game with a camera of its own: where 0,0 lies on the node, and how long a unit is there.</summary>
        public void Begin(Vector2 origin, float scale)
        {
            Free();
            float pixels = scale * (_on.GetViewportTransform() * _on.GetGlobalTransform()).Scale.X;
            _still = Mathf.IsEqualApprox(pixels, _pixels) ? _still + 1 : 0; // about: a node that turns has never quite the same
            if (_pixels == 0f) _settled = pixels;
            if (_still == Rest && !Mathf.IsEqualApprox(pixels, _settled))
            {
                Forget(); // the window has its new size: all of them as sharp as they can be
                _settled = pixels;
            }
            _pixels = pixels;
            Stage = new Transform2D(0f, new Vector2(scale, scale), 0f, origin);
            Place(Vector2.Zero);
        }

        /// <summary>From here on the node's own DrawCircle, DrawPolyline and so on are around this place, turned (radians) and stretched.</summary>
        public void Place(Vector2 at, float turn = 0f, Vector2? stretch = null)
        {
            _on.DrawSetTransformMatrix(Stage * new Transform2D(turn, stretch ?? Vector2.One, 0f, at));
        }

        /// <summary>A picture at this place: turned, stretched (-1 mirrors) and tinted (white with less alpha fades it).</summary>
        public void Draw(string name, Vector2 at, float turn = 0f, Vector2? stretch = null, Color? tint = null)
        {
            Vector2 by = (stretch ?? Vector2.One).Abs();
            if (by.X == 0f || by.Y == 0f) return;
            Picture picture = Sharp(name, Mathf.Max(by.X, by.Y));
            Place(at, turn, stretch);
            _on.DrawTextureRect(picture.Texture, picture.Box, false, tint);
            Place(Vector2.Zero);
        }

        /// <summary>Is there an Assets/Art/name.svg?</summary>
        public bool Has(string name) { return _pictures.ContainsKey(name) || typeof(Art).Assembly.GetManifestResourceInfo("Art/" + name) != null; }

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
            Rect2 box = picture.Box;
            Vector2 pixels = picture.Texture.GetSize() / box.Size;
            longer = Mathf.Max(longer, left - right);
            float[] from = { box.Position.X, left, right, box.End.X }, to = { box.Position.X, left, right + longer, box.End.X + longer };
            Place(at);
            for (int i = 0; i < 3; i++)
                _on.DrawTextureRectRegion(picture.Texture, new Rect2(to[i], box.Position.Y, to[i + 1] - to[i], box.Size.Y),
                    new Rect2((from[i] - box.Position.X) * pixels.X, 0f, (from[i + 1] - from[i]) * pixels.X, box.Size.Y * pixels.Y), tint);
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

        /// <summary>Words as sharp as the pictures. Their line begins, has its middle or ends at this place. Returns where they are in the draft.</summary>
        public Rect2 Write(string words, Vector2 at, int size, Color color, HorizontalAlignment lies = HorizontalAlignment.Left, Font font = null)
        {
            font ??= ThemeDB.FallbackFont;
            Vector2 room = font.GetStringSize(words, HorizontalAlignment.Left, -1f, size);
            if (lies != HorizontalAlignment.Left) at.X -= lies == HorizontalAlignment.Center ? room.X * 0.5f : room.X;
            // Godot keeps every letter in every sharpness that it was asked for, so while a camera comes nearer it is asked for few
            float sharp = Mathf.IsEqualApprox(_pixels, _settled) ? _settled : Mathf.Ceil(_pixels * 4f) / 4f;
            _on.DrawString(font, at, words, HorizontalAlignment.Left, -1f, size, color, oversampling: sharp);
            return new Rect2(at.X, at.Y - font.GetAscent(size), room);
        }

        private Picture Sharp(string name, float size)
        {
            Picture picture = Find(name);
            float most = Most / Mathf.Max(picture.Box.Size.X, picture.Box.Size.Y);
            float wanted = Mathf.Min(most, Mathf.Max(size * _pixels, 1.01f / Mathf.Min(picture.Box.Size.X, picture.Box.Size.Y))); // one pixel at least
            if (picture.Texture != null && picture.Made >= wanted * 0.99f) return picture;
            picture.Made = picture.Texture == null ? wanted : Mathf.Min(most, wanted * Spare);
            if (picture.Texture != null) _old.Add(picture.Texture);
            using Image image = new Image();
            Error error = image.LoadSvgFromString(picture.Svg, picture.Made);
            if (error != Error.Ok) throw new InvalidDataException("Godot cannot draw Assets/Art/" + name + ".svg: " + error);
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
            return _pictures[name] = picture;
        }

        private void Forget()
        {
            foreach (Picture picture in _pictures.Values)
                if (picture.Texture != null) { _old.Add(picture.Texture); picture.Texture = null; }
        }

        private void Free()
        {
            foreach (ImageTexture texture in _old) texture.Dispose(); // now, and not on another thread later
            _old.Clear();
        }
    }
}
