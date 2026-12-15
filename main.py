#!/usr/bin/env python3
"""Deny Everything: The Golden Retriever Sofa Cushion Contest.

A program that draws ONE editorial cartoon: a golden retriever sitting
proudly in the middle of a sofa cushion that has well and truly exploded,
white fluff everywhere, wearing the unshakeable calm of a dog who is
certain nothing happened. The speech bubble carries the denial.

Pure standard library. Deterministic: fixed coordinates, no randomness,
no time, no network. Renders at 2x and downsamples for smooth edges,
then writes a PNG to /output/entry.png (<= 1024x1024, <= 1 MiB).

Run:  python3 -P -s main.py
"""

import os
import struct
import sys
import zlib

# ---------------------------------------------------------------- canvas
SS = 2                      # supersampling factor
W, H = 1024, 1024           # final size
CW, CH = W * SS, H * SS     # canvas size

# Palette (editorial cartoon: limited, punchy)
WALL = (247, 228, 196)
WALL_DARK = (238, 214, 172)
FLOOR = (198, 138, 78)
FLOOR_DARK = (169, 111, 53)
RUG = (217, 108, 74)
RUG_DARK = (190, 84, 52)
SOFA = (160, 44, 38)
SOFA_LIGHT = (178, 58, 48)
SOFA_DARK = (142, 36, 31)
SOFA_LINE = (87, 21, 18)
GOLD = (233, 168, 59)
GOLD_DARK = (201, 131, 39)
GOLD_DEEP = (185, 122, 36)
CREAM = (247, 227, 176)
FLUFF = (255, 255, 255)
FLUFF_SHADE = (232, 228, 218)
INK = (43, 35, 32)
WHITE = (255, 255, 255)
SKY = (191, 220, 232)
FRAME = (107, 74, 47)
BALL_RED = (203, 60, 48)

buf = bytearray(CW * CH * 3)


def _set(x, y, c):
    if 0 <= x < CW and 0 <= y < CH:
        i = (y * CW + x) * 3
        buf[i] = c[0]
        buf[i + 1] = c[1]
        buf[i + 2] = c[2]


def _hspan(y, x0, x1, c):
    """Fill one horizontal run on canvas row y (canvas coords)."""
    if y < 0 or y >= CH:
        return
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    n = x1 - x0 + 1
    buf[i:i + n * 3] = bytes(c) * n


def S(v):
    """Scale a final-space coordinate to canvas space."""
    return int(round(v * SS))


def ellipse(cx, cy, rx, ry, c):
    """Filled ellipse, centre/radii in final-space coords."""
    cx, cy, rx, ry = S(cx), S(cy), S(rx), S(ry)
    if rx <= 0 or ry <= 0:
        return
    for y in range(cy - ry, cy + ry + 1):
        dy = (y - cy) / ry
        dx = rx * (1.0 - dy * dy) ** 0.5
        _hspan(y, int(cx - dx), int(cx + dx), c)


def ellipse_outline(cx, cy, rx, ry, c, fill, w=3):
    ellipse(cx, cy, rx + w, ry + w, c)
    ellipse(cx, cy, rx, ry, fill)


def rect(x0, y0, x1, y1, c):
    x0, y0, x1, y1 = S(x0), S(y0), S(x1), S(y1)
    if x0 > x1:
        x0, x1 = x1, x0
    if y0 > y1:
        y0, y1 = y1, y0
    row = bytes(c) * (x1 - x0 + 1)
    for y in range(max(0, y0), min(CH, y1 + 1)):
        i = (y * CW + max(0, x0)) * 3
        buf[i:i + len(row)] = row


def rrect(x0, y0, x1, y1, r, c):
    """Filled rounded rectangle, final-space coords."""
    rect(x0 + r, y0, x1 - r, y1, c)
    rect(x0, y0 + r, x1, y1 - r, c)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        ellipse(cx, cy, r, r, c)


def poly(points, c):
    """Filled polygon, final-space coords, scanline fill."""
    pts = [(S(x), S(y)) for x, y in points]
    if len(pts) < 3:
        return
    ys = [p[1] for p in pts]
    for y in range(max(0, min(ys)), min(CH, max(ys) + 1)):
        xs = []
        n = len(pts)
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            if (y0 <= y < y1) or (y1 <= y < y0):
                xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _hspan(y, int(xs[i]), int(xs[i + 1]), c)


def thick_line(x0, y0, x1, y1, w, c):
    """A thick line drawn as a filled quad, final-space coords."""
    import math
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy)
    if ln == 0:
        ellipse(x0, y0, w / 2, w / 2, c)
        return
    nx, ny = -dy / ln * w / 2, dx / ln * w / 2
    poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
          (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], c)
    ellipse(x0, y0, w / 2, w / 2, c)
    ellipse(x1, y1, w / 2, w / 2, c)


def poly_outline(points, c, w=4):
    n = len(points)
    for i in range(n):
        x0, y0 = points[i]
        x1, y1 = points[(i + 1) % n]
        thick_line(x0, y0, x1, y1, w, c)


# ------------------------------------------------------------------- font
# 5x7 pixel font, only the glyphs the bubble needs.
FONT = {
    'I': [" ### ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", " ### "],
    't': ["  #  ", "  #  ", " ### ", "  #  ", "  #  ", "  #  ", "   # "],
    'w': ["     ", "     ", "#   #", "#   #", "# # #", "# # #", " # # "],
    'a': ["     ", "     ", " ### ", "    #", " ####", "#   #", " ### "],
    's': ["     ", "     ", " ####", "#    ", " ### ", "    #", "#### "],
    'n': ["     ", "     ", "## # ", "#  ##", "#   #", "#   #", "#   #"],
    "'": ["  #  ", "  #  ", " #   ", "     ", "     ", "     ", "     "],
    'm': ["     ", "     ", "## ##", "# # #", "# # #", "# # #", "# # #"],
    'e': ["     ", "     ", " ### ", "#   #", "#####", "#    ", " ### "],
    '.': ["     ", "     ", "     ", "     ", "     ", " ##  ", " ##  "],
    ' ': ["     ", "     ", "     ", "     ", "     ", "     ", "     "],
}


def draw_text(text, x, y, scale, c):
    """Draw text with the pixel font; x,y = top-left, final-space."""
    cx = x
    for ch in text:
        g = FONT.get(ch, FONT[' '])
        for row, line in enumerate(g):
            for col, px in enumerate(line):
                if px == '#':
                    rect(cx + col * scale, y + row * scale,
                         cx + (col + 1) * scale - 1,
                         y + (row + 1) * scale - 1, c)
        cx += 6 * scale


def text_width(text, scale):
    return len(text) * 6 * scale - scale


# ------------------------------------------------------------------ scene
def draw_background():
    rect(0, 0, W, 620, WALL)
    # subtle wall shading band
    rect(0, 600, W, 620, WALL_DARK)
    # floor
    rect(0, 620, W, H, FLOOR)
    for y in (700, 790, 880, 965):
        rect(0, y, W, y + 5, FLOOR_DARK)
    for x in (180, 430, 690, 920):
        rect(x, 620, x + 5, H, FLOOR_DARK)
    # rug under the sofa
    ellipse_outline(512, 940, 470, 62, RUG_DARK, RUG, 5)
    # framed picture on the wall (a bone portrait)
    rrect(78, 96, 252, 268, 10, FRAME)
    rect(96, 114, 234, 250, SKY)
    ellipse(150, 182, 26, 26, WHITE)
    ellipse(214, 182, 26, 26, WHITE)
    rect(150, 168, 214, 196, WHITE)
    ellipse(150, 196, 26, 26, WHITE)
    ellipse(214, 196, 26, 26, WHITE)


def draw_sofa():
    # backrest
    rrect(66, 536, 958, 806, 26, SOFA_LINE)
    rrect(74, 544, 950, 798, 22, SOFA)
    # back cushions left and right of the dog
    rrect(104, 566, 330, 776, 18, SOFA_LINE)
    rrect(110, 572, 324, 770, 14, SOFA_LIGHT)
    rrect(694, 566, 920, 776, 18, SOFA_LINE)
    rrect(700, 572, 914, 770, 14, SOFA_LIGHT)
    # cushion buttons
    ellipse(217, 668, 10, 10, SOFA_DARK)
    ellipse(807, 668, 10, 10, SOFA_DARK)
    # armrests
    rrect(66, 660, 196, 958, 24, SOFA_LINE)
    rrect(74, 668, 188, 950, 20, SOFA)
    rrect(828, 660, 958, 958, 24, SOFA_LINE)
    rrect(836, 668, 950, 950, 20, SOFA)
    # seat base
    rrect(66, 800, 958, 958, 22, SOFA_LINE)
    rrect(74, 808, 950, 950, 18, SOFA_DARK)
    # intact side seat cushions
    rrect(196, 800, 420, 884, 14, SOFA_LINE)
    rrect(202, 806, 414, 878, 10, SOFA_LIGHT)
    rrect(604, 800, 828, 884, 14, SOFA_LINE)
    rrect(610, 806, 822, 878, 10, SOFA_LIGHT)


def fluff_puff(cx, cy, r, shade=True):
    """One fluffy white tuft: cluster of overlapping circles."""
    ellipse_outline(cx, cy, r, int(r * 0.82), FLUFF_SHADE, FLUFF, 3)
    ellipse(cx - int(r * 0.55), cy - int(r * 0.25), int(r * 0.55),
            int(r * 0.45), FLUFF)
    ellipse(cx + int(r * 0.5), cy - int(r * 0.3), int(r * 0.5),
            int(r * 0.42), FLUFF)
    ellipse(cx, cy - int(r * 0.45), int(r * 0.5), int(r * 0.4), FLUFF)
    if shade:
        ellipse(cx + int(r * 0.2), cy + int(r * 0.35), int(r * 0.45),
                int(r * 0.28), FLUFF_SHADE)


def draw_burst():
    """The exploded middle cushion: torn flaps + fluff volcano."""
    # torn fabric flaps sticking up on both sides of the dog
    flap_l = [(320, 820), (352, 640), (388, 700), (424, 650),
              (452, 810), (420, 840)]
    flap_r = [(704, 820), (672, 640), (636, 700), (600, 650),
              (572, 810), (604, 840)]
    poly_outline(flap_l, SOFA_LINE, 5)
    poly(flap_l, SOFA_LIGHT)
    poly_outline(flap_r, SOFA_LINE, 5)
    poly(flap_r, SOFA_LIGHT)
    # burst seam zigzag across the middle seat
    seam = [(420, 830), (452, 806), (478, 832), (508, 804),
            (540, 832), (570, 806), (604, 830)]
    poly_outline(seam, SOFA_LINE, 5)
    # fluff mound the dog sits in
    fluff_puff(430, 836, 52)
    fluff_puff(512, 852, 66)
    fluff_puff(596, 836, 52)
    fluff_puff(470, 812, 44)
    fluff_puff(556, 812, 44)
    # fluff bursting up at the dog's shoulders, beside the head
    fluff_puff(352, 690, 46)
    fluff_puff(672, 690, 46)
    fluff_puff(318, 748, 40)
    fluff_puff(706, 748, 40)
    fluff_puff(392, 742, 40)
    fluff_puff(632, 742, 40)
    fluff_puff(452, 700, 34)
    fluff_puff(572, 700, 34)
    # airborne puffs with motion ticks
    fluff_puff(300, 640, 26)
    fluff_puff(724, 640, 26)
    fluff_puff(250, 520, 20)
    fluff_puff(774, 520, 20)
    thick_line(262, 566, 292, 596, 5, FLUFF_SHADE)
    thick_line(762, 566, 732, 596, 5, FLUFF_SHADE)
    # fluff scattered on the sofa arms, seat cushions and floor
    fluff_puff(130, 700, 24)
    fluff_puff(894, 700, 24)
    fluff_puff(300, 840, 22)
    fluff_puff(724, 840, 22)
    fluff_puff(280, 945, 20)
    fluff_puff(745, 950, 24)
    fluff_puff(160, 990, 16)
    fluff_puff(870, 985, 20)


def draw_dog():
    # tail wagging out to the right, behind the body
    thick_line(648, 842, 742, 786, 40, GOLD_DEEP)
    thick_line(648, 842, 742, 786, 28, GOLD)
    ellipse(750, 780, 26, 26, GOLD)
    # haunches
    ellipse_outline(392, 872, 74, 58, GOLD_DEEP, GOLD, 4)
    ellipse_outline(632, 872, 74, 58, GOLD_DEEP, GOLD, 4)
    # torso (sitting, upright)
    ellipse_outline(512, 768, 188, 152, GOLD_DEEP, GOLD, 5)
    # cream chest
    ellipse(512, 800, 108, 96, CREAM)
    # front legs
    rrect(438, 776, 502, 916, 20, GOLD_DEEP)
    rrect(522, 776, 586, 916, 20, GOLD_DEEP)
    rrect(444, 782, 496, 910, 16, GOLD)
    rrect(528, 782, 580, 910, 16, GOLD)
    # paws planted in the fluff
    ellipse_outline(470, 918, 44, 22, GOLD_DEEP, CREAM, 4)
    ellipse_outline(554, 918, 44, 22, GOLD_DEEP, CREAM, 4)
    thick_line(462, 906, 462, 928, 4, GOLD_DEEP)
    thick_line(478, 906, 478, 928, 4, GOLD_DEEP)
    thick_line(546, 906, 546, 928, 4, GOLD_DEEP)
    thick_line(562, 906, 562, 928, 4, GOLD_DEEP)
    # ears (floppy, hanging outside the head's silhouette)
    ear_l = [(384, 352), (318, 412), (304, 516), (328, 602),
             (380, 592), (392, 480), (404, 396)]
    ear_r = [(640, 352), (706, 412), (720, 516), (696, 602),
             (644, 592), (632, 480), (620, 396)]
    poly_outline(ear_l, GOLD_DEEP, 5)
    poly(ear_l, GOLD_DARK)
    poly_outline(ear_r, GOLD_DEEP, 5)
    poly(ear_r, GOLD_DARK)
    # head
    ellipse_outline(512, 462, 166, 150, GOLD_DEEP, GOLD, 5)
    # forehead tuft
    poly([(486, 330), (512, 296), (538, 330), (524, 344), (512, 322),
          (500, 344)], GOLD_DARK)
    # muzzle
    ellipse_outline(512, 538, 104, 66, GOLD_DEEP, CREAM, 4)
    # nose
    ellipse(512, 500, 38, 26, INK)
    ellipse(500, 492, 10, 7, WHITE)
    # mouth: small smug closed smile + line from nose
    thick_line(512, 524, 512, 548, 5, INK)
    thick_line(460, 556, 512, 576, 5, INK)
    thick_line(512, 576, 564, 556, 5, INK)
    # eyes: calm, glancing sideways (the "wasn't me" look)
    ellipse_outline(448, 428, 27, 31, GOLD_DEEP, WHITE, 4)
    ellipse_outline(576, 428, 27, 31, GOLD_DEEP, WHITE, 4)
    ellipse(466, 430, 12, 14, INK)
    ellipse(594, 430, 12, 14, INK)
    ellipse(462, 425, 4, 4, WHITE)
    ellipse(590, 425, 4, 4, WHITE)
    # eyebrows: one raised higher than the other (smug innocence)
    thick_line(418, 388, 474, 378, 8, INK)
    thick_line(550, 364, 606, 376, 8, INK)
    # tufts of fluff stuck on the dog (ear tips, head)
    fluff_puff(606, 330, 26)
    fluff_puff(420, 322, 18)
    fluff_puff(352, 590, 15)
    fluff_puff(672, 590, 15)


def draw_bubble():
    # speech bubble, top right, tail pointing at the dog
    rrect(592, 66, 972, 236, 26, INK)
    rrect(600, 74, 964, 228, 20, WHITE)
    poly_outline([(648, 226), (700, 228), (566, 322)], INK, 5)
    poly([(648, 226), (700, 228), (566, 322)], WHITE)
    # cover the bubble's bottom edge where the tail joins
    rect(640, 214, 706, 228, WHITE)
    text = "It wasn't me."
    scale = 4
    tw = text_width(text, scale)
    draw_text(text, 782 - tw // 2, 136, scale, INK)


def draw_foreground_fluff():
    # a few last puffs overlapping the dog's paws and the floor
    fluff_puff(398, 916, 26)
    fluff_puff(628, 916, 26)
    fluff_puff(512, 950, 30)


def draw_scene():
    draw_background()
    draw_sofa()
    draw_burst()
    draw_dog()
    draw_foreground_fluff()
    draw_bubble()


# --------------------------------------------------------------------- png
def downsample():
    """Average each 2x2 block of the canvas into the final image."""
    out = bytearray(W * H * 3)
    for y in range(H):
        src0 = (y * SS) * CW * 3
        src1 = (y * SS + 1) * CW * 3
        dst = y * W * 3
        for x in range(W):
            s = (x * SS) * 3
            for k in range(3):
                out[dst + x * 3 + k] = (
                    buf[src0 + s + k] + buf[src0 + s + 3 + k]
                    + buf[src1 + s + k] + buf[src1 + s + 3 + k]
                ) // 4
    return out


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)  # filter: none
        raw += rgb[y * stride:(y + 1) * stride]
    data = zlib.compress(bytes(raw), 6)

    def chunk(tag, payload):
        c = struct.pack(">I", len(payload)) + tag + payload
        return c + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", data)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    os.chmod(path, 0o644)
    return len(png)


def main():
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    draw_scene()
    rgb = downsample()
    size = write_png(out, rgb)
    print(f"wrote {out} ({size} bytes, {W}x{H})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
