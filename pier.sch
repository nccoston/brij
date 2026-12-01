/* BRIJ - room 2 declarations */

room Pier {
    bit metJohannes, askedSignal, askedParents, askedWire, gaveTelegram, actOneDone;
    // Brij and Cyrus have been up on the Ferris wheel; they are just back from it
    bit rodeWheel, fromWheel;
    object shopDoor;
    object johannesObj;
    script showTelegramToJohannes();
}
