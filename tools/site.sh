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
rsync -a --delete "$ROOT/web/" "$SITE/brij/"
du -sh "$SITE/brij" | sed 's/^/copied: /'
