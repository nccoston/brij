#!/usr/bin/env python3
"""Placeholder art generator for BRIJ.

Pure Python (no Pillow). Produces every bitmap, mask and walk-box file the
ScummC build needs, plus PNG previews so humans can look at the results.

Run from the project root:  python3 tools/mkart.py
"""
import os, struct, zlib, random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
G = os.path.join(ROOT, "graphics")

# --------------------------------------------------------------------------
# Master palette. Every room shares it, which keeps UI colours and the hero
# costume stable across the whole game.
# --------------------------------------------------------------------------
def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))

def ramp(dark, light):
    return [lerp(dark, light, i / 15.0) for i in range(16)]

PAL = [(0, 0, 0)] * 256
UI = {
    1: (255, 255, 255), 2: (210, 210, 210), 3: (140, 140, 140), 4: (70, 70, 70),
    5: (210, 50, 40), 6: (245, 205, 70), 7: (70, 170, 80), 8: (60, 100, 210),
    9: (90, 200, 225), 10: (235, 130, 45), 11: (248, 236, 200), 12: (255, 245, 150),
    13: (152, 118, 72), 14: (96, 70, 40), 15: (196, 160, 108),   # verb panel beige, border, bevel
}
PANEL, PANEL_DARK, PANEL_LIGHT = 13, 14, 15
for k, v in UI.items():
    PAL[k] = v

RAMPS = [
    ("SAND",  (60, 45, 25),   (245, 225, 170)),
    ("WOOD",  (40, 22, 10),   (200, 140, 80)),
    ("TEAK",  (25, 12, 8),    (140, 70, 40)),
    ("OCEAN", (5, 25, 60),    (90, 170, 210)),
    ("SKY",   (40, 70, 140),  (215, 235, 250)),
    ("SEA",   (10, 50, 45),   (120, 210, 180)),
    ("STONE", (30, 30, 35),   (200, 200, 205)),
    ("SKIN",  (60, 35, 20),   (225, 170, 130)),
    ("RED",   (60, 10, 10),   (240, 110, 90)),
    ("BRASS", (70, 45, 10),   (250, 225, 120)),
    ("OLIVE", (25, 35, 10),   (170, 190, 100)),
    ("NIGHT", (10, 8, 30),    (120, 110, 180)),
    ("COOL",  (20, 25, 35),   (190, 200, 215)),
]
for n, (name, d, l) in enumerate(RAMPS):
    base = 16 + n * 16
    globals()[name] = base
    for i, c in enumerate(ramp(d, l)):
        PAL[base + i] = c
# Slots 192-255 are reserved for costumes in every room, so the placeholder
# art's NIGHT and COOL ramps are aliased onto ramps that stay in 16..191.
NIGHT = OCEAN
COOL = STONE

# Costume palette lives in 224..255. Index 0 of a costume is transparent.
COST = [
    (255, 0, 255),                                                   # 0 transparent
    (70, 42, 25), (120, 75, 45), (165, 110, 70), (200, 145, 100),    # 1-4 skin
    (15, 12, 12), (45, 30, 22),                                      # 5-6 hair
    (150, 140, 110), (200, 190, 160), (235, 228, 205), (250, 246, 232),  # 7-10 shirt
    (40, 32, 20), (75, 58, 35), (110, 88, 55), (140, 115, 75),       # 11-14 trousers
    (25, 18, 12), (60, 42, 28),                                      # 15-16 shoes
    (240, 240, 240), (90, 30, 30),                                   # 17 eye white, 18 mouth
    (50, 35, 20), (220, 190, 100),                                   # 19 belt, 20 buckle
    (60, 35, 20), (95, 60, 35), (130, 90, 55),                       # 21-23 leather
    (10, 8, 8), (30, 25, 20), (80, 80, 90), (120, 120, 130),         # 24-27 spare darks
    (180, 60, 40), (60, 90, 140), (200, 200, 120), (255, 255, 255),  # 28-31 spare
]
for i, c in enumerate(COST):
    PAL[224 + i] = c
# Keep index 224 black in the room palette so the transparent slot never
# flashes magenta if something goes wrong.
PAL[224] = (0, 0, 0)

# --------------------------------------------------------------------------
# Tiny 3x5 font for signs and the title card.
# --------------------------------------------------------------------------
FONT = {
 'A':("010","101","111","101","101"), 'B':("110","101","110","101","110"),
 'C':("011","100","100","100","011"), 'D':("110","101","101","101","110"),
 'E':("111","100","110","100","111"), 'F':("111","100","110","100","100"),
 'G':("011","100","101","101","011"), 'H':("101","101","111","101","101"),
 'I':("111","010","010","010","111"), 'J':("001","001","001","101","010"),
 'K':("101","101","110","101","101"), 'L':("100","100","100","100","111"),
 'M':("101","111","111","101","101"), 'N':("110","101","101","101","101"),
 'O':("010","101","101","101","010"), 'P':("110","101","110","100","100"),
 'Q':("010","101","101","110","011"), 'R':("110","101","110","101","101"),
 'S':("011","100","010","001","110"), 'T':("111","010","010","010","010"),
 'U':("101","101","101","101","111"), 'V':("101","101","101","101","010"),
 'W':("101","101","111","111","101"), 'X':("101","101","010","101","101"),
 'Y':("101","101","010","010","010"), 'Z':("111","001","010","100","111"),
 '0':("111","101","101","101","111"), '1':("010","110","010","010","111"),
 '2':("110","001","010","100","111"), '3':("111","001","011","001","111"),
 '4':("101","101","111","001","001"), '5':("111","100","110","001","110"),
 '6':("011","100","111","101","111"), '7':("111","001","010","010","010"),
 '8':("111","101","111","101","111"), '9':("111","101","111","001","110"),
 ' ':("000","000","000","000","000"), '.':("000","000","000","000","010"),
 '-':("000","000","111","000","000"), ':':("000","010","000","010","000"),
 ',':("000","000","000","010","100"), '!':("010","010","010","000","010"),
 "'":("010","010","000","000","000"), '&':("010","101","010","101","011"),
}

# --------------------------------------------------------------------------
# Canvas of palette indices with a few drawing helpers.
# --------------------------------------------------------------------------
class Canvas:
    def __init__(self, w, h, fill=0):
        self.w, self.h = w, h
        self.d = [bytearray([fill]) * w for _ in range(h)]

    def px(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.d[y][x] = c

    def get(self, x, y):
        return self.d[y][x]

    def hline(self, x, y, n, c):
        for i in range(n):
            self.px(x + i, y, c)

    def vline(self, x, y, n, c):
        for i in range(n):
            self.px(x, y + i, c)

    def rect(self, x, y, w, h, c):
        self.hline(x, y, w, c); self.hline(x, y + h - 1, w, c)
        self.vline(x, y, h, c); self.vline(x + w - 1, y, h, c)

    def fill(self, x, y, w, h, c):
        for yy in range(y, y + h):
            self.hline(x, yy, w, c)

    def gradient(self, x, y, w, h, base, top, bottom):
        """Vertical dithered gradient between ramp levels top..bottom."""
        for yy in range(h):
            t = yy / max(1, h - 1)
            lv = top + (bottom - top) * t
            lo = int(lv)
            frac = lv - lo
            for xx in range(w):
                c = lo + (1 if ((xx + yy) % 2 == 0 and frac > 0.5) or
                              ((xx + yy) % 4 == 0 and 0.25 < frac <= 0.5) else 0)
                c = max(0, min(15, c))
                self.px(x + xx, y + yy, base + c)

    def line(self, x0, y0, x1, y1, c):
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err = dx + dy
        while True:
            self.px(x0, y0, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy: err += dy; x0 += sx
            if e2 <= dx: err += dx; y0 += sy

    def disc(self, cx, cy, r, c):
        for yy in range(-r, r + 1):
            for xx in range(-r, r + 1):
                if xx * xx + yy * yy <= r * r:
                    self.px(cx + xx, cy + yy, c)

    def text(self, x, y, s, c, scale=1, spacing=1):
        cx = x
        for ch in s.upper():
            g = FONT.get(ch, FONT[' '])
            for gy, row in enumerate(g):
                for gx, bit in enumerate(row):
                    if bit == '1':
                        self.fill(cx + gx * scale, y + gy * scale, scale, scale, c)
            cx += (3 + spacing) * scale
        return cx - x

    def text_width(self, s, scale=1, spacing=1):
        return len(s) * (3 + spacing) * scale - spacing * scale

    def blit(self, other, x, y, transparent=None):
        for yy in range(other.h):
            for xx in range(other.w):
                c = other.get(xx, yy)
                if transparent is None or c != transparent:
                    self.px(x + xx, y + yy, c)

    def flipped(self):
        c = Canvas(self.w, self.h)
        for y in range(self.h):
            c.d[y] = bytearray(reversed(self.d[y]))
        return c

# --------------------------------------------------------------------------
# File writers: BMP (8-bit and 1-bit), PNG preview, ScummC .box
# --------------------------------------------------------------------------
def write_bmp8(path, canvas, palette):
    w, h = canvas.w, canvas.h
    ncol = len(palette)
    rowbytes = (w + 3) & ~3
    off = 14 + 40 + 4 * ncol
    size = off + rowbytes * h
    out = bytearray()
    out += b'BM' + struct.pack('<IHHI', size, 0, 0, off)
    out += struct.pack('<IiiHHIIiiII', 40, w, h, 1, 8, 0, rowbytes * h, 2835, 2835, ncol, 0)
    for (r, g, b) in palette:
        out += bytes([b, g, r, 0])
    for y in range(h - 1, -1, -1):
        row = bytes(canvas.d[y])
        out += row + b'\0' * (rowbytes - w)
    with open(path, 'wb') as f:
        f.write(out)

def write_bmp1(path, canvas):
    """Two-colour mask. Any non-zero pixel becomes bit 1 (masking)."""
    w, h = canvas.w, canvas.h
    rowbytes = ((w + 31) // 32) * 4
    off = 14 + 40 + 8
    size = off + rowbytes * h
    out = bytearray()
    out += b'BM' + struct.pack('<IHHI', size, 0, 0, off)
    out += struct.pack('<IiiHHIIiiII', 40, w, h, 1, 1, 0, rowbytes * h, 2835, 2835, 2, 0)
    out += bytes([0, 0, 0, 0, 255, 255, 255, 0])
    for y in range(h - 1, -1, -1):
        row = bytearray(rowbytes)
        for x in range(w):
            if canvas.d[y][x]:
                row[x // 8] |= 0x80 >> (x % 8)
        out += row
    with open(path, 'wb') as f:
        f.write(out)

def write_png(path, canvas, palette, scale=1):
    w, h = canvas.w * scale, canvas.h * scale
    raw = bytearray()
    for y in range(canvas.h):
        rowpix = bytearray()
        for x in range(canvas.w):
            rowpix += bytes(palette[canvas.d[y][x]]) * scale
        for _ in range(scale):
            raw += b'\0' + rowpix
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(bytes(raw), 9))
    png += chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(png)

def _neighbors(a, b):
    """Port of scc_box_are_neighbors: boxes touch along a vertical or
    horizontal edge."""
    if a.get('invisible') or b.get('invisible'):
        return False
    pa, pb = a['pts'], b['pts']
    for n in range(4):
        m = (n + 1) % 4
        if pa[n][0] == pa[m][0]:                       # vertical side
            for i in range(4):
                j = (i + 1) % 4
                if pb[i][0] != pa[n][0] or pb[j][0] != pa[n][0]:
                    continue
                f, l = sorted([pa[n][1], pa[m][1]])
                f2, l2 = sorted([pb[i][1], pb[j][1]])
                if l < f2 or f > l2:
                    continue
                return True
        if pa[n][1] == pa[m][1]:                       # horizontal side
            for i in range(4):
                j = (i + 1) % 4
                if pb[i][1] != pa[n][1] or pb[j][1] != pa[n][1]:
                    continue
                f, l = sorted([pa[n][0], pa[m][0]])
                f2, l2 = sorted([pb[i][0], pb[j][0]])
                if l < f2 or f > l2:
                    continue
                return True
    return False

def write_boxes(path, boxes):
    """boxes: list of dicts with name, pts=[ul,ur,lr,ll], mask, invisible, scale."""
    data = bytearray()
    for b in boxes:
        name = b['name'].encode()
        data += bytes([len(name)]) + name
        for (x, y) in b['pts']:
            data += struct.pack('<hh', x, y)
        flags = 0x80 if b.get('invisible') else 0
        data += bytes([b.get('mask', 0), flags]) + struct.pack('<H', b.get('scale', 255))
    out = b'boxd' + struct.pack('>I', 8 + len(data)) + data

    n = len(boxes) + 1
    INF = 255
    adj = [[INF] * n for _ in range(n)]
    itin = [[INF] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i == j:
                adj[i][j] = 0; itin[i][j] = j
            elif i and j and _neighbors(boxes[i - 1], boxes[j - 1]):
                adj[i][j] = 1; itin[i][j] = j
    for k in range(n):
        for i in range(n):
            for j in range(n):
                if i == j:
                    continue
                if adj[i][j] > adj[i][k] + adj[k][j]:
                    adj[i][j] = adj[i][k] + adj[k][j]
                    itin[i][j] = itin[i][k]
    m = bytearray()
    for i in range(n):
        m += b'\xff'
        j = 0
        while j < n:
            v = itin[i][j]
            if v == INF:
                j += 1; continue
            start = j
            while j < n - 1 and itin[i][j + 1] == v:
                j += 1
            m += bytes([start, j, v])
            j += 1
    m += b'\xff'
    out += b'BOXM' + struct.pack('>I', 8 + len(m)) + m
    out += b'SCAL' + struct.pack('>I', 8 + 32) + b'\0' * 32
    with open(path, 'wb') as f:
        f.write(out)

# --------------------------------------------------------------------------
# Room 1: Brij's radio workshop, upstairs from a shop on the pier.
# --------------------------------------------------------------------------
def draw_workshop():
    c = Canvas(320, 144, SAND + 8)
    # ceiling cornice
    c.fill(0, 0, 320, 6, SAND + 3); c.hline(0, 6, 320, SAND + 5)
    # wall texture
    for y in range(8, 98, 3):
        for x in range(((y // 3) % 2) * 3, 320, 7):
            c.px(x, y, SAND + 7)
    # baseboard and floor
    c.fill(0, 98, 320, 4, TEAK + 4); c.hline(0, 98, 320, TEAK + 7)
    c.fill(0, 102, 320, 42, WOOD + 6)
    for y in range(102, 144, 7):
        c.hline(0, y, 320, WOOD + 3)
        for x in range(((y // 7) % 3) * 40, 320, 120):
            c.vline(x, y + 1, 6, WOOD + 4)
    rnd = random.Random(7)
    for _ in range(300):
        c.px(rnd.randrange(320), rnd.randrange(103, 144), WOOD + 8)

    # window with the pier outside
    c.fill(32, 18, 80, 52, SAND + 13)
    c.gradient(35, 21, 74, 24, SKY, 13, 9)          # sky
    c.gradient(35, 45, 74, 22, OCEAN, 8, 5)          # sea
    for x in range(36, 108, 5):                       # wave glints
        c.px(x + (x // 5) % 3, 50 + (x // 7) % 9, OCEAN + 11)
    c.fill(40, 46, 62, 3, TEAK + 3)                   # pier deck
    for x in range(44, 102, 10):
        c.vline(x, 49, 9, TEAK + 2)
    c.fill(58, 38, 18, 8, SAND + 11)                  # ballroom on the pier
    c.hline(57, 38, 20, RED + 6); c.hline(58, 37, 18, RED + 8)
    for x in (62, 68):
        c.fill(x, 41, 2, 3, NIGHT + 4)
    for (x, y) in ((50, 28), (53, 27), (56, 28), (80, 31), (83, 30)):
        c.px(x, y, NIGHT + 3)
    c.fill(72, 21, 2, 46, SAND + 13)                  # mullions
    c.fill(35, 44, 74, 2, SAND + 13)
    c.rect(32, 18, 80, 52, SAND + 10)
    c.fill(30, 70, 84, 3, SAND + 11)                  # sill

    # world map poster with two pins
    c.fill(128, 22, 56, 44, OLIVE + 13); c.rect(128, 22, 56, 44, TEAK + 3)
    for (x, y, w, h) in ((134, 27, 9, 12), (138, 38, 6, 8), (141, 45, 5, 10),
                         (152, 26, 22, 12), (156, 36, 10, 14), (172, 38, 6, 6), (170, 50, 7, 5)):
        c.fill(x, y, w, h, OLIVE + 6)
    c.px(143, 42, RED + 12); c.px(144, 42, RED + 12); c.px(143, 43, RED + 10)   # Yucatan
    c.px(155, 29, RED + 12); c.px(156, 29, RED + 12); c.px(155, 30, RED + 10)   # Ireland
    c.text(131, 60, "1936", OLIVE + 4)

    # framed photograph of the parents
    c.fill(208, 34, 24, 20, BRASS + 9); c.fill(210, 36, 20, 16, SAND + 12)
    c.hline(210, 44, 20, SAND + 9)
    for x in (214, 222):
        c.fill(x, 39, 3, 3, NIGHT + 3); c.fill(x - 1, 42, 5, 8, NIGHT + 4)

    # shelf with odds and ends
    c.fill(240, 44, 32, 3, TEAK + 5); c.hline(240, 44, 32, TEAK + 8)
    c.fill(244, 36, 4, 8, SEA + 8); c.fill(250, 38, 3, 6, BRASS + 8)
    c.fill(258, 38, 8, 6, RED + 8); c.hline(258, 38, 8, RED + 11)
    c.fill(266, 40, 5, 4, SAND + 4)

    # door to the stairs
    c.fill(280, 26, 32, 76, TEAK + 3); c.rect(280, 26, 32, 76, TEAK + 6)
    c.rect(284, 32, 24, 26, TEAK + 5); c.rect(284, 64, 24, 30, TEAK + 5)
    c.fill(285, 66, 2, 2, BRASS + 11)

    # workbench and radio set
    c.fill(144, 82, 112, 6, WOOD + 9); c.hline(144, 82, 112, WOOD + 12)
    c.fill(144, 88, 112, 4, WOOD + 5)
    c.fill(148, 92, 4, 12, WOOD + 4); c.fill(248, 92, 4, 12, WOOD + 4)
    c.fill(160, 58, 40, 24, COOL + 3); c.hline(160, 58, 40, COOL + 6)
    c.rect(160, 58, 40, 24, COOL + 1)
    c.fill(172, 63, 16, 10, BRASS + 12); c.rect(172, 63, 16, 10, BRASS + 6)
    c.vline(179, 64, 8, RED + 8)
    c.fill(163, 75, 4, 4, BRASS + 8); c.fill(193, 75, 4, 4, BRASS + 8)
    for y in range(64, 74, 2):
        c.hline(162, y, 8, COOL + 1)
    c.line(199, 58, 236, 20, NIGHT + 3)               # antenna wire
    c.fill(234, 18, 4, 3, NIGHT + 4)
    # lamp on the bench
    c.fill(236, 78, 8, 4, BRASS + 6); c.vline(239, 66, 12, BRASS + 6)
    c.fill(232, 60, 16, 6, SAND + 12); c.hline(232, 65, 16, SAND + 9)
    return c

def draw_telegram_obj():
    """16x16 object image placed at (216,72). Paper sits on rows 8..14."""
    c = Canvas(16, 16, 0)
    c.fill(1, 8, 14, 7, SAND + 14); c.rect(1, 8, 14, 7, SAND + 10)
    c.hline(3, 10, 9, NIGHT + 4); c.hline(3, 12, 7, NIGHT + 4)
    c.px(12, 10, RED + 10)
    return c

def draw_telegram_icon():
    c = Canvas(40, 16, 0)
    c.fill(4, 2, 32, 12, SAND + 14); c.rect(4, 2, 32, 12, SAND + 10)
    c.fill(6, 4, 28, 2, BRASS + 9)
    for y in (8, 10, 12):
        c.hline(8, y, 22 - (y - 8), NIGHT + 4)
    return c

# --------------------------------------------------------------------------
# Room 2: the pier outside the shop.
# --------------------------------------------------------------------------
def draw_pier():
    c = Canvas(320, 144, SKY + 12)
    c.gradient(0, 0, 320, 64, SKY, 14, 10)
    c.disc(262, 18, 6, BRASS + 14); c.disc(262, 18, 4, BRASS + 15)
    for (x, y, w) in ((40, 14, 26), (52, 11, 14), (200, 24, 30), (214, 21, 14)):
        c.fill(x, y, w, 4, SKY + 15)
    c.fill(0, 56, 130, 8, NIGHT + 8)                  # Malibu hills
    for x in range(0, 130, 9):
        c.px(x, 55, NIGHT + 8)
    c.hline(0, 64, 320, OCEAN + 4)
    c.gradient(0, 65, 320, 33, OCEAN, 9, 6)
    rnd = random.Random(3)
    for _ in range(160):
        x, y = rnd.randrange(320), rnd.randrange(66, 96)
        c.hline(x, y, rnd.randrange(2, 5), OCEAN + 12)
    # railing
    c.fill(0, 84, 320, 2, TEAK + 7); c.fill(0, 90, 320, 1, TEAK + 5)
    for x in range(8, 320, 24):
        c.fill(x, 84, 2, 14, TEAK + 4)
    # deck
    c.fill(0, 98, 320, 46, WOOD + 7)
    for y in range(98, 144, 6):
        c.hline(0, y, 320, WOOD + 3)
        for x in range(((y // 6) % 4) * 30, 320, 120):
            c.vline(x, y + 1, 5, WOOD + 4)
    # the shop Brij lives above
    c.fill(0, 20, 48, 78, SAND + 9); c.vline(47, 20, 78, SAND + 5)
    c.fill(0, 20, 48, 3, RED + 6)
    c.fill(8, 26, 32, 14, SKY + 8); c.rect(8, 26, 32, 14, SAND + 13)
    c.fill(6, 40, 36, 6, SAND + 13); c.text(9, 41, "RADIO", NIGHT + 2)
    c.fill(8, 46, 24, 52, TEAK + 3); c.rect(8, 46, 24, 52, TEAK + 6)
    c.rect(11, 50, 18, 20, TEAK + 5); c.rect(11, 74, 18, 20, TEAK + 5)
    c.fill(26, 72, 2, 2, BRASS + 11)
    # sign board
    c.fill(166, 40, 4, 44, TEAK + 4)
    c.fill(116, 12, 104, 28, SAND + 12); c.rect(116, 12, 104, 28, TEAK + 3)
    w = c.text_width("SANTA MONICA", 2)
    c.text(168 - w // 2, 15, "SANTA MONICA", NIGHT + 3, 2)
    w = c.text_width("PIER", 2)
    c.text(168 - w // 2, 28, "PIER", RED + 6, 2)
    # Augustin's suitcase receiver, open on the deck
    c.fill(214, 108, 20, 12, TEAK + 3); c.rect(214, 108, 20, 12, TEAK + 1)
    c.fill(216, 110, 16, 8, COOL + 2); c.fill(219, 112, 6, 4, BRASS + 11)
    c.px(228, 113, RED + 10); c.px(228, 115, SEA + 10)
    c.vline(233, 96, 12, NIGHT + 4)                   # whip antenna
    # lamp post and a gull
    c.fill(259, 44, 2, 40, NIGHT + 4); c.fill(255, 40, 10, 6, BRASS + 12)
    c.px(120, 82, STONE + 14); c.px(121, 82, STONE + 14); c.px(121, 83, STONE + 12)
    return c

# --------------------------------------------------------------------------
# Title card and verb panel.
# --------------------------------------------------------------------------
def draw_title():
    c = Canvas(320, 144, NIGHT + 1)
    rnd = random.Random(11)
    for _ in range(120):
        c.px(rnd.randrange(320), rnd.randrange(0, 100), NIGHT + rnd.choice((9, 12, 15)))
    c.gradient(0, 100, 320, 44, OCEAN, 3, 6)
    w = c.text_width("BRIJ", 8, 1)
    c.text(160 - w // 2 + 3, 26, "BRIJ", BRASS + 4, 8)
    c.text(160 - w // 2, 23, "BRIJ", BRASS + 13, 8)
    c.hline(70, 70, 180, BRASS + 8)
    w = c.text_width("AND THE LONG WAVE", 3)
    c.text(160 - w // 2, 76, "AND THE LONG WAVE", SAND + 13, 3)
    w = c.text_width("A SCUMM ADVENTURE", 2)
    c.text(160 - w // 2, 108, "A SCUMM ADVENTURE", COOL + 11, 2)
    w = c.text_width("CLICK TO BEGIN", 1)
    c.text(160 - w // 2, 130, "CLICK TO BEGIN", COOL + 8, 1)
    return c

def draw_endcard():
    c = Canvas(320, 144, NIGHT + 1)
    c.gradient(0, 90, 320, 54, OCEAN, 2, 5)
    w = c.text_width("END OF ACT ONE", 3)
    c.text(160 - w // 2, 30, "END OF ACT ONE", BRASS + 13, 3)
    c.hline(80, 52, 160, BRASS + 8)
    w = c.text_width("THURSDAY. DAWN. SAN PEDRO.", 2)
    c.text(160 - w // 2, 60, "THURSDAY. DAWN. SAN PEDRO.", SAND + 13, 2)
    w = c.text_width("THIS IS AS FAR AS THE BUILD GOES.", 1)
    c.text(160 - w // 2, 104, "THIS IS AS FAR AS THE BUILD GOES.", COOL + 11, 1)
    w = c.text_width("CLICK TO START OVER", 1)
    c.text(160 - w // 2, 124, "CLICK TO START OVER", COOL + 8, 1)
    return c

def bevel_box(c, x, y, w, h):
    c.fill(x, y, w, h, PANEL)
    c.hline(x, y, w, PANEL_DARK); c.vline(x, y, h, PANEL_DARK)
    c.hline(x, y + h - 1, w, PANEL_LIGHT); c.vline(x + w - 1, y, h, PANEL_LIGHT)

def draw_verb_panel():
    """320x56, drawn only with UI palette slots so it looks right in every room.
    Layout (game coords = panel y + 144):
      sentence line  y 145..153
      verb cells     3 cols x 3 rows, x 6/62/118 (w 54), y 156/170/184 (h 13)
      arrows         x 180..188
      inventory      3 cols x 2 rows, x 190/232/274 (w 40), y 156/177 (h 19)
    """
    c = Canvas(320, 56, PANEL)
    c.hline(0, 0, 320, PANEL_LIGHT); c.hline(0, 1, 320, PANEL_DARK)
    # outer frames
    bevel_box(c, 4, 10, 172, 45)
    bevel_box(c, 188, 10, 130, 45)
    for row in range(3):
        for col in range(3):
            bevel_box(c, 6 + col * 56, 12 + row * 14, 54, 13)
    for row in range(2):
        for col in range(3):
            bevel_box(c, 190 + col * 42, 12 + row * 21, 40, 19)
    # arrow slots
    bevel_box(c, 178, 12, 10, 20); bevel_box(c, 178, 34, 10, 20)
    return c

# --------------------------------------------------------------------------
# Brij's costume. 24x48 frames, feet at the bottom, index 0 transparent.
# --------------------------------------------------------------------------
SK, SK2, SK3 = 2, 3, 4          # skin shades (costume indices)
HAIR, HAIR2 = 5, 6
SH, SH2, SH3, SH4 = 7, 8, 9, 10  # shirt
TR, TR2, TR3 = 11, 12, 13       # trousers
SHOE, SHOE2 = 15, 16
EYE, MOUTH = 17, 18
BELT, BUCKLE = 19, 20
HAT, HATBRIM, HATBAND = 21, 22, 23   # only used by hatted costumes

def brij_front(frame=0, talk=0, back=False, hat=False):
    c = Canvas(24, 48, 0)
    bob = 1 if frame in (1, 3) else 0
    y0 = 3 - bob
    # head
    c.fill(7, y0, 10, 4, HAIR); c.px(7, y0, 0); c.px(16, y0, 0)
    if back:
        c.fill(7, y0 + 4, 10, 8, HAIR); c.fill(8, y0 + 2, 8, 6, HAIR2)
        c.px(7, y0 + 11, 0); c.px(16, y0 + 11, 0)
    else:
        c.fill(7, y0 + 4, 10, 8, SK3); c.vline(7, y0 + 4, 8, SK2); c.vline(16, y0 + 4, 8, SK2)
        c.px(7, y0 + 11, 0); c.px(16, y0 + 11, 0)
        c.px(7, y0 + 4, HAIR); c.px(16, y0 + 4, HAIR)
        c.px(10, y0 + 6, HAIR); c.px(13, y0 + 6, HAIR)
        c.px(11, y0 + 8, SK2)
        if talk:
            c.fill(11, y0 + 9, 2, 2, MOUTH)
        else:
            c.hline(11, y0 + 9, 2, MOUTH)
        if hat:
            c.hline(10, y0 + 8, 4, HAIR)          # moustache
    if hat:
        c.fill(8, y0 - 2, 8, 4, HAT); c.hline(8, y0 + 1, 8, HATBAND)
        c.hline(5, y0 + 2, 14, HATBRIM); c.hline(6, y0 + 3, 12, HATBRIM)
    # neck and torso
    c.fill(10, y0 + 12, 4, 2, SK2)
    ty = 17 - bob
    c.fill(6, ty, 12, 14, SH3); c.vline(6, ty, 14, SH2); c.vline(17, ty, 14, SH4)
    if not back:
        c.px(10, ty, SH4); c.px(13, ty, SH4)
        for y in (ty + 3, ty + 7, ty + 11):
            c.px(12, y, SH)
    # arms swing with the stride
    la = (0, 1, 0, -1)[frame]
    ra = -la
    c.fill(3, ty + 1 + la, 3, 11, SH3); c.hline(3, ty + 11 + la, 3, SH4); c.fill(3, ty + 12 + la, 3, 3, SK3)
    c.fill(18, ty + 1 + ra, 3, 11, SH3); c.hline(18, ty + 11 + ra, 3, SH4); c.fill(18, ty + 12 + ra, 3, 3, SK3)
    # belt
    c.fill(6, 31, 12, 2, BELT); c.hline(11, 31, 2, BUCKLE)
    # legs: on stride frames one leg lifts a little
    c.fill(6, 33, 12, 3, TR2)
    lift_l = 2 if frame == 1 else 0
    lift_r = 2 if frame == 3 else 0
    c.fill(6, 36, 5, 9 - lift_l, TR2); c.vline(10, 36, 9 - lift_l, TR)
    c.fill(13, 36, 5, 9 - lift_r, TR2); c.vline(13, 36, 9 - lift_r, TR)
    c.fill(5, 45 - lift_l, 6, 3, SHOE)
    c.fill(13, 45 - lift_r, 6, 3, SHOE)
    return c

def brij_side(frame=0, talk=0, hat=False):
    """Facing east (right)."""
    c = Canvas(24, 48, 0)
    bob = 1 if frame in (1, 3) else 0
    y0 = 3 - bob
    c.fill(8, y0, 8, 4, HAIR); c.px(8, y0, 0); c.px(15, y0, 0)
    c.fill(8, y0 + 4, 3, 7, HAIR)
    c.fill(11, y0 + 4, 6, 8, SK3); c.vline(11, y0 + 4, 8, SK2)
    c.px(16, y0 + 4, 0); c.px(16, y0 + 11, 0); c.px(11, y0 + 11, 0)
    c.px(14, y0 + 6, HAIR)
    c.px(17, y0 + 7, SK3)                              # nose
    c.px(10, y0 + 7, SK2)                              # ear
    if talk:
        c.fill(15, y0 + 9, 2, 2, MOUTH)
    else:
        c.px(15, y0 + 9, MOUTH); c.px(16, y0 + 9, MOUTH)
    if hat:
        c.hline(14, y0 + 8, 3, HAIR)
        c.fill(8, y0 - 2, 8, 4, HAT); c.hline(8, y0 + 1, 8, HATBAND)
        c.hline(6, y0 + 2, 13, HATBRIM); c.hline(7, y0 + 3, 12, HATBRIM)
    c.fill(11, y0 + 12, 3, 2, SK2)
    ty = 17 - bob
    c.fill(8, ty, 8, 14, SH3); c.vline(8, ty, 14, SH2); c.vline(15, ty, 14, SH4)
    # arm in front
    sw = (0, 2, 0, -2)[frame]
    c.fill(11 + sw // 2, ty + 2, 3, 10, SH3); c.hline(11 + sw // 2, ty + 11, 3, SH4)
    c.fill(11 + sw // 2, ty + 12, 3, 3, SK3)
    c.fill(8, 31, 8, 2, BELT); c.px(14, 31, BUCKLE)
    c.fill(8, 33, 8, 3, TR2)
    # legs scissor
    fx = (0, 3, 0, -2)[frame]
    bx = -fx
    c.fill(8 + bx, 36, 4, 9, TR)                        # back leg
    c.fill(7 + bx, 45, 5, 3, SHOE2)
    c.fill(10 + fx, 36, 4, 9, TR2)                      # front leg
    c.fill(10 + fx, 45, 6, 3, SHOE)
    return c

# Augustin's 32 costume colours, stored in the fixed NPC block 192..223
AUGUSTIN_SRC = [0, 131, 133, 135, 137, 18, 115, 100, 102, 104, 106, 114, 116, 118, 119,
                49, 51, 1, 147, 34, 170, 27, 25, 149, 4, 4, 3, 3, 5, 8, 6, 1]
NPC_BASE = 192
for _i, _src in enumerate(AUGUSTIN_SRC):
    PAL[NPC_BASE + _i] = PAL[_src]
PAL[NPC_BASE] = (0, 0, 0)

def gen_augustin():
    d = os.path.join(G, "augustin")
    os.makedirs(d, exist_ok=True)
    pal = [PAL[NPC_BASE + i] for i in range(32)]
    pal[0] = (255, 0, 255)
    frames = {}
    for i in range(4):
        frames["walk_S_%02d" % i] = brij_front(i, hat=True)
        frames["walk_N_%02d" % i] = brij_front(i, back=True, hat=True)
        frames["walk_E_%02d" % i] = brij_side(i, hat=True)
    frames["stand_S"] = brij_front(0, hat=True)
    frames["stand_N"] = brij_front(0, back=True, hat=True)
    frames["stand_E"] = brij_side(0, hat=True)
    frames["talk_S_00"] = brij_front(0, talk=0, hat=True)
    frames["talk_S_01"] = brij_front(0, talk=1, hat=True)
    frames["talk_E_00"] = brij_side(0, talk=0, hat=True)
    frames["talk_E_01"] = brij_side(0, talk=1, hat=True)
    for name, cv in frames.items():
        write_bmp8(os.path.join(d, name + ".bmp"), cv, pal)
    return frames["stand_E"], pal

def draw_wire_icon():
    c = Canvas(40, 16, 0)
    c.fill(10, 2, 20, 12, RED + 9)                    # copper coil
    for y in range(3, 14, 2):
        c.hline(10, y, 20, RED + 11)
    c.fill(8, 1, 3, 14, BRASS + 9); c.fill(29, 1, 3, 14, BRASS + 9)   # spool ends
    c.vline(8, 1, 14, BRASS + 5); c.vline(31, 1, 14, BRASS + 5)
    return c

def draw_log_icon():
    c = Canvas(40, 16, 0)
    c.fill(6, 1, 28, 14, SAND + 15); c.rect(6, 1, 28, 14, SAND + 9)
    c.vline(9, 2, 12, RED + 9)                        # margin line
    c.text(12, 3, "2041", NIGHT + 3)
    c.text(12, 9, "8907", NIGHT + 3)
    return c

def gen_costume():
    d = os.path.join(G, "brij")
    frames = {}
    for i in range(4):
        frames["walk_S_%02d" % i] = brij_front(i)
        frames["walk_N_%02d" % i] = brij_front(i, back=True)
        frames["walk_E_%02d" % i] = brij_side(i)
    frames["stand_S"] = brij_front(0)
    frames["stand_N"] = brij_front(0, back=True)
    frames["stand_E"] = brij_side(0)
    frames["talk_S_00"] = brij_front(0, talk=0)
    frames["talk_S_01"] = brij_front(0, talk=1)
    frames["talk_E_00"] = brij_side(0, talk=0)
    frames["talk_E_01"] = brij_side(0, talk=1)
    for name, cv in frames.items():
        write_bmp8(os.path.join(d, name + ".bmp"), cv, COST)
    # contact sheet preview
    sheet = Canvas(24 * 8, 48 * 3, 1)
    order = ["walk_S_00", "walk_S_01", "walk_S_02", "walk_S_03", "stand_S", "talk_S_01", "stand_N", "walk_N_01",
             "walk_E_00", "walk_E_01", "walk_E_02", "walk_E_03", "stand_E", "talk_E_01", "walk_N_02", "walk_N_03"]
    for i, name in enumerate(order):
        sheet.blit(frames[name], (i % 8) * 24, (i // 8) * 48, transparent=0)
    write_png(os.path.join(ROOT, "preview_brij.png"), sheet, COST, scale=4)
    aug, apal = gen_augustin()
    write_png(os.path.join(ROOT, "preview_augustin.png"), aug, apal, scale=6)

# --------------------------------------------------------------------------
def main():
    rooms = os.path.join(G, "rooms")
    ws = draw_workshop()
    write_bmp8(os.path.join(rooms, "workshop.bmp"), ws, PAL)
    write_bmp1(os.path.join(rooms, "workshop_mask1.bmp"), Canvas(320, 144, 0))
    write_boxes(os.path.join(rooms, "workshop.box"), [
        {"name": "floor", "pts": [(8, 104), (319, 104), (319, 142), (8, 142)]},
    ])
    pier = draw_pier()
    write_bmp8(os.path.join(rooms, "pier.bmp"), pier, PAL)
    write_bmp1(os.path.join(rooms, "pier_mask1.bmp"), Canvas(320, 144, 0))
    write_boxes(os.path.join(rooms, "pier.box"), [
        {"name": "deck", "pts": [(4, 104), (319, 104), (319, 142), (4, 142)]},
    ])
    write_bmp8(os.path.join(rooms, "title.bmp"), draw_title(), PAL)
    write_bmp8(os.path.join(G, "verbs", "panel.bmp"), draw_verb_panel(), PAL)
    write_bmp8(os.path.join(G, "workshop", "telegram.bmp"), draw_telegram_obj(), PAL)
    write_bmp8(os.path.join(G, "inventory", "telegram.bmp"), draw_telegram_icon(), PAL)
    write_bmp8(os.path.join(G, "inventory", "wire.bmp"), draw_wire_icon(), PAL)
    write_bmp8(os.path.join(G, "inventory", "log.bmp"), draw_log_icon(), PAL)
    write_bmp8(os.path.join(rooms, "endcard.bmp"), draw_endcard(), PAL)
    gen_costume()

    # previews: rooms with the hero pasted in, plus the panel underneath
    for name, cv, pos in (("workshop", ws, (200, 120)), ("pier", pier, (150, 118))):
        full = Canvas(320, 200, 0)
        full.blit(cv, 0, 0)
        full.blit(draw_verb_panel(), 0, 144)
        hero = brij_front(0)
        hero_room = Canvas(24, 48, 0)
        for y in range(48):
            for x in range(24):
                v = hero.get(x, y)
                hero_room.px(x, y, 224 + v if v else 0)
        full.blit(hero_room, pos[0] - 12, pos[1] - 48, transparent=0)
        write_png(os.path.join(ROOT, "preview_%s.png" % name), full, PAL, scale=3)
    write_png(os.path.join(ROOT, "preview_title.png"), draw_title(), PAL, scale=3)
    print("art generated")

if __name__ == "__main__":
    main()
