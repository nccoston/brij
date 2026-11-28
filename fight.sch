/* BRIJ - fist fights (Fists path). See fight.scc. */

// the three lines of writing under the picture during a fight
verb fightHint, fightYou, fightFoe;

// The two buttons under the picture, in a fight and in the three scenes with
// no verbs (rail.scc, bike.scc, flight.scc). They are there for a phone,
// which has no keys and no right-hand mouse button: the left one does what a
// click on the picture does, the right one does what a key does. The right
// button's half of the panel is everything from KEYS_X across, so a thumb
// does not have to be exact.
verb fightBtnA, fightBtnB;
#define KEYS_X  160
#define KEYS_Y  144

// 1 if the last bout ended with the other man on the floor (it always does)
int gFightWon;

// The fighting animations: the same numbers in every fighter's costume
// (see FIGHT_ANIMS in tools/art.py)
#define FIGHT_GUARD   32
#define FIGHT_WINDUP  36
#define FIGHT_PUNCH   40
#define FIGHT_BLOCK   44
#define FIGHT_HIT     48
#define FIGHT_DOWN    52
#define FIGHT_WIN     56

room Fight {
    script input(int area, int cmd, int btn);
    script label(int vrb, int x, int y, int colour);
    script unlabel(int vrb);
    script glow(int vrb, int on);
    script keys();
    script unkeys();
    script bout(int foe, int hp, int lvl);
}
