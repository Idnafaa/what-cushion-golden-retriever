#!/usr/bin/env python3
"""Editorial cartoon: a golden retriever denying everything.

Stdlib-only rasteriser. Draws at 2x and box-downsamples to 1024x1024,
then writes a PNG (zlib + struct, no third-party code) to the output
directory resolved from MAKEFUN_OUTPUT_DIR, then OUTPUT_DIR, then
/output -- always as entry.png, per the bounty gate.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2
CW, CH = W * SS, H * SS

INK = (58, 36, 24)
WALL = (247, 217, 176)
WALL_LOW = (238, 196, 143)
FLOOR = (42, 110, 108)
RUG = (196, 84, 62)
SOFA = (31, 122, 140)
SOFA_DARK = (20, 88, 104)
SOFA_LIGHT = (52, 150, 166)
GOLD = (232, 163, 61)
GOLD_DARK = (198, 124, 38)
CREAM = (252, 236, 205)
FLUFF = (255, 253, 248)
FLUFF_SHADE = (222, 226, 232)
PINK = (240, 140, 140)

buf = bytearray(CW * CH * 3)


def _span(y, x0, x1, col):
    if y < 0 or y >= CH:
        return
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    row = y * CW * 3
    seg = bytes(col) * (x1 - x0 + 1)
    buf[row + x0 * 3: row + (x1 + 1) * 3] = seg


def rect(x0, y0, x1, y1, col):
    for y in range(int(y0 * SS), int(y1 * SS) + 1):
        _span(y, int(x0 * SS), int(x1 * SS), col)


def ellipse(cx, cy, rx, ry, col):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    for y in range(int(cy - ry), int(cy + ry) + 1):
        t = (y - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _span(y, int(cx - dx), int(cx + dx), col)


def circle(cx, cy, r, col):
    ellipse(cx, cy, r, r, col)


def rrect(x0, y0, x1, y1, r, col):
    rect(x0 + r, y0, x1 - r, y1, col)
    rect(x0, y0 + r, x1, y1 - r, col)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        circle(cx, cy, r, col)


def poly(points, col):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _span(y, int(nodes[i]), int(nodes[i + 1]), col)


def line(x1, y1, x2, y2, width, col):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * SS / 2))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2, col)


def arc(cx, cy, rx, ry, a0, a1, width, col):
    steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 3))
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            line(prev[0], prev[1], p[0], p[1], width, col)
        prev = p


def outlined_ellipse(cx, cy, rx, ry, col, w=7):
    ellipse(cx, cy, rx + w / 2, ry + w / 2, INK)
    ellipse(cx, cy, rx - w / 2, ry - w / 2, col)


def outlined_rrect(x0, y0, x1, y1, r, col, w=7):
    rrect(x0 - w / 2, y0 - w / 2, x1 + w / 2, y1 + w / 2, r + w / 2, INK)
    rrect(x0 + w / 2, y0 + w / 2, x1 - w / 2, y1 - w / 2, max(4, r - w / 2), col)


def fluff(cx, cy, r):
    """One cloud-like puff of cushion stuffing."""
    circle(cx, cy + r * 0.18, r * 0.92, FLUFF_SHADE)
    for dx, dy, rr in ((-0.62, 0.12, 0.55), (0.0, -0.28, 0.72),
                       (0.62, 0.1, 0.58), (-0.28, 0.3, 0.6), (0.34, 0.32, 0.62)):
        circle(cx + dx * r, cy + dy * r, rr * r, FLUFF)
    arc(cx, cy, r * 0.95, r * 0.8, math.radians(15), math.radians(165), 4, FLUFF_SHADE)


# 5x7 bitmap glyphs, only the letters the speech bubble needs.
GLYPHS = {
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "?": ["01110", "10001", "00001", "00010", "00100", "00000", "00100"],
    " ": ["00000"] * 7,
}


def text(cx, cy, s, scale, col=INK):
    width = len(s) * 6 * scale - scale
    x = cx - width / 2
    for ch in s:
        glyph = GLYPHS[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    rect(x + gx * scale, cy + gy * scale,
                         x + (gx + 1) * scale - 1, cy + (gy + 1) * scale - 1, col)
        x += 6 * scale


def room():
    rect(0, 0, W, 712, WALL)
    rect(0, 640, W, 712, WALL_LOW)
    line(0, 640, W, 640, 6, INK)
    rect(0, 712, W, H, FLOOR)
    line(0, 712, W, 712, 7, INK)
    for x in range(60, W, 170):  # floor boards
        line(x, 760, x - 46, H, 4, (34, 92, 90))
    ellipse(512, 902, 430, 96, RUG)
    ellipse(512, 902, 372, 76, (212, 104, 78))
    # Crooked picture frame: collateral damage, still hanging by a corner.
    poly([(86, 108), (252, 138), (232, 292), (70, 262)], INK)
    poly([(98, 122), (238, 148), (222, 276), (84, 250)], (255, 244, 214))
    circle(150, 196, 34, (246, 196, 92))          # the sun in the picture
    poly([(92, 248), (150, 196), (196, 232), (226, 210), (220, 272), (88, 244)],
         (120, 170, 110))
    line(168, 92, 168, 112, 5, INK)               # nail it hangs from
    circle(168, 88, 7, INK)


def sofa():
    # Back and its two surviving cushions.
    outlined_rrect(168, 336, 856, 706, 58, SOFA)
    outlined_rrect(196, 366, 424, 646, 42, SOFA_LIGHT, 6)
    outlined_rrect(600, 366, 828, 646, 42, SOFA_LIGHT, 6)
    for cx in (310, 714):                          # cushion buttons
        circle(cx, 506, 11, SOFA_DARK)
        circle(cx, 506, 5, INK)
    # Seat base and legs.
    outlined_rrect(196, 648, 828, 824, 40, SOFA)
    rect(232, 818, 268, 872, INK)
    rect(756, 818, 792, 872, INK)
    # Side seat cushions, intact and smug about it.
    outlined_rrect(206, 616, 408, 716, 34, SOFA_LIGHT, 6)
    outlined_rrect(616, 616, 818, 716, 34, SOFA_LIGHT, 6)
    # Arms.
    outlined_rrect(104, 452, 240, 800, 62, SOFA)
    outlined_rrect(784, 452, 920, 800, 62, SOFA)
    ellipse(172, 486, 52, 30, SOFA_LIGHT)
    ellipse(852, 486, 52, 30, SOFA_LIGHT)
    # The crime scene: burst seam, dark hollow, torn fabric flaps.
    ellipse(512, 668, 168, 86, (16, 52, 62))
    flaps = [
        [(400, 628), (252, 540), (428, 552)],
        [(624, 628), (772, 540), (596, 552)],
        [(398, 706), (300, 786), (446, 742)],
        [(626, 706), (724, 786), (578, 742)],
        [(464, 596), (512, 486), (560, 596)],
    ]
    for f in flaps:
        poly([(x, y + 5) for x, y in f], INK)
        poly(f, SOFA_DARK)
    for x, y in ((356, 586), (668, 586), (512, 540)):  # frayed threads
        line(x, y, x - 26, y - 34, 5, CREAM)
        line(x, y, x + 8, y - 42, 5, CREAM)


def dog():
    # Tail, wagging innocently off the right side of the wreckage.
    arc(648, 742, 128, 92, math.radians(-58), math.radians(38), 54, INK)
    arc(648, 742, 128, 92, math.radians(-58), math.radians(38), 40, GOLD)
    arc(648, 742, 128, 92, math.radians(-58), math.radians(-6), 40, GOLD_DARK)
    # Haunches and proud chest, planted dead centre of the explosion.
    outlined_ellipse(512, 626, 168, 196, GOLD)
    ellipse(512, 664, 104, 148, CREAM)
    ellipse(380, 742, 84, 62, GOLD)                # hind legs splayed
    ellipse(644, 742, 84, 62, GOLD)
    outlined_ellipse(352, 792, 62, 34, GOLD)       # hind paws
    outlined_ellipse(672, 792, 62, 34, GOLD)
    for px in (330, 356, 650, 676):                # toe lines
        line(px, 776, px, 800, 5, INK)
    # Front legs straight down like nothing at all is wrong.
    outlined_rrect(424, 640, 482, 806, 28, GOLD, 6)
    outlined_rrect(542, 640, 600, 806, 28, GOLD, 6)
    outlined_ellipse(453, 812, 46, 28, CREAM)
    outlined_ellipse(571, 812, 46, 28, CREAM)
    for px in (438, 464, 556, 582):
        line(px, 798, px, 822, 5, INK)
    # Floppy ears first, then the great innocent head.
    outlined_ellipse(392, 392, 58, 118, GOLD_DARK)
    outlined_ellipse(632, 392, 58, 118, GOLD_DARK)
    outlined_ellipse(512, 372, 142, 132, GOLD)
    ellipse(512, 272, 96, 44, (240, 182, 92))      # forehead sheen
    # Muzzle, nose, and the smallest possible smirk.
    outlined_ellipse(512, 446, 84, 58, CREAM, 6)
    outlined_ellipse(512, 414, 34, 24, INK, 4)
    ellipse(500, 406, 11, 7, (120, 100, 92))
    line(512, 436, 512, 458, 6, INK)
    arc(486, 452, 28, 20, math.radians(8), math.radians(96), 7, INK)
    arc(540, 452, 28, 20, math.radians(84), math.radians(188), 7, INK)
    circle(420, 442, 26, PINK)                     # guilty blush
    circle(604, 442, 26, PINK)
    # Eyes sliding sideways: who, me?
    for ex in (456, 568):
        outlined_ellipse(ex, 352, 30, 34, (255, 255, 255), 6)
        circle(ex + 13, 348, 13, INK)
        circle(ex + 17, 343, 4, (255, 255, 255))
    arc(456, 300, 40, 20, math.radians(196), math.radians(330), 9, INK)
    arc(568, 288, 40, 20, math.radians(210), math.radians(344), 9, INK)
    # One piece of evidence stuck to his head. He has not noticed.
    fluff(424, 246, 40)
    fluff(430, 812, 30)                            # and one on the paw


def wreckage():
    # The drift he is sitting in, front layer over paws and seat base.
    for cx, cy, r in ((512, 806, 96), (392, 826, 74), (632, 826, 74),
                      (286, 796, 56), (738, 796, 56), (512, 858, 82),
                      (404, 872, 58), (624, 872, 58)):
        fluff(cx, cy, r)
    # Fluff that reached the arms, the floor and the rug.
    for cx, cy, r in ((172, 452, 42), (852, 452, 46), (128, 884, 54),
                      (896, 884, 58), (238, 946, 48), (800, 950, 52),
                      (512, 956, 44), (96, 736, 36), (932, 724, 38)):
        fluff(cx, cy, r)
    # Still airborne.
    for cx, cy, r in ((300, 300, 30), (724, 330, 34), (196, 560, 28),
                      (828, 586, 30), (640, 196, 26), (356, 168, 24)):
        fluff(cx, cy, r)
    # A torn-off cushion corner on the floor, seam and all.
    poly([(120, 946), (252, 918), (286, 982), (150, 1006)], INK)
    poly([(130, 944), (246, 920), (274, 976), (156, 996)], SOFA)
    line(146, 952, 258, 934, 5, CREAM)
    fluff(212, 930, 34)


def bubble():
    poly([(640, 238), (566, 330), (700, 262)], INK)
    poly([(646, 232), (580, 316), (694, 254)], (255, 255, 255))
    outlined_ellipse(756, 140, 232, 102, (255, 255, 255), 8)
    text(756, 88, "WHAT", 7)
    text(756, 148, "CUSHION?", 7)


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            acc = [0, 0, 0]
            for dy in range(SS):
                base = ((y * SS + dy) * CW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    acc[0] += buf[i]
                    acc[1] += buf[i + 1]
                    acc[2] += buf[i + 2]
            o = (y * W + x) * 3
            n = SS * SS
            out[o], out[o + 1], out[o + 2] = acc[0] // n, acc[1] // n, acc[2] // n
    return bytes(out)


def write_png(path, pixels):
    raw = b"".join(b"\x00" + pixels[y * W * 3:(y + 1) * W * 3] for y in range(H))

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    room()
    sofa()
    for cx, cy, r in ((392, 700, 70), (632, 700, 70), (512, 716, 84)):
        fluff(cx, cy, r)                           # mound behind the dog
    dog()
    wreckage()
    bubble()
    out_dir = (os.environ.get("MAKEFUN_OUTPUT_DIR")
               or os.environ.get("OUTPUT_DIR") or "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), downsample())


if __name__ == "__main__":
    main()
