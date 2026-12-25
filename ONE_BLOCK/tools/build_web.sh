#!/usr/bin/env bash
# Web build into build/web. The engine (39 MB) is cut into parts under 20 MB because some hosts limit file size.
set -eu
cd "$(dirname "$0")/.."; rm -rf build/web; mkdir -p build/web; touch build/.gdignore
godot --headless --export-release Web build/web/index.html >build/web.log 2>&1 || { tail -20 build/web.log; exit 1; }
cd build/web
split -b 20000000 -d -a 1 --additional-suffix=.wasm index.wasm index.part
rm index.wasm
n=$(ls index.part*.wasm | wc -l)
sed -i "s|<script src=\"index.js\"></script>|<script>window.ONE_BLOCK_PARTS = $n;</script>\n&|" index.html
ls -la
