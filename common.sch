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

bit verbsOn, cursorOn, cursorLoaded;
int sntcVerb, sntcObjA, sntcObjADesc, sntcObjB, sntcObjBDesc;
int* invObj;

// The sentence line
verb SntcLine;

// Inventory slots and arrows
verb invSlot0 @ 100, invSlot1 @ 101, invSlot2 @ 102, invSlot3 @ 103,
     invSlot4 @ 104, invSlot5 @ 105, invSlot6 @ 106, invSlot7 @ 107;
verb invUp, invDown;
int invOffset;
#define INVENTORY_COL   3
#define INVENTORY_LINE  2
#define INVENTORY_SLOTS (INVENTORY_COL*INVENTORY_LINE)

// Palette indices (see tools/mkart.py, master palette)
// verb colours: light grey verbs, yellow highlight, beige panel, cyan sentence line
#define VERB_COLOR       2
#define VERB_HI_COLOR    6
#define VERB_DIM_COLOR   3
#define VERB_BACK_COLOR  13
#define SNTC_COLOR       9

// Object classes
class Openable, Pickable, Person;

// Preposition inserted between verb and second object ("to", "with")
char *sntcPrepo;

// set by a boot parameter to skip title and intro (scummvm -b 1)
bit skipIntro;

// actor -> object mapping for actors that respond to verbs
int *actorObject;

// Actors
actor brij;
#define BRIJ_COLOR      11
#define BRIJ_DIM_COLOR  3

actor augustin;
#define AUGUSTIN_COLOR  9
#define BRIJ_TALK_COLOR 6

// Rooms
room Title;
room EndCard;

room ResRoom {
    chset chtest;
    chset dialogCharset;

    script inputHandler(int area, int cmd, int btn);
    script keyboardHandler(int key);
    script inventoryHandler(int obj);
    script showCursor();
    script hideCursor();
    script mouseWatch();
    script defaultAction(int vrb, int objA, int objB);
    script quit();
}
