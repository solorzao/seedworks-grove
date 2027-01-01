// Pixel art: the picture in large square points and few colours, as on an old console. The points lie in a fixed net on the window, and what lies between
// two colours is made of both, in a pattern.

namespace Game.Runtime
{
    internal sealed class PixelStyle : Style
    {
        internal override string Pass { get { return Screen + @"
uniform float cell = 3.0;
uniform float soft = 0.05;
const int MANY = 42;
const int P[42] = { 0x0b0d1a, 0x1b2140, 0x323c63, 0x566089, 0x8490b0, 0xb7c3d6, 0xe3ebf2, 0xfffdf0,
  0x24141f, 0x47272d, 0x734436, 0xa56a41, 0xd09a5c, 0xefca8f, 0xfae8c4,
  0x431230, 0x7f1f3a, 0xbd373f, 0xe5654a, 0xfb9d73, 0xffcdb0,
  0x96471f, 0xd57a25, 0xf5ac35, 0xffdd74,
  0x0e2730, 0x1c473c, 0x37723d, 0x6fa241, 0xb3d05a, 0xe0eda0,
  0x0f2747, 0x1c4876, 0x2d78ac, 0x58b0d2, 0xa2dfe6,
  0x281a44, 0x4d2f70, 0x84479a, 0xc275b8, 0xefb0cc, 0x6d6a66 };
const int B[16] = { 0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5 };
vec3 lab(vec3 c) { // how different two colours look (OKLab)
  c = mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c));
  vec3 l = pow(max(vec3(0.0), vec3(0.4122 * c.r + 0.5363 * c.g + 0.0514 * c.b, 0.2119 * c.r + 0.6807 * c.g + 0.1074 * c.b, 0.0883 * c.r + 0.2817 * c.g + 0.6300 * c.b)), vec3(1.0 / 3.0));
  return vec3(0.2105 * l.x + 0.7936 * l.y - 0.0041 * l.z, 1.9780 * l.x - 2.4286 * l.y + 0.4506 * l.z, 0.0259 * l.x + 0.7828 * l.y - 0.8087 * l.z);
}
vec3 rgb(int n) { return vec3(float((n >> 16) & 255), float((n >> 8) & 255), float(n & 255)) / 255.0; }
vec3 seen(vec2 at, vec2 px) { // the middle of a cell counts most
  vec3 a = texture(screen, at).rgb * 2.0;
  a += texture(screen, at + px * vec2(-0.25, -0.25)).rgb + texture(screen, at + px * vec2(0.25, -0.25)).rgb + texture(screen, at + px * vec2(-0.25, 0.25)).rgb + texture(screen, at + px * vec2(0.25, 0.25)).rgb;
  return a / 6.0;
}
void fragment() {
  vec2 px = SCREEN_PIXEL_SIZE * unit * cell, i = floor(SCREEN_UV / px), at = (i + 0.5) * px;
  vec3 c = seen(at, px);
  vec3 near = (seen(at + vec2(px.x, 0.0), px) + seen(at - vec2(px.x, 0.0), px) + seen(at + vec2(0.0, px.y), px) + seen(at - vec2(0.0, px.y), px)) * 0.25;
  c = clamp(c + (c - near) * 0.55, 0.0, 1.0); // edges stay edges
  float g = luma(c); c = clamp(mix(vec3(g), c, 1.18), 0.0, 1.0);
  vec3 l = lab(c);
  l.x += (float(B[int(mod(i.y, 4.0)) * 4 + int(mod(i.x, 4.0))]) / 15.0 - 0.5) * soft;
  float best = 99.0; vec3 to = c;
  for (int k = 0; k < MANY; k++) { vec3 p = rgb(P[k]), d = (lab(p) - l) * vec3(1.0, 1.5, 1.5); float far = dot(d, d); if (far < best) { best = far; to = p; } }
  COLOR = vec4(to, 1.0);
}"; } }
    }
}
