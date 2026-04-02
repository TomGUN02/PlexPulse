# PlexPulse

PlexPulse is a Linux desktop app that shows your current Plex activity as **Discord Rich Presence** (movies, TV, music / Plexamp).

## Features

- Movies, TV shows, and music
- Poster art (temporary upload via Litterbox for large Discord images)
- Per-user filtering (use **your** Plex user for correct Discord text; “all users” only if you really want every session on the server) and multi-server support
- Plexamp
- Privacy mode (hide presence)
- Setup wizard (Plex OAuth)
- Poster caching
- System tray icon by default (`--notray` for headless / no tray)

## Requirements

- Linux (X11/Wayland with a working systray where applicable)
- [Discord](https://discord.com/) running with the official client (IPC pipe for Rich Presence)
- A Plex account

## Installation (from source)

```bash
git clone https://github.com/TomGUN02/PlexPulse.git
cd PlexPulse

python -m venv venv
source venv/bin/activate

pip install -r requirements.txt
```

Run the app (system tray on by default):

```bash
python main.py
```

Or use the launcher script (no `cd` / `venv` required):

```bash
./plexpulse
```

Headless daemon (no tray, logs in the terminal):

```bash
python main.py --notray
```

### Desktop / app menu (no terminal window)

From the repo root:

```bash
chmod +x plexpulse scripts/install-desktop.sh
./scripts/install-desktop.sh
```

This installs `~/.local/share/applications/PlexPulse.desktop` pointing at `./plexpulse`. The menu entry runs without opening a terminal (`Terminal=false`).

### Commands (when a daemon is already running)

| Command | Effect |
|---------|--------|
| `status` | Current status |
| `pause` | Toggle privacy mode |
| `reconnect` | Reconnect to Plex and Discord |
| `reset` | Delete config and stop the daemon |
| `stop` | Stop the daemon |

Example: `python main.py status` (or path to the PyInstaller binary).

## Binary build (PyInstaller)

**`PlexPulse.spec`** configures PyInstaller (entry `main.py`, `assets/`, hidden imports). To build a single executable at `dist/PlexPulse`:

```bash
pip install -r requirements-dev.txt
pyinstaller --clean --noconfirm PlexPulse.spec
```

The binary is self-contained; asset paths use `sys._MEIPASS` (see `paths.py`).

### AppImage (single portable file)

An [AppImage](https://appimage.org/) is one file you can download, `chmod +x`, and run—no system Python needed (the PyInstaller binary is bundled inside).

**`appimagetool` does not appear in your Documents folder by itself** — you must download it once. Use the current project **[AppImage/appimagetool](https://github.com/AppImage/appimagetool/releases)** (not obsolete [AppImageKit](https://github.com/AppImage/AppImageKit/releases)).

**1. Download `appimagetool` (x86_64 example)** — save it wherever you like; `~/Documents` is optional:

```bash
mkdir -p ~/Documents
wget -O ~/Documents/appimagetool-x86_64.AppImage \
  "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
chmod +x ~/Documents/appimagetool-x86_64.AppImage
```

*(Or download `appimagetool-x86_64.AppImage` from the [continuous release](https://github.com/AppImage/appimagetool/releases/tag/continuous) in your browser and move it to `~/Documents`.)*

**2. Use it when building** — either install it on your `PATH` as `appimagetool`, **or** pass the full path:

```bash
export APPIMAGETOOL="$HOME/Documents/appimagetool-x86_64.AppImage"
```

**3. Build PlexPulse AppImage** from the repo root:

```bash
chmod +x packaging/appimage/build-appimage.sh
./packaging/appimage/build-appimage.sh
```

If `APPIMAGETOOL` is unset and `appimagetool` is not on `PATH`, the script will print a hint; with the export above it will use your file in Documents.

This builds `dist/PlexPulse` with PyInstaller if missing, then writes **`dist/PlexPulse-x86_64.AppImage`**.

```bash
chmod +x dist/PlexPulse-x86_64.AppImage
./dist/PlexPulse-x86_64.AppImage
```

**Compatibility:** AppImages built on a **newer** glibc may not run on very old distributions. For widest Linux compatibility, build on an older baseline (e.g. Ubuntu 20.04 in CI) or document your target distros.

### Gear Lever won’t install it?

[Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) (Flatpak) sometimes refuses to integrate an AppImage while loading metadata using “safe” extraction. If you see errors about metadata, security, or extraction:

1. Open **Gear Lever** → **Settings** and turn **off** **“Use safe mechanisms to load metadata”** (exact wording may differ). Try adding the AppImage again. See [Gear Lever#390](https://github.com/mijorus/gearlever/issues/390).
2. Prefer **Gear Lever 4.2.2+**, which improves this flow.
3. Gear Lever is optional: you can always run `chmod +x dist/PlexPulse-x86_64.AppImage && ./dist/PlexPulse-x86_64.AppImage` without it.

The build embeds AppStream metadata (`usr/share/metainfo/…`) to help tools that read standard metadata.

## GitHub releases (CI AppImage)

Pushing a **version tag** (`v1.0.0`, `v2.3.1`, …) triggers [.github/workflows/release.yml](.github/workflows/release.yml): it builds the PyInstaller binary and **`PlexPulse-x86_64.AppImage`**, creates a **GitHub Release**, and uploads the AppImage as a release asset.

```bash
git add -A && git commit -m "Your message"
git push origin main
git tag v1.0.0
git push origin v1.0.0
```

You can also run **Release** manually from the **Actions** tab (workflow dispatch) to download the AppImage as a build artifact without creating a tag.

## Discord Rich Presence

The app uses the **PlexPulse** Discord application ID for Rich Presence assets. It is set in code; if you fork and create your own Discord application, replace it in `main.py`.

## Privacy

- Your Plex token is stored in `~/.config/PlexPulse/config.json`. Do not share this file.
- Posters are uploaded to a temporary host (Litterbox, time-limited) so Discord can show large images; review their terms if you have strict requirements.

## License

GNU GPL v3 — see [LICENSE](LICENSE).
