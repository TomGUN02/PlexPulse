#!/usr/bin/env bash
# Install a Freedesktop entry so PlexPulse appears in the app menu (no terminal window).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DESKTOP="$DESKTOP_DIR/PlexPulse.desktop"
mkdir -p "$DESKTOP_DIR"
chmod +x "${ROOT}/plexpulse" 2>/dev/null || true
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=PlexPulse
GenericName=Plex Discord Presence
Comment=Show Plex playback in Discord Rich Presence
Categories=AudioVideo;
Keywords=plex;discord;presence;
Terminal=false
StartupNotify=false
Exec=${ROOT}/plexpulse
Icon=${ROOT}/assets/icon.png
Path=${ROOT}
EOF
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
fi
echo "Installed: $DESKTOP"
echo "You should now see PlexPulse in your application launcher."
