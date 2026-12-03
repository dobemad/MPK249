#!/bin/bash
# Build the MPK249 Visual Editor .app and .dmg for the CPU of this Mac.
#
# IMPORTANT: use Python 3.12 from the python.org installer
# (https://www.python.org/downloads/macos/, "macOS 64-bit universal2 installer"),
# NOT Homebrew. Homebrew Python is compiled for the macOS version you are on,
# so an app built on macOS 15 refuses to start on Monterey (macOS 12).
# Python 3.12 is needed because python-rtmidi has no wheels for newer Pythons.
#
# Usage:  macos/build_mac.sh            (builds for this Mac's CPU)
#         PYTHON=/path/to/python3.12 macos/build_mac.sh
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12}"
ARCH="${MPK_TARGET_ARCH:-$(uname -m)}"
export MPK_TARGET_ARCH="$ARCH"
case "$ARCH" in
  arm64) LABEL="AppleSilicon"; MAXOS="11.0" ;;
  x86_64) LABEL="Intel"; MAXOS="10.13" ;;
  *) echo "Unknown arch $ARCH"; exit 1 ;;
esac

"$PYTHON" -m venv build/venv-$ARCH
VENV_PY="build/venv-$ARCH/bin/python"
"$VENV_PY" -m pip install --upgrade pip
"$VENV_PY" -m pip install -r requirements-build.txt
"$VENV_PY" -m pytest -q tests

"$VENV_PY" -m PyInstaller --noconfirm --clean \
  --distpath "dist/$ARCH" --workpath "build/work-$ARCH" packaging/mpk249_gui.spec

APP="dist/$ARCH/mpk249_gui.app"
# Every binary in the bundle must run on the oldest macOS we claim to support.
"$VENV_PY" macos/check_min_macos.py "$APP" "$MAXOS"

# Ad-hoc signature (no Apple Developer account needed; required on Apple Silicon).
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

STAGE="build/dmg-$ARCH"
rm -rf "$STAGE"; mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
DMG="dist/MPK249_Visual_Editor_${LABEL}.dmg"
rm -f "$DMG"
# hdiutil sometimes fails with "Resource busy" while macOS scans the new files: retry.
for attempt in 1 2 3 4 5; do
  if hdiutil create -volname "MPK249 Visual Editor" -srcfolder "$STAGE" -ov -format UDZO "$DMG"; then
    break
  fi
  [ "$attempt" = 5 ] && exit 1
  echo "hdiutil failed, retrying in $((attempt * 5))s"; sleep $((attempt * 5))
done
echo "Built $DMG"
