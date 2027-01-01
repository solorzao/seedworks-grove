// Night and lamps. In Paint of the view: Night(color, how dark), then Lamp(at, how far, color) for each lamp. Without Night nothing here is reckoned.
// The world is painted as it looks by day: the night makes it dark, and a lamp gives it its colours back. For each frame C# reckons a small picture of the
// light out of the lamps, and while the world is drawn each of its pixels takes its light from there. What is Bright (the words, the dots) leaves that out.

using System;
using System.Collections.Generic;
using Godot;

namespace Game.Runtime
{
    public sealed class Light
    {
        private const int Wide = 160, High = 90; // of the small picture, whatever the shape of the window

        // Art moves what it draws by so many steps of MARK pixels up or down, and that says how it is lit: 1 up is bright, 1 to 3 down lies further and
        // further from the lamps, and 4 down floats in the air and catches light from everywhere, for dark flakes before a warm window look like dirt.
        // It is moved back here. The grain at the end is finer than one step of a colour, and keeps a dark sky from showing stripes.
        private static readonly Shader Lit = new Shader { Code = @"shader_type canvas_item; render_mode skip_vertex_transform;
uniform sampler2D light : filter_linear, repeat_disable; uniform vec3 night;
varying flat float mark;
void vertex() {
  mark = clamp(floor(MODEL_MATRIX[3].y / MARK + 0.5), -1.0, 4.0);
  VERTEX = (MODEL_MATRIX * vec4(VERTEX, 0.0, 1.0)).xy - vec2(0.0, mark * MARK);
}
void fragment() {
  vec3 here = texture(light, SCREEN_UV).rgb;
  vec3 lit = mark < -0.5 ? vec3(1.0) : mark > 3.5 ? 0.4 + 0.6 * here : mix(night, here, 1.0 - max(mark, 0.0) / 3.0);
  float grain = fract(52.9829189 * fract(dot(FRAGCOORD.xy, vec2(0.06711056, 0.00583715)))) - 0.5;
  COLOR.rgb = COLOR.rgb * lit + grain / 255.0 / max(COLOR.a, 0.1);
}".Replace("MARK", Art.Mark.ToString("0.0", System.Globalization.CultureInfo.InvariantCulture)) };
        private static readonly StringName LightName = "light", NightName = "night";

        private struct One { public Vector2 At; public float Far; public Color Color; }

        public readonly ShaderMaterial Material = new ShaderMaterial { Shader = Lit };
        private readonly List<One> _lamps = new List<One>();
        private readonly float[] _red = new float[Wide * High], _green = new float[Wide * High], _blue = new float[Wide * High]; // how much is still dark
        private readonly byte[] _bytes = new byte[Wide * High * 8];
        private readonly Image _image = Image.CreateEmpty(Wide, High, false, Image.Format.Rgbah);
        private readonly ImageTexture _texture;

        public Light()
        {
            _texture = ImageTexture.CreateFromImage(_image);
            Material.SetShaderParameter(LightName, _texture);
        }

        /// <summary>A lamp for this frame, in pixels of the window.</summary>
        internal void Add(Vector2 at, float far, Color color)
        {
            if (far > 0f) _lamps.Add(new One { At = at, Far = far, Color = color });
        }

        internal void Clear() { _lamps.Clear(); }

        /// <summary>The small picture of this frame. Each lamp takes away a part of the dark that the others have left, so many together never glare.</summary>
        internal void Reckon(Color night, Vector2 window)
        {
            Array.Fill(_red, 1f - night.R); Array.Fill(_green, 1f - night.G); Array.Fill(_blue, 1f - night.B);
            float wide = window.X / Wide, high = window.Y / High;
            foreach (One lamp in _lamps)
            {
                float per = 1f / (lamp.Far * lamp.Far);
                int left = Math.Max(0, (int)((lamp.At.X - lamp.Far) / wide)), right = Math.Min(Wide - 1, (int)((lamp.At.X + lamp.Far) / wide));
                int top = Math.Max(0, (int)((lamp.At.Y - lamp.Far) / high)), low = Math.Min(High - 1, (int)((lamp.At.Y + lamp.Far) / high));
                for (int y = top; y <= low; y++)
                {
                    float down = (y + 0.5f) * high - lamp.At.Y;
                    for (int x = left; x <= right; x++)
                    {
                        float across = (x + 0.5f) * wide - lamp.At.X, near = 1f - (across * across + down * down) * per;
                        if (near <= 0f) continue;
                        near *= near;
                        int i = y * Wide + x;
                        _red[i] *= 1f - lamp.Color.R * near; _green[i] *= 1f - lamp.Color.G * near; _blue[i] *= 1f - lamp.Color.B * near;
                    }
                }
            }
            Span<Half> made = System.Runtime.InteropServices.MemoryMarshal.Cast<byte, Half>(_bytes.AsSpan());
            for (int i = 0; i < Wide * High; i++)
            {
                made[4 * i] = (Half)(1f - _red[i]); made[4 * i + 1] = (Half)(1f - _green[i]); made[4 * i + 2] = (Half)(1f - _blue[i]);
            }
            _image.SetData(Wide, High, false, Image.Format.Rgbah, _bytes);
            _texture.Update(_image);
            Material.SetShaderParameter(NightName, new Vector3(night.R, night.G, night.B));
        }
    }
}
