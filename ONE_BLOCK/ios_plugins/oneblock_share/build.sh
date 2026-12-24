#!/bin/bash
# Builds oneblock_share.{debug,release}.xcframework. macOS with Xcode only.
#
#   pip3 install scons
#   ./build.sh                  # fetches Godot 4.7.2 headers into ./.godot on the first run
#   GODOT_SRC=~/godot ./build.sh   # or use an existing 4.7.2-stable checkout
#
# The headers and the defines must match the export template, because the plugin is linked
# statically into the engine. Rebuild after every Godot update.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
GODOT_TAG="4.7.2-stable"
GODOT_SRC="${GODOT_SRC:-$HERE/.godot}"
OUT="$HERE/bin"
OBJ="$HERE/.obj"
MIN_IOS="15.0"

if [[ "$(uname)" != "Darwin" ]]; then
	echo "This script needs macOS with Xcode." >&2
	exit 1
fi

if [[ ! -d "$GODOT_SRC/core" ]]; then
	git clone --depth 1 --branch "$GODOT_TAG" https://github.com/godotengine/godot "$GODOT_SRC"
fi

# Only the generated headers are needed, not a full engine build.
(cd "$GODOT_SRC" && scons platform=ios target=template_release arch=arm64 \
	core/version_generated.gen.h core/disabled_classes.gen.h core/object/gdvirtual.gen.h \
	core/extension/gdextension_interface.gen.h core/extension/ext_wrappers.gen.h)

DEFINES=(-DIOS_ENABLED -DAPPLE_EMBEDDED_ENABLED -DUNIX_ENABLED -DCOREAUDIO_ENABLED -DTHREADS_ENABLED -DNDEBUG)
FLAGS=(-std=gnu++17 -fno-exceptions -fobjc-arc -fblocks -fvisibility=hidden -O2 -Wall
	-Wno-ambiguous-macro -I"$GODOT_SRC" -I"$GODOT_SRC/platform/ios")

# compile <debug|release> <iphoneos|iphonesimulator> <arch>
compile() {
	local config="$1" sdk="$2" arch="$3"
	local dir="$OBJ/$config/$sdk-$arch"
	local target="$arch-apple-ios$MIN_IOS"
	local extra=()
	[[ "$sdk" == "iphonesimulator" ]] && target="$target-simulator" && extra+=(-DIOS_SIMULATOR)
	[[ "$config" == "debug" ]] && extra+=(-DDEBUG_ENABLED)
	mkdir -p "$dir"
	for src in "$HERE"/src/*.mm "$HERE"/src/*.cpp; do
		xcrun --sdk "$sdk" clang++ -target "$target" -isysroot "$(xcrun --sdk "$sdk" --show-sdk-path)" \
			"${FLAGS[@]}" "${DEFINES[@]}" ${extra[@]+"${extra[@]}"} -c "$src" -o "$dir/$(basename "$src").o"
	done
	xcrun --sdk "$sdk" libtool -static -o "$dir/liboneblock_share.a" "$dir"/*.o
}

rm -rf "$OBJ" "$OUT"
mkdir -p "$OUT"
for config in debug release; do
	compile "$config" iphoneos arm64
	compile "$config" iphonesimulator arm64
	compile "$config" iphonesimulator x86_64
	mkdir -p "$OBJ/$config/simulator"
	lipo -create "$OBJ/$config/iphonesimulator-arm64/liboneblock_share.a" \
		"$OBJ/$config/iphonesimulator-x86_64/liboneblock_share.a" \
		-output "$OBJ/$config/simulator/liboneblock_share.a"
	xcodebuild -create-xcframework \
		-library "$OBJ/$config/iphoneos-arm64/liboneblock_share.a" \
		-library "$OBJ/$config/simulator/liboneblock_share.a" \
		-output "$OUT/oneblock_share.$config.xcframework"
done

# Godot looks for iOS plugins in res://ios/plugins.
PROJECT="$(cd "$HERE/../.." && pwd)"
DEST="$PROJECT/ios/plugins/oneblock_share"
mkdir -p "$DEST"
rm -rf "$DEST"/*.xcframework
cp -R "$OUT"/*.xcframework "$HERE/oneblock_share.gdip" "$DEST/"
echo "Installed into $DEST. Enable plugins/OneBlockShare in the iOS export preset."
