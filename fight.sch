/* BRIJ - fist fights (Fists path). See fight.scc. */

// the three lines of writing under the picture during a fight
verb fightHint, fightYou, fightFoe;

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
    script bout(int foe, int hp, int lvl);
}
