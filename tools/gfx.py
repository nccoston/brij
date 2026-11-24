#!/usr/bin/env python3
"""Shared graphics helpers for BRIJ's art pipeline. Pure Python, no Pillow.

Palette contract, identical in every room:
    0        black
    1-15     interface colours (verbs, sentence line, panel beige, talk colours)
    16-127   the room's own 112 colours, chosen from its painting
    128-159  inventory icon colours
    160-191  the costume of whoever lives in this room (one local character)
    192-223  Augustin's costume
    224-255  Brij's costume
"""
import os, struct, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
G = os.path.join(ROOT, "graphics")

ROOM_FIRST, ROOM_LAST = 16, 127
ICON_BASE = 128
NPC_BASE = 160
AUG_BASE = 192
EGO_BASE = 224

UI = {
    1: (255, 255, 255), 2: (200, 204, 212), 3: (140, 140, 140), 4: (240, 160, 200),
    5: (236, 84, 64), 6: (252, 232, 84), 7: (124, 214, 124), 8: (190, 156, 244),
    9: (84, 212, 220), 10: (244, 164, 84), 11: (248, 236, 200), 12: (255, 245, 150),
    13: (106, 90, 62), 14: (50, 40, 26), 15: (200, 188, 152),   # verb panel fill, cell border, verb text
}
PANEL, PANEL_DARK, PANEL_TEXT = 13, 14, 15

def base_palette():
    pal = [(0, 0, 0)] * 256
    for k, v in UI.items():
        pal[k] = v
    return pal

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

def write_boxes(path, boxes, slots=()):
    """boxes: list of dicts with name, pts=[ul,ur,lr,ll], mask, invisible and
    either scale (fixed, 1-255) or slot (index into slots).
    slots: up to four (scale1, y1, scale2, y2) tuples; an actor's size is
    interpolated between scale1 at y1 and scale2 at y2."""
    data = bytearray()
    for b in boxes:
        name = b['name'].encode()
        data += bytes([len(name)]) + name
        for (x, y) in b['pts']:
            data += struct.pack('<hh', x, y)
        flags = 0x80 if b.get('invisible') else 0
        scale = (0x8000 | b['slot']) if 'slot' in b else b.get('scale', 255)
        data += bytes([b.get('mask', 0), flags]) + struct.pack('<H', scale)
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
    scal = bytearray()
    for i in range(4):
        s = slots[i] if i < len(slots) else (0, 0, 0, 0)
        scal += struct.pack('<HHHH', *s)
    out += b'SCAL' + struct.pack('>I', 8 + 32) + bytes(scal)
    with open(path, 'wb') as f:
        f.write(out)

# Panel geometry, in panel coordinates (add 144 for screen y). Everything
# sits on an 8-pixel grid because the engine draws inventory icons in
# 8-pixel strips and ScummC wants icon heights in multiples of 8.
SENTENCE_H = 8
VERB_W, VERB_H = 48, 16            # 3 x 3 verbs at x 0..143
ARROW_X, ARROW_W = 144, 16         # scroll arrows at x 144..159
INV_X, INV_W, INV_H = 160, 40, 24  # 4 x 2 inventory cells at x 160..319

def cell(c, x, y, w, h):
    c.fill(x, y, w, h, PANEL)
    c.rect(x, y, w, h, PANEL_DARK)

def draw_verb_panel():
    """320x56, drawn only with interface colours so it is right in every room:
    a black sentence strip, then flat cells with a one-pixel border."""
    c = Canvas(320, 56, PANEL_DARK)
    c.fill(0, 0, 320, SENTENCE_H, 0)
    for row in range(3):
        for col in range(3):
            cell(c, col * VERB_W, SENTENCE_H + row * VERB_H, VERB_W, VERB_H)
    for row in range(2):
        cell(c, ARROW_X, SENTENCE_H + row * INV_H, ARROW_W, INV_H)
        for col in range(4):
            cell(c, INV_X + col * INV_W, SENTENCE_H + row * INV_H, INV_W, INV_H)
    return c

def icon_cell():
    """An empty inventory cell; icons are painted onto a copy of this."""
    c = Canvas(INV_W, INV_H, PANEL)
    c.rect(0, 0, INV_W, INV_H, PANEL_DARK)
    return c
