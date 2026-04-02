#!/usr/bin/env bash
# Build a single-file AppImage from the PyInstaller binary (Linux x86_64).
# Requires: appimagetool (current upstream, NOT obsolete AppImageKit):
#   https://github.com/AppImage/appimagetool/releases
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
APP_DIR="$ROOT/PlexPulse.AppDir"
OUT="${1:-$ROOT/dist/PlexPulse-x86_64.AppImage}"
VERSION="${PLEXPULSE_VERSION:-git}"

cd "$ROOT"

PY=""
if [[ -x "$ROOT/venv/bin/python" ]]; then
  PY="$ROOT/venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PY="$(command -v python3)"
else
  echo "Need python3 or venv at $ROOT/venv"
  exit 1
fi

if [[ ! -f "$ROOT/dist/PlexPulse" ]]; then
  echo "Building PyInstaller binary first..."
  "$PY" -m pip install -q -r "$ROOT/requirements-dev.txt"
  "$PY" -m PyInstaller --clean --noconfirm "$ROOT/PlexPulse.spec"
fi

# Resolve appimagetool: either `appimagetool` on PATH, or APPIMAGETOOL=/path/to/appimagetool-x86_64.AppImage
APPIMAGETOOL_CMD=""
if [[ -n "${APPIMAGETOOL:-}" ]]; then
  if [[ -f "$APPIMAGETOOL" && -x "$APPIMAGETOOL" ]]; then
    APPIMAGETOOL_CMD="$APPIMAGETOOL"
  else
    echo "APPIMAGETOOL is set but not a readable executable file: $APPIMAGETOOL"
    echo "Download from https://github.com/AppImage/appimagetool/releases and: chmod +x /path/to/appimagetool-x86_64.AppImage"
    exit 1
  fi
elif command -v appimagetool >/dev/null 2>&1; then
  APPIMAGETOOL_CMD="$(command -v appimagetool)"
else
  echo "appimagetool not found."
  echo "  • Install on PATH as 'appimagetool', or"
  echo "  • Set APPIMAGETOOL to the full path of appimagetool-x86_64.AppImage, e.g.:"
  echo "      export APPIMAGETOOL=\"\$HOME/Documents/appimagetool-x86_64.AppImage\""
  echo "      chmod +x \"\$APPIMAGETOOL\""
  echo "Get it from: https://github.com/AppImage/appimagetool/releases (not obsolete AppImageKit)"
  exit 1
fi

rm -rf "$APP_DIR"
mkdir -p "$APP_DIR/usr/bin"
mkdir -p "$APP_DIR/usr/share/applications"
mkdir -p "$APP_DIR/usr/share/metainfo"
mkdir -p "$APP_DIR/usr/share/icons/hicolor/256x256/apps"

cp "$ROOT/dist/PlexPulse" "$APP_DIR/usr/bin/PlexPulse"
chmod +x "$APP_DIR/usr/bin/PlexPulse"
cp "$ROOT/assets/icon.png" "$APP_DIR/usr/share/icons/hicolor/256x256/apps/plexpulse.png"
# appimagetool also expects Icon= name as plexpulse.png at AppDir root (see tool hint)
cp "$ROOT/assets/icon.png" "$APP_DIR/plexpulse.png"

cat > "$APP_DIR/PlexPulse.desktop" <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=PlexPulse
GenericName=Plex Discord Presence
Comment=Show Plex playback in Discord Rich Presence
Exec=PlexPulse --tray
Icon=plexpulse
Categories=AudioVideo;
Terminal=false
StartupNotify=false
EOF

cp "$APP_DIR/PlexPulse.desktop" "$APP_DIR/usr/share/applications/PlexPulse.desktop"

cp "$SCRIPT_DIR/io.github.plexpulse.PlexPulse.metainfo.xml" \
  "$APP_DIR/usr/share/metainfo/io.github.plexpulse.PlexPulse.metainfo.xml"

cat > "$APP_DIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
# Explicit --tray for desktop integrations (e.g. Gear Lever) that invoke the payload
# without extra args; --notray still wins if passed after (see main.py).
exec "${HERE}/usr/bin/PlexPulse" --tray "$@"
EOF

chmod +x "$APP_DIR/AppRun"

mkdir -p "$(dirname "$OUT")"
export ARCH=x86_64
# Optional: embed version in metadata
export VERSION="$VERSION"
"$APPIMAGETOOL_CMD" "$APP_DIR" "$OUT"

echo "Built: $OUT"
echo "Run: chmod +x \"$OUT\" && \"$OUT\""
