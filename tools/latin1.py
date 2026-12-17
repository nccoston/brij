#!/usr/bin/env python3
"""Get a script file ready for ScummC, which reads one byte as one character.

    python3 tools/latin1.py merida.scc .build/merida.scc

The .scc files are saved as UTF-8, where a letter like n-tilde takes two bytes.
The game's fonts keep each accented letter in one slot (its Latin-1 number), so
this writes a copy with those letters as single bytes. The Makefile runs it on
every script before compiling; nobody needs to run it by hand.

Only the letters drawn in tools/font.py are allowed. Anything else outside
plain ASCII (a curly quote, a long dash) stops the build and names the line,
because the game would show it as a blank.
"""
import sys

ALLOWED = "ñÑáéíóúüÁÉÍÓÚ¿¡"

def main():
    src, dst = sys.argv[1], sys.argv[2]
    out, bad = [], 0
    for n, line in enumerate(open(src, encoding="utf-8"), 1):
        for ch in line:
            if ord(ch) > 126 and ch not in ALLOWED:
                print("%s:%d: the fonts have no '%s' (U+%04X)" % (src, n, ch, ord(ch)), file=sys.stderr)
                bad += 1
        out.append(line)
    if bad:
        sys.exit(1)
    open(dst, "wb").write("".join(out).encode("latin-1"))

if __name__ == "__main__":
    main()
