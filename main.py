#!/usr/bin/env python3
"""Caught Red-Handed: The Guilty Cat.

Pure-stdlib cartoon renderer (no Pillow in the grader). Draws at 2x and
box-downsamples for clean anti-aliased edges, then writes a 1024x1024 PNG
to /output/entry.png (falling back to ./entry.png outside the sandbox).
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor
CW, CH = W * SS, H * SS    # canvas size

# ---------------------------------------------------------------- palette
INK    = (43, 30, 24)       # warm near-black outline
CREAM  = (253, 243, 222)
WALL   = (250, 231, 196)
WALL2  = (244, 214, 168)
TABLE  = (176, 113, 64)
TABLE2 = (146, 88, 46)
ORANGE = (245, 149, 50)
ORANGE_D = (214, 106, 28)
ORANGE_L = (255, 190, 102)
BELLY  = (255, 236, 205)
PINK   = (244, 130, 140)
PINK_D = (214, 84, 102)
WHITE  = (255, 255, 255)
COFFEE = (74, 42, 22)
COFFEE_L = (122, 74, 38)
MUG    = (38, 132, 160)
MUG_D  = (24, 96, 122)
RED    = (205, 52, 48)
YELLOW = (250, 199, 44)
GREEN  = (92, 158, 92)
GREY   = (150, 140, 132)

canvas = bytearray(bytes(WALL) * (CW * CH))


def _span(y, x0, x1, col):
    if y < 0 or y >= CH:
        return
    x0 = max(0, x0); x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    canvas[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)


def rect(x, y, w, h, col):
    x, y, w, h = int(x * SS), int(y * SS), int(w * SS), int(h * SS)
    for yy in range(y, y + h):
        _span(yy, x, x + w - 1, col)


def ellipse(cx, cy, rx, ry, col):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    for yy in range(int(cy - ry), int(cy + ry) + 1):
        t = (yy - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _span(yy, int(cx - dx), int(cx + dx), col)


def circle(cx, cy, r, col):
    ellipse(cx, cy, r, r, col)


def poly(pts, col):
    p = [(x * SS, y * SS) for x, y in pts]
    ys = [q[1] for q in p]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        n = len(p)
        for i in range(n):
            x1, y1 = p[i]; x2, y2 = p[(i + 1) % n]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(yy, int(xs[i]), int(xs[i + 1]), col)


def line(x1, y1, x2, y2, w, col):
    """Thick round-capped segment."""
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy) or 1
    nx, ny = -dy / ln * w / 2, dx / ln * w / 2
    poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
          (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col)
    circle(x1, y1, w / 2, col)
    circle(x2, y2, w / 2, col)


def polyline(pts, w, col):
    for a, b in zip(pts, pts[1:]):
        line(a[0], a[1], b[0], b[1], w, col)


def arc(cx, cy, rx, ry, a0, a1, w, col, steps=40):
    pts = [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / steps)),
            cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / steps)))
           for i in range(steps + 1)]
    polyline(pts, w, col)


def bez(p0, p1, p2, p3, w, col, steps=36):
    pts = []
    for i in range(steps + 1):
        t = i / steps; u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    polyline(pts, w, col)
    return pts


def rrect(x, y, w, h, r, col):
    rect(x + r, y, w - 2 * r, h, col)
    rect(x, y + r, w, h - 2 * r, col)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, col)


def outlined_ellipse(cx, cy, rx, ry, fill, ow=7):
    ellipse(cx, cy, rx + ow, ry + ow, INK)
    ellipse(cx, cy, rx, ry, fill)


def outlined_poly(pts, fill, ow=7):
    poly(pts, fill)
    polyline(pts + [pts[0]], ow, INK)


# ------------------------------------------------------------------- text
# Tiny stroke font: each glyph is polylines on a 10x14 grid.
FONT = {
    'A': [[(0, 14), (5, 0), (10, 14)], [(2.2, 9), (7.8, 9)]],
    'B': [[(1, 14), (1, 0), (6, 0), (8.5, 2), (8.5, 5), (6, 7), (1, 7)],
          [(6, 7), (9, 9), (9, 12), (6, 14), (1, 14)]],
    'C': [[(9, 3), (6, 0.5), (3, 0.5), (0.5, 4), (0.5, 10), (3, 13.5), (6, 13.5), (9, 11)]],
    'D': [[(1, 14), (1, 0), (5, 0), (9, 4), (9, 10), (5, 14), (1, 14)]],
    'E': [[(9, 0), (1, 0), (1, 14), (9, 14)], [(1, 7), (7, 7)]],
    'F': [[(9, 0), (1, 0), (1, 14)], [(1, 7), (7, 7)]],
    'G': [[(9, 3), (6, 0.5), (3, 0.5), (0.5, 4), (0.5, 10), (3, 13.5), (9, 13.5), (9, 8), (5.5, 8)]],
    'H': [[(1, 0), (1, 14)], [(9, 0), (9, 14)], [(1, 7), (9, 7)]],
    'I': [[(5, 0), (5, 14)], [(2, 0), (8, 0)], [(2, 14), (8, 14)]],
    'K': [[(1, 0), (1, 14)], [(9, 0), (1.5, 7), (9, 14)]],
    'L': [[(1, 0), (1, 14), (9, 14)]],
    'M': [[(0.5, 14), (0.5, 0), (5, 7), (9.5, 0), (9.5, 14)]],
    'N': [[(1, 14), (1, 0), (9, 14), (9, 0)]],
    'O': [[(5, 0), (8.5, 1.5), (9.5, 7), (8.5, 12.5), (5, 14), (1.5, 12.5), (0.5, 7), (1.5, 1.5), (5, 0)]],
    'P': [[(1, 14), (1, 0), (6.5, 0), (9, 2.5), (9, 5.5), (6.5, 8), (1, 8)]],
    'R': [[(1, 14), (1, 0), (6.5, 0), (9, 2.5), (9, 5.5), (6.5, 8), (1, 8)],
          [(5.5, 8), (9.5, 14)]],
    'S': [[(8.5, 2.5), (5.5, 0), (2, 1), (1, 4.5), (3, 7), (7, 8), (9, 10.5), (7, 13.5), (3, 14), (0.8, 11.5)]],
    'T': [[(0.5, 0), (9.5, 0)], [(5, 0), (5, 14)]],
    'U': [[(1, 0), (1, 10), (3, 13.5), (7, 13.5), (9, 10), (9, 0)]],
    'V': [[(0.5, 0), (5, 14), (9.5, 0)]],
    'W': [[(0, 0), (2.5, 14), (5, 5), (7.5, 14), (10, 0)]],
    'Y': [[(0.5, 0), (5, 6), (9.5, 0)], [(5, 6), (5, 14)]],
    '1': [[(2.5, 3), (5.5, 0), (5.5, 14)], [(2, 14), (9, 14)]],
    '2': [[(1.5, 3.5), (4, 0.5), (7.5, 1), (8.5, 4.5), (1, 14), (9, 14)]],
    '3': [[(1.5, 2), (5, 0), (8.5, 2.5), (6, 6.5), (3.5, 7)],
          [(6, 6.5), (9, 9.5), (7, 13.5), (3, 14), (1, 11.5)]],
    '.': [[(5, 13.2), (5.01, 13.2)]],
    '!': [[(5, 0), (5, 9.5)], [(5, 13.2), (5.01, 13.2)]],
    "'": [[(5, 0), (4, 3.5)]],
    '-': [[(1.5, 7), (8.5, 7)]],
    ':': [[(5, 3.5), (5.01, 3.5)], [(5, 10.5), (5.01, 10.5)]],
    ' ': [],
}


def text(s, cx, y, size, col, weight=None, spacing=1.28):
    """Draw centred stroke text; size = glyph height in px."""
    w = weight or max(3.0, size * 0.16)
    adv = size * 10 / 14 * spacing
    x = cx - adv * len(s) / 2
    for ch in s.upper():
        for stroke in FONT.get(ch, []):
            pts = [(x + gx * size / 14, y + gy * size / 14) for gx, gy in stroke]
            if len(pts) == 1:
                circle(pts[0][0], pts[0][1], w * 0.62, col)
            else:
                polyline(pts, w, col)
        x += adv
    return adv * len(s)


# ------------------------------------------------------------------ scene
def draw():
    # wall + wainscot stripe
    rect(0, 0, 1024, 1024, WALL)
    rect(0, 560, 1024, 90, WALL2)
    for x in range(40, 1024, 120):
        rect(x, 0, 3, 560, (240, 216, 178))

    # window with morning sun (top right, behind the drama)
    rrect(742, 56, 232, 252, 14, INK)
    rrect(754, 68, 208, 228, 10, (186, 226, 240))
    circle(902, 128, 34, YELLOW)
    ellipse(812, 140, 44, 17, WHITE)
    ellipse(848, 128, 34, 15, WHITE)
    rect(850, 68, 9, 228, INK)
    rect(754, 176, 208, 9, INK)

    # clock: 9:01 Monday energy
    outlined_ellipse(118, 150, 66, 66, WHITE, 6)
    for a in range(0, 360, 30):
        r1 = 52 if a % 90 == 0 else 56
        line(118 + r1 * math.cos(math.radians(a)), 150 + r1 * math.sin(math.radians(a)),
             118 + 60 * math.cos(math.radians(a)), 150 + 60 * math.sin(math.radians(a)), 4, INK)
    line(118, 150, 124, 104, 8, INK)          # minute hand just past 12
    line(118, 150, 82, 150, 8, RED)           # hour hand on 9: 9:01 Monday
    circle(118, 150, 8, INK)
    text("MONDAY", 118, 232, 30, INK)

    # table
    rect(0, 648, 1024, 376, TABLE)
    rect(0, 648, 1024, 16, TABLE2)
    for y in (716, 796, 884, 962):
        rect(0, y, 1024, 5, TABLE2)
    for x, y, ln in ((90, 756, 180), (560, 846, 220), (150, 926, 260), (700, 756, 150)):
        line(x, y, x + ln, y, 4, (160, 100, 56))

    # soft shadows on the table
    ellipse(392, 930, 300, 42, (150, 92, 50))
    ellipse(812, 782, 150, 30, (150, 92, 50))

    # ---- coffee spill: big glossy puddle running toward the viewer
    spill = [(640, 730), (724, 706), (820, 712), (894, 742), (934, 792),
             (918, 850), (852, 896), (756, 914), (664, 896), (606, 850),
             (592, 790), (606, 752)]
    poly(spill, COFFEE)
    ellipse(762, 812, 168, 96, COFFEE)       # round the blob into liquid
    ellipse(664, 828, 84, 62, COFFEE)
    ellipse(866, 806, 76, 66, COFFEE)
    polyline(spill + [spill[0]], 6, (52, 30, 16))
    ellipse(756, 800, 132, 42, COFFEE_L)
    ellipse(706, 782, 66, 16, (176, 118, 66))
    ellipse(828, 842, 52, 13, (160, 104, 58))
    arc(700, 830, 90, 30, 15, 150, 7, (196, 140, 84))   # glossy ripple
    # drip trail from mug mouth
    bez((806, 724), (780, 748), (742, 758), (706, 772), 20, COFFEE)
    # splashes + droplets
    for cx, cy, r in ((560, 820, 13), (590, 884, 10), (952, 742, 12),
                      (972, 816, 9), (640, 928, 11), (880, 932, 13), (540, 748, 8)):
        circle(cx, cy, r, COFFEE)
    for cx, cy in ((618, 700), (958, 700), (520, 790)):
        circle(cx, cy, 5, COFFEE)

    # paw prints in the coffee, leading straight to the suspect
    def pawprint(cx, cy, s, ang):
        ca, sa = math.cos(ang), math.sin(ang)
        def rot(dx, dy):
            return cx + (dx * ca - dy * sa) * s, cy + (dx * sa + dy * ca) * s
        px, py = rot(0, 6)
        ellipse(px, py, 15 * s, 12 * s, (196, 140, 84))
        for dx, dy in ((-16, -8), (-6, -14), (6, -14), (16, -8)):
            px, py = rot(dx, dy)
            ellipse(px, py, 6 * s, 8 * s, (196, 140, 84))
    pawprint(706, 862, 1.15, -0.5)     # pale print inside the spill
    pawprint(542, 758, 0.95, -0.9)     # trail across the table to the cat

    # ---- knocked-over mug (on its side, mouth toward the spill)
    # handle behind
    arc(896, 700, 46, 52, -80, 200, 17, INK)
    arc(896, 700, 46, 52, -80, 200, 9, MUG_D)
    # body: trapezoid lying down
    mug = [(748, 648), (884, 632), (900, 742), (762, 764)]
    outlined_poly(mug, MUG, 8)
    # rim / mouth ellipse with coffee inside
    outlined_ellipse(756, 706, 26, 58, (240, 248, 250), 7)
    ellipse(756, 706, 15, 44, COFFEE)
    ellipse(752, 690, 6, 20, COFFEE_L)
    # label on the mug: whose coffee was it? (the whole tragedy)
    line(872, 634, 886, 744, 10, YELLOW)
    text("BOSS", 834, 684, 25, WHITE, weight=5.5)
    text("MUG", 834, 714, 25, YELLOW, weight=5.5)
    # steam curls of fresh disaster
    for sx in (724, 776):
        bez((sx, 636), (sx - 26, 596), (sx + 26, 566), (sx, 524), 9, GREY)
    # exclamation of impact
    text("!", 936, 566, 92, RED, weight=15)

    # ============================================================ THE CAT
    # tail curled around, tip twitching up
    bez((196, 872), (84, 860), (66, 742), (128, 668), 62, INK)
    bez((196, 872), (84, 860), (66, 742), (128, 668), 48, ORANGE)
    arc(118, 700, 34, 34, 100, 280, 15, ORANGE_D)  # tail stripes
    arc(96, 780, 34, 34, 100, 280, 15, ORANGE_D)

    # body (sitting, very still, extremely innocent)
    outlined_ellipse(392, 742, 196, 178, ORANGE, 8)
    ellipse(392, 790, 118, 122, BELLY)
    # haunches
    outlined_ellipse(238, 836, 84, 74, ORANGE, 7)
    outlined_ellipse(548, 836, 84, 74, ORANGE, 7)
    # body stripes
    for cx, cy, a0, a1 in ((252, 690, 200, 290), (262, 752, 190, 280),
                           (536, 690, 250, 340), (526, 752, 260, 350)):
        arc(cx, cy, 46, 46, a0, a1, 13, ORANGE_D)

    # front legs planted stiffly; right paw still hovering by the mug
    outlined_ellipse(322, 856, 44, 74, ORANGE, 7)
    # extended guilty arm reaching toward the mug, paw dripping coffee
    bez((512, 726), (588, 706), (640, 682), (688, 652), 66, INK)
    bez((512, 726), (588, 706), (640, 682), (688, 652), 52, ORANGE)
    outlined_ellipse(700, 646, 46, 40, ORANGE_L, 7)
    for dx in (-24, 0, 24):                       # toe beans
        ellipse(700 + dx, 622, 10, 13, PINK)
    ellipse(700, 652, 17, 14, PINK)
    circle(676, 688, 9, COFFEE)                   # coffee dripping off paw
    circle(700, 706, 7, COFFEE)
    line(700, 684, 700, 698, 5, COFFEE)

    # feet
    outlined_ellipse(292, 918, 72, 34, ORANGE_L, 7)
    outlined_ellipse(500, 918, 72, 34, ORANGE_L, 7)
    for fx in (262, 292, 322, 470, 500, 530):
        line(fx, 900, fx, 922, 5, INK)

    # ears flattened sideways in shame (tips drooping out, not up)
    outlined_poly([(252, 330), (104, 372), (196, 478)], ORANGE, 8)
    outlined_poly([(532, 330), (680, 372), (588, 478)], ORANGE, 8)
    poly([(238, 360), (152, 386), (208, 446)], PINK)
    poly([(546, 360), (632, 386), (576, 446)], PINK)

    # head
    outlined_ellipse(392, 452, 212, 182, ORANGE, 9)
    # forehead stripes
    for dx, ln in ((-72, 44), (-26, 56), (22, 56), (68, 44)):
        line(392 + dx, 292, 392 + dx * 1.12, 292 + ln, 14, ORANGE_D)
    # cheek fluff
    for sx, sgn in ((196, -1), (588, 1)):
        for dy in (-26, 14, 54):
            poly([(sx, 500 + dy), (sx + sgn * 52, 522 + dy), (sx, 544 + dy)], ORANGE)
    # muzzle
    ellipse(392, 548, 104, 72, BELLY)

    # HUGE guilty eyes, pupils slid sideways toward the mug
    for ex in (306, 478):
        outlined_ellipse(ex, 452, 62, 74, WHITE, 8)
        circle(ex + 36, 482, 27, (52, 96, 52))    # iris slid hard right-down
        circle(ex + 41, 487, 15, INK)             # pupil, staring at the mug
        circle(ex + 32, 472, 7, WHITE)            # highlight
        circle(ex + 49, 499, 4, WHITE)
    # raised worried brows
    arc(306, 368, 58, 34, 195, 330, 11, INK)
    arc(478, 368, 58, 34, 210, 345, 11, INK)
    # sweat drops of panic
    for sx, sy in ((168, 380), (618, 372), (596, 300)):
        poly([(sx, sy - 26), (sx - 14, sy + 8), (sx + 14, sy + 8)], (110, 190, 235))
        circle(sx, sy + 8, 14, (110, 190, 235))

    # nose + wobbly guilty mouth
    poly([(372, 528), (412, 528), (392, 550)], PINK_D)
    polyline([(372, 528), (412, 528), (392, 550), (372, 528)], 5, INK)
    wob = [(330 + i * 11, 584 + (7 if i % 2 else -7)) for i in range(12)]
    polyline(wob, 8, INK)
    # one fang of shame
    poly([(436, 578), (452, 578), (444, 604)], WHITE)
    polyline([(436, 578), (452, 578), (444, 604), (436, 578)], 4, INK)
    # drooping whiskers
    for sgn in (-1, 1):
        for dy, droop in ((-16, 6), (6, 26), (28, 48)):
            bez((392 + sgn * 78, 540 + dy), (392 + sgn * 150, 536 + dy + droop // 2),
                (392 + sgn * 205, 548 + dy + droop), (392 + sgn * 238, 566 + dy + droop),
                5, INK)
    # blush of shame
    ellipse(238, 548, 34, 18, (250, 170, 150))
    ellipse(546, 548, 34, 18, (250, 170, 150))

    # evidence markers
    def marker(cx, cy, n):
        outlined_poly([(cx - 30, cy + 26), (cx + 30, cy + 26),
                       (cx + 18, cy - 26), (cx - 18, cy - 26)], YELLOW, 6)
        text(n, cx, cy - 17, 34, INK, weight=6)
    marker(640, 934, "1")
    marker(958, 884, "2")
    marker(96, 916, "3")

    # collar + bell + a tag that protests too much
    arc(392, 596, 150, 62, 25, 155, 20, RED)
    outlined_ellipse(392, 664, 24, 24, YELLOW, 6)
    line(376, 672, 408, 672, 5, INK)
    circle(392, 680, 5, INK)

    # headline banner + the lie, sized to actually fit their plates
    rrect(242, 24, 540, 92, 24, INK)
    rrect(252, 34, 520, 72, 18, RED)
    text("ACT NATURAL.", 512, 48, 46, WHITE, weight=9, spacing=1.14)
    rrect(262, 128, 500, 58, 28, INK)
    rrect(270, 136, 484, 42, 21, WHITE)
    text("I WAS NEVER HERE.", 512, 143, 30, INK, weight=6, spacing=1.14)

    # crime-scene tape along the bottom
    poly([(0, 976), (1024, 946), (1024, 1012), (0, 1042)], YELLOW)
    polyline([(0, 976), (1024, 946)], 6, INK)
    polyline([(0, 1042), (1024, 1012)], 6, INK)
    text("CRIME SCENE - DO NOT LICK - CRIME SCENE", 512, 974, 25, INK, weight=5)


# ------------------------------------------------------------------- PNG
def write_png(path):
    # box-downsample SS x SS -> 1024x1024
    raw = bytearray()
    src = canvas
    for y in range(H):
        raw.append(0)
        r0 = (2 * y) * CW * 3
        r1 = (2 * y + 1) * CW * 3
        row = bytearray(W * 3)
        for x in range(W):
            i = x * 6
            o = x * 3
            row[o] = (src[r0 + i] + src[r0 + i + 3] + src[r1 + i] + src[r1 + i + 3]) >> 2
            row[o + 1] = (src[r0 + i + 1] + src[r0 + i + 4] + src[r1 + i + 1] + src[r1 + i + 4]) >> 2
            row[o + 2] = (src[r0 + i + 2] + src[r0 + i + 5] + src[r1 + i + 2] + src[r1 + i + 5]) >> 2
        raw += row

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    draw()
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
        n = write_png(out)
    except OSError:
        out = os.path.join(os.getcwd(), "entry.png")
        n = write_png(out)
    print(f"wrote {out} ({n} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
