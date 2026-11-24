# Brij and the Long Wave

An original 1930s pulp mystery adventure written for the real SCUMM engine.
It compiles to SCUMM v6 bytecode with [ScummC](https://github.com/AlbanBedel/scummc)
and runs in stock [ScummVM](https://www.scummvm.org/). The look and structure
honour *Indiana Jones and the Fate of Atlantis*; the story, characters, and art
are original.

Brij runs a radio repair shop on the Santa Monica pier in 1936. Both his parents
are missing, one last seen in the Yucatan, one in Ireland, and every night at
ten past three his set picks up a signal that shouldn't exist.

The signal leads from the pier to a telegraph office in Merida, a cenote in the
Yucatan, a pub in Sligo, a dolmen at Carrowmore, a study in Washington, a
factory in Detroit, a cable station in Singapore, the Jantar Mantar in Jaipur
and a sea cave in New Zealand. As in Fate of Atlantis, the player chooses one
of three ways through the middle of the game: Team, Wits or Fists.

It is a complete short adventure: 16 rooms, 10 characters, about an hour of play.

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
- `Makefile`        `make art` rebuilds assets, `make tentacle` builds the game

## Building

Requires a built ScummC (`scc`, `sld`, `cost`, `char`). Set `BIN` in the
Makefile or pass it: `make BIN=/path/to/scummc/bin tentacle`. Then add the
folder containing `tentacle.000` and `tentacle.001` to ScummVM; it is detected
as Day of the Tentacle, which is the documented way to run ScummC games.

Boot parameters jump to any point for testing (`scummvm -b 1 <target>` is the
workshop without the intro; the full table is in `design.md`). Adding 1000
makes the game play itself: `-b 1109`, `-b 1209` and `-b 1309` run the Team,
Wits and Fists paths from the end of Act I to the ending.

## Licensing

The interface scaffolding in `common.scc`, `verbs.scc`, and `dialog.scc` is
adapted from ScummC's OpenQuest example (GPL-2.0, Alban Bedel and Gerrit
Karius), so the scripts are GPL-2.0. The story, characters, and artwork are
copyright the author. Art was generated with Magnific and music and effects with
ElevenLabs, directed and processed for this project.
