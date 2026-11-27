#!/usr/bin/env python3
"""Find the sung notes in a recording, and cut the song's four notes out of it.

    python3 tools/song.py analyze audio/takes/*.mp3      list the steady notes in each take
    python3 tools/song.py build                          write the note samples named in VOICES

The music model sings beautifully but will not sing a given tune. It will
sing a slow rising scale, though: do, re, mi, fa, sol, each note held. Do, re,
mi and sol are exactly the four notes of the family song (Sa, Re, Ga, Pa). So
each singer records one scale, and this tool cuts the four notes out of that
one take, which keeps it one voice. Each note is then nudged onto exact pitch
(a few percent at most, by playing it very slightly faster or slower) so that
it matches the bronze bars on the fourth stone.
"""
import os, sys, math, array, subprocess, tempfile, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RATE = 22050

def decode(path, rate=RATE):
    """Mono 16-bit samples at `rate`."""
    tmp = tempfile.mktemp(suffix=".wav")
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@%d" % rate, "-c", "1", path, tmp], check=True)
    d = open(tmp, "rb").read()
    os.unlink(tmp)
    i = d.find(b"data")
    pcm = array.array("h")
    pcm.frombytes(d[i + 8:i + 8 + ((len(d) - i - 8) // 2) * 2])
    return pcm

def pitch_track(pcm, rate=RATE, lo=90.0, hi=700.0, hop=512, win=1024):
    """[(time, hz or 0)] by normalised autocorrelation, with a guard against octave slips."""
    out = []
    lag_lo, lag_hi = int(rate / hi), int(rate / lo)
    n = len(pcm)
    for s in range(0, n - win - lag_hi, hop):
        x = pcm[s:s + win + lag_hi]
        e0 = sum(x[k] * x[k] for k in range(0, win, 2))
        if e0 / (win / 2) < 150 * 150:
            out.append((s / rate, 0.0))
            continue
        best, best_lag, scores = 0.0, 0, {}
        for lag in range(lag_lo, lag_hi, 2):
            c = e = 0
            for k in range(0, win, 4):
                a, b = x[k], x[k + lag]
                c += a * b
                e += b * b
            r = c / math.sqrt(e0 / 2 * e + 1)
            scores[lag] = r
            if r > best:
                best, best_lag = r, lag
        if best < 0.5:
            out.append((s / rate, 0.0))
            continue
        # prefer the shortest lag that is nearly as good (the true pitch, not an octave below)
        for lag in sorted(scores):
            if scores[lag] > 0.9 * best:
                best_lag = lag
                break
        # refine around it at full resolution
        fine, fine_lag = -1.0, best_lag
        for lag in range(max(lag_lo, best_lag - 2), best_lag + 3):
            c = e = 0
            for k in range(0, win, 2):
                a, b = x[k], x[k + lag]
                c += a * b
                e += b * b
            r = c / math.sqrt(e0 * e + 1)
            if r > fine:
                fine, fine_lag = r, lag
        out.append((s / rate, rate / fine_lag))
    return out

def cents(a, b):
    return 1200 * math.log2(a / b)

def plateaus(track, min_len=0.5, tol=70):
    """Stretches where the pitch holds steady: [(start, end, median hz)]."""
    out, cur = [], []
    def close():
        if cur and cur[-1][0] - cur[0][0] >= min_len:
            hz = sorted(f for _, f in cur)[len(cur) // 2]
            out.append((cur[0][0], cur[-1][0], hz))
    for t, f in track:
        if f and (not cur or abs(cents(f, sorted(x for _, x in cur)[len(cur) // 2])) < tol):
            cur.append((t, f))
        else:
            close()
            cur = [(t, f)] if f else []
    close()
    return out

NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
def note_name(hz):
    n = round(12 * math.log2(hz / 261.63))
    return "%s%d" % (NAMES[n % 12], 4 + n // 12)

def analyze(paths):
    for p in paths:
        pcm = decode(p)
        ps = plateaus(pitch_track(pcm))
        print(os.path.basename(p), "%.1fs" % (len(pcm) / RATE))
        base = ps[0][2] if ps else 0
        for a, b, hz in ps:
            print("   %5.2f-%5.2f  %6.1f Hz  %-4s  %+5.0f cents above the first" % (a, b, hz, note_name(hz), cents(hz, base)))

# ---------------------------------------------------------------------------
# Building the samples
# ---------------------------------------------------------------------------
# voice: (take, [index of the plateau used for Sa, Re, Ga, Pa])
VOICES_FILE = os.path.join(ROOT, "audio", "song", "voices.json")
STEPS = {"sa": 0, "re": 2, "ga": 4, "pa": 7}        # semitones above Sa

def resample(pcm, ratio):
    """Play `pcm` `ratio` times faster (linear interpolation)."""
    n = int(len(pcm) / ratio)
    out = array.array("h", bytes(2 * n))
    for i in range(n):
        x = i * ratio
        j = int(x)
        f = x - j
        a = pcm[j]
        b = pcm[j + 1] if j + 1 < len(pcm) else a
        out[i] = int(a + (b - a) * f)
    return out

def fade(pcm, rate=RATE, ms=40):
    n = int(rate * ms / 1000)
    for i in range(min(n, len(pcm) // 2)):
        g = i / n
        pcm[i] = int(pcm[i] * g)
        pcm[-1 - i] = int(pcm[-1 - i] * g)
    return pcm

def write_wav(path, pcm, rate=RATE):
    import struct
    data = pcm.tobytes()
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " +
                struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" + struct.pack("<I", len(data)) + data)

def build():
    """Cut the four notes for every voice in voices.json. Writes audio/song/<voice>_<note>.wav
    and audio/song/key.json (the pitch of each voice's Sa, which the bars are tuned to)."""
    voices = json.load(open(VOICES_FILE))
    key = {}
    for voice, spec in voices.items():
        pcm = decode(os.path.join(ROOT, spec["take"]))
        ps = plateaus(pitch_track(pcm))
        sa_hz = ps[spec["notes"][0]][2]
        if "sa_hz" in spec:                     # sing in another voice's key (an octave apart is fine)
            sa_hz = spec["sa_hz"]
        key[voice] = sa_hz
        length = spec.get("seconds", 1.1)
        for name, idx in zip(("sa", "re", "ga", "pa"), spec["notes"]):
            a, b, hz = ps[idx]
            target = sa_hz * 2 ** (STEPS[name] / 12)
            ratio = target / hz
            mid = (a + b) / 2
            half = min((b - a) / 2 - 0.04, length * ratio / 2)
            cut = pcm[int((mid - half) * RATE):int((mid + half) * RATE)]
            out = fade(resample(cut, ratio))
            write_wav(os.path.join(ROOT, "audio", "song", "%s_%s.wav" % (voice, name)), out)
            print("%-6s %s: %6.1f Hz -> %6.1f Hz (%+.0f cents), %.2fs" %
                  (voice, name, hz, target, cents(target, hz), len(out) / RATE))
    json.dump(key, open(os.path.join(ROOT, "audio", "song", "key.json"), "w"), indent=1)

if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "analyze":
        analyze(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "build":
        build()
    else:
        print(__doc__)
