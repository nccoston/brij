# Brij and the Long Wave

**[Play it in the browser](https://nick-coston.com/brij/)**

<img src="docs/screenshot.png" alt="Brij in his radio repair shop on the Santa Monica pier, 1936" width="640">

An original 1930s pulp mystery adventure written for the real SCUMM engine.
It compiles to SCUMM v6 bytecode with [ScummC](https://github.com/AlbanBedel/scummc)
and runs in stock [ScummVM](https://www.scummvm.org/). The look and structure
honour *Indiana Jones and the Fate of Atlantis*; the story, characters, and art
are original.

Brij runs a radio repair shop on the Santa Monica pier in 1936. His parents went
to Ireland and then the Yucatan, and have not been heard from since. Every night
at ten past three his set picks up a signal that shouldn't exist.

The game opens with a knock on the shop door. It is Johannes, Dad's oldest
friend, and his son Cyrus, who is Brij's friend from the moment they meet. A
Ferris wheel stands at the end of the pier, and the two of them can ride it.

The signal leads from the pier to a telegraph office in Merida, a cenote in the
Yucatan where Mum and Dad are, a pub in Sligo, the camp they left at Carrowmore,
a study in Washington, a factory in Detroit, a cable station in Singapore, the
Jantar Mantar in Jaipur and a sea cave in New Zealand. As in Fate of Atlantis,
the player chooses one of three ways through the middle of the game: Team
(Cyrus comes along), Wits or Fists. The places are the same on every path, and
each person who stands in Brij's way has a different solution on each one.

There are fist fights and three chases, and on the Fists path an arm-wrestle.
All of them can be lost.

It is a complete short adventure: 24 painted screens, a dozen characters, about
an hour of play.

See `design.md` for the story, puzzles, art direction, and technical notes.

## Layout

- `*.scc`, `*.sch`  game scripts and headers (ScummC language)
- `costumes/`       actor costume definitions
- `paintings/`      high-resolution source art: room paintings, sprite sheets, icon sheet
- `audio/`          source music and effects (mp3)
- `graphics/`, `sounds/`, `fonts/`  engine-ready assets built from the sources
- `tools/art.py`    paintings and sprite sheets to rooms, costumes, icons, walk boxes
- `tools/font.py`   the hand-drawn pixel font
- `tools/audio.py`  mp3 to 8-bit VOC
- `tools/gfx.py`    shared helpers: palette contract, BMP/PNG/box writers, verb panel
- `tools/script.py` every line of dialogue out to `script.txt` and back in
- `docs/`           the picture at the top of this page
- `Makefile`        `make art` rebuilds assets, `make tentacle` builds the game
- `web-src/`, `tools/web.sh`, `web/`  the browser edition (see below)

## Building

Requires a built ScummC (`scc`, `sld`, `cost`, `char`). Set `BIN` in the
Makefile or pass it: `make BIN=/path/to/scummc/bin tentacle`. Then add the
folder containing `tentacle.000` and `tentacle.001` to ScummVM; it is detected
as Day of the Tentacle, which is the documented way to run ScummC games.

ScummC needs one fix first: `tools/scummc-cycle-ids.patch` (apply it in the
ScummC source with `git apply`, then rebuild `scc`). Without it the compiler
writes each colour cycle's number from memory it has already freed, so water
and fire stand still, and now and then a room gets a number ScummVM refuses
("Invalid color cycle index"), which is how the title screen once went live
broken. `python3 tools/checkbuild.py` checks a build for this, and
`tools/web.sh` runs it before packing.

Boot parameters jump to any point for testing (`scummvm -b 1 <target>` is the
workshop without the intro; the full table is in `design.md`). Adding 1000
makes the game play itself: `-b 1109`, `-b 1209` and `-b 1309` run the Team,
Wits and Fists paths from the end of Act I to the ending. Scenes after the
path choice take the path as a first digit: `-b 123` is the ending on the Team
path.

## Browser edition

`web/` is the whole game as a static website: open `index.html` from any web
server and it plays in the browser. It is ScummVM itself compiled to
WebAssembly with only the SCUMM v0-v6 engine, plus the same `tentacle.000` and
`tentacle.001` the desktop version uses.

- `web-src/index.html` is our start page (title picture, how to play, loading
  bar). It starts ScummVM straight into the game.
- `sh tools/web.sh` rebuilds `web/` after `make tentacle`. It copies the
  compiled engine from `~/scumm/deps/scummvm-src/build-emscripten`, the game
  data, a `scummvm.ini`, and the `index.json` listings ScummVM uses to read
  folders over HTTP.
- To host it, serve `web/` as a static site with no build step. It works from
  any folder of a site: ScummVM asks for `/data/...`, and the start page
  redirects those requests to `data/...` beside itself.
- It is published at nick-coston.com/brij/. `sh tools/site.sh` copies `web/`
  into that site's repo (`~/Documents/GitHub/nick-coston/brij/`); commit and
  push there to update it.
- To try it on this Mac: `python3 -m http.server 8765 --directory web`, then
  open `http://localhost:8765`.

The engine was built from ScummVM `v2026.3.0` with its own script:

    cd ~/scumm/deps/scummvm-src
    PATH=~/scumm/brij/tools/bin:$PATH ./dists/emscripten/build.sh build \
        --disable-all-engines --enable-engine=scumm

That script downloads Emscripten SDK 4.0.10 into `dists/emscripten/` (on macOS,
fetch and unpack the SDK tarball by hand first, since the script uses `wget`).
`tools/bin` holds two small stand-ins macOS lacks: `nproc`, and a
`pkg-config` that reads the SDK's `.pc` files.

Adding `#-b 1109 -d 0 --talkspeed=255` to the address runs the Team autoplay in the browser;
`TEST` lines appear in the browser console.

## Licensing

ScummVM is free software under the GNU GPL (version 3 or later). The copy in
`web/` is unmodified ScummVM 2026.3.0; its licence is in `web/doc/COPYING` and
its source is at https://github.com/scummvm/scummvm/tree/v2026.3.0.


The interface scaffolding in `common.scc`, `verbs.scc`, and `dialog.scc` is
adapted from ScummC's OpenQuest example (GPL-2.0, Alban Bedel and Gerrit
Karius), so the scripts are GPL-2.0. The story, characters, and artwork are
copyright the author. Art was generated with Magnific and music and effects with
ElevenLabs, directed and processed for this project.
