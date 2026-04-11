# Changelog

All notable changes are listed here. Release notes on GitHub are generated from this file for each tag.

## [1.1.1] - 2026-04-04

- Setup wizard: open the Plex OAuth page reliably on Linux (`QDesktopServices`, `xdg-open`, then `webbrowser`); show a clickable fallback link if the browser still does not open.

## [1.1.0] - 2026-04-03

- Respect Plex `user_filter` when no session matches: do not fall back to every session on the server (fixes wrong Discord presence when someone else is playing).
- Discord: “Watching Plex” for video, “Listening to Plexamp” for music; episode line `SxxExx - title`; movies show `Playing` in the state line.
- Version and packaging metadata bumped; broader `.gitignore`; `.editorconfig`; `pyproject.toml` for tooling.

## [1.0.0] - 2026-04-01

- Initial public release (AppImage, setup wizard, tray, Plex → Discord Rich Presence).
