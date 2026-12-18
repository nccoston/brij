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

SRCS = common.scc verbs.scc dialog.scc actors.scc inventory.scc workshop.scc pier.scc \
       map.scc merida.scc cenote.scc pub.scc cairn.scc study.scc factory.scc cable.scc \
       jantar.scc cove.scc cave.scc seabed.scc office.scc party.scc ending.scc fight.scc rail.scc bike.scc flight.scc wheel.scc
OBJS = $(SRCS:.scc=.roobj)
CHARS = talk.char ui.char
SOUNS = knock.soun title_mystery.soun voyage_theme.soun ending_theme.soun workshop_night.soun \
        pier_nocturne.soun yucatan.soun ireland.soun cities.soun singapore.soun jaipur.soun \
        storm_music.soun finale.soun chase.soun waves.soun storm.soun drips.soun pubfire.soun \
        radio_tune.soun signal.soun door.soun pickup.soun wire.soun pencil.soun telegraph.soun \
        whistle.soun fan.soun splash.soun vault.soun thump.soun click.soun cart.soun \
        bell_sa.soun bell_re.soun bell_ga.soun bell_pa.soun song.soun \
        nani_sa.soun nani_re.soun nani_ga.soun nani_pa.soun \
        brij_sa.soun brij_re.soun brij_ga.soun brij_pa.soun
NPCS = clerk dad maeve mum foreman tan nani hollister goon chasers riders flock boat floatplane
SOUN = $(BIN)/soun

all: brij.000

brij.000 brij.001 brij.sou: $(OBJS)
	$(SLD) -o brij $(OBJS)

tentacle.000 tentacle.001 tentacle.sou: $(OBJS)
	$(SLD) -o tentacle -key 0x69 $(OBJS)

# monster.sou only exists once the game has voice/sound resources
# The music tracks go beside the game too, where ScummVM looks for them.
TRACKS = $(notdir $(wildcard sounds/track*.wav))
tentacle: tentacle.000 tentacle.001 $(TRACKS)
	@[ -f tentacle.sou ] && cp tentacle.sou monster.sou || true

track%.wav: sounds/track%.wav
	cp $< $@

# The scripts are UTF-8; ScummC wants one byte a character. tools/latin1.py makes
# the copy that is compiled (see that file for which accented letters exist).
# (Every picture a room uses is compiled into it, so a changed picture rebuilds the rooms.)
GFX = $(wildcard graphics/*/*)
%.roobj: %.scc tools/latin1.py $(GFX) common.sch verbs.sch dialog.sch inventory.sch workshop.sch pier.sch actors.sch fight.sch brij_anim.sch johannes_anim.sch cyrus_anim.sch
	@mkdir -p .build
	python3 tools/latin1.py $< .build/$<
	$(SCC) -o $@ $(SCC_FLAGS) .build/$<

# extra dependencies: resources referenced at compile time
common.roobj: $(CHARS) $(SOUNS)
actors.roobj: brij.cost johannes.cost johannes_party.cost cyrus.cost $(NPCS:%=%.cost)

brij.cost brij_anim.sch: costumes/brij.scost $(wildcard graphics/brij/*.bmp)
	$(COST) -o brij.cost -I costumes -header brij_anim.sch -prefix brij_anim_ $<

johannes.cost johannes_anim.sch: costumes/johannes.scost $(wildcard graphics/johannes/*.bmp)
	$(COST) -o johannes.cost -I costumes -header johannes_anim.sch -prefix johannes_anim_ $<

johannes_party.cost: costumes/johannes_party.scost $(wildcard graphics/johannes/*.bmp)
	$(COST) -o johannes_party.cost -I costumes $<

cyrus.cost cyrus_anim.sch: costumes/cyrus.scost $(wildcard graphics/cyrus/*.bmp)
	$(COST) -o cyrus.cost -I costumes -header cyrus_anim.sch -prefix cyrus_anim_ $<

$(NPCS:%=%.cost): %.cost: costumes/%.scost
	$(COST) -o $@ -I costumes -header $*_anim.sch -prefix $*_anim_ $<

%.soun: sounds/%.voc
	$(SOUN) -o $@ -voc $<

# The music: a resource that only names a CD track (tools/audio.py writes it
# whole). ScummVM plays trackN.wav, copied in beside the game.
%.soun: sounds/%.cd
	cp $< $@

%.char: fonts/%.bmp
	$(CHAR) -ochar $@ -ibmp $<

art:
	python3 tools/font.py
	python3 tools/art.py
	python3 tools/audio.py

clean:
	rm -rf .build
	rm -f *.roobj *.cost *_anim.sch *.char *.soun brij.000 brij.001 brij.sou tentacle.000 tentacle.001 tentacle.sou monster.sou track*.wav

.PHONY: all tentacle art clean
