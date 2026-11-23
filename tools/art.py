#!/usr/bin/env python3
"""Build every game graphic from the source art in paintings/.

    python3 tools/art.py            build everything
    python3 tools/art.py debug      also write hotspot/walk-box overlays

Sources (painted or generated at high resolution, kept in paintings/):
    workshop_night.png, pier_receiver.png, title.png, endcard_text.png
    brij_sheet.png      4 rows x 6 poses on green
    augustin_sheet.png  1 row x 6 poses on transparency
    icons_sheet.png     inventory items on green

Outputs go to graphics/. Rooms are reduced the way LucasArts reduced scanned
paintings: resample to 320x144, pick a 160-colour palette per room, dither.
Sprites are sliced, scaled so the hero stands 64 pixels tall, and reduced to
31 colours each. Pure Python; macOS `sips` is used only to decode PNGs.
"""
import os, sys, re, json, struct, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gfx import (ROOT, G, Canvas, base_palette, write_bmp8, write_bmp1, write_png,
                 write_boxes, draw_verb_panel, icon_cell,
                 ROOM_FIRST, ROOM_LAST, ICON_BASE, NPC_BASE, EGO_BASE)

P = os.path.join(ROOT, "paintings")
ROOM_W, ROOM_H = 320, 144
SPRITE_W, SPRITE_H = 48, 72        # every costume frame uses this canvas
BRIJ_HEIGHT = 64                   # pixels, standing, at 100% scale
AUGUSTIN_HEIGHT = 66               # includes the hat

# --------------------------------------------------------------------------
# Decoding and colour reduction
# --------------------------------------------------------------------------
def decode(path):
    """Return rows of (r, g, b, a) tuples."""
    tmp = tempfile.mktemp(suffix=".bmp")
    subprocess.run(["sips", "-s", "format", "bmp", path, "--out", tmp], check=True, capture_output=True)
    d = open(tmp, "rb").read()
    os.unlink(tmp)
    off = struct.unpack("<I", d[10:14])[0]
    w, h = struct.unpack("<ii", d[18:26])
    bp = struct.unpack("<H", d[28:30])[0] // 8
    if bp not in (3, 4):
        raise SystemExit("%s: unexpected bit depth" % path)
    stride = (w * bp + 3) & ~3
    bottom_up = h > 0
    h = abs(h)
    rows = []
    for y in range(h):
        base = off + ((h - 1 - y) if bottom_up else y) * stride
        row = d[base:base + w * bp]
        alpha = row[3::4] if bp == 4 else bytes([255]) * w
        rows.append(list(zip(row[2::bp], row[1::bp], row[0::bp], alpha)))
    return rows

def center_crop(rows, aw, ah):
    h, w = len(rows), len(rows[0])
    if w * ah > h * aw:
        nw = h * aw // ah
        x0 = (w - nw) // 2
        return [r[x0:x0 + nw] for r in rows]
    nh = w * ah // aw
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
                for p in rows[yy][x0:x1]:
                    r += p[0]; g += p[1]; b += p[2]; n += 1
            row.append((r // n, g // n, b // n))
        out.append(row)
    return out

def median_cut(pixels, ncolors):
    boxes = [pixels]
    while len(boxes) < ncolors:
        boxes.sort(key=lambda b: -len(b))
        box = boxes.pop(0)
        if len(box) < 2:
            boxes.append(box)
            break
        c = max((max(p[c] for p in box) - min(p[c] for p in box), c) for c in range(3))[1]
        box.sort(key=lambda p: p[c])
        mid = len(box) // 2
        boxes += [box[:mid], box[mid:]]
    return [tuple(sum(p[i] for p in b) // len(b) for i in range(3)) for b in boxes]

def nearest(pal, p, cache):
    i = cache.get(p)
    if i is None:
        r, g, b = p
        best = 1 << 30
        for k, (pr, pg, pb) in enumerate(pal):
            d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
            if d < best:
                best, i = d, k
        cache[p] = i
    return i

def dither(rows, pal, strength=0.8):
    """Floyd-Steinberg at reduced strength, which keeps flat areas calm;
    returns rows of palette indices."""
    h, w = len(rows), len(rows[0])
    err = [[[0.0, 0.0, 0.0] for _ in range(w)] for _ in range(h)]
    out, cache = [], {}
    for y in range(h):
        line = bytearray(w)
        for x in range(w):
            p, e = rows[y][x], err[y][x]
            q = tuple(max(0, min(255, int(round(p[i] + e[i])))) for i in range(3))
            i = nearest(pal, q, cache)
            line[x] = i
            d = [(q[k] - pal[i][k]) * strength for k in range(3)]
            for dx, dy, f in ((1, 0, 7 / 16), (-1, 1, 3 / 16), (0, 1, 5 / 16), (1, 1, 1 / 16)):
                xx, yy = x + dx, y + dy
                if 0 <= xx < w and yy < h:
                    t = err[yy][xx]
                    t[0] += d[0] * f; t[1] += d[1] * f; t[2] += d[2] * f
        out.append(line)
    return out

# --------------------------------------------------------------------------
# Sprite sheets
# --------------------------------------------------------------------------
def is_bg(p):
    r, g, b, a = p
    return a < 128 or (g > 120 and g - max(r, b) > 50)

def find_figures(rows):
    """Locate figures on a keyed sheet. Returns a list of rows, each a list of
    (x0, y0, x1, y1) boxes, left to right."""
    mask = [bytes(0 if is_bg(p) else 1 for p in row) for row in rows]
    h, w = len(mask), len(mask[0])

    def runs(counts, min_count, max_gap, min_len):
        out, start, last = [], None, None
        for i, c in enumerate(counts):
            if c >= min_count:
                if start is None:
                    start = i
                elif i - last > max_gap:
                    out.append((start, last + 1)); start = i
                last = i
        if start is not None:
            out.append((start, last + 1))
        return [(a, b) for a, b in out if b - a >= min_len]

    grid = []
    for y0, y1 in runs([sum(m) for m in mask], 3, 12, 40):
        cols = [sum(c) for c in zip(*mask[y0:y1])]
        line = []
        for x0, x1 in runs(cols, 1, 12, 15):
            ys = [y for y in range(y0, y1) if any(mask[y][x0:x1])]
            line.append((x0, ys[0], x1, ys[-1] + 1))
        grid.append(line)
    return grid, mask

def shrink(rows, mask, box, scale, canvas_w, canvas_h, anchor="head", flip=False):
    """Area-average one figure down to a canvas. Feet sit on the bottom row.
    Returns rows of (r, g, b) or None for transparent."""
    x0, y0, x1, y1 = box
    if anchor == "head":       # centre on the head and shoulders, which stay steady in a walk
        top = range(y0, y0 + max(1, (y1 - y0) * 30 // 100))
        sx = n = 0
        for y in top:
            m = mask[y]
            for x in range(x0, x1):
                if m[x]:
                    sx += x; n += 1
        ax = sx / n + 0.5
    else:
        ax = (x0 + x1) / 2
    out = []
    for ty in range(canvas_h):
        ya = int(y1 - (canvas_h - ty) / scale)
        yb = int(y1 - (canvas_h - ty - 1) / scale)
        line = []
        for tx in range(canvas_w):
            xa = int(ax + (tx - canvas_w / 2) / scale)
            xb = int(ax + (tx + 1 - canvas_w / 2) / scale)
            r = g = b = n = 0
            total = max(1, (yb - ya) * (xb - xa))
            for y in range(max(ya, y0), min(yb, y1)):
                m, src = mask[y], rows[y]
                for x in range(max(xa, x0), min(xb, x1)):
                    if m[x]:
                        p = src[x]
                        r += p[0]; g += p[1]; b += p[2]; n += 1
            if n * 2 >= total:
                r, g, b = r // n, g // n, b // n
                if g > max(r, b) + 8:          # remove green spill from the key
                    g = max(r, b)
                line.append((r, g, b))
            else:
                line.append(None)
        out.append(line[::-1] if flip else line)
    return out

def top_row(frame):
    for y, line in enumerate(frame):
        if any(line):
            return y
    return 0

def graft_head(body, head, rows=14):
    """Return body with its head replaced by the head of another frame, so a
    talking frame differs from the standing frame only in the face."""
    tb, th = top_row(body), top_row(head)
    out = [list(l) for l in body]
    for i in range(rows):
        if 0 <= th + i < len(head) and tb + i < len(out):
            out[tb + i] = list(head[th + i])
    return out

def quantise_frames(frames, ncolors=31):
    """Shared palette for a set of frames. Returns (palette, {name: Canvas})."""
    pixels = [p for f in frames.values() for line in f for p in line if p]
    pal = median_cut(pixels, ncolors)
    cache, out = {}, {}
    for name, f in frames.items():
        cv = Canvas(len(f[0]), len(f), 0)
        for y, line in enumerate(f):
            for x, p in enumerate(line):
                if p:
                    cv.d[y][x] = 1 + nearest(pal, p, cache)
        out[name] = cv
    return pal, out

def write_costume_frames(folder, pal, canvases):
    d = os.path.join(G, folder)
    os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        if f.endswith(".bmp"):
            os.unlink(os.path.join(d, f))
    bmp_pal = [(255, 0, 255)] + pal + [(0, 0, 0)] * (31 - len(pal))
    for name, cv in canvases.items():
        write_bmp8(os.path.join(d, name + ".bmp"), cv, bmp_pal)
    return bmp_pal

def build_brij():
    rows = decode(os.path.join(P, "brij_sheet.png"))
    grid, mask = find_figures(rows)
    assert [len(r) for r in grid] == [6, 6, 6, 6], "brij sheet: expected 4 rows of 6, got %s" % [len(r) for r in grid]
    front = grid[3][2]
    scale = BRIJ_HEIGHT / (front[3] - front[1])
    def get(r, c):
        return shrink(rows, mask, grid[r][c], scale, SPRITE_W, SPRITE_H)
    frames = {}
    for c in range(6):
        frames["walk_E_%02d" % c] = get(0, c)
        frames["walk_S_%02d" % c] = get(1, c)
        frames["walk_N_%02d" % c] = get(2, c)
    frames["stand_E"] = get(3, 0)
    frames["stand_S"] = get(3, 2)
    frames["stand_N"] = get(3, 4)
    frames["talk_E_00"] = graft_head(frames["stand_E"], get(3, 1))
    frames["talk_S_00"] = graft_head(frames["stand_S"], get(3, 3))
    pal, canvases = quantise_frames(frames)
    return write_costume_frames("brij", pal, canvases), canvases

def build_augustin():
    rows = decode(os.path.join(P, "augustin_sheet.png"))
    grid, mask = find_figures(rows)
    assert [len(r) for r in grid] == [6], "augustin sheet: expected 1 row of 6, got %s" % [len(r) for r in grid]
    g = grid[0]
    scale = AUGUSTIN_HEIGHT / (g[2][3] - g[2][1])
    # the sheet faces left; costumes are stored facing east and mirrored by the engine
    def get(c, flip):
        return shrink(rows, mask, g[c], scale, SPRITE_W, SPRITE_H, flip=flip)
    frames = {
        "stand_E": get(0, True),
        "stand_S": get(2, False),
        "stand_N": get(4, False),
        "listen_E": get(5, True),
    }
    frames["talk_E_00"] = graft_head(frames["stand_E"], get(1, True), rows=17)
    frames["talk_S_00"] = graft_head(frames["stand_S"], get(3, False), rows=17)
    pal, canvases = quantise_frames(frames)
    return write_costume_frames("augustin", pal, canvases), canvases

ICON_W, ICON_H = 40, 24

def build_icons():
    rows = decode(os.path.join(P, "icons_sheet.png"))
    grid, mask = find_figures(rows)
    assert [len(r) for r in grid] == [3], "icon sheet: expected 1 row of 3, got %s" % [len(r) for r in grid]
    frames = {}
    for name, box in zip(("telegram", "wire", "log"), grid[0]):
        bw, bh = box[2] - box[0], box[3] - box[1]
        scale = min((ICON_W - 6) / bw, (ICON_H - 5) / bh)
        f = shrink(rows, mask, box, scale, ICON_W, ICON_H, anchor="centre")
        pad = (ICON_H - int(bh * scale)) // 2          # centre vertically
        frames[name] = f[pad:] + [[None] * ICON_W for _ in range(pad)]
    pal, canvases = quantise_frames(frames, 15)
    return pal, canvases

# --------------------------------------------------------------------------
# Rooms
# --------------------------------------------------------------------------
def import_room(name, painting, fixed, post=None):
    rows = center_crop(decode(os.path.join(P, painting)), ROOM_W, ROOM_H)
    small = resample(rows, ROOM_W, ROOM_H)
    roompal = median_cut([p for r in small for p in r], ROOM_LAST - ROOM_FIRST + 1)
    idx = dither(small, roompal)
    pal = list(fixed)
    for i, c in enumerate(roompal):
        pal[ROOM_FIRST + i] = c
    cv = Canvas(ROOM_W, ROOM_H, 0)
    for y in range(ROOM_H):
        for x in range(ROOM_W):
            cv.d[y][x] = ROOM_FIRST + idx[y][x]
    if post:
        post(cv, pal)
    write_bmp8(os.path.join(G, "rooms", name + ".bmp"), cv, pal)
    return cv, pal

def room_colour(pal, rgb):
    """Index of the room colour closest to rgb."""
    return ROOM_FIRST + nearest(pal[ROOM_FIRST:ROOM_LAST + 1], rgb, {})

def centred(cv, y, text, colour, scale=1):
    cv.text((cv.w - cv.text_width(text, scale)) // 2, y, text, colour, scale)

def post_pier(cv, pal):
    paint = room_colour(pal, (205, 190, 150))
    for i, word in enumerate(("SANTA", "MONICA", "PIER")):
        cv.text(122 - cv.text_width(word) // 2, 37 + i * 7, word, paint)

def post_title(cv, pal):
    centred(cv, 134, "CLICK TO BEGIN", room_colour(pal, (150, 175, 205)))

def post_endcard(cv, pal):
    centred(cv, 134, "CLICK TO START OVER", room_colour(pal, (250, 235, 200)))

def telegram_object(pal):
    """16x8 image of the telegram lying on the bench. Index 0 is replaced by
    the background at compile time (the object declares trans = 0)."""
    paper = room_colour(pal, (176, 160, 128))
    shade = room_colour(pal, (120, 104, 84))
    ink = room_colour(pal, (60, 48, 44))
    c = Canvas(16, 8, 0)
    c.fill(3, 3, 10, 4, paper)
    c.hline(3, 6, 10, shade)
    c.hline(5, 4, 6, ink)
    return c

WORKSHOP_BOXES = [
    {"name": "back",  "pts": [(96, 110), (268, 110), (268, 120), (96, 120)]},
    {"name": "front", "pts": [(86, 120), (244, 120), (244, 140), (86, 140)]},
]
PIER_BOXES = [
    {"name": "steps", "pts": [(14, 102), (36, 102), (40, 110), (14, 110)], "slot": 1},
    {"name": "deck",  "pts": [(14, 110), (218, 110), (218, 126), (50, 126)], "slot": 0},
    {"name": "front", "pts": [(96, 126), (310, 126), (310, 140), (96, 140)], "slot": 0},
]
PIER_SLOTS = [(175, 108, 255, 142), (120, 100, 178, 110)]

def scaled(cv, factor):
    """Nearest-neighbour shrink of a sprite canvas, as the engine does."""
    w, h = max(1, int(cv.w * factor)), max(1, int(cv.h * factor))
    out = Canvas(w, h, 0)
    for y in range(h):
        for x in range(w):
            out.d[y][x] = cv.d[int(y / factor)][int(x / factor)]
    return out

def paste_actor(cv, sprite, base, x, y, factor=1.0):
    s = scaled(sprite, factor) if factor != 1.0 else sprite
    for yy in range(s.h):
        for xx in range(s.w):
            v = s.d[yy][xx]
            if v:
                cv.px(x - s.w // 2 + xx, y - s.h + yy, base + v)

def preview(name, room, pal, panel, actors=()):
    full = Canvas(320, 200, 0)
    full.blit(room, 0, 0)
    full.blit(panel, 0, 144)
    for sprite, base, x, y, factor in actors:
        paste_actor(full, sprite, base, x, y, factor)
    write_png(os.path.join(ROOT, "preview_%s.png" % name), full, pal, scale=3)

def debug_overlay(name, room, pal, boxes):
    """Room at 3x with a 16-pixel grid, walk boxes (green), hotspots (yellow)
    and walk-to points (red), read from the room script."""
    cv = Canvas(320, 144, 0)
    cv.blit(room, 0, 0)
    for x in range(0, 320, 16):
        for y in range(0, 144, 2):
            cv.px(x, y, 4)
    for y in range(0, 144, 16):
        for x in range(0, 320, 2):
            cv.px(x, y, 4)
    for b in boxes:
        pts = b["pts"]
        for i in range(4):
            (xa, ya), (xb, yb) = pts[i], pts[(i + 1) % 4]
            cv.line(xa, ya, xb, yb, 7)
    src = open(os.path.join(ROOT, name + ".scc")).read()
    for m in re.finditer(r"object\s+(\w+)\s*\{(.*?)(?:verb\s*\(|\})", src, re.S):
        props = dict((k, int(v)) for k, v in re.findall(r"\b(x|y|w|h|hs_x|hs_y)\s*=\s*(-?\d+)\s*;", m.group(2)))
        if "x" not in props:
            continue
        w, h = props.get("w", 16), props.get("h", 8)
        cv.rect(props["x"], props["y"], w, h, 6)
        if "hs_x" in props:
            hx, hy = props["x"] + props["hs_x"], props["y"] + props.get("hs_y", 0)
            cv.fill(hx - 1, hy - 1, 3, 3, 5)
    write_png(os.path.join(ROOT, "debug_%s.png" % name), cv, pal, scale=4)

def main():
    debug = "debug" in sys.argv[1:]
    for sub in ("rooms", "verbs", "inventory", "workshop"):
        os.makedirs(os.path.join(G, sub), exist_ok=True)

    brij_pal, brij = build_brij()
    aug_pal, aug = build_augustin()
    icon_pal, icons = build_icons()

    fixed = base_palette()
    for i, c in enumerate(icon_pal):
        fixed[ICON_BASE + 1 + i] = c
    for i in range(1, 32):
        fixed[NPC_BASE + i] = aug_pal[i]
        fixed[EGO_BASE + i] = brij_pal[i]

    panel = draw_verb_panel()
    write_bmp8(os.path.join(G, "verbs", "panel.bmp"), panel, fixed)
    for name, cv in icons.items():
        out = icon_cell()
        for y in range(ICON_H):
            for x in range(ICON_W):
                if cv.d[y][x]:
                    out.d[y][x] = ICON_BASE + cv.d[y][x]
        write_bmp8(os.path.join(G, "inventory", name + ".bmp"), out, fixed)

    workshop, wpal = import_room("workshop", "workshop_night.png", fixed)
    write_bmp8(os.path.join(G, "workshop", "telegram.bmp"), telegram_object(wpal), wpal)
    write_bmp1(os.path.join(G, "rooms", "workshop_mask1.bmp"), Canvas(ROOM_W, ROOM_H, 0))
    write_boxes(os.path.join(G, "rooms", "workshop.box"), WORKSHOP_BOXES)

    pier, ppal = import_room("pier", "pier_receiver.png", fixed, post_pier)
    write_bmp1(os.path.join(G, "rooms", "pier_mask1.bmp"), Canvas(ROOM_W, ROOM_H, 0))
    write_boxes(os.path.join(G, "rooms", "pier.box"), PIER_BOXES, PIER_SLOTS)

    title, tpal = import_room("title", "title.png", fixed, post_title)
    endcard, epal = import_room("endcard", "endcard_text.png", fixed, post_endcard)

    preview("workshop", workshop, wpal, panel, [(brij["stand_S"], EGO_BASE, 180, 128, 1.0)])
    preview("pier", pier, ppal, panel, [(brij["stand_E"], EGO_BASE, 170, 126, 0.85),
                                        (aug["stand_S"], NPC_BASE, 208, 124, 0.84)])
    preview("title", title, tpal, Canvas(320, 56, 0))
    preview("endcard", endcard, epal, Canvas(320, 56, 0))

    sheet = Canvas(SPRITE_W * 7, SPRITE_H * 4, 3)
    order = (["walk_E_%02d" % i for i in range(6)] + ["stand_E"] +
             ["walk_S_%02d" % i for i in range(6)] + ["stand_S"] +
             ["walk_N_%02d" % i for i in range(6)] + ["stand_N"] +
             ["talk_E_00", "talk_S_00"])
    for i, n in enumerate(order):
        sheet.blit(brij[n], (i % 7) * SPRITE_W, (i // 7) * SPRITE_H, transparent=0)
    write_png(os.path.join(ROOT, "preview_brij.png"), sheet, brij_pal, scale=3)
    sheet = Canvas(SPRITE_W * 6, SPRITE_H, 3)
    for i, n in enumerate(("stand_E", "talk_E_00", "stand_S", "talk_S_00", "stand_N", "listen_E")):
        sheet.blit(aug[n], i * SPRITE_W, 0, transparent=0)
    write_png(os.path.join(ROOT, "preview_augustin.png"), sheet, aug_pal, scale=3)

    if debug:
        debug_overlay("workshop", workshop, wpal, WORKSHOP_BOXES)
        debug_overlay("pier", pier, ppal, PIER_BOXES)
    print("art built")

if __name__ == "__main__":
    main()
