#!/usr/bin/env python3
"""Convert the music and effects in audio/ into the VOC files SCUMM v6 plays.

    python3 tools/audio.py

SCUMM's digital sound is what a 1992 Sound Blaster played: 8-bit unsigned
mono. Each source file is decoded with macOS `afconvert`, normalised, scaled
by its mix level, dithered down to 8 bits at 22 kHz and wrapped in a
single-block Creative Voice file in sounds/. `soun` then turns each VOC into
a SCUMM sound resource (see the Makefile).
"""
import os, sys, struct, array, random, subprocess, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "audio")
OUT = os.path.join(ROOT, "sounds")
RATE = 22050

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

def decode(path):
    """Return mono 16-bit samples at RATE as an array('h')."""
    tmp = tempfile.mktemp(suffix=".wav")
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@%d" % RATE, "-c", "1", path, tmp],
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
    peak = max(1, max(abs(min(a)), max(a)))
    k = level * 127.0 / peak
    rnd = random.Random(1936)
    out = bytearray(len(a))
    for i, s in enumerate(a):
        v = int(round(s * k + rnd.random() - rnd.random())) + 128      # triangular dither
        out[i] = 0 if v < 0 else 255 if v > 255 else v
    return bytes(out)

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
        if f.endswith(".voc"):
            os.unlink(os.path.join(OUT, f))
    for name, (level, do_trim) in MIX.items():
        src = os.path.join(SRC, name + ".mp3")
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
