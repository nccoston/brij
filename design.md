# BRIJ and the Long Wave (working title)

A 1930s pulp mystery adventure in real SCUMM v6, built with ScummC and played in ScummVM.
An homage to the shape of *Indiana Jones and the Fate of Atlantis*, with original characters and story.

## Premise

**Brij** runs a radio repair shop on the Santa Monica pier, October 1936.
Both parents are missing.

- **Father.** From Washington, DC; family from Detroit. Last seen in the Yucatan. Last message: a telegram from Merida, March 1936: *FOUND IT STOP NOT WHAT WE THOUGHT STOP TELL YOUR MOTHER STAY AWAY FROM THE WATER STOP*.
- **Mother.** From New Zealand; family from Jaipur. Last seen in Ireland. Last message: a letter postmarked Sligo, February 1936.
- They met in Singapore in 1911.

Every night at 3:10 a.m., Brij's set picks up a keyed signal at the bottom of the band, from due south. Four groups, not Morse. That signal is the thread that pulls Brij around the world.

## Places the premise implies

Santa Monica (start), the Yucatan, Ireland, Singapore, Jaipur, Detroit, Washington DC, New Zealand.

## Structure (Fate of Atlantis shape)

1. **Act I: Santa Monica.** Establish Brij, the shop, the signal, the two pins. Ends with a reason to leave and a choice of first destination.
2. **Act II: three paths.** After a hub decision, the player commits to one of three routes through the middle of the game. They cross the same places in different orders with different puzzles, and reconverge before Act III.
   - **Team:** Brij travels with a partner (to be designed) and puzzles lean on two-person cooperation and dialogue.
   - **Wits:** Brij alone, puzzles lean on radio, codes, maps, and talking his way past people.
   - **Fists:** Brij alone, more physical, more chases, some simple confrontations.
3. **Act III:** Both parents' trails converge on the source of the signal.

## Act I as built (milestone 2)

Cast: **Augustin Reyes**, radio engineer from Guadalajara by way of Ensenada, who has been on the pier every night with a suitcase receiver listening to the same signal. He is the seed of the Team path.

Puzzle chain:
1. Use the radio: the signal is there but too faint to copy. Brij needs a real antenna.
2. Talk to Augustin on the pier. He has two hundred feet of copper wire but wants proof Brij is "in this, not just curious".
3. Pick up Dad's telegram in the workshop. Give it to Augustin. He recognises "stay away from the water" as the signal's third group and hands over the wire.
4. Use the wire with the radio: the antenna goes over the roof.
5. Use the radio again: the signal comes in clear. Two groups are a position, 20 41 N 89 07 W, in the Yucatan. The third group is Dad's warning. The fourth group is unreadable. Brij gets the **signal log**.
6. Tell Augustin. His cousin runs a freighter out of San Pedro. Thursday at dawn. End of Act I.

Open threads planted: the fourth group (an alphabet nobody has yet), Mum's Sligo letter, and Augustin's line "or your father was saying what the signal said".

## Rules we keep from Lucas

- No deaths. No dead ends. Every puzzle has a fair clue.
- Nine verbs: Give, Open, Close, Pick up, Look at, Talk to, Use, Push, Pull. Right-click is the smart default.
- Dialogue trees with real choices, some of which matter later.
- One signature artifact puzzle with a physical manipulation feel, like the Lost Dialogue and the orichalcum beads.

## Art, interface and sound (milestone 3)

North star: the VGA look of Fate of Atlantis and Last Crusade. Painted backgrounds reduced to 320x200 with per-room palettes and dithering, a flat bordered verb panel, crisp outlined speech text, a travel map with red route lines, occasional close-up "camera" rooms.

**Sources.** High-resolution art lives in `paintings/`, generated with Magnific from prompts in the idiom "pixel art background for a 1992 LucasArts VGA point-and-click adventure, hand-painted 256-colour style, visible dithering, no people, no text". Room edits (night relight, adding the suitcase receiver, end-card lettering) were done by reference-editing the first painting, which keeps composition. Sprites come from one sheet per character on a flat key colour: 4 rows of 6 poses for Brij, 1 row of 6 for Augustin.

**Pipeline.** `make art` runs three tools:
- `tools/font.py` writes the hand-drawn pixel font as `fonts/talk.bmp` (outlined, speech) and `fonts/ui.bmp` (plain, panel and dialogue choices).
- `tools/art.py` slices sprite sheets (hero 64 px tall, 31 colours each), imports rooms (crop to 320:144, 160-colour median-cut palette, Floyd-Steinberg at 80%), builds icons, the panel, walk boxes with scale slots, and previews. `python3 tools/art.py debug` also writes overlays of hotspots and walk boxes.
- `tools/audio.py` converts `audio/*.mp3` to 8-bit 22 kHz mono VOC in `sounds/`.

**Palette contract, every room.** 0 black; 1-15 interface; 16-175 the room's own colours; 176-191 inventory icons; 192-223 Augustin; 224-255 Brij.

**Panel grid.** Sentence strip y 144-151. Verbs 3x3 cells of 48x16 from x 0. Scroll arrows x 144-159. Inventory 4x2 cells of 40x24 from x 160. Icons are drawn by the engine in 8-pixel strips and ScummC wants icon heights in multiples of 8, so everything sits on an 8-pixel grid and each icon carries its own cell border.

**Sound.** Music and effects were generated with ElevenLabs (flow "Brij and the Long Wave: music and effects"). SCUMM v6 digital sound is 8-bit Sound Blaster audio and does not loop, so `ResRoom::soundWatch` restarts the current music and ambience when they end. `ResRoom::playMusic(snd)` and `ResRoom::playAmbience(snd)` switch them; rooms call both on entry. Cues: title theme, workshop underscore, pier nocturne plus waves, act finale; effects for radio tuning, the signal, door, pick-up, antenna wire, pencil.

## Technical notes

- 320x200. Rooms are 320x144, the interface takes the bottom 56 lines.
- Actors are 48x72 frames with feet on the bottom row. The pier uses scale slots so Brij shrinks toward the shop door; the workshop is unscaled.
- Object images: x and w multiples of 8, heights multiples of 8. Objects painted over a room declare `trans = 0`.
- Walk boxes and scale slots are defined in `tools/art.py`.
- Build: `make tentacle` masks the game as Day of the Tentacle so stock ScummVM will run it. `scummvm -b 1 brij` boots into the workshop, `-b 2` shows the end card.
- ScummC gotchas: no string literals as script arguments; no empty script bodies; no trailing `//` comments on `#define` lines; `cutscene(1)` hides verbs without restoring them.

## Milestones

- [x] M1: engine proof. Title, workshop, pier, one item, walk, talk, look. Placeholder art.
- [x] M2: Act I script. Augustin, a dialogue tree, the telegram/wire/antenna chain, the signal log, an end-of-act card. Built and play-tested end to end 2026-09-13.
- [x] M3: FoA look and sound. Painted night rooms, sliced character sprites, title and end card, clean pixel font, 8-pixel-grid verb panel, larger inventory icons, music and effects. Done 2026-11-23. Still open: travel map room, more walk frames, an ear-check of the mix.
- [ ] M4: the hub and the three-path decision.
- [ ] M5: browser edition. Build ScummVM's WebAssembly port with only the SCUMM engine, bundle the same `tentacle.000/.001`, host as a static site.
