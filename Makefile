# BRIJ - build the game with ScummC.
#
#   make          -> brij.000 / brij.001 / brij.sou   (plain ScummC game)
#   make tentacle -> tentacle.* + monster.sou         (masked as DOTT so stock ScummVM runs it)
#   make art      -> regenerate placeholder graphics
#   make clean

SCUMMC ?= $(HOME)/scumm/scummc
BIN    ?= $(SCUMMC)/build.Mac-5078/arm64-darwin-clang-21.0.0-release

SCC  = $(BIN)/scc
SLD  = $(BIN)/sld
COST = $(BIN)/cost
CHAR = $(BIN)/char

SCC_FLAGS = -V 6 -I $(SCUMMC)/include -I . -R .

SRCS = common.scc verbs.scc dialog.scc actors.scc inventory.scc workshop.scc pier.scc
OBJS = $(SRCS:.scc=.roobj)
CHARS = vera-gui.char talk.char ui.char
SOUNS = title_theme.soun workshop_night.soun pier_nocturne.soun finale.soun waves.soun \
        radio_tune.soun signal.soun door.soun pickup.soun wire.soun pencil.soun
SOUN = $(BIN)/soun

all: brij.000

brij.000 brij.001 brij.sou: $(OBJS)
	$(SLD) -o brij $(OBJS)

tentacle.000 tentacle.001 tentacle.sou: $(OBJS)
	$(SLD) -o tentacle -key 0x69 $(OBJS)

# monster.sou only exists once the game has voice/sound resources
tentacle: tentacle.000 tentacle.001
	@[ -f tentacle.sou ] && cp tentacle.sou monster.sou || true

%.roobj: %.scc common.sch
	$(SCC) -o $@ $(SCC_FLAGS) $<

# extra dependencies: resources referenced at compile time
common.roobj: $(CHARS) $(SOUNS) verbs.sch actors.sch inventory.sch workshop.sch dialog.sch
verbs.roobj: verbs.sch
actors.roobj: brij.cost brij_anim.sch augustin.cost augustin_anim.sch actors.sch
workshop.roobj: brij_anim.sch workshop.sch pier.sch inventory.sch
pier.roobj: pier.sch workshop.sch inventory.sch dialog.sch augustin_anim.sch
inventory.roobj: inventory.sch pier.sch workshop.sch
pier.roobj: pier.sch workshop.sch
inventory.roobj: inventory.sch
dialog.roobj: dialog.sch verbs.sch

brij.cost brij_anim.sch: costumes/brij.scost $(wildcard graphics/brij/*.bmp)
	$(COST) -o brij.cost -I costumes -header brij_anim.sch -prefix brij_anim_ $<

augustin.cost augustin_anim.sch: costumes/augustin.scost $(wildcard graphics/augustin/*.bmp)
	$(COST) -o augustin.cost -I costumes -header augustin_anim.sch -prefix augustin_anim_ $<

%.soun: sounds/%.voc
	$(SOUN) -o $@ -voc $<

%.char: fonts/%.bmp
	$(CHAR) -ochar $@ -ibmp $<

art:
	python3 tools/font.py
	python3 tools/art.py
	python3 tools/audio.py

clean:
	rm -f *.roobj *.cost *_anim.sch *.char *.soun brij.000 brij.001 brij.sou tentacle.000 tentacle.001 tentacle.sou monster.sou

.PHONY: all tentacle art clean
