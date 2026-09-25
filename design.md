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

## Art direction and pipeline (milestone 3)

North star: the VGA look of Fate of Atlantis and Last Crusade. Painted backgrounds reduced to 320x200 with per-room 256-colour palettes and dithering, warm beige bordered verb panel, chunky outlined text, a hand-drawn travel map with red route lines, occasional close-up "camera" rooms.

Palette contract for every room:
- 0 black, 1-15 UI colours (panel beige 13/14/15, verb grey 2, highlight yellow 6, sentence cyan 9, Brij text yellow 6, Augustin text cyan 9)
- 16-191 the room's own 176 colours, chosen by median cut from the painting
- 192-223 NPC costume block (Augustin), 224-255 Brij's costume

Pipeline: `python3 tools/importbg.py painting.png roomname` trims borders, centre-crops to 320:144, resamples, builds the palette, Floyd-Steinberg dithers, and writes `graphics/rooms/roomname.bmp`, a `.pal.json`, and a preview PNG. Object images and masks for that room must be quantised against the same `.pal.json` (tool to come).

Where paintings come from: image generation from prompts written in the FoA idiom, or a commissioned painter. Prompt recipe: "1992 LucasArts VGA adventure game background, painted then pixelated, 320x200, wide 20:9 composition, eye-level camera, empty of characters, no text, strong single light source, [scene], [time of day and colour temperature]".

## Technical notes

- 320x200. Rooms are 320x144, the verb panel takes the bottom 56 lines.
- One master 256-color palette for every room (`tools/mkart.py`). Slots 224-255 belong to Brij's costume, 1-15 are UI colors, 16-223 are thirteen 16-step ramps.
- Object images: x, y, w, h must be multiples of 8.
- Walk boxes are generated by `tools/mkart.py` (no GTK box editor needed).
- Build: `make tentacle` masks the game as Day of the Tentacle so stock ScummVM will run it.

## Milestones

- [x] M1: engine proof. Title, workshop, pier, one item, walk, talk, look. Placeholder art.
- [x] M2: Act I script. Augustin, a dialogue tree, the telegram/wire/antenna chain, the signal log, an end-of-act card. Built and play-tested end to end 2026-09-13.
- [~] M3: FoA look. Done: bordered beige verb panel, colour contract, painting importer, `scummvm -b 1 brij` boots straight into the workshop for testing. To do: paintings for workshop and pier, object/mask quantiser, chunky outlined font, travel map room.
- [ ] M4: the hub and the three-path decision.
