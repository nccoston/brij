#!/usr/bin/env python3
"""Convert the music and effects in audio/ into the VOC files SCUMM v6 plays.

    python3 tools/audio.py

SCUMM's digital sound is what a 1992 Sound Blaster played: 8-bit unsigned
mono. Each source file is decoded with macOS `afconvert`, normalised, scaled
by its mix level, brought down to 8 bits at 22 kHz and wrapped in a
single-block Creative Voice file in sounds/. `soun` then turns each VOC into
a SCUMM sound resource (see the Makefile).

The music is too good for 8 bits: under quiet music the 8-bit hiss is easy
to hear. So the music goes the way the CD versions of the old games played
theirs, as audio tracks beside the game. ScummVM plays sounds/trackN.wav
whenever the game starts a sound resource that names CD track N (see
cd_track). Each track is 32 kHz IMA ADPCM, a compressed WAV that every
build of ScummVM can read, the browser's included: about a quarter of the
size of plain 16-bit sound, and its small error follows the music up and
down instead of hissing at a fixed level.
"""
import os, sys, struct, array, random, subprocess, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "audio")
OUT = os.path.join(ROOT, "sounds")
RATE = 22050
TRACK_RATE = 32000

# The music, as CD tracks: name -> track number. (The finale plays once; the
# rest go round and round until the game changes them.)
TRACKS = {
    "title_mystery": 1, "voyage_theme": 2, "ending_theme": 3, "workshop_night": 4,
    "pier_nocturne": 5, "yucatan": 6, "ireland": 7, "cities": 8, "singapore": 9,
    "jaipur": 10, "storm_music": 11, "finale": 12, "chase": 13,
}
ONCE = {"finale"}

# name: (mix level, trim silence from both ends)
MIX = {
    # music
    "title_mystery":  (0.80, False),
    "voyage_theme":   (0.75, False),
    "ending_theme":   (0.85, False),
    "workshop_night": (0.60, False),
    "pier_nocturne":  (0.60, False),
    "yucatan":        (0.60, False),
    "ireland":        (0.60, False),
    "cities":         (0.60, False),
    "singapore":      (0.60, False),
    "jaipur":         (0.60, False),
    "storm_music":    (0.70, False),
    "finale":         (0.90, False),
    "chase":          (0.75, True),
    # looping ambience
    "waves":          (0.35, False),
    "storm":          (0.40, False),
    "drips":          (0.40, False),
    "pubfire":        (0.40, False),
    # effects
    "radio_tune":     (0.80, True),
    "signal":         (0.90, True),
    "door":           (0.90, True),
    "pickup":         (0.80, True),
    "wire":           (0.85, True),
    "pencil":         (0.75, True),
    "telegraph":      (0.80, True),
    "whistle":        (0.90, True),
    "fan":            (0.85, True),
    "splash":         (0.90, True),
    "vault":          (0.90, True),
    "thump":          (0.90, True),
    "click":          (0.85, True),
    "cart":           (0.90, True),
}

# The lullaby the stones are waiting for: Sa Ga Re Pa Ga Sa.
# The bronze bars are tuned to the key Nani sings in (see tools/song.py, which
# cuts each singer's four notes out of one take and writes audio/song/key.json).
import json
_key = json.load(open(os.path.join(ROOT, "audio", "song", "key.json")))
NOTES = {n: _key["nani"] * 2 ** (st / 12.0) for n, st in (("sa", 0), ("re", 2), ("ga", 4), ("pa", 7))}
VOICES = ("nani", "brij")
MELODY = ("sa", "ga", "re", "pa", "ga", "sa")

def bell(freq, seconds=1.6):
    """A struck bronze bar: a fundamental with inharmonic partials, each
    dying away at its own rate. Returns 16-bit samples."""
    import math
    partials = ((1.0, 1.00, 2.2), (2.0, 0.45, 3.0), (2.76, 0.35, 4.5), (5.40, 0.20, 7.0), (8.93, 0.10, 10.0))
    n = int(RATE * seconds)
    out = array.array("h", [0]) * n
    for i in range(n):
        t = i / RATE
        v = 0.0
        for mult, amp, decay in partials:
            v += amp * math.exp(-decay * t) * math.sin(2 * math.pi * freq * mult * t)
        attack = min(1.0, i / 40.0)
        out[i] = int(9000 * attack * v)
    return out

# The family knock: one recorded knock on a door (audio/knock.mp3) laid down
# seven times in a rhythm nobody would knock by accident. Three quick, two
# slow, two quick. (Seconds from the start, and how hard.)
KNOCK = ((0.00, 1.0), (0.16, 0.8), (0.32, 0.9),
         (0.90, 1.0), (1.36, 1.0),
         (2.00, 0.9), (2.16, 1.0))

def family_knock():
    one = trim(decode(os.path.join(SRC, "knock.mp3")))[:int(RATE * 0.30)]
    fade = int(RATE * 0.05)
    for i in range(fade):
        one[len(one) - 1 - i] = one[len(one) - 1 - i] * i // fade
    total = array.array("l", [0]) * (int(RATE * KNOCK[-1][0]) + len(one))
    for at, hard in KNOCK:
        start = int(RATE * at)
        for i, v in enumerate(one):
            total[start + i] += int(v * hard)
    a = array.array("h", (max(-32000, min(32000, v)) for v in total))
    write_voc(os.path.join(OUT, "knock.voc"), to_u8(a, 1.0))
    print("%-16s %6.1fs, %d knocks" % ("knock", len(a) / RATE, len(KNOCK)))

def synth():
    for name, freq in NOTES.items():
        write_voc(os.path.join(OUT, "bell_%s.voc" % name), to_u8(bell(freq), 0.85))
    step = int(RATE * 0.62)
    total = array.array("l", [0]) * (step * len(MELODY) + int(RATE * 2.4))
    for k, name in enumerate(MELODY):
        note = bell(NOTES[name], 2.4)
        for i, v in enumerate(note):
            total[k * step + i] += v
    song = array.array("h", (max(-32000, min(32000, v)) for v in total))
    write_voc(os.path.join(OUT, "song.voc"), to_u8(song, 0.90))
    print("%-16s synthesised" % "bells and song")

def decode(path, rate=None):
    """Return mono 16-bit samples at RATE (or rate) as an array('h')."""
    rate = rate or RATE
    tmp = tempfile.mktemp(suffix=".wav")
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@%d" % rate, "-c", "1", path, tmp],
                   check=True, capture_output=True)
    d = open(tmp, "rb").read()
    os.unlink(tmp)
    pos = 12
    while pos < len(d):
        tag, size = d[pos:pos + 4], struct.unpack("<I", d[pos + 4:pos + 8])[0]
        if tag == b"data":
            a = array.array("h")
            a.frombytes(d[pos + 8:pos + 8 + (size & ~1)])
            if sys.byteorder == "big":
                a.byteswap()
            return a
        pos += 8 + size + (size & 1)
    raise SystemExit("no data chunk in " + path)

def trim(a, threshold=400):
    start, end = 0, len(a)
    while start < end and abs(a[start]) < threshold:
        start += 1
    while end > start and abs(a[end - 1]) < threshold:
        end -= 1
    return a[max(0, start - 100):min(len(a), end + 600)]

def to_u8(a, level):
    """Down to 8 bits. Each sample's rounding error is carried into the next
    (first-order noise shaping), which moves the hiss up into the treble where
    it is quieter to the ear, and silence stays silent. (These used to be
    dithered, which added a steady hiss of its own.)"""
    peak = max(1, max(abs(min(a)), max(a)))
    k = level * 127.0 / peak
    out = bytearray(len(a))
    err = 0.0
    for i, s in enumerate(a):
        want = s * k - err
        q = int(round(want))
        q = -128 if q < -128 else 127 if q > 127 else q
        err = q - want
        err = -1.0 if err < -1.0 else 1.0 if err > 1.0 else err
        out[i] = q + 128
    return bytes(out)

# ---- the music as CD tracks

IMA_STEPS = [7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45,
             50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230,
             253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963,
             1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327,
             3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487,
             12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767]
IMA_INDEX = [-1, -1, -1, -1, 2, 4, 6, 8]

def ima_adpcm(x, block=1024):
    """Microsoft IMA ADPCM, mono: 4 bits a sample in blocks of `block` bytes.
    Returns (data, samples per block)."""
    spb = (block - 4) * 2 + 1
    out = bytearray()
    idx = 0
    for b in range(0, len(x), spb):
        blk = list(x[b:b + spb])
        blk += [blk[-1]] * (spb - len(blk))
        pred = blk[0]
        out += struct.pack("<hBB", pred, idx, 0)
        nib = []
        for s in blk[1:]:
            step = IMA_STEPS[idx]
            diff = s - pred
            code = 0
            if diff < 0:
                code, diff = 8, -diff
            if diff >= step:
                code |= 4; diff -= step
            if diff >= step >> 1:
                code |= 2; diff -= step >> 1
            if diff >= step >> 2:
                code |= 1
            # the decoder's own arithmetic, so that both stay in step
            d = step >> 3
            if code & 4: d += step
            if code & 2: d += step >> 1
            if code & 1: d += step >> 2
            pred = pred - d if code & 8 else pred + d
            pred = -32768 if pred < -32768 else 32767 if pred > 32767 else pred
            idx += IMA_INDEX[code & 7]
            idx = 0 if idx < 0 else 88 if idx > 88 else idx
            nib.append(code)
        for k in range(0, len(nib), 2):
            out.append(nib[k] | (nib[k + 1] << 4))
    return bytes(out), spb

def write_track(path, a, level, block=1024):
    peak = max(1, max(abs(min(a)), max(a)))
    k = level * 32767.0 / peak
    x = [int(round(s * k)) for s in a]
    data, spb = ima_adpcm(x, block)
    fmt = struct.pack("<HHIIHHHH", 0x11, 1, TRACK_RATE, TRACK_RATE * block // spb, block, 4, 2, spb)
    body = (b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt +
            b"fact" + struct.pack("<I", 4) + struct.pack("<I", len(x)) +
            b"data" + struct.pack("<I", len(data)) + data + (b"\0" if len(data) & 1 else b""))
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", len(body)) + body)

def cd_track(path, track, loops):
    """The sound resource that tells ScummVM to play CD track `track`: the
    layout of the CD-audio sounds in the CD version of an old Lucasfilm game,
    which ScummVM recognises in any SCUMM game. Written whole, header and
    all, for the Makefile to copy (see %.soun: sounds/%.cd)."""
    r = bytearray(32)
    r[0:4] = b"SOUN"
    r[4:8] = struct.pack(">I", 32)
    r[8:12] = struct.pack("<I", 24)      # what makes ScummVM keep the whole block
    r[15] = 2                            # 2: a CD track
    r[0x18] = track
    r[0x19] = loops                      # 0xff: round and round
    # 0x1A..0x1F: start and end (minutes, seconds, frames); all 0, the whole track
    with open(path, "wb") as f:
        f.write(bytes(r))

def write_voc(path, pcm):
    assert len(pcm) + 2 < 1 << 24, "sound too long for one VOC block"
    hdr = b"Creative Voice File\x1a" + struct.pack("<HHH", 26, 0x010A, 0x1129)
    size = len(pcm) + 2
    block = bytes([1, size & 255, (size >> 8) & 255, (size >> 16) & 255,
                   256 - 1000000 // RATE, 0])
    with open(path, "wb") as f:
        f.write(hdr + block + pcm + b"\0")

def main():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith(".voc") or f.endswith(".cd") or (f.startswith("track") and f.endswith(".wav")):
            os.unlink(os.path.join(OUT, f))
    for name, (level, do_trim) in MIX.items():
        src = os.path.join(SRC, name + ".mp3")
        if name in TRACKS:
            a = decode(src, TRACK_RATE)
            if do_trim:
                a = trim(a)
            write_track(os.path.join(OUT, "track%d.wav" % TRACKS[name]), a, level)
            cd_track(os.path.join(OUT, name + ".cd"), TRACKS[name], 1 if name in ONCE else 0xff)
            print("%-16s %6.1fs  CD track %d" % (name, len(a) / TRACK_RATE, TRACKS[name]))
            continue
        a = decode(src)
        if do_trim:
            a = trim(a)
        write_voc(os.path.join(OUT, name + ".voc"), to_u8(a, level))
        print("%-16s %6.1fs" % (name, len(a) / RATE))
    # the song as sung: four notes for each voice, cut by tools/song.py
    for voice in VOICES:
        for note in NOTES:
            a = decode(os.path.join(SRC, "song", "%s_%s.wav" % (voice, note)))
            write_voc(os.path.join(OUT, "%s_%s.voc" % (voice, note)), to_u8(a, 0.90))
    print("%-16s cut from the takes" % "sung notes")
    family_knock()
    synth()

if __name__ == "__main__":
    main()
