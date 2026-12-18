#!/bin/sh
# Copy the browser edition into Nick's personal website, where it lives at
# nick-coston.com/brij/. Run after `sh tools/web.sh`:
#
#     sh tools/site.sh
#
# Then commit in the site's repo and push; the site redeploys by itself.
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
SITE=${SITE:-$HOME/Documents/GitHub/nick-coston}
[ -f "$ROOT/web/index.html" ] || { echo "Pack the web folder first: sh tools/web.sh"; exit 1; }
[ -f "$SITE/index.html" ] || { echo "No website repo at $SITE"; exit 1; }
# The site keeps its own page (brij/index.html: link previews, the way back to
# the lobby) and its own copy of the licence files, so only the game and
# ScummVM are copied; the page just gets the new download size.
rsync -a --delete --exclude /index.html --exclude /doc/ "$ROOT/web/" "$SITE/brij/"
DATA=$(stat -f %z "$ROOT/web/data/games/brij/tentacle.001")
sed -i '' -E "s|(data/games/brij/tentacle\.001\",size:)[0-9]+|\1$DATA|" "$SITE/brij/index.html"
grep -q "tentacle.001\",size:$DATA" "$SITE/brij/index.html" || { echo "Could not set the game's size in $SITE/brij/index.html"; exit 1; }
du -sh "$SITE/brij" | sed 's/^/copied: /'
