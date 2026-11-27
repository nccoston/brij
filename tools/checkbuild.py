#!/usr/bin/env python3
"""Look over a built tentacle.001 for things that stop ScummVM dead.

    python3 tools/checkbuild.py [tentacle.001]

So far it checks one thing: every colour cycle in every room has a number
from 1 to 16. ScummVM refuses to enter a room with any other number
("Invalid color cycle index"), and a number of 0 silently switches the
room's cycles off. An unpatched ScummC writes whatever it finds in freed
memory there (see tools/scummc-cycle-ids.patch), and the self-play tests
never start at the title, so they cannot catch it.
"""
import os, struct, sys

def cycles(path):
    data = bytes(b ^ 0x69 for b in open(path, "rb").read())
    at = 0
    while True:
        at = data.find(b"CYCL", at)
        if at < 0:
            return
        size = struct.unpack(">I", data[at + 4:at + 8])[0]
        body = data[at + 8:at + size]
        # nine bytes a cycle, then a single 0
        ids = [body[i] for i in range(0, len(body) - 1, 9)]
        yield at, ids, body
        at += 4

def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(root, "tentacle.001")
    bad = rooms = moving = 0
    for at, ids, body in cycles(path):
        rooms += 1
        moving += 1 if ids else 0
        if (len(body) - 1) % 9 or body[-1] != 0 or any(i < 1 or i > 16 for i in ids) or len(set(ids)) != len(ids):
            bad += 1
            print("bad colour cycles in the room at byte %d: numbers %s" % (at, ids))
    print("%s: %d rooms, %d with colour cycles, %d bad" % (os.path.basename(path), rooms, moving, bad))
    if bad:
        print("Rebuild ScummC with tools/scummc-cycle-ids.patch, then: rm *.roobj && make tentacle")
        sys.exit(1)

if __name__ == "__main__":
    main()
