// The words of a game whose style lies over the finished picture (Style.cs): they stay sharp, so they are drawn on a page of their own in front of it.
// What a view draws in Write goes there by itself, also with Godot's own DrawRect, DrawLine and so on: they are all here once more. Without such a style
// there is no page, and everything is drawn on the stage as it always was.

using Godot;
using Lies = Godot.HorizontalAlignment;
using Just = Godot.TextServer.JustificationFlag;
using Flows = Godot.TextServer.Direction;
using Turns = Godot.TextServer.Orientation;
using Breaks = Godot.TextServer.LineBreakFlag;

namespace Game.Runtime
{
    /// <summary>The page in front of the picture.</summary>
    internal sealed partial class Front : Node2D
    {
        public Stage Stage;
        public bool Draws { get; private set; }

        public override void _Draw() { Draws = true; Stage.Before(); Draws = false; }
    }

    public abstract partial class Stage
    {
        private const Just Plainly = Just.Kashida | Just.WordBound;
        private const Breaks Words_ = Breaks.Mandatory | Breaks.WordBound;
        private Front _front;
        private Vector2 _sawAt;
        private float _sawBy;

        /// <summary>How far the camera has moved, in units of the picture: for a style whose strokes lie on the world.</summary>
        internal Vector2 CameraWent { get { return _sawAt * _sawBy; } }

        /// <summary>Who draws now: the stage, or the page in front of it.</summary>
        internal CanvasItem To { get { return _front != null && _front.Draws ? _front : this; } }

        /// <summary>Once, after Begin: a pass of the style over the picture, and the words in front of it.</summary>
        private void Wear()
        {
            bool deep = false;
            foreach (Node one in GetChildren()) deep |= one is Space;
            string pass = deep ? Style.Now.Deep : Style.Now.Pass;
            if (pass == "") return;
            AddChild(new BackBufferCopy { CopyMode = BackBufferCopy.CopyModeEnum.Viewport });
            AddChild(new Over { Pass = pass });
            _front = new Front { Stage = this };
            AddChild(_front);
        }

        /// <summary>In the drawing of the page in front: the words, with the camera where the picture has just had it.</summary>
        internal void Before()
        {
            if (Runner == null || Runner.World == null || Runner.Coming) return;
            (Vector2 look, float zoom) = (Look, Zoom);
            (Look, Zoom) = (_sawAt, _sawBy);
            Art.Marked = Words.Screen.Marked = false; // the night is in the picture, and not on this page
            Art.Far(1f); Art.Bright = Words.Screen.Bright = true;
            Words.Screen.Place(Vector2.Zero);
            Says();
            (Look, Zoom) = (look, zoom);
        }

        private void Says()
        {
            if (!float.IsNaN(Along)) return;
            Words.Names(); Write(); PaintWay();
        }

        protected new void DrawLine(Vector2 from, Vector2 to, Color color, float width = -1f, bool antialiased = false) { To.DrawLine(from, to, color, width, antialiased); }
        protected new void DrawDashedLine(Vector2 from, Vector2 to, Color color, float width = -1f, float dash = 2f, bool aligned = true, bool antialiased = false) { To.DrawDashedLine(from, to, color, width, dash, aligned, antialiased); }
        protected new void DrawPolyline(Vector2[] points, Color color, float width = -1f, bool antialiased = false) { To.DrawPolyline(points, color, width, antialiased); }
        protected new void DrawPolylineColors(Vector2[] points, Color[] colors, float width = -1f, bool antialiased = false) { To.DrawPolylineColors(points, colors, width, antialiased); }
        protected new void DrawArc(Vector2 center, float radius, float startAngle, float endAngle, int pointCount, Color color, float width = -1f, bool antialiased = false) { To.DrawArc(center, radius, startAngle, endAngle, pointCount, color, width, antialiased); }
        protected new void DrawMultiline(Vector2[] points, Color color, float width = -1f, bool antialiased = false) { To.DrawMultiline(points, color, width, antialiased); }
        protected new void DrawMultilineColors(Vector2[] points, Color[] colors, float width = -1f, bool antialiased = false) { To.DrawMultilineColors(points, colors, width, antialiased); }
        protected new void DrawRect(Rect2 rect, Color color, bool filled = true, float width = -1f, bool antialiased = false) { To.DrawRect(rect, color, filled, width, antialiased); }
        protected new void DrawCircle(Vector2 position, float radius, Color color, bool filled = true, float width = -1f, bool antialiased = false) { To.DrawCircle(position, radius, color, filled, width, antialiased); }
        protected new void DrawEllipse(Vector2 position, float major, float minor, Color color, bool filled = true, float width = -1f, bool antialiased = false) { To.DrawEllipse(position, major, minor, color, filled, width, antialiased); }
        protected new void DrawEllipseArc(Vector2 center, float major, float minor, float startAngle, float endAngle, int pointCount, Color color, float width = -1f, bool antialiased = false) { To.DrawEllipseArc(center, major, minor, startAngle, endAngle, pointCount, color, width, antialiased); }
        protected new void DrawTexture(Texture2D texture, Vector2 position, Color? modulate = null) { To.DrawTexture(texture, position, modulate); }
        protected new void DrawTextureRect(Texture2D texture, Rect2 rect, bool tile, Color? modulate = null, bool transpose = false) { To.DrawTextureRect(texture, rect, tile, modulate, transpose); }
        protected new void DrawTextureRectRegion(Texture2D texture, Rect2 rect, Rect2 srcRect, Color? modulate = null, bool transpose = false, bool clipUV = true) { To.DrawTextureRectRegion(texture, rect, srcRect, modulate, transpose, clipUV); }
        protected new void DrawStyleBox(StyleBox styleBox, Rect2 rect) { To.DrawStyleBox(styleBox, rect); }
        protected new void DrawPrimitive(Vector2[] points, Color[] colors, Vector2[] uvs, Texture2D texture = null) { To.DrawPrimitive(points, colors, uvs, texture); }
        protected new void DrawPolygon(Vector2[] points, Color[] colors, Vector2[] uvs = null, Texture2D texture = null) { To.DrawPolygon(points, colors, uvs, texture); }
        protected new void DrawColoredPolygon(Vector2[] points, Color color, Vector2[] uvs = null, Texture2D texture = null) { To.DrawColoredPolygon(points, color, uvs, texture); }
        protected new void DrawMesh(Mesh mesh, Texture2D texture, Transform2D? transform = null, Color? modulate = null) { To.DrawMesh(mesh, texture, transform, modulate); }
        protected new void DrawMultimesh(MultiMesh multimesh, Texture2D texture) { To.DrawMultimesh(multimesh, texture); }
        protected new void DrawSetTransform(Vector2 position, float rotation = 0f, Vector2? scale = null) { To.DrawSetTransform(position, rotation, scale); }
        protected new void DrawSetTransformMatrix(Transform2D xform) { To.DrawSetTransformMatrix(xform); }
        protected new void DrawString(Font font, Vector2 pos, string text, Lies alignment = Lies.Left, float width = -1f, int fontSize = 16, Color? modulate = null, Just justificationFlags = Plainly, Flows direction = Flows.Auto, Turns orientation = Turns.Horizontal, float oversampling = 0f) { To.DrawString(font, pos, text, alignment, width, fontSize, modulate, justificationFlags, direction, orientation, oversampling); }
        protected new void DrawStringOutline(Font font, Vector2 pos, string text, Lies alignment = Lies.Left, float width = -1f, int fontSize = 16, int size = 1, Color? modulate = null, Just justificationFlags = Plainly, Flows direction = Flows.Auto, Turns orientation = Turns.Horizontal, float oversampling = 0f) { To.DrawStringOutline(font, pos, text, alignment, width, fontSize, size, modulate, justificationFlags, direction, orientation, oversampling); }
        protected new void DrawMultilineString(Font font, Vector2 pos, string text, Lies alignment = Lies.Left, float width = -1f, int fontSize = 16, int maxLines = -1, Color? modulate = null, Breaks brkFlags = Words_, Just justificationFlags = Plainly, Flows direction = Flows.Auto, Turns orientation = Turns.Horizontal, float oversampling = 0f) { To.DrawMultilineString(font, pos, text, alignment, width, fontSize, maxLines, modulate, brkFlags, justificationFlags, direction, orientation, oversampling); }
    }
}
