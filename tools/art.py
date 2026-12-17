#!/usr/bin/env python3
"""Build every game graphic from the source art in paintings/.

    python3 tools/art.py            build everything
    python3 tools/art.py debug      also write hotspot/walk-box overlays

Sources (painted or generated at high resolution, kept in paintings/):
    workshop_night.png, pier_receiver.png, title.png, endcard_text.png
    brij_sheet.png      4 rows x 6 poses on green
    johannes_sheet.png  1 row x 6 poses on transparency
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
                 ROOM_FIRST, ROOM_LAST, ICON_BASE, NPC_BASE, AUG_BASE, EGO_BASE, FONT)
import font as pixfont

P = os.path.join(ROOT, "paintings")
ROOM_W, ROOM_H = 320, 144
SPRITE_W, SPRITE_H = 48, 72        # every costume frame uses this canvas
BRIJ_HEIGHT = 64                   # pixels, standing, at 100% scale
JOHANNES_HEIGHT = 66               # includes the hat
CYRUS_HEIGHT = 64                  # Brij's friend, and as tall as Brij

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

def find_blobs(rows, count, key=None):
    """Locate the `count` largest separate figures on a keyed sheet, even when
    their bounding boxes overlap (arms flung out). Returns [(box, mask)] left
    to right; each mask covers only that figure."""
    key = key or is_bg
    base = [bytes(0 if key(p) else 1 for p in row) for row in rows]
    h, w = len(base), len(base[0])
    parent = []
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    runs_by_row, prev = [], []
    for y in range(h):
        m, x, cur = base[y], 0, []
        while True:
            x = m.find(1, x)
            if x < 0:
                break
            e = m.find(0, x)
            if e < 0:
                e = w
            rid = len(parent)
            parent.append(rid)
            for (px0, px1, pid) in prev:
                if px0 < e and x < px1:
                    a, b = find(pid), find(rid)
                    if a != b:
                        parent[b] = a
            cur.append((x, e, rid))
            x = e
        runs_by_row.append(cur)
        prev = cur
    size, box = {}, {}
    for y, cur in enumerate(runs_by_row):
        for x0, x1, rid in cur:
            r = find(rid)
            size[r] = size.get(r, 0) + x1 - x0
            b = box.get(r)
            box[r] = (x0, y, x1, y + 1) if b is None else (min(b[0], x0), b[1], max(b[2], x1), y + 1)
    keep = sorted(sorted(size, key=lambda r: -size[r])[:count], key=lambda r: box[r][0])
    out = []
    for r in keep:
        mask = [bytearray(w) for _ in range(h)]
        for y, cur in enumerate(runs_by_row):
            for x0, x1, rid in cur:
                if find(rid) == r:
                    mask[y][x0:x1] = b"\x01" * (x1 - x0)
        out.append((box[r], mask))
    return out

def shrink(rows, mask, box, scale, canvas_w, canvas_h, anchor="head", flip=False, despill=True):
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
    elif anchor == "torso":    # centre on the waist, which stays put while the arms fly about
        sx = n = 0
        for y in range(y1 - (y1 - y0) * 55 // 100, y1 - (y1 - y0) * 40 // 100):
            m = mask[y]
            for x in range(x0, x1):
                if m[x]:
                    sx += x; n += 1
        ax = sx / n + 0.5
    elif anchor == "base":     # centre on whatever it stands on (a cart's wheels)
        sx = n = 0
        for y in range(y1 - max(1, (y1 - y0) * 12 // 100), y1):
            m = mask[y]
            for x in range(x0, x1):
                if m[x]:
                    sx += x; n += 1
        ax = sx / n + 0.5
    elif anchor == "right":    # its right-hand edge on the canvas's right-hand edge
        ax = x1 - canvas_w / 2 / scale
    elif isinstance(anchor, (int, float)):      # this sheet x in the middle of the canvas
        ax = anchor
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
                if despill and g > max(r, b) + 8:          # remove green spill from the key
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

# --------------------------------------------------------------------------
# The finale dance. Each dancer has a sheet of six poses in one row.
# name: (how tall the figure stands on its dance sheet, in sheet pixels,
#        measured from the top of the head to the soles; height in the game)
# --------------------------------------------------------------------------
DANCE_W, DANCE_H = 88, 96
DANCE = {
    "brij":     (520, BRIJ_HEIGHT),
    "johannes": (691, JOHANNES_HEIGHT),
    "cyrus":    (388, CYRUS_HEIGHT),
    "dad":      (682, 67),
    "mum":      (720, 62),
}

def dance_frames(name):
    sheet_height, height = DANCE[name]
    rows = decode(os.path.join(P, name + "_dance.png"))
    blobs = find_blobs(rows, 6)
    assert len(blobs) == 6, "%s dance sheet: expected 6 figures, got %d" % (name, len(blobs))
    feet = max(b[0][3] for b in blobs)
    frames = {}
    for i, (box, mask) in enumerate(blobs):
        # a lifted foot must not drop the figure: everybody stands on the same line
        box = (box[0], box[1], box[2], feet if feet - box[3] < sheet_height // 5 else box[3])
        frames["dance_%02d" % i] = shrink(rows, mask, box, height / sheet_height, DANCE_W, DANCE_H, anchor="torso")
    return frames

# --------------------------------------------------------------------------
# The fights (Fists path). Each fighter has a sheet of six poses in one row,
# seen from the side, facing right. Brij's are: guard, punch, block, hit, down,
# win. The others': guard, wind-up, punch, block, hit, down.
# name: height in the game, standing
# --------------------------------------------------------------------------
FIGHT = {"brij": BRIJ_HEIGHT, "goon": 68, "hollister": 69}
FIGHT_ANIMS = {            # anim name: (number for animateActor, pose on Brij's sheet, pose on the others')
    "guard":  (32, 0, 0),
    "windup": (36, 0, 1),
    "punch":  (40, 1, 2),
    "block":  (44, 2, 3),
    "hit":    (48, 3, 4),
    "down":   (52, 4, 5),
    "win":    (56, 5, 0),
}

def fight_frames(name):
    rows = decode(os.path.join(P, name + "_fight.png"))
    blobs = find_blobs(rows, 6)
    assert len(blobs) == 6, "%s fight sheet: expected 6 figures, got %d" % (name, len(blobs))
    feet = max(b[0][3] for b in blobs)
    # the guard pose has bent knees: standing height is a little more than its box
    guard = blobs[0][0]
    scale = FIGHT[name] / ((guard[3] - guard[1]) / 0.95)
    frames = {}
    for i, (box, mask) in enumerate(blobs):
        box = (box[0], box[1], box[2], feet)
        frames["fight_%02d" % i] = shrink(rows, mask, box, scale, DANCE_W, DANCE_H, anchor="torso")
    return frames

def fight_scost(name):
    """The fight animations, to append to a costume file."""
    col = 1 if name == "brij" else 2
    out = ["", "/* The fights: six poses from paintings/%s_fight.png, %dx%d. Each animation is one" % (name, DANCE_W, DANCE_H),
           " * pose; facing west mirrors it. The numbers are the same in every fighter's costume. */",
           'picture fight = { glob = "../graphics/%s/fight_??.bmp", position = { -%d, -%d } };' % (name, DANCE_W // 2, DANCE_H), ""]
    for anim, spec in FIGHT_ANIMS.items():
        pic = "fight%02d" % spec[col]
        out += ["anim %s @ %d = {" % (anim, spec[0])] + ["    %s = { body(%s) };" % (d, pic) for d in "EWSN"] + ["};", ""]
    return "\n".join(out)

# --------------------------------------------------------------------------
# Things people do with their hands and feet. Each sheet is six poses in one
# row. name: [(frame prefix, sheet, which figure stands upright, how tall that
# figure is in the game)]
#   brij_act:  reach, reach up, crouch, reach (from behind), read, startled
#   brij_move: climb, climb, push, pull, strike, sing
#   clerk_act: back, back reaching right, back reaching left, panic, grab, give
# --------------------------------------------------------------------------
ACTS = {
    "brij":  [("act", "brij_act.png", 0, BRIJ_HEIGHT), ("move", "brij_move.png", 5, BRIJ_HEIGHT * 0.97)],
    "clerk": [("act", "clerk_act.png", 0, 62)],
}

def act_frames(name):
    frames = {}
    for prefix, sheet, upright, height in ACTS[name]:
        rows = decode(os.path.join(P, sheet))
        blobs = find_blobs(rows, 6)
        assert len(blobs) == 6, "%s: expected 6 figures, got %d" % (sheet, len(blobs))
        feet = max(b[0][3] for b in blobs)
        ref = blobs[upright][0]
        scale = height / (ref[3] - ref[1])
        for i, (box, mask) in enumerate(blobs):
            box = (box[0], box[1], box[2], feet)
            frames["%s_%02d" % (prefix, i)] = shrink(rows, mask, box, scale, DANCE_W, DANCE_H, anchor="torso")
    if name == "clerk":
        frames["act_02"] = [line[::-1] for line in frames["act_02"]]
    if name == "brij":
        # both climbing poses came out as the same step; the other step is its mirror image
        frames["move_06"] = [line[::-1] for line in frames["move_00"]]
    return frames

# Hollister goes into the sea (the end of the Fists path): six pictures in one
# row, facing right. Staggering back, falling, the splash, then three of him
# up to his chest in it: spluttering, shaking his fist, and hanging on to a
# rope. The last four are painted larger than the first two.
def hollister_wet_frames():
    rows = decode(os.path.join(P, "hollister_wet.png"))
    blobs = find_blobs(rows, 6, pure_green)
    assert len(blobs) == 6, "hollister_wet: expected 6 pictures, got %d" % len(blobs)
    first = blobs[0][0]
    dry = CAST["hollister"][0] / ((first[3] - first[1]) / 0.92)     # he is leaning back in the first one
    frames = {}
    for i, (box, mask) in enumerate(blobs):
        if i < 2:
            frames["wet_%02d" % i] = shrink(rows, mask, box, dry, DANCE_W, DANCE_H, anchor="torso", despill=False)
        else:
            frames["wet_%02d" % i] = shrink(rows, mask, box, dry * 0.72, DANCE_W, DANCE_H, anchor="base", despill=False)
    return frames

HOLLISTER_WET_SCOST = """
/* Hollister goes into the sea: six pictures from paintings/hollister_wet.png, %dx%d.
 * The last four stand on the water line, not on his feet. */
picture wet = { glob = "../graphics/hollister/wet_??.bmp", position = { -%d, -%d } };

anim stagger @ 6 = { E = { body(wet00) }; W = { body(wet00) }; S = { body(wet00) }; N = { body(wet00) }; };
anim fall @ 7 = { E = { body(wet01) }; W = { body(wet01) }; S = { body(wet01) }; N = { body(wet01) }; };
anim splash @ 8 = { E = { body(wet02) }; W = { body(wet02) }; S = { body(wet02) }; N = { body(wet02) }; };
anim splutter @ 9 = { E = { body(wet03) }; W = { body(wet03) }; S = { body(wet03) }; N = { body(wet03) }; };
anim fist @ 10 = { E = { body(wet04) }; W = { body(wet04) }; S = { body(wet04) }; N = { body(wet04) }; };
anim rope @ 11 = { E = { body(wet05) }; W = { body(wet05) }; S = { body(wet05) }; N = { body(wet05) }; };
""" % (DANCE_W, DANCE_H, DANCE_W // 2, DANCE_H)

# The clerk's extra animations, appended to his costume.
CLERK_ACT_SCOST = """
/* What the clerk does at his shelves: six poses from paintings/clerk_act.png, %dx%d. */
picture act = { glob = "../graphics/clerk/act_??.bmp", position = { -%d, -%d } };

anim back @ 6 = { E = { body(act00) }; W = { body(act00) }; S = { body(act00) }; N = { body(act00) }; };
anim search @ 7 = {
    E = { body(act01, act01, act01, act01, act00, act00, act02, act02, act02, act02, act00, act00) };
    W = { body(act01, act01, act01, act01, act00, act00, act02, act02, act02, act02, act00, act00) };
    S = { body(act01, act01, act01, act01, act00, act00, act02, act02, act02, act02, act00, act00) };
    N = { body(act01, act01, act01, act01, act00, act00, act02, act02, act02, act02, act00, act00) };
};
anim panic @ 8 = {
    E = { body(act03, act03, act03, act04, act04, act04) };
    W = { body(act03, act03, act03, act04, act04, act04) };
    S = { body(act03, act03, act03, act04, act04, act04) };
    N = { body(act03, act03, act03, act04, act04, act04) };
};
anim give @ 9 = { E = { body(act05) }; W = { body(act05) }; S = { body(act05) }; N = { body(act05) }; };
""" % (DANCE_W, DANCE_H, DANCE_W // 2, DANCE_H)

# --------------------------------------------------------------------------
# The plantation railway (rail.scc): Brij on a handcar, two of Hollister's men
# on another, and the trees and switch stand along the line.
#   brij_cart: pump up, pump down, duck, look back, grab, win
#   goon_cart: pump, pump, duck, hat knocked off, worn out, crashed
#   rail_props: tree, tree, switch stand, heap of leaves (not used)
# --------------------------------------------------------------------------
CART_W, CART_H = 104, 104
CART_SCALE = BRIJ_HEIGHT / 292         # Brij stands 292 sheet pixels tall on his cart

def pure_green(p):
    return p[1] > 180 and p[0] < 110 and p[2] < 110

def cart_frames(sheet, key=None, prefix="cart", scale=None, w=CART_W, h=CART_H, by_tail=False, rows=None):
    """Six pictures of somebody on a vehicle, in one row, wheels on one line.
    by_tail lines the pictures up by their left-hand ends (the back wheel),
    for vehicles that leave the ground or lift a wheel."""
    rows = rows or decode(os.path.join(P, sheet))
    blobs = find_blobs(rows, 6, key)
    assert len(blobs) == 6, "%s: expected 6 pictures, got %d" % (sheet, len(blobs))
    wheels = sorted(b[0][3] for b in blobs)[2]       # the line the wheels stand on
    usual = sorted(b[0][2] - b[0][0] for b in blobs)[2]
    frames = {}
    for i, (box, mask) in enumerate(blobs):
        box = (box[0], box[1], box[2], max(box[3], wheels))
        anchor = box[0] + usual / 2 if by_tail else "base"
        frames["%s_%02d" % (prefix, i)] = shrink(rows, mask, box, scale or CART_SCALE, w, h, anchor=anchor)
    return frames

CHASERS_SCOST = """/* BRIJ - two of Hollister's men on a handcar (the plantation railway).
 * Generated by tools/art.py from paintings/goon_cart.png. %dx%d, wheels on the
 * bottom row. Local costume colours 160-191 of the railway room. */

palette([160-191]);
flags = FLIP;

picture cart = { glob = "../graphics/chasers/cart_??.bmp", position = { -%d, -%d } };

limb body;

anim walk = { E = { body(cart00) }; W = { body(cart00) }; S = { body(cart00) }; N = { body(cart00) }; };
anim stand = { E = { body(cart00) }; W = { body(cart00) }; S = { body(cart00) }; N = { body(cart00) }; };
anim init = { E = { body(cart00) }; W = { body(cart00) }; S = { body(cart00) }; N = { body(cart00) }; };
anim talkStart = { E = { body(cart00) }; W = { body(cart00) }; S = { body(cart00) }; N = { body(cart00) }; };
anim talkStop = { E = { body(cart00) }; W = { body(cart00) }; S = { body(cart00) }; N = { body(cart00) }; };
anim pump @ 6 = {
    E = { body(cart00, cart00, cart00, cart01, cart01, cart01) };
    W = { body(cart00, cart00, cart00, cart01, cart01, cart01) };
    S = { body(cart00, cart00, cart00, cart01, cart01, cart01) };
    N = { body(cart00, cart00, cart00, cart01, cart01, cart01) };
};
anim duck @ 7 = { E = { body(cart02) }; W = { body(cart02) }; S = { body(cart02) }; N = { body(cart02) }; };
anim hat @ 8 = { E = { body(cart03) }; W = { body(cart03) }; S = { body(cart03) }; N = { body(cart03) }; };
anim tired @ 9 = { E = { body(cart04) }; W = { body(cart04) }; S = { body(cart04) }; N = { body(cart04) }; };
anim crash @ 10 = { E = { body(cart05) }; W = { body(cart05) }; S = { body(cart05) }; N = { body(cart05) }; };
""" % (CART_W, CART_H, CART_W // 2, CART_H)

def build_chasers():
    frames = cart_frames("goon_cart.png", pure_green)
    pal, canvases = quantise_frames(frames)
    with open(os.path.join(ROOT, "costumes", "chasers.scost"), "w") as f:
        f.write(CHASERS_SCOST)
    bmp_pal = write_costume_frames("chasers", pal, canvases)
    canvases = dict(canvases)
    canvases["stand_S"] = canvases["stand_E"] = canvases["cart_00"]
    return bmp_pal, canvases

# Things beside the line. name: (which figure on the sheet, scale, canvas w, canvas h)
RAIL_PROPS = {
    "tree1":  (0, 0.22, 152, 112),
    "tree2":  (1, 0.22, 128, 112),
    "switch": (2, 0.16, 40, 64),
}

def rail_props():
    """{name: rows of (r, g, b) or None}, bottoms on the bottom row, right edges together."""
    rows = decode(os.path.join(P, "rail_props.png"))
    blobs = find_blobs(rows, 4, pure_green)
    out = {}
    for name, (i, scale, w, h) in RAIL_PROPS.items():
        box, mask = blobs[i]
        out[name] = shrink(rows, mask, box, scale, w, h, anchor="right" if name != "switch" else "centre", despill=False)
    return out

def rail_extra():
    """Colours the railway room needs besides the painting's own."""
    return [p for f in rail_props().values() for line in f for p in line if p] * 2

# Where things stand along the line: the picture is three screens wide (the
# middle one mirrored) and repeats every 640 pixels, so the ride can go on for
# as long as it likes. Left edges must be multiples of 8.
RAIL_TREES = [("tree1", 168), ("tree2", 456), ("tree1", 808)]
RAIL_SWITCH_X = 376

def obj_rail(cv, pal, out):
    props = rail_props()
    cache = {}
    def canvas(f):
        c = Canvas(len(f[0]), len(f), 0)
        for y, line in enumerate(f):
            for x, p in enumerate(line):
                if p:
                    c.d[y][x] = ROOM_FIRST + nearest(pal[ROOM_FIRST:ROOM_FIRST + STILL[0]], p, cache)
        return c
    for name, f in props.items():
        write_bmp8(os.path.join(out, name + ".bmp"), canvas(f), pal)

# --------------------------------------------------------------------------
# The lane to Carrowmore (bike.scc): Brij on Maeve's bicycle, two of
# Hollister's men on a motorcycle and sidecar, puddles, and a flock of sheep.
#   brij_bike: pedal, pedal, front wheel up (the hop), look back, splash, win
#   goon_bike: riding, bounced, splash, grab, stalled, stuck among sheep
#   bike_props: heap of stones (not used), puddle, sheep with their farmer
#               and his dog, a long flock
# --------------------------------------------------------------------------
BIKE_W, BIKE_H = 80, 80
BIKE_SCALE = 58 / 223                   # Brij's head is 223 sheet pixels above the road
RIDERS_SCALE = 0.32                     # the men, and the sheep, to match the goon on his feet
FLOCK_W, FLOCK_H = 192, 40

def bike_things():
    """The four things on the props sheet, each with everything that belongs
    to it (the farmer and his dog are separate shapes from his sheep).
    Returns (rows, [(box, mask)]) left to right."""
    rows = decode(os.path.join(P, "bike_props.png"))
    w = len(rows[0])
    blobs = find_blobs(rows, 12, pure_green)
    edges = [0.115 * w, 0.365 * w, 0.59 * w, w]          # the gaps between the four
    out = []
    for i, right in enumerate(edges):
        left = edges[i - 1] if i else 0
        mine = [(b, m) for b, m in blobs if left <= (b[0] + b[2]) / 2 < right and (b[2] - b[0]) * (b[3] - b[1]) > 400]
        assert mine, "bike props: nothing found for thing %d" % i
        box = (min(b[0] for b, _ in mine), min(b[1] for b, _ in mine), max(b[2] for b, _ in mine), max(b[3] for b, _ in mine))
        mask = [bytearray(w) for _ in rows]
        for _, m in mine:
            for y in range(box[1], box[3]):
                row, src = mask[y], m[y]
                for x in range(box[0], box[2]):
                    if src[x]:
                        row[x] = 1
        out.append((box, mask))
    return rows, out

# name: (which thing, scale, canvas w, canvas h)
BIKE_PROPS = {
    "puddle":  (1, 0.17, 64, 16),
    "puddle2": (1, 0.14, 48, 8),
    "sheep":   (2, RIDERS_SCALE, 104, 56),
}

def bike_props():
    rows, things = bike_things()
    out = {}
    for name, (i, scale, w, h) in BIKE_PROPS.items():
        box, mask = things[i]
        out[name] = shrink(rows, mask, box, scale, w, h, anchor="centre", despill=False)
    return out

def bike_extra():
    """Colours the lane needs besides the painting's own."""
    return [p for f in bike_props().values() for line in f for p in line if p] * 2

def obj_bike(cv, pal, out):
    cache = {}
    for name, f in bike_props().items():
        c = Canvas(len(f[0]), len(f), 0)
        for y, line in enumerate(f):
            for x, p in enumerate(line):
                if p:
                    c.d[y][x] = ROOM_FIRST + nearest(pal[ROOM_FIRST:ROOM_FIRST + STILL[0]], p, cache)
        write_bmp8(os.path.join(out, name + ".bmp"), c, pal)

def vehicle_scost(what, sheet, folder, w, h, anims, slots="160-191"):
    """A costume of whole pictures (somebody on or in a vehicle, a flock). Its
    colours are the 31 local ones of the one room it appears in (or another
    31 that room has free)."""
    one = "anim %s = { E = { body(%s) }; W = { body(%s) }; S = { body(%s) }; N = { body(%s) }; };"
    lines = ["/* BRIJ - %s." % what,
             " * Generated by tools/art.py from paintings/%s. %dx%d, standing on the" % (sheet, w, h),
             " * bottom row. Costume colours %s of its own room. */" % slots, "",
             "palette([%s]);" % slots, "flags = FLIP;", "",
             'picture pic = { glob = "../graphics/%s/pic_??.bmp", position = { -%d, -%d } };' % (folder, w // 2, h), "",
             "limb body;", ""]
    for name in ("walk", "stand", "init", "talkStart", "talkStop"):
        lines.append(one % ((name,) + ("pic00",) * 4))
    for name, frames in anims:
        lines.append(one % ((name,) + (frames,) * 4))
    return "\n".join(lines) + "\n"

def build_riders():
    """The men on the motorcycle, and the flock that stops them: two costumes
    that share the lane's 31 local colours."""
    frames = cart_frames("goon_bike.png", pure_green, "pic", RIDERS_SCALE, by_tail=True)
    rows, things = bike_things()
    box, mask = things[3]
    both = dict(frames)
    both["flock/pic_00"] = shrink(rows, mask, box, RIDERS_SCALE, FLOCK_W, FLOCK_H, anchor="centre", despill=False)
    pal, canvases = quantise_frames(both)
    flock = {k[6:]: cv for k, cv in canvases.items() if k.startswith("flock/")}
    canvases = {k: cv for k, cv in canvases.items() if not k.startswith("flock/")}
    with open(os.path.join(ROOT, "costumes", "riders.scost"), "w") as f:
        f.write(vehicle_scost("two of Hollister's men on a motorcycle and sidecar (the lane to Carrowmore)",
                              "goon_bike.png", "riders", CART_W, CART_H, [
            ("ride @ 6", "pic00, pic00, pic00, pic00, pic00, pic01, pic01"),
            ("splash @ 7", "pic02"), ("grab @ 8", "pic03"), ("stalled @ 9", "pic04"), ("sheep @ 10", "pic05")]))
    with open(os.path.join(ROOT, "costumes", "flock.scost"), "w") as f:
        f.write(vehicle_scost("a flock of sheep filling the lane", "bike_props.png", "flock", FLOCK_W, FLOCK_H, []))
    write_costume_frames("flock", pal, flock)
    bmp_pal = write_costume_frames("riders", pal, canvases)
    canvases["stand_S"] = canvases["stand_E"] = canvases["pic_00"]
    return bmp_pal, canvases

# --------------------------------------------------------------------------
# The flight to New Zealand (flight.scc): the mail plane, a small flying boat,
# with Brij at the wheel, and two of Hollister's men in a floatplane.
#   boat_fly: level, climbing, diving, struck by lightning, skimming the sea,
#             at rest on the water
#   goon_fly: level, climbing, gliding with a dead engine, struck by
#             lightning, shouting through a megaphone, at rest on the water
#   flight_props: big thundercloud, small thundercloud, storm wave, headland
#                 with the cove's lighthouse
#   flight_wave: one storm wave at four moments (rising, curling, curled,
#                breaking), played over and over
# The aeroplanes are drawn far smaller than people are anywhere else, but big
# enough to see who is in them: Brij at the window, the men in their cockpits.
# Nobody stands next to them. Each has 31 colours of its own: the flying boat
# takes Brij's slots (224-255), since he is inside it, and the men's floatplane
# the local ones (160-191).
# --------------------------------------------------------------------------
BOAT_W, BOAT_H = 128, 112
BOAT_SCALE = 0.49
FLOAT_W, FLOAT_H = 104, 120
FLOAT_SCALE = 0.385

# name: (which thing on the sheet, scale, canvas w, canvas h)
FLIGHT_PROPS = {
    "cloud1":   (0, 0.27, 136, 56),
    "cloud2":   (1, 0.27, 80, 40),
    "headland": (3, 0.36, 104, 112),
}
WAVE_SCALE, WAVE_W, WAVE_H = 0.17, 64, 48

def flight_props():
    rows = decode(os.path.join(P, "flight_props.png"))
    blobs = find_blobs(rows, 4, pure_green)
    assert len(blobs) == 4, "flight props: expected 4 things, got %d" % len(blobs)
    out = {}
    for name, (i, scale, w, h) in FLIGHT_PROPS.items():
        box, mask = blobs[i]
        out[name] = shrink(rows, mask, box, scale, w, h, anchor="centre", despill=True)
    rows = decode(os.path.join(P, "flight_wave.png"))
    blobs = find_blobs(rows, 4)
    assert len(blobs) == 4, "flight waves: expected 4 pictures, got %d" % len(blobs)
    base = max(b[0][3] for b in blobs)
    for i, (box, mask) in enumerate(blobs):
        box = (box[0], box[1], box[2], base)
        out["wave%d" % i] = shrink(rows, mask, box, WAVE_SCALE, WAVE_W, WAVE_H, anchor="centre")
    return out

def lit(f):
    """A thundercloud lit up from inside by its own lightning."""
    return [[mix(p, (226, 214, 255), 0.38) if p else None for p in line] for line in f]

def flight_things():
    things = flight_props()
    for name in ("cloud1", "cloud2"):
        things[name + "lit"] = lit(things[name])
    return things

def flight_extra():
    """Colours the sky needs besides the painting's own."""
    return [p for f in flight_things().values() for line in f for p in line if p] * 2

def obj_flight(cv, pal, out):
    cache = {}
    for name, f in flight_things().items():
        c = Canvas(len(f[0]), len(f), 0)
        for y, line in enumerate(f):
            for x, p in enumerate(line):
                if p:
                    c.d[y][x] = ROOM_FIRST + nearest(pal[ROOM_FIRST:ROOM_FIRST + STILL[0]], p, cache)
        write_bmp8(os.path.join(out, name + ".bmp"), c, pal)

def prop_discs(rows):
    """The spinning propellers on an aeroplane sheet: each is painted as a pale,
    half see-through disc. Returns the pixels of each disc, with its box."""
    def disc(p):
        r, g, b, a = p
        return 40 <= a < 252 and (r + g + b) / 3 > 110 and max(r, g, b) - min(r, g, b) < 50
    H, W = len(rows), len(rows[0])
    planes = [box for box, mask in find_blobs(rows, 6)]
    seen = bytearray(W * H)
    found = []
    for y in range(H):
        for x in range(W):
            if seen[y * W + x] or not disc(rows[y][x]):
                continue
            todo, pts = [(x, y)], []
            seen[y * W + x] = 1
            while todo:
                px, py = todo.pop()
                pts.append((px, py))
                for nx, ny in ((px + 1, py), (px - 1, py), (px, py + 1), (px, py - 1)):
                    if 0 <= nx < W and 0 <= ny < H and not seen[ny * W + nx] and disc(rows[ny][nx]):
                        seen[ny * W + nx] = 1
                        todo.append((nx, ny))
            if len(pts) < 250:
                continue
            xs, ys = [q[0] for q in pts], [q[1] for q in pts]
            x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
            if x1 - x0 > 80 or y1 - y0 < 28 or (y1 - y0) < 0.6 * (x1 - x0):
                continue
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            for k, (bx0, by0, bx1, by1) in enumerate(planes):
                # a propeller is up at the front of the plane, never down in the spray
                if bx0 <= cx <= bx1 and cy < by0 + 0.55 * (by1 - by0):
                    found.append((k, (x0, y0, x1, y1), pts))
    return found

def spun(rows, discs, poses, turn):
    """The sheet with a blade showing in each spinning disc, a third of a turn on."""
    out = [list(r) for r in rows]
    for k, (x0, y0, x1, y1), pts in discs:
        if k not in poses:
            continue
        for x, y in pts:
            v = ((y - y0) / max(1, y1 - y0) + turn / 3) % 1.0
            f = 0.5 if v < 0.18 else 0.78 if v < 0.28 else 1.12 if 0.5 < v < 0.6 else 1.0
            r, g, b, a = out[y][x]
            out[y][x] = (min(255, int(r * f)), min(255, int(g * f)), min(255, int(b * f)), max(a, 200) if f < 1 else a)
    return out

def spin_frames(sheet, scale, w, h, poses, first):
    """Three pictures of each spinning pose, numbered on from `first`."""
    rows = decode(os.path.join(P, sheet))
    discs = prop_discs(rows)
    frames, n = {}, first
    turns = [cart_frames(sheet, None, "pic", scale, w, h, by_tail=True, rows=spun(rows, discs, poses, t))
             for t in range(3)]
    for k in poses:
        for t in range(3):
            frames["pic_%02d" % n] = turns[t]["pic_%02d" % k]
            n += 1
    return frames

def build_flyers():
    """The two aeroplanes, 31 colours each. Returns the men's (for the room's
    local slots) and the flying boat's (for Brij's slots) as two casts."""
    # the propellers turn: three pictures each of the poses where they are
    # spinning, numbered from pic_06 (level, then climbing, diving, skimming
    # the sea for the boat; level, climbing, shouting for the men)
    boat = cart_frames("boat_fly.png", None, "pic", BOAT_SCALE, BOAT_W, BOAT_H, by_tail=True)
    boat.update(spin_frames("boat_fly.png", BOAT_SCALE, BOAT_W, BOAT_H, (0, 1, 2, 4), 6))
    boat_pal, boat = quantise_frames(boat)
    men = cart_frames("goon_fly.png", None, "pic", FLOAT_SCALE, FLOAT_W, FLOAT_H, by_tail=True)
    men.update(spin_frames("goon_fly.png", FLOAT_SCALE, FLOAT_W, FLOAT_H, (0, 1, 4), 6))
    men_pal, floats = quantise_frames(men)
    with open(os.path.join(ROOT, "costumes", "boat.scost"), "w") as f:
        f.write(vehicle_scost("the mail plane, a small flying boat, with Brij at the wheel (the flight to New Zealand)",
                              "boat_fly.png", "boat", BOAT_W, BOAT_H, [
            ("up @ 6", "pic09, pic10, pic11"), ("down @ 7", "pic12, pic13, pic14"), ("zap @ 8", "pic03"),
            ("spray @ 9", "pic15, pic16, pic17"), ("rest @ 10", "pic05"), ("level @ 11", "pic06, pic07, pic08")],
            slots="224-255"))
    with open(os.path.join(ROOT, "costumes", "floatplane.scost"), "w") as f:
        f.write(vehicle_scost("two of Hollister's men in a floatplane (the flight to New Zealand)",
                              "goon_fly.png", "floatplane", FLOAT_W, FLOAT_H, [
            ("up @ 6", "pic09, pic10, pic11"), ("glide @ 7", "pic02"), ("zap @ 8", "pic03"),
            ("shout @ 9", "pic12, pic13, pic14"), ("rest @ 10", "pic05"), ("level @ 11", "pic06, pic07, pic08")]))
    men_bmp = write_costume_frames("floatplane", men_pal, floats)
    boat_bmp = write_costume_frames("boat", boat_pal, boat)
    for cvs in (boat, floats):
        cvs["stand_S"] = cvs["stand_E"] = cvs["pic_00"]
    return (men_bmp, floats), (boat_bmp, boat)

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
    frames.update(hero_gestures("brij", BRIJ_HEIGHT, frames["stand_E"], frames["talk_E_00"], 14))
    frames.update(dance_frames("brij"))
    frames.update(fight_frames("brij"))
    frames.update(act_frames("brij"))
    frames.update(cart_frames("brij_cart.png"))
    frames.update(cart_frames("brij_bike.png", None, "bike", BIKE_SCALE, BIKE_W, BIKE_H, by_tail=True))
    pal, canvases = quantise_frames(frames)
    return write_costume_frames("brij", pal, canvases), canvases

def goon_walk_frames():
    """Hollister's man on his feet: four walking pictures, standing, and talking
    (paintings/goon_walk.png, one row, facing right)."""
    rows = decode(os.path.join(P, "goon_walk.png"))
    blobs = find_blobs(rows, 6)
    assert len(blobs) == 6, "goon walk sheet: expected 6 figures, got %d" % len(blobs)
    feet = max(b[0][3] for b in blobs)
    stand = blobs[4][0]
    scale = FIGHT["goon"] / (stand[3] - stand[1])
    frames = {}
    for i, (box, mask) in enumerate(blobs):
        box = (box[0], box[1], box[2], feet)
        frames["walk_%02d" % i] = shrink(rows, mask, box, scale, DANCE_W, DANCE_H, anchor="head" if i >= 4 else "torso")
    return frames

def johannes_walk_frames():
    """Johannes on the move: four walking pictures seen from the side
    (paintings/johannes_walk.png, one row facing right; the fifth figure,
    standing, sets the size, and the sixth, knocking, is not used yet)."""
    rows = decode(os.path.join(P, "johannes_walk.png"))
    blobs = find_blobs(rows, 6)
    assert len(blobs) == 6, "johannes walk sheet: expected 6 figures, got %d" % len(blobs)
    feet = max(b[0][3] for b in blobs)
    stand = blobs[4][0]
    scale = JOHANNES_HEIGHT / (stand[3] - stand[1])
    frames = {}
    for i, (box, mask) in enumerate(blobs[:4]):
        box = (box[0], box[1], box[2], feet)
        frames["walk_%02d" % i] = shrink(rows, mask, box, scale, SPRITE_W, SPRITE_H, anchor="torso")
    return frames

def johannes_frames():
    rows = decode(os.path.join(P, "johannes_sheet.png"))
    grid, mask = find_figures(rows)
    assert [len(r) for r in grid] == [6], "johannes sheet: expected 1 row of 6, got %s" % [len(r) for r in grid]
    g = grid[0]
    scale = JOHANNES_HEIGHT / (g[2][3] - g[2][1])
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
    frames.update(hero_gestures("johannes", JOHANNES_HEIGHT, frames["stand_E"], frames["talk_E_00"], 17))
    frames.update(dance_frames("johannes"))
    frames.update(johannes_walk_frames())
    return frames

def build_johannes():
    """Johannes stays at home on the pier, so he is that room's local
    character (colours 160-191). At the party on the pier at the end those
    belong to Mum and Dad, and he is drawn in the inventory's colours instead
    (128-159: nothing is carried there), from a second costume file with the
    same pictures. Returns (bmp palette, {frame: Canvas}) like build_cast."""
    pal, canvases = quantise_frames(johannes_frames())
    text = open(os.path.join(ROOT, "costumes", "johannes.scost")).read()
    assert "palette([160-191]);" in text, "johannes.scost should use colours 160-191"
    with open(os.path.join(ROOT, "costumes", "johannes_party.scost"), "w") as f:
        f.write("/* Made by tools/art.py from johannes.scost: the same pictures in the\n"
                " * inventory's colours, for the party at the end. Do not edit. */\n"
                + text.replace("palette([160-191]);", "palette([128-159]);"))
    return write_costume_frames("johannes", pal, canvases), canvases

def cyrus_frames():
    """Cyrus, Johannes's son and Brij's friend: one row of six facing right
    (side, side talking, front, front talking, back, arms out for a hug),
    plus a walking sheet and a dancing sheet."""
    rows = decode(os.path.join(P, "cyrus_sheet.png"))
    blobs = find_blobs(rows, 6)
    assert len(blobs) == 6, "cyrus sheet: expected 6 figures, got %d" % len(blobs)
    feet = max(b[0][3] for b in blobs)
    front = blobs[2][0]
    scale = CYRUS_HEIGHT / (front[3] - front[1])
    def get(c, anchor="head"):
        box, mask = blobs[c]
        return shrink(rows, mask, (box[0], box[1], box[2], feet), scale, SPRITE_W, SPRITE_H, anchor=anchor)
    frames = {
        "stand_E": get(0),
        "stand_S": get(2),
        "stand_N": get(4),
        "hug_E": get(5, "torso"),
    }
    frames["talk_E_00"] = graft_head(frames["stand_E"], get(1), rows=17)
    frames["talk_S_00"] = graft_head(frames["stand_S"], get(3), rows=17)
    frames.update(dance_frames("cyrus"))
    frames.update(walk_frames("cyrus", CYRUS_HEIGHT))
    del frames["back_00"]              # his sixth walking figure waves; it is not used
    frames.update(hero_gestures("cyrus", CYRUS_HEIGHT, frames["stand_E"], frames["talk_E_00"], 17))
    return frames

def build_cyrus():
    """The friend who travels with Brij has colours 192-223 of every room.
    Hollister's man only appears on the Fists path, where Cyrus stays at
    home, so the two of them share those 31 colours."""
    frames = cyrus_frames()
    goon = fight_frames("goon")
    goon.update(goon_walk_frames())
    both = dict(frames)
    both.update(("goon/" + k, v) for k, v in goon.items())
    pal, canvases = quantise_frames(both)
    GOON.update({k[5:]: cv for k, cv in canvases.items() if k.startswith("goon/")})
    write_costume_frames("goon", pal, GOON)
    with open(os.path.join(ROOT, "costumes", "goon.scost"), "w") as f:
        f.write(GOON_SCOST + fight_scost("goon") + "\n")
    canvases = {k: cv for k, cv in canvases.items() if not k.startswith("goon/")}
    return write_costume_frames("cyrus", pal, canvases), canvases

# --------------------------------------------------------------------------
# The rest of the cast. Each has a sheet of four poses in one row:
# side closed, side talking, front closed, front talking.
# name: (height in pixels, True if the side poses face left on the sheet)
# --------------------------------------------------------------------------
CAST = {
    "dad":       (67, False),
    "mum":       (62, False),
    "nani":      (55, False),
    "clerk":     (62, False),
    "maeve":     (60, False),
    "foreman":   (66, False),
    "tan":       (62, False),
    "hollister": (69, False),
}

SCOST = """/* BRIJ - %(name)s. Generated by tools/art.py from paintings/%(name)s_sheet.png.
 * Frames are 48x72 with the feet on the bottom row. This character uses the
 * local costume colours 160-191 of whichever room they live in. */

palette([160-191]);
flags = FLIP;

picture standE = { path = "../graphics/%(name)s/stand_E.bmp", position = { -24, -72 } };
picture standW = { path = "../graphics/%(name)s/stand_E.bmp", position = { -24, -72 } };
picture standS = { path = "../graphics/%(name)s/stand_S.bmp", position = { -24, -72 } };
picture talkE = { path = "../graphics/%(name)s/talk_E_00.bmp", position = { -24, -72 } };
picture talkW = { path = "../graphics/%(name)s/talk_E_00.bmp", position = { -24, -72 } };
picture talkS = { path = "../graphics/%(name)s/talk_S_00.bmp", position = { -24, -72 } };

limb body;

anim walk = {
    E = { body(standE) };
    W = { body(standW) };
    S = { body(standS) };
    N = { body(standS) };
};

anim stand = {
    E = { body(standE) };
    W = { body(standW) };
    S = { body(standS) };
    N = { body(standS) };
};

anim init = {
    E = { body(standE) };
    W = { body(standW) };
    S = { body(standS) };
    N = { body(standS) };
};

anim talkStart = {
    E = { body(talkE, talkE, standE, talkE, standE, standE) };
    W = { body(talkW, talkW, standW, talkW, standW, standW) };
    S = { body(talkS, talkS, standS, talkS, standS, standS) };
    N = { body(talkS, talkS, standS, talkS, standS, standS) };
};

anim talkStop = {
    E = { body(standE) };
    W = { body(standW) };
    S = { body(standS) };
    N = { body(standS) };
};
"""

# People who stand in the same room have to share that room's 31 local colours.
SHARED = [("dad", "mum")]

# The dance is the same in every direction; facing west mirrors it.
SCOST_DANCE = """
/* The finale dance: six poses from paintings/%(name)s_dance.png, %(w)dx%(h)d. */
picture dance = { glob = "../graphics/%(name)s/dance_??.bmp", position = { -%(hw)d, -%(h)d } };

anim dance @ 28 = {
    E = { body(%(steps)s) };
    W = { body(%(steps)s) };
    S = { body(%(steps)s) };
    N = { body(%(steps)s) };
};
""".replace("%(w)d", str(DANCE_W)).replace("%(h)d", str(DANCE_H)).replace("%(hw)d", str(DANCE_W // 2))

def steps(order):
    """Each pose is held for two animation ticks."""
    return ", ".join("dance%02d, dance%02d" % (i, i) for i in order)

DANCE_STEPS = {
    "brij":     steps([0, 1, 3, 2, 4, 5, 3, 4]),
    "mum":      steps([0, 1, 2, 3, 4, 5, 4, 3]),
    "dad":      steps([0, 1, 2, 3, 5, 4, 5, 3]),
    "johannes": steps([1, 2, 3, 4, 5, 0, 0, 4]),
}

GOON = {}          # Hollister's man's frames, filled in by build_johannes

GOON_SCOST = """/* BRIJ - Hollister's man, one of the Detroit gentlemen. Generated by
 * tools/art.py from paintings/goon_walk.png and goon_fight.png. He only
 * appears on the Fists path, in Johannes's colour slots (192-223). He is only
 * ever drawn from the side. */

palette([192-223]);
flags = FLIP;

picture walk = { glob = "../graphics/goon/walk_??.bmp", position = { -%(hw)d, -%(h)d } };

limb body;

anim walk = {
    E = { body(walk00, walk00, walk01, walk01, walk02, walk02, walk03, walk03) };
    W = { body(walk00, walk00, walk01, walk01, walk02, walk02, walk03, walk03) };
    S = { body(walk00, walk00, walk01, walk01, walk02, walk02, walk03, walk03) };
    N = { body(walk00, walk00, walk01, walk01, walk02, walk02, walk03, walk03) };
};
anim stand = { E = { body(walk04) }; W = { body(walk04) }; S = { body(walk04) }; N = { body(walk04) }; };
anim init = { E = { body(walk04) }; W = { body(walk04) }; S = { body(walk04) }; N = { body(walk04) }; };
anim talkStart = {
    E = { body(walk05, walk05, walk05, walk04, walk05, walk05, walk04, walk04) };
    W = { body(walk05, walk05, walk05, walk04, walk05, walk05, walk04, walk04) };
    S = { body(walk05, walk05, walk05, walk04, walk05, walk05, walk04, walk04) };
    N = { body(walk05, walk05, walk05, walk04, walk05, walk05, walk04, walk04) };
};
anim talkStop = { E = { body(walk04) }; W = { body(walk04) }; S = { body(walk04) }; N = { body(walk04) }; };
""".replace("%(hw)d", str(DANCE_W // 2)).replace("%(h)d", str(DANCE_H))

# People in CAST who also walk about: paintings/<name>_walk.png is one row of
# six figures. The first four are a walk seen from the side, facing right; the
# fifth stands still and sets the size; the sixth is seen from behind.
WALKS = ("foreman", "hollister", "dad", "mum", "nani", "tan", "maeve", "clerk")
BUSY = ("foreman",)        # these also stand with their back to the room, busy at a bench

SCOST_WALK_PICTURES = """picture walk = { glob = "../graphics/%(name)s/walk_??.bmp", position = { -24, -72 } };
picture rear = { path = "../graphics/%(name)s/back_00.bmp", position = { -24, -72 } };

limb body;
"""

SCOST_WALK_ANIM = """anim walk = {
    E = { body(walk00, walk00, walk01, walk01, walk02, walk02, walk03, walk03) };
    W = { body(walk00, walk00, walk01, walk01, walk02, walk02, walk03, walk03) };
    S = { body(standS) };
    N = { body(rear) };
};
"""

SCOST_BUSY_ANIM = """
/* seen from behind, busy with something on a bench */
anim busy @ 6 = { E = { body(rear) }; W = { body(rear) }; S = { body(rear) }; N = { body(rear) }; };
"""

def walk_frames(name, height=None):
    height = height or CAST[name][0]
    rows = decode(os.path.join(P, name + "_walk.png"))
    blobs = find_blobs(rows, 6)
    assert len(blobs) == 6, "%s walk sheet: expected 6 figures, got %d" % (name, len(blobs))
    feet = max(b[0][3] for b in blobs)
    stand = blobs[4][0]
    scale = height / (stand[3] - stand[1])
    frames = {}
    for i, (box, mask) in enumerate(blobs[:4]):
        box = (box[0], box[1], box[2], feet)
        frames["walk_%02d" % i] = shrink(rows, mask, box, scale, SPRITE_W, SPRITE_H, anchor="torso")
    box, mask = blobs[5]
    frames["back_00"] = shrink(rows, mask, (box[0], box[1], box[2], feet), scale, SPRITE_W, SPRITE_H)
    return frames

# People who move their hands while they talk. paintings/<name>_talk.png is one
# row of six figures seen from the side facing right, and <name>_talkS.png the
# same seen from the front; either may be missing. On each, the first figure
# stands still and sets the size; the other five are talking gestures (open
# hand, pointing, a shrug, hand on chest, hands on hips). Each gesture gets the
# face of the standing and talking pictures, so the mouth opens and shuts as
# before and the face never changes: <prefix>_(2k) mouth open, <prefix>_(2k+1)
# shut, for gesture k. Side gestures are gest_NN, front ones gesf_NN.
TALKS = ("maeve", "dad", "mum", "hollister", "nani", "foreman", "clerk", "tan")
GESTURE_ORDER = {"foreman": (0, 2, 1, 3)}     # his hands-on-hips figure dropped the clipboard

def talk_sheets(name):
    return [(suffix, prefix) for suffix, prefix in (("_talk", "gest"), ("_talkS", "gesf"))
            if os.path.exists(os.path.join(P, name + suffix + ".png"))]

def talk_frames(name, height=None):
    """Frames from the talk sheets. The sheet's first figure also becomes the
    standing picture for that direction, and the talking picture is that figure
    with the open mouth of the first gesture, so standing, talking and gesturing
    are all drawn alike and nothing jumps when somebody starts to speak."""
    height = height or CAST[name][0]
    frames = {}
    for suffix, prefix in talk_sheets(name):
        rows = decode(os.path.join(P, name + suffix + ".png"))
        blobs = find_blobs(rows, 6)
        assert len(blobs) == 6, "%s%s: expected 6 figures, got %d" % (name, suffix, len(blobs))
        feet = max(bx[0][3] for bx in blobs)
        base = blobs[0][0]
        scale = height / (base[3] - base[1])
        head = max(10, height * 18 // 100)
        figs = [shrink(rows, mask, (box[0], box[1], box[2], feet), scale, SPRITE_W, SPRITE_H)
                for box, mask in blobs]
        stand = figs[0]
        talk = graft_head(stand, figs[1], rows=head)
        d = "E" if prefix == "gest" else "S"
        frames["stand_" + d] = stand
        frames["talk_%s_00" % d] = talk
        for k, g in enumerate(figs[1:]):
            frames["%s_%02d" % (prefix, 2 * k)] = g
            frames["%s_%02d" % (prefix, 2 * k + 1)] = graft_head(g, stand, rows=head)
    return frames

def hero_gestures(name, height, stand, talk, rows):
    """Talking gestures for Brij, Cyrus and Johannes from paintings/<name>_talk.png
    (laid out like the others). Their own standing and talking pictures are kept,
    and every gesture wears their own face from those, so they look exactly as
    before: gest_(2k) mouth open, gest_(2k+1) shut."""
    sheet = os.path.join(P, name + "_talk.png")
    if not os.path.exists(sheet):
        return {}
    rows_ = decode(sheet)
    blobs = find_blobs(rows_, 6)
    assert len(blobs) == 6, "%s_talk: expected 6 figures, got %d" % (name, len(blobs))
    feet = max(bx[0][3] for bx in blobs)
    base = blobs[0][0]
    scale = height / (base[3] - base[1])
    frames = {}
    for k, (box, mask) in enumerate(blobs[1:]):
        g = shrink(rows_, mask, (box[0], box[1], box[2], feet), scale, SPRITE_W, SPRITE_H)
        frames["gest_%02d" % (2 * k)] = graft_head(g, talk, rows=rows)
        frames["gest_%02d" % (2 * k + 1)] = graft_head(g, stand, rows=rows)
    return frames

# A long talking loop: the mouth flaps with the arms down, then each gesture is
# held for a while with the mouth still going, then back to the arms down.
def talk_loop(side, talk, prefix, order=(0, 2, 1, 4, 3)):
    seq = []
    flap = [talk, talk, side, talk, side, side]
    for k in order:
        o, c = "%s%02d" % (prefix, 2 * k), "%s%02d" % (prefix, 2 * k + 1)
        seq += flap + [o, o, c, o, c, o, o, c, c, o, c, c]
    return ", ".join(seq)

def talk_anim(name, text):
    """Add the gesture pictures and swap the plain mouth-flap talkStart for the
    long loop with gestures, in whichever directions have them."""
    have = [p for _, p in talk_sheets(name)]
    pics = "".join('picture %s = { glob = "../graphics/%s/%s_??.bmp", position = { -24, -72 } };\n'
                   % (p, name, p) for p in have)
    a = text.index("limb body;")
    text = text[:a] + pics + "\n" + text[a:]
    flapS = "talkS, talkS, standS, talkS, standS, standS"
    order = GESTURE_ORDER.get(name, (0, 2, 1, 4, 3))
    side = lambda st, tk: talk_loop(st, tk, "gest", order) if "gest" in have else "%s, %s, %s, %s, %s, %s" % (tk, tk, st, tk, st, st)
    front = talk_loop("standS", "talkS", "gesf", order) if "gesf" in have else flapS
    new = ("anim talkStart = {\n    E = { body(%s) };\n    W = { body(%s) };\n"
           "    S = { body(%s) };\n    N = { body(%s) };\n};\n\n") % (
           side("standE", "talkE"), side("standW", "talkW"), front, front)
    a = text.index("anim talkStart")
    b = text.index("anim talkStop")
    return text[:a] + new + text[b:]

def npc_frames(name):
    height, faces_left = CAST[name]
    rows = decode(os.path.join(P, name + "_sheet.png"))
    grid, mask = find_figures(rows)
    assert [len(r) for r in grid] == [4], "%s sheet: expected 1 row of 4, got %s" % (name, [len(r) for r in grid])
    g = grid[0]
    scale = height / (g[2][3] - g[2][1])
    head = max(12, height * 23 // 100)
    side = shrink(rows, mask, g[0], scale, SPRITE_W, SPRITE_H, flip=faces_left)
    side_talk = shrink(rows, mask, g[1], scale, SPRITE_W, SPRITE_H, flip=faces_left)
    front = shrink(rows, mask, g[2], scale, SPRITE_W, SPRITE_H)
    front_talk = shrink(rows, mask, g[3], scale, SPRITE_W, SPRITE_H)
    frames = {
        "stand_E": side,
        "stand_S": front,
        "talk_E_00": graft_head(side, side_talk, rows=head),
        "talk_S_00": graft_head(front, front_talk, rows=head),
    }
    if name in DANCE:
        frames.update(dance_frames(name))
    if name in FIGHT:
        frames.update(fight_frames(name))
    if name in ACTS:
        frames.update(act_frames(name))
    if name == "hollister":
        frames.update(hollister_wet_frames())
    if name in WALKS:
        frames.update(walk_frames(name))
    if name in TALKS:
        frames.update(talk_frames(name))
    return frames

def build_cast():
    """Costume frames for everyone in CAST. Returns {name: (bmp palette, {frame: Canvas})}."""
    groups = [list(g) for g in SHARED]
    groups += [[n] for n in CAST if not any(n in g for g in groups)]
    out = {}
    for group in groups:
        frames = {}
        for name in group:
            for k, f in npc_frames(name).items():
                frames[name + "/" + k] = f
        pal, canvases = quantise_frames(frames)
        for name in group:
            mine = {k.split("/")[1]: cv for k, cv in canvases.items() if k.startswith(name + "/")}
            with open(os.path.join(ROOT, "costumes", name + ".scost"), "w") as f:
                text = SCOST % {"name": name}
                if name in WALKS:
                    a = text.index("limb body;")
                    b = text.index("anim stand")
                    text = (text[:a] + SCOST_WALK_PICTURES % {"name": name} + "\n"
                            + SCOST_WALK_ANIM + (SCOST_BUSY_ANIM if name in BUSY else "") + "\n" + text[b:])
                if name in TALKS:
                    text = talk_anim(name, text)
                f.write(text)
                if name in DANCE:
                    f.write(SCOST_DANCE % {"name": name, "steps": DANCE_STEPS[name]})
                if name in FIGHT:
                    f.write(fight_scost(name) + "\n")
                if name == "clerk":
                    f.write(CLERK_ACT_SCOST)
                if name == "hollister":
                    f.write(HOLLISTER_WET_SCOST)
            out[name] = (write_costume_frames(name, pal, mine), mine)
    return out

ICON_W, ICON_H = 40, 24
ICON_SHEETS = (
    ("icons_sheet.png", [3], ("telegram", "wire", "log")),
    ("icons2_sheet.png", [3, 3, 3], ("bundle", "notebook", "letter", "photo", "key", "coil",
                                     "pencil", "tube", "song")),
)

def build_icons():
    frames = {}
    for sheet, shape, names in ICON_SHEETS:
        rows = decode(os.path.join(P, sheet))
        grid, mask = find_figures(rows)
        assert [len(r) for r in grid] == shape, "%s: expected %s, got %s" % (sheet, shape, [len(r) for r in grid])
        boxes = [b for line in grid for b in line]
        for name, box in zip(names, boxes):
            bw, bh = box[2] - box[0], box[3] - box[1]
            scale = min((ICON_W - 6) / bw, (ICON_H - 5) / bh)
            f = shrink(rows, mask, box, scale, ICON_W, ICON_H, anchor="centre")
            pad = (ICON_H - int(bh * scale)) // 2          # centre vertically
            frames[name] = f[pad:] + [[None] * ICON_W for _ in range(pad)]
    # Mum's field book is Dad's notebook with a green cover
    frames["fieldbook"] = [[p and (p[1] * 7 // 10, min(255, p[0] * 9 // 10), p[2] * 9 // 10) for p in line]
                           for line in frames["notebook"]]
    return quantise_frames(frames, 31)

# --------------------------------------------------------------------------
# Rooms
# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
# Moving water and fire, by colour cycling: the oldest trick in the book.
# A few of the room's colours are set aside in short runs. The engine rotates
# the colours of each run round and round, so every pixel painted in a run
# changes colour in turn, and nothing has to be redrawn.
#
#   water: scattered dashes on the water that light up one after another
#          (each run is the water's own colour, with one bright entry)
#   fire:  the flames repainted in bands of a run of fire colours, which
#          then climb as the run rotates
#
# A room asks for it with  shimmer=[dict(kind=..., box=(x0, y0, x1, y1), ...)].
# The cycle lines for the room's script are written to
# graphics/rooms/<room>_cycles.sch, which the room includes.
# --------------------------------------------------------------------------
STILL = [ROOM_LAST - ROOM_FIRST + 1]     # how many of the current room's colours do not cycle

def is_water(p):
    r, g, b = p
    return b > r + 12 and g + b > 2.3 * r and r + g + b > 60

def is_any(p):
    return True

def is_flame(p):
    r, g, b = p
    return r > 170 and g > 70 and r > g + 25 and g > b + 20

def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))

def shimmer_size(specs):
    n = 0
    for sp in specs:
        n += sp.get("runs", 3) * sp.get("n", 6) if sp["kind"] == "water" else 2 * 6
    return n

def add_shimmer(name, cv, pal, specs):
    slot = ROOM_FIRST + STILL[0]
    lines = ["// Colour cycles for this room. Generated by tools/art.py; see the note there."]
    k = 0
    for sp in specs:
        x0, y0, x1, y1 = sp["box"]
        if sp["kind"] == "water":
            n, runs = sp.get("n", 6), sp.get("runs", 3)
            test = sp.get("test", is_water)
            tint = sp.get("tint", (215, 245, 255))
            count = {}
            for y in range(y0, y1):
                for x in range(x0, x1):
                    i = cv.d[y][x]
                    if ROOM_FIRST <= i < ROOM_FIRST + STILL[0] and test(pal[i]):
                        count[i] = count.get(i, 0) + 1
            for base in sorted(count, key=lambda i: -count[i])[:runs]:
                c = pal[base]
                for j in range(n):
                    pal[slot + j] = c
                pal[slot] = mix(c, tint, sp.get("bright", 0.6))
                pal[slot + 1] = mix(c, tint, sp.get("bright", 0.6) / 2)
                for y in range(y0, y1):
                    for x in range(x0, x1):
                        if cv.d[y][x] == base:
                            h = ((x + 2 * y) // 3 * 7919 + y * 104729) * 2654435761 % 4294967296 >> 8
                            if h % 100 < sp.get("density", 16):
                                cv.d[y][x] = slot + (h // 100) % n
                lines.append("cycle shimmer%d = { %d, 0, %d, %d };" % (k, sp.get("delay", 9), slot, slot + n - 1))
                slot += n
                k += 1
        else:
            ramps = ([(255, 240, 160), (255, 214, 110), (255, 180, 70), (250, 150, 50), (255, 180, 70), (255, 214, 110)],
                     [(244, 140, 44), (226, 110, 32), (200, 84, 24), (170, 62, 20), (200, 84, 24), (226, 110, 32)])
            for ramp in ramps:
                for j, c in enumerate(ramp):
                    pal[slot + j] = c
                lines.append("cycle shimmer%d = { %d, 0, %d, %d };" % (k, sp.get("delay", 6), slot, slot + 5))
                slot += 6
                k += 1
            for y in range(y0, y1):
                for x in range(x0, x1):
                    c = pal[cv.d[y][x]]
                    if cv.d[y][x] < ROOM_FIRST + STILL[0] and is_flame(c):
                        hot = c[1] > 150
                        wob = ((x // 2 * 31 + y // 3 * 17) * 2654435761 % 4294967296 >> 10) % 3
                        cv.d[y][x] = slot - (12 if hot else 6) + ((y + wob) // 2) % 6
    with open(os.path.join(G, "rooms", name + "_cycles.sch"), "w") as f:
        f.write("\n".join(lines) + "\n")

def import_room(name, painting, fixed, post=None, shimmer=(), wide=1, extra=None):
    rows = center_crop(decode(os.path.join(P, painting)), ROOM_W, ROOM_H)
    small = resample(rows, ROOM_W, ROOM_H)
    STILL[0] = ROOM_LAST - ROOM_FIRST + 1 - shimmer_size(shimmer)
    roompal = median_cut([p for r in small for p in r] + (extra() if extra else []), STILL[0])
    idx = dither(small, roompal)
    pal = list(fixed)
    for i, c in enumerate(roompal):
        pal[ROOM_FIRST + i] = c
    # a wide room is the same picture over and over, every other one mirrored,
    # so that the joins match and it can scroll without end
    cv = Canvas(ROOM_W * wide, ROOM_H, 0)
    for y in range(ROOM_H):
        for x in range(ROOM_W * wide):
            xx = x % ROOM_W
            if (x // ROOM_W) % 2:
                xx = ROOM_W - 1 - xx
            cv.d[y][x] = ROOM_FIRST + idx[y][xx]
    if post:
        post(cv, pal)
    if shimmer:
        add_shimmer(name, cv, pal, shimmer)
    write_bmp8(os.path.join(G, "rooms", name + ".bmp"), cv, pal)
    return cv, pal

def room_colour(pal, rgb):
    """Index of the room colour closest to rgb (never one that cycles)."""
    return ROOM_FIRST + nearest(pal[ROOM_FIRST:ROOM_FIRST + STILL[0]], rgb, {})

def centred(cv, y, text, colour, scale=1):
    cv.text((cv.w - cv.text_width(text, scale)) // 2, y, text, colour, scale)

def label(text, pal, fg=(250, 240, 215), edge=(40, 28, 20)):
    """A line of outlined text in the game font, as a canvas in room colours."""
    c = pixfont.text_canvas(text, True)
    a, b = room_colour(pal, fg), room_colour(pal, edge)
    for row in c.d:
        for x, v in enumerate(row):
            row[x] = a if v == 1 else b if v == 2 else 0
    return c

def post_title(cv, pal):
    centred(cv, 134, "CLICK TO BEGIN", room_colour(pal, (150, 175, 205)))

def post_endcard(cv, pal):
    centred(cv, 134, "CLICK TO CONTINUE", room_colour(pal, (250, 235, 200)))

def obj_workshop(cv, pal, out):
    """Things in the workshop that can be taken."""
    paper = room_colour(pal, (176, 160, 128))
    shade = room_colour(pal, (120, 104, 84))
    ink = room_colour(pal, (60, 48, 44))
    c = Canvas(16, 8, 0)           # the telegram on the bench; 0 shows the room through
    c.fill(3, 3, 10, 4, paper)
    c.hline(3, 6, 10, shade)
    c.hline(5, 4, 6, ink)
    write_bmp8(os.path.join(out, "telegram.bmp"), c, pal)
    c = Canvas(24, 16, 0)          # bare wall where the photograph hung (object at 200,32)
    for y in range(16):
        for x in range(24):
            c.d[y][x] = cv.d[32 + y][176 + x]      # copy plain wall from just left of the frame
    write_bmp8(os.path.join(out, "nophoto.bmp"), c, pal)

# Travel map. name: (label, pin x, pin y, object x, object y, object w, label side)
# Object rectangles may overlap only where neither has anything drawn.
MAP_PLACES = {
    "home":       ("HOME",         44,  50,   8,  40, 48, "left"),
    "detroit":    ("DETROIT",      78,  41,  48,  28, 56, "above"),
    "washington": ("WASHINGTON",   85,  47,  80,  44, 88, "right"),
    "yucatan":    ("YUCAT\u00c1N",      72,  62,   8,  56, 72, "left"),
    "ireland":    ("IRELAND",     146,  32, 144,  26, 64, "right"),
    "jaipur":     ("JAIPUR",      220,  60, 216,  54, 56, "right"),
    "singapore":  ("SINGAPORE",   248,  80, 240,  74, 80, "right"),
    "newzealand": ("NEW ZEALAND", 303, 120, 216, 114, 96, "left"),
}

def obj_map(cv, pal, out):
    """One image per destination: a red pin and its name, shown once known."""
    red = 5                 # the interface red, so pins match the route line
    dark = room_colour(pal, (60, 20, 16))
    for name, (text, px, py, ox, oy, ow, side) in MAP_PLACES.items():
        c = Canvas(ow, 16, 0)
        lx, ly = px - ox, py - oy
        c.fill(lx - 2, ly - 2, 5, 5, dark)
        c.fill(lx - 1, ly - 1, 3, 3, red)
        t = label(text, pal)
        if side == "above":
            c.blit(t, max(0, lx - t.w // 2), 0, transparent=0)
        elif side == "left":
            c.blit(t, max(0, lx - 4 - t.w), max(0, ly - 5), transparent=0)
        else:
            c.blit(t, lx + 4, max(0, ly - 5), transparent=0)
        write_bmp8(os.path.join(out, name + ".bmp"), c, pal)

def post_map(cv, pal):
    t = label("WHERE TO?", pal)
    cv.blit(t, 8, 128, transparent=0)

# The Merida office. Dad's pigeonhole, the fan, and the forms it scatters.
MERIDA_HOLE = (160, 44, 7, 7)           # Dad's pigeonhole: x, y, w, h
MERIDA_FAN = (120, 0, 80, 24)           # the fan's rectangle; the hub is at (159, 15)
MERIDA_PAPERS = (96, 24, 136, 120)      # where the forms fly

def post_merida(cv, pal):
    """Dad's pigeonhole is the one stuffed so full that it spills over the lip."""
    x, y, w, h = MERIDA_HOLE
    lum = lambda i: sum(pal[i])
    cell = sorted((cv.d[yy][xx] for yy in range(y, y + h) for xx in range(x, x + w)), key=lum)
    paper, shade = cell[-3], cell[len(cell) // 2]
    cv.hline(x + 1, y + h, w - 3, paper)
    cv.hline(x + 2, y + h + 1, 2, paper)
    cv.px(x + 4, y + h + 1, shade)

def obj_merida(cv, pal, out):
    import math, random
    # --- the empty pigeonhole, once the mail is gone
    x, y, w, h = MERIDA_HOLE
    dark, back = room_colour(pal, (40, 26, 20)), room_colour(pal, (66, 44, 30))
    c = Canvas(8, 16, 0)
    for yy in range(16):
        for xx in range(8):
            c.d[yy][xx] = cv.d[40 + yy][160 + xx]
    for yy in range(y, y + h + 2):
        for xx in range(x, x + w):
            c.px(xx - 160, yy - 40, back if (yy >= y + h - 2 and yy < y + h) else dark)
    c.hline(0, y + h - 40, 8, cv.d[y + h][168] )     # the shelf lip again
    c.hline(0, y + h + 1 - 40, 8, cv.d[y + h + 1][168])
    write_bmp8(os.path.join(out, "hole.bmp"), c, pal)

    # --- the fan, repainted at three angles (it has four blades, so a quarter turn repeats)
    fx, fy, fw, fh = MERIDA_FAN
    cx, cy, R, squash = 159, 14, 30, 0.34
    plain = Canvas(fw, fh, 0)
    for yy in range(fh):                 # the ceiling behind it: carry the rows across from the left
        for xx in range(fw):
            # (taken from the left of the fan at its left end and from the right at its right end)
            right = (xx * 16 // fw) > ((xx * 7 + yy * 3) % 16)
            plain.d[yy][xx] = cv.d[fy + yy][(200 if right else 104) + (xx % 14)]
    lit, mid, low, iron, brass = (room_colour(pal, c) for c in
        ((168, 96, 48), (128, 68, 36), (84, 44, 28), (36, 24, 20), (190, 130, 60)))
    def fan(theta, blur=0):
        c = Canvas(fw, fh, 0)
        c.blit(plain, 0, 0)
        for yy in range(fh):
            for xx in range(fw):
                u = xx + fx - cx
                v = (yy + fy - cy) / squash
                r = math.hypot(u, v)
                if blur:                 # spinning fast: a see-through disc
                    if 5 <= r <= R and (xx + yy + blur) % 2 == 0:
                        c.d[yy][xx] = mid if r > R - 4 or (xx + 2 * yy + blur) % 6 else low
                    continue
                for k in range(4):
                    a = theta + k * math.pi / 2
                    along = u * math.cos(a) + v * math.sin(a)
                    across = -u * math.sin(a) + v * math.cos(a)
                    half = 3.0 + (along - 5) / (R - 5) * 6.0
                    if 5 <= along <= R and abs(across) <= half and (along < R - 2 or abs(across) < half - 2):
                        near = math.sin(a) > 0.3                 # the blades towards us catch the light
                        edge = across > half - 2.4
                        c.d[yy][xx] = lit if (near and not edge) else low if edge and not near else mid
        c.vline(cx - fx, 0, cy - fy - 2, iron)                   # the rod
        c.disc(cx - fx, cy - fy, 2, iron)
        c.px(cx - fx, cy - fy, brass)
        c.px(cx - fx - 1, cy - fy - 1, brass)
        c.vline(cx - fx, cy - fy + 3, fh - (cy - fy) - 3, brass) # the top of the pull chain
        return c
    for i in range(3):
        write_bmp8(os.path.join(out, "fan%d.bmp" % (i + 1)), fan(i * math.pi / 6 + 0.2), pal)
    write_bmp8(os.path.join(out, "fan4.bmp"), fan(0, 1), pal)
    write_bmp8(os.path.join(out, "fan5.bmp"), fan(0, 2), pal)

    # --- telegraph forms in the air: six frames of a whirl, then where they land
    px, py, pw, ph = MERIDA_PAPERS
    paper, light, shade = (room_colour(pal, c) for c in ((204, 190, 154), (226, 214, 182), (150, 132, 102)))
    rnd = random.Random(1936)
    sheets = [dict(x=rnd.uniform(20, pw - 24), y=rnd.uniform(14, 60), ax=rnd.uniform(8, 22), ay=rnd.uniform(5, 14),
                   ph=rnd.uniform(0, 6.28), sp=rnd.choice((1, 1, 2))) for _ in range(22)]
    def sheet(c, x, y, shape):
        w, h = ((5, 3), (4, 4), (6, 2), (3, 5))[shape % 4]
        for yy in range(h):
            for xx in range(w):
                c.px(int(x) + xx, int(y) + yy, light if (xx + yy) % 3 == 0 else paper)
        c.hline(int(x), int(y) + h - 1, w, shade)
    for f in range(6):
        c = Canvas(pw, ph, 0)
        t = f / 6 * 2 * math.pi
        for i, sh in enumerate(sheets):
            sheet(c, sh["x"] + sh["ax"] * math.cos(t * sh["sp"] + sh["ph"]),
                     sh["y"] + sh["ay"] * math.sin(t * sh["sp"] + sh["ph"]), i + f * sh["sp"])
        write_bmp8(os.path.join(out, "papers%d.bmp" % (f + 1)), c, pal)
    c = Canvas(pw, ph, 0)                # landed: on the floor in front of the counter, and one on the lamp
    for i in range(16):
        sheet(c, rnd.uniform(4, pw - 12), rnd.uniform(90, ph - 8), 2 if i % 3 else 0)
    sheet(c, 150 - px, 60 - py, 2)
    sheet(c, 112 - px, 79 - py, 0)
    sheet(c, 205 - px, 78 - py, 2)
    write_bmp8(os.path.join(out, "papers7.bmp"), c, pal)

# --------------------------------------------------------------------------
# Detroit: the hand truck rolls away. The painting has the truck in it;
# paintings/factory_notruck.png is the same painting with the truck taken out
# (a reference edit). The room's picture is still made from the first, colour
# for colour, so nothing else changes. Where the two differ is the truck: those
# pixels are lifted off into an object (graphics/factory/truckNN.bmp, one
# picture for each place along its run to the yard door) and the wall behind
# is filled in from the second painting.
# --------------------------------------------------------------------------
TRUCK_BOX = (204, 64, 252, 106)       # where to look for it, in room pixels
TRUCK_OBJ = (16, 64, 240, 48)         # the object: x, y, w, h
TRUCK_STEPS = 30
TRUCK = {}
VAULT = {}

def post_factory(cv, pal):
    x0, y0, x1, y1 = TRUCK_BOX
    a = resample(center_crop(decode(os.path.join(P, "factory.png")), ROOM_W, ROOM_H), ROOM_W, ROOM_H)
    b = resample(center_crop(decode(os.path.join(P, "factory_notruck.png")), ROOM_W, ROOM_H), ROOM_W, ROOM_H)
    def far(x, y):
        p, q = a[y][x], b[y][x]
        return abs(p[0] - q[0]) + abs(p[1] - q[1]) + abs(p[2] - q[2]) > 18
    # (the edit also redrew the edge of the nearest crate, low on the right:
    # that is not truck, and stays as it was painted)
    mask = [[x0 <= x < x1 and y0 <= y < y1 and not (x >= 241 and y >= 76) and far(x, y)
             for x in range(ROOM_W)] for y in range(ROOM_H)]
    for _ in range(2):                  # close pinholes inside it
        for y in range(y0 + 1, y1 - 1):
            for x in range(x0 + 1, x1 - 1):
                if not mask[y][x]:
                    n = mask[y][x - 1] + mask[y][x + 1] + mask[y - 1][x] + mask[y + 1][x]
                    if n >= 3:
                        mask[y][x] = True
    for _ in range(1):                  # and drop specks outside it
        for y in range(y0 + 1, y1 - 1):
            for x in range(x0 + 1, x1 - 1):
                if mask[y][x]:
                    n = mask[y][x - 1] + mask[y][x + 1] + mask[y - 1][x] + mask[y + 1][x]
                    if n == 0:
                        mask[y][x] = False
    # the wall behind, in this room's own colours
    comp = [list(r) for r in a]
    for y in range(y0, y1):
        for x in range(x0, x1):
            comp[y][x] = b[y][x]
    roompal = pal[ROOM_FIRST:ROOM_FIRST + STILL[0]]
    behind = dither(comp, roompal)
    truck = []
    for y in range(y0, y1):
        for x in range(x0, x1):
            if mask[y][x]:
                truck.append((x, y, cv.d[y][x]))
                cv.d[y][x] = ROOM_FIRST + behind[y][x]
    TRUCK["pixels"] = truck

# The strongroom standing open. paintings/factory_open.png is the same
# painting with the door swung back (a reference edit). Only the arch and the
# door leaf are taken from it, as an object, in the room's own colours; where
# the edit left the wall as it was, the object is clear and the first painting
# shows through.
VAULT_OBJ = (152, 40, 56, 64)         # the object: x, y, w, h

def obj_factory(cv, pal, out):
    ox, oy, ow, oh = TRUCK_OBJ
    for k in range(TRUCK_STEPS):
        c = Canvas(ow, oh, 0)
        # eight pixels a step toward the door, and a little down the slope
        for x, y, v in TRUCK["pixels"]:
            c.px(x - ox - 8 * k, y - oy + k // 6, v)
        write_bmp8(os.path.join(out, "truck%02d.bmp" % (k + 1)), c, pal)
    ox, oy, ow, oh = VAULT_OBJ
    a, b = small("factory.png"), small("factory_open.png")
    comp = [list(r) for r in a]
    for y in range(oy, oy + oh):
        for x in range(ox, ox + ow):
            comp[y][x] = b[y][x]
    idx = dither(comp, pal[ROOM_FIRST:ROOM_FIRST + STILL[0]])
    def far(x, y):
        p, q = a[y][x], b[y][x]
        return abs(p[0] - q[0]) + abs(p[1] - q[1]) + abs(p[2] - q[2]) > 24
    mask = [[far(ox + x, oy + y) for x in range(ow)] for y in range(oh)]
    for _ in range(3):                  # close pinholes inside it
        for y in range(1, oh - 1):
            for x in range(1, ow - 1):
                if not mask[y][x] and mask[y][x - 1] + mask[y][x + 1] + mask[y - 1][x] + mask[y + 1][x] >= 3:
                    mask[y][x] = True
    for y in range(1, oh - 1):          # and drop specks outside it
        for x in range(1, ow - 1):
            if mask[y][x] and mask[y][x - 1] + mask[y][x + 1] + mask[y - 1][x] + mask[y + 1][x] == 0:
                mask[y][x] = False
    c = Canvas(ow, oh, 0)
    for y in range(oh):
        for x in range(ow):
            if mask[y][x]:
                c.px(x, y, ROOM_FIRST + idx[oy + y][ox + x])
    write_bmp8(os.path.join(out, "vault.bmp"), c, pal)
    VAULT["mask"] = mask

# --------------------------------------------------------------------------
# The pub: the arm-wrestle. paintings/arm_wrestle.png is one row of five
# pictures of Brij and Maeve together (even; he is winning; she is winning;
# he has lost; he has won). For the contest the two actors are taken out of
# the room and this object is shown instead, at the left-hand end of the bar:
# Brij stands in front of it and Maeve behind, so whatever of the picture
# falls where the bar is (the room's mask) is left out. Every pixel is given
# the nearest of the two people's own costume colours, so they look exactly
# as they do when they are actors.
# --------------------------------------------------------------------------
ARM_OBJ = (72, 32, 80, 80)            # the object: x, y, w, h
ARM_FEET = 106                        # Brij's feet stand on this line
ARM_HEIGHT = 62                       # how tall the pair is drawn (Brij is leaning)

def obj_pub(cv, pal, out):
    ox, oy, ow, oh = ARM_OBJ
    rows = decode(os.path.join(P, "arm_wrestle.png"))
    blobs = find_blobs(rows, 5)
    assert len(blobs) == 5, "arm wrestle sheet: expected 5 pairs, got %d" % len(blobs)
    feet = max(b[0][3] for b in blobs)
    last = blobs[4][0]
    scale = ARM_HEIGHT / (last[3] - last[1])
    colours = [(i, pal[i]) for i in list(range(NPC_BASE + 1, NPC_BASE + 32)) + list(range(EGO_BASE + 1, EGO_BASE + 32))]
    cache = {}
    def index(p):
        if p not in cache:
            cache[p] = min(colours, key=lambda c: (c[1][0] - p[0]) ** 2 + (c[1][1] - p[1]) ** 2 + (c[1][2] - p[2]) ** 2)[0]
        return cache[p]
    bars = ROOMS["pub"]["mask"]
    for k, (box, mask) in enumerate(blobs):
        f = shrink(rows, mask, (box[0], box[1], box[2], feet), scale, ow, 72)
        c = Canvas(ow, oh, 0)
        top = ARM_FEET - 72 - oy
        for y, line in enumerate(f):
            for x, p in enumerate(line):
                if p is None:
                    continue
                rx, ry = ox + x, oy + top + y
                if any(x0 <= rx < x1 and y0 <= ry < y1 for x0, y0, x1, y1 in bars):
                    continue                 # behind the bar
                c.px(x, top + y, index(tuple(p[:3])))
        write_bmp8(os.path.join(out, "arm%d.bmp" % (k + 1)), c, pal)

# --------------------------------------------------------------------------
# The cenote: the hug. paintings/hug.png is one row of three pictures (Brij
# and Mum in each other's arms; Dad round the pair of them; the three a step
# apart, Mum holding Brij at arm's length). As with the arm-wrestle, the
# actors are taken out of the room and this object is shown instead, and
# every pixel is given the nearest of their own costume colours. Brij is at
# the left of every picture, so each is placed by its left-hand edge and he
# does not jump from one to the next.
# --------------------------------------------------------------------------
HUG_OBJ = (136, 40, 64, 80)           # the object: x, y, w, h
HUG_FEET = 114                        # the line their feet stand on
HUG_LEFT = 146                        # Brij's back, in room pixels
HUG_HEIGHT = 67                       # Dad, standing up straight in the third picture

def obj_cenote(cv, pal, out):
    ox, oy, ow, oh = HUG_OBJ
    rows = decode(os.path.join(P, "hug.png"))
    blobs = find_blobs(rows, 3)
    assert len(blobs) == 3, "hug sheet: expected 3 groups, got %d" % len(blobs)
    feet = max(b[0][3] for b in blobs)
    last = blobs[2][0]
    scale = HUG_HEIGHT / (last[3] - last[1])
    colours = [(i, pal[i]) for i in list(range(NPC_BASE + 1, NPC_BASE + 32)) + list(range(EGO_BASE + 1, EGO_BASE + 32))]
    cache = {}
    def index(p):
        if p not in cache:
            cache[p] = min(colours, key=lambda c: (c[1][0] - p[0]) ** 2 + (c[1][1] - p[1]) ** 2 + (c[1][2] - p[2]) ** 2)[0]
        return cache[p]
    for k, (box, mask) in enumerate(blobs):
        middle = box[0] + (ow / 2 - (HUG_LEFT - ox)) / scale
        f = shrink(rows, mask, (box[0], box[1], box[2], feet), scale, ow, 72, anchor=middle)
        c = Canvas(ow, oh, 0)
        top = HUG_FEET - 72 - oy
        for y, line in enumerate(f):
            for x, p in enumerate(line):
                if p is not None:
                    c.px(x, top + y, index(tuple(p[:3])))
        write_bmp8(os.path.join(out, "hug%d.bmp" % (k + 1)), c, pal)

# --------------------------------------------------------------------------
# The Ferris wheel at the end of the pier. It was added to the two pier
# paintings by a reference edit (pier_wheel.png at night, pier_dawn_wheel.png
# at sunrise). Only the corner with the wheel in it is taken from the edited
# painting, in the room's own colours, so that everything else on the pier is
# still the first painting, pixel for pixel.
# --------------------------------------------------------------------------
def small(painting):
    return resample(center_crop(decode(os.path.join(P, painting)), ROOM_W, ROOM_H), ROOM_W, ROOM_H)

def patch_from(cv, pal, base, other, box):
    x0, y0, x1, y1 = box
    comp = [list(r) for r in small(base)]
    b = small(other)
    for y in range(y0, y1):
        for x in range(x0, x1):
            comp[y][x] = b[y][x]
    idx = dither(comp, pal[ROOM_FIRST:ROOM_FIRST + STILL[0]])
    for y in range(y0, y1):
        for x in range(x0, x1):
            cv.d[y][x] = ROOM_FIRST + idx[y][x]

def post_pier(cv, pal):
    patch_from(cv, pal, "pier_sign.png", "pier_wheel.png", (284, 42, 320, 100))

def post_party(cv, pal):
    patch_from(cv, pal, "pier_dawn.png", "pier_dawn_wheel.png", (268, 44, 320, 98))

# --------------------------------------------------------------------------
# The ride. Two rooms (night and sunrise), each a wide picture of the wheel
# with a close-up of the riders in their car as an object over the whole
# picture. The two share the room's colours, so the room's palette is cut
# from both paintings together.
# --------------------------------------------------------------------------
RIDES = {"wheel": "ride_night.png", "wheeldawn": "ride_dawn.png"}

def ride_extra(name):
    return lambda: [p for r in small(RIDES[name]) for p in r]

def obj_ride(name):
    def write(cv, pal, out):
        idx = dither(small(RIDES[name]), pal[ROOM_FIRST:ROOM_FIRST + STILL[0]])
        c = Canvas(ROOM_W, ROOM_H, 0)
        for y in range(ROOM_H):
            for x in range(ROOM_W):
                c.d[y][x] = ROOM_FIRST + idx[y][x]
        write_bmp8(os.path.join(out, "ride.bmp"), c, pal)
    return write

# The cockpit close-up at the start of the flight has Cyrus in it, on the path
# where he came along. On the others this patch of the second picture, the
# same cabin with only mail bags, covers him up.
SOLO_BOX = (56, 24, 152, 120)

def cockpit_extra():
    x0, y0, x1, y1 = SOLO_BOX
    return [p for r in small("cockpit_solo.png")[y0:y1] for p in r[x0:x1]]

def obj_cockpit(cv, pal, out):
    x0, y0, x1, y1 = SOLO_BOX
    comp = [list(r) for r in small("cockpit.png")]
    solo = small("cockpit_solo.png")
    for y in range(y0, y1):
        for x in range(x0, x1):
            comp[y][x] = solo[y][x]
    idx = dither(comp, pal[ROOM_FIRST:ROOM_FIRST + STILL[0]])
    c = Canvas(x1 - x0, y1 - y0, 0)
    for y in range(y0, y1):
        for x in range(x0, x1):
            c.d[y - y0][x - x0] = ROOM_FIRST + idx[y][x]
    write_bmp8(os.path.join(out, "solo.bmp"), c, pal)

def post_cairn(cv, pal):
    """The flat stone at the tent door, where Mum hid the biscuit tin."""
    top, side, dark = (room_colour(pal, c) for c in ((148, 150, 140), (104, 108, 100), (58, 64, 56)))
    for y, (x0, x1) in enumerate([(67, 76), (65, 78), (65, 79), (66, 78)]):
        for x in range(x0, x1 + 1):
            cv.px(x, 105 + y, top if y < 2 else side)
    for x in range(67, 78):
        cv.px(x, 109, dark)

def post_ending(cv, pal):
    # the wheel stands at the end of the pier in this picture too
    patch_from(cv, pal, "ending_five.png", "pier_dawn_wheel.png", (292, 44, 320, 98))
    t = label("CLICK TO PLAY AGAIN", pal)
    cv.blit(t, (cv.w - t.w) // 2, 132, transparent=0)

# name: painting, the local character if any, walk boxes, scale slots,
# an optional hook to paint on the room and one to write object images.
ROOMS = {
    "title":    dict(painting="title.png", post=post_title,
                     shimmer=[dict(kind="water", box=(0, 106, 320, 144))]),
    "endcard":  dict(painting="endcard_text.png", post=post_endcard),
    "map":      dict(painting="map.png", post=post_map, objects=obj_map),
    "ending":   dict(painting="ending_five.png", post=post_ending),
    "wheel":    dict(painting="wheel.png", extra=ride_extra("wheel"), objects=obj_ride("wheel"),
                     shimmer=[dict(kind="water", box=(0, 104, 320, 144))]),
    "wheeldawn": dict(painting="wheel_dawn.png", extra=ride_extra("wheeldawn"), objects=obj_ride("wheeldawn"),
                     shimmer=[dict(kind="water", box=(0, 96, 110, 144), test=is_any, tint=(255, 250, 215), bright=0.7)]),
    "party":    dict(painting="pier_dawn.png", npc="dad", guest="johannes", post=post_party,
                     shimmer=[dict(kind="water", box=(212, 96, 320, 110), test=is_any, tint=(255, 250, 215), bright=0.7)],
                     boxes=[
        {"name": "deck", "pts": [(40, 114), (304, 114), (304, 138), (40, 138)], "slot": 0},
    ], slots=[(175, 108, 255, 142)],
        stand=[("mum", 118, 130), ("brijE", 150, 128), ("npc", 184, 130), ("johannes", 244, 128), ("cyrus", 214, 132)]),
    "rail":     dict(painting="rail.png", npc="chasers", wide=3, extra=rail_extra, objects=obj_rail),
    "bike":     dict(painting="bike.png", npc="riders", wide=3, extra=bike_extra, objects=obj_bike),
    "flight":   dict(painting="flight.png", npc="flyers", ego="boat", wide=3, extra=flight_extra, objects=obj_flight,
                     shimmer=[dict(kind="water", box=(0, 118, 960, 144), runs=3)]),
    "cockpit":  dict(painting="cockpit.png", extra=cockpit_extra, objects=obj_cockpit),
    "ditch":    dict(painting="ditch.png",
                     shimmer=[dict(kind="water", box=(0, 76, 320, 144), runs=3)]),
    "seabed":   dict(painting="seabed.png",
                     shimmer=[dict(kind="water", box=(0, 0, 320, 144), density=6, delay=12)]),
    "office":   dict(painting="office.png", npc="hollister", boxes=[
        {"name": "floor", "pts": [(40, 118), (300, 118), (300, 140), (40, 140)]},
    ], stand=[("npcE", 150, 130)]),
    "workshop": dict(painting="workshop_night.png", objects=obj_workshop, boxes=[
        {"name": "back",  "pts": [(96, 110), (268, 110), (268, 120), (96, 120)]},
        {"name": "front", "pts": [(86, 120), (244, 120), (244, 140), (86, 140)]},
    ], stand=[("brij", 180, 128)]),
    "pier":     dict(painting="pier_sign.png", npc="johannes", post=post_pier,
                     shimmer=[dict(kind="water", box=(56, 76, 320, 93))], boxes=[
        {"name": "steps", "pts": [(14, 102), (36, 102), (40, 110), (14, 110)], "slot": 1},
        {"name": "deck",  "pts": [(14, 110), (218, 110), (218, 126), (50, 126)], "slot": 0},
        {"name": "front", "pts": [(96, 126), (310, 126), (310, 140), (96, 140)], "slot": 0},
    ], slots=[(175, 108, 255, 142), (120, 100, 178, 110)],
        stand=[("brijE", 170, 126), ("npc", 208, 124), ("cyrus", 132, 126)]),
    "merida":   dict(painting="merida.png", npc="clerk", post=post_merida, objects=obj_merida, mask=[(84, 79, 226, 108)], boxes=[
        {"name": "back",  "pts": [(72, 108), (262, 108), (262, 118), (72, 118)], "slot": 0},
        {"name": "front", "pts": [(96, 118), (262, 118), (262, 140), (96, 140)], "slot": 0},
    ], slots=[(200, 108, 255, 140)], stand=[("npc", 152, 102), ("brij", 150, 124), ("cyrus", 232, 126)]),
    "cenote":   dict(painting="cenote.png", npc="dad", objects=obj_cenote,
                     shimmer=[dict(kind="water", box=(58, 84, 300, 112), tint=(230, 255, 250))], boxes=[
        {"name": "ledge", "pts": [(52, 106), (226, 106), (226, 117), (52, 117)]},
    ], stand=[("npc", 214, 114), ("mum", 190, 113), ("brijE", 152, 115), ("cyrus", 96, 114)]),
    "pub":      dict(painting="pub.png", npc="maeve", objects=obj_pub, shimmer=[dict(kind="fire", box=(168, 48, 224, 100))], mask=[(108, 71, 200, 108)], boxes=[
        {"name": "back",  "pts": [(88, 108), (270, 108), (270, 118), (88, 118)]},
        {"name": "front", "pts": [(92, 118), (268, 118), (268, 140), (92, 140)]},
    ], stand=[("npc", 150, 100), ("brij", 152, 124), ("cyrus", 226, 124)]),
    "cairn":    dict(painting="cairn.png", post=post_cairn, boxes=[
        {"name": "grass", "pts": [(56, 104), (252, 104), (240, 122), (100, 122)], "slot": 0},
    ], slots=[(118, 104, 150, 122)], stand=[("brijE", 128, 108), ("cyrus", 214, 110)]),
    "study":    dict(painting="study.png", boxes=[
        {"name": "back",  "pts": [(86, 110), (242, 110), (242, 120), (86, 120)]},
        {"name": "front", "pts": [(86, 120), (262, 120), (262, 138), (86, 138)]},
    ], stand=[("brij", 150, 126), ("cyrus", 216, 128)]),
    "factory":  dict(painting="factory.png", npc="foreman", post=post_factory, objects=obj_factory, mask=[(254, 120, 320, 144)], boxes=[
        {"name": "back",  "pts": [(52, 102), (240, 102), (240, 112), (52, 112)], "slot": 0},
        {"name": "front", "pts": [(56, 112), (250, 112), (250, 138), (56, 138)], "slot": 0},
    ], slots=[(165, 100, 235, 138)], stand=[("npc", 172, 104), ("brij", 140, 118), ("cyrus", 80, 116)]),
    "cable":    dict(painting="cable.png", npc="tan", mask=[(104, 77, 202, 109)], boxes=[
        {"name": "back",  "pts": [(64, 110), (268, 110), (268, 118), (64, 118)]},
        {"name": "front", "pts": [(66, 118), (252, 118), (252, 138), (66, 138)]},
    ], stand=[("npc", 178, 102), ("brij", 150, 124), ("cyrus", 228, 124)]),
    "jantar":   dict(painting="jantar.png", npc="nani", boxes=[
        {"name": "back",  "pts": [(64, 98), (268, 98), (268, 110), (64, 110)], "slot": 0},
        {"name": "front", "pts": [(90, 110), (262, 110), (262, 136), (90, 136)], "slot": 0},
    ], slots=[(128, 98, 190, 136)], stand=[("npc", 120, 102), ("brijE", 96, 104), ("cyrus", 200, 108)]),
    "cove":     dict(painting="cove.png",
                     shimmer=[dict(kind="water", box=(96, 76, 262, 106))], boxes=[
        {"name": "back",  "pts": [(92, 106), (244, 106), (244, 112), (92, 112)], "slot": 0},
        {"name": "front", "pts": [(44, 112), (250, 112), (236, 126), (96, 126)], "slot": 0},
    ], slots=[(112, 104, 150, 126)], stand=[("brijE", 80, 118), ("cyrus", 130, 118)]),
    "cave":     dict(painting="cave.png", npc="hollister",
                     shimmer=[dict(kind="water", box=(16, 78, 280, 144), runs=4)], boxes=[
        {"name": "shelf", "pts": [(112, 112), (276, 112), (276, 124), (112, 124)]},
    ], stand=[("npc", 236, 120), ("brijE", 140, 120), ("cyrus", 118, 118)]),
}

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

def scale_at(room, x, y):
    """Actor scale (0..1) at a point, from the room's boxes and slots."""
    for b in room.get("boxes", []):
        xs = [p[0] for p in b["pts"]]; ys = [p[1] for p in b["pts"]]
        if min(xs) <= x <= max(xs) and min(ys) <= y <= max(ys):
            if "slot" in b:
                s1, y1, s2, y2 = room["slots"][b["slot"]]
                return max(1, min(255, s1 + (s2 - s1) * (y - y1) // max(1, y2 - y1))) / 255.0
            return b.get("scale", 255) / 255.0
    return 1.0

def debug_overlay(name, room, cv, pal, sprites):
    """Room at 4x with a labelled 16-pixel grid, walk boxes (green), hotspots
    (yellow) and walk-to points (red) read from the room script, and the cast
    standing at their walk-to points to judge scale."""
    c = Canvas(320, 144, 0)
    c.blit(cv, 0, 0)
    script = os.path.join(ROOT, name + ".scc")
    src = open(script).read() if os.path.exists(script) else ""
    for who, x, y in room.get("stand", []):
        sprite, base = sprites[who]
        paste_actor(c, sprite, base, x, y, scale_at(room, x, y))
    for x in range(0, 320, 16):
        for y in range(0, 144, 2):
            c.px(x, y, 4)
    for y in range(0, 144, 16):
        for x in range(0, 320, 2):
            c.px(x, y, 4)
    for b in room.get("boxes", []):
        pts = b["pts"]
        for i in range(4):
            (xa, ya), (xb, yb) = pts[i], pts[(i + 1) % 4]
            c.line(xa, ya, xb, yb, 7)
    for m in re.finditer(r"object\s+(\w+)\s*\{(.*?)(?:verb\s*\(|\})", src, re.S):
        props = dict((k, int(v)) for k, v in re.findall(r"\b(x|y|w|h|hs_x|hs_y)\s*=\s*(-?\d+)\s*;", m.group(2)))
        if "x" not in props:
            continue
        w, h = props.get("w", 16), props.get("h", 8)
        c.rect(props["x"], props["y"], w, h, 6)
        if "hs_x" in props:
            c.fill(props["x"] + props["hs_x"] - 1, props["y"] + props.get("hs_y", 0) - 1, 3, 3, 5)
    for x in range(0, 320, 32):
        c.text(x + 2, 2, str(x), 1)
    for y in range(16, 144, 16):
        c.text(2, y + 2, str(y), 1)
    write_png(os.path.join(ROOT, "debug_%s.png" % name), c, pal, scale=4)

def main():
    args = [a for a in sys.argv[1:] if a != "debug"]
    debug = "debug" in sys.argv[1:]
    only = set(args)
    for sub in ("rooms", "verbs", "inventory", "workshop", "map"):
        os.makedirs(os.path.join(G, sub), exist_ok=True)

    brij_pal, brij = build_brij()
    aug_pal, aug = build_cyrus()
    cast = build_cast()
    cast["johannes"] = build_johannes()
    cast["chasers"] = build_chasers()
    cast["riders"] = build_riders()
    cast["flyers"], cast["boat"] = build_flyers()
    icon_pal, icons = build_icons()

    fixed = base_palette()
    for i, c in enumerate(icon_pal):
        fixed[ICON_BASE + 1 + i] = c
    for i in range(1, 32):
        fixed[AUG_BASE + i] = aug_pal[i]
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

    for name, room in ROOMS.items():
        if only and name not in only:
            continue
        pal_in = list(fixed)
        npc = room.get("npc")
        if npc:
            for i in range(1, 32):
                pal_in[NPC_BASE + i] = cast[npc][0][i]
        if room.get("guest"):          # somebody drawn in the inventory's colours
            for i in range(1, 32):
                pal_in[ICON_BASE + i] = cast[room["guest"]][0][i]
        if room.get("ego"):            # Brij is inside something, in his own slots
            for i in range(1, 32):
                pal_in[EGO_BASE + i] = cast[room["ego"]][0][i]
        cv, pal = import_room(name, room["painting"], pal_in, room.get("post"), room.get("shimmer", ()),
                              room.get("wide", 1), room.get("extra"))
        if "objects" in room:
            out = os.path.join(G, name)
            os.makedirs(out, exist_ok=True)
            room["objects"](cv, pal, out)
        if "boxes" in room:
            m = Canvas(ROOM_W, ROOM_H, 0)        # things actors can stand behind (counters, desks)
            for x0, y0, x1, y1 in room.get("mask", []):
                m.fill(x0, y0, x1 - x0, y1 - y0, 1)
            write_bmp1(os.path.join(G, "rooms", name + "_mask1.bmp"), m)
            write_boxes(os.path.join(G, "rooms", name + ".box"), room["boxes"], room.get("slots", ()))
        sprites = {"brij": (brij["stand_S"], EGO_BASE), "brijE": (brij["stand_E"], EGO_BASE),
                   "cyrus": (aug["stand_S"], AUG_BASE)}
        if room.get("guest"):
            sprites[room["guest"]] = (cast[room["guest"]][1]["stand_S"], ICON_BASE)
        if npc:
            sprites["npc"] = (cast[npc][1]["stand_S"], NPC_BASE)
            sprites["npcE"] = (cast[npc][1]["stand_E"], NPC_BASE)
            for group in SHARED:
                if npc in group:
                    for other in group:
                        sprites[other] = (cast[other][1]["stand_S"], NPC_BASE)
        full = Canvas(cv.w, 200, 0)
        full.blit(cv, 0, 0)
        if "boxes" in room:
            full.blit(panel, 0, 144)
        for who, x, y in room.get("stand", []):
            sprite, base = sprites[who]
            paste_actor(full, sprite, base, x, y, scale_at(room, x, y))
        write_png(os.path.join(ROOT, "preview_%s.png" % name), full, pal, scale=3)
        if debug:
            debug_overlay(name, room, cv, pal, sprites)

    # The people's pictures were all rewritten above, and their colours live in fixed
    # palette slots of every room picture. When only some rooms were rebuilt, bring the
    # slots of the others up to date too, or the people are drawn in scrambled colours there.
    for name, room in ROOMS.items():
        path = os.path.join(G, "rooms", name + ".bmp")
        if not only or name in only or not os.path.exists(path):
            continue
        slots = {}
        for i, c in enumerate(icon_pal):
            slots[ICON_BASE + 1 + i] = c
        for i in range(1, 32):
            slots[AUG_BASE + i] = aug_pal[i]
            slots[EGO_BASE + i] = cast[room["ego"]][0][i] if room.get("ego") else brij_pal[i]
            if room.get("npc"):
                slots[NPC_BASE + i] = cast[room["npc"]][0][i]
            if room.get("guest"):
                slots[ICON_BASE + i] = cast[room["guest"]][0][i]
        d = bytearray(open(path, "rb").read())
        at = 14 + struct.unpack("<I", d[14:18])[0]
        for s, (r, g, b) in slots.items():
            d[at + 4 * s:at + 4 * s + 3] = bytes([b, g, r])
        open(path, "wb").write(d)

    # contact sheets
    sheet = Canvas(SPRITE_W * 7, SPRITE_H * 4, 3)
    order = (["walk_E_%02d" % i for i in range(6)] + ["stand_E"] +
             ["walk_S_%02d" % i for i in range(6)] + ["stand_S"] +
             ["walk_N_%02d" % i for i in range(6)] + ["stand_N"] +
             ["talk_E_00", "talk_S_00"])
    for i, n in enumerate(order):
        sheet.blit(brij[n], (i % 7) * SPRITE_W, (i // 7) * SPRITE_H, transparent=0)
    write_png(os.path.join(ROOT, "preview_brij.png"), sheet, brij_pal, scale=3)
    names = list(CAST)
    sheet = Canvas(SPRITE_W * 4 * 2, SPRITE_H * ((len(names) + 1) // 2), 0)
    rgb = [(70, 60, 50)]
    for k, name in enumerate(names):
        pal, cvs = cast[name]
        base = len(rgb)
        rgb += pal[1:]
        for j, n in enumerate(("stand_E", "talk_E_00", "stand_S", "talk_S_00")):
            for y in range(SPRITE_H):
                for x in range(SPRITE_W):
                    v = cvs[n].d[y][x]
                    if v:
                        sheet.d[(k // 2) * SPRITE_H + y][((k % 2) * 4 + j) * SPRITE_W + x] = base + v - 1
    write_png(os.path.join(ROOT, "preview_cast.png"), sheet, rgb + [(0, 0, 0)] * (256 - len(rgb)), scale=3)
    dsheet = Canvas(DANCE_W * 6, DANCE_H * 4, 0)
    drgb = [(70, 60, 50)]
    for k, (pal, cvs) in enumerate(((brij_pal, brij), (aug_pal, aug), cast["mum"], cast["dad"])):
        base = len(drgb)
        drgb += pal[1:32]
        for j in range(6):
            cv = cvs["dance_%02d" % j]
            for y in range(DANCE_H):
                for x in range(DANCE_W):
                    if cv.d[y][x]:
                        dsheet.d[k * DANCE_H + y][j * DANCE_W + x] = base + cv.d[y][x] - 1
        st = cvs["stand_S"]             # the standing sprite at the left of each row, for size
        for y in range(SPRITE_H):
            for x in range(SPRITE_W):
                if st.d[y][x] and x < 30:
                    dsheet.d[k * DANCE_H + DANCE_H - SPRITE_H + y][x - 9 if x >= 9 else 0] = base + st.d[y][x] - 1
    write_png(os.path.join(ROOT, "preview_dance.png"), dsheet, drgb + [(0, 0, 0)] * (256 - len(drgb)), scale=3)
    fsheet = Canvas(DANCE_W * 6, DANCE_H * 3, 0)
    frgb = [(70, 60, 50)]
    for k, (pal, cvs) in enumerate(((brij_pal, brij), (aug_pal, None), cast["hollister"])):
        base = len(frgb)
        frgb += pal[1:32]
        for j in range(6):
            cv = (GOON if cvs is None else cvs)["fight_%02d" % j]
            for y in range(DANCE_H):
                for x in range(DANCE_W):
                    v = cv.d[y][x]
                    if v:
                        fsheet.d[k * DANCE_H + y][j * DANCE_W + x] = base + v - 1
    write_png(os.path.join(ROOT, "preview_fight.png"), fsheet, frgb + [(0, 0, 0)] * (256 - len(frgb)), scale=3)
    asheet = Canvas(DANCE_W * 7, DANCE_H * 3, 0)
    argb = [(70, 60, 50)]
    for k, (pal, cvs, names) in enumerate(((brij_pal, brij, ["act_%02d" % j for j in range(6)]),
                                           (brij_pal, brij, ["move_%02d" % j for j in range(7)]),
                                           (cast["clerk"][0], cast["clerk"][1], ["act_%02d" % j for j in range(6)]))):
        base = len(argb)
        argb += pal[1:32]
        for j, n in enumerate(names):
            cv = cvs[n]
            for y in range(DANCE_H):
                for x in range(DANCE_W):
                    v = cv.d[y][x]
                    if v:
                        asheet.d[k * DANCE_H + y][j * DANCE_W + x] = base + v - 1
    write_png(os.path.join(ROOT, "preview_act.png"), asheet, argb + [(0, 0, 0)] * (256 - len(argb)), scale=3)
    isheet = Canvas(ICON_W * 4, ICON_H * 4, 13)
    for k, (name, cv) in enumerate(icons.items()):
        for y in range(ICON_H):
            for x in range(ICON_W):
                if cv.d[y][x]:
                    isheet.d[(k // 4) * ICON_H + y][(k % 4) * ICON_W + x] = ICON_BASE + cv.d[y][x]
    write_png(os.path.join(ROOT, "preview_icons.png"), isheet, fixed, scale=4)
    print("art built")

if __name__ == "__main__":
    main()
