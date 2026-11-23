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
    "title_theme":    (0.85, False),
    "workshop_night": (0.60, False),
    "pier_nocturne":  (0.60, False),
    "finale":         (0.90, False),
    "waves":          (0.35, False),
    "radio_tune":     (0.80, True),
    "signal":         (0.90, True),
    "door":           (0.90, True),
    "pickup":         (0.80, True),
    "wire":           (0.85, True),
    "pencil":         (0.75, True),
}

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
    for name, (level, do_trim) in MIX.items():
        src = os.path.join(SRC, name + ".mp3")
        a = decode(src)
        if do_trim:
            a = trim(a)
        write_voc(os.path.join(OUT, name + ".voc"), to_u8(a, level))
        print("%-16s %6.1fs" % (name, len(a) / RATE))

if __name__ == "__main__":
    main()
