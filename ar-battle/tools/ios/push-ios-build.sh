#!/usr/bin/env bash
# Exports the iOS Xcode project with Unity and pushes it to the ar-battle-ios-xcode branch,
# where GitHub Actions builds the .ipa on a Mac. Run from Git Bash on the Windows machine with Unity:
#   bash ar-battle/tools/ios/push-ios-build.sh            export, then push
#   bash ar-battle/tools/ios/push-ios-build.sh --no-push  export and pack only
set -euo pipefail

UNITY="${UNITY:-/c/Program Files/Unity/Hub/Editor/6000.7.1f1/Editor/Unity.exe}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ARB="$(cd "$HERE/../.." && pwd)"
REPO="$(git -C "$ARB" rev-parse --show-toplevel)"
REMOTE_URL="$(git -C "$REPO" remote get-url origin)"
BRANCH=ar-battle-ios-xcode
WORK="$ARB/unity/Builds/ios-push"
XCODE="$ARB/unity/Builds/iOS"

echo "== Exporting the Xcode project with Unity (several minutes)"
rm -rf "$XCODE"
"$UNITY" -batchmode -quit -projectPath "$ARB/unity" -buildTarget iOS \
  -executeMethod ARBattle.EditorTools.ProjectSetup.BuildIOS -logFile "$ARB/unity/Builds/ios-export.log" \
  || { echo "Unity export failed, see unity/Builds/ios-export.log"; grep -E 'error|Build Failed' "$ARB/unity/Builds/ios-export.log" | tail -20; exit 1; }
test -d "$XCODE/Unity-iPhone.xcodeproj" || { echo "No Xcode project in $XCODE"; exit 1; }
# Without the native ARKit library the app starts but never opens the camera.
grep -q "libUnityARKit.a" "$XCODE/Unity-iPhone.xcodeproj/project.pbxproj" \
  || { echo "ARKit native library is missing from the Xcode project: AR would not start"; exit 1; }

echo "== Packing"
rm -rf "$WORK" && mkdir -p "$WORK/xcode" "$WORK/.github/workflows"
tar -czf "$WORK/xcode.tar.gz" -C "$XCODE" .
# GitHub refuses files over 100 MB and warns above 50 MB.
(cd "$WORK/xcode" && split -b 45m -d -a 3 ../xcode.tar.gz part-)
(cd "$WORK" && sha256sum xcode.tar.gz > xcode/SHA256SUMS)
rm "$WORK/xcode.tar.gz"
cp "$HERE/ar-battle-ios.yml" "$WORK/.github/workflows/"
{
  echo "Source commit: $(git -C "$REPO" rev-parse HEAD) on $(git -C "$REPO" rev-parse --abbrev-ref HEAD)"
  git -C "$REPO" diff --quiet HEAD -- "$ARB" || echo "Uncommitted changes were included"
  echo "Exported: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > "$WORK/xcode/BUILD_INFO.txt"
du -sh "$WORK/xcode"

if [ "${1:-}" = "--no-push" ]; then echo "Packed in $WORK, not pushed"; exit 0; fi

echo "== Pushing to $BRANCH (replaces the previous export; history is not kept)"
cd "$WORK"
git init -q
git checkout -q -b "$BRANCH"
git add -A
git -c user.name="${GIT_AUTHOR_NAME:-AR Battle build}" -c user.email="${GIT_AUTHOR_EMAIL:-build@arbattle.invalid}" \
  commit -q -m "iOS Xcode project export" -m "$(cat xcode/BUILD_INFO.txt)"
git push --force "$REMOTE_URL" "$BRANCH:$BRANCH"
echo "Done. The build runs at: ${REMOTE_URL%.git}/actions"
