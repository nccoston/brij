#!/bin/sh
# Pack the browser edition into web/: ScummVM compiled to WebAssembly, the game
# data, and our own start page. Run it after `make tentacle`:
#
#     sh tools/web.sh
#
# The compiled engine comes from ~/scumm/deps/scummvm-src/build-emscripten.
# See README.md ("Browser edition") for how that folder was built.
set -e

ROOT=$(cd "$(dirname "$0")/.." && pwd)
SCUMMVM=${SCUMMVM_SRC:-$HOME/scumm/deps/scummvm-src}
BUILD=$SCUMMVM/build-emscripten
WEB=$ROOT/web
TAG=$(cd "$SCUMMVM" && git describe --tags 2>/dev/null || echo master)

[ -f "$BUILD/scummvm.wasm" ] || { echo "No compiled ScummVM in $BUILD"; exit 1; }
[ -f "$ROOT/tentacle.001" ] || { echo "Build the game first: make tentacle"; exit 1; }
# Nothing is packed if the build has something in it that stops ScummVM dead.
python3 "$ROOT/tools/checkbuild.py" "$ROOT/tentacle.001"

rm -rf "$WEB"
mkdir -p "$WEB/data/games/brij" "$WEB/doc"

# The engine, its interface themes, and its licence.
cp "$BUILD/scummvm.js" "$BUILD/scummvm.wasm" "$WEB/"
# (Left out: translations, launcher icons and Mac fonts, which this game never uses.)
for f in encoding.dat helpdialog.zip shaders.dat residualvm.zip scummclassic.zip scummmodern.zip scummremastered.zip; do
    cp "$BUILD/data/$f" "$WEB/data/"
done
cp "$BUILD/doc/COPYING" "$BUILD/doc/COPYRIGHT" "$BUILD/doc/AUTHORS" "$WEB/doc/" 2>/dev/null || true

# The game.
cp "$ROOT/tentacle.000" "$ROOT/tentacle.001" "$WEB/data/games/brij/"
# The music, which ScummVM plays as CD tracks (see tools/audio.py).
cp "$ROOT"/sounds/track*.wav "$WEB/data/games/brij/"

# ScummVM's settings for a first-time visitor.
cat > "$WEB/scummvm.ini" <<'EOF'
[scummvm]
aspect_ratio=true
filtering=false
fullscreen=false
confirm_exit=false
gui_browser_show_hidden=false
music_volume=192
sfx_volume=192
speech_volume=192

[brij]
description=Brij and the Long Wave
gameid=tentacle
engineid=scumm
path=/data/games/brij
talkspeed=170
subtitles=true
EOF

# ScummVM reads folders over HTTP through these index.json listings.
python3 "$SCUMMVM/dists/emscripten/build-make_http_index.py" "$WEB/data"

# Our page: title picture, icon, and index.html with the file sizes filled in.
# (The picture is cropped above the words "click to begin", which belong to the game itself.)
sips -s format png -c 120 320 --cropOffset 0 0 "$ROOT/graphics/rooms/title.bmp" --out "$WEB/title.png" >/dev/null
sips -s format png -c 144 144 --cropOffset 0 176 "$ROOT/graphics/rooms/title.bmp" --out "$WEB/icon.png" >/dev/null
sips -s format ico -z 32 32 "$WEB/icon.png" --out "$WEB/favicon.ico" >/dev/null
WASM=$(stat -f %z "$WEB/scummvm.wasm")
DATA=$(stat -f %z "$WEB/data/games/brij/tentacle.001")
BIG="[{url:\"scummvm.wasm\",size:$WASM},{url:\"data/games/brij/tentacle.001\",size:$DATA}]"
sed -e "s|__BIG_FILES__|$BIG|" -e "s|__SCUMMVM_TAG__|$TAG|g" "$ROOT/web-src/index.html" > "$WEB/index.html"

du -sh "$WEB" | sed 's/^/packed: /'
