#!/bin/sh
# Builds "dist/PokeMMO Breeder.app" and a .dmg. Usage: packaging/mac/build.sh [version]
# PYTHON is a Python that has PyInstaller.
set -eu
cd "$(dirname "$0")/../.."
VERSION="${1:-0.0.0}"; PYTHON="${PYTHON:-python3}"; ARCH="$(uname -m)"
APP="dist/PokeMMO Breeder.app"; RES="$APP/Contents/Resources"
mkdir -p build dist
rm -rf "$APP" dist/engine
swiftc -O -target "$ARCH-apple-macos13.0" app/ocr.swift -o build/ocr
BREEDER_VERSION="$VERSION" "$PYTHON" -m PyInstaller --noconfirm --log-level WARN --distpath dist --workpath build/pyinstaller packaging/breeder.spec
mkdir -p "$APP/Contents/MacOS" "$RES"
swiftc -O -target "$ARCH-apple-macos13.0" packaging/mac/Breeder.swift -o "$APP/Contents/MacOS/Breeder"
mv dist/engine "$RES/engine"
cp packaging/mac/icon.icns "$RES/icon.icns"
sed "s/VERSION/$VERSION/g" packaging/mac/Info.plist > "$APP/Contents/Info.plist"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"
"$RES/engine/breeder" --check
case "$ARCH" in arm64) KIND=Apple-chip ;; *) KIND=Intel ;; esac
STAGE="$(mktemp -d)"
cp -R "$APP" "$STAGE/"; ln -s /Applications "$STAGE/Applications"
# How the window looks when opened: the app on the left, Applications on the right. Saved by Finder.
cp packaging/mac/window-layout "$STAGE/.DS_Store"
hdiutil create -quiet -ov -volname "PokeMMO Breeder" -srcfolder "$STAGE" -format UDZO "dist/PokeMMO-Breeder-Mac-$KIND.dmg"
rm -rf "$STAGE"
ls -lh dist/*.dmg
