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

def find_blobs(rows, count):
    """Locate the `count` largest separate figures on a keyed sheet, even when
    their bounding boxes overlap (arms flung out). Returns [(box, mask)] left
    to right; each mask covers only that figure."""
    base = [bytes(0 if is_bg(p) else 1 for p in row) for row in rows]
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
    elif anchor == "torso":    # centre on the waist, which stays put while the arms fly about
        sx = n = 0
        for y in range(y1 - (y1 - y0) * 55 // 100, y1 - (y1 - y0) * 40 // 100):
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

# --------------------------------------------------------------------------
# The finale dance. Each dancer has a sheet of six poses in one row.
# name: (how tall the figure stands on its dance sheet, in sheet pixels,
#        measured from the top of the head to the soles; height in the game)
# --------------------------------------------------------------------------
DANCE_W, DANCE_H = 88, 96
DANCE = {
    "brij":     (520, BRIJ_HEIGHT),
    "johannes": (691, JOHANNES_HEIGHT),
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
    frames.update(dance_frames("brij"))
    frames.update(fight_frames("brij"))
    pal, canvases = quantise_frames(frames)
    return write_costume_frames("brij", pal, canvases), canvases

def build_johannes():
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
    frames.update(dance_frames("johannes"))
    # Hollister's man only appears on the Fists path, where Johannes stays at
    # home, so the two of them share Johannes's 31 colours.
    goon = fight_frames("goon")
    both = dict(frames)
    both.update(("goon/" + k, v) for k, v in goon.items())
    pal, canvases = quantise_frames(both)
    GOON.update({k[5:]: cv for k, cv in canvases.items() if k.startswith("goon/")})
    write_costume_frames("goon", pal, GOON)
    with open(os.path.join(ROOT, "costumes", "goon.scost"), "w") as f:
        f.write(GOON_SCOST + fight_scost("goon") + "\n")
    canvases = {k: cv for k, cv in canvases.items() if not k.startswith("goon/")}
    return write_costume_frames("johannes", pal, canvases), canvases
    pal, canvases = quantise_frames(frames)
    return write_costume_frames("johannes", pal, canvases), canvases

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
 * tools/art.py from paintings/goon_fight.png. He only appears on the Fists
 * path, in Johannes's colour slots (192-223). Standing still is his guard pose. */

palette([192-223]);
flags = FLIP;

picture stand = { path = "../graphics/goon/fight_00.bmp", position = { -%d, -%d } };

limb body;

anim walk = { E = { body(stand) }; W = { body(stand) }; S = { body(stand) }; N = { body(stand) }; };
anim stand = { E = { body(stand) }; W = { body(stand) }; S = { body(stand) }; N = { body(stand) }; };
anim init = { E = { body(stand) }; W = { body(stand) }; S = { body(stand) }; N = { body(stand) }; };
anim talkStart = { E = { body(stand) }; W = { body(stand) }; S = { body(stand) }; N = { body(stand) }; };
anim talkStop = { E = { body(stand) }; W = { body(stand) }; S = { body(stand) }; N = { body(stand) }; };
""" % (DANCE_W // 2, DANCE_H)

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
                f.write(SCOST % {"name": name})
                if name in DANCE:
                    f.write(SCOST_DANCE % {"name": name, "steps": DANCE_STEPS[name]})
                if name in FIGHT:
                    f.write(fight_scost(name) + "\n")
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
    "yucatan":    ("YUCATAN",      72,  62,   8,  56, 72, "left"),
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

def post_cairn(cv, pal):
    """The flat stone at the tent door, where Mum hid the biscuit tin."""
    top, side, dark = (room_colour(pal, c) for c in ((148, 150, 140), (104, 108, 100), (58, 64, 56)))
    for y, (x0, x1) in enumerate([(67, 76), (65, 78), (65, 79), (66, 78)]):
        for x in range(x0, x1 + 1):
            cv.px(x, 105 + y, top if y < 2 else side)
    for x in range(67, 78):
        cv.px(x, 109, dark)

def post_cave(cv, pal):
    """Hollister's cable, clamped to the foot of the fourth stone. It uses the
    fixed interface colours (red, orange, brown), because the cave's own
    colours are all blue-green and it has to be seen."""
    red, orange, brown, dark = 5, 10, 13, 14
    for i in range(52):                     # the cable, sagging off to the tunnel on the right
        x = 205 + i
        y = 95 + (i * i) // 300
        cv.px(x, y, red)
        cv.px(x, y + 1, dark)
    for y in range(88, 98):                 # the clamp: a brass block with a screw on top
        for x in range(196, 206):
            edge = y in (88, 97) or x in (196, 205)
            cv.px(x, y, dark if edge else orange if (y < 91 or x < 199) else brown)
    for x in range(199, 203):
        cv.px(x, 85, dark)
        cv.px(x, 86, orange)
        cv.px(x, 87, brown)

def post_ending(cv, pal):
    t = label("CLICK TO PLAY AGAIN", pal)
    cv.blit(t, (cv.w - t.w) // 2, 132, transparent=0)

# name: painting, the local character if any, walk boxes, scale slots,
# an optional hook to paint on the room and one to write object images.
ROOMS = {
    "title":    dict(painting="title.png", post=post_title),
    "endcard":  dict(painting="endcard_text.png", post=post_endcard),
    "map":      dict(painting="map.png", post=post_map, objects=obj_map),
    "ending":   dict(painting="ending.png", post=post_ending),
    "party":    dict(painting="pier_dawn.png", npc="dad", boxes=[
        {"name": "deck", "pts": [(40, 114), (304, 114), (304, 138), (40, 138)], "slot": 0},
    ], slots=[(175, 108, 255, 142)],
        stand=[("mum", 118, 130), ("brijE", 150, 128), ("npc", 184, 130), ("johannes", 244, 128)]),
    "seabed":   dict(painting="seabed.png"),
    "office":   dict(painting="office.png", npc="hollister", boxes=[
        {"name": "floor", "pts": [(40, 118), (300, 118), (300, 140), (40, 140)]},
    ], stand=[("npcE", 150, 130)]),
    "workshop": dict(painting="workshop_night.png", objects=obj_workshop, boxes=[
        {"name": "back",  "pts": [(96, 110), (268, 110), (268, 120), (96, 120)]},
        {"name": "front", "pts": [(86, 120), (244, 120), (244, 140), (86, 140)]},
    ], stand=[("brij", 180, 128)]),
    "pier":     dict(painting="pier_sign.png", boxes=[
        {"name": "steps", "pts": [(14, 102), (36, 102), (40, 110), (14, 110)], "slot": 1},
        {"name": "deck",  "pts": [(14, 110), (218, 110), (218, 126), (50, 126)], "slot": 0},
        {"name": "front", "pts": [(96, 126), (310, 126), (310, 140), (96, 140)], "slot": 0},
    ], slots=[(175, 108, 255, 142), (120, 100, 178, 110)],
        stand=[("brijE", 170, 126), ("johannes", 208, 124)]),
    "merida":   dict(painting="merida.png", npc="clerk", mask=[(84, 79, 226, 108)], boxes=[
        {"name": "back",  "pts": [(72, 108), (262, 108), (262, 118), (72, 118)], "slot": 0},
        {"name": "front", "pts": [(96, 118), (262, 118), (262, 140), (96, 140)], "slot": 0},
    ], slots=[(200, 108, 255, 140)], stand=[("npc", 152, 102), ("brij", 150, 124), ("johannes", 232, 126)]),
    "cenote":   dict(painting="cenote.png", npc="dad", boxes=[
        {"name": "ledge", "pts": [(52, 106), (226, 106), (226, 117), (52, 117)]},
    ], stand=[("npc", 214, 114), ("mum", 190, 113), ("brijE", 152, 115), ("johannes", 96, 114)]),
    "pub":      dict(painting="pub.png", npc="maeve", mask=[(108, 71, 200, 108)], boxes=[
        {"name": "back",  "pts": [(88, 108), (270, 108), (270, 118), (88, 118)]},
        {"name": "front", "pts": [(92, 118), (268, 118), (268, 140), (92, 140)]},
    ], stand=[("npc", 150, 100), ("brij", 152, 124), ("johannes", 226, 124)]),
    "cairn":    dict(painting="cairn.png", post=post_cairn, boxes=[
        {"name": "grass", "pts": [(56, 104), (252, 104), (240, 122), (100, 122)], "slot": 0},
    ], slots=[(118, 104, 150, 122)], stand=[("brijE", 128, 108), ("johannes", 214, 110)]),
    "study":    dict(painting="study.png", boxes=[
        {"name": "back",  "pts": [(86, 110), (242, 110), (242, 120), (86, 120)]},
        {"name": "front", "pts": [(86, 120), (262, 120), (262, 138), (86, 138)]},
    ], stand=[("brij", 150, 126), ("johannes", 216, 128)]),
    "factory":  dict(painting="factory.png", npc="foreman", boxes=[
        {"name": "back",  "pts": [(52, 102), (240, 102), (240, 112), (52, 112)], "slot": 0},
        {"name": "front", "pts": [(56, 112), (250, 112), (250, 138), (56, 138)], "slot": 0},
    ], slots=[(165, 100, 235, 138)], stand=[("npc", 172, 104), ("brij", 140, 118), ("johannes", 80, 116)]),
    "cable":    dict(painting="cable.png", npc="tan", mask=[(104, 77, 202, 109)], boxes=[
        {"name": "back",  "pts": [(64, 110), (268, 110), (268, 118), (64, 118)]},
        {"name": "front", "pts": [(66, 118), (252, 118), (252, 138), (66, 138)]},
    ], stand=[("npc", 178, 102), ("brij", 150, 124), ("johannes", 228, 124)]),
    "jantar":   dict(painting="jantar.png", npc="nani", boxes=[
        {"name": "back",  "pts": [(64, 98), (268, 98), (268, 110), (64, 110)], "slot": 0},
        {"name": "front", "pts": [(90, 110), (262, 110), (262, 136), (90, 136)], "slot": 0},
    ], slots=[(128, 98, 190, 136)], stand=[("npc", 120, 102), ("brijE", 96, 104), ("johannes", 200, 108)]),
    "cove":     dict(painting="cove.png", boxes=[
        {"name": "back",  "pts": [(92, 106), (244, 106), (244, 112), (92, 112)], "slot": 0},
        {"name": "front", "pts": [(44, 112), (250, 112), (236, 126), (96, 126)], "slot": 0},
    ], slots=[(112, 104, 150, 126)], stand=[("brijE", 80, 118), ("johannes", 130, 118)]),
    "cave":     dict(painting="cave.png", npc="hollister", post=post_cave, boxes=[
        {"name": "shelf", "pts": [(112, 112), (276, 112), (276, 124), (112, 124)]},
    ], stand=[("npc", 236, 120), ("brijE", 140, 120), ("johannes", 118, 118)]),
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
    aug_pal, aug = build_johannes()
    cast = build_cast()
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
        cv, pal = import_room(name, room["painting"], pal_in, room.get("post"))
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
                   "johannes": (aug["stand_S"], AUG_BASE)}
        if npc:
            sprites["npc"] = (cast[npc][1]["stand_S"], NPC_BASE)
            sprites["npcE"] = (cast[npc][1]["stand_E"], NPC_BASE)
            for group in SHARED:
                if npc in group:
                    for other in group:
                        sprites[other] = (cast[other][1]["stand_S"], NPC_BASE)
        full = Canvas(320, 200, 0)
        full.blit(cv, 0, 0)
        if "boxes" in room:
            full.blit(panel, 0, 144)
        for who, x, y in room.get("stand", []):
            sprite, base = sprites[who]
            paste_actor(full, sprite, base, x, y, scale_at(room, x, y))
        write_png(os.path.join(ROOT, "preview_%s.png" % name), full, pal, scale=3)
        if debug:
            debug_overlay(name, room, cv, pal, sprites)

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
