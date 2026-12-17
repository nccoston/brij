/* BRIJ - shared declarations.
 * Interface scaffolding adapted from ScummC's OpenQuest example
 * (GPL-2.0, Alban Bedel / Gerrit Karius). Game content is original.
 */

// The nine Fate-of-Atlantis verbs
verb Give,   Open,   Close;
verb PickUp, LookAt, TalkTo;
verb Use,    Push,   Pull;

verb WalkTo, WalkToXY;

// pseudo verbs used as object callbacks
verb UsedWith;
verb InventoryObject;
verb Icon, Preposition, SetBoxes;
// sent to a person's object when something is given to them (objB is the item)
verb GivenTo;

bit verbsOn, cursorOn, cursorLoaded;
int sntcVerb, sntcObjA, sntcObjADesc, sntcObjB, sntcObjBDesc;
int* invObj;

// The sentence line
verb SntcLine;

// Inventory slots and arrows
verb invSlot0 @ 100, invSlot1 @ 101, invSlot2 @ 102, invSlot3 @ 103,
     invSlot4 @ 104, invSlot5 @ 105, invSlot6 @ 106, invSlot7 @ 107;
verb invUp, invDown;
// the picture of the panel itself, behind the nine verbs
verb backgroundVerb;
int invOffset;
#define INVENTORY_COL   4
#define INVENTORY_LINE  2
#define INVENTORY_SLOTS (INVENTORY_COL*INVENTORY_LINE)

// Interface colours (fixed palette slots, see tools/gfx.py)
#define VERB_COLOR       15
#define VERB_HI_COLOR    6
#define VERB_DIM_COLOR   11
#define VERB_BACK_COLOR  13
#define SNTC_COLOR       9

// Object classes
class Openable, Pickable, Person;
// Low: Brij goes down on one knee to reach it. NoHands: he doesn't reach for
// it at all (ways out, and things whose own script moves him).
// Paper: something in his pockets that he holds up to read.
// Front: a small thing that lies in front of somebody (Mr. Tan's ledger). The
// pointer finds it even where that person's picture overlaps it.
class Low, NoHands, Paper, Front;

// Preposition inserted between verb and second object ("to", "with")
char *sntcPrepo;

// set by a boot parameter to skip title and intro (scummvm -b 1)
bit skipIntro;

// actor -> object mapping for actors that respond to verbs
int *actorObject;

// actor -> 1 while a script holds them in a pose, so that talking doesn't
// swap the pose for a talking picture (see ResRoom::pose)
int *posed;

// Brij's extra animations (costumes/brij.scost), for ResRoom::pose
#define BRIJ_REACH      6
#define BRIJ_REACH_UP   7
#define BRIJ_CROUCH     8
#define BRIJ_REACH_BACK 9
#define BRIJ_READ       10
#define BRIJ_STARTLED   11
#define BRIJ_CLIMB      12
#define BRIJ_PUSH       13
#define BRIJ_PULL       14
#define BRIJ_STRIKE     15
#define BRIJ_SING       16
// The clerk's (costumes/clerk.scost)
#define CLERK_BACK      6
#define CLERK_SEARCH    7
#define CLERK_PANIC     8
#define CLERK_GIVE      9
// Hollister going into the sea (costumes/hollister.scost)
#define HOLLISTER_STAGGER  6
#define HOLLISTER_FALL     7
#define HOLLISTER_SPLASH   8
#define HOLLISTER_SPLUTTER 9
#define HOLLISTER_FIST     10
#define HOLLISTER_ROPE     11
// animateActor numbers the engine gives a meaning to
#define ANIM_WALK       2
#define ANIM_STAND      252
#define FACE_WEST       248
#define FACE_EAST       249
#define FACE_SOUTH      250
#define FACE_NORTH      251

// Actors
actor brij;
#define BRIJ_COLOR      11
#define BRIJ_DIM_COLOR  3

// Cyrus, Johannes's son and Brij's friend: the one who travels with Brij on
// the Team path
actor cyrus;
#define CYRUS_COLOR     9
#define BRIJ_TALK_COLOR 6

// The rest of the cast, with their speech colours
actor clerk;
actor dad;
actor maeve;
actor mum;
actor foreman;
actor tan;
actor nani;
actor hollister;
// Hollister's man: any of the Detroit gentlemen in grey hats (Fists path)
actor goon;
#define GOON_COLOR      3
// Johannes, Cyrus's father and Dad's oldest friend, never leaves the pier. There
// is no actor to spare for him, so on the pier and at the party at the end
// Hollister's man (who is never in either place) wears his costume: see
// Actors::homeCast. Everywhere else "johannes" must not be used.
#define johannes goon
#define JOHANNES_COLOR  7
// Two of them on a handcar (the plantation railway)
actor chasers;
// The engine has room for twelve actors and these are all twelve. The scenes
// with no verbs borrow two who are never there: see Actors::bikeCast.
#define CLERK_COLOR     7
#define DAD_COLOR       10
#define MAEVE_COLOR     12
#define MUM_COLOR       4
#define FOREMAN_COLOR   2
#define TAN_COLOR       1
#define NANI_COLOR      8
#define HOLLISTER_COLOR 5

// ---------------------------------------------------------------- story state
// Which way Brij chose to travel at the end of Act One
int gPath;
#define PATH_TEAM  1
#define PATH_WITS  2
#define PATH_FISTS 3

// Where Brij is on the travel map
int gPlace;
#define PLACE_HOME       0
#define PLACE_YUCATAN    1
#define PLACE_IRELAND    2
#define PLACE_WASHINGTON 3
#define PLACE_DETROIT    4
#define PLACE_SINGAPORE  5
#define PLACE_JAIPUR     6
#define PLACE_NEWZEALAND 7

bit gotBundle, foundParents, knowsTube, knowsCairn, foundNotes;
bit gotKey, gotCoil, gotBearing, gotSong, builtSet, hollisterGone;
// the handcar ride from Merida to the cenote has been done (rail.scc)
bit rodeRail;
bit rodeBike;
bit flewBoat;
// set while somebody is wearing a costume that is not their own (Actors::usualCast)
bit borrowed;


// ------------------------------------------------------------------ autoplay
// scummvm -b 1PNN brij plays the game by itself on path P from point NN
// (see main). Every room has a selfTest script that does what a player
// would; these are the waits they share.
int gTest, gPick;

// The finale: 0 while the game is being played, then counts up through the
// closing scenes (see cave.scc, and finaleShot in the rooms it visits).
int gFinale;

// How many times the song has gone wrong at the fourth stone. After a few,
// Brij's scribble of the song says which bars to strike.
int gSongMisses;

// Where the last scene has got to (see strike in cave.scc): 0 the first two
// notes, 1 the first four, 2 Hollister's transmitter is howling, 3 all six.
int gClimax;

// Who sings (see ResRoom::singSong).
#define VOICE_NANI 0
#define VOICE_BRIJ 1

// The opening: 0 normally, 1 to 4 while the four stones are shown ringing
// before the game starts (see introShot in the rooms it visits).
int gIntro;
#define T_SETTLE delay(40); do breakScript() while(isScriptRunning(VAR_SENTENCE_SCRIPT) || !cursorOn || !verbsOn || VAR_HAVE_MSG)
#define T_PICK do breakScript() until(selectedSentence == -1 && numActiveDialog > 0); delay(10); selectedSentence = gPick; breakScript()

// Rooms
room Title;
room EndCard;
room Map;
room Merida;
room Cenote;
room Pub;
room Cairn;
room Study;
room Factory;
room Cable;
room Jantar;
room Cove;
room Cave;
room Seabed;
room Rail;
room Bike;
room Flight;
room Cockpit;
room Ditch;
room Office;
room Party;
room Ending;
room Wheel {
    script speaker(int colour);
}
room WheelDawn;

// Music and ambience that should keep looping (0 for none)
int musicSnd, ambienceSnd;

// ResRoom is pinned to room number 26, and nobody ever walks into it. The
// game runs in ScummVM disguised as Day of the Tentacle, and ScummVM carries a
// fix for that game's "can't get the teeth" bug: every time room 26 is entered
// it reads bit variable 69. We have fewer bit variables than that, so whichever
// of our rooms happened to be number 26 stopped the game when Brij walked in
// ("variable 69 is out of bounds"). It was the pier, once.
room ResRoom @ 26 {
    // ScummVM also sets bit variable 352 as that game starts (its copy
    // protection). This one exists so that there are that many: see main.
    bit dottPad @ 359;

    chset chtest;
    chset dialogCharset;

    sound titleMusic;
    sound voyageMusic;
    sound endingMusic;
    sound workshopMusic;
    sound pierMusic;
    sound yucatanMusic;
    sound irelandMusic;
    sound cityMusic;
    sound singaporeMusic;
    sound jaipurMusic;
    sound stormMusic;
    sound finaleMusic;
    sound chaseMusic;
    sound wavesSnd;
    sound stormSnd;
    sound dripsSnd;
    sound pubSnd;
    sound tuneSnd;
    sound signalSnd;
    sound doorSnd;
    sound knockSnd;
    sound pickupSnd;
    sound wireSnd;
    sound pencilSnd;
    sound telegraphSnd;
    sound whistleSnd;
    sound fanSnd;
    sound splashSnd;
    sound vaultSnd;
    sound thumpSnd;
    sound clickSnd;
    sound cartSnd;
    sound bellSaSnd;
    sound bellReSnd;
    sound bellGaSnd;
    sound bellPaSnd;
    sound songSnd;
    sound naniSaSnd;
    sound naniReSnd;
    sound naniGaSnd;
    sound naniPaSnd;
    sound brijSaSnd;
    sound brijReSnd;
    sound brijGaSnd;
    sound brijPaSnd;

    script playMusic(int snd);
    script playAmbience(int snd);
    script fadeIn();
    script blackOut();
    script hint(int who);
    script fieldBook();
    script singNote(int who, int n);
    script singSong(int who);
    script captionAt(int y);
    script pose(int who, int anim);
    script tap(int anim, int ticks);
    script handsOn(int vrb, int objA, int objB);
    script overhead();
    script enterPlace();
    script goRoom(int dest);

    script inputHandler(int area, int cmd, int btn);
    script keyboardHandler(int key);
    script inventoryHandler(int obj);
    script showCursor();
    script hideCursor();
    script mouseWatch();
    script defaultAction(int vrb, int objA, int objB);
    script quit();
}
