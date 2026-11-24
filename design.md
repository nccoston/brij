# BRIJ and the Long Wave

A 1930s pulp mystery adventure in real SCUMM v6, built with ScummC and played in ScummVM.
An homage to the shape of *Indiana Jones and the Fate of Atlantis*, with original characters and story.

## Premise

**Brij** runs a radio repair shop on the Santa Monica pier, October 1936.
Both parents are missing.

- **Dad.** From Washington, DC; family from Detroit. Last seen in the Yucatan. Last message: a telegram from Merida, March 1936: *FOUND IT STOP NOT WHAT WE THOUGHT STOP TELL YOUR MOTHER STAY AWAY FROM THE WATER STOP*.
- **Mum.** From New Zealand; family from Jaipur. Last seen in Ireland. Last message: a letter postmarked Sligo, February 1936.
- They met in Singapore in 1911.

Every night at 3:10 a.m., Brij's set picks up a keyed signal at the bottom of the band, from due south. Four groups, not Morse.

Mum and Dad are never given first names in the game. They are Mum and Dad.

## The secret

There are four ancient **bell-stones**, each with four bronze bars, in the Yucatan, at Carrowmore above Sligo, on the seabed off Singapore, and in a sea cave on the Wellington coast of New Zealand. They ring to each other through the oceans. Dad calls it **the Long Wave**.

- The fourth stone asks; the other three repeat. In 1936 they started ringing every night at ten past three.
- When a stone rings and nobody answers, the water near it rises. "Stay away from the water" meant all of it.
- Dad (cenote) and Mum (Carrowmore) have each stayed to damp a stone by answering it nightly with a field set. The signal Brij hears is Dad, counting on the stone's four notes.
- The unreadable fourth group is the stone's own question. The answer is a six-note song handed down Mum's family: **Sa Ga Re Pa Ga Sa**. Only Nani, in Jaipur, can hold the tune.
- **Hollister**, a Detroit radio tycoon who bought Grandpa's wireless works, thinks the stones are a transmitter. He means to drive them at fifty kilowatts and speak to every set on Earth. That would drown every harbour.
- To answer all four at once, the song must be struck on the fourth stone and carried by Grandpa's long-wave coil.

## Structure (Fate of Atlantis shape)

1. **Act I: Santa Monica.** Workshop and pier. Telegram, Augustin, wire, antenna, decode. Ends with the path choice.
2. **The choice.** Augustin asks how Brij means to do this:
   - **Team:** Augustin comes along. He is in every room, gives hints when spoken to, and solves one problem per place in his own way.
   - **Wits:** Brij alone, thinking round people.
   - **Fists:** Brij alone, leaning on things.
3. **The travel map.** Pins appear as Brij learns where to go; a red line draws the route.
4. **The middle.** Same places on every path; the three people who stand in Brij's way each have three solutions.
5. **The end.** New Zealand: build the family set, face Hollister, play the song.

### Places and puzzles

| Place | Who | What Brij needs | Team | Wits | Fists |
|---|---|---|---|---|---|
| Merida telegraph office | the clerk | Dad's held mail (map to the cenote) | Augustin trades radio valves | get the clerk's back turned, then key a wire on the office loop | pull the fan chain |
| Cenote | Dad | the truth, and his notebook | | | |
| Brennan's pub, Sligo | Maeve | where Mum is camped | Augustin once heard her sing on 2RN | mend her wireless with a tube from the workshop | arm-wrestle her |
| Carrowmore | Mum | the three errands, and a letter for Mr. Tan | | | |
| Dad's study, Washington | | strongroom key: press Singapore on the globe ("where we met") | | | |
| Detroit works | the foreman | Grandpa's long-wave coil (key opens the strongroom) | Augustin the insurance inspector | blow the lunch whistle early | shove the hand truck |
| Cable station, Singapore | Mr. Tan | the bearing: give the letter, then pencil-rub the page under the one that was cut out | | | |
| Jantar Mantar, Jaipur | Nani | the song: bring her the Singapore photograph from the workshop wall | | | |
| Cove, New Zealand | | put the coil in the coastwatcher's set | | | |
| Sea cave | Hollister | get him away from the stone | Augustin overloads his carrier from the set | talk him into putting his headphones on, then ring a bar | push him in the water |

Then the artifact puzzle: four bars, longest lowest. Sa Ga Re Pa Ga Sa is bars 1, 3, 2, 4, 3, 1. A wrong note starts the song again.

Unlocks: Ireland after Dad; Washington, Detroit, Singapore and Jaipur after Mum; New Zealand once Brij has the coil, the bearing and the song.

**Hints.** Reading the signal log, or talking to Augustin (anywhere on the Team path, on the pier otherwise), says what to do next.

## Rules we keep from Lucas

- No deaths. No dead ends. Every puzzle has a fair clue, and every room can be left and come back to.
- Nine verbs: Give, Open, Close, Pick up, Look at, Talk to, Use, Push, Pull. Right-click is the smart default.
- Dialogue trees with real choices.
- One signature artifact puzzle with a physical feel.

## Art, interface and sound

North star: the VGA look of Fate of Atlantis and Last Crusade. Painted backgrounds reduced to 320x200 with per-room palettes and dithering, a flat bordered verb panel, crisp outlined speech text, a travel map with red route lines.

**Sources.** High-resolution art lives in `paintings/`, generated with Magnific from prompts in the idiom "pixel art background for a 1992 LucasArts VGA point-and-click adventure, hand-painted 256-colour style, visible dithering, no people, no text". Edits (night relight, the saloon-style pier sign, the sunrise ending) were done by reference-editing an existing painting, which keeps composition. Each character is one sheet on a flat green key: 4 rows of 6 poses for Brij, 6 for Augustin, 4 for everyone else.

**Pipeline.** `make art` runs three tools:
- `tools/font.py` writes the hand-drawn pixel font as `fonts/talk.bmp` (outlined, speech) and `fonts/ui.bmp` (plain, panel and dialogue choices).
- `tools/art.py` is data-driven: `ROOMS` lists each painting with its walk boxes, scale slots, furniture masks and local character; `CAST` lists character heights; `MAP_PLACES` lists the map pins. It slices sprite sheets, imports rooms (crop to 320:144, median-cut palette, Floyd-Steinberg at 80%), builds icons and the panel, and writes previews. `python3 tools/art.py debug` also writes overlays of hotspots and walk boxes read from the room scripts.
- `tools/audio.py` converts `audio/*.mp3` to 8-bit 22 kHz mono VOC in `sounds/`, and synthesises the four bronze-bar notes and the song.

**Palette contract, every room.** 0 black; 1-15 interface; 16-127 the room's own colours; 128-159 inventory icons; 160-191 the one local character of that room; 192-223 Augustin; 224-255 Brij.

**Panel grid.** Sentence strip y 144-151. Verbs 3x3 cells of 48x16 from x 0. Scroll arrows x 144-159. Inventory 4x2 cells of 40x24 from x 160. Everything sits on an 8-pixel grid.

**Sound.** Music and effects were generated with ElevenLabs. SCUMM v6 digital sound is 8-bit Sound Blaster audio and does not loop, so `ResRoom::soundWatch` restarts the current music and ambience when they end. Rooms call `ResRoom::playMusic(snd)` and `ResRoom::playAmbience(snd)` on entry. Title: a slow, smoky 1936 big-band mystery. Map: the orchestral voyage theme. Each region has its own gentle loop. Ending: a celebration.

## Technical notes

- 320x200. Rooms are 320x144, the interface takes the bottom 56 lines.
- Room changes go through `ResRoom::goRoom(dest)` (fade to black, switch, fade in). Playable rooms start with `ResRoom::enterPlace()`.
- Each room places its own people in its entry script and points `actorObject[who]` at the object that answers verbs for them. Giving (or using) an item on a person calls the `GivenTo` verb on that object.
- People behind counters ignore walk boxes and are clipped by z-plane 1 (`mask` rectangles in `tools/art.py`).
- Story state is a handful of global bits in `common.sch` (`gotBundle`, `foundDad`, `knowsCairn`, `foundMum`, `gotKey`, `gotCoil`, `gotBearing`, `gotSong`, `builtSet`, `hollisterGone`) plus `gPath` and `gPlace`.
- Build: `make tentacle` masks the game as Day of the Tentacle so stock ScummVM will run it.
- ScummC gotchas: no string literals as script arguments; no empty script bodies; no trailing `//` comments on `#define` lines; `#define` takes no arguments; no `%` operator; `room` is a reserved word; objects and local scripts must be declared before they are used; `cutscene(1)` hides verbs without restoring them.

### Testing

Boot parameters (`scummvm -b N brij`):

| N | Starts at |
|---|---|
| 1 | the workshop, skipping title and intro |
| 2 | the end-of-act card |
| 9 | the pier, ready for the end of Act I |
| P10 to P21 | later points on path P (1 team, 2 wits, 3 fists): 10 map, 11 Merida, 12 cenote, 13 pub, 14 Carrowmore, 15 study, 16 works, 17 cable station, 18 Jaipur, 19 cove, 20 cave, 21 ending |
| 1000 + any of the above | **autoplay**: every room's `selfTest` script does what a player would. `-b 1109`, `-b 1209` and `-b 1309` play each whole path from the end of Act I and print `TEST` lines as they go. |

## Milestones

- [x] M1: engine proof.
- [x] M2: Act I script.
- [x] M3: FoA look and sound.
- [x] M4: the whole game. Path choice, travel map, ten more locations, eight more characters, the song puzzle, the ending. Autoplay test of all three paths.
- [x] M5: browser edition. ScummVM's WebAssembly port with only the SCUMM engine, the same `tentacle.000/.001`, and our own start page, packed into `web/` by `tools/web.sh` (see README).
- [ ] Host `web/` as a static site.
- [ ] Polish: more walk frames, animated set pieces, an ear-check of the sound mix.
