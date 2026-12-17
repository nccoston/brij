#!/usr/bin/env python3
"""BRIJ's pixel font, drawn by hand, written as ScummC font sheets.

    python3 tools/font.py

Outputs fonts/talk.bmp (white with a black outline, for speech over the
rooms) and fonts/ui.bmp (plain, for the verb panel and dialogue choices).
Glyphs are 5 pixels wide at most, caps 7 tall, one descender row.

Sheet format expected by ScummC's `char -ibmp`: every character sits in a
box drawn in the last palette colour; boxes are read left to right, top to
bottom, starting at character 0. Colour 1 is the text colour, colour 2 the
outline (black in the game).
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gfx import ROOT, Canvas, write_bmp8, write_png

ROWS = 8          # 7 rows of cap height plus 1 descender row

G = {}
def g(ch, rows):
    rows = rows.split("/")
    w = max(len(r) for r in rows)
    rows = [r.ljust(w, ".") for r in rows] + ["." * w] * (ROWS - len(rows))
    G[ch] = rows

g(" ", ".../.../.../.../.../.../...")
g("A", ".###./#...#/#...#/#####/#...#/#...#/#...#")
g("B", "####./#...#/#...#/####./#...#/#...#/####.")
g("C", ".###./#...#/#..../#..../#..../#...#/.###.")
g("D", "####./#...#/#...#/#...#/#...#/#...#/####.")
g("E", "#####/#..../#..../####./#..../#..../#####")
g("F", "#####/#..../#..../####./#..../#..../#....")
g("G", ".###./#...#/#..../#.###/#...#/#...#/.####")
g("H", "#...#/#...#/#...#/#####/#...#/#...#/#...#")
g("I", "###/.#./.#./.#./.#./.#./###")
g("J", "..###/...#./...#./...#./...#./#..#./.##..")
g("K", "#...#/#..#./#.#../##.../#.#../#..#./#...#")
g("L", "#..../#..../#..../#..../#..../#..../#####")
g("M", "#...#/##.##/#.#.#/#.#.#/#...#/#...#/#...#")
g("N", "#...#/##..#/#.#.#/#..##/#...#/#...#/#...#")
g("O", ".###./#...#/#...#/#...#/#...#/#...#/.###.")
g("P", "####./#...#/#...#/####./#..../#..../#....")
g("Q", ".###./#...#/#...#/#...#/#.#.#/#..#./.##.#")
g("R", "####./#...#/#...#/####./#.#../#..#./#...#")
g("S", ".####/#..../#..../.###./....#/....#/####.")
g("T", "#####/..#../..#../..#../..#../..#../..#..")
g("U", "#...#/#...#/#...#/#...#/#...#/#...#/.###.")
g("V", "#...#/#...#/#...#/#...#/#...#/.#.#./..#..")
g("W", "#...#/#...#/#...#/#.#.#/#.#.#/##.##/#...#")
g("X", "#...#/#...#/.#.#./..#../.#.#./#...#/#...#")
g("Y", "#...#/#...#/.#.#./..#../..#../..#../..#..")
g("Z", "#####/....#/...#./..#../.#.../#..../#####")

g("a", "...../...../.###./....#/.####/#...#/.####")
g("b", "#..../#..../####./#...#/#...#/#...#/####.")
g("c", "..../..../.###/#.../#.../#.../.###")
g("d", "....#/....#/.####/#...#/#...#/#...#/.####")
g("e", "...../...../.###./#...#/#####/#..../.###.")
g("f", "..##/.#../###./.#../.#../.#../.#..")
g("g", "...../...../.####/#...#/#...#/.####/....#/.###.")
g("h", "#..../#..../####./#...#/#...#/#...#/#...#")
g("i", "#/./#/#/#/#/#")
g("j", "..#/.../..#/..#/..#/..#/#.#/.#.")
g("k", "#.../#.../#..#/#.#./##../#.#./#..#")
g("l", "#/#/#/#/#/#/#")
g("m", "...../...../##.#./#.#.#/#.#.#/#.#.#/#.#.#")
g("n", "...../...../####./#...#/#...#/#...#/#...#")
g("o", "...../...../.###./#...#/#...#/#...#/.###.")
g("p", "...../...../####./#...#/#...#/####./#..../#....")
g("q", "...../...../.####/#...#/#...#/.####/....#/....#")
g("r", "..../..../#.##/##../#.../#.../#...")
g("s", "..../..../.###/#.../.##./...#/###.")
g("t", ".#../.#../###./.#../.#../.#../..##")
g("u", "...../...../#...#/#...#/#...#/#...#/.####")
g("v", "...../...../#...#/#...#/#...#/.#.#./..#..")
g("w", "...../...../#...#/#...#/#.#.#/#.#.#/.#.#.")
g("x", "...../...../#...#/.#.#./..#../.#.#./#...#")
g("y", "...../...../#...#/#...#/#...#/.####/....#/.###.")
g("z", "...../...../#####/...#./..#../.#.../#####")

g("0", ".###./#...#/#..##/#.#.#/##..#/#...#/.###.")
g("1", "..#../.##../..#../..#../..#../..#../.###.")
g("2", ".###./#...#/....#/...#./..#../.#.../#####")
g("3", ".###./#...#/....#/..##./....#/#...#/.###.")
g("4", "...#./..##./.#.#./#..#./#####/...#./...#.")
g("5", "#####/#..../####./....#/....#/#...#/.###.")
g("6", ".###./#..../#..../####./#...#/#...#/.###.")
g("7", "#####/....#/...#./..#../..#../..#../..#..")
g("8", ".###./#...#/#...#/.###./#...#/#...#/.###.")
g("9", ".###./#...#/#...#/.####/....#/....#/.###.")

g("!", "#/#/#/#/#/./#")
g('"', "#.#/#.#")
g("#", ".#.#./.#.#./#####/.#.#./#####/.#.#./.#.#.")
g("$", "..#../.####/#.#../.###./..#.#/####./..#..")
g("%", "##..#/##..#/...#./..#../.#.../#..##/#..##")
g("&", ".##../#..#./#.#../.#.../#.#.#/#..#./.##.#")
g("'", "#/#")
g("(", ".#/#./#./#./#./#./.#")
g(")", "#./.#/.#/.#/.#/.#/#.")
g("*", "...../#.#.#/.###./#####/.###./#.#.#")
g("+", "...../..#../..#../#####/..#../..#..")
g(",", "../../../../../.#/.#/#.")
g("-", "..../..../..../####")
g(".", "././././././/#".replace("//", "/"))
g("/", "....#/....#/...#./..#../.#.../#..../#....")
g(":", "././#/././#")
g(";", "../../.#/../../.#/.#/#.")
g("<", "...#/..#./.#../#.../.#../..#./...#")
g("=", "...../...../#####/...../#####")
g(">", "#.../.#../..#./...#/..#./.#../#...")
g("?", ".###./#...#/....#/...#./..#../...../..#..")
g("@", ".###./#...#/#.###/#.#.#/#.###/#..../.####")
g("[", "##/#./#./#./#./#./##")
g("\\", "#..../#..../.#.../..#../...#./....#/....#")
g("]", "##/.#/.#/.#/.#/.#/##")
g("^", "..#../.#.#./#...#")
g("_", "...../...../...../...../...../...../...../#####")
g("`", "#./.#")
g("{", "..#/.#./.#./#../.#./.#./..#")
g("|", "#/#/#/#/#/#/#")
g("}", "#../.#./.#./..#/.#./.#./#..")
g("~", "...../...../.#..#/#.#.#/#..#.")

# Spanish. Each sits at its Latin-1 number (n-tilde is 241, and so on), which is
# where tools/latin1.py puts it when the scripts are compiled. Small letters
# carry the accent in the two rows above them. The n under a tilde is a row
# shorter, to leave a gap; the capital N under one is two rows shorter. The
# upside-down marks hang one row below the line, as they do in print.
g("\u00e1", "...#./..#../.###./....#/.####/#...#/.####")
g("\u00e9", "...#./..#../.###./#...#/#####/#..../.###.")
g("\u00ed", ".#/#./../#./#./#./#.")
g("\u00f3", "...#./..#../.###./#...#/#...#/#...#/.###.")
g("\u00fa", "...#./..#../#...#/#...#/#...#/#...#/.####")
g("\u00fc", ".#.#./...../#...#/#...#/#...#/#...#/.####")
g("\u00f1", ".##.#/#..#./...../####./#...#/#...#/#...#")
g("\u00d1", ".##.#/#..#./#...#/##..#/#.#.#/#..##/#...#")
# Capital vowels keep six of their seven rows, so they still read as capitals.
# The accent is one pixel on the top row, and the letter's own top is cut back
# beside it so the accent stands clear.
g("\u00c1", "...#./.##../#...#/#...#/#####/#...#/#...#")
g("\u00c9", "...#./###../#..../####./#..../#..../#####")
g("\u00cd", "..#/##./.#./.#./.#./.#./###")
g("\u00d3", "...#./.##../#...#/#...#/#...#/#...#/.###.")
g("\u00da", "...#./#..../#...#/#...#/#...#/#...#/.###.")
g("\u00bf", "...../..#../...../..#../.#.../#..../#...#/.###.")
g("\u00a1", "./#/./#/#/#/#/#")

# Characters 2 and 3 are the inventory scroll arrows.
g("\x02", "..###../..###../..###../..###../#######/.#####./..###../...#...")
g("\x03", "...#.../..###../.#####./#######/..###../..###../..###../..###..")
g("\x01", "#####/#####/#####/#####/#####/#####/#####")

# The engine draws its own menu (F5) and pause bar in font number 1, which is
# this font. The menu needs four more shapes: a piece of slider track (sixteen
# make one slider), the slider's knob, and the arrows that scroll saved games.
g("\x0b", "..../..../..../####/..../..../....")
g("\x0c", ".##./####/####/####/####/####/.##.")
g("\x18", "...#.../..###../.#####./#######/..###../..###../..###..")
g("\x19", "..###../..###../..###../#######/.#####./..###../...#...")

def glyph_canvas(ch, outline):
    rows = G.get(ch)
    if rows is None:
        return None
    w = len(rows[0])
    if not outline:
        c = Canvas(w + 1, ROWS, 0)          # one column of spacing
        for y, r in enumerate(rows):
            for x, v in enumerate(r):
                if v == "#":
                    c.d[y][x] = 1
        return c
    c = Canvas(w + 2, ROWS + 2, 0)
    for y, r in enumerate(rows):
        for x, v in enumerate(r):
            if v == "#":
                for dy in (0, 1, 2):
                    for dx in (0, 1, 2):
                        if c.d[y + dy][x + dx] == 0:
                            c.d[y + dy][x + dx] = 2
    for y, r in enumerate(rows):
        for x, v in enumerate(r):
            if v == "#":
                c.d[y + 1][x + 1] = 1
    if ch == " ":
        c = Canvas(4, ROWS + 2, 0)
    return c

PAL = [(0, 160, 0), (255, 255, 255), (0, 0, 0), (0, 0, 120), (255, 0, 0)]
BORDER = 4

def sheet(outline):
    cell_h = ROWS + (2 if outline else 0)
    per_row, pitch_x, pitch_y = 16, 14, cell_h + 4
    cv = Canvas(per_row * pitch_x + 4, 16 * pitch_y + 4, 0)
    for code in range(256):
        gc = glyph_canvas(chr(code), outline)
        x0 = 2 + (code % per_row) * pitch_x
        y0 = 2 + (code // per_row) * pitch_y
        w = gc.w if gc else 0
        cv.rect(x0, y0, w + 2, cell_h + 2, BORDER)
        if gc:
            cv.blit(gc, x0 + 1, y0 + 1)
    return cv

def text_canvas(text, outline, scale_pal=None):
    """Render a string for previews."""
    glyphs = [glyph_canvas(c, outline) for c in text]
    w = sum(gc.w for gc in glyphs if gc)
    out = Canvas(w + 2, ROWS + 2, 0)
    x = 0
    for gc in glyphs:
        if gc:
            out.blit(gc, x, 0, transparent=0)
            x += gc.w
    return out

def main():
    d = os.path.join(ROOT, "fonts")
    write_bmp8(os.path.join(d, "talk.bmp"), sheet(True), PAL)
    write_bmp8(os.path.join(d, "ui.bmp"), sheet(False), PAL)
    lines = ["The quick brown fox jumps over the lazy dog.",
             "SPHINX OF BLACK QUARTZ, JUDGE MY VOW! 0123456789",
             "Give Open Close  Pick up Look at Talk to  Use Push Pull",
             "\"Stay away from the water,\" he said; (why?) #$%&'*+-/:<=>@[\\]^_`{|}~",
             "\u00a1Se\u00f1or! Oficina de Tel\u00e9grafos, M\u00e9rida, Yucat\u00e1n. \u00bfQu\u00e9?",
             "Ram\u00edrez, Rend\u00f3n. A sus \u00f3rdenes. Ping\u00fcino. NI\u00d1O, a\u00f1o.",
             "M\u00c9RIDA, YUCAT\u00c1N. \u00cdNDICE \u00daLTIMO N\u00daMERO CAMI\u00d3N \u00c1\u00c9\u00cd\u00d3\u00da AEIOU"]
    prev = Canvas(330, len(lines) * 24 + 4, 3)
    for i, line in enumerate(lines):
        prev.blit(text_canvas(line, True), 2, 2 + i * 24, transparent=0)
        prev.blit(text_canvas(line, False), 2, 14 + i * 24, transparent=0)
    write_png(os.path.join(ROOT, "preview_font.png"), prev, PAL, scale=3)
    print("fonts written")

if __name__ == "__main__":
    main()
