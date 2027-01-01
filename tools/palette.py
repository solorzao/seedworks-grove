"""The colours of a game in pixel art, out of the pictures that the person has chosen from: 32 at most, and all that is drawn is made of them.

palette(seen, keep) gives the line that stands behind `palette:` in Assets/STYLE.txt. seen: how often each colour is there, as counted() and drawn() say it.
Give it the whole view and the evening, drawn without a style, so that the lamps and the dark have colours of their own. keep: what has to stay as it is,
such as the coat of the one whom one steers, what one wants to reach, a lamp.
"""

import collections
import math
import re
import struct
import zlib

MOST = 32
DARK, LIGHT = (18, 16, 30), (255, 253, 240)  # for lines and for what shines most
GLOW = (182, 170, 214), (220, 184, 198)  # on the way from the blue of an evening to a flame: without them the shine of a lamp is a hard disc
# The first picture shows one place, and the game will have others: each hue that it lacks, in the dark and in the light.
SPARE = [(92, 30, 48), (205, 64, 62), (122, 66, 34), (245, 178, 58), (32, 72, 56), (112, 162, 66), (26, 58, 104), (74, 142, 200), (62, 44, 98), (150, 104, 176)]


def _lab(rgb):
    """How a colour looks (OKLab): equal ways are equal differences for the eye."""
    r, g, b = ((c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4) for c in (v / 255 for v in rgb))
    l, m, s = (max(0.0, v) ** (1 / 3) for v in (0.4122 * r + 0.5363 * g + 0.0514 * b, 0.2119 * r + 0.6807 * g + 0.1074 * b, 0.0883 * r + 0.2817 * g + 0.6300 * b))
    return 0.2105 * l + 0.7936 * m - 0.0041 * s, 1.9780 * l - 2.4286 * m + 0.4506 * s, 0.0259 * l + 0.7828 * m - 0.8087 * s


def _far(a, b):
    return (a[0] - b[0]) ** 2 + 2.25 * ((a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _turned(one, other):
    return abs(math.remainder(math.atan2(one[1], one[0]) - math.atan2(other[1], other[0]), math.tau))


def drawn(svg):
    """The colours that a drawing names. A few lines for what Godot has not drawn yet."""
    seen = {}
    for name in re.findall(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", svg):
        name = name.lower() if len(name) == 6 else "".join(2 * one for one in name.lower())
        colour = tuple(bytes.fromhex(name))
        seen[colour] = seen.get(colour, 0) + 1
    return seen


def evening(seen, dusk=(108, 122, 194)):
    """The same colours and, for half as often, what becomes of them where the light of the evening lies on them."""
    both = dict(seen)
    for colour, often in seen.items():
        dark = tuple(c * d // 255 for c, d in zip(colour, dusk))
        both[dark] = both.get(dark, 0) + often / 2
    return both


def points(near):
    """How many points a picture has from its top to its foot, when one sees the face of the one whom one steers in a part of it that is so many units wide."""
    return min(270, max(180, round(54000 / near)))


def points_of(png):
    """Every point of a picture that Godot has saved as PNG (8 bits, three or four channels), row by row."""
    raw = png.read_bytes()
    wide, high, bits, kind = struct.unpack(">IIBB", raw[16:26])
    if raw[:8] != b"\x89PNG\r\n\x1a\n" or bits != 8 or kind not in (2, 6):
        raise ValueError(f"{png.name} is no picture with 8 bits for each of three or four channels")
    at, packed = 8, b""
    while at < len(raw):
        long, = struct.unpack(">I", raw[at:at + 4])
        if raw[at + 4:at + 8] == b"IDAT":
            packed += raw[at + 8:at + 8 + long]
        at += long + 12
    data, many = zlib.decompress(packed), 3 if kind == 2 else 4
    row, over = wide * many, bytearray(wide * many)
    for y in range(high):
        how, line = data[y * (row + 1)], bytearray(data[y * (row + 1) + 1:(y + 1) * (row + 1)])
        if how == 1:
            for i in range(many, row):
                line[i] = (line[i] + line[i - many]) & 255
        elif how == 2:
            line = bytearray((a + b) & 255 for a, b in zip(line, over))
        elif how == 3:
            for i in range(row):
                line[i] = (line[i] + ((line[i - many] if i >= many else 0) + over[i]) // 2) & 255
        elif how == 4:
            for i in range(row):
                a, b, c = (line[i - many] if i >= many else 0), over[i], (over[i - many] if i >= many else 0)
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        over = line
        yield from (tuple(line[i:i + 3]) for i in range(0, row, many))


def counted(png):
    """How often each colour is there in such a picture."""
    return dict(collections.Counter(points_of(png)))


def palette(seen, keep=(), most=MOST):
    """16 to 32 colours as "0b0d1a 1b2140 ...", from dark to light, and always the same ones for the same pictures."""
    near = {}  # what nobody can tell apart counts as one
    for colour, often in sorted(seen.items()):
        lab = _lab(colour)
        key = tuple(round(v * 40) for v in lab)
        one = near.setdefault(key, [0, [0.0, 0.0, 0.0], colour, -1.0])
        one[0] += often
        for i in range(3):
            one[1][i] += lab[i] * often
        strong = math.hypot(lab[1], lab[2])
        if strong > one[3]:
            one[2:] = [colour, strong]
    # A small thing in a colour of its own matters more than its few points say: a lamp, a scarf.
    points = [([v / one[0] for v in one[1]], math.sqrt(one[0]), one[2]) for one in near.values()]
    fixed = list(dict.fromkeys([DARK, LIGHT, *GLOW] + [tuple(bytes.fromhex(one)) if isinstance(one, str) else tuple(one) for one in keep]))[:most // 2]
    there = [_lab(one) for one in fixed]
    middles = []
    room = most - len(fixed) - 6
    while len(middles) < room and points:
        found = max(points, key=lambda p: min(_far(p[0], m) for m in there + middles) * p[1] ** 0.5)
        if min(_far(found[0], m) for m in there + middles) < 0.0009:
            break
        middles.append(found[0])
    for _ in range(12):  # each goes to the middle of those that lie nearest to it
        sums = [[0.0, 0.0, 0.0, 0.0] for _ in middles]
        for lab, heavy, _ in points:
            at = min(range(len(middles)), key=lambda i: _far(lab, middles[i])) if middles else -1
            if at >= 0 and _far(lab, middles[at]) <= min(_far(lab, m) for m in there):
                for i in range(3):
                    sums[at][i] += lab[i] * heavy
                sums[at][3] += heavy
        middles = [[s[i] / s[3] for i in range(3)] if s[3] else m for s, m in zip(sums, middles)]
    found = fixed[:]
    for middle in middles:  # a true colour of the picture, and not a mixture of many, which would be dull
        colour = min(points, key=lambda p: _far(p[0], middle))[2]
        if min(_far(_lab(colour), _lab(one)) for one in found) > 0.0006:
            found.append(colour)
    labs = [_lab(one) for one in found]
    for colour in SPARE:
        its = _lab(colour)
        if len(found) < most and not any(math.hypot(a, b) > 0.05 and _turned((a, b), its[1:]) < 0.5 and abs(l - its[0]) < 0.17 for l, a, b in labs):
            found.append(colour)
    return " ".join("%02x%02x%02x" % one for one in sorted(found, key=lambda one: (_lab(one)[0], one)))
