#!/usr/bin/env python3
"""THE NEST - One Egg, One Legendary Breakfast (make.fun round 2).

One whole egg served in a crisp shredded-potato nest on a dark slate
plate. Pure Python stdlib, fully deterministic (fixed seed), no network.
Renders a 1024x1024 paletted PNG (own encoder, zlib stdlib) to
$ENTRY_OUTPUT_DIR/entry.png (default /output/entry.png).
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
RNG = random.Random(20261206)

# ---------------------------------------------------------------- palette
# (name, r, g, b)
PAL = [
    ("ink", 20, 16, 12),
    ("wood_dark", 58, 39, 24),
    ("wood_base", 74, 50, 30),
    ("wood_mid", 93, 63, 38),
    ("wood_light", 125, 95, 71),
    ("wood_grain", 46, 30, 18),
    ("wood_warm", 138, 106, 77),
    ("slate_dark", 30, 33, 38),
    ("slate", 43, 47, 54),
    ("slate_light", 74, 80, 90),
    ("slate_rim", 86, 93, 104),
    ("slate_speck", 24, 27, 31),
    ("gold_dark", 110, 60, 16),
    ("caramel", 140, 78, 22),
    ("gold_mid", 178, 110, 36),
    ("gold", 207, 148, 56),
    ("gold_light", 232, 188, 94),
    ("gold_pale", 247, 221, 142),
    ("gold_hi", 251, 227, 161),
    ("crisp", 78, 42, 10),
    ("egg_white", 253, 253, 248),
    ("egg_cream", 247, 243, 232),
    ("egg_edge", 232, 224, 204),
    ("yolk_deep", 168, 84, 12),
    ("yolk_edge", 201, 106, 18),
    ("yolk_mid", 224, 142, 31),
    ("yolk_bright", 247, 183, 51),
    ("yolk_core", 255, 201, 60),
    ("tomato_dark", 140, 26, 28),
    ("tomato", 193, 39, 45),
    ("tomato_bright", 224, 57, 62),
    ("tomato_flesh", 232, 106, 90),
    ("seed", 242, 184, 160),
    ("green_dark", 46, 125, 58),
    ("green", 63, 158, 77),
    ("green_light", 87, 179, 104),
    ("micro", 76, 175, 80),
    ("micro_light", 123, 196, 127),
    ("sage", 143, 169, 143),
    ("sage_dark", 122, 150, 120),
    ("sage_light", 169, 191, 164),
    ("paprika", 193, 68, 14),
    ("paprika_light", 230, 126, 34),
    ("salt", 255, 255, 255),
    ("cream", 245, 238, 218),
    ("bread_crust", 181, 119, 46),
    ("bread_crust_dark", 146, 90, 28),
    ("bread_crumb", 240, 217, 160),
    ("butter", 255, 217, 77),
    ("metal", 185, 190, 198),
    ("metal_dark", 143, 149, 158),
    ("metal_light", 215, 219, 224),
    ("shadow", 26, 18, 12),
    ("banner", 16, 13, 10),
    ("yolk_glow", 255, 214, 110),
]
RGB = [(r, g, b) for _, r, g, b in PAL]
IDX = {name: i for i, (name, _, _, _) in enumerate(PAL)}
NPAL = len(PAL)

_rows = [bytearray(W) for _ in range(H)]
_blend_cache = {}
_nearest_cache = {}


def nearest(r, g, b):
    key = (r >> 2, g >> 2, b >> 2)
    hit = _nearest_cache.get(key)
    if hit is not None:
        return hit
    best, bd = 0, 1 << 30
    for i, (pr, pg, pb) in enumerate(RGB):
        d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
        if d < bd:
            bd, best = d, i
    _nearest_cache[key] = best
    return best


def blend_table(src, alpha):
    """bytes mapping dst index -> blended index for fixed src+alpha."""
    key = (src, round(alpha, 3))
    t = _blend_cache.get(key)
    if t is not None:
        return t
    sr, sg, sb = RGB[src]
    out = bytearray(range(256))
    for i, (dr, dg, db) in enumerate(RGB):
        out[i] = nearest(round(sr * alpha + dr * (1 - alpha)),
                         round(sg * alpha + dg * (1 - alpha)),
                         round(sb * alpha + db * (1 - alpha)))
    t = bytes(out)
    _blend_cache[key] = t
    return t


def _clip_x(x0, x1):
    return max(0, x0), min(W, x1)


def hline(x0, x1, y, idx, alpha=1.0):
    if y < 0 or y >= H:
        return
    x0, x1 = _clip_x(x0, x1)
    if x1 <= x0:
        return
    row = _rows[y]
    if alpha >= 1.0:
        row[x0:x1] = bytes([idx]) * (x1 - x0)
    else:
        row[x0:x1] = row[x0:x1].translate(blend_table(idx, alpha))


def fill_rect(x0, y0, x1, y1, idx, alpha=1.0):
    x0, x1 = _clip_x(x0, x1)
    y0, y1 = max(0, y0), min(H, y1)
    if x1 <= x0 or y1 <= y0:
        return
    if alpha >= 1.0:
        seg = bytes([idx]) * (x1 - x0)
        for y in range(y0, y1):
            _rows[y][x0:x1] = seg
    else:
        t = blend_table(idx, alpha)
        for y in range(y0, y1):
            _rows[y][x0:x1] = _rows[y][x0:x1].translate(t)


def set_px(x, y, idx, alpha=1.0):
    if 0 <= x < W and 0 <= y < H:
        if alpha >= 1.0:
            _rows[y][x] = idx
        else:
            _rows[y][x] = blend_table(idx, alpha)[_rows[y][x]]


def fill_ellipse(cx, cy, rx, ry, idx, alpha=1.0):
    if rx <= 0 or ry <= 0:
        return
    for dy in range(-ry, ry + 1):
        y = cy + dy
        if y < 0 or y >= H:
            continue
        dx = int(rx * math.sqrt(max(0.0, 1.0 - (dy * dy) / (ry * ry))))
        hline(cx - dx, cx + dx + 1, y, idx, alpha)


def fill_circle(cx, cy, r, idx, alpha=1.0):
    fill_ellipse(cx, cy, r, r, idx, alpha)


def disc(x, y, r, idx, alpha=1.0):
    fill_circle(x, y, r, idx, alpha)


def line(x0, y0, x1, y1, idx, thick=1, alpha=1.0):
    dx, dy = x1 - x0, y1 - y0
    steps = max(abs(dx), abs(dy), 1)
    r = max(0, thick // 2)
    for s in range(steps + 1):
        t = s / steps
        x = int(round(x0 + dx * t))
        y = int(round(y0 + dy * t))
        if r:
            disc(x, y, r, idx, alpha)
        else:
            set_px(x, y, idx, alpha)


def polyline(pts, idx, thick=1, alpha=1.0):
    for a, b in zip(pts, pts[1:]):
        line(a[0], a[1], b[0], b[1], idx, thick, alpha)


def fill_poly(pts, idx, alpha=1.0):
    ys = [p[1] for p in pts]
    ymin, ymax = max(0, min(ys)), min(H - 1, max(ys))
    n = len(pts)
    for y in range(ymin, ymax + 1):
        xs = []
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            if (y0 <= y < y1) or (y1 <= y < y0):
                xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            hline(int(math.ceil(xs[k])), int(math.floor(xs[k + 1])) + 1,
                  y, idx, alpha)


def rot_rect(cx, cy, w, h, deg):
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    hw, hh = w / 2.0, h / 2.0
    pts = []
    for sx, sy in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)):
        pts.append((int(cx + sx * ca - sy * sa), int(cy + sx * sa + sy * ca)))
    return pts


def ring(cx, cy, r_out, r_in, idx, alpha=1.0):
    fill_circle(cx, cy, r_out, idx, alpha)
    # punch inner with current background is not possible; caller layers
    # inner fill separately instead. This helper only fills outer disc.
    return r_in


# ---------------------------------------------------------------- 5x7 font
# Glyphs drawn from scratch: 7 rows of 5 cells, '#' = ink.
GLYPHS = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    ",": ("00000", "00000", "00000", "00000", "00100", "00100", "01000"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
}


def text_width(s, scale):
    return len(s) * (5 * scale + scale) - scale


def draw_text(s, cx, y, scale, idx):
    x = cx - text_width(s, scale) // 2
    for ch in s:
        g = GLYPHS.get(ch, GLYPHS[" "])
        for r, row in enumerate(g):
            for c, cell in enumerate(row):
                if cell == "1":
                    fill_rect(x + c * scale, y + r * scale,
                              x + (c + 1) * scale, y + (r + 1) * scale, idx)
        x += 6 * scale


# ---------------------------------------------------------------- scene
def draw_table():
    fill_rect(0, 0, W, H, IDX["wood_base"])
    # planks: vertical bands, alternating tone
    pw = 171
    for i, x0 in enumerate(range(0, W, pw)):
        if i % 2:
            fill_rect(x0, 0, min(W, x0 + pw), H, IDX["wood_mid"], 0.45)
        line(x0, 0, x0, H, IDX["wood_dark"], 3, 0.8)
    # grain: long wavy horizontal lines
    for _ in range(90):
        y0 = RNG.randrange(0, H)
        x0 = RNG.randrange(0, 300)
        ln = RNG.randrange(250, 700)
        pts = []
        ph = RNG.uniform(0, 6.28)
        for s in range(0, ln, 14):
            pts.append((x0 + s, int(y0 + 5 * math.sin(s / 90.0 + ph))))
        col = IDX["wood_grain"] if RNG.random() < 0.7 else IDX["wood_light"]
        polyline(pts, col, 2, 0.35 if col == IDX["wood_grain"] else 0.22)
    # knots
    for _ in range(3):
        kx, ky = RNG.randrange(60, 960), RNG.randrange(60, 960)
        fill_ellipse(kx, ky, 16, 9, IDX["wood_grain"], 0.5)
        fill_ellipse(kx, ky, 8, 4, IDX["wood_dark"], 0.6)
    # warm morning light from top-left, soft shadow bottom-right
    fill_ellipse(280, 180, 520, 380, IDX["wood_warm"], 0.10)
    fill_ellipse(880, 880, 460, 360, IDX["shadow"], 0.14)


def draw_napkin():
    pts = [(852, 636), (1006, 616), (1014, 906), (872, 928)]
    fill_poly(pts, IDX["sage"])
    fill_poly([(852, 636), (1006, 616), (1010, 700), (860, 716)],
              IDX["sage_light"], 0.8)
    line(866, 700, 1008, 682, IDX["sage_dark"], 3, 0.8)
    line(872, 800, 1010, 784, IDX["sage_dark"], 3, 0.6)
    line(880, 900, 1012, 884, IDX["sage_dark"], 3, 0.6)


def draw_fork():
    # shadow
    fill_poly(rot_rect(102, 548, 24, 300, 8), IDX["shadow"], 0.25)
    # handle
    fill_poly(rot_rect(96, 540, 22, 300, 8), IDX["metal_dark"])
    fill_poly(rot_rect(94, 540, 12, 292, 8), IDX["metal"])
    # neck + head
    fill_poly([(78, 380), (112, 376), (104, 420), (86, 422)], IDX["metal_dark"])
    # 4 tines
    for k in range(4):
        x = 70 + k * 12
        fill_rect(x, 322, x + 6, 384, IDX["metal"])
        fill_rect(x, 322, x + 2, 384, IDX["metal_light"])
    fill_rect(66, 378, 122, 386, IDX["metal_dark"])


def draw_plate():
    cx, cy, r = 512, 500, 362
    # soft shadow to bottom-right
    fill_ellipse(cx + 16, cy + 22, r + 6, r - 4, IDX["shadow"], 0.30)
    fill_circle(cx, cy, r, IDX["slate_rim"])
    fill_circle(cx, cy, r - 12, IDX["slate"])
    fill_circle(cx, cy, r - 60, IDX["slate_dark"], 0.35)
    # speckles
    for _ in range(320):
        a = RNG.uniform(0, 6.283)
        rr = RNG.uniform(0, r - 70)
        x = int(cx + rr * math.cos(a))
        y = int(cy + rr * math.sin(a))
        set_px(x, y, IDX["slate_light"] if RNG.random() < 0.5
               else IDX["slate_speck"], 0.5)
    # rim highlight top-left
    for k in range(60):
        a = math.pi * (0.72 + 0.38 * k / 59.0)
        x = int(cx + (r - 6) * math.cos(a))
        y = int(cy + (r - 6) * math.sin(a))
        disc(x, y, 4, IDX["slate_light"], 0.45)


def draw_tomato(cx, cy, r):
    fill_ellipse(cx + 5, cy + 7, r, int(r * 0.92), IDX["shadow"], 0.22)
    # radial gradient: bright centre -> dark edge
    grad = [IDX["tomato_bright"], IDX["tomato"], IDX["tomato"],
            IDX["tomato_dark"]]
    for y in range(cy - r, cy + r + 1):
        for x in range(cx - r, cx + r + 1):
            dx, dy = (x - cx) / r, (y - cy) / (r * 0.92)
            d = math.sqrt(dx * dx + dy * dy)
            if d <= 1.0:
                gi = min(3, int(d * 4))
                _rows[y][x] = grad[gi]
    # cut face: lighter flesh + seeds
    fill_ellipse(cx, cy + 3, int(r * 0.62), int(r * 0.48),
                 IDX["tomato_flesh"], 0.92)
    for sx, sy in ((-14, -2), (12, -6), (0, 8), (-4, -10), (16, 6)):
        fill_ellipse(cx + sx, cy + sy, 6, 3, IDX["seed"], 0.9)
    fill_ellipse(cx - 6, cy, 4, 8, IDX["seed"], 0.7)
    # glossy highlight
    fill_ellipse(cx - int(r * 0.38), cy - int(r * 0.42), 15, 8,
                 IDX["salt"], 0.5)
    # charred skin edge dots
    for _ in range(10):
        a = RNG.uniform(0, 6.283)
        set_px(int(cx + (r - 2) * math.cos(a)),
               int(cy + (r - 2) * math.sin(a)), IDX["crisp"], 0.8)


def draw_microgreens():
    bx, by = 690, 320
    for dx, dy in ((-38, -22), (2, -36), (34, -12)):
        ex, ey = bx + dx, by + dy
        line(bx, by, ex, ey, IDX["green_dark"], 3)
        for lx, ly in ((ex - 10, ey - 4), (ex + 8, ey - 8), (ex, ey + 6)):
            fill_ellipse(lx, ly, 10, 5, IDX["micro"], 1.0)
            fill_ellipse(lx - 2, ly - 1, 6, 3, IDX["micro_light"], 0.9)


def draw_nest():
    cx, cy = 512, 480
    r_out, r_in = 236, 118
    # contact shadow + base ring
    fill_ellipse(cx + 8, cy + 12, r_out + 4, r_out - 6, IDX["shadow"], 0.30)
    fill_circle(cx, cy, r_out, IDX["gold_mid"])
    fill_circle(cx, cy, r_out - 14, IDX["caramel"])
    fill_circle(cx, cy, r_in + 6, IDX["gold_light"])
    # hundreds of curved shreds, darker caramel outside, pale gold inside
    strand_cols = [IDX["gold_hi"], IDX["gold_pale"], IDX["gold_light"],
                   IDX["gold"], IDX["gold_mid"], IDX["caramel"],
                   IDX["gold_dark"]]
    for _ in range(680):
        a = RNG.uniform(0, 6.283)
        rr = RNG.uniform(r_in - 4, r_out - 6)
        # radius -> colour: inner pale, outer dark
        t = (rr - r_in) / max(1.0, r_out - r_in)
        ci = strand_cols[min(6, int(t * 7.0 + RNG.uniform(-0.7, 0.7)))]
        span = RNG.uniform(0.35, 0.85)
        thick = RNG.choice((3, 3, 4, 4, 5))
        pts = []
        steps = RNG.randrange(5, 9)
        for s in range(steps + 1):
            aa = a + span * s / steps
            wob = 7 * math.sin(s * 1.7 + a * 3.0)
            pts.append((int(cx + (rr + wob) * math.cos(aa)),
                        int(cy + (rr + wob) * math.sin(aa))))
        polyline(pts, ci, thick)
    # crisp dark tips near the outer edge
    for _ in range(150):
        a = RNG.uniform(0, 6.283)
        rr = RNG.uniform(r_out - 46, r_out - 4)
        x = int(cx + rr * math.cos(a))
        y = int(cy + rr * math.sin(a))
        line(x, y, x + RNG.randrange(-16, 17), y + RNG.randrange(-10, 11),
             IDX["crisp"] if RNG.random() < 0.6 else IDX["gold_dark"], 3)
    # tiny golden highlights
    for _ in range(170):
        a = RNG.uniform(0, 6.283)
        rr = RNG.uniform(r_in, r_out - 10)
        x = int(cx + rr * math.cos(a))
        y = int(cy + rr * math.sin(a))
        disc(x, y, 2, IDX["gold_hi"], 0.75)


def draw_egg():
    cx, cy = 512, 478
    # soft shadow of the white on the nest bowl
    fill_ellipse(cx + 6, cy + 10, 152, 126, IDX["shadow"], 0.18)
    # organic white: ellipse + edge bumps
    fill_ellipse(cx, cy, 150, 126, IDX["egg_cream"])
    for k in range(14):
        a = k * 6.283 / 14 + RNG.uniform(-0.15, 0.15)
        bx = int(cx + 138 * math.cos(a))
        by = int(cy + 114 * math.sin(a))
        fill_circle(bx, by, RNG.randrange(16, 30), IDX["egg_cream"])
    # gradient: bright centre -> translucent edge
    for y in range(cy - 128, cy + 129):
        for x in range(cx - 152, cx + 153):
            dx, dy = (x - cx) / 150.0, (y - cy) / 126.0
            d = dx * dx + dy * dy
            if d <= 1.0 and _rows[y][x] in (IDX["egg_cream"],):
                if d > 0.72:
                    _rows[y][x] = IDX["egg_edge"]
                elif d > 0.45:
                    _rows[y][x] = IDX["egg_cream"]
                else:
                    _rows[y][x] = IDX["egg_white"]
    # glossy sheen top-left of the white
    fill_ellipse(cx - 52, cy - 58, 62, 26, IDX["egg_white"], 0.55)
    # ---- yolk: one big perfect dome ----
    yx, yy, yr = 512, 470, 80
    # smooth dome ramp: interpolate between anchor colours so the yolk
    # has no hard concentric bands
    anchors = ["yolk_core", "yolk_bright", "yolk_mid", "yolk_edge",
               "yolk_deep"]
    ramp = []
    for s in range(64):
        t = s / 63.0 * (len(anchors) - 1)
        i = min(len(anchors) - 2, int(t))
        f = t - i
        r1, g1, b1 = RGB[IDX[anchors[i]]]
        r2, g2, b2 = RGB[IDX[anchors[i + 1]]]
        ramp.append(nearest(round(r1 + (r2 - r1) * f),
                            round(g1 + (g2 - g1) * f),
                            round(b1 + (b2 - b1) * f)))
    for y in range(yy - yr, yy + yr + 1):
        for x in range(yx - yr, yx + yr + 1):
            dx, dy = x - yx, y - yy
            d = math.sqrt(dx * dx + dy * dy) / yr
            if d <= 1.0:
                # dome light: top brighter
                dd = max(0.0, min(1.0, d - 0.12 * (-dy / yr)))
                _rows[y][x] = ramp[min(63, int(dd * 64))]
    # thin deep rim at the yolk base
    for k in range(120):
        a = k * 6.283 / 120
        x = int(yx + (yr - 1) * math.cos(a))
        y = int(yy + (yr - 1) * math.sin(a))
        set_px(x, y, IDX["yolk_deep"], 0.55)
    # one small soft specular highlight, upper edge of the yolk
    fill_ellipse(484, 432, 20, 11, IDX["salt"], 0.55)
    fill_ellipse(488, 435, 11, 6, IDX["yolk_glow"], 0.7)


def draw_toppings():
    cx, cy = 512, 480
    # chopped spring onion on nest + egg edge
    for _ in range(46):
        a = RNG.uniform(0, 6.283)
        rr = RNG.uniform(122, 232)
        x = int(cx + rr * math.cos(a))
        y = int(cy + rr * math.sin(a))
        col = RNG.choice((IDX["green"], IDX["green_light"], IDX["green_dark"]))
        fill_rect(x, y, x + RNG.randrange(5, 9), y + 3, col)
    for _ in range(10):
        a = RNG.uniform(0, 6.283)
        rr = RNG.uniform(120, 148)
        x = int(cx + rr * math.cos(a))
        y = int(cy + rr * math.sin(a))
        fill_rect(x, y, x + 6, y + 3,
                  RNG.choice((IDX["green"], IDX["green_light"])))
    # smoked paprika dust
    for _ in range(70):
        a = RNG.uniform(0, 6.283)
        rr = RNG.uniform(118, 230)
        x = int(cx + rr * math.cos(a))
        y = int(cy + rr * math.sin(a))
        disc(x, y, RNG.choice((1, 1, 2)),
             RNG.choice((IDX["paprika"], IDX["paprika_light"])), 0.9)
    for _ in range(12):
        x = RNG.randrange(440, 584)
        y = RNG.randrange(400, 545)
        disc(x, y, 1, IDX["paprika"], 0.85)
    # coarse salt sparkle
    for _ in range(44):
        a = RNG.uniform(0, 6.283)
        rr = RNG.uniform(120, 228)
        x = int(cx + rr * math.cos(a))
        y = int(cy + rr * math.sin(a))
        set_px(x, y, IDX["salt"], 0.95)
        if RNG.random() < 0.4:
            set_px(x + 1, y, IDX["salt"], 0.7)


def draw_soldiers():
    for (cx, cy, deg, ln, wd) in ((716, 748, -32, 185, 50),
                                  (792, 688, -58, 175, 46)):
        fill_ellipse(cx + 5, cy + 8, wd, ln // 2, IDX["shadow"], 0.20)
        pts = rot_rect(cx, cy, wd, ln, deg)
        fill_poly(pts, IDX["bread_crust_dark"])
        inner = rot_rect(cx, cy, wd - 12, ln - 12, deg)
        fill_poly(inner, IDX["bread_crust"])
        crumb = rot_rect(cx, cy, wd - 24, ln - 30, deg)
        fill_poly(crumb, IDX["bread_crumb"])
        # melted butter: a soft dollop on the crumb, not a stripe
        a = math.radians(deg)
        bx, by = math.cos(a), math.sin(a)
        mx, my = int(cx + bx * ln * 0.18), int(cy + by * ln * 0.18)
        disc(mx, my, 12, IDX["butter"], 0.85)
        disc(mx + 5, my + 4, 7, IDX["butter"], 0.6)
        disc(mx - 4, my + 3, 5, IDX["yolk_glow"], 0.8)
        # toast freckles
        for _ in range(14):
            fx = RNG.randrange(cx - wd // 2 + 8, cx + wd // 2 - 8)
            fy = RNG.randrange(cy - ln // 2 + 8, cy + ln // 2 - 8)
            set_px(fx, fy, IDX["bread_crust_dark"], 0.6)


def draw_steam():
    for sx in (458, 512, 566):
        pts = []
        for y in range(300, 172, -6):
            wob = 22 * math.sin((300 - y) / 42.0 + sx / 90.0)
            pts.append((int(sx + wob), y))
        polyline(pts, IDX["salt"], 6, 0.06)
        polyline(pts, IDX["salt"], 3, 0.05)


def draw_banner():
    fill_rect(0, 898, W, 902, IDX["gold"])
    fill_rect(0, 902, W, H, IDX["banner"])
    draw_text("ONE EGG, ONE NEST", 512, 916, 6, IDX["cream"])
    draw_text("A SINGLE EGG, STRETCHED INTO A FEAST", 512, 972, 3,
              IDX["gold_light"])


def render():
    draw_table()
    draw_napkin()
    draw_fork()
    draw_plate()
    draw_tomato(300, 640, 54)
    draw_tomato(755, 590, 50)
    draw_nest()
    draw_egg()
    draw_toppings()
    draw_microgreens()
    draw_soldiers()
    draw_steam()
    draw_banner()


# ---------------------------------------------------------------- PNG encode
def png_bytes():
    def chunk(typ, data):
        return (struct.pack(">I", len(data)) + typ + data +
                struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF))
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 3, 0, 0, 0)
    plte = b"".join(bytes((r, g, b)) for r, g, b in RGB)
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw += _rows[y]
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"PLTE", plte) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    os.umask(0o022)
    outdir = os.environ.get("ENTRY_OUTPUT_DIR", "/output")
    os.makedirs(outdir, exist_ok=True)
    render()
    data = png_bytes()
    path = os.path.join(outdir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)
    print("wrote %s %d bytes" % (path, len(data)))


if __name__ == "__main__":
    main()
