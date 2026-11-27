/* BRIJ - verb panel declarations */

// Pinned to room number 13, which like 26 must be a room nobody enters: see
// the note on ResRoom in common.sch. (ScummVM's Day of the Tentacle fixes for
// room 13 look at objects we don't have.)
room Verbs @ 13 {
    script setupVerbs();
    script showVerbs(int show);
}
