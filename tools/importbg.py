#!/usr/bin/env python3
"""Turn a painting into a SCUMM room background, the LucasArts way.

    python3 tools/importbg.py painting.png roomname [--crop]

Steps: auto-trim black borders, centre-crop to 320:144, box-filter resample,
build a 176-colour palette for this room with median cut (slots 16..191),
Floyd-Steinberg dither, write graphics/rooms/<roomname>.bmp plus a preview
PNG and a JSON palette file. Slots 0-15 (UI) and 192-255 (costumes) stay
fixed so the verb panel, text, and actors look right in every room.

Pure Python. Uses macOS `sips` only to decode PNG/JPG into a 24-bit BMP.
"""
import os, sys, json, struct, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mkart import PAL, Canvas, write_bmp8, write_png, ROOT

ROOM_W, ROOM_H = 320, 144
FIRST, LAST = 16, 191          # per-room colour slots

def decode(path):
    """Return (w, h, rows) with rows as lists of (r,g,b), via sips -> BMP24."""
    tmp = tempfile.mktemp(suffix=".bmp")
    subprocess.run(["sips", "-s", "format", "bmp", "-s", "formatOptions", "24", path, "--out", tmp],
                   check=True, capture_output=True)
    d = open(tmp, "rb").read()
    os.unlink(tmp)
    off = struct.unpack("<I", d[10:14])[0]
    w, h = struct.unpack("<ii", d[18:26])
    bpp = struct.unpack("<H", d[28:30])[0]
    if bpp not in (24, 32):
        raise SystemExit("unexpected bit depth %d" % bpp)
    bytespp = bpp // 8
    stride = (w * bytespp + 3) & ~3
    flip = h > 0
    h = abs(h)
    rows = []
    for y in range(h):
        src = (h - 1 - y) if flip else y
        base = off + src * stride
        row = [(d[base + x * bytespp + 2], d[base + x * bytespp + 1], d[base + x * bytespp]) for x in range(w)]
        rows.append(row)
    return w, h, rows

def autotrim(rows, thresh=24):
    h, w = len(rows), len(rows[0])
    def dark(px): return max(px) < thresh
    top = 0
    while top < h and all(dark(p) for p in rows[top]): top += 1
    bot = h
    while bot > top and all(dark(p) for p in rows[bot - 1]): bot -= 1
    left = 0
    while left < w and all(dark(rows[y][left]) for y in range(top, bot)): left += 1
    right = w
    while right > left and all(dark(rows[y][right - 1]) for y in range(top, bot)): right -= 1
    return [r[left:right] for r in rows[top:bot]]

def center_crop(rows, aspect_w, aspect_h):
    h, w = len(rows), len(rows[0])
    if w * aspect_h > h * aspect_w:          # too wide
        nw = h * aspect_w // aspect_h
        x0 = (w - nw) // 2
        return [r[x0:x0 + nw] for r in rows]
    nh = w * aspect_h // aspect_w            # too tall
    y0 = (h - nh) // 2
    return rows[y0:y0 + nh]

def resample(rows, nw, nh):
    h, w = len(rows), len(rows[0])
    out = []
    for y in range(nh):
        y0, y1 = y * h // nh, max(y * h // nh + 1, (y + 1) * h // nh)
        row = []
        for x in range(nw):
            x0, x1 = x * w // nw, max(x * w // nw + 1, (x + 1) * w // nw)
            r = g = b = n = 0
            for yy in range(y0, y1):
                src = rows[yy]
                for xx in range(x0, x1):
                    p = src[xx]; r += p[0]; g += p[1]; b += p[2]; n += 1
            row.append((r // n, g // n, b // n))
        out.append(row)
    return out

def median_cut(pixels, ncolors):
    boxes = [pixels]
    while len(boxes) < ncolors:
        boxes.sort(key=lambda b: -len(b))
        box = boxes.pop(0)
        if len(box) < 2:
            boxes.append(box); break
        ranges = [(max(p[c] for p in box) - min(p[c] for p in box), c) for c in range(3)]
        c = max(ranges)[1]
        box.sort(key=lambda p: p[c])
        mid = len(box) // 2
        boxes += [box[:mid], box[mid:]]
    pal = []
    for b in boxes:
        n = len(b)
        pal.append(tuple(sum(p[i] for p in b) // n for i in range(3)))
    return pal

def nearest(pal, p, cache):
    if p in cache:
        return cache[p]
    best, bi = 1 << 30, 0
    r, g, b = p
    for i, (pr, pg, pb) in enumerate(pal):
        d = (r - pr) * (r - pr) + (g - pg) * (g - pg) + (b - pb) * (b - pb)
        if d < best:
            best, bi = d, i
    cache[p] = bi
    return bi

def dither(rows, pal):
    """Floyd-Steinberg on the per-room palette; returns index rows."""
    h, w = len(rows), len(rows[0])
    err = [[[0.0, 0.0, 0.0] for _ in range(w)] for _ in range(h)]
    out = []
    cache = {}
    for y in range(h):
        line = bytearray(w)
        for x in range(w):
            p = rows[y][x]; e = err[y][x]
            q = tuple(max(0, min(255, int(round(p[i] + e[i])))) for i in range(3))
            i = nearest(pal, q, cache)
            line[x] = i
            pr = pal[i]
            d = [q[k] - pr[k] for k in range(3)]
            for (dx, dy, f) in ((1, 0, 7 / 16), (-1, 1, 3 / 16), (0, 1, 5 / 16), (1, 1, 1 / 16)):
                xx, yy = x + dx, y + dy
                if 0 <= xx < w and yy < h:
                    for k in range(3):
                        err[yy][xx][k] += d[k] * f
        out.append(line)
    return out

def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    src, name = sys.argv[1], sys.argv[2]
    w, h, rows = decode(src)
    rows = autotrim(rows)
    rows = center_crop(rows, ROOM_W, ROOM_H)
    small = resample(rows, ROOM_W, ROOM_H)
    pixels = [p for r in small for p in r]
    roompal = median_cut(list(pixels), LAST - FIRST + 1)
    idx = dither(small, roompal)

    full = list(PAL)
    for i, c in enumerate(roompal):
        full[FIRST + i] = c
    cv = Canvas(ROOM_W, ROOM_H, 0)
    for y in range(ROOM_H):
        for x in range(ROOM_W):
            cv.d[y][x] = FIRST + idx[y][x]

    rooms = os.path.join(ROOT, "graphics", "rooms")
    write_bmp8(os.path.join(rooms, name + ".bmp"), cv, full)
    with open(os.path.join(rooms, name + ".pal.json"), "w") as f:
        json.dump(full, f)
    write_png(os.path.join(ROOT, "preview_%s.png" % name), cv, full, scale=3)
    print("wrote", os.path.join(rooms, name + ".bmp"), "and preview_%s.png" % name)

if __name__ == "__main__":
    main()
