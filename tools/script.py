#!/usr/bin/env python3
"""Every line of text in the game, in one file a person can read and edit.

    python3 tools/script.py export     writes script.txt
    python3 tools/script.py import     puts edits made in script.txt back into the .scc files
    python3 tools/script.py apply F    applies a WAS/NOW list (like script_pass.txt), then re-exports

Each line in script.txt starts with an id like [PUB-014]. Change the words
after the speaker's name, leave the id alone, save, and run import. Lines
that were not changed are not touched. A snapshot of what was exported is
kept in tools/.script_snapshot.json so import knows what each line used to say.
"""
import os, re, sys, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "script.txt")
SNAP = os.path.join(ROOT, "tools", ".script_snapshot.json")

# file, id prefix, heading -- in the order a player meets them
FILES = [
    ("seabed.scc", "SEA", "THE OPENING: the stone under the sea"),
    ("workshop.scc", "WRK", "THE WORKSHOP, Santa Monica"),
    ("pier.scc", "PIER", "THE PIER, Santa Monica"),
    ("office.scc", "OFF", "DETROIT: Hollister's office (after Act One)"),
    ("map.scc", "MAP", "THE TRAVEL MAP"),
    ("merida.scc", "MER", "MERIDA: the telegraph office"),
    ("rail.scc", "RAIL", "THE PLANTATION RAILWAY (no verbs: a handcar chase)"),
    ("bike.scc", "BIKE", "THE LANE TO CARROWMORE (no verbs: a bicycle chase)"),
    ("flight.scc", "FLY", "THE FLIGHT TO NEW ZEALAND (no verbs: the mail plane)"),
    ("cenote.scc", "CEN", "THE CENOTE: Dad"),
    ("pub.scc", "PUB", "SLIGO: Brennan's pub"),
    ("cairn.scc", "CAIRN", "CARROWMORE: Mum"),
    ("study.scc", "STUDY", "WASHINGTON: Dad's study"),
    ("factory.scc", "DET", "DETROIT: the old works"),
    ("cable.scc", "SING", "SINGAPORE: the cable station"),
    ("jantar.scc", "JAI", "JAIPUR: the Jantar Mantar"),
    ("cove.scc", "COVE", "NEW ZEALAND: the cove"),
    ("cave.scc", "CAVE", "NEW ZEALAND: the sea cave"),
    ("fight.scc", "FIGHT", "THE FIGHTS (Fists path): said when Brij is knocked down"),
    ("party.scc", "PARTY", "THE FINALE: home on the pier"),
    ("ending.scc", "END", "THE ENDING"),
    ("inventory.scc", "INV", "THINGS IN BRIJ'S POCKETS"),
    ("common.scc", "GEN", "HINTS, AND WHAT BRIJ SAYS WHEN NOTHING SPECIAL HAPPENS"),
]

SPEAKERS = {"johannes": "JOHANNES", "clerk": "CLERK", "dad": "DAD", "maeve": "MAEVE", "mum": "MUM",
            "foreman": "FOREMAN", "tan": "MR. TAN", "nani": "NANI", "hollister": "HOLLISTER",
            "0xFF": "NARRATOR", "who": "HINT (Brij or Johannes)", "goon": "HOLLISTER'S MAN", "chasers": "HOLLISTER'S MEN (on the handcar)", "riders": "HOLLISTER'S MEN (on the motorcycle)", "flyers": "HOLLISTER'S MEN (in the floatplane)",
            "foe": "HOLLISTER'S MAN (or Hollister)"}
VERBS = {"LookAt": "Look at", "TalkTo": "Talk to", "PickUp": "Pick up", "UsedWith": "Use something with",
         "GivenTo": "Give something to", "WalkTo": "Walk to", "Use": "Use", "Open": "Open", "Close": "Close",
         "Push": "Push", "Pull": "Pull", "Give": "Give"}
STR = r'"((?:[^"\\]|\\.)*)"'

# "an X, a Y, and a Z" -- the rhythm worth a second look
TRIAD = re.compile(r"[^,.?!]{3,}, [^,.?!]{3,},? and [^.?!]{3,}")

def parse(fname):
    """Yield (context, speaker, text) for every player-visible string in a script."""
    obj = objname = script = None
    verbs, last_was_case = [], False
    for raw in open(os.path.join(ROOT, fname)):
        line = raw.strip()
        m = re.match(r"(?:local )?script (\w+)\(", line)
        if m:
            script, obj, objname, verbs = m.group(1), None, None, []
            continue
        m = re.match(r"object (\w+) \{", line)
        if m:
            obj, objname, script, verbs = m.group(1), None, None, []
            continue
        m = re.match(r"case (\w+):", line)
        if m:
            if not last_was_case:
                verbs = []
            if m.group(1) in VERBS:
                verbs.append(VERBS[m.group(1)])
            last_was_case = True
            rest = line[m.end():].strip()
            if not rest:
                continue
            line = rest
        last_was_case = False
        if script == "selfTest" or "dbgPrint" in line:
            continue
        if obj:
            ctx = "%s: %s" % (" / ".join(verbs) if verbs else "about", objname or obj)
        else:
            ctx = {"entry": "arriving", "main": None, "debugBoot": None}.get(script, "scene: %s" % script)
        if ctx is None:
            continue
        m = re.match(r"name = " + STR + ";", line)
        if m and obj:
            objname = m.group(1)
            yield ("names of things", "THING", m.group(1))
            continue
        m = re.search(r"egoSay\(" + STR, line)
        if m:
            if not m.group(1).startswith("%"):
                yield (ctx, "BRIJ", m.group(1))
            continue
        m = re.search(r"actorSay\(([\w]+), " + STR, line)
        if m:
            if m.group(2):
                yield (ctx, SPEAKERS.get(m.group(1), m.group(1).upper()), m.group(2))
            continue
        m = re.search(r"sentence\[0\] = " + STR, line)
        if m:
            yield (ctx, "BRIJ (choice)", m.group(1))
            continue
        m = re.search(r"setObjectName\(\w+, " + STR, line)
        if m:
            yield ("names of things", "THING", m.group(1))

def collect():
    items = []
    for fname, prefix, heading in FILES:
        n = 0
        for ctx, speaker, text in parse(fname):
            n += 1
            items.append(dict(id="%s-%03d" % (prefix, n), file=fname, heading=heading,
                              ctx=ctx, speaker=speaker, text=text))
    return items

# Speech is written along the top of the picture and must not reach down to
# anybody's face: three lines at most, even where there is least room (someone
# standing near the edge of the screen gets a column about 152 pixels wide).
def lines_needed(text, width=152):
    import font
    def w(t):
        return sum(len(font.G.get(c, font.G[" "])[0]) + 1 for c in t)
    n, cur = 1, 0
    for word in text.split(" "):
        ww = w(word)
        if cur and cur + w(" ") + ww > width:
            n, cur = n + 1, ww
        else:
            cur += (w(" ") if cur else 0) + ww
    return n

def export():
    items = collect()
    words = sum(len(i["text"].split()) for i in items if i["speaker"] != "THING")
    spoken = [i for i in items if i["speaker"] != "THING"]
    flagged = [i for i in spoken if TRIAD.search(i["text"])]
    long = [i for i in spoken if "%" not in i["text"] and lines_needed(i["text"]) > 3]
    out = ["BRIJ AND THE LONG WAVE: every line of text in the game",
           "",
           "%d lines, about %d words." % (len(spoken), words),
           "",
           "HOW TO EDIT",
           "  Change the words after the speaker's name. Leave the [ID] at the start of the line alone.",
           "  One line of this file is one line of speech; don't split a line in two.",
           "  To cut a line, replace its words with CUT. To ask for something bigger, write a note",
           "  on a new line starting with ##.",
           "  A * before the ID marks a 'this, that, and the other' sentence (%d of them)." % len(flagged),
           "  A ! before the ID marks a line too long to fit above the picture (%d of them): shorten it." % len(long),
           "  Plain letters only: no accents, no curly quotes, no percent signs.",
           ""]
    heading = ctx = None
    names = []
    def flush_names():
        if names:
            out.append("")
            out.append("  -- names of things you can point at --")
            out.extend(names)
            del names[:]
    for i in items:
        if i["heading"] != heading:
            flush_names()
            heading, ctx = i["heading"], None
            out += ["", "", "=" * 78, heading, "=" * 78]
        line = "%s[%s] %s: %s" % ("!" if i in long else "*" if i in flagged else " ", i["id"], i["speaker"], i["text"])
        if i["speaker"] == "THING":
            names.append(" [%s] THING: %s" % (i["id"], i["text"]))
            continue
        if i["ctx"] != ctx:
            ctx = i["ctx"]
            out += ["", "  -- %s --" % ctx]
        out.append(line)
    flush_names()
    open(OUT, "w").write("\n".join(out) + "\n")
    json.dump({i["id"]: dict(file=i["file"], text=i["text"]) for i in items}, open(SNAP, "w"), indent=0)
    print("wrote %s: %d spoken lines, %d words, %d flagged, %d names" %
          (OUT, len(spoken), words, len(flagged), len(items) - len(spoken)))
    for i in long:
        print("TOO LONG (%d lines): [%s] %s" % (lines_needed(i["text"]), i["id"], i["text"]))

def do_import():
    snap = json.load(open(SNAP))
    changed, notes, problems = 0, [], []
    sources = {}
    for raw in open(OUT):
        line = raw.rstrip("\n")
        if line.strip().startswith("##"):
            notes.append(line.strip())
            continue
        m = re.match(r"[*! ]?\[([A-Z]+-\d+)\] [^:]+: (.*)$", line)
        if not m:
            continue
        key, new = m.group(1), m.group(2).strip()
        if key not in snap:
            problems.append("unknown id %s" % key)
            continue
        old, fname = snap[key]["text"], snap[key]["file"]
        if new == old:
            continue
        if new == "CUT":
            notes.append("## CUT requested for %s (%s): %s" % (key, fname, old))
            continue
        bad = [c for c in new if ord(c) > 126 or c in '"%\\^@`']
        if bad:
            problems.append("%s: characters the game font can't show: %s" % (key, "".join(sorted(set(bad)))))
            continue
        src = sources.setdefault(fname, open(os.path.join(ROOT, fname)).read())
        if '"%s"' % old not in src:
            problems.append("%s: could not find the original line in %s" % (key, fname))
            continue
        sources[fname] = src.replace('"%s"' % old, '"%s"' % new)
        changed += 1
    for fname, src in sources.items():
        open(os.path.join(ROOT, fname), "w").write(src)
    print("%d lines changed in %d files" % (changed, len(sources)))
    for p in problems:
        print("PROBLEM:", p)
    for n in notes:
        print(n)

def apply(path):
    """Apply a list of [ID] / WAS: / NOW: entries. NOW: KEEP leaves a line alone."""
    snap = json.load(open(SNAP))
    key, changed, sources = None, 0, {}
    for raw in open(path):
        line = raw.strip()
        m = re.match(r"\[([A-Z]+-\d+)\]$", line)
        if m:
            key = m.group(1)
            continue
        if not line.startswith("NOW:") or key is None:
            continue
        new = line[4:].strip()
        old, fname = snap[key]["text"], snap[key]["file"]
        if new in ("KEEP", "", old):
            continue
        bad = [c for c in new if ord(c) > 126 or c in '"%\\^@`']
        if bad:
            print("PROBLEM: %s has characters the game font can't show: %s" % (key, "".join(sorted(set(bad)))))
            continue
        src = sources.setdefault(fname, open(os.path.join(ROOT, fname)).read())
        if '"%s"' % old not in src:
            print("PROBLEM: %s: could not find the original line in %s" % (key, fname))
            continue
        sources[fname] = src.replace('"%s"' % old, '"%s"' % new)
        changed += 1
    for fname, src in sources.items():
        open(os.path.join(ROOT, fname), "w").write(src)
    print("%d lines changed in %d files" % (changed, len(sources)))
    export()

if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "apply":
        apply(sys.argv[2])
    elif len(sys.argv) > 1 and sys.argv[1] == "import":
        do_import()
    else:
        export()
